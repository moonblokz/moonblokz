# Story 6.14: Verification-Horizon Retention, `H` Configuration & `W + H` Readiness (FR58, FR48, FR2, FR3)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1–D4 are RATIFIED (Project Lead, 2026-11-09; D2 as option (c), `H < W`; D3 as the FR58 reclamation below `S_head − H`, pulled from 9.7, with the DEC-161 fragment criterion tightened to `q ≤ S_head − H`). D5 is RATIFIED as Option A (Project Lead, 2026-11-09): DEC-177's vote seeding is built here (AC8). D6 is RATIFIED (Project Lead, 2026-11-09): the completeness horizon `C` (DEC-167) is withdrawn, because the states below a seed point are determined backwards by the exact inverses (AC4).** Task 1, the KB change, runs only after ratification. The ACs are written for the recommended option of each decision, and the AC text names the decision it depends on. If a decision is ratified differently, update the AC before Task 3.
>
> **Read "Decisions" and "What does not exist" before starting.** This file reconciles `epics.md` Story 6.14 (`:1695-1733`, appended by DEC-204) against the PRD, the configuration specification and the source. Where they differ, this file wins.
>
> **Baselines:**
> - `moonblokz-blockchain` `main` = `fb4168b` (Story 6.3 merge #30, including DEC-205). The 6.3 record gives 341 tests (debug) and clippy 0 warnings; confirm in Task 2. `api.rs` is 17 152 lines.
> - `moonblokz-configuration` `main` = `e7605a6`.
> - `moonblokz-vote` `main` = `1b6a9ba`.
> - `moonblokz-info` `main` = `18e404e` (PR #67).
>
> Line numbers below are for these commits.

## Story

As a blockchain-module developer,
I want the node to keep the `H` blocks that most recently left the window, with `H` read from the chain configuration, a window-anchored join only at length `W + H`, and the FR3 pass to evaluate every FR48 binding whose dropped block it holds,
so that every chain switch inside FR58's bound is validated in place against retained blocks only, a matured chain can switch again, and a skipped replay is exact evidence wherever it can be evaluated (FR58, DEC-159, DEC-160, DEC-177, DEC-204).

## Acceptance Criteria

**AC1 — Configuration ID 30 `verification_horizon` and the build's block capacity (`moonblokz-configuration`; DEC-160, D2).**
- **The parameter.**
  - `parameter::VERIFICATION_HORIZON: u8 = 30`, after `VM_FUEL_LIMIT` (`lib.rs:295-296`).
  - The registry grows to `[ParameterSpec; 30]` (`:426`) with `spec_of(parameter::VERIFICATION_HORIZON, 2, false, 50)`: u16, literal-only, default 50.
  - The "Next free identifier" doc (`:219`) becomes 31. ID 31 (`grace_period_step_ms`, DEC-203) is Story 8.5's; do not add it.
- **`PER_BUILD_LIMITED_IDS`** (`:517-521`) becomes `[u8; 4]` and includes ID 30 (spec §4.5 rule 4).
- **`BuildLimits` gains `pub max_blocks: u16`,** the caller's block-storage capacity (spec §6, §12: 600 on the reference build).
- **Check 14 (`H ≥ 1`):** a universal floor, so it is an arm in `check_bound` (`:1590`). The resolution guard then covers it too.
- **Check 15 (`H < W`, per D2; the spec today says `H ≤ W`):** both parameters are literal-only. Acceptance therefore measures the values the chain resolves — the declared literal, or the code-baked default when the parameter is absent — and the check is total, not a diagnostic. The error is `BoundViolation(30)`.
- **Check 16 (`W + 2·H ≤ limits.max_blocks`):** acceptance-only, with declared-or-default values, and `BoundViolation(30)` on failure.
- **Where 15 and 16 live.** Both span two parameters, so they do not fit the single-parameter `check_build_limit` / `CALLER_LIMITED_IDS` bitmask (`:534-571`, `:1481-1519`).
  - Record the declared `W` and `H` in pass 2, as `tx_fee_min` / `tx_fee_max` are recorded (`:1500-1504`).
  - After the absent-default loop, apply 15 and 16 in one acceptance-only function beside `check_build_limit`. It takes `BuildLimits`, so the resolution guard cannot reach it.
  - ID 30 stays out of `CALLER_LIMITED_IDS`. Move the "literal default == fallback" assertion (`:564-569`) into the `PER_BUILD_LIMITED_IDS` loop so that it covers ID 30.
  - Spec §6 check 16 says "lives in `check_build_limit`"; Task 1 adjusts that wording.
- **Accessor:** `ActiveConfig::verification_horizon(&self) -> u16` (`narrow_u16`). Its doc records spec §4.5 rule 6: the relation to `W` is upheld at acceptance.
- **`limits_are_expressible` gets no new conjunct.** A `u16` `max_blocks` can never reach `width_max(21) + 2·width_max(30)`, so a check-16 violation is always framable. Say so in its doc. The doctest literal (`:116-119`) gains `max_blocks: 600`.
- **Stale counts and "two capacities" docs are fixed:** `lib.rs:57, 67, 141, 587-588, 1420, 1470, 1492, 1521, 1564-1566, 1587, 1641, 1650`.
- **`config-encoder`** (`tools/config-encoder/src/lib.rs`):
  - `REFERENCE_BUILD_LIMITS` gains `max_blocks: 600` (`:57-60`).
  - `NAMES` becomes `[_; 30]` with `("verification_horizon", parameter::VERIFICATION_HORIZON)` (`:73`, `:141`); `names_match_the_registry` enforces it.
  - The doc at `:45-56` is updated.

**AC2 — The blockchain states `MAX_BLOCKS` and reads the configured `H` (DEC-160, DEC-166).**
- **`Blockchain::BUILD_LIMITS`** (`api.rs:957-979`) gains `max_blocks: MAX_BLOCKS as u16`, with a compile-time `assert!(MAX_BLOCKS <= u16::MAX as usize)`.
  - Keep the `SNAKE_CHAIN_LENGTH_MAX ≤ MAX_BLOCKS` assertion.
  - Update the "two bounds" doc (`:941-956`).
- **A helper beside `active_chain_length` (`:6413`):** `verification_horizon(&self) -> Option<u32>`, read from the **held** configuration (tentative or durable), never cached (FR56).
  - In the FR3 pass the held configuration is the candidate's own: the preload match check `:3276-3295` runs first.
  - In Ready it is the durable one.
  - It replaces the Story 6.3 seam `fn verification_horizon(&self) -> u32 { 50 }` (`:4882-4886`).
  - `in_place_switch_allowed` (`:4862-4879`) takes `H` in its `let (…, Some(w), Some(h)) else { return false }` tuple. A missing `H` means no switch.

**AC3 — The tail advance keeps the dropped block in the verification horizon (FR48, FR58; D1, D3).**
- **Representation (D1):**
  - A horizon block keeps its block entry, `parent_ref`, status `Active`, its `is_on_active_chain` flag, its available-UTXO bits and every seed-source pointer that names it.
  - The flag now means "on the retained active path `[root, S_head]`". The window stays `[S_tail, S_head]`, defined by the two indices: horizon blocks carry no derived-state contribution, FR21's value is still the sum over `(S_tail, S_head]`, and the FR60 window is unchanged.
  - **The root** — the lowest retained active block, `parent_ref == NONE_REF` — is found by a RAM walk down from the tail (at most `H + 1` steps). No new field.
- **`advance_snake_chain_tail`** (`:5661-5713`) becomes, in order:
  1. **The window advance.** The tail moves to its flagged child (the same unique-child search, `:5676-5680`). The `parent_ref == NONE_REF` precondition on the old tail (`:5670-5674`) is replaced by "the old tail is flagged and is not the head".
  2. **No fork deletion at the window drop (D3).**
     - DEC-125's loop (`:5683-5693`) is removed: AC5's reclamation subsumes it.
     - Under D2 the dropped block `S_head_new − W` lies below `S_head − H − 1`, so its forks were already deleted `W − H − 1` extensions earlier, or at Ready entry.
  3. **While `S_tail − S_root > H`, the root is released**, as the old step released the tail:
     - no fork deletion here: under D2, D3 and AC5 the horizon range holds only retained active-path blocks (the invariant below), so the root's only child is its flagged successor;
     - clear its flag and `BlockTable::delete` it;
     - `node_info.release_seed_source(root)`;
     - the tentative-provenance check (`:5702-5705`);
     - unlink its one flagged child (`parent_ref = NONE_REF`), which becomes the new root.
  4. **No `reclaim_stale_fragments(S_tail)` here.** Fragment reclamation moves to AC5's sweep with the DEC-161 criterion, keyed on `S_head − H`, not on the tail.
- **The `H` read.** The step reads `H` through AC2's helper. Without one (never in Ready), it releases as `H = 0` would.
- **The FR21 (iii) subtraction stays with the window advance** (caller side, `:4454-4458`, `:5132-5135`). `classify_tail_drop` and `tail_drop_binding` stay at the window drop (`:4373-4389`): the binding governs the block leaving the **window**, not the horizon.
- **`snake_chain::BELOW_TAIL_RETENTION` and its const assertion are removed** (`snake_chain.rs:23-33`). `R = H` is chain configuration and cannot be a constant. The module doc (`:3-17`) and the field doc (`api.rs:881-890`, "always the active chain's root") are rewritten.
- **FR57 eviction (Story 9.6) never removes a horizon block.** Nothing in this story evicts blocks. `chain_heads::evict_one`'s flag guard (`chain_heads.rs:671-697`) and the "never delete the chain" guards (`api.rs:6143`, `:6231`) cover the horizon because the flag is kept. Record the obligation in 9.6's notes (Task 1).

**AC4 — A matured node switches again (DEC-204; AR-018 closed).**
- **`in_place_switch_allowed` passes the root (AC3), not the tail, as `switch_admitted`'s `root`.** `reconciliation.rs` needs no logic change, only its doc.
  - With the horizon full (`S_root = S_tail − H`), the evaluability conjunct `max(A + 1 − W, 0) ≥ S_root` coincides with FR58's `A ≥ S_head − H`.
  - The kept real check `A ≥ S_root` must become `A ≥ S_tail` (DEC-166 "`A.seq ≥ S_tail` kept as a real check"). Under D2 it is implied by the bound, so it stays a real check, not a separate rule. Add the `S_tail` parameter, or pass `max(root, tail)` for that conjunct only. Do not weaken it to the root.
- **`releases_will_succeed`** (`:4834-4846`, doc `:4830`): `tail_is_root` is always false once the tail is linked, so every switch that advances would restore.
  - New condition: the physical tail is flagged; the virtual tail is a proper ancestor of `head` (as today); and the deferred releases' roots lie on `head`'s ancestry. Since nothing below `A ≥ S_tail` changes, that last part holds whenever the tail check does. State it, do not loop over it.
- **Every reference resolves against retained blocks.** The replay's binding (`ancestor_at(parent, s − W)`), its UTXO references (`≥ s − W`: `locate_utxo_source` `:4262-4267` rejects only distance `> W`; DEC-196's `< W` is 7.1 / 7.3) and the restore all reach the horizon through `parent_ref`: `ancestor_at` `:5437`, `locate_utxo_source` `:4250`, `resolve_and_spend_utxo` `:4210`, `invert_complex` `:4019`. No change; the trust paths stay closed (`trust_below_anchor` stays `false` in Ready).
- **The commit's deferred advances run AC3's step**, including the horizon releases (`commit_switch` `:5111-5136`). The releases stay deferred during the replay, because the replay needs block `s − W`.
- **`previous_seed_sources`** (`:4998`): its walk to `NONE_REF` now ends at the root, so `SEED_SOURCE_RELEASED` means "released off the horizon". Doc only.
- **No completeness horizon (D6, withdraws DEC-167).** The walk may undo below the FR3 pass's seed points.
  - **Remove:**
    - the `complete_from_sequence` field (`api.rs:907`; init `:1092`, `:1134`; resets `:1973`, `:3097`, `:4696`, `:6080`; set `:5490`);
    - the pass's `C` (`:3395-3402`) and `Projection::last_floor_seed` (`:614`, `:623`, `:3352`, `:3566`), if nothing else reads it;
    - the `complete_from` hand-over (`:2574`, `:2656`, `:2671`, `promote_candidate_active` `:5462`);
    - `switch_admitted`'s `complete_from` parameter and its `ancestor >= complete_from` conjunct (`reconciliation.rs:32-36`, the call `api.rs:4878`).
  - **Why it holds:**
    - A balance entry is a snapshot of the node at its position, so undoing a floor seed or a vote seed is identity on the values, as for a Ready-validated balance block (E6-11). The seed pointer is restored by the 6.3 D4 scan.
    - Below the seed, each block's effect on the node is undone by its exact inverse (6.0 D1). So the walk derives the node's true state at every earlier position from the seed, and at `A` the projection is complete for every node: seeded below `A` it was derived forwards, seeded above `A` it is derived backwards (coverage gives every node a seed in the segment).
    - The non-injective vote resets use the header snapshots, as in Ready. An inconsistent snapshot surfaces as the vote engine's `UnreachableInterestState` / `AccumulatedVoteUnderflow`: a local failure, and the switch restores.
    - The bound puts `A ≥ S_head − H ≥ a + W − 1 ≥ a + H` (D2, AC7), so the walk never reaches the zone below `a + H`, where 7.2's DEC-178 credit is unknown.
  - **Trust:** the backwards-derived state at `A` rests on the old branch's seed snapshots and its pre-seed-zone headers. That is the pre-window trust FR3 already gave that branch. A forged old branch can at worst make the node refuse a valid new branch, which was the old residual. Accepting an invalid new branch needs both branches forged consistently (AR-014, outside the threat model).
  - **Check during development** that no undo precondition reads a "seeded" state that a Ready node no longer has. A failure there is local and restores the chain, so it costs liveness, not safety. Record what was found in the completion notes.
  - **The 6.3 constructor writes the field** (`:1092`): re-run Miri `init_`, and update the constructor field tests (`:6961-7078`) and `:15575`, `:16175`.

**AC5 — FR58 reclamation below `S_head − H`, and the intake discard (FR58, FR60; D2, D3 — pulled from 9.7: DEC-159, DEC-161).**
- **The rule.** In Ready, nothing whose divergence from the active chain lies at `D ≤ S_head − H` is kept (it can never become active):
  - (i) every branch forked at an active block at sequence `≤ S_head − H − 1`, deleted whole with `delete_subtree_with_followup`;
  - (ii) every Stored fragment whose missing parent lies at `q = t − 1 ≤ S_head − H` (`t` its lowest block), replacing DEC-126's `q ≤ S_tail`.
    - This is DEC-161 tightened by one (D3).
    - The missing parent can never be the active block at `q`: that block is retained (`q ≥ S_tail ≥ S_root`) and would have linked the fragment at admission. So the fragment diverges at `≤ q ≤ S_head − H`.
    - A fragment admitted with `t = S_head − H + 1` is therefore reclaimed by the next sweep. Intake does not refuse it, because that would need parent resolution.
- **The sweep.** One private function, proposed `reclaim_out_of_bound`. It needs the `chain_heads` caches to be current. It runs at three points:
  - **Every Ready head extension** (Story 6.0's `promote_head_extension` / `drive_forward_extension`), after the extension and its tail advance.
    - Exactly one active block newly leaves the bound: the one at `S_head − H − 1` (`ancestor_at(head, S_head − H − 1)`). Its non-flagged children are deleted. That is the same O(`MAX_BLOCKS`) child scan DEC-125 runs today, on a different block.
    - Then the fragment pass, O(`MAX_BRANCH_COUNT`), with the criterion (ii).
    - This also applies before maturity (genesis growth): the bound is measured against the node's own head.
  - **The chain-switch commit** (`commit_switch` `:5111`), after the deferred releases. Each block of the new chain in `[S_head_old − H, S_head_new − H − 1]` — everything that crossed the bound with the switch, shared blocks between the old bound and `A` included — has its non-flagged children deleted; that includes the demoted old branch at `A` once `A` falls below the bound. Then the fragment pass. Nothing is swept during the walk or the restore. *(Range corrected at code review, 2026-11-09.)*
  - **Ready entry**, and with it the restart and the DEC-205 re-entry: `establish_snake_chain_window`, after `recompute_all_caches` and **before** the trim, so the trim's releases meet only the active path. *(Order corrected at code review, 2026-11-09; the sweep keys on `S_head`, so the outcome is the same.)*
    - One table pass deletes every non-flagged block whose parent is flagged and at `≤ S_head − H − 1`; then the fragment pass.
    - It replaces the early `reclaim_stale_fragments(root_seq)` (`:5565-5568`). The DEC-127 genesis island is a Stored fragment with `t = 0`, so it is still reclaimed.
- **Intake discard.** Ready intake classifies a block as Out-of-Snake-Chain-Window — not stored, not forwarded, not evidence — when it is not already known (FR11 runs first) and `S_new + H ≤ S_head`, computed without overflow.
  - Its branch differs from the active chain at or below `S_new`, so `D ≤ S_head − H`.
  - The test is O(1) and needs no parent resolution (`intake.rs:49-61`, `:161-180`; `H` read like `W` at `:158`, `:162`).
  - Under D2, `S_tail ≤ S_head − H`, so this subsumes FR60's `S_new < S_tail`. Replace that lower test, or keep both; `S_new ≥ S_head + W` is unchanged.
  - Task 1.3 amends FR60 and the FR10 outcome text.
  - A re-arriving retained block stays `DuplicateKnown`.
- **Consequences:**
  - The D1 invariant strengthens: no non-active block exists anywhere at or below `S_head − H`, so none in the horizon.
  - FR21's sums (`walk_side_branch` `:5259`, `side_value` `:5309`, `connect_judged_side_block` `:5337`) and `chain_heads::subtract_branch_value` (`chain_heads.rs:372`) only ever see anchors at `≥ S_head − H ≥ S_tail`.
  - `tier1_admit`'s `key_is_branch_independent(.., tail.sequence())` (`api.rs:2189-2195`) is unchanged.
  - An out-of-bound branch that FR21 would rank admissible no longer costs a refused switch attempt at every trigger.
- **The tightening also closes a gap.** Under DEC-161's original `q ≤ S_head − H − 1`, a fragment with `q = S_head − H` would keep requesting a parent that the intake discard refuses (`S_new = S_head − H`), until the next extension.

**AC6 — Ready entry keeps `W + H`, and a restart rebuilds it (FR48, FR58, FR59).**
- **`establish_snake_chain_window`** (`:5551-5593`): the tail is trimmed to `window_tail_sequence` (`:5498`, unchanged, so the Story 6.1 D5 window value is unchanged). Then roots are released until `S_tail − S_root ≤ H`.
  - Only the part of the segment beyond `W + H` is released. The Story 9.1 AC3 release keeps the horizon.
  - Ratified Decision 4 of Story 9.1 (release despite obligations; classify for the AR16 log) applies to the horizon releases.
  - Its "the binding governs extensions, not adoption" doc (`:5512-5520`) is replaced by DEC-204's rule (AC9).
- **`promote_candidate_active`** (`:5458`) flags the whole candidate, and the trim clears only released blocks. No change.
- **A restart re-runs FR2/FR3 over the retained tree** (`initialize_from_storage` `:1649`, step 5 `:1773`). A window-anchored node with `W + H` contiguous readable blocks re-enters Ready on them, with the horizon retained.
  - Resurrected older blocks (lazy delete, R3) give a longer segment, and the trim releases them again.
  - New residual (record it in deferred-work): a node with fewer than `W + H` contiguous readable blocks, for example one corrupt horizon slot, now stays collecting where `W` used to suffice.
- **`reenter_collecting` (DEC-205) and `recover_from_failed_pass`** clear everything: no change.

**AC7 — FR2: a window-anchored segment qualifies only at `W + H` (DEC-177).**
- `evaluate_stopping_condition` (`:1547-1599`): a segment that is not genesis-anchored qualifies iff `segment_len ≥ W + H` (`:1573`). Both values come from the held configuration (AC2), so a stray tentative falls to the existing adopt retry (`:2701-2734`, which already covers "a larger requirement no longer qualifies").
- Genesis-anchored segments are unchanged. Checks 15 and 16 keep `W + H` far below `u16::MAX`.
- Docs at `:158` and `:1504-1546` follow.

**AC8 — FR3: the accumulated vote of a window-anchored candidate is seeded at or after `a + H` (DEC-177, I-47; D5).**
- **Built here (D5 ratified as Option A).** DEC-178's liveness credit is still Story 7.2's. Until then the rule only defers the vote checks, and 7.2 must make the pass skip the credit at `s < a + H`.
- **What to build:**
  - **Gate the vote checks on "vote-seeded", not `is_seeded`:** the creator `consumed_votes` check (`moonblokz-vote` `check_header` `lib.rs:532`, closure at `api.rs:3629-3631`), the deviation victim snapshot (`lib.rs:543`) and the D9 `vote_count` compare (`api.rs:3538`).
  - **Seed the vote instead of comparing it** at a node's first balance entry at `seq ≥ a + H`, or from its registration anywhere in the segment. `seed_from_balance_block` (`lib.rs:558`) still works on the whole block, because the already vote-seeded entries were just shown equal.
  - Balance and key seeding are unchanged.
  - **State is pass-local and costs no per-node RAM:**
    - `Projection` (`:602-624`) gains `vote_seed_from` (= `a + H`, 0 when genesis-anchored) and the first in-segment registration id.
    - The predicate: vote-seeded(n) ⟺ `n ≥ first_segment_reg_id || (is_seeded(n) && seq(seed_source_idx[n]) ≥ vote_seed_from)`.
    - When a block's own balance entry vote-seeds its creator, move the pointer in derive, so the creator's header is judged.
    - A balance block between a node's first seed and `a + H` moves the pointer as today, and its vote compare (D9) is skipped for that node.
  - **No `C` (D6).** A vote seed is a snapshot like a floor seed, so its undo is identity on the values, and the walk may cross it (AC4).
  - **No coverage check at the end of the pass.** A node that the pass never vote-seeded keeps a forward-derived vote, which is exact while no credit exists. Coverage enforcement is Story 9.3, and 7.2 revisits it with the credit.

**AC9 — The FR3 pass evaluates every FR48 binding whose dropped block lies in the segment (DEC-204, I-30).**
- **Where.** In the forward loop (`:3369-3386`), after the block's view is read and **before** `validate_and_derive_block`. That function clears the bits `s` itself spends from `s − W`, and `commit_block` moves pointers and sets `s`'s own bits.
- **When.** The binding is evaluated for `marked[i]` at sequence `s` when:
  - the segment is genesis-anchored and `s ≥ W`; or
  - the segment is window-anchored (earliest block `a`) and `s ≥ a + W`.
  The dropped block is `marked[i + W]`: in RAM, no extra storage read.
- **How.** `classify_tail_drop(&blocks, &node_info, marked[i + W])` against the pass's current state, which is exactly the pre-state a head extension sees, then `tail_drop_binding`.
  - `TailUnreadable` is a local failure (`MissingBlock`, no deletion: DEC-037, DEC-134).
  - `Invalid` is exact evidence: `ProcessingError::Invalid { block_idx, reason }` with a new `ValidationReason` (enum `:516`), for example `TailDropUnpreserved`. FR5 applies.
- A window-anchored block at `s < a + W` keeps pre-window trust (DEC-204).
- **Cost:** one classification per block from position `W`. `is_seed_source` is O(`MAX_NODES`).

**AC10 — FR21 admissibility is unchanged with the horizon retained (DEC-154; D4).**
- `branch_value::is_admissible` (`branch_value.rs:54-66`) keeps `tip ≥ S_tail + W − 1` once matured: the horizon is not part of any candidate's segment.
- Docs only: the "below-tail retention 0" sentence becomes "the horizon is not counted".
- PRD FR21's "the active chain is retained down to `S_tail`" sentence is amended in Task 1.

**AC11 — Replay under AR16 (FR63, NFR5).** A fixed admission sequence that crosses horizon releases, a switch within the bound on a matured window-anchored chain, a switch refused by the bound, and a `W + H` join reproduces:
- the retention and releases (which slots are retained and freed, root and tail indices);
- the switch verdicts and the post-switch state (`assert_same_state`, verified bit masked);
- the pass's binding verdicts, against a second node fed the same blocks.

**AC12 — Tests (`moonblokz-configuration` `src/tests.rs`, `config-encoder`, `moonblokz-blockchain` `api.rs` / `intake.rs` / `reconciliation.rs`).** Each blockchain test asserts explicit expected heads, tails, roots (by hash or index) and explicit snapshots; no vacuous checks.

1. **Configuration.**
   - Check 14: `H = 0` is rejected.
   - Check 15 (D2): `H = W − 1` passes; `H = W` is rejected; a small `W` with `H` absent (default 50) is rejected.
   - Check 16: exactly 600 passes and 599 fails, both declared and absent.
   - The accessor returns the default; `BoundViolation(30)` is the error identifier.
   - The existing `at_one` case (`W = 1`, `tests.rs:774-778`) can no longer be accepted under D2. It becomes the rejection case.
   - `TEST_LIMITS`, `none`, `at_defaults` and `small_build` gain `max_blocks` (`tests.rs:41-44, 819-822, 906-909, 929-932`); `small_build` needs at least 599.
2. **Wiring:** a configured `H` reaches `in_place_switch_allowed` — a switch refused at the default but admitted at a declared `H`, or the reverse.
3. **Retention:**
   - on a genesis-anchored W4 chain past `W`, the `(H + 1)`-th advance releases the old root; on a `W + H` window-anchored join (horizon already full), the first advance releases it; the slot, flag, bits and seed pointer of each horizon block are kept;
   - the new root is unlinked;
   - **reclamation (AC5):**
     - a fork at the block that crosses `S_head − H − 1` is deleted at that extension, and one at `S_head − H` survives;
     - a Stored fragment with `t − 1 = S_head − H` is reclaimed, and one with `t − 1 = S_head − H + 1` is kept;
     - a switch commit to a longer branch deletes the old branch once `A < S_head_new − H`;
     - Ready entry and a restart reclaim deep forks and the genesis island;
   - the D1 invariant: after a sequence of advances, intake attempts (a late child of `S_tail − 1`, a re-sent horizon block) and a restart, every block in `[S_root, S_tail)` is a flagged active-path block, and the root's only child is its flagged successor;
   - `SEED_SOURCE_RELEASED` is set only when the block leaves the horizon (closes 6.3 deferred item 6's white-box-only coverage).
4. **Matured switches:**
   - a switch on a window-anchored chain succeeds (closes 6.3 review deferral AC11.8);
   - **D6 ground truth** (reworded at code review, 2026-11-09, Project Lead decision 2a):
     - node J joins window-anchored at `W + H`; its head floor-seeds one node and vote-seeds another;
     - J switches to a branch whose `A` lies below both seed points (where 6.3's `C` used to refuse), and its balances, votes, keys, seeded flags, seed sources (by block hash), watermark and available-UTXO bits equal those of a node D that joined the new chain directly, for every node;
     - D is the ground truth because a fresh FR3 pass on honest blocks equals the genesis-derived state (Story 6.0's FR3 equivalence); a genesis validator on W4 would need a replay-laden fixture chain for the same claim;
     - a twin with a forged header is refused by the replay and leaves J exactly as before;
   - a replayed block below a shortened window is bound against its horizon dropped block — the skipped replay is exact evidence, a correct replay switches;
   - a UTXO reference into the horizon resolves and its bit is restored by a failed switch — **deferred to Story 9.5** (code review 2026-11-09, decision 3a): it needs a matured chain whose horizon block holds an output, i.e. 9.5's carry-forward fixtures; the resolution path is shared with window references (6.3 tests) and the bits' retention is tested (AC12.3);
   - a switch at `A = S_head − H` is admitted, and one at `A = S_head − H − 1` is refused with no deletion — the refusal is unreachable through the API (intake refuses its first block, AC5) and is unit-tested in `reconciliation.rs`.
5. **Intake (AC5):** a block at `S_new = S_head − H` (a late child of a window block, and a late child of a horizon block) is `OutOfWindow`, and the store is not called; one at `S_head − H + 1` is admitted; a re-arriving horizon block is `DuplicateKnown`.
6. **Ready entry and restart:**
   - a `W + H + k` segment keeps exactly `W + H` blocks;
   - a restart after horizon releases re-enters Ready with the same window, root and horizon slots, asserted explicitly;
   - its projections equal those of a fresh node fed the same retained slots, not the live node's (Dev Notes "Test fixtures": `assert_same_state`).
7. **FR2:**
   - a window-anchored segment of `W + H − 1` blocks does not qualify, and `W + H` does;
   - a genesis-anchored segment shorter than `W` still does;
   - rebase `fr2_active_length_is_the_configured_w_not_the_capacity` (`:8131`) and `fr2_active_length_triggers_at_w` (`:8366`).
8. **FR3 binding (AC9):**
   - a genesis-anchored segment whose block at `s ≥ W` skips the replay fails the pass as exact evidence, and only the offender and its descendants are deleted (FR5);
   - the same skip in a window-anchored segment at `s < a + W` is accepted (pre-window trust), and at `s ≥ a + W` it is rejected;
   - an unreadable dropped slot is local.
9. **AC8:** a node whose only balance entry is below `a + H` has its `consumed_votes` checks auto-accepted until its first seed at or after `a + H`; a later switch across that seed point undoes it as identity (D6).
10. **AC11's replay test.**
11. **Negative checks**, recorded in the completion notes. Each must make its test fail:
   - release at the window drop instead of at the horizon leave;
   - pass the tail as `root`;
   - skip the AC9 binding;
   - drop the AC5 intake discard; sweep at `S_tail` instead of `S_head − H`;
   - a non-identity undo of a seed entry (the D6 ground-truth test must fail);
   - use `W` instead of `W + H` in FR2.
12. **The fixture rebase** (see Dev Notes "Test fixtures"). Each test that encodes `R = 0` is rebased or re-asserted, with the reason in the completion notes:
   - helpers: `w4_ready_on_segment` `:11858`, `extend_active_head` `:11882`, `drive_step` / `DriveRecord` `:12020-12030`;
   - tests: `:11918-11960`, `:12084-12116`, `snake_advance_refuses_a_tail_that_is_not_the_root` `:12006`, `:11977`, `:12158`, `:12192`, `:12334`, `:14689`, `:15180`, `fr22_admissibility_follows_the_w4_window` `:15553`, `:16927`, `:16983`;
   - `reconciliation.rs:41-63`, whose "no switch once the tail has advanced" case flips meaning.

## Decisions

Status: D1–D6 **RATIFIED** (Project Lead, 2026-11-09; D5 as Option A; D6 raised by the Project Lead). Proposed register row for D6: DEC-211. Proposed register rows: DEC-206..210 for D1–D5 in order. The next free numbers are DEC-206, AR-023 and O-037.

Each decision was checked against system-constraints §0 and §0.1 (DEC-139):
- the ratified principles it touches;
- the PRD mechanism it keeps;
- whether event-time information avoids new state.

- **D1 — RATIFIED (2026-11-09): horizon blocks stay flagged `is_on_active_chain` and `Active`, linked by `parent_ref`; the root is found by a walk, not stored. (Proposed DEC-206.)**
  - **Ratification note (Project Lead question, 2026-11-09):** no other block can lie in the horizon. Under D2, D3 and AC5 the range `[S_root, S_tail)` holds only the retained active path:
    - the AC5 intake discard refuses every new block at `S_new ≤ S_head − H` (which covers `S_new < S_tail`), and FR11 makes a re-sent horizon block a duplicate;
    - the AC5 sweep (D3) deletes every branch forked below `S_head − H`, so before its fork point leaves the window;
    - the AC5 sweep reclaims fragments whose missing parent is `≤ S_head − H` (DEC-161, tightened);
    - the trim starts at the root;
    - the switch stops at `A ≥ S_tail`.
  - The flag is therefore kept as a guard, not for anchoring: `evict_one` and the config-mismatch deletions (`api.rs:6143`, `:6231`) never touch a flagged block, and a `delete_subtree` from a horizon block would remove the whole active chain.
  - The horizon-leave fork deletion is dropped as unreachable code (AC3 step 3), and a test asserts the invariant (AC12.3).
  - **The problem:** AC2 of `epics.md` says "horizon blocks are not part of the active chain". Today the tail drop clears the flag (9.1 R2).
  - **If horizon blocks lose the flag,** `chain_heads::locate_anchor` (`chain_heads.rs:258`) walks past them to `NONE_REF`. Any recompute (for example `on_blocks_deleted` after an ordinary deletion) then turns a head whose path crosses the horizon into `Anchor::Tail(root)`. `reclaim_stale_fragments` would then delete the subtree of the root, which is the whole active chain.
  - **If they lose the flag, it also costs:** `common_ancestor` (`api.rs:4849`), the `evict_one` guard, the "never delete the chain" guards (`:6143`, `:6231`) and the trim (`promote_candidate_active`) all need a horizon predicate.
  - **Recommendation:**
    - Keep the flag and status. "Not part of the active chain" is carried by the window indices, which already define the derived-state contribution, FR21's sum and FR60.
    - Find the root by an O(`H`) RAM walk from the tail. A 4 B `horizon_root_idx` would need clearing at five reset sites (`:1971`, `:2380`, `:3095`, `:4694`, `:6074-6079`).
  - **Checks:**
    - **§0:** 0 B.
    - **§0.1 rule 3:** the walk uses retained structure, no new state.
    - **DEC-125 / DEC-127:** fragment reclamation stays safe, because a Stored tail-point can never lie in the horizon (a retained horizon parent links at admission).
  - **PRD:** FR48's below-tail paragraph and FR58's horizon sentence state that horizon blocks keep the active-path flag and lie outside the window.

- **D2 — RATIFIED (2026-11-09, option (c)): check 15 becomes `H < W` (`1 ≤ H ≤ W − 1`), so every switch FR58 admits has its common ancestor in the window. (Proposed DEC-207, amends DEC-160.)**
  - **The problem:** FR58 admits `A ≥ S_head − H`, and `S_head − H ≥ S_tail` iff `H ≤ W − 1`. At `H = W` a fork at `A = S_tail − 1`, a horizon block, is in bound. The 6.3 walk cannot take it:
    - **Value accounting:** undoing the tail block subtracts a value that the sum `(S_tail, S_head]` never held (`undo_committed_block` `:5063`), and `promote_replayed` (`:5097`) adds the value of a block at `seq ≤ S_tail`.
    - **The virtual tail** is the old `S_tail` block, which is not on the new branch, so `tail_successor` fails at `s = S_tail + W` and every longer switch restores.
    - **After the commit,** `snake_chain_tail_idx` names an unflagged block, and every later head extension past `W` is a local failure: the node stalls.
    - **`subtract_branch_value`** (`chain_heads.rs:372`) assumes every Connected sum holds the new `S_tail` block, which is false for a fork at `S_tail_new − 1`.
    - **`tier1_admit`'s** branch-independence threshold (`api.rs:2189-2195`) is too lenient for such a fork.
  - **Options:**
    - **(a)** Build the `A = S_tail − 1` case: tail tracked by sequence, value rules for blocks at or below `S_tail`, the commit's tail index, horizon-fork values and the `tier1_admit` threshold. Five mechanisms for one boundary value of `H`.
    - **(b)** Keep check 15 at `H ≤ W` but keep `A ≥ S_tail` in the gate. FR58 then overstates the bound by one block at `H = W`, and one horizon slot is retained for nothing.
    - **(c)** Check 15 becomes `H < W`.
  - **Recommendation (c):**
    - The 6.3 walk invariant `A ≥ S_tail` (DEC-166's "kept as a real check") then follows from FR58.
    - The window drop lies far below the bound, so FR58's reclamation (D3, AC5) has already removed its forks.
    - No Connected fork ever anchors below `S_tail` (AC5).
    - **Cost:** a chain cannot choose `H = W`, losing at most one block of reconcilable depth, and a chain with `W = 1` becomes unacceptable (a window of one block, degenerate).
  - **Checks:**
    - DEC-160's rationale ("the window, the horizon and one competing branch fit") is unchanged.
    - DEC-159's bound is unchanged in form.
    - No chain exists, so the acceptance rule may still change (spec §4.5 governs identifiers, widths and defaults, not bounds).
  - **KB:** spec §4.1 ID 30 row, §6 check 15 and its rationale; PRD FR58 "`1 ≤ H ≤ W`"; architecture `H` row (`:581`); operating model I-37; DEC-160 status.

- **D3 — RATIFIED (2026-11-09): FR58's reclamation is built here, keyed on `S_head − H`. Every branch forked below `S_head − H` and every Stored fragment whose missing parent is `≤ S_head − H` (DEC-161, tightened by one: a missing parent is never the retained active block) is deleted at the head extension, switch commit or Ready entry that moves it out of the bound, and a new block at `S_new ≤ S_head − H` is refused at intake. DEC-125's window-drop deletion and DEC-126's `S_tail` criterion are subsumed. Pulled from Story 9.7. (Proposed DEC-208.)**
  - **The question (Project Lead, 2026-11-09):** "shouldn't forks be deleted below `head − H`? Below it there can be no fork point anyway."
    - The proposal had kept DEC-125, the deletion at the window drop, which is only one special case of FR58.
    - The `epics.md` AC2 and the operating model §7.4 step 7 had deleted forks only at the horizon leave.
  - **Why below `S_head − H`:**
    - FR58 admits `A ≥ S_head − H`, so a fork point below it is never switchable.
    - DEC-159 reclaims such a branch "at the head-extension or switch step that moves it out of the bound": the extension at which its fork point becomes `S_head − H − 1`.
    - Under D2 that is `W − H − 1` steps before the window drop.
  - **Mechanism (AC5):**
    - One block crosses the bound per head extension, and its children are found by the scan DEC-125 already runs.
    - A switch commit sweeps the new chain from `A` to the new bound.
    - Ready entry runs one table pass.
    - The fragment pass uses DEC-161's criterion.
    - Intake refuses `S_new ≤ S_head − H` in O(1).
  - **What it removes:**
    - DEC-125's loop and DEC-126's tail-keyed `reclaim_stale_fragments` call in `advance_snake_chain_tail`;
    - the horizon-leave fork deletion (already dropped by D1);
    - the refused switch attempts on deep admissible forks;
    - storage held by unswitchable branches, which check 16's "one competing branch of depth `H`" assumes is free.
  - **Checks:**
    - **§0.1 rule 1:** FR58 / DEC-159 / DEC-161 are followed as written.
    - **§0.1 rule 3:** the crossing block is event-time information (`S_head − H − 1` of the new head), so there is no new state.
    - **§0:** no new field; the same scan cost per extension as DEC-125.
  - **Test impact:** with `TEST_H = 2`, side branches in 6.1 / 6.2 fixtures that sit deeper than `H` below a growing head are now deleted earlier. Review them in the rebase: move the fork nearer the head, or declare a larger `H` where the harness has the slots.
  - **9.7 keeps:** DEC-188 (`chain_heads` eviction order), DEC-193 (retry), D56 / O-013. The DEC-167 joiner residual is gone (D6).
  - **KB:**
    - operating model `:88` (side branch → deleted), `:89` and §7.4 steps 7–8 (`:277`, `:278`);
    - architecture release paragraph (`:680`);
    - PRD FR19 (v), FR58 (owner), FR60 / FR10 (the intake discard);
    - decision register: DEC-125 / DEC-126 superseded, DEC-159 owner 6.14, and DEC-161 amended (`q ≤ S_head − H`) with owner 6.14;
    - `epics.md` 6.14 AC2 and the 9.7 ACs.

- **D4 — RATIFIED (2026-11-09): FR21 admissibility stays window-based: the horizon is not part of any candidate's segment. (Proposed DEC-209, closes DEC-154's revisit.)**
  - **The problem:** PRD FR21's "continuous tip-ending segment … at least `W` blocks", read literally with `R = H`, admits tips down to `S_head − H`. The segment would be `[S_root, tip]`.
  - **What a shorter winner causes:** the replay never moves the tail down, so a switch to such a tip leaves a matured chain with a window shorter than `W`. That is the state DEC-205 forbids, because the FR48 binding, the FR50 coverage and the replay triggers all key on a full window.
  - **Recommendation:**
    - Keep `is_admissible` (`tip ≥ S_tail + W − 1`), as 6.2 D3 / DEC-154 built it.
    - Amend FR21's sentence "the active chain is retained down to `S_tail`" to say that the horizon is retained below `S_tail` but is not counted.
  - **Checks:**
    - DEC-205's rationale and DEC-154's "no stored maturity flag" are both kept.
    - No code change.

- **D5 — RATIFIED as Option A (Project Lead, 2026-11-09): DEC-177's vote seeding at `a + H` is built here (AC8). The analysis below argued for Option B because of the `C` cost; D6 then removed `C`, so the residual analysed below no longer arises. (Proposed DEC-210.)**
  - **The problem:**
    - DEC-177 seeds a node's vote at `a + H` because DEC-178's credit at block `s` depends on the creator of `s − H`, which lies below the segment while `s < a + H`.
    - **DEC-178 is not built** (owner 7.2: `apply_block` has steps 1–3 and the deviation penalty only, and neither crate mentions a liveness credit). So today a vote seeded from any seed source is exact.
    - Built now, the rule only:
      - (i) auto-accepts more vote checks — the creator `consumed_votes`, the victim snapshot and the D9 vote compare — on blocks between a node's first seed and its first seed at or after `a + H`;
      - (ii) raises the completeness horizon `C`.
  - **The create-story item: can `C` land inside the switch bound, and what does it cost a joiner?** Yes; it can reach the tip.
    - A vote-seed point has no inverse, and the headers before it were never verified, so `C` must cover it (the 6.3 undo restores a creator from `consumed_votes()`).
    - Coverage puts a node's first source at or after `a + H` anywhere up to the tip.
    - **Example (defaults `W = 500`, `H = 50`):**
      - the segment is `a = 1000` to tip 1549: horizon `[1000, 1049]`, window `[1050, 1549]`, admissible `A ∈ [1499, 1549]`;
      - node X has balance entries at 1049 and 1548, so `C = 1548`;
      - a winning fork at `A = 1520` is refused, and the joiner stays on the losing tip until a restart.
    - **On the W4 harness:** `W = 4`, `H = 1`, `a = 100`, tip 104, entries at 100 and 104, so `C = 104`, the tip.
    - Balance-only floor seeding never intrudes: `C ≤ a + W − 1`.
    - This worsens the DEC-167 residual (deferred-work, create-story 6.3: "a joiner on the losing tip … `A < C`") from rare to likely for every join.
  - **Options:**
    - **(A)** Build AC8 now, with the coarse `C`.
    - **(A′)** Build it with a refined `C` — the highest block whose vote header was auto-accepted. That is still unsound for an undone vote-seed point, so it needs a vote-seed inverse as well.
    - **(B)** Move AC8 and its `C` question to 7.2.
  - **Recommendation (B):**
    - With no credit the rule adds no safety, and it costs joiner liveness and checks.
    - 7.2 can test the credit mismatch the rule prevents, and decide `C` (coarse, refined with an inverse, or an accepted residual) with the mechanism in hand.
  - **Checks:**
    - **§0:** "only code the current story requires" — the consumer, DEC-178, is 7.2.
    - **§0.1 rule 1:** DEC-177 is not changed, only scheduled with its consumer.
    - **DEC-204** still holds: the binding half (AC9) and the `W + H` length (AC7) stay here, because they make the whole switch bound evaluable from `a + W`.
  - **AR-022** stays Mitigated, owners 7.2 / 6.14 → 7.2.
  - **KB:** epics 6.14 / 7.2 notes; DEC-177 status "in force · 6.14 (`W + H`), 7.2 (vote seeding)"; operating model I-47 split; AR-022 owners; PRD FR3's DEC-177 sentence gets an owner note in its Provenance entry only — the requirement text is unchanged.

- **D6 — RATIFIED (Project Lead, 2026-11-09): the completeness horizon `C` (DEC-167) is withdrawn. A switch may undo below the FR3 pass's seed points, because those states are determined backwards. (Proposed DEC-211.)**
  - **The Project Lead's observation:** once a block has seeded a previously unknown node and that block was accepted, the states before its position are known too: the inversion rules determine them.
  - **Why it holds (AC4):**
    - A balance entry is a snapshot, so the undo of a seed is identity on the values.
    - The effects below it have exact inverses (6.0 D1).
    - The vote resets carry their header snapshots.
    - The FR58 bound keeps `A ≥ a + W − 1 ≥ a + H`, above the zone where 7.2's credit is unknown.
    - At `A` every node's state is therefore known: forwards from a seed below `A`, backwards from one above.
  - **What DEC-167 assumed:** "floor seeding has no inverse and below it the projection was partial". The first half is false (snapshot ⇒ identity). The second half is resolved by the backward derivation, not by a stored marker.
  - **Effect:**
    - −4 B (`complete_from_sequence`);
    - one gate conjunct and the pass's `C` computation removed;
    - the DEC-167 joiner residual and its D5 worsening disappear (deferred-work `:500`, `:509`, `:515` close);
    - the discussion of options (a)/(b)/(c) for that residual is moot.
  - **Trust:** the pre-window trust FR3 already extends to the adopted branch (AC4); no new threat-model row.
  - **Checks:**
    - **§0.1 rule 3:** event-time information (the snapshot and the inverses) replaces stored state.
    - **§0:** −4 B.
    - **DEC-168:** the in-place walk and its restore are unchanged.
  - **KB:**
    - DEC-167 withdrawn by DEC-211;
    - PRD FR9 and FR23 (the `C` sentences), Provenance;
    - operating model §7.3 step 3 (`:257`);
    - architecture, wherever `C` is named;
    - deferred-work: the three items above closed.

## Tasks / Subtasks

- [x] **Task 1: KB ratification change (after D1–D5 are ratified)** — `moonblokz-info`, own branch and PR (`kb/story-6-14-ratification`).
  - [x] 1.1 Decision register:
    - DEC-206..211 (D6 = DEC-211 withdraws DEC-167);
    - DEC-160 (check 15, if D2);
    - DEC-177 status (D5);
    - DEC-154 status (D4);
    - DEC-159 / DEC-166 / DEC-204 statuses ("6.14 horizon" → done at build time, Task 13).
  - [x] 1.2 Configuration specification: §4.1 ID 30 row; §6 check 15 and its rationale (D2); check 16 "lives in" wording (AC1).
  - [x] 1.3 PRD:
    - FR21 admissibility sentence (D4);
    - FR48 below-tail paragraph and FR58 (D1, D2);
    - FR19 (v) (D3);
    - FR3 DEC-177 owner note (D5);
    - FR9 and FR23: `C` removed (D6);
    - FR60 and FR10: a block at `S_new ≤ S_head − H` is Out-of-Snake-Chain-Window (AC5, D3); FR58's reclamation owner becomes 6.14;
    - a Provenance bullet;
    - FR-index digests FR21 and FR58.
  - [x] 1.4 Operating model: I-37, I-47 (D5), side branch → deleted (`:88`), "Active tail → dropped" (`:89`), §7.4 steps 7–8 (D3), §7.3 step 3.
  - [x] 1.5 Architecture: the `H` row `:581` and the release paragraph `:680`.
  - [x] 1.6 `epics.md`: Story 6.14 notes (D2–D5); Story 7.2 note: the pass must skip the DEC-178 credit at `s < a + H` (D5); the switch never reaches below `a + H` (D6); Story 6.4 note: ID 10's default becomes 40 (DEC-173); Story 7.3 note: ID 25's default becomes 1 (DEC-181); Story 9.6 notes that eviction must never remove a flagged block (AC3); Story 9.7: the switch-bound reclamation and DEC-161 move to 6.14 (D3), and 9.7 keeps DEC-188, DEC-193, D56 / O-013 and the DEC-167 residual.
- [x] **Task 2: Baseline.**
  - `cargo test --lib` and `cargo clippy --all-targets -- -D warnings` in `moonblokz-blockchain`, `moonblokz-configuration` (including `config-encoder`) and `moonblokz-vote`.
  - Record the counts (expected: 341 for blockchain).
  - Branch `story-6-14-verification-horizon` off `main` in each touched repo. No worktree.
- [x] **Task 3: Configuration (AC1).**
  - The parameter, the registry, the lists, checks 14–16, `BuildLimits::max_blocks`, the accessor, the docs and the encoder.
  - AC12.1 tests.
  - `cargo test` in the crate and in `tools/config-encoder`.
- [x] **Task 4: Blockchain wiring and test fixtures (AC2).**
  - `BUILD_LIMITS.max_blocks` and the `verification_horizon()` helper, replacing the seam.
  - The fixture rebase (Dev Notes "Test fixtures"), in its own commit before the behaviour changes, with the suite green.
- [x] **Task 5: Horizon retention (AC3, D1, D3).**
  - The new `advance_snake_chain_tail`, the root walk, the removal of `BELOW_TAIL_RETENTION`, the docs.
  - AC12.3 tests.
- [x] **Task 6: Matured switching and the `C` removal (AC4, D6).**
  - `in_place_switch_allowed` root and `S_tail` conjunct, `releases_will_succeed`, the commit's deferred horizon releases.
  - AC12.4 tests.
- [x] **Task 7: FR58 reclamation and intake discard (AC5, D3).** The sweep at the three call sites, the fragment criterion, the intake test; AC12.3 reclamation and AC12.5 tests.
- [x] **Task 8: Ready entry and restart (AC6).** AC12.6 tests; record the residual.
- [x] **Task 9: FR2 `W + H` (AC7).** AC12.7 tests.
- [x] **Task 10: FR3 pass binding (AC9).** The new `ValidationReason`; AC12.8 tests.
- [x] **Task 11: DEC-177 vote seeding (AC8, D5).** Vote-seeded gating, the seed at `a + H`, AC12.9.
- [x] **Task 12: Admissibility docs (AC10); replay test (AC11, AC12.10); negative checks (AC12.11).**
- [x] **Task 13: Gates and KB built status.**
  - **Gates:** `cargo test --lib` and clippy in every touched crate; `cargo fmt --check`; `cargo +nightly miri test init_` in `moonblokz-blockchain` (the constructor touches no new field, but run it); the dependency gate unchanged.
  - **Stack:** re-measure the `receive_block` peak after AC3/AC4 (thumbv6m, method per the stack-measurement memory); the root walk adds locals only.
  - **KB built status:** operating model rows `:81`, `:83`, `:89`, I-30, I-37, I-47, §7.4 step 7; deferred-work; sprint-status.
  - **PRs:** draft PRs per repo.

### Review Findings

Code review 2026-11-09 (Fable 5.1: Blind Hunter, Edge Case Hunter, Acceptance Auditor; production diff for all three, test diff for the Auditor).

- [x] [Review][Decision] (resolved 1a: kept as specified) Check 15/16 error names `verification_horizon` even when the content omits `H` — a content declaring only `W ≤ 50` is refused with `BoundViolation(30)` (via the default `H = 50`); AC1 and spec §6 specify `BoundViolation(30)`. Options: keep (the actionable fix is to declare `H`), or name `ACTIVE_CHAIN_LENGTH` when `H` is absent.
- [x] [Review][Decision] (resolved 2a: strengthened, AC12.4 reworded) D6 ground truth is a direct window-anchored join, not a genesis validator — `a_switch_undoes_a_vote_seed_as_identity` compares the switched joiner with a node that joined the new chain directly, on two nodes' balances and votes; AC12.4 asked for a genesis-validating node G, every node's balances, keys, votes, UTXO bits and seed pointers, and a forged-snapshot twin.
- [x] [Review][Defer] (resolved 3a: deferred to Story 9.5 — needs 9.5's matured-chain carry-forward fixtures) AC12.4 "a UTXO reference into the horizon resolves and its bit is restored by a failed switch" is not tested — needs a horizon block with an output spent by an undone block, on a matured chain.
- [x] [Review][Patch] Young genesis chain: a dead fragment (missing parent at seq 0) is no longer reclaimed while `S_head + 1 < H` — regression vs 9.1's `t ≤ S_tail + 1`; use `t ≤ max(S_head + 1 − H, S_tail + 1)` and drop the early return [moonblokz-blockchain/src/api.rs `reclaim_out_of_bound`]
- [x] [Review][Patch] Commit-site and Ready-entry fork sweeps have no test (AC12.3): a switch to a longer branch deleting the demoted branch; a deep fork reclaimed at a window-anchored Ready entry [api.rs tests]
- [x] [Review][Patch] AC12.2 `H` wiring test missing: the same fork refused at `H = 1`, admitted at `H = 2` [api.rs tests]
- [x] [Review][Patch] AC12.8: assert the FR5 outcome through the acquisition (only the offender and its descendants deleted, Ready on the prefix) [api.rs `fr3_pass_evaluates_the_binding_inside_the_segment`]
- [x] [Review][Patch] AC12.6: the restarted node's projections against a fresh node fed the same slots [api.rs `the_horizon_holds_only_the_active_path`]
- [x] [Review][Patch] AC12.3: assert a horizon block keeps its available-UTXO bits [api.rs tests]
- [x] [Review][Patch] AC12.11: run the specified "non-identity undo of a seed entry" mutation (substituted by the `C` argument) [api.rs undo path]
- [x] [Review][Patch] Intake: `s_new < s_tail` is never decisive (young chains have `S_tail = 0`; matured ones `S_tail ≤ S_head − H`) — drop it [moonblokz-blockchain/src/intake.rs `snake_chain_window_verdict`]
- [x] [Review][Patch] `Projection::COMPLETE.first_segment_registration` should be the `u32::MAX` sentinel [api.rs]
- [x] [Review][Patch] Typo "Every Every bound" [moonblokz-configuration/src/lib.rs `bounded` doc]
- [x] [Review][Patch] `ACTIVE_CHAIN_LENGTH => declared >= 1` comment: the effective minimum is `W ≥ 2` through check 15 [moonblokz-configuration/src/lib.rs `check_bound`]
- [x] [Review][Patch] Stale docs: `SwitchOutcome::NotAdmitted` names the completeness horizon; `restore_original` "(the stop releases the excess)"; Tier-2 doc "within `W`" vs `≥ s − W` [api.rs]
- [x] [Review][Patch] Spec text: AC5's Ready-entry sweep runs before the trim (as built, deliberately), the commit sweep range is `[S_head_old − H, S_head_new − H − 1]`, AC12.4's "refused at `A = S_head − H − 1`" is unreachable through the API (intake refuses it; unit-tested); `epics.md` 6.14 AC1/AC2 still say `H ≤ W` and forks at the horizon leave [story file, epics.md]

Dismissed (8): the horizon release frees an unchecked root (invariant verified on every path by the Edge Case Hunter); head-extension reclamation ordering (the head is set first); `tail_successor` filtering (it filters on the flag); the vote-seed pointer (moved at the commit, verified); fixtures declaring only `W` (all updated, suite green); `classify_tail_drop` error mapping (its only error is an empty slot); the "quadratic" trim (each root walk is at most `H + 1` steps); the literal-default assertion covering ID 5 (intended).

## What does not exist (do not assume it)

- **No ID 30 in the configuration crate,** no `BuildLimits::max_blocks`, and no checks 14–16. The registry ends at ID 29 (`lib.rs:426`).
- **No horizon.** `R = 0` is a const-asserted constant (`snake_chain.rs:29-33`). The tail is always the root, and three places rely on it: `advance_snake_chain_tail` `:5670-5674`, `releases_will_succeed` `:4836-4839`, and `establish_snake_chain_window` `:5552-5559`.
- **No separate vote-seeded state:** `is_seeded` (`node_info.rs:140`) covers balance, key and vote together, and the vote engine has no seeded state.
- **No DEC-178 liveness credit** (Story 7.2).
- **No FR3-pass binding:** `tail_drop_binding` is called only from `judge_head_extension` (`:4387`), which is also the 6.3 replay's path.
- **No `ValidationReason` for a skipped replay** (enum `:516`).
- **No FR57 eviction** (9.6), no DEC-188 ordering (9.7), and no reclamation keyed on `S_head − H`: the only reclamation today is DEC-125 (forks at the dropped tail) and DEC-126 (fragments at `≤ S_tail`).
- **No FR64 sink:** placeholder comments only.
- **No `moonblokz-node` or simulator `BuildLimits` construction.** The sites are:
  - `moonblokz-blockchain/src/api.rs:957`;
  - the configuration doctest `lib.rs:116`;
  - configuration `tests.rs:41` (`TEST_LIMITS`, `max_blocks: 600`, or the absent-default cases fail) and its local literals `:819`, `:906`, `:929` (the `..TEST_LIMITS` ones compile unchanged);
  - `config-encoder` `lib.rs:57`.

## Dev Notes

### Existing code to reuse (`main` = `fb4168b`)

- **Window and release:**
  - `advance_snake_chain_tail` `:5661`, `establish_snake_chain_window` `:5551`, `window_tail_sequence` `:5498`, `promote_candidate_active` `:5458`, `reclaim_stale_fragments` `:5605`;
  - `classify_tail_drop` / `tail_drop_binding` `snake_chain.rs:72`, `:110`.
- **Switch:**
  - `switch_toward` `:4739`, `in_place_switch_allowed` `:4863`, `releases_will_succeed` `:4826`, `common_ancestor` `:4849`;
  - `commit_switch` `:5111`, `restore_original` `:5144`, `tail_successor` `:4422`;
  - `reconciliation::switch_admitted`.
- **FR2 / FR3:**
  - `evaluate_stopping_condition` `:1547`, `drive_dominant_chain_acquisition` `:2543`, adopt retry `:2701-2734`;
  - `run_processing_pass` `:3148` (backward mark `:3172-3192`, `genesis_anchored` `:3299`, forward loop `:3369-3386`, `C` `:3395-3401`, removed by D6);
  - `Projection` `:602`, `active_chain_length` `:6413`.
- **Intake:** `intake.rs:49-61`, `:161-180` (FR60 `BelowTail`); `tier1_admit` `api.rs:2189-2338`.
- **Restart:** `initialize_from_storage` `:1649`; the rebuild `:1876-2003`; `reenter_collecting` `:4685`.
- **Configuration:** `accept_content` `lib.rs:1430`, `check_bound` `:1590`, `check_build_limit` `:1652`, the fee-pair pattern `:1479-1542`, the accessors `:1004-1213`.

### Test fixtures (the AC1 checks reject most of today's test configurations)

- **Every test alias has `MAX_BLOCKS = 16`:** `TestChain` `:7571`, `W4Chain` `:8329`, `FailingReadChain` `:12890`, `Chain16` `:13213`, the `new_chain` type `:6889`, the inline `Blockchain<_,_,_,16,16,16,4,16>` at `:6932`, `:7000`, `:7444`, `:11612`, `:11789`, and `intake.rs:240`.
- **What the checks then reject:** with `TEST_W = 16` no `H` satisfies `16 + 2H ≤ 16`, and with the default `H = 50` check 15 fails for every test window (16, 8, 4, 2, 1).
- **Durable storage, not `MAX_BLOCKS`, is the binding limit.** Every test chain uses `MemoryBackend<{ 8 * MAX_BLOCK_SIZE + 8000 }>` (`api.rs:6840`, `:8331`, `intake.rs:242`). After the 3 × 2161 B control plane that leaves **8 block slots** (`:16924`: "the test backend's eight slots").
  - Raising `MAX_BLOCKS` only satisfies check 16. It adds no room to store blocks.
  - Every horizon fixture must fit `W + H` retained blocks plus its fork blocks into 8 slots:
    - **W4 harness with `H = 1`:** 5 blocks retained. An admitted switch at `A = S_head − H` needs a fork tip at or above `S_head` (FR21 admissibility): 1 fork block, 6 slots. A refused switch at `A = S_head − H − 1` needs 2 fork blocks, 7 slots. A `W + H + k` segment fits with `k ≤ 3`.
  - Otherwise, enlarge the test backend: slots ≥ `W + 2H` plus slack, at about 2.2 KB of inline test storage per slot. Record the choice in the completion notes.
- **Choke points:**
  1. **`window_config_builder(w)` (`:6622`).** Every builder flows through it (`locked_chain_config` `:6759`, the `*_genesis` helpers, the anchor blocks `:8638`, `:8644`).
     - It declares `H = min(w − 1, TEST_H)`. A per-harness override lets the W4 horizon fixtures use `H = 1`.
     - **`TEST_H` must cover the deepest existing switch.** The 6.3 tests switch at depths 1–2 (`:16340-16385`), and FR58's bound `A ≥ S_head − H` applies to genesis chains too, so `TEST_H ≥ 2`. Enumerate the deeper ones with a temporarily panicking gate, as 6.3 did.
     - A `W = 1` test config cannot be valid under D2; re-express those tests at `W = 2`.
  2. **Raw content constants:** `BASE_CONFIG_CONTENT` `:6596`, `OTHER_CONFIG_CONTENT` `:6608`, the inline content `:7522-7533`, and `intake.rs:253`, `:265`, `:628` (`W8_CONFIG_CONTENT`).
     - They must stay **byte-identical** to `window_config_builder(TEST_W).content()`, including the `H` entry and its order. `new_test_chain` is locked on `BASE_CONFIG_CONTENT` (`:10014`) while its blocks carry builder content.
  3. **The aliases.** Introduce one `const TEST_MAX_BLOCKS` ≥ `TEST_W + 2·TEST_H` (20 at `TEST_H = 2`). It exists only to pass check 16.
     - Follow the hard-coded 16s: `BlockTable<16>` closures `:16130`, `:16163`, `:16185`; `[_; 16]` arrays `:9567`, `:9585`, `:10623`, `:10638`, `:11467`, `:16230`; `0..16u32` scans `:11490`, `:11561`, `:14205`, `:16231`, `:16262`.
- **Every window-anchored join on exactly `W` blocks stops qualifying (AC7)**, not only the tests that encode `R = 0`.
  - Find the whole class with `grep -n 'config_anchor_block(100' src/api.rs` (17 sites) and the W4 helpers `w4_ready_on_segment` `:11858` and `valued_w4` `:14624`.
  - Examples:
    - `fr2_anchored_genesis_does_not_preempt_higher_branch` `:8483`;
    - `fr2_segment_naming_no_configuration_is_not_a_candidate` `:10266` (window at `:10310`);
    - `snake_fr60_window_is_live_in_ready` `:12253` (`:12270`);
    - the 6.1 FR21 value tests fed by `valued_w4`, whose window sums change;
    - `failed_new_tail_read_is_a_local_failure` `:14766` (`:14796`).
  - Each is extended to `W + H` blocks, with the reason in the completion notes.
- **`assert_same_state`** (`:13334`):
  - It is typed to `Chain16<S>`, and it compares `node_info`, `vote_engine` and `blocks` including the verified bit. Generalize it over the W4 alias, and add a verified-bit-masked variant for AC11.
  - **A restart is not equal to the live node.** It re-runs FR3 from a different anchor, so floor seeding, `SEED_SOURCE_RELEASED` versus an in-segment source, the verified marks may legitimately differ. FR59 equivalence is against a **fresh node fed the same retained slots** (`initialize_from_storage` step 4).
- **Tests:** keep `TEST_W == snake` asserts (`:8138`, `:8213`) and the `W = 17` / absent-`W` rejections (`:8217`, `:8221`) valid.
- **Do the rebase first,** in its own commit, before the behaviour changes, so that later failures are behavioural.

### Pitfalls the Epic 5 and 6 reviews kept finding

- **The flag versus the window.** After D1 the flag no longer means "in the window": any new code that needs `[S_tail, S_head]` uses sequences or `ancestor_at`, not the flag. Epic 10 queries must too; add that note to the `queries.rs` stub doc.
- **Index hygiene.** `snake_chain_tail_idx` stays the window tail. The root is derived, so nothing names a freed root slot. Keep the tentative-provenance check at the horizon release.
- **Local I/O counted as evidence.** An unreadable dropped block in the pass (AC9) is local; so is an unreadable horizon block at the release classification.
- **`debug_assert!` as the only guard.** The window advance's "flagged, not the head" and the release's "unique flagged child" are runtime checks, as today.
- **Vacuous tests.** Assert explicit roots, tails and slot occupancy. A test that "switches" must show the new head by hash and the replayed binding by a negative twin.
- **Doc overclaims and stale line references,** especially "the tail is the root" and "R = 0", in `api.rs`, `snake_chain.rs`, `branch_value.rs`, `chain_heads.rs` and `reconciliation.rs`. Also:
  - `tier2_check`'s doc (`:4290-4294`, "one below `S_tail` is trusted pre-window history"): only references below the root stay trusted;
  - the adopt-retry comment (`:2723-2727`, "a larger `W`"): it becomes `W + H`.
- **Index the pass's dropped block with `marked.get(i + W)`**, or check `i + W < count`. A wrong `W` read must not index past the marked set (AC9).

### Memory and binary size (system-constraints §0)

- **Static RAM:** −4 B in the blockchain (D6 removes `complete_from_sequence`); D1 adds no field. D5 (A) adds two `u32` fields to the pass-local `Projection` (D6 may remove `last_floor_seed`): stack only, during the pass. `BuildLimits` grows by 2 B, as a constant.
- **The block table** gives up `H` slots of headroom to the horizon. That is a fixed array, not RAM growth, and check 16 sizes it.
- **Code:** one root walk, the reorganized release, one comparison in intake, one binding call in the pass, one two-parameter acceptance function.

### Knowledge-base scope (rows to update at build time, Task 13)

- **Operating model:**
  - `:81` and `:83` (Connected ↔ Active "switches once 6.14 retains the horizon");
  - `:87` (9.6 never evicts the horizon — wording only);
  - `:89` "Active tail → dropped";
  - `:141` I-47 (6.14 part);
  - `:167` I-30 (the FR3-pass part);
  - `:179` I-37;
  - `:257` §7.3 step 3;
  - `:277` §7.4 step 7;
  - `:278` step 8 (horizon part).
- **Architecture:** `:581`, `:680`.
- **Risk register:** AR-018 → closed (6.14 built); AR-022 (DEC-177 built; DEC-178 still 7.2).
- **Decision register statuses:** DEC-159, DEC-160, DEC-166, DEC-177, DEC-204.

### Divergences found (report, do not resolve silently)

- **Configuration defaults, crate vs specification.** None of these is 6.14's work. Task 1 records the owners in `epics.md` (6.4, 7.3 notes) and `deferred-work.md`.

  | ID | Crate | Spec | Owner |
  |---|---|---|---|
  | 1 | 60 000 | 900 000 (DEC-186) | 8.5 |
  | 2 | 30 000 | 240 000 | 8.5 |
  | 5 | `max_aggregated_signatures` | `mining_reward` | 6.4 retires, 7.2 registers |
  | 7 | 5 | 50 (DEC-176) | 7.2 |
  | 10 | default 3, computable, clamp | default 40, literal-only (DEC-173) | 6.4 (literal-only and the default 40; assigned by the Project Lead, 2026-11-09) |
  | 25 | 0 | 1 (DEC-181) | 7.3 (assigned by the Project Lead, 2026-11-09) |
  | 31 | missing | `grace_period_step_ms` | 8.5 |

- **`epics.md` AC2 vs D3:** forks are deleted when their fork point crosses `S_head − H` (before the window drop), not at the horizon leave; Story 9.7's reclamation ACs move here.
- **`epics.md` AC1 / spec check 15 vs D2:** `H ≤ W` becomes `H < W`.
- **9.1 Ratified Decision 4** ("FR48's binding governs head extensions, not adoption") is superseded by DEC-204 for blocks whose dropped block lies in the segment (AC9). The doc at `api.rs:5512-5520` still says it.
- **Spec §6 check 16 "lives in `check_build_limit`"** vs the two-parameter function (AC1).
- **6.3 code comments** cite "Story 9.7" for the horizon in several places (`snake_chain.rs:27-32`, `branch_value.rs:64-66`). The owner is 6.14 since DEC-204.
- **AR-018 text** says "until Story 9.7 retained the verification horizon"; the owner is 6.14.

### Out of scope

- **Story 9.7:** the DEC-188 `chain_heads` eviction order, the DEC-193 retry, D56 / O-013. The DEC-167 joiner residual is gone (D6).
- **Story 9.6:** FR57 eviction.
- **Story 7.2:** DEC-178, and the pass's credit handling at `s < a + H`.
- **Story 10.1:** DEC-182's FR40 `final` flag.
- **Story 8.5:** ID 31.
- **O-027** (chain-info horizon reads): no consumer.

### Project Structure Notes

- `moonblokz-configuration/src/lib.rs`, `src/tests.rs`, `tools/config-encoder/src/lib.rs`.
- `moonblokz-blockchain/src/api.rs` (wiring, retention, switch, FR2, FR3, fixtures), `intake.rs` (AC5 and fixtures), `snake_chain.rs`, `reconciliation.rs`, `branch_value.rs` and `chain_heads.rs` (docs), `queries.rs` (doc note).
- `moonblokz-vote`: no change expected. The vote gating is the `is_seeded` closure the blockchain passes to `check_header` (`api.rs:3629-3631`); `seed_from_balance_block` is reused.
- `moonblokz-chain-types`: no change.
- KB in `moonblokz-info`, own PRs (ratification in Task 1, built status in Task 13).
- Path-deps propagate the configuration change to the blockchain immediately. Land the configuration PR first, or stack them.

### References

- `_bmad-output/planning-artifacts/epics.md`: Epic 6 header `:1035-1073`; Story 6.14 `:1695-1733`; Story 9.7 `:2439-2478`; Story 7.2; Story 9.6.
- `moonblokz-info/moonblokz-blockchain-prd.md`: FR2 `:151`, FR3 `:152`, FR21 `:183-187`, FR48 `:234`, FR58 `:250`, FR60 `:254`; the retained-ancestry paragraph `:197`; DEC-204 Provenance `:13`.
- `moonblokz-info/moonblokz-configuration-specification.md`: §4.1 `:128-158`, §4.5 `:206-238`, §6 `:349-400`, §12 `:827-836`.
- `moonblokz-info/moonblokz-decision-register.md`: DEC-125, DEC-126, DEC-139, DEC-154, DEC-158..161, DEC-166..168, DEC-177, DEC-178, DEC-188, DEC-193, DEC-204, DEC-205.
- `moonblokz-info/moonblokz-algorithmic-risk-register.md`: AR-014, AR-016, AR-018 (and its detail note `:200`), AR-022.
- `moonblokz-info/moonblokz-blockchain-operating-model.md`: the rows listed in the KB scope above.
- `moonblokz-info/moonblokz-blockchain-architecture.md`: `:581`, `:680`.
- `moonblokz-info/moonblokz-system-constraints.md`: §0, §0.1.
- `_bmad-output/implementation-artifacts/`:
  - `6-3-…md` (AC1, D1, D2, the DEC-204 note, the DEC-205 amendment);
  - `9-1-…md` (AC3, Ratified Decision 4);
  - `6-2-…md` (D3);
  - `6-1-…md` (D5, the window value);
  - `deferred-work.md` (create-story 6.3, `:509`, `:515`, `:518`; 6.3 implementation items 6, `:526-527`; 6.3 review `:535`).

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), with general-purpose subagents for the KB changes (Task 1, Task 13 KB part).

### Debug Log References

- Baseline (Task 2): blockchain `cargo test --lib` 341 passed (~7 min, debug); configuration 64 + 1 doctest; config-encoder 24; vote 58; clippy 0 warnings everywhere.
- `fr28_two_stage_scoring_end_to_end` broke on the new configuration content: every block hash moved, and the tie case's deviation hash fell where none of 330 signed candidates ordered the other way (618 s). Rebuilt with two small pools (84 s).
- After D6 (no `C`), a hash-tied fake fork on a window-anchored W4 chain is now *attempted* and deleted by the replay (its pre-window actor #7 is unseeded in a complete projection). The 9.1 mechanics tests therefore admit forks through `tier1_admit` (`admit_fork`), without the FR22 comparison.
- `w4_ready_on_segment(104)` built an invalid chain once AC9 landed (#104 dropped the chain-config #100 without replaying it): #104 is now a chain-config replay.

### Completion Notes List

- **Configuration (AC1):** ID 30, `BuildLimits::max_blocks`, checks 14 (in `check_bound`), 15 `H < W` and 16 `W + 2·H ≤ max_blocks` in the acceptance-only `check_window_horizon` on declared-or-default values, `BoundViolation(30)`; the literal-default assertion moved to the `PER_BUILD_LIMITED_IDS` loop; `limits_are_expressible` unchanged (documented); encoder name and reference capacity 600. A `W = 1` content is now refused (no legal `H`).
- **Wiring (AC2):** `BUILD_LIMITS.max_blocks = MAX_BLOCKS`; `verification_horizon()` reads the held configuration (the seam is gone).
- **Horizon (AC3, D1):** `advance_snake_chain_tail` only moves the tail; `release_beyond_horizon` frees the root while `S_tail − S_root > H`; `horizon_root()` is a walk (0 B). `BELOW_TAIL_RETENTION` removed. No fork deletion at the window drop or at the horizon leave.
- **Switch (AC4, D6):** `switch_admitted(ancestor, tail, root, head, W, H)`; `releases_will_succeed` checks the flagged tail; `complete_from_sequence`, the pass's `C` and `Projection::last_floor_seed` removed (−4 B). Undo preconditions were checked: none reads a seeded state; the D6 ground-truth test switches across a vote seed and equals a direct join.
- **Reclamation (AC5, D3):** `reclaim_out_of_bound(from)` — forks at active blocks `from ..= S_head − H − 1` and Stored fragments with `q ≤ S_head − H` — at every head extension, at the switch commit (from the old head's bound) and at Ready entry (from the root, before the trim). Intake `BelowBound`: `S_new < S_tail || S_new + H ≤ S_head`.
- **Ready entry / restart (AC6), FR2 (AC7):** the trim keeps `W + H`; FR2 requires `W + H` for a window-anchored segment.
- **Vote seeding (AC8, D5 Option A):** `Projection` gains `vote_seed_from` and `first_segment_registration` (pass-local); `vote_seeded()` gates the creator/victim header checks and the D9 vote compare; the first entry at or after `a + H` seeds the vote.
- **FR3 binding (AC9):** before the per-block step, `marked.get(i + W)` (only when `i + W < count`) is classified and bound; `TailDropUnpreserved` is evidence, an empty slot local.
- **Admissibility (AC10):** unchanged; docs only.
- **Tests:** 347 blockchain tests (debug) — 6 new (`fr3_pass_evaluates_the_binding_inside_the_segment`, `fr3_pass_seeds_a_window_anchored_vote_at_a_plus_h`, `ready_intake_refuses_blocks_outside_the_switch_bound`, `the_horizon_holds_only_the_active_path`, `a_switch_undoes_a_vote_seed_as_identity`, `horizon_switch_and_release_are_replay_deterministic`); configuration 65 + 1 doctest (new `verification_horizon_is_bounded_by_the_window_and_the_block_storage`); encoder 24; vote 58.
- **Fixture rebase:** `TEST_H = 7` on the `TEST_W` harnesses (their 8-slot backend never holds a head above #7, so the bound never binds there) and `TEST_MAX_BLOCKS = 30`; smaller windows declare `H = 1`; `new_w4_chain_h` / `w4_config_anchor_block_h` / `valued_w4_h` give `H = 2` where a fork deeper than the head's parent must stay in bound. W4 window-anchored fixtures gained the horizon block #99 (`w4_horizon_block`), so every window assertion `100..=103` is unchanged. Rebased with reasons: the 9.1 window tests (horizon instead of release; forks inside the bound; seed pointer kept until the horizon leave; the advance refuses a tail off the active path), `fr2_*` length tests (`W + H`), `fr9_*` / `fr3_preload_*` (a #99 below the balance base; `fr9_lock_time_*` uses a one-entry balance block within the 200 B limit), `fr22_admissibility_follows_the_w4_window` (`H = 2`; the in-bound branch is now attempted and deleted), `fr23_no_switch_once_the_tail_has_advanced` → `fr23_replay_binds_against_the_horizon` (meaning flipped: the replay binds against #0 in the horizon), `side_reference_below_the_tail_within_w_is_trusted` → `side_reference_into_the_horizon_is_resolved`, `tail_advance_subtracts_the_new_tail_everywhere` (`H = 2`, fork at #102), `driver_deletes_*` (W4 part inside the bound), `snake_genesis_at_w_one_*` (now refused), `fr8_lock_is_arrival_order_independent` (content count 2), `fr28_two_stage_scoring_end_to_end` (pools), the constructor field tests and `assert_same_projection` (no `C`), `reconciliation.rs` unit test.
- **Negative checks (AC12.11)**, each made its tests fail: M1 release at the window drop (`H = 0` in the release); M2 the tail passed as root; M3 the AC9 binding skipped; M4 the intake discard dropped; M5 the fork sweep one block late; M6 DEC-161's untightened fragment criterion; M7 `W` instead of `W + H` in FR2; M8 the vote seeded at the floor (no `a + H`). The D6 ground-truth test is the negative check for `C`: with `A ≥ C` it would be refused (C = #102, A = #101).
- **Footprint (tools/footprint, vs `main`):** flash +1.3 KiB; static RAM 0; stack peaks unchanged — `receive_block` 11.7 KiB, `initialize_from_storage` 15.5 KiB, `process_genesis` 18.8 KiB, `on_tick` 1.0 KiB.
- **Recorded, not done:** the unreadable-dropped-slot case of the pass binding has no pass-level test (classification unit test only); `assert_same_state` was not generalized — the restart and replay tests assert window, root, horizon and the projections explicitly instead.

### File List

- `moonblokz-configuration/src/lib.rs`, `src/tests.rs`, `tools/config-encoder/src/lib.rs`
- `moonblokz-blockchain/src/api.rs`, `src/intake.rs`, `src/reconciliation.rs`, `src/snake_chain.rs`, `src/branch_value.rs`, `src/chain_heads.rs`, `src/queries.rs`
- `moonblokz-vote/src/lib.rs` (doc)
- `moonblokz-info`: decision register, configuration specification, blockchain PRD and FR index, operating model, architecture, algorithmic risk register, algorithm summary, glossary and related docs (PR #68: ratification and built status, `6cbedb9`)
- `_bmad-output/planning-artifacts/epics.md`
- `_bmad-output/implementation-artifacts/deferred-work.md`, `sprint-status.yaml`, this story file

## Change Log

- 2026-11-09: Code review (Fable 5.1: Blind Hunter, Edge Case Hunter, Acceptance Auditor). 3 decisions (1a kept `BoundViolation(30)`; 2a D6 ground truth strengthened and AC12.4 reworded; 3a the horizon UTXO-bit test deferred to 9.5), 13 patches applied (moonblokz-blockchain `eb02021`, moonblokz-configuration `2630d96`; story AC5 / AC12.4 and `epics.md` 6.14 text), 8 dismissed. One real regression fixed: a young genesis chain's dead fragment below the tail is reclaimed again. A ninth mutation (non-identity undo of a seed entry) fails the D6 test. 351 blockchain tests, clippy clean. Status → done.
- 2026-11-09: Gates: blockchain 347 tests, configuration 65 + 1, encoder 24, vote 58; clippy, `cargo fmt --check` and Miri `init_` (6) clean. Draft PRs: moonblokz-configuration #5 (merge first), moonblokz-blockchain #31, moonblokz-vote #6, moonblokz-info #68 (ratification + built status). Open KB notes from the built-status pass: the 6.2 non-trigger test's tail-advance half (dropped in 6.3) is still not restored; a create-story 6.3 deferred item (owner 9.3) still names the withdrawn `C`; architecture §7.1's RAM table omits `active_branch_value` (pre-existing). Status → review.
- 2026-11-09: Implemented (dev-story). Configuration ID 30 and checks 14–16; horizon retention, FR58 reclamation below `S_head − H` and the intake bound; the switch gate on the horizon root; `W + H` readiness; the FR3-pass binding; DEC-177 vote seeding; `C` removed. 347 blockchain tests, 8 negative checks, footprint +1.3 KiB flash. Branches `story-6-14-verification-horizon` (configuration, blockchain, vote); KB PR #68.
- 2026-11-09: D6 raised and ratified by the Project Lead: `C` (DEC-167) is withdrawn, because a balance entry is a snapshot (identity undo) and the states below it are determined by the exact inverses. AC4 removes `complete_from_sequence` and the gate conjunct, AC8 drops the vote-seed `C`, and AC12.4 gains the genesis-validator ground-truth test. The joiner residual and the D5 cost disappear.
- 2026-11-09: The Project Lead assigned the unowned configuration defaults: ID 10 = 40 (DEC-173) to Story 6.4, ID 25 = 1 (DEC-181) to Story 7.3 (Task 1.6).
- 2026-11-09: D5 ratified as Option A by the Project Lead: DEC-177's vote seeding is built here with the coarse `C`. AC8 and Task 11 are now unconditional; the joiner residual goes to deferred-work; 7.2 keeps DEC-178 and the pass's credit skip.
- 2026-11-09: The Project Lead tightened D3: DEC-161's fragment criterion becomes `q ≤ S_head − H`, because a missing parent is never the retained active block. D4 ratified (admissibility unchanged; FR21 wording only).
- 2026-11-09: D3 ratified in the Project Lead's form: FR58's reclamation below `S_head − H` (forks and DEC-161 fragments), pulled from 9.7, with the O(1) intake discard `S_new ≤ S_head − H`. AC3 steps 2 and 4 and AC5 were rewritten; AC12, the Tasks and the scope notes follow. The DEC-161 one-block tightening is flagged, not applied.
- 2026-11-09: D2 ratified by the Project Lead as option (c): check 15 is `H < W`.
- 2026-11-09: D1 ratified by the Project Lead. Following the Project Lead's observation that no other block can lie in the horizon, the horizon-leave fork deletion was dropped as unreachable (AC3 step 3, D3), and AC12.3 gained the invariant test.
- 2026-11-08: Checklist validation by a fresh-context validator; about 70 references checked against the baselines. D1, D2 / AC5, AC4 and the AC9 indexing were confirmed. Applied:
  - the test backend's 8 storage slots are the binding limit: W4 horizon fixtures use `H = 1`, `TEST_H ≥ 2` covers the existing switch depths, and `TEST_MAX_BLOCKS` only passes check 16;
  - the `W + H` rebase class (17 window-anchored anchor sites, the W4 helpers);
  - the AC5 discard is an FR60 / FR10 amendment (Task 1.3), with an O(1) form;
  - the `assert_same_state` limits and the restart comparison against a fresh node;
  - the corrected `releases_will_succeed` range, the UTXO bound `≥ s − W`, the stale-doc items, the `BuildLimits` sites, the `marked.get` guard, the AC12.3 fixture wording and the D5 W4 example.
- 2026-11-08: Story created (create-story). D1–D5 proposed for Project Lead ratification (proposed DEC-206..210); status → ready-for-dev. Research covered the configuration crate and test fallout, the FR2 / FR3 code map with the DEC-177 `C` analysis, and the audit of the code that assumes the tail is the root. Ultimate context engine analysis completed - comprehensive developer guide created.
