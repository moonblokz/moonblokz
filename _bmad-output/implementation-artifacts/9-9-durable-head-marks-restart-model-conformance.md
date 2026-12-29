# Story 9.9: Durable Head Marks at Restart and Model Conformance (FR59, FR2; AR-030)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1–D6 are RATIFIED (2026-12-23): (a), (a), (a), (b), (a), (a) → DEC-581..586 at Task 0.**
>
> **Register numbers.** Next free: **DEC-581** and **O-058**, as recorded when Story 9.7 was merged (2026-12-23). Re-verify against the register and `_bmad-output` before use.
>
> **Baselines (2026-12-23, `main`, clean):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-storage` | `7270b6b` | The mark in the slot: program, read, survive a neighbour's write |
> | `moonblokz-blockchain` | `277327a` | Marking, the head-mark rule, the rewrite, the release of a corrupt slot, tests |
> | `moonblokz-model` | `42ac851` | The increment, on branch `story-9-9-head-marks` (uncommitted) |
> | `moonblokz-info` | `563acdf` | Decision rows, PRD, storage PRD, completion rows |
> | `moonblokz-node-rp2040` | `547a5c9` | The probe's storage implementations, footprint, board check |
> | `moonblokz-node-runtime` | `80ffc3b` | No change expected |

## Story

As a node operator,
I want a restarted node to find the chain it was on, a corrupt block slot to be replaced from the network, and the restart rules checked against the formal model,
so that a confirmation the node once reported as `final` survives every restart over an intact store (FR59, FR2, FR40; AR-030).

## Context

FR2 at a restart is DEC-464's today: it ranks everything the store still holds. That includes heavier but shorter branches the node never adopted, and branches it had deleted, because a freed slot keeps its bytes until it is reused. Resuming on one of them can rewind a `final` block (AR-030). DEC-467, 469, 485, 486 and 559 decided the cure, durable head marks. Nothing of it is built. DEC-320 (a corrupt slot is replaced from the network) is decided and not built either.

### Findings of create-story

Each says how it was established.

- **F1 — The slot has no free byte for the mark.** *Code reading and arithmetic.* DEC-467 puts the mark in "one byte of the slot outside its hash". A slot is 2015 B block + 1 B flag + 32 B SHA-256 = 2048 B, two per 4096 B sector. DEC-419 and DEC-427 had already given the last byte to the flag when DEC-467 was decided. See D1.
- **F2 — "In its own write" can mark a block that never becomes head.** *Code reading and model.* `admission.rs` judges an extension, saves it (`persist`), and only then applies it (`commit_block`), which can still fail as evidence. The block leaves the tree, but its bytes stay, with the mark. At the next restart it raises the marked top, its pass fails, and DEC-469 takes the marks of the intact chain away. See D2.
- **F3 — DEC-469 as worded can cost a `final` block.** *Model, Story 9.7 F8.* An invalid heavier rival whose bytes survived is picked at a restart and fails. Rewriting the marks then lets a shorter, heavier branch win (`retryRestartClear` `invalidRivalTest`). Keeping them is safe. See D3.
- **F4 — Releasing a corrupt slot of the active chain loses a `final` block without any crash.** *Model.* The hole sends the node to Collecting, and if the slot was the head's, the marked top falls with it (`slotReleased` `headSlotTest`; the random run violates `localFinality`, `restartKeepsWeight` and `finalNeverDisputed` within seconds). The conditions: the head's own slot, and a heavier branch exactly one block shorter. See D4.
- **F5 — A young chain can lose its better branch at a restart.** *Model; already accepted.* With more tips than `MAX_BRANCH_COUNT` and the marked top below `W − 1`, only FR2's pick is kept. If the pick is invalid, the old head's branch has already gone. No block is `final` yet, and the branch is fetched again. DEC-559 lists this residual. The control: over a matured chain the same instance holds.
- **F6 — The head-mark rule belongs to every FR2 evaluation in Collecting, not only the restart's.** *Code reading.* `evaluate_stopping_condition` runs again at each admission, and `plan_eviction` calls it for its pick. If only the first evaluation knew the marks, a later one could choose the branch the rule excludes.
- **F7 — The epic's wording drops too much.** *Model against text.* "Every block that is neither ancestor nor descendant is dropped" would also drop a fragment whose missing parent lies above the block `H` below the marked top. Such a fragment can still connect inside the bound. The model keeps it (`restartTree`), and so does Ready's reclaim. AC3 follows the model; PRD FR59 gets the sentence.
- **F8 — The model's `W = 4`, `H = 2` traces cannot run on the module.** *Code reading.* `check_window_horizon` in `moonblokz-configuration` accepts only `H ≥ 3`, and `W` a multiple of the clean-slot spacing (3 at `H = 3`). `W = 6`, `H = 3` qualifies. See D5.
- **F9 — DEC-559 can keep the wrong one of two marked branches.** *Model.* After a switch between heads of equal height, two branches carry a block at the marked top: the old head's and the one it left. DEC-559 keeps the lowest hash (or the one on the pick), which can be the lighter one. If FR2's pick then proves invalid, the node resumes on the lighter branch. No `final` block is lost. The conditions: a matured chain, more tips than `MAX_BRANCH_COUNT` at a restart, two marked branches at the top, an invalid heaviest branch. It never showed before because no earlier instance combined invalid blocks with a bound on the tips. See D6.

### Model increment (DEC-509; `moonblokz-model` `blocktree.qnt`)

Run 2026-12-23, before the decisions, on `42ac851` plus the branch's change. Three new constants: `LATE` (D2), `WIPE_MARKED` (D3), `LOST` (D4). New actions: a block refused after its save, a slot that fails its check, its release or repair.

| Rule | Instance | Result |
|---|---|---|
| D2 (a) with D3 (a) | `markLate`, `markLateH3`, `markLateW6` | `safety` and `markedTopIsHead` hold |
| The same with D6 (a), both tables bound, Collecting phases | `markLateEvict` | `evictionSafety` holds (F5's young-chain case exempt) |
| The same with D6 (b), DEC-559's choice | `markLateEvictHash` | `restartKeepsWeight` violated (F9): `twoMarkedTopsTest`, and one random run in about 5000 |
| D2 (b), the mark in the block's own write | `markOwnWrite` | `markedTopIsHead` violated within a second; `refusedAfterSaveLosesFinalTest` shows the lost `final` block |
| D4 (b), release, Collecting, the remaining marks kept, no guarantee for earlier `final` blocks (ratified) | `slotLost`, `slotLostH3`, `slotLostW6` | `safety` and `markedTopIsHead` hold; so do blocks that become `final` after the return |
| D4 (a), repair in place | `slotRepaired`, `slotRepairedH3` | `safety` and `markedTopIsHead` hold |
| D4 (b) with the guarantee still asked for | `slotReleased` | violated within a second (F4) |

- **Random runs without a violation.** `markLate`, `markLateH3`, `slotRepaired`, `slotRepairedH3`: 4 × 1500 (26 and 32 steps). `markLateW6`: 2 × 1000 (40 steps) and 2 × 1500 (32). `markLateEvict`: 4 × 2000 (32 steps). D6 (a) without invalid blocks keeps `evictionRules`: `evictBothCollect` and `evictHeadsCollect` with `rebuild: 4`, 2 × 2000 each (a scratch copy). Seeds `0x9901` to `0x9907`.
- **How strong this is for D6.** With DEC-559's choice about 5000 runs gave one violation, so 8000 clean runs alone prove little. The directed `twoMarkedTopsTest` is the evidence: the same blocks end on the lighter head under (b) and on the old head under (a).
- **Regression on the changed file.** All 97 scenario tests pass (the four of `slotLost` were added with D4). Nine earlier instances ran again with their own property, 2 × 1500 runs each, no violation: `blocktreeMarked`, `blocktreeMarkedW6`, `blocktreeFallbackKeep`, `evictBoth`, `evictBothCollect`, `evictHeadsCollect`, `evictHeadsFail`, `retryAll`, `retryAllH3`. That is half the usual run count per instance; dev-story repeats them at 2 × 3000 before the model PR.
- **Two defects of the model itself, fixed.** The re-entry to Collecting could run while marks were being rewritten, and the new refused-block action ignored the slot capacity. The first was there before this story, but no earlier instance combined the two phases, so no earlier result depends on it.
- **Outside the model:** a local read failure inside a walk; a failed mark program; a second bad slot in the random runs while the node is in Collecting (one scenario has it).

## Acceptance Criteria

*Written for the ratified D1–D6. AC3.1, AC3.5, AC4.2, AC5.1, AC5.2 and AC5.3 reworded by the code review (DEC-587..DEC-590).*

**AC1 — The mark in storage (D1).**
1. Given a saved slot, when its mark is programmed, then the block, the flag and the hash read back unchanged, and the slot reads as marked. No erase happens.
2. The mark survives a save into the neighbour slot of the same sector. A save into the marked slot itself clears it.
3. A slot reads as marked when at least four of its seven mark bits are zero. Reading it costs one byte and no hash.
4. The flag stays under the hash: a flipped flag bit is still an `IntegrityFailure`.
5. The memory backend behaves the same. The mock flash programs like NOR flash (a write can only clear bits), so a test can tell a program from a rewrite.
6. Checked on a board: a slot is saved, marked, power-cycled and read back, in both slots of a sector.

**AC2 — Every active head is marked (D2).**
1. When any call returns in Ready, the active head's slot is marked. A test drives each head move: extension, continuation, switch, promotion of a fragment, pacing release, own evidence, sibling, replay, re-entry, restart, genesis.
2. A block that is refused after its save is never marked.
3. When programming fails, the call's outcome does not change, and the next call tries again.

**AC3 — The head-mark rule (DEC-467, DEC-485, DEC-559; F6, F7).**
1. Given marks whose top is at least `W − 1`, when FR2 is evaluated in Collecting, at a restart or later, then no block is a candidate that forks from the marked chain below the block `H` under the marked top; a rebuild of `chain_heads` drops such blocks, a later evaluation only leaves them out, as the model does. A fragment whose missing parent lies above that block stays. With a gap in the marked chain above that block only the height binds (DEC-588). FR2 takes the best head by DEC-464's order among tips at or above the marked top.
2. Without such marks FR2 is DEC-464's, unchanged.
3. AR-030's two scenarios resume on the old head: a heavier but shorter branch, and a branch whose bytes survived in a freed slot. Both tests fail on `main`.
4. After a failed switch restore the marks stay and the same rule applies (DEC-205, DEC-485).
5. With more tips than `MAX_BRANCH_COUNT`, or at an eviction in Collecting, one branch with a block at the marked top is never the victim: the best of them by the FR21 order. At a rebuild the branches the marks exclude go before the bound is applied; at an arrival they are ordinary victims. Two marked branches without a common ancestor are compared each down to its own gap (DEC-588).

**AC4 — When the marks go (DEC-469, D3).**
1. Given a failed FR3 pass whose deletion takes no marked block, then no mark is rewritten and FR2 picks again under the same marks.
2. Given a deletion that takes a marked block, then every marked slot, freed ones included, is rewritten without its mark before the node next enters Ready, and the node acquires like a joiner. A slot that cannot be read or written keeps its mark (DEC-589).
3. A crash between two of these rewrites leaves no mark above the head the node next resumes on.
4. A local failure never rewrites a mark.

**AC5 — A corrupt slot is released and fetched again (DEC-320, D4).**
1. Given a read that returns `IntegrityFailure`, at any read site, then before the call returns that block's slot is released; one noted by a query or by the genesis call waits for the next state-changing call (DEC-588). Its children stay as fragments and ask for it as for any missing parent (FR19).
2. If the block was on the active chain, the node goes to Collecting in the same call, over what is left of its tree, and if FR2 still has a pick the next tick, asked for at once, re-enters (DEC-587). If not, it stays Ready, and every tip keeps its `chain_heads` entry (DEC-590).
3. The marks of the other slots stay and bind FR2 as in AC3. With an inner slot lost, the node waits for the block and resumes on its old head. With the head's slot lost, the marked top falls to the next marked block, or there is none (DEC-588).
4. In Collecting, a slot that fails in the FR3 pass is released too, and the block that comes back completes the candidate.
5. Any number of bad slots follows the same rule. A node that lost all of them behaves as a joiner.
6. After the return to Ready every derived projection equals that of a node that never lost the slot. One test loses the slot of a seed source, one the slot of a block with unspent UTXO outputs.
7. A `BackendIo` error releases nothing.
8. The two error arms that are distinct but do the same thing (`window.rs`, `creator_of_retained`) are simplified or get their use.

**AC6 — Model conformance (D5).**
1. Each named restart scenario of the model runs on the module with real blocks, and head, marked blocks, retained blocks and `final` blocks match after every step.
2. A committed corpus of random traces from `markLateW6` checks the restart's choice: for each restart step, the retained tree and the pick match the model's. It runs under `cargo test`.
3. The mapping from model terms to the fixtures is written down once. A mismatch is ruled a module or a model defect before the story closes.
4. A mutant of the module that skips the head-mark rule fails both parts.

**AC7 — Quality.** The DEC-255 matrix per scheme, Miri `init_`, the storage crate's own gates per backend, a mutation run (Task 8), the footprint against `main` in the same path with the node ELF's deepest task poll per scheme. The FR5 delete-set buffer shares no frame with `marked` (D40). All logged with exit codes.

## Decisions

Checked against system-constraints §0.1 (DEC-139).

### D1 — Where does the mark live? (F1; amends DEC-467, DEC-486, DEC-427)

- **(a) In the seven unused bits of the flag byte (recommended).** A save writes `0xFE` plus the flag. Marking programs the seven upper bits to zero and leaves the flag bit alone. The hash covers the flag's value, not the raw byte, so a mark does not break it. Marked means at least four of the seven bits are zero. Reasoning: it needs no byte, no format change in the block and no second erase. A wrong reading needs four flipped bits in either direction; DEC-486 had five and four.
- **(b) A smaller block, 2014 B.** Rejected: it changes the block size limit, the radio limits and every derived figure for one byte (DEC-419 has just settled them).
- **(c) A 31-byte hash.** Rejected already in DEC-419.
- **(d) A separate sector for marks.** Rejected already in DEC-467: a fixed position that wears out, and a second place that must agree with the slot.
- **What the flash datasheet says.** Read for the W25Q64JV, a sibling of the 2 MB part: a page program may write less than a page without touching its other bytes, it works on "previously erased" locations, and no limit on the number of partial programs is given. (a) programs a byte whose flag bit may already be zero; clearing the other bits of such a byte is common practice on NOR flash, but the datasheet does not promise it. The 2 MB part's own datasheet was not read. AC1.6 is the check; if it fails, D1 is reopened. Marking programs `0x01`, so the flag bit itself is never programmed again.

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-581

### D2 — When is a head marked? (F2; amends DEC-467)

- **(a) Once, at the end of every call (recommended).** If the node is Ready and its head is not marked, the mark is programmed before the call returns. Reasoning: one place covers every way the head can move, and only a true head is ever marked. A head that moves several times in a call costs one program. A failed program is retried by the next call without extra state. The model holds. Cost: one page program (typically under 1 ms, at most 3 ms by the datasheet) per head move, where DEC-467 had none for an extension.
- **(b) An extension in its own write, every other move by a program (DEC-467 as decided).** Rejected: it marks blocks that never become head (F2), and it needs a call at each of the head-move sites.
- **A crash between the save and the mark** leaves the marked top one lower. That is safe: the call had not returned, so nothing was reported from the new head (`crashBeforeMarkTest`).

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-582

### D3 — When are the marks rewritten? (F3; narrows DEC-469)

- **(a) Only when the FR5 deletion takes a marked block (recommended).** Otherwise the marks stay and FR2 picks again. Reasoning: a failed block that was never active says nothing about the chain the node was on. If a block of that chain itself is invalid, the marks describe a chain the node can no longer have, and keeping them could exclude the network's chain for good.
- **(b) On every failed pass over the pick (DEC-469 as worded).** Rejected: it loses a `final` block to an invalid rival (F3).
- **(c) Never rewrite.** Tempting, because with D2 (a) a marked block has already passed Tier 3 on this node. It can fail later only after a changed rule set or a fault in the node itself. Rejected: in that case the node would stay in Collecting with no way out, and "rare" is no bound (DEC-139).
- **Cost of (a):** a one-byte read per deleted block; the rewrite itself only in the case above, up to one sector write per marked slot. A crash between two rewrites is safe (DEC-485, model).

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-583

### D4 — What happens to a corrupt slot? (F4; details DEC-320 and DEC-525)

**Turned round on the Project Lead's objection, 2026-12-23.** The first version recommended the repair in place, because a release on the active chain can lose a `final` block. The objection: finality does not cover a local fault, and a node whose store fails should fall back to Collecting and trust the network; a repair in place also leaves open how many bad slots a Ready node may carry. Both hold. The security model §1 and §2 already say that a node whose store no longer yields its chain acquires like a joiner, without a guarantee for its earlier `final` confirmations.

- **(b) Release the slot and fetch the block again; on the active chain by way of Collecting; the marks that are left stay (ratified).** Reasoning: one rule for any number of bad slots, down to an empty store, which is a joiner. A slot off the active chain is released without leaving Ready, because the node's own chain is whole. Every read of a held block succeeds or the block goes, so the permanent stalls of `deferred-work.md` 461 and 473 end.
- **Why the marks stay.** They exclude the network's chain only if it forks more than `H` below the marked top, where an intact node could not follow either (AR-016). Rewriting them would let one bad inner slot send the node to a heavier, shorter branch in its own store before the network has answered (`innerSlotWaitsTest`), and would cost up to one sector write per block of the window. Marks go with their slots, so the more is lost, the less they bind.
- **(a) Repair in place, the block kept in the tree.** Rejected: see above.
- **(c) Release off the active chain, repair on it.** Rejected: two mechanisms for one fault.
- **Cost.** Until it is Ready again the node creates and supports nothing, and its mempool restarts empty, also for a single bad slot.
- **Residuals.** (1) If the slot held the node's own newest block, the node can become Ready below it and sign a second child of the same parent before its own block comes back. The class DEC-563 accepts for an eviction. (2) A worn-out sector fails again when its slot is reused.
- **Model:** `slotLost`, `slotLostH3`, `slotLostW6`, 2 × 1200 runs each (32 steps), no violation. At `W = 6` fewer than 1 % of the traces reach a new `final` block after the return, so the scenarios carry that case. Own blocks are not in these instances (residual 1 is by reading).

**RATIFIED (b), the remaining marks kept** — Project Lead, 2026-12-23 → DEC-584

### D5 — How much of the module do the model's traces drive? (F8; amends the epic's AC)

- **(a) Named scenarios through the full module, random traces through the restart's choice (recommended).** The named scenarios are written with real, valid blocks. For the random corpus, the test builds the block table and the marks of each restart step and compares the retained tree and the pick. Reasoning: the model gives every block an arbitrary value and creator. The module accepts only blocks whose creator, vote count and kind follow from the chain before them, so most random traces have no valid real counterpart. The restart's choice reads only header claims and marks, so there any trace can be mapped exactly. That choice is what AR-030 is about.
- **(b) Every random trace through the full module, as the epic words it.** Rejected: it needs a filter that keeps only the traces with a valid counterpart, or a test hook that switches validation off. The first keeps few traces and hides which ones it lost; the second tests a module that does not exist.
- **(c) Named scenarios only.** Rejected: random runs found AR-030 and the defects of its first cures.
- **The corpus.** About 5 % of the random `markLateW6` traces reach a matured chain with a fork, so the corpus is chosen by that condition, not taken as it comes. A raw trace is about 350 KB of JSON. A script in `moonblokz-model` turns traces into a small text table that is committed as the fixture, so no JSON dependency enters the crate.

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-585

### D6 — Which marked branch is kept beside FR2's pick? (F9; amends DEC-559)

- **(a) The best by the FR21 order among those with a block at the marked top (recommended).** Reasoning: the node only ever switches to a better head, so of the heads it had at that height the best is the last one, the old head. The kept entry is there to survive a failed pick, so it should be the branch the node was on. `outranks_above` already makes this comparison. Cost: block reads for the marked branches, only when there are too many tips and at least two such branches.
- **(b) The one on the pick, else the lowest hash (DEC-559 as decided).** Rejected: it can drop the old head for a lighter branch (F9). The network then sends the heavier branch again, but if the head has moved on by then, the switch can lie below the bound, and the node stays split.
- **(c) Every branch marked at the top.** Rejected: their number has no bound but the table's, which is the thing that is full.

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-586

## Tasks / Subtasks

- [x] **Task 0 — After ratification** (`moonblokz-info`, branch `story-9-9-head-marks`, draft PR): register rows DEC-581..586; amend DEC-320, 427, 467, 469, 486, 525, 559; PRD FR59, FR2, FR19 with Provenance and the FR index; the new storage requirement next to ST-FR26 with its index. `epics.md` 9.9: the wording of D2, D4, D5, D6 and F7. Commit the model increment with its README section and open its draft PR.
- [x] **Task 1 — Storage (AC1).** `mark_block(idx)` and `is_marked(idx)` in `StorageTrait`; both backends; the flag byte's new values and the hash over the flag's value; NOR behaviour in the mock flash; the golden layout test; the doc examples and every implementation of the trait outside the crate (the blockchain tests' wrappers, the node's footprint probe).
- [x] **Task 2 — Marking (AC2).** At the end of `settle_call` and in genesis. Write the head-move test first.
- [x] **Task 3 — The head-mark rule (AC3).** The marked top and the drop in `rebuild_chain_heads`; the tip filter in `evaluate_stopping_condition`; DEC-559's second kept branch in `rebuild_chain_heads` and `victim_by`. Write AC3.3's two tests first.
- [x] **Task 4 — The rewrite (AC4).** In `recover_from_failed_pass`, in a frame of its own, after the delete set's frame is gone (D40).
- [x] **Task 5 — The corrupt slot (AC5).** First the DEC-511 enumeration: every read site, and what state holds an index of the released block. The failing slot is noted in `read_retained` and at the one raw read in `fact.rs`, and handled once, at the end of the root beside `reenter_if_due`: never inside a walk.
- [x] **Task 6 — Conformance (AC6).** The converter script and the corpus; the replay test; the named scenarios.
- [x] **Task 7 — Deferred items.** The tests for 547 and 676; 461, 462, 473, 541, 880, 896 closed by the release, each with the test that shows it, or left open with a reason.
- [x] **Task 8 — Mutation run.** At least: no mark after each kind of head move; the mark in the save; threshold three and five; the hash over the raw byte; the rule only at the first FR2 evaluation; the tip filter off by one; the fork bound off by one; the gap fragment dropped; the second kept branch missing, or chosen by hash; the rewrite on every failed pass, and never; freed slots left out of the rewrite; a release on `BackendIo`; no Collecting after a release on the active chain, and Collecting after one off it; the marks dropped with the release; the release inside a walk.
- [x] **Task 9 — Gates, footprint, board check (AC1.6, AC7).** Logs in `story-9-9-review.gates.log` with exit codes and head commits. The board check needs hardware; report it as not run if none is connected.
- [x] **Task 10 — Completion.** Test ledger (DEC-402); KB rows; `deferred-work.md` 163, 385, 461, 462, 473, 541, 547, 676, 880, 896; draft PRs against `main`, never stacked; `operating-model-built-check.py` and `terminology-check.py` without findings.

### Review Findings

Code review 2026-12-23 (blockchain `b1f3155`, storage `de06d48`, model `ceb771b`, KB `66e92c6`): Blind Hunter, Edge Case Hunter, Acceptance Auditor.

- [x] [Review][Decision] RD1 — After a release the node can wait without end. The active head's slot is lost, the rest of the chain is complete: no parent is missing, so FR19 asks for nothing, `NextCall` is `Idle`, and FR2 runs only at an admission. The node holds a candidate and does not use it; where it is the only creator, only a restart helps. Run: three ticks `Idle` with an FR2 pick held. The same wait follows a release in Collecting [api/head_mark.rs `release_corrupt_slot`]. **RATIFIED (a) 2026-12-23 → DEC-587:** a release that leaves the node outside Ready with an FR2 pick asks for a call at once, and the next tick re-enters by the existing `reentry_due` path. Rejected: the pass in the same call (every root would carry the FR3 stack); the wait as a residual (a lone creator stops until a restart)
- [x] [Review][Decision] RD2 — A gap in the marked chain weakens the marks, and DEC-584 / DEC-586 do not say so: with the gap less than `H` under the marked top the fork bound is off and only the height binds; `kept_branches` compares two marked branches without a common ancestor each down to its own gap; the part of the chain below the gap is not kept and can be evicted whole (run: 3 blocks, 4 head entries) [api/head_mark.rs `marked_top`, `kept_branches`]. **RATIFIED (a) 2026-12-23 → DEC-588 (details DEC-584, DEC-586):** the code stays, the three are residuals: finality does not cover a fault of the node's own store, and the node follows the network. Rejected: a bound from the highest marked block below the gap and a third kept branch (more code and model for a rare case, and it would hold the node on its own branch where the network has left it)
- [x] [Review][Decision] RD3 — AC4.2 and PRD FR59 ask that every marked slot is rewritten before Ready; `clear_marks` leaves a slot that cannot be read or written and goes on. DEC-583 has the sentence, the ratified D3 has not [api/head_mark.rs `clear_marks`]. **RATIFIED (a) 2026-12-23 → DEC-589 (details DEC-583):** a slot that cannot be read or written keeps its mark; AC4.2 and PRD FR59 say so. The RP2040 flash driver reports only a wrong address, alignment or core, and a corrupt slot's mark counts nowhere. Rejected: staying in Collecting until every mark is gone (one unwritable slot stops the node for good; new state)
- [x] [Review][Decision] RD4 — A release in Ready can leave a tip, even the active head, without a `chain_heads` entry: a lost inner side block adds a tip, and if every side branch is an own (or unreadable) one there is no victim. Run with 4 entries [api/eviction.rs `rebuild_chain_heads`, `victim`]. **RATIFIED (a) 2026-12-23 → DEC-590 (amends DEC-554, DEC-563):** the rebuild after a release in Ready may take an own branch, after all others, as at a restart; the active chain never goes. Rejected: dropping the lower half of the split branch (a deletion rule of its own, own blocks hit too); the untracked tip as a residual (it can be the active head, silently)
- [x] [Review][Decision] RD5 — Three criteria say more than is built: AC3.1 / AC3.5 (a later FR2 evaluation filters the excluded blocks, only a rebuild drops them; the model does the same), AC5.1 (a slot noted by a query or by genesis waits for the next state-changing call), AC5.3 (the marked top falls to the next marked block, not always by one). **RATIFIED (a) 2026-12-23:** the criteria are reworded to what is built; DEC-588 carries the second and the third. Rejected: the code follows the text (more flash writes and table walks, a new model run, and a query cannot release)
- [x] [Review][Patch] P1 — A good new block is deleted because it took the noted slot: the note is an index, and an eviction can note, free and refill the slot in one call. In Ready the node loses its new head and Ready. Run by two layers [api/admission.rs `admit_resolved`]
- [x] [Review][Patch] P2 — `initialize_from_storage` can answer `ResumedReady` for a node that the settling sent to Collecting [api/restart.rs]
- [x] [Review][Patch] P3 — A refusal caused by the corrupt slot still silences the release and creation terms after the slot is gone; run: a due release came 500 s late [api/schedule.rs `settle_call`]
- [x] [Review][Patch] P4 — AC2.2 has no test: a mark written in the save passes the whole suite; the mutants "mark in the save" and "release inside a walk" of Task 8 were not run [api/tests/head_mark.rs]
- [x] [Review][Patch] P5 — Tests that prove less than they say: `the_marks_bind_a_later_evaluation` (no rival inside the bound is accepted), `a_slot_can_turn_corrupt_at_any_read` (half of it cannot fail; the table is never full), `an_arrival_in_collecting_leaves_the_marked_branch` (the two kept branches are one), `a_lost_utxo_block_comes_back_with_its_outputs` (nothing above the lost block) [api/tests/head_mark.rs]
- [x] [Review][Patch] P6 — `a_mark_programs_seven_bits_of_the_flag_byte` does not see an erase [moonblokz-storage backend_rp2040.rs]
- [x] [Review][Patch] P7 — Comments that claim too much: FR2 "never leaves", "every active head's slot", "There is a victim", "No caller reaches this" [api/acquisition.rs, api/head_mark.rs, api/eviction.rs, chain_heads.rs]
- [x] [Review][Patch] P8 — `kept_branches` computes the marked top twice; `condemned()` returns a value nobody reads [api/head_mark.rs, api/tests/head_mark.rs]
- [x] [Review][Patch] P9 — `clear_marks` reads past `read_slot`, so a corrupt held slot is not noted there (AC5.1) [api/head_mark.rs]
- [x] [Review][Patch] P10 — `moonblokz-storage-algorythm.md` still specifies the old flag byte (C1, E3, E4, F6, F7) and lacks the mark; the storage PRD's Provenance calls the board check open
- [x] [Review][Patch] P11 — Conformance (AC6): the `final` blocks are not compared; the corpus has no gap in the marked chain, the case in which the model defect was found; the deviations from the model (`everySlotTest`, `passFailsTest`, value of block #1) are not in the mapping; the mutant without the rule is not in the log
- [x] [Review][Patch] P12 — The record names one head for gates that ran at `2a6f0fa`

Dismissed: 4 (a worn-out sector is reused: a residual of DEC-584; an outcome of `on_tick` that names a block sent before the release: the block is valid; `slotRepaired` not rerun: it was; the `debug_assert!` on a read fault: deferred by Story 9.7's review).

## Dev Notes

### Code map (cite by file and function, DEC-266)

- **`moonblokz-storage/src/backend_rp2040.rs`**: `encode_block_to_slot`, `decode_slot_block`, `write_slot_with_flash`, `write_slot_with_mock`, `read_slot`, `save_block`, `MockFlash::write`; the constants `SLOT_FLAG_OFFSET`, `SLOT_HASH_OFFSET`. **`backend_memory.rs`**, **`lib.rs`** (`StorageTrait`), **`error.rs`** (the code table).
- **`moonblokz-blockchain/src/api/schedule.rs`**: `begin_call`, `settle_call` — the end of every state-changing root but genesis. **`genesis.rs`**: `process_genesis`.
- **`api/acquisition.rs`**: `evaluate_stopping_condition`, `is_acquisition_candidate`, `drive_dominant_chain_acquisition`, `run_processing_pass`, `recover_from_failed_pass`. **`api/eviction.rs`**: `plan_eviction`, `rebuild_chain_heads`, `victim`, `victim_by`.
- **`api/restart.rs`**: `initialize_from_storage`, `rebuild_block_tree_from_storage`. **`api/switch.rs`**: `leave_ready`, `reenter_collecting`.
- **`api/mod.rs`**: `read_retained`, `view_retained`. **`api/fact.rs`**: `fact_creator`. **`intake.rs`**: `classify_block`. **`api/admission.rs`**: `receive_block`, `persist`, `commit_block`. `parent_recovery_tick` and `ChainHeadsTable::select_parent_recovery`.
- Executable specification: `restartTree`, `restartPick`, `enterReady`, `mark`, `restartFail` in `blocktree.qnt`, `corruptOf`, with `LATE = true`, `WIPE_MARKED = true`, `LOST = 2`.

### Traps

- **`save_block` rewrites the whole sector.** It copies the neighbour slot's raw bytes, so the neighbour's mark survives only if nothing normalises them on the way.
- **The hash input keeps its length and content** (block area plus a flag of 0 or 1). Only the raw byte in the slot changes. No format version is bumped (DEC-430); a store written by an older build is erased.
- **The embassy flash driver pads a short program to its 256-byte page with `0xFF`**, which programs nothing. That is what makes a one-byte program possible.
- **`BlockEntry.flags` is full.** Read the mark from storage when needed; do not add RAM for it.
- **The marked top is computed over the blocks in the tree, not over all slots.** After a deletion it must be computed again. The rewrite, in contrast, covers all slots, because a freed one keeps its mark.
- **The rule applies only when the marked top is at least `W − 1`.** `W` needs a loaded configuration; without one FR2 does not run.
- **`read_retained` takes `&self`.** Noting the slot needs a `Cell`, as `Fault` in `fact.rs` does.
- **This is the first deletion that leaves children behind.** Every other one takes the whole subtree. `parent_ref` of the children must not stay on a freed slot: `unlink_dangling_parents` and `seed_missing_parent_hashes` do this at a restart. A reused slot would otherwise become a false parent.
- **`leave_ready` resets node info, vote engine and marking**, so a release on the active chain needs no `release_seed_source` of its own; AC5.6 is the test the epic asks for.
- **The released block can be the one that supplied the tentative configuration.** Reload as after an eviction or an evidence deletion (DEC-567, DEC-578).
- **After a re-entry the FR3 pass reads every block and can meet the next bad slot.** Each round releases one block, so it ends; what is left after the pass budget waits for the next admission.
- **The released block must be admissible again**: FR11 no longer knows it, and in Collecting the FR60 window does not apply. Check both off the active chain in Ready, where a block below the window is not needed any more.
- **`plan_eviction` calls FR2 for its pick in Collecting.** After Task 3 it reads marks; measure the reads at 654 blocks.
- **Consequence to state in the KB:** without marks, a restart sometimes healed a node that was split deeper than the bound (AR-016). With marks it no longer does.
- **Fix fixtures, not code**, when a test chain is invalid under FR50 or the run rules.

### Test map

- **Storage**: next to `the_slot_layout_pins_the_flag_and_the_hash_over_block_and_flag`; marks in both slots of a sector; the exact threshold (three and four zero bits).
- **`api/tests/restart.rs`**: AC3.1 to AC3.3, AC4. The W6 fixtures `w6_storage`, `new_w6_chain`, `full_w6_genesis` give `W = 6`, `H = 3`; the function `restart` rebuilds a node over its store.
- **`api/tests/switch.rs`**: AC3.4, from `fr23_restore_failure_reenters_collecting`.
- **`api/tests/eviction.rs`**: AC3.5, with the model's `markLostTest`, `passFailsTest`.
- **Fault injection:** the memory backend never returns `IntegrityFailure`. `FailingReadStorage` and `FaultyStorage` in `fixtures.rs` return `BackendIo`; give one of them the error as a field.
- **Model scenarios to mirror:** `shorterHeavierTest`, `crashBeforeMarkTest`, `refusedAfterSaveTest`, `invalidRivalTest` (`markLate`); `innerSlotWaitsTest`, `innerSlotTest`, `headSlotTest`, `everySlotTest` (`slotLost`); `restoreFailTest` (`blocktreeFallbackKeep`); `twoMarkedTopsTest` (`markLateEvict`); `markLostTest`, `passFailsTest` (`evictHeads`, `evictHeadsH3`, `evictHeadsCollect`, `evictHeadsFail`). They use `W = 4`, `H = 2`, so rebuild each at `W = 6`, `H = 3` and keep its point.
- Run every new test under all three schemes before the gate log: hashes differ, so ties can flip.

### KB scope (update on completion)

- **PRD** FR59, FR2, FR19, Provenance; **FR index**. **Storage PRD** FR21, FR22, FR26 and the new requirement, its index and architecture.
- **Operating model**: row T0; the row `non-active → deleted`; the durable-storage paragraph; I-56 (its "in its own write" changes with D2); the seed-source row; the "On failure" text.
- **Risk register** AR-030 (mitigated, built), AR-016 (the consequence above). **Security model** §1, §2 and the table: the mark's four-bit margin; a corrupt slot of the active chain ends the guarantee for earlier `final` confirmations, also without a restart (today only the restart is named). PRD FR40 says the same. PRD FR1 and the operating model: a second runtime exit from Ready beside DEC-205's. **System constraints**: the slot layout, the new RAM word. **Algorithm summary**, **architecture**.

### Previous story intelligence (9.6, 9.7)

- Write the directed test first; random runs miss rare cases.
- A counterexample needs its conditions and a control without them.
- Two versions of a test can pass without telling the mutant from the code. Check each new test against its mutant.
- `drive_dominant_chain_acquisition` runs at most three passes per call. A re-acquisition after a rewrite counts among them; what is left waits for the next admission.
- For the footprint, build both sides in the same path with the working copies' lockfiles. Never edit a path-dependency crate while measuring.

### Library and version notes

No dependency is added or updated. `embassy-rp` 0.8's flash driver was read in the local registry copy (write size 1, erase size 4096, page padding). The flash datasheet is quoted under D1.

### Flow

- No worktree. Branch `story-9-9-head-marks` off `main` in each repository's own directory. Draft PRs against `main`. `moonblokz-storage` merges first: the blockchain crate uses its new methods through a path dependency.

### References

- `_bmad-output/planning-artifacts/epics.md`: Story 9.9 with its notes.
- PRD FR2, FR5, FR19, FR21, FR23, FR40, FR58, FR59. Storage PRD FR21, FR22, FR26.
- Decision register: DEC-139, 154, 205, 320, 419, 420, 427, 428, 430, 464, 466..469, 485, 486, 509, 511, 523..525, 559, 563.
- `deferred-work.md`: 163, 385, 461, 462, 473, 541, 547, 676, 880, 896.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6

### Debug Log References

`story-9-9-review.gates.log`, `story-9-9-mutation.log`, `story-9-9-footprint/`

### Completion Notes List

- **Task 0** (KB draft PR #137, model draft PR #14): DEC-581..586 registered; DEC-320, 427, 467, 469, 485, 486, 525, 559 amended or closed; PRD FR1, FR2, FR9, FR19, FR40, FR57, FR59 with Provenance and the FR index; storage PRD FR26 and the new FR55; `epics.md` 9.9.
- **Task 1** (storage draft PR #13, node-rp2040 draft PR #13 for the footprint probe): `mark_block`, `is_marked`, `slot_flag`. An older test pinned DEC-427's "any other value malformed"; it now pins DEC-581.
- **Tasks 2–5** (blockchain draft PR #74): `api/head_mark.rs`, with one marking site and one release, both in `settle_call`. New state: one word, the slot noted as corrupt.
- **DEC-511 enumeration of the released index** is in the doc of `release_corrupt_slot`: the children's `parent_ref`, `chain_heads`, the anchor of a collecting node, the tentative configuration (renewed there); the active head and the tail (reset with the active chain); `run_obligation_tip` (cleared by the slot's next admission).
- **Task 6, a mismatch, ruled a model defect:** the model's `restartTree` judged where a block forks through gaps in the tree, which a node cannot do. It now uses held blocks only (`heldAt`). All 97 scenarios and 18 instances (2 × 3000 random runs each) were run again on the changed file, without a violation; the instances built to fail still fail.
- **The mapping from the model to the fixtures** is written at the top of `api/tests/head_mark.rs` for the named scenarios and at `realised` for the corpus.
- **Task 7:** all ten deferred items closed. 461 and 473 are closed for a corrupt slot only: a slot with a permanent I/O error is still read at every admission (`deferred-work.md`, new).
- **Task 8** (`story-9-9-mutation.log`): 36 mutants of the final code, all killed. Of the first run's survivors, four needed a test; two were code without a purpose and were removed (a reload of the tentative configuration in the head-mark drop, unreachable because a marked block implies a locked configuration, and a reset of the twin-scan memo); two loops covered each other, and one went.
- **Task 9** (`story-9-9-review.gates.log`, blockchain head `b1f3155`): every command exit 0; 1133 passed / 1 ignored per scheme; Miri `init_` 6 passed; the storage matrix and its clippy runs. Footprint against `main`, same path (schnorr / bls-min-sig / bls-min-pk): flash +1484 / +1484 / +1496 B, static RAM 0 / +8 / +8 B, deepest task poll ±0. `receive_support` alone is about 3.3 KB deeper, because it now settles a release too; it stays far below the deepest root.
- **Mark reads at 654 blocks, by counting, not measured on a board:** `marked_top` reads at most one byte per held block, and once more for the blocks at the top; an eviction in Collecting evaluates it twice.
- **AC1.6, the check on a board: passed** (`story-9-9-board-check/`, 2026-12-23, storage `de06d48`; a check firmware over the node's own storage backend, not the node firmware). The Project Lead allowed the running bench to be ended. Both slots of a sector, both flag values: a mark changes one byte of the 4096 in its sector (`fe`→`00`, `ff`→`01`) in about 0.45 ms, too short for a sector erase; block, flag and hash read back; the mark survives a save into the neighbour slot and ends with a save into its own. The same after a chip reset and after the board was unplugged (watchdog reason 0: a power-on). One board, one power-cycle.
- **Code review** (blockchain `66abd4e`, storage `0dee542`, model `1c34ad1`, KB `7f7547f`): RD1–RD5 ratified (DEC-587..DEC-590), P1–P12 fixed.
  - RD1's first version called a second time into Collecting from Collecting, which a debug assertion caught; `reenter_collecting` now runs only the spine there, and it drops the request even without a configuration, or the node would be called without end.
  - Gates at these heads, every command exit 0: 1142 passed / 1 ignored per scheme, Miri `init_` 6 passed, node-runtime with its thumbv6m build, the storage matrix, the `bench_inputs` self-check. `blocktree.qnt` did not change, so the model's tests were not run again.
  - Mutation: 54 mutants, 52 killed. Two that release a slot inside a walk that has already failed survive, because the call ends in the same state.
  - Corpus: 80 stores from 5200 traces, in 70 the marks decide, in 8 the marked chain has a gap. The module gave the model's answer in all of them.
  - Footprint of the node against `main`, same path (schnorr / bls-min-sig / bls-min-pk): flash +1788 / +1812 / +1816 B, static RAM at most +8 B, `on_tick` (the deepest root) +8 B of stack. The review's own share is about 0.3 KB of flash.
  - The board check (AC1.6) ran at storage `de06d48`; the storage code did not change since, only a test.
- **Left for the review at dev-story:**
  - The random corpus is small: 72 stores, in 62 of them the marks decide. They come from 3600 traces with 1455 different candidate stores.
  - The scenario tests compare head, marks and held blocks. `final` has no query before Story 10.1; it follows from the head and `H`, so it is covered by reading.
  - `a_reentry_follows_the_marks` sets the re-entry flag directly; the restore that fails on the way there is tested in `api/tests/switch.rs`.

**Test ledger (DEC-402).** Tests are in `api/tests/head_mark.rs` unless a file is named.

| AC | Tests |
|---|---|
| AC1 | `moonblokz-storage`: `a_mark_programs_seven_bits_of_the_flag_byte`, `the_mark_is_read_by_majority`, `a_corrupted_flag_fails_the_slot`, `the_flag_byte_is_coded_as_on_flash`, `conformance_a_mark_survives_all_but_its_own_slots_save`; AC1.6 on a board: `story-9-9-board-check/` |
| AC2 | `every_active_head_is_marked`, `a_tick_marks_the_head_and_retries_a_failed_mark` (AC2.3); `assert_head_marked` in the shared helpers `receive` and `tick`, so every head move of the suite is checked (AC2.1); `a_block_refused_after_its_save_is_not_marked` (AC2.2) |
| AC3 | `the_marks_drop_what_forks_below_the_bound`, `the_marks_bind_a_later_evaluation` (AC3.1), `a_young_chain_is_not_bound` (AC3.2), `a_restart_keeps_the_head_against_a_heavier_shorter_branch`, `a_restart_drops_a_branch_that_survived_in_freed_slots` (AC3.3; each also shows the loss without marks), `a_reentry_follows_the_marks` (AC3.4), `the_old_head_survives_the_bound_on_the_tips`, `an_arrival_in_collecting_leaves_the_marked_branch`, `an_arrival_leaves_the_pick_and_the_marked_branch`, `a_gap_leaves_the_comparison_to_what_is_held` (AC3.5), `a_crash_before_the_mark_resumes_on_the_new_head` |
| AC4 | `a_failed_pass_over_an_unmarked_block_keeps_the_marks`, `a_failed_pass_over_a_marked_block_rewrites_the_marks`, `a_crash_between_the_rewrites_leaves_no_higher_mark`, `a_local_failure_rewrites_no_mark`, `a_mark_that_cannot_be_rewritten_stays` |
| AC5 | `a_lost_inner_slot_waits_for_its_block`, `a_lost_head_slot_lowers_the_marked_top`, `a_node_that_lost_every_slot_joins_again`, `a_lost_side_slot_leaves_the_node_ready`, `a_pass_that_meets_a_corrupt_slot_releases_it`, `a_lost_utxo_block_comes_back_with_its_outputs`, `a_slot_met_during_a_release_goes_in_the_same_call`, `a_slot_can_turn_corrupt_at_any_read`, `a_joiner_loses_its_configuration_or_its_anchor`, `only_an_integrity_failure_is_noted`, `a_corrupt_slot_no_longer_blocks_an_extension`, `a_restart_answers_for_the_state_it_leaves`; `eviction.rs` `a_refilled_slot_is_not_released`, `a_refusal_ends_with_the_slot_that_caused_it`, `a_release_among_own_branches_evicts_one`; `creation.rs` `a_refusal_does_not_outlive_the_corrupt_slot`; `fact.rs` `a_wide_build_confirms_a_filter_match_by_reading_the_block`; follow-up: `a_bad_slot_never_spins_the_tick`, `a_bad_slot_at_the_expiry_never_spins_the_tick` (`grace.rs`) |
| AC6 | the named scenarios above; `the_restarts_choice_matches_the_model` over `restart_corpus.txt`; AC6.4: the mutants `rule-nowhere`, `rule-only-rebuild`, `no-drop`, `tip-filter-low` in the mutation log |
| AC7 | the gates log, the mutation log, the footprint folder; 547 `a_pass_over_an_unreadable_dropped_slot_is_a_local_failure`, 676 `tier2_judges_the_slot_rule_over_an_unreadable_ancestry` |

### File List

- `moonblokz-storage`: `CHANGELOG.md`, `README.md`, `docs/add-new-device-support.md`, `docs/architecture.md`, `src/backend_memory.rs`, `src/backend_rp2040.rs`, `src/conformance.rs`, `src/lib.rs`
- `moonblokz-blockchain`: `src/api/acquisition.rs`, `src/api/admission.rs`, `src/api/eviction.rs`, `src/api/fact.rs`, `src/api/genesis.rs`, `src/api/head_mark.rs`, `src/api/mod.rs`, `src/api/restart.rs`, `src/api/schedule.rs`, `src/api/step.rs`, `src/api/switch.rs`, `src/api/tests/creation.rs`, `src/api/tests/eviction.rs`, `src/api/tests/fact.rs`, `src/api/tests/fixtures.rs`, `src/api/tests/genesis.rs`, `src/api/tests/head_mark.rs`, `src/api/tests/mod.rs`, `src/api/tests/pacing.rs`, `src/api/tests/restart_corpus.txt`, `src/api/tests/support.rs`, `src/api/window.rs`
- `moonblokz-node-rp2040`: `tools/footprint/probe/build.rs`, `tools/footprint/probe/src/main.rs`
- `moonblokz-model`: `README.md`, `blocktree.qnt`, `corpus/restart_corpus.py`
- `moonblokz-info`: `moonblokz-algorithmic-risk-register.md`, `moonblokz-blockchain-algorithm-summary.md`, `moonblokz-blockchain-algorythm.md`, `moonblokz-blockchain-architecture.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-security-model.md`, `moonblokz-decision-register.md`, `moonblokz-glossary.md`, `moonblokz-index.md`, `moonblokz-storage-algorythm.md`, `moonblokz-storage-architecture.md`, `moonblokz-storage-concept.md`, `moonblokz-storage-implementation.md`, `moonblokz-storage-prd-fr-index.md`, `moonblokz-storage-prd.md`, `moonblokz-system-constraints.md`
- `_bmad-output`: this file, `implementation-artifacts/deferred-work.md`, `implementation-artifacts/sprint-status.yaml`, `planning-artifacts/epics.md`, `story-9-9-review.gates.log` (new), `story-9-9-mutation.log` (new), `story-9-9-footprint/` (new), `story-9-9-review-footprint/` (new), `story-9-9-board-check/` (new)

### Change Log

- 2026-12-23: created (create-story). Model increment run; D1–D6 open.
- 2026-12-23: D1, D2 and D3 ratified (a) by the Project Lead.
- 2026-12-23: D4 turned round on the Project Lead's objection: (b) ratified, the slot released, Collecting for the active chain, the remaining marks kept. AC5, Task 5 and the model increment follow.
- 2026-12-23: D5 and D6 ratified (a) by the Project Lead. No open decision.
- 2026-12-23: dev-story. Built and tested; five draft PRs; DEC-581..586 registered. The check on a board (AC1.6) was not run. Status → review.
- 2026-12-23: AC1.6 run on a board up to a chip reset, passed; the power-cycle is open.
- 2026-12-23: AC1.6 passed over a power-cycle. Every task is done.
- 2026-12-23: code review. RD1–RD5 ratified (a) by the Project Lead (DEC-587..DEC-590), P1–P12 fixed, all gates run again. Status → done.
- 2026-12-23: follow-up after the merge, two proposals the Project Lead accepted: two tests that a bad slot never spins the tick (blockchain #75, `bb42b6a`'s content), and the minimum of `MAX_BRANCH_COUNT` in the architecture document (info #138). No production code changed. 1144 passed / 1 ignored per scheme; five further mutants, all killed.
