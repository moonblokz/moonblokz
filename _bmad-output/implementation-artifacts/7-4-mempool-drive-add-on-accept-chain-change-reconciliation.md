# Story 7.4: Mempool Drive — Chain-Change Reconciliation & the Verified-Entry Signature Skip (FR32, FR31; FR30, FR33, FR9; DEC-309, DEC-315, DEC-351, DEC-354, DEC-356, DEC-357)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 RATIFIED (a) → DEC-362; D2 RATIFIED (a) → DEC-363; D3 RATIFIED (a) → DEC-364; D4 RATIFIED (a) → DEC-365; D5 RATIFIED (c) → DEC-366; D6 RATIFIED (a) → DEC-367; D7 RATIFIED (a) → DEC-368 (Project Lead, 2026-11-28). The DEC-361 question: FR14's third named exception RATIFIED → DEC-369. All decisions settled.** Dev-story starts with Task 0 (the KB PR that records the ratified decisions and fixes the divergences below). Register numbers: D1–D7 are **DEC-362..368**, the FR14 wording **DEC-369**, the code review's RD1 **DEC-370**; the next free number is **DEC-371**; the next open item is **O-050** (verified: the register's maximum is DEC-361 / O-049; the 7.3 story header's "Next DEC-357" is stale).
> - **D1 (a), DEC-362** step (2) removes what FR14 would now answer **Already-confirmed** for: a transfer or a balance-only complex transaction by its DEC-354 key, a UTXO-bearing one by its exact bytes, a registration by `new_public_key` **alone**, whichever sponsor (DEC-352's chain rule, not DEC-358's mempool key).
> - **D2 (a), DEC-363** step (3) applies the **block rule for `s = h + 1`**, the same rule as the step and intake (`anchor < s − W`, UTXO `s − block_sequence ≥ W`). It equals the KB's "`< S_tail` / `≤ S_tail`" in every reachable Ready state (DEC-209's admissibility keeps the window exactly `W` once matured), so the KB wording stands. The rule is a blockchain predicate over a generic crate `remove_where`. The crate's stored `expiry_sequence` goes (`IndexEntry` 32 → 24 B, **−1 024 B static RAM**).
> - **D3 (a), DEC-364** the verified bit is set exactly when an entry is admitted Accepted (`is_verified = !is_deferred` at add; revised 2026-11-28 from "dry-run `Ok`"). It is consulted in every Ready Tier-3 derivation of a block with a slot, never at intake, by full hash. It covers every signature the step checks for that transaction. It is cleared for every entry at the first undo of the active head, and by `clear()`.
> - **D4 (a), DEC-365** hook sites:
>   - (1) the infallible tail of `undo_committed_block`;
>   - (2) the tail of `commit_block`;
>   - (3) once at each completion: `promote_head_extension`, `commit_switch`, and the end of a restore that kept or deleted.
>
>   The mempool is not journaled across a failed switch: FR33 evictions and same-key variant swaps stand.
> - **D5 (c), DEC-366** a competing UTXO-bearing variant **stays** until step (3), as PRD FR32 / DEC-354 say, but step (2) marks it **Deferred**: the entries sharing a `(block_sequence, output_index)` UTXO input with the block's transactions. That is what FR14 answers for it now (DEC-353: spent → Deferred), so it is hidden from FR45 / FR13 / FR43 and can still be revived by a switch.
> - **D6 (a), DEC-367** ordinary entries stay ordinary across a switch (only their verified bit clears). "Ordinary" means "was admissible", not "is valid now". FR45 / 8.3 dry-runs at assembly anyway.
> - **D7 (a), DEC-368** the `TopNIter` fix: strict-successor iteration over the existing total priority order. The 32 B bitmap goes, and the fix works for any `MAX_ENTRIES`.
>
> **Baselines (2026-11-28, `main`, all 7.3 PRs merged and branches deleted):**
>
> | Repository | `main` |
> |---|---|
> | `moonblokz-blockchain` | `a353036` |
> | `moonblokz-mempool` | `a49bf40` |
> | `moonblokz-configuration` | `529ca62` (untouched) |
> | `moonblokz-chain-types` | `aa14006` (untouched) |
> | `moonblokz-vote` | `f03bf82` (untouched) |
> | `moonblokz-node-runtime` | `41863ac` (build gate only) |
> | `moonblokz-node-rp2040` | `0164110` (footprint run) |
> | `moonblokz-info` | `b9784d3` |
>
> - Footprint baseline (Story 7.3 final): mempool object 24 304 B = 20 160 + 128 × 32 + 48; margins 20 008 / 21 204 / 19 990 B (schnorr / `bls-min-sig` / `bls-min-pk`); `max_nodes_fit` 1 416 / 442 / 509. Re-measure `main` first, from the same checkout path.

## Story

As a blockchain-module developer,
I want the FR32 chain-change reconciliation to issue the mempool mutation calls at the per-block step and its inverse, and the mempool to remember which entries had their signatures verified against the current active chain,
so that the mempool tracks confirmation and window state across head extensions, chain switches and failed-switch restores without a timer, and a block made of verified mempool entries is derived without re-verifying their signatures (209 ms per Schnorr transfer, about 12 s per BLS verification on the RP2040, DEC-249).

## Context

What the source has today (`main` above):

- **The link (7.3, DEC-351).**
  - `Blockchain` owns `mempool: Mempool<MEMPOOL_COMPACT_BYTES, MEMPOOL_MAX_ENTRIES>` (`api/mod.rs`). It is built in place in `Blockchain::init` with the `b"mempool"` sub-seed (`api/genesis.rs` `MEMPOOL_SEED_LABEL`).
  - `classify_and_admit` (`api/transaction_intake.rs`) calls `try_add(tx, transaction_fee(&tx, false), is_deferred)`.
  - `classify_transaction` searches every entry through `entries_iter` with `same_key`.
  - Nothing removes an entry except FR33 eviction. A transaction included in a block stays, so a resubmission answers `DuplicateInMempool` (7.3 review W1, owner 7.4).
- **The mempool crate** (`moonblokz-mempool/src/lib.rs`).
  - `IndexEntry { start: u32, length: u32, hash_crc32: u32, transaction_fee: u64, expiry_sequence: u32, is_deferred: bool, is_own: bool }`: 26 B of fields padded to 32 B. `Option<IndexEntry>` is 32 B through the bool niche.
  - `expiry_sequence` is written by `insert_tx` from `transaction_expiry_sequence` and is never read (`#[allow(dead_code)]`).
    - Its doc repeats the false claim that UTXO sequences are "known only to the blockchain" (`UtxoInput` carries `block_sequence`).
    - `NO_EXPIRY_SEQUENCE` (`pub const`) has no user outside the crate.
  - `is_own` is read by eviction and `priority_precedes`, but still carries a stale `#[allow(dead_code)]`, as does the struct-level allow on `Mempool` ("prng consumed by Story 2.2").
  - `confirm_by_block_acceptance(&BlockView)` removes by **byte equality** (rejected by DEC-309). It has no caller outside the crate's tests.
  - `recheck_eligibility` is balance-only. FR15 retires it in 7.5 (DEC-314); it stays untouched here.
  - `compact_after_removal` is the one compaction, O(entries²), and runs after every removal batch.
  - There is no removal function, no `clear()`, no verified bit and no lookup returning an entry's flags.
  - `TopNIter.yielded_bits: [u64; 4]` covers 256 slots. `MAX_ENTRIES` may reach `u16::MAX`, so `top_n_for_exchange` indexes out of bounds once it reaches slot 256 (deferred-work, 7.3 create-story, owner 7.4). Production uses 128. `top_n` has no consumer yet (Epic 8 / 10.4).
- **The per-block step and its inverse** (`api/step.rs`, `api/switch.rs`).
  - `commit_block(view, idx, derivation)` is the infallible-after-vote tail. It credits the creator, moves seed sources, sets the block's available-UTXO bits and marks bit 6 (`mark_signatures_accepted`). It is reached from:
    - the direct extension (`api/admission.rs`, after `persist`);
    - `apply_stored_child` (`api/forward.rs`). That one site serves Trigger A's stored children (`drive_forward_extension`), the switch's forward walk and the restore's re-apply (`api/switch.rs` `switch_toward` / `restore_original`);
    - the FR3 pass (Processing; the mempool is empty there, see below).
  - `undo_committed_block` (`#[inline(never)]`, its own read buffer, fallible preparation, then infallible effects) is the exact inverse. It is reached only through `undo_active_head`, from the switch's backward walk and from `restore_original`.
  - `promote_head_extension` (`api/forward.rs`) runs once per promoted Trigger A block, direct or stored child.
  - `commit_switch` runs once per completed switch. `restore_original` ends in `Kept` / `Deleted`, or `stop_restore` → `RestoreFailed` → `reenter_collecting` (DEC-205).
  - The doc comments at `switch_toward` ("Story 7.4 wires the mempool into the walk's three FR32 points … the restore carries the same hooks"), at its backward / forward loops and at `commit_switch` mark the sites.
- **Signature checks in the step.** `apply_transaction` / `apply_complex` verify, each guarded by `!self.signatures_accepted(idx)` (bit 6, Story 6.7 D2):
  - the transfer's and the registration's `verify_tx_signature`;
  - every balance input's `verify_balance_input`;
  - every UTXO input's `verify_input_signature` against the referenced output's address (DEC-332 / DEC-334).

  Intake runs `apply_transaction` with `idx = NONE_REF`, so bit 6 never skips there. `test_seams::TX_SIGNATURE_VERIFICATIONS` counts both kinds of verification.
- **The window rules** the step already owns:
  - `anchor_below_window(anchor, seq)`: `anchor < seq − W`, with no bound at `seq == 0` or without `W`;
  - `locate_utxo_source`: refuses `consuming_seq − block_sequence ≥ W`.

  Intake judges `s = h + 1` with them.
- **`reenter_collecting`** (`api/switch.rs`) resets every projection, but leaves the mempool as it is (DEC-315 / E7-13 says clear it).
- **Restart.** The mempool starts empty (`init`, FR59). It is only added to in Ready (intake; step (1) during a Ready switch), so it is empty throughout every Collecting / Processing phase once DEC-315's clear exists.
- **Sizes.**
  - A full window holds `W = 500` blocks, `H = 50`, `MAX_BLOCKS = 600`.
  - A 2 016 B block holds about 20 transfers (101 / 85 / 133 B).
  - A switch walks at most `H` blocks back (FR58), so step (1) re-adds at most about 1 000 transactions into 128 slots: FR33 churn, deterministic.

## Acceptance Criteria

**AC1 — Mempool crate surface (no key or window logic in the crate, FR30 / DEC-351).**
- `remove_where(&mut self, pred: impl FnMut(&TransactionView<'_>) -> bool) -> u16`: removes every entry whose view satisfies `pred`, Deferred entries included, with **one** `compact_after_removal` when anything was removed. It returns the count removed (tests and the review read it).
- `defer_where(&mut self, pred: impl FnMut(&TransactionView<'_>) -> bool) -> u16` (D5): sets `is_deferred` on every non-Deferred entry `pred` accepts and returns the count. It does not compact and leaves the verified bit alone.
- `clear(&mut self)` (DEC-315): every slot `None`, the used buffer prefix zeroed, `byte_usage = 0`, `entry_count = 0`. The PRNG state is kept; the stream continues and stays deterministic per node.
- **The verified bit (D3):**
  - `IndexEntry` gains `is_verified: bool`;
  - `try_add(tx, transaction_fee, is_deferred, is_verified)`;
  - `verified_by_hash(&self, hash: &[u8; 32]) -> bool`: the CRC32 prefilter, confirmed by the full canonical hash (shares `find_by_hash`'s scan), true only for a present entry whose bit is set;
  - `clear_verified(&mut self)`: every entry's bit false.
- **D2:**
  - remove `expiry_sequence`, `transaction_expiry_sequence` and `NO_EXPIRY_SEQUENCE`;
  - `IndexEntry` becomes 4 + 4 + 4 + 8 + 3 bools = 23 B → **24 B**. Assert it in a test (`size_of::<Option<IndexEntry>>() == 24`).
- **D7:** `TopNIter` holds `last: Option<usize>` instead of `yielded_bits`.
  - Each `next()` picks the best non-Deferred entry that `priority_precedes` ranks strictly after `last`. The order is total (fee ratio, own, CRC, bytes, slot), so every entry is yielded exactly once in the existing order.
  - It is correct for any `MAX_ENTRIES`. Test: `top_n` over 300 entries yields 300 distinct entries in priority order.
- **Retire** `confirm_by_block_acceptance`; its compaction tests move to `remove_where`. Drop the stale `dead_code` allows (`is_own`, the struct). `recheck_eligibility` stays for 7.5.
- Docs: the crate header's storage contract and `IndexEntry` field list, plus `top_n_for_exchange`'s doc (no "256-bit bitmap").
- Every existing crate test stays green or follows the signature change. `init` writes the new field. `init_is_equivalent_to_new` stays field-complete (the struct literal forces it). `cargo +nightly miri test init_` passes.

**AC2 — Step (2): confirmed removal (D1, D4).**
- At the end of `commit_block`, after bit 6 and the run update, and only for a transaction-bearing block: `self.mempool.remove_where(|entry| view_txs.iter().any(|tx| confirms(&tx, entry)))`.
- `confirms` (in `api/duplicate.rs`, beside `same_key`) is the Already-confirmed relation:
  - registrations: `new_public_key` equality, whichever initializer;
  - every other pair: `same_key`.
- This one site covers the direct extension, Trigger A's stored children, the switch's forward walk and the restore's re-apply (D4). In the FR3 pass the mempool is empty; that is asserted by a test, not guarded in code.
- The verified-bit lookup (AC5) runs in `derive_block`, before this removal, so a block's own entries still count while it is derived.
- **D5:** right after the removal, for a block holding at least one UTXO input, `self.mempool.defer_where(|entry| shares_utxo_input(entry, &view))`: an entry with a UTXO input whose `(block_sequence, output_index)` equals one of the block's UTXO inputs becomes Deferred. Its exact twin was already removed by the key. RAM only.
- A carry-forward (zero inputs) can match nothing; no special case.

**AC3 — Step (1): re-add on undo (DEC-309, D4).**
- In `undo_committed_block`'s infallible tail, after `invert_transactions`:
  1. `self.mempool.clear_verified()` (D3);
  2. for each transaction of a transaction-bearing block, in block order, except zero-input complex transactions: `try_add(tx, transaction_fee(&tx, false), true, false)` (Deferred, unverified). The FR33 outcome is ignored: a refusal is a capacity outcome, not an error.
- No duplicate search: step (2) removed every Already-confirmed entry when the block joined the active chain, and intake answers Already-confirmed while it is there, so no same-key entry can exist. A test pins that invariant across a switch.
- No expiry pre-filter (D4: the walk's target height is not known to the inverse; step (3) at completion removes the expired ones).
- A balance, evidence, fact or other non-transaction block re-adds nothing.

**AC4 — Step (3): window expiry (D2, D4).**
- `expired_for(&self, tx, s) -> bool` (blockchain, beside the step's rules): any transfer, registration or balance-input anchor with `anchor_below_window(anchor, s)`, or any UTXO input with `s − block_sequence ≥ W` (the comparison shared with `locate_utxo_source`: one helper, both call it). Without `W` nothing expires.
- `expire_mempool(&mut self)`: `s = head.sequence() + 1`; `self.mempool.remove_where(|entry| self_rules.expired_for(entry, s))`. Borrow-split as needed: read `W` first, pass a plain closure.
- It is called:
  - at the end of `promote_head_extension` (Trigger A, per promoted block: the bound only rises, so per block equals "once at completion");
  - in `commit_switch` (the bound reads only the head, so before the tail advances; the unreachable early return then cannot skip it);
  - at the end of `restore_original`'s success path (`Kept` / `Deleted`).

  Not in `commit_block` (D4 (c), rejected).
- A future-referenced entry (anchor `> h`, Deferred by DEC-357) never expires early: the rule is a lower bound only.
- Lifetime: about `2W` blocks at most (DEC-357), the same as today's KB text.

**AC5 — The verified-entry signature skip (D3; note 2026-11-17).**
- **Set:** `classify_and_admit` passes `is_verified = !is_deferred`. Only an `AcceptedToMempool` entry is verified; a Deferred one, whatever the cause, and a re-added one are not. `classify_transaction` is unchanged.
- **Consult:** one helper, `signatures_known_valid(&self, tx, idx) -> bool = self.signatures_accepted(idx) || (idx != NONE_REF && self.is_ready() && self.mempool.verified_by_hash(&tx.hash()))`. It replaces the bare `signatures_accepted(idx)` guard at every signature site of `apply_transaction` / `apply_complex`:
  - the transfer and registration signature;
  - every balance input;
  - every UTXO input.

  For a complex transaction it is evaluated **once per transaction** (one hash), not per input. The hash is computed only when bit 6 did not already skip.
- **Clear:** `clear_verified` at every undo (AC3) and `clear()` at DEC-205 (AC6). Every set bit therefore names a verification against keys on the active head's own ancestry, which every later Ready Tier-3 derivation extends, so the skip can never accept what verification would refuse.
- Not consulted:
  - in Tier 1 (the PoP stays in `tier1_gate`, intrinsic and mempool-free);
  - at intake (`idx == NONE_REF`, so 7.3's "Accepted ⇒ verified" holds);
  - in Tier 2.
- Created-then-accepted blocks (FR45, 8.3) get the skip through the same path; nothing extra.

**AC6 — DEC-315 clear.** `reenter_collecting` calls `self.mempool.clear()` beside the other resets, before the acquisition spine.

**AC7 — Determinism (FR63, NFR18, NFR25).** For a fixed seed and call sequence (intake, extensions, switches, a failed switch and its restore, a DEC-205 re-entry), the mempool contents are identical across two instances: the entries in slot order (bytes, fee, Deferred, verified) plus `byte_usage` / `entry_count`. FR33 draws follow the seeded stream. Derivation results (`assert_same_state`) are identical with and without a populated mempool, on the head extension, the switch walk and the restore (the note's FR63 test).

**AC8 — Tests.**
- **Crate:**
  - `remove_where`: none, one, all, every other; one compaction; the invariant holds;
  - `clear`: zeroed prefix; a later add starts at offset 0; the PRNG continues;
  - the verified bit through `try_add` / `verified_by_hash` (CRC collision confirmed by the full hash, using the existing `set_entry_hash_crc32` helper) / `clear_verified`;
  - `IndexEntry` 24 B;
  - `top_n` over 300 entries;
  - the retired `confirm_by_block_acceptance` cases ported.
- **Step (2):**
  - an included transfer leaves; a fee-variant transfer leaves (key);
  - a balance-only complex variant leaves;
  - a UTXO-bearing variant **stays** but becomes Deferred (D5), keeping its verified bit, and its exact twin leaves; an entry spending another output of the same block stays ordinary;
  - a registration copy under another sponsor leaves (D1);
  - a Deferred same-key entry leaves;
  - a resubmission after inclusion answers `AlreadyConfirmed`, not `DuplicateInMempool` (closes 7.3 W1).
- **Step (1):**
  - a switch re-adds the leaving blocks' transactions as Deferred and unverified; a carry-forward is not re-added; a balance block re-adds nothing;
  - FR33 under a full mempool during the walk is deterministic;
  - after the walk no two entries share a key.
- **Step (3):**
  - a transfer anchored at exactly `s − W` stays and at `s − W − 1` leaves (`s = h + 1`); a registration likewise (DEC-356); a balance input likewise;
  - a UTXO reference at `s − W + 1` stays and at `s − W` leaves;
  - window not yet full (`h + 1 < W`): nothing leaves, a `block_sequence = 0` reference included;
  - a future-referenced entry stays.
- **Restore (D4):**
  - a forward-walk failure restores the original chain; old-branch transactions are back out of the mempool, the new branch's undone transactions are in it as Deferred, and step (3) ran with the old head's bound;
  - an entry evicted by an FR33 draw during the walk stays evicted (documented semantics).
- **Skip (AC5):**
  - a block whose transactions are all verified entries derives with **zero** `TX_SIGNATURE_VERIFICATIONS` (transfer, registration, a balance-input complex and a UTXO-input complex);
  - a same-key, different-bytes tampered transaction is verified and refused;
  - a Deferred-by-reason entry is verified at derivation;
  - after a switch, re-added and surviving entries are verified again (counted);
  - a capped-Deferred entry (future anchor) is unverified, and is verified when its block arrives;
  - intake never consults the bit (counted);
  - the FR3 pass counts as before.
- **DEC-315:** a forced re-entry leaves the mempool empty, and the FR3 pass → Ready leaves it empty.
- **Determinism:** AC7's two-instance comparison.
- **Mutation pass** over the new predicates and hooks (memory: back up, byte-compare, restore with a fresh mtime): `confirms`' registration arm, `expired_for`'s two comparisons, the `idx != NONE_REF` and `is_ready` guards, the `clear_verified` call, the restore's expiry call, the re-add's carry-forward skip, `shares_utxo_input`'s `(block_sequence, output_index)` comparison.

**AC9 — Measurements (`footprint.py --scheme S --json`, `main` vs branch, same checkout path).**
- Static RAM: the mempool object 24 304 → **23 280 B** (−1 024 B) per scheme.
- Node peak:
  - the re-add runs inside `undo_committed_block`'s frame;
  - `remove_where` inside `commit_block`'s caller frames;
  - the skip adds one SHA-256 frame in `apply_transaction`.

  Record the deltas. The switch walk is not on the node's deepest measured path today; say so if the peak does not move.
- Flash delta per scheme.
- If a scheme fails the gate: stop and report the numbers to the Project Lead.
- Record the results in the Completion Notes and `story-7-4-review.footprint.json`.

**AC10 — Gates.** Per scheme S ∈ {`schnorr`, `bls-min-sig`, `bls-min-pk`}, under `bash -c`:
- `moonblokz-mempool`: tests and clippy `-D warnings`; `cargo +nightly miri test init_`.
- `moonblokz-blockchain`: `cargo test --lib --no-default-features --features S,block-size-2016`; clippy `--all-targets` (same features) `-D warnings`; `cargo +nightly miri test init_`; `cargo tree -e normal | grep -iE 'embassy|alloc'` empty.
- `moonblokz-node-runtime`: tests and the thumbv6m release build. `moonblokz-node-rp2040`: release build, clippy, and `footprint.py --scheme S` exit 0.
- `cargo fmt --check` in every touched repository.

**AC11 — Knowledge base.**
- **Task 0 PR:** the ratified D1–D7 (DEC-362..368), DEC-369 (FR14's third exception) and the divergences in Dev Notes.
- **At dev-story, built statuses:**
  - DEC-058, DEC-309, DEC-315, D1–D7;
  - operating model §6 "Mempool contents and eligibility", §7.2 step 5, §7.3 steps 4 / 5 / 6 and "On failure", §7.7 step 5, §2 T9 (`clear()`);
  - FR digest FR30 / FR31 / FR32;
  - architecture §3.3 (API list) and §6.8 (`IndexEntry`, 23 280 B);
  - system-constraints §3.1 / §3.2 measured figures;
  - deferred-work closures (TopNIter, 7.3 W1, the competing-variant item, the `IndexEntry` bit-packing item, triage 621 / 742 / 449).
- Run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` after setting the story `done`; no finding may name 7.4.

## Decisions

**§0.1 (DEC-139) checks:**
- **Ratified principles touched:**
  - DEC-309 (key removal; Deferred, unverified re-add; UTXO expiry), DEC-315 (clear), DEC-351 (no key logic in the crate), DEC-352 / DEC-358 (registration keys);
  - DEC-354 (UTXO-bearing key = exact bytes; competing variants stay), DEC-356 / DEC-357 (every entry expires by its references, about `2W`);
  - DEC-168 (restore), DEC-205 (re-entry), DEC-136 (no second block-sized read while a view is in scope), DEC-259 / DEC-334 (bit 6);
  - DEC-090 (seeded FR33), DEC-223 (`u16` entry count, any `MAX_ENTRIES ≤ u16::MAX`);
  - the 6.6 D4 rule (no working copies of live state, no mirrored logic).
- **Incremental mechanism kept:** every hook rides the existing per-block step and its exact inverse, where the block view is already in scope. Nothing re-reads a block, nothing walks the window, and no journal is kept.
- **Event-time information before new state:**
  - the transaction's own anchors and UTXO references give its expiry (no stored field);
  - the block's own transactions give step (2);
  - the hash of the transaction being derived gives the skip.

  New state: one bool per entry, inside padding that D2 frees.

**D1 — What step (2) matches (RATIFIED: (a) the Already-confirmed relation; DEC-362).** DEC-309 says "by the FR14 per-type uniqueness key", but FR14 now has two registration keys:
- the mempool's `(new_public_key, initializer)` (DEC-358: a sponsor-copy must not shut out the genuine registration at admission);
- the chain's `new_public_key` alone (DEC-352: any registration of a registered key is Already-confirmed).

Options:
- **(a, recommended)** step (2) removes exactly the entries intake would now answer Already-confirmed for, because of the block's own transactions:
  - `same_key` for transfers, balance-only complex transactions and (exact bytes) UTXO-bearing ones;
  - `new_public_key` alone for registrations.

  Reasons:
  - once `K` is registered, no registration of `K` can ever be included on this chain (`DuplicatePublicKey`), so a sponsor-copy is dead weight in a 128-slot pool;
  - DEC-358's reason (admission fairness while the genuine sponsor is unseeded) no longer applies once one of them is on the chain;
  - after a switch that undoes the registration, step (1) brings back the confirmed copy;
  - one relation (`confirms`) shared with `already_confirmed`'s chain view, so step (2) and intake cannot drift.
- **(b, rejected)** the mempool key `(K, initializer)`: the copy stays until its anchor expires (up to `W` blocks), never includable here; FR45 / 8.3's per-key dedupe (DEC-358) would have to skip it at every assembly.
- **(c, rejected)** byte equality: DEC-309's rejected alternative (same-key variants stay includable).

**D2 — Step (3): where the expiry rule lives (RATIFIED: (a), DEC-363 — a blockchain predicate over the step's own window functions, no stored expiry).** The KB (PRD FR32, op-model §6, the digest) says "anchor below the new `S_tail`, or a UTXO `block_sequence ≤ S_tail`". The epics' reconciliation note proposed storing `expiry = min(anchor, bs − 1)` in the crate and removing when `expiry < S_tail`.

**`S_tail` and the block rule agree in every reachable Ready state** (corrected 2026-11-28 at the Project Lead's objection; the create-story text claimed they diverge after a switch to a lower head):
- Once the window has matured (`S_head − S_tail + 1 ≥ W`), it stays exactly `W`.
  - `is_admissible` (`branch_value.rs`, DEC-154 / DEC-209) admits a switch target only if `tip ≥ S_tail + W − 1`, i.e. never below the old head, because a shorter tip would leave a matured chain with a window shorter than `W` (DEC-205).
  - So `S_tail = h − W + 1 = s − W` for `s = h + 1`.
- Before maturity the chain is genesis-anchored, `S_tail = 0`, and `s − W ≤ 0`, so both bounds are 0.
- The only formal difference is a UTXO reference with `bs = 0` before maturity. It is unreachable: block #0's fixed shape (`is_genesis_zero_shape`: a registration and a node transfer) has no UTXO output, so such a reference is `UtxoUnresolvable`, never admitted and never in a valid block.

The choice is therefore about representation, not correctness:
- **(a, recommended)** an entry expires iff the next block `s = h + 1` could not include it by the window rules the step itself applies: `anchor < s − W` (each anchor: transfer, registration, balance input) or `s − bs ≥ W` (each UTXO input). It is computed from the entry's bytes in a blockchain predicate (`expired_for`) that reuses `anchor_below_window` and the `locate_utxo_source` comparison (one shared helper), and passed to the crate's generic `remove_where`. The crate drops `expiry_sequence`, `transaction_expiry_sequence` and `NO_EXPIRY_SEQUENCE`. Reasons:
  - **RAM −1 024 B.** `IndexEntry` goes from 32 to 24 B with D3's bool (23 B of fields; with the stored `u32` it would be 27 B, padded to 32 by the `u64` alignment).
  - **One definition.** The step, intake (7.3 judges `s = h + 1` with exactly these functions) and step (3) call the same comparisons, so their agreement needs no argument about the window's shape. The predicate's doc states the `S_tail` equality and cites DEC-209.
  - **No window semantics in the crate** (FR30 / DEC-351 keep key logic out of it; the same discipline for the window rule), and no `bs − 1` encoding to explain.
  - **Cost:** one parse of at most 128 entries per head extension or switch, RAM only, no read. My estimate is well under 1 ms on the RP2040, unmeasured; AC9 records the host figure and the Epic 12 timing list gets the hardware one. A stored `u32` compare would be cheaper but negligible either way beside one 209 ms Schnorr verification.
- **(b, rejected)** the note's stored `min(anchor, bs − 1)`, compared with `S_tail`. It gives the same result, but costs 1 024 B of static RAM to save a sub-millisecond parse per block, and it splits the window rule across two crates.
- **(c, rejected)** a stored expiry compared with `s − W`: the same costs as (b).

**D3 — The verified bit: when set, where consulted, when cleared (RATIFIED: (a), DEC-364).** The 2026-11-17 note: a "signature verified on the current active chain" bit, "set at FR14 Accepted / FR15 Promoted, cleared for every entry on a chain switch, consulted only when deriving a block on the active head". It needs precision on three points, plus coverage of 7.1's input signatures, which postdate it:
- **(a, recommended)**
  - **Set** exactly at Accepted (the note's rule). Accepted implies the dry-run returned `Ok` at `idx = NONE_REF` on a complete projection, so every signature of the transaction was verified against the head's keys (an unseeded signer is `UnseededActor`, an unresolved UTXO address a failure). The wider rule "dry-run `Ok`" would also mark an entry capped to Deferred by a scan fault or a future anchor (DEC-357). That is rare, saves one verification only if such an entry is later included, and needs `classify_transaction` to return a second value, so it is not taken (revised 2026-11-28). FR15's Promoted (7.5) sets the bit; if 7.5's re-evaluation cost needs it, 7.5 may widen the setter to Deferred entries whose every signature verified.
  - **Cleared** for every entry at **each undo of the active head**, in `undo_committed_block`'s infallible tail. This covers the switch's backward walk and the restore. If an undo fails, nothing changed and the bits stay valid. `clear()` at DEC-205 also clears.
  - **Consulted** in every Ready Tier-3 derivation of a slotted block (`idx != NONE_REF`): direct extension, stored children, switch forward walk, restore re-apply. Because bits clear at the first undo, a set bit always names a verification on the ancestry of every block derived later, so one rule serves all four paths with no context flag. A forward-only walk (the target extends the head) keeps them, correctly.
  - **Scope:** every signature the step checks for that transaction (transfer, registration, each balance input, each UTXO input against the referenced address), keyed by the full SHA-256 of its bytes. One lookup per transaction.
  - FR15's Promoted (7.5) sets it; 7.5 may widen "set" to Deferred entries whose every signature was verified (DEC-350's signature-first order). That is 7.5's setter rule, not a representation change.
- **(b, rejected)** the note literally: Accepted only, direct extension only, "cleared on a chain switch". "On a switch" must mean the first undo anyway, or the forward walk would consult bits verified under the leaving branch's keys. Restricting consultation to the direct extension loses stored children (orphans that arrive in bursts after a gap) for no safety gain.
- **(c, rejected)** selective survival across a switch: keep an entry's bit when every signer's key is branch-independent at the common ancestor (`key_is_branch_independent`) and every UTXO reference lies at or below it. This saves re-verification only after a switch, which is expected-rare (deterministic creator selection), for a per-entry parse and per-signer check. It is code for a rare event; it can be raised again if hardware shows post-switch re-verification matters.
- Not extended to Tier 1's PoP: Tier 1 is intrinsic and mempool-free, and a registration's PoP is one verification per block.

**D4 — Hook sites and the failed switch (RATIFIED: (a), DEC-365 — inline at the step pair, expiry at completion, no journal).**
- **(a, recommended)**
  - (2) in `commit_block`'s tail and (1) in `undo_committed_block`'s tail, the step and its exact inverse, each with the block's view in scope (DEC-136). This gives one site each for every path: direct extension, stored children, switch forward / backward, restore. The FR3 pass's mempool is empty.
  - (3) once per completion: `promote_head_extension`, `commit_switch`, and the success end of `restore_original`. The restore case is new to the KB; it is needed because a restore can leave re-added transactions of the undone new branch whose references lie below the old head's bound.
  - On a failed switch the mempool is **not** journaled. The restore's undo re-adds the new branch's transactions (Deferred, unverified) and its re-apply removes the old branch's again. What stands: entries FR33 evicted during the walk, and a same-key variant replaced by the block's own bytes. Both are deterministic, non-consensus and bounded by the walk.
- **(b, rejected)** reconcile once at commit by re-reading the leaving and joining blocks: a second block-sized read per walked block (DEC-136), plus a second traversal that FR23 explicitly forbids ("no distinct mempool reintroduction phase").
- **(c, rejected)** step (3) inside `commit_block` (per committed block): a forward walk that later fails would already have removed entries valid at the old head (those with references in `[old s − W, reached s − W)`). That is a lossy failed switch for no gain; the completion sites cost the same.
- **(d, rejected)** an expiry pre-filter at re-add, to spare FR33 churn: the inverse does not know the walk's target height. Honest anchors sit near the head, so few re-added transactions are expired anyway.

**D5 — The competing UTXO-bearing variant after its sibling confirms (RATIFIED: (c), DEC-366 — it stays, step (2) marks it Deferred).** DEC-354: a UTXO-bearing complex transaction's key is its exact bytes, so a fee-bumped variant coexists with the original. When a block confirms one, the other is never includable on this chain (the spent bit), but a switch that undoes the confirming block makes it valid again. The 7.3 dev-story deferred item proposes dropping it at step (2). PRD FR32 says "its competing variants stay until step (3) (DEC-354)".
- **(c, recommended)** it stays, but step (2) marks it Deferred: every entry with a UTXO input `(block_sequence, output_index)` that the block's transactions also spend. Reasons:
  - **The same rule as intake and D1.** DEC-362 makes step (2) answer what FR14 would answer now. For this variant FR14 answers **Deferred** (DEC-353: a spent UTXO input with a verified signature), not Already-confirmed. So it is not removed, but it should not stay ordinary either. Under (a) the mempool holds as ordinary a transaction that intake would hold only as Deferred.
  - **Hidden from the consumer surfaces.** FR45 assembly (8.3), FR13 re-dissemination (7.5) and the FR43 exchange (10.4) read only ordinary entries. A fee-bumped variant is the *higher*-fee one whenever the original confirmed. Under (a) it would rank at the top of every top-N, so 8.3 would dry-run it and fail on every block (a signature verification each time, until its bit settles), and FR13 / FR43 would spread a dead transaction over LoRa, where receivers store it again as Deferred.
  - **Revivable, PRD-compatible.** It is never removed by this path: the PRD sentence ("stay until step (3)") holds, and a switch that undoes the spend still finds it. FR15 (7.5) promotes it back once its input is available again.
  - **Event-time information, no read:** the block's own UTXO inputs are in the view at `commit_block`, and the entries' inputs are in their bytes. One pass over at most 128 entries, only for a block with UTXO inputs.
  - **DEC-314 check:** DEC-314 calls the balance-only `recheck_eligibility` a defect because it recomputes every entry and conflates missing context with insufficient balance. This is a targeted marking that the block's own spend proves, matching FR14's verdict exactly. The analogous balance case (another transaction of the block spent the initializer's balance) is deliberately not marked: a later credit on the same chain can cure it, and judging it needs per-initializer accumulation over entries. It stays with D6.
  - Cost: a `defer_where` primitive in the crate (no compaction) and one blockchain predicate `shares_utxo_input`.
- **(a, rejected; the story's first recommendation)** keep it ordinary until step (3): it contradicts FR14's verdict for the same transaction, and puts a dead top-fee entry in front of every consumer surface for up to `W` blocks.
- **(b, rejected)** remove it at step (2): it contradicts the ratified PRD sentence and loses a transaction a switch can revive. Unlike D1's registration copy, which FR14 itself answers Already-confirmed for, this one FR14 keeps.

**D6 — Ordinary entries across a switch (RATIFIED: (a), DEC-367 — they stay ordinary; only the verified bit clears).** FR15 re-classifies only Deferred entries, and DEC-309 re-adds the leaving blocks' transactions as Deferred. Entries admitted against the leaving branch keep their ordinary status.
- **(a, recommended)** leave them ordinary (unverified after D3's clear). "Ordinary" never meant "valid now": even a plain head extension can spend an ordinary entry's balance in another transaction of the block, and nothing demotes it. FR45 / 8.3 assembles through the step's dry-run anyway, and the derivation verifies its signatures (bit clear). Cost: zero now; at assembly, only for the entries actually chosen.
- **Against DEC-309's reasoning** (a leaving block's transactions are re-added Deferred because they were verified against the leaving branch's keys and state): the surviving ordinary entries were classified against the leaving head too, so (a) is a deliberate exception. It is justified by cost and laziness, not by a difference in kind. Most entries stay valid across a shallow fork. Those that do not fail FR45's dry-run at assembly, which verifies only what it actually includes.
- **(b, rejected)** demote every entry to Deferred at the first undo so that FR15 (7.5) re-classifies the whole pool at completion. That is one signature verification per entry per switch whether or not it is ever included: 128 × 209 ms ≈ 27 s with Schnorr, 128 × ≈ 12 s ≈ 26 min with BLS. That work falls inside the one `receive_block` call that completes the switch, unless 7.5 spreads it over `NextCall`s. It also re-introduces the whole-pool demotion that DEC-314 calls a defect.
- **(c, rejected)** demote only the entries that depend on the leaving branch in a way RAM can tell: a UTXO reference above the common ancestor, or a signer whose key is not branch-independent (`key_is_branch_independent`). FR15 then re-verifies only those few. It cannot see balance dependence (a credit from a leaving block), so it is incomplete. It is code for a rare event (switches) times a rare subset, and the entries it catches fail at 8.3's dry-run anyway; it can return with 7.5 if hardware timing shows a need.

**D7 — `TopNIter` above 256 entries (RATIFIED: (a), DEC-368 — strict-successor iteration).**
- **(a, recommended)** replace the 256-bit `yielded_bits` with `last: Option<usize>`. `priority_precedes` is a strict total order (fee ratio, own, CRC, bytes, slot), so "the best entry ranked after `last`" yields each eligible entry once, in the same order. It costs O(`MAX_ENTRIES`) per `next()`, as today, and is correct for every `MAX_ENTRIES ≤ u16::MAX`; the 32 B bitmap is replaced by one `Option<usize>`.
- **(b, rejected)** a compile-time `MAX_ENTRIES ≤ 256`: it contradicts the 6.15 review ruling (`u16` count, so the mempool holds one large-tier block's worth by count, DEC-223).
- **(c, rejected)** a bitmap sized by `MAX_ENTRIES`: it needs `generic_const_exprs`, which is unstable (the moonblokz-crypto refactor waits on the same feature).

## Tasks / Subtasks

- [x] **Task 0 — KB PR** (AC11). Register D1–D7 as DEC-362..368; fix every *KB divergence* below; the PRD FR30 field list (D2 / D3), FR32 steps (2) (D1) and (3) (D2) and the restore (D4), FR9 / FR6 Tier-3 note (the skip, D3); op-model rows; digest; architecture §3.3 / §6.8. Branch `story-7-4-mempool-drive` in `moonblokz-info`, draft PR against `main`.
- [x] **Task 1 — Mempool crate** (AC1).
  - [x] 1.1 `IndexEntry`: drop `expiry_sequence`, add `is_verified`; `try_add` fourth parameter; `insert_tx`, the eviction paths, `init` / `new` follow.
  - [x] 1.2 `remove_where`, `defer_where` (D5), `clear`, `verified_by_hash` (shares the hash scan with `find_by_hash`), `clear_verified`.
  - [x] 1.3 `TopNIter` strict-successor rewrite (D7).
  - [x] 1.4 Remove `transaction_expiry_sequence`, `NO_EXPIRY_SEQUENCE`, `confirm_by_block_acceptance`; drop the stale allows; docs.
  - [x] 1.5 Tests (AC8 crate list); miri `init_`.
- [x] **Task 2 — Blockchain predicates** (AC2, AC4).
  - [x] 2.1 `confirms` in `api/duplicate.rs` (D1), docs citing DEC-352 / DEC-358.
  - [x] 2.2 `expired_for` beside `anchor_below_window`; factor the UTXO distance comparison out of `locate_utxo_source` into one helper both call.
- [x] **Task 3 — Hooks** (AC2, AC3, AC4, AC6; D4).
  - [x] 3.1 Step (2) at `commit_block`'s tail, then D5's `defer_where` (`shares_utxo_input` in `api/duplicate.rs`).
  - [x] 3.2 Step (1) + `clear_verified` at `undo_committed_block`'s infallible tail.
  - [x] 3.3 `expire_mempool` at `promote_head_extension`, `commit_switch` and `restore_original`'s success end; update the "Story 7.4 …" doc comments at `switch_toward`, its loops and `commit_switch` to describe what is built (the FR15 seam after step (3) is 7.5's).
  - [x] 3.4 `clear()` in `reenter_collecting`.
- [x] **Task 4 — The skip** (AC5; D3).
  - [x] 4.1 `classify_and_admit` passes `is_verified = !is_deferred`.
  - [x] 4.2 `signatures_known_valid` replaces the bare bit-6 guards in `apply_transaction` / `apply_complex`, evaluated once per transaction.
- [x] **Task 5 — Tests** (AC7, AC8), mutation pass.
- [x] **Task 6 — Measurements** (AC9): `main` first, then the branch, same path; `story-7-4-review.footprint.json`.
- [x] **Task 7 — Gates** (AC10); draft PRs against `main` (never stacked): mempool, blockchain, node-runtime / node-rp2040 only if they change (aliases are unaffected; footprint JSON only).
- [x] **Task 8 — KB built statuses** (AC11) in the Task 0 PR; review page `story-7-4-review.html` (overview diagram of the three hooks on the step pair, the "algorithmic changes nobody decided" panel, then worked examples: a switch with a full pool, a restore, step (3) on a window-advancing extension); status → review.

### Review Findings

Code review 2026-11-28 (Blind Hunter, Edge Case Hunter, Acceptance Auditor; every finding checked in the code before triage). 1 decision, 10 patches, 2 deferred, 21 dismissed. All applied 2026-11-29 ("mehet"): RD1 → DEC-370 plus P1–P10; the two new guards' mutants (M25 the `same_key` skip, M26 `shares_utxo_input`'s `block_sequence` half) killed.

- [x] [Review][Decision] RD1 — RESOLVED (a) → DEC-370 (Project Lead, 2026-11-28): the re-add skips a transaction whose key the pool already holds (`same_key`, Deferred entries included); test `a_re_add_skips_a_key_the_pool_already_holds`. A re-add can duplicate an entry the pool already holds — `readd_to_mempool` searches nothing (AC3: "no duplicate search", on the invariant that no entry shares a key with an active-chain transaction). The invariant breaks through 7.3's read-fault path: a failed read in `already_confirmed` caps a dry-run `Ok` at Deferred (DEC-350), and the dry-run itself detects no duplicate, so a transaction already on the chain (or a same-key variant of it) can be admitted Deferred; when a switch undoes its block, step (1) adds the block's bytes again — two slots, the same key (or the same bytes).
- [x] [Review][Patch] P1 — `shares_utxo_input`'s `block_sequence` half is untested: every D5 entry references block 3; add an entry spending output 0 of another block that must stay ordinary [moonblokz-blockchain/src/api/tests/mempool_drive.rs `step_two_marks_a_competing_utxo_variant_deferred`]
- [x] [Review][Patch] P2 — The restore test can pass vacuously: assert the `x3` re-add is present (non-empty) and that no two entries share a key after the restore [mempool_drive.rs `a_restore_runs_through_the_step_pair_without_a_journal`]
- [x] [Review][Patch] P3 — No test that undoing a balance block re-adds nothing (and still clears every verified bit) [mempool_drive.rs]
- [x] [Review][Patch] P4 — AC8 skip bullets: a re-added entry is verified when a block includes it (counted); a capped-Deferred future-anchored entry is verified when its block arrives (counted) [mempool_drive.rs]
- [x] [Review][Patch] P5 — AC7 determinism covers one switch only: add a full pool (FR33 draws), a failed switch with its restore and a DEC-205 re-entry, comparing fees too [mempool_drive.rs `the_drive_is_deterministic`]
- [x] [Review][Patch] P6 — The carry-forward test would pass for a re-add that adds nothing: use a block of a carry-forward plus an ordinary transaction [mempool_drive.rs `an_undo_re_adds_no_carry_forward`]
- [x] [Review][Patch] P7 — The >256 `top_n` test checks only non-rising fees: check each consecutive pair with the full priority order, a Deferred entry excluded, and an `n < count` prefix [moonblokz-mempool/src/lib.rs `top_n_covers_more_than_256_entries_in_priority_order`]
- [x] [Review][Patch] P8 — Doc drift: the crate header's "verified bit (DEC-363..366)" (→ DEC-315 / 363 / 364 / 366 by surface); `commit_switch`'s "reads only the new head" (it reads `W` too, literal under the lock); `switch_toward`'s "the window expiry runs after the commit" (it runs first in `commit_switch`); `clear`'s doc wording; `mempool_drive.rs`'s "once per completion" next to Trigger A's per-promoted-block call [mempool `src/lib.rs`; blockchain `src/api/{switch,mempool_drive}.rs`]
- [x] [Review][Patch] P9 — Bookkeeping: deferred-work triage 449 ("mempool removal 7.4") not closed; `epics.md` Story 7.5 note lists FR15's sites without `restore_original` (DEC-365); Completion Notes lack the probe stack deltas (+16 / +8 / +8 B) and D2's host timing figure for step (3), and the Epic 12 timing list lacks its hardware item; the mempool test count is 34 → 40 (8 added, 2 expiry tests removed, 3 renamed), not "32 + 8" (Completion Notes, PR #7) [`_bmad-output`; mempool PR #7 body]
- [x] [Review][Patch] P10 — KB wording: architecture §6.8 "`remove_where` compacts once per call" (only when it removed something); op-model §7.3 step 6 orders the expiry after the releases (it runs first in the commit; it reads only the head and `W`) [moonblokz-info]
- [x] [Review][Defer] D5's Deferred marks — and the re-added confirming spend — stay Deferred when a switch undoes the spending block; FR15 (7.5) re-classifies every Deferred entry at completion, which must promote them [mempool_drive.rs `confirm_in_mempool` / `readd_to_mempool`] — deferred to 7.5 (FR15 owns promotion)
- [x] [Review][Defer] A transaction already on the chain, admitted Deferred through 7.3's scan read fault (DEC-350), is never removed by step (2) (its block committed before the admission) and stays until expiry (≤ about `2W`); FR15 never removes [transaction_intake.rs `classify_transaction`] — deferred, pre-existing (7.3); 7.5 to note when it re-classifies Deferred entries

Dismissed (21): the skip trusting a hash, not the bytes (`hash()` covers every byte, the signature included); Accepted without every signature verified (a complete projection refuses every unseeded signer — `UnseededActor` in the transfer / registration branch and in `apply_complex`'s pass 2 — and an unresolved UTXO address fails); a Ready Tier-3 derivation of a block not extending the head (every Tier-3 call site — direct extension, stored child, switch walk, restore — derives a child of the current head; Tier 2 derives nothing); a head extension re-seeding keys (a complete projection compares snapshot keys, never overwrites them); `commit_switch` expiring before the head is set or with a stale `W` (`promote_replayed` set the head; `W` is literal-only under the irrevocable lock); `utxo_outside`'s saturation (`locate_utxo_source` refuses `block_sequence ≥ consuming_seq` first); `readd_to_mempool` without a Ready guard (reached only through the Ready switch / restore); re-adds displacing live entries (ratified, DEC-365); the eager complex lookup (micro, Ready only); `TopNIter`'s extra comparisons (ratified, DEC-368) and `ranks_before`'s empty-slot `false` (unreachable under the shared borrow); `u16` counter overflow (`ENTRY_COUNT_FITS` asserts `MAX_ENTRIES ≤ u16::MAX`); unparsable entries (every entry is copied from a parsed view); two adjacent bools in `try_add` (two production call sites, the crate's style); the crate's breaking API (the only consumer is a path dependency); the re-entry test ignoring its return value; the 24 B layout test's brittleness (the intended footprint guard); tests for the "dangerous" skip cases (unreachable by the invariant above); "intake never consults the bit" and "the FR3 pass counts as before" untested (both guards are equivalent mutants, M5 / M6, by construction); `expired`'s placement (documented in the Completion Notes); the determinism test being "vacuous" (two instances is AC7's form; widened by P5).

## Dev Notes

### KB divergences (fix in Task 0; from the create-story KB sweep)

1. **Verified bit absent from the normative layer.** PRD FR30's closed `IndexEntry` field list has no verified bit; FR9 / FR6 Tier 3 do not mention the skip; no DEC ratifies the 2026-11-17 note (DEC-319 only refers to "the 7.4 skip"). → D3 becomes the DEC; FR30's list follows D2 / D3; FR9 gains the skip beside bit 6.
2. **Step (3) wording** "below the new `S_tail` / `≤ S_tail`" (PRD FR32, op-model §6 and §7.7, the digest, DEC-309's text) stands: it equals the step's block rule for `s = h + 1` in every reachable Ready state (DEC-209). Only FR30's field list (no `expiry_sequence`) and architecture §6.8's encoding paragraph change with D2.
3. **Step (2) registration key** unstated (DEC-309 "FR14 per-type key" vs DEC-358's mempool key) → D1.
4. **The failed-switch restore** is absent from PRD FR32, DEC-309 and op-model §7.3 "On failure"; only epics 7.4 AC4 names it → D4 (re-add / remove through the step pair; step (3) at the restore's end; no journal).
5. **Lifetime "at most `W` blocks"** in the epics 7.4 amendment and the 7.3 story D5 / D8 text vs "about `2W`" (DEC-357, FR14, FR32, the digest, architecture §6.8) → normalize to `2W` in `epics.md` (the 7.3 story file is historical; leave it).
6. **FR31 vs FR14 on Rejected exceptions.** FR31 still says the capacity outcome is "the one FR14 Rejected that the transaction's validity does not decide"; FR14 names two (DEC-357). Align FR31 (and see the open question below).
7. **Key logic placement.** The epics' "Missing for 7.3–7.5" list says the crate gains "uniqueness-key lookup and removal"; FR30 / DEC-351 say the crate holds no key logic → `remove_where` + blockchain predicates (AC1, AC2).
8. **Digest / op-model wording.** FR15 digest "FR14 intake-time window expiry" → FR32 step (3); FR31 digest title "only on Accepted-to-mempool" → Accepted or Deferred; op-model §7.3 step 5 lacks FR32 in its FRs column; §2 T9 does not mention DEC-315's `clear()`.
9. **Architecture.** §3.3's API list (still `confirm_by_block_acceptance`, no removal / clear / verified); §6.8's `expiry_sequence` paragraph and "24 304 B"; §7 stack table row (5) ("the Story 7.4 mempool calls will add their own frame") → the measured result.
10. **Stale owners / texts.** DEC-285 and the epics note "7.4 links the real mempool for the first time" (7.3 did, DEC-351); E7-16 and deferred-work triage 621 "measure in 7.4" (done in 7.3); deferred-work's `IndexEntry` bit-packing item cites BLS margins "101 / 21 B" (now ≈ 20 KB) → close it with D2's 24 B; the crate's `transaction_expiry_sequence` doc (removed by D2).
11. **Implementation doc** "mempool re-eligibility recheck" → FR15 re-classification (7.5).

### Open Project Lead question carried from 7.3 (not a 7.4 decision)

FR14's Rejected definition names two exceptions to "cannot become valid": FR31's capacity outcome (DEC-351) and the `h + W` horizon (DEC-357). DEC-361 adds a third case in substance: a signature against a node registered on a competing branch above the fork point is Rejected here but valid after a switch. FR14 states this only as a limit in its Evaluation paragraph. **RATIFIED (Project Lead, 2026-11-28) → DEC-369: listed as the third named exception.** Edits: one FR14 sentence, the digest's "two exceptions", FR31's wording (divergence 6) and a DEC-361 note, all in the Task 0 PR.

### Knowledge-base scope (operating model rows to update on completion)

- §6 "Mempool contents and eligibility" (Built: FR32 reconciliation, the expiry rule, `clear()` → `built (7.4)`; FR15 stays 7.5).
- §7.2 step 5 "Side effects … mempool removal and expiry" → mempool built (7.4); deferred re-evaluation 7.5.
- §7.3 step 4 (re-add), step 5 (remove; add FR32 to its FRs), step 6 (window expiry), "On failure" (the restore's mempool behaviour, D4).
- §7.7 step 5 "Chain changes …" → built (7.4) except FR15 (7.5).
- §2 T9 → mention `clear()` (DEC-315).

### Architecture compliance and guardrails

- **Cite code by file and function, never by line** (DEC-266). `Blockchain` logic stays in `api/<area>.rs` child modules (`pub(super)` across them); the crate API stays minimal (§0: no convenience getters; `remove_where` returns a count because tests and the review read it).
- **No second block read** (DEC-136): the re-add uses `undo_committed_block`'s view and buffer; step (2) uses `commit_block`'s view.
- **Infallible tails only.** Both hooks sit after every fallible operation of their half: `commit_block` after the vote apply; `undo_committed_block` after its `Err` returns. A mempool call never fails the step (`try_add`'s refusal is ignored, `remove_where` is total).
- **Borrowing.** The step-(2) closure borrows the view while `self.mempool` is borrowed mutably; the view borrows the caller's buffer, not `self`, so the split is fine. For `expire_mempool`, read `W` and `s` into locals and pass a closure that does not capture `self` (make `expired_for` an associated fn taking `w`, or a free fn in `api/step.rs`).
- **Hash cost.** `TransactionView::hash` is one SHA-256 over at most a block's bytes; compute it only after bit 6 did not skip and only in Ready with a slot. In the FR3 pass (`!is_ready()`) no hash is computed, so the restart time is unchanged.
- **Order inside a block** (the note's correctness condition): `derive_block` (lookups) → `commit_block` (bit 6, then step (2) removal). A block's own entries therefore count for its own derivation and leave right after.
- **Determinism.** No call order depends on anything but the block sequence and the walk order; FR33's draws come from the seeded stream (DEC-090).
- **7.5 seam.** Steps (1) / (2) per block, then (3), then FR15, then FR13 (the 7.5 reconciliation note's fixed order). `expire_mempool`'s three call sites are exactly where 7.5 adds FR15; do not add an empty FR15 hook now (§0).

### Previous story intelligence (7.3)

- The suite runs at registry defaults: fixtures pay `TEST_TRANSFER_FEE` (= size), registrations price 100 + `TEST_REGISTRATION_FEE`, complex `CX_FEE`; node #1 votes for node #0 (DEC-190 fixtures). Build switch scenarios on `api/tests/switch.rs`'s fixtures and the intake helpers in `api/tests/intake.rs` (`bc.mempool` is reachable from tests).
- `test_seams::count` / thread-local counters are the pattern for "zero verifications" assertions (`TX_SIGNATURE_VERIFICATIONS`, `DUPLICATE_SCAN_READS`).
- The 7.3 review: decisions are presented one at a time; "mehet" after the last one means apply all patches. Footprint comparisons must use the same checkout path (`footprint.py --base` shifts by path).
- Mutation runs: back up, byte-compare, restore with a fresh mtime; never trust a killed run; parse `cargo test` without `-q`.
- zsh does not split flag variables: run per-scheme loops under `bash -c`.

### Out of scope

- FR15 re-evaluation, the Deferred iterator / promote, `recheck_eligibility`'s retirement (7.5, DEC-314); FR13 addendum (7.5).
- FR45 assembly and the DEC-358 per-key dedupe (8.3); `top_n` consumers (Epic 8 / 10.4).
- The duplicate scan's CPU cost (Epic 12 radio timing, 7.3 W2); `init_is_equivalent_to_new`'s coverage (7.3 W3, no owner).

### References

- PRD FR14, FR15, FR23, FR30–FR33, FR39, FR45, FR59 (`moonblokz-info/moonblokz-blockchain-prd.md`); FR digest; operating model §2 T9, §6, §7.2, §7.3, §7.7.
- Decision register DEC-058, 082, 088–090, 168, 201, 205, 259, 309, 314, 315, 334, 349–361.
- `_bmad-output/planning-artifacts/epics.md` Epic 7 header (E7-7, E7-13, E7-16), Story 7.4 (amendment 2026-11-28, note 2026-11-17, reconciliation notes), Story 7.5 notes.
- `deferred-work.md`: 7.3 create-story (TopNIter), 7.3 dev-story (competing variant), 7.3 review W1–W3, Epic 6 retro (`IndexEntry` bit-packing), Epic 7 triage 449 / 621 / 742.
- Code: `moonblokz-mempool/src/lib.rs`; `moonblokz-blockchain/src/api/{step,switch,forward,admission,duplicate,transaction_intake,mod}.rs`, `src/approval.rs` (`test_seams`).

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), Claude Code.

### Debug Log References

- The first footprint baseline ran while the mempool was being edited (path dependency): discarded; `main` was re-measured from a clean checkout of both repositories, same path, before the branch.
- Four new blockchain tests first failed with `Rejected(InvalidEvidence)`: fixture errors, not code — a registration and a complex transaction in one block (Tier 1 `RegistrationComplexMutualExclusion`), a transfer that drops a seed-source tail on a full `W = 6` window (needs a snapshot block), and a restore scenario whose bad block Tier 2 deleted before any walk. Fixed in the tests.

### Completion Notes List

- Create-story 2026-11-28: ultimate context engine analysis completed — comprehensive developer guide created. D1–D7 and DEC-369 ratified the same day (DEC-362..369).
- **Branches / draft PRs (against `main`, not stacked):** mempool #7 (`48ccb59`), blockchain #50 (`7ebe2ff`), KB moonblokz-info #99 (Task 0 decisions + divergences; built statuses in a second commit). node-runtime and node-rp2040 are unchanged (no alias or signature change reaches them).
- **AC1 (crate):** `remove_where` / `defer_where` (caller predicate; one compaction per removal batch; `defer_where` keeps the verified bit), `clear()` (the used prefix zeroed, the PRNG kept), `verified_by_hash` / `clear_verified` (one scan, `find_entry_by_hash`, behind every hash lookup), `try_add`'s `is_verified`; `IndexEntry` without `expiry_sequence`, with `is_verified` = 24 B (asserted); `TopNIter` with `last: Option<usize>` and `ranks_before` (strict successor over `priority_precedes`, whose last key is the slot); `confirm_by_block_acceptance`, `transaction_expiry_sequence`, `NO_EXPIRY_SEQUENCE` and the stale `dead_code` allows removed.
- **AC2 / AC3 / AC4 (D4):** the drive is one module, `api/mempool_drive.rs` (`expired`, `shares_utxo_input`, `confirm_in_mempool`, `readd_to_mempool`, `expire_mempool`); `confirms` sits beside `same_key` in `api/duplicate.rs`. The window rules became free functions in `api/step.rs` (`anchor_outside`, `utxo_outside`), called by `anchor_below_window`, `locate_utxo_source` and step (3) — free so that `expire_mempool`'s closure does not borrow `self` while the mempool is borrowed mutably (the story placed `expired_for` "beside the step's rules"; it lives in the drive module and calls the step's functions). `anchor_below_window`'s `seq != 0` guard was dead (`0.saturating_sub(w) = 0`; mutant M3 survived) and is removed.
- **AC5 (D3):** `signatures_known_valid` replaces the bare bit-6 guard at the transfer and registration signature; `apply_complex` evaluates it once per transaction (`input_count() != 0`); intake passes `is_verified = !is_deferred`.
- **AC6:** `reenter_collecting` clears the mempool before the spine.
- **AC7 / AC8 tests:** blockchain 687 per scheme (673 + 14 new in `api/tests/mempool_drive.rs`): step (2) incl. 7.3 W1, D5, a switch (re-add, verified bits, ordinary survivors, no shared keys, same derived state as a node without a mempool), re-verification after a switch, a restore with a full pool (FR33 eviction stands), the expiry boundary table, a head extension on `W = 6`, a committed switch and a restore expiring at their heads' bounds, no carry-forward re-add, the skip (0 verifications vs 4 on a replica; forged same-key bytes verified; Deferred verified; a future-anchored Deferred entry unverified), DEC-315, determinism. Helpers made `pub(super)` in `api/tests/switch.rs`: `zero_tip_chain`, `full_w6_genesis_with_node_one`, `w6_node_one_prefix`, `seeding_balance_block`. Mempool 40 per scheme (34 on `main`: 8 added, 2 expiry tests removed, 3 renamed — corrected at the code review, P9).
- **Mutation pass (backup, byte-compare, restore with a fresh mtime):** 24 mutants, 21 killed. Equivalent: M3 (the `seq != 0` guard — removed), M5 (`idx != NONE_REF`: at intake exact bytes in the pool are Duplicate-in-mempool first) and M6 (`is_ready()`: outside Ready the pool is empty) — both kept: M5 states DEC-364's "never at intake", both save a hash per transaction.
- **AC9 measurements** (`footprint.py`, same checkout path, `main` → branch; schnorr / `bls-min-sig` / `bls-min-pk`): static RAM −1 024 B each (mempool 24 304 → 23 280 B); node flash +2 804 / +2 744 / +2 744 B at dev-story, +2 824 / +2 764 / +2 788 B after the code review (blockchain +2 860 / +2 948 / +2 832 B); node peak unchanged 29 600 / 46 256 / 57 928 B (`bls-min-sig` poll frame −8 B; the probe frames move `receive_block` / `initialize_from_storage` +16 / +8 / 0 B and `process_genesis` +8 / +8 / 0 B, off the node's deepest path); margins 20 008 → 21 032 / 21 204 → 22 228 / 19 990 → 21 014 B; `max_nodes_fit` 1 436 / 451 / 524; every gate passes. `story-7-4-review.footprint.json`.
- **AC10 gates:** all green per scheme — mempool test / clippy / miri `init_`; blockchain test / clippy / miri `init_` (6) / `cargo tree` embassy-alloc empty; node-runtime tests (7), clippy and thumbv6m release builds; node-rp2040 release build + clippy; `footprint.py` exit 0; `cargo fmt --check` in both touched repositories.
- **`_bmad-output`:** `epics.md` (7.4 amendment: lifetime `2W`, the DEC-362..369 note, the stale "first link" and "uniqueness-key lookup" lines, the RAM note; archived copy `archive/epics-pre-7-4-dev-2026-11-28.md`), `deferred-work.md` (TopNIter, competing variant, 7.3 W1, `IndexEntry` bit-packing, triage 621 closed).

- **Code review fixes (2026-11-29, RD1 → DEC-370, P1–P10):**
  - DEC-370: `readd_to_mempool` skips a transaction whose key the pool already holds — the invariant AC3 relied on breaks through 7.3's scan read fault (DEC-350), which can admit an on-chain transaction Deferred.
  - Tests: `a_re_add_skips_a_key_the_pool_already_holds` (new), `an_undone_balance_block_re_adds_nothing_and_clears_the_bits` (new), `surviving_and_re_added_entries_are_verified_again_after_a_switch` (2 verifications counted; was the surviving entry alone), the capped-Deferred entry verified when its block arrives (counted), D5's other-block same-index entry, the restore's non-empty re-add and key uniqueness, the carry-forward block mixed with an ordinary transaction, determinism over a full pool, a failed switch, its restore and a DEC-205 re-entry (fees compared), and the crate's `top_n` checked pairwise by the full priority order with Deferred entries and a prefix. Blockchain 689 per scheme (673 + 16), mempool 40.
  - Docs: the crate header's DEC references, `clear`'s doc, `commit_switch` / `switch_toward` (the expiry runs first in the commit; it reads the head and the literal `W`), `mempool_drive.rs`'s Trigger A sentence.
  - D2's host figure: step (3) costs about 1 µs per call over 128 entries (release build); the RP2040 figures (step (3), the skip's SHA-256 lookup, the re-add scan) are on the Epic 12 radio story's timing list (deferred-work).
  - `_bmad-output`: deferred-work triage 449 noted built, the timing item added, two code-review deferrals (7.5); `epics.md` 7.5 note lists `restore_original` among FR15's sites. KB #99 third commit: DEC-370, FR32 / digest / op-model / architecture wording.

### File List

- moonblokz-mempool: `src/lib.rs`
- moonblokz-blockchain: `src/api/{mod,mempool_drive,duplicate,step,switch,forward,transaction_intake}.rs`, `src/api/tests/{mod,mempool_drive,switch}.rs`
- moonblokz-info (KB #99): decision register, PRD, FR digest, operating model, architecture, implementation, algorithm, glossary, system constraints
- workspace: `story-7-4-review.footprint.json`, `story-7-4-review.gen.py`, `story-7-4-review.html`
- `_bmad-output`: this story file, `sprint-status.yaml`, `planning-artifacts/epics.md`, `implementation-artifacts/deferred-work.md`, `archive/epics-pre-7-4-dev-2026-11-28.md`

## Change Log

- 2026-11-28 — create-story: context, AC1–AC11, D1–D7 (recommended, awaiting ratification), KB divergences, the DEC-361 open question.
- 2026-11-28 — D1 (a) ratified → DEC-362 (step (2) = the Already-confirmed relation; a registration by `new_public_key` alone). D2's edge-case wording corrected (`s = W`).
- 2026-11-28 — D2 corrected at the Project Lead's objection: a switch to a lower head is inadmissible once the window matured (DEC-209, `is_admissible`), so `S_tail` and the block rule agree in every reachable Ready state; D2 is now a representation choice (RAM and one definition), the KB's `S_tail` wording stands, and the lower-head test is removed.
- 2026-11-28 — D2 (a) ratified → DEC-363 (the expiry rule is a blockchain predicate over the step's window functions; no stored expiry, `IndexEntry` 24 B; the KB's `S_tail` wording stands).
- 2026-11-28 — D3's setter revised before ratification: verified exactly at Accepted (the note's rule), not at every dry-run `Ok` (the capped-Deferred gain is rare and needs a second return value).
- 2026-11-28 — D3 (a) ratified → DEC-364 (set at Accepted; cleared at every undo of the active head and by `clear()`; consulted in every Ready Tier-3 derivation with a slot, never at intake; covers every signature of the transaction).
- 2026-11-28 — D4 (a) ratified → DEC-365. D5 recommendation revised from (a) to (c) before ratification: the variant stays (PRD FR32) but step (2) marks it Deferred, which is FR14's verdict for it (DEC-353); AC1 / AC2 / AC8 / Tasks follow.
- 2026-11-28 — D5 (c) ratified → DEC-366. D6 text extended (DEC-309 consistency note, option (c) selective demotion) before ratification; recommendation unchanged (a).
- 2026-11-28 — D6 (a) ratified → DEC-367 (surviving ordinary entries stay ordinary across a switch; only the verified bit clears; a deliberate exception to DEC-309's reasoning, justified by cost).
- 2026-11-28 — D7 (a) ratified → DEC-368. All decisions settled; dev-story starts with Task 0 (the KB PR). Open: the DEC-361 FR14-exception question carried from 7.3.
- 2026-11-28 — DEC-361 as FR14's third named exception ratified → DEC-369 (wording only: FR14 list, example, Evaluation sentence; FR31; digest; DEC-361 status).
- 2026-11-28 — dev-story: Tasks 0–7 built (mempool #7, blockchain #50, KB #99), 14 + 8 tests, mutation pass, measurements; KB built statuses and the review page in progress.
- 2026-11-28 — code review: 1 decision (RD1 (a) → DEC-370), 10 patches, 2 deferred (7.5), 21 dismissed.
- 2026-11-29 — code review fixes applied ("mehet"): DEC-370 and P1–P10; gates green (blockchain 689, mempool 40 per scheme); re-measured (node flash +20 / +20 / +44 B over dev-story); KB #99 commits `9e3b3dc` / `26a195f`; status → done.
