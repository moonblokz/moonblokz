# Story 7.1: Complex-Transaction Input Signatures & FR34 Projection Audit (FR34, FR6, FR9; DEC-196, DEC-303)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **All decisions are RATIFIED (Project Lead, 2026-11-26): D1 (b), D2–D6 (a).** D1 departs from the recommendation: DEC-308 stands for every complex transaction, and the FR51 tail-drop UTXO obligation is decided by reading the dropping block's amounts — there is no obligation when every unspent output is at most the custodian fee — which this story builds (AC4b). Register numbers on ratification: D1 → DEC-330, D2 → DEC-331, D3 → DEC-332, D4 → DEC-333, D5 → DEC-334, D6 → DEC-335. Dev-story starts with the KB PR that records them (Task 0).
>
> **Baselines (2026-11-26, `main`):**
>
> | Repository | `main` |
> |---|---|
> | `moonblokz-blockchain` | `53f25ec` |
> | `moonblokz-chain-types` | `5a7d4d7` |
> | `moonblokz-configuration` | `e723f76` |
> | `moonblokz-crypto-lib` | `9f6a3d3` |
> | `moonblokz-mempool` | `b121a73` (untouched) |
> | `moonblokz-node-runtime` | `01a1e0b` |
> | `moonblokz-node-rp2040` | `7fd1c1b` |
> | `moonblokz-info` | `4113cfd`; the Epic 7 decisions DEC-303..329 are on PR #94 (`epic-7-reconciliation`), which must merge before this story's KB PR |
>
> - Next free register numbers (on the #94 branch): **DEC-330**, **O-049**.
> - Footprint baseline (Story 12.2 final, DEC-300): node peaks 29 584 / 45 928 / 57 904 B, margins 3 649 / 4 499 / 2 857 B, `MAX_NODES` 1 000 / 258 / 211 (schnorr / `bls-min-sig` / `bls-min-pk`).

## Story

As a blockchain-module developer,
I want every input of a complex transaction to be verified against its own key over the DEC-196 preimage, the available-UTXO bitfield sized by a `Blockchain` const generic in bytes, and the FR34 projection set audited against the code,
so that no complex transaction can debit a balance or spend an output without its owner's signature, and the per-block UTXO capacity costs only the RAM the chain actually uses.

## Context

The Epic 7 reconciliation (DEC-303) found that the FR34 projections and the block-navigation-and-UTXO cache this story was written to build already exist: `node_info.rs`, the vote engine, `BlockEntry` with its available-UTXO bitfield, the shared per-block step and its inverse. What does **not** exist:

- **Input signatures.** `apply_complex` debits balance inputs without any signature check, and the address `resolve_and_spend_utxo` returns for a UTXO input is discarded (I-21 "partial"). Anyone can spend anyone's UTXO or debit anyone's balance inside a complex transaction today.
- **DEC-318.** The `MAX_BLOCK_UTXO_OUTPUT` const generic is threaded through every impl but read nowhere; the bitfield is a fixed 32 B. DEC-318 makes the byte count itself the generic, defaulting to 4 B (32 outputs), and lowers the chain default of `max_block_utxo_output` (ID 4) from 255 to 32: `BlockEntry` 80 → 52 B, −16 800 B static RAM at 600 slots.
- **DEC-308.** No rule refuses a complex transaction without outputs (I-55). Enforcing it would strand a tail whose every unspent output is at most the custodian fee (its exact carry-forward is empty), so the tail-drop obligation now reads the dropping block (D1).

## Acceptance Criteria

**AC1 — The DEC-196 preimage lives in chain-types (D2).**
- `ComplexTransactionView` gains a method that writes the signing preimage into a caller buffer and returns it: the transaction's full serialized bytes (type, `vote`, counts, every input, every output) with **every input's signature field set to zero**. Nothing else is zeroed (a complex transaction has no transaction-level signature) and nothing is prepended (domain separation is by message form, type byte 3; DEC-248, DEC-272).
- The builder gains a way to put a signature into input `i` after the transaction is complete (e.g. `ComplexTransaction::set_input_signature(i, &sig)`), so a signer computes the preimage from the finished transaction, signs it, and fills each input. The existing `add_utxo_input(.., &sig)` / `add_balance_input(.., &sig)` keep their signatures, so mempool, `staged_validation` and `snake_chain` tests compile unchanged.
- A round-trip test per scheme: build → preimage → sign every input with its own key → `TransactionView::from_bytes` → preimage from the view equals the builder's, and verifies. Mirrors DEC-272's `BlockView::signing_preimage` pattern (one definition for signer and verifier).
- The buffer bound is `MAX_TRANSACTION_SIZE` (1 892 / 1 908 / 1 860 B on the 2016 tier); the method refuses (returns `None`) a buffer that is too small rather than panicking.
- The Schnorr-only sizes in the input/output view doc comments ("78 / 88 / 40 bytes") are restated per scheme or as formulas (`15 + SIGNATURE_SIZE`, `25 + SIGNATURE_SIZE`, `9 + PUBLIC_KEY_SIZE`).

**AC2 — Every input signature is verified in the shared per-block step (Tier 3; FR3 pass, head extension, switch replay).**
- **UTXO input:** against the address the resolver returns for the referenced output (DEC-253: the raw key).
- **Balance input:** against the `initializer`'s registered key, `node_info.public_key_of(initializer)`; node 0 resolves to `node_zero_public_key` (as `verify_tx_signature` does).
- **Gates, matching the transfer / registration checks:**
  - the bit-6 `signatures_accepted(idx)` skip (DEC-259) skips input-signature verification only — resolution, the bit check, the amount check and the spend still run;
  - a balance input whose initializer is unseeded in an incomplete (window-anchored) pass is trusted, as for a transfer (`is_seeded`);
  - a trusted below-anchor UTXO input (`Ok(None)` from the resolver, DEC-129) has no address; its signature is trusted like its amount (D4).
- **Failure** is exact evidence: a new `ValidationReason` (e.g. `InputSignatureInvalid`), FR5 inside the FR3 pass, deletion with descendants in Ready — the same routes as every other Tier-3 failure of the step.
- **Never in `tier2_check`.** A side block's input signatures are verified when the switch's forward walk replays it through `apply_stored_child` → `derive_block` (DEC-259's "Tier-3 sites only").
- Complex transactions cannot occur in block #0 (genesis shape), so no genesis exemption is needed.

**AC3 — Resolve, verify, then spend (D3).**
- `resolve_and_spend_utxo` is split so the available-UTXO bit is cleared only **after** the input's signature verified: resolve (causality, distance, ancestor, bit, one read, amount) → verify → spend. A failed verification leaves the bit set and nothing of the input applied, so `invert_complex` stays exact (6.0 D1: nothing remains applied on failure). A test pins this: a block whose second input carries a bad signature leaves the projections, bits included, byte-identical to before (`assert_same_state`).
- The resolve half is usable without spending, as Story 7.3's FR14 intake will need.
- **Frames (DEC-136):** the verification holds its block-sized preimage buffer in its own `#[inline(never)]` frame, a **sibling** of `utxo_output_of`'s read frame — never nested in it, never merged into `derive_block` / `apply_complex`. The resolver returns the address by value. The preimage is rebuilt for each input (one ~1.9 KB copy is negligible next to a 209 ms Schnorr or ~12 s BLS verification); no preimage stays live across a resolver read.
- **No new block read.** The UTXO key comes from the existing single read; the balance key from RAM; the preimage from the block view already in the caller's buffer. (So DEC-320's "keep `IntegrityFailure` distinct at new read sites" has nothing to act on; if a dev adds a read anyway, it matches `StorageError::IntegrityFailure` separately instead of going through `view_retained`'s `.ok()`.)
- The verifier is a per-transaction `pub(crate)` seam taking the transaction view and the resolved key per input, so Story 7.3 can call it at intake and Story 7.4 can compose a per-entry skip on top of the bit-6 skip.

**AC4 — A complex transaction needs an output (DEC-308; I-55).**
- In `staged_validation.rs` `tier1_complex_tx`: a complex transaction with no output — with or without inputs, the zero-input carry-forward included — is refused with a new crate-private `Tier1Failure` variant (the caller sees `RejectReason::InvalidEvidence`). Place it **after** the `AmountOverflow` check, so `utxo_value_overflow_is_invalid`'s expectations stay meaningful. This closes the 7-byte transaction (deferred-work, 6.15).
- Factor the predicate as a small `pub(crate)` function on the complex view, for Story 7.3's intake.
- Fixtures that build zero-output complex transactions gain an output (e.g. a 0-amount balance output): `tests/utxo.rs` `spend_verdict` and `utxo_value_overflow_is_invalid`'s `first` / `second` variants. The chain-types test `valid_empty_complex` stays (the rule is Tier 1, not the parse).

**AC4b — The FR51 obligation reads the dropping block (D1 (b); DEC-330).**
- A tail-drop UTXO obligation exists only when some still-unspent output of the dropping block has an amount **above** the custodian fee (ID 23), so its carry-forward has at least one output. When every unspent output is at most the fee, there is no UTXO obligation: the block drops with no carry-forward, and its outputs are discarded as FR51 already discards each one at most the fee (DEC-196(d)).
- `snake_chain::classify_tail_drop` returns `Utxo` only in that case. Its bitfield test stays the cheap pre-filter: no set bit → no read. With a set bit it reads the dropping block once and compares each set output's amount with the custodian fee, which therefore becomes an input of the classification — one function for every caller: the Ready head extension (`api/forward.rs`), the FR3 pass (`api/acquisition.rs`), FR12 support eligibility (`api/support.rs`, DEC-240), and the window bookkeeping (`api/window.rs`); Stories 8.3 / 9.5 reuse it on the creator side.
- **First check whether an existing read covers it.** The tail advance already reads the dropping block for the active-set counter's creator (DEC-213); if that read is on the same path, take the amounts from it instead of adding a read. Otherwise the new read runs in its own `#[inline(never)]` frame (DEC-136), and it is a new read site under DEC-320: it keeps `StorageError::IntegrityFailure` distinct from `BackendIo` (not through `view_retained`'s `.ok()`). A failed read stays the local failure `TailUnreadable` (→ `Extension::Local`), never evidence.
- **The fee** is the custodian fee resolved where the binding is judged — the extension's pre-state. Where a computed value's chain-info read declines (a window-anchored pass's intermediate positions, specification §4.6 rule 5; DEC-305), the classification is not evaluated against a fall-through value: the binding check is skipped there, trusting the block as the pre-seed zone does.
- **Tests:** a tail whose only unspent output equals the fee drops without a carry-forward on the Ready extension, in the FR3 pass and at a switch replay; a tail with one output above the fee still requires the zero-input carry-forward (`TailBinding::Invalid` without it); an `IntegrityFailure` on the dropping block's read is `Local`; the bitfield-only case (no set bit) performs no read (counted, or by a storage stub that fails every read).

**AC5 — `AVAILABLE_UTXO_BYTES` is the const generic (DEC-318).**
- `Blockchain`'s `MAX_BLOCK_UTXO_OUTPUT` generic is replaced by `AVAILABLE_UTXO_BYTES` (same position). `BlockEntry<const B: usize>` holds `available_utxo: [u8; B]`; `BlockTable<const MAX_BLOCKS: usize, const B: usize>`. The module constant `blocks::AVAILABLE_UTXO_BYTES` and `api/mod.rs`'s `UTXO_BITFIELD_WIDTH` constant go.
- The capacity `AVAILABLE_UTXO_BYTES * 8` is an associated const of the generic impl, read by `BUILD_LIMITS.utxo_unspent_bits`, `held_max_utxo_outputs` / `enforceable_max_utxo_outputs`, `undo_committed_block`'s bit loop and the `BlockEntry` bit accessors.
- Compile-time asserts in the generic impl (beside `limits_are_expressible`): `1 ≤ B` and `B * 8 ≤ u16::MAX`.
- `block_entry_size_is_within_budget` asserts `size_of::<BlockEntry<B>>() == (48 + B).next_multiple_of(4)` — 52 at 4, 80 at 32 — and the doc comments citing 80 B / ~45.6 KB / "fixes the field at 32 bytes" (`blocks.rs`, `api/genesis.rs`, `api/mod.rs`) are updated.
- **Callers renamed, value 4 (production):** node-runtime `run` and its helpers; node-runtime `tests.rs` (`MAX_BLOCK_UTXO_OUTPUT = 16` → `AVAILABLE_UTXO_BYTES = 4`); node-rp2040 `main.rs` (`MAX_BLOCK_UTXO_OUTPUT = 256` → `AVAILABLE_UTXO_BYTES = 4`); the footprint probe's positional `256` in `tools/footprint/probe/src/main.rs` (else `footprint.py` reports "pool overhead implausible"). The blockchain's own test instantiations (`TestChain`, `W6Chain`, `Chain16`, `new_chain`, and the inline positional `16`s in `intake.rs`, `tests/genesis.rs`, `tests/restart.rs`, `tests/utxo.rs`) use 4.
- `chain_heads.rs`, `snake_chain.rs`, `api/fact.rs` (`CreditDrop`, `credit_drop`, `fact_creator` and the `credit_drop::<…>` turbofishes) take the new `BlockTable` parameter.
- **Configuration (same PR set, merged first or together):** ID 4 `max_block_utxo_output` default 255 → 32 (`spec_of(parameter::MAX_BLOCK_UTXO_OUTPUT, 2, false, 32)`; the wire identifier keeps its name); `empty_override_set_resolves_every_default` and `an_absent_capacity_parameter_is_measured_by_its_default` follow (255 → 32, 254 → 31); `config-encoder`'s `REFERENCE_BUILD_LIMITS.utxo_unspent_bits` 256 → 32; the `limits_are_expressible` doc example. Order matters: every test and hardware genesis content omits ID 4, so a build with `B < 32` against a 255 default refuses every chain.
- `tests/chain_config.rs` (`max_utxo_outputs() == 255` → 32); the width-generic loops in `tests/fact.rs`, `tests/proposer.rs`, `tests/switch.rs` read the new associated const; `utxo_out_of_bounds_index_is_unavailable` adds the boundary index `B * 8` and drops its "256-bit bitfield" comment.
- Miri `init_` passes (the `unsafe` in-place `init` writes `BlockTable` / `BlockEntry`).

**AC6 — The fixtures sign with real keys.**
- A test signing helper builds complex transactions whose inputs carry real DEC-196 signatures (seeded test nodes use the `[1u8; 32]` key; node 0 likewise) and whose UTXO outputs pay to real public keys of known signers, under every scheme. `utxo_tx` / `utxo_tx_vote`, `faulty_utxo_genesis`'s node-0 mint, `utxo_mint_block` and the `side_spend` / `utxo_side_fixture` / `utxo_test_chain` paths move to it. About 38 tests (`utxo.rs` 20, `forward.rs` 12, `switch.rs` 5, `evidence.rs` 1) depend on it; all pass again.
- The `TX_SIGNATURE_VERIFICATIONS` counter (`evidence.rs` tests) counts input verifications too, and its pinned counts are updated with a note.
- **Negative tests**, one mutation of a passing fixture each, asserting the exact `ValidationReason`, under all three schemes:
  - a UTXO input signed by a key other than the output's address;
  - a balance input signed by a key other than the initializer's;
  - a valid signature from another transaction (mutating `vote` or any output after signing breaks every input);
  - a zeroed signature;
  - on the Ready head extension, in the FR3 pass, and at a switch's forward replay of a side block (and **not** at `tier2_check`: a side block with a bad input signature is admitted at Tier 2 and refused at the replay).
- **Positive tests:** a trusted below-anchor input in a window-anchored pass is accepted without a key; a restore over bit-6-accepted blocks performs **zero** input verifications (counted); an unseeded balance initializer in an incomplete pass is trusted.

**AC7 — FR34 projection audit (verification only; DEC-303).** Each of the epics' original ACs 1–6 is checked against the code and the outcome recorded in the Completion Notes: the six projections exist (with `seed_source_idx` as the FR34-permitted representation of projection 6); `BlockEntry` is the cache, `NONE_REF` the parent sentinel; the build-limit check on ID 4 (5.7 / 5.8); no live UTXO set; FR24 (no mixed state across the synchronous `&mut` API); NFR5 (`assert_same_state` covers the new state). Stale module docs are fixed: `node_info.rs` ("~44 KB / ~108 KB"; "the FR34 surface and the cache are added by Story 7.1"), `blocks.rs` (~45.6 KB).

**AC8 — Measurements (deferred-work 448 / 743, D60; DEC-300, DEC-318).**
- Before (on `main`) and after, per scheme, in the **same checkout path** (`footprint.py --base` shifts by build path): `footprint.py --scheme S --json` (node peak, `blockchain_task::POOL`, flash, margins, `max_nodes_fit`) and the probe roots `receive_block` (the continuation path: `apply_stored_child` 2 KB + `utxo_output_of` 2 KB + the new verification frame) and `initialize_from_storage` (the FR3 restore path, which carries the `bls-min-sig` node peak today).
- Expected: static RAM −16 800 B (DEC-318) in both the probe `SLOT` and the node pool; the node-ELF peak grows by the verification frame plus the scheme's verify depth.
- **All three schemes must still pass the gate** (`stack ≥ 1.25 × peak`, non-negative margin). The implied peak headroom is about 2 919 / 3 599 / 2 285 B. If a scheme fails, **stop and report** to the Project Lead with the numbers; the DEC-318 RAM gain stays headroom under DEC-300 unless the Project Lead re-fits a profile.
- Record the figures in the Completion Notes and `story-7-1-review.footprint.json`; update architecture §6.2 / §7 and system constraints with the measured `BlockTable` figure.

**AC9 — Knowledge base (one `moonblokz-info` PR, Task 0 first; updated with built figures at the end).**
- Register rows DEC-330..335 (D1–D6); DEC-132's no-read clause marked *superseded by DEC-330*; DEC-308 cross-references DEC-330; DEC-129 gains the trusted-signature sentence (D4); DEC-253's reasoning gains D6's accepted-burn note.
- PRD: FR9's Tier-3 transaction list names the UTXO-input signature against the referenced output's address (today it names only the balance-input initializer signature); FR51: the obligation exists only when some unspent output exceeds the custodian fee, decided by reading the dropping block when its bitfield has a set bit (D1, DEC-330; replaces "decided from the bitfield alone, with no block read"), and FR9 / FR48's binding text follows; Provenance bullet. Algorithm 12 (the tail-drop decision) follows.
- Algorithm doc: Algorithm 13's "every input signature is valid for its scope" → the single DEC-196 preimage for every input.
- Operating model: I-21 → built (7.1) for balance and UTXO inputs; I-55 → built (7.1); I-30 / I-34 (the binding and the carry-forward) → the obligation reads the dropping block (DEC-330); the block-navigation row's 52 B figure from "planned" to built; §7.2 step 3. Run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` after setting the story `done`; no finding may name 7.1.

**AC10 — Gates.** Per scheme S ∈ {`schnorr`, `bls-min-sig`, `bls-min-pk`}, under `bash -c` (zsh does not split flag variables):
- `moonblokz-blockchain`: `cargo test --lib --no-default-features --features S,block-size-2016`; `cargo clippy --all-targets --no-default-features --features S,block-size-2016 -- -D warnings` (baseline 0); `cargo +nightly miri test init_`; `cargo tree -e normal | grep -iE 'embassy|alloc'` empty.
- `moonblokz-chain-types`, `moonblokz-configuration` (plus `cargo test -p moonblokz-config-encoder --no-default-features --features S`), `moonblokz-node-runtime` (tests, and `cargo build --release --target thumbv6m-none-eabi --no-default-features --features S,block-size-2016`): the same test and clippy commands.
- `moonblokz-node-rp2040`: release build and clippy (with `MOONBLOKZ_NODE_ZERO_PUBLIC_KEY` / `MOONBLOKZ_GENESIS_CHAIN_CONFIG` set to absolute paths), and `footprint.py --scheme S` exits 0.
- `cargo fmt --check` in every touched repository.

## Decisions

**§0.1 (DEC-139) checks:**
- **Ratified principles touched:** DEC-196 (the preimage), DEC-129 (trusted below-anchor history), DEC-136 (block-sized buffers in their own frame), DEC-259 (bit-6 skip, Tier-3 sites only), DEC-308, DEC-318, DEC-253, FR51 / DEC-132 (the carry-forward obligation decided from the bitfield, no read), 6.0 D1 (nothing remains applied on failure), FR5 / FR16 (local failures are never evidence).
- **Incremental mechanism kept:** the shared per-block step and its inverse; nothing is re-derived.
- **New state:** none (no flag, no cache; `BlockEntry` shrinks). D1 (b) adds a block read to the tail-drop classification only when the dropping block has a set bit, unless an existing tail read covers it.

**D1 — DEC-308 against FR51's empty carry-forward (RATIFIED: (b); DEC-330).**
- **The conflict.** FR51 decided a tail-drop UTXO obligation from the bitfield alone (DEC-132: no read), and carries an output only when its amount exceeds the custodian fee (DEC-196(d)). When every unspent output of the dropping block is at most the fee, the exact carry-forward is a zero-input, **zero-output** complex transaction. DEC-308 ("a complex transaction with no output is invalid") makes it invalid, and `tail_drop_binding` requires a zero-input complex transaction for the obligation — such a tail could never drop: a liveness hole. The 7-byte transaction the Project Lead raised (deferred-work, 6.15) is exactly this shape.
- **(b, ratified)** The obligation is decided by reading the dropping block's amounts: no obligation when every unspent output is at most the fee (AC4b). DEC-308 stands unchanged for every complex transaction, so an empty transaction is never valid. DEC-132's "the tail-drop UTXO obligation needs no read" clause is superseded; the bitfield stays the pre-filter (no set bit, no read).
- **(a, rejected)** DEC-308 only for transactions with inputs, an empty zero-input carry-forward allowed and judged by 9.5. Rejected by the Project Lead: it keeps the empty transaction valid in one context and admissible everywhere until 9.5.
- **(c, rejected)** DEC-308 unchanged without the binding change: the liveness hole.

**D2 — Where the preimage is defined (RATIFIED: (a) chain-types; DEC-331).**
- **(a, recommended)** A view-side preimage method and a builder-side "set signature of input `i`" in `moonblokz-chain-types`, with a round-trip test — one definition shared by signers (wallets, tests, Story 10.5's callers) and the verifier, as DEC-272 did for the block preimage.
- **(b)** A blockchain-local preimage. Rejected: signer and verifier could drift; tests and wallets would need a second copy.

**D3 — Verification order and frames (RATIFIED: (a) resolve → verify → spend, preimage per input in a sibling frame; DEC-332).**
- **(a, recommended)** Split `resolve_and_spend_utxo` so the bit is cleared only after verification; build the preimage per input in its own `#[inline(never)]` frame, a sibling of the read frame; no preimage live across a read. A failed verification leaves nothing applied.
- **(b)** Verify after `resolve_and_spend_utxo` returns, counting the input as applied first. Rejected: works, but keeps the spend inside the resolver, which Story 7.3's non-spending intake check cannot reuse.
- **(c)** Build the preimage once per transaction and keep it live while all inputs resolve. Rejected: stacks ~1.9 KB on the continuation path's two 2 KB read buffers; collecting all keys first costs up to 255 × 96 B ≈ 24 KB.

**D4 — The trusted below-anchor input's signature (RATIFIED: (a) trusted; DEC-333).**
- In a window-anchored FR3 pass a UTXO input referencing a block below the anchor returns `Ok(None)`: the output is outside the node's history, so there is no address to verify against. DEC-129 trusts its existence and DEC-131 its declared amount, on the grounds of the `W`-long signed segment; the KB does not say the same for its signature.
- **(a, recommended)** Its signature is trusted on the same grounds; DEC-129 gains the sentence.
- **(b)** Refuse such inputs. Rejected: a window-anchored joiner would refuse honest history every genesis-anchored node accepted.

**D5 — The bit-6 skip and the signature counter (RATIFIED: (a) skip verification only; count every verification; DEC-334).**
- **(a, recommended)** `signatures_accepted(idx)` skips only the input-signature verification; resolution, the bit, the amount and the spend run as before. `TX_SIGNATURE_VERIFICATIONS` counts each input verification, so the restore-path test can assert zero.
- **(b)** A separate counter for input signatures. Rejected: one counter already measures "crypto calls in the step"; a second adds test-only state.

**D6 — UTXO output addresses that are not valid keys (RATIFIED: (a) accepted burn; DEC-335).**
- No rule validates an output's address as a public key at creation (Tier 1 or Tier 3). An invalid address makes the output unspendable — a burn — that FR51 still carries forward until the custodian fee consumes it. DEC-253's rejected-alternative text implies creation-time validation that was never specified.
- **(a, recommended)** Accept it explicitly as a self-inflicted burn: the creator of the output loses the value; no other node is harmed, and the carry-forward residue is self-clearing (FR51). Record it in DEC-253's reasoning and the PRD.
- **(b)** Validate every UTXO output address at Tier 1 / Tier 3. Rejected: a BLS KeyValidate (subgroup check) per output on every node, for a loss only the payer suffers.

## Tasks / Subtasks

- [x] **Task 0 — KB PR for D1–D6** (after #94 merges; AC9): register rows DEC-330..335, DEC-132 / DEC-308 / DEC-129 / DEC-253 amendments, PRD FR9 / FR48 / FR51 / Provenance, Algorithms 12 and 13, operating model I-30 / I-34. Draft PR against `main`.
- [x] **Task 1 — chain-types: the DEC-196 preimage (AC1)**
  - [x] 1.1 View-side preimage-into-buffer method; builder-side `set_input_signature`.
  - [x] 1.2 Round-trip test per scheme; size-bound test; doc-comment sizes per scheme.
- [x] **Task 2 — configuration: ID 4 default 255 → 32 (AC5)**
  - [x] 2.1 Registry default, the two default tests, `config-encoder` `REFERENCE_BUILD_LIMITS`, doc example.
- [x] **Task 3 — blockchain: DEC-318 generic (AC5)**
  - [x] 3.1 `BlockEntry<B>`, `BlockTable<MAX_BLOCKS, B>`, the associated capacity const, asserts, size test.
  - [x] 3.2 Thread through `Blockchain`, `intake.rs`, `chain_heads.rs`, `snake_chain.rs`, `api/fact.rs`; tests at 4; stale docs.
  - [x] 3.3 Miri `init_`.
- [x] **Task 4 — blockchain: DEC-308 / I-55 (AC4)**
  - [x] 4.1 `Tier1Failure` variant after `AmountOverflow`; `pub(crate)` predicate; no zero-input exemption.
  - [x] 4.2 Fixtures with zero outputs gain one; negative tests (with inputs, and the empty zero-input transaction).
- [x] **Task 4b — blockchain: the FR51 obligation reads the dropping block (AC4b)**
  - [x] 4b.1 Check whether the tail advance's existing read (DEC-213) can supply the amounts; otherwise an `#[inline(never)]` read frame keeping `IntegrityFailure` distinct.
  - [x] 4b.2 The fee-aware decision is `tail_obligation`, wrapping `classify_tail_drop` (the RAM pre-filter); three callers (the ready-entry bookkeeping keeps a discarded pre-existing call, deferred). **The rule-5 skip is deferred to 7.2** (code review, Project Lead 2026-11-26).
  - [x] 4b.3 Tests: fee-equal tail drops without a carry-forward (Ready, FR3, switch replay); above-fee tail still binds; read failure is `Local`; no read without a set bit.
- [x] **Task 5 — blockchain: input signatures (AC2, AC3)**
  - [x] 5.1 Split resolve / spend; `#[inline(never)]` verification frame; per-transaction verifier seam.
  - [x] 5.2 Balance-input and UTXO-input verification in `apply_complex` with the bit-6, `is_seeded` and trusted-below-anchor gates; new `ValidationReason`.
- [x] **Task 6 — fixtures and tests (AC6)**
  - [x] 6.1 Signing helper; migrate the complex-transaction fixtures; counter updates.
  - [x] 6.2 Negative and positive tests; rollback-exactness test; mutation pass over the new checks (back up, restore with a fresh mtime, `cmp`).
- [x] **Task 7 — node-runtime, node-rp2040, probe (AC5)**: rename the generic, value 4; builds.
- [x] **Task 8 — FR34 audit (AC7)**: record the six checks; fix the stale module docs.
- [x] **Task 9 — Measurements (AC8)**: before / after per scheme in the same path; stop and report if a gate fails.
- [x] **Task 10 — Gates (AC10)**, then KB built figures and operating-model rows (AC9), `operating-model-built-check.py`.
- [x] **Task 11 — Review page**: `story-7-1-review.html` + `.gen.py` in the workspace root (KB skill `skills/story-review-html-companion.md`); the top two figures are worked examples: (1) a complex transaction with one UTXO and one balance input end to end — preimage bytes zeroed, each key resolved, verify, spend; (2) the resolve → verify → spend order with the bit state at each step and the failed-verification rollback, in true numbers.

### Review Findings

Code review 2026-11-26 (Blind Hunter and Edge Case Hunter on Sonnet, Acceptance Auditor on Opus; full mode against this story). 2 decision-needed, 11 patch, 2 defer, 20 dismissed. Decisions: 1 deferred to 7.2, 1 turned into a patch; all 12 patches applied (blockchain `e484f75`, chain-types `d72c2fa`, KB #94 `97b6934` and the DEC-330 status commit). Tests 590 → 596 per scheme.

- [x] [Review][Defer] The custodian fee is read unbound, with no rule-5 skip — **Project Lead, 2026-11-26: deferred to 7.2** (reason: 7.2 builds the DEC-305 pre-state source; the default fee is a literal, so no divergence today). DEC-330's register status and I-30 say so. Original finding: AC4b bullet 4 and Task 4b.2 ask that a computed fee whose chain-info read declines skips the binding check rather than falling through; `tail_obligation` reads `active_configuration().custodian_fee()` from the held configuration and falls through (in the FR3 pass, the candidate's configuration, not each position's pre-state). The completion notes moved it to 7.2, but Task 4b.2 is ticked and DEC-330 says built. Options: defer to 7.2's DEC-305 source explicitly, or an interim skip now.
- [x] [Review][Patch] AC4b's end-to-end fee-equal tests — **Project Lead, 2026-11-26: build now.** Done: `window.rs` `a_tail_whose_outputs_are_all_at_most_the_fee_drops_without_a_carry_forward` (W6 founder, mint at #3 dropped by #9) in Ready and in the FR3 pass; the switch replay judges through the same `judge_head_extension` with a virtual tail and has no separate W6 two-creator fixture. Original finding: only `tail_obligation` is unit-tested (declared deviation: no `W`-long UTXO fixture exists). Options: accept the unit-level coverage and give the path-level tests to 9.5, or build a `W6` UTXO fixture now.
- [x] [Review][Patch] A block with set bits whose transactions do not parse is classified "no obligation" — `carries_output_above` returns `false` when `view.transactions()` is `None`; storage and RAM disagree, which must be a local failure (`TailUnreadable`) [moonblokz-blockchain/src/available_utxo.rs `carries_output_above`]
- [x] [Review][Patch] `classify_tail_drop`'s doc still says a set bit needs no read; state that it is the RAM pre-filter and that every caller uses `tail_obligation` (DEC-330) [moonblokz-blockchain/src/snake_chain.rs `classify_tail_drop`]
- [x] [Review][Patch] No `IntegrityFailure` test on the dropping block's read, and the `Local` mapping is not asserted [moonblokz-blockchain/src/api/tests/utxo.rs]
- [x] [Review][Patch] The above-fee case asserts only `Utxo`, not that an extension without the carry-forward is `TailBinding::Invalid` [moonblokz-blockchain/src/api/tests/utxo.rs]
- [x] [Review][Patch] No test that an unseeded balance initializer is trusted in an incomplete pass (AC6) [moonblokz-blockchain/src/api/tests/]
- [x] [Review][Patch] Negative matrix partial: the FR3 pass lacks the lifted and zeroed signatures, the switch replay the foreign balance key (AC6) [moonblokz-blockchain/src/api/tests/]
- [x] [Review][Patch] The bit-6 skip test has no UTXO input, so "resolution and the spend still run under the skip" is not shown (AC6, D5) [moonblokz-blockchain/src/api/tests/forward.rs `accepted_signatures_skip_input_verification_only`]
- [x] [Review][Patch] Architecture §6.2 still says "to be measured in 7.1", and the §7.1 / §7.2 budget tables still show `BlockTable` 600 × 80 B (AC8) [moonblokz-info/moonblokz-blockchain-architecture.md]
- [x] [Review][Patch] `undo_committed_block`'s bit loop computes `AVAILABLE_UTXO_BYTES * 8` inline instead of `Self::UTXO_BITFIELD_WIDTH` (AC5) [moonblokz-blockchain/src/api/switch.rs `undo_committed_block`]
- [x] [Review][Patch] `set_input_signature` reads the input count at `data[5]` while the preimage reads `TX_HEADER_SIZE`; use the constant [moonblokz-chain-types/src/transaction.rs `set_input_signature`]
- [x] [Review][Patch] The record overclaims: Tasks 4b.2 / 4b.3 are ticked and the AC6 notes imply the full matrix; DEC-330's register status says built [this file; moonblokz-info decision register]
- [x] [Review][Defer] A discarded `let _ = classify_tail_drop(...)` in the ready-entry window bookkeeping [moonblokz-blockchain/src/api/window.rs] — deferred, pre-existing (since 9.1)
- [x] [Review][Defer] Nothing stops a signed balance-input complex transaction from being included again in a later block — the window duplicate check (I-22) [moonblokz-blockchain/src/api/step.rs] — deferred, pre-existing; owned by 7.3 (DEC-307)

## Dev Notes

### Code map
- **chain-types** `transaction.rs`: complex layout `type u8 ‖ vote u32 ‖ input_count u8 ‖ output_count u8 ‖ inputs ‖ outputs`; UTXO input `0 ‖ block_sequence u32 ‖ output_index u16 ‖ amount u64 ‖ sig` (15 + S); balance input `1 ‖ anchor u32 ‖ initializer u32 ‖ amount u64 ‖ comment u64 ‖ sig` (25 + S); UTXO output `0 ‖ address[P] ‖ amount u64` (9 + P); balance output 13 B. S / P: 64 / 32 schnorr, 48 / 96 `bls-min-sig`, 96 / 48 `bls-min-pk`. Signature offsets are private consts; `ComplexTransaction` builder (`add_utxo_input`, `add_balance_input`, outputs); `MAX_TRANSACTION_SIZE`. Pattern to copy: `BlockView::signing_preimage` (DEC-272).
- **blockchain `api/step.rs`:** `derive_block` → `apply_transaction` → `apply_complex` (balance inputs debited around the "unsigned" comment; UTXO inputs through `resolve_and_spend_utxo`, result discarded, comment "The input's signature is Story 7.1 (I-21)") → `invert_complex`; `resolve_and_spend_utxo` → `locate_utxo_source` → `utxo_output_of` (`#[inline(never)]`, 2 KB buffer); `verify_tx_signature` (transfer / registration only); `signatures_accepted`; `commit_block` / `mark_signatures_accepted`.
- **Verification primitive:** `staged_validation::verify_signature_bytes(crypto, preimage, sig_bytes, key_bytes)` — already used with arbitrary keys; bad key or signature bytes fail closed. Crypto: `CryptoTrait::verify_signature(&[u8], &Signature, &PublicKey)`; no streaming form, so the preimage must be contiguous.
- **`api/forward.rs` `tier2_check`:** reads the referenced output for its amount and ignores the address — leave it so.
- **`staged_validation.rs` `tier1_complex_tx`:** structural checks; the zero-input exemption (`input_seen == 0`) is where carry-forwards are recognised. `tier1_transaction_block` holds the per-block UTXO-output cap.
- **DEC-318 sites:** `blocks.rs` (`AVAILABLE_UTXO_BYTES`, `BlockEntry::new_empty` / `new`, `utxo_available` / `set_utxo_available`, `BlockTable::clear_available_utxo`, size test), `api/mod.rs` (`UTXO_BITFIELD_WIDTH` and its assert; the `MAX_BLOCK_UTXO_OUTPUT` doc), `api/genesis.rs` `BUILD_LIMITS`, `api/chain_config.rs` `held_max_utxo_outputs` / `enforceable_max_utxo_outputs`, `api/switch.rs` `undo_committed_block`; the 15 `impl` headers; `intake.rs` `classify_block`; `chain_heads.rs` (13 `&BlockTable` signatures, `recompute_head_ref_counts`, test helpers); `snake_chain.rs` `classify_tail_drop`; `api/fact.rs` `CreditDrop` / `credit_drop` / `fact_creator`.
- **Fixtures:** `api/tests/fixtures.rs` `utxo_tx` / `utxo_tx_vote` (zero signatures, `[0xA5; PUBLIC_KEY_SIZE]` addresses), `complex_tx_block`, `faulty_utxo_genesis`, `utxo_mint_block`, `utxo_test_chain`, `side_spend`, `utxo_side_fixture`.

### Measurement method (12.1 / 12.2)
- `footprint.py --scheme S` builds the node release ELF (task-poll roots via `stack_depth.py`; `blockchain_task::POOL`) and the probe (per-entry worst cases: `receive_block`, `initialize_from_storage`, `process_genesis`, `on_tick`, `receive_support`; storage is an opaque stub).
- `receive_block` is **not** linked in the node ELF (no caller until the Epic 12 radio story), so the continuation path is measured on the probe; the per-block step **is** in the node ELF through the restart root (`initialize_from_storage` → acquisition → `run_processing_pass` → `derive_block`).
- Pitfalls: `-Z emit-stack-sizes` reports 0 B for some large M0+ frames — read prologues; `#[inline(never)]` on a helper off the deepest path changes nothing — measure before keeping it; `stack_depth.py` under-reports crypto chains; compare base and branch in the same path (`implementation-artifacts/6-18-split/fp_sections.sh` for `size -A` / `nm -S`); ±1 KB inlining swings.

### Pitfalls
- The bit is cleared inside today's resolver; verifying after it without the split leaves a spent bit on a failed block (`invert_complex` covers only applied inputs).
- `chain-types`' `BlockError` derives `Debug` only under its own `cfg(test)`; use `.ok().expect()` in blockchain tests.
- A test holding many `Blockchain` values overflows the test thread (6.6); split such tests.
- Never hard-code `SIGNATURE_SIZE`, `PUBLIC_KEY_SIZE` or `HEADER_SIZE`: three schemes.
- A local storage failure is never evidence (FR5): a failed read on the resolver stays `StorageRead`.
- Mutation runs: back up and byte-compare mutated sources; restore with a fresh mtime (`copy2` keeps a stale mutant build); parse `cargo test` without `-q`; never trust a killed run.

### Knowledge-base scope (operating model rows)
- I-21 (partial → built 7.1 for balance and UTXO inputs); I-55 (not built (7.1) → built); I-30 / I-34 (the tail-drop binding and the carry-forward obligation, DEC-330); I-27, I-07 (verification only; DEC-318 touches the cap's width); §6 Block navigation and available-UTXO bits (52 B with the 4 B bitfield); §7.2 step 3 (the per-block step); §7.1 step 5. PRD FR6 / FR9 / FR34 / FR51; Algorithm 13; architecture §4, §5, §6.2, §7; system constraints §3.

### Out of scope
- The DEC-196(b) `< W` distance bound (Story 7.3), FR14 intake (7.3), the mempool verified bit (7.4), FR51 carry-forward genuineness (9.5), DEC-320's `IntegrityFailure` release (Epic 9).
- O-048's restart count (a separate chore); input signatures add to its verification count.
- The carry-forward's content genuineness (FR51 (i)–(iv)) and its construction on the creator side: Stories 9.5 / 8.3, which reuse AC4b's classification.

### Branch and PR flow
- No worktree. Branch `story-7-1-input-signatures` off `main` in each touched repository (`moonblokz-info`, `moonblokz-chain-types`, `moonblokz-configuration`, `moonblokz-blockchain`, `moonblokz-node-runtime`, `moonblokz-node-rp2040`). Draft PRs against `main`, never stacked; the KB PR first.

### References
- `_bmad-output/planning-artifacts/epics.md` — Epic 7 header "Epic-start reconciliation (2026-11-25)", Story 7.1 and its reconciliation notes.
- `moonblokz-info/moonblokz-decision-register.md` — DEC-129, DEC-131, DEC-132, DEC-136, DEC-196, DEC-222, DEC-253, DEC-259, DEC-272, DEC-303, DEC-308, DEC-318, DEC-320.
- `moonblokz-info/moonblokz-blockchain-prd.md` — FR6 (the preimage sentence), FR9, FR34, FR51.
- `moonblokz-info/moonblokz-blockchain-algorythm.md` — §6.1, §6.2, Algorithm 13.
- `_bmad-output/implementation-artifacts/deferred-work.md` — items 448, 458, 557, 743; D28, D32, D60.
- `_bmad-output/implementation-artifacts/12-2-node-stack-diet-genesis-path-storage-rmw-bls-hash-to-g2.md` — measurement method and figures.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), dev-story 2026-11-26.

### Debug Log References

- Baseline / after footprint: `story-7-1-review.base.footprint.json`, `story-7-1-review.footprint.json` (workspace root, same checkout path).
- Mutation script: back up, mutate, `cargo test` without `-q`, restore with a fresh mtime and `cmp`.

### Completion Notes List

- Ultimate context engine analysis completed — comprehensive developer guide created.
- **Task 0:** D1–D6 recorded as DEC-330..335 in moonblokz-info PR #94 (with the Epic 7 reconciliation decisions), plus PRD FR9 / FR51 / Provenance, algorithms 12 / 13, FR digest, operating model I-30 / I-34.
- **AC1 (DEC-331):** `TransactionView::input_signing_preimage` and `ComplexTransaction::set_input_signature` in chain-types; a private `input_layout` walks the inputs once. Four tests; 109/109 per scheme.
- **AC2 / AC3 (DEC-332..334):** `resolve_and_spend_utxo` became `resolve_utxo` (no spend); `apply_complex` verifies, then clears the bit; balance inputs verify before the debit, only for a seeded initializer; `verify_input_signature` is `#[inline(never)]` with a `MAX_TRANSACTION_SIZE` buffer; the bit-6 skip gates verification only; `Ok(None)` below the anchor is trusted. New `ValidationReason::InputSignatureInvalid`. No new block read. `tier2_check` unchanged (side blocks are verified at the switch replay — tested).
- **AC4 (DEC-308):** `complex_has_output` + `Tier1Failure::ComplexWithoutOutput`, after `AmountOverflow`; the empty zero-input transaction is refused too (D1 (b)). Two fixtures gained a 0-amount balance output.
- **AC4b (DEC-330):** `tail_obligation` in `api/window.rs` wraps `classify_tail_drop`: no set bit, no read; with a set bit one read in `dropping_block_carries_output_above` (its own frame, `IntegrityFailure` matched apart, a failed read stays `TailUnreadable`). The existing tail-advance read could not be reused: the extension path reads the block that *becomes* the tail (`new_tail_step`), not the dropped one. Callers: Ready extension, FR3 pass, FR12 eligibility (`extension_preserves`); the ready-entry window bookkeeping keeps the RAM call (its result is unused). **Deviation from the AC's test list:** the classification is tested directly (fee-equal, above-fee, spent-above-fee, no read without a bit, read failure); the end-to-end Ready / FR3 / switch-replay variants of a fee-equal drop were not built, because a `W`-long UTXO chain fixture does not exist yet — every caller goes through the one function. **Open for 7.2:** the custodian fee is read from the held configuration unbound; added to Story 7.2's DEC-305 consumer list in `epics.md`.
- **AC5 (DEC-318):** `BlockEntry<const AVAILABLE_UTXO_BYTES>`, `BlockTable<MAX_BLOCKS, AVAILABLE_UTXO_BYTES>`; `Blockchain::UTXO_BITFIELD_WIDTH` associated const with `1 ≤ B` and `B · 8 ≤ u16::MAX` asserts; size test pins 52 / 80 / `48 + B`. Tests use `TEST_UTXO_BYTES = 4`. node-runtime, node-rp2040 and the probe renamed, value 4. Configuration ID 4 default 32, config-encoder reference limits 32.
- **AC6:** `utxo_tx_vote` / `utxo_tx_signed` / `sign_inputs` sign every input over the DEC-196 preimage; UTXO outputs pay the real `[1u8]` key. Negative tests: foreign key (UTXO, balance), lifted signature (vote rewritten), zeroed signature, FR3 pass, switch replay; positive: trusted below-anchor input, bit-6 skip counted (0 vs 1 verification), rollback exactness. Mutation pass 7/7 killed.
- **AC7 (FR34 audit, verification only):** the six projections exist — balances, keys, `seed_source_idx` (FR34's permitted index form of `seed_source_sequence`), watermark in `node_info.rs`; accumulated vote in `moonblokz-vote`; the cache is `BlockEntry` with `NONE_REF` as the parent sentinel. The ID 4 build-limit check exists (configuration `check_build_limit`, Stories 5.7 / 5.8). No live UTXO set (`resolve_utxo` / `locate_utxo_source`). FR24: the synchronous `&mut` API exposes no mixed state; NFR5 equivalence tests (`assert_same_state`) pass and now cover the input-signature rollback. `node_info.rs` and `blocks.rs` module docs refreshed.
- **AC8 (measurements, same path):** static RAM −16 800 B on every scheme (BlockTable 48 000 → 31 200 B); node-ELF peaks 29 584 / 45 928 / 57 904 → 29 568 / 45 920 / 57 888 B; margins 3 649 / 4 499 / 2 857 → **20 469 / 21 309 / 19 677 B**; `max_nodes_fit` 1 072 / 297 / 254 → 1 409 / 444 / 509 (profiles stay 1 000 / 258 / 211, DEC-300 headroom); flash +1 308 / +992 / +1 324 B. Probe roots: `receive_block` +272 / −64 / −40 B, `initialize_from_storage` +328 / −8 / +24 B, `process_genesis` +1 744 / +1 856 / −56 B (probe only; the node's genesis peak is unchanged). The input-signature frame sits beside the deepest paths. D60 (NodeInfo flash / stack) recorded by these figures: `NodeInfoState::init` builds in place, no `.rodata` table. The FR3 continuation-path baseline (deferred-work 448 / 743): probe `receive_block` 18 604 → 18 876 B Schnorr; the hardware figure waits for the Epic 12 radio story.
- **AC9:** KB built figures in #94 (system constraints §3.2–3.4, architecture §7.3 / §12.2, operating model I-21 / I-55 / I-30 / block-navigation row, register statuses).
- **AC10 gates:** per scheme — blockchain tests 590/590, clippy 0, Miri `init_` 6/6, dep graph clean; chain-types 109/109, clippy 0; configuration 70 + 1 + 25, clippy 0; node-runtime 7/7, clippy 0, thumbv6m release build; node-rp2040 release clippy 0, `footprint.py` exit 0; `cargo fmt --check` in all five repositories.
- **PRs (draft, against main):** chain-types #13, configuration #12, blockchain #46, node-runtime #2, node-rp2040 #3; KB moonblokz-info #94.

### File List

- `moonblokz-chain-types/src/transaction.rs`
- `moonblokz-configuration/src/lib.rs`, `src/tests.rs`, `tools/config-encoder/src/lib.rs`
- `moonblokz-blockchain/src/blocks.rs`, `src/available_utxo.rs`, `src/staged_validation.rs`, `src/chain_heads.rs`, `src/snake_chain.rs`, `src/node_info.rs`, `src/intake.rs`, `src/api/mod.rs`, `src/api/step.rs`, `src/api/window.rs`, `src/api/forward.rs`, `src/api/acquisition.rs`, `src/api/support.rs`, `src/api/fact.rs`, `src/api/genesis.rs`, `src/api/chain_config.rs`, `src/api/switch.rs`, `src/api/proposer.rs`, the other `src/api/*.rs` impl headers, `src/api/tests/{mod,fixtures,utxo,forward,switch,fact,proposer,evidence,genesis,restart,chain_config}.rs`
- `moonblokz-node-runtime/src/lib.rs`, `src/tests.rs`
- `moonblokz-node-rp2040/src/main.rs`, `tools/footprint/probe/src/main.rs`
- `moonblokz-info`: decision register, PRD, FR index, algorithm doc, operating model, configuration specification, architecture, system constraints, glossary, algorithm summary, ADR-015, risk register (PR #94)
- Workspace root: `story-7-1-review.base.footprint.json`, `story-7-1-review.footprint.json`, `story-7-1-review.html`, `story-7-1-review.gen.py`

## Change Log

- 2026-11-26: created (create-story); decisions D1–D6 proposed and ratified the same day (D1 (b), D2–D6 (a)); AC4 / AC4b rewritten for D1 (b).
- 2026-11-26: dev-story complete; status review. Task 0 in KB #94; five draft code PRs; footprint margins 20 469 / 21 309 / 19 677 B.
- 2026-11-26: code review — 12 patches applied, the custodian-fee binding deferred to 7.2, 2 pre-existing items deferred; status done.
- 2026-11-26: post-review (Project Lead, from the review page): the dropping-block read no longer copies `view_retained`; `view_retained` wraps the new `read_retained`, which keeps the storage error so the DEC-320 `IntegrityFailure` arm stays (blockchain `9722d16` + `37b56e4`; 596/596 per scheme, clippy 0, Miri 6/6; node flash −4 B, RAM and stack unchanged).
