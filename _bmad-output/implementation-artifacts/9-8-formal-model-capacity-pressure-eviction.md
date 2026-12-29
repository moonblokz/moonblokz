# Story 9.8: Formal Model — Capacity-Pressure Eviction (FR57; FR19, FR40, FR58, FR59, FR70; DEC-522, DEC-523)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 is ratified (a), 2026-12-22: both triggers are modelled. D2 is ratified (a): F1 is fixed first in Story 9.6, F2 follows Q6. D3 is ratified (a): `finalNeverDisputed` covers every block ever reported `final`.** The ACs follow the ratified options. The eviction rules themselves (questions Q1–Q6) are decided at the end of dev-story, on the model's results (DEC-509).
>
> **Register numbers.** Next free: **DEC-554** and **O-058**, verified 2026-12-22 against the register and `_bmad-output`; `moonblokz-info` and `moonblokz-model` have no open PR. Re-verify before use, because a parallel KB session may take them.
>
> **Baselines (2026-12-22, `main`, clean):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-model` | `1b76ce9` | All model work: `blocktree.qnt`, `README.md` |
> | `moonblokz-info` | `df2a52d` | Decision rows, security model, risk register, operating model |
> | `moonblokz-blockchain` | `e4e8240` | Read only (D2 (a)) |

## Story

As the Project Lead,
I want FR57's capacity-pressure eviction added to the formal model (`moonblokz-model`, DEC-466) and checked against every property the model holds,
so that any interaction between eviction, lazy deletion, the node's own blocks and the head marks is found and decided before Story 9.6 builds it.

## Context

Story 9.6 builds eviction: when a table is full, the node deletes one side branch. DEC-522 fixes the victim order, DEC-523 fixes this story's scope. The epic's ACs (`epics.md`, Story 9.8) are the source. This file makes them precise where the model or the code did not match their wording.

### Findings of create-story

Each finding says how it was established.

- **F1 — DEFECT on `main`: a restart with more tips than `MAX_BRANCH_COUNT` deletes shared ancestors, including blocks of the chain the node was on.** *Reproduced with a unit test in a scratch copy; no repository changed.*
  - `ChainHeadsTable::rebuild_from_blocks` calls `evict_one` inside its loop and `recompute_head_ref_counts` only after it. On the restart path every `head_ref_count` is still 0 (`BlockEntry::new`).
  - `adjust_head_ref_count(_, -1)` then saturates at 0, `evict_one` reads "not shared" and deletes the block, and the walk goes on down to the only flagged block, #0.
  - Probe: `g ← a ← {x, y, b ← c}`, two head slots. Without debug assertions `x` **and `a`** are deleted, so `b`, `c` and `y` lose their parent. With debug assertions it panics (`head_ref_count underflow`).
  - Reachability: freed slots keep their bytes, so a restart re-admits evicted and reclaimed branches; more than 40 tips needs no tip count above 40 while running.
  - The other caller, the re-entry after a failed switch restore (`api/switch.rs`), keeps its counts, so it does not start from 0. It was not probed.
- **F2 — At the same place the victim order can pick the old active head.** *Reproduced in the scratch copy, with F1's fix applied: `#0 ← a ← b` and two orphans at 7 and 8, two head slots; `a` and `b` are deleted.* The rebuild knows no active head beyond #0, so the lowest `head_sequence` is evicted. Far-ahead Stored tips push the real head to the bottom of that order. DEC-467's marks (Story 9.9) do not help if the marked head is evicted before FR2 runs.
- **F3 — FR19 eviction is no longer safe against a self-twin.** *Code reading.* DEC-274 left FR19 without the own-block exemption, because a deleted own block's parent could never become the head the node builds on. Since then DEC-200's sibling (`api/sibling.rs` `sibling_due`, widened by DEC-534) signs on an **interior** active block, `anchor`. Its only guard is `holds_own_child(anchor)`, which scans retained blocks. If a full `chain_heads` evicts the node's own sibling while the run is open, the guard passes again and the node signs a second child of `anchor`.
- **F4 — `finalNeverDisputed` is a tautology.** *Proof.* It asks for a twin `t` of `y` with `y.seq ≤ f.seq ≤ S_head − H` and `t.seq ≥ S_head − H + 1`. Twins share their sequence, so no such `t` exists in any state. Dropping the approval clause (DEC-508) does not change this. The security model counts this property as evidence (its "Equivocation accountability" row). See D3.
- **F5 — The model has no Stored branch.** *Read.* `receiveBlock` requires `p.in(store)`, so an orphan cannot exist. Yet DEC-522 ranks Stored heads first and D17 is a reverse arrival. Creation and delivery must become separate actions.
- **F6 — The model never releases a horizon block.** *Read.* "No block leaves the window" was fine while nothing filled. With a capacity of `W + 2·H` (FR58's minimum) the active path would fill the table by itself.
- **F7 — `disk` is unbounded and `reuse` is free-standing.** *Read.* With a capacity, `|disk| ≤ CAPACITY`, and a save into a full store overwrites one freed slot in the same step. Overwriting a middle block of a freed branch leaves a tip whose chain has a hole; `heads(disk)` does not notice, so a restart could pick it.
- **F8 — `next_free_index` runs after the parent was resolved.** *Read.* `admit_resolved` receives the parent's **index**. An eviction placed at the `TableFull` point can free that very slot, leaving a dangling `parent_ref`, or give the slot to the child itself. This is Q2 for the model and a trap for 9.6.
- **F9 — D17's cause.** *Read.* `on_block_admitted` first inserts the arriving parent as a new head, evicting one if the table is full, then `resolve_pending_tails` merges that head away. The tip count does not grow, but a head was lost.
- **F10 — The scenario tests all pass today; the random runs are slow.** *Run.* Every instance with a scenario passes. `blocktreeMarkedW6`, `blocktreeTimelyW6`, `blocktreeTimelySingle` and `blocktreeTimelySingleW6` have none, so `quint test` exits 1 on them: that is not a failure. A hold-free variant of today's model held `localFinality ∧ restartKeepsWeight ∧ finalNeverDisputed` over 2 × 3000 runs of 14 steps, about 135 s per seed on one core.

### Questions the model must answer (inputs to Story 9.6)

| # | Question | Variants (constant) | Expected signal |
|---|---|---|---|
| Q1 | Does the own-block exemption also cover the `chain_heads` trigger (F3)? | `OWN_EXEMPT`: 0 none, 1 block table only (DEC-274, DEC-522), 2 both | `noSelfTwin` fails at 0 and, if F3 is right, at 1 |
| Q2 | May the incoming block's own branch be the victim (F8)? | `KEEP_PARENT`: false / true | `false`: the block arrives as an orphan of its own deleted parent |
| Q3 | May a Stored arrival evict a Connected branch? With no Stored head left, a forged orphan takes a legitimate side branch (AR-009) | `COMPETE`: false (FR57 as written) / true (refused as `Unstorable`) | `false`: Connected branches erode. `true`: a node that fell behind may refuse the block that would show it the gap |
| Q4 | How far does an eviction go when foreign blocks extend an own block? | `OWN_TRIM`: true (delete down to the own block) / false (the whole branch is exempt) | `false`: anyone can grow an unevictable branch on the node's block. `true`: slots are freed but no head entry, so it does not relieve a full head table |
| Q5 | Can own exempt blocks use up the spare slots, so that the next **head extension** is refused? `S_head` then stands still, FR58 reclaims nothing, and the node may never recover | none; property `headExtensionAdmits` | a counterexample needs a decision: exempt blocks yield to a head extension, or a stated residual |
| Q6 | What does a restart evict when it holds more tips than head slots (F1, F2)? | `REBUILD`: 0 lowest `head_sequence` (the intended rule, correct counts), 1 the head-mark rule prunes first and the marked top is never the victim | `localFinality` / `restartKeepsWeight` at 0 |
| Q7 | Is `W + 2·H` slots enough to complete a rival branch that would win? *Added by dev-story.* | `CAPACITY`: `W + 2·H`, one more, `W + 3·H`; property `noLeadRefused` | the block that would make the rival the active head is refused, and the next active block puts its fork out of the FR58 bound |

The variants are fields of the model's `RULES` record: `own` (Q1), `kin` (Q2), `compete` (Q3), `trim` (Q4), `yield` (Q5), `rebuild` (Q6), and `merge` for D17.

## Acceptance Criteria

**AC0 — the hold-free baseline.**
Given `blocktree.qnt`, when the hold and the rounds are retired, then:
1. `HOLD`, `FREEZE`, `TIMELY`, `SINGLE_CONFLICT`, `LIFT_BY_KEY`, `PENALTY_LIFT`, `PROOF_TYPED`, `RUN_PADDING` are gone, with the block fields, ghosts, helpers and properties only they use (`twinHold`, `twinKept*`, `unapprovedBounded`, `approvalLiftsHold`) and the round and hold instances. `MAX_TWINS` stays: twins are ordinary siblings (DEC-503).
2. `safety := localFinality ∧ restartKeepsWeight ∧ finalNeverDisputed`, the last in D3's form.
3. The non-twin scenarios keep their expected outcomes unchanged: AR-029 under all three FR2 rules, the heavier but shorter branch, the resurrected branch, `restoreFailTest`, `restoreKeepTest`, `decayTest`. `twinNoHoldTest` stays without its `twinHold` clause.
4. `blocktreeMarked` and `blocktreeFallbackKeep` hold `safety` in random runs. `blocktreeDecay` and `blocktreeFallback` are **expected** to lose `localFinality` (AR-030's cases); that is recorded, not repaired. These instances are Story 9.9's conformance base.
5. AC0 is its own commit, so the baseline can be reviewed and cited without eviction.

**AC1 — arrivals, slots and eviction.**
1. Creation and delivery are separate: a created block may arrive in any order, and an evicted one may arrive again. An arrival without a retained parent is Stored; when its missing ancestor arrives, the branch connects and is compared as FR22 does. FR60 and FR58 intake limits apply.
2. `|disk| ≤ CAPACITY` always. A save takes an unused slot or overwrites a freed one, with its mark. `CAPACITY ≥ W + 2·H`. The active block that leaves the horizon is released (F6).
3. A restart picks only branches that are complete down to the retained root (F7).
4. `evict` removes one side branch when the block table is full, or when the head table is full (`MAX_HEADS`, D1). In Ready the order is DEC-522's, switchable to FR57's as written (`VICTIM`); in Collecting it is the lowest `head_sequence`. The walk stops at the nearest ancestor another branch or the active chain needs, and never removes the active path, the window or the horizon.
5. Tips are counted after the merge of a reverse arrival; the as-built order (F9) is a switch, so that D17 is visible.
6. A `LOCAL` creator signs at the head and, as DEC-200's sibling, on an interior active block, guarded only by its **retained** children, as `holds_own_child` is.
7. A node in Collecting receives and evicts before it re-enters Ready, so that branch of the order is exercised.
8. With no evictable branch the block is refused and nothing changes.
9. The eviction instances come in three kinds: only `CAPACITY` binding, only `MAX_HEADS` binding, both (D1).

**AC2 — properties and scenarios.**
1. Checked: `safety`, `markedTopIsHead`, `evictKeepsActivePath`, `evictKeepsOwn`, `noSelfTwin` (no two `LOCAL` blocks with one parent), `singleEvictionAdmits` (one eviction makes room whenever a victim exists), `headExtensionAdmits` (Q5).
2. Random simulation: at least 2 seeds × 3000 runs per instance, with the seeds, step bound and result recorded.
3. **No silent pass:** for each instance, witness properties (`noEviction`, `noStoredVictim`, `noConnectedVictim`, `noOwnExempted`, `noRefusal`, `noRestartAfterEviction`) are shown to be **violated** where the instance is meant to reach them. An instance that does not reach its case is resized. *As built:* the witnesses are positive (`sawSlotEviction`, `sawStoredVictim`, …) and `quint run --witnesses` reports the share of runs that reach each, in the same run as the invariant.
4. A scenario test pins each of: a branch the restart re-admits from a freed slot (AR-030); a marked block evicted, then its slot reused; an exempt own branch that ranks lowest; an incoming block that extends the victim's branch (Q2); a reverse arrival into a full head table (D17); one of two twins evicted before a restart; the F3 self-twin; the F1 / F2 restart with more tips than head slots.
5. Every variant of Q1–Q6 has a scenario or a random-run result on both sides.

**AC3 — decisions and closure.**
1. Each violated property is either fixed by a Project Lead decision (register row with reasoning and rejected alternatives) or accepted as a stated residual (security model §3). Q1–Q6 are put forward one at a time.
2. After each decision all instances of the final rule set are re-run.
3. Story 9.6's ACs in `epics.md` are amended to match, including F1, F8 and F9; F2's rule goes to 9.6 or 9.9 by D2.
4. The model PR and the KB PR are merged by the Project Lead.

*Scope: `moonblokz-model` and `moonblokz-info`. `lifecycle.qnt` is not touched: eviction is one node's decision.*

## Decisions

Checked against system-constraints §0.1 (DEC-139): D1 and D3 cost nothing on the node; D2 is a correction.

### D1 — Is the `chain_heads` trigger (FR19) modelled as well as the block table (FR57)? — RATIFIED (a), 2026-12-22

- **(a) Yes: a second bound, `MAX_HEADS` (ratified).** DEC-522 gives both triggers one victim order and 9.6 builds both. D17, F1, F2 and F3 all happen at the head table, so without it four of the known risks stay unchecked. With short side branches the head table fills first: on a matured chain 39 one-block branches fill its 40 entries while the block table still has room. The instances come in three kinds — block table bound only, head table bound only, both — so a counterexample names its trigger. Cost, model only: the bound, the tip count after a reverse-arrival merge, the bound at a restart, and the extra instances; nothing on the node.
- **(b) Only `CAPACITY`, as the epic's AC1 is worded.** Smaller model. Rejected: the AC2 scenario "reverse arrival into a full table (D17)" is a head-table case and could not be written.
- **(c) The block table now, the head table later.** Rejected: DEC-509 would need a second increment before 9.6, and the shared order would be decided twice.

### D2 — When is the restart defect (F1) fixed, and who owns F2? — RATIFIED (a), 2026-12-22

- **(a) F1 is Story 9.6's first task; F2 follows Q6 (ratified).** F1 is one line: `recompute_head_ref_counts` also before the rebuild loop (probed: the shared ancestor and the longest branch survive, the `chain_heads` tests pass; the full suite was not run). 9.6 rewrites `evict_one` and its tests anyway. For F2, whatever part of Q6's rule needs no head mark is built in 9.6; a rule that needs the marks (DEC-467) waits for Story 9.9, which builds them. Accepted until then: `main` keeps F1. No live chain exists.
- **(b) F1 now, in its own PR.** `main` is correct sooner. Rejected: a separate PR, three-scheme gate round and review, while F2 still loses the chain above 40 tips. It becomes the better choice if real nodes run longer tests with restarts before 9.6.
- **(c) Both in 9.9.** Rejected: 9.6's eviction would be built on wrong counts.

### D3 — The form of `finalNeverDisputed` (F4) — RATIFIED (a), 2026-12-22

- **(a) Quantify over the ghost `finals` (ratified):** no block **ever** reported `final` has, at or below it, a retained twin with sequence ≥ `S_head − H + 1`. This can fail: it breaks as soon as `S_head` falls after a `final` report, which is what a bad restart does. Probed on a copy of the hold-free model: under DEC-464 a restart drops `S_head` from 3 to 2 and a twin of the `final` #1 is admitted; `localFinality` and the old form still hold, the new form fails. Under DEC-467 the twin is refused and the form holds (4 × 750 random runs). DEC-508's flag rule itself does not change.
- **(b) DEC-508's wording as it stands.** Rejected: always true, so it checks nothing.
- **(c) Drop the property.** Rejected: DEC-508 promises it to payees, and (a) is cheap.

### Eviction rules (Q1–Q7), decided on the model's results

- **Q1 — RATIFIED (a), 2026-12-22: an own block is exempt at both tables.** The retained own child is the node's only record that it signed on a parent; evicted from `chain_heads`, the node signs there again (`evictOwnSlots`: scenario and both seeds). Cost: an own losing branch keeps a head entry until the FR58 bound reclaims it; a block that needs a new entry is refused while every other branch is exempt. An extension of the active head needs none. Rejected: (b) block table only (DEC-274, DEC-522), a self-twin; (c) no exemption, the same at the block table; (d) a list of signed parents, RAM for what the block table already shows. Amends DEC-274 and DEC-522.
- **Q2 — RATIFIED (a), 2026-12-22: the arriving block's own branch is not the victim.** The branch that holds its parent never goes; the branch that waits for it goes only when no other branch can and the block would become the active head. Without a victim the block is refused and nothing changes. Cost: two id checks in the victim selection. Evicting the parent loses the heavier branch and leaves the resolved parent index dangling (F8; `evictKin0`); evicting the waiting child drops what the next step needs (`evictKin1`). Rejected: (b) the parent only, the child must be requested again over the radio; (c) neither. Completes FR57 and DEC-522, which do not cover the case.
- **Q3 — RATIFIED (a), 2026-12-22: an orphan may evict a Connected side branch when no other Stored branch can go (DEC-522 as it stands); the erosion is a stated residual of AR-009.** Side effect of Q2: a forged fragment that grows on itself protects its own parent, so each of its blocks takes one more side branch (`fragmentTest`). Bound: side branches only; an extension of the active head that needs a slot takes the whole fragment (`fragmentGoesTest`); a lost branch can be requested again. Rejected: (b) refuse the orphan: a node that missed an active block stores no Stored head, so it never requests the missing one (`evictCompete`); (c) a fragment may take one branch only: blocks requested backwards over a longer gap are orphans too and would be refused (reasoned, not modelled).
- **Q4 — RATIFIED (a), 2026-12-22: an eviction trims a branch down to its topmost own block; at `chain_heads` only when that frees an entry.** At the block table the foreign blocks above the own block go. At `chain_heads` a branch goes when its own part (the blocks no other tip shares) holds no own block: with two or more forks on one own block all but the last can go, the last one is exempt. The second half needed no model change, the walk stops at a shared block already (`ownForkTest`). Cost: one more stop condition in the walk. Residual: one head entry per own losing branch until the FR58 bound reclaims it. Rejected: (b) the whole branch exempt: anyone can grow a branch on the node's block that cannot be evicted (`evictWholeOwn`); (c) the own block goes too: Q1's self-twin.
- **Q5 — RATIFIED (a), 2026-12-22: at a full block table an own branch yields, as the last resort, only to an extension of the active head.** Order: the ordinary victim, the branch that waits for the arriving block (Q2), the own branch that forks lowest. Not at `chain_heads`: an extension needs no new entry. Without it `H` own blocks in the spare slots stop the node for good (`evictNoYield`: scenario and both seeds). Residual: the parent of a yielded shallow branch may still allow DEC-200's sibling, so a second signature is possible in principle; not reached on nine instances in 2 × 3000 runs. Rejected: (b) own branches never yield; (c) they yield to any winning block, a self-twin (`evictYieldAny`); (d) a larger table, own branches can fill it too. Amends DEC-274.
- **Q6 — RATIFIED (a), 2026-12-22: the branch FR2 would pick is never the victim, at a restart or in Collecting.** Order at a restart: the head marks prune first (DEC-467), FR2's pick is fixed, then the lowest `head_sequence` goes, branches with an own block after all others; the `MAX_BRANCH_COUNT` bound is hard, so an own branch can go when only such branches are left. Cost: no new state; FR2's pick must be computed before `chain_heads` is bounded (today it reads the bounded table), RAM and time to be measured in 9.6. Split by D2: F1's count fix is 9.6's first task; keeping FR2's pick and own branches last is 9.6; pruning by marks is 9.9. Until 9.9, AR-030 stands: without marks FR2 itself can pick wrongly. Rejected: (b) today's lowest tips with correct counts, loses a `final` block (`evictRebuild0`, `evictRebuild0Collect`); (c) only the marked top, loses a head switched to but not yet marked (`evictRebuild1`).
- **Q7 — RATIFIED (c), 2026-12-22, the Project Lead's choice over the recommended (a): a waiting branch gives up its tip, and the reference profile grows to `W + 3·H` = 654 slots.** After a split the node asks for the rival chain backwards, so the whole rival must fit beside its own until they connect.
  - *Tip trimming:* when an arriving block needs a slot and no ordinary victim exists, the branch that waits for it loses its last block. The fragment keeps growing downwards, connects, and the trimmed blocks are requested again. It replaces Q2's last resort (the whole waiting branch, and only for a block that would become the active head).
  - *654 slots:* the rival's lowest 100 blocks must outweigh the node's own branch, with 604 only its lowest 50. Cost: 2 600 B static RAM (50 × 52 B) of about 20.7 KB margin, up to about 250 B of stack, and the storage region grows from 1 248 KB to 1 320 KB (330 pages, 654 block slots exactly), which leaves 728 KB for code against a largest image of about 257 KB. Computed; 9.6 measures it. Configuration check 16 stays `W + 2·H ≤ MAX_BLOCKS`, the minimum.
  - Residuals: the node's own exempt branches take spare slots; a rival whose lowest 100 blocks do not outweigh the node's branch; a fragment whose tip is the node's own block is not trimmed. Repeated trimming over a long rival is reasoned, modelled for one block (`longRivalTest`).
  - Rejected: 604 slots and trimming alone (a), less room when the node's own branch is deep; 654 slots without trimming (b), stops at 100 blocks.

## Tasks / Subtasks

- [x] **Task 0 — Ratification.** D1–D3 decided; branch `story-9-8-capacity-pressure-eviction` in `moonblokz-model`; draft PR against `main`.
- [x] **Task 1 — AC0 baseline.** Retire the hold and the rounds; D3's property; re-run the kept scenarios and the four restart instances; commit.
- [x] **Task 2 — Slots (AC1.2, AC1.3).** `CAPACITY`, overwrite on save, horizon release, complete branches only. Re-run Task 1's scenarios with a non-binding capacity: same results.
- [x] **Task 3 — Arrivals (AC1.1, AC1.7).** Split creation and delivery; Stored branches; connection; Collecting arrivals.
- [x] **Task 4 — Eviction (AC1.4–AC1.6, AC1.8).** Victim orders, walk, both triggers, `LOCAL`, the Q1–Q6 switches.
- [x] **Task 5 — Properties, witnesses and scenarios (AC2).** Size the instances by their witnesses, then run them in parallel, one process per instance and seed.
- [x] **Task 6 — Results.** A table per question: instance, seeds, runs, result, counterexample. Draft Q1–Q6 with reasoning and rejected alternatives; put them to the Project Lead one at a time.
- [x] **Task 7 — Closure (AC3).** Re-run the final rule set; README (model table, instances, a Story 9.8 paragraph); KB PR; amend Story 9.6 in `epics.md`; mark deferred-work 108, 359, 362, 469 and 718 with the outcome (they stay owned by 9.6).

## Dev Notes

### Model map (`blocktree.qnt` @ `1b76ce9`)

| Part | Today | This story |
|---|---|---|
| `receiveBlock` | creates and delivers in one step; parent must be retained | split (F5) |
| `reuse` | drops any freed block's bytes at any time | becomes the overwrite inside a save (F7); keep a free-standing form only if a scenario needs it |
| `reclaimed`, `withinBound`, `forkSeq` | FR58 sweep, judged on `path` | keep; add DEC-208's Stored-fragment rule |
| `enterReady`, `restartTree`, `restartPick` | FR59 / FR2 on `disk` | keep the head-mark rule; add completeness and the tip bound (Q6) |
| `finalsOf`, `localFinality` | FR40 over `store` | a released `final` block must stay in the ghost `finals` and on `activeHead.path` |
| `held`, `lifted`, round helpers | FR70 / FR71 | remove |

`path` holds the ids of all ancestors whether or not they are retained. That is why release and eviction can change `store` without touching `path`, and also why a missing ancestor is invisible unless completeness is checked.

### Code the model must match (`moonblokz-blockchain` @ `e4e8240`; cite by function, DEC-266)

- `chain_heads.rs`: `evict_one`, `select_eviction_victim`, `insert_head`, `on_block_admitted`, `resolve_pending_tails`, `rebuild_from_blocks`.
- `api/admission.rs`: `tier1_admit_at` (parent resolution), `admit_resolved` (slot, judgement, save, commit, then `chain_heads`). An eviction at the slot step happens **before** the block's verdict, so a block that then fails has already cost a branch. The model has only valid blocks; note this for 9.6.
- `api/window.rs`: `reclaim_out_of_bound`, `advance_snake_chain_tail`, `release_beyond_horizon`.
- `api/creation.rs` `holds_own_child`; `api/sibling.rs` `sibling_due`; `api/restart.rs` `rebuild_block_tree_from_storage`.
- Node profile (`moonblokz-node-rp2040` `profile.rs`): `MAX_BLOCKS` 604, `MAX_BRANCH_COUNT` 40; with `W = 504`, `H = 50` that is exactly `W + 2·H`.

### Sizing hints

- `W = 4`, `H = 2` gives `CAPACITY ≥ 8`; `W = 3`, `H = 2` gives 7 and fills sooner. Judge the size by the witnesses, not by the step count.
- Today's nondeterministic picks (3 values × 2 sizes × `MAX_BLOCKS` hashes) waste many steps on disabled actions. Narrow the choices before raising the sample count.
- `H = 2` is below the protocol's `H ≥ 3`. Confirm any counterexample at `H = 3` before it goes into a decision: `lifecycle.qnt` had small-`H` artifacts.
- State a counterexample's preconditions and add an off-condition control before proposing a fix (Story 9.5 D6).

### Commands

```sh
quint typecheck blocktree.qnt
quint test blocktree.qnt --main <instance>
quint run blocktree.qnt --main <instance> --invariant safety --max-steps <n> --max-samples 3000 --seed 0x9801 --backend=rust
```

Quint 0.35.0 with its Rust evaluator, Apalache 0.62.4 and Java 25 are installed. `quint verify` is optional here; use it on a small instance if random runs stay inconclusive. Record exit codes with every run.

### KB scope (update in Task 7)

- `moonblokz-blockchain-security-model.md`: "Local finality" and "Equivocation accountability" rows (F4), the formal-model results, §3 for residuals.
- `moonblokz-blockchain-operating-model.md`: the two `→ deleted` rows for FR19 and FR57 and flow row 8, only where a decision changes the rule; they stay "not built (9.6)".
- PRD FR19, FR57 and the Provenance, for each rule change; decision register; risk register AR-002 (F3), AR-009 (Q3), AR-030 (Q6).

### Previous story intelligence (9.5)

- A random run that does not reach a case proves nothing: 9.5's dense loss appeared only at the worst alignment, in a scenario.
- Keep switched-off variants as named instances: they document why a rule exists.
- The Project Lead takes decisions one at a time and expects a clear recommendation.

### References

- `_bmad-output/planning-artifacts/epics.md`: Stories 9.6, 9.8, 9.9; rows E9-13, E9-14.
- Decision register: DEC-154, 188, 200, 206, 208, 274, 464, 467–469, 485, 486, 503, 508, 509, 522–524, 534.
- `deferred-work.md`: 108, 359, 362, 469, 718.

## Dev Agent Record

### Agent Model Used

### Debug Log References

### Completion Notes List

- Dev-story, model findings beyond F1–F10:
  - The proposed rules first ran 250–700 samples per instance and held; at 3000 samples every slot-bound instance violated them. Cause: with only a waiting child evictable, the arriving parent takes the child's branch. Refusing the parent instead would stop the node, so the property was too strong; the rule was missing an order. Now a waiting child goes before an own block.
  - `headExtensionAdmits` could not see a refused extension that had waiting children (it probed with an imaginary childless block). It now also reads the `extensionRefused` note.
  - An own block that is refused is never emitted (`Creation::Refused`); the model first counted it as signed, a false self-twin.
  - Q7 was found by `noLeadRefused`. `W + 3·H` is 654 slots at the defaults; the RP2040 storage region holds 618.

- 2026-12-22 create-story: context analysis completed; F1 reproduced in a scratch copy, F10's runs done on a copy of the model; no repository changed.

- Final matrix (2026-12-22, model `9145309`, seeds 0x9801 / 0x9802, 3000 runs each, 26 steps, 32 with `H = 3`): `evictionRules` holds on all nine rule-set instances; each variant's result is in the model README's Q table. `blocktreeMarked`, `MarkedW6`, `FallbackKeep` hold `safety`; `Decay`, `Ranked` violate it as expected; `Fallback` holds at this size and is violated at 30 000 runs of 16 steps (seed 0x9803, on the AC0 model).
- Ratified rule set re-run (AC3.2; model `75ce0e6`, same seeds and sizes): `evictionRules` holds on all nine instances; every rejected variant behaves as in the README table. `evictYieldAny`'s twin was found by its scenario only this time. Tip trimming is reached in 1.7–2.3 % of the runs at `W + 2·H` slots, at most 0.1 % at `W + 3·H` (witness `sawTipTrimmed`, run on the model with that ghost added, same results).
- Q5, corrected by the first full matrix: an own branch yields only to an extension of the active head. Yielded to a rival, its parent was still active and the node signed on it again (`evictYieldAny`).
- Q7: `W + 3·H` does not guarantee room either, because the node's own exempt branches take slots (`evictRoom3H`). It would cost 2 600 B static RAM (50 × 52 B) of about 20.7 KB margin, and 72 KB of the code region (computed, not measured).

### File List

- `moonblokz-model`: `blocktree.qnt`, `README.md` (PR #11)
- `moonblokz-info`: decision register (DEC-554..DEC-561), PRD, FR index, operating model, algorithm summary, architecture, risk register, security model, system constraints
- `_bmad-output`: `epics.md` (Story 9.6), `deferred-work.md` (108, 359, 362, 469, 718)

### Review Findings

Code review 2026-12-22 (model `75ce0e6` + its last commit, KB branch `story-9-8-eviction-model`; Blind Hunter, Edge Case Hunter, Acceptance Auditor). 7 decision-needed, 15 patch.

- [x] [Review][Decision] RD1 — RATIFIED (a) by the Project Lead 2026-12-22: over a matured chain (marked top at least `W − 1`) one branch holding a block marked at the marked top (the one on FR2's pick, else the lowest hash) is never the victim either, at a restart and in Collecting; DEC-559 amended, owner 9.9; both traces become scenarios. Without the maturity condition the kept entry pushed an own branch out on a young chain and gave a self-twin; over a matured chain that residual stays when own branches fill the table. Rejected: (b) carrying the marked top through the restart only (does not cover Collecting); (c) keeping every block marked at the top (more entries); (d) a residual (weakens `final`). — The ratified DEC-559 can lose a `final` block. It keeps only FR2's pick; when the highest head-marked block is evicted, the marked top falls, the head-mark rule (DEC-467) no longer applies and FR2 may take a heavier but shorter branch. Two confirmed traces with `MAX_HEADS = 3`, `W = 4`, `H = 2`: a restart after a crash between a switch and its mark, with four tips on disk (`evictHeads`); Collecting without a crash, foreign blocks only (`evictHeadsCollect`). Off-condition control: without the head bound both stay safe. The random matrix did not find them. Candidate: also keep one block marked at the marked top.
- [x] [Review][Decision] RD2 — RATIFIED (a) by the Project Lead 2026-12-22: when the block table needs a slot, a Stored branch gives up only its tip block, as an ordinary victim too; a `chain_heads` eviction still takes the whole branch (one block frees no entry). DEC-560 and DEC-556 amended, owner 9.6; `eTrimLostTest` / `eTrimControlTest` become scenarios, `fragmentGoesTest` changes. Cost: a forged fragment leaves block by block. Rejected: (b) refusing an arriving orphan that would rank first (a forged nearer fragment would keep the honest rival's tip out); (c) a residual (recovery after a split would depend on the rival's block rate). — Trimming (DEC-560) loses its progress when the rival chain grows: the new tip is an unrelated orphan, and the half-collected fragment, as the only ordinary Stored victim, goes whole (`eTrimLostTest`; control `eTrimControlTest`). Candidate: a Stored branch always gives up only its tip block when a slot is needed. It changes `fragmentGoesTest`.
- [x] [Review][Decision] RD3 — RATIFIED (a) by the Project Lead 2026-12-22: a stored child of the active head ranks as Connected with the active branch's value in the eviction order (new DEC, owner 9.6, code tests); no new exemption. When such a child is evicted and leaves the active head childless, its entry returns to the active head; the DEC-554 / DEC-558 wording is corrected. Rejected: (b) a full exemption (several such children, one more no-victim case); (c) a residual (full tables could delay the chain). — A pacing-held child of the active head (FR9) takes over the head's `chain_heads` entry (`on_block_admitted`, event (i)). A second extension then needs an entry of its own, and the held child is itself an eviction candidate whose loss leaves the active head unindexed. DEC-554 / DEC-558 state that an extension needs no head entry. The model promotes at once and cannot show it. By code reading.
- [x] [Review][Decision] RD4 — RATIFIED (a) by the Project Lead 2026-12-22: no new rule. RD1's kept marked branch survives a failed FR3 pass over a matured chain (scenario: `DEC-559` as it stands loses #3, amended it stays); the young chain, and every chain until 9.9 builds the marks, is a residual (re-acquisition, no `final` block there once matured rules hold). The model's `restartFail` gets the head bound and the scenario. Rejected: (b) a second rebuild without the offender (must remember offenders, one more full scan); (c) keeping the second-best branch (does not cover two bad branches). — A restart keeps one pick; when its FR3 pass fails, the old active chain may already be evicted. The model's `restartFail` ignores the head bound (gap confirmed: more than `MAX_HEADS` tips remain); the loss itself is reasoned.
- [x] [Review][Decision] RD5 — RATIFIED (a) by the Project Lead 2026-12-22, narrowed the same day: only when the **block table** needs a slot; for a head entry the arriving block is refused instead (a random trace: one foreign orphan in a short Collecting took an own branch at a full `chain_heads`, and the node signed a second child of the parent). In Collecting, as at a restart, a branch with an own block goes last instead of never (the own-block exemption holds in Ready only); the phase table goes into the rules and the 9.6 ACs (new DEC). Ready: own exempt except DEC-558, Stored before Connected, a Stored branch gives its tip at the block table. Collecting and restart: lowest `head_sequence` first, the whole branch, own last; FR2's pick and one marked top branch kept (RD1); the arriving block's parent branch kept (Collecting). Reasoning: with the exemption an incomplete old fragment with an own block near its top holds its slots forever, nothing reclaims in Collecting, and the `W + H` blocks of the new chain may never fit (reasoned, not modelled). Residual: a later second signature on the same parent, as at a restart. Rejected: (b) exempt in Collecting too. — The phase of each rule is not stated. In the model an own block is exempt in Collecting (the 9.6 AC says "last; the bound is hard"), and tip trimming and the own-branch yield exist only in Ready.
- [x] [Review][Decision] RD6 — RATIFIED (c) with an addition by the Project Lead 2026-12-22: the eviction may come before the block's judgement; both victims (slot and head entry) are chosen before anything is deleted, and without one the block is refused with nothing changed (new DEC, owner 9.6; closes the F8 note). Reasoning (Project Lead's objection): after an invalid block the freed slot stays free, so the next one evicts nothing — at most one loss per time the table fills, no more than a valid block or an orphan costs (DEC-556); for an own branch the next valid extension would take the same branch. Rejected: (a) lending the victim's entry during the judgement (more code for little); (b) one slot always free (a slot less). — The own branch yields (DEC-558) before the extension is judged: an invalid child of the head, which any registered node can sign, removes the node's record of its own signature.
- [x] [Review][Decision] RD7 — RATIFIED by the Project Lead 2026-12-22: a branch waits for the arriving block when it descends from it (in the code: a Stored entry whose missing-parent hash is the block's), and gives its tip only as a last resort; DEC-558's own branch is the one forking lowest (a Stored one by its lowest held block), then the lowest tip sequence, then the lowest hash, and an own branch that waits for the block goes last of all (its loss would let the node sign a second child of its new head; reasoned, not reached in the runs). DEC-555 and DEC-558 amended, owner 9.6. Rejected: the direct child only (`zForkTest`: the winning tip is lost), the waiting own branch first (as modelled). — "Waits for the arriving block" and "forks lowest" are ambiguous: the model tests a direct child only, so a waiting branch that forks above it is an ordinary victim (`zForkTest`: the heavier tip goes before an unrelated Connected branch); DEC-558 names no tie-break and no order for a waiting own branch.
- [x] [Review][Patch] P1 FR70 and its index row, AR-002's paragraph and security model §2 (l. 33) still state the old own-block exemption as absolute
- [x] [Review][Patch] P2 FR19's normative "Bounded chain_heads eviction" paragraph and its index row carry none of DEC-554..DEC-559
- [x] [Review][Patch] P3 Concept l. 399 and algorithm summary Algorithm 20 state the old rules
- [x] [Review][Patch] P4 Security model §3 lacks the eviction residuals (DEC-556, DEC-558, DEC-560)
- [x] [Review][Patch] P5 "Tips are counted after the merge" (D17) has no decision row and is not in FR19
- [x] [Review][Patch] P6 `leads` / `leadRefused` miss a block that wins through the branch waiting on it, and a trimmed winning tip; re-measure the table sizes with the corrected note
- [x] [Review][Patch] P7 `ownYielded` masks a wrong own eviction by an extension (`zOwnMaskTest`); own branches dropped by a rebuild leave no note
- [x] [Review][Patch] P8 `noNeedlessEviction`, `parentEvicted`, `activeEvicted` cannot fail under the ratified rules: README must call them switch detectors
- [x] [Review][Patch] P9 `evictMergeLate` also changes `kin`; `rebuild: 0` switches three things; `rebuildEviction` fires without an eviction
- [x] [Review][Patch] P10 No scenario trims or yields at `W + 3·H`; the README claims scenarios carry that evidence
- [x] [Review][Patch] P11 Rejected variants ran at `H = 2` only: run the key ones at `H = 3`
- [x] [Review][Patch] P12 README: `blocktreeFallback` holds in the recorded runs, `blocktreeHighestTip` missing from the list, "at most 0.1 %" was 0.13 %, `evictRoom3HH3` had no refusal at all, "proposed rules"
- [x] [Review][Patch] P13 Model comments: "Q1–Q6", "table is full" (head table), the refused own block's missing note, unused `evictionRulesRoom`
- [x] [Review][Patch] P14 KB: "prune" in DEC-559, 604 → 654 notes in the configuration specification
- [x] [Review][Patch] P15 epics: 9.9's open Q6 condition is decided; 9.6 gains ACs for choosing both victims before any change, the configuration-index follow-up in `evict_one`, the own-block check's cost and failed read, and the trimmed branch's `branch_value`

**Resolution (2026-12-22).** All decisions and P1–P15 applied: model `914c210`, KB (DEC-554, 555, 556, 558, 559, 560 amended; DEC-562 held child, DEC-563 phases, DEC-564 both victims first, DEC-565 tips after the merge), epics 9.6 and 9.9, deferred-work. Re-run: every scenario test passes; the nine ratified instances hold `evictionRules` in 2 × 3000 runs (seeds `0x9881`, `0x9882`); variants fail as listed in the model's README, except `evictRebuild2` / `evictRebuild2Collect` (DEC-559 as first ratified), which only the scenarios catch. A first run of the matrix found the RD5 residual (an own block lost for a slot in Collecting, then a second signature); `evictionRules` now tolerates a twin only after such an accepted loss (`noSelfTwinButLost`), and `ownLostTwinTest` pins it. P10: with `H = 2` own branches cannot fill the `W + 3·H` slots, so no yield scenario exists there. P11: seven variants re-run at `H = 3`; `evictYieldAny` held at that seed; the rest ran at `H = 2` only. Choices made without asking are listed on the review page (`story-9-8-review.html`).

### Change Log

- 2026-12-22: story created (ready-for-dev; D1–D3 await ratification).
- 2026-12-22: D1 ratified (a).
- 2026-12-22: D2 ratified (a); F2 reproduced.
- 2026-12-22: D3 ratified (a); dev-story started.
- 2026-12-22: DEC-554..DEC-561 assigned; Story 9.6 amended; KB PR opened; review.
- 2026-12-22: model draft PR #11; Q1 ratified (a).
- 2026-12-22: Q2 ratified (a).
- 2026-12-22: Q7 ratified (c): tip trimming and 654 slots; final matrix re-run.
- 2026-12-22: Q6 ratified (a) with the 9.6 / 9.9 split.
- 2026-12-22: Q5 ratified (a).
- 2026-12-22: Q4 ratified (a) with the head-table addition; `ownForkTest` added.
- 2026-12-22: Q3 ratified (a); `fragmentTest`, `fragmentGoesTest` added.
- 2026-12-22: code review: 7 decision-needed, 15 patch.
- 2026-12-22: RD1–RD7 ratified, all patches applied, matrix re-run; done.
