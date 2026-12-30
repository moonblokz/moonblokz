# Story 6.11: Available-UTXO Bitfield & Tier-1 UTXO-Output Cap (FR9 Tier 1, FR34, FR48, FR51, ADR-016)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **Read "Decisions" and "What does not exist" before starting.**
>
> **Context.** Project Lead decision DEC-132 (2026-10-18). The per-block bitfield flips meaning: 1 = an unspent output exists at that position (was: 1 = spent). The block UTXO-output cap (`max_block_utxo_output`, operating-model I-07) moves from Story 7.1 to Tier 1.
>
> **Sequence.** Runs right after Story 6.8 (merged, `c81d6d1`) and **before Story 6.0**. 6.0's Ready path is built on the new bit meaning; its D1 inverse for the bit changes (Task 7.2).
>
> **One code repo:** `moonblokz-blockchain`. `moonblokz-configuration` and `moonblokz-chain-types` are not changed. The KB goes in its own `moonblokz-info` PR.
>
> **Baseline to re-measure and record:** blockchain `c81d6d1`, `cargo test` = 264 at the end of 6.8, clippy 0.
>
> The ACs below reconcile the `epics.md` text against the source; where they differ, this file wins.

## Story

As a blockchain-module developer,
I want the per-block bitfield to mark *available* UTXO outputs (1 = an unspent output exists at that position) instead of spent ones, and every block's UTXO-output count capped at Tier 1,
so that:
- a reference to a missing or spent output is rejected from RAM, with no storage read;
- the tail-drop UTXO obligation is decided without a storage read;
- no UTXO output can fall outside the bitfield.

## Acceptance Criteria

**AC1 — Rename and invert the bitfield (`blocks.rs`, `spent_bits.rs`).**
- Bit *i* of a block's bitfield is 1 exactly when the block's *i*-th UTXO output (ADR-016 stream position: UTXO outputs only, transaction by transaction, output by output) exists and is unspent on the current derived chain. Otherwise it is 0: the output is spent, or there is no such output.
- A block outside the derived chain (side branch, Stored, freshly admitted) has all bits 0. That is the construction default, so `new` / `new_empty` do not change.
- The size stays 32 B. `size_of::<BlockEntry>()` stays 76 (`blocks.rs:863` test).
- The module, constant, field and accessors are renamed to the available meaning (names: D1). The out-of-range read becomes fail-safe in the new direction: an out-of-range bit reads as **not available** (`false`), and the out-of-range write stays ignored.
- No identifier, comment or doc in the crate still uses "spent bit" for the bitfield. "Spent" may remain where it means the act of spending.

**AC2 — Set on derivation, clear on spend (`api.rs` FR3 per-block step).**
- In `validate_and_derive_block` (complex-transaction branch, `api.rs:3192`), each UTXO output sets its bit while the outputs are iterated. The bit index is the block-wide UTXO-output stream position: one counter over the whole block, **not** reset per transaction (the 6.8 test `utxo_output_index_spans_the_whole_block` pins this).
- Outputs are set after the transaction's own inputs are resolved. Causality (Tier 1 `UtxoInputNotBeforeBlock`) already forbids a same-block reference; the order makes that structural too.
- The spend **clears** the bit (`resolve_and_spend_utxo`, `api.rs:3473`).
- Unchanged: the all-zero reset at pass entry (`api.rs:2731`), on abort (`:2886`) and on the abandoned transition (`:2161`). All-zero now means "nothing derived", which is the correct baseline.
- Story 6.0's Ready path reaches this through the shared per-block step. Nothing Ready-specific is built here.

**AC3 — The resolver checks the bit before any read (`api.rs:3402`).**
- Steps 1–3 are unchanged: causality guard, `W` distance, ancestor walk, and the DEC-129 `Ok(None)` for a trusted below-anchor reference (which has no bit to clear).
- New step 3: if the referenced bit is not 1 (spent, past the block's outputs, or past the bitfield width), the input is rejected **before** `storage.read_block`. This case has one reason (D2).
- The read stays for the declared-amount match (DEC-131) and the address (Story 7.1). It is still exactly one read per resolved input.
- After the read, `utxo_output_at` returning `None` for an available bit means the stored bytes disagree with RAM. That is a local fault, `UtxoSpendError::StorageRead`, not `Invalid` (D2).
- The bit is cleared only after the amount check passes.

**AC4 — Tail classification without a read (`snake_chain.rs:74`).**
- `classify_tail_drop`'s UTXO obligation is "any bit of the tail block is set". It does no storage read, so the `storage` parameter and the `S: StorageTrait` generic are removed. Callers: `api.rs:3589`, and tests at `:9941`, `:9971`, `snake_chain.rs:275-346`.
- The over-capacity branch (`utxo_outputs > SPENT_BITS_BYTES * 8`, Story 9.1 review P3) is removed, because AC5 makes it unreachable.
- `TailUnreadable` remains only for an empty tail slot. Update its doc. The "could not be read back or framed" cases no longer exist.
- The order (ChainConfig → SeedSource → Utxo) is unchanged. The `payload_type != TRANSACTION` early return may stay as a cheap guard: only a transaction block can have a bit set.

**AC5 — Tier-1 UTXO-output cap (`staged_validation.rs`, `api.rs:1826`).**
- `tier1_gate` gains a `max_utxo_outputs: u16` argument. A transaction block whose UTXO outputs, summed over all its complex transactions, exceed that number fails with a new `Tier1Failure` variant (name: D1). The block is exact evidence of invalidity and is not stored (FR9 Tier 1, FR16).
- `tier1_admit` passes a new `enforceable_max_utxo_outputs()`, built like `enforceable_block_size_limit` (`api.rs:4456`):
  - after the durable lock: the locked configuration's `max_utxo_outputs()`;
  - before it (tentative config or none): the bitfield width, `AVAILABLE_UTXO_BYTES * 8` = 256.
- Count in the existing output loop of `tier1_complex_tx` (`staged_validation.rs:376`). Return the count, or take a running total, and compare once per block. No second pass over the payload.
- The FR3/Ready side of the cap follows D3.

**AC6 — Tests.** Each test must fail when its target is removed (Negative check below).
1. **Set on derivation, cleared on spend.** After a pass over a mint block with N UTXO outputs, bits `0..N` are 1 and bit N is 0. After a later block spends output k, bit k is 0 and the others are still 1. Adapt `utxo_spend_flips_the_bit_and_credits_the_amount` (`api.rs:10391`) and the asserts at `:10401`, `:10430`, `:10574`, `:10655`, `:10675`, `:7374`.
2. **Side branch / not derived.** A block that was never derived has all bits 0 (adapt `:10574`).
3. **Rejected without a read.** A spend of an already-spent output, and a spend of an `output_index` past the block's outputs, are both rejected with the D2 reason, and the referenced slot sees **zero** read attempts. Use the counting `FailingReadStorage` (`api.rs:10742`, field `attempts`).
4. **Local fault after the read.** If the bit is set but the stored block has no such output (force it: set a bit past the real count), the result is `StorageRead`, not `Invalid`.
5. **Tail classification without a read.** `classify_tail_drop` reports `Utxo` while any bit is set and `None` once all are 0, with storage that fails every read. Rewrite `snake_chain.rs:299-346`. The "unreadable storage" test becomes "storage is never consulted"; the empty-slot test stays.
6. **Tier-1 cap, unit level** (`staged_validation` tests, `complex_block` helper at `:905`): a block with exactly `max` UTXO outputs passes; `max + 1` fails, with outputs spread over **two** complex transactions so the count is block-wide.
7. **Tier-1 cap, tentative vs locked** (`api.rs` harness, the `fr9_tentative_block_size_limit_does_not_reject_at_intake` pattern at `:8808`): a tentative configuration declaring `max_block_utxo_output = 1` does **not** reject a 2-output block at intake; under the durably locked configuration with the same value, the same block is rejected and not stored.
8. **D3 test**, as the ratified option requires.
9. **Pass-level regression:** the existing 6.8 UTXO tests (`api.rs:10333-10830`) stay green with the new reason names.

**AC7 — Gates.**
- `cargo test`, `cargo build --release`, `cargo clippy --all-targets` (0 new warnings), `cargo fmt --check`, and `cargo tree -e normal | grep -iE 'embassy|alloc'` empty.
- Miri: `cargo +nightly miri test init_` and `blocks::` (the `BlockEntry` field rename touches the in-place constructor's struct).
- `moonblokz-configuration` and `moonblokz-mempool` still build. Neither should need a change.

## Decisions

Status:
- **Settled by DEC-132 / epics:** the bit meaning, the Tier-1 placement, the pre-lock bound (bitfield width).
- **Ratified** by the Project Lead (2026-10-18): D1, D2, D3 (option A).

- **D1 — RATIFIED: names.**
  - Module `spent_bits.rs` → `available_utxo.rs`.
  - Constant `SPENT_BITS_BYTES` → `AVAILABLE_UTXO_BYTES`.
  - Field `BlockEntry.spent_bits` → `available_utxo`.
  - Accessors:
    - `BlockEntry::spent_bit` / `set_spent_bit` → `utxo_available` / `set_utxo_available`;
    - `BlockTable::spent_bit` / `set_spent_bit` / `clear_spent_bits` → `utxo_available` / `set_utxo_available` / `clear_available_utxo`;
    - a new `BlockTable::has_available_utxo(idx) -> Option<bool>` for AC4 (has a caller, so it is not speculative).
  - New Tier-1 variant: `Tier1Failure::TooManyUtxoOutputs`.
  - **Not renamed:** the configuration crate's `BuildLimits::utxo_unspent_bits` and spec `UTXO_UNSPENT_BITS`. They name the *capacity* (bit count), which "unspent bits" still describes, and renaming them is a cross-repo change with no behaviour behind it. The architecture text keeps saying that the capacity is supplied by the blockchain as its bitfield width.
  - Why "available": DEC-132's word. "Unspent" would suggest that the output exists, which a 0 bit does not say.
- **D2 — RATIFIED (recommendation: `UtxoUnavailable`): one reason for "bit not 1", and the post-read `None`.**
  - The epics AC says that "already-spent and out-of-range collapse into one reason; the ancestry and `W` outcomes are unchanged".
  - Recommendation: rename `ValidationReason::UtxoAlreadySpent` → `UtxoUnavailable` and use it for every bit-0 case, including a bit past the width. `UtxoUnresolvable` keeps causality, `W` distance and the ancestry walk, and its doc drops "`output_index` is beyond the referenced block's UTXO-output stream".
  - Alternative: fold bit-0 into `UtxoUnresolvable` and delete `UtxoAlreadySpent`. That is one variant fewer, but it loses the "found the block, output not available" diagnostic. Since `ValidationReason` is test-visible only, both cost nothing in the binary.
  - The post-read `None` (AC3) becomes `StorageRead`: with a set bit the output must exist, so a mismatch is the node's own storage or RAM fault. Charging it as `Invalid` would repeat the `:3374` bug class (retro §3 item 5).
- **D3 — RATIFIED (option A): closing the tentative-admission gap on the candidate.**
  - **The gap.** Before the lock, Tier 1 enforces only 256, and a block can physically carry at most ~48 UTXO outputs (`MAX_BLOCK_SIZE` 2016 / 41 B per output). So on a joining node the pre-lock cap never fires. Suppose a block has more outputs than the chain's declared cap but was admitted while the configuration was tentative. If it sits on the FR2 candidate, the FR3 pass and the lock would adopt it as Active, while every locked node rejected it at Tier 1. That is a consensus divergence. `block_size_limit` closes the same gap with a lock-time candidate re-check (`candidate_block_exceeding_size_limit`, `api.rs:4116`) and a retained-tree sweep (`:4146`). Both read the cached `BlockEntry.len`, but no UTXO count is cached.
  - **Option A (recommended): check in the per-block step against the held configuration's declared value**, like DEC-129 does for `W`.
    - In the FR3 pass the held configuration has already been preloaded as the candidate's own (operating model step 3), and in Ready it is the locked one. So one comparison in `validate_and_derive_block`, against the count the AC2 loop already computes, covers the pass, 6.0's Ready path and 6.3's forward replay.
    - Violation: `ValidationReason::TooManyUtxoOutputs`, which goes to FR5.
    - Retained non-active blocks need no sweep: they cannot become Active without passing this step.
    - Cost: it is an exception to DEC-015 / FR9's "tentative-only failure must not delete", justified as for DEC-129: the value is the candidate's own. Needs a DEC entry.
  - **Option B: exact `block_size_limit` parity.**
    - The step checks the *enforceable* value. The pass records the earliest block whose count exceeds the held declared value, in a pass-local `Option<u32>` threaded like `saw_balance_block`. The lock site rejects the candidate on it, next to `candidate_block_exceeding_size_limit`.
    - No FR9 exception. Costs one more threaded flag and a lock-site branch.
  - **Option C: defer** to 7.1 / an open-gaps entry. Not recommended: the gap is a consensus divergence, and this story owns I-07.
  - **Why A's FR9 exception is narrow** (elaborated 2026-10-18):
    - FR9's tentative rule protects a joining node from a *stray* chain-config block whose tight limit is not its chain's. In the pass that case cannot arise: the preload guard (`api.rs:2754-2776`) fails the pass with `ChainConfigMismatch` before any block is checked when the held content is not the candidate's own. So the value A enforces is exactly the value the lock commits moments later. The lock-time size check already relies on the same argument (`api.rs:2126-2131`: "the limit being enforced is the one this very candidate declares").
    - The A/B outcomes differ only in *which* block FR5 is charged when the candidate has several faults. A stops at the earliest block in forward order, which is FR5's "earliest offending block". B reports a cap offender only when the whole pass is otherwise clean, so a later FR6 fault wins first and the cap offender is found on the retry. The size check has the same property today.
    - In Ready (6.0), the 6.3 forward replay and a restart, the held configuration is the locked one, so A and B behave identically there.
  - **Retained-tree sweep (both options: not built).** The size sweep (`reevaluate_retained_blocks_against_lock`, `:4145`) also frees slots of off-candidate blocks. For the UTXO count it would cost one storage read per retained transaction block at the lock, because no count is cached. Such a block is harmless for correctness: it cannot become Active without passing the per-block step. Its slot is reclaimed by FR57 eviction / FR58 stale reclamation. Record this as a deliberate difference from `block_size_limit`.
  - **Cost.** A: one comparison per block. `max_block_utxo_output` is literal-only (config spec §4 ID 4, `L`), so the read resolves no program. B: a threaded `&mut Option<u32>`, a lock-site branch next to `:2134`, and a test of the lock-site path.

## Tasks / Subtasks

- [x] **Task 1: Baseline.** On `main` (`c81d6d1`) record `cargo test` and clippy. Create the branch `story-6-11-available-utxo-bits` off `main` in `moonblokz-blockchain` itself (no worktree).
- [x] **Task 2: Rename and invert (AC1).**
  - [x] 2.1 `git mv src/spent_bits.rs src/available_utxo.rs`; `lib.rs:39`. Rewrite the module doc: the bit meaning, and that "1 ⇒ output exists" lets the resolver and the tail classification decide from RAM.
  - [x] 2.2 `blocks.rs`: constant, field, accessors (`:68-77`, `:115-124`, `:150`, `:166`, `:289-317`, `:676-709`), the module doc `:5-6` and `:24-31` (the 5.4 setter rationale now says "set 0→1 on derivation, cleared on spend, reversed by FR5/FR23"), and the size test comment `:855`.
  - [x] 2.3 The `api.rs` mentions: the comment block `:684-693`, `BUILD_LIMITS` doc `:726-732`.
- [x] **Task 3: Pass and resolver (AC2, AC3).**
  - [x] 3.1 Block-wide output counter in `validate_and_derive_block`; set the bit for each UTXO output.
  - [x] 3.2 Resolver: bit check before the read, D2 reasons, post-read `None` → `StorageRead`, clear on success. Update its doc steps (they are numbered 1, 2, 3, 3, 4, 5 today; renumber).
  - [x] 3.3 Rewrite the pass-entry comment at `:2717-2730` for the new meaning.
- [x] **Task 4: Tail classification (AC4).** Drop the read, the storage parameter and the P3 branch; rewrite the doc (`snake_chain.rs:64-73`) and the `TailUnreadable` doc; update callers.
- [x] **Task 5: Tier-1 cap (AC5) and D3** as ratified.
- [x] **Task 6: Tests (AC6)** and the negative check.
- [x] **Task 7: Planning artifacts.**
  - [x] 7.1 `deferred-work.md:432` (no intake cap) → resolved by 6.11. Also update `:434`: the Ready-path rollback now has to restore input bits to 1 **and** clear output bits.
  - [x] 7.2 Story 6.0 Change Log entry. D1 precondition 4 ("Spent bit … the inverse is 'clear'") now reads: a spent input's bit was 1 and the inverse sets it back to 1; an output's bit was 0 and the inverse clears it. Do not rewrite 6.0's decisions, only log the delivered change.
  - [x] 7.3 `epics.md` Story 7.1 AC: the `utxo_unspent_bitfield` (`0 = unspent`, `1 = spent`) wording, the "unspent set is all bits `0`" wording, and the "bounded by `max_block_UTXO_output` at intake" sentence (delivered here). Change the AC text in place; the 6.11 note above it stays.
- [x] **Task 8: Knowledge base** (`moonblokz-info`, its own PR), per `moonblokz-info/AGENTS.md`. Do a three-perspective pass and a post-change review, and report them in the response. Normalize "spent bit" → "available-UTXO bit" everywhere it names the bitfield (terminology normalization is global):
  - [x] 8.1 ADR-016: the bit meaning. Add an amendment line citing DEC-132.
  - [x] 8.2 PRD FR34 (cache layout and bit meaning), FR9 Tier 1 (the UTXO-output cap, pre-lock bound), FR51 ("reading the block's bitfield"), and FR23/FR39/FR64 wording. Then the FR digest (`moonblokz-blockchain-prd-fr-index.md` FR34, FR39).
  - [x] 8.3 Architecture §4.2 module table (`:513`, `:565`), §5 `MAX_BLOCK_UTXO_OUTPUT` row (`:585`), §6.2 `BlockEntry` (`:616-633`), `:921`, `:952`, decisions row 7 (`:1004`).
  - [x] 8.4 Algorithm doc `:387`, `:658-660`, `:846`, `:891`.
  - [x] 8.5 Implementation doc `:110`, `:114`, `:221`, `:321`; concept doc `:304`, `:314` ("unset bits identify unspent" inverts).
  - [x] 8.6 Operating model: I-07 → built (6.11); I-27 → bit check before the read; the projection row `:189` ("Set on derivation, cleared on consumption"); pass step 3 `:210` wording. Then run `operating-model-built-check.py`.
  - [x] 8.7 Decision register: DEC-132 → `done (6.11)`. If D3 option A is ratified, add a DEC for the FR9 exception.
  - [x] 8.8 Configuration spec `:135`, `:347-357`, `:825`: "spent-bit width" → "available-UTXO bitfield width"; the identifiers stay (D1).
  - [x] 8.9 Glossary: add or adjust the bitfield term if one exists.
- [x] **Task 9: PRs.** Open a draft blockchain PR and a draft KB PR, cross-linked (`gh pr create --draft`).

### Review Findings

- [x] [Review][Patch] The lock-time `BlockTooLarge` rollback leaves the derived available-UTXO bits set: the pass returned `Ok`, so its abort-path clear never ran, and `recover_from_failed_pass` deliberately does not sweep. Survivors then advertise phantom spendable outputs and a phantom FR51 obligation. Clear the bits before the recovery, as the abandoned-commit branch does [moonblokz-blockchain/src/api.rs:2145]
- [x] [Review][Patch] `UTXO_BITFIELD_WIDTH` has no compile-time guard that `AVAILABLE_UTXO_BYTES * 8` fits a `u16` (the `MAX_BLOCK_SIZE` guard two lines above sets the pattern) [moonblokz-blockchain/src/api.rs:454]
- [x] [Review][Patch] Stale comment and blanket `#[allow(dead_code)]` on `BlockEntry`: "No caller reads `head_ref_count`/`available_utxo` yet" is false now [moonblokz-blockchain/src/blocks.rs:113]
- [x] [Review][Patch] Missing end-to-end and boundary tests: no test asserts bits `0..N` = 1 after a mint-only pass (AC6.1); no test checks that real derivation drives `classify_tail_drop` to `Utxo` and back to `None` after the spends; the FR6 cap is never tested exactly at the cap [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] The side-branch test checks bit 0 only; AC6.2 asks for the whole bitfield (`has_available_utxo == Some(false)`) [moonblokz-blockchain/src/api.rs utxo_output_on_a_side_branch_is_not_resolvable]
- [x] [Review][Patch] The tentative half of `tier1_utxo_output_cap_is_the_locked_value_only` does not prove that the tentative configuration really declares cap 1; assert `max_utxo_outputs() == 1` before the admit [moonblokz-blockchain/src/api.rs tier1_utxo_output_cap_is_the_locked_value_only]
- [x] [Review][Patch] `epics.md` forward text still uses the old names: Epic 7 ARs (`spent_bits.rs`, `:1520`) and Epic 9 scope discipline ("ADR-016 spent-bit vector", `:1899`); the Completion Note claiming full normalization was inaccurate [_bmad-output/planning-artifacts/epics.md:1520]
- [x] [Review][Patch] The PRD's DEC-129 Provenance line still says "no spent bit", while the register row now says "no UTXO bit checked or cleared" [moonblokz-info/moonblokz-blockchain-prd.md:21]
- [x] [Review][Patch] Architecture §6.2 bullet lost its terminating period [moonblokz-info/moonblokz-blockchain-architecture.md:626]
- [x] [Review][Patch] The DEC-133 exception is restated in PRD FR34 in addition to FR6, its home (and FR9's exemption list); FR34 should refer to FR6 instead of restating it [moonblokz-info/moonblokz-blockchain-prd.md FR34]
- [x] [Review][Defer] The fail-safe direction flipped: a block that becomes on-active-chain without passing the FR6 per-block step has all bits 0, so its spends are `UtxoUnavailable` (deleting evidence) and its tail obligation is `None`. Today every such path goes through the step (FR3 pass); Story 6.0 (Ready extension) and 6.3 (forward replay) must keep "no block becomes Active without the step" as an invariant, and the test helper `extend_active_head` bypasses it [moonblokz-blockchain/src/snake_chain.rs:83] — deferred to 6.0/6.3
- [x] [Review][Defer] `fr5_working_set_is_clean_after_recovery`'s UTXO rollback asserts are vacuous (neither block has UTXO outputs) [moonblokz-blockchain/src/api.rs:7419] — deferred, pre-existing (D42); abort rollback is now covered by `utxo_double_spend_across_blocks_is_unavailable` and the D3 test
- [x] [Review][Defer] A "storage and RAM disagree" `StorageRead` still deletes the candidate head through the FR5 fallback [moonblokz-blockchain/src/api.rs:3194] — deferred, pre-existing (DEC-037, Story 6.0)

### Negative check (record the result in the Completion Notes)
Make each deliberate break, confirm a test fails, then revert it:
- reset the output counter per transaction;
- skip setting output bits;
- do the bit check after the read (the zero-read test must fail);
- keep the old `spent_bit == Some(false)` meaning anywhere;
- make `classify_tail_drop` ignore the bits;
- disable the Tier-1 cap;
- enforce the declared (not the enforceable) cap at Tier 1, which must fail the tentative test;
- the D3 break that matches the ratified option.

## What does not exist (do not assume it)

- **No per-block UTXO-output count is cached.** `BlockEntry` has no spare field (`flags` bits 5-7 are free, but 3 bits cannot hold a count). D3 option B threads a pass-local flag rather than adding state.
- **No Ready-path forward extension yet** (Story 6.0). AC2 changes only the shared per-block step, and 6.0 builds on it.
- **No chain-switch bit recompute** (6.3). Its inverse is the AC2 effect run backwards.
- **No UTXO-input signatures** (7.1, I-21). The address returned by the resolver is still unused (`_address`).
- **No carry-forward content check** (9.5). A zero-input complex transaction's outputs get bits like any other.
- **The pre-lock 256 bound cannot fire at the default build** (~48 outputs fit in `MAX_BLOCK_SIZE`). Test it at the `tier1_gate` unit level with an explicit small `max_utxo_outputs` (AC6.6). Do not build an oversized block.

## Dev Notes

### Existing code to reuse
- `enforceable_block_size_limit` (`api.rs:4456`) as the template for `enforceable_max_utxo_outputs`; `ChainConfiguration::max_utxo_outputs()` (`moonblokz-configuration/src/lib.rs:1035`) for the value.
- `utxo_tx`, `utxo_test_chain`, `utxo_mint_block` (`api.rs:10333-10390`): the 6.8 UTXO harness.
- `FailingReadStorage` (`:10742`) counts read attempts on one slot, for the zero-read tests.
- `locked_chain_config(&crypto, BUILD_LIMITS)` and the tentative test at `:8808`.
- `snake_chain.rs` tests: `place`, `complex_block(n)` (`:223`), `blocks()`, `storage()`, `node_info()`.

### Pitfalls the earlier reviews kept finding (Epic 5 retro §3 item 5)
- **Per-transaction index.** The stream position is block-wide.
- **A local fault charged as `Invalid`.** This covers the post-read `None` (D2).
- **Vacuous tests.** A "no read" test needs a backend that would fail or count the read; plain `MemoryBackend` proves nothing.
- **Inverted-meaning leftovers.** Every `== Some(false)` / `Some(true)` on the old accessor flips. Grep for the old names until nothing is left.

### Memory and binary size (system-constraints §0)
- **No new persistent state.** The bitfield stays 32 B and `BlockEntry` stays 76 B.
- **Net code shrinks.** `classify_tail_drop` loses a storage read, a payload walk and its generic.
- **Tier-1 cost.** One counter in an existing loop.

### Project Structure Notes
- **Code:** `moonblokz-blockchain/src/{lib.rs, blocks.rs, available_utxo.rs (renamed), api.rs, snake_chain.rs, staged_validation.rs}`.
- **KB:** `moonblokz-info` (own PR). `prd.md` and `architecture.md` in `_bmad-output/planning-artifacts` are symlinks into it (DEC-116); edit them there.

### References
- [Source: moonblokz-info/moonblokz-decision-register.md → DEC-132, DEC-131, DEC-129, DEC-015, DEC-108]
- [Source: _bmad-output/planning-artifacts/epics.md → Story 6.11 (`:1478`), Story 7.1 note (`:1524`)]
- [Source: moonblokz-info/blockchain-adrs/ADR-016-sequence-indexed-utxo-input-model.md]
- [Source: moonblokz-info/moonblokz-blockchain-prd.md → FR9 Tier 1, FR34, FR48, FR51]
- [Source: moonblokz-info/moonblokz-blockchain-operating-model.md → I-07 (`:105`), I-27 (`:145`), projection row (`:189`), pass step 3 (`:210`)]
- [Source: moonblokz-info/moonblokz-configuration-specification.md → §4 ID 4 (`:135`), §6 check 1 (`:357`)]
- [Source: _bmad-output/implementation-artifacts/6-8-adr-016-sequence-indexed-utxo-input-wire-format-resolution.md → resolver, review findings, DEC-131 note]
- [Source: _bmad-output/implementation-artifacts/6-0-ready-state-active-head-forward-extension.md → D1 precondition 4]
- [Source: _bmad-output/implementation-artifacts/deferred-work.md → `:432`, `:434`]

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (claude-opus-5-5)
### Debug Log References

- The first scripted doc rewrite of `blocks.rs` failed its exact-match assertions because the initial perl rename had already changed `set_spent_bit` inside the doc text; the replacement strings were rebased on the renamed text.
- Mutation checks ran on a backup copy restored with `cp`, not `git checkout`, so they could not revert uncommitted work (the 6.8 lesson).

### Completion Notes List

- Ultimate context engine analysis completed - comprehensive developer guide created.
- **Baseline:** blockchain `c81d6d1`: 264 tests, clippy 0.
- **After:** 270 tests (+6). `cargo build --release`, `cargo clippy --all-targets` (0), `cargo fmt --check` and `cargo tree -e normal | grep -iE 'embassy|alloc'` (empty) are all clean. Miri: `init_` 6 passed, `blocks::` 23 passed. `moonblokz-configuration` and `moonblokz-mempool` still build.
- **AC1 / D1:** `available_utxo.rs`, `AVAILABLE_UTXO_BYTES`, `BlockEntry.available_utxo`, `utxo_available` / `set_utxo_available` / `clear_available_utxo`, and the new `has_available_utxo`. An out-of-range read returns `false`. `BlockEntry` stays 76 B. The stale "Story 5.8 resolves this" paragraph on the constant was corrected (5.8 only settled ownership).
- **AC2:** a block-wide `utxo_position` counter in the FR6 step sets each UTXO output's bit after the transaction's inputs. The spend clears the bit.
- **AC3 / D2:** the bit is checked before the read and gives `UtxoUnavailable` (it replaces `UtxoAlreadySpent`). A post-read `None` is `StorageRead`. `UtxoUnresolvable` keeps causality, `W` and ancestry. The `UtxoSpendError::StorageRead` doc was extended.
- **AC4:** `classify_tail_drop(blocks, node_info, tail_idx)` takes no storage and has no `S` generic. The P3 branch is removed. `TailUnreadable` now means an empty slot only.
- **AC5:**
  - `tier1_gate(.., block_size_limit, max_utxo_outputs, ..)`, with `Tier1Failure::TooManyUtxoOutputs`. The count is block-wide and comes from `tier1_complex_tx`.
  - `enforceable_max_utxo_outputs()` returns the locked value, or `UTXO_BITFIELD_WIDTH` (256) before the lock. The new `const UTXO_BITFIELD_WIDTH` also feeds `BUILD_LIMITS`.
- **D3 (option A, DEC-133):** `held_max_utxo_outputs()` in the FR6 step returns `ValidationReason::TooManyUtxoOutputs`. There is no retained-tree sweep.
- **AC6 tests:**
  - adapted 6.8 tests: `utxo_spend_clears_the_bit_and_credits_the_amount`, `utxo_double_spend_across_blocks_is_unavailable`, `utxo_out_of_bounds_index_is_unavailable`, the side-branch test (now `UtxoUnavailable`), `utxo_output_index_spans_the_whole_block` (bits 0–3), `utxo_double_spend_within_one_block_is_unavailable`;
  - new: `utxo_unavailable_output_is_rejected_without_a_read` (counting `FailingReadStorage`, extracted into the `failing_read_utxo_chain` helper), `utxo_bit_without_its_output_is_a_local_fault`, `tier1_utxo_output_cap_is_the_locked_value_only` (tentative vs locked, exactly-the-cap admitted), `fr3_pass_enforces_the_candidates_declared_utxo_output_cap` (D3), `staged_validation::tier1_caps_utxo_outputs_across_the_whole_block`, `blocks::available_utxo_bit_out_of_range_is_never_available`;
  - rewritten `snake_chain` classification tests.
- **Negative check:** 10 breaks, each caught by a test:
  - per-transaction counter;
  - no output bits set;
  - bit check moved after the read;
  - spend sets the bit (old meaning);
  - classifier ignores the bits;
  - no Tier-1 cap;
  - Tier 1 uses the declared value;
  - pass uses the enforceable value;
  - post-read `None` treated as `Invalid`;
  - an out-of-range bit reads as available. This one was first missed, because a `u8` index cannot reach it from the resolver; the `blocks::` test was added for it.
- **Task 7:** `deferred-work.md` `:432` is resolved, and `:434` is updated to the two-direction rollback. A 6.0 Change Log entry was added. In `epics.md`, Story 7.1/7.2 and the Epic 7/9/10/11 forward text were normalized to the new bit meaning and name. The ACs of completed stories (Epics 1–5, 6.8, 9.1) were left as the historical record.
- **Task 8 (KB, moonblokz-info `2541687`):**
  - ADR-016 amendment; ADR-013 and the ADR index;
  - PRD Provenance, FR3, FR6, FR9, FR34, FR35, FR39, FR51 (and wording elsewhere), FR digests;
  - architecture, algorithm, implementation and concept docs;
  - operating model: I-07 built (6.11), I-27, the projection row; the check script reports 0 findings;
  - configuration spec, system constraints;
  - decision register: DEC-132 done, new DEC-133, the DEC-015 exception list;
  - glossary entry and index.
  - The PRD's logical field `utxo_unspent_bitfield` is now `available_utxo`. The capacity names `UTXO_UNSPENT_BITS` / `BuildLimits::utxo_unspent_bits` are kept.
- **PRs:** blockchain #24 and moonblokz-info #27 (draft, cross-linked, merge together).
- **Code review (2026-10-18):** three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor) produced 0 decisions, 10 patches, 3 deferred and 11 dismissed findings. All 10 patches were applied: blockchain `6f59ac5`, KB `d3f230b`, and in `epics.md` the forward-text normalization of `:1520` and `:1899`.
  - The main fix: the lock-time `BlockTooLarge` rollback now clears the derived bits. Its regression test fails when the clear is removed.
  - Gates after review: 273 tests; clippy 0; fmt, release and dep-tree clean; Miri `init_` 6 and `blocks::` 23; operating-model check 0 findings.
  - Correction to an earlier note: the first `epics.md` pass missed `:1520` and `:1899`.
  - AC6.3: the "zero reads" test counts one read by the FR3 segment walk itself and checks that the resolver adds none.

### File List

- moonblokz-blockchain/src/available_utxo.rs (renamed from src/spent_bits.rs)
- moonblokz-blockchain/src/lib.rs
- moonblokz-blockchain/src/blocks.rs
- moonblokz-blockchain/src/api.rs
- moonblokz-blockchain/src/snake_chain.rs
- moonblokz-blockchain/src/staged_validation.rs
- moonblokz-info/blockchain-adrs/ADR-016-sequence-indexed-utxo-input-model.md
- moonblokz-info/blockchain-adrs/ADR-013-bounded-utxo-retention-requires-an-explicit-preservation-strategy.md
- moonblokz-info/blockchain-adrs/ADR-INDEX.md
- moonblokz-info/moonblokz-blockchain-prd.md
- moonblokz-info/moonblokz-blockchain-prd-fr-index.md
- moonblokz-info/moonblokz-blockchain-architecture.md
- moonblokz-info/moonblokz-blockchain-algorythm.md
- moonblokz-info/moonblokz-blockchain-implementation.md
- moonblokz-info/moonblokz-blockchain-concept.md
- moonblokz-info/moonblokz-blockchain-operating-model.md
- moonblokz-info/moonblokz-configuration-specification.md
- moonblokz-info/moonblokz-system-constraints.md
- moonblokz-info/moonblokz-decision-register.md
- moonblokz-info/moonblokz-glossary.md
- moonblokz-info/moonblokz-index.md
- _bmad-output/planning-artifacts/epics.md
- _bmad-output/implementation-artifacts/deferred-work.md
- _bmad-output/implementation-artifacts/6-0-ready-state-active-head-forward-extension.md
- _bmad-output/implementation-artifacts/6-11-available-utxo-bitfield-tier1-utxo-output-cap.md
- _bmad-output/implementation-artifacts/sprint-status.yaml

## Change Log

- 2026-10-18: Story created (create-story). D1–D3 proposed and awaiting ratification.
- 2026-10-18: D1 and D2 ratified; D3 elaborated (preload-guard argument, A/B outcome difference, no retained sweep), still awaiting ratification.
- 2026-10-18: D3 ratified: option A (per-block check against the held configuration's declared cap; DEC entry for the FR9 exception).
- 2026-10-18: Implemented (dev-story): code, tests, planning artifacts and KB; status → review. PRs: blockchain #24, moonblokz-info #27.
- 2026-10-18: Code review: 10 patches applied (blockchain `6f59ac5`, KB `d3f230b`), 3 deferred; status → done.
