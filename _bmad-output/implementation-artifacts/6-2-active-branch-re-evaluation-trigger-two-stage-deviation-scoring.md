# Story 6.2: Active-Branch Re-evaluation Trigger & the Two-Stage Deviation Scoring (FR22, FR28, FR21 admissibility, FR9 Tier 3 I-09)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **Before dev-story: merge moonblokz-info draft PR #37 (Task 1, the decisions in the KB).** D1–D7 were ratified by the Project Lead on 2026-10-20.
>
> **Read "Decisions" and "What does not exist" before starting.** Decisions D1–D7 are **RATIFIED** (Project Lead, 2026-10-20; D4–D6 in the form the Project Lead revised them). They land in the KB ahead of development (Task 1), as Stories 6.0 and 6.1 did. The ACs are written to the ratified decisions. This file reconciles `epics.md` Story 6.2 (`:1174-1209`, including its 2026-10-09 reconciliation notes and the 2026-10-20 note from 6.1) against the PRD and the source. Where they differ, this file wins.
>
> **Baseline:** `moonblokz-blockchain` `main` = `3a30b7d` (after the Story 6.1 merge #28). Measured 2026-10-20: `cargo test --lib` **309 passed**, clippy 0 warnings. Line numbers below are for this commit. The 6.1 story file's line numbers are stale, because `api.rs` has since grown to 14 218 lines.

## Story

As a blockchain-module developer,
I want a non-active branch to be compared with the active branch exactly when its value can have risen, and to call a chain switch only when it wins and is operationally admissible, with every active-chain block's vote header fields verified so that an approval-less deviation block can never outscore the normal block it replaces,
so that chain switches (Story 6.3) are triggered precisely and cheaply, and the FR28 two-stage scoring rests on validated values rather than on a PRD assertion.

## Acceptance Criteria

**AC1 — Trigger sites: the event hands the affected head to its caller (D1).**
- A trigger is one of the three places where a non-active head gets a new FR21 value in Ready. Each site already knows the head when the event happens (system-constraints §0.1, "event-time information before new state"):
  1. **FR22 (i), extension or fork on a side branch:** `connect_judged_side_block` (`api.rs:4429-4449`), at the point after `set_branch_value` (`:4448`). It covers both EXTEND (`bv(parent) + v`) and FORK (walk). On the early return at `:4436-4439` (an orphan merged the block's entry away), it is not a trigger; the surviving orphan head reaches trigger 2 in the same admission.
  2. **FR22 (ii), Stored → Connected:** the success arm of `connect_side_branches` (`:4289-4296`, the value set at `:4295`).
  3. **FR21 (v) retarget:** the failure arm of `connect_side_branches` (`:4313`). It creates a newly valued Connected entry. That is covered by FR22's first sentence ("or creates a new Connected/Active chain_heads entry").
- Each site hands its head index up to its caller in the same call. Nothing is stored (no field, no flag, no persisted bit).
  - `connect_judged_side_block` returns whether it valued its block as a head. `tier1_admit` already returns `idx`, which is the trigger-1 head.
  - **Missing hop.** `tier1_admit` is called by `classify_block` (`intake.rs:197`), which maps `Ok(_)` to `AcceptedSilently`, so `receive_block` never sees the head today. Carry a crate-internal "trigger head" out of `classify_block` to `receive_block`. The public `ReceiveBlockOutcome` does not change.
  - Do **not** change `tier1_admit`'s signature: it has about 104 call sites, mostly tests. Wrap it or extend its private return type.
  - `connect_side_branches` returns the **driver's best**: among the heads it valued in this call (success arm and D8 retarget, across the scan restarts after a deletion), the highest-ranked **admissible** one (AC3), by `Rank` (two-phase, AC2). Filter by admissibility **before** choosing. Otherwise an inadmissible top head would hide an admissible runner-up that beats the active branch. The driver runs after the continuation, so the window is final when it decides, and nothing later in the admission changes these heads' relative order. Heads left pending by a local failure are not candidates.
  - The **judged head** is the block `tier1_admit` judged before its write (DEC-145: its parent is Connected or Active, not the active head), passed Tier 2, persisted and set Connected, **and** still named by a `chain_heads` entry after `on_block_admitted`, valued by EXTEND or by the FORK walk.
    - It is no candidate if an orphan merged its entry away; the surviving orphan head is then pending and becomes a driver candidate in the same admission.
    - It is no candidate if the FORK walk failed locally (the block stays Stored, and the driver retries it).
    - Its admissibility is checked at the end, because the continuation runs after it.
- The comparison (AC2) runs **once, at the end of the Ready admission**, after `drive_forward_extension` (`:2371-2373`) and `connect_side_branches` (`:2378-2380`). It never runs inside the admission, the continuation or the driver loop: a switch (6.3) rewrites `chain_heads` and the active chain under them. The continuation can raise `active_branch_value` and advance the tail between the sites and the comparison, so ranks are taken at the end. Before comparing, re-check that each candidate still names a Connected entry: a tail advance in the same admission deletes forks at the released block (DEC-125).
- The candidates are at most two: the judged head from `tier1_admit` and the driver's best. The higher-ranked admissible one is compared with the active branch. This gives one deterministic winner when several heads change in one admission.
- The Ready-entry driver runs count as trigger sites, because every head they value is a Stored → Connected transition (event (ii)):
  - the FR3 promotion in `receive_block` (`:2378-2380` on the entering admission);
  - restart step 6 (`:1690-1693`).
  The FR3 pick is FR2's (hash-only tie-break, config-bearing preference, DEC-021 lineage), not FR21's, so a side branch valued at Ready entry can outrank it.

**AC2 — The comparison (FR22, FR21 rank; D3, D4).**
- The affected head wins iff it is **operationally admissible** (AC3) **and** `Rank(affected).outranks(Rank(active))`, using `branch_value::Rank` (`branch_value.rs:38-47`, built by 6.1 / DEC-150).
  - `Rank(affected)`: `value` = `chain_heads.branch_value_of(head)` (valid because the head is Connected, DEC-144); `len` and `hash` from its `BlockEntry`.
  - `Rank(active)`: `value` = `active_branch_value`, never an entry (DEC-144); `len` and `hash` from `blocks.get(active_chain_head_idx)`.
- **The FR21 rank is value → larger serialized tip size → lowest tip hash (big-endian), with no creator criterion** (D4). Every input is in RAM, so the comparison performs **no storage read** and has no local-failure mode.
- `Rank` loses its `creator` field (`branch_value.rs:38-43`), and `outranks` compares `(value, len, Reverse(hash))`. The same rank serves the 6.1 sibling choice (Task 5), so there is one FR21 order in the code.
- A win calls the switch seam (AC4) with the winning head. Otherwise the active branch stays.

**AC3 — Operational admissibility (FR21, DEC-150; D3).**
- `matured` ⟺ `S_head.seq + 1 − S_tail.seq ≥ W`, where `(S_tail, S_head)` comes from `active_snake_chain_window()` (`:4983`) and `W` from `active_chain_length()` (`:5496`, read at use; 5.11 rule).
  - No stored "has matured" flag. In Ready the window only grows to `W` and then stays there, because every extension past `W` advances the tail once (9.1 AC1). While not matured, `S_tail` is block #0 (9.1 AC2, the bootstrap growth phase).
- A Connected head `H` is admissible iff:
  - **matured:** `H.seq + 1 − S_tail.seq ≥ W`, i.e. its continuous tip-ending segment `[S_tail, H]` covers the window; or
  - **not matured:** always. Every Connected branch is then genesis-anchored and spans #0 to its tip, which is the FR21 bootstrap case.
- Why `[S_tail, H]` is the segment: a Connected head's connection point is at or above `S_tail` (forks at or below the released tail are deleted, DEC-125/126), and the active chain is retained down to `S_tail` (below-tail retention `R = 0`, `snake_chain.rs:29`). When 9.7 makes `R > 0`, it revisits this predicate (hand-off, Task 8).
- A child of the active head is always admissible. This needs no code here, because the continuation does not use the predicate (6.1 AC8).
- **Consequence to test:** once matured, a shorter side branch with a higher value is **not** admissible and does not switch. It becomes admissible, and is compared again, when its own extension reaches the window (trigger (i)).

**AC4 — The switch seam before 6.3 (D2).**
- `reconciliation.rs` (a skeleton today, `:1-15`) gains the one entry point 6.3 implements: `switch_toward(head)` (name final at dev). In this story its body does nothing except carry the FR64 placeholder for "active-branch change per FR22" (convention `intake.rs:163-165`). The FR64 event with common-ancestor identification is 6.3's / 11.2's.
- The comparison is a separate function that returns `Option<u32>`, the winning head; `receive_block` passes a `Some` to the seam. Unit-test the function directly. For end-to-end tests, the seam records its last target in a `#[cfg(test)]` field on `Blockchain`: zero cost in the firmware build, removed by 6.3 when the switch becomes observable through the active head. The in-place `init` constructor must write it too, or the Miri `init_` tests read it uninitialized. This is the only test-only state, and it is what lets AC10.13's first negative check fail.
- **Recorded interim behaviour:** until 6.3, a win is detected and dropped. Because FR22 is event-driven, a dropped win is not reconsidered until that head's next trigger event, or until a restart re-values every side head (restart step 6 is a trigger site, AC1). 6.3 makes the seam real; no 6.2 state carries a pending switch.

**AC5 — I-09: the vote header fields of every Tier-3-validated block are verified (FR6, FR9 Tier 3, FR37, FR45; D5).**
- The check goes in the shared per-block step (`derive_block` `:3278`), which is run by the FR3 pass, the 6.0 head extension, and later the 6.3 forward walk. It verifies the block's `consumed_votes`, `first_voted_node` and `consumed_votes_from_first_voted_node` (chain-types `block.rs:93-97`, view `:210-220`).
- **Placement:** at the end of `derive_block`, after the FR50 balance-block seeding (`:3370-3385`) and before `commit_block`'s `apply_block` (`:3459`). Until `apply_block` runs, the vote engine is in the **parent** state.
- **Authority condition** — when each rule applies. Note that `projection.complete` is `genesis_anchored` (`:3199-3200`), so it is false for the **whole** window-anchored FR3 pass, not only its pre-seed zone. Ready is always `COMPLETE` (`:611-616`).
  - Rules 1–2 (the creator's own value and the normal form): apply when `projection.complete || node_info.is_seeded(creator)`. Floor seeding seeds the vote together with the node, and a node registered inside the window correctly starts at 0.
  - Rule 3a (`first_voted_node == top_creator()`): only under `projection.complete`. In a window-anchored pass one balance block may list only some nodes, so the top is unknowable.
  - Rule 3b: when `u` is seeded (or `projection.complete`).
  - **Recorded residual:** a window-anchored joiner does not check the deviation's top identity for blocks it adopts by FR3. Its later Ready extensions are fully checked.
- **The FR37 step order is unchanged (D5):** (1) anti-capture interest to every node; (2) this block's vote credits; (3) creator reset, then for a deviation block the penalty on `u`. The reset still wipes any credit the block gave its own creator; that is an anti-capture element (AR-003, AR-012), so the order stays.
- **What changes is the header's snapshots.** Both are taken after step 1 and **before** step 2, so a block's own credits never enter them. `I(av)` below is step 1 applied to `av`, the parent-state value. The rules:
  1. **Creator value:** `consumed_votes == I(av_{p−1}(creator))`, the creator's post-interest, pre-credit value. This supersedes DEC-074's post-credit definition (FR37 / FR45 amended).
  2. **Normal block** (`first_voted_node == creator`): `consumed_votes_from_first_voted_node == 0` (FR45).
  3. **Deviation block** (`first_voted_node ≠ creator`):
     - (a) `first_voted_node == top_creator()` of the parent state. FR37: the top entry "at the moment the previous active-chain head was accepted".
     - (b) `consumed_votes_from_first_voted_node == I(av_{p−1}(u))`, `u`'s post-interest, pre-credit value. This is the same kind of snapshot as rule 1. Today the value is post-credit, so `apply_block`'s comparison at `moonblokz-vote/src/lib.rs:389-396` changes with it.
- **E6-8 holds by construction; there is no separate bound rule.** `u` is the creator-order top, so `av(u) ≥ av(x)` (FR38). `I` is strictly increasing (`undo_growth_value`'s premise), so `v(d) = I(av(x)) ≤ I(av(u)) = v(n)` for every normal block `n` that `u` could produce at this sequence:
  - The deviation's own credits cannot lift it (AR-005 resolved by design).
  - A forged value fails rule 1.
  - A tie occurs exactly when `av(x) = av(u)`, including the all-zero state. The FR21 tie-break decides it (size → hash, D4).
- **Genesis (FR54): no exemption and no change.**
  - Block #0: `consumed_votes = I(0) = 0`.
  - Its two credits for node 0 are wiped by node 0's reset (FR54 (i), unchanged), so block #1 also has `consumed_votes = I(0) = 0`.
  - Both hold as built. A test pins them.
- Each mismatch is **exact evidence** (`ProcessingError::Invalid`, never `Vote(NotParameterized)`). `is_evidence` (`:664-672`) must classify it as evidence. Add one `ValidationReason` variant, proposed `VoteHeaderMismatch`; the enum is at `:516` and has no vote variant today.
- The check lives in `moonblokz-vote`, next to `apply_block`, as one **read-only** method. It reads no payload: rules 1 and 3b are one interest step each, and rule 3a is the `top_creator()` scan (DEC-068), needed only for a deviation block. It uses the private `apply_growth_to_value`. One implementation, no copy in the blockchain crate.
- **`apply_block` and `undo_block` follow the new snapshots** (Task 3):
  - `apply_block`: the step order is unchanged. Its victim comparison (`:389-396`) compares `cvffvn` with `u`'s pre-credit value, or is dropped in favour of the I-09 check that already enforces it.
  - `undo_block`, exact and unambiguous given true headers:
    - **creator:** `av = I⁻¹(consumed_votes)`;
    - **`u`:** `av = I⁻¹(cvffvn)`.
    Neither gets a credit subtraction: the snapshot precedes the credits, and the reset or penalty wiped them. Every other node is unchanged: subtract its credits, then apply the interest inverse.
  - In `undo_value_for` (`:463-493`), skip the credit subtraction for the creator and for `u`. **Pitfall:** the current code subtracts for every node. On a block that credits its creator, that would underflow or give a wrong value.
  - Update the module docs: the snapshots are pre-credit.
  - Unit tests: apply → undo is the identity for a normal block and a deviation block, each carrying credits for the creator and for `u`.
- **Cross-repo:** `moonblokz-vote` is a path dependency (`moonblokz-blockchain/Cargo.toml:21, 29`), so there is no version bump. The vote PR merges first.
- **FR27 is consistent with I-09.** Blocks above a deviation, up to its evidence block, carry `consumed_votes = 0` with `first_voted_node = self` (FR27, PRD `:177`). Only the proposer extends there, so it receives credits only in its own blocks, and its reset wipes them. Its value stays 0, so `I(0) = 0` matches the override, and the normal form (rule 2) holds. 6.6 adds a test.
- **Closes** deferred-work "create-story 6.0" item 2: `VoteEngine::undo_block` (`lib.rs:423`, `undo_value_for` `:463-493`) trusts these header fields. After this AC, every block on the active chain has had them verified, which is 6.3's precondition.

**AC6 — Ready intake: the header form and the creator signature for every block whose key is branch-independent; a verified block is never re-verified (D6).**
- **Header form** in `tier1_gate` (`staged_validation.rs`), for every block in every phase. Every valid block satisfies it, whatever the phase or seeding. It also covers side blocks, which get no Tier 3 until a switch:
  - if `first_voted_node == creator`, then `consumed_votes_from_first_voted_node == 0`;
  - otherwise `consumed_votes ≤ consumed_votes_from_first_voted_node` (implied by AC5 rules 1 and 3: `I(av(x)) ≤ I(av(u))`).
  - A failure is Tier-1 exact evidence: the block is not stored (FR9). `tier1_gate` returns `Tier1Failure` (`staged_validation.rs:103`), not `ValidationReason`, so add one variant (proposed `VoteHeaderForm`).
- **Creator signature at Ready intake** (AR-009 treatment, partial). For every Ready block that is not a direct extension of the active head (that path already verifies in `derive_block`), verify the block-creator signature (`verify_block_creator_signature`, `api.rs:3902`) **before the write** (DEC-019) when the creator's key is the same on every branch that can connect:
  - the creator is node 0 (the FR69 trust anchor); or
  - the creator is seeded and its seed-source block's sequence is `≤ S_tail` (`node_info.seed_source_idx` → `BlockEntry.sequence`, both RAM), or its seed source has been released below the tail (the "seeded, source released" sentinel, `node_info.rs:22`; confirm its exact meaning).
  - **Why `S_tail`:** every branch that can connect forks above `S_tail` (DEC-125). A node seeded at or below it therefore has one key on all of them. A node registered inside the window may hold a different key on a side branch, so it is **not** checked here: an active-chain key could wrongly condemn a valid side block.
  - An invalid signature is exact evidence: `Rejected(InvalidEvidence)`, nothing stored. Otherwise there is no check, and the block proceeds as today.
  - Placement: in `tier1_admit`, after the FR17 gate and before the slot is taken. The view is in hand, and the 2 KB preimage frame is the one the head path already uses. It never nests with the side walk.
- **"Signature verified" bit** (`BlockEntry.flags` bit 5, unused today; `blocks.rs:77-80`; +0 B):
  - **Set** when a creator signature verifies:
    - at the intake check above, written with the insert;
    - in `derive_block` (`:3312-3321`) when it returns `Some(true)`, written for the block it derives.
  - **Not set** when verification is skipped: the pre-seed zone of an FR3 pass (`None`), or a creator whose key is not branch-independent at intake.
  - **Consumed** by `derive_block`: when the bit is set, the signature check is skipped. In 6.2 this serves the continuation, which promotes a Stored child verified at intake. In 6.3 it serves the forward replay and the E6-12 restore. So a signature is verified at most once per block while the node runs.
  - **Correctness:** the bit means "verified against the key derived along this block's own ancestry". In `derive_block` the state is the block's own chain. At intake the `S_tail` rule makes the active key equal to it. A block's ancestry never changes, so the verdict holds for the block's lifetime.
  - It is set only by a local verification; nothing received can set it.
  - **Index hygiene:** a reused slot starts with `flags = 0` (`BlockEntry::new`); assert it in a test. RAM-only: after a restart the bit is clear. The FR3 rebuild re-verifies the active chain and sets it there; retained side blocks are verified again when needed.
  - Setter: a narrow, value-based method, as the module rule requires (`blocks.rs:20-31`), never a raw `get_mut`.
- The restart rebuild bypasses `tier1_admit` (`api.rs:1676-1682`). Side blocks retained across a restart are therefore not re-checked for the form or the signature at that point. They were checked at their original intake, and 6.3's replay verifies any block without the bit.
- **Residual (D6):** side values from **registered** nodes remain unvalidated header sums until 6.3's Tier-3 replay (FR58). So are those of creators seeded inside the window, and of unknown creator ids. Each forged winner costs one failed switch attempt.

**AC7 — The non-triggers (FR22 (a)–(f)) cost nothing.**
- (a) Active-head extension: `promote_head_extension` is not a trigger site; the comparison is not run when no site handed up a head.
- (b) A replay block is valued 0 through its FR27 header. Nothing special is built: on a side branch it passes through trigger 1 like any block and cannot win.
- (c) `S_tail` advance: `subtract_branch_value` (`chain_heads.rs:359`) is not a site.
- (d) The switch itself: 6.3 runs after the comparison. It must not hand heads back into it.
- (e) Ticks, request emissions and `head_ref_count` updates: not sites.
- (f) An approval-less deviation block on a non-active branch: trigger 1 runs normally, with no special case (PRD FR22 (f), epics note). What it guarantees, precisely:
  - AC5 makes an **active** deviation block never higher than the normal block `n` that could replace it, by construction.
  - A deviation that arrives as a side block gets only AC6's form until 6.3's replay.
  - A value **tie** occurs exactly when `av(x) = av(u)`, including the all-zero state. The FR21 tie-break decides it (D5 residual).
- FR5: Processing-only, so there is no site.
- An admission whose only `chain_heads` change is an active extension performs **no** comparison and **no** read.

**AC8 — A deviation block on the active-chain extension path rides the 6.0 path (FR28).**
- Nothing deviation-specific is built: the Story 6.0 step is that path (epics note). AC5 is the only addition to it. The balance / vote / mempool / tail mechanics stay with Epic 7 (FR35 / FR36), and creation with Epic 8 (FR45, 8.3 / 8.5).
- Until 6.7 an approval-evidence block is worth 0 (DEC-143), so only the approval-less half of the two-stage scoring is testable here. The evidence half is 6.7's.

**AC9 — Determinism (FR63, NFR5).**
- The same block set delivered in two admission orders gives the same switch / no-switch decisions and the same winning head (by hash): side branch before vs after the active extensions, and an orphan side branch child-first.
- The decision does not depend on transport origin, and a fixed scenario replayed under AR16 (the std-host harness) gives the same decisions. *(The epics' "NFR18" citation is a mis-cite; NFR18 is capacity pressure. The anchors are FR63 and NFR5.)*

**AC10 — Tests.** Use the 6.1 helpers: `valued` (`:13505`), `revalue` (`:13472`), `brute_value` (`:13511`), `valued_w4` (`:13576`), `ranked_pair` (`:13769`), `slot` / `status_of`, `new_w4_chain` (`:7421`), `w4_ready_on_segment` (`:10939`), `drive_past_w` (`:11123`), `node_ready_from_the_mesh` (`:10087`), `restart` (`:10073`). Fixtures declare `active_chain_length` (5.11 rule); do not use `NoCrypto`.

**AC5 and the fixtures (Task 4.1, first).**
- **The common fixtures stay valid.**
  - Every fixture transaction is initialised by node 0 with `vote = 0` (`transfer_tx` `:12366`, `registration_tx` `:12313`), and `tx_block` (`:12339`) builds blocks by node 0 with `consumed_votes: 0`.
  - Node 0's own-block credits are wiped by its reset, so it enters every block at 0, and rule 1 requires `I(0) = 0`.
  - Confirm this by switching the check on against the unchanged suite.
- **What must change:** active-chain blocks that carry an arbitrary non-zero `consumed_votes`: the 6.1 `valued` / `revalue` sites (`:13472`, `:13505`, about 46 sites) and any multi-creator fixture.
  - A real non-zero value needs a creator other than node 0, holding vote from earlier blocks. Use node 0's transactions voting for it, included in blocks it did not create.
  - Add one helper that builds such a chain and derives each header from the engine (`I(av(creator))`). Do not hand-compute values.
  - Side-branch fixtures keep free values, subject to AC6.
- Land the fixture changes as their own commit, with the suite green, before the check is switched on. Record them in the Completion Notes.
- A test that passes only because its fixture skips a check is the vacuous-test pitfall.

1. **Trigger (i) EXTEND:**
   - A Connected side head extended to a value above the active one switches: the comparison returns its head.
   - Extended to an equal value with a smaller tip, it does not switch.
   - On an equal value and size, the lower tip hash wins, whatever the creators (D4). Pin it with tips by different creators where the higher creator id has the lower hash.
2. **Trigger (i) FORK** from an older active block or an interior Connected block: same, valued by the walk.
3. **Trigger (ii):** an orphan side branch whose missing parent arrives, connects and wins. Several heads connected in one driver pass: the higher-ranked one is the result.
4. **Trigger (v):** a Tier 2 deletion retargets onto a Connected block whose value outranks the active one, and the comparison returns it.
5. **Ready entry:**
   - a node that went Ready through FR3 on a chain FR2 picked by hash, with a heavier admissible Connected side branch, reports it;
   - the same after `restart()`.
6. **Admissibility on W4:**
   - matured: a heavier side branch shorter than the window is not admissible, and the result is no switch;
   - after it is extended to cover the window, it switches;
   - before maturity: a heavier genesis-anchored side branch switches.
7. **Non-triggers:**
   - an active extension (direct and continuation) performs no comparison;
   - a tail advance performs none;
   - a replay-valued (0) side block does not switch.
   - Assert "no comparison" with a side head that **would** win if compared: equal value and size, and a lower side hash. Reset the seam's last target, run the non-trigger event, and assert `None`.
8. **No read in the comparison (D4):** a value-and-size tie decided by hash while the active tip's slot fails every read (`FaultyStorage` `:12695`); the decision is unaffected.
9. **I-09 (AC5)**, each as `Rejected(InvalidEvidence)` at Ready intake with nothing stored, and as a deletion in the FR3 pass:
   - wrong `consumed_votes` on a normal block;
   - a normal block with non-zero `consumed_votes_from_first_voted_node`;
   - a deviation block naming a `first_voted_node` that is not the top;
   - a deviation block with a wrong `consumed_votes_from_first_voted_node`;
   - a deviation block whose header counts its own credits for `x` (the old DEC-074 value) is refused (AR-005);
   - a correct deviation block is accepted, and the penalty applies. The credits it carries for `x` and for `u` are wiped by the reset and the penalty (FR37 order unchanged);
   - genesis: #0 and #1 with `consumed_votes = 0` are accepted, by the genesis node and by a joiner.
   - A window-anchored FR3 pass whose pre-seed zone carries arbitrary vote headers still succeeds.
10. **Two-stage scoring end to end:**
    - The deviation block `d` is active. The late normal block `n` of the top creator at the same sequence arrives as a fork, outranks the deviation branch, and is reported.
    - With the order reversed (`n` active first), `d` arrives as a fork and does not win.
    - Use `av(u) > av(x)`, so the result does not depend on the tie-break. Credits carried by `d` or `n` must not change the outcome, because they do not count in either value.
    - Add one **tie** case (`av(u) = av(x)`) that pins the FR21 tie-break outcome (D5 residual).
    - Add one **late** case (D3) on a matured chain. `d` is followed by a 0-valued block, so the head is at `p + 1`. `n` alone at `p` is not admissible, so there is no switch. After `n`'s branch is extended to `p + 1`, it is compared and wins.
11. **Ready intake (AC6):**
    - Header form: a side block with the normal form and non-zero `cvffvn`, and one with the deviation form and `consumed_votes > cvffvn`, are each refused at Tier 1.
    - Signature: a side block (fork and orphan) by node 0, and one by a creator seeded at or below `S_tail`, each with a bad signature, are `Rejected(InvalidEvidence)` with nothing stored and no `chain_heads` entry. With a good signature, each is stored with the verified bit set.
    - A side block by a creator seeded inside the window is not checked at intake and carries no bit.
    - Verify once: a Stored child verified at intake and promoted by the continuation is not verified again. Prove it with a counting crypto double or by corrupting the key after intake.
    - A reused slot starts with the bit clear.
    - After `restart()` the active chain carries the bit, set by the rebuild.
12. **Determinism** (AC9).
13. **Negative checks:**
    - compare at the trigger site instead of the end of the admission (the continuation raises the active value between them), and confirm a test fails;
    - count the block's own credits in the expected `consumed_votes` (the old DEC-074 definition) and confirm the AR-005 test fails;
    - restore the creator's credit subtraction in `undo_value_for`, and confirm the apply → undo identity test fails.
    Record both in the Completion Notes.

**AC11 — Gates and knowledge base.**
- In `moonblokz-blockchain` and `moonblokz-vote`:
  - `cargo test`, `cargo build --release`, `cargo clippy --all-targets` (0 warnings), `cargo fmt --check`;
  - `cargo tree -e normal | grep -iE 'embassy|alloc'` empty.
- Miri, module-scoped: `cargo +nightly miri test init_` (blockchain, `moonblokz-mempool` and `moonblokz-vote`), `chain_heads::`, `blocks::`, `lifecycle::`.
- Footprint (`tools/footprint/footprint.py --base moonblokz-blockchain=main`): flash, static RAM (expected +0 B), and the `receive_block` stack peak against DEC-137's 24 KB. The tie-read frame must not nest with the walk buffer.
- KB and planning updates per Tasks 1 and 8.

## Decisions

Status: D1–D7 **RATIFIED** (Project Lead, 2026-10-20; D4, D5 and D6 as the Project Lead revised them). Each one names the threat-model rows it touches (algorithmic risk register) and the principles it was checked against (system-constraints §0.1, DEC-139) and the PRD text it touches.

- **D1 — RATIFIED (2026-10-20): the event hands the affected head to its caller; one comparison at the end of the admission over at most two candidates.**
  - The three sites (AC1) know the head when the event happens. Returning it costs nothing stored (§0.1 "event-time information before new state"). The comparison stays local to the affected heads, as FR22 specifies (§0.1 "keep a specified mechanism").
  - The comparison runs at the end of the admission, because the continuation can raise the active value between a site and the end, and because a switch must never run inside the loops that walk `chain_heads`.
  - Several heads in one admission: compare the best affected head, which is deterministic. Before ratification, PRD FR22 should say so ("the affected heads; the highest-ranked admissible one is compared").
  - The epics hook-point note ("`on_block_admitted` / `resolve_pending_tails` report the affected slot", stale lines `chain_heads.rs:330-367`) is **not** followed. Since 6.1 (DEC-145, DEC-148), values are set in `api.rs`, not in `chain_heads.rs`, and those sites already know the head. `on_block_admitted` (`:393`) and `resolve_pending_tails` (`:588`) keep returning `()`.
  - *Rejected:* (b) a full scan of every Connected head after any trigger event. It is RAM-only and O(`MAX_BRANCH_COUNT`), and it would also catch wins dropped before 6.3. But it replaces FR22's specified local comparison with a recomputation, and the dropped-win case is an interim artefact that 6.3 removes. (c) A stored pending-switch field: new state, and the event already knows the head.
- **D2 — RATIFIED (2026-10-20): a no-op switch seam in `reconciliation.rs` until 6.3; a win before 6.3 is detected and dropped.**
  - 6.2 ships before 6.3 (sprint order), and FR22 says nothing about a module that cannot switch yet.
  - The seam is the 6.3 entry point, so it is not speculative code (§0 "visible consumer": 6.3).
  - A dropped win is not reconsidered until that head's next trigger or a restart (AC4). This is accepted for the interim because no node can switch before 6.3 anyway.
  - Observation in tests: a `#[cfg(test)]` last-target field on the seam (AC4), which 6.3 removes.
  - *Rejected:* merging 6.2 into 6.3 (a story of 6.2 + 6.3 size, against the epic's split); a pending-switch marker (state with no consumer once 6.3 lands).
- **D3 — RATIFIED (2026-10-20): admissibility from the window, with no stored maturity flag.** The predicate and its derivation are in AC3.
  - Once matured, a candidate must reach at least to `S_tail + W − 1`. That is the same bound as FR58's deep-zone trigger condition (i), `tip.sequence ≥ S_tail + W − 1`, so 6.2 and 9.7 agree.
  - `R = 0` today. When 9.7 retains blocks below `S_tail`, it decides whether they count toward the segment (hand-off).
  - **The predicate never undoes maturity.** A switch only goes to an admissible head, which covers `W`, so the active chain stays at least `W` long after a switch too.
  - **Interaction with the two-stage scoring.**
    - On a matured chain, where the window is exactly `W`, the predicate reduces to `H.seq ≥ S_head`: a candidate must reach the active head's sequence.
    - A late normal block `n` at the deviation's sequence `p` is therefore admissible while the active head is still the deviation `d`.
    - Once replay blocks above `d` have moved the head to `p + k`, `n` is admissible only after its branch is extended to `p + k`.
    - FR29's replay-insertion delay (chain config ID 27) is what keeps that window open. An `n` arriving after the delay competes only when its branch catches up.
    - PRD-inherent (FR21 admissibility, FR29 pacing). Recorded, not changed here. Test it (AC10.10).
- **D4 — RATIFIED (Project Lead, 2026-10-20): the FR21 tie-break drops the creator criterion; the rank is value → larger tip size → lowest tip hash.**
  - **Project Lead ruling:** the creator id carries no real value in the tie-break. Once value and size are equal, the lowest creator id is as arbitrary a choice as the lowest hash. It costs a storage read, because the creator is not in RAM.
  - **Effects:**
    - The comparison is RAM-only. There is no creator read, no `SideWalk` creator, no own-frame read, and no local-failure mode, so the DEC-151 residual of the first proposal disappears.
    - **One order for heads and siblings.** `branch_value::Rank` loses `creator`, and the 6.1 continuation (`best_stored_child` / `child_rank`, `api.rs:4458-4495`) uses the same three-criterion rank. The sibling read stays, because the value is not in RAM; DEC-151 is unchanged.
  - **Supersedes** DEC-150's creator criterion (DEC-150's "value → size → creator → hash" becomes "value → size → hash") and re-decides O-008 / E6-9.
  - **Consequence, accepted:** on a value-and-size tie the block creator can influence the outcome by grinding its block hash (for example by reordering transactions). The creator id criterion was not grindable. Equal value and equal size are already required, and FR21 (c) itself only foresaw the hash for creator equivocation (AR-002).
  - FR57 / Story 9.6's eviction tie-break (lowest tip sequence → creator → hash) is a separate rule and is not changed here.
  - *Superseded first proposal:* creator read only on a value-and-size tie (affected creator from data in hand, the active creator in one own-frame read, a failed read meaning no switch).
- **D5 — RATIFIED (Project Lead, 2026-10-20), content: I-09 in the shared Tier-3 step, with pre-credit header snapshots. E6-8 then holds by construction. Built in 6.2 (placement ratified; option E rejected).**
  - **Why now:**
    - I-09 is 6.2's in the operating model (`:112`, "not built (6.2, decision E6-8)").
    - `undo_block` trusts these fields, and 6.3 needs that closed first (deferred-work create-story 6.0 item 2).
    - FR22 / FR28 compare values that nothing validates (DEC-143's recorded risk, AR-005).
  - **The ruling (Project Lead proposal, "variant 2"):**
    - `consumed_votes` = the creator's value after interest and **before** this block's credits.
    - `consumed_votes_from_first_voted_node` = `u`'s value at the same point.
    - The FR37 step order stays: interest → credits → creator reset → penalty.
  - **Consequences:**
    - A block's value no longer depends on its payload, so `v(d) = I(av(x)) ≤ I(av(u)) = v(n)` by FR38. AR-005 is resolved by design. There is no separate bound rule, and no liveness hole (a strict `<` would forbid every deviation in the all-zero state).
    - A tie occurs exactly when `av(x) = av(u)`; the FR21 tie-break (size → hash, D4) decides it.
    - **Genesis and FR27 stay valid as built:** #0 and #1 carry `I(0) = 0`, and so do the proposer's blocks above a deviation.
    - The I-09 check reads no payload.
  - **Threat-model check** (algorithmic risk register):
    - **AR-005:** resolved.
    - **AR-006:** the own-credit part of the margin is gone.
    - **AR-003 / AR-012:** unchanged. The reset still wipes credits a creator includes for itself in its own block, so a creator gains nothing free from its own block's content.
    - **AR-002:** unaffected.
  - **Rejected:**
    - **Variant 1, credits applied after the reset.** Elegant: a vote's effect would not depend on which block carries it, and the header would equal exactly what the reset consumes. But a creator chooses its own block's transactions for free (AR-003). The variant would let one node, with a partner, or node 0 alone (AR-012), keep up to about 18 `vs` of self-credit per own block and win again at once: AR-003 would shrink from a pair to a single node. It would also change FR54 (i) and block #1. *(Superseded first recommendation; reversed after the risk-register check.)*
    - **Option A, a strict bound** `consumed_votes(d) < I(av(u))` with the post-credit definition: a liveness hole in the all-zero state, and the payload-dependent value stays.
    - **Option B, a separate bound** `consumed_votes(d) ≤ I(av(u))` with the post-credit definition: workable, but it keeps a payload-dependent value and needs an extra rule and a hand-off to deviation creation.
    - **Option D, defer to 6.6 / 6.7:** leaves `undo_block`'s trust open for 6.3.
  - **PRD and KB amendments** (Task 1):
    - FR37 and FR45: both header snapshots are post-interest, pre-credit. DEC-074 is superseded.
    - FR21 (`:161`), FR22 (f) (`:166`), FR28 (`:178`): "strictly lower" becomes "not higher by construction (`u` is the creator-order top); equal accumulated votes tie, and the FR21 tie-break decides".
    - FR9 Tier 3: add I-09 with its authority condition.
    - The algorithm summary §9 / §16.2: `consumed_votes` no longer includes the block's own credits.
    - AR-005 → Mitigated. O-007 decided.
    - Hand-off to 8.3: header construction uses the new snapshots.
  - **Placement (ratified: 6.2):**
    - Option E: split I-09 into an appended 6.12 that runs right after 6.2 and before 6.3 ("append rather than insert", Epic 5 retro).
    - Under this ruling the fixture rebase is small (AC10 intro), and 6.2's trigger and 6.3 both depend on the values being verified.
  - **Detection note:** `apply_block` identifies a deviation by `cvffvn > 0` (`lib.rs:386`), while FR45 identifies it by `first_voted_node ≠ creator`. With rule 3b they agree on the penalty's effect: `cvffvn = 0` means `I(av(u)) = 0`, so `av(u) = 0` and the penalty is a no-op. Say so in the doc.
- **D6 — RATIFIED (Project Lead, 2026-10-20): at Ready intake, the header form for every block and the creator signature wherever the key is branch-independent; a "signature verified" bit so that no block is verified twice.**
  - **Threat-model finding:**
    - The in-scope attacker includes unregistered radio senders (risk register, threat-model boundary).
    - Today a Ready side block's signature is checked by nobody before Tier 3. A forged block with a consistent header form and a huge `consumed_votes` therefore becomes Connected, wins the D1–D4 comparison, and from 6.3 on forces a switch attempt. It also feeds AR-009.
    - The header form alone does not stop this.
  - **Cost comparison** (Project Lead question): a switch attempt is strictly more expensive than the intake check. Its Tier-3 replay contains the same signature verification (`derive_block` (c)), plus the backward walk, the E6-12 restore (with its own verifications), the deletion, and the flash write before all of it.
    - On a matured chain D3 limits a single forged block to `j = 1`. Deeper forks cost the victim about `2j` reads, `j` undos and `j + 1` verifications, against `k` radio messages for the attacker.
  - **The branch-independent key rule (`S_tail`):** see AC6. It needs no new state.
  - **Project Lead addition — verify once:**
    - A `BlockEntry.flags` bit (bit 5, +0 B) records a successful creator-signature verification.
    - `derive_block` skips the check when the bit is set, so the 6.3 replay and restore, and the 6.2 continuation, never repeat a verification.
    - It is correct because the bit is set only against the key of the block's own ancestry.
  - **Threat-model check:**
    - **AR-009:** partly mitigated. Unregistered senders can no longer inject side blocks in the name of a creator seeded at or below `S_tail`.
    - **AR-005:** handled by D5.
    - **AR-002:** unaffected. An equivocating creator's twins carry valid signatures.
    - **AR-014:** outside the threat model (Collecting).
    - **Residual:** registered forgers, creators seeded inside the window, and unknown creator ids. Each forged winner costs one failed switch attempt in 6.3. Bounding repeated attempts is not specified anywhere (open question for 6.3).
  - **PRD:** FR9 Tier 1 / FR16 extend the creator-signature check from the ready direct head extension to every Ready block with a branch-independent key. The operating model I-05 changes with it.
  - **Supersedes DEC-001** ("no signature-verification cache"; Project Lead, 2026-10-20). DEC-001 rejected a fixed-capacity cache for its RAM cost and called re-verification expected-rare. The bit costs 0 B, and with side blocks verified at intake, re-verification in a switch or restore becomes systematic, an amplifier for forced switch attempts. The FR9 "without any memoization" sentence is amended.
  - *Rejected:* (a) the header form only (leaves the forced-switch path and AR-009 open); (c) nothing in 6.2 (the comparison 6.2 introduces would rest on forgeable values from the start).
- **D7 — RATIFIED (Project Lead, 2026-10-20): D56 cannot be reached through FR22; hand it to 9.7 together with O-013.**
  - D56 / O-013 is "Ready on a short config-bearing chain while a higher retained segment exists".
  - That higher segment is window-anchored and Stored, so it has no value and is not admissible (not genesis-anchored). It can never connect: its missing parents lie at sequences `≥ S_head + W`, which FR60 refuses at intake. No FR22 event can occur for it.
  - Recommendation: 6.2 closes its share as "not coverable by FR22". The re-acquisition of such a segment (9.7's deep-zone trigger or an FR2-style re-acquisition) is a Project Lead ruling under 9.7 / O-013.
  - **Threat-model check:**
    - **AR-014** (acquisition capture, outside the threat model since 2026-10-20) is the adversarial form of D56: a joiner fed a short config-bearing segment goes Ready on it. D56 also arises with no attacker, so the 9.7 ruling must consider both.
    - **AR-016** (a partition longer than `W`): a similar end state with a different cause; unaffected.
    - Nothing in 6.2 weakens any AR row.

## Tasks / Subtasks

- [x] **Task 1: Ratification and KB ahead of development** *(moonblokz-info draft PR #37, 2026-10-20)* (as 6.0 PR #18 and 6.1 PR #35). Once D1–D7 are ratified, open a `moonblokz-info` draft PR (`moonblokz-info/AGENTS.md` rules; fix every restatement in the same change):
  - [x] 1.1 PRD:
    - FR22 (several affected heads, D1; the interim no-switch, D2);
    - FR21 admissibility derivation (D3);
    - FR21 tie-break (`:163`) without the creator criterion, and the same in FR22's restatement (`:164`) (D4);
    - FR37 / FR45: both header snapshots post-interest, pre-credit (D5; DEC-074 superseded);
    - FR21 / FR22 (f) / FR28 "strictly lower" → "not higher by construction; equal votes tie" (D5);
    - algorithm summary §9 / §16.2 and Algorithm 5–8 restatements of `consumed_votes` (D5);
    - FR9 Tier 1 header form and Ready intake creator signature for branch-independent keys, FR16 (D6); Tier 3 I-09 with its authority condition (D5);
    - a Provenance bullet;
    - FR-index digests of FR9, FR21, FR22, FR28.
  - [x] 1.2 Decision register: D1–D7 → DEC-152..158; DEC-150 partly superseded by D4's DEC (creator criterion); O-008 re-decided; DEC-074 superseded by D5's DEC; O-007 decided; AR-005 → Mitigated; AR-009 → partly mitigated (D6); O-013 → 9.7 (D7); AR-005 treatment adopted (risk register).
  - [x] 1.3 Operating model behaviour text: I-05 (Ready intake signature, D6), I-09 (`:112`), §7.2 step 6 sibling rank (`:228`), §7.3 step 2 (`:240`, without the creator), §7.6 step 6 (`:291`). Also every other restatement of the four-criterion rank: the FR-index FR21 / FR22 digests, Algorithm 8 (`moonblokz-blockchain-algorythm.md` `:781-798`), the algorithm summary §11, and the architecture / algorithm Ready-phase sibling order (6.1 Task 7.3).
  - [x] 1.4 `epics.md`: a 6.2 create-story decisions note; notes for 6.3 (the seam; the I-09 precondition met; the verified bit: skip re-verification in the replay and the restore; repeated forged-value switch attempts), 8.3 (header construction uses the pre-credit snapshots, D5), 9.7 (D56 / O-013, `R > 0` admissibility); correct the NFR18 citations.
- [x] **Task 2: Baseline.** Confirm `main` = `3a30b7d` plus whatever merged since: 309 tests, 0 clippy warnings.
- [x] **Task 3: I-09 in `moonblokz-vote` (AC5; D5).** Its own branch and PR:
  - the read-only check method (rules 1–3, no payload read) with its unit tests;
  - `undo_value_for`: no credit subtraction for the creator and `u` (pre-credit snapshots);
  - `apply_block`'s victim comparison;
  - module docs;
  - the apply → undo identity tests.
- [x] **Task 4: I-09 in the shared step and the Tier 1 form (AC5, AC6; D5, D6).**
  - [x] 4.1 **First:** the fixture rebase (AC10 intro), as its own commit with the suite green.
  - The call in `derive_block` under the authority condition.
  - The Ready intake signature check with the branch-independent key rule, the `flags` bit 5 setter, and the skip in `derive_block` (AC6).
  - The `ValidationReason` variants and `is_evidence`.
  - `tier1_gate`.
- [x] **Task 5: Rank, admissibility and comparison (AC2, AC3; D3, D4).**
  - `Rank` without `creator`: `outranks` on `(value, len, Reverse(hash))`.
  - `child_rank` no longer fills a creator; the sibling read stays, for the value.
  - Update the unit test `rank_orders_by_value_then_size_then_creator_then_hash` (rename it) and the 6.1 sibling test's creator expectations.
  - In `branch_value.rs` or next to the driver in `api.rs`: the predicate, and the RAM-only comparison returning `Option<u32>`.
- [x] **Task 6: Trigger plumbing and the seam (AC1, AC4, AC7; D1, D2).**
  - Return values from `connect_judged_side_block`, `tier1_admit` and `connect_side_branches`.
  - One comparison call at the end of the Ready admission and after restart step 6.
  - `reconciliation::switch_toward` with the FR64 placeholder.
  - Update the comment at `api.rs:4457`.
- [x] **Task 7: Tests (AC9, AC10)** and the negative checks.
- [x] **Task 8: Knowledge base and planning at completion.**
  - [x] 8.1 Operating model Built cells, each remainder with its owner:
    - I-09 (`:112`) → `built (6.2)`;
    - §7.2 step 3 (`:225`): drop "`consumed_votes` 6.2";
    - §7.3 step 2 (`:240`) → `built (6.2); the switch 6.3`;
    - §7.6 step 6 (`:291`): two-stage scoring `built (6.2)`, evidence value 6.7.
    - After setting the story `done`, `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` must report nothing naming 6.2.
  - [x] 8.2 Decision register: DEC-152..158 → done (6.2).
  - [x] 8.3 Architecture §4.2 (`:560`): `branch_value.rs` is stateless and reads `active_branch_value` too (DEC-144). Name the comparison and admissibility functions there.
  - [x] 8.4 `deferred-work.md`:
    - mark "create-story 6.0" item 2 (`:412`) resolved by 6.2;
    - mark "create-story 6.1" (`:465`) narrowed (D6);
    - mark D56 (`:399`) handed to 9.7 (D7);
    - append the "create-story 6.2" section (written at create-story) with any implementation residuals.
- [x] **Task 9: Branches, PRs and gates (AC11).**
  - In each repo's own checkout (no worktree):
    - `moonblokz-vote`: `git switch -c story-6-2-vote-header-check main`;
    - `moonblokz-blockchain`: `git switch -c story-6-2-reevaluation main`.
    - Draft PRs with `gh pr create --draft`. The blockchain PR names the vote PR it depends on.
  - A separate KB PR in `moonblokz-info` (Task 8).
  - `_bmad-output` is outside git; edit it in place.

### Review Findings

Code review 2026-10-21 (Blind Hunter, Edge Case Hunter, Acceptance Auditor on Fable 5.1; diffs `main…story-6-2-reevaluation`, `main…story-6-2-vote-header-check`, `origin/main…story-6-2-built`).

- [x] [Review][Patch] Vacuous assertion: `branch_value_of(x) < Some(active)` passes when `x` has no value (`None < Some`) [src/api.rs `fr22_compares_after_the_continuation`]
- [x] [Review][Patch] The FR28 tie expectation is computed with the code's own rule, and AC10.1's "equal value, smaller tip does not switch" is not pinned: build concrete equal-size and smaller-size cases with a fixed expected winner [src/api.rs `fr28_two_stage_scoring_end_to_end`, `fr22_tie_goes_to_the_lower_hash_not_the_creator`]
- [x] [Review][Patch] The equal-value sibling case could pass through Tier 3 fallout (`small`'s free value would be deleted by I-09): assert `small` stays Connected with its value [src/api.rs `sibling_choice_follows_the_fr21_rank`]
- [x] [Review][Patch] DEC-153 still places the seam in `reconciliation.rs` while marked done; the code has it in `api.rs` [moonblokz-info `moonblokz-decision-register.md` DEC-153]
- [x] [Review][Patch] DEC-143's status still names 6.2 (E6-8) as a pending owner [moonblokz-info `moonblokz-decision-register.md` DEC-143]
- [x] [Review][Patch] AC10.11 coverage: no test for a non-zero creator seeded at or below `S_tail` (seed-source sequence arm), for `SEED_SOURCE_RELEASED`, for an inside-window seed on the same node, or that a direct head extension and a good orphan are stored marked [src/api.rs `key_is_branch_independent`, tests]
- [x] [Review][Patch] AC10.9: only the wrong normal value is shown deleted in the FR3 pass; add the deviation cases (not the top, wrong snapshot, own credit) [src/api.rs `i09_mismatch_in_the_fr3_pass_is_deleted`]
- [x] [Review][Patch] AC6: the header vote form "in every phase" is tested only in Ready; add a Collecting-phase refusal [src/api.rs tests]
- [x] [Review][Patch] AC4: `switch_target` is not unit-tested directly [src/api.rs tests]
- [x] [Review][Patch] `check_header`'s `Err` path (interest overflow) and the short-circuit for an unseeded node in a partial projection are untested [moonblokz-vote src/lib.rs tests]
- [x] [Review][Patch] AC11: `cargo clippy --all-targets` in `moonblokz-vote` reports 7 pre-existing warnings; AC11 asks for 0 [moonblokz-vote src/lib.rs]
- [x] [Review][Patch] `check_header` checks the normal form unconditionally while AC5 lists rule 2 under the authority condition: document that the form is context-free (it is also the Tier 1 form) [moonblokz-vote src/lib.rs `check_header`]
- [x] [Review][Patch] The intake signature check rejects on any non-`Some(true)` verdict; reject only on `Some(false)` and mark only on `Some(true)` [src/api.rs `tier1_admit`]
- [x] [Review][Patch] A deviation block naming a `first_voted_node` beyond `max_known_node_id` passes a partial-projection check and applies no penalty: refuse it with `NodeIdOutOfRange`, as transaction node ids are (`check_node_id_in_range`) [src/api.rs `derive_block`]
- [x] [Review][Patch] Test naming and doc accuracy: `f3` built at sequence 2; the "zero-valued side block" step is just a lower block; `alt`'s `1005 · received` holds only while `received ≤ 200` [src/api.rs tests]
- [x] [Review][Defer] `undo_block` restores pre-seed-zone blocks from header snapshots that the partial projection never verified, so a 6.3 backward walk over such a block can restore an unverified value or fail with `UnreachableInterestState` [moonblokz-vote src/lib.rs `undo_value_for`] — deferred to 6.3 (window-anchored joins; same class as the D5 rule-3a residual)
- [x] [Review][Defer] A creator id beyond `MAX_NODES` / the watermark is not range-checked by the header check in a partial projection [moonblokz-vote src/lib.rs `check_header`] — deferred, pre-existing creator range (I-10 creator entitlement, Epic 8)

## What does not exist (do not assume it)

- **No comparison of any head against the active branch.** `Rank` has one consumer, the sibling choice `best_stored_child` / `child_rank` (`api.rs:4458-4495`). A heavier side branch is ignored today.
- **No admissibility predicate and no maturity flag** (AC3 derives it).
- **No chain switch.** `reconciliation.rs` is a skeleton. FR19 event (iii) is "specified, not driven" (`chain_heads.rs:818-825`).
- **No vote-header validation anywhere.**
  - `tier1_gate`, `derive_block` and `tier2_check` never read `consumed_votes` / `first_voted_node` / `consumed_votes_from_first_voted_node`.
  - `apply_block` only leaves a logging comment on a victim mismatch (`moonblokz-vote/src/lib.rs:385-395`).
  - `undo_block` trusts both fields.
  - `ValidationReason` (`api.rs:516`, 21 variants) has no vote variant.
- **No creator-eligibility check** (I-10, FR44 / FR38). That is Epic 8: `creator.rs` is a skeleton, and the grace-period rank is the 8.5 `expansion_rank()` seam (E6-14). AC5 checks the header against the vote state, not whether the creator was entitled to create.
- **No approval value.** An evidence block is worth 0 until 6.7 (DEC-143). I-11 (only the deviation creator above a deviation, `consumed_votes = 0`) is 6.6 / 6.7.
- **No creator in RAM.** `BlockEntry` (76 B) has `len`, `hash`, `sequence`, status and flags, and no creator. Since D4 the comparison does not need one.
- **No helper builds a block by a second creator with its own key.** Compose one from `register(.., new_node_id, pk_byte)` and `Crypto::new([pk_byte; 32])` when an active-chain test needs it (AC10.9, deviation by a fallback creator).

## Dev Notes

### Existing code to reuse (`main` = `3a30b7d`)
- **Ready admission:**
  - `tier1_admit` (`api.rs:2042-2297`): D4 pre-store Tier 2 at `:2183-2201`, `parent_value` at `:2259-2272`, the active / side split at `:2284-2289`;
  - `receive_block`: continuation `:2371-2373`, driver `:2378-2380`;
  - restart step 6 `:1690-1693`.
- **Side valuation:**
  - `connect_judged_side_block` `:4429-4449`;
  - `connect_side_branches` `:4272-4323`;
  - `is_pending_side_head` `:4329-4344`;
  - `walk_side_branch` `:4351-4398`;
  - `SideWalk` `:648-659`;
  - `side_value` `:4401`.
- **Value and rank:**
  - `branch_value::block_value` `:30`, `Rank` `:38-43`, `outranks` `:47`;
  - `active_branch_value` `api.rs:805`;
  - `ChainHeadsTable::branch_value_of` `:343`, `set_branch_value` `:350`, `connected_head_at` `:377`.
- **Window:**
  - `active_snake_chain_window()` `:4983`, `active_chain_length()` `:5496`, `window_tail_sequence` `:4582`;
  - `BELOW_TAIL_RETENTION` `snake_chain.rs:29`.
- **Reads:** `block_value_at` `:4183-4191` (the own-frame read pattern).
- **Per-block step:**
  - `validate_and_derive_block` `:3256`, `derive_block` `:3278` (seed condition `:3316-3321`), `commit_block` `:3459`;
  - `is_evidence` `:664-672`.
- **Vote engine (`moonblokz-vote/src/lib.rs`):**
  - `apply_block` `:312` (preflight `:318-342`, penalty `:381-399`);
  - `undo_block` `:423`, `undo_value_for` `:463-493`;
  - `top_creator` `:544`, `accumulated_vote_of` `:518`.

### Pitfalls the Epic 5, 6.0 and 6.1 reviews kept finding
- Local I/O counted as evidence: the tie read is local (no switch), never a deletion.
- `debug_assert!` as the only guard.
- Vacuous tests and masking fixtures:
  - after AC5, fixture vote headers must be real;
  - compare decisions against an explicit expected head (by hash);
  - give blocks distinct non-zero values through credits.
- Two block buffers alive at once: the tie-read frame must not overlap the walk buffer or the delete set.
- A switch inside a loop over `chain_heads`: the seam is called after the loops only.

### Memory and binary size (system-constraints §0)
- +0 B static RAM: no new field (the verified bit uses `flags` bit 5), and no new stack buffer (the comparison reads nothing, D4; the intake signature check reuses the head path's preimage frame). `Rank` shrinks by 4 B.
- One check method in `moonblokz-vote`, and no copy of the FR37 arithmetic in the blockchain crate.
- One comparison function and one admissibility predicate, each with a caller.

### Knowledge-base scope (operating model rows)
I-09 `:112`; I-11 `:114` (stays 6.6 / 6.7, unchanged); §7.2 step 3 `:225`; §7.3 trigger / needs `:235` and step 2 `:240`; §7.6 step 6 `:291` (Tasks 1.3, 8.1).

### Divergences found (report, do not resolve silently)
- **FR22 (f) and FR21 (`:161`) claim "strictly lower".** This does not follow from FR37 / FR38: ties, own credits (AR-005) and forgery all break it. D5 resolves it.
- **FR12 (a) (`PRD:146`) uses pre-block votes and asserts `deviance_creator_vote ≥ 1` for any registered node.** That is false under FR38 / DEC-069, where zero-vote nodes are part of the order. This is 6.4's to correct (hand-off in deferred-work).
- **FR58 with `H = 0`.** Until 9.7, the cheap zone `[S_tail + (W − H), S_head]` is empty on a matured chain, so read literally no Epic-6 switch can be cheap-zone. 6.3 (E6-13) and 9.7 must rule on this before the seam does anything. It does not change 6.2 (hand-off in deferred-work).
- **Epics citations.** NFR18 is cited for deterministic tie-breaks (epics `:1037`, `:1197`); NFR18 is capacity pressure. The hook-point note is stale (D1).
- **Architecture §4.2 (`:560`)** says `branch_value.rs` operates on `ChainHeadEntry.branch_value` only, which is stale since DEC-144 (Task 8.3).

### Out of scope
- The switch itself, Tier 3 for side branches, and the repeated-attempt bound: 6.3.
- Support / approval: 6.4–6.7.
- Creator eligibility (I-10) and deviation creation: Epic 8.
- Deep zone, `H`, `R > 0`, D56 re-acquisition: 9.7.
- FR64 event payloads: 11.2.

### Project Structure Notes
- **`moonblokz-vote`:** the read-only header check (`src/lib.rs`).
- **`moonblokz-blockchain`:**
  - `branch_value.rs`: comparison and admissibility, or `api.rs` beside the driver if they need `Blockchain` generics (as 6.1's overflow assert did);
  - `api.rs`: trigger plumbing, the I-09 call, `ValidationReason`;
  - `staged_validation.rs`: the Tier 1 form;
  - `reconciliation.rs`: the seam.
- No chain-types change.
- KB edits in `moonblokz-info` (own repo and PR).

### References
- [Source: `_bmad-output/planning-artifacts/epics.md` → Epic 6 header (E6-1, E6-8, E6-12, E6-13, E6-14) `:1035-1073`, Story 6.1 `:1118-1172`, Story 6.2 `:1174-1209`, Story 6.3 `:1211-1261`, Story 6.6 `:1372`, Story 6.7 `:1403-1417`, Story 8.2 `:1798-1802`, Story 8.3 `:1838`, Story 8.5 `:1888-1918`, Story 9.7 `:2175-2209`]
- [Source: `moonblokz-info/moonblokz-blockchain-prd.md` → FR9, FR12 `:146`, FR19 `:155`, FR21 `:157-163`, FR22 `:164-166`, FR23 `:167-171`, FR27 `:177`, FR28 `:178`, FR29 `:179`, FR37 `:189`, FR38 `:190`, FR44 `:202`, FR45 `:203`, FR47 `:205`, FR58 `:224`, FR63 `:235`, FR64 `:236`, NFR5 `:262`]
- [Source: `moonblokz-info/moonblokz-blockchain-prd-fr-index.md` → FR21 `:45`, FR22 `:46`, FR28 `:52`]
- [Source: `moonblokz-info/moonblokz-decision-register.md` → DEC-019, DEC-064, DEC-068, DEC-069, DEC-074, DEC-125, DEC-126, DEC-136, DEC-137, DEC-139, DEC-142..151; O-001, O-007, O-011, O-013]
- [Source: `moonblokz-info/moonblokz-blockchain-operating-model.md` → I-09 `:112`, I-11 `:114`, §7.2 `:225`, §7.3 `:235-241`, §7.6 `:291`]
- [Source: `moonblokz-info/moonblokz-algorithmic-risk-register.md` → AR-005 `:26`, `:59-61`; AR-009 `:30`]
- [Source: `moonblokz-info/moonblokz-blockchain-algorythm.md` → Algorithm 5–8 `:725-798`, Algorithm 22 `:1016-1026`; `moonblokz-blockchain-algorithm-summary.md` §9 `:115-126`, §11 `:158-160`]
- [Source: `moonblokz-info/moonblokz-system-constraints.md` §0, §0.1]
- [Source: `_bmad-output/implementation-artifacts/6-1-branch-value-computation-incremental-maintenance.md` (D3, D4, D7, D9, AC8, review DEC-151); `6-0-ready-state-active-head-forward-extension.md` (D1 hand-off, D2, AC6); `9-1-snake-chain-window-mechanics-tail-drop-preservation-binding.md` (AC1, AC2, AC5)]
- [Source: `_bmad-output/implementation-artifacts/deferred-work.md` → D56 `:329`, `:399`; create-story 6.0 item 2 `:412`; create-story 6.1 `:465-467`; 6.1 review `:471-472`]

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`)

### Debug Log References

### Completion Notes List

- **Baseline (`main` = `3a30b7d`):** 309 passed, clippy 0 warnings. **After:** 323 passed (+14). Clippy 0 warnings, `fmt --check` clean, release build OK, dep-graph check empty.
  - Miri: blockchain `init_` 6, `chain_heads::` 25, `blocks::` 23, `lifecycle::` 2, `branch_value::` 2; `moonblokz-vote` `init_` 2; `moonblokz-mempool` `init_` 4 — all pass.
  - `moonblokz-vote`: 57 passed (+6). Its 7 clippy warnings are identical on `main` (pre-existing, newer clippy); none new.
- **Task 3 (vote, AC5; D5):**
  - `check_header(block, complete, is_seeded)` checks rules 1–3 and reads no payload.
  - `undo_value_for` restores the creator and the deviation victim as `I⁻¹(snapshot)`, with no credit subtraction.
  - **Deviation from the story's detection note:** apply and undo now detect a deviation as `first_voted_node != creator` (FR45), not `cvffvn > 0`. With pre-credit snapshots, a victim at 0 that the deviation block credits would otherwise keep those credits (test `penalty_applies_when_the_first_voted_node_holds_no_vote`).
  - The no-op victim comparison in `apply_block` is removed.
- **Task 4 (AC5, AC6; D5, D6):**
  - **4.1:** switching the check on against the unchanged suite failed exactly the 12 Story 6.1 branch-value tests, which gave active-chain blocks free values; the common node-#0 fixtures stayed valid, as predicted.
  - New helpers:
    - `alt`: node #0 / #1 alternating, each block crediting the next creator, so a block is worth `I(1000 · credits)`;
    - `real_on`, `resign`, `votes_for`, `vote_snapshot`, `v`.
  - Commit `b0d6971` carries the fixture rework and is green without the check (309).
  - `derive_block` calls the check after the balance-block seeding and before `commit_block`; a mismatch is `ValidationReason::VoteHeaderMismatch`.
  - `tier1_gate` checks the form (`Tier1Failure::VoteHeaderForm`).
  - `tier1_admit` verifies the creator signature for branch-independent keys before the slot is taken (`Tier1Failure::CreatorSignatureInvalid`) and marks the entry.
  - `derive_block` skips a marked block and marks on `Some(true)`.
  - `NodeInfoState::seed_source_of` and `BlockTable::mark_signature_verified` were added.
- **Task 5 (AC2, AC3; D3, D4):**
  - `Rank` is `(value, len, Reverse(hash))`; `child_rank` keeps its read, for the value.
  - `branch_value::is_admissible` is a pure function with a unit test.
  - `head_rank`, `active_rank`, `is_admissible_head`, `consider` and `switch_target` are RAM-only.
- **Task 6 (AC1, AC4, AC7; D1, D2):**
  - `classify_block` returns `(outcome, admitted slot)`; 11 intake tests adapted.
  - `connect_side_branches` returns its best admissible valued head.
  - One comparison runs at the end of `receive_block` and after restart step 6.
  - **Deviations:**
    - Trigger 1 is the admitted slot, filtered at the comparison (a valued Connected head only), rather than a return value of `connect_judged_side_block`. The candidate set is the same, with one plumbing hop fewer.
    - `switch_toward` lives in `api.rs`, not `reconciliation.rs`: `Blockchain`'s fields are private to `api`, and every `Blockchain` method lives there since 6.0. Recorded in deferred-work for 6.3.
- **Task 7 (AC9, AC10):** new tests:
  - `fr22_side_extension_and_fork_that_outrank_switch`
  - `fr22_tie_goes_to_the_lower_hash_not_the_creator`
  - `fr22_connected_orphans_and_the_retarget_reach_the_seam` (three arrival orders, AC9)
  - `fr22_ready_entry_and_restart_compare_side_heads` (also the verified bit after the rebuild)
  - `fr22_admissibility_follows_the_w4_window` (with the late case)
  - `fr22_non_triggers_compare_nothing` (dropped-win design)
  - `fr22_comparison_reads_nothing`
  - `fr22_compares_after_the_continuation`
  - `i09_vote_headers_are_verified_at_ready_intake`
  - `i09_mismatch_in_the_fr3_pass_is_deleted`
  - `fr28_two_stage_scoring_end_to_end` (with the tie)
  - `ready_intake_checks_branch_independent_signatures`
  - `a_verified_block_is_not_verified_again`
  - `branch_value::tests::admissibility_follows_the_window`
  - Renamed: `rank_orders_by_value_then_size_then_hash`.
  - **Coverage notes:**
    - The AC10.10 late case runs on the W4 fixture with the active block at `p` standing in for `d`. W4 seeds only node #0, so a real deviation cannot be built there; the deviation itself is covered on the genesis chain.
    - The window-anchored pre-seed zone with free headers is covered by the existing `valued_w4` fixture.
    - Genesis #0/#1 acceptance is covered by every genesis and mesh test.
  - **Negative checks** (all restored):
    - Comparing before the continuation fails `fr22_compares_after_the_continuation`.
    - The old DEC-074 definition in `check_header` fails `i09_vote_headers_are_verified_at_ready_intake`, already at its fixture `a2`, whose registration votes for its creator.
    - Restoring the creator's credit subtraction in `undo_value_for` fails `creator_self_credit_round_trips_through_undo` and `deviation_credits_are_wiped_and_undo_restores_from_snapshots`.
- **Task 8:**
  - moonblokz-info draft PR #38 (`story-6-2-built`): Built cells, DEC-152..157 → done (6.2), architecture §4.2. `operating-model-built-check.py` reports 0 findings; re-run it after `done`.
  - `deferred-work.md`: create-story 6.0 item 2 resolved; create-story 6.1 item 1 narrowed; D56 → 9.7; an implementation section added.
- **Task 9 / AC11 — footprint** (`tools/footprint`, vote and blockchain vs `main`):
  - flash 72.6 → 72.5 KiB;
  - static RAM 0;
  - `receive_block` stack 11.3 KiB, unchanged;
  - worst case 18.8 KiB (`process_genesis`) of the 24 KiB Core 1 stack (DEC-137).
- **Code review (2026-10-21, Fable 5.1, three layers):** 15 patches applied, 2 deferred (6.3; Epic 8), 26 dismissed.
  - Code: the intake signature rejects only on `Some(false)` and marks only on `Some(true)`; a deviation's first-voted node beyond the watermark is `NodeIdOutOfRange`.
  - Docs: `check_header`'s context-free normal form.
  - Tests:
    - concrete equal-size and smaller/larger-size tie cases;
    - sibling-loser assertions;
    - a non-vacuous side-value check;
    - direct `switch_target` cases;
    - FR3-pass deletion of the deviation cases;
    - the Collecting-phase header form;
    - branch-independent keys beyond node #0 (seeded at `S_tail`, released source, inside the window) with the marked head extension and orphan;
    - the vote overflow path.
  - The vote crate is clippy-clean (the 7 pre-existing warnings fixed).
  - KB: DEC-153 (the seam lives in `api.rs`) and DEC-143 (owners) updated.
  - After: blockchain 326 passed, clippy 0; vote 58 passed, clippy 0; Miri `init_` and `blocks::` pass.
  - The `first_voted_node` range check has no dedicated partial-projection test: in a complete projection rule 3a already refuses such a block.
- **PRs:** moonblokz-vote draft #4 (`story-6-2-vote-header-check`, merge first), moonblokz-blockchain draft #29 (`story-6-2-reevaluation`), moonblokz-info draft #38.
  - **Deviation from Task 9:** the work ran in git worktrees under the job directory, not in the repos' own checkouts, so the user's checkouts stayed on `main`. The branch names are as prescribed.

### File List

- `moonblokz-vote/src/lib.rs`
- `moonblokz-blockchain/src/api.rs`
- `moonblokz-blockchain/src/blocks.rs`
- `moonblokz-blockchain/src/branch_value.rs`
- `moonblokz-blockchain/src/intake.rs`
- `moonblokz-blockchain/src/node_info.rs`
- `moonblokz-blockchain/src/staged_validation.rs`
- `moonblokz-info/moonblokz-blockchain-operating-model.md`, `moonblokz-info/moonblokz-decision-register.md`, `moonblokz-info/moonblokz-blockchain-architecture.md` (PR #38)
- `_bmad-output/implementation-artifacts/deferred-work.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`

## Change Log

- 2026-10-20: Story created (create-story). Decisions D1–D7 proposed for Project Lead ratification; status → ready-for-dev. Ultimate context engine analysis completed - comprehensive developer guide created.
- 2026-10-20: Checklist validation (fresh-context validator) applied:
  - block #0 exempt from I-09 rule 1 (FR54);
  - the I-09 authority condition corrected (`projection.complete` is false for the whole window-anchored pass);
  - the fixture rebase made Task 4.1;
  - the `classify_block` plumbing hop, the creator sources per trigger, and the two-phase `Rank` compare;
  - the `Tier1Failure` variant, the AC7 (f) tie wording and the test designs (second creator, the "no comparison" check, `n` credited for `u`);
  - the path dependency on `moonblokz-vote`, the O(txs) check, AR16, the FR27 hand-off and option (E) (split I-09 into 6.12);
  - line references corrected.
- 2026-10-20: D1 ratified by the Project Lead (trigger sites hand the affected head up; one comparison at the end of the admission between the judged head and the driver's best, i.e. two sources, best admissible of the admission's affected heads; no stored state). AC1 made precise: the driver filters by admissibility before choosing its best.
- 2026-10-20: D2 ratified by the Project Lead (no-op `reconciliation::switch_toward(head)` seam with the FR64 placeholder until 6.3; a `#[cfg(test)]` last-target field on `Blockchain`, written in `init`, removed by 6.3; a win before 6.3 is dropped and resurfaces at the head's next trigger or a restart).
- 2026-10-20: D3 ratified by the Project Lead (admissibility derived from the window with no stored maturity flag; matured: `H.seq + 1 − S_tail.seq ≥ W`, i.e. `H.seq ≥ S_head`; not matured: every Connected head). The interaction with FR29's replay-insertion delay is recorded under D3 and tested (AC10.10 late case).
- 2026-10-20: D4 revised and ratified by the Project Lead: the FR21 tie-break drops the creator criterion (value → larger tip size → lowest tip hash), for heads and for the 6.1 sibling choice alike. The comparison is RAM-only, with no creator read and no local-failure mode. DEC-150's creator criterion and O-008 are superseded. The first proposal (creator read on a value-and-size tie) is withdrawn.
- 2026-10-20: D5 under discussion. The Project Lead proposed that a block's own vote credits not count toward its creator's `consumed_votes`, so the value is payload-independent and the E6-8 bound holds by construction (replacing rule 4). Sub-choice recorded: **if** the credits are applied after the creator reset (variant 1), block #1 carries the correct `consumed_votes` (option A: no FR54 exception, `process_genesis` computes it, genesis branch-value seeding returns). Still open: variant 1 (credits after the reset) vs variant 2 (today's order, `consumed_votes` = the post-interest, pre-credit value).
- 2026-10-20: D5 content ratified by the Project Lead as **variant 2**. `consumed_votes` and `consumed_votes_from_first_voted_node` are post-interest, pre-credit snapshots; the FR37 step order is unchanged. E6-8 holds by construction (AR-005 mitigated), and there is no genesis or FR27 change. Variant 1 (credits after the reset) was recommended first and reversed after a check against the algorithmic risk register: it gives a creator free self-credit through its own block's content (AR-003 shrinks to a single node, AR-012 worsens). The conditional block-#1 option A is therefore moot. AC5, AC10 and the tasks were rewritten accordingly. Open: D5 placement (6.2 or appended 6.12), D6, D7.
- 2026-10-20: D5 placement ratified by the Project Lead: I-09 is built in 6.2 (option E, an appended 6.12, rejected). Open: D6, D7.
- 2026-10-20: D6 ratified by the Project Lead as option (b), with an addition: the header form at Tier 1 for every block; the creator signature at Ready intake (before the write) whenever the creator's key is branch-independent (node 0, or seeded at or below `S_tail`); and a `flags` bit 5 "signature verified", set only on a successful verification against the block's own ancestry key and consumed by `derive_block`, so a block is never verified twice (6.2 continuation, 6.3 replay and restore). The decision followed a threat-model check (forced switch attempts by unregistered senders, AR-009) and a cost comparison (a switch attempt contains the same verification plus the walk). Open: D7.
- 2026-10-20: D7 ratified by the Project Lead (D56 / O-013 handed to 9.7; the AR-014 relation is noted for the 9.7 ruling). All decisions D1–D7 are now ratified. Next: Task 1 (the decisions in the KB ahead of development).
- 2026-10-20: The Project Lead confirmed that the D6 "signature verified" bit supersedes DEC-001 (no signature-verification cache); flagged while writing the KB change.
- 2026-10-20: Task 1 done. The decisions were written into the KB ahead of development in moonblokz-info draft PR #37 (`story-6-2-decisions`): the PRD and FR index, decision register DEC-152..158 (DEC-001 and DEC-074 superseded), the risk register (AR-005 Mitigated, AR-009 partial), the operating model behaviour text, the architecture §6.2 `flags` bit 5, and the algorithm model and summary. `epics.md` and `deferred-work.md` were updated in place. A post-change review found that FR16, FR12, FR28, FR50 (iii), FR64, the "audit only" wording and the architecture bit map also needed changes; all were applied. The header vote form is checked in every phase.
- 2026-10-20: Implemented (dev-story): vote pre-credit snapshots and `check_header` (moonblokz-vote draft #4); I-09 in the per-block step, the Tier 1 header form, the ready-state intake creator signature with the verified bit, the rank without the creator, admissibility, the FR22 comparison and the switch seam (moonblokz-blockchain draft #29, 323 tests green); Built cells in moonblokz-info draft #38. Status → review.
- 2026-10-21: Code review (Fable 5.1, Blind Hunter / Edge Case Hunter / Acceptance Auditor): 0 decisions, 15 patches applied (moonblokz-vote `8f09171`, moonblokz-blockchain `ae0ae3c`, moonblokz-info `57062b8`), 2 deferred (6.3; Epic 8), 26 dismissed. Status → done.
