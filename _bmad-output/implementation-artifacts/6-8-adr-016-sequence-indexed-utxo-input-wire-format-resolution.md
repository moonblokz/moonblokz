# Story 6.8: ADR-016 Sequence-Indexed UTXO Input — Wire Format & Resolution (FR6, FR9 Tier 1/2, FR14, FR39)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **Read "Decisions" and "What does not exist" before starting.**
>
> **Context.** On 2026-10-10 the Project Lead ruled that the code follows the accepted ADR-016, not the reverse (DEC-062; deferred-work D25). The PRD needs no change: it already specifies `(block_sequence, output_index)`.
>
> **Sequence.** This story runs after Story 9.1 and before Story 6.0. 6.0 reuses the resolver built here (its D4).
>
> **Three repos, landed in lockstep.**
> - `moonblokz-chain-types` owns the wire format. `moonblokz-blockchain` and `moonblokz-mempool` depend on it by `path = "../moonblokz-chain-types"`.
> - A chain-types change breaks the other two builds until they are migrated, so the three PRs merge together.
> - `moonblokz-configuration` also depends on chain-types. It touches no UTXO input; just confirm it still builds.
>
> **Baselines to re-measure and record in the Completion Notes:**
>
> | Repo | Commit | `cargo test` | Note |
> |---|---|---|---|
> | chain-types | `baacf91` | 82 | |
> | blockchain | `1496b76` | 226 | pre-9.1; re-measure after the 9.1 merge |
> | mempool | `cfbc35d` | 36 | |
>
> Clippy is at 0 warnings in all three repos.

## Story

As a blockchain-module developer,
I want a UTXO input to reference its output as `(block_sequence: u32, output_index: u8)`, as ADR-016, the PRD and the algorithm document §6.1 specify, instead of the superseded `(tr_hash: [u8;32], output_index)`,
so that:
- a UTXO input resolves with a RAM-only ancestor walk plus exactly one storage read, instead of re-reading and re-hashing every block of the segment;
- a local read failure can never be charged against a valid block;
- every UTXO input is 28 bytes shorter on the radio.

## Acceptance Criteria

**AC1 — Wire format (chain-types).**
- A UTXO input entry becomes `type u8 = 0 ‖ block_sequence u32 LE ‖ output_index u8 ‖ signature [u8;64]`: a 69 B body, 70 B with the type byte. Today it is 97 B / 98 B.
- In `src/transaction.rs`:
  - `UTXO_INPUT_SIZE` (`:36`) changes from 98 to 70.
  - `UtxoInputView` (`:434-449`) gets `block_sequence() -> u32` (`read_u32_le(data, 0)`), `output_index()` = `data[4]` and `signature()` = `data[5..69]`. Its doc comment states 69 bytes.
  - `add_utxo_input` (`:684-709`) takes `(block_sequence: u32, output_index: u8, signature: &[u8; 64])`. The literal offsets at `:704` and below (33 / 34 / 98) are replaced by named offsets derived from the layout, not new literals.
- `tr_hash` is **removed**, not kept alongside. No `tr_hash` identifier may remain in any of the three repos (check with grep).
- `transaction_size` (`:833-894`), `TransactionView::from_bytes`, `ComplexTransactionView::outputs()`, `InputIterator` and `block::content_length` all follow the constant. Verify each; do not assume.
- Canonical hashes stay "SHA-256 over the full serialized bytes" (`:142-144`, `:808-810`, `block.rs:171`, `:428`). Every complex-transaction and block hash that contains a UTXO input changes value. There are no golden-hash fixtures; the KATs in `hash.rs` are unaffected.

**AC2 — `output_index` semantics: position in the block's UTXO-output stream.**
- Today `output_index` counts within the referenced **transaction** (`spent_bits.rs:35-57`, `base + oi`). Under ADR-016 it is the position in the referenced **block's** UTXO-output stream: UTXO outputs only, transaction by transaction in block order, output by output within each transaction. This is exactly the spent-bit position (PRD FR34; D2).
- Replace `spent_bits::resolve_utxo_bit` with a block-level accessor. Suggested shape: `utxo_output_at(view, output_index) -> Option<(address: &[u8;32], amount: u64)>`, which walks the block's UTXO outputs and returns the `output_index`-th one, or `None` when out of bounds. It needs no transaction re-hash.
- Rewrite the module doc at `spent_bits.rs:6-23`, which describes the divergence, to describe the ADR-016 model.

**AC3 — Resolver: bounded ancestor walk plus one read (D4).**
`resolve_and_spend_utxo` (`api.rs:3340-3389`) becomes a `pub(crate)` resolver that Story 6.0 reuses unchanged. Inputs: the consuming block's parent slot, the consuming sequence, `block_sequence` and `output_index`. Order:
1. **Causality:** if `block_sequence ≥ consuming_seq`, return `UtxoUnresolvable`. Tier 1 already rejects this (AC5), so this is defence in depth.
2. **Walk:** go from the consuming block's parent along `parent_ref` until `sequence == block_sequence`.
   - The walk is RAM-only. Each step reads `BlockEntry.sequence`; the parent is always `sequence − 1` (`blocks.rs:552`).
   - Bound it by `MAX_BLOCKS` as a corruption guard, as at `api.rs:2643` and `:3396`.
   - Reaching `NONE_REF` first means `UtxoUnresolvable`. That is the anchor in the FR3 pass, or the released-tail unlink in Ready after 9.1. It holds for genesis- and window-anchored segments alike: PRD FR3 says the structural input checks apply "regardless of pre-seed-zone status".
   - The walk visits **ancestors only**. A same-`(sequence, index)` block on a side branch is never found (ADR-016 trade-off, FR39).
3. **Bit capacity:** `output_index` must fit `SPENT_BITS_BYTES × 8` (256), otherwise `UtxoUnresolvable`.
4. **Spent bit:** `spent_bit(ref_idx, output_index)`. `Some(true)` → `UtxoAlreadySpent`.
5. **Exactly one storage read** of the referenced block, trimmed to `BlockEntry.len`.
   - A read or parse failure is `ProcessingError::StorageRead`: local, never `Invalid`. This fixes the `continue` at `:3374-3376` that today turns an I/O fault into `UtxoUnresolvable` and gets a valid block deleted (Epic 5 retro §3 item 5).
   - Then `utxo_output_at` (AC2). If it returns `None`, the index is out of bounds: `UtxoUnresolvable`, which is exact evidence because the read succeeded.
6. **Flip** the bit and return `(address, amount)` to the caller.
- The resolver's error type distinguishes `Invalid(reason)` from `StorageRead`. Map it into the existing `ProcessingError` at the call site. Do not widen `ValidationReason`.

**AC4 — FR6 pass integration.**
- In the complex arm (`api.rs:3141-3154`), call the AC3 resolver with `idx`'s parent.
- Drop the `marked: &[u32; MAX_BLOCKS]` parameter from `validate_and_derive_block` (`:2895`, used only at `:3153`) and from the resolver. The 2.4 KB buffer stays in `run_processing_pass`, which still needs it for:
  - the backward mark;
  - spent-bit zeroing at entry and on abort;
  - the anchor;
  - the forward loop.
- In the FR3 pass, every ancestor of a segment block is in the segment. So the bits the walk flips are exactly the bits the pass zeroes at entry and rolls back on abort (`:2709-2711`, `:2864-2868`). State this in a comment.

**AC5 — Tier 1 causality check (bytes-only).**
- A UTXO input with `block_sequence ≥ block.sequence` is Tier-1 exact evidence: the block is not stored (FR16).
- Add the check in `tier1_complex_tx` (`staged_validation.rs:335-394`) with a new Tier-1 rejection reason, following the existing naming.
- Deferred-work rule (`:206`): "an invariant decidable from block bytes alone belongs to Tier 1 and must not be re-implemented in the processing pass." The resolver's step 1 is a guard, not the owner.

**AC6 — Value accounting and the fee (D1, D3).**
- **Bug fix, independent of D1.** `out_sum` (`api.rs:3157-3171`) sums **balance outputs only**, but `total_fees += in_sum − out_sum` (`:3180`).
  - Example: a balance input of 100 with a UTXO output of 100. Tier 1 passes it (`staged_validation.rs:368-369` sums UTXO outputs). The FR6 pass then credits the creator 100 in fees **and** creates a 100 UTXO. That is inflation.
  - Fix: `out_sum` includes every output (balance and UTXO), with checked arithmetic. Overflow is `Invalid`; reuse or add an overflow `ValidationReason`, in line with the checked arithmetic required by Story 6.0 D1.
- **D1 (ratified):**
  - `in_sum` includes each UTXO input's referenced amount, which the AC3 resolver returns.
  - The full FR6 rule `Σ inputs ≥ Σ outputs` then applies to **every** complex transaction with at least one input (the `!has_utxo_input` exemption at `:3177` is removed). Failure is `InsufficientTransactionInputs`.
  - The fee is `Σ inputs − Σ outputs` over all inputs and outputs.
  - Zero-input carry-forward stays exempt (FR6).

**AC7 — Mempool migration (D5).**
- Migrate the only UTXO-input call sites: the test `own_classification_follows_resolved_complex_policy` (`src/lib.rs:1601-1645`, `add_utxo_input` at `:1616` and `:1637`).
- No behaviour change:
  - `transaction_expiry_sequence` (`:912-933`) keeps `NO_EXPIRY_SEQUENCE` for UTXO-only transactions (D5).
  - `is_own_transaction` stays balance-only (DEC-081).
  - Size accounting reads `as_bytes().len()` and adapts automatically.

**AC8 — Tests.**
- **chain-types:**
  - Migrate the 5 UTXO tests in `transaction.rs`:
    - `complex_view_utxo_round_trip` (`:1074`): its raw buffer shrinks 146 → 118 B, so re-derive every offset;
    - `complex_builder_utxo_round_trip` (`:1199`);
    - `complex_builder_rejects_input_after_output` (`:1250`);
    - `complex_mixed_input_types` (`:1264`);
    - `complex_multiple_inputs_and_outputs` (`:1299`).
  - Migrate the `block.rs:1020` content-length test: its comment says `5+2+98+89+41+13 = 248` and becomes 220.
  - Add a round-trip test asserting the LE encoding of `block_sequence` and the 70-byte entry.
- **blockchain:**
  - No complex/UTXO block builder exists in `api.rs` (deferred-work D32), and no test exercises the spend path end to end. Add a minimal builder: a complex-transaction block whose UTXO outputs and inputs are given explicitly. It closes D32 for the UTXO side.
  - Migrate `staged_validation.rs:925`.
  - Required new tests:
    1. Resolve and spend: the spent bit flips, and the derived state is as expected.
    2. Double spend across two blocks → `UtxoAlreadySpent`.
    3. A reference below the anchor or to a missing ancestor → `UtxoUnresolvable`.
    4. Side branch: an output at the same `(sequence, index)` on a side branch is not resolvable from the active ancestry (ADR-016 trade-off).
    5. Out-of-bounds `output_index` (within bit capacity, beyond the block's UTXO outputs) → `UtxoUnresolvable`.
    6. A read failure on the referenced block → `StorageRead`. The block is **not** deleted, and the FR3 pass reports a local error. Use the read-failure injection Epic 5 tests already use if one exists; otherwise add a minimal test backend wrapper.
    7. Tier 1: `block_sequence ≥ block.sequence` → rejected and not stored (AC5).
    8. Fee regression (AC6): a balance input of 100 with a UTXO output of 100 → the creator gets a 0 fee.
    9. Value accounting (D1):
       - UTXO input 50 + balance input 10 → outputs 55 → fee 5;
       - outputs greater than inputs → `InsufficientTransactionInputs`.
    10. Multi-transaction block: a UTXO output in the second transaction has `output_index` = (the first transaction's UTXO outputs) + its position. This pins the AC2 stream semantics.
- **mempool:** the migrated test passes unchanged in meaning.
- **Negative check:** break one invariant on purpose and confirm a test fails. Candidates: count `output_index` within the transaction instead of the block, or turn the read failure back into `UtxoUnresolvable`. Record which in the Completion Notes (retro §2.5 practice).

**AC9 — Gates.**
- **In each repo:** `cargo test`, `cargo build --release`, `cargo clippy --all-targets` (0 new warnings), `cargo fmt --check`.
- **Blockchain only:**
  - `cargo tree -e normal | grep -iE 'embassy|alloc'` must be empty.
  - Miri, module-scoped: `cargo +nightly miri test init_` and `lifecycle::`. No `unsafe` is touched.
- **Configuration:** confirm it still builds.
- **Knowledge base:** after the KB edits, run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` and get 0 findings.

## Decisions

Status:
- **Ratified** by the Project Lead (2026-10-12): D1, D5.
- **Settled by the PRD / KB:** D2, D3, D4.

- **D1 — RATIFIED: UTXO value accounting moves from 7.1 into this story.** This amends DEC-010 in its value-accounting half; input signatures stay with 7.1.
  - **Why here:** the AC3 resolver must read the referenced block anyway, and that read returns the output's amount. Completing Operating Model I-19 ("UTXO values 6.8, 7.1") costs a few lines. Leaving it out keeps fees wrong for every transaction with a UTXO input until 7.1.
  - **What stays in 7.1:**
    - UTXO-input signature verification (I-21). The signing preimage is underspecified in the KB: "signature over this input and all outputs" does not say which header, tag or count bytes are covered or how the signature field is treated. No code produces or verifies it today (`api.rs:3316-3317`).
    - The O(1) cache (I-07).
    - Same-block chaining (D28).
- **D2 — SETTLED (PRD FR34): `output_index` addresses UTXO outputs only.** The algorithm doc §6.1 says "flattened transaction-output stream", which could be read as including balance outputs. FR34 and Algorithm 13 count UTXO outputs only, matching the spent-bit layout. Clarify the §6.1 wording (Task 6).
- **D3 — SETTLED (code rule; KB gap recorded): causality and no same-block chaining.**
  - The referenced block must be a strict ancestor (`block_sequence < consuming sequence`). The ancestor walk from the parent enforces it structurally; Tier 1 rejects it from bytes (AC5).
  - No PRD or algorithm rule states this. Operating Model I-27's "retained ancestor" implies it. Record it in the open-gaps register (Task 6).
  - Same-block chaining stays forbidden (deferred-work D28 → 7.1).
- **D4 — SETTLED (DEC-062, Story 6.0 D4): one resolver, shared.**
  - It is RAM-only up to the referenced block, then one read. 6.0 reuses it in Ready, where 9.1's tail unlink makes `NONE_REF` the `S_tail` bound (FR14 `block_sequence ≥ S_tail`; I-27).
  - The window-bound wording differs across the KB: "retained block-tree" (FR9 Tier 2), "retained window" (FR6), `≥ S_tail` (FR14). It is consistent in effect once the tail unlink exists. Note it in the open-gaps register; do not resolve it here.
- **D5 — RATIFIED: mempool expiry for UTXO inputs is not changed here.**
  - Under ADR-016, `block_sequence` is byte-local, so `transaction_expiry_sequence` *could* fold it in (FR14 freshness `block_sequence ≥ S_tail`).
  - That is mempool eligibility behaviour (7.3 / 7.5), not wire migration. This story only rewrites the stale rationale in architecture §6.8 (`moonblokz-blockchain-architecture.md:733`, which says "UTXO-input expiry … requires blockchain / UTXO-cache context") to point at 7.3.

## Tasks / Subtasks

- [x] **Task 1: Baselines.** Measure tests and clippy in all three repos. For blockchain, measure on `main` after the 9.1 merge.
- [x] **Task 2: chain-types (AC1)**
  - [x] 2.1 Layout constants and named offsets; `UtxoInputView`; `add_utxo_input`.
  - [x] 2.2 Verify every `UTXO_INPUT_SIZE` user (`:288`, `:355`, `:695`, `:858`) and `content_length`.
  - [x] 2.3 Update `docs/block-data-structure.md:119-125`. Remove the "hashes for stability across chain direction changes" rationale and cite ADR-016. Add a `CHANGELOG.md` entry marking a breaking wire change.
- [x] **Task 3: blockchain resolver (AC2, AC3, AC4)**
  - [x] 3.1 `utxo_output_at` in `spent_bits.rs` and the module doc.
  - [x] 3.2 The `pub(crate)` resolver: walk, capacity, bit, one read, flip, returning `(address, amount)`.
  - [x] 3.3 Drop `marked` from `validate_and_derive_block`, and add the FR3 bit-scope comment.
- [x] **Task 4: Tier 1 and value (AC5, AC6)**
  - [x] 4.1 The Tier-1 causality check.
  - [x] 4.2 `out_sum` over all outputs, with checked arithmetic.
  - [x] 4.3 D1: UTXO amounts in `in_sum`; remove the exemption; fee over all inputs and outputs.
- [x] **Task 5: mempool (AC7)** and the tests (AC8).
- [x] **Task 6: Knowledge base**, per `moonblokz-info/AGENTS.md`: a three-perspective pass plus a post-change review, reported in the response, not in files.
  - [x] 6.1 Operating Model:
    - I-27 → pass built (6.8); the ready path stays with 6.0.
    - I-19 → the UTXO-value part built (6.8) (D1).
    - "Block navigation and UTXO spent bits" (`:189`) → move 6.8 into `built (…)`.
    - Then run the check script.
  - [x] 6.2 Decision register:
    - DEC-062 → done.
    - Amend DEC-010 (value accounting 6.8; signatures 7.1) as a new DEC per the register rules (D1).
  - [x] 6.3 Algorithm doc §6.1: "position in the block's UTXO-output stream (UTXO outputs only, FR34)". ADR-016 follow-up list: the serialization lives in §6.1 / §10, not Algorithm 25.
  - [x] 6.4 Architecture `:733` expiry rationale (D5).
  - [x] 6.5 Open-gaps register:
    - causality and same-block chaining (D3);
    - window-bound wording (D4);
    - the UTXO-input signing preimage (D1);
    - FR9 Tier 1's "declared input amounts", which UTXO inputs no longer carry.
  - [x] 6.6 Glossary review: nothing is expected to be added.
- [x] **Task 7: Planning artifacts**
  - [x] 7.1 `deferred-work.md`:
    - D25 and the two divergence entries (`:168`, `:202`) resolved by 6.8;
    - `:189`, the UTXO-side surplus, resolved (D1);
    - D32, the UTXO builder, done.
  - [x] 7.2 Story 6.0: its "No sequence-indexed UTXO input yet" line and the `marked` removal in its Task 2.1 are delivered here. Note this in 6.0's Change Log; do not rewrite its decisions.
- [x] **Task 8: Branches and PRs.** In each repo's own checkout (no worktree), create `git switch -c story-6-8-utxo-sequence-input main`. Open draft PRs (`gh pr create --draft`) that cross-link and state "merge together". Open a separate KB PR in `moonblokz-info`.

### Review Findings

- [x] [Review][Decision] Window-anchored segment: a UTXO input referencing a block below the anchor is judged `Invalid` — **Resolved (Project Lead, 2026-10-17, option 1 + distance bound; DEC-129):** a window-anchored candidate trusts a below-anchor reference at most `W` back (`Ok(None)`: no bit, unknown amount, sum rule and fee skipped); more than `W` back is `UtxoUnresolvable` on every candidate. PRD FR3 amended; OG-015 records the unknown-fee gap. The resolver returns `UtxoUnresolvable` on reaching `NONE_REF` (api.rs:3416), as AC3 and PRD FR3 ("referenced `block_sequence` within the segment … regardless of pre-seed-zone status") require. But FR14 lets a block reference any `block_sequence ≥ S_tail` at its own inclusion, so the first W−1 blocks of a W-long window-anchored segment can legitimately spend outputs below the anchor. On join or on restart after the tail moved, FR5 then deletes valid committed blocks. Behaviour is unchanged from 5.4 (a marked-only scan), but 6.8 owns the resolver. Needs a Project Lead ruling (PRD FR3 vs FR14).
- [x] [Review][Patch] Block fee total still saturates; make it checked (`ValueOverflow`) [moonblokz-blockchain/src/api.rs:3220]
- [x] [Review][Patch] Tier 1 must reject a u64 overflow of the output sum and of the declared balance-input sum (byte-decidable, DEC-011); the pass keeps checking only `in_sum`, which includes UTXO amounts [moonblokz-blockchain/src/staged_validation.rs:375]
- [x] [Review][Patch] `ValueOverflow` has no test [moonblokz-blockchain/src/api.rs]
- [x] [Review][Patch] A missing consuming-block entry maps to `UtxoUnresolvable` (`Invalid`) instead of `MissingBlock` [moonblokz-blockchain/src/api.rs:3165]
- [x] [Review][Patch] The read-failure test does not prove the resolver's read failed, and "nothing deleted" overstates it (FR5 still deletes the head; DEC-037 → 6.0); count the reads, reword, and drop the vacuous bit assertion [moonblokz-blockchain/src/api.rs utxo_read_failure_is_a_local_error]
- [x] [Review][Patch] No tests for a double spend inside one transaction or across two transactions of one block [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] `#[allow(clippy::too_many_arguments)]` is dead after dropping `marked`, and the rewritten comment line is ~140 chars [moonblokz-blockchain/src/api.rs:2900-2906]
- [x] [Review][Patch] `UtxoSpendError`'s test-only `Debug, PartialEq` derive has no user (system-constraints §0) [moonblokz-blockchain/src/api.rs:485]
- [x] [Review][Patch] `UTXO_INPUT_BODY_SIZE` uses `moonblokz_crypto::SIGNATURE_SIZE` while `add_utxo_input` takes `&[u8; 64]`: two sources for one size [moonblokz-chain-types/src/transaction.rs:40]
- [x] [Review][Patch] Operating Model I-27 "Checked" column still says `T2; pass`; causality is now Tier 1 [moonblokz-info/moonblokz-blockchain-operating-model.md:145]
- [x] [Review][Patch] Open-gaps register "Source Basis" does not list the PRD, operating model and algorithm document that OG-011…014 cite [moonblokz-info/moonblokz-open-gaps-register.md:9]
- [x] [Review][Patch] Story 6.0 Change Log omits that Task 2.4 (read failure → `StorageRead`) and the `:3374 continue` bug were delivered here [_bmad-output/implementation-artifacts/6-0-ready-state-active-head-forward-extension.md]
- [x] [Review][Defer] No intake cap on UTXO outputs per block: outputs past 256 are unspendable and pin the tail [moonblokz-blockchain/src/staged_validation.rs:337] — deferred, pre-existing ("What does not exist"; FR9 Tier 1 `max_block_utxo_output`)
- [x] [Review][Defer] Zero-input transactions can create UTXO value with no content-equivalence check, and D1 now lets it reach balances [moonblokz-blockchain/src/api.rs:3215] — deferred, pre-existing (carry-forward validation, 9.5)
- [x] [Review][Defer] The resolver flips bits with no per-block rollback; a Ready-path caller needs one [moonblokz-blockchain/src/api.rs:3450] — deferred, pre-existing (6.0)
- [x] [Review][Defer] A `StorageRead` from the pass still deletes the candidate head through the FR5 fallback [moonblokz-blockchain/src/api.rs:2487] — deferred, pre-existing (DEC-037, 6.0)

## What does not exist (do not assume it)

- **No UTXO-input signature production or verification** anywhere (`api.rs:3316-3317`; deferred to 7.1). chain-types has no preimage for complex inputs; signatures are opaque `&[u8;64]`.
- **No UTXO-side value accounting.** `in_sum` is balance-only, and the inputs ≥ outputs check is skipped for any transaction with a UTXO input (`:3177`).
- **No per-block `max_block_utxo_output` cap at intake.** The default is 4 in configuration (`lib.rs:236`) and 256 in blockchain docs. An output beyond bit 256 is unspendable (`spent_bit` returns `None`) rather than rejected. FR9 Tier 1 owns the cap; it is not in this story.
- **No formatted transaction version byte.** The wire break has no version gate. There are no deployed chains or persisted fixtures to migrate.
- **No complex/UTXO block builder** in blockchain tests (AC8 adds one), and **no spend-path test**.
- **No duplicate-confirmed complex transaction check** beyond the spent bits (DEC-009).

## Dev Notes

### Existing code to reuse
- **Spent-bit accessors:** `BlockTable::spent_bit` and `set_spent_bit` (`blocks.rs:660`).
- **Exact-length trim:** `api.rs:2836-2840`, or `read_retained_block` (`:3695`).
- **The `read_u32_le` helper** in chain-types.
- **Output views:** `UtxoOutputView::address()` / `amount()` (`transaction.rs:475-485`).
- **Tier-1 complex helper:** `complex_block` (`staged_validation.rs:889`).
- **Harnesses:** `new_test_chain()` (`api.rs:5214`), `node_ready_from_the_mesh()` (`:8621`) and the existing block builders (6.0 story → "Existing code to reuse").

### Pitfalls the Epic 5 reviews kept finding (retro §3 item 5)
- A local I/O failure charged as invalidity: exactly the `:3374` bug fixed here.
- `debug_assert!` as the only guard: the walk bound and the bit capacity must be real checks.
- Vacuous tests: today no test covers the spend path. AC8 tests must fail when their target is removed.
- Fixtures that mask defects (`mined_amount: 0`): the fee test must assert the creator's balance delta exactly.

### Memory and binary size (system-constraints §0)
- **No new persistent state.** There is no cached per-block output count; the bound check happens after the one read.
- **The walk uses no buffer.** `marked` leaves the per-block step.
- **Wire saving:** 28 B per UTXO input on the radio.

### Out of scope
- UTXO-input signatures (7.1, I-21).
- The O(1) cache (7.1, I-07).
- Same-block chaining (D28, 7.1).
- The `max_block_utxo_output` intake cap (FR9 Tier 1, owner per the Operating Model).
- Mempool expiry for UTXO inputs (7.3, D5).
- Carry-forward (9.5, I-34).
- Chain-switch bit recompute (6.3).

### Project Structure Notes
- **chain-types:** `src/transaction.rs`, `src/block.rs` (test), `docs/block-data-structure.md`, `CHANGELOG.md`.
- **blockchain:** `src/spent_bits.rs`, `src/api.rs`, `src/staged_validation.rs`.
- **mempool:** `src/lib.rs` (test).
- **KB edits** go to `moonblokz-info`, which has its own PR. The PRD and architecture are symlinked into `_bmad-output`; edit them in `moonblokz-info`.

### References
- [Source: moonblokz-info/blockchain-adrs/ADR-016-sequence-indexed-utxo-input-model.md (Decision L14, trade-offs L33-37, follow-ups L41-45)]
- [Source: moonblokz-info/moonblokz-blockchain-algorythm.md §6.1 (L391-406), §6.3, fee rule (L444-451), §10, Algorithm 13]
- [Source: moonblokz-info/moonblokz-blockchain-prd.md → FR3, FR6, FR9 (Tier 1 sum deferral, Tier 2 structural completion, Tier 3 spent bit), FR14, FR34, FR39, FR41]
- [Source: moonblokz-info/moonblokz-blockchain-operating-model.md → I-19, I-21, I-27, I-28, projection "Block navigation and UTXO spent bits"]
- [Source: moonblokz-info/moonblokz-decision-register.md → DEC-009, DEC-010, DEC-062, DEC-081]
- [Source: _bmad-output/planning-artifacts/epics.md → Story 6.8]
- [Source: _bmad-output/implementation-artifacts/deferred-work.md → D25 (`:368`), `:168`, `:189`, `:202`, `:206`, D28, D32]
- [Source: _bmad-output/implementation-artifacts/6-0-ready-state-active-head-forward-extension.md → D4]

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (claude-opus-5-5)

### Debug Log References

- A mutation-check script's `git checkout src/staged_validation.rs` cleanup reverted the Tier-1 edits once; they were re-applied and the full suite re-run (257 green).
- `UtxoOutputView::address()` borrows from the view, so `utxo_output_at` returns an owned `[u8; 32]` instead of the suggested `&[u8; 32]`.

### Completion Notes List

- **Baselines (Task 1), re-measured:** chain-types `baacf91`: 82 unit + 9 doctests, clippy 0. blockchain `2b4f68d` (after the 9.1 merge): 246, clippy 0. mempool `cfbc35d`: **33** (the story said 36), clippy **5 pre-existing warnings** (the story said 0: 2× `collapsible_if`, `manual_flatten` in `lib.rs`, 2× `type_complexity` in tests). None is in code this story touches.
- **After:** chain-types 83 + 9; blockchain 257 (+11); mempool 33; configuration builds and its 64 + 1 tests pass. Release builds, `cargo fmt --check` and clippy (0 new) clean in all three. `cargo tree -e normal | grep -iE 'embassy|alloc'` empty. Miri `init_` 6 passed, `lifecycle::` 2 passed.
- **AC1:** named offsets `UTXO_INPUT_BLOCK_SEQUENCE_OFFSET` / `_OUTPUT_INDEX_OFFSET` / `_SIGNATURE_OFFSET` / `_BODY_SIZE`; `UTXO_INPUT_SIZE = 1 + body = 70`. `outputs()`, `InputIterator`, `transaction_size` (hence `content_length`) all read the constant; verified, no literal sizes. `tr_hash` survives only in the chain-types CHANGELOG line that records its removal.
- **AC2/AC3:** `spent_bits::utxo_output_at`; `pub(crate) resolve_and_spend_utxo(parent_idx, consuming_seq, block_sequence, output_index) -> Result<([u8; 32], u64), UtxoSpendError>`. `UtxoSpendError` has a third variant, `MissingBlock`, for an inconsistent in-memory ancestry (freed `parent_ref` target or a walk past `MAX_BLOCKS`): that is a local fault too, mapped to `ProcessingError::MissingBlock` rather than charged as `Invalid`. Bit capacity is checked through `spent_bit` returning `None` (a real check; with `u8` indices and 256 bits it cannot trigger at the default width).
- **Local-failure note:** the pass now returns `StorageRead` for a failed referenced-block read. The driver still applies the existing FR5 head fallback to `StorageRead`; DEC-037 (local failure deletes nothing) is owned by Story 6.0, and O-021 covers `MissingBlock`.
- **AC5:** `Tier1Failure::UtxoInputNotBeforeBlock`, no genesis exemption (nothing precedes block 0).
- **AC6:** new `ValidationReason::ValueOverflow`; `in_sum`/`out_sum` are checked; the fee is added only for transactions with an input (zero-input carry-forward pays none).
- **AC8 tests (blockchain):** `utxo_spend_flips_the_bit_and_credits_the_amount` (1), `utxo_double_spend_across_blocks_is_already_spent` (2), `utxo_reference_below_the_anchor_is_unresolvable` (3), `utxo_output_on_a_side_branch_is_not_resolvable` (4), `utxo_out_of_bounds_index_is_unresolvable` (5), `utxo_read_failure_is_a_local_error` (6, `FailingReadStorage` wrapper fails the second read of one slot), `utxo_input_not_before_block_is_rejected_at_intake` + `staged_validation::tier1_rejects_utxo_input_not_before_block` (7), `utxo_output_is_not_paid_out_as_fee` (8, creator delta asserted exactly with `mined_amount` 7), `utxo_amount_counts_as_input` (9), `utxo_output_index_spans_the_whole_block` (10). chain-types: `utxo_input_entry_is_70_bytes_with_le_block_sequence`.
- **Negative check (AC8):** seven deliberate breaks, each caught: per-transaction `output_index` (test 10 fails); read failure → `UtxoUnresolvable` (test 6); UTXO outputs left out of `out_sum` (tests 1, 8, 9, 10); UTXO amount left out of `in_sum` (1, 2, 9, 10); no bit flip (1, 2, 10); resolving by sequence anywhere in the table instead of the ancestry (test 4); Tier-1 check disabled (both test-7 variants).
- **KB (Task 6):** three-perspective pass and post-change review are reported in the dev-story response. `operating-model-built-check.py`: 0 findings. No PRD change (DEC-062: the PRD already specifies the model); no FR-digest change; no glossary entry needed.
- **PRs:** chain-types #4, blockchain #23, mempool #2 (merge together), KB moonblokz-info #26.
- **Code review (2026-10-17):** three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor): 1 decision, 12 patches, 4 deferred, 12 dismissed. Decision → DEC-129 (window-anchored pre-anchor trust within `W`; the distance bound uses the held, preloaded `W` before the durable lock, an exception to DEC-015). Patches applied: checked block fee total; Tier-1 `AmountOverflow` (output sum / declared balance-input sum beyond `u64`), so the pass no longer re-checks `out_sum` (DEC-011); `ValueOverflow` tests; a missing consuming entry is `MissingBlock`; the read-failure test counts reads (renamed `utxo_read_failure_is_reported_as_storage_read`); same-tx / same-block double-spend tests; dead `too_many_arguments` allow removed; unused `UtxoSpendError` derive removed; `UTXO_INPUT_SIGNATURE_SIZE` single source; KB I-27 Checked column, Source Basis, 6.0 Change Log. Mutation checks on the new code (no distance bound, never trust, saturating fee total) each caught. Gates after review: chain-types 83 + 9, blockchain 263, mempool 33; release, clippy (0 new), fmt, dep-tree, Miri `init_` 6 / `lifecycle::` 2 clean; configuration builds; operating-model check 0 findings.

- **DEC-131 (Project Lead, 2026-10-18, after review):** a UTXO input also declares the referenced output's `amount: u64` (entry 78 B; 20 B net saving over the old 98 B). Tier 1 now decides `Σ declared inputs ≥ Σ outputs` and the `u64` bound for every complex transaction; the resolver takes `declared_amount` and rejects a mismatch (`UtxoAmountMismatch`), returning only the address; `InsufficientTransactionInputs` is gone (Tier 1's `InputsLessThanOutputs` covers it); the pass sums saturate because Tier 1 bounds them, and only the block fee total is checked (`ValueOverflow`). DEC-129's trusted pre-window input now trusts the declared amount, so its fee is known; this closes OG-014 and OG-015 (the unknown fee would have made 6.0's D9 balance-block check reject valid blocks). Chosen over an explicit complex-transaction fee field. Tests: blockchain 264, chain-types 83 + 9, mempool 33; three mutations (no amount match, Tier 1 ignoring UTXO amounts, pass ignoring them) each caught; gates clean.

### File List

- moonblokz-chain-types/src/transaction.rs
- moonblokz-chain-types/src/block.rs
- moonblokz-chain-types/docs/block-data-structure.md
- moonblokz-chain-types/CHANGELOG.md
- moonblokz-blockchain/src/spent_bits.rs
- moonblokz-blockchain/src/api.rs
- moonblokz-blockchain/src/staged_validation.rs
- moonblokz-blockchain/src/snake_chain.rs
- moonblokz-mempool/src/lib.rs
- moonblokz-info/moonblokz-blockchain-operating-model.md
- moonblokz-info/moonblokz-decision-register.md
- moonblokz-info/moonblokz-blockchain-algorythm.md
- moonblokz-info/blockchain-adrs/ADR-016-sequence-indexed-utxo-input-model.md
- moonblokz-info/moonblokz-blockchain-architecture.md
- moonblokz-info/moonblokz-open-gaps-register.md
- moonblokz-info/moonblokz-index.md
- moonblokz-info/moonblokz-blockchain-prd.md
- moonblokz-info/moonblokz-blockchain-prd-fr-index.md
- _bmad-output/implementation-artifacts/deferred-work.md
- _bmad-output/implementation-artifacts/6-0-ready-state-active-head-forward-extension.md
- _bmad-output/implementation-artifacts/sprint-status.yaml

## Change Log

- 2026-10-12: Story created; D1 and D5 proposed for Project Lead ratification; D2–D4 settled by the PRD / KB; status → ready-for-dev.
- 2026-10-12: D1 ratified by the Project Lead (UTXO value accounting in 6.8; signatures stay in 7.1). D5 ratified (mempool expiry unchanged; 7.3).
- 2026-10-17: Implemented (dev-story): wire format, resolver, Tier-1 causality, UTXO value accounting, tests, KB record; draft PRs chain-types #4, blockchain #23, mempool #2, info #26; status → review.
- 2026-10-17: Code review: DEC-129 (Project Lead) implemented, 12 patches applied, 4 items deferred to deferred-work; status → done.
- 2026-10-18: DEC-130 (rationale: performance, fragility accepted) and DEC-131 (declared UTXO input amount) applied before merge; PRD FR3/FR9 amended.
- 2026-10-18: Project Lead confirmed that a trusted pre-window input's declared amount is trusted on the same grounds as its existence (recorded in DEC-131).
