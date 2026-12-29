# Story 9.6: Capacity-Pressure Side-Branch Eviction (FR57; FR2, FR19, FR20, FR59, FR70; DEC-522, DEC-554..DEC-560, DEC-562..DEC-565)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1–D5 are ratified (Project Lead, 2026-12-22 / 23), all (a) → DEC-566..570 at Task 0.** The eviction rules themselves are ratified by Story 9.8; D1–D5 cover only what the model could not show or what the code adds.
>
> **Register numbers.** Next free after this story: **DEC-571** and **O-058**; at create-story DEC-566, verified 2026-12-22 against the register and `_bmad-output`. Re-verify before use, because a parallel knowledge-base session may take them.
>
> **Baselines (2026-12-22, `main`, clean, no open PR):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `e4e8240` | The eviction, the rebuild, FR2's pick |
> | `moonblokz-node-rp2040` | `29f1f9e` | `MAX_BLOCKS` 654, `memory.x`, footprint probe |
> | `moonblokz-configuration` | `b186b6f` | Only the documented reference `max_blocks` (604 → 654) |
> | `moonblokz-model` | `a89f591` | D1's increment, branch `story-9-6-capacity-pressure-eviction` |
> | `moonblokz-info` | `397f516` | Decision rows, completion rows |

## Story

As a blockchain-module developer,
I want a full block table or a full `chain_heads` to be relieved by exactly one deterministic side-branch eviction,
so that a node under capacity pressure keeps its active chain, its own signatures' record and its ability to follow a better branch, and refuses a block only when nothing may go.

## Context

Today a full block table refuses every block (`admit_resolved` → `AdmitError::TableFull`), and a full `chain_heads` evicts the lowest `head_sequence` in every phase (`ChainHeadsTable::evict_one`). Story 9.8 modelled eviction and decided the rules. This story builds them, fixes the restart defect 9.8 found (its F1), and grows the reference profile to 654 block slots.

### The rules to build

| Rule | Ready | Collecting | Restart |
|---|---|---|---|
| Order | Stored first, farthest from `S_head` (tie: lowest tip hash); then Connected: lowest branch value, lowest tip sequence, lowest tip creator, lowest tip hash (DEC-522) | lowest `head_sequence`, tie: lowest tip hash | as Collecting |
| Child branch of the active head | ranks as Connected with the active branch's value (DEC-562, D3) | – | – |
| Own block above `S_tail` | exempt (DEC-554, DEC-557), except the last resort DEC-558 | any own block: its branch goes last, and only for a slot; for a head entry the block is refused (DEC-563) | its branch goes last; the bound is hard |
| Branch whose eviction would delete the arriving block's parent | never (DEC-555) | never | – |
| Branch that waits for the arriving block | not an ordinary victim; last resort: its tip (DEC-555, DEC-560) | not a victim | – |
| How much goes for a slot | Stored: the tip only. Connected: down to a shared or an own block | the whole unshared branch; foreign blocks above an own one go before the own branch (DEC-563) | – |
| How much goes for a head entry | the whole unshared branch | the whole unshared branch | the whole unshared branch |
| FR2's pick | – | never (DEC-559) | never (DEC-559) |

Last resorts, Ready and block table only, in this order: the waiting branch's tip (never an own block); then, if the block extends the active head, the own branch that forks lowest, one that waits for the block last of all (DEC-558). Without a victim the block is `Rejected(Unstorable)` and nothing changes.

**Not in this story (9.9):** head marks and the kept marked top branch of DEC-559. Until then AR-030 stands.

### Findings of create-story

Each says how it was established.

- **F1 — The restart defect (Story 9.8 F1) is still on `main`.** *Code reading; 9.8 reproduced it.* `rebuild_from_blocks` calls `evict_one` in its loop and `recompute_head_ref_counts` only after it, so every count is 0 and shared ancestors are deleted. First task (9.8 D2).
- **F2 — A block that needs a slot and a head entry can cost two branches where one is enough.** *Model.* A victim for the head table is a whole branch, so it frees a slot too. Choosing a victim per table deletes more and needs the second choice made on a tree that does not exist yet. See D1.
- **F3 — Evicting the only child of the active head frees no head entry.** *Code reading; the model promotes such a child at once and cannot show it.* By DEC-562 the entry returns to the active head. For a slot that is right. For a head entry it leaves the table as full as before, and the arriving tip would stay untracked (`insert_head`'s early return). See D3.
- **F4 — "Stored" means two things in the code.** *Code reading.* An entry's `connected` cache says whether its ancestry reaches the active chain; the head block's `BlockStatus` says whether it was judged. A paced child of the active head, and a side block whose Tier 2 failed locally, have `connected` set and status `Stored`, so they have no valid `branch_value`: it is 0, or the parent's from before the extension. The model's "Stored" is the first meaning. See D3, D5.
- **F5 — The cached connection point can be stale.** *Code reading.* `promote_head_extension` refreshes only the new head's own entry. A stored child waiting on that head keeps the old connection point until it is promoted or another event recomputes it. The victim choice therefore walks the branch in RAM; it does not trust `tail_or_connection_idx` to recognise a child of the active head.
- **F6 — FR2's pick cannot be computed over more tips than `chain_heads` holds.** *Code reading.* `evaluate_stopping_condition` reads candidates from `chain_heads`, into arrays of `MAX_BRANCH_COUNT`. Updating a "pick so far" while the table is filled is wrong with two trees: a light but long tip can hide the final pick until that tree's heavier tip is seen. See D4.
- **F7 — In Collecting an eviction can take the block that supplied the tentative configuration.** *Code reading.* The other deletion paths then discard the configuration. The node is left without one although another retained chain-config block may justify it: an already stored block is a duplicate and never loads again. See D2.
- **F8 — The freed-slot index list in the epic is partly moot.** *Code reading.* `release_seed_source` is owed for active-chain and horizon blocks (DEC-516), which an eviction never deletes; in Collecting `node_info` is reset. `run_obligation_tip` is cleared where a slot is refilled (`admit_resolved`). `tentative_config_block_idx` is live only in Collecting. The approval accumulator finds its block by sequence and hash. So only the configuration index needs code; the seed source gets a test.
- **F9 — The trim of an unjudged branch cannot subtract.** *Code reading.* When the old tip is `Connected`, its value minus the trimmed blocks' values is the new tip's. When the old tip is unjudged (F4), the entry's value is not a sum of its blocks. The new tip is then set back to `Stored`, and `connect_side_branches` judges and values it again in the same or the next admission.
- **F10 — Few tests reach an eviction today.** *Probe in a scratch copy (Schnorr): 8 of 1043.* Seven `chain_heads` unit tests and `switch.rs` `branch_independent_keys_beyond_node_zero`.
- **F11 — 654 slots fit.** *Computed.* 330 pages, less 3 control pages, at 2 slots each = 654. The code region becomes 728 KB. The largest node image is 257 KB (Story 9.5 footprint), the last built bench image 328 KB (ELF load segments).

### Model increment (DEC-509; `moonblokz-model` `blocktree.qnt`)

Run 2026-12-22, before the decisions, on `a89f591` plus the branch's uncommitted change to `blocktree.qnt` and `README.md`. One rule is new, `single` (D1); every ratified instance now runs with it.

| What | Result |
|---|---|
| All scenario tests | 72 of 72 pass |
| `evictionRules`, 11 instances, 2 × 3000 random runs each (26 steps, 32 with `H = 3`; seeds `0x9601`, `0x9602`) | no violation |
| `bothFullTest` in `evictBoth` (D1 (a)) | one fragment goes, the other stays whole |
| `bothFullTest` in `evictTwice` (D1 (b)) | one fragment goes, the other loses its tip too |
| Runs with one eviction for both tables, of 3000 per seed | `evictBoth` 393 / 387; `evictBothCollect` 278 / 278; `evictBothH3` 231 / 225; `evictBothRoom` (654-slot shape) 10 / 7 |

- `evictTwice` holds `evictionRules` as well: D1 (b) is wasteful, not unsafe.
- `evictBothCollect` is new: both bounds with Collecting phases.
- Thin cases: with `W + 3·H` slots at most 8 of 3000 runs trim a waiting tip and none lets an own branch yield. The scenarios carry that evidence.
- **Outside the model:** D2, D3 and D5 (it has no configuration block, promotes a head's child at once, and has no unjudged branch) and D4's evaluator (it picks over all tips already). They rest on code reading and need the code tests named in the ACs.

## Acceptance Criteria

**AC1 — The restart rebuild counts first (F1).**
1. Given a durable store with more tips than `MAX_BRANCH_COUNT`, when the node restarts, then `head_ref_count` is computed before the first eviction and every ancestor shared with a retained branch stays.
2. Regression test in 9.8's shape: `g ← a ← {x, y, b ← c}` with two head slots; `a` stays. It fails on `main`.

**AC2 — One victim policy, in one place.**
1. The policy is a set of `Blockchain` methods in a new `api/eviction.rs`: it needs header reads, which `chain_heads.rs` cannot do. `ChainHeadsTable` keeps the table mechanics and no longer chooses a victim or evicts on insertion.
2. Admission in every phase, own blocks included (`admit_created`), and the rebuild use the same policy; the phase is its input. `evict_one` and `select_eviction_victim` are gone.
3. The choice changes nothing. Given the same state and block it always gives the same victim (FR63).

**AC3 — The order (DEC-522, DEC-562, D3, D5).**
1. Ready: every branch whose ancestry does not reach the active chain goes before any that does. Farthest means the largest `|tip sequence − S_head|`.
2. Among the others FR57's order applies to the entry's kept value. The tip creators are read only when value and sequence tie; if either read fails, the tie falls to the hash.
3. A branch that starts at a child of the active head ranks with `active_branch_value`, whatever its entry holds.
4. An unjudged side branch ranks as Connected with its entry's value (D5).
5. Collecting and restart: lowest tip sequence, then lowest tip hash. The active head and flagged blocks never go.

**AC4 — Own blocks (DEC-554, DEC-557, DEC-563).**
1. A block is own when its header's creator is `local_node_id`; a failed read counts as own. In Ready only blocks above `S_tail` count, in Collecting and at a restart all.
2. Candidates are taken in victim order and read until the first valid one. No own check is made while both tables have room.
3. Block table, Ready: the walk stops above the topmost own block. If the tip itself is own, the branch is no ordinary victim.
4. Block table, Collecting: a branch whose tip is foreign gives up only the blocks above its topmost own block, as an ordinary victim. A branch with an own tip goes last, whole.
5. `chain_heads`, Ready: a branch with an own block in its unshared part is no victim. With several forks on one own block all but the last may go.
6. The reads per eviction are measured in a test. Expected bound in Ready: the blocks off the active chain, at most `MAX_BLOCKS − W − H` = 100 at the defaults (about 0.2 s at 1.7–2.3 ms a read).

**AC5 — The arriving block's kin (DEC-555, DEC-560).**
1. A branch whose eviction would delete the block's parent is never a victim, in Ready and Collecting. The resolved parent index stays valid.
2. A branch waits for the block when its entry is unconnected, its missing-parent hash is the block's hash and its tail is one sequence above the block. Every fork above that tail waits too.

**AC6 — Last resorts (DEC-558, DEC-560).**
1. Ready, block table, no ordinary victim: the waiting branch loses its tip block, unless that is own; among several the farthest tip goes.
2. Then, only if the block extends the active head: the own branch with the lowest divergence goes, whole. The divergence is the sequence of the lowest block that is not on the active chain, for an unconnected branch its lowest held block. Ties: lowest tip sequence, then lowest tip hash. One that waits for the block goes last of all.
3. Neither applies at `chain_heads` or outside Ready.

**AC7 — One eviction, chosen before anything changes (DEC-564, D1).**
1. A slot is needed when the block table is full. A head entry is needed when `chain_heads` is full, the parent has no entry and no branch waits for the block (DEC-565).
2. Both needed: the head table's victim goes alone. Without one, the slot's victim goes, if afterwards every tip including the block has an entry. Otherwise the block is refused.
3. A refused block leaves block table, `chain_heads`, storage and configuration byte-identical, and answers `Rejected(Unstorable)`.
4. An eviction for a slot runs before `next_free_index`. One needed only for a head entry runs after the judgement and the save, so an invalid block or a failed save costs no branch there.
5. An invalid block that needed a slot costs one victim; the next one finds the slot free and evicts nothing.

**AC8 — A reverse arrival takes no entry (DEC-565).**
Given a full `chain_heads` and a block that a stored branch waits for, when it arrives, then it is linked without an entry of its own, no head goes, and `head_ref_count` equals a full recompute. Cases: parent missing, parent interior, parent a head, two branches waiting for the block.

**AC9 — After an eviction.**
1. A trimmed branch's entry moves to its new tip and keeps its missing-parent hash and `last_request_timestamp`.
2. If the old tip was `Connected`, the trimmed blocks' FR21 values are subtracted from `branch_value`; otherwise the new tip is set to `Stored` for `connect_side_branches` (F9).
3. If the active head is left childless, the entry returns to it (DEC-562).
4. If the block that supplied the tentative configuration went, the configuration is discarded and another retained chain-config block is loaded where one exists (D2).
5. No `seed_source_idx` names an evicted slot (test, F8). Durable bytes stay until the slot is reused.

**AC10 — A child of the active head (DEC-562, D3).**
1. A second extension beside a stored child takes an entry of its own.
2. At `chain_heads` the only child branch of the active head is a victim only when the arriving block is itself a child of the active head.

**AC11 — FR2's pick is kept (DEC-559 without the marks, D4).**
1. In Collecting and at a restart the branch FR2 would pick is never the victim. The pick is computed over all tips of the block tree, before the bound.
2. `evaluate_stopping_condition` picks as before on every tree whose blocks are readable.
3. At a restart the tentative configuration is re-established before the bound, so the pick knows `W` and `H`.
4. The bound is hard: with only the pick and own branches left, own branches go, lowest first.

**AC12 — Reference profile (DEC-560).**
1. `MAX_BLOCKS` is 654. `memory.x`: `FLASH` 728K, `STORAGE` 1320K; `capacity()` is 654. The footprint probe follows (`main.rs`, `memory.x`).
2. Configuration check 16 is unchanged: `W + 2·H ≤ MAX_BLOCKS`.
3. RAM, stack and image size are measured per scheme against `main` in the same path. Expected: +2 600 B static RAM, about +200 B in each frame with a `[u32; MAX_BLOCKS]`.
4. The storage region starts at a new offset, so a board must be initialised again. No format version changes (no live chain).

**AC13 — The rival chain still arrives (9.8 Q7, RD2).**
Code counterparts of the model's `longRivalTest`, `growingRivalTest`, `fragmentTest` and `ownFillsTest`: a rival requested backwards connects and wins; its new tip costs the fragment one block; an unrelated orphan may take a side branch; own blocks in every spare slot do not stop the active chain.

**AC14 — Quality.** The DEC-255 matrix per scheme, Miri `init_`, replay determinism of a sequence that fills both tables, and a mutation run (Task 9), all logged with exit codes.

## Decisions

Checked against system-constraints §0.1 (DEC-139).

### D1 — A block needs a slot and a head entry: one eviction or two? (F2; amends DEC-564)

- **(a) One: the head table's victim, a whole branch, frees both (recommended).** Only without one the slot's victim is taken, if it frees the entry too. Reasoning: it deletes less, and the choice is made on the tree as it is, with no "as if the first were gone" state. In the model's scenario two fragments of two blocks fill both tables: (a) loses one, (b) also trims the other. The model accepts exactly when one eviction is enough. No RAM, no reads beyond the ordinary choice.
- **(b) A victim per table, as DEC-564 is worded.** Rejected: an extra block lost with no gain, and a second selection over a virtual tree.
- **(c) Evict for the slot, then look again.** Rejected by DEC-564 itself: the block could cost a branch and still not fit.
- **Cost of (a):** the eviction runs before the judgement (a slot is needed), so here an invalid block can cost a whole branch, not only a tip; once per filling of the table (DEC-564).

**RATIFIED (a)** — Project Lead, 2026-12-22 → DEC-566 (amends DEC-564)

### D2 — An eviction in Collecting takes the tentative configuration's block (F7)

- **(a) Discard it, then load another retained chain-config block if there is one (recommended).** `reestablish_tentative_chain_config` exists for the restart and is reused. Reasoning: the evicted block was not at fault, and without a configuration the node cannot run FR2's length test or FR3 until a chain-config block it does not hold arrives. Cost: only in this case, one RAM scan, then per chain-config block tried one read and one signature check.
- **(b) Discard only, as the epic's AC and the other deletion paths do.** Rejected: those delete blocks on evidence; here a valid block goes for space, and pressure could keep taking the configuration away.
- **(c) Never evict that branch.** Rejected: the first chain-config block may be a stray on a dead branch, which would hold its slots for the whole of Collecting.
- **What (b) breaks, exactly:** without a configuration FR2 cannot apply the `W + H` length test, so only a genesis-anchored segment can be picked. A long window-anchored segment that itself holds a chain-config block waits until a chain-config block arrives that the node does not hold yet.

**RATIFIED (a)** — Project Lead, 2026-12-22 → DEC-567

### D3 — The child of the active head at a full `chain_heads` (F3, F4; completes DEC-562)

- **(a) It is a head-table victim only if its eviction frees an entry (recommended):** as the only child branch, only for another child of the active head. DEC-562's rank covers the whole branch that starts at a stored child, so also its descendants. Reasoning: DEC-557 already states the principle for own blocks: removing the last fork "would free no entry". Cost: one test in the choice.
- **(b) Exempt it at `chain_heads`.** Rejected: DEC-562 rejected a full exemption, and a second extension could then be refused.
- **(c) Leave the active head without an entry.** Rejected by DEC-562: FR22 would not see the old head after a later switch.

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-568 (completes DEC-562)

### D4 — How is FR2's pick computed over more tips than `chain_heads` holds? (F6; implements DEC-559)

- **(a) The evaluator takes its candidates from the block tree, not from `chain_heads`, and compares two candidates of one tree above their common ancestor (recommended).** One function serves the live path, the eviction in Collecting and the restart. Reasoning: values below the fork are equal, so the order is the same; the two arrays go (640 B at 40 entries) and one flag per slot comes (654 B); shared blocks are no longer read for every tip. Changed only for unreadable blocks: a fault in the shared part no longer sets every candidate to 0. Cost: one O(`MAX_BLOCKS`) pass per evaluation, and a rewrite of a tested function.
- **(b) A second evaluator for the restart with arrays of `MAX_BLOCKS`.** Rejected: duplicated consensus logic and about 10 KB of stack.
- **(c) Keep a running pick while the table is filled.** Rejected: wrong with two trees (F6).
- **Residual for every option:** with two complete trees in the table, the bound may delete a tip that decided which tip represents its tree, and FR2 may then choose the other tree. It needs two segments of `W + H` blocks, or one beside a genesis tree with a higher tip: impossible at the defaults (`2 · 554 > 654`), possible under a small configured `W`.

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-569 (implements DEC-559)

### D5 — Where does an unjudged side branch rank? (F4, F9)

- **(a) As Connected, with the value its entry holds (recommended).** Reasoning: its ancestry reaches the active chain, which is the model's test and DEC-562's argument. A branch never valued has 0 and goes first among the Connected; an extended one keeps its parent's value, a lower bound. No read, no state.
- **(b) As Stored, by its status.** Rejected: a read fault would move a good side branch in front of every connected one, and distance from `S_head` says nothing about a connected branch.
- **(c) Value it at the choice.** Rejected: a full side walk per candidate, for a state that ends at the next admission.
- **Cost of (a):** a branch valued 0 goes among the first Connected ones even if it is strong, and for a slot its whole unshared part goes, not only the tip. Both last until the next admission judges it, longer only under a lasting read fault.

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-570

## Tasks / Subtasks

- [x] **Task 0 — After ratification** (`moonblokz-info`, branch `story-9-6-capacity-pressure-eviction`, draft PR): register rows DEC-566..570; amend DEC-564 (D1), DEC-562 (D3), DEC-559 (D4); PRD FR19, FR57 with the FR index. Model PR ready and merged by the Project Lead.
- [x] **Task 1 — The counts first (AC1).** The regression test, then the one-line fix, as its own commit.
- [x] **Task 2 — Table mechanics (AC2, AC8, AC9.1, AC9.3).** `on_block_admitted` links a waiting branch before it asks for an entry; the first attached tail must not raise the block's count. Deletion helper: free the path blocks, then `on_blocks_deleted(&[tip], parent of the lowest freed block)`. It already retargets, recomputes and restores the counts, and needs no `[u32; MAX_BLOCKS]` buffer.
- [x] **Task 3 — The policy (AC3–AC6, AC10).** `api/eviction.rs`: branch classes, order, own check, exclusions, last resorts. Reads in a frame of their own (`#[inline(never)]`, DEC-136), never beside the per-block step.
- [x] **Task 4 — Admission (AC7, AC9).** Plan at the top of `admit_resolved`; a slot eviction before `next_free_index` and before `loads_tentative` is computed; a head-only one directly before `on_block_admitted`. Values, status and configuration follow-up.
- [x] **Task 5 — FR2's pick (AC11).** D4's evaluator first, with the existing acquisition tests unchanged; then the kept pick in Collecting; then the rebuild (`rebuild_block_tree_from_storage`, `reenter_collecting`), with the tentative configuration before the heads.
- [x] **Task 6 — 654 slots (AC12).** `profile.rs`, `memory.x`, the probe's `memory.x` and `main.rs`, the doc comments naming 604 and 31.4 KB (→ 654, 34.0 KB) in `blocks.rs`, `api/mod.rs`, `api/genesis.rs`, `api/acquisition.rs`, `moonblokz-node-rp2040/src/main.rs`; the reference `BuildLimits` in `moonblokz-configuration`. Keep check 16's boundary test at 604. `bench.py` reads `memory.x` itself.
- [x] **Task 7 — Stale comments.** `intake.rs` (`TableFull` "unreachable", twice), `api/mod.rs` `AdmitError`, `api/outcomes.rs` `Unstorable`, the `chain_heads.rs` module header, `evict_one`'s mentions in `on_blocks_deleted` and `recompute_head_ref_counts`.
- [x] **Task 8 — Tests** (map below), every one under all three schemes before the gate log.
- [x] **Task 9 — Mutation run.** At least: count fix removed; Stored / Connected swapped; farthest / nearest; value, sequence, creator and hash tie each dropped; DEC-562's value; own check off per table and per phase; failed read as foreign; `S_tail` bound; parent exclusion; waiting exclusion; whole Stored branch for a slot; both last resorts and their order; yield to a non-extension; D1's fallback condition; merge order; value subtraction; retarget to the active head; D2's reload; the kept pick in Collecting and at the restart; own-last at the restart.
- [x] **Task 10 — Gates and footprint (AC12, AC14).** Logs in `story-9-6-review.gates.log` with exit codes and head commits.
- [x] **Task 11 — Completion.** Test ledger (DEC-402); KB rows; `deferred-work.md` 108, 359, 362, 469, 718 closed; draft PRs against `main`, never stacked; `operating-model-built-check.py` and `terminology-check.py` without findings.

### Review Findings

Code review 2026-12-23 (blockchain `ad3fdc3`, configuration `315de20`, node-rp2040 `3378a3f`, KB `02a2c3f`, model `dcad512`; Blind Hunter, Edge Case Hunter, Acceptance Auditor). 2 decision-needed, 15 patch, 1 defer, 9 dismissed.

- [x] [Review][Decision] RD1 — RATIFIED (a) by the Project Lead 2026-12-23 (→ DEC-571): the refusal stays, the residual is stated. In Collecting a full block table can refuse the very block the node asked for. When every tip descends from one missing block and none is FR2's pick, no victim exists: the waiting branch gives its tip only in Ready (AC6.3, DEC-563). Reproduced in a scratch copy: refused, refused again; one block on another tip evicts a fork and the parent then fits. Options: (a) keep it and state the residual (recommended); (b) let the waiting branch give its tip in Collecting too (extends DEC-560, model first); (c) let the lowest waiting branch go whole.
- [x] [Review][Decision] RD2 — RATIFIED (a) by the Project Lead 2026-12-23 (→ DEC-572): one victim, the residual is stated. DEC-566's fallback looks at one slot victim only. If that one does not free the entry, the block is refused, although a later one (an own branch, DEC-558) would free both; so an extension of the active head can be refused (`the_slot_victim_serves_when_it_frees_the_entry_too` pins it). Options: (a) keep it and state the residual (recommended: the head's held child, which this needs, soon advances the head or is deleted); (b) go on to the first victim that frees both.
- [x] [Review][Patch] P1 (high) A block that joins two fragments loses the missing-parent hash when the upper fragment's entry stands first: `recompute_caches` writes the tail, then finds itself in `cached_missing_hash_for_tail`. The dev-story fix works for one entry order only; reproduced. Read the hash before the tail is written; test both orders and an interior parent; mutant [src/chain_heads.rs]
- [x] [Review][Patch] P2 `rebuild_chain_heads` computes FR2's pick once, but an eviction can replace the tentative configuration, and with it `W` and `H`: compute it in the loop; test with two configurations [src/api/eviction.rs]
- [x] [Review][Patch] P3 `evict`, value unknown: the entry keeps the longer branch's value until it is judged again, an upper bound where DEC-570 assumes a lower one: set 0 [src/api/eviction.rs]
- [x] [Review][Patch] P4 Comments: "the order of the comparisons does not matter" holds only for readable blocks (also in `goes_before`); `insert_head` against `rebuild_chain_heads`; the `rebuild_from_blocks` precondition in a paragraph of its own; `Candidate::key`'s constant; two buffers still at 2.4 KB [src/api/acquisition.rs, src/api/forward.rs, src/api/eviction.rs, src/chain_heads.rs]
- [x] [Review][Patch] P5 `MAX_BRANCH_COUNT` of 1 breaks "there is a victim": a build-time assertion of at least 2 [src/api/eviction.rs]
- [x] [Review][Patch] P6 AC3.4 / DEC-570: no test ranks an unjudged side branch; mutant: rank by status [src/api/tests/eviction.rs]
- [x] [Review][Patch] P7 AC7.3: no refusal while a tentative configuration is held, so that part of `refused` compares nothing [src/api/tests/eviction.rs]
- [x] [Review][Patch] P8 AC9.4 with AC7.4: an arriving chain-config block whose slot eviction takes the tentative configuration's block; mutant: `loads_tentative` before the eviction [src/api/tests/eviction.rs]
- [x] [Review][Patch] P9 AC13 `growingRivalTest`: the rival's own new tip arrives and the recovery then goes on [src/api/tests/eviction.rs]
- [x] [Review][Patch] P10 AC3.2: the failed creator read of the other operand [src/api/tests/eviction.rs]
- [x] [Review][Patch] P11 AC9.5: require a live seed source; assert `node_info` empty after an eviction in Collecting [src/api/tests/eviction.rs]
- [x] [Review][Patch] P12 `fr2_pick_does_not_depend_on_the_slot_order`: nested forks, so the ancestor differs per pair [src/api/tests/acquisition.rs]
- [x] [Review][Patch] P13 AC4.6: every tie in value and tip sequence reads both creators again; 39 tied tips cost 76 reads. State the bound as it is in the test's comment and the notes [src/api/tests/eviction.rs, story]
- [x] [Review][Patch] P14 KB: FR19, FR index and algorithm summary say the parent's branch never goes, FR57 and the code let the blocks above the parent go; DEC-563 / FR57 omit that in Collecting the foreign blocks above an own block go as an ordinary victim (AC4.4, model); security model §4 cites the older model run; configuration check 6 says 500; DEC-432's 69 h [moonblokz-info]
- [x] [Review][Patch] P15 Completion notes, test ledger and the blockchain PR text: the join fix, AC1.2's shape, AC3.4, AC13 [story, PR #72]
- [x] [Review][Defer] W1 A storage with fewer slots than `MAX_BLOCKS` never evicts: every save fails at the first slot beyond it; nothing asserts equality (the shipped profile is exactly 654 = 654) [src/api/eviction.rs `plan_eviction`] — deferred, pre-existing

## Dev Notes

### Code map (`moonblokz-blockchain` @ `e4e8240`; cite by file and function, DEC-266)

- **`chain_heads.rs`**: `on_block_admitted`, `insert_head`, `resolve_pending_tails`, `rebuild_from_blocks`, `evict_one`, `select_eviction_victim`, `on_blocks_deleted`, `recompute_head_ref_counts`, `locate_anchor`, `branch_value_of`, `set_branch_value`, `stored_head_tail`.
- **`api/admission.rs`**: `tier1_admit_at` (resolves the parent index first), `admit_created`, `admit_resolved` (slot → configuration → entry → judgement → `persist` → commit → `on_block_admitted` → promotion or `connect_judged_side_block`).
- **`api/acquisition.rs`**: `evaluate_stopping_condition`, `segment_value`. **`api/restart.rs`**: `rebuild_block_tree_from_storage` (pass 4), `seed_missing_parent_hashes` (pass 5), `reestablish_tentative_chain_config` (step 4). **`api/switch.rs`**: `reenter_collecting`.
- **`api/forward.rs`**: `connect_side_branches`, `is_pending_side_head`, `mark_connected`, `promote_head_extension`. **`branch_value.rs`**: `block_value`.
- **`api/creation.rs`** `holds_own_child`, **`api/sibling.rs`** `sibling_due`: the readers the own-block rules protect. **`api/mod.rs`**: `header_at` (creator, one read), `delete_subtree_with_followup` (the model for index clean-up).
- The executable specification is `victim`, `evictable`, `admit` and `rebuilt` in `moonblokz-model/blocktree.qnt`.

### Traps

- **Order inside `admit_resolved`.** A tentative configuration discarded by the eviction must be gone before `loads_tentative` is read; otherwise an arriving chain-config block is not loaded.
- **`head_ref_count` after an eviction.** The old walk left an active block at 0; `on_blocks_deleted` recomputes, so `recompute_repairs_eviction_telescoped_count` loses its subject.
- **Parent becomes a tip.** If the slot's victim is a fork above the arriving block's parent, the parent is a tip afterwards and the block extends its entry: it needs none of its own. D1's fallback condition counts this.
- **Trimmed blocks are not requested again** by FR19, which asks only downwards; they return with the rival's next block.
- **Twins.** An evicted twin takes the FR72 evidence with it. Eviction treats twins as ordinary branches (DEC-503).
- **Unreachability is enumerated (DEC-511).** `insert_head`'s early return stays as a guard.
- **Test worlds are tight.** `TEST_MAX_BLOCKS = 32` is `W + 2·H` with `W = 16`, `H = 8`, and tests have 4 head entries, so both tables fill quickly. `ChainCap<S, SN, MB>` varies the block table; for a head table other than 4 add a parameter only if a case needs it.

### Test map

- **`chain_heads.rs`**: the seven tests of F10 are re-homed to the policy or rewritten for the mechanics; AC1's regression; AC8's four cases against a full recompute.
- **New `api/tests/eviction.rs`**: AC3 (one test per order key), AC4 (own block at tip, interior, shared by two forks; failed header read), AC5, AC6, AC7 (byte-identical refusal; invalid block with a full table, twice; failed save at a full head table), AC9, AC10, AC13, a FR63 replay.
- **`api/tests/acquisition.rs`**: unchanged tests must pass with D4; add equal picks over shuffled slot orders.
- **`api/tests/restart.rs`**: more tips than entries: the pick survives though it is lowest; own branches last; the hard bound; a tentative-only restart.
- **`api/tests/switch.rs`** `branch_independent_keys_beyond_node_zero`: check that its eviction is incidental; if the new order changes the outcome, fix the fixture, not the rule.
- **Model scenarios to mirror:** `ownSiblingTest`, `extendVictimTest`, `waitingChildTest`, `extendedOwnTest`, `ownFillsTest`, `fragmentTipTest`, `growingRivalTest`, `longRivalTest`, `reverseArrivalTest`, `manyTipsTest`, `forkedFragmentTest`, `bothFullTest`.

### KB scope (update on completion)

- **Operating model:** the two eviction rows of the block-status table (`non-active → deleted`, `side branch → deleted`) and the reclamation flow's step 8.
- **System constraints** §1 `MAX_BLOCKS`, §3 `BlockTable`, the `MAX_BLOCKS = 604` flash sentence, §4 flash row. **Architecture** §5 table and generics listing, the closing footprint paragraph. **Configuration specification** check 16 and the `BuildLimits` table.
- **PRD** FR19, FR57; **FR index**; **algorithm summary**; **security model** §3 and the model paragraph; **risk register** AR-002, AR-009, AR-016, AR-030 (still open until 9.9).

### Previous story intelligence (9.5, 9.8)

- Random runs miss rare cases: 9.8's worst loss was found only by a directed scenario. Write the directed code test first.
- State a counterexample's preconditions and add an off-condition control.
- Footprint against same-path `main`; never edit a path-dependency crate while measuring. Mutation runs: back up, restore with `cmp`, fresh modification time.
- 9.5's review found the missing negative controls ("nothing owed"). Here: no eviction and no extra read while there is room.

### Git intelligence

- **blockchain** `e4e8240` (merge #71, 9.5). **node-rp2040** `29f1f9e` (merge #11, 604 slots: the files Task 6 touches). **model** `a89f591` (merge #11, 9.8). **info** `397f516` (merge #134).

### Library and version notes

No dependency is added or updated. No web research was needed: the story uses only the workspace's own crates and `core`.

### Flow

- No worktree. Branch `story-9-6-capacity-pressure-eviction` off `main` in each repository's own directory. Draft PRs against `main`; `blockchain`, `configuration` and `node-rp2040` are merged together.

### References

- `_bmad-output/planning-artifacts/epics.md`: Story 9.6 with its notes; Stories 9.8, 9.9; rows E9-13, E9-14.
- `9-8-formal-model-capacity-pressure-eviction.md`: F1–F10, Q1–Q7, RD1–RD7.
- PRD FR2, FR19, FR20, FR21, FR57, FR58, FR59, FR63, FR70.
- Decision register: DEC-188, 206, 208, 274, 464, 503, 509, 511, 516, 522, 551, 554–560, 562–565.
- `deferred-work.md`: 108, 359, 362, 469, 718.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6 (`claude-opus-5-6`)

### Debug Log References

`story-9-6-review.gates.log`, `story-9-6-mutation.log`, `story-9-6-footprint/`, `story-9-6-review-footprint/`

### Completion Notes List

- 2026-12-22 create-story: context analysis completed; the model increment ran before the decisions; F10's probe ran in a scratch copy, no code repository was changed.

- **Task 0** (KB draft PR #135, model draft PR #12): DEC-566..570 registered, DEC-559 / 562 / 564 amended, PRD FR2 / FR19 / FR57 with the FR index and the algorithm summary; the model increment.
- **Task 1**: the rebuild counts `head_ref_count` before it evicts (own commit).
- **Tasks 2–5**: `api/eviction.rs` holds the one policy (`plan_eviction` → `Eviction::{None, BeforeSlot, BeforeEntry}`, `rebuild_chain_heads`, `evict`); `chain_heads.rs` keeps the mechanics only (`evict_one`, `select_eviction_victim` gone) and links a waiting branch before an entry is asked for. The FR2 evaluator (`api/acquisition.rs` `evaluate_stopping_condition`, `shared_ancestor`, `outranks_above`) takes its candidates from the block tree and serves the live path, the eviction in Collecting and the restart. The tentative configuration is re-established before the heads (`api/restart.rs`).
- **Task 6**: 654 slots in `profile.rs`, both `memory.x`, the probe and the reference `BuildLimits`; 1 320 KB is 330 pages, 3 of them control plane, 2 slots a page: exactly 654. Check 16's boundary test keeps an explicit 604-slot build.
- **Finding, fixed (older than this story):** a reverse arrival that joined two fragments left the joined entry asking for the block that had just arrived, so the older gap was never requested. Confirmed on `main` with a probe test; the entry now takes the missing parent of the lower fragment. The dev-story fix worked for one order of the two entries only; the code review found it (P1) and the hash is now read before the tail is written, tested in both orders, at a tip and at an inner block (`a_reverse_arrival_that_joins_two_fragments_keeps_the_missing_parent`).
- **For the review, no decision taken:**
  - AC4.6's bound holds per table and only without a tie: each comparison of two branches with equal value and tip sequence reads both creators again (39 tied tips: 76 reads; review P13). A block that needs both a slot and an entry can read a block twice: 10 reads over 7 blocks in `a_decision_reads_only_blocks_off_the_active_chain`. At the defaults that is at most about 200 reads, about 0.4 s, once per filling of both tables.
  - `branch_independent_keys_beyond_node_zero` (`api/tests/switch.rs`) passes unchanged; its eviction is incidental.
  - The restart tests stand in `api/tests/eviction.rs`, not `restart.rs`: they share its world.
  - Most scenario fixtures were first invalid under the protocol (replay slots, window, creator order) and were corrected; no rule was changed for a fixture (DEC-393).
  - The re-entry to Collecting never evicts (its tips are Ready's, each with an entry), so the order of the phase and the rebuild there has no effect: the one surviving mutant.
- **Task 9** (`story-9-6-mutation.log`): 73 mutants, 72 killed, 1 equivalent. The first run's survivors gave three new assertions or tests (reads of a last resort, a tie with the active head, `a_foreign_active_head_stays_under_its_evicted_child`) and removed two lines without effect.
- **Task 10** (`story-9-6-review.gates.log`, head `ad3fdc3`): every command exit 0; 1078 passed / 1 ignored per scheme. Footprint (`story-9-6-footprint/`, against `main`, same path; schnorr / bls-min-sig / bls-min-pk): static RAM +2 600 B each, flash +2 320 / +2 156 / +2 128 B, peak stack -8 / +200 / -8 B, margin 18 204 / 17 788 / 18 104 B, largest fit 1 356 / 414 / 485 nodes. No run on a board.
- **Task 11**: KB `02a2c3f` (PR #135), both checks 0 findings; `deferred-work.md` 108, 359, 362, 469, 718 closed. Draft PRs against `main`: blockchain #72, configuration #25, node-rp2040 #12; merge these three together (path dependencies).
- **Code review** (2026-12-23): RD1 → DEC-571, RD2 → DEC-572, both (a); P1–P15 applied in blockchain `c1a428a` / `0b63f79` and KB `be2e707`; W1 deferred. Behaviour changed in three places: P1 (joined fragments), P2 (the restart looks up FR2's pick again after each eviction), P3 (a shortened branch of unknown value ranks at 0). Gates at `0b63f79`: every command exit 0, 1082 passed / 1 ignored per scheme. Mutation: 78 of 79 killed, the same one equivalent; six new mutants for the review. Footprint against `main` (`story-9-6-review-footprint/`; schnorr / bls-min-sig / bls-min-pk): static RAM +2600 / +2600 / +2600 B, flash +2356 / +2192 / +2168 B, peak stack -8 / +200 / -8 B, margin 18204 / 17788 / 18104 B, largest fit 1356 / 414 / 485 nodes.
- **After the review** (2026-12-23, Project Lead → DEC-573): `head_ref_count` is stepped by edge instead of recomputed at every admission and deletion, because later builds hold far more blocks; it is the number of stored children, 0 for a tip. Blockchain `7c0c891`. The whole suite ran once with a full count compared after every admission: no difference; two test helpers that insert a block past the admission now count its edge. Gates at `7c0c891`: every command exit 0, 1082 passed / 1 ignored per scheme. Mutation: 81 of 82 killed, the same one equivalent; four mutants for the counts. Footprint against `main`: static RAM +2600 / +2600 / +2600 B, flash +2368 / +2204 / +2176 B, peak stack -8 / +200 / -8 B, margin 18204 / 17788 / 18104 B (`story-9-6-review-footprint/` holds this measurement).
- **Not built:** nothing of this story. The marked top (DEC-559's second half) is Story 9.9's.

**Test ledger (DEC-402).** Tests are in `api/tests/eviction.rs` unless a file is named.

| AC | Tests |
|---|---|
| AC1 | `a_restart_keeps_shared_ancestors` (fails on `main`; AC1.2's shape with the four head slots of the test world instead of two, reached with two more orphans) |
| AC2 | structure: `api/eviction.rs` is the only victim choice; own blocks: `an_own_block_is_refused_like_any_other`; AC2.3: `the_same_blocks_leave_the_same_tables` |
| AC3 | `the_farthest_unconnected_branch_goes_first`, `equally_far_unconnected_branches_go_by_hash`, `connected_branches_go_by_value_sequence_creator_and_hash`, `an_unreadable_creator_leaves_the_tie_to_the_hash`, `a_held_child_ranks_with_the_active_value`, `an_unjudged_side_branch_ranks_with_its_entry` (AC3.4), `an_unvalued_tip_is_judged_again`, `in_collecting_the_lowest_tip_goes_and_the_pick_stays` |
| AC4 | `an_own_branch_never_gives_its_entry`, `of_several_forks_on_an_own_block_the_last_stays`, `for_a_slot_a_branch_goes_down_to_its_own_block`, `an_unreadable_block_counts_as_own`, `an_own_block_below_the_window_may_go`, `in_collecting_own_branches_go_last_for_a_slot`, `in_collecting_the_awaited_block_may_be_refused` (DEC-571), `a_decision_reads_only_blocks_off_the_active_chain` |
| AC5 | `the_parent_of_the_arriving_block_stays`, `a_waiting_branch_stays_while_another_can_go`, `waiting_names_the_hash_and_the_sequence` |
| AC6 | `a_waiting_branch_gives_its_tip_as_a_last_resort`, `the_lowest_own_branch_yields_to_the_active_chain`, `own_branches_of_one_fork_yield_by_tip_and_hash` |
| AC7 | `one_eviction_frees_the_slot_and_the_entry`, `the_slot_victim_serves_when_it_frees_the_entry_too`, `a_second_invalid_block_costs_nothing`, `a_block_that_is_not_stored_costs_no_entry`, `an_own_block_is_refused_like_any_other`, `in_collecting_the_awaited_block_may_be_refused` (AC7.3 with a tentative configuration), `an_arriving_configuration_replaces_the_evicted_one` (AC7.4) |
| AC8 | `chain_heads.rs`: `a_reverse_arrival_needs_no_entry_in_a_full_table`, `a_reverse_arrival_that_joins_two_fragments_keeps_the_missing_parent`, `a_reverse_arrival_links_every_branch_that_waited`, `admission_counts_child_edges` |
| AC9 | `a_foreign_active_head_stays_under_its_evicted_child`, `a_trimmed_fragment_keeps_its_recovery_state`, `for_a_slot_a_branch_goes_down_to_its_own_block` (value), `an_unvalued_tip_is_judged_again`, `a_head_left_childless_takes_its_entry_back`, `an_evicted_tentative_configuration_is_replaced`, `an_arriving_configuration_replaces_the_evicted_one`; AC9.5: `consistent`, called after the evictions (in Ready a live seed source is required, elsewhere none may stand) |
| AC10 | `the_only_child_of_the_head_goes_only_to_another_child` |
| AC11 | `in_collecting_the_lowest_tip_goes_and_the_pick_stays`, `a_restart_keeps_the_pick_and_then_the_own_branches`, `a_tentative_restart_knows_its_pick`, `a_restart_follows_the_pick_of_a_reloaded_configuration`; `api/tests/acquisition.rs`: `fr2_pick_does_not_depend_on_the_slot_order`, the older tests unchanged |
| AC12 | configuration `tests.rs` (check 16's boundary); the footprint; both `memory.x` |
| AC13 | `a_rival_requested_backwards_connects_and_wins` (`longRivalTest`; `growingRivalTest`: the rival's own new tip arrives and the recovery goes on), `an_orphan_may_take_a_side_branch` (`fragmentTest`), `the_lowest_own_branch_yields_to_the_active_chain` (`ownFillsTest`) |
| AC14 | `the_same_blocks_leave_the_same_tables`; the gates log; the mutation log |

### File List

- `moonblokz-blockchain`: `src/api/acquisition.rs`, `src/api/admission.rs`, `src/api/eviction.rs` (new), `src/api/forward.rs`, `src/api/genesis.rs`, `src/api/mod.rs`, `src/api/outcomes.rs`, `src/api/restart.rs`, `src/api/switch.rs`, `src/api/tests/acquisition.rs`, `src/api/tests/eviction.rs` (new), `src/api/tests/mod.rs`, `src/api/tests/window.rs`, `src/blocks.rs`, `src/chain_heads.rs`, `src/intake.rs`
- `moonblokz-configuration`: `src/lib.rs`, `src/tests.rs`, `tools/config-encoder/src/lib.rs`
- `moonblokz-node-rp2040`: `memory.x`, `src/main.rs`, `src/profile.rs`, `tools/footprint/probe/memory.x`, `tools/footprint/probe/src/main.rs`
- `moonblokz-info`: `moonblokz-algorithmic-risk-register.md`, `moonblokz-blockchain-algorithm-summary.md`, `moonblokz-blockchain-architecture.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-security-model.md`, `moonblokz-configuration-specification.md`, `moonblokz-decision-register.md`, `moonblokz-system-constraints.md`
- `moonblokz-model`: `README.md`, `blocktree.qnt`
- `_bmad-output/implementation-artifacts`: this file, `deferred-work.md`, `sprint-status.yaml`, `story-9-6-review.gates.log`, `story-9-6-mutation.log`, `story-9-6-footprint/` (new)

### Change Log

- 2026-12-22: story created (ready-for-dev).
- 2026-12-23: D1–D5 ratified, all (a); dev-story started.
- 2026-12-23: dev-story completed (Tasks 0–11); status review.
- 2026-12-23: code review completed (RD1, RD2 ratified; P1–P15 applied; W1 deferred); status done.
- 2026-12-23: after the review, `head_ref_count` stepped by edge (DEC-573).
