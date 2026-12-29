# Story 6.3: Reversible Chain-Switch Reconciliation — Backward Rollback / Forward Replay & State Coherence (FR23, FR24, FR25, FR39; FR19 event (iii), FR21 (iv))

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1–D6 are RATIFIED (Project Lead, 2026-10-22) as DEC-166..171, and Task 1 is done** (KB branch `kb/story-6-3-ratification`, stacked on PRs #40 / #41). The ACs follow the ratified options unchanged.
>
> **2026-10-22 update (DEC-159..165, KB PRs #40 / #41).** D1 is re-based on DEC-159: there is no deep zone, and a switch is admitted only within `H` blocks of the node's own head. The proposed register numbers moved to DEC-166..171 and AR-018 / AR-019, because DEC-159..165 and AR-017 are now taken; O-011 is decided by DEC-159. The FR70 twin hold (DEC-163) belongs to Story 6.12 at the FR22 comparison, not to the walk. D1–D6 were ratified later the same day (see below).
>
> **2026-10-29 — DEC-204 (Project Lead): no trust in the switch.** Skipping a due FR48 replay is exact evidence wherever the binding can be evaluated, and no ready-state switch trusts a block it cannot see. Concretely:
>
> - **AC1:** the gate gains the evaluability condition `max(A + 1 − W, 0) ≥ L`, where `L` is the lowest retained active-chain block (the root). Otherwise there is no switch and no deletion.
> - **AC4:**
>   - the replay evaluates the binding of every replayed block at `s ≥ W` against `ancestor_at(parent, s − W)`;
>   - the resolver is **not** changed (`trust_below_anchor` stays `false` in Ready), and the `:11874` rewrite is dropped.
> - **D1** is amended: the interim trust is withdrawn, and AR-018 is mitigated.
> - **Before Story 6.14 retains the horizon** (`R = 0`), a chain whose tail has advanced does not switch. The in-place tests therefore use genesis-anchored chains whose tail has not advanced yet (AC11).
> - The horizon retention, `H`'s configuration and the `W + H` readiness moved from 9.7 to the new Story 6.14, which runs right after this one. The FR3-pass binding check is also there.
>
> **2026-10-29 re-read against the KB (DEC-172..203, `moonblokz-info` up to PR #65).** D1–D6 are unchanged. Later decisions touch this story only as follows:
>
> - **The undo step will be extended by its owners, not here:**
>   - DEC-176, the per-target credit cap, changes `apply_block` / `undo_block` (owner 7.2);
>   - DEC-178, the liveness credit, is undone by a subtraction (owner 7.2);
>   - DEC-175 and DEC-184, the exclusion and late-node resets, are inverted through their snapshots (owners 6.13 and 6.6 / 6.7 / 7.2);
>   - DEC-192, the circulating-currency projection, has its own inverse (owner 7.6).
>   Build the undo as one per-block method, so that each owner adds its own inverse inside it (AC2, AC8).
> - **DEC-193 (owner 9.7):** after a failed switch, 9.7 retries the next-ranked head of the same admission. So `switch_toward` returns its outcome (switched / restored with a deletion / restored without one), and 9.7 loops on it. 6.3 itself still retries nothing (AC6 step 6).
> - **DEC-196 (owners 7.1 / 7.3):** the UTXO distance bound tightens from `≤ W` to `< W`. A replayed block's references then start at `s − W + 1`, above its dropped block, so the AC1 evaluability gate covers them too. If 7.1 / 7.3 lands first, the AC4 references follow the new bound.
> - **DEC-161 / DEC-188 (owner 9.7):** stale-branch reclamation also runs at the chain-switch step. The hook point is the AC5 commit, after the deferred releases. 6.3 builds no reclamation.
> - **DEC-162 / DEC-163 (owner 6.12):** the new signature preimage and the twin hold at the FR22 comparison. They do not change the walk; the pre-pass and the replay call `verify_block_creator_signature` unchanged.
> - **DEC-177 (owner 9.7):** window-anchored readiness at `W + H` changes where `C` lies for a joiner; the D2 mechanism is unchanged.
>
> **Read "Decisions" and "What does not exist" before starting.** This file reconciles `epics.md` Story 6.3 (`:1220-1276`, with its 2026-10-09 reconciliation notes and the 6.1 / 6.2 create-story notes) against the PRD and the source. Where they differ, this file wins.
>
> **Baseline:** `moonblokz-blockchain` `main` = `d1c35f3` (Story 6.2 merge #29), `moonblokz-vote` `main` = `105eb85`, `moonblokz-info` `main` = `a7211a3`. The 6.2 record gives 326 blockchain tests and 58 vote tests, clippy 0 warnings; confirm in Task 2. Line numbers below are for `d1c35f3`; `api.rs` is 15 318 lines, and its `mod tests` starts at `:5848`.

## Story

As a blockchain-module developer,
I want the FR22 win that Story 6.2 detects to switch the active branch by an atomic, in-place, block-by-block walk: back from the old head to the common ancestor using exact per-block inverses, then forward to the new head through the shared Tier-3 step, so that a failure at any point restores the original chain exactly,
so that a Ready node follows the heaviest admissible branch, and no caller can ever observe a blend of pre-switch and post-switch state (FR23, FR24, FR25, FR39).

## Acceptance Criteria

**AC1 — The switch entry point: `switch_toward(head)` becomes real (DEC-153; D1, D2, D5, D6).**
- `switch_toward` (`api.rs:4511-4528`) keeps its two call sites: the end of `receive_block` (`:2422-2428`) and after restart step 6 (`:1702-1711`). It still runs after the continuation and the side-branch driver, never inside a loop over `chain_heads` (`:2418-2421`).
- In order, inside one call:
  1. **Common ancestor `A`:** walk `parent_ref` down from `head` to the first block with `is_on_active_chain` (the connection point; the same rule as `walk_side_branch` `:4563-4567` and `chain_heads::locate_anchor` `chain_heads.rs:248`). This is RAM only. No ancestor found means a local inconsistency: no switch.
  2. **Bound gate (D1, D2):** the in-place walk runs iff `A.seq ≥ max(S_head.seq − H, C)` — the divergence point `D = A.seq + 1` then satisfies FR58's `D ≥ S_head − H + 1` (DEC-159) — where `C` is the completeness horizon (D2) and `H` comes from the D1 seam.
     - `A.seq ≥ S_tail.seq` always holds for a Connected head (DEC-125/126). It stays inside the one predicate, as a real check, not a separate one.
     - Otherwise there is no switch: the branch is outside the FR58 bound, and its reclamation is 9.7's (DEC-159, DEC-161). Leave an FR64 placeholder.
     - **Evaluability (DEC-204):** also `max(A.seq + 1 − W, 0) ≥ L`, where `L` is the sequence of the lowest retained active-chain block (the root, `parent_ref == NONE_REF`; `S_tail` while `R = 0`). Every block that the replay or a restore drops (`s − W`) or references (`≥ s − W + 1`) is then retained.
       - Otherwise there is no switch and no deletion: the blocks cannot be evaluated, which is not evidence. Leave an FR64 placeholder.
       - It is RAM only: one comparison.
       - With the horizon retained (Story 6.14) it coincides with FR58's bound. Before that, it refuses every switch on a chain whose tail has advanced.
     - Put the gate in one predicate (proposed `in_place_switch_allowed(A)`). Story 6.14 feeds it the configured `H` and the retained root; there is no deep-zone dispatch.
     - The FR70 twin hold (DEC-163) is added by Story 6.12 to the FR22 comparison before `switch_toward`; the walk is unaffected.
  3. **Signature pre-pass (D5):** over the new-branch blocks above `A`, bottom-up, before anything is mutated.
  4. **Backward walk (AC3)**, **forward replay (AC4)** and **commit (AC5)**, or on failure the **restore (AC6)**.
- Remove the `#[cfg(test)] last_switch_target` field (`:810-814`), its `init` write (`:1000-1001`), its `new()` write (`:1043`), its `init_*` test assertions (`:6248`, `:6272`, `:6325`, `:6345`, `:6365`) and the `switched_to` helper (`:14590-14607`). A switch is now observable through `current_active_head()` / `active_chain_head_idx` (6.2 D2, AC4).
- The public API does not change. `ReceiveBlockOutcome` is the admitted block's outcome, whatever the switch does.

**AC2 — The committed-block undo: the exact inverse of `validate_and_derive_block` (E6-10 / DEC-061; D4).**
- One method, proposed `undo_committed_block(view, idx)`, inverts `commit_block` (`:3545-3575`) and then `derive_block`'s effects (`:3326-3537`). It reuses `invert_transactions` (`:3859-3894`) and `invert_complex` (`:3901-3932`); it does not copy them. Doc `:3848-3858` names exactly what is missing.
- **Fallible preparation first, then infallible effects** (the 6.0 D1 discipline; nothing is mutated before the last fallible operation):
  1. *(fallible, reads)* For a balance block `B`, compute each listed owner's previous seed source by the backward scan (D4):
     - copy its owner ids into a local array, bounded by `(MAX_BLOCK_SIZE − HEADER_SIZE − BALANCE_HEADER_SIZE) / NODE_INFO_SIZE` (`NODE_INFO_SIZE` = 48);
     - drop the read copy;
     - run the scan in its own `#[inline(never)]` frame;
     - then re-read `B` for steps 2–6.
     This costs one extra read per undone balance block, and keeps two 2 KB buffers from being alive at once (AC12). A failed read is a **local** failure.
  2. *(fallible, atomic)* `vote_engine.undo_block(view)` (`moonblokz-vote/src/lib.rs:429-452`). It is preflighted and fails closed.
     - `UnreachableInterestState` / `AccumulatedVoteUnderflow` cannot occur on a block whose seeded nodes' snapshots I-09 verified (DEC-156, D2). If one occurs, it is a **local** failure (corruption).
     - Map `undo_block` errors to a local failure directly. Never route them through `is_evidence` (`:668`), which calls every `Vote(_)` error evidence.
     - Mirror the `BlockView::from_bytes` gate at `:3551`.
  3. *(infallible)* Clear the block's own available-UTXO bits (`blocks.clear_available_utxo(idx)`, `blocks.rs:740-746`). When blocks are undone top-down, every descendant spend of those outputs has already been undone, and side branches never touch bits, so the bits are exactly `0..utxo_outputs`, all set.
  4. *(infallible)* Apply the seed-source restore computed in 1 (D4).
  5. *(infallible)* Reverse the FR36 creator credit: `debit(creator, mined_amount + total_fees)` iff `seq > 1 && is_seeded(creator)` (the gate of `:3557-3562`, evaluated on the post-state; a block never registers its own creator).
     - `total_fees` is not stored (`BlockDerivation` `:679-684`), so it is recomputed from the payload by one pure helper:
       - node transfer: `fee`;
       - registration: `fee`, except in block #0;
       - complex: `Σin − Σout` when `input_count > 0`.
     - The helper mirrors `apply_transaction` / `apply_complex` exactly, including `saturating_add` on the sums and `saturating_sub` for the fee (`:3778`, `:3802`, `:3833`, `:3840`). `in_sum` also counts unseeded balance inputs and trusted UTXO inputs. Tier 1 bounds the sums (`staged_validation.rs`), so they are exact.
  6. *(infallible)* `invert_transactions(view, idx, usize::MAX)`. Its gates are evaluated on the state right after each transaction, which steps 3–5 have restored.
- **Balance block (E6-11 / O-009):** in Ready a balance block seeds nothing, because its entries equal the derived pre-state (D9 / DEC-025). The seeding inverse is therefore the identity. Its undo is the vote undo plus the seed-source restore. Record O-009 as decided by DEC-025 (Task 1).
- **Block-entry state:** `set_status(idx, Connected)`, `set_on_active_chain(idx, false)` (FR9 Active → Connected, `staged_validation.rs:85-94`). The signature-verified bit stays set (DEC-157). `head_ref_count` and `parent_ref` are unchanged.
- The exactness preconditions are **real checks, not `debug_assert!`**. Example: before the seed restore, each owner's current seed source must be this block. A violation is a local failure, and the walk restores (AC6).
- Unit tests: `validate_and_derive_block` followed by `undo_committed_block` is the identity on `node_info`, the vote engine, every available-UTXO bit and the watermark. Cover a transfer block, a registration block, a complex block with UTXO inputs and outputs, a balance block, a block crediting its creator, a deviation block, and genesis #1. Compare with an explicit before-snapshot; extend `assert_same_state` (`:12602`).

**AC3 — The backward walk (FR23, FR39).**
- From the old active head `O` down to `A`, one block at a time. Each step:
  - reads the block once into its own frame (the `apply_stored_child` `:4700` pattern, DEC-136);
  - runs AC2;
  - moves `active_chain_head_idx` to the parent;
  - subtracts the block's FR21 value (`block_value`, `branch_value.rs`) from `active_branch_value`, with checked arithmetic.
- `S_tail` does not move. The window shrinks: `A.seq ≥ S_tail.seq`.
- Record `Σ_old`, the old branch's value above `A`, for the restore and the value hand-over (AC5 / AC6). A `checked_sub` failure on `active_branch_value` is a local failure (restore).
- Also record the pre-switch `active_branch_value`. The restore assigns it back (AC6).
- A local failure at step `k` (read, scan, vote) runs the restore (AC6) from the current position. Nothing is deleted.

**AC4 — The forward replay: the shared Tier-3 step along the new branch (FR23, FR39, FR9 Tier 3; D3).**
- From `A` up to `head`, one block at a time. The next block is `ancestor_at(head, cur.seq + 1)` (`:4728-4741`), a RAM walk: O(`j²`) hops, with no `[u32; MAX_BLOCKS]` path buffer on the stack (9.1 pitfall).
- Each step judges the block as a head extension of the current head: the same code as `judge_head_extension` (`:4231-4275`) followed by `commit_block`, with the window gate fed by the **virtual tail** of D3. Do not write a second step.
  - **Binding (DEC-204) and window gate (D3):**
    - For every replayed block at `s ≥ W`, the dropped block is `t = ancestor_at(parent, s − W)`. It is retained, by the AC1 gate.
      - Classify `t` on the walk's current state: `classify_tail_drop` takes the block index (`snake_chain.rs:72-88`).
      - Apply `tail_drop_binding` (`:109-124`).
      - This runs also where the backward walk has shortened the window below `W`. Before Story 6.14 that case is unreachable, because the gate refuses it; it is tested in 6.14.
    - When the extension would make the window longer than `W`, measured from the virtual tail, the dropped block is the virtual tail itself, and a virtual advance follows.
    - Read the value of the block that becomes the next virtual tail (`block_value_at` `:4294`; the `new_tail_value` `:4281` logic, given the tail index).
    - Then advance the **virtual** tail. Nothing is released yet.
    - A binding violation is exact evidence.
  - **`Projection::COMPLETE`** (`:614-621`).
  - **UTXO references: no trust (DEC-204, replacing the replay half of DEC-147).**
    - `resolve_and_spend_utxo` (`:4093-4127`) is unchanged, and `trust_below_anchor` stays `false` in Ready.
    - The AC1 gate guarantees that every referenced block of the replay and of the restore is retained. Each reference therefore resolves against its available-UTXO bit and its stored amount.
    - A reference that does not resolve is exact evidence, as at a head extension.
  - **Registration-key uniqueness** against the branch's own roster (DEC-147, I-24) follows by construction: the state is the new branch's state at that point (`apply_transaction` [E] `:3727-3731`). Test it (AC11).
  - **I-09** (`check_header`, `:3509-3520`) and every other Tier-3 check run unchanged.
  - **The signature check is skipped for a marked block** (`:3366-3381`, DEC-157). Every block the D5 pre-pass verified is marked.
  - **FR39 isolation is structural:** `ancestor_at` walks this block's own ancestry, so an output that exists only on the abandoned branch is unreachable, and a spent or out-of-range output is invalid (`UtxoUnavailable` / `UtxoUnresolvable`).
- On success: `set_status(idx, Active)` (FR9 Connected → Active), `set_on_active_chain(idx, true)`, `active_chain_head_idx = idx`, `active_branch_value += value`.
- **No zero-init of available-UTXO bits** (FR39): bits change only through the step's spend and its own outputs.
- **FR38 creator order** is computed from the vote state (`top_creator`, vote `lib.rs:598`), so there is nothing stored to undo. The vote undo and re-apply are the creator-order refresh FR39 requires.
- **End of the replay, before the commit:** check that `active_branch_value == branch_value_of(head)`. A mismatch is a local failure (restore). Nothing has been committed yet.
- Exact evidence at block `b` → AC6 (evidence). A local failure → AC6 (local).

**AC5 — The commit: deferred tail advances, FR21 (iv), FR19 event (iii) (D3; DEC-144, DEC-125/126).**
- After the last new-branch block is applied and the end-of-replay check (AC4) has passed, nothing can fail any more. Then, in this order. The order matters: `advance_snake_chain_tail` calls `reclaim_stale_fragments`, which relies on current caches (`:4880-4885`; compare `establish_snake_chain_window` `:4846-4853`). A release may also delete `O`.
  1. **FR19 event (iii):** `chain_heads.recompute_all_caches(&self.blocks)` (`chain_heads.rs:840-849`), RAM only.
     - Connection points move down, to `A`, for heads forking off the old branch, and up for heads forking off the new branch.
     - **No head demotes** (DEC-048 / DEC-064).
     - `head_ref_count` is unaffected.
  2. **FR21 (iv) value hand-over (DEC-144), before any release:**
     - clear the new head's entry value (`set_branch_value(head, 0)`; the active value is never an entry);
     - if an entry names the old head `O`, set it to the pre-switch `active_branch_value`;
     - if `O` has a Stored child, the entry belongs to that child. It becomes a pending side head, valued by the 6.1 driver at the next admission (6.1 D3 note).
  3. **Deferred tail advances (D3):** run `advance_snake_chain_tail()` (`:4946-4999`) once per virtual advance.
     - After each `true` return, subtract that advance's new-tail value from `active_branch_value` and from every Connected head (`chain_heads.subtract_branch_value`, `chain_heads.rs:359-372`; this now includes `O`). This is FR21 event (iii), the same arithmetic as `promote_head_extension` (`:4313-4320`).
     - The walk keeps the per-advance values in RAM (one `u64` per pending advance), or re-reads none: the values were read in AC4.
     - The release step deletes branches forked at released blocks (DEC-125). That may include `O`'s branch, and its entry, when `A` is released. This is correct after success: such a branch can never switch back.
     - A `false` return (tail not flagged or not the root) is an invariant breach: a real check. Stop advancing, and leave an FR64 placeholder for the log.
     - Never release a block whose classification read failed (9.1 pitfall).
     - Every value other than these subtractions is unchanged (FR21 (iv)).
  4. FR64 placeholders: the active-branch change with the old head, the new head and `A`; the step counts (11.2).
- **No comparison follows** (FR22 (d), 6.2 AC7 (d)), and the continuation and the driver are not re-run. A Stored local-failure child of the new head is picked up by the next admission's continuation.

**AC6 — Failure: restore the original chain in place, then delete the offender (E6-12 / O-010; D3).**
- **Evidence at new-branch block `b`** (Tier-3 exact evidence, the binding, or the D5 pre-pass):
  1. Undo the new-branch blocks already applied above `A`, top-down, by AC2.
  2. Re-apply the old branch from `A` to `O` by the same forward step (AC4), with the virtual tail reset to the physical tail. Its blocks are marked, so there is no signature re-verification.
     - Normally its checks pass again: the same state and the same blocks (FR63).
     - **Any `Err` while re-applying an old-branch block is a restore failure** (below), whether evidence or local. `is_evidence` is not consulted, and nothing on the old branch is deleted.
     - This is reachable: blocks that a window-anchored FR3 pass applied above `C` were never checked against I-09 rule 3a (top identity, `complete` only; vote `lib.rs:540`). With an FR50 coverage gap, `UnseededActor` is possible too (deferred-work 6.2 "top identity", 6.0 item 3).
  3. Assign the recorded pre-switch `active_branch_value`. A mismatch with the value recomputed by the restore is an invariant breach: log it with an FR64 placeholder; it is not a failure.
  4. Delete `b` with its transitive descendants: `delete_subtree_with_followup(b)` (`:5329-5377`), Ready-safe, with no FR5 working-set rollback or phase reversion (FR5, DEC-019).
     - Drop every block buffer first (pitfall: no 2 KB read copy alive beside the 2.4 KB delete set).
     - Exact evidence is the only path to a deletion.
  5. The entry that the deletion retargets onto `b`'s parent `p`, when `p` is a Connected side block, gets the value `old_active − Σ_old + Σ_new(A, p]`, all in RAM from the walk.
  6. No comparison, and no retry in this call (FR22 (d); FR5-type deletions do not re-trigger). The prefix competes again at its next trigger event or at a restart. `switch_toward` returns which of the three outcomes happened, so that 9.7's DEC-193 retry can loop over the admission's next-ranked heads without changing the walk.
- **Evidence found by the D5 pre-pass:** skip steps 1–3; nothing was mutated. The pre-pass reads only the new branch.
  - When it deletes `b`, the entry retargeted onto `p` (if `p` is a Connected side block that became a childless tip) gets `branch_value_of(head) − Σ_new(p, head]`, summed by the pre-pass.
  - A pre-pass read failure is local: no switch, and the marks already set stay.
- **Local failure** (a read, the scan, a vote engine refusal, `MissingBlock`): the same restore (steps 1–3), and **no deletion**. The candidate stays and is reconsidered at its next trigger event or at a restart (the 6.2 D2 behaviour, now for local faults only).
- **Restore failure** (a read fails while re-applying the old branch; a corrupt store) — *amended by DEC-205 (2026-11-07)*:
  - the walk stops where the restore reached; every step is atomic, so nothing is half-applied;
  - the offender, if any, is still deleted; nothing of the old branch is;
  - the node does **not** stay Ready on the shorter chain, which would break every rule that assumes a matured window of `W` blocks with the horizon below it: it re-enters collecting over its retained tree (derived state discarded, every block Stored, `chain_heads` rebuilt, no durable re-read) and runs the FR2 spine; a re-entry that reaches Ready runs one comparison (`Ready → Collecting`, OPS §2 T9).
  - *(Original text: the node stayed Ready on a valid, shorter chain, as a recorded residual.)*
- **Never** FR5's `recover_from_failed_pass` (`:2864`, Processing only). The only phase change is DEC-205's re-entry after a restore failure.
- The 6.11 phantom-bit class (rollback leaving derived bits set) is the main hazard. After any restore, the available-UTXO bits of every block equal their pre-switch value. Test it explicitly.

**AC7 — FR24 / FR25 / NFR6: coherence and the first-class path.**
- The whole switch, or the whole restore, completes inside the one `receive_block` / `initialize_from_storage` call. The core is single-threaded and synchronous (ADR-006): no query, tick or event can interleave. Every surface (`current_active_head` `:5100`, `on_tick` `:5010` → `chain_info_at_head` `:5822`, the `todo!()` queries) observes either the pre-switch or the post-switch state.
- **No durable write.** Statuses, flags and bits are RAM only; block bytes are unchanged. A restart re-derives the chain (AC10).
- The switch is an ordinary path at the end of the admission, not an error flow. Its outcomes are a switched head, a restored head with a deletion, or a restored head without one. Deferred signature validation (Epic 7), approval legitimacy (6.6 / 6.7) and mempool reintroduction (7.4) are owned elsewhere (epics note).

**AC8 — Mempool and projection seams: not pre-built (DEC-058; FR23, FR32, FR35).**
- `moonblokz-blockchain` has no mempool dependency (system-constraints §0), so nothing is built for it.
- Document in the walk the three places Story 7.4 hooks in:
  - per undone block (FR32 (1), re-add);
  - per applied block (FR32 (2), remove);
  - once after the commit (FR32 (3), window expiry).
- The restore must be able to carry the same hooks: undoing new blocks re-adds, and re-applying old blocks removes.
- 7.2 extends the per-block update set inside the same two steps (`epics.md:1601-1607`). 9.3 converts the seed-source representation (D4).
- Later owners add their inverses inside the AC2 undo:
  - 7.2: the DEC-176 credit cap and the DEC-178 liveness credit;
  - 6.13: the DEC-175 exclusion;
  - 6.6 / 6.7 / 7.2: the DEC-184 late-node resets;
  - 7.6: the DEC-192 circulating currency.
  Nothing is pre-built for them (system-constraints §0).

**AC9 — The completeness horizon `C` (D2).**
- One `Blockchain` field, proposed `complete_from_sequence: u32` (+4 B), RAM only.
- Set at every FR3 promotion to the highest sequence at which the pass floor-seeded a node (`floor_seeded`, `:3414-3449`):
  - a genesis-anchored pass, or `process_genesis`: `0`;
  - a window-anchored pass that seeds nothing: the promoted head's sequence (conservative; FR50 coverage is 9.3).
- Mechanism:
  - record the floor-seeding sequence in the pass-local `Projection` (a new field; `COMPLETE` sets it to 0) where `floor_seeded` is set (`:3440-3446`);
  - `run_processing_pass` (`:3045`) returns it next to `window_value`, and its test callers (`:13545`, the `.map(|_| ())` sites) adjust;
  - restart re-derives it through its FR3 pass.
- Written by `init` (Miri `init_` tests) and cleared wherever the FR3 state is reset.
- It needs no update when the tail passes it, because `max(S_tail, C)` then equals `S_tail`.

**AC10 — Determinism and restart equivalence (FR63, NFR5, AR16).**
- After a switch, the derived state equals a from-scratch FR3 reconstruction of the new chain on a fresh genesis-anchored node: `node_info`, vote, available-UTXO bits, watermark, seed sources, `active_branch_value`, the window, and the `chain_heads` caches and values.
  - Template: `forward_extension_matches_fr3_restart_and_replay` (`:13219`).
  - Extend `assert_same_state` with `active_branch_value` and the window indices.
- The same block set delivered in two admission orders gives the same final active head (by hash).
- **Switch → `restart()` → the same active chain:**
  - FR2 at restart picks by sequence and hash (`:1456`), not by value;
  - the step-6 comparison then switches again (`:1702-1711`).
  - Use a genesis-anchored fixture (`C = 0`).
- Record the window-anchored case, where `A < C` after the rebuild, as a residual for 9.7 (Divergences).

**AC11 — Tests.**
- Fixtures declare `active_chain_length` (5.11 rule); use real `Crypto`, never `NoCrypto`.
- `MemoryBackend` in `TestChain` holds **8 durable slots** with `MAX_BLOCKS = 16` and `MAX_BRANCH_COUNT = 4`, so keep fork fixtures within 8 live blocks.
- **Fixtures for an in-place switch use a genesis-anchored chain whose tail has not advanced yet (`C = 0`, `L = 0`)** (DEC-204: before Story 6.14, a chain whose tail has advanced does not switch). Use `ready_genesis(4)` (`:12489`). A new branch may cross `W`, so that the virtual tail advances and the commit releases. This applies to tests 1, 3, 6, 7 and 12.
  - A window-anchored segment without a balance block (`valued_w4` `:13889`, `w4_ready_on_segment` `:11145`) has `C = S_head` (AC9), so every fork in it is refused. These become the **no-switch** cases of test 8.
  - For test 8's "switches" case, build a window-anchored segment whose first in-window block is a balance block listing every node the later blocks name, so `C` = that block (FR50 coverage).

**Fixture rebase first (Task 3).**
- **Enumerate the rebase set first.** Temporarily make the no-op `switch_toward` panic (or count calls) and run the suite. Every test that reaches it is in the rebase set. Record the list in the Completion Notes.
- Known members:
  - the fr22_* tests: `:14624`, `:14655`, `:14692`, `:14720`, `:14758`, `:14798` (`fr22_admissibility_follows_the_w4_window`, window-anchored: rewrite it on the balance-block W4 fixture above, or assert the zone-gate refusal), `:14840`, `:14889`, `:14921`;
  - `fr28_two_stage_scoring_end_to_end` (`:15149`);
  - the 6.1 side-value tests whose side heads outrank the active branch with free headers:
    - `tail_advance_subtracts_the_new_tail_everywhere` `:13954`;
    - `side_blocks_are_judged_before_their_write_and_valued` `:14212`;
    - `driver_deletes_a_failing_side_block_and_values_the_retarget` `:14367`;
    - `:14399`, `:14425`;
    - `side_reference_below_the_tail_within_w_is_trusted` `:14444`;
    - `side_walk_read_failure_is_retried` `:14469`;
    - `branch_values_are_order_independent_and_survive_a_restart` `:14500`;
  - the i09 / branch-independent tests `:14958`–`:15275`;
  - the `last_switch_target = None` writes at `:14646`, `:14848`, `:14878`.
- **The fix:** side branches with free `valued` / `revalue` headers that win the comparison are now refused by I-09 in the replay (restore and delete, not a switch).
  - Rebuild them with real headers derived against `A`'s vote state (`real_on` `:13803`, `alt` `:13775`, `votes_for` `:13747`), or give them a value below the active one where the test is not about switching.
  - Replace `switched_to` with assertions on the active head, by hash.
  - Keep one free-header case per scenario as the forged-value test (6.).
- `fr22_comparison_reads_nothing` (`:14889`) arms a read fault on the active head. The comparison still reads nothing, but the switch now reads that head and must restore cleanly (6.). Split the assertion.
- Do not use `extend_active_head` (`:11169`) for anything involving UTXO bits (`deferred-work.md:439`).
- **State comparisons** (AC10, test 6): `assert_same_state` (`:12602`) compares `BlockTable` by a derived `PartialEq`, which includes the one-way verified bit and slot indices.
  - Compare with a variant that masks `FLAG_SIGNATURE_VERIFIED` and excludes deleted slots.
  - Against a fresh node, compare per block by `(sequence, hash)`: status, flag, bits, and the seed source mapped from slot to block.
  - Compare `chain_heads` by head hash and value, because slot indices differ.

1. **Cheap switch, depth 1 and depth k:**
   - a heavier sibling of the head;
   - a heavier fork two or three blocks deep, including one whose new branch crosses `W` on a W4 genesis chain whose tail has not advanced, so the virtual tail advances and the commit releases.
   Assert the head (hash), statuses (Active / Connected), flags, values, bits, and that `chain_heads` has no demotion.
2. **Undo identity** (AC2), per block kind (listed there).
3. **FR39 UTXO:**
   - a new-branch spend of an output created only on the abandoned branch is refused, restored and deleted;
   - a spend of a shared output that the abandoned branch had spent is valid after the switch;
   - every reference of the replay and of the restore resolves against a retained block with its bit; nothing is trusted (DEC-204);
   - a new-branch block that skips the replay its dropped block requires (at `s ≥ W`) is exact evidence: restore, then delete it and its descendants.
   - abandoned outputs' bits are 0 after the switch.
4. **Seed sources (D4):**
   - switching back over a balance block restores each listed owner's previous source: a balance block below `A`; a registration block; `SEED_SOURCE_RELEASED` when the scan reaches the root;
   - `is_seed_source` / the next tail classification matches a from-scratch rebuild.
5. **Key uniqueness on a side branch:** a new-branch registration of a key already registered on the shared chain, or on the new branch below it, is refused at replay, restored and deleted. The same key registered only on the abandoned branch is valid.
6. **Failure paths (AC6):**
   - evidence at the first, a middle and the last new block: restore exactly (`assert_same_state` against the pre-switch snapshot, bits included), then delete `b` and its descendants; the retarget gets the RAM value;
   - a forged-value side head (free `consumed_votes`) wins the comparison, is refused by I-09 and is deleted; the active chain is unchanged;
   - a local read failure in the backward walk, in the forward replay and in the seed scan (`FailingReadStorage` `:12109`, counting reads): restore and **no deletion**; the candidate switches at its next trigger;
   - a restore failure: the offender is deleted and the node re-enters collecting (DEC-205); with a transient fault it is Ready again in the same call, equal to a node that never saw the offender; with a persistent one it stays collecting with nothing deleted until a later admission.
     - A later switch toward `O` then has `A ==` the current head: `j_old = 0`, a forward replay only. The blocks above the head are Connected, so the continuation never re-extends them.
7. **Deferred tail (D3):** a switch whose `A` is the tail block and whose new branch fails after a virtual advance restores the old branch fully. Without the deferral this is impossible, because the old branch would already be deleted.
8. **Gate (D1, D2, DEC-204):**
   - a W4 genesis chain whose tail has not advanced: a heavier fork switches in place;
   - the same chain after its tail has advanced: a heavier admissible fork inside `H` does not switch (evaluability), with nothing mutated, nothing deleted and no read of the old branch;
   - a window-anchored segment (`w4_ready_on_segment` `:11145` / `valued_w4` `:13889`) with a fork whose `A < C`: no switch, nothing mutated;
   - the balance-block W4 fixture (AC11 intro) with a fork whose `A ≥ C`: switches.
9. **Signature pre-pass (D5):**
   - a new-branch block with a bad signature by a creator registered in `(S_tail, A]` on a matured genesis-anchored chain (one seeded at or below `S_tail` is already refused at intake, DEC-157) is deleted before any mutation (count reads: no read of the old branch);
   - a block by a creator seeded above `A` is verified in the replay instead;
   - a block verified in the pre-pass is not verified again in the replay.
10. **Coherence:** the only surfaces read between admissions see either the old or the new state, never a blend.
    - Assert `on_tick`'s chain-info and `current_active_head` before and after.
    - No durable write: run the switch under `FaultyStorage` with `fail_saves = true` (`:12904`), so any write fails the test.
11. **Determinism and restart** (AC10).
12. **Negative checks** (restore each, record in the Completion Notes):
    - release the tail during the replay instead of at the commit, and confirm test 7 fails;
    - skip the seed-source restore, and confirm test 4 fails;
    - leave the undone block's own output bits set, and confirm test 3 or 6 fails (phantom bits);
    - drop the evaluability condition from the gate, and confirm test 8's advanced-tail case fails (the replay reaches an unretained dropped or referenced block).

**AC12 — Gates and knowledge base.**
- In `moonblokz-blockchain` (and `moonblokz-vote`, if touched):
  - `cargo test`, `cargo build --release`, `cargo clippy --all-targets` (0 warnings), `cargo fmt --check`;
  - `cargo tree -e normal | grep -iE 'embassy|alloc'` must be empty.
- Miri, module-scoped: `cargo +nightly miri test init_` (blockchain, `moonblokz-mempool`, `moonblokz-vote`), plus `chain_heads::`, `blocks::`, `lifecycle::`, `branch_value::`.
- Footprint (`tools/footprint/footprint.py --base moonblokz-blockchain=main`):
  - flash;
  - static RAM (expected +4 B, D2);
  - the `receive_block` and `initialize_from_storage` stack peaks against DEC-137's 24 KB. The switch nests the step (`derive_block` → preimage / `utxo_output_of` frames) under `receive_block`, beside the walk's read frame and the seed-scan frame, which must not nest with each other.
- KB and planning updates per Tasks 1 and 9.

## Decisions

Status: D1–D6 **RATIFIED** (Project Lead, 2026-10-22; proposed at create-story, 2026-10-21) as DEC-166..171. Each one names the threat-model rows it touches (algorithmic risk register; next free row AR-018), the principles it was checked against (system-constraints §0 / §0.1, DEC-139), and the PRD text it touches. Proposed register rows: DEC-166..171, for D1–D6 in order (renumbered 2026-10-22: DEC-159..165 now hold the FR58 switch bound and the twin-block decisions); O-009 and O-010 decided. O-011 is already decided by DEC-159.

- **D1 — RATIFIED as DEC-166 (re-based 2026-10-22 on DEC-159): the gate is FR58's switch bound, `A.seq ≥ S_head − H`, together with `A.seq ≥ C` (D2), with `H` from one seam. Until 9.7 retains the horizon, the FR48 binding of a replayed block whose dropped block is already released is trusted, as FR3 adoption trusts it.**
  - **The problem:**
    - DEC-159 admits a switch only when the divergence point `D = A.seq + 1` satisfies `D ≥ S_head − H + 1`, and removes the deep zone: a branch beyond the bound never switches.
    - Inside the bound, a replayed block at position `s ≤ S_head` drops block `s − W` (FR48 binding), which lies below `S_tail`. FR58 keeps it in the verification horizon, but the horizon is not built before 9.7 (below-tail retention `R = 0`, `snake_chain.rs:29`), and `verification_horizon` (ID 30, DEC-160) has no accessor before 9.7.
    - Read literally, no matured node could switch before 9.7. Forks would never heal (NFR8), and 6.2's comparison would stay dead code.
  - **What the in-place walk cannot check before 9.7.**
    - The FR48 binding of replayed blocks at `s ≤ S_head`, and the spentness and amount of a UTXO reference in `[s − W, S_tail)`, which is trusted per FR39 / DEC-129/131/147.
    - FR3 adoption does not check them either: `tail_drop_binding` is called only from `judge_head_extension` (`api.rs:4254`), and 9.1 D4 says "FR48's binding governs head extensions, not adoption".
  - **Blocks above the old `S_head`** get the full binding check through the D3 virtual tail, exactly as a head extension.
  - **Recommendation:**
    - The gate is `A.seq ≥ max(S_head − H, C)`, with `A.seq ≥ S_tail` kept as a real check.
    - `H` comes from one seam that returns the registry default, 50, until 9.7 reads the configured value. No chain exists yet, so the default is the value every chain would resolve.
    - A branch below the bound does not switch; its reclamation is 9.7's.
    - The binding and below-tail UTXO trust is an interim until 9.7 retains the horizon, and it never reaches deeper than `H`.
  - **PRD amendments** (Task 1): FR58, FR23 and FR9 Tier 3 — the pre-9.7 interim trust inside the bound, and the observation that FR3 adoption does not evaluate the binding.
  - **Threat-model check:**
    - **New AR-018 (proposed, Low; Medium if a colluding set can outweigh the honest branch at low traffic, AR-003 table):** until 9.7, a switch within the bound (and an FR3 adoption) cannot make two checks on replayed blocks at positions `s ≤ S_head`:
      - **the FR48 binding:** a winning branch may have dropped essential state there;
      - **the spentness and amount of a UTXO reference** in `[s − W, S_tail)`: a winning branch may double-spend a below-tail output, spend one already spent on the shared prefix, or declare an amount for a non-existent output (inflation).
      - Honest followers held those blocks in their window and would have deleted such blocks, so a branch like this is built only by a colluding set whose branch outweighs the honest one (AR-003 territory). DEC-159 bounds its depth by `H`.
      - Treatment: 9.7 retention (`R = H`).
    - **AR-017 (mitigated, DEC-159):** there is no deep-zone switch, so the window-anchored trust downgrade does not return here.
    - **AR-016:** a branch beyond the bound is not switched to, as DEC-159 states.
    - **AR-002:** a depth-1 equivocation is held by the FR70 twin rule (Story 6.12, DEC-163), not by this story.
  - **§0.1:** this keeps the specified incremental mechanism (the FR23 walk) instead of a reconstruction.
  - *Rejected:*
    - **(a) The literal reading:** no switch on a matured chain until 9.7, so the node cannot heal forks for two epics.
    - **(b) Pull `R = H` retention and the ID 30 accessor forward from 9.7:** the retention, its FR57 protection, the configuration-module work (DEC-160) and the admissibility revisit (DEC-154) are 9.7 scope.
    - **(c) The pre-DEC-159 interim gate `A.seq ≥ max(S_tail, C)`:** it admits switches deeper than `H`, which DEC-159 forbids.
  - **Amended by DEC-204 (Project Lead, 2026-10-29):** the interim trust above is withdrawn.
    - **The finding:** the AR-018 rationale ("only a colluding set") holds for the UTXO half, not for the binding half. A single creator whose block at the branch tip skips the replay of `S_head − W`, and outranks the head it competes with, would be refused by the nodes that receive it first and adopted unchecked by the others.
    - **The rule:** the gate adds the evaluability condition (AC1), and the replay evaluates every binding (AC4).
    - **Cost:** until Story 6.14 retains the horizon, a chain whose tail has advanced does not switch. That is liveness, not safety.
    - **AR-018:** Mitigated (DEC-204).
    - **Rejected:** keeping the interim trust; and a one-entry cache of the last tail-drop obligation (it covers only depth-1 forks).
- **D2 — RATIFIED as DEC-167: a completeness horizon `C`. No backward walk crosses a block at which a window-anchored FR3 pass floor-seeded a node (closes the 6.2 review deferral `deferred-work.md:500`).**
  - **The problem:**
    - After a window-anchored join (or a restart whose rebuild is window-anchored), the state is complete only above the last floor-seeding block.
    - Floor seeding (`seed_node`, `seed_from_balance_block`, `:3440-3449`) overwrites state and has no inverse.
    - Below it, blocks were checked by a partial projection. Their header snapshots may be unverified (I-09 authority condition), so `undo_block` could restore a wrong value or fail with `UnreachableInterestState`.
    - A forward replay from an ancestor in that zone would run `Projection::COMPLETE` on a partial state and delete valid blocks as `UnseededActor`. That is a false exact-evidence verdict, the worst kind (DEC-019).
  - **Ruling:**
    - `C` = the highest sequence the Ready-entry FR3 pass floor-seeded at; 0 for a genesis-anchored chain (AC9).
    - The walk runs only if `A.seq ≥ C`.
    - Every block it undoes lies strictly above `C`. The snapshots of seeded nodes there were verified by I-09 (DEC-156), so `undo_block` is exact given FR50 coverage.
    - The FR3 pass did not check I-09 rule 3a (top identity) on them. The restore's re-apply does, and treats a failure as a restore failure (AC6).
    - So deferred-work `:500` is resolved by D2, with the rule-3a and coverage residual carried forward.
  - **Cost:** +4 B RAM, one write per FR3 promotion, one comparison per switch.
  - **Liveness:** `C` lies near the end of the adopted segment, because each node's first appearance in the window is spread over it. Forks near the head soon have `A > C`. Only forks deeper than the joiner's entry point are refused, and forks deeper than `H` are refused by the FR58 bound anyway (DEC-159).
    - **Residual for the Project Lead to weigh:** a joiner that adopted the losing tip of a fork whose ancestor `A < C` stays on that tip until a restart (FR2 picks by sequence) or until 9.7.
      - `A` is fixed, and honest creators extend the other branch, so the joiner's tail never passes `C` through its own chain.
      - FR60 eventually refuses the heavier branch's blocks.
      - Proposed: an accepted residual, owner 9.7.
  - **§0.1 "event-time information before new state":** the pass knows when it floor-seeds, but the switch happens later, so the fact must be kept. 4 B is the minimum, and it has a consumer (the zone gate).
  - **Threat-model check:**
    - **AR-014:** outside the threat model. It is related: a captured joiner's `C` does not help it escape, and it does not worsen.
    - **AR-016:** unaffected.
    - **AR-009:** forged side heads below `C` cannot force a walk. That is a slight strengthening.
  - *Rejected:*
    - **(a) No switch below the Ready-entry head:** 0 extra precision, refuses the common case of a joiner adopting one of two competing tips.
    - **(b) Make floor seeding invertible:** stores pre-images, which is the journal 6.0 D1 rejected.
    - **(c) A window-anchored replay mode:** a second projection mode inside Ready.
- **D3 — RATIFIED as DEC-168: failure semantics. Restore the original chain in place, then delete the offender. The replay's tail advances are deferred to the commit, so the walk is fully reversible until it succeeds (O-010 / E6-12).**
  - **The problem:**
    - On a matured chain an admissible candidate reaches at least `S_head` (DEC-154). One that ends higher makes the replay advance the tail.
    - The release step (`:4946-4999`) frees the block, rewrites seed sources to `SEED_SOURCE_RELEASED`, and deletes every branch forked at it (DEC-125). That includes the old branch when `A` is the tail block.
    - Nothing of it is invertible. A Tier-3 failure after an advance could not restore the original chain, and FR24 / NFR6 forbid a half-switched chain.
  - **Ruling:**
    - During the replay the window gate (classification, binding, and the new tail's value read) runs against a **virtual tail**, which advances along the active chain.
    - The physical releases, and the FR21 (iii) subtraction, run once at the commit (AC5), when nothing can fail any more.
    - During the walk the window may exceed `W` by the number of pending advances. That is bounded by `MAX_BLOCKS`, and every such block is already in RAM.
    - **Equivalence with an immediate release:**
      - Classifying block `t` reads `t`'s own flag, its seed-source pointers and its bits. An earlier release rewrites only the pointers that name the earlier block.
      - A reference to an output of a pending block is resolved with its bit, exactly as a node following the branch would. That node still held it, because the distance check (`:4145-4150`) is by sequence.
  - **On evidence:** undo the new blocks applied so far, re-apply the old branch by the same step (marked, so no re-verification), check that `active_branch_value` is restored, then delete the offender with its descendants (`delete_subtree_with_followup`, Ready-safe; DEC-019). The retarget's value comes from the walk's RAM sums. There is no comparison in the same call.
  - **On a local fault:** the same restore with no deletion; the candidate is retried at its next trigger.
  - **On a restore fault** (a second fault, corruption): stop at the highest re-applied block, which is a valid shorter active chain.
  - **PRD amendments:**
    - FR9 Tier 3: "triggers FR5 deletion-and-reversion" becomes "the original chain is restored in place and the offender is deleted with its transitive descendants; no FR5".
    - The algorithm summary §11 and the digest: "FR5 on the candidate".
    - FR19 #32, FR21 (iv), FR22 (d), FR23's last clause: "`S_tail` unchanged" becomes "a switch changes no value except by the tail advances its replay performs, which subtract equally from every value (FR21 (iii)); ranking is preserved".
    - The `api.rs:3135-3146` / `:2852-2860` work-on-a-copy comments: the switch uses the exact inverses in place, with no copy.
  - **Threat-model check:**
    - **AR-009 / the forced-switch family:** a failed attempt costs the victim about `2·j_old + j_new` reads and undos, plus one bounded scan (≤ `W` reads) per undone balance block and a 2 × `MAX_NODES` vote preflight per undone block, then a deletion of the forged blocks. Each attempt consumes the attacker's blocks. D5 bounds it further.
    - **AR-006** (approved-deviation reorg depth `r`): the walk length is bounded by the window, and the deferral keeps a failed deep reorg reversible. That is a strengthening.
    - **AR-016:** unaffected.
  - **§0.1:** the ratified "a failing block is deleted with its descendants, no FR5 in Ready" (DEC-019) holds. No new stored state: the virtual tail and the sums are locals of the walk.
  - *Rejected:*
    - **(a) Release immediately and accept an irreversible tail:** violates FR24 / NFR6 on a failure.
    - **(b) Pre-validate the whole branch before mutating:** Tier 3 needs the derived state, so it needs a working copy (RAM; E6-12 rejected it).
    - **(c) A before-image journal:** rejected by 6.0 D1.
- **D4 — RATIFIED as DEC-169: 6.3 builds the seed-source restore on today's `seed_source_idx`, by the PRD's bounded backward scan. 9.3 converts it to `seed_source_sequence`.**
  - **The conflict:**
    - `deferred-work.md:411` (6.0 D1 hand-off, "6.3 implements it") and the operating model row (`:188`, "restore by backward scan 6.3") say 6.3.
    - The epics reconciliation note (`:1261`, "Story 9.3's slot") and Story 9.3 (`epics.md:2051-2053`, "this story owns the restoration routine") say 9.3.
  - **Why 6.3:** without the restore, undoing a balance block leaves its owners pointing at a Connected (demoted) block. The next tail classification (`is_seed_source`) and the intake key rule (`key_is_branch_independent` `:4018-4033`, DEC-157) then go wrong. That is exact evidence computed on wrong state.
  - **The scan:**
    - For an undone balance block `B`, parse its owner list into a small local array (≤ about 42 entries) and drop `B`'s buffer.
    - Walk `parent_ref` down from `B`'s parent toward the root. The first block that is a balance block listing the owner, or that registers the owner, is the previous source.
      - The scan includes the root block: the physical tail is in RAM and can be the source.
      - Only when the root also misses is the result `SEED_SOURCE_RELEASED`.
      - `move_seed_source` (`node_info.rs:178`) writes any value onto a seeded node, the sentinel included.
    - One scan resolves every owner of `B`. It is bounded by the window (FR50 coverage, PRD FR50 #4) and uses its own read frame.
    - **Allowed optimization (dev's choice, same result):**
      - balance blocks are recognizable in RAM (`flags` payload type);
      - a balance block's `max_node_id < N` means `N` was registered above it, so only transaction blocks above that point need reading for its registration;
      - transaction blocks below the lowest balance block listing everyone need no read.
    - A failed read is a local failure (AC2 step 1).
  - **Precondition:** each owner's current source is `B`. Every later block that lists the owner has already been undone, top-down. Use a real check.
  - **Epics:** Story 9.3's AC becomes "converts the 6.3 restore to `seed_source_sequence`", and the reconciliation note at `:1261` is corrected.
  - **Threat-model check:** no AR row is touched directly. It keeps the DEC-157 intake rule correct after a switch (AR-009's partial mitigation). It adds no creator control.
  - **§0:** one scan routine with one caller now and one converter in 9.3. No new stored state (+0 B).
  - *Rejected:* leave the restore to 9.3. The 6.3 switch would corrupt seed sources until Epic 9.
- **D5 — RATIFIED as DEC-170: a fork-relative signature pre-pass bounds forced switch attempts. Before anything is mutated, every unmarked new-branch block whose creator's key is the same on both branches is verified.**
  - **The problem** (`deferred-work.md:480`, the epics 6.2 note, AR-009 detail note):
    - Since DEC-157, intake verifies only creators seeded at or below `S_tail`.
    - FR50 re-lists every node within `W`, so most creators are seeded inside the window and their side blocks are unchecked at intake.
    - An unregistered radio sender (in scope) can forge a side block naming such a creator with a large `consumed_votes`. The block passes Tier 1/2, wins FR22, and forces a walk that fails only at Tier 3.
  - **Ruling:**
    - The intake rule's key-independence test (`key_is_branch_independent`, `:4018`) gets a sequence bound parameter: `S_tail` at intake, `A` in the pre-pass. One function serves both callers.
    - A creator is fork-independent iff it is node 0, or its seed source on the active chain lies at or below `A`, or the source is released. Its registration is then on the shared prefix, so it has the same key on both branches (keys never change after registration; D9 requires balance entries to match).
    - **The pre-pass:**
      - walks bottom-up (`ancestor_at`);
      - skips a marked block;
      - otherwise reads the block, and if its creator is fork-independent, verifies it (`verify_block_creator_signature` `:3988`) and marks it on success;
      - the first `Some(false)` is exact evidence: delete that block with its descendants, no switch. Nothing else was touched.
    - The replay skips every marked block, so a signature is still verified at most once.
  - **Threat-model check:**
    - **AR-009:** strengthened. Forgeries by unregistered senders naming any creator registered on the shared prefix no longer cost a walk.
    - **Residual, new AR-019 (proposed, Low):** forced switch attempts by registered nodes (valid signature, forged `consumed_votes`, caught by I-09 in the replay) and by creators registered above `A`.
      - Each attempt costs the victim about `2·j_old + j_new` reads, plus the D3 scan and preflight costs.
      - Each attempt deletes the attacker's blocks, so the cost is linear in the attacker's signed blocks.
      - Rate-limiting is not specified.
    - **AR-002:** unaffected (equivocation twins are validly signed).
  - **Cost to honest switches:** one extra read per unmarked new-branch block (the replay reads it again). Honest switches are short (depth 1–2).
  - **§0:** one parameter on an existing function and one loop. +0 B.
  - *Rejected:*
    - **(a) No pre-pass:** the minimal choice, but every forgery by an unregistered sender costs a full walk and restore.
    - **(b) A per-creator strike record:** new state, and the creator id of a forged block is itself forged.
- **D6 — RATIFIED as DEC-171: the walk lives in `api.rs` as private `Blockchain` methods. `reconciliation.rs` becomes the module doc that points to them.**
  - `Blockchain`'s fields are private to `api` (DEC-153 as built, `deferred-work.md:494`). A sibling module cannot reach them without widening visibility (system-constraints §0: private over public).
  - Architecture §4.2 / §9.2 (`reconcile_to_new_head`) and the epics' `reconciliation::switch_toward` are corrected to the as-built names (Task 9.3).
  - 9.7 adds the configured `H` and the reclamation beside the walk; there is no deep-zone dispatch (DEC-159).
  - *Rejected:* `pub(crate)` fields so the walk can live in `reconciliation.rs`; or `impl Blockchain` in a child module of `api` through `#[path]`, which is structure for its own sake.
  - **Threat-model check:** none (placement only).

## Tasks / Subtasks

- [x] **Task 1: Ratification and KB ahead of development** (a `moonblokz-info` draft PR; `moonblokz-info/AGENTS.md` rules; fix every restatement in the same change).
  - [x] 1.1 PRD:
    - FR58, FR23 and FR9 Tier 3: the pre-9.7 interim trust inside the switch bound, with the FR3-adoption binding observation (D1);
    - FR9 Tier 3: the `C` gate (D2) and the chain-switch failure sentence (D3);
    - FR19 #32, FR21 (iv), FR22 (d), FR23's last clause on `S_tail` (D3);
    - FR50 #4: the restore is built in 6.3 on `seed_source_idx` (D4);
    - a Provenance bullet;
    - FR-index digests of FR9, FR23, FR58.
  - [x] 1.2 Decision register:
    - D1–D6 → DEC-166..171;
    - O-009 decided (DEC-025), O-010 → D3's DEC; O-011 is already decided by DEC-159.
  - [x] 1.3 Risk register: AR-018 (D1) and AR-019 (D5) proposed rows; AR-009 detail note (D5 treatment).
  - [x] 1.4 Operating model behaviour text: §7.3 steps 3–6 and the "On failure" line (`:241-247`); I-05 (`:103`, the pre-pass).
  - [x] 1.5 `epics.md`:
    - a 6.3 create-story decisions note;
    - Story 9.3's restore AC (D4);
    - Story 9.7 (the configured `H` in the D1 seam; its retention ends the AR-018 interim; the `A < C` restart residual);
    - Story 7.4 (the three hook points, including the restore);
    - correct the 2026-10-09 notes (`:1261` 9.3 slot, `:1264` "new-branch blocks are Stored", `:1266` stale lines).
  - [x] 1.6 Algorithm summary §11 and the digest §11: D3 failure wording. The digest's stale tie-break (DEC-155) and admissibility (DEC-154) can go in the same change.
- [x] **Task 2: Baseline.** Confirm `main` = `d1c35f3` plus anything merged since; the test count; 0 clippy warnings.
- [x] **Task 3: Fixture rebase (AC11 intro), first, as its own commit with the suite green.**
  - Enumerate the rebase set with a panicking or counting seam, and record it.
  - Real vote headers for the side branches of every test in the set: fr22 / fr28, the 6.1 side-value tests, the i09 tests.
  - Move the window-anchored W4 switch cases to genesis-anchored or balance-block fixtures (AC11 intro).
  - The `switched_to` replacement.
  - The `fr22_comparison_reads_nothing` split.
  - Keep the seam a no-op in this commit, so the rebase is proven independently of the switch.
- [x] **Task 4: The committed-block undo (AC2; D4).**
  - The fee / output recount helper.
  - The seed-source scan.
  - `undo_committed_block`.
  - Its identity unit tests.
  - Update the `invert_transactions` doc (`:3848-3858`).
- [x] **Task 5: The completeness horizon `C` (AC9; D2).** The field, `init`, the `run_processing_pass` return, the promotion sites (Collecting entry and restart), and the reset sites.
- [x] **Task 6: The walk (AC1, AC3, AC4, AC5; D1, D3, D5, D6).**
  - The common ancestor.
  - The zone predicate.
  - The pre-pass, with `key_is_branch_independent`'s bound parameter.
  - The backward walk.
  - The forward replay with the virtual-tail gate. Refactor `judge_head_extension` / `new_tail_value` to take the tail index, without a second step.
  - The evaluability gate (AC1, DEC-204) and the binding of every replayed block at `s ≥ W` (AC4).
  - The commit.
  - Remove `last_switch_target`.
- [x] **Task 7: Failure paths (AC6).** Evidence restore with deletion and the RAM-valued retarget; local restore; restore failure.
- [x] **Task 8: Tests (AC10, AC11)** and the negative checks.
- [x] **Task 9: Knowledge base and planning at completion.**
  - [x] 9.1 Operating model Built cells, each remainder with its owner (KB scope below). After setting the story `done`, `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` must report nothing naming 6.3.
  - [x] 9.2 Decision register: DEC-166..171 → done (6.3).
  - [x] 9.3 Architecture:
    - §4.2: `reconciliation.rs` → the walk lives in `api.rs` (D6);
    - §6.4: the virtual tail; `complete_from_sequence` +4 B;
    - §8: the measured stack rows replace the "~2.2 KB / ~3 KB" estimates;
    - §9.2: the seam name.
  - [x] 9.4 Code comments made stale by the switch:
    - `chain_heads.rs:12-16` (event (iii) is driven), `:286-296` (`recompute_caches` also moves connection points), `:818-824`, `:929-944`;
    - `staged_validation.rs:58` and `:68-70` (`#[allow(dead_code)]` and the stale Active doc), `:85-94` (the map now has production use, or document that it is reference only);
    - `blocks.rs:283-294`;
    - `snake_chain.rs:69-71`;
    - `moonblokz-vote/src/lib.rs:551-553` (the seeding doc);
    - `api.rs:2905` ("6 KB stack"), `:5812-5818`, `:2852-2860`, `:3135-3146`;
    - `reconciliation.rs` (D6).
  - [x] 9.5 `deferred-work.md`:
    - mark D15 (`:358`), create-story 6.0 item 1 (`:411`), the 6.11 6.3 part (`:439`), create-story 6.1 (`:466`), and create-story 6.2 (`:478`, `:480`, `:481`) resolved or narrowed by 6.3;
    - mark 6.2 implementation item 2 (`:494`) and 6.2 review (`:500`) resolved;
    - add the implementation residuals to the "create-story 6.3" section written at create-story.
- [x] **Task 10: Branches, PRs and gates (AC12).**
  - `moonblokz-blockchain`: `story-6-3-chain-switch` from `main`; draft PR (`gh pr create --draft`).
  - `moonblokz-vote` only if a doc or test change is needed there.
  - A separate KB PR in `moonblokz-info` (Tasks 1 and 9).
  - `_bmad-output` is outside git; edit it in place.

### Review Findings

Code review 2026-10-29 (Blind Hunter, Edge Case Hunter, Acceptance Auditor on Fable 5.1; diffs `main…story-6-3-chain-switch`, `main…story-6-3-vote-doc`, `main…kb/story-6-3-built`).

- [x] [Review][Patch] A restore failure while undoing replayed blocks leaves the head on the new branch, the window possibly longer than `W` (virtual advances never released) and the head's entry holding a side value: `stop_restore` clears the active head's entry value, gives the old head its value, and releases the excess tail blocks [src/api.rs `restore_original` / `stop_restore`]
- [x] [Review][Patch] The restore's re-apply treats `Applied { advance: Some }` as a failure after `commit_block` already applied the block's effects: promote it before stopping [src/api.rs `restore_original`]
- [x] [Review][Patch] `commit_switch` returns before the FR21 (iii) subtraction when a release fails after others succeeded: check before the commit that every deferred release will succeed (physical tail a flagged root, the virtual tail on the head's ancestry), so the summed subtraction is exact [src/api.rs `commit_switch`]
- [x] [Review][Patch] The restore's undo loop relies on `on_path_to` alone; a failed ancestor walk could undo below the common ancestor: bound it by the ancestor [src/api.rs `restore_original`]
- [x] [Review][Patch] `previous_seed_sources` stamps `SEED_SOURCE_RELEASED` when its bound is exhausted (a `parent_ref` cycle) instead of failing locally; its doc says "bounded by the window" while it walks to the root [src/api.rs `previous_seed_sources`]
- [x] [Review][Patch] AC2's bit precondition (the undone block's bits are exactly its own outputs, all set) is not a real check [src/api.rs `undo_committed_block`]
- [x] [Review][Patch] `switch_admitted` adds `ancestor + 1` unchecked [src/reconciliation.rs]
- [x] [Review][Patch] The AC11.10 no-write case is conditional and does not run: arm `fail_saves` unconditionally around a switch [src/api.rs `fr23_local_failures_keep_the_candidate`]
- [x] [Review][Patch] `assert_same_projection` omits `chain_heads` (AC10, AC11.1 "no demotion") and `complete_from_sequence` [src/api.rs tests]
- [x] [Review][Patch] AC10 admission-order independence is untested for a real switch [src/api.rs tests]
- [x] [Review][Patch] `fr23_switch_survives_a_restart` cannot tell the restart's switch from FR2 picking the heavier tip by hash [src/api.rs tests]
- [x] [Review][Patch] `fr23_no_switch_once_the_tail_has_advanced` claims "nothing is read" without counting reads [src/api.rs tests]
- [x] [Review][Patch] No undo test for a complex transaction with a non-zero fee (`Σin − Σout > 0`) [src/api.rs `fr23_undo_inverts_every_block_kind`]
- [x] [Review][Patch] Docs: `switch_toward` promises the original chain or the new one (not true for `RestoreFailed`); "nothing was mutated" after the pre-pass (it marks verified blocks); `RestoreFailed` assumes the head is on the original chain; `MAX_BALANCE_ENTRIES` is an upper bound; a stray `let _ = b1` [src/api.rs]
- [x] [Review][Patch] Task 9.4 leftovers: the `invert_transactions` doc still hands the commit-tail inverses to 6.3; `is_legal_transition`'s status; the `chain_info_at_head` note [src/api.rs, src/staged_validation.rs]
- [x] [Review][Patch] AC11.7's failing case fails after the virtual tail passed #0 and #1, not past `A`: say so in the test (the `A` release is the success case) [src/api.rs `fr23_tail_advances_wait_for_the_commit`]
- [x] [Review][Patch] KB: Built cells on the transition and inbound rows need the "a chain whose tail has advanced switches from 6.14 (DEC-204)" caveat; the head `branch_value` row's update column; DEC-153 / DEC-166 status notes (walk in `api.rs`, `H` in 6.14); DEC-204 status wording; §8 — the pre-pass read frame nests with the signature frame, and the measured paragraph is stale [moonblokz-info PR #67]
- [x] [Review][Defer] An inconsistent table (end-of-replay value mismatch) restores and is retried at the head's every trigger without repair [src/api.rs `switch_toward`] — deferred: reachable only through an inconsistent `chain_heads` value, no repair rule specified
- [x] [Review][Defer] No test of an undo refused by the vote engine (`UnreachableInterestState`) [src/api.rs `undo_committed_block`] — deferred: needs a corrupted vote state; the mapping to a local failure is by construction
- [x] [Review][Defer] AC11.8's "window-anchored `A ≥ C` switches" case is unreachable before Story 6.14 (spec inconsistency with the DEC-204 note) [story AC11 intro] — deferred to 6.14


## What does not exist (do not assume it)

- **No undo of a committed block.**
  - `invert_transactions` / `invert_complex` invert only `derive_block`'s transaction effects.
  - `VoteEngine::undo_block` exists but is never called by the blockchain.
  - The creator credit, the own output bits and the seed-source moves have no inverse (`:3848-3858`).
- **No fee total after the step:** `BlockDerivation` is a return value, never stored.
- **No seed-source restore:** `move_seed_source` (`node_info.rs:178-184`) overwrites the previous index without a record.
- **No tail rewind:** a released block is gone from RAM, its forks are deleted, and FR60 refuses it again (`snake_chain.rs:29`, R = 0).
- **No child index:** the forward order comes from `ancestor_at(head, seq)`.
- **No completeness marker:** a window-anchored pass leaves no trace of where its floor seeding ended.
- **No enforcement of the FR9 transition map:** `is_legal_transition` (`staged_validation.rs:85-94`) has no production caller, and `set_status` is unchecked.
- **No counting crypto double.** "Verified once" is shown behaviourally: a bad signature plus a pre-set bit (`a_verified_block_is_not_verified_again` `:15275`). Reads can be counted with `FailingReadStorage` (`:12109`).
- **No mempool in `moonblokz-blockchain`** (DEC-058), no FR64 sink (placeholder comments only), and no approval value (an evidence block is worth 0 until 6.7, DEC-143).
- **No deep-zone path:** none exists any more (DEC-159); a branch beyond the FR58 bound never switches. `recover_from_failed_pass` / `run_processing_pass` are not Ready-safe (`:2864`, `:3135-3146`).

## Dev Notes

### Existing code to reuse (`main` = `d1c35f3`)
- **Seam and comparison:**
  - `switch_toward` `:4511-4528`, `switch_target` `:4502`, `consider` `:4483`, `is_admissible_head` `:4470`, `active_rank` `:4459`, `head_rank` `:4445`;
  - call sites `:2422-2428`, `:1702-1711`.
- **Step:**
  - `validate_and_derive_block` `:3304`, `derive_block` `:3326`, `commit_block` `:3545`;
  - `apply_transaction` `:3579`, `apply_complex` `:3740`, `invert_transactions` `:3859`, `invert_complex` `:3901`;
  - `Projection` `:602` / `COMPLETE` `:616`, `BlockDerivation` `:679`, `is_evidence` `:668`.
- **Head extension:**
  - `judge_head_extension` `:4231`, `new_tail_value` `:4281`, `block_value_at` `:4294`;
  - `promote_head_extension` `:4306`, `drive_forward_extension` `:4335`, `apply_stored_child` `:4700` (the read-frame template), `ChildStep` `:641`.
- **Window:**
  - `advance_snake_chain_tail` `:4946-4999`, `reclaim_stale_fragments` `:4890`, `active_snake_chain_window` `:5184`, `active_chain_length` `:5697`;
  - `classify_tail_drop` `snake_chain.rs:72`, `tail_drop_binding` `:109`.
- **UTXO:** `resolve_and_spend_utxo` `:4093`, `locate_utxo_source` `:4133`, `utxo_output_of` `:4160`, `ancestor_at` `:4728`.
- **Keys and signatures:** `key_is_branch_independent` `:4018-4033`, `verify_block_creator_signature` `:3988`, `BlockTable::mark_signature_verified` `blocks.rs:682`.
- **Deletion and heads:**
  - `delete_subtree_with_followup` `:5329-5377`;
  - `chain_heads.recompute_all_caches` `chain_heads.rs:840`, `subtract_branch_value` `:359`, `set_branch_value` / `branch_value_of` `:343-354`, `on_blocks_deleted` `:945`.
- **`node_info`:** `credit` / `debit` (wrapping, exact inverses) `node_info.rs:190-203`, `clear_node` `:168`, `move_seed_source` `:178`, `seed_source_of` `:132`, `is_seed_source` `:149`, `SEED_SOURCE_RELEASED` `:28`.
- **Vote:** `undo_block` `lib.rs:429`, `undo_value_for` `:465`, `undo_growth_value` `:262`, `check_header` `:522`.
- **FR3:** `run_processing_pass` `:3045` (floor seeding `:3414-3449`, `genesis_anchored` `:3198`), restart `initialize_from_storage` `:1558`.
- **Test helpers:**
  - `TestChain` `:6858`, `new_w4_chain` `:7627`, `ready_genesis` `:12489`, `node_ready_from_the_mesh` `:10293`, `restart` `:10279`, `w4_ready_on_segment` `:11145`;
  - `real_on` `:13803`, `alt` `:13775`, `votes_for` `:13747`, `vote_snapshot` `:13736`, `headed` `:14560`, `two_creator_chain` `:14609`;
  - `utxo_side_fixture` `:14265`, `side_spend` `:14276`, `utxo_tx` `:11678`, `complex_tx_block` `:11643`;
  - `mined_balance_block` `:13319`, `snapshot_block` `:13054`, `registration_tx` `:12510`, `tx_block` `:12545`;
  - `assert_same_state` `:12602`, `brute_value` `:13824`, `slot` `:13859`, `status_of` `:13878`;
  - `FailingReadStorage` `:12109`, `FaultyStorage` `:12901`, `forward_extension_matches_fr3_restart_and_replay` `:13219`.

### Pitfalls the Epic 5 and 6 reviews kept finding
- **Local I/O counted as evidence.** A failed read in the walk, the scan or the restore is local: restore, never delete.
- **`debug_assert!` as the only guard.** Every inverse precondition (seed source `== B`, bits set, value sums) is a real check.
- **Index hygiene.** `active_chain_head_idx`, `active_branch_value`, `snake_chain_tail_idx`, `complete_from_sequence`, `seed_source_idx`, both halves of the marking (status and flag), the verified bit on a reused slot.
- **Phantom bits after a rollback** (6.11): the undone block's own bits, and the spent bits re-set by `invert_complex`.
- **Two block buffers alive at once.** The walk's read copy, the seed-scan buffer, the step's preimage / `utxo_output_of` frames and the 2.4 KB delete set never overlap. Drop the copy before deleting.
- **Vacuous tests.** Compare against explicit expected heads (by hash) and explicit pre-switch snapshots. A read-failure test counts reads. Free-header fixtures are forgeries now.
- **A switch inside a loop over `chain_heads`.** The commit's `recompute_all_caches` runs after the walk, and nothing re-enters the comparison.
- **Doc overclaims and stale line references** (Task 9.4).

### Memory and binary size (system-constraints §0)
- Static RAM: +4 B (`complete_from_sequence`, D2). Everything else is a local of the walk: the virtual tail, the pending advance count, the value sums, the seed-scan owner array (≤ about 42 × 4 B).
- No `[u32; MAX_BLOCKS]` path buffer (`ancestor_at` instead).
- One undo method, one recount helper, one scan, one walk. The forward step is the existing one.

### Knowledge-base scope (operating model rows)

Line numbers are in `moonblokz-blockchain-operating-model.md` as of `a7211a3`; KB PRs #40 and #41 shift them, so locate the rows by content:
- `:37` inbound block (Ready);
- `:79`, `:81`, `:83` (status transitions);
- `:103` I-05;
- `:115` I-12;
- `:125` I-17;
- `:127` I-19;
- `:137` I-24;
- `:145` I-27;
- `:146` I-28;
- `:184`–`:189` (projections; `:188` seed source);
- `:192` head `branch_value` hand-over;
- `:193` `chain_heads` event (iii);
- `:194` `snake_chain` set by the walk;
- `:241`–`:247` §7.3 steps 3–6 and "On failure";
- `:256` §7.4 step 2 on a switch.

The remainders stay with their owners: mempool `:191`, `:244`, `:304` → 7.4 / 7.5; horizon retention and `H` (§7.4 steps 7–8) → 6.14; the switch-bound reclamation (§7.4 step 8) → 9.7; the twin hold (§7.9) → 6.12, 6.13; accumulator `:196` → 6.6 (Tasks 1.4, 9.1).

### Divergences found (report, do not resolve silently)
- **FR58 vs as-built `R = 0`:** FR58 (DEC-159) keeps the `D − W` reference in the verification horizon, which is not built before Story 6.14. Under DEC-204 nothing is trusted, so until then a chain whose tail has advanced does not switch (AC1). The former divergence — `H` changing only efficiency — is resolved: `H` is chain configuration (DEC-160).
- **FR9 vs FR5 on chain-switch failure:**
  - FR9 says "FR5 deletion-and-reversion";
  - FR5 and DEC-019 confine rollback and reversion to the FR3 pass;
  - the summary and digest say "FR5 on the candidate".
  - D3 resolves it.
- **"`S_tail` unchanged by a switch"** (FR19 #32, FR21 (iv), FR22 (d), FR23) is false when the new tip is above the old `S_head`. The values are still decremented equally (D3).
- **Seed-source restore owner:** 6.3 (deferred-work `:411`, operating model `:188`) vs 9.3 (`epics.md:1261`, `:2051-2053`). D4 resolves it.
- **Epics 2026-10-09 notes are stale:**
  - "new-branch blocks are Stored": they are Connected since 6.1;
  - "credit/debit saturate": they wrap since 6.0;
  - `staged_validation.rs:80-89` and `chain_heads.rs:754-761` line references;
  - `reconciliation::switch_toward`: the seam is in `api.rs`.
- **The word "demotion" is used two ways:** blocks Active → Connected (FR9, FR23) vs heads Connected → Stored (DEC-048 / DEC-064, never on a switch).
- **FR21 "event (iii)" (tail subtraction) vs FR19 "event (iii)" (chain switch):** two numberings, both used in the code comments.
- **Architecture §8's switch stack estimates (~2.2 / ~3 KB)** predate the 11.5 KB measured `receive_block` peak. §9.2 names `reconcile_to_new_head`.
- **The work-on-a-copy constraint** (`api.rs:2852-2860`, `:3135-3146`) vs E6-12's "no working copy": D3, the in-place inverses.
- **Restart after a switch on a window-anchored rebuild:**
  - FR2 picks by sequence;
  - if the FR21 winner's ancestor is below the rebuild's `C`, the node stays on the FR2 pick until 9.7 (AC10 residual).
- **Register hygiene:** O-023 is used twice, and O-024 has no row (not 6.3's to fix; noted for the KB change).

### Out of scope
- The configured `H` (ID 30), `R = H` retention, and the reclamation of out-of-bound branches and fragments: 9.7 (DEC-159..161). The FR70 twin hold: 6.12; twin votes and evidence: 6.13.
- Mempool drive: 7.4. Per-block update set extensions: 7.2. `seed_source_sequence`: 9.3.
- FR64 payloads: 11.2. Approval value and accumulator discard: 6.6 / 6.7.
- Rate-limiting registered forgers (AR-019 residual): no owner, recorded.

### Project Structure Notes
- `moonblokz-blockchain/src/api.rs`: the walk, the undo, the scan, `C`, the seam (D6).
- `chain_heads.rs`, `staged_validation.rs`, `blocks.rs`, `snake_chain.rs`, `reconciliation.rs`: docs (Task 9.4). `classify_tail_drop` already takes the tail index.
- `moonblokz-vote`: no code change expected (`undo_block` exists; docs only).
- No chain-types change. KB edits in `moonblokz-info` (own repo and PR).

### References
- `_bmad-output/planning-artifacts/epics.md`:
  - Epic 6 header (E6-10..E6-13, DEC refs) `:1035-1073`;
  - Story 6.3 `:1220-1276`;
  - Story 7.2 `:1595-1634`, Story 7.4 `:1671-1702`, Story 9.3, Story 9.7 (rescoped 2026-10-22), Stories 6.12 / 6.13 (added 2026-10-22), Story 11.2 `:2447-2486`.
- `moonblokz-info/moonblokz-blockchain-prd.md`:
  - FR5 `:129`, FR9 `:133`, FR19 `:156`, FR21 `:160-164`, FR22 `:165-167`, FR23 `:168-172`, FR24 `:173`, FR25 `:174`;
  - FR32 `:185`, FR35 `:188`, FR36 `:189`, FR37 `:190`, FR39 `:192`, FR48 `:209`, FR50 `:211`, FR58 `:225`, FR63 `:236`, FR64 `:237`;
  - NFR1 `:257`, NFR5 `:263`, NFR6 `:264`.
- `moonblokz-info/moonblokz-blockchain-prd-fr-index.md` → FR23 `:47`, FR24 `:48`, FR25 `:49`, FR39 `:66`, FR58 `:103`.
- `moonblokz-info/moonblokz-decision-register.md`:
  - DEC-019, DEC-025, DEC-028, DEC-042, DEC-048, DEC-055, DEC-057, DEC-058, DEC-061, DEC-064;
  - DEC-125, DEC-126, DEC-129..132, DEC-136, DEC-137, DEC-139, DEC-144, DEC-147, DEC-153..157;
  - O-009, O-010, O-011 (decided by DEC-159); DEC-159..165 (the FR58 switch bound and the twin-block decisions).
- `moonblokz-info/moonblokz-algorithmic-risk-register.md` → AR-002, AR-003, AR-006, AR-009 (detail note), AR-014, AR-016; threat-model boundary.
- `moonblokz-info/moonblokz-blockchain-operating-model.md` → the rows in the KB scope above.
- `moonblokz-info/moonblokz-blockchain-architecture.md` → §4.2 `:563-571`, §6.4 `:663-677`, §8 `:821-827`, §9.2 `:846`.
- `moonblokz-info/moonblokz-system-constraints.md` → §0, §0.1.
- `moonblokz-info/blockchain-adrs/ADR-016` (bitfields on a switch), ADR-006 (single-threaded core), ADR-009 (mempool correction).
- `_bmad-output/implementation-artifacts/`:
  - `6-0-…md` (D1, D2, D3, D7, D9);
  - `6-1-…md` (D3, D6, D8; AC7);
  - `6-2-…md` (D1, D2, D3, D5, D6; review deferrals);
  - `6-11-…md` (AC1, the phantom-bit patch);
  - `9-1-…md` (AC5, D4, DEC-125/126);
  - `5-5-…md` (the work-on-a-copy note).
- `_bmad-output/implementation-artifacts/deferred-work.md` → `:358`, `:411`, `:439`, `:466`, `:478-481`, `:494`, `:500`, and the "create-story 6.3" section.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`)

### Debug Log References

- Rebase probe: the no-op seam made to panic; 15 tests reached it (see Completion Notes).
- Footprint: `tools/footprint/footprint.py --json`, run once in the live workspace (`main`) and once in the story workspace (the `--base` mode copies a worktree checkout instead of checking out `main`).

### Completion Notes List

- **Baseline (Task 2):** `main` = `d1c35f3`: 326 passed (debug), clippy 0.
- **After:**
  - **Tests:** `cargo test --lib` **339 passed** (debug). Release mode shows 337 + the release-only `should_panic` test, as on `main`.
  - **Gates:** clippy `--all-targets` 0 warnings, `fmt --check` clean, release build OK, `cargo tree -e normal | grep -iE 'embassy|alloc'` empty.
  - **Miri:** `init_` 6, `chain_heads::` 25, `blocks::` 23, `lifecycle::` 2, `branch_value::` 2, `reconciliation::` 1 — all pass. `moonblokz-mempool` is untouched and was not re-run.
  - **Footprint vs `main`:**
    - blockchain flash 44.0 → 48.3 KiB (+4.3 KiB; estimated node 72.7 → 77.0 KiB);
    - static RAM +0 B (the 4 B field fits padding);
    - stack `receive_block` 11 616 → 11 632 B, `initialize_from_storage` 15 520 → 15 536 B;
    - worst case `process_genesis` 19 224 B of the 24 KiB Core 1 stack.
- **Implementation (`api.rs`; DEC-166..171, DEC-204):**
  - `switch_toward(head) -> SwitchOutcome`:
    - `common_ancestor`;
    - `in_place_switch_allowed` → `reconciliation::switch_admitted` (pure, unit-tested): FR58 bound with `verification_horizon()` = 50, `C`, evaluability;
    - `switch_signature_prepass` (top-down, lowest bad block; marks verified blocks);
    - backward walk `undo_active_head` → `balance_owners` / `previous_seed_sources` / `undo_committed_block`, each with its own read frame;
    - forward replay through `apply_stored_child(next, virtual_tail)` + `promote_replayed`;
    - the end-of-replay value check;
    - `commit_switch`: caches, then the hand-over, then the deferred `advance_snake_chain_tail` calls and one summed subtraction;
    - on failure `restore_original` / `stop_restore` / `delete_offender`.
  - `block_fees` recounts the FR36 fees. `MAX_BALANCE_ENTRIES` = `MAX_PAYLOAD_SIZE / NODE_INFO_SIZE`.
  - `judge_head_extension(view, idx, tail)`:
    - the binding of every block at `s ≥ W` against `ancestor_at(head, s − W)`, or the tail when the window is full (DEC-204);
    - a dropped block that is not retained is a local failure.
  - `new_tail_value(tail)`, `tail_successor`, and `apply_stored_child(child, tail)`.
  - `key_is_branch_independent(creator, bound)`: intake passes `S_tail`, the pre-pass passes `A`.
  - `complete_from_sequence`: set at the FR3 promotion from `Projection.last_floor_seed` via `run_processing_pass` → `(window_value, C)`, and cleared with the head.
  - The `resolve_and_spend_utxo` trust is unchanged (DEC-204).
  - The 6.2 `last_switch_target` field and `switched_to` helper are removed.
- **Deviations** (recorded in `deferred-work.md`, "implementation of 6-3"):
  1. The admission rule is a pure function in `reconciliation.rs` (the walk stays in `api.rs`, D6).
  2. The pre-pass reads every new-branch block, not only unmarked ones: their values price the retarget after a deletion.
  3. The commit subtracts the summed tail values once, after all releases. This is equivalent; a `false` release is unreachable.
  4. `SwitchOutcome` has five variants (`NotAdmitted` and `RestoreFailed` added).
  5. The fixture rebase landed with the switch rather than as an earlier commit.
  6. Several AC11 cases are unreachable before Story 6.14 (see the next item).
  7. AC11.10 is shown by a switch run with every save failing.
- **Task 3 (rebase):** the panicking seam reached 15 tests:
  - `fr22_side_extension_and_fork_that_outrank_switch`, `fr22_equal_value_goes_to_the_larger_tip`, `fr22_tie_goes_to_the_lower_hash_not_the_creator`;
  - `fr22_connected_orphans_and_the_retarget_reach_the_seam`, `fr22_ready_entry_and_restart_compare_side_heads`, `fr22_admissibility_follows_the_w4_window`;
  - `fr22_non_triggers_compare_nothing`, `fr22_comparison_reads_nothing`, `fr28_two_stage_scoring_end_to_end`;
  - `branch_independent_keys_beyond_node_zero`, `ready_intake_checks_branch_independent_signatures`, `driver_deletes_a_failing_side_block_and_values_the_retarget`;
  - `side_walk_read_failure_is_retried`, `tier2_read_failure_at_intake_is_retried_by_the_driver`, `side_block_failing_tier2_at_intake_is_not_stored`.

  How they were rebased:
  - The FR22 tests observe the comparison through the switch: `attempted` means a forged-value winner was attempted and deleted by the replay's I-09. Where the DEC-204 gate refuses every switch (window-anchored W4), they call `switch_target` directly.
  - `fr28` asserts the real switch to the late normal block.
  - `faulty_utxo_genesis`'s mint now votes for node #1, so `utxo_side_fixture`'s active head is node #1's real 1005-valued block and the small free side values of the 6.1 Tier 2 tests no longer win.
  - Two intake-signature tests give their side blocks the real value 0.
  - `fr22_non_triggers_compare_nothing` keeps a would-win head through a pre-pass read fault (`Kept`). Its tail-advance part was dropped: unobservable under DEC-204 before 6.14.
- **Task 8, new tests (`fr23_*`, 12, plus the `reconciliation` unit test):**
  - `fr23_switch_matches_a_fresh_node_on_the_new_chain` (depth 1 and 2, `assert_same_projection` against a fresh node);
  - `fr23_undo_inverts_every_block_kind`: registration, creator credit, balance, deviation, UTXO complex, genesis #1 undo + re-apply;
  - `fr23_replay_resolves_utxo_against_the_new_chain`;
  - `fr23_seed_sources_are_restored_by_the_backward_scan` (registration and #0 sources; `SEED_SOURCE_RELEASED` white-box);
  - `fr23_replay_checks_key_uniqueness_on_the_new_branch`;
  - `fr23_evidence_restores_and_deletes_the_offender` (first, middle, last);
  - `fr23_local_failures_keep_the_candidate`: backward walk, forward replay, seed scan; the no-write switch; a switch at the next trigger;
  - `fr23_restore_failure_stops_at_the_highest_block_reached`;
  - `fr23_tail_advances_wait_for_the_commit`: W4, `A = b2` released at the commit; a skipped config replay is evidence after two virtual advances;
  - `fr23_no_switch_once_the_tail_has_advanced`;
  - `fr23_signature_prepass`;
  - `fr23_switch_survives_a_restart`.
  - `assert_same_projection` compares `node_info` per node, with seed sources as `(sequence, hash)`. Slots differ between nodes, so a raw equality would be vacuous or false.
- **Negative checks** (each restored):
  - releasing the tail during the replay fails `fr23_tail_advances_wait_for_the_commit`;
  - skipping the seed-source restore fails `fr23_seed_sources_…`, `fr23_tail_…` and `fr23_undo_…`;
  - leaving the undone block's bits set fails `fr23_replay_resolves_utxo_…` and `fr23_undo_…`;
  - dropping the evaluability condition fails `fr23_no_switch_once_the_tail_has_advanced`.
- **Task 9:**
  - KB PR moonblokz-info #67 (`kb/story-6-3-built`): operating-model Built cells, DEC-061 / 153 / 166..171 / 204 → done (6.3), architecture §4.2 / §6.4 / §8 / §9.2.
  - Code comments (9.4) updated in `api.rs`, `chain_heads.rs`, `staged_validation.rs` (the `dead_code` allowance on `BlockStatus` dropped), `blocks.rs` and `snake_chain.rs`. The `moonblokz-vote` doc is in its own PR.
  - `deferred-work.md`: eight items resolved or narrowed, plus an implementation section.
  - `operating-model-built-check.py` is to be run after the status is set to `done` (after the KB PR merges).
- **PRs (drafts):**
  - moonblokz-blockchain #30 (`story-6-3-chain-switch`);
  - moonblokz-vote #5 (`story-6-3-vote-doc`, doc only);
  - moonblokz-info #67.
  - **Deviation from Task 10:** the work ran in git worktrees under the job directory, so the user's checkouts stayed on `main`. A first edit of the `moonblokz-vote` doc landed in the user's checkout through the workspace symlink. It was reverted at once and redone in the worktree.

- **Code review (2026-10-29, Fable 5.1, three layers):** 0 decisions, 17 patches applied, 3 deferred, 11 dismissed.
  - **Code:**
    - `stop_restore` deletes the offender first, clears the active head's entry value, gives the old head its value, and releases a window longer than `W`;
    - a re-applied block that would advance the tail is promoted before the stop;
    - the restore's undo never goes below the common ancestor;
    - `releases_will_succeed` checks the deferred releases before the commit;
    - the undo checks its bit precondition;
    - the seed scan fails locally on an exhausted walk;
    - `switch_admitted` adds with saturation.
  - **Tests:**
    - `chain_heads` and `C` in `assert_same_projection`;
    - an unconditional no-write switch;
    - `fr23_admission_order_does_not_change_the_outcome`;
    - `fr23_restore_failure_on_the_new_branch_leaves_an_exact_prefix`;
    - a restart in which FR2 picks the lighter tip;
    - a fee-paying complex undo.
  - **Docs:** `RestoreFailed`, the pre-pass marks, `invert_transactions`, `is_legal_transition`, `chain_info_at_head`.
  - **KB (PR #67):** the DEC-204 caveat on the transition and inbound Built cells; the head `branch_value` row; DEC-153 / DEC-166 / DEC-204 status wording; the §8 stack rows in the paragraph's decimal KB, re-measured.
  - **After:**
    - blockchain `cargo test --lib` 341 passed (debug);
    - clippy 0, `fmt --check` clean, release build OK;
    - Miri `init_` 6, `chain_heads::` 25, `blocks::` 23, `reconciliation::` 1.
  - After the status was set to `done`, `operating-model-built-check.py` on the PR #67 operating model reports 0 findings: the 13 rows whose last open owner was 6.3 now read `built — …` (moonblokz-info `7517da4`).

### Post-review amendment (DEC-205, 2026-11-07)

The Project Lead raised that `RestoreFailed` left the node Ready on a chain shorter than the window and horizon that the ready-state rules assume (from Story 6.14 on, `A` can lie below `S_tail + W − 1`). DEC-205 replaces the stop with a re-entry into collecting:
- `lifecycle.rs`: a `Ready → Collecting` edge;
- `chain_heads.rs`: `clear`;
- `api.rs`: `compare_and_switch` (FR22's comparison; a `RestoreFailed` re-enters, at most two switches per call), `reenter_collecting` (the FR5-style discard, every block Stored, `chain_heads` rebuilt as FR59 does, the acquisition spine, the side-branch driver), and `stop_restore` reduced to the offender's deletion;
- tests: `fr23_restore_failure_reenters_collecting` (transient and persistent fault) and `fr23_restore_failure_on_the_new_branch_reenters_collecting` replace the two stop tests; `FailingReadStorage` gains `failures_left`. Negative check: with the re-entry disabled both fail.
- KB (PR #67): DEC-205, DEC-168 status, PRD FR5 and FR23, OPS §2 T9 and §7.3, summary §4 and §11, risk register AR-014; epics 6.3 note.

### File List

- `moonblokz-blockchain/src/api.rs`
- `moonblokz-blockchain/src/reconciliation.rs`
- `moonblokz-blockchain/src/chain_heads.rs`
- `moonblokz-blockchain/src/lifecycle.rs` (DEC-205)
- `moonblokz-blockchain/src/staged_validation.rs`
- `moonblokz-blockchain/src/blocks.rs`
- `moonblokz-blockchain/src/snake_chain.rs`
- `moonblokz-vote/src/lib.rs` (doc)
- `moonblokz-info/moonblokz-blockchain-operating-model.md`, `moonblokz-info/moonblokz-decision-register.md`, `moonblokz-info/moonblokz-blockchain-architecture.md` (PR #67); DEC-205 also `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-algorithm-summary.md`, `moonblokz-algorithmic-risk-register.md`
- `_bmad-output/implementation-artifacts/deferred-work.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`

## Change Log

- 2026-10-21: Story created (create-story). Decisions D1–D6 proposed for Project Lead ratification; status → ready-for-dev. Ultimate context engine analysis completed - comprehensive developer guide created.
- 2026-10-21: Checklist validation (fresh-context validator) applied. It confirmed D3's deferral equivalence, D4, D5's key-independence argument and the AC2 undo order. Applied:
  - the in-place switch fixtures are genesis-anchored, because window-anchored W4 segments without a balance block have `C = S_head` (AC11);
  - the rebase set is enumerated with a panicking seam and includes the 6.1 side-value and i09 tests and the `:11874` resolver test;
  - any error while re-applying the old branch is a restore failure (I-09 rule 3a was never checked by a window-anchored pass); the D2 claim was narrowed and the joiner liveness residual added;
  - the commit order is caches → value hand-over → deferred releases with per-advance subtraction; the end-of-replay value check runs before the commit;
  - the balance-block undo drops its buffer before the scan and re-reads the block;
  - AR-017 now also covers the trusted below-tail UTXO references (double spend or inflation), with a re-rating note; the resolver rule is decided (the parameter is removed);
  - the pre-pass deletion and retarget value; local mapping of `undo_block` errors; the FR38 line; the `saturating` fee recount; the scan includes the root; the `Projection` field for `C`;
  - state comparisons mask the verified bit; `FaultyStorage` `fail_saves` for the no-write check;
  - corrected test line references.
- 2026-10-22: Re-based on the 2026-10-22 decisions (KB PRs #40, #41). D1's gate is FR58's switch bound (`A.seq ≥ max(S_head − H, C)`, `H` from a seam returning 50 until 9.7), the deep zone is gone (DEC-159), proposed rows renumbered to DEC-166..171 and AR-018 (D1) / AR-019 (D5), O-011 marked decided, the twin hold assigned to 6.12; Tasks, Dev Notes and References follow. Status unchanged: ready-for-dev, D1–D6 still PROPOSED.
- 2026-10-22: D1–D6 ratified by the Project Lead as DEC-166..171. Task 1 done on `kb/story-6-3-ratification` (stacked on PRs #40 / #41): PRD FR9, FR19, FR21 (iv), FR22 (d), FR23, FR50, FR58 and a Provenance bullet; FR-index digests FR9, FR21, FR23, FR58; decision register DEC-166..171, O-009 → DEC-025, O-010 → DEC-168; risk register AR-018, AR-019 and the AR-009 treatment note; operating model I-05 and §7.3 steps 3, 5, 6 and the failure line; algorithm summary §11; epics 6.3 notes, 9.3 restore AC, 9.7 note, 7.4 restore hook. The FR21 digest already carried DEC-154 / DEC-155, so only its switch sentence changed.
- 2026-10-29: Re-read against the KB after DEC-172..203 (`moonblokz-info` up to PR #65). D1–D6 and the ACs are unchanged. Added:
  - a header note mapping the later decisions to their owners: the undo extended by 7.2 / 6.13 / 6.6 / 6.7 / 7.6; the DEC-193 retry loop in 9.7; the DEC-196 `< W` distance bound; the DEC-161 / DEC-188 reclamation hook at the commit; the 6.12 twin rules; DEC-177;
  - `switch_toward` returns its outcome for 9.7's retry (AC6);
  - the later inverse owners in AC8.
  `deferred-work.md` "create-story 6.3" updated to the ratified state: AR-018 / AR-019, DEC-159 instead of the deep zone, DEC-191.
- 2026-10-29: DEC-204 ratified by the Project Lead (no trust in the switch; skipping a due replay is exact evidence). Applied:
  - AC1 evaluability gate `max(A + 1 − W, 0) ≥ L`;
  - AC4 binding for every replayed `s ≥ W`, and the resolver unchanged (the trust change and the `:11874` rewrite are dropped);
  - D1 amended (AR-018 Mitigated);
  - AC11 fixtures moved to genesis chains whose tail has not advanced, plus the advanced-tail refusal, the skipped-replay evidence test and a new negative check;
  - Tasks and Dev Notes.
  The horizon retention, `H` configuration, `W + H` readiness and the FR3-pass binding check are the new Story 6.14 (`epics.md`, sprint-status). KB: `moonblokz-info` branch `kb/binding-no-trust`.
- 2026-10-29: Implemented (dev-story): the FR23 in-place chain switch with exact per-block inverses, the DEC-204 gate and binding, the deferred tail releases, the signature pre-pass, `C`, and the failure paths. The 15 seam-reaching tests were rebased, and 12 `fr23_*` tests plus a unit test were added (339 passed). Draft PRs: moonblokz-blockchain #30, moonblokz-vote #5, moonblokz-info #67. Status → review.
- 2026-10-29: Code review (Fable 5.1, Blind Hunter / Edge Case Hunter / Acceptance Auditor): 0 decisions, 17 patches applied (moonblokz-blockchain `33fc470`, moonblokz-info `9adafa1`), 3 deferred (an inconsistent-table retry, a vote-refusal test, AC11.8's window-anchored case → 6.14), 11 dismissed. Status → done.
- 2026-11-07: DEC-205 (Project Lead): a restore failure re-enters collecting over the retained tree instead of leaving the node Ready on a shorter chain. Code on `story-6-3-chain-switch`, KB on PR #67, epics 6.3 note; see Post-review amendment.
