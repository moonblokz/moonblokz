# Story 10.5: Local Transaction-Creation Surface, Created / Held / Rejected (FR55)

Status: done
<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 is ratified: (a)** (Project Lead, 2026-12-25) → DEC-619: a node that is no longer Ready at the end of the call answers not-ready, at both entrances. The epic-level decision is ratified: DEC-604 (three outcomes, five rejection reasons).
>
> **Register numbers.** D1 takes **DEC-619**; next free after this story: **DEC-621** and **O-065** (checked 2026-12-25, no open PR in the three repositories below). Check again before use.
>
> **Baselines (2026-12-25, `main`, clean, equal to `origin/main`):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `9854c2a` | The call, its outcomes, tests |
> | `moonblokz-info` | `add5c5b` | Decision row, PRD FR55, architecture, operating model |
> | `moonblokz-mempool`, `moonblokz-node-runtime`, `moonblokz-node-rp2040` | `1b615f1`, `80ffc3b`, `7698342` | No change expected; build and footprint only |

## Story

As the application on a node,
I want to hand over a complete, signed transaction and learn whether it entered the mempool, waits there for missing context, or was refused and why,
so that I know whether to do nothing, correct the transaction, or send it again later (FR55).

## Context

The gate is built (Story 5.1): outside Ready the call answers not-ready with the pending deadline. In Ready its body is a `todo!()`. Everything it needs exists: `classify_and_admit` judges a radio transaction and adds it to the mempool (FR14, Story 7.3). This story gives that path a second entrance, whose answer says more. It adds no validation rule, no state and no random draw of its own.

Later users: Story 12.6 sends an accepted transaction on the radio, 12.8 chooses its vote target, 12.9 calls this function from the console and the simulator, Epic 15 submits transactions a phone signed.

### Findings (create-story, 2026-12-25)

*Tried* means run in a scratch copy of the repositories (Schnorr); the rest is code reading.

- **F1: `Created` and `Held` can be untrue when the call returns.** *Tried.* The call classifies and adds the transaction first; `settle_call` then releases a block found corrupt (DEC-584). If that block was on the active chain, the node leaves Ready and the mempool is cleared (DEC-315). Run on an implementation that returns the outcome as classified:

  | Case | Answer | Ready after the call | Mempool |
  |---|---|---|---|
  | The duplicate scan or the dry-run meets the corrupt block | `Held` | no | empty |
  | The twin check at the end of the call meets it (DEC-608) | `Created` | no | empty |

  FR55 promises that both answers mean "in the mempool". The caller would not send the transaction again, and would charge its vote to the scoring module. This is D1.
- **F2: One capacity flag is enough.** *Tried.* `classify_and_admit` returned `Option<ReceiveTransactionOutcome>`, with `None` for a refusal by the mempool. The radio call turns `None` into `Rejected`, the local call into `MempoolFull`. With the check of D1 (a) in the shared function, the whole suite passed: 1234 passed, 0 failed, three trial tests included; clippy clean. The only changed assertions are the ones that name the old `NotReady` variant (`tests/schedule.rs`, `tests/admission.rs`).
- **F3: `MempoolFull` never meets the node's own transactions.** *Tried,* 40 seeds, 6 arrivals each at a full pool: own transfers 240 of 240 `Created`; transfers of another node 230 `Created`, 10 `MempoolFull`. "Own" does not depend on the entrance: the local node signs it or, unless it is Deferred, is paid a balance output by it (FR33, DEC-395). A transaction submitted here for someone else, or one that spends only UTXOs and does not pay the local node, competes like any radio arrival and can be evicted later. The documentation of the call must say so.
- **F4: A refusal for lack of room can still evict others.** *Code reading.* Entries drawn before the arrival itself stay evicted (DEC-394). `MempoolFull` therefore does not mean "nothing changed".
- **F5: `Invalid` has two curable cases.** *PRD FR14, its named exceptions.* A reference above `S_head + W` is Rejected although the transaction may be good: the node may be more than `W` blocks behind the signer (DEC-357). And a signature that fails against the signer's key can hold after a switch to a branch that registered another key (DEC-361). PRD FR55 describes `invalid` as "no later state can cure". DEC-604's five reasons stay: the first case concerns only transactions signed elsewhere, against a longer chain, the second opens once in a node's life. The documentation and PRD FR55 name both.
- **F6: The call cannot be tested by the node build.** *Search.* `moonblokz-node-runtime` calls neither this function nor `receive_transaction`. The footprint shows only what the changed code costs elsewhere.

**Model scope (DEC-509):** none. The mempool is not part of the formal model, and no rule about blocks changes.

## Acceptance Criteria

*Written for D1 (a), ratified. DEC-604 replaces the epic's `Held(deferred)` and `validation-failed(kind)`.*

**AC1: The contract.**
1. `submit_local_transaction(&mut self, tx: TransactionView<'_>, now: u64) -> CallResult<LocalTransactionOutcome>`, the signature it has today.
2. `LocalTransactionOutcome` is `Created`, `Held` or `Rejected(LocalRejectReason)`; `LocalRejectReason` is `NotReady`, `AlreadyConfirmed`, `DuplicateInMempool`, `OutputUnavailable`, `Invalid` or `MempoolFull`; `HeldReason` is `Waiting` or `NotChecked`. All are exported from the crate. *(DEC-620, code review)*
3. Outside Ready, in Collecting and in Processing: `Rejected(NotReady)`, nothing classified, nothing added.
4. It is a root like `receive_transaction`: `begin_call` first, `settle_call` last, in every outcome, and the `NextCall` carries the pending deadlines. A created transaction that makes a block due moves the deadline exactly as a radio arrival does.

**AC2: One path (FR55, FR14).**
1. Both entrances run the same function; no check is written twice.
2. For the same state and bytes, the two entrances leave the same mempool and the same `NextCall`, and their outcomes correspond, with one exception: an unavailable output is refused here and held on the radio *(DEC-620)*:

   | FR14 outcome | Local outcome |
   |---|---|
   | `AcceptedToMempool` | `Created` |
   | `Deferred`, the output of a UTXO input is unavailable | `Rejected(OutputUnavailable)`, not added |
   | `Deferred`, a block could not be read | `Held(NotChecked)` |
   | `Deferred`, otherwise | `Held(Waiting)` |
   | `NotReady` | `Rejected(NotReady)` |
   | `AlreadyConfirmed` | `Rejected(AlreadyConfirmed)` |
   | `DuplicateInMempool` | `Rejected(DuplicateInMempool)` |
   | `Rejected`, by a rule | `Rejected(Invalid)` |
   | `Rejected`, by the mempool | `Rejected(MempoolFull)` |

3. Tested for each of the three transaction types where the outcome exists for it, with a vote for an unknown node (`Held`) and a vote for the signer itself (`Rejected(Invalid)`).
4. `ReceiveTransactionOutcome` keeps its variants; its `Rejected` still names no cause (FR10).

**AC3: What the answers mean.**
1. `Created`: the entry is in the mempool with the caller's exact bytes, is ordinary, and goes into the next block this node creates, if it fits.
2. `Held`: the entry is in the mempool, marked Deferred. When the missing context arrives, FR15 makes it ordinary without another call. `query_transaction_state` answers `InMempool` before and after.
3. `Rejected`: the transaction was not added.
4. A full mempool gives `MempoolFull` only to a transaction that is not the node's own; the same transaction sent again once there is room is `Created`. An own transaction is always admitted.

**AC4: The answer is true when the call returns (D1).**
1. If the node is no longer Ready at the end of the call, the answer is `Rejected(NotReady)`, whatever the classification said.
2. Tested for both cases of F1, a transaction classified Deferred and one classified Accepted, each on a corrupt block of the active chain. The mempool is empty and a deadline or a parent request is pending as after any release.
3. The radio entrance answers `NotReady` in the same cases.
4. A corrupt block off the active chain, or a read error that passes (`BackendIo`), does not make the answer `NotReady`: the node stays Ready. The read error can turn another answer into `Held(NotChecked)`.

**AC5: Determinism (FR63).** The same construction seed and the same calls give the same outcomes. The clock value changes only the deadlines. The call draws from the mempool's eviction stream, only when the mempool is full, and at its end from the replenishment stream, as every root does (DEC-461).

**AC6: The documentation of the call says:** the caller supplies a complete signed transaction, and nothing in it is changed, the vote included; what the caller should do on each reason; `Created` is no promise that the entry stays (F3); `MempoolFull` can have evicted others (F4); that an `Invalid` transaction can still become valid in some cases (F5); `AlreadyConfirmed` and `DuplicateInMempool` go by FR14's uniqueness key, so they can name a variant with another fee, while `query_transaction_state` matches exact bytes; sending the transaction on the radio is the caller's step.

**AC7: Quality.** The gates per scheme in `moonblokz-blockchain`, Miri `init_`, the build of `moonblokz-node-runtime`, the footprint against `main` in the same path. All logged with exit codes.

## Decision

Checked against system-constraints §0.1 (DEC-139): FR55's meaning of the outcomes, the release at the end of the call (DEC-584), its reason (DEC-587: no pass inside the call), state and flash.

### D1: What the call answers when the node leaves Ready before it returns (F1)

- **(a) Check Ready once more after `settle_call`; if the node left it, answer not-ready, at both entrances.** Reasoning: the answer is then true. The mempool is empty, so `Created`, `Held`, `DuplicateInMempool` and `MempoolFull` would all describe a state that is gone; `NotReady` says exactly what to do, send again when the node is Ready. FR14 asks for the same answer outside Ready. Cost: one comparison in the shared function, no state. It loses `Invalid` and `AlreadyConfirmed` in that rare case; the caller learns them at the next attempt.
- **(b) The same, at the local entrance only.** The radio's answer is not sent to anyone (FR10), so it matters less there. Rejected: the check must then sit outside the shared function, and the two entrances would answer differently about the same state, for no saving.
- **(c) Return the outcome as classified and document it,** as `receive_replenishment_request` does. Rejected: there a lost answer costs one round, and the missing bytes show it. Here the caller believes that a payment is on its way, and nothing tells it otherwise.
- **(d) Add to the mempool only after the end of the call.** Rejected: the deadlines are computed there from the mempool's content, so they would have to be computed twice, and the transaction's bytes would have to wait.
- **(e) Keep the mempool when the node leaves Ready.** Rejected by DEC-315, for reasons that still hold: the entries' verified marks and expiry belong to the chain that was just given up.

**RATIFIED (a)** — Project Lead, 2026-12-25 → DEC-619

## Tasks / Subtasks

- [x] **Task 0: After ratification** (`moonblokz-info`, branch `story-10-5-local-transaction-surface`, draft PR against `main`): register row DEC-619 with the rejected options; PRD FR55 and FR14, one sentence each on the end of the call; in FR55 the two exceptions of `invalid` (F5); their digests in the FR index.
- [x] **Task 1: The shared path (AC2, AC4)** in `api/transaction_intake.rs` and `api/calls.rs`.
  - [x] `classify_and_admit` tells a refusal by the mempool from a refusal by a rule (F2).
  - [x] One private function holds the root: `begin_call`, the gate, the classification, `settle_call`, the check of D1. `receive_transaction` becomes its first caller; all existing tests pass before the second caller is added.
- [x] **Task 2: The outcomes (AC1)** in `api/outcomes.rs`: the two enums; the exports in `api/mod.rs` and `lib.rs`; the two assertions of F2.
- [x] **Task 3: The call (AC1, AC3, AC6)** in `api/calls.rs`, with its documentation. Remove what is stale: the `todo!()`, the comment block above the two entrances (it still says `NextCall::Idle` and names the `todo!()`), and line 31 of `lifecycle.rs`.
- [x] **Task 4: Tests (AC1–AC5)** in a new file `api/tests/local_transaction.rs`; AC4 in `api/tests/head_mark.rs`, whose storage can lose single slots.
- [x] **Task 5: Mutation run (DEC-592),** before the review. At least: no Ready gate; no check at the end; the check only at one entrance; the check before `settle_call`; `settle_call` left out; `begin_call` left out; the `NextCall` replaced by `Idle`; each pair of neighbouring rows in AC2's table swapped; a capacity refusal reported as `Invalid`; a rule refusal reported as `MempoolFull`; the radio's `None` mapped to `Deferred`; a Deferred transaction not added; a Deferred one added as ordinary.
- [x] **Task 6: Gates and footprint (AC7).** Log in `story-10-5-review.gates.log`, with the exit code of every command and the head commit. The three schemes do not depend on each other: run them side by side.
- [x] **Task 7: Completion.** Test ledger with the mutant each test kills (DEC-402, DEC-592); the knowledge-base rows below; draft PRs against `main`, never stacked; `operating-model-built-check.py` and `terminology-check.py` without a finding; close D24 in `deferred-work.md` (this was the last gated body).

**Merge order:** the two PRs are independent.

## Dev Notes

### What exists and must be used

| Need | Use | Where |
|---|---|---|
| Classification and admission | `classify_and_admit` | `api/transaction_intake.rs` |
| Frame of a state-changing call | `begin_call`, `settle_call(before, now, Creation::Open, false, None)` | `receive_transaction`, `api/calls.rs` |
| Where the node leaves Ready | `release_corrupt_slot`, called by `settle_call`; `leave_ready` clears the mempool | `api/head_mark.rs`, `api/schedule.rs`, `api/switch.rs` |
| The mempool's answer | `AddResult::Rejected` | `moonblokz-mempool` |

### Traps

- **`Judgment.outcome` stays a `ReceiveTransactionOutcome`.** FR13, FR15 and FR43 read it through `judge_on_chain`. Only the result of `classify_and_admit` changes.
- **One mapping, not two.** The shared function returns the radio outcome plus the capacity case; only the local entrance translates. No `From` in both directions.
- **Match every variant in the translation, without `_`.** A new FR14 outcome must then fail to compile, not turn into a wrong reason.
- **Check Ready after `settle_call`, not before it.** The release happens inside.
- **Do not check that the entry is in the mempool instead.** That needs a hash and a search on every call; leaving Ready is the only thing in `settle_call` that empties the pool.
- **`MempoolFull` needs a transaction that is not the node's own** (F3). With the default node #0, use node #1's transfers.
- **A wrong fixture is fixed, never served by a branch in the code** (DEC-393).

### Fixtures

| Case | Fixture |
|---|---|
| Ready node with a registered node #1 and an output to spend | `faulty_utxo_genesis`, `faulty_utxo_genesis_seeded(seed)` |
| A valid transaction of each type | `a_valid_transaction_is_accepted_and_the_dry_run_leaves_no_trace` (`tests/intake.rs`) |
| Curable and incurable causes | `what_a_later_chain_can_cure_is_deferred`, `what_no_later_chain_cures_is_rejected` (`tests/intake.rs`) |
| Confirmed, duplicate | `a_transaction_on_the_chain_is_already_confirmed`, `a_key_already_in_the_mempool_is_a_duplicate` (`tests/intake.rs`) |
| Full mempool | fill with `transfer_by(1, NODE_ONE_KEY, …)`; about 1 arrival in 24 is refused, so run many seeds (F3) |
| `Held`, then promoted | `a_vote_target_registration_promotes_the_waiting_transfer` (`tests/mempool_drive.rs`) |
| Corrupt block met by the classification | `world()` with `corrupt(&mut bc, &a[lost])` (`tests/head_mark.rs`); node #0's transfer to itself, `transfer_by(0, 1, 0, 5, anchor, TEST_TRANSFER_FEE, 1, 7)`, anchored at 1, with `lost` 2 |
| Corrupt block met by the twin check, transaction Accepted | `failing_chain(8)` with `plant_sibling(&mut bc, 6, creator_at(6), false)` (`tests/query.rs`) and the active block #6 corrupt; `FailingReadStorage` gives only `BackendIo` today, so the integrity error must become selectable |
| Collecting node with a pending deadline | `submit_local_transaction_returns_the_pending_recovery` (`tests/schedule.rs`) |

To compare the two entrances (AC2.2), build the same world twice, give one transaction to each entrance, and compare outcome, mempool content with its marks, and `NextCall`.

The test mempool is full by bytes at 15 transfers under `bls-min-pk`.

### Cost

- **RAM:** none.
- **Flash:** not measured. One small function and a table; both entrances share the rest. Nothing on the node calls them yet (F6).
- **Time:** that of a radio transaction, which one signature check dominates (0.24 / 13.4 / 14.2 s, Story 12.3), plus the duplicate scan. The caller waits that long; Story 12.9 has to show it to the user.

### Knowledge-base scope

- Register: DEC-619; the status of DEC-604 (built).
- PRD: FR55 and FR14 (the answer at the end of the call), FR55 (`invalid`, F5), the FR index.
- Architecture §3.1 (the call is built) and §3.2 (its outcomes).
- Operating model §2, row *Local transaction submit*; §7.7, step 4.

### Not in this story

Sending the transaction on the radio (12.6); the choice of the vote target and the commit to the scoring module (12.8); the commands of the console and the simulator (12.9); the log records of the outcomes (11.2); protection of a submitted transaction that is not the node's own from eviction (FR33 decides by the signer).

### Learned in Stories 10.1 to 10.4

- One case, one test, one mutant: a test that names two cases can hide that only one is covered.
- Test the `NextCall` in every outcome, not in one. In 10.4 the suite passed with it dropped after an answer.
- Put a fault mutant into the new function as well as into the shared one (10.3).
- Assert the outcome of every setup step, not only the last one.
- Restore a mutated source from a backup, compare it byte by byte, and give it a fresh modification time.
- No new dependency and no library question in this story, so no web research was done.

### References

- `epics.md`, Epic 10: *Epic-start reconciliation (2026-12-23)*, E10-9; Story 10.5; Stories 12.6, 12.8, 12.9
- `moonblokz-blockchain-prd.md`: FR1, FR10, FR14, FR15, FR31, FR33, FR40, FR55, FR61, FR63
- `moonblokz-blockchain-architecture.md`: §3.1, §3.2
- `moonblokz-decision-register.md`: DEC-315, 350, 351, 354, 357, 361, 383, 394, 395, 584, 587, 604, 608
- Story 10.4: `10-4-top-mempool-items-replenishment-exchange.md`

### Review Findings

Code review 2026-12-25 (three independent layers, heads bc `bd8a0af`, KB `5d78474`). No wrong outcome or state found: 1 decision, 8 patches, 0 deferred, 2 dismissed.

- [x] [Review][Decision] RD1 — decided by the Project Lead, 2026-12-25 → DEC-620: the unavailable output is `Rejected` at the local entrance only, a read error is `Held(NotChecked)`, everything else `Held(Waiting)`; the vote counts as used by the outcome. The question was: what the application learns when its transaction spends an output that is already spent or never existed. The answer is `Held` (DEC-353, by a run), as for a transaction whose missing context will arrive, but only a chain switch can cure it, and by FR55 the caller charges the vote. The same holds for a confirmed transaction whose block meets a passing read error (DEC-373, by a run). (a) keep `Held` and document it (recommended); (b) `Held` with a cause; (c) a rejection at the local entrance only.
- [x] [Review][Patch] P1: documentation of the outcomes: `Created` is no promise for a clean slot; `Held` omits the spent output and the read error; `Rejected` says "not in the mempool", false for a duplicate; `Invalid` names two curable cases as if there were no other (a fee limit computed from the chain, by a run; a registration slot a switch frees, by reading); no advice for `AlreadyConfirmed` and `DuplicateInMempool` [moonblokz-blockchain/src/api/outcomes.rs]
- [x] [Review][Patch] P2: documentation of the call: a transaction that pays a balance output to the local node is its own too, unless it is Deferred; an own transaction can be evicted by a later own one (17 sent, 16 held, by a run) [moonblokz-blockchain/src/api/calls.rs]
- [x] [Review][Patch] P3: stale documentation: `ReceiveTransactionOutcome::NotReady` (DEC-619), the head of the gating list [moonblokz-blockchain/src/api/outcomes.rs, src/lifecycle.rs]
- [x] [Review][Patch] P4: AC4.2: no test reads the pending deadline after the release [moonblokz-blockchain/src/api/tests/head_mark.rs]
- [x] [Review][Patch] P5: AC2.2, AC2.3: `MempoolFull` tested for transfers only, its deadline and that of `NotReady` not compared between the entrances [moonblokz-blockchain/src/api/tests/local_transaction.rs]
- [x] [Review][Patch] P6: no test pins `Held` for a spent output, nor for a read error met by the duplicate scan (AC4.4) [moonblokz-blockchain/src/api/tests]
- [x] [Review][Patch] P7: `ReplenishmentRequestOutcome` and `RestartRejectReason` are missing from the crate root's list, reachable only through `api` (before this story) [moonblokz-blockchain/src/lib.rs]
- [x] [Review][Patch] P8: documents: FR55's `invalid` as an open list, `Held` without a payload, `Rejected` and the clean slot, the FR55 digest, glossary, architecture §3.2; this story's AC4.4, AC5 (the replenishment stream is drawn too), F3 and ledger; the full killer lists in the mutation log [moonblokz-info, this file, epics.md]

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6

### Debug Log References

- `story-10-5-review.gates.log`, `story-10-5-mutation.log`, `story-10-5-footprint/`

### Completion Notes List

- **Task 0:** DEC-619 registered; PRD FR14 and FR55, the FR index, architecture and operating model changed as the scope lists.
- **Task 1:** the shared root is `take_transaction` in `api/transaction_intake.rs`. All 1231 existing tests passed on it before the new ones were added; the only assertions touched name the old `NotReady` variant.
- **Tasks 2, 3:** as planned. In `lifecycle.rs` the lines of `receive_transaction` and of the FR43 call were stale too and are corrected.
- **Task 4:** seven tests in `api/tests/local_transaction.rs`, one in `api/tests/head_mark.rs`. The fixture proposed for the corrupt block was replaced: node #0's transfer to itself voting for node #1 is Deferred in that world anyway, so the test uses one that is Accepted without the fault.
- **Mutation:** 22 of 22 killed. One survived at first, the start of the root left out; a held own transaction that takes an ordinary entry's place reaches it, and has a test now.
- **Gates** on blockchain `bd8a0af`, every command exit 0: 1239 passed / 1 ignored and clippy per scheme, fmt. Miri `init_`, the `bench_inputs` self-check and node-runtime with its thumbv6m build ran on `e923ac4`; the commit after it changes one comment.
- **Footprint** against `main`: identical in all three schemes, because neither the node nor the probe calls the two entrances. With the probe extended in a scratch copy (Schnorr): the shared root costs 16 B of flash, the local entrance 168 B more; its stack is 13 644 B, 56 B more than the radio entrance on `main`, below the peak of 24 076 B.
- **Limits of the evidence:** time on a board was not measured, and the two BLS schemes' cost of the entrances was not either; both show up when Stories 12.6 and 12.9 call them.

**Code review (2026-12-25).** This replaces the numbers above where they differ.

- DEC-620 built: the shared root now gives the local answer, and the radio's is derived from it, so no flag or second field carries the reason. `apply_complex` reports an unavailable output before an input still to come; in a block that input cannot occur, so no block's validity changes.
- Gates: 1241 passed / 1 ignored and clippy per scheme, fmt on the head `83d5051`; Miri, the `bench_inputs` self-check and node-runtime on `31b4ca7`, one test case earlier. 37 of 37 mutants killed; one survived at first and has a test case now.
- Footprint against `main` (schnorr / bls-min-sig / bls-min-pk): node flash +120 / +288 / +136 B, static RAM and stack peak not higher. With the extended probe the radio entrance costs +136 / +292 / +80 B and the local one 160 / 164 / 168 B more; the local entrance's stack is 13 644 / 26 672 / 37 240 B, below `on_tick`'s 24 068 / 43 568 / 50 736 B. Time on a board was not measured.

**Test ledger (DEC-402, DEC-592).** The mutant names are those of the review's run. Tests are in `api/tests/local_transaction.rs` unless a file is named.

| AC | Tests | Mutants |
|---|---|---|
| AC1.1, 1.2 | by the signature and an exhaustive `match` | none |
| AC1.3 | `outside_ready_nothing_is_added` | `no-ready-gate` |
| AC1.4 | `a_created_transaction_is_in_the_next_block`, `a_call_that_takes_the_content_below_the_threshold_schedules_a_request`; `submit_local_transaction_returns_the_pending_recovery` (`schedule.rs`) | `no-begin`, `no-settle`, `idle-when-full`, `clock-in-the-seat` |
| AC2 | `each_answer_corresponds_to_the_radio_one`, `an_unavailable_output_is_refused_at_the_local_entrance_only` | `radio-*`, `local-holds-unavailable`, `unavailable-added-as-ordinary`, `spent-*`, `amount-as-invalid`, `address-as-invalid`, `later-*` |
| AC3.1 | `a_created_transaction_is_in_the_next_block` | `radio-created-as-deferred` |
| AC3.2 | `a_held_transaction_becomes_ordinary_by_itself` | `held-added-as-ordinary`, `held-not-added` |
| AC3.3 | `each_answer_corresponds_to_the_radio_one` (the entry count) | `local-holds-unavailable` |
| AC3.4 | `only_a_foreign_transaction_meets_a_full_mempool` (all three types) | `refusal-as-invalid`, `radio-full-as-deferred` |
| AC4.1–4.3 | `a_transaction_taken_before_the_node_left_ready_is_answered_not_ready` (`head_mark.rs`) | `no-check-at-the-end`, `check-only-at-*`, `check-before-the-settling`, `idle-when-ready-was-left` |
| AC4.4 | the same; `a_read_error_holds_the_transaction_as_not_checked` | `scan-error-*`, `dry-run-error-as-waiting` |
| AC5 | `the_answers_replay_from_the_seed` | none of its own |

### File List

- `moonblokz-blockchain`: `src/api/{calls, mempool_drive, mod, outcomes, redissemination, step, transaction_intake}.rs`, `src/{lib, lifecycle}.rs`, `src/api/tests/{local_transaction (new), admission, fixtures, head_mark, mod, schedule}.rs`
- `moonblokz-info`: decision register, PRD, FR index, architecture, operating model, glossary
- `_bmad-output`: this file, `sprint-status.yaml`, `deferred-work.md`, `epics.md`, the logs above

### Change Log

- 2026-12-25: created; D1 open.
- 2026-12-25: D1 (a) ratified (DEC-619); dev-story started.
- 2026-12-25: built; blockchain #81, info #147, both draft; status review.
- 2026-12-25: code review; RD1 → DEC-620, 8 patches applied; status done.
