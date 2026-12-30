# Story 11.6: Log Records of Block Creation, Support and Transactions (FR64)

Status: done
<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 (b), D2 (c) and D3 (c) are ratified** (Project Lead, 2026-12-26) → DEC-652..654. The epic-level decisions are ratified: DEC-627 (levels), DEC-628 (catalogue of 33 records), DEC-629 (the split of 11.2 and 11.6), DEC-634..642 (form and means, Story 11.1), DEC-644..651 (causes, repetition, record 32, Story 11.2).
>
> **Register numbers.** D1–D3 have **DEC-652..654**, RD3 of the code review **DEC-655**; next free: **DEC-656** and **O-065** (checked 2026-12-27). Check again before use.
>
> **Baselines (2026-12-26, `main`, clean, equal to `origin/main`):**
>
> | Repository | Commit | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `57c65fe` | The records, the typed reasons, the fix of D2, tests |
> | `moonblokz-mempool` | `fc0fb5c` | A logging module, the record of an eviction |
> | `moonblokz-vote` | `2fd4c27` | A logging module, the vote steps |
> | `moonblokz-info` | `6cdfb56` | Decision rows, PRD FR64 and FR19, operating model, architecture |
> | `moonblokz-node-rp2040` | `fb98bee` | Measured only (`footprint.py`) |
> | `moonblokz-model` | `0975598` | Existing instances run again (D2) |

## Story

As a blockchain-module developer,
I want the records of the node's own blocks, of support, twins, transactions, the messages between nodes and the steps of trials, including those of the mempool and the vote crate,
so that the log explains why a node creates no block and where a transaction went (FR64).

## Context

Story 11.1 built the means (`src/logging.rs`), Story 11.2 records 1–16, 31, 32 and the words of the typed errors (`src/why.rs`). This story writes records 17–30 and 33. With it the catalogue is complete.

As in 11.2, most of the work is the causes. Creation, support and approval answer `Refused`, `None` or `false`, and the reason is gone.

### Findings (create-story, 2026-12-26)

*Tried* means built and run in a scratch copy of the blockchain (Schnorr; `story-11-6-trial.diff`); *code reading* means read only.

- **F1: One passing read error in a running node cuts a waiting branch off.** *Tried.* The head table is rebuilt when a corrupt slot is released. The rebuild reads the lowest block of each waiting branch, to learn which parent it misses. If that read fails with an input / output error, the missing parent becomes the all-zero hash. The node then asks for a block that does not exist, at every retry, also after the storage works again. When the real parent (#6 in the trial) arrives by itself, it is stored and becomes the head, but the child (#7) is not linked to it. DEC-647 fixed the same fault for the restart only. The current RP2040 driver cannot report such an error (DEC-589); another board's driver may. This is D2.
- **F2: The suspected creation loop does not exist.** *Code reading.* `proposal-log-catalogue.md` §6 suspected that a candidate refused by the block builder starts creation again at once, without an end. The builder can refuse for three reasons, and the fill excludes each before it asks: another payload type (the builder holds only transactions), too long (the fill checks the same length against a limit that is never above `MAX_BLOCK_SIZE`), more than 65 535 transactions (they do not fit). The other ways to skip a candidate do not loop either: the size and the output cap are checked at intake by the same formula, the window and clean-slot rules are part of the bound that arms the call, and a failed trial marks the entry Deferred. The guard stays and writes record 32 (DEC-648).
- **F3: Causes are lost at these places.** *Code reading.*

  | Where | What remains | What is lost |
  |---|---|---|
  | `create_block`, `assemble`, `creation_header`, `admit_own_head` (`api/creation.rs`) | `Creation::Refused` | vote growth, no top, carry-forward not built / too long / refused, signing, the admission's error, stored but not the head |
  | `emit_replay`, `emit_run_replay`, `emit_evidence`, `emit_sibling`, `emit_twin_fact` and their `build_*_into` | `Refused` or `None` | the same, and the projection, the restore, the read |
  | `open_approval`, `ranked_subgroup` (`api/proposer.rs`) | `bool`, `None` | about ten reasons why an own deviation collects no support |
  | `evaluate_support` (`api/support.rs`) | `None` | about 15 reasons |
  | `support_is_acceptable`, `accumulate_support` | `None`, `bool` | duplicate, off the chain, not a member, bad signature, not checked |
  | `classify_transaction` (`api/transaction_intake.rs`) | `Rejected(Invalid)`, `Held(NotChecked)` | size, horizon, `Tier1Failure`, output cap, `ValidationReason`, the failed read |
  | `answer_request` (`api/exchange.rs`) | `None` | still waiting, no configuration, nothing to send |
  | `readd_to_mempool` (`api/mempool_drive.rs`) | nothing | whether the transaction fitted |

- **F4: A refused creation repeats at the sender's pace.** *Code reading.* After `Refused` the next state-changing call may try again (DEC-452), and any block, support or transaction is such a call. With a lasting fault, record 18 would be a `warn!` or `error!` line per received message.
- **F5: A `debug_assert!` stands before two places of record 18.** *Code reading.* `admit_own_head` and `emit_run_replay` stop a debug build when the node refuses its own block. The record has to be written before the assertion, or no debug build ever shows it.
- **F6: The mempool really changes during a chain switch.** *Code reading.* Each undone block returns its transactions as Deferred, each applied block takes its own out. An abandoned switch does not restore the pool: what was ordinary comes back Deferred, and what did not fit is lost. This is D1.
- **F7: Most nodes do not notice a twin.** *Code reading.* Intake reads the creator of the active block at the same height only when it needs it for the signature check. If the key is known anyway, the twin is stored without that read, and `settle_twin` skips it, because its signature is already verified. Only `due_twin_fact`, the scan of a node that may create, compares the two creators. A read for the record alone is not allowed.
- **F8: The vote engine changes nearly every node at each block.** *Code reading.* Interest applies to every node that has votes. Written per node, that is up to `MAX_NODES` lines a block. `apply_block` computes everything twice, a check and then the writes. This is D3.
- **F9: The switch-off of support is silent.** *Code reading.* The active set becomes invalid after a failed read in an abandoned switch, after a lost tail, and inside `ActiveSetCounter::add` / `remove` when a count leaves its range. The full check also invalidates it for a moment; that is no switch-off.
- **F10: A missing configuration stops the parent requests.** *Code reading.* `parent_recovery_tick` answers `Idle` without a configuration, also when a branch waits for its parent.

**Model scope (DEC-509):** no new rule. With D2 (c) a block leaves the tree as a lost slot does, which the model has (`slotLost`). The model stays as it is; its instances `slotLost`, `markLate` and `markLateEvict` run again in Task 0.

### Outside inputs (DEC-621)

| Input | Who controls it | What it can cause here | Answer |
|---|---|---|---|
| A transaction: valid, invalid, repeated | Any sender, any number of times | One record 26 each; record 27 for each entry it pushes out; `debug!` | The radio's rate bounds it. Hash only, never the comment |
| A support message; its supporter, proposer and hash | Any sender; checked only as far as FR26 does | One record 22 each, `debug!`, with the claimed numbers | The cause tells whether the signature was checked |
| A replenishment request; its sender's identifier is unsigned | Any sender | One record 29 each, `debug!` | The identifier is not written: it proves nothing |
| Any message while an own block cannot be made | Any sender | Another attempt, so another record 18 (F4) | Bounded: written when kind, step or cause change (AC2.4) |
| A block without a known parent | Any sender | One record 28 per request, `debug!`; one `warn!` without a configuration | FR19's intervals bound the requests; the warning is bounded like record 18 |
| A twin or a forged block | A creator; for a forgery anyone | Record 24 and 11, `debug!` | One signature check a call (DEC-608) |
| A heavier branch | Whoever extends it | A switch, with its mempool lines (D1) | FR58 bounds its length, record 16 frames it |
| A deviation by another node | A creator in the grace schedule | Record 21, `debug!` | One per accepted block |
| A block of the regular creator during an own deviation | That creator | Record 20, given up, `warn!` | At most once per own deviation |

No residual whose trigger a sender controls is left above `debug!`.

## Acceptance Criteria

*Written for D1 to D3 as ratified.*

**AC1: Form, for every record of this story.**
1. The rules of 11.1 and 11.2: `record!` only, a constant name, `key=value` in a fixed order, a block as `<sequence>:<hash>`, a transaction as `tx=<whole hash>`; no seed, secret or received text; nothing that says which node writes. Arguments never read the storage and never draw a random number.
2. In the mempool and the vote crate `cfg` of the feature stands only in `src/logging.rs` and in tests (DEC-634).
3. The typed reasons are part of the verdicts in every build (DEC-644). Their words stand in `src/why.rs`, in matches without a catch-all arm.
4. `records_change_nothing` is extended by the new paths and passes with the feature off and on.
5. One event is told once:

   | Event | Told by | Not by |
   |---|---|---|
   | An own block refused at admission | 18 | 6 |
   | A block due, but the fill is too small | 33 (`trial-end`) | 18 |
   | An own deviation that resolves with its evidence | 17 (the evidence) | 20 |
   | Support lost because the node leaves Ready | 2 | 20, 23 |
   | A received transaction refused | 26 | 27 |
   | The mempool emptied on leaving Ready | 2 (`dropped`) | 27 |
   | A support that is not due because the block is no deviation | nobody | 21 |

   Two records may name one event where they say different things: 17 and 7 (made; now the head); 24 and 11 (both hashes of the pair; what was deleted); 26 and 27 (the arrival; the entry it pushed out); 18 and 31 (the block not made; the slot that failed); 23 and 32.

**AC2: The node's own blocks.**
1. **Record 17**, `created`, `info!`: block, kind, rank, transactions, fill in bytes. For every kind: ordinary, chain-config, balance and carry-forward replay, twin fact, approval evidence, sibling, and blocks #0 and #1 of a genesis. Written once the block is admitted, also when it stays a side block.
2. **Record 18**, `not-created`: kind, sequence, step, cause. `warn!`; `error!` when the node's own checks refuse the block it built. Steps: `header`, `carry-forward`, `build`, `project`, `sign`, `admit`, `not-head`, `restore`.
3. Each cause of F3's first two rows has its own word and a test, or is listed as unreachable with the reason (DEC-511).
4. It is written when kind, step or cause differ from the last one written. A new head, a created block and a return to Collecting forget it (`Told`, DEC-645). Tested: 20 received transactions with a lasting save error give one line.
5. It is written before the `debug_assert!`s (F5), which stay.
6. **Record 19**, `grace`, `debug!`: the schedule starts (instant, cause: candidate, replay, fact) and each further rank admitted, once.
7. The builder's guards in the fill write record 32, `site=fill-builder` (F2).

**AC3: Deviations and support.**
1. **Record 20**, `approval`: `opened` (`info!`, sequence, needed), `not-opened` and `given-up` (`warn!`, held / needed, cause). Causes of `given-up`: the run's bound, a block of the regular creator, another evidence, the parent no longer active.
2. **Record 21**, `support`, `debug!`, for deviation blocks only: `sent` or `withheld` with the exact reason. One per evaluation, at intake or by the grace schedule.
3. **Record 22**, `support-received`, `debug!`: exactly one per call of `receive_support`. Supporter, block, result `counted` (held / needed), `relayed` or `refused`, cause.
4. **Record 23**, `support-off`, `error!`: written at the end of the call in which the active set became invalid while the node stays Ready, once until the next Ready entry. The cause is noted where the set was invalidated.

**AC4: Twins and the credit drop.**
1. **Record 24**, `twin`, `debug!`: `found` or `forged`, creator, both blocks. Written where the code learns it without a further read: `settle_twin`, `emit_twin_fact`, `due_twin_fact` (once per pair), and at intake where the creator was read for the signature check. That other nodes do not notice a twin (F7) stands in the PRD row. (Code review P14: at intake the creator is read only for a key that depends on the branch, so the usual forgery is told there only by record 6.)
2. **Record 25**, `credit-drop`, `info!`: `starts` when a twin fact block becomes active: creator, the fact block, the vote before. `ends` when the head reaches `H` blocks above it. After a completed switch it is written behind the `head` lines from RAM, without the vote (as DEC-636), and an undone fact block gives `ends` with `cause=undone`. An abandoned switch writes none.

**AC5: Transactions and messages.**
1. **Record 26**, `tx`, `debug!`: exactly one per received or locally submitted transaction, at the end of the call. Hash, `from=radio` or `local`, result, exact cause. If the node leaves Ready in the call, the result is `not-ready`.
2. **Record 27**, `tx-state`, `debug!`: hash, change, cause, block. Changes: `evicted` (written by the mempool crate, the victim's hash computed before its bytes go; only with logging on), `expired`, `in-block` (removed because the block holds it), `deferred` (output spent, failed the trial), `promoted`, `returned`, `not-fitted` (returned by an undone block, no room). A state that stays the same gives no line.
3. *(D1)* The changes inside a switch are written the same way, as they happen, between `switch` and `switch-end`.
4. **Followed by hash:** one test takes a transaction from `tx` to `in-block`, one to `evicted`, one to `expired`, one through `deferred` and `promoted`, one through a completed and one through an abandoned switch, and reads its whole way from the lines with its hash.
5. **Record 28**, `parent`, `debug!`: `asked`, with the missing hash, its sequence and the branch's tip. `warn!`, `impossible`: `no-configuration` (F10), once until a request goes out.
6. *(D2)* **The fix.** When the head table is rebuilt and the lowest block of a waiting branch cannot be read, that block leaves the tree, as at a restart (DEC-647), and record 11 says so with `cause=unreadable`. A slot found corrupt keeps its own way (record 13). Tested, from `story-11-6-trial.diff`: no request ever names the all-zero hash; the branch is whole again when the blocks arrive; the rebuild in Ready, on leaving Ready and after the index repair.
7. **Record 29**, `exchange`, `debug!`: `requested` (number of hashes sent); `answered` with the transaction; `not-answered` with the cause.
8. **Record 30**, `resent`, `debug!`: the hash of the transaction that FR13 sends again.

**AC6: Trials (`trace!`).**
1. `trial` and `trial-end` frame each trial: reason and what is tried; verdict. Reasons: `creation` (the fill), `transaction` (the check at intake, FR15 and FR13), `held-block`, `side-branch`, `votes-at-parent`, `own-branch`. Each start has an end on every way out. A switch has record 16 as its frame, the full check records 2 and 4.
2. *(D3)* **The vote steps**, `vote`: node, step, vote before and after, for every node that a block changes by more than interest. Steps: `creator`, `penalty`, `twin`, `late`, `credit`, `liveness`, `hold-end`. One line `votes` closes the block: `apply` or `undo`, number of nodes with votes, sum before and after. Written by the vote crate in the pass that writes, never in the check before it.
3. An undone trial leaves nothing above `trace!`. Exceptions: an eviction, a storage error, record 16's end, and the mempool lines of a switch (D1).

**AC7: The whole catalogue.** One test runs a scenario under the capture logger with a known seed, a known comment in a transaction and a node whose identifier is in no block. No line contains any of them, in decimal or hexadecimal. A second test collects the record names of the scenario tests and compares them with the catalogue's 33 entries and the seed's fingerprint.

**AC8: Cost (NFR13, NFR14).** Same-path measurement against `main` for the three schemes, feature off and on. Off: flash grows only by the typed reasons and D2, static RAM is equal, the node's peak does not grow. On: flash, static RAM, peak and margin recorded in system-constraints §3.2; the 264 KB inequality holds.

**AC9: Quality.** One test and one mutant per record and per cause (DEC-592); a cause no test reaches is listed with the reason. Gates for the blockchain, the mempool and the vote crate, per scheme, feature off and on; Miri `init_`; the builds of the node runtime and of the firmware. All logged with exit codes.

## Decisions

Options were checked against system-constraints §0.1 (DEC-139).

### D1: Mempool changes during a chain switch (F6)

The catalogue puts "mempool moves during a switch" at `trace!` (record 33), because a switch can still be abandoned. But then a transaction that a completed switch confirmed or returned cannot be followed at `debug!`: its last line stays `result=accepted`. The epic's criterion asks for the way from arrival to the end.

- **(a) `trace!` only, as the catalogue says.** No statement can turn out wrong. The hash is lost at each switch, and a switch is where transactions get lost.
- **(b) `debug!`, as a statement about the pool.** The line says what happened to the pool, not to the chain: `change=in-block block=…` instead of "confirmed". This has taken effect: the pool is not restored after an abandoned switch, only changed again, with its own lines. It is the reason for which an eviction keeps its level. `switch` and `switch-end` frame the lines.
- **(c) `debug!` after the switch is final.** Only the net result. It needs every hash of the switch in RAM (about 60 KB for 100 blocks of 19 transactions) or a second read of the blocks, which a record may not do.

**RATIFIED (b)** — Project Lead, 2026-12-26 → DEC-652. It amends the row of record 33 in DEC-628 and the exceptions of DEC-627. Cost: up to one line per transaction of the blocks undone and applied; a long switch can fill the console's queue, which counts what it drops (DEC-638).

### D2: A waiting branch whose lowest block cannot be read (F1)

- **(a) Tell only.** Record 28 warns, nothing is sent for this branch. The branch stays cut off until a restart.
- **(b) Read again before each request.** The block stays. The request needs a second rule: if the parent has arrived meanwhile, link the two and judge the branch again. That is a new way to join a branch, beside the existing ones.
- **(c) The block leaves the tree, as at a restart (DEC-647).** One rule for one fault. The child above it asks for it, or the network relays it. The restart's loop and this one become one function. No RAM.

**RATIFIED (c)** — Project Lead, 2026-12-26 → DEC-653. Tried: no request for the all-zero hash, and the whole suite passes (1 289 tests with the trial test, Schnorr). Accepted cost: one block to fetch again after a passing error. It narrows a sentence of DEC-584, "a `BackendIo` error releases nothing": that still holds for the active chain of a Ready node and for every read outside this rebuild. When a node leaves Ready, its whole chain becomes a waiting branch, so there the lowest retained block can go; a restart already behaves so.

### D3: Which vote steps are written (F8)

- **(a) Only the changes beyond interest.** A few lines a block. A difference that comes from interest alone stays invisible.
- **(b) Every changed node.** Up to 1 000 lines a block. Nothing is missing, but no console carries it, and in the simulator it is multiplied by the nodes.
- **(c) As (a), with one closing line per block:** nodes with votes, sum before and after. If two nodes' votes drift apart, the first block whose sums differ shows where. The sum is made in the loop that writes the votes, and only with logging on.

**RATIFIED (c)** — Project Lead, 2026-12-26 → DEC-654. Accepted limit: the sum names the block, not the node, and two differences that cancel each other do not show in it.

## Tasks / Subtasks

- [x] **Task 0: After ratification** (`moonblokz-info`, branch `story-11-6-log-records`, draft PR against `main`): register rows for D1–D3 with the rejected options; DEC-584, DEC-627 and DEC-628 marked as amended; PRD FR64 (names, rows 24, 27 and 33), FR19 with its digest (D2); operating model; architecture §3.5 and §10. The three model instances for D2.
- [x] **Task 1: The typed reasons (AC1.3, F3).** No record yet: the suites pass with the feature off and on.
- [x] **Task 2: The fix of D2 (AC5.6).** The failing test first, from `story-11-6-trial.diff`.
- [x] **Task 3: Own blocks (AC2).** Records 17, 18 and 19.
- [x] **Task 4: Deviations and support (AC3).** Records 20 to 23.
- [x] **Task 5: Twins and the credit drop (AC4).** Records 24 and 25; remove the two notes in `twin.rs`.
- [x] **Task 6: Transactions and messages (AC5).** `src/logging.rs` in the mempool crate; records 26 to 30.
- [x] **Task 7: Trials (AC6).** `src/logging.rs` in the vote crate; record 33.
- [x] **Task 8: The whole catalogue (AC7).**
- [x] **Task 9: Mutation run (DEC-592),** before the review. At least: each cause replaced by its neighbour; record 18 always written, never forgotten, and written after the assertion; a `not-created` for a short fill; the victim's hash taken after the eviction; `tx` written before the end of the call; `expired` and `in-block` swapped; a vote step written in the check pass; a trial without an end on each early way out; the credit drop ending one block early and one late, and told after an abandoned switch; `support-off` during the full check; a corrupt slot also removed by D2's rule.
- [x] **Task 10: Gates and measurements (AC8, AC9).** Log in `story-11-6-review.gates.log`, exit code of every command, head commits. Run schemes and features side by side.
- [x] **Task 11: Completion.** Test ledger (DEC-402); draft PRs against `main`, never stacked; `operating-model-built-check.py` and `terminology-check.py`; close the entries of `deferred-work.md` listed below. Last: the search for old wording (DEC-624), "Story 11.6" in the sources and "none is written yet" in the two `Cargo.toml` files included.

**Merge order:** mempool and vote first, then the blockchain. `moonblokz-info` is independent.

### Review Findings

Code review of 2026-12-27 on blockchain `5ec562c`, mempool `2b76040`, vote `5d6a694`, knowledge base `f7d2f92`: Blind Hunter, Edge Case Hunter (two parts), Acceptance Auditor. No layer failed. "Tried" means run as a test on a copy; the others were checked by reading the code. No verdict on a block or a transaction changed against `main`.

- [x] [Review][Decision] RD1: The rule of DEC-653 takes a node's own chain apart when it leaves Ready during a read error. Leaving Ready makes the whole own chain a waiting branch, and on a grown chain (block #0 released) exactly `W + H` blocks are held, the number FR2 needs. One passing error at the lowest block deletes it, and the node returns to Ready with the next head block or when that block arrives. One bad block costs one block. Only when no block can be read, the whole store failing at that moment, each round deletes the next lowest block until the tree is empty; the node is then a joiner that saves over its readable old blocks, which DEC-651 refuses at a restart. On `main` both cases kept the tree. (edge, blind; tried) **Decided (Project Lead, 2026-12-27): (a), the code stays.** One lost block is no harm, and with the whole store failing the node falls back on the network, as DEC-584 has it down to an empty store; the RP2040 driver cannot report such an error (DEC-589). The consequence goes into DEC-653 as an accepted residual and into `deferred-work.md` for a board whose driver reports read errors (Epic 14). Rejected: (b) delete nothing for a read error and read again later (a second way to join a branch); (c) keep the branch with which the node can return to Ready (tried, `story-11-6-review-trial.diff`: code for an error the hardware cannot report).
- [x] [Review][Decision] RD2: AC8 asks for no stack growth without logging; `bls-min-sig` grows by 48 B of 47 456, the cost of the typed reason (DEC-644). Accept or reduce. (dev-story note) **Decided (Project Lead, 2026-12-27): (a), accepted.** 60 B of required stack against a margin of 14 218 B, for the exact cause of a rare fault. Rejected: (b) reduce it further (harder code for 60 B, success not sure); (c) no cause on this path (against DEC-644). Measured again after the patches; more than 48 B is reported.
- [x] [Review][Decision] RD3: A restart can resume on the head before the last one (older than this story; taken in on the Project Lead's request, 2026-12-27). It needs three things at once: a crash between a switch and the mark of the new head; more tips on the storage than `MAX_BRANCH_COUNT` (freed slots keep their bytes); a heavier invalid block among them, which FR2 picks and the pass refuses. The bound on the tips spares FR2's pick and the marked old head, and takes the lowest tip: the new head. No `final` block is lost, and nothing was reported from the new head. The model's `markLateEvict` finds it; the Rust code does the same (tried). (dev-story, Task 0) **Decided (Project Lead, 2026-12-27): (b) → DEC-655.** When the table of the branches is built again outside Ready and holds too many tips, the branches FR2 cannot take go first: those without a chain configuration, or with a gap above block #0 and fewer than `W + H` blocks. With only such branches the order is today's, so nothing changes for a node that was collecting; an eviction for an arriving block is not touched. Rejected: (a) allow the case in the model; (c) wipe the refused block from the storage (a flash write for each, at the sender's pace).
- [x] [Review][Patch] P1: `approval_told` knows only the sequence and is never forgotten: the end of a second own deviation at the same sequence is not told (all) [src/api/support.rs:record_given_up] **Done:** an approval that opens forgets the last end; two approvals at one sequence give two ends.
- [x] [Review][Patch] P2: A tick that leaves Ready can ask for the all-zero parent before the corrupt slot is released at the end of the call (AC5.6) (edge) [src/api/calls.rs:on_tick] **Done:** no parent is asked for while a lost slot waits for its release; the next call, due at once, asks.
- [x] [Review][Patch] P3: With two corrupt slots in one call the second leaves with `deleted cause=unreadable` at `debug!` instead of record 13 (edge, auditor) [src/api/restart.rs:rebuild_readable_heads] **Done:** a block whose slot is corrupt or empty waits for its own release, also when another slot was noted first; both get record 13.
- [x] [Review][Patch] P4: Record 29 writes the requester's unsigned identifier, which the story excludes (edge, auditor) [src/api/exchange.rs] **Done:** `requester` is out of both records.
- [x] [Review][Patch] P5: Records 29 and 30 say `answered` / `resent` before the end of the call, which can leave Ready and empty the mempool (edge) [src/api/exchange.rs, src/api/admission.rs] **Done:** both are written after the end of the call, and only if the node is still Ready; otherwise record 29 says `not-ready`.
- [x] [Review][Patch] P6: `in-block cause=included` also for an entry of the same key but another hash: the block does not hold that hash. The other way round, a transaction of an undone block that is skipped because the pool holds such a variant has no line (edge) [src/api/mempool_drive.rs] **Done:** `cause=variant` in both cases; the skipped transaction gets `change=not-fitted cause=variant`.
- [x] [Review][Patch] P7: A return to Ready in the same call loses `grace admits` and `support-off`: `leave_ready` does not forget them (edge, auditor) [src/api/switch.rs:leave_ready] **Done:** `leave_ready` forgets both.
- [x] [Review][Patch] P8: Own evidence that a local fault left stored and that becomes the head later is followed by a false `given-up cause=run-bound` (edge) [src/api/proposer.rs:emit_evidence] **Done:** an own evidence, once stored, ends the approval without an end record.
- [x] [Review][Patch] P9: A sibling, a run replay or an evidence block that is stored can end as `not-created` (`restore`, `not-head`) when the node must leave Ready; a sibling's `approval opened` stands before `created` (all) [src/api/sibling.rs, src/api/replay.rs, src/api/proposer.rs] **Done:** `created` is written directly after the block is stored; what follows is told by its own records. A sibling's `created` stands before `approval opened`.
- [x] [Review][Patch] P10: An own block left stored by a local fault says only `cause=stored`; the known fault is dropped (edge) [src/api/admission.rs:admit_created] **Done:** the fault travels with the stored block: `step=not-head cause=storage-read`.
- [x] [Review][Patch] P11: Causes that are not the true one: `evidence-held` for an unreadable walk, `parent-not-active` for a block not yet connected, `not-admitted` after a failed restore, `twin-unjudged` for a block that is no twin, a missing key for a failed read of the next creator (edge, blind) [src/api/support.rs, src/api/twin.rs, src/api/balance.rs] **Done:** new words `not-connected` and `restore`; `unreadable` and `missing-block` where a read or the table failed, also in the rewind of the grace schedule; a block that is no twin is `not-due`. The place in `balance.rs` is right as it was: that block is in RAM and only its key can be missing.
- [x] [Review][Patch] P12: The trial of a local transaction ends with the radio's verdict `deferred`, though the transaction is refused (blind) [src/api/transaction_intake.rs:judge_on_chain] **Done:** the trial says `verdict=unavailable`; record 26 says what the entrance made of it.
- [x] [Review][Patch] P13: No `credit-drop starts` when a node becomes Ready inside a running drop, but `ends` later (AC4.2) (edge, auditor, blind) [src/api/acquisition.rs] **Done:** on the way to Ready the running drops are told, without the vote.
- [x] [Review][Patch] P14: A forged twin is not told at intake when the creator's key does not depend on the branch, the usual case; by AC4.1 only where the creator was read, so the PRD row says it (blind) [PRD FR64 row 24] **Done:** PRD row 24 and the note at AC4.1.
- [x] [Review][Patch] P15: Record 32 of the fill has no limit on repeats (blind, edge) [src/api/creation.rs:record_fill_guard] **Done:** once, until record 18 says something else or the head changes.
- [x] [Review][Patch] P16: Ten storage faults that a test can set up have none, and `no-subgroup` and `not-head` of own evidence are reachable though the mutation log says otherwise (AC2.3, DEC-511); correct the reasons of `replaced`, `TwinUnjudged` and `NoDeviation` (auditor) **Done:** five tests fail every read of every slot, once or for good, and compare the whole set of causes, a sixth does it for the rewind of the grace schedule; `no-subgroup` and the own evidence have tests; the reasons in the log are corrected.
- [x] [Review][Patch] P17: `records_change_nothing` covers no deviation, support, twin, credit drop, sibling, run replay, resend or DEC-653 path (AC1.4); two rows of AC1.5 and the index-repair case of AC5.6 are not checked (auditor) **Done:** `records_of_support_and_runs_change_nothing`: 40 steps with and without a fault; three tests for the rows of AC1.5 and the index repair.
- [x] [Review][Patch] P18: Texts: record 19 writes the highest rank, not each; `not-opened` has no held / needed; the vote of record 25 includes interest; words that stand outside `src/why.rs` (AC1.3) (auditor) **Done:** PRD rows 17 to 20, 25, 27 and 29, and the architecture's sentence on `src/why.rs`.

Dismissed, 8: `credit` in the vote steps for an excluded node (the exclusion takes both credits); `deferred` for an entry already Deferred (the mempool skips it); the overwritten cause of `support-off` (two separate paths); the memory of eight twins (stated in the architecture); a pair told again after it changes sides (another active block); hashes computed for records that the level hides (only with logging); `tx` after its `tx-state` lines (AC5.1: at the end of the call); `parent impossible` told once until a request goes out (AC5.5).

## Dev Notes

### Where the records are written

| Record | Place |
|---|---|
| 17 | after the admission in `admit_own_head`, `emit_run_replay`, `emit_evidence`, `emit_sibling`; genesis (`api/genesis.rs`) |
| 18 | one place: where the tick receives the creation's result. The kind, step and cause travel in the error beside `Creation`. `sibling_due` and `run_step` answer "not due" and write nothing |
| 19 | `settle_grace`, `grace_tick` (`api/grace.rs`) |
| 20 | the callers of `open_approval`; the two `approval.clear()` in `accumulate_support`. A deviation can also die without a clear: compare at the end of the call |
| 21 | the two callers of `evaluate_support`: `receive_block`, `grace_tick` |
| 22 | the end of `receive_support` |
| 23 | the end of `settle_call`; causes from `unwind_virtual_advances`, `commit_switch` (`api/switch.rs`), `api/window.rs`, `ActiveSetCounter` (`src/approval.rs`) |
| 24 | `settle_twin`, `emit_twin_fact`, `due_twin_fact` (`api/twin.rs`); the signature check in `tier1_admit_at` |
| 25 | `promote_head_extension` (`api/forward.rs`); beside `record_new_heads` (`api/switch.rs`). The equivocator is in the block's entry (`equivocator_filter`) |
| 26 | the end of `take_transaction` |
| 27 | `evict_for` (mempool); `confirm_in_mempool`, `readd_to_mempool`, `expire_mempool`, `reevaluate_deferred` (`api/mempool_drive.rs`); the fill; `draw_valid` (`api/redissemination.rs`) |
| 28 | `parent_recovery_tick` (`api/calls.rs`) |
| 29 | `replenishment_tick`, `receive_replenishment_request` |
| 30 | `receive_block`, where FR13's choice becomes the outcome |
| 33 | a wrapper around each trial; the second loop of `apply_block` and `undo_block` (vote) |

### Traps

- **A trial has many ways out.** Put the frame in a wrapper that calls the old function, not at each `return`.
- **`remove_where` and `defer_where` take predicates,** called once per entry; `defer_where` skips entries that are Deferred already. So the blockchain can write the line inside the predicate, once it is known to answer `true`. Keep it so if one of the two changes.
- **An entry's hash is not stored,** only its CRC. Compute it from the bytes, inside the record's arguments, before the entry goes.
- **`branch_projection` skips the mempool** and `judge_held_votes` runs the vote step twice: both are trials.
- **Do not write under a block buffer where it can be avoided.** The creation path holds one, the vote step two. The logger needs about 2.5 KB of stack below the record. Return the cause first, then write.
- **`equivocator_filter` holds 16 bits.** Where node ids can be larger (`ids_exceed_filter`), write `creator=none` after a switch instead of a number that may be wrong.
- **Rule of D2 and corrupt slots:** the failed read has already noted a corrupt slot, and the caller's loop releases it with record 13. Remove only the block whose slot is not the noted one.
- **A new field in `Blockchain`** goes into `init`, `new` and the three tests that take the structure apart (`tests/genesis.rs`).
- **`why.rs` counts its types and words in a test** (11 and 116 today).
- **zsh:** several flags in one variable are one word; run such loops under `bash -c`.

### Fixtures

| Case | Fixture |
|---|---|
| Creation, triggers, refusals | `creator_chain`, `submit_at`, `a_stored_own_child_blocks_a_second_child`, `a_refusal_does_not_outlive_the_corrupt_slot` (`tests/creation.rs`); `Slots` with `saves_left` (`tests/head_mark.rs`) |
| Replays, sibling, evidence | `tests/replay.rs`, `tests/fallback.rs`, `tests/proposer.rs` |
| Support | `tests/support.rs`; a failed read: `failing_storage` (`tests/fixtures.rs`) |
| Twins, credit drop | `tests/twin.rs`, `tests/twin_producer.rs`, `tests/crediting.rs` |
| Transactions, switch with a mempool | `tests/local_transaction.rs`, `tests/mempool_drive.rs` (`failed_switch_world`) |
| Requests | `tests/exchange.rs`, `tests/redissemination.rs` |
| D2 | `trial_zero_parent_at_runtime` (`story-11-6-trial.diff`) |

### Cost

Nothing of this story is measured yet. Records 1–16, 31 and 32 took about 27 KB of flash with logging on, more than estimated, so expect a similar amount here. The RAM margin with logging on is 16 134 / 14 990 / 16 156 B (Schnorr / `bls-min-sig` / `bls-min-pk`). The first suspect for a higher peak is the vote step.

### Library facts

`log` 0.4 as in 11.1; nothing new is used. Both crates already have the feature `logging = ["dep:log"]`, turned on by the blockchain's.

### Knowledge-base scope

- Register: rows of D1–D3; the status of DEC-627, 628 and 629 (built).
- PRD FR64 with its catalogue, FR19, the FR index. System-constraints §3.2 (AC8).
- Operating model: the row on log records; FR19's missing parent (D2). Architecture §3.5 and §10.

### Entries of `deferred-work.md` this story closes

The parent-recovery record (Story 4.4; D16 in the triage table), the record of a forged twin's deletion (6.12), the records of fact-block admission and of the credit-drop window (6.13), the suspected creation loop (F2), the all-zero parent request (D2).

### Not in this story

The replay tests: 11.4. The test that keeps `cfg` out of the rest of the code, and the time of a record on the board: 11.5. What the simulator keeps of a node's log: 12.11.

### References

- `epics.md`, Epic 11: Stories 11.1, 11.2, 11.6; E11-2 to E11-4
- `11-2-full-event-catalogue-instrumentation-coverage.md`; `proposal-log-catalogue.md`; `story-11-6-trial.diff`
- `moonblokz-blockchain-prd.md`: FR12–FR15, FR19, FR26, FR27, FR29–FR33, FR37, FR43, FR45–FR47, FR55, FR64, FR70–FR72; NFR13, NFR14
- `moonblokz-decision-register.md`: DEC-452, 453, 509, 511, 584, 589, 592, 598, 608, 621, 624, 627–629, 634–651

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6 (claude-opus-5-6)

### Debug Log References

`story-11-6-trial.diff` (create-story); `story-11-6-review.gates.log`; `story-11-6-mutation.log`

### Completion Notes List

- **Tasks 0–11** done. The catalogue is complete: one test runs a scenario that writes all 33 records and the seed's fingerprint. `src/why.rs` now has 20 types and 210 words.
- **For the review, differences from the acceptance criteria:**
  - **AC8, not fully met.** Without logging the node's peak grows on one scheme: `bls-min-sig` by 48 B of 47 456. The typed reason widens the result of the evidence builder, below which a signature is verified. It was 96 B; one function got its own frame (`conclude_creation`). Schnorr and `bls-min-pk` do not grow.
  - **AC4.2.** An undone fact block's `ends` line is written just before the commit of the switch, so before the `head` lines: the commit may delete the undone blocks. An abandoned switch writes none, as asked.
  - **AC2.2.** An ordinary creation without a head entry or without parameters now ends as `Refused` and is told; before it was silent. No test reaches it.
- **Footprint at the end of dev-story** (against `main`, same path; Schnorr / `bls-min-sig` / `bls-min-pk`): with logging flash +20 076 / +19 504 / +19 864 B, static RAM +112 / +112 / +112 B, peak +16 / +528 / +24 B, margin 16 002 / 14 218 / 16 014 B; the 264 KB inequality holds. Without: flash +1 832 / +1 676 / +1 716 B, static RAM 0 / 0 / 0 B, peak 0 / +48 / 0 B.
- **Gates at the end of dev-story:** every command exit 0. Blockchain 1316 passed / 1 ignored, mempool 60, vote 81, node runtime 9, per scheme with logging off and on; clippy and fmt clean; Miri `init_` 6 passed; six firmware builds. A first run found one wrong test (its transaction was too small under `bls-min-pk`), corrected.
- **Mutation of dev-story (DEC-592):** `story-11-6-mutation.log`, 359 mutants in the blockchain: 250 killed, 53 survived, 56 reached by no test; 14 of 14 killed in the mempool and the vote crate; seven more (a vote step in the check pass, a trial without its end at six places), all killed. Run at `5f880b4`; the final commit adds one attribute and corrects one test.
- **Causes without a test (AC2.3, AC9, DEC-511).** The 109 mutants that were not killed are listed in the log, by reason: guards for a state the caller has excluded; a word that is always overwritten or noted while the node is not Ready; `vote-fault` (known since Story 11.1); and 10 places where a read would have to fail after the same call has read the block or its branch. The last group is a real storage fault, only not tested. The reasons come from reading the code.
- **Model (Task 0).** `slotLost` and `markLate` hold with 2 000 samples each, and the model's own tests pass. `markLateEvict` violates `evictionSafety` with one seed. The violation is older than this story (the state after Story 9.9 gives it too) and does not concern DEC-653. Closed in the code review by DEC-655 (RD3).
- **Code review (2026-12-27).** RD1 (a): the code stays, a residual of DEC-653. RD2 (a): the 48 B are accepted. RD3 (b) → DEC-655: a fault older than the story, fixed here. P1–P18 applied; one item of P11 (`balance.rs`) was no fault.
  - **Every build acts differently in two more places:** the order of DEC-655, only where the head table is built again outside Ready; and a tick asks for no parent while a lost slot waits for its release (P2).
  - **Final footprint** (blockchain `e06e25b`; the head `c23005c` adds one test): without logging peak 0 / +48 / 0 B, static RAM 0, flash +2 016 / +1 832 / +1 892 B; with logging flash +21 272 / +20 720 / +21 004 B, static RAM +112 B, peak +16 / +584 / +24 B, margin 16 002 / 14 148 / 16 014 B.
  - **Final gates:** `story-11-6-review.gates.log`, every command exit 0: 1337 tests per scheme with logging off and on (1 ignored), clippy, fmt, Miri `init_`, node runtime, six firmware builds.
  - **Mutants of the changes:** 37 of 43 killed; the six others and the corrected reasons of the first list are at the end of `story-11-6-mutation.log`. Without a test stay two causes that need a failed read in a rare state: a run's replay of a carry-forward, and a support whose first key read failed.
  - **Model:** `markLateEvict` runs the new order and holds with five seeds; `markLateEvictOrder` keeps the old one and fails (moonblokz-model, draft PR #16).

**Test ledger (DEC-402, DEC-592).** Tests are in `api/tests/records.rs` unless a file is named; "words", "record" and "cause" are the mutants that change them.

| AC | Tests | Mutants |
|---|---|---|
| AC1.1 | `every_record_of_the_catalogue_is_written`; every test that compares whole lines | words, record |
| AC1.2 | none here (the guard test is Story 11.5's); checked by a search | none |
| AC1.3 | the suites with logging off compare the typed reasons; `a_word_is_its_variants_name` (`why.rs`) | cause |
| AC1.4 | `records_of_support_and_runs_change_nothing` (`record_faults.rs`), `records_of_the_nodes_own_work_change_nothing`; `records_change_nothing` (`logging.rs`) | none |
| AC1.5 | the event lists of `said`; `a_trial_leaves_no_statement` | `20 also for the own evidence`, `26 not told of a lost Ready` |
| AC2.1 | `tells_created` in `replay.rs`, `fallback.rs`, `carry_forward.rs`, `twin_producer.rs`; the genesis test (`logging.rs`) | record, words |
| AC2.2, 2.3 | `an_unreadable_block_is_named_as_the_reason`, `a_carry_forward_that_cannot_be_built_names_its_reason` (`carry_forward.rs`), `the_late_list_is_truncated_to_the_room`, `the_rewind_restores_or_reenters_collecting` (`proposer.rs`), `an_overflowing_credit_refuses_the_replay` (`replay.rs`) | cause |
| AC2.3 (faults) | the five fault sweeps of `record_faults.rs`; `a_fault_of_the_rewind_is_not_a_rank_that_waits` (`grace.rs`) | `open …`, `evidence …`, `replay …`, `fact …`, `P11 …` |
| AC2.4 | `a_lasting_save_error_is_told_once`, `a_failure_is_told_again_after_a_change` | the `18 …` mutants |
| AC2.5 | `an_own_block_that_is_refused_is_an_error` | `18 after the assertion` |
| AC2.6 | `grace.rs`, `a_schedule_that_starts_again_is_told_again` | the `19 …` mutants |
| AC2.7 | none: the guard cannot be reached (F2) | listed |
| AC3.1 | `assert_refused`, `the_sibling_cases_evidence_is_admitted_under_its_tip_and_switched_to` (`proposer.rs`, `schedule.rs`), `late_hold.rs` | cause, `20 …` |
| AC3.2 | `a_support_is_withheld_for_its_reason`; `support.rs`, `balance.rs`, `carry_forward.rs`, `switch.rs` | cause |
| AC3.3 | `support.rs`, `proposer.rs` | cause |
| AC3.4 | `support_that_is_off_is_told_once`, `a_collecting_node_misses_no_active_set`, `a_failed_ready_entry_walk_asks_for_the_re_entry` (`currency.rs`) | `23 …`, words |
| AC4.1 | `twin.rs`, `fact.rs`, `fr23_signature_prepass` (`switch.rs`) | `24 …` |
| AC4.2 | `fr72_is_undone_and_reapplied_across_a_real_switch`, `an_abandoned_switch_ends_no_credit_drop` (`twin_producer.rs`); `fact.rs` | `25 …` |
| AC5.1 | `every_transaction_has_one_answer`, `a_transaction_no_block_can_carry_is_refused_with_its_cause`, `a_transaction_larger_than_a_block_is_refused`; `head_mark.rs` | `26 …`, cause |
| AC5.2–5.4 | `a_transaction_is_followed_by_its_hash`, `a_transaction_is_followed_to_the_ends_that_are_no_block`, `the_other_changes_of_an_entry_have_their_cause`; the mempool's own test | words; `victim named after the eviction` |
| AC5.5 | `a_missing_parent_is_asked_for`, `a_request_without_a_configuration_is_impossible` | `28 …` |
| AC5.6 | `an_unreadable_lowest_block_leaves_a_running_node`, `an_unmarked_heavier_head_survives_the_bound_on_the_tips` (`head_mark.rs`); `a_waiting_release_asks_for_no_parent`, `a_second_lost_slot_is_released_too` (`record_faults.rs`) | `D2 …`, `RD3 …`, `P2`, `P3` |
| AC5.7, 5.8 | `an_exchange_says_what_was_answered`, `a_resent_transaction_is_told` | words |
| AC6.1 | `framed` runs in every listening test: each `trial` has its end; `a_trial_leaves_no_statement` | words, `trial without an end` |
| AC6.2 | `a_block_closes_with_its_votes`; the vote crate's own test | the vote mutants, `vote step written in the check pass` |
| AC6.3 | `a_trial_leaves_no_statement` | none |
| AC7 | `no_record_gives_a_secret_away`, `every_record_of_the_catalogue_is_written` | record |
| AC8 | the gates log | none |

### File List

- **moonblokz-blockchain:** `src/logging.rs`, `src/why.rs`, `src/approval.rs`, `src/chain_heads.rs`; `src/api/{acquisition,admission,balance,branch,calls,creation,evidence,exchange,fact,forward,genesis,grace,head_mark,mempool_drive,mod,pacing,proposer,redissemination,replay,restart,schedule,eviction,sibling,support,switch,transaction_intake,twin,window}.rs`; `src/api/tests/records.rs` (new), `src/api/tests/record_faults.rs` (new, code review) and the other test modules
- **moonblokz-mempool:** `src/logging.rs` (new), `src/lib.rs`, `Cargo.toml`
- **moonblokz-vote:** `src/logging.rs` (new), `src/lib.rs`, `Cargo.toml`
- **moonblokz-model** (code review): `blocktree.qnt`, `README.md`
- **moonblokz-info:** register, PRD, FR index, architecture, operating model, system constraints
- **_bmad-output:** this story, `deferred-work.md`, `sprint-status.yaml`, `story-11-6-review.gates.log`, `story-11-6-mutation.log`

### Change Log

- 2026-12-26: Story created (create-story). D1–D3 open.
- 2026-12-26: D1 ratified: (b) → DEC-652.
- 2026-12-26: D2 ratified: (c) → DEC-653.
- 2026-12-26: D3 ratified: (c) → DEC-654. Dev-story started.
- 2026-12-27: Dev-story complete; status `review`.
- 2026-12-27: Code review: RD1 (a), RD2 (a), RD3 (b) → DEC-655; 18 patches applied; status `done`.
