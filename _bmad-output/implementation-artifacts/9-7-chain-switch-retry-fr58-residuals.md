# Story 9.7: Chain-Switch Retry and FR58 Residuals (FR22, FR23, FR58; DEC-193, DEC-524, DEC-526, DEC-527)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1–D4 are RATIFIED (2026-12-23): (a), (a), (a), (d) → DEC-574..577 at Task 0.**
>
> **Register numbers.** Next free: **DEC-574** and **O-058**, verified 2026-12-23 against the register and `_bmad-output`; no open KB PR. Re-verify before use, because a parallel knowledge-base session may take them.
>
> **Baselines (2026-12-23, `main`, clean, no open KB PR):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `6ccc79d` | The retry, D4's variant, one comment, tests |
> | `moonblokz-model` | `7afcba4` | The increment, on branch `story-9-7-switch-retry` (uncommitted) |
> | `moonblokz-info` | `f4ff788` | Decision rows, FR22, FR50 coverage, completion rows |

## Story

As a blockchain-module developer,
I want the FR58 switch bound verified as built, a failed chain switch to be followed by the next admissible head inside the same admission, and the remaining FR58 residuals closed,
so that an invalid block on a heavy branch never leaves the node on a lighter chain than the valid one it already holds (FR22, FR58).

## Context

The FR58 bound, the horizon and the reclamation are built (Stories 6.3, 6.14). What is missing is DEC-193. Today `compare_and_switch` picks one head. If the switch to it fails at Tier 3, the offending block is deleted, the original chain is restored, and nothing more is compared until another block arrives on some side branch.

### Findings of create-story

Each says how it was established.

- **F1 — DEC-193 as worded leaves a gap.** *Model and probe.* It retries over "the next-ranked admissible affected head". When a branch fails at its third block, the first two are valid: the walk has just applied them. That rest of the branch can be heavier than the active chain, but it was never one of the admission's heads, so the rule does not name it. See D1.
- **F2 — Today the head depends on the arrival order.** *Existing tests.* `x3` is valid and heavier than the active tip; `x4` on it is invalid. If `x3` arrives first, the node switches to it. If `x4` arrives first and `x3` connects it, the node stays on the lighter tip (`fr23_evidence_restores_and_deletes_the_offender`). The same blocks give two heads.
- **F3 — The retry needs no list.** *Code reading.* Every valued side head is in `chain_heads` with its value. `consider` already filters by admissibility and rank, in RAM.
- **F4 — The retry ends.** *Code reading.* Every failed attempt that continues deletes at least one block. One branch fails at most twice: once in the signature pre-pass, once in the replay. After a replay failure the rest of the branch has passed Tier 3 on the same state, so it can fail again only on a local fault, which stops the retry (D2).
- **F5 — A failed switch and `reentry_due`.** *Code reading.* An evidence check on the walk can leave the vote engine unrestored and set `reentry_due` although the outcome is `Deleted` or `Kept`. The re-entry goes first; no further walk may run on that engine.
- **F6 — An entry's value cannot differ from the replay's (deferred-work 535).** *Code reading, all writers enumerated under D3.*
- **F7 — The run-state undo below the anchor is excluded by the switch gate itself (deferred-work 975).** *Proof.* Let `a` be the anchor of a window-anchored chain and `E < a + H` an approval evidence block that closes a run opened below `a`. `switch_admitted` requires `ancestor + 1 − W ≥ root`, and `root ≥ a`. So `ancestor ≥ a + W − 1 ≥ a + H > E`, because `H < W` (DEC-207). A walk undoes only blocks above the ancestor, so never `E`. This also covers `branch_projection`, the only other caller of the full undo, which uses the same gate; `vote_projection` undoes votes only and never calls `run_before`. The proof in `epics.md` reached the same through Ready's length; this one does not need it.
- **F8 — For Story 9.9: an invalid rival can cost a `final` block at a restart.** *Model.* A heavier branch that failed its switch is deleted, but its bytes stay in the store until the slot is reused. A restart re-admits it, and the head-mark rule can pick it, since its tip reaches the marked top. The FR3 pass then fails on it. DEC-469 rewrites the marks when "the pass over the marked candidate" fails; read that way, the old chain loses its marks although it is intact, and a shorter, heavier branch can then rewind a `final` block. Keeping the marks and picking again is safe. Not in this story's code; the note is in `epics.md` 9.9.

### Model increment (DEC-509; `moonblokz-model` `blocktree.qnt`)

Run 2026-12-23, before the decisions, on `7afcba4` plus the branch's change to `blocktree.qnt` and `README.md`. New: blocks that fail Tier 3 (`BAD`), and four retry rules (`RETRY`). The property `noHeavierHead` says that after an admission no admissible connected head is heavier than the active one.

| Rule after a failed switch | Instance | Result |
|---|---|---|
| Nothing (as built) | `retryNone` | violated within a second |
| The admission's other heads (DEC-193 as worded; D1 (b)) | `retryList` | violated within a second |
| Those and the failed branch's new tip (D1 (c)) | `retryPrefix`, `retryPrefixH3` | holds: 2 × 6000 runs of 16 steps, `H3` 2 × 4000 |
| Every connected side head (D1 (a)) | `retryAll`, `retryAllH3` | holds: 2 × 6000 runs of 16 steps, `H3` 2 × 4000 |

- Scenarios: `twoHeadsTest` (the best of two heads is invalid), `prefixTest` (the valid rest is heavier), `invalidRivalTest` (F8, two instances).
- The witnesses fire: a switch fails, a retry succeeds, one admission fails twice.
- **Regression.** The arrival action now runs the continuation child by child, as the code does. So the earlier instances ran again on the changed file: the ten eviction instances (`evictionRules`, 2 × 3000 runs each), `evictHeadsFail` (`evictionSafety`), `blocktreeMarked` and `blocktreeMarkedW6` (`safety`), seeds 0x9711 and 0x9712, no violation. All 82 scenario tests of the file pass.
- `noHeavierHead` had counted orphans, which FR21 does not rank. It now asks for connected heads only.
- **Outside the model:** local read failures (D2, and the only difference between D1 (a) and (c)), the restore, `reentry_due`. They rest on code reading and need the tests below.

### Code probe (scratch copy, not committed)

D1 (a) with D2 (a) in `switch.rs`, about 25 lines, Schnorr suite: 1077 pass, 5 fail. Each of the five stops at the assertion that the head stayed:

| Test | The head now |
|---|---|
| `switch.rs` `fr23_evidence_restores_and_deletes_the_offender` (bad #4, #5) | the valid rest of the branch |
| `switch.rs` `fr23_tail_advances_wait_for_the_commit` (failing case) | `n7`, the valid rest |
| `mempool_drive.rs` `a_restore_runs_through_the_step_pair_without_a_journal` | `x3`, the valid rest |
| `mempool_drive.rs` `a_restore_readd_never_displaces_an_ordinary_entry` | `x3`, the valid rest |
| `twin.rs` `a_forged_value_twin_is_attempted_and_deleted_on_the_replay` | `a3`, the next-ranked head |

Under DEC-193 as worded only the last would change (by reading, not run).

## Acceptance Criteria

*AC1–AC4 are written for (a) in D1–D3, AC5 for (d) in D4.*

**AC1 — The retry (DEC-193, D1).**
1. Given a switch that ends as `Deleted` with the original chain restored, when the node is not due for a re-entry, then the highest-ranked admissible valued side head of `chain_heads` that outranks the active head is switched to, and so on until a switch succeeds or none remains.
2. Given an admission that connects two heads that both outrank the active head, the better one invalid, then the other is active when the call returns.
3. Given one branch whose upper block is invalid and whose valid rest outranks the active head and is admissible, then that rest is active when the call returns. Given a rest that does not outrank, or whose tip is below `S_head` on a matured chain, the active head stays.
4. Given three heads of which the best two are invalid, then the third is active: two failures in one call.
5. The first comparison is unchanged: it looks only at the heads this admission valued (DEC-152). With no candidate, or a candidate that loses, nothing else is compared and nothing is read.

**AC2 — The order of arrival no longer decides (F2).**
Given `x3` valid and heavier, and `x4` on it invalid, when they arrive in either order, then the head and every derived projection are equal, and equal to a node that never saw `x4`.

**AC3 — When the retry stops (D2, F5).**
1. After `Kept` or `NotAdmitted` nothing further is compared in the call.
2. After `RestoreFailed`, or with `reentry_due` set whatever the outcome, the node re-enters Collecting before any further walk. The limit of one comparison after a re-entry stays (DEC-205); that comparison has its own retry.
3. A test counts the attempts: each failed one deletes at least one block.

**AC4 — Every trigger, one behaviour.**
1. The retry sits in `compare_and_switch`, so every caller has it: `receive_block`, the restart, the pacing release, the own evidence, the DEC-200 sibling, the own run replay, the re-entry after a failed restore.
2. An own block whose switch fails while the retry moves the head to another branch is not reported as the new head. A pacing release that ends on another head is not relayed.
3. FR15 still runs once per call, at the root (DEC-371). Replaying the same sequence gives the same state (FR63).

**AC5 — A whole-segment verdict names an invalid block (deferred-work 395, D4).**
1. Given a window-anchored segment that leaves a registered node unseeded at `a + W`, then the pass fails with `Invalid` naming the block at `a + W − 1`; FR5 deletes it with all descendants, and the blocks below it stay.
2. Given a second tree that FR2 accepts, then the same drive goes on to it.
3. The exclusion list in the `retryable` test is gone: every `Invalid` is retryable, and nothing else. A segment without a chain-config block is still not selected, and nothing is deleted for it.
4. The comments that call the deleted head a good block are corrected (`retryable`, `is_acquisition_candidate`, the two `ValidationReason` docs).

**AC6 — The bound, as built (verification only).**
The switch bound, the horizon and the reclamation are Stories 6.3 and 6.14. Existing tests: `the_admission_rule_follows_bound_and_retention`, `ready_intake_refuses_blocks_outside_the_switch_bound`, `ready_entry_reclaims_a_deep_fork`, `snake_extension_reclaims_fragments_that_can_never_connect`. New: a replay of one sequence with an in-bound, an out-of-bound and a stale candidate, equal at the end (FR63). The FR64 reclamation record stays with Story 11.2.

**AC7 — Residuals closed.**
1. *975:* a comment at `run_before` states F7's proof, and a unit test at the boundary shows that the gate refuses `ancestor = a + W − 2`.
2. *535:* closed by D3's enumeration; the guard in `switch_toward` stays.
3. *527:* `SwitchOutcome`'s doc names its reader.
4. *674:* a test for the `reentry_due` exit of the continuation loop; a mutant that drops it dies. The check after a switch stays without a test of its own: where an evidence check cannot restore the vote engine, the walk's own restore fails too (`RestoreFailed`), and its only separate reader is `VoteRun::Faulted`, on a build with more than 65 536 node ids (DEC-511). *(Reworded at code review, RD4, Project Lead, 2026-12-23.)*
5. *677:* `fr23_tail_advances_wait_for_the_commit` gets a failure after the common ancestor itself was virtually released.
6. *667 N27, N29b:* a test each. N27: the counter correction with a full window. N29b: a stored evidence block with a bad creator signature, met by the FR3 pass.
7. AR-027 (DEC-526) and D56 / O-013 (DEC-527) are already closed with no code.

**AC8 — Quality.** The DEC-255 matrix per scheme, Miri `init_`, the footprint against `main` in the same path, a mutation run (Task 6); all logged with exit codes.

## Decisions

Checked against system-constraints §0.1 (DEC-139).

### D1 — What is compared after a failed switch? (F1, F2, F3; amends DEC-193)

- **(a) Every valued side head in `chain_heads` (recommended).** After a deletion the node asks again which admissible head is best. Reasoning: this covers the admission's other heads and the valid rest of the failed branch with one rule. It needs no list and no state. The model holds it. The first comparison stays local (DEC-152).
- **(b) The admission's other heads, as DEC-193 is worded.** Rejected: the model violates `noHeavierHead` within a second, and the order of arrival still decides (F2). It also needs a list of up to `MAX_BRANCH_COUNT` = 40 indices, 160 B, on the stack during the deepest walk.
- **(c) That list plus the failed branch's new tip.** Rejected: as good as (a) in the model, but with the list and one more case.
- **Against DEC-193's "no global re-scan".** That sentence protects the trigger: one block's arrival does not re-judge another's. (a) keeps this. It widens only the choice after a failure. The two differ in one case: a heavier head left over from an earlier read fault is tried again too, which is what FR21 asks for.
- **Cost of (a):** one RAM pass over 40 entries per failure. The walks are the same as if the heads had arrived one by one, but they now fall into one call. An attacker with a registered key can hold back a shared parent and connect up to 39 invalid heads at once, at most two failures per branch (F4). The work stays linear in the attacker's own signed blocks, as AR-026 accepts. The call gets longer; the watchdog does not depend on it (DEC-431).

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-574

### D2 — A local failure during the switch: go on to the next head?

- **(a) No, stop (recommended).** `Kept` means that the node's own read or vote step failed. Nothing was deleted, so the same head would be the best again. Reasoning: going on needs a memory of what was tried, and every further attempt is a full walk on storage that has just failed. FR22 names only the Tier 3 failure. Residual: the other heads wait for their next block, as today.
- **(b) Skip that head and try the next.** Rejected: new state for a fault that is normally transient. A slot that stays unreadable is Story 9.9's release and re-fetch (DEC-320).
- `NotAdmitted` stops too: it changes nothing, so a repeat would loop.

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-575

### D3 — The replay's value differs from the entry's (F6; deferred-work 535)

- **(a) No repair rule; the guard stays (recommended).** Reasoning: no writer can produce the difference. Enumerated (DEC-511):
  - `connect_side_branches` and `connect_judged_side_block` compute the value by a walk, or from an exact parent value plus the block.
  - `delete_offender` and the pre-pass subtract exactly what they delete.
  - An eviction that cannot value the rest sets the block back to `Stored`, and `connect_side_branches` values it again.
  - `commit_switch` hands over the old active value; a tail advance subtracts the same block from every Connected entry.
  - Local leftovers: a pending or unjudged head has status `Stored` and no rank; a re-entry rebuilds the table; the same-call passes run after the values are set.

  With D2 (a) a difference would stop the retry, not loop it.
- **(b) Take the replayed value and commit.** Rejected: a repair for a state that cannot arise, and it would hide the defect that produced it.

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-576

### D4 — A verdict on the whole segment (deferred-work 395; (d) amends DEC-518)

**Corrected 2026-12-23 after the Project Lead's objection.** The first version said that the candidate tip is not proven bad, and so do the code comments at `retryable`. That is wrong. On a valid chain every `W` consecutive blocks hold a chain-config block (FR49: at `#1`, then at the drop of each) and seed every registered node (FR50, DEC-517). If `[a, a + W − 1]` breaks this, one of its blocks or an ancestor below it is invalid, and every descendant with it. So the block at `a + W − 1` and all above it are certainly invalid, the tip included. Only the first offender is unknown.

- **Coverage gap (`SegmentUncovered`):** holds always. The check runs at `a + W`, under the candidate's own `W` (the preload matched its configuration).
- **No chain-config block (`MissingChainConfigBlock`):** holds when the segment has at least `W` blocks and `W` is its own chain's. Two exceptions: block #0 alone, and a held tentative configuration of another chain. FR2 never selects a segment without a configuration (Story 5.13), so the acquisition loop does not reach this check.

Options:

- **(d) Name the lowest block that is certainly invalid (recommended).** A coverage gap becomes `Invalid` with the block at `a + W − 1`; FR5 deletes it with its descendants. `MissingChainConfigBlock` keeps the tip. The exception list in `retryable` goes, with no new variant. Reasoning: `Invalid` then always names a block that is really invalid. Today one block goes per pass, and each new block on the bad branch starts another full pass that ends the same way. The rest has `W − 1` blocks, so FR2 does not select it. The loop asks FR2 again before each retry, so another tree can be tried at once. DEC-518 rejected this block as "not the offender": true, but FR5 needs evidence that the block is invalid, not that it is the first. Cost: behaviour changes, `H + 1` blocks or more go instead of one, and `coverage_at_a_plus_w_refuses_an_uncovered_segment` changes.
- **(a) A variant of its own, `InvalidSegment(ValidationReason)`, behaviour unchanged.** The exception list goes too. Rejected: it adds a variant for a verdict that does name an invalid block, and it keeps the repeated passes.
- **(b) Leave it.** Rejected: wrong reasoning in the comments, the exception list, the repeated passes.
- **(c) One variant per reason.** Rejected: both are handled the same way.

(d) is established by code reading and the proof above; it is neither modelled nor run.

**RATIFIED (d)** — Project Lead, 2026-12-23 → DEC-577

## Tasks / Subtasks

- [x] **Task 0 — After ratification** (`moonblokz-info`, branch `story-9-7-switch-retry`, draft PR): register rows DEC-574..577; amend DEC-193; PRD FR22 with Provenance and the FR index. Commit the model increment and open its draft PR.
- [x] **Task 1 — The retry (AC1–AC4).** `api/switch.rs` only: the loop in `compare_and_switch`, and the choice over `chain_heads` beside `switch_target`, sharing `consider` and the "outranks the active head" test. Write the AC1.2, AC1.3 and AC2 tests first; they fail on `main`.
- [x] **Task 2 — The five changed tests.** Update the expectation and keep each test's subject. The two mempool tests and the "restored" halves of the two switch tests need a failing branch whose rest does **not** outrank, so that the restore stays the final state.
- [x] **Task 3 — The segment verdict (AC5).** `api/acquisition.rs`: the coverage failure names `marked[count − w]`; `retryable` becomes plain `Invalid`; the comments. `api/mod.rs`: the two reason docs. Tests: the coverage test's kept range, and AC5.2.
- [x] **Task 4 — Residuals (AC6, AC7).** The comment and boundary test for 975, the doc of `SwitchOutcome`, the tests for 674, 677, N27, N29b.
- [x] **Task 5 — Comments and docs.** `compare_and_switch`, `switch_target`, `consider`, `connect_side_branches` ("returns the highest-ranked"), `reconciliation.rs`.
- [x] **Task 6 — Mutation run.** At least: no retry; retry after `Kept`; retry before the `reentry_due` check; the choice without the admissibility filter; without the "outranks" test; the retry only in the first round of the re-entry loop; each `reentry_due` exit; the coverage failure naming the tip, or `a + W`; N27; N29b.
- [x] **Task 7 — Gates and footprint (AC8).** Logs in `story-9-7-review.gates.log` with exit codes and head commits. Read the node ELF's deepest task poll per scheme: the loop must not add a frame under `switch_toward`.
- [x] **Task 8 — Completion.** Test ledger (DEC-402); KB rows; `deferred-work.md` 395, 527, 535, 667 (N27, N29b), 674, 677, 975 closed; draft PRs against `main`, never stacked; `operating-model-built-check.py` and `terminology-check.py` without findings.

### Review Findings

Code review 2026-12-23 (blockchain `68ba11a`, KB `518aa27`, model `3a9a0b8`): Blind Hunter, Edge Case Hunter, Acceptance Auditor.

- [x] [Review][Decision] RD1 — The coverage retry is lost when the deleted part held the tentative configuration. DEC-577 deletes at least `H + 1` blocks. Fetched downwards, the chain-config block that supplied the configuration is the highest one, so it goes too; `recover_from_failed_pass` discards the configuration and the drive stops, although a chain-config block is still retained. Run: the AC5.2 blocks bottom-up end Ready in the same call; top-down the node stays Collecting without a configuration or timer, and the retained block sent again is `DuplicateKnown`. Any other evidence below the chain-config block has the same effect (older). DEC-567 reloads after an eviction only. **RATIFIED (a) 2026-12-23 → DEC-578:** after a deletion on evidence in `recover_from_failed_pass` that took the configuration's block, another retained chain-config block is loaded (DEC-567's function) and the same call goes on. Rejected: (b) a documented residual (the retry is lost in the usual backward download); (c) only for a coverage gap (the same fault on other evidence, and an extra condition).
- [x] [Review][Decision] RD2 — A root call can end Ready with `reentry_due` set. The root's own re-entry can meet a second read fault in the currency recount; nothing consumes the flag then, and `initialize_from_storage` does not look at it after its last comparison. Run: a window-anchored join ended Ready with `circulating_currency = 0`. The next block is judged on that total before the re-entry. Two separate transient faults in one call; older than this story, but DEC-390's "no Ready node holds a stale total" is not true. DEC-390 also needs this story's guard in its text. **RATIFIED (a) 2026-12-23 → DEC-579 (amends DEC-390):** the first failed recount re-enters in the same call, as before; if that entry's recount fails too, the node goes back to Collecting, deletes nothing and tries again at the next admission; no comparison runs while a re-entry is due. Rejected: (b) stay Ready and re-enter at the next call's start (queries serve a wrong total, a check at every entry point); (c) re-enter until it succeeds (needs a bound, which raises the same question); (d) a documented residual (a valid block can be deleted).
- [x] [Review][Decision] RD3 — DEC-553 speaks of "a transient DEC-518 coverage gap for window-anchored joiners" on a valid chain; DEC-577 says a gap proves invalidity. Both are in force. **RATIFIED (a) 2026-12-23 → DEC-580 (amends DEC-553):** the clause is wrong. A registration seeds its node and trigger 1 is mandatory when that block drops, whatever trigger 2 does, so no `W` consecutive blocks of a valid chain miss a source; a waiting trigger 2 only spreads the balance blocks less evenly. DEC-577 stands; a test joins over the example (registration at `r`, no trigger 2, balance block at `r + W`). Rejected: (b) back to deleting the head only (protects a case that does not exist, and repeats the full pass per block).
- [x] [Review][Decision] RD4 — AC7.4 is not met as written: dropping the `reentry_due` check after a switch survives the suite. **RATIFIED (a) 2026-12-23:** the check stays (its reader is `VoteRun::Faulted` on a build with more than 65 536 node ids, DEC-511); AC7.4 is reworded, and the missing test goes to `deferred-work.md`. Rejected: (b) removing the check; (c) a wide test world for one condition no build uses today.
- [x] [Review][Patch] P1 — 677 is not closed: when #9 fails the virtual tail stands on the common ancestor `b3`, not past it; #10 must fail [api/tests/switch.rs `fr23_tail_advances_wait_for_the_commit`]
- [x] [Review][Patch] P2 — AC4.1's test passes without the retry (checked by a mutant): FR2 picks the forged head and the pass deletes it [api/tests/switch.rs `the_ready_entry_and_the_restart_retry`]
- [x] [Review][Patch] P3 — The fault sweeps infer the re-entry from the final head and compare less than their doc says [api/tests/switch.rs `a_read_fault_in_a_switch_over_evidence_leaves_a_sound_node`, api/tests/evidence.rs `a_read_fault_under_a_continued_evidence_leaves_a_sound_node`]
- [x] [Review][Patch] P4 — AC6 / AC4.3: the "in-bound" fork ends below `S_head`, so nothing is switched or retried; only one outcome is asserted; FR15 once per call is not checked [api/tests/switch.rs `a_replayed_sequence_around_the_bound_ends_equal`]
- [x] [Review][Patch] P5 — AC3.3: no test counts the attempts, and "every arrival order" is not tried [api/tests/switch.rs `a_failed_switch_goes_on_to_the_next_ranked_head`]
- [x] [Review][Patch] P6 — N29b has no positive control: the honest evidence must cost one verification in the pass [api/tests/evidence.rs `the_pass_refuses_a_badly_signed_evidence_before_its_aggregate`]
- [x] [Review][Patch] P7 — AC1.3's own rest below `S_head` on a matured chain is not tested [api/tests/switch.rs `an_inadmissible_head_is_not_attempted_by_the_retry`]
- [x] [Review][Patch] P8 — AC4.2: a pacing release that ends on another head through the retry has no test [api/tests/pacing.rs]
- [x] [Review][Patch] P9 — KB leftovers: operating model §7.4 step 8 still lists the retry as open; the FR5 summaries (FR index, operating model T4, algorithm summary) miss DEC-577; the 9.7 AC in `epics.md` keeps DEC-193's wording
- [x] [Review][Patch] P10 — Ledger: AC4.1's untested callers and AC3.1's untested `NotAdmitted` are not stated
- [x] [Review][Defer] W1 — A transient read fault can trip a `debug_assert!` that takes an unreadable chain-config block for a mismatch; debug builds only [api/chain_config.rs `chain_config_block_matches_lock`'s caller] — deferred, pre-existing

## Dev Notes

### Code map (`moonblokz-blockchain` @ `6ccc79d`; cite by file and function, DEC-266)

- **`api/switch.rs`**: `compare_and_switch`, `switch_target`, `consider`, `head_rank`, `active_rank`, `is_admissible_head`, `switch_toward`, `switch_signature_prepass`, `restore_original`, `stop_restore`, `delete_offender`, `reenter_collecting`.
- **`api/mod.rs`**: `SwitchOutcome`, `PrePass`, `ProcessingError`, `ValidationReason`, `is_evidence`.
- **`chain_heads.rs`**: `connected_head_at` (slot → connected head), `branch_value_of`, `on_blocks_deleted` (moves the entry to the new tip).
- **`api/forward.rs`**: `connect_side_branches`, `connect_judged_side_block`, `drive_forward_extension`.
- **Callers of `compare_and_switch`**: `api/admission.rs` `receive_block`; `api/restart.rs` `initialize_from_storage`; `api/pacing.rs` `release_tick`; `api/proposer.rs` `emit_evidence`, `reenter_after_failed_restore`; `api/sibling.rs` `emit_sibling`; `api/replay.rs` `emit_run_replay`.
- **`api/acquisition.rs`**: the acquisition loop's `retryable`, `recover_from_failed_pass`, `run_processing_pass`. **`api/evidence.rs`**: `run_before`, `evidence_members`, `parent_set_correction`.
- Executable specification: `settled` in `moonblokz-model/blocktree.qnt` (`RETRY = 3`).

### Traps

- **Order of the checks after `switch_toward`:** `RestoreFailed` or `reentry_due` first, then `Deleted`, then stop. `Deleted` with `reentry_due` set must re-enter (F5).
- **Both rounds of the re-entry loop retry.** The second comparison after a re-entry can fail at Tier 3 too.
- **`delete_offender` sets the rest's value only when the parent is a Connected tip.** A parent with another child has no entry; its other branch is already a candidate.
- **A freed index is not reused inside the call**, so an index the caller holds stays unambiguous, but it may name a deleted block: callers compare it with the active head only.
- **`emit_sibling` and `emit_run_replay` go on after the comparison** (`open_approval`, `record_run_obligation`). Check that they still behave when the own block was deleted or the head is on a third branch; if one does not, raise it, since the case also exists today.
- **Each failed walk re-adds and removes mempool entries.** FR33 evictions during a failed walk stand (DEC-365), so several failures can cost several ordinary entries. No code; say it in the PRD's FR32 text only if a test shows it.
- **Loops are bounded here by convention.** Use `MAX_BLOCKS` as the bound (F4), not an open `loop`.
- **Fix fixtures, not code**, when a test chain is invalid under FR50 or the run rules.

### Test map

- **`api/tests/switch.rs`**: AC1.2 to AC1.4, AC2, AC3, AC6, 674's second exit, 677. Starting points: `zero_tip_chain` with `alt` and `resign` (an invalid upper block), `tie_fork_chain` (two orphans waiting for one parent, as in `fr22_connected_orphans_and_the_retarget_reach_the_seam`), `evidence_fork` with a failing storage.
- **AC1.3's negative cases:** a rest that ties and loses on size, and on the matured W6 window a rest whose tip is below `S_head` (`fr22_admissibility_follows_the_w6_window`).
- **`api/tests/pacing.rs`, `proposer.rs`, `sibling` tests**: AC4.2.
- **`api/tests/chain_config.rs`, `balance.rs`**: AC5.
- **`api/tests/evidence.rs`**: N27, N29b, 674's first exit. `config_run_chain_on` with `failing_long_storage` gives a full window; run it under `roomy`.
- Run every new test under all three schemes before the gate log: hashes differ, so ties can flip.
- **Model scenarios to mirror:** `twoHeadsTest`, `prefixTest`.

### KB scope (update on completion)

- **PRD** FR50's coverage and FR3 / FR5 (D4: the block at `a + W − 1` goes); DEC-518 amended.
- **PRD** FR22 (the retry sentence and "bounded by the heads that admission connected"), Provenance; **FR index** FR22; **algorithm summary** the FR22 bullet.
- **Operating model** §7.3: step 2 and the "On failure (DEC-168)" paragraph, which say nothing about the retry today; the reclamation row's owner stays 11.2.
- **Decision register** DEC-193 (amended, built), DEC-524's 9.7 part. **Risk register** §16.17, AR-026 (the concentrated walks). **Security model** the model paragraph.

### Previous story intelligence (9.6, 9.8)

- The random runs miss rare cases: write the directed test first.
- A counterexample needs its conditions and an off-condition control.
- 9.6 set an unvaluable rest back to `Stored` with value 0; D3 relies on it.
- Mutation runs: back up, restore with `cmp`, fresh modification time. Never edit a path-dependency crate while measuring the footprint.
- 9.6's review found comments that were true only for readable blocks. State the condition.

### Git intelligence

- **blockchain** `6ccc79d` (merge #72, 9.6: eviction, `head_ref_count` by edge). **model** `7afcba4` (merge #12). **info** `f4ff788` (merge #135).

### Library and version notes

No dependency is added or updated. No web research was needed: the story uses only the workspace's own crates and `core`.

### Flow

- No worktree. Branch `story-9-7-switch-retry` off `main` in each repository's own directory. Draft PRs against `main`. No path dependency between the three changes.

### References

- `_bmad-output/planning-artifacts/epics.md`: Story 9.7 with its notes; Story 9.9 (F8's note).
- PRD FR5, FR9, FR21, FR22, FR23, FR58, FR63.
- Decision register: DEC-152, 154, 159, 160, 168, 170, 193, 204, 205, 207, 208, 209, 365, 371, 469, 485, 509, 511, 518, 524, 526, 527, 570.
- `deferred-work.md`: 395, 401, 487, 527, 535, 667, 674, 677, 711, 712, 975.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6 (`claude-opus-5-6`)

### Debug Log References

`story-9-7-review.gates.log`, `story-9-7-mutation.log`, `story-9-7-footprint/`

### Completion Notes List

- **Task 0** (KB draft PR #136, model draft PR #13): DEC-574..577 registered, DEC-193 and DEC-518 amended; PRD FR5, FR22, FR50 with Provenance and the FR index. FR22's stale sentence about wins before Story 6.3 is removed.
- **Task 1**: `switch_with_retry` in `api/switch.rs`: the first round takes the admission's heads, every later one all of `chain_heads`; `switch_target` takes an iterator, so both rounds share one choice. No new state.
- **Task 3**: `run_processing_pass` names `marked[i + 1]` at the coverage step, the block at `a + W − 1`; `retryable` is plain `Invalid`.
- **Finding, fixed (older than this story):** the comparison after a re-entry also ran when the Ready entry itself had asked for another re-entry (its currency recount met a read fault, DEC-390). The currency total is stale then, and a chain-info program may read it, so a switch walk could have condemned a valid block. `compare_and_switch` now checks `reentry_due` before each comparison; the root re-enters. This is AC3.2 as written.
- **For the review, no decision taken:**
  - **AC7.4 is met for the continuation loop, not in full for the walk.** Dropping the `reentry_due` check after a switch survives the suite. In this world an evidence check that could not restore the vote engine also makes the walk's own restore fail, so the outcome is `RestoreFailed` anyway. Only `VoteRun::Faulted` can give `Kept` with the flag set, and that needs node ids beyond 16 bits. The check stays: it has that reader.
  - AC4.2 needed no code and has no new test. The own evidence (`emit_evidence`) and the pacing release check after the comparison that their block is the head. The DEC-200 sibling and the own run replay (`emit_sibling`, `emit_run_replay`) return their block for sending whether or not it is the head, as before; `SendCreatedBlock` does not claim a head. Both assume that the walk does not delete the own block, which is valid by construction.
  - After a read fault a Stored child can hide the valid block below it from FR22 until a later admission (`deferred-work.md`, new). Local faults only.
  - Two first versions of the N27 test and of the first-entry test did not tell the mutant from the code; both were rebuilt. N27 needed a world in which one node creates only in the returned range (`config_run_chain_voting`).
  - A badly signed evidence by node #0 is refused at intake (its key is the FR69 anchor), so N29b's test uses node 4's.
- **Task 6** (`story-9-7-mutation.log`): 25 mutants, 23 killed, 1 equivalent, 1 observable only on a wide build (above).
- **Task 7** (`story-9-7-review.gates.log`, head `68ba11a`): every command exit 0; 1098 passed / 1 ignored per scheme; Miri `init_` 6 passed. Footprint against `main`, same path (schnorr / bls-min-sig / bls-min-pk): static RAM ±0, flash +264 / +252 / +268 B, peak stack ±0 / +80 / ±0 B, margin 18 204 / 17 688 / 18 104 B, largest fit 1 356 / 413 / 485 nodes. The +80 B is the loop's frame above `switch_toward`; nothing was added under it. No run on a board.
- **Footprint set-up:** a fresh clone does not build `moonblokz-radio-lib` today, because `Cargo.lock` is not committed and the LoRa driver changed its types upstream (`deferred-work.md`, new). Both sides were built with the working copies' lockfiles.
- **Task 8**: `deferred-work.md` 395, 527, 535, 667 (N27, N29b), 674, 677, 975 closed, two items added; both KB checks 0 findings. Draft PRs against `main`: blockchain #73, KB #136, model #13.
- **Not built:** nothing of this story. The FR64 reclamation record is Story 11.2's.

- **Code review (2026-12-23), head `8ad5af7`:** RD1 (a) → DEC-578, RD2 (a) → DEC-579, RD3 (a) → DEC-580, RD4 (a) → AC7.4 reworded; P1–P10 applied, W1 deferred. The mutants of the restart showed that its two `reenter_if_due` calls covered each other; it now has one, after the comparison, as `receive_block`. The counters also corrected a test's doc: some read faults in a switch over evidence are harmless and end on `e7` without a re-entry.
- **Review checks:** 21 gate commands exit 0; 1104 passed / 1 ignored per scheme. Mutation: 29 of 32 killed (3 = RD4; 5 and 29 equivalent). Footprint against `main` (schnorr / bls-min-sig / bls-min-pk): static RAM ±0, flash +308 / +340 / +276 B, peak stack ±0 / +40 / ±0 B. No run on a board. The model was not extended: it has no configuration block and no currency total.

**Test ledger (DEC-402).** Tests are in `api/tests/switch.rs` unless a file is named.

| AC | Tests |
|---|---|
| AC1 | `a_failed_switch_goes_on_to_the_next_ranked_head` (AC1.2, AC1.4), `the_failed_branchs_valid_rest_is_taken_in_either_order` (AC1.3), `an_inadmissible_head_is_not_attempted_by_the_retry`, `a_valid_rest_below_the_head_is_not_taken_on_a_matured_chain` (AC1.3), `fr23_evidence_restores_and_deletes_the_offender` (a rest that does not outrank), `the_retry_finds_a_head_in_the_first_entry`; AC1.5: `fr22_non_triggers_compare_nothing`, unchanged |
| AC2 | `the_failed_branchs_valid_rest_is_taken_in_either_order` |
| AC3 | `a_local_failure_ends_the_calls_comparison` (AC3.1, `Kept`; `NotAdmitted` by reading: an inadmissible head is filtered before the switch, so the arm has no reachable input), `no_comparison_while_a_re_entry_is_due`, `the_comparison_after_a_re_entry_retries_too`, `a_read_fault_in_a_switch_over_evidence_leaves_a_sound_node` (AC3.2), `api/tests/evidence.rs` `a_second_failed_recount_ends_the_call_in_collecting` (DEC-579), `a_failed_switch_goes_on_to_the_next_ranked_head` (AC3.3, attempts counted) |
| AC4 | AC4.1: `receive_block` in the AC1 tests, the join and the restart in `the_comparison_after_a_ready_entry_retries`, the pacing release in `api/tests/pacing.rs` `a_release_that_ends_on_another_head_through_the_retry_is_not_relayed`, the re-entry in `the_comparison_after_a_re_entry_retries_too`; the own evidence, the DEC-200 sibling and the own run replay by reading (they call the same `compare_and_switch`); AC4.2: the pacing test, an own block by reading; AC4.3: `a_replayed_sequence_around_the_bound_ends_equal` |
| AC5 | `api/tests/balance.rs`: `coverage_at_a_plus_w_refuses_an_uncovered_segment`, `after_an_uncovered_branch_the_drive_takes_the_covered_fork`, `a_joiner_that_loses_its_configuration_takes_the_retained_one` (DEC-578), `every_window_around_a_cut_registration_is_covered` (DEC-580); `api/tests/evidence.rs`: `a_pass_that_ends_in_a_read_fault_waits_for_the_next_admission` (AC5.3) |
| AC6 | `a_replayed_sequence_around_the_bound_ends_equal`, and the four existing tests the AC names |
| AC7 | 975: `reconciliation.rs` `the_admission_rule_follows_bound_and_retention`; 674: `no_continuation_while_a_re_entry_is_due`, `a_read_fault_in_a_switch_over_evidence_leaves_a_sound_node`, `api/tests/evidence.rs` `a_read_fault_under_a_continued_evidence_leaves_a_sound_node`; 677: `fr23_tail_advances_wait_for_the_commit`; N27, N29b in `api/tests/evidence.rs`: `a_switch_judges_evidence_against_its_virtual_tail`, `the_pass_refuses_a_badly_signed_evidence_before_its_aggregate` |
| AC8 | the gates log, the mutation log, the footprint folder |

Changed expectations (Task 2): `fr23_evidence_restores_and_deletes_the_offender`, `fr23_restore_failure_on_the_new_branch_reenters_collecting`, `a_forged_value_twin_is_attempted_and_deleted_on_the_replay` (`twin.rs`), and the mempool tests on `failed_switch_world` (`mempool_drive.rs`).

### File List

- `moonblokz-blockchain`: `src/api/acquisition.rs`, `src/api/admission.rs`, `src/api/calls.rs`, `src/api/evidence.rs`, `src/api/mod.rs`, `src/api/proposer.rs`, `src/api/restart.rs`, `src/api/switch.rs`, `src/approval.rs` (test counters), `src/reconciliation.rs`, `src/api/tests/balance.rs`, `src/api/tests/evidence.rs`, `src/api/tests/fixtures.rs`, `src/api/tests/mempool_drive.rs`, `src/api/tests/mod.rs`, `src/api/tests/pacing.rs`, `src/api/tests/switch.rs`, `src/api/tests/twin.rs`
- `moonblokz-info`: `moonblokz-algorithmic-risk-register.md`, `moonblokz-blockchain-algorithm-summary.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-security-model.md`, `moonblokz-decision-register.md`
- `moonblokz-model`: `README.md`, `blocktree.qnt`
- `_bmad-output/implementation-artifacts`: this file, `deferred-work.md`, `sprint-status.yaml`, `story-9-7-review.gates.log` (new), `story-9-7-mutation.log` (new), `story-9-7-footprint/` and `story-9-7-review-footprint/` (new)

### Change Log

- 2026-12-23: created (create-story). Model increment run; D1–D4 open.
- 2026-12-23: D1, D2 and D3 ratified (a) by the Project Lead. D4 corrected on the Project Lead's objection: the tip is certainly invalid; option (d) added and ratified.
- 2026-12-23: dev-story: DEC-574..577 registered; retry, coverage-gap block and residual tests built; one older fault fixed (no comparison while a re-entry is due). Status → review.
- 2026-12-23: code review: 4 decisions ratified (DEC-578..580, AC7.4 reworded), 10 patches applied, W1 deferred. Status → done.
