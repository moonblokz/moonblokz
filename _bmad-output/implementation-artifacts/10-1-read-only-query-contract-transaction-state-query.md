# Story 10.1: Read-Only Query Contract and Transaction-State Query (FR40)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 and D2 are RATIFIED (2026-12-23): (a), (a) → DEC-606, DEC-607.** The epic-level decisions are ratified: DEC-596 (whole transaction), DEC-597 (`Unreadable`), DEC-598 (twin verified at intake), DEC-605 (model items, debug assertion).
>
> **Register numbers.** Next free: **DEC-606** and **O-058**, as recorded when the Epic 10 reconciliation was merged (2026-12-23). Re-verify against the register and `_bmad-output` before use.
>
> **Baselines (2026-12-23, `main`, clean):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `8c98b37` | The query, the intake check, the assertion, the consistency check, tests |
> | `moonblokz-model` | `7f7b8d1` | The increment, on branch `story-10-1-t1-spacing` (uncommitted) |
> | `moonblokz-info` | `085c929` | Decision rows, PRD FR40, architecture, completion rows |
> | `moonblokz-mempool` | `6eed51a` | No change expected |
> | `moonblokz-node-rp2040`, `moonblokz-node-runtime` | `7698342`, `80ffc3b` | No change expected; footprint only |

## Story

As a local application on a node,
I want to ask what happened to a transaction I hold,
so that I can tell a payment that is unknown, waiting, confirmed or final apart, and see when the block that confirms it is disputed (FR40).

## Context

`query_transaction_state` exists as a gate (`api/calls.rs`): `NotReady` outside Ready, `todo!()` inside. This story writes its body and, with it, the contract the queries of 10.2 and 10.3 follow: `&self`, no `NextCall`, a small value as the answer, `Unreadable` for a slot that cannot be read. It also closes three open items: the intake gap that hides a late-revealed twin (DEC-598), a debug assertion that fires on a read fault, and the narrow consistency check of the tests (DEC-594). The model increment comes first and is done.

### Findings of create-story

Each says how it was established.

- **F1 — The two model items are one.** *Model.* W2 (the sibling re-derives its balance mark) cannot be told apart from the right rule while trigger-1 replays are not balance blocks: an opener is a balance block only where trigger 2 holds, and there both rules agree. With W1 fixed they differ at every position that owes a balance replay. The reconciliation note named an adversary's opener as the case; that was wrong, and `epics.md` is corrected.
- **F2 — The existing scan stops at the first unreadable block.** *Code reading.* `ancestry_carries` (`api/duplicate.rs`) returns `Err` at the first failed read. FR40 has to go on and answer `Confirmed` when a readable block holds the transaction (DEC-597), and it needs the block's sequence, not a yes. See D1.
- **F3 — The knowledge base does not say what an unreadable twin means.** *Text against text.* `epics.md` E10-3 says "an unreadable one gives `Unreadable`"; DEC-597 and PRD FR40 allow `Unreadable` only when the transaction was not found. See D2.
- **F4 — A mempool hit is not always the answer.** *Code reading.* An entry with the scan-pending mark (DEC-373) may be on the chain. `deferred_from` already returns that mark, so the mempool crate needs no change.
- **F5 — `final` is a reserved word in Rust.** The fields are `is_disputed` and `is_final`.
- **F6 — The same bytes can be on the chain twice.** *Code reading.* A zero-input carry-forward has no reference of its own, so the carry-forwards of two outputs with the same address and amount are byte-equal. The scan runs from the head down, so it reports the newest. Every other form is unique by its key in the window (DEC-354).
- **F7 — `run_obligation_tip` may name an empty slot.** *Code reading.* It is cleared when the slot is filled again, not when it is freed. The consistency check must accept an empty slot and refuse another node's block.

### Model increment (`moonblokz-model` `lifecycle.qnt`; DEC-605, DEC-509, DEC-593)

Run 2026-12-23 on `7f7b8d1` plus the branch's change. Two new constants, off in every earlier instance: `BAL_DUE` (the positions whose replay is a balance block) and `SIB_COPY` (the sibling copies the opener's mark). Setting: the ratified rules of Stories 9.4 and 9.5 (trigger 2 and replays before a due fact block, a balance opener arms the sibling), no hold.

| Rule | Instance | Result |
|---|---|---|
| A trigger-1 replay resets the spacing | `lifecycleT1Resets` `t1ResetsTheSpacingTest`, `t1ResetsInsideARunTest` | trigger 2 moves from position 4 to 6; also when the replay stands inside a run |
| Control: no reset | `lifecycleT1NoReset` `withoutTheResetT2IsAtFourTest` | trigger 2 at 4 |
| The sibling copies the opener's payload | `lifecycleT1Resets` `siblingCopiesTheBalanceTest` | both are balance blocks |
| Control: the sibling re-derives | `lifecycleT1SiblingRederives`, `lifecycleT1NoHoldH5ReplaysRederive` | `siblingsAgree` violated (scenario, and a random run within a second) |
| Liveness (`noPermanentSplit`, `noFreeze`) | `lifecycleT1QuietSlots`, `lifecycleT1NoHoldH5Replays`, `lifecycleT1H5L1` | 4 × 6 000 runs each, no violation; `siblingsAgree` 6 000 runs each, no violation |
| Control: no obligation arms the schedule | `lifecycleT1QuietSlotsUnarmed` | `livenessNoHold` violated within a second |
| The runs reach the case | `noT2AfterT1` (a witness) on the three instances | violated within a second on each |

- **Regression.** All 40 scenario tests of `lifecycle.qnt` pass. `lifecycleT2FirstQuietSlots`, `lifecycleT2FirstNoHoldH5Replays` and `lifecycleT2FirstH5L1` ran again with 6 000 runs each, no violation. The earlier instances have both constants off, so their transitions are unchanged by construction.
- **Commands.** `quint run lifecycle.qnt --main <instance> --invariant <property> --max-steps 60 --max-samples 6000 --seed 0xa101..0xa106 --backend=rust`; the liveness seeds are `0xa101` to `0xa104`.
- **Result for the module:** no finding. `spacing_due` (`api/balance.rs`) stops at any balance block, and `build_sibling_into` (`api/sibling.rs`) copies the payload, so the module already does what the model now says.
- **Outside the model:** `BAL_DUE` is a fixed set. That a balance block's own replay falls due `W` positions later is not modeled.

## Acceptance Criteria

*Written for the ratified D1 and D2.*

**AC1 — The contract.**
1. `query_transaction_state(&self, tx: &TransactionView<'_>) -> Result<TransactionState, TxStateQueryError>`. It changes nothing but the note of a corrupt slot (DEC-588), and it returns no `NextCall`.
2. Outside Ready it returns `Err(NotReady)`, in Collecting and in Processing, also with a mempool or a chain that would match.
3. The states are `Unknown`, `InMempool` and `Confirmed { depth: u32, is_disputed: bool, is_final: bool }`. The errors are `NotReady` and `Unreadable`.

**AC2 — Which state (FR40, DEC-596, DEC-597).**
1. A mempool entry with the same bytes gives `InMempool` without a block read, a Deferred one included. An entry with the scan-pending mark is looked up on the chain first.
2. Otherwise the scan runs from the head down to the transaction's inclusion floor, never below `S_tail`. It reads each transaction block in that range once at most and no other block. A transaction whose floor lies above the head costs no read.
3. The match is on the exact bytes. The same payment with another fee is `Unknown`.
4. Found on the chain gives `Confirmed`, also when another block in the range could not be read. Not found, with a block in the range unreadable, gives `Err(Unreadable)`, also for a scan-pending entry. Not found and all readable gives `InMempool` for a scan-pending entry, else `Unknown`.
5. A transaction only on a side branch, or only in a block of the horizon below `S_tail`, is `Unknown`.
6. `depth` is `S_head − confirming sequence`: 0 in the head block. If the same bytes stand in two blocks, the newer one counts (F6).

**AC3 — The two flags (DEC-468, DEC-508, DEC-598; I-48).**
1. `is_final` is true exactly when the confirming sequence is at most `S_head − H` and the active chain is at least `W` long (`S_head ≥ W − 1`). Tested at depth `H − 1` and `H`, and on a chain one block short of `W`.
2. `is_disputed` is true when a held block outside the active chain, whose creator signature is verified, has the same parent and the same creator as an active block in `[S_head − H + 1, confirming sequence]`. A twin above the confirming block does not count.
3. At depth `≥ H` no twin is looked for and nothing is read for it: a final answer never fails on a twin.
4. The flag clears when the depth reaches `H` or when the twin leaves the tree. An approval of the block does not clear it.
5. An honest fork (another creator) and an unverified sibling do not set it.
6. A twin that was found decides, whatever else is unreadable. With none found and a candidate unreadable, the query returns `Err(Unreadable)` (D2).

**AC4 — Intake verifies the twin (FR9, DEC-598).**
1. Given a received block whose parent is an active block, and an active block with the same creator at its sequence, when the creator's seed source lies above the parent, then the creator signature is verified before the write. A valid one is stored with its verified mark; a forged one is `Rejected(InvalidEvidence)` and leaves no slot written. Both tests fail on `main`.
2. A block by another creator at that sequence is treated as today: not verified, not refused.
3. If the active block cannot be read, the arriving block is judged as today and stored unverified.
4. A block that DEC-214's bound already covers costs no extra read.
5. The FR40 query reports the twin of AC4.1 as disputed.

**AC5 — The debug assertion (deferred-work, Story 9.7's review W1).** With the active chain's configuration block unreadable at the FR8 lock, a debug build goes on as the release build does: the block stays, nothing is deleted. A configuration on the active chain that was read and differs still fails the assertion. The runtime guard stays (DEC-511).

**AC6 — The consistency check (DEC-594).** The shared check covers every field of architecture §6.4's list:

| Field | What must hold after a call |
|---|---|
| `active_chain_head_idx`, `snake_chain_tail_idx` | in Ready a held, active block, the tail at or below the head; outside Ready the tail is `NONE_REF` |
| `parent_ref` | `NONE_REF`, or a held block one sequence lower whose hash is the child's `previous_hash` |
| `chain_heads` entries | the head is a tip; the connection point is a held block |
| `tentative_config_block_idx` | `NONE_REF`, or a held chain-config block |
| `seed_source_idx` | as today |
| `run_obligation_tip` | `NONE_REF`, an empty slot, or a block of the local node (F7) |
| `corrupt_slot` | `NONE_REF` after a state-changing call |

It lives in the shared fixtures, is generic over the build's sizes, and runs after every step of the eviction tests and in at least one test that sets each field: an own run off the active chain, a tentative configuration, the release of a corrupt slot. For each field a mutant that drops its clearing point fails it. A field whose mutant the check cannot kill is reported, not ticked.

**AC7 — Quality.** Replay: the same events give the same answers, the mempool part apart (FR63). The gates per scheme, Miri `init_`, the footprint against `main` in the same path. All logged with exit codes.

## Decisions

Checked against system-constraints §0.1 (DEC-139).

### D1 — One chain walk, or a second one for the query? (F2)

- **(a) The query uses `ancestry_carries`, which changes for all its callers (recommended).** The walk returns the sequence of the block that matched. A block it cannot read is remembered and passed over; at the end, without a match, the result is `Err`. Reasoning: the walk exists once, and the new behavior is also better for the two callers it has. FR14 intake answers Already-confirmed where it stopped at a fault and could only hold the transaction as Deferred. The FR6 duplicate check of a block still never takes a fault for evidence, since a match is a real duplicate whatever another slot holds. An inconsistent ancestry still ends the walk at once. Cost: after a fault the walk reads the rest of its range, at most a full window, and only in that case.
- **(b) A walk of its own for the query.** Rejected: the bound, the payload filter and the cycle guard would exist twice.
- **(c) `ancestry_carries` with a switch for what a fault does.** Rejected: two behaviors to test, and the old one has no advantage.

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-606

### D2 — What does the query answer when it cannot tell whether a twin exists? (F3; completes DEC-597, DEC-598)

- **(a) `Err(Unreadable)` (recommended).** Reasoning: the flag is there to warn a payee. "Not disputed" would be a claim the node cannot make, and "disputed" would be a false alarm. The caller asks again after the next state-changing call has released the slot. It concerns only confirmations less than `H` deep; a final one is never affected (AC3.3). Cost: the caller does not learn the depth in that moment.
- **(b) `Confirmed` with `is_disputed: true`.** Rejected: on a permanent read error an honest payment stays disputed until it is `H` deep.
- **(c) `Confirmed` with `is_disputed: false`.** Rejected: it hides a twin the node holds.
- **(d) A third value, "not known".** Tempting, because it keeps the depth. Rejected: every caller has to handle one more case for a rare local fault, and most would treat it as (a).

**RATIFIED (a)** — Project Lead, 2026-12-23 → DEC-607

## Tasks / Subtasks

- [x] **Task 0 — After ratification** (`moonblokz-info`, branch `story-10-1-transaction-state`, draft PR): register rows DEC-606, 607; DEC-597's sentence and PRD FR40 completed with D2, Provenance and the FR index. Commit the model increment with its README section and open its draft PR.
- [x] **Task 1 — The twin at intake (AC4).** Write AC4.1's two tests first and see them fail. In `tier1_admit_at` (`api/admission.rs`), after `key_is_branch_independent` said no: a helper in a frame of its own finds the active block at the sequence (`ancestor_at`) and reads its creator (`header_at`). Correct the comments there and at `twin_of` (`api/switch.rs`), which still announce the query as a user of `twin_of`.
- [x] **Task 2 — The walk (D1).** `ancestry_carries` returns `Result<Option<u32>, ()>` and goes on past a failed read; its two callers follow. Tests: FR14 and the block check with an unreadable block above the match, and with one and no match.
- [x] **Task 3 — The query (AC1–AC3).** New child module `api/query.rs`; the four gates move there from `api/calls.rs`, and the empty `src/queries.rs` goes. The flags use `due_twin_fact`'s RAM filter (`api/twin.rs`), taken out into one helper both call; the query verifies no signature.
- [x] **Task 4 — The assertion (AC5).** Assert that the verdict is not `Differs`; `chain_config_block_matches_lock` goes if nothing else calls it.
- [x] **Task 5 — The consistency check (AC6).**
- [x] **Task 6 — Mutation run.** At least: the mempool hit scanned, or a scan-pending one answered at once; the floor one too high, one too low, and not bounded by `S_tail`; the match by key instead of bytes; the scan from the floor up; a fault ends the walk; a fault forgotten; `H − 1` and `H + 1` for `H` in `is_final`; the `W` condition missing or off by one; the twin range off by one at both ends; an unverified sibling counted; another creator counted; the twin looked for at depth `H`; the unreadable twin ignored; the intake check missing, without the creator comparison, and without the mark; AC6's one per field.
- [x] **Task 7 — Gates and footprint (AC7).** Logs in `story-10-1-review.gates.log` with exit codes and head commits.
- [x] **Task 8 — Completion.** Test ledger with the mutant each test kills (DEC-402, DEC-592); the knowledge-base rows below; `deferred-work.md`: the items owned by Story 10.1 (the two model items, the debug assertion, the consistency check); draft PRs against `main`, never stacked; `operating-model-built-check.py` and `terminology-check.py` without a finding.

### Review Findings

Code review, 2026-12-24 (three independent layers, every finding checked in the code): 2 decisions, 9 patches, 0 deferred, 4 dismissed.

- [x] [Review][Decision] **RD1 — a twin pair that arrives on a side branch is not reported after the switch.** Intake checks a sibling only against the *active* block at its sequence. If two blocks of one creator arrive on a parent off the active chain (or beside another creator's active block) while the creator's seed source lies above `S_tail`, both are stored unverified. A switch that activates one verifies only that one; the other stays unverified, and FR40 answers `is_disputed: false`. It gets its mark only if the node builds the fact block itself. DEC-598's list of accepted cases does not name it. `is_final` is not affected.
  - **RATIFIED (d)** — Project Lead, 2026-12-24 → DEC-608. At the end of every state-changing call (`settle_call`), in Ready, the node looks for an unverified sibling of an active block in the last `H` blocks (`twin_candidate`), and settles it with `twin_of`: a real twin is marked, a forgery is deleted with its descendants, an unreadable one stays. At most one signature check per call; while a candidate remains after progress, the call asks for the next one at once. Reasoning: an attacker chooses the arrival order (parent withheld, or the pair sent on a side branch), so the gap can be produced from outside; every such order ends in the same state at the end of a call. It also covers a twin stored in Collecting or before a restart, so DEC-598's accepted cases go, except a failed read. The intake check stays: it refuses a forgery before the write. Rejected: (a) accept the gap (externally triggered); (b) two separate fixes, at the parent's connection and after a switch (one rule in two places, Collecting and restart still open); (c) verify on the side branch at intake (the key is not certain there, a valid block could be refused).
  - Tests: parent last, switch, Collecting, restart, each with a real and a forged twin; the bound of one check per call; no repeated immediate call when a read fails. All present; the footprint is in the completion notes.
- [x] [Review][Decision] **RD2 — DEC-606 also changes FR15's rescan, and no decision says so.** A scan-pending mempool entry whose match lies below an unreadable block is now removed as confirmed; before, it stayed pending (DEC-373: "another read fault → left untouched"). The story counted two callers of the walk; `already_confirmed` has a second user, `reevaluate_deferred`.
  - **RATIFIED (a)** — Project Lead, 2026-12-24 → DEC-609: keep it and state it. The match was read in an active block, so the entry is confirmed; without a match a fault still leaves it pending; a switch that undoes the block re-adds it. Rejected: (b) the old behavior for FR15 only (a switch in the shared walk, which DEC-606 rejected; it only delays the removal).
- [x] [Review][Patch] **P1** — PRD FR16 and FR10 (b) state the intake signature rule without the twin (DEC-598), and FR16 also without DEC-214's bound.
- [x] [Review][Patch] **P2** — `outcomes.rs`: `is_disputed` counts blocks less than `H` deep, not blocks "not yet final"; the two differ on a chain shorter than `W`. The local name `not_final_from` in `query.rs` likewise.
- [x] [Review][Patch] **P3** — `consistent` loops over the mempool's byte size (`MB`) instead of the block table (`B`): harmless at today's sizes, wrong by name. Its doc says "held block" where a freed slot is allowed.
- [x] [Review][Patch] **P4** — AC4.1: the genuine and the forged twin in one test, so the mutant showed only the forged half. Split, run both on `main`'s intake, and compare the storage writes instead of the free slot.
- [x] [Review][Patch] **P5** — AC4.3 is tested with an I/O error only. With a corrupt active block the intake read notes the slot and the node releases it at the end of the call (DEC-584): test it and say so in the comment.
- [x] [Review][Patch] **P6** — AC2.6 (the same bytes twice) and AC7 (replay) have no test and were ticked.
- [x] [Review][Patch] **P7** — the notes count two mutants the consistency check does not kill; `idx-config-reload-evict` is a third.
- [x] [Review][Patch] **P8** — stale text: ADR-008 and ADR-INDEX (`queries.rs`), architecture §4.2 ("the FR40 disputed flag is 10.1"), the register rows amended by DEC-598 and DEC-606, comments in `lifecycle.rs`, `acquisition.rs`, `duplicate.rs`, `transaction_intake.rs`.
- [x] [Review][Patch] **P9** — the model runs are one summary line in the gates log; save the per-run lines with exit codes.

**Resolved 2026-12-24, all applied** (blockchain `8dd2fd7`, KB `86ecd12`). Notes: P4 — with `main`'s intake and without the end-of-call check both halves of AC4.1 fail (8 failing tests). P9 — the per-run lines are in the gates log. While applying RD1, a mutant showed that a Ready check in `settle_twin` had no effect (outside Ready the active chain is block #0 at most); the check was left out.

Dismissed: that the test `snake_reset_sites_clear_the_tail` resets the seed sources by hand (the real reset has a mutant, `reset-seed-sources`, 10 tests fail); that the chain-config test does not prove its read (two mutants kill it); that `NotReady` hides a failed getter (they fail only outside Ready); that no other test covered an unverified twin's recovery (now RD1).

## Dev Notes

### What exists and must be used

| Need | Use | Where |
|---|---|---|
| The lowest sequence that can hold the transaction | `inclusion_floor` | `api/duplicate.rs` |
| The window `(S_tail, S_head)` | `active_snake_chain_window` | `api/calls.rs` |
| The chain walk | `ancestry_carries` (D1) | `api/duplicate.rs` |
| Reading a slot, with the corrupt-slot note | `view_retained`, `header_at` | `api/mod.rs` |
| `W`, `H` | `active_chain_length`, `verification_horizon` | `api/` |
| Mempool entries, the scan-pending mark | `entries_iter`, `deferred_from` | `moonblokz-mempool` |
| Candidate twins from RAM | the filter in `due_twin_fact` | `api/twin.rs` |
| The verified mark | `is_signature_verified` (bit 5) | `blocks.rs` |

### Traps

- **The active flag is not the window.** Blocks of the horizon below `S_tail` keep `is_on_active_chain` (DEC-206). Bound by sequence.
- **Do not use `same_key` or `already_confirmed` for the query.** They match the uniqueness key: a payment with a higher fee, or a key registered by another sponsor, would read as confirmed.
- **Do not call `twin_of` from the query.** It verifies signatures: 13–14 s under BLS (DEC-598 rejected that).
- **`key_is_branch_independent` stays as it is.** Two other places call it with other bounds (`api/switch.rs`, `api/support.rs`).
- **One 2015 B buffer per frame, none beside another** (DEC-136): the walk, `header_at` and the intake helper each have their own frame. The arriving block's view is the caller's.
- **Fixtures.** AC4 needs a balance block that re-seeds a creator above the parent of the sibling: `seeding_balance_block` with `w6_node_one_prefix` (`api/tests/switch.rs`, `fr23_tail_advances_wait_for_the_commit`) shows the pattern. `FaultyStorage` and `FailingReadStorage` give the read faults. Forged blocks come from `resign` with a wrong key. A block a valid chain could not hold is a wrong fixture, never a reason for a branch in the code (DEC-393).

### Cost

A query that finds nothing reads the transaction blocks from the head to the floor: at most a full window, 0.9–1.1 s by Story 12.3's figures. The case with a reference about `W` deep is measured in Story 12.6 (DEC-596). The flags add two reads per sibling in the last `H` positions. The intake check adds one read, and one signature check per twin; a forged twin costs the node as much as any other forged side block does today.

### Knowledge-base scope

Operating model: §2 row *Queries* (the FR40 part), I-48, the FR70 flow's step 3. Architecture: §3.1 (the signature is there; the state's fields are not), §4.1 and §4.2 (`queries.rs` becomes `api/query.rs`), §6.4 (the check is built). Register: the status of DEC-594, DEC-596, DEC-597, DEC-598, DEC-605. PRD FR40 with D2.

### Not in this story

FR41 (10.2), FR42 (10.3), FR43 (10.4), FR55 (10.5). Their gates move with the file and stay `todo!()`. `is_block_known`, `is_transaction_known` and `snake_chain_tail_sequence` belong to Story 12.6.

### Learned in Epic 9

- In every story the review found tests that pass without the behavior they name. Run the mutant before you tick the test (DEC-592).
- Restore a mutated source from a backup, compare it byte by byte, and give it a fresh modification time.
- A stored slot index outlived its block three times. This story adds no new stored index; if one appears, it joins §6.4's list.
- No new dependency and no library question in this story, so no web research was done.

### References

- `epics.md`, Epic 10: *Epic-start reconciliation (2026-12-23)*, Story 10.1
- `moonblokz-blockchain-prd.md`: FR9, FR40, FR58, FR70
- `moonblokz-blockchain-architecture.md`: §3.1, §4.2, §6.4
- `moonblokz-decision-register.md`: DEC-182, 206, 214, 274, 354, 373, 468, 508, 584, 588, 594, 596–598, 605
- `moonblokz-algorithmic-risk-register.md`: AR-020 (the payee depth table the API documentation points to)

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6

### Debug Log References

- `story-10-1-review.gates.log`, `story-10-1-mutation.log`, `story-10-1-footprint/`

### Completion Notes List

- **Task 0:** DEC-606, DEC-607 registered (KB draft PR #141); the model increment is draft PR #15.
- **Task 1:** one new helper, `active_creator_above`. The tests of AC4 were first shown to fail with a mutant only; the code review ran them against `main`'s intake (P4).
- **Task 2:** `ancestry_carries` returns the sequence of the match and goes on past a failed read.
- **Task 3:** `api/query.rs`; the twin filter is `twin_candidate` (`api/twin.rs`), shared with `due_twin_fact`. `query_transaction_state` now takes the whole transaction, an API change without a caller outside the tests.
- **Task 4:** `chain_config_block_matches_lock` had no other caller and is removed.
- **Task 5:** `consistent` moved to the fixtures; `settled` of the head-mark tests now builds on it. Besides AC6's list it checks that no tentative block is named once the configuration is locked.
- **AC6, three mutants the check does not kill;** other tests do. Without the reload after an eviction (`idx-config-reload-evict`) two eviction tests fail. Without the release at the end of the call `settle_call` does not return, so no wrong state can reach the check. Without the clear at admission the state is consistent, but a good block is lost; `a_refilled_slot_is_not_released` fails.
- **Mutation (dev-story):** 47 mutants, all killed. The first run had one survivor, a side block on another parent counted as a twin; it has a test now.
- **Gates (dev-story)**, every command exit 0: 1165 passed / 1 ignored per scheme, Miri `init_` 6 passed, clippy, fmt, the `bench_inputs` self-check, node-runtime with its thumbv6m build.
- **Footprint (dev-story)** against `main`, same path (schnorr / bls-min-sig / bls-min-pk): node flash +12 / +16 / +8 B, static RAM 0, deepest task poll 0; `receive_block` +16 / +16 / +8 B of stack.
- **Code review:** 2 decisions, 9 patches, all applied. 1175 passed / 1 ignored per scheme, 59 of 59 mutants killed, every gate exit 0 (`story-10-1-review.gates.log`, second part).
- **Footprint after the review**, against `main`, same path (schnorr / bls-min-sig / bls-min-pk): node flash +360 / +364 / +348 B, static RAM 0, deepest task poll 0; `receive_block` +16 / +16 / +8 B of stack.
- **Limits of the evidence:** the footprint does not contain the query, because neither the node nor the probe calls it yet. FR58's reclamation removes a twin with the extension that makes it `H` deep, so the lower bound of the disputed range is tested with a planted twin. AC2.6's two copies are planted too.

**Test ledger (DEC-402, DEC-592).** Tests are in `api/tests/query.rs` unless a file is named; the mutants are in `story-10-1-mutation.log`.

| AC | Tests | Mutants |
|---|---|---|
| AC1 | `the_query_answers_only_in_ready`; `collecting_gates_ready_only_queries` (`admission.rs`); `a_query_leaves_the_release_to_the_next_call` (`head_mark.rs`) | `no-ready-gate` |
| AC2.1, 2.4 | `a_mempool_entry_answers_unless_its_scan_is_pending`, `an_unreadable_block_matters_only_without_a_match` | `pool-*`, `pending-answered-at-once`, `fault-*` |
| AC2.2, 2.3 | `the_walk_reads_down_to_the_floor`, `an_old_reference_is_found_near_the_head` | `floor-*`, `match-by-key`, `walk-from-the-floor` |
| AC2.5 | `a_transaction_below_the_tail_is_unknown`, `a_side_branch_confirms_nothing` | `floor-not-tail`, `floor-above-tail` |
| AC2.6, 3.1 | `depth_and_finality_follow_the_head` | `final-*` |
| AC2.6, two copies | `the_higher_of_two_copies_counts` | `walk-from-the-floor` |
| AC3.2, 3.4 | `a_twin_disputes_the_blocks_from_its_own_up`, `a_block_on_another_parent_is_no_twin` | `twin-*`, `candidate-*` |
| AC3.3, 3.5, 3.6 | `only_a_verified_twin_disputes`, `an_unreadable_twin_leaves_the_answer_open` | `unverified-counted`, `other-creator-counted`, `unreadable-twin-*` |
| D1 | `a_duplicate_below_an_unreadable_block_is_found` | `fault-ends-walk`, `fault-forgotten` |
| AC4 | `a_late_forged_twin_is_refused_before_the_write`, `a_late_twin_is_verified`, `a_late_twin_of_a_corrupt_block_releases_the_slot`, `a_late_fork_by_another_creator_is_not_judged`, `a_late_twin_of_an_unreadable_block_is_not_judged`, `a_covered_key_costs_no_read` | `intake-*` |
| AC5 | `an_unreadable_config_block_survives_the_lock`, `a_differing_config_on_the_active_chain_is_a_defect` (`chain_config.rs`) | `assert-*` |
| AC6 | `consistent` (`fixtures.rs`) in the eviction, head-mark and window tests and `a_slot_refilled_by_another_node_is_not_the_runs_tip` (`branch.rs`) | `idx-*`, `reset-seed-sources` |
| AC7 | `the_answers_are_deterministic` | `twin-high+1` |
| RD1 (DEC-608) | `a_twin_pair_ahead_of_its_parent_is_settled`, `a_twin_pair_on_a_side_branch_is_settled_by_the_switch`, `a_twin_from_before_ready_is_settled`, `one_twin_is_settled_per_call`, `an_unjudged_sibling_asks_for_no_call` | `settle-*`, `twin-low*` |
| RD2 (DEC-609) | `a_rescan_past_an_unreadable_block_removes_a_confirmed_entry` (`mempool_drive.rs`) | `fr15-fault-first`, `fault-ends-walk` |

### File List

- `moonblokz-blockchain`: `src/lib.rs`, `src/queries.rs` (removed), `src/lifecycle.rs`, `src/api/{acquisition,admission,calls,chain_config,duplicate,mempool_drive,mod,outcomes,query,schedule,switch,transaction_intake,twin}.rs`, `src/api/tests/{admission,branch,chain_config,eviction,fact,fixtures,head_mark,mempool_drive,mod,query,window}.rs`
- `moonblokz-model`: `README.md`, `lifecycle.qnt`
- `moonblokz-info`: `moonblokz-blockchain-architecture.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-decision-register.md`, `blockchain-adrs/ADR-INDEX.md`, `blockchain-adrs/ADR-008-…md`
- `story-10-1-review.html`
- `_bmad-output`: this file, `story-10-1-review.gates.log`, `story-10-1-mutation.log`, `story-10-1-footprint/`, `deferred-work.md`, `sprint-status.yaml`, `epics.md`

### Change Log

- 2026-12-23: created; D1, D2 ratified (DEC-606, DEC-607).
- 2026-12-24: built; status review.
- 2026-12-24: code review; RD1, RD2 ratified (DEC-608, DEC-609), nine patches applied; status done.
- 2026-12-24: the Project Lead accepted the four implementation choices of the end-of-call check (table order, one possible empty call, no comparison after a deletion, none while a re-entry is due); added to DEC-608.
