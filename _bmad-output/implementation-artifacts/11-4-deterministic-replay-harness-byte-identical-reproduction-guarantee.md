# Story 11.4: Deterministic Replay Harness & Byte-Identical Reproduction Guarantee (FR63)

Status: done
<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 (a), D2 (a), D3 (a) and D4 (a) are ratified** (Project Lead, 2026-12-27) → DEC-656 to DEC-659. The epic-level decisions are ratified: DEC-631 (events and faults), DEC-632 (test module, every field), DEC-630 (seed tests taken over from 11.3).
>
> **Register numbers.** D1 to D4 are **DEC-656..659**. Next free: **DEC-660** and **O-065** (checked 2026-12-27; no open pull request in `moonblokz-info`). Check again before use.
>
> **Baselines (2026-12-27, `main`, clean, equal to `origin/main`):**
>
> | Repository | Commit | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `5fbe657` | The harness, test-only equality of the logging memory, corrected tests |
> | `moonblokz-mempool` | `f57a91c` | A `test-oracle` feature with test-only equality |
> | `moonblokz-info` | `bd5eae2` | Decision rows, PRD FR63, FR index, architecture, operating model |
> | vote `d37be3b`, storage `a41b204`, configuration `f6dfb18` | | Used, not changed |

## Story

As a blockchain-module developer,
I want a replay harness in the crate's tests that runs a recorded sequence of events twice, from the same initial state and seed, and compares every field, every answer and every log record,
so that deterministic replay is a tested guarantee (FR63, NFR5).

## Context

This story writes tests. It changes no behavior of the node and nothing in a production build. Its products are used right away: Story 11.5 compares logging on and off with the same sequences, and Story 11.7 (one repository) must show the same replay before and after the move.

### Findings (create-story, 2026-12-27)

*Tried* means built and run in a scratch copy (`story-11-4-trial.diff`); *code reading* means read only.

- **F1: The guarantee holds today.** *Tried*, three schemes, logging off and on. Five sessions (a founder, a supporter, a proposer, a node with a full mempool, the same with failing reads and a restart) were each run twice. Every one of the 48 fields, the storage, the answers and the log lines were equal. No defect was found, so this story is about keeping it so.
- **F2: Equal answers do not prove equal state.** *Tried.* One extra draw from the `exchange` stream left all answers equal; only the comparison of the fields showed it. This is the reason for DEC-632.
- **F3: `init_is_equivalent_to_new` skips 12 of the 48 fields.** *Code reading.* It ignores the crypto, the storage, the configuration and the logging memory, and compares only half of `slot_faults` and only two counters of the mempool. The types that lack a test-only equality are `Told`, `Seen`, `CheckFault`, `CheckState`, `SlotFaults` and `Mempool`. *Tried:* a derive is enough for all six, and the comparison with mempool, slot faults and slots included passes under Miri in 12 s.
- **F4: One more read call changes later behavior.** *Tried.* `stored_block` gives the caller the bytes of a block to send. If it meets a corrupt slot it notes it, and the next tick releases the slot. In the trial the node left the ready phase for that reason. FR63 lists the read calls of FR40 to FR42 for exactly this effect (DEC-588, DEC-631), but not this one, and the doc of the function says "nothing changes". This is D1.
- **F5: Another seed can change the chain.** *Tried.* While the node only receives, two seeds differ in six fields: `mempool`, `redissemination`, `replenishment_jitter`, `exchange`, `support_dedupe`, `recent_answers`. Once it creates a block from a mempool that has evicted something, that block differs too, and with it `blocks`, `node_info`, `replenishment_at` and a storage slot. A peer accepted each of the four different blocks. The epic's text ("differ only in the randomized choices") is not true for such a sequence. This is D2.
- **F6: A digest of the answers is the same with logging on and off.** *Tried*, all sessions, three schemes. It differs between schemes, because keys, sizes and hashes do. This is D3.
- **F7: The old determinism test claims more than it tests (D21).** *Code reading.* `parent_recovery_is_deterministic_replay` says "regardless of the `now` values", but both runs use the same ticks, and every block arrives at `now` 0. *Tried:* with four different sets of arrival and tick times the requests are the same.
- **F8: The module reads no clock and keeps no global state.** *Code reading.* `now` enters only through the parameters of the public calls; `process_genesis` takes none. The only `static` items with state are the per-thread counters and switches of the tests.

**Model scope (DEC-509):** no rule changes; the model stays as it is.

### Outside inputs (DEC-621)

No production code changes, so no new input is handled. The list is still the subject of the story: everything from outside that can change the node is an event or part of the initial state.

| Input | Where it stands in a replay |
|---|---|
| Blocks, transactions, supports, replenishment requests | Events, as bytes, with `now` |
| The node's own signed transaction, genesis | Events |
| Time | `now` of each event |
| Read calls | Events, `stored_block` included (D1) |
| Restart | An event: a new node over the same storage, with the same seed |
| Storage faults | Initial state: a fixed list |
| Seed, key, node number | Initial state |

## Acceptance Criteria

**AC1: The sequence.**
1. A sequence is a list of `(now, event)`; each event owns its bytes, so it can be run any number of times. Events: start and restart, genesis, block, transaction, local transaction, support, replenishment request, tick, and the read calls: transaction state, balance, UTXOs of an address, block by hash, block by sequence, and `stored_block` (D1).
2. The initial state is the node number with its key, the 32-byte seed and an in-memory storage with a fixed list of faults: the number of the read, counted from the start, and what it gives, an input / output error or a corrupt slot. A corrupt slot stays corrupt until it is written again.
3. A restart builds a new node from the old one's storage and calls `initialize_from_storage(now)`.
4. The runner keeps the complete answer of each event, with its `NextCall`; for a block that is read, its hash.

**AC2: The comparison (DEC-632).**
1. One shared helper takes both nodes apart without a rest pattern and returns the names of the fields that differ, not only the first.
2. It covers every field. The crypto is compared by its public key, the configuration through its public reads (tentative and durable content, the lock). The logging memory counts as well, with the feature on.
3. It covers the storage: every slot with its flag, the head marks, the control data with the configuration block.
4. It covers the mempool's entries, bytes and random stream, through a derived equality under a new `test-oracle` feature of the mempool crate, which the blockchain enables only in `[dev-dependencies]`, as it does for the vote crate.
5. `init_is_equivalent_to_new` uses the helper and passes under Miri. The three partial comparisons (`assert_same_state`, `same_state`, `assert_same_projection`) stay.

**AC3: The same seed.**
1. Each session is run twice. All answers are equal, and the helper returns an empty list. This includes the FR34 projections with the UTXO bitfields.
2. With logging on, the captured records are equal, one by one.
3. The sessions together reach: every event of AC1.1; genesis and an own block; a chain switch with undone and applied blocks (FR35, FR39); an eviction (FR33); a transaction sent again (FR13); an answer to a request (FR43); support accepted and refused, and an approval; a parent request; a held local transaction; a read error, a corrupt slot released, a restart. A test checks this list, from the answers and, with logging on, from the record names. A session that no longer reaches its path fails there.

**AC4: Another seed (D2).**
1. In a sequence in which the node only receives, two seeds differ only in these fields: `mempool`, `redissemination`, `replenishment_at`, `replenishment_jitter`, `exchange`, `support_dedupe`, `recent_answers`. Chain, projections, votes and storage are equal.
2. Each of the five choices is shown to differ between two seeds: eviction (FR33), transaction sent again (FR13), exchange pick (FR43), salt of the support memory (FR26), replenishment time (FR46).
3. In a sequence in which the node creates a block after an eviction, two seeds give two different blocks, and a peer accepts either.

**AC5: The fixed digest (D3).** One test computes a digest over the answers of all sessions and the storage after each, and compares it with one constant per scheme. The same constant holds with logging off and on. On a difference the test prints the new value and says when it may be changed.

**AC6: Time.** Every event that takes a time gets it from the sequence. `parent_recovery_is_deterministic_replay` runs with different arrival and tick times and its doc says what it shows (D21).

**AC7: Production build.** No line outside `#[cfg(test)]` or the `test-oracle` feature changes, apart from comments (D1). A normal build of the blockchain does not enable the mempool's `test-oracle`; checked with `cargo tree -e normal,features`.

**AC8: Quality.** Mutation run (DEC-592). Gates for blockchain and mempool: three schemes, logging off and on; clippy, `cargo fmt --check`, Miri `init_`, the `thumbv6m` build. Logged with exit codes.

## Decisions

### D1: Is `stored_block` an event of FR63? (F4) — RATIFIED (a) — Project Lead, 2026-12-27 → DEC-656

- **(a) RATIFIED: yes.** FR63's list names the read of a block to be sent, next to FR40 to FR42, with the same reason. The doc of the function is corrected. No behavior changes.
- (b) `stored_block` no longer notes a corrupt slot. The list stays as it is. Rejected: the node would keep a slot it knows to be corrupt until some other read finds it; DEC-588 wants it released.
- (c) Leave both. Rejected: FR63 says "exactly", and a sequence recorded without this read can end in another state.

*Check against system-constraints §0.1:* (a) costs no byte of flash or RAM.

### D2: What may differ between two seeds? (F5) — RATIFIED (a) — Project Lead, 2026-12-27 → DEC-657

- **(a) RATIFIED: the choices and what follows from them.** While the node only receives, only the seven fields of AC4.1 may differ. An own block built from another mempool may differ too, and every peer must accept it.
- (b) Keep the epic's sentence as it is and test only sequences without an own block. Rejected: the sentence stays false for a creator, and nothing shows that both blocks are valid.
- (c) Show only that the five choices differ. Rejected: a seed that leaks into the chain state would not be noticed.

*Check:* tests only. The guarantee of FR63 is about the same seed and does not change.

### D3: Is the result fixed as a constant? (F6) — RATIFIED (a) — Project Lead, 2026-12-27 → DEC-658

Two runs in one process show that a run repeats itself. They do not show that today's result is yesterday's.

- **(a) RATIFIED: yes, one digest per scheme.** It also shows that logging changes no answer (needed by 11.5), that the move to one repository changes nothing (needed by 11.7), and that a newer version of a dependency changes nothing; versions are not pinned before a release. Cost: a story that changes behavior on purpose updates three constants and says why in its Completion Notes.
- (b) Print the digest and compare it by hand in the gate logs. Rejected: nobody notices a change between two stories.
- (c) Only the two runs. Rejected: 11.5 and 11.7 would each have to build the comparison themselves.

*Limit, whichever is chosen:* the digest covers answers and storage, not the fields in RAM. A difference there shows in the digest only when an answer changes.

*Check:* tests only.

### D4: A second read before a corrupt slot is given up — RATIFIED (a) — Project Lead, 2026-12-27 → DEC-659

A slot is noted after one failed read and released at the end of the call, as today (DEC-584, DEC-616). The question came up with D1: one disturbed read of an intact flash costs the node the ready phase if the block is active.

- **(a) RATIFIED: no second read.** The behavior stays; the lost block is fetched again. Nobody has measured such a disturbed read on the board.
- (b) A second read in the RP2040 backend, after emptying the flash cache. *Tried:* it works on the host and compiles for the board. Rejected: the cost of a disturbed read is one block to fetch again.
- (c) A second read in the blockchain. On the RP2040 it could get the same bytes from the flash cache (`embassy-rp` reads through it). Rejected for that reason.

## Tasks / Subtasks

- [x] **Task 0: Knowledge base** (`moonblokz-info`, branch `story-11-4-replay-harness`, draft PR against `main`): register rows for D1 to D4 with the rejected options; PRD FR63 and its row in the FR index (D1); architecture §10; `epics.md`: the seed criterion of 11.4 (D2), and in 11.5 a note that the list of allowed `cfg` includes the mempool's `test-oracle`.
- [x] **Task 1: Equality (AC2.2, AC2.4).** `test-oracle` in the mempool crate; test-only derives in `src/logging.rs` and `src/api/fact.rs`.
- [x] **Task 2: The shared comparison (AC2)**, then `init_is_equivalent_to_new` on top of it, with Miri.
- [x] **Task 3: Storage with listed faults, events, runner (AC1).**
- [x] **Task 4: The sessions and the check of what they reach (AC3).**
- [x] **Task 5: Two seeds (AC4).**
- [x] **Task 6: The digest (AC5)**, last, when the sessions no longer change.
- [x] **Task 7: D21 and the doc of `stored_block` (AC6, D1).**
- [x] **Task 8: Mutation run**, before the review. At least: each field left out of the comparison in turn, its value changed in one of the two runs; an extra draw from each of the five streams; a seed not passed on at a restart; a fault that is not applied; a log line dropped in one run; a storage slot, a head mark and the control data changed; an event missing from the coverage list; the digest computed without the storage.
- [x] **Task 9: Gates (AC7, AC8).** Log in `story-11-4-review.gates.log`, exit code of every command, head commits. Run schemes and features side by side.
- [x] **Task 10: Completion.** Test ledger (DEC-402); draft PRs against `main`, never stacked; `operating-model-built-check.py` and `terminology-check.py`; close D21 in `deferred-work.md`. Last: the search for old wording (DEC-624).

**Merge order:** mempool first, then the blockchain, which needs its new feature. `moonblokz-info` is independent.

### Review Findings

Code review 2026-12-27, three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor); each finding checked in the code. No fault of the node was found; all findings concern the harness and its documents.

- [x] [Review][Decision] **RD1: which storage accesses can fail in a replay** — **RATIFIED (a) — Project Lead, 2026-12-27 → DEC-660:** a fault can be listed for every operation of the storage. Rejected: (b) only the read of a block, with the limit written into FR63 and DEC-631. The finding: FR63 and DEC-631 say that the initial state includes the storage "together with the accesses that fail". `ListedFaults` can fail only the read of a block. A failed save, head mark (write and read) or access of the control plane cannot be listed, although the node reacts to each. AC1.2 speaks of reads only.
- [x] [Review][Patch] **P1: the snapshot of a replenishment request is no part of the event.** `Event::Request` has the requester alone and `Run::step` passes an empty list. The list decides the fee floor, the exclusion and the limit of DEC-618. A mutant that ignores it in `answer_request` passes every test. [src/api/tests/rerun.rs `Event`, `Run::step`]
- [x] [Review][Patch] **P2: the passing read error of `faulty` changes nothing but a log line.** It hits the read for the wake-up time after a transaction's trial. Place it where an answer changes and assert that; count the reads for the second fault on a run that has the first. [`faulty`]
- [x] [Review][Patch] **P3: nothing checks that `faulty` leaves Ready and returns before the restart**, although the doc says so. [`the_sessions_reach_every_path`]
- [x] [Review][Patch] **P4: with logging off three paths are not checked:** the switch of `supporter`, the approval of `proposer`, the eviction of `filled`. Show them by the answers. [`the_sessions_reach_every_path`]
- [x] [Review][Patch] **P5: missing mutants.** None lets a seed reach the chain state (AC4.1), none makes the peer refuse the block (AC4.3), none takes a path out of a session (AC3.3; the `no-event-…` mutants change only the test's own list), none for AC6. [`story-11-4-mutation.log`]
- [x] [Review][Patch] **P6: two seeds are compared at the end only.** Compare after every event. [`another_seed_leaves_the_chain_alone`]
- [x] [Review][Patch] **P7: `picks` removes the wake-up time but not `idle`.** [`every_choice_depends_on_the_seed`]
- [x] [Review][Patch] **P8: the parts of the configuration are not shown to be compared one by one**, and `ControlPlaneData` is not taken apart exhaustively. [`a_difference_in_any_field_is_named`, `storage_differences`]
- [x] [Review][Patch] **P9: a changed digest gives no place.** Print a digest per session, events and answers apart; say that the constants belong to the 2015 B tier. [`the_sessions_end_as_they_always_did`]
- [x] [Review][Patch] **P10: wrong or contradictory text:** the docs of `utxos` and `faulty`; "Read-only accessor" beside DEC-656's sentence in architecture §3.1. The ledger lacks the searches of DEC-624 and the reason for AC6's missing mutant; the mutation log lacks the first run.
- [x] [Review][Defer] **W1: the tests do not compile with `block-size-65536`** (`switch.rs`, two closures of the same type), so no test runs for that tier — deferred, pre-existing.

All patches P1 to P10 are applied (blockchain `90f8eba`, knowledge base `39e0af8`).

Dismissed: 2 (the private key of the storage cannot be read through its interface; the code inside `BackendIo` is not compared).

## Dev Notes

### Where the code goes

- New file `src/api/tests/rerun.rs`, listed in `src/api/tests/mod.rs`. The name `replay.rs` is taken: it holds the tests of FR49, the replayed configuration blocks.
- The comparison is used by `genesis.rs` as well, so make it `pub(super)`. There the storage is another type: keep the storage comparison generic over `StorageTrait`, and the faults of the harness's own storage a separate step.
- The trial's code is a sketch. It shows what compiles; its sessions are neither complete nor named well.

### Traps

- **The fault list counts reads.** A start over an empty storage of 32 slots reads all 32. In the trial an input / output error at read 20 made the start fail (`NoUsableTree`), and the rest of the session tested nothing. A change of the code that adds a read moves every later fault. AC3.3's check catches both.
- **Seeds and schemes.** With `bls-min-sig` the four seeds of the trial gave no different own block, with the other two they did: sizes differ, so other entries are evicted. Search for a pair of seeds in the test, or build the pool so that it works for all three.
- **The answers contain slot numbers.** That is right for two runs of one session. Do not compare the answers of two seeds as a whole.
- **The last block to send belongs to the runner.** `stored_block` needs the `StoredBlock` of an earlier answer; the event itself only says "fetch the last one".
- **Never compare raw memory.** Padding is not initialized, and Miri refuses it.
- **Stack.** Two nodes and their storages need the wrapper `roomy`.
- **Test switches are hidden inputs.** `GRACE_ADMITS` and `PAYLOAD_ROOM` (`approval.rs`) change the behavior and belong to the thread. The harness leaves them at their defaults.
- **Capture is per thread.** Call `listen()` before each run and `heard()` after it, in the same thread.
- **Digest input.** The trial hashes the `Debug` text of the answers, so renaming a variant changes the digest. That is acceptable, and the test's message says so.

### Fixtures to use

`support_chain(local)` and `support_chain_on` (a chain of six blocks), `creator_chain`, `deviation_after`, `normal_after`, `support_by`, `body_of`, `pay`, `transfer_by`, `registration_tx`, `window_config_builder`, `active_block_at`, `head_of`, `test_seed`, `key_of`, `INTERVAL`, and `listen` / `heard` from `tests/logging.rs`. `local_node` has a fixed seed; the harness needs its own constructor with a seed.

### Library facts

No new dependency. `rand_xoshiro`'s generator already has an equality. A feature enabled only in `[dev-dependencies]` does not reach a normal build (Cargo resolver 2 and later); the vote crate's `test-oracle` relies on this today.

### Knowledge-base scope

PRD FR63 and its digest in the FR index; decision register; architecture §10; operating model, the row on replay if it names an owner story.

### Entries of `deferred-work.md` this story closes

D21 (review of Story 4.4).

### Not in this story

- A disturbed read while a block is saved: the driver reads the whole page, changes one slot and writes the page back, so a wrong byte in the other slot of the page becomes permanent. That block is then released and fetched again. Found on 2026-12-27 by code reading; add it to `deferred-work.md` in Task 10.
- The replay on the board and the test that reads the sources for forbidden `cfg`: Story 11.5.
- Replaying a real device from its log: not possible, accepted in DEC-631.
- Several nodes together: Epic 12.

### References

- `moonblokz-info/moonblokz-blockchain-prd.md` FR63, FR46, FR13, FR26, FR33, FR43
- `moonblokz-info/moonblokz-decision-register.md` DEC-310, DEC-377, DEC-588, DEC-630 to DEC-634
- `epics.md` Story 11.4, decisions E11-5 to E11-7
- `moonblokz-blockchain`: `api/tests/genesis.rs` `init_is_equivalent_to_new`; `api/tests/admission.rs` `parent_recovery_is_deterministic_replay`; `api/creation.rs` `stored_block`; `logging.rs`; `api/fact.rs` `SlotFaults`
- `story-11-4-trial.diff`

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6 (`claude-opus-5-6`)

### Debug Log References

- Gates: `story-11-4-review.gates.log` (workspace root)
- Mutation run with its generator: `story-11-4-mutation.log`

### Completion Notes List

- **Tasks 0–10** done. The node behaves as before; the only production change is the comment of `stored_block`. The equality derives are behind `cfg(test)`, in the mempool also behind `test-oracle`.
- **Dev-story decisions:**
  - **DS1: six sessions, not five** (seven after the code review). `spender` was added: a chain with UTXO outputs and a switch between two blocks that spend the same output. Without it no session reached the bitfields of FR34 in a switch (AC3.1, AC3.3).
  - **DS2: the faults of `faulty` are placed by a recorded run**, so a change that adds a read moves them along. Those of `worn` (code review) are fixed numbers; `every_listed_fault_changes_the_run` fails when one no longer hits.
  - **DS3: seeds are searched, not fixed.** The tests of the five choices and of the two own blocks look for a seed that differs, because `bls-min-sig` evicts other entries.
- **FR63's list was checked against the public calls** (by reading): besides the queries and `stored_block`, the other reads (`mempool_transaction`, `replenishment_snapshot`, `current_active_head`, `current_phase`) touch RAM only and note nothing.
- **Code review (2026-12-27):** RD1 → DEC-660 and P1 to P10.
  - A fault names the operation and the number of the access among those of that operation; the new session `worn` meets one of each operation but the read, which `faulty` has.
  - A request carries the list of what its sender holds. Each kept answer ends with the phase of the node.
  - New tests: `the_sessions_take_their_turns` (phases, switch, approval, eviction, with the log off too) and `every_listed_fault_changes_the_run`.
  - The three `DIGEST` constants changed because the sessions and the form of the answers changed (DEC-658); the node did not.
- **Mutation run (DEC-592), after the code review:** 109 mutants, Schnorr, each with logging on and off. All 109 are killed with logging on, 99 with it off; the other ten change only the memory of the log or a log line. 17 are new or replace an older one, and the 14 `no-event-…` mutants now take the events out of the sessions. The run of the dev-story (94 mutants) first showed two gaps, closed by `a_listed_fault_hits_its_read` and by an assertion on `differences`; five mutants of it were wrong and were corrected.
- **Gates, after the code review:** 42 checks at blockchain `90f8eba` and mempool `a0454dc`, all exit 0. Blockchain 1349 passed / 1 ignored in each of the three schemes, logging off and on; mempool 60; Miri `init_` 6 and 2; clippy, fmt and six ARM builds clean; a normal build has no `test-oracle`; no production line changed but a comment and test-only attributes. In the run of the dev-story one ARM build had failed on a file cut by a full disk.
- **Old wordings searched (DEC-624)** in `moonblokz-info/*.md` and the sources of the blockchain: `init_is_equivalent_to_new`, `parent_recovery_is_deterministic_replay`, `second read`, `read-only accessor`, and every line with `FR63`. One place was changed: the comment of `stored_block` in architecture §3.1. The other hits speak of something else or are still right.
- **For the next stories:** a story that changes behavior on purpose changes `DIGEST` for all three schemes and says why here (DEC-658).

**Test ledger (DEC-402, DEC-592).** Tests are in `api/tests/rerun.rs` unless a file is named.

| AC | Tests | Mutants |
|---|---|---|
| AC1.1 | `the_sessions_reach_every_path` (every kind of event) | `no-event-…` (14), `snapshot-ignored` |
| AC1.2 | `a_listed_fault_hits_its_read`, `every_listed_fault_changes_the_run` | `no-fault-…` (6, one for each operation), `no-corrupt-fault`, `corrupt-for-ever` |
| AC1.3 | `the_sessions_end_as_they_always_did` | `restart-seed` |
| AC1.4 | `the_sessions_end_as_they_always_did` | `digest-no-answers` |
| AC2.1, 2.2 | `a_difference_in_any_field_is_named`, `a_difference_in_the_run_is_named` | `skip-…` for each field, `skip-crypto`, `skip-chain_config`, `skip-counts`, `skip-corrupt` |
| AC2.3 | `a_difference_in_the_storage_is_named` | `skip-slots`, `skip-marks`, `skip-control` |
| AC2.4 | `a_difference_in_any_field_is_named` (field `mempool`) | `skip-mempool`, `one-run-mempool` |
| AC2.5 | `init_is_equivalent_to_new` (`genesis.rs`), under Miri too; `a_difference_in_the_run_is_named` | `no-fields` |
| AC3.1 | `a_session_repeats_itself` | `one-run-…` (5), `hidden-…` (5) |
| AC3.2 | `a_session_repeats_itself` with logging | `log-line` |
| AC3.3 | `the_sessions_reach_every_path`, `the_sessions_take_their_turns` | `path-…` (5: no switch, no switch between two spending blocks, no approval, no eviction, no list in a request), `no-event-…` |
| AC4.1 | `another_seed_leaves_the_chain_alone` | `seed-in-the-chain`, `seed-in-the-store` |
| AC4.2 | `every_choice_depends_on_the_seed` | `fixed-…` (5) |
| AC4.3 | `another_seed_can_make_another_valid_block` | `fixed-eviction`, `peer-refuses` |
| AC5 | `the_sessions_end_as_they_always_did`, the same constants with logging off and on | `extra-…` (4), `digest-no-slots`, `digest-no-answers`, `stored-block-silent` |
| AC6 | `parent_requests_do_not_depend_on_the_instants` (`admission.rs`) | `parent-by-the-time` |
| AC7 | none; checked by `cargo tree` and the diff in the gate log | none |
| AC8 | the gate log | none |

The extra draw of the fifth stream (Task 8) has no mutant: the salt of the support memory is no stream; `hidden-salt` and `one-run-support_dedupe` change it instead.

### File List

- `moonblokz-mempool`: `Cargo.toml`, `src/lib.rs`
- `moonblokz-blockchain`: `Cargo.toml`, `src/logging.rs`, `src/api/creation.rs`, `src/api/fact.rs`, `src/api/tests/rerun.rs` (new), `src/api/tests/mod.rs`, `src/api/tests/fixtures.rs`, `src/api/tests/genesis.rs`, `src/api/tests/admission.rs`
- `moonblokz-info`: `moonblokz-decision-register.md`, `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-blockchain-architecture.md`
- `_bmad-output`: `epics.md` (11.4, 11.5), `deferred-work.md`, `sprint-status.yaml`, `story-11-4-mutation.log`

### Change Log

- 2026-12-27: create-story.
- 2026-12-27: D1 (a), D2 (a), D3 (a) and D4 (a) ratified.
- 2026-12-27: dev-story → review; DEC-656..659 registered; draft pull requests in mempool, blockchain and moonblokz-info (#155).
- 2026-12-27: code-review → done; RD1 (a) → DEC-660; P1 to P10 applied; W1 deferred.
