# Story 7.3: Ready-State Transaction Intake Classification (FR14; FR6, FR9, FR56; DEC-174, DEC-181, DEC-190, DEC-196, DEC-223, DEC-305, DEC-307, DEC-311..314)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 RATIFIED → DEC-349; D2 RATIFIED with the signature-first refinement → DEC-350; D3 RATIFIED → DEC-351; D4 RATIFIED (b) → DEC-352; D5 RATIFIED (a) → DEC-353; D6 RATIFIED (c) → DEC-354; D7 RATIFIED (a) with the watermark-before-price order → DEC-355; D8 (registration anchor) RATIFIED → DEC-356 (Project Lead, 2026-11-27..28). All decisions settled.** Dev-story starts with Task 0 (the KB PR that records the ratified decisions). Next register numbers: **DEC-357**, **O-050**.
> - **D1 (a), DEC-349** the FR6 window duplicate check: an exact scan bounded by the anchor along the block's own ancestry, no new state. This amends DEC-307's filter mechanism; the filter options are measured and rejected below.
> - **D2 (a) + refinement, DEC-350** intake = the shared per-block step for `s = h + 1`, dry-run in place and undone by its exact inverse, with a fixed cheap-first precedence and one reason → outcome table; the step verifies a signature before every deferrable check whose key is known, so a Deferred entry is unverified only when its key is genuinely missing.
> - **D3 (a), DEC-351** this story links the mempool (FR31 add-on-accept, the FR33 refusal, the key search), owned as a `Blockchain` field with its two capacities as new const generics; FR32 stays with 7.4.
> - **D4 (b), DEC-352** a registration whose key is already registered: Already-confirmed, whatever its `new_node_id` (the PoP binds only the key, DEC-248).
> - **D5 (a), DEC-353** a UTXO input whose available bit is 0 with no equivalent found: Deferred — after the input's signature is verified when the output exists (DEC-350 applied to the UTXO arm); the equivalence scan runs only when every UTXO input's bit is 0.
> - **D6 (c), DEC-354** the complex-transaction uniqueness key: balance-only — the ordered balance inputs without signatures and outputs (a fee bump is a duplicate, fails closed); UTXO-bearing — the exact bytes (competing variants coexist, the spent bit allows one inclusion).
> - **D7 (a), DEC-355** a fee-policy or price failure at intake: Rejected; in the step a registration's watermark check precedes its price check, so a registration signed for a later slot is Deferred.
> - **D8, DEC-356** a registration carries `anchor_sequence` with the transfer's window rules, so every mempool entry expires within `W` blocks (+4 B per registration; wire change).
>
> **Baselines (2026-11-27, `main`, all 7.7 PRs merged):**
>
> | Repository | `main` |
> |---|---|
> | `moonblokz-blockchain` | `f8aa51c` |
> | `moonblokz-mempool` | `b121a73` (first touched since 6.17) |
> | `moonblokz-configuration` | `c661386` (ID 25 default) |
> | `moonblokz-chain-types` | `6ca5ff6` (D8: the registration's `anchor_sequence`) |
> | `moonblokz-vote` | `f03bf82` (untouched) |
> | `moonblokz-node-runtime` | `a37e546` (untouched; build gate only) |
> | `moonblokz-node-rp2040` | `17b65af` (footprint run; `footprint.py`'s mempool reservation line, D3) |
> | `moonblokz-info` | `bbb7014` |
>
> - Footprint baseline (Story 7.7 final): static RAM +1 000 / 264 / 216 B over 7.2; margins 19 479 / 20 995 / 19 461 B (schnorr / `bls-min-sig` / `bls-min-pk`), with the mempool's 24 883 B still a reservation line (`footprint.py:47`, `:57`). Re-measure `main` first, same checkout path.

## Story

As a blockchain-module developer,
I want FR14 ready-state transaction intake to give every submitted transaction exactly one deterministic outcome by evaluating it with the same per-block rules a block at `h + 1` would face, and I want those rules completed with the fee policy, the registration price, the DEC-174 anchor lower bound, the DEC-190 self-vote restriction, the DEC-196 `< W` UTXO bound and the FR6 window duplicate check,
so that the mempool admits exactly what the next block could include, defers what only lacks context, rejects what can never become valid, and no transaction can be included twice within the window.

## Context

What the source has today (`main` above):

- **Intake.** `receive_transaction(&mut self, _tx: TransactionView<'_>, _now: u64) -> CallResult<ReceiveTransactionOutcome>` (`api/calls.rs:82-91`).
  - Not Ready returns `(NotReady, NextCall::Idle)`; Ready runs `todo!()`.
  - `ReceiveTransactionOutcome` has only `NotReady` (`api/outcomes.rs:156-161`); its doc lists the five Ready variants.
  - `receive_support` returns `self.next_parent_recovery_call()` (`api/calls.rs:114`) on every path but its `restart_refused` short-circuit (`api/support.rs:67-90`).
  - Test `collecting_gates_transaction_intake` (`api/tests/admission.rs:324`) pins `NotReady` + `Idle`.
  - No bridge calls `receive_transaction` yet (node-runtime); DEC-313's parse mapping belongs to the Epic 12 radio story's bridge.
- **The shared per-block step.**
  - `derive_block` (`api/step.rs:153-434`) loops `apply_transaction` (`:642-810`) and inverts the applied prefix on failure (`invert_transactions` `:954`, `invert_complex` `:996`).
  - Per transaction it checks seeding, roster range, `check_vote_target` (`:1048`, range only), the signature unless `signatures_accepted(idx)`, the balance (`InsufficientBalance`), the `RegistrationWatermark` gate (`:749-753`, `complete || saw_balance_block`), `DuplicatePublicKey` (`node_info.key_is_registered`, `node_info.rs:234`), and UTXO resolution (`resolve_utxo` `:1258`, which can resolve without spending).
  - It reads the price **the transaction carries** (`:735`) and never `registration_price()`, `tx_fee_per_byte_min()` or `tx_fee_per_byte_max()`: no fee or price rule exists anywhere.
  - `transaction_fee` (`:17-56`) is the one fee definition: the transfer's `u32` field, the registration's `u64` field (0 at block #0), `Σ in − Σ out` for a complex transaction, 0 for zero inputs.
  - 7.2's pre-state source: `mined_amount_mismatch` (`:498-505`) binds `projection_chain_info(served)` and skips a declined read (`!source.declined()`). Tier 2 calls it with `served = false` (`api/forward.rs:71-77`); the comment at `:51-55` says "fee and price rules (7.3)" join here.
  - `ValidationReason` (`api/mod.rs:229-330`) has no fee, price, duplicate or self-vote reason.
- **Tier 1** (`staged_validation.rs`):
  - `tier1_gate(block, node_zero_public_key, block_size_limit, max_utxo_outputs, crypto)` (`:284`), called from `tier1_admit` (`api/admission.rs:92`) with the enforceable limits. It takes no `W`.
  - The anchor checks are upper bounds only: `block.sequence > anchor` (`:425` transfer, `:504` balance input); UTXO causality `:512`.
  - `check_no_self_vote` (`:684-699`) allows `initializer == 0 && vote == 0` always; its doc (`:677-683`) contradicts DEC-190.
  - DEC-308's `complex_has_output` (`:486`) is documented as the predicate intake reuses.
  - Every per-transaction rule sits inside the block loop; there is no per-transaction entry point, and no per-transaction size rule (DEC-223).
- **UTXO distance.** `locate_utxo_source` (`api/step.rs:1297-1316`) refuses `consuming_seq − block_sequence > W` (`:1309-1314`), so a distance of exactly `W` still resolves. Docs at `:1233-1236` and `api/forward.rs:43`; test `utxo_distance_bound_is_exactly_w` (`api/tests/utxo.rs:127`).
- **`W`.** `active_chain_length()` (`api/chain_config.rs:417`) reads the held configuration (tentative or durable); there is no enforceable `W` accessor. `enforceable_block_size_limit()` `:531`.
- **Window.** `active_snake_chain_window()` (`api/calls.rs:215`) gives `(S_tail, S_head)` in Ready. With a full window `S_tail = h − W + 1`, so the FR14 intake bounds equal the block rule for `s = h + 1` (reconciliation note): anchor `≥ s − W = S_tail`, UTXO `block_sequence ≥ s − W + 1 = S_tail + 1`.
- **Duplicates.** No transaction-level duplicate check exists. A block may carry the same transfer twice. A repeated UTXO spend fails through `UtxoUnavailable`; a repeated registration fails through `RegistrationWatermark` or `DuplicatePublicKey`.
  - `BlockEntry` (`blocks.rs:138`, 52 B at `AVAILABLE_UTXO_BYTES = 4`) caches the payload type (`payload_type()` `:248`), so non-transaction blocks are known without a read.
- **Configuration** (`moonblokz-configuration/src/lib.rs`):
  - ID 3 `(3, 4, false, 2016)` and ID 21 `(21, 4, false, 500)` are literal-only; IDs 24 / 25 / 26 are `(…, 8, true, 100 / 0 / 1000)` (`:542-544`). ID 25's default is 0 (`:543`), pinned by `empty_override_set_resolves_every_default` (`tests.rs:186`); the specification says 1 (DEC-181).
  - The accessors (`registration_price()` `:1238`, `tx_fee_per_byte_min()` `:1252`, `tx_fee_per_byte_max()` `:1259`) are total `u64`; a declined chain-info read is visible only through the blockchain's `ProjectionChainInfo::declined()` (`api/chain_config.rs:606-632`).
  - `accept_content` checks `min ≤ max` only for declared literals or defaults (`:1690-1696`); a program-computed pair can invert (spec §4.5 rule 6).
- **Mempool** (`moonblokz-mempool/src/lib.rs`). The blockchain does not depend on it.
  - `init(slot, sub_seed, own_node_id)` `:162`; `try_add(tx, fee, is_deferred) -> AddResult { Admitted, Rejected }` `:298`.
  - Lookups are by hash only (`get_by_hash` / `contains` `:541` / `:549`, private `find_by_hash` `:559`). There is no uniqueness-key search, and `eligible_iter` / `top_n` skip Deferred entries (`:757`, `:801`).
  - `recheck_eligibility` (`:625`) is balance-only (FR15 replaces it, 7.5).
  - **Pre-existing defect:** `TopNIter.yielded_bits: [u64; 4]` (`:778`, `is_yielded` / `mark_yielded` `:849` / `:853`) covers 256 slots; `MAX_ENTRIES > 256` (allowed up to `u16::MAX`, test `more_than_255_entries_are_held` `:1281` at 300) indexes out of bounds once `top_n` reaches slot 256. Production is 128. Owner proposed: 7.4 (the first `top_n` consumer is Epic 8; recorded in deferred-work).
- **`prng.rs:59`** `derive_subseed` is dead code apart from the support-dedupe salt; `b"mempool"` is its intended label (DEC-201).
- **Sizes.** A node transfer is 101 / 85 / 133 B (schnorr / `bls-min-sig` / `bls-min-pk`); a 2 016 B block holds up to about 20 of them. `W = 500`, `H = 50`, `MAX_BLOCKS = 600` on every RP2040 profile, so a full window holds up to about 10 000 balance-side keys.

## Acceptance Criteria

**AC1 — Gate and `NextCall`.**
- Not Ready: `NotReady`; no classification, no mempool call, no state change (verification of the existing gate).
- Every return of `receive_transaction`, the not-Ready one included, carries `self.next_parent_recovery_call()` (deferred-work 587); `collecting_gates_transaction_intake` follows. Verify the `restart_refused` state is never Ready (record in the Completion Notes).

**AC2 — Outcomes.** `ReceiveTransactionOutcome` gains `AcceptedToMempool`, `AlreadyConfirmed`, `DuplicateInMempool`, `Deferred`, `Rejected`, as plain discriminants (FR10's status-only response). Doc each with its FR14 meaning.

**AC3 — One per-transaction Tier 1.**
- Factor the per-transaction body of `tier1_gate` into one function (e.g. `tier1_transaction(tx, block_sequence, w: Option<u32>, node_zero_public_key, crypto)`), called by `tier1_gate`'s loop and by intake. Block-level rules (size, mutual exclusion, the UTXO-output cap) stay in `tier1_gate`.
- It carries `complex_has_output` (DEC-308), `InputsLessThanOutputs`, `AmountOverflow`, the proof of possession, the genesis-shape and node-#0-key rules, the upper anchor / UTXO causality bounds, and AC4's lower bound.
- **DEC-223 at intake:** `tx.len() > enforceable_block_size_limit() − HEADER_SIZE − 2` → Rejected, never admitted. ID 3 is literal-only, so the bound is the chain's.

**AC4 — DEC-174 anchor lower bound (I-45).** Every transfer anchor, every balance-input anchor and every registration anchor (D8) of a transaction in block `s` satisfies `anchor ≥ max(0, s − W)`, computed without `u32` underflow; a violation is exact evidence.
- Tier 1: `tier1_gate` gains `w: Option<u32>`, `Some` only once the configuration is durably locked (caller `api/admission.rs:92`). New `Tier1Failure` variant (e.g. `AnchorBelowWindow`).
- The per-block step checks it with the held `W` in every phase (pre-lock side blocks are never re-run through Tier 1, and `reevaluate_retained_blocks_against_lock` re-checks only size).
- The Story 4.2 upper bound stays beside it and extends to the registration anchor (D8). Block #0 keeps its FR54 (c) exemption, its node-#0 registration included (anchor 0).

**AC5 — DEC-196 `< W` (closes OG-011 / OG-012).** `locate_utxo_source` refuses `consuming_seq − block_sequence ≥ W` (was `> W`); the DEC-129 trusted below-anchor distance follows. Rename / rewrite `utxo_distance_bound_is_exactly_w` to pin `W − 1` accepted and `W` refused; update the docs at `api/step.rs:1233-1236` and `api/forward.rs:43`.

**AC6 — Fee policy and registration price (FR56, DEC-181, DEC-305, DEC-311, DEC-312; I-36).**
- **Predicate** (one function): `tx_fee_per_byte_min · size ≤ fee ≤ tx_fee_per_byte_max · size` over the integers, inclusive, `size = tx.len()`, `fee = transaction_fee(tx, …)` (`registration_price` excluded). Exact with `u64::checked_mul`: an overflowing lower product fails, an overflowing upper product holds. Zero-input carry-forwards and block #0 are exempt. An inverted range (`min > max`) admits no fee (DEC-311): no swap, no clamp.
- **Registration price:** `reg.registration_price() == registration_price()` at the block's pre-state (DEC-312, `==`, not `≥`); block #0 exempt. Checked after the signature and the watermark, before the balance and key uniqueness (D7 order).
- **Where:** in the shared step, through the same pre-state source and skip as `mined_amount_mismatch` (a declined read skips the check that read it; DEC-305 / DEC-340 — checks only, never amounts); in Tier 2 with `served = false` beside the `mined_amount` call (`api/forward.rs:71-77`), so a literal policy is judged on a side block and a chain-info-bound one at the replay. New `ValidationReason`s (e.g. `FeeOutOfPolicy`, `RegistrationPriceMismatch`); fix the `:51-55` comment.
- **ID 25 default 0 → 1** (configuration `lib.rs:543`, test `tests.rs:186`; DEC-181, closes OG-016).
- **Fixtures** pay at least `size` (the suite runs at the registry defaults, 7.2 review decision): every transfer, registration and complex test transaction is re-fee'd through one fixture helper of the scheme's size; no test configuration declares ID 25 = 0 to dodge it. Fee-0 fixtures that are genuinely exempt (block #0, carry-forwards) stay.

**AC7 — DEC-190 self-vote restriction (I-13).**
- In the shared step: a transaction initiated by node #0 (a transfer or registration initializer, or any complex balance-input initializer) with `vote == 0` is valid only if `max_known_node_id() == 0` in its pre-state; otherwise exact evidence (new `ValidationReason`, e.g. `SelfVote`).
- Applied only where the watermark is authoritative: under the `RegistrationWatermark` gate's condition (`complete || saw_balance_block`), never in a window-anchored pass before it.
- Tier 1 keeps the structural exception; reword `check_no_self_vote`'s doc (`staged_validation.rs:677-683`).
- At intake it is Rejected.

**AC8 — The FR6 window duplicate check (I-22, DEC-307 as amended by D1; key per D6).**
- **Key** (one definition, used by the block check, intake and the mempool key search):
  - transfer: `(initializer, receiver, amount, anchor_sequence, comment)`;
  - registration: `new_public_key`;
  - complex without a UTXO input (balance-only): the ordered balance inputs by `(initializer, anchor_sequence, amount, comment)`, with the counts equal; outputs, `vote` and signatures excluded (D6);
  - complex with at least one UTXO input: the exact bytes (the transaction hash; D6) — used only at intake, since the spent bit already allows one inclusion.
  Transactions of different types never match.
- **Block rule** (in `derive_block`, once per transaction block, before the transaction loop, so a replayed block is refused before its signatures): a transfer or a complex transaction with at least one balance input and no UTXO input is refused (`ValidationReason::DuplicateTransaction`) when
  - another transaction of the same block has its key (pairwise, no read), or
  - a block on the applied block's own ancestry, between its lowest such anchor + 1 and its parent, holds a transaction with its key.
- **Scan:** walk `parent_ref` in RAM from the parent; skip a block whose cached payload type is not a transaction block (no read); read each other block once into one `#[inline(never)]` frame's buffer and compare every candidate. Stop at the lower bound, at the segment start `a` in a window-anchored FR3 pass (below `a` is trusted pre-window history, the DEC-129 class), or at the retained root. At most `W − 1` reads per applied block, whatever its transaction count.
- **Completeness** (AC4): every earlier inclusion of a key lies above its anchor and so inside the parent's window. UTXO-bearing complex transactions are covered by the available-UTXO bits (I-22's UTXO side) and registrations by `DuplicatePublicKey`; the block rule does not scan for them.
- A read failure is a local fault (`StorageRead`; `IntegrityFailure` stays distinct, DEC-320), never evidence.

**AC9 — Ready classification (D2, D4, D5, D7).** On head `h`, in this fixed order (the first match decides):
1. **AC3's per-transaction Tier 1** with `s = h + 1` and the enforceable `W`, plus DEC-223's size → Rejected; except `AnchorSequenceNotBeforeBlock` / `UtxoInputNotBeforeBlock` (an anchor — a registration's included, D8 — or UTXO at or above `h + 1`) → Deferred (FR14 has no upper-bound rejection).
2. **Mempool key search** over every entry, Deferred ones included → `DuplicateInMempool`.
3. **Window duplicates.** AC8's scan for this one transaction from `h` → `AlreadyConfirmed`. A UTXO-bearing complex transaction is scanned (from its lowest UTXO `block_sequence` + 1) only when **every** one of its UTXO inputs has available bit 0: an equivalent on the chain would have spent them all, so one set bit proves there is none and costs no read (D5). A registration whose `new_public_key` is registered → `AlreadyConfirmed`, whatever its `new_node_id` (D4; `key_is_registered` unchanged).
4. **Dry-run** of the shared step's `apply_transaction` for a block at `h + 1` on the head's post-state, served source (`chain_info_at_head`), signatures verified (never skipped at intake), then exact undo of its effects (D2). Success → `AcceptedToMempool`. A failure maps through one table:
   - **Deferred:** `NodeIdOutOfRange` (an initializer, balance-input spender or receiver above the watermark — a later registration can create it), `UnseededActor` (unknown initializer), `VoteTargetUnknown`, `InsufficientBalance` (DEC-314), `RegistrationWatermark` with `new_node_id > max_known_node_id + 1`, `UtxoUnavailable` (D5: after the input signature verified against the output's address when the output exists; unverified only when the referenced block holds no such output), a local read fault;
   - The step checks the signature before the deferrable checks whose key is known (D2 refinement), so a known initializer's forged transaction is Rejected, never Deferred.
   - **Rejected:** every other reason — signatures, `SelfVote`, fee policy / price (D7), `RegistrationWatermark` with `new_node_id ≤ max_known_node_id`, `UtxoUnresolvable`, the overflows.
5. **Admission** (D3): `AcceptedToMempool` → `try_add(tx, transaction_fee, false)`; `Deferred` → `try_add(tx, transaction_fee, true)` (FR31). An FR33 refusal (`AddResult::Rejected`) → Rejected. Already-confirmed, Duplicate-in-mempool and Rejected never reach the mempool.
- The dry-run leaves every projection byte-identical (the test-oracle comparison before and after, on Accepted and on every mapped failure, complex partial failures included).
- "Accepted ⇒ signatures verified" holds for all three types (7.1's input signatures; note 2026-11-17).

**AC10 — The mempool link (D3).**
- `moonblokz-blockchain` depends on `moonblokz-mempool`; `Blockchain` owns one `Mempool<COMPACT_BYTES, MAX_ENTRIES>` initialised in place inside `Blockchain::init` (`Mempool::init` on the field's slot; never a static), with `prng.derive_subseed(b"mempool")` (DEC-090, DEC-201; drop its `dead_code` allow) and the node's own id. Capacities are two new const generics on `Blockchain` (`MEMPOOL_COMPACT_BYTES`, `MEMPOOL_MAX_ENTRIES`; AR9 / DEC-088, D3): the RP2040 values stay 20 160 / 128, the tests use `MAX_BLOCK_SIZE` / 16 (the crate asserts `COMPACT_BYTES ≥ MAX_BLOCK_SIZE`); the node-runtime `Chain<…>` alias, node-rp2040 and the test aliases follow. Ownership: a field, never a separate object the bridge passes in (the FR32 hooks and the DEC-316 / 10.4 read accessors go through `Blockchain`).
- A restart starts with an empty mempool (FR59, through `init`); the DEC-205 Ready → Collecting re-entry's `clear()` stays 7.4 (E7-13).
- **Mempool crate:** one public read-only iteration over every entry, Deferred included (e.g. `iter_all() -> impl Iterator<Item = TransactionView>`), which the blockchain's key predicate scans. No key logic in the crate. Crate tests for it; the 36 existing tests stay green.
- `footprint.py`'s `"mempool (not linked yet)"` reservation lines go, replaced by the measured object (no double count).

**AC11 — Determinism (FR14, FR63 / NFR25).** The same bytes against the same state give the same outcome whatever their transport origin and whatever the call order of earlier rejected or duplicate submissions; only Accepted / Deferred change state (the mempool). An FR33 eviction draw follows the seeded stream (replayable per node).

**AC12 — Tests.**
- **Classification**, one test per outcome and per table row: each Deferred cause; each Rejected cause, DEC-223 at the boundary (`limit − HEADER_SIZE − 2` admitted, one byte more Rejected), the inverted range, the price `±1`, the DEC-190 case before and after the second registration; Already-confirmed for a transfer, a balance-input complex, a UTXO-bearing complex and a registration (D4: the same and another `new_node_id`; a copied key under another initializer); Duplicate-in-mempool for an Accepted and a Deferred entry and for a same-key variant with another fee (transfer, balance-only complex); a fee-bumped UTXO-bearing variant Accepted beside its sibling, and only one of the two includable; an FR33 refusal mapped to Rejected; anchor exactly `S_tail` accepted and `S_tail − 1` Rejected (transfer and registration, D8); a registration for a later slot with that slot's price Deferred, and Accepted once the slot arrives (D7 order); a registration for the current slot with a wrong price Rejected; UTXO `S_tail + 1` accepted and `S_tail` Rejected; anchor `h + 1` Deferred; D5: a spent UTXO with a valid input signature Deferred, with a forged one Rejected, a non-existent output Deferred, a set bit on one of two inputs skips the scan (zero reads, counted).
- **Dry-run:** projection identity before / after for every outcome, a complex transaction failing on its second balance input included.
- **Block rules:** fee boundary (exact min and max products, both overflow sides), inverted range, carry-forward and block #0 exempt, Tier 2 skip of a chain-info-bound fee or price and judgement of a literal one; price mismatch; DEC-174 at `s − W` and `s − W − 1` in Tier 1 (locked) and the step (held), plus `s < W`; DEC-196 at `W − 1` and `W`; DEC-190; duplicates within one block, at distance 1 and at the anchor + 1, a same-key variant with another fee or vote, a key just below the anchor + 1 not scanned, the window-anchored pass stopping at `a`; the read count of the scan equals the non-skipped blocks (counted), and a non-transaction block costs no read.
- **Paths:** the duplicate and fee rules refuse on the head extension, the FR3 pass and a switch replay; NFR5 `assert_same_state` on the pass vs the head extension with the new rules.
- **Mempool crate:** the new iterator covers Deferred entries.
- **Mutation pass** over the new rules (back up, byte-compare, restore with a fresh mtime).

**AC13 — Knowledge base.**
- Create-story contradictions (Dev Notes, *KB divergences*) fixed in the Task 0 PR together with the ratified D1–D8 (DEC-349..356).
- At dev-story: built statuses for DEC-174, DEC-181, DEC-190, DEC-196 (b), DEC-223 (intake), DEC-305 (IDs 24–26), DEC-307 (as amended by DEC-349), DEC-311, DEC-312, DEC-314 (intake half), DEC-349..356; operating model I-13, I-22, I-36, I-45, I-55, the inbound-transaction row (line 39), §7.7 step 2, the mempool projection row; FR digest rows; architecture §6.8; system-constraints §3 measured figures (the mempool line becomes measured).
- Run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` after setting the story `done`; no finding may name 7.3.

**AC14 — Measurements.** `footprint.py --scheme S --json` on `main` and on the branch, per scheme, in the same checkout path.
- Static RAM: + the mempool object, against its removed 24 883 B reservation (expected within it; record the exact size and `IndexEntry` = 32 B).
- Node peak: AC8's scan frame (+≈ `MAX_BLOCK_SIZE`) where the restart's FR3 pass is deepest.
- Scan time: the host read count bounds it (`W − 1` reads per block). The per-read time on the RP2040 is not yet measured; record the estimate used by D1 and add the hardware figure to the Epic 12 radio story's per-block timing list (with 7.2's and 7.7's).
- All three schemes must pass the gate; if one fails, stop and report the numbers to the Project Lead. Record in the Completion Notes and `story-7-3-review.footprint.json`.

**AC15 — Gates.** Per scheme S ∈ {`schnorr`, `bls-min-sig`, `bls-min-pk`}, under `bash -c`:
- `moonblokz-blockchain`: `cargo test --lib --no-default-features --features S,block-size-2016`; clippy `--all-targets` same features `-D warnings`; `cargo +nightly miri test init_` (the mempool's in-place init joins `Blockchain::init`: load-bearing); `cargo tree -e normal | grep -iE 'embassy|alloc'` empty.
- `moonblokz-mempool`: tests and clippy (the crate's own feature set), `cargo +nightly miri test init_`.
- `moonblokz-configuration`: test and clippy, plus `cargo test -p moonblokz-config-encoder --no-default-features --features S`.
- `moonblokz-node-runtime` tests and the thumbv6m release build; `moonblokz-node-rp2040` release build + clippy and `footprint.py --scheme S` exit 0.
- `cargo fmt --check` in every touched repository.

**AC16 — The registration anchor (D8, DEC-356).**
- **chain-types:** the registration body starts with `anchor_sequence: u32` (as the transfer's): `REGISTRATION_SIZE` 193 / 225 / 273 B (schnorr / `bls-min-sig` / `bls-min-pk`); `RegistrationView::anchor_sequence`; the builders take it; offsets and the size asserts follow; the layout and round-trip tests cover it.
- **blockchain:** Tier 1's upper bound and AC4's lower bound apply to it (block #0's node-#0 registration: anchor 0, FR54 exempt, and the genesis-shape check pins it); intake per AC9 step 1; every fixture registration carries an anchor inside the window.
- **mempool:** `transaction_expiry_sequence` returns the registration's anchor (no `NO_EXPIRY_SEQUENCE` for registrations); its tests follow.
- Every fixture and builder size reads `REGISTRATION_SIZE`; nothing hard-codes 189.

## Decisions

**§0.1 (DEC-139) checks:**
- **Ratified principles touched:** DEC-174, DEC-181, DEC-190, DEC-196, DEC-223, DEC-305 / DEC-340 (the pre-state source; checks only), DEC-307, DEC-308, DEC-311..314, DEC-129 (trust below the segment start), DEC-136 (no second block-sized read where a view is in scope), DEC-280 (reads before mutation), DEC-320 (`IntegrityFailure` distinct), FR10 (status-only outcomes), FR31 / FR33, the 6.6 D4 rule (no working copies of live state, no mirrored logic: in-place apply + exact inverse).
- **Incremental mechanism kept:** nothing walks the window per transaction; the duplicate check is bounded per block by its own anchors; the dry-run is the shared step and its existing inverse.
- **Event-time information before new state:** the anchor bounds the duplicate search (the event's own field), the cached payload type skips non-transaction blocks, the spent bit settles the UTXO side, the key projection the registration side. New state: none, except the mempool D3 links (its 24 883 B line already budgeted).

**D1 — The FR6 window duplicate check (RATIFIED: (a) an exact anchor-bounded scan; DEC-349, amends DEC-307's mechanism).** DEC-307 ratified "a fixed-size filter over the window's balance-side uniqueness keys with an exact rescan on a hit", and asked this create-story to check first whether existing state settles it. It nearly does: the DEC-174 anchor bounds where an earlier inclusion can be (above the anchor, inside the parent's window), and `BlockEntry`'s cached payload type finds the blocks worth reading in RAM.
- **(a, recommended)** AC8's scan. Reasons:
  - **No new state, exact, deterministic.** Nothing to maintain at the tail drop, on undo, in the switch walk or in a joiner's pass, so no filter state can diverge between nodes; a false negative is impossible by construction.
  - **Bounded per block, not per transaction:** at most `W − 1 = 499` reads per applied block, one pass for all of its transactions. An honest wallet anchors at its current head, so a typical scan is a handful of blocks; only a deliberately old anchor costs the full window.
  - **Cost next to what the step already pays (estimate, unmeasured):** about 0.3 ms per 2 KB read and parse on the RP2040 (QSPI XIP plus the record CRC) gives ≤ about 150 ms per block, against 209 ms for **one** Schnorr verification and about 4 s for a full transfer block (DEC-249); with BLS (≈ 12 s per verification) it is noise. The FR3 pass pays the same ratio per block. The intake worst case is one scan plus one signature check per received transaction, both bounded by LoRa airtime per packet.
  - **Stack:** one 2 KB frame beside the block buffer during the scan, the 7.7 D2 order of cost, measured by AC14.
  - The hardware figure is AC14's; if it turns out an order of magnitude above the estimate, (d) is the fallback to bring back, not (b) or (c).
- **(b, rejected)** A per-`BlockEntry` 8 B Bloom of the block's keys, rescan on a hit. +4.8 KB static RAM (600 slots; `BlockEntry` 52 → 60 B). It saturates exactly when it matters: a full block's ~18 keys set about 25 % of 64 bits, so with 18 candidates almost every window block hits (`1 − 0.755¹⁸ ≈ 99 %`) and is read anyway. It only saves reads on sparse chains, where (a) is already cheap.
- **(c, rejected)** A window-global counting filter or fingerprint set (DEC-307's literal reading). Up to ~10 000 window keys: about 22 KB at 16-bit fingerprints, about 55 KB as a 4-bit counting Bloom, beyond the 19.5 KB margins; deletion at every tail drop and every undo, rebuilt by every pass; a saturated counter or a full table yields false negatives, i.e. a consensus split.
- **(d, rejected)** Shorten the balance-side anchor window to `H` (scan ≤ 50 blocks). A change to the ratified FR14 acceptance window and DEC-174; a transaction expires after 50 blocks (about 12.5 h at the 15-minute interval). Kept as the named fallback if the hardware figure fails (a).

**D2 — How intake evaluates (RATIFIED: (a) the shared step dry-run in place, cheap-first precedence, with the signature-first refinement; DEC-350).**
- **(a, recommended)** AC9: per-transaction Tier 1, then the two duplicate checks, then `apply_transaction` for `h + 1` on the live projection, undone by the step's exact inverse; one reason → outcome table. Reasons:
  - **One definition of every rule.** Accepted means exactly "the step would apply it in block `h + 1`" — fee, price, DEC-190, vote target, balance, signatures, UTXO resolution, key uniqueness — so intake and validation cannot drift. Intra-transaction accumulation (two balance inputs of one initializer) is handled by the step itself.
  - **The 6.6 D4 rule:** in-place apply plus exact inverse, no working copy and no mirrored checks. The inverse is the one the FR3 failure path and the switch walk already use.
  - **Cheap first:** Already-confirmed and Duplicate-in-mempool are answered before any signature work; they change no state, so answering them unverified is harmless, and a replayed confirmed transaction costs at most a scan.
  - Needs `apply_transaction` to take its context (parent slot, "signatures accepted") instead of a block slot `idx`; the per-transaction inverse becomes callable on its own.
  - A local read fault maps to Deferred: the transaction is not at fault, FR15 re-evaluates it, and a Deferred entry is never treated as verified (7.4 note).
- **Refinement (ratified with (a)).** "The first failing check decides" makes the step's check order decide whether a Deferred entry was signature-checked. Today the vote target precedes the signature (transfer, registration), the balance precedes it (complex balance input), and the watermark precedes it (registration), so a known initializer's forged transaction with an unknown vote target would enter the mempool as Deferred unverified, and FR15 never rejects it. The step therefore verifies the signature before every deferrable check whose key is known (vote target, balance, watermark). Consensus-neutral: the set of valid blocks is unchanged, only the reported reason of a doubly invalid block moves. A Deferred entry is then unverified only when its key is genuinely missing (an unknown or unseeded initializer, a UTXO whose block does not exist yet), which FR14's Deferred already means.
- **(b, rejected)** Pure read-only check functions split out of `apply_transaction`, called by intake. The intra-transaction balance accumulation and the UTXO spend order must then be re-modelled without mutation: mirrored logic.
- **(c, rejected)** A separate intake rule set: two definitions of each rule; an Accepted transaction the next block refuses, or the reverse.
- **(d, rejected)** Signatures first: every replayed confirmed or duplicate transaction costs a verification (209 ms Schnorr, ≈ 12 s BLS) for an outcome that stores nothing.

**D3 — Where the mempool is linked (RATIFIED: (a) here, as a `Blockchain` field with two new capacity const generics; DEC-351).** FR14's outcome names mempool facts (`AcceptedToMempool`, `DuplicateInMempool`), and 7.4 was planned as the first link.
- **(a, recommended)** This story links it (AC10) and does FR31's add-on-accept, the FR33 refusal → Rejected and the key search; 7.4 keeps FR32 steps (1)–(3), the expiry encoding, the verified bit and lookup, `clear()` (E7-13), and the `TopNIter` fix. Moves 7.4's AC1 / AC2, its PRNG / placement note and the E7-16 measurement into this story; epics.md 7.4 is amended. Reasons: the outcomes then mean what they say and every row of the table is testable end to end; the add is one call once the mempool exists.
- **(b, rejected)** Classify against a mempool seam without linking: `AcceptedToMempool` would be returned while nothing is admitted, and Duplicate-in-mempool cannot occur.
- **(c, rejected)** Keep `receive_transaction` a `todo!()` until 7.4 and test an internal `classify`: D24 stays open, and one call is built across two stories.
- Consequence (KB): FR14's Rejected ("cannot become valid") gains FR31's exception — a non-own arrival losing the FR33 draw is reported Rejected, a capacity outcome, not a validity verdict.

**D4 — A registration whose `new_public_key` is already registered (RATIFIED: (b) Already-confirmed; DEC-352; corrected from (a) at the D4 walk-through, 2026-11-27).** FR14 keys Already-confirmed by an identical `new_public_key` but also lists "a genuine `new_public_key` collision" as Rejected, which the key alone cannot tell apart.
- **Fact that decides it:** the proof of possession signs only the new key itself, in the proof domain (DEC-248, `staged_validation.rs:443-448`); it binds neither `new_node_id` nor the initializer. A registered key's registration bytes are on the chain, so any existing node can sponsor a registration of that key under any id, and the same sponsor can honestly re-sign one under a new id when it never saw the first confirmed (radio loss). Neither the id nor the sponsor tells an owner's retry from a copy.
- **(b, recommended)** Already-confirmed whenever the key is registered. Reasons:
  - it is FR14's own key: a registration's uniqueness key is `new_public_key`, so on-chain equivalence is exactly "the key is registered";
  - it matches Duplicate-in-mempool, which also ignores the id: the same transaction is not "duplicate" while pending and "Rejected" once confirmed;
  - nothing is stored either way, and the step's `DuplicatePublicKey` still refuses any block that registers the key twice;
  - no code beyond today's `key_is_registered`.
  - KB: FR14's "genuine collision → Rejected" is dropped from the intake list (it stays block evidence through `DuplicatePublicKey`).
- **(a, rejected; the create-story recommendation)** Already-confirmed only when the key is registered to `new_node_id`, otherwise Rejected. It needs a key → id lookup, reports an honest re-signed retry as invalid, and treats the same key differently in the mempool and on the chain; its premise (a different id means a different party) does not hold under DEC-248.
- **(c, rejected)** Always Rejected: the commonest case, a mesh re-flood of a confirmed registration, would be reported invalid.

**D5 — A UTXO input whose available bit is 0 (RATIFIED: (a) Deferred, signature first, scan only when every UTXO bit is 0; DEC-353).** FR14 does not classify it (KB divergence 8). `resolve_utxo` (`api/step.rs:1258`) reads the bit **before** the block: a bit that is not 1 is `UtxoUnavailable`, which covers two cases — the output was spent on the active chain, or the referenced block holds no such output — and the output's address, the key the input signature verifies against, is read only after it.
- **(a, recommended)** Three parts:
  1. **Equivalence first, only when it can exist.** AC9 step 3 scans for an equivalent only when every UTXO input's bit is 0: an equivalent on the chain spent all of them (the key includes every UTXO reference), so one set bit rules it out with no read. An honest fresh UTXO transaction costs no scan; a resubmitted confirmed one is found as Already-confirmed.
  2. **Signature before the deferral (DEC-350 on the UTXO arm).** In the shared step, a UTXO input whose bit is not 1 still reads its referenced output; if the output exists, the input signature is verified against its address first (`InputSignatureInvalid` → Rejected at intake), and only then is the input `UtxoUnavailable`. Consensus-neutral (the verdict on a block is unchanged; only the reason of a doubly invalid one moves) and attacker-paid (one read and one verification per spent input, only on a block that is invalid anyway; an honest block never carries a spent input). A reference to an output the block does not hold stays unverified: its key is genuinely missing.
  3. **Deferred.** A competing variant spent it, and a switch within `H` can undo the spender and restore the bit (FR23); by sequence, a switch can even replace the referenced block. FR15 re-evaluates it on every chain change (7.5); FR32 step (3) removes it once `block_sequence ≤ S_tail`, at most `W` blocks later (7.4); FR33 eviction bounds it meanwhile.
- **(b, rejected)** Rejected: fails FR14's "no future chain information can cure it" — the switch case above.
- **(c, rejected)** Already-confirmed without the scan: wrong whenever a different input set (a competing variant) spent the output.
- **(d, rejected)** Deferred without the signature-first read: a forged transaction naming a spent output of a known address would enter the mempool unverified, which DEC-350 exists to prevent; it saves one read only on transactions that are not includable anyway.
- **Accepted residual:** a reference to an output that does not exist is Deferred unverified, the same junk class as an unknown initializer; FR33's bounded eviction with own-transaction priority is FR14's answer to it. Rejecting it when the referenced block lies deeper than `H` (no switch can replace it) would add a rule for a class already bounded.

**D6 — The complex-transaction uniqueness key (RATIFIED: (c) split by whether a UTXO input guards the spend; DEC-354; revised from (a) at the D6 walk-through, 2026-11-27).** FR14 keys balance inputs "by their full bytes including (initializer, anchor_sequence, amount, comment)"; read literally, the key includes each input's signature, which under DEC-196 signs the whole transaction with the input signatures zeroed — the outputs, the `vote` and so the implicit fee (`Σ in − Σ out`). Whether the outputs belong in the key depends on what else stops a second inclusion:
- a transaction with **at least one UTXO input** can be included only once, whatever its key: any variant that names the same UTXO is refused by the spent bit (I-22's UTXO side). Its key decides only intake (Duplicate-in-mempool, Already-confirmed);
- a **balance-only** transaction has no such guard: its key is the only thing between a variant and a second debit (AC8's block rule, DEC-349).
- **(c, recommended)** Two forms:
  - **Balance-only:** the ordered balance inputs by `(initializer, anchor_sequence, amount, comment)`; outputs, `vote` and signatures excluded. A complex transaction's fee is implicit, so raising it lowers an output: only a key without the outputs makes a fee-bumped or re-voted variant a duplicate, and its payer is debited once — the protection the transfer key gives (it excludes fee, `vote` and signature). A key collision here fails **closed** (the later variant is refused; the payer notices and re-sends with a new `comment`), never open (money leaving twice).
  - **UTXO-bearing:** the exact bytes (the transaction hash, which the mempool already indexes). Competing variants over the same inputs — a fee bump, a different change output — coexist in the mempool, as FR14 says ("competing variants are legitimate; single-spend is enforced at block inclusion"), and FR45's fee priority picks one; the spent bit refuses the other. Already-confirmed is D5's scan for the identical bytes; a variant whose sibling confirmed is Deferred (spent, D5) until FR32 expiry.
  - Wallet rule for balance-only spends, as for transfers (algorithm doc line 338): two genuinely distinct spends of the same balance inputs need a different `comment` (or anchor), even to different receivers — stricter than the transfer key, which includes the receiver; a wallet sets a fresh `comment` per spend.
  - Independent of the signature backend: today re-signing identical content yields identical bytes (BIP-340 with zero auxiliary randomness, `moonblokz-crypto-lib/src/schnorr_k256_signer.rs:4`, `:256`; BLS signatures are unique). Under (c) only the UTXO-bearing form uses bytes, and there a non-deterministic re-sign merely adds one more competing variant that the spent bit still limits to one inclusion.
- **(a, rejected; the earlier recommendation)** Inputs without signatures for every complex transaction: correct for balance-only, but for a UTXO-bearing one it turns a safe fee bump into Duplicate-in-mempool, contradicting FR14's competing-variant rule, while the spent bit already prevents the double inclusion it would guard against.
- **(b, rejected)** The full input bytes, signatures included, for every complex transaction (FR14's literal text): for balance-only spends a fee-bumped or re-voted variant has a new key, both can be included and every balance input is debited twice (fails open); its correctness would also hang on each backend's determinism.
- **(d, discussed and not chosen)** The signed content without signatures as the key of every transfer and complex transaction (one rule; a fee bump or any change is a new authorisation, the wallet's risk while the original can still land, up to `W` blocks ≈ 5 days). Its only loss against (c) is the protection of a wallet that re-signs changed content of a pending balance-only spend without changing the `comment`; it would also widen the transfer key with the fee and the `vote`.
- **(a″, rejected)** Balance-only key = inputs plus output destinations (receivers / addresses) without amounts: spares the `comment` rule for payments to different receivers, but any destination change (a wallet's "cancel and pay elsewhere") is a new key and fails open — a convenience bought with a double-debit path.
- KB: PRD FR6 / FR14 wording (the two key forms, the fail-closed rationale, the `comment` rule for balance-only complex transactions).

**D7 — A fee-policy or price failure at intake (RATIFIED: (a) Rejected, with the watermark-before-price order; DEC-355).** FR14's Rejected list omits them; with a chain-info program (ID 24 reads the registered-node count) the resolved value can move as the chain grows.
- **(a, ratified)** Rejected. Reasons:
  - **A literal policy** (the defaults: ID 24 = 100, ID 25 = 1, ID 26 = 1000) fails the same way in every later block: Deferred would only hold a dead entry for up to `W` blocks and have FR15 re-evaluate it, signature included, on every chain change.
  - **A registration price is exact, not approximate.** The only chain-info value is the registered-node count (`max_known_node_id + 1`), and a registration is includable only when `new_node_id == max_known_node_id + 1`, so the count at its inclusion is exactly `new_node_id`: the price that will apply is `f(new_node_id)`, fixed by the transaction itself. A mismatch with `new_node_id == max + 1` can never match on this branch.
  - **A registration signed for a later slot** (`new_node_id > max + 1`, with that slot's price) is not a price failure: the watermark makes it Deferred, and when its slot comes its price matches. This needs the order below.
  - The wallet re-signs with the current value; no new state or code beyond the table row.
- **Order (ratified with (a)).** In the shared step a registration's checks run: signature (DEC-350) → watermark (`> max + 1` Deferred at intake, `≤ max` Rejected) → price → balance → key uniqueness. A registration for a later slot is therefore Deferred, never Rejected for its future price.
- **Residual (accepted):** a fee above a program-raised `tx_fee_per_byte_max` that a later, larger network would admit is Rejected; the wallet re-signs. A program reading 7.6's chain-info 2 (the circulating currency, which moves every block) would make prices and fees drift per block, which neither outcome helps — a configuration-design question (O-033).
- **(b, rejected)** Deferred when the resolution read chain-info: a "read" record in `ProjectionChainInfo` beside `declined()`, two classifications of one transaction on literal and program chains, and it wins only the fee-ceiling case above.
- **(c, rejected)** Always Deferred: dead entries for up to `W` blocks with repeated re-evaluation in the common literal case.

**D8 — A registration carries an anchor (RATIFIED: yes, in this story; DEC-356).** Raised by the Project Lead at the D7 walk-through. Today a registration has no `anchor_sequence` (anti-replay is the key's uniqueness plus the watermark), so its mempool expiry is `NO_EXPIRY_SEQUENCE` (mempool `lib.rs:918`): it is the only entry with no bounded lifetime. A stale Accepted registration (a competing one landed first), a Deferred one waiting for a slot that never comes, and one whose key another sponsor registered all stay until FR33 evicts them; FR15 never removes a Deferred entry.
- **(ratified)** `anchor_sequence: u32` in the registration body, at its start (as in the transfer), with the transfer's rules:
  - in a block of sequence `s`: `max(0, s − W) ≤ anchor < s` (Tier 1 upper bound with the transfer's check, AC4's lower bound, the step with the held `W`); block #0's node-#0 registration carries anchor 0 and is exempt like the genesis self-transfer (FR54 (c));
  - at intake: `anchor < S_tail` Rejected, `anchor ≥ h + 1` Deferred (AC9 step 1);
  - in the mempool: the expiry is the anchor (one line in `transaction_expiry_sequence`), so FR32 step (3) (7.4) removes it at most `W` blocks later.
  - Result: **every mempool entry has a lifetime of at most `W` blocks** — transfers and balance inputs by their anchors, UTXO inputs by their referenced sequences (7.4's encoding), registrations by their anchor.
  - It adds no anti-replay (the key does that) and changes neither the watermark staleness nor D7: it bounds how long a dead registration lingers.
- **Cost:** +4 B per registration: 189 → 193 B (schnorr), 221 → 225 B (`bls-min-sig`), 269 → 273 B (`bls-min-pk`); the minimum fee rises by 4 at ID 25 = 1. A wire change; no chain exists, so it is permitted (7.7 precedent). 18 construction sites (chain-types 2, blockchain 15, mempool 1); sizes come from `REGISTRATION_SIZE` everywhere. RAM: none.
- **(rejected)** A 7.4 rule removing registrations whose `new_node_id ≤ max_known_node_id` at each extension, without an anchor: removes the stale Accepted ones at once but bounds neither the Deferred slot-waiters nor the copied-key case, and is a registration-only special rule.
- **(rejected)** Nothing (FR33 only): at low traffic the unbounded entries effectively stay forever, and FR45 block creation (8.3) refuses them again and again.
- KB: PRD FR6 / FR9 / FR14 ("a registration carries no `anchor_sequence`" → the anchor rule), FR54 (block #0's exact description: anchor 0), FR30 / architecture §6.8 (every entry expires), the algorithm doc, the registration layout in the wire-format description.

**Readings (no decision needed; listed so they are visible):**
- **R1 Lock and binding.** The fee and price checks follow `mined_amount` exactly (the same handle, the same served / declined rule, the same sites); FR9's "config-derived Invalid only after the durable lock" is the Tier 1 rule, where AC4's `W` is `Some` only when locked. Intake binds chain-info at the head's post-state, which is `h + 1`'s pre-state (spec §4.6 rule 4 names only the scheduler; KB divergence 7).
- **R2 Fee input size** is `tx.len()`, the serialized length in the payload (FR56).
- **R3 Intake verifies every signature;** the bit-6 skip is block-scoped and never applies to intake.

## Tasks / Subtasks

- [x] **Task 0 — KB** (AC13): moonblokz-info PR (branch `story-7-3-intake`, draft) with the ratified D1–D8 (DEC-349..356), the KB divergences below, and DEC-307's amendment.
- [x] **Task 0b — chain-types** (AC16): the registration's `anchor_sequence` (layout, accessor, builder, offsets, `REGISTRATION_SIZE`, tests); then the mempool expiry line (Task 2).
- [x] **Task 1 — configuration** (AC6): ID 25 default 1; the default test; doc of the min/max accessors (DEC-311 is the consumer's resolution).
- [x] **Task 2 — mempool crate** (AC10, AC16): the all-entries iterator + tests; `transaction_expiry_sequence` returns the registration anchor.
- [x] **Task 3 — blockchain: Tier 1** (AC3, AC4, AC7): `tier1_transaction`; `w: Option<u32>` from `tier1_admit`; the anchor lower bound; `check_no_self_vote` doc.
- [x] **Task 4 — blockchain: step rules** (AC4–AC8)
  - [x] 4.1 `< W` in `locate_utxo_source` + test + docs.
  - [x] 4.2 The anchor lower bound in the step (held `W`).
  - [x] 4.3 The fee predicate and the price check in the step and in Tier 2; new reasons.
  - [x] 4.4 DEC-190 in the step.
  - [x] 4.5 The uniqueness key (one function); the in-block and window duplicate check in `derive_block` (scan frame, read count).
- [x] **Task 5 — blockchain: intake** (AC1, AC2, AC9, AC10)
  - [x] 5.1 The mempool field, `init` in place with the `b"mempool"` sub-seed; the `init_` Miri tests.
  - [x] 5.2 `apply_transaction`'s context parameter; the per-transaction inverse callable alone; the signature check moved before the vote-target, balance and watermark checks (D2 refinement) in all three arms, with a test per arm (a forged transaction with an unknown vote target is Rejected, not Deferred).
  - [x] 5.3 `receive_transaction`: precedence, the reason → outcome table, D4's key check, D5's all-bits-0 scan trigger, admission, `NextCall`.
- [x] **Task 6 — fixtures and tests** (AC6 fixtures, AC12).
- [x] **Task 7 — measurements** (AC14): `footprint.py` reservation lines out; stop and report if a gate fails.
- [x] **Task 8 — gates** (AC15), then KB built figures (AC13), `operating-model-built-check.py`; deferred-work: the `TopNIter` defect (→ 7.4), the hardware scan timing (→ the Epic 12 radio story).
- [x] **Task 9 — review page**: `story-7-3-review.html` + `.gen.py` in the workspace root (KB skill `skills/story-review-html-companion.md`).
  - At-a-glance diagram: the intake pipeline (Tier 1 → mempool key → window scan → dry-run → admission) beside the block step with the new rules.
  - The "algorithmic changes nobody decided" panel.
  - Worked examples in true numbers (schnorr, `W = 500`):
    - (1) A transfer of 101 B at fee 101 on `h = 1 000` (`S_tail = 501`) with anchor 998: Tier 1, no mempool match, a 2-block scan, the dry-run debit 101 + amount and its undo, admitted.
    - (2) The same transfer replayed after inclusion at 1 001: Already-confirmed after 1 read (the walk starts at the head #1 001, which carries it), no signature check; a fee-bumped re-signed variant: Already-confirmed too.
    - (3) A block at 1 002 carrying a transfer with anchor 502 (the window floor): the scan reads only the transaction blocks of 503..1 001.
    - (4) A registration with price 100 against a program price 104 (4 registered nodes): Rejected (D7).

### Review Findings

Code review 2026-11-28 (Blind Hunter, Edge Case Hunter, Acceptance Auditor; full mode against this story). 4 decision-needed (all resolved → PR1–PR5), 8 patch, 3 defer, 15 dismissed.

- [x] [Review][Decision] RD1 — **Resolved (a) + addendum (Project Lead, 2026-11-28):** a future-referenced transaction runs the whole pipeline — Tier 1 judged at its inclusion floor `s'` (highest reference + 1), the mempool key search, the dry-run at `h + 1` (a reference ≥ `h + 1` counts as a genuinely missing key) — capped at Deferred; addendum: a highest reference above `h + W` is Rejected before Tier 1 (a second named exception to FR14's Rejected, beside FR31's; entry lifetime ≤ ~2W). — A future anchor is Deferred before everything else — `tier1_transaction`'s `check_anchor` runs first, and intake maps `AnchorSequenceNotBeforeBlock` / `UtxoInputNotBeforeBlock` to Deferred at step 1: no rest of Tier 1 (self-vote, PoP, `new_node_id == 0`, sums), no mempool key search, no signature. A forged or self-voting transfer, a registration with a garbage PoP, an overspending complex transaction — all admitted unverified (contradicts DEC-350's refinement); an anchor near `u32::MAX` never expires (FR14 has no upper bound). [transaction_intake.rs:133-136, staged_validation.rs:465/470/540] (blind+edge+auditor)
- [x] [Review][Decision] RD2 — **Resolved (a):** the registration's mempool key is `(new_public_key, initializer)`; Already-confirmed stays by key (DEC-352); block creation (Epic 8, FR45) must deduplicate registrations by key. — An unverified Deferred registration copy blocks the honest registration — the PoP binds only the key (DEC-248), so a copy with an unregistered initializer (UnseededActor before the signature) or a future anchor (RD1) is admitted unverified; the honest registration with the same key then answers DuplicateInMempool (DEC-354 key, DEC-350's dedupe-before-verify assumes verified entries). [transaction_intake.rs:140-146, duplicate.rs same_key] (edge)
- [x] [Review][Decision] RD3 — **Resolved (a):** a referenced id ≥ `max_node_count` fails `check_node_id_in_range` / `check_vote_target` with `NodeCountExceeded` (failure path only) → Rejected; a new Tier 1 rule: a complex transaction's UTXO inputs name distinct outputs → Rejected / Tier 1 evidence. — Never-curable inputs classified Deferred — a receiver / vote / initializer id ≥ `max_node_count` (NodeIdOutOfRange / VoteTargetUnknown; the review page's "nobody decided" #6), and a complex transaction spending the same UTXO output twice (no Tier 1 duplicate-input rule; the second input hits `Spent` → UtxoUnavailable). [transaction_intake.rs:38-42, step.rs:1033-1039] (blind+edge)
- [x] [Review][Decision] RD4 — **Resolved:** 4.1 (a) and 4.2 (a) kept (KB rows); 4.3 (c′): a UTXO input whose referenced block lies within the last `H` blocks and whose declared amount or address signature does not match is Deferred (a switch can cure it, FR23), below that zone Rejected; a registered key's signature stays Rejected (the per-node, once-in-a-lifetime fork window is a stated FR14 limit). — Ratify the intake rules built without a decision — a zero-input complex transaction Rejected; a transaction whose UTXO outputs exceed the enforceable per-block cap Rejected; a bit-0 output with a mismatched declared amount Rejected (UtxoAmountMismatch, as for a bit-1 output) rather than DEC-353's Deferred. [transaction_intake.rs:116-130, step.rs:1449-1455] (auditor)
- [x] [Review][Patch] PR1 — RD1 (a) + addendum [transaction_intake.rs step 1]
- [x] [Review][Patch] PR2 — RD2 (a): registration mempool key with the initializer [duplicate.rs same_key]
- [x] [Review][Patch] PR3 — RD3 (a): the node-cap reason in the two range checks; the distinct-UTXO-input Tier 1 rule [step.rs, staged_validation.rs]
- [x] [Review][Patch] PR4 — RD4.3 (c′): a distinct reason for a UTXO address-signature failure, the failing reference handed to intake, the `H`-zone mapping [step.rs, transaction_intake.rs]
- [x] [Review][Patch] PR5 — KB: DEC rows and FR14 / FR9 / DEC-352 / DEC-353 text for RD1–RD4
- [x] [Review][Patch] P1 — A complex transaction's later input signature is not verified before an earlier input's curable check (vote target, balance, spent UTXO) — verify every resolvable input signature first (DEC-350 refinement); the one-input test misses it [step.rs:1004-1039]
- [x] [Review][Patch] P2 — `already_confirmed` treats an `ancestor_at` read error as "not spent" → `Ok(false)`, so the scan-fault cap is bypassed for UTXO-bearing transactions [transaction_intake.rs:209-215]
- [x] [Review][Patch] P3 — `inclusion_floor`'s registration arm is dead (registrations never reach it) [duplicate.rs:31-32] — resolved by RD1: the arm is now live (a future-anchored registration's Tier 1 is judged at its inclusion floor)
- [x] [Review][Patch] P4 — The scan never reads block #0 (floors ≥ 1), though #0's node-#0 self-transfer sits *at* anchor 0: a replay of it in `s ≤ W` is not a duplicate on a chain with `tx_fee_per_byte_min = 0` [duplicate.rs window_floor, inclusion_floor]
- [x] [Review][Patch] P5 — AC5's doc updates missing: `resolve_utxo` item 2 still says "must not exceed `W`" / "at or above `S_tail`"; `forward.rs:47` still says `≥ s − W` [step.rs:1400-1402, forward.rs:47]
- [x] [Review][Patch] P6 — Mempool: `EntryIter`'s doc still says "eligible (non-deferred)"; test comment `// 1000 / 189` (AC16) [moonblokz-mempool lib.rs:755, :1947]
- [x] [Review][Patch] P7 — Completion Notes: AC1's `restart_refused`-never-Ready check unrecorded; AC14's `IndexEntry` = 32 B and why the 2 KB scan frame does not raise the peak (+40 / +296 / +40, not ≈ `MAX_BLOCK_SIZE`) unrecorded [this file]
- [x] [Review][Patch] P8 — AC12 test gaps: Tier 2 fee / price on a real side block (skip of a chain-info-bound value, judgement of a literal one); the scan stopping at a window-anchored pass's `a`; the new rules refusing on a switch replay and on the FR3 pass, with NFR5 `assert_same_state` pass vs head extension; Tier 1 `w = None` while tentative / `Some` once locked, end to end; dry-run identity after every outcome; intake rows: a key copied under another initializer, a fee-bumped balance-only complex duplicate, a registration anchored at `S_tail` / `S_tail − 1`, a later-slot registration accepted once the slot arrives, price +1, an inverted fee range, DEC-190 before the second registration, a receiver above the watermark, a dry-run read fault, the overflow reasons [tests/rules.rs, tests/intake.rs; deferred-work 909 entries move here]
- [x] [Review][Defer] W1 — Included transactions stay in the mempool (no FR32 reconciliation yet): a resubmitted confirmed transaction answers DuplicateInMempool and holds capacity [transaction_intake.rs:141-147] — deferred, Story 7.4 (FR32)
- [x] [Review][Defer] W2 — The duplicate scan's CPU cost is O(n·m·W) `same_key` comparisons per applied block (the in-block check O(n²)); reads are bounded, comparisons are not timed [duplicate.rs:134, :186-189] — deferred, the Epic 12 radio story's hardware timing
- [x] [Review][Defer] W3 — `init_is_equivalent_to_new` compares only the mempool's entry count and byte usage (the sub-seed is not observable) [tests/genesis.rs:270] — deferred, no accessor without production cost

## Dev Notes

### Code map
- **intake:** `receive_transaction` `api/calls.rs:82-91`; `next_parent_recovery_call` `:114`; `is_ready` `api/genesis.rs:639`; outcomes `api/outcomes.rs:15` (`NextCall`), `:24` (`CallResult`), `:156-161`; `active_snake_chain_window` `api/calls.rs:215`.
- **step:** `transaction_fee` `api/step.rs:17-56`; `derive_block` `:153-434` (size `:177`, `mined_amount` `:220`, transaction loop `:326-352`); `mined_amount_mismatch` `:498-505`; `apply_transaction` `:642-810` (transfer `:657-718`, registration `:719-797`, watermark gate `:749-753`, `DuplicatePublicKey` `:773`); `apply_complex` `:817-942`; `invert_transactions` `:954`; `invert_complex` `:996`; `check_vote_target` `:1048`; `verify_tx_signature` `:1145`; `verify_balance_input` `:1180`; `verify_input_signature` `:1208`; `resolve_utxo` `:1258`; `locate_utxo_source` `:1297-1316`; `utxo_output_of` `:1324`; `is_fr36_exempt` `:1342`.
- **Tier 1 / 2:** `tier1_gate` `staged_validation.rs:284`; anchors `:425`, `:504`, `:512`; `complex_has_output` `:486`; `is_genesis_zero_shape` `:645-675`; `check_no_self_vote` `:684-699`; caller `api/admission.rs:92`; `tier2_check` `api/forward.rs:56` (comment `:51-55`, `mined_amount` `:71-77`).
- **state:** `node_info.rs` `max_known_node_id` `:245`, `balance_of` `:214`, `public_key_of` `:222`, `key_is_registered` `:234`, `is_seeded` `:145`; `BlockEntry` `blocks.rs:138`, `payload_type()` `:248`, `utxo_available` `:805`; `ancestor_at` `api/mod.rs:798`; `ValidationReason` `api/mod.rs:229-330`; `UtxoSpendError` `:213`; `Projection::COMPLETE` `:409`.
- **chain-info:** `chain_info_at_head` `api/chain_config.rs:577`; `projection_chain_info` `:588`; `ProjectionChainInfo` `:606-632`; `active_chain_length` `:417`; `enforceable_block_size_limit` `:531`.
- **configuration:** registry `lib.rs:497`, `:534`, `:542-544`; accessors `:1238`, `:1252`, `:1259`; `with_chain_info` `:1099`; `ChainInfoSource` `:399-402`; `accept_content` min/max `:1690-1696`; test `tests.rs:162-187`.
- **mempool:** `IndexEntry` `lib.rs:50-66`; `Mempool` `:109-128`; `init` `:162`; `try_add` `:298`; `insert_tx` `:334`; `find_by_hash` `:559`; `TopNIter` `:770-856`.
- **chain-types:** `TransactionView` `transaction.rs:130` (`from_bytes` `:141`, `len` `:172`, `hash` `:163`); `NodeTransferView` `:261-284`; `RegistrationView` `:290-315`; `ComplexTransactionView` `:319-341`; `UtxoInputView` `:504-521`; `BalanceInputView` `:528-545`; sizes `:36`, `:39`.
- **fixtures:** `api/tests/fixtures.rs` transfers fee 1 (`:33`, `:119`, `:144`, `:995`, `:1248`), fee 0 (`:632`, `w6_clean_block`), registrations price 50 / fee 1 (`:228`, `:933`), genesis `:109-110`, complex `:697-756`; `ready_genesis` `:888`, `ready_genesis_w6` `:900`.

### Pitfalls
- **Fixtures and the new default.** With ID 25 = 1 a fee of 1 fails every transfer (101 B). The registration fixtures carry price 50 while ID 24 defaults to 100: declare the price or use 100. Re-derive the balance / fee expectations the crediting tests compute.
- **The dry-run must restore on every path.** `apply_transaction` can fail after a partial complex effect; the existing per-complex inverse counts `(inputs, outputs)` applied. Test the restore with a failing second input.
- **No `idx` at intake.** Error construction carries `block_idx`; intake discards it. `signatures_accepted(idx)` must be `false` at intake.
- **The scan reads along the applied block's own ancestry,** not the active-chain index: the switch replay and side branches must see their own branch.
- **`W` read failures.** `active_chain_length()` is `Option`; without a configuration the bound is not applied (pre-genesis paths).
- **`u32` underflow** in `s − W` and the scan's lower bound; anchors can be 0.
- Never hard-code `SIGNATURE_SIZE`, `PUBLIC_KEY_SIZE`, `HEADER_SIZE`, transaction sizes (three schemes). A test holding many `Blockchain` values overflows the test thread (6.6); with the mempool inside `Blockchain` (+24 KB) more tests may need a larger-stack thread.
- Mutation runs: back up and byte-compare mutated sources; restore with a fresh mtime; parse `cargo test` without `-q`; never trust a killed run.

### KB divergences found at create-story (fix in Task 0)
1. Architecture §6.8 (line 772) says freshness `block_sequence ≥ S_tail`; FR14 / DEC-196 say `> S_tail`.
2. Mempool lookups are by hash; FR14 Duplicate-in-mempool is by uniqueness key (AC10 adds the key search; architecture §6.8 and FR30 wording).
3. The transfer key excludes `fee` and `vote` without saying why (D6's rationale; PRD FR14).
4. The complex key's "full bytes" (D6).
5. PRD FR56's body still says "an inverted range is resolved per DEC-083"; DEC-311 is only in the changelog, the ID 26 row and I-36.
6. FR14's Rejected list omits the fee policy, the price and DEC-308's no-output rule (D7; DEC-085, DEC-308, DEC-312).
7. No binding site is named for intake (R1; spec §4.6 rule 4).
8. A spent UTXO input is classified nowhere (D5).
9. System-constraints §3.2 prose (line 156) still cites margins "3 649 / 4 499 / 2 857 B"; the table says 19 479 / 20 995 / 19 461 B.
10. FR31's eviction-loss Rejected vs FR14's Rejected definition (D3 consequence).
11. I-22 lists "T3; pass"; the pass trusts below its segment start (AC8; D31's trust model).
- Plus: DEC-307's mechanism (D1); epics.md 7.4's AC1 / AC2 / notes move here (D3, done in epics.md 2026-11-28); FR14's registration "no anchor" and the key forms (D6, D8); FR14's "genuine collision → Rejected" dropped from intake (D4); FR54's block-#0 description gains the registration anchor 0 (D8).

### Measurement method (12.1 / 12.2 / 7.1 / 7.7)
- `footprint.py --scheme S --json` (node ELF: `blockchain_task::POOL`, peak, margins, `max_nodes_fit`); compare base and branch in the **same checkout path**. `-Z emit-stack-sizes` reports 0 B for some large M0+ frames — read prologues.

### Knowledge-base scope
- PRD FR6, FR9, FR10, FR14, FR30, FR31, FR54, FR56; configuration specification §4.1 (IDs 24–26), §4.5 rule 6, §4.6 rules 4–5; operating model I-13, I-22, I-36, I-45, I-55, line 39, §7.7; architecture §6.8; algorithm doc (anchor / key lines 307–338, 424); system-constraints §3; decision register DEC-009, DEC-083, DEC-085, DEC-174, DEC-181, DEC-190, DEC-196, DEC-223, DEC-305, DEC-307, DEC-308, DEC-311..314, DEC-340.

### Out of scope
- FR32 reconciliation, expiry encoding, the verified bit and its block-derivation skip, `clear()` (7.4). FR15 re-evaluation and the FR13 addendum (7.5). Block creation's anchor selection (DEC-174 selection half, 8.3). The bridge's parse mapping (DEC-313, Epic 12 radio story). `submit_local_transaction` (10.5). The circulating currency (7.6).

### Branch and PR flow
- No worktree. Branch `story-7-3-intake` off `main` in each touched repository (`moonblokz-info`, `moonblokz-chain-types`, `moonblokz-configuration`, `moonblokz-mempool`, `moonblokz-blockchain`, `moonblokz-node-rp2040`). Draft PRs against `main`, never stacked; the KB PR first.

### References
- `_bmad-output/planning-artifacts/epics.md` — Epic 7 header (E7-5, E7-9..E7-12), Story 7.3 and its reconciliation notes, Story 7.4 notes (mempool API, placement).
- `moonblokz-info/moonblokz-decision-register.md` — the DEC rows above.
- `moonblokz-info/moonblokz-blockchain-prd.md` — FR6 (line 174), FR9 (177), FR10 (189), FR14 (193), FR31 (228), FR54 (261), FR56 (265).
- `moonblokz-info/moonblokz-configuration-specification.md` — §4.5 rule 6 (238), §4.6 (276–288).
- `moonblokz-info/moonblokz-blockchain-operating-model.md` — I-13 (118), I-22 (146), I-36 (181), I-45 (138), I-55 (158).
- `_bmad-output/implementation-artifacts/deferred-work.md` — D24, D31 (and line 200, Decision #4), D47, D58, 556, 557, 587, 860.
- `_bmad-output/implementation-artifacts/7-2-…md`, `7-7-…md` — the pre-state source, frames, measurement, test patterns.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), Claude Code; KB edits and the review page by subagents of the same model.

### Debug Log References

- Mutation runs: `_tmp/mut/run.py` pattern (back up, apply, `cargo test` without `-q`, restore with a fresh mtime, byte-compare).
- Footprint JSON per scheme, base (`main`) and branch, same checkout path: `story-7-3-review.footprint.json` (workspace root).

### Completion Notes List

- **Branches / draft PRs (against `main`, not stacked):** chain-types #14, configuration #15, mempool #6, blockchain #49, node-runtime #3, node-rp2040 #4; KB moonblokz-info #98.
- **AC16 / D8:** the registration body opens with `anchor_sequence`; `REGISTRATION_SIZE` 193 / 225 / 273 B; Tier 1 applies the transfer's anchor rules; block #0's genesis shape pins anchor 0 (new `RegAnchor` mutation case); the mempool's registration expiry is its anchor.
- **AC3 / AC4:** `tier1_transaction` is the one per-transaction Tier 1 (the block gate's loop and intake); `tier1_gate` takes `w: Option<u32>` = `enforceable_active_chain_length()` (new accessor, `Some` only once durably locked); `check_anchor` applies DEC-174 to transfers, balance inputs and registrations; the step checks the held `W` (`anchor_below_window`).
- **AC5:** `locate_utxo_source` refuses a distance `≥ W`; `utxo_distance_bound_is_exactly_w` became `utxo_distance_bound_is_below_w` (`W − 1` accepted, `W` refused); the trusted-below-anchor tests moved from 86 to 87.
- **AC6:** `fee_violates` (pure; inverted range admits no fee by construction — the explicit branch was an equivalent mutant and was removed), `fee_out_of_policy`, `registration_price_mismatch`, resolved at the **block's** pre-state: `BlockDerivation::chain_info_count` (`registered_count(served)`) is taken once before the transaction loop, so a registration earlier in the block does not move a later transaction's bounds (DEC-312; spec §4.6 rule 4); Tier 2 judges both with a declined count (`None`); zero-input carry-forwards and block #0 exempt. ID 25 default 1.
- **AC7:** `node_zero_self_votes` under the watermark gate's condition; the transaction's own pre-state (an earlier registration of the same block counts).
- **AC8:** `api/duplicate.rs` — `same_key` (DEC-354's two complex forms), `is_balance_only`, `inclusion_floor`, `block_carries_duplicate` (in-block pairs + `ancestry_carries`), `ancestry_carries` (one `#[inline(never)]` frame, 2 KB buffer, non-transaction blocks skipped by the cached payload type, test counter `DUPLICATE_SCAN_READS`). Run in `derive_block` before the transaction loop; a window-anchored pass stops at its segment start; every scan (block and intake) stops at `s − W + 1` (`window_floor`), whatever a candidate's own anchor or UTXO reference claims — the bound on the scan's cost before the step's DEC-174 check.
- **Check order (D2 refinement, D5, D7):** intrinsic rejects first (the fee at the block's pre-state, DEC-190, the anchor bound), then the missing-key checks, the signature, then the curable checks; a registration's watermark precedes its price; `resolve_utxo` returns `UtxoSpendError::Spent(address)` for a bit-0 output the block holds, and the step verifies the input before `UtxoUnavailable`.
- **AC9 / AC10:** `api/transaction_intake.rs` (`classify_and_admit`, `classify_transaction`, `already_confirmed`, `outcome_of`, `exceeds_block_room`); `apply_transaction` takes the parent; `invert_transaction` is the per-transaction inverse (shared with the block undo). The mempool is a `Blockchain` field with two const generics, built in place with the `b"mempool"` sub-seed; the test-only `new` builds it through the crate's `init`; `init_is_equivalent_to_new` compares its observable state.
- **Scan read fault (DEC-350):** a failed read in the already-confirmed scan no longer short-circuits to Deferred — the dry-run still runs, so a forged transaction is Rejected and a valid one is capped at Deferred (a Deferred entry stays unverified only when its key is missing).
- **Built without a decision (raise at code review):** a zero-input complex transaction is Rejected at intake; a transaction whose own UTXO outputs exceed the enforceable per-block cap is Rejected at intake. Listed on the review page's "nobody decided" panel and in deferred-work.
- **Fixtures (AC6):** the suite runs at the registry defaults — transfers pay `TEST_TRANSFER_FEE` (= size), registrations price 100 and `TEST_REGISTRATION_FEE`, complex transactions `CX_FEE` (1 000); DEC-190 in fixtures: node #0 votes 0 only while alone, node #1 (funded with `NODE_ONE_FUNDS` by the registering block or a mint) casts the votes for node #0, which keeps every vote effect. One test changed its fact-block creator (K = 4 → 5: node #4 became the top on the support chain whose registrations now vote for node #1).
- **Tests (per scheme):** blockchain 673 after the code review (616 on `main`; 648 at dev-story end; new `rules` 16 + 2 + 7, `intake` 14 + 6 + 10 — 25 at the code review, plus fixture-driven rewrites), mempool 34, configuration 72 + 1 and config-encoder 32, chain-types 109 + 9, node-runtime 7. Clippy `-D warnings` clean everywhere; `cargo fmt --check` clean in all six repositories.
- **Mutation pass:** 26 mutants over the new rules, 24 killed, 2 equivalent (the removed inverted-range branch; the watermark mapping's `>` vs `>=`). One survivor (the UTXO scan skip) led to a new read-count test. After the self-review fixes, 6 more (fee / price at the running count, the scan fault short-circuit and its omission, each scan floor unclamped): all killed, two of them only after the fee-max and intake read-count tests were added.
- **AC14 measurements** (`footprint.py`, same path, `main` → branch; schnorr / `bls-min-sig` / `bls-min-pk`): static RAM +24 304 B each (the mempool object, replacing the 24 883 B reservation row, removed from `footprint.py`; the probe uses the node's capacities); node flash +4 024 / +12 984 / +5 128 B (after the code-review fixes; +3 784 / +12 592 / +4 236 B before); node peak +40 / +296 / +40 B; margins 19 479 → 20 008 / 20 995 → 21 204 / 19 461 → 19 990 B; `max_nodes_fit` 1 416 / 442 / 509; every gate passes. `receive_transaction` is not linked by the node yet, so its stack is not in the peak (Epic 12 radio story).
- **AC1 restart check:** `restart_refused` is set only on the refusal paths of `initialize_from_storage` that return before the tree rebuild, so the node stays Collecting; from then on `receive_block` (`admission.rs`, `Rejected(Unstorable)`) and `receive_support` reject everything, so no FR2 / FR3 path can lead it to Ready — Ready is entered only by `process_genesis` and the guarded Processing → Ready transition. Intake on such a node answers `NotReady`.
- **AC14 additions:** `IndexEntry` = 32 B (the measured mempool object, 24 304 B = 20 160 B compact buffer + 128 × 32 B index + 48 B fields). The 2 KB `ancestry_carries` frame (`#[inline(never)]`) runs in `derive_block` before the transaction loop and returns before the step's deeper signature and vote-engine frames are entered, so it is not on the deepest path: the measured node peaks moved +40 / +296 / +40 B, not ≈ `MAX_BLOCK_SIZE`.
- **Code review fixes (2026-11-28, RD1–RD4 → DEC-357..361, P1–P8):**
  - Intake step 1 (`classify_transaction`): DEC-223 size, no zero-input complex (DEC-360), the `h + W` horizon (a highest reference above it Rejected), then Tier 1 at `max(h + 1, inclusion_floor)` — a future-referenced transaction runs the key search, the scan and the dry-run, and is capped at Deferred (DEC-357); the dry-run's `UtxoUnresolvable` for a reference ≥ `h + 1` is Deferred.
  - `same_key`'s registration arm compares `(new_public_key, initializer)` — only the mempool search reaches it (DEC-358).
  - `check_node_id_in_range` / `check_vote_target` answer `NodeCountExceeded` for an id ≥ `max_node_count`, on the failure path only; Tier 1 `DuplicateUtxoInput` (DEC-359).
  - `ValidationReason::UtxoSignatureInvalid` (the UTXO input's address signature; `InputSignatureInvalid` is the balance input's); `BlockDerivation::failed_utxo_ref` hands the failing reference to intake, which defers an amount / address-signature mismatch at `ref ≥ h − H + 1` (FR58's switch bound) and rejects it below (DEC-361).
  - `apply_complex` in two passes: pass 1 verifies every input signature whose key is known and resolves every UTXO input (its one read), remembering the first curable failure; pass 2 runs the curable checks and the effects in order, a UTXO spend re-finding its block by the RAM ancestor walk — no second read, the inverse unchanged (P1).
  - `already_confirmed` returns `Err` on a broken ancestry walk (P2); the scan floors include block #0 while `s − W ≤ 0` (its genesis self-transfer sits at anchor 0; `inclusion_floor` 0 for a highest reference 0, `window_floor` 0) (P4).
  - Docs: `resolve_utxo` item 2 and `forward.rs`'s Tier 2 doc (`≥ s − W + 1`, DEC-196); the mempool's `EntryIter` doc and the `1000 / REGISTRATION_SIZE` comment.
  - Tests: 8 review tests (intake: `a_future_reference_is_judged_in_full`, `a_registration_copy_under_another_sponsor_does_not_block_it`, `what_no_chain_can_create_is_rejected`, `a_later_forged_input_is_not_hidden_by_an_earlier_curable_one`, `a_broken_walk_in_the_utxo_precheck_is_a_fault`, `utxo_content_is_final_below_the_switch_bound`; rules: `the_genesis_self_transfer_is_in_the_scan`, `an_id_at_the_node_cap_can_never_exist`), and P8's 17 AC12 tests (Tier 2 fee / price on a real side block, the scan at a window-anchored pass's segment start, the new rules on a switch replay and on the FR3 pass, NFR5 pass = head extension, Tier 1 lock gating, dry-run identity after every outcome, and the intake rows). Six existing tests followed the decisions (the node-cap id, the UTXO signature reason, the in-transaction double spend now Tier 1, the genesis read in the scan count, the forged spend inside the switchable zone, a future UTXO fixture's fee). Mutation: 14 mutants over the fixes plus the test agent's 9, all killed.
  - P8 notes: through the FR3 pass the scan can never reach below the segment start `a` (`a`'s parent is `NONE_REF`), so `below` is pinned by a direct call; `BalanceOverflow` is unreachable with fixture balances.
- **AC15 gates:** all listed gates ran green per scheme, including `cargo +nightly miri test init_` (blockchain 6, mempool 2) and the empty `cargo tree` embassy/alloc check; the node-runtime thumbv6m release builds; the node-rp2040 release builds and clippy.
- **AC13:** KB #98 carries D1–D8 and the eleven divergences; the built statuses and measured figures are added at the end of dev-story. `operating-model-built-check.py` runs after the story is set `done`.

### File List

- moonblokz-chain-types: `src/transaction.rs`, `docs/block-data-structure.md`
- moonblokz-configuration: `src/lib.rs`, `src/tests.rs`
- moonblokz-mempool: `src/lib.rs` (incl. the code-review doc fixes)
- moonblokz-blockchain: `Cargo.toml`, `src/staged_validation.rs`, `src/approval.rs`, `src/prng.rs`, `src/intake.rs`, `src/api/{mod,step,duplicate,transaction_intake,forward,calls,outcomes,genesis,chain_config,admission,acquisition,evidence,fact,proposer,restart,support,switch,window}.rs`, `src/api/tests/{mod,fixtures,rules,intake,acquisition,admission,chain_config,crediting,evidence,fact,forward,genesis,late_hold,restart,support,switch,utxo,window}.rs`
- moonblokz-node-runtime: `src/lib.rs`, `src/tests.rs`
- moonblokz-node-rp2040: `src/main.rs`, `tools/footprint/footprint.py`, `tools/footprint/probe/src/main.rs`
- moonblokz-info (KB #98): decision register, PRD, FR digest, operating model, algorithm docs, architecture, configuration specification, system constraints, concept, glossary, ADR-016
- workspace: `story-7-3-review.footprint.json`, `story-7-3-review.gen.py`, `story-7-3-review.html`
- `_bmad-output`: this story file, `sprint-status.yaml`, `deferred-work.md`, `planning-artifacts/epics.md` (7.4 amendment)

## Change Log

- 2026-11-27 — create-story: context, AC1–AC15, D1–D7 (awaiting ratification), KB divergences.
- 2026-11-27 — D1 (a) ratified by the Project Lead → DEC-349.
- 2026-11-27 — D2 (a) ratified with the signature-first refinement → DEC-350.
- 2026-11-27 — D3 (a) ratified (field ownership, two capacity const generics) → DEC-351. D4 recommendation corrected from (a) to (b) (the PoP binds only the key, DEC-248).
- 2026-11-27 — D4 (b) ratified → DEC-352. D5 recommendation refined (the signature before the UTXO deferral, the all-bits-0 scan trigger).
- 2026-11-27 — D5 (a) ratified → DEC-353.
- 2026-11-27 — D6 recommendation revised from (a) to (c) at the Project Lead's question on the outputs: the key form depends on whether a UTXO input guards the spend.
- 2026-11-27 — D6 (c) ratified → DEC-354 (option (d), the signed content without signatures for transfers and complex transactions, was discussed and not chosen).
- 2026-11-28 — D7 (a) ratified with the watermark-before-price order → DEC-355; D8 (the registration anchor, raised by the Project Lead) ratified → DEC-356; AC16 added. All decisions settled.
- 2026-11-28 — dev-story: Tasks 0–8 built (six repositories, draft PRs); review page and KB built figures in progress.
- 2026-11-28 — dev-story self-review: fee / price at the block's pre-state, the scan bounded by the window, the scan read fault verified by the dry-run, doc drift (AC7 `check_no_self_vote`, the step order, two reason docs); re-measured; review page regenerated; status → review.
- 2026-11-28 — code review: 4 decisions ratified (RD1 (a) + the `h + W` addendum, RD2 (a), RD3 (a), RD4.1/4.2 (a), RD4.3 (c′) → DEC-357..361), 8 patches and the decision patches applied, 3 deferred; KB #98 updated; status → done.
