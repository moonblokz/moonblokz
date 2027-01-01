# Story 12.16: Full Code Review of the Radio Library

Status: done

> D1 to D5 are ratified (DEC-686 to DEC-690, Project Lead, 2027-01-01). Next free: DEC-691, O-065.

## Story

As the developer who connects the blockchain to the radio in Story 12.6,
I want every file of `moonblokz-radio-lib` reviewed and its faults corrected, each with a test that fails without the correction,
so that a fault seen later on the node or in the simulator comes from the wiring and not from the library.

Baseline: `main` 9800d43, Rust 1.101. The create-story read all of `crates/moonblokz-radio-lib/src` outside the test modules once. That is the start of the review, not its result: AC1 asks for the full one.

## What Is Known

### Tests and lints today (measured 2027-01-01)

| Feature set | Tests | Clippy with `-D warnings` |
|---|---|---|
| echo, large (`check.sh` runs only its unit tests) | 69 unit, 16 doc tests pass; 12 doc tests ignored | 15 errors: 9 in the library, 6 in tests |
| echo, small and medium | 1 of 69 fails: `test_connection_matrix_size_constant` expects the large profile | not run |
| simulator, all three profiles | do not link: `__embassy_time_now` is missing, although `AGENTS.md` names this command | not run |
| simulator, large, `connection-matrix-logging` | not run | fails |
| SX1262, medium, `thumbv6m-none-eabi` (what the node will link) | none | 24 errors, 15 of them in no other set |

`deferred-work.md` (593, 625, 1018) speaks of 7 lints. The SX1262 build was never linted. `cargo fmt --check` is clean.

The crate has no `unsafe` code, although the root `AGENTS.md` says so and expects a Miri gate from this story. `#![forbid(unsafe_code)]` compiles for the echo device and for the SX1262 on `thumbv6m`.

### Faults shown by a test

Each was reproduced in a throwaway copy of the crate. The probes are in `_bmad-output/reviews/story-12-16-create/`: copy `src`, `Cargo.toml`, `Cargo.lock` and `.cargo` to an empty folder, run `probe_tests.py <folder>`, then `probe_receive_task.py <folder>`, then `cargo test --lib probe_`. They change the copy, never the crate.

| | Fault | Where | Effect |
|---|---|---|---|
| F1 | A payload above 2015 B panics, for a transaction as well as for a block (1024 names only the block) | `add_block_with`, `add_block_with_packet_list`, `add_transaction_with` | reset of the board |
| F2 | Unused places of the node list hold 0, which is the identifier of node #0. Its messages match the first unused place, and it is never registered | `relay_manager.rs` `process_received_message`, `process_received_packet`, `process_processing_result` | the genesis node is no neighbour; its link values go to the next node that takes the place |
| F3 | When a node is replaced in the full matrix, its row is cleared and its column is not | `process_received_message` | the new node inherits the links of the old one |
| F4 | A link quality from a foreign `Echo` or `EchoResult` is stored unmasked | `process_received_message` | a value above 63 sets the age bits; the link disappears at the next echo request |
| F5 | `sequence()` answers `None` for `AddTransaction` | `radio_message.rs`, `radio_packet.rs` | see D1 |
| F6 | The packet count is not part of a message's identity and is accepted up to the size of the buffer, not up to `RADIO_MAX_PACKET_COUNT` (11) | `rx_handler.rs`, `add_packet` | one forged packet makes the node drop a block it had received completely |
| F7 | With a full buffer the oldest message is evicted even if it is the one the new packet belongs to | `rx_handler.rs` | the block being received is lost |
| F8 | The missing parts are always requested for the same message, once per interval and without an end | `rx_handler.rs` | see D4; two incomplete blocks, 6.5 s, interval 1 s: 0 and 6 requests |
| F9 | A waiting reply with some parts of a block swallows a later request for the whole block, or for other parts | `wait_pool.rs` `update_message` | the second requester gets only the first one's parts |
| F10 | The number of parts in a `RequestBlockPart` is not checked against the length of the message | `get_request_block_part_iterator` | a 15-byte message lists 200 parts; an index above 10 also passes, and the simulator's `handle_request_block_part` panics on it |
| F11 | A timing value of 0 is a division by zero | `RelayManager::with`, `WaitPool`; by reading also `add_echo_response` and `tx_scheduler` | see D5 |
| F12 | "Has received the message" is `> poor_limit` here and `>=` in the category rule | `wait_pool.rs` `calculate_own_position` | a node exactly at the limit does not count |

### Suspected from reading, to be confirmed or dismissed (T2)

| | Suspicion | Where |
|---|---|---|
| S1 | If `prepare_for_tx` fails, the transmit pin stays in its sending state | `rp_lora_sx1262.rs` `send_packet` |
| S2 | While the channel is busy the radio sleeps 300 to 500 ms without listening (D3) | `rp_lora_sx1262.rs` `run` |
| S3 | A `RadioDevice` that was never initialised makes `run` loop without waiting; the executor stands still | `rp_lora_sx1262.rs` `run` |
| S4 | On an idle channel a message goes out without a random delay (D2) | `tx_scheduler.rs` |
| S5 | Receive states that arrive while a message is being sent are processed late, with the present time, and delay the next message for no reason | `tx_scheduler.rs` |
| S6 | The pause between messages is counted from handing over to the device, not from the end of transmission, so waiting for a clear channel eats it up. Matters for the duty cycle (Story 13.3) | `tx_scheduler.rs` |
| S7 | With a full matrix, a message from an unknown weak sender goes to the application without the check for a duplicate; the comment says it is dropped | `process_received_message` |
| S8 | A message of an unknown type, or one shorter than its header, still registers its "sender" | `process_received_message`, `from_single_packet` |
| S9 | The random part of the echo interval starts at 0, so the configured minimum is none | `process_timed_tasks` |
| S10 | An eviction compares the header with the relaying sender, all other places without it: fragments heard from two relays are evicted separately | `rx_handler.rs` |
| S11 | `EchoResult` holds 35 neighbours; with more, the same first 35 are always reported | `process_timed_tasks` |
| S12 | A targeted reply is dropped if the link to the requester has not been measured yet | `wait_pool.rs`, score 0 |

### Outside inputs (DEC-621)

Nothing the radio receives is signed at this level. Anyone in range can send every field below.

| Input | What a sender achieves today | Dealt with in |
|---|---|---|
| Sender identifier | registers invented nodes; speaks for another node | F2, S8; authenticity is out of scope |
| `Echo`, `EchoResult`: node and quality | shapes the matrix, and with it who relays; removes links | F4; plausible false values remain |
| Packet count and index | prevents the assembly of a block, fills the buffer | F6, F7 |
| `(type, sequence, CRC32C)` of a block | makes a node ignore the real block (AR-024) | Story 12.17 |
| One fragment of a block that does not exist | a request from every receiver at each interval, until eviction | F8, D4 |
| `RequestBlockPart`: count and indices | a panic in an application that trusts them | F10 |
| A steady stream of fragments | the receiver holds back its own messages as long as the stream lasts | residual; report to the Project Lead with a measured bound |
| `RequestEcho` | one answer each; a full pool answers at once | review |

## Decisions

**D1: Relaying of transactions.** The knowledge base (radio algorithm C2, F5, F6, H7) treats a transaction like a block: identity from type, anchor sequence and checksum. In the code a transaction has no sequence, so a copy heard from a neighbour does not update the waiting item, the same transaction can wait twice, and neither the cache nor the question to the application works for it. A node relays transactions that its neighbours have already relayed.
- (a) The code follows the knowledge base everywhere. The application then also gets `CheckIfAlreadyHaveMessage` for transactions of several packets; 12.6 has to answer it.
- (b) Only the wait pool is corrected; no question to the application.
- (c) The code stays and the knowledge base is corrected. Costs airtime with each transaction.

**RATIFIED (b)** — Project Lead, 2027-01-01 → DEC-686. (a) was the first recommendation. It saves no airtime beyond (b): the packets it discards have already been sent. It helps only with transactions of several packets, extends AR-024 to transactions, and changes the interface. What (a) adds goes to Story 12.17.

How it is built: `update_message` finds its item by comparing messages, not by `sequence()`.
- A whole message (`process_received_message`, `add_or_update_message`): with the `==` of `RadioMessage`, which leaves out the sender. For blocks and supports it gives the same answer as the search of today.
- A packet (`process_received_packet`): with `RadioPacket::same_message` against the header of the waiting message.
- `sequence()` stays as it is. With an answer for transactions it would switch on (a) and change the form of the `*TM1*` and `*TM2*` lines.

**D2: Random delay on an idle channel.** The module's documentation promises a random delay before each message; the code adds one only when it waits anyway. Nodes that answer the same event at the same moment then collide.
- (a) Always a random delay, up to `tx_maximum_random_delay` (default 200 ms).
- (b) The code stays, the documentation is corrected.

**RATIFIED (a)** — Project Lead, 2027-01-01 → DEC-687.

How it is built: the random part is drawn once per message, not again at each receive state. The message goes out at the end of the required wait, or at once if there is none, plus the random part. A receive state that arrives meanwhile extends the wait as today.

**D3: Listening while the channel is busy.** The packet that keeps the channel busy is mostly lost anyway: its preamble is over when the channel check reports it. But the packets that start during the pause are lost too, for example the next ones of the same block.
- (a) The device receives during the pause, and a received packet goes to the queue as usual.
- (b) The behavior stays and is recorded as a known residual, to be decided with 12.12.

**RATIFIED (a)** — Project Lead, 2027-01-01 → DEC-688. Showing the reception on hardware needs two boards; there is one. That part goes to Story 12.12.

How it is built: in `run` of `rp_lora_sx1262.rs` the plain wait becomes a reception that ends with the pause, after each of the three causes (busy, error, timeout of the channel check). The handling of a received packet moves into one function for both places. After a packet the device listens for the rest of the pause. The pause is not extended: with steady traffic the node would never send. Residual: a packet still arriving when the pause ends is lost; ends with Story 12.12 (DEC-691).

**D4: An end for the requests of missing parts.**
- (a) Only take turns: the message that was requested least often comes first.
- (b) Take turns, and drop a message after three requests without a new fragment. A complete copy can still arrive later.
- (c) Unchanged.

**RATIFIED (b), three requests** — Project Lead, 2027-01-01 → DEC-689. The number three is an estimate, not a measurement; the simulator can refine it.

How it is built: each buffered packet has a counter of one byte; the count of a message is the lowest of its packets.
- A new fragment starts at 0, so it restarts the count without further code.
- Among the messages whose newest fragment is older than the interval, the one with the lowest count is next. A request raises the counter of all its packets, but only if the outgoing queue took it.
- A message with count 3 is dropped at its next turn instead of being requested.
- An incomplete transaction cannot be requested. It is counted and dropped in the same way and does not use up the turn of a block. Today nothing is requested in a round in which a transaction is chosen (from reading, not tested).

**D5: Timing values of 0.** All nine values become chain configuration (identifiers 11 to 19), and none of the checks in the configuration specification §6 refuses a 0. A chain founded with one would restart every node again and again.
- (a) The library takes 0 as "no random part", and the two repeat intervals as at least their smallest value. No panic for any value of the type.
- (b) `initialize` refuses with an error. The node then has no radio.
- (c) The chain configuration refuses 0, like check 22. Protects only that way in.

**RATIFIED (a) and, for identifiers 11 and 18, (c)** — Project Lead, 2027-01-01 → DEC-690. (a) alone corrects a wrong value in silence; (c) tells the founder while it can still be changed, and no live chain exists yet. Both values are repeat intervals of the kind check 22 already covers. For 13, 16 and 19 a 0 has a meaning (no random part, no delay) and stays allowed.

How it is built: one function draws a random number below a limit and answers 0 for the limit 0; it replaces every `%` by a timing value. The echo interval counts as at least 1 minute, the interval for missing parts as at least 1 second (at 0 the receive task would never rest). `moonblokz-configuration`: check 22 also covers identifiers 11 and 18.

**No decision needed.** The refusal of F1 is `Err(MessageError::MessageSizeOverflow)`, as in `support_with`. The three constructors therefore return a `Result`.

## Acceptance Criteria

**AC1: The whole crate is reviewed.**
1. Every file in `src/`, both examples, `Cargo.toml`, `README.md`, `AGENTS.md` and `TODO.md` are read in full. The story file gets a table: file, reviewed at commit, findings.
2. The review asks of each file: panics and endless loops, arithmetic, limits of every buffer, what a cancelled future loses, forged input, agreement with the knowledge base, dead code.
3. Every finding, F1 to F12 and S1 to S12 included, ends as corrected, as dismissed with a reason, or with an owner in `deferred-work.md`.

**AC2: No received packet and no caller's payload can stop the node.**
1. A payload above `RADIO_MAX_MESSAGE_SIZE − 13` B is refused with an error by all three constructors; one of exactly 2015 B is accepted.
2. A test feeds packets of every type with every length from 0 to 215 and with extreme counts and indices through the receive task. No panic, and an intact block sent afterwards is delivered.
3. No timing value panics or keeps a task busy without a rest (D5). The chain configuration refuses 0 for identifiers 11 and 18, in all three schemes.
4. The device task waits in every pass of its loop, also without an initialised device.

**AC3: The faults F2 to F12 are corrected,** F5, F8 and F11 as ratified.
1. Node #0 is registered like any other. An unused place matches no identifier, and `connected_nodes_count` is the only limit.
2. A replaced node leaves no value in row or column.
3. A forged packet count neither destroys nor delays the assembly of an intact message with the same identity.
4. The message a packet belongs to is never evicted for that packet.
5. A request for the whole block, or for other parts, extends a waiting partial reply.

**AC4: The ratified decisions D1 to D4 are built,** each with a test. For D3 the board shows that the device still starts, checks the channel and sends. That it receives during the pause is shown in Story 12.12.

**AC5: Lints and tests in every form the crate is used in.**
1. Clippy with `-D warnings` is clean for echo, simulator, `connection-matrix-logging` and SX1262 on `thumbv6m`. An `allow` stands at the item, with its reason.
2. Unit tests pass with all three profiles for the echo device, and with the simulator device.
3. `check.sh other` runs AC5.1 and AC5.2; the exception of DEC-670 and its comment are removed. The new steps are seen to fail once on a deliberate fault (DEC-679).
4. The crate has `#![forbid(unsafe_code)]`; no Miri gate.

**AC6: What depends on the crate still works.** Both examples and the simulator build, and the simulator's tests pass. One simulator scene runs before and after, with the same seed; delivery, number of packets and relays are compared and every difference is explained by a named correction.

**AC7: The cost is known.** Flash and static RAM of the SX1262 build with `memory-config-medium`, before and after. A new field in a buffered item is named with its bytes.

**AC8: Findings on the interface and on buffer sizes** are recorded here and handed to 12.17, not decided.

**AC9: Knowledge base.** `moonblokz-radio-algorythm.md`, `-implementation.md` and `-concept.md` describe the corrected behavior; the root `AGENTS.md` no longer says that the crate has `unsafe` code.

### Tests and mutants (DEC-592)

| AC | Test | Mutant it has to kill |
|---|---|---|
| 2.1 | 2015 B accepted, 2016 B refused, for each constructor | the limit one byte too high |
| 2.2 | all types, lengths, counts and indices, then an intact block | the check of the index removed |
| 3.1 | node #0 as sender, as neighbour in an `EchoResult`, as sender of a relayed block | the search over the whole list |
| 3.2 | the matrix after a replacement, own row included | the column not cleared |
| F4 | quality 255 from `Echo` and `EchoResult` | the mask removed at one of the two |
| 3.3 | count 12, count 2 and count 200 with the identity of a real block | the count not compared |
| 3.4 | full buffer, next fragment of the oldest message | the exception removed |
| 3.5 | parts, then the whole block; parts, then other parts | the first list kept |
| F10 | count 200 in a message of 15 B; index 11 | the limit taken from the count |
| 2.3 | all nine values at 0 through start, sending, relaying and echo; identifiers 11 and 18 at 0 refused, at 1 accepted, 13, 16 and 19 at 0 accepted | the limit 0 not handled; one identifier left out of check 22 |
| F12 | a node exactly at `poor_limit` | `>` for `>=` |
| 4 (D1) | a second copy updates the waiting transaction and adds none, as a message and as a packet; a copy that leaves nobody to reach removes it; two transactions with one anchor stay apart | the search by `sequence()`; the checksum left out |
| 4 (D2) | idle channel: the time of sending varies with the seed and stays within the maximum | the delay only while waiting |
| 4 (D4) | two incomplete blocks take turns; the third request without an answer is the last, then the fragments are gone; a new fragment restarts the count; an incomplete transaction beside a block does not stop its requests | the highest counter of the message instead of the lowest; the transaction uses up the turn |

The receive task needs an Embassy executor in tests: `embassy_futures::block_on` panics on its timers. `probe_receive_task.py` shows a way that works.

## Tasks / Subtasks

- [x] **T0** Register the ratified decisions (D1 to D5: DEC-686 to DEC-690)
- [x] **T1** Baseline: `check.sh other`, `simulator` and `library`, size of the SX1262 build, one simulator scene with a fixed seed (AC6, AC7)
- [x] **T2** Read every file; confirm or dismiss S1 to S12; complete the tables above (AC1)
  - [x] A new finding that changes the behavior on the air goes to the Project Lead before it is built
- [x] **T3** Lints, tests for every profile and device, `forbid(unsafe_code)`, `check.sh` (AC5). A commit of its own, without a change of behavior
  - [x] The simulator device needs a time driver in tests: `embassy-time` with `std` as a dev-dependency brings a second one for the echo device's users; check with `cargo tree -e features`
- [x] **T4** Refusals and limits: F1, F6, F7, F10, F11 (AC2)
  - [x] Callers of `add_block_with`: `simulation/network.rs` in the simulator, both examples
- [x] **T5** Matrix: F2, F3, F4, and S7, S8 if confirmed (AC3)
- [x] **T6** Wait pool and relaying: F5, F9, F12 (AC3, D1)
- [x] **T7** Missing parts and scheduler: F8, S4 to S6 (D2, D4)
- [x] **T8** Device: S1, S3, D3; run on the board (AC4); entry in `deferred-work.md` for the reception, owner 12.12
- [x] **T9** Repeat the measurements of T1 and compare (AC6, AC7)
- [x] **T10** Knowledge base; search for old wording (DEC-624): "contains `unsafe`", "No clippy for the radio library", "7 lints", "2000 B"; close 593, 625, 1018 and the first half of 1024 in `deferred-work.md` (AC8, AC9)
- [x] **T11** Effect of the decisions (DEC-680), test ledger, `story-12-16-review.gates.log`, code review with three reviewers, review page

## Dev Notes

**Order.** T3 goes first and alone: 30 or more mechanical edits would hide the corrections. Then one commit per fault, test and correction together.

**Not in this story**
- Story 12.17: form of `send_message`, `receive_message` and the processing results; what happens when a queue is full; buffer sizes; the 64 352 B of stack of the receive task (DEC-678); AR-024; the block request with a hash.
- Story 12.6: the build-time check of the message size against `MAX_BLOCK_SIZE`; the seed of the radio (DEC-377); the checksum items of the mempool request; trying the new LoRa driver on a board beyond what D3 needs.
- Story 12.11: the simulator's own lints and its `handle_request_block_part`. The panic there ends with F10.

**For 12.17, from D1 (DEC-686).** Recent-message cache and `CheckIfAlreadyHaveMessage` for transactions of several packets, decided together with AR-024. Until then the radio algorithm document (F5, F6, F10) says that both work for blocks only.

**For 12.17, found while reading.** An echo request or a relayed message is taken out of its place before `try_send`: with a full queue it is lost, and the links have aged for a request that was never sent. A fragment dropped because `tx_packet_queue` is full makes the whole message useless.

**Rules that apply here**
- The packet format stays: no byte on the air changes. If a correction needs one, stop and ask.
- No heap, no unbounded queue, no new state without need (system constraints §0). `RadioMessage` is about 2 KB and travels by value; no further copy on the stack.
- No log line contains the node's own identifier (project context, Log records). The `*TM…*` lines are read by the analyzer and the telemetry tools: do not change their form.
- `CONNECTION_MATRIX_SIZE` is a constant of the crate and also a generic parameter of `RelayManager`; the arrays use both. Tests with a smaller parameter do not test the matrix they seem to.
- The receive future of the SX1262 is dropped whenever something is sent. What a dropped future leaves in the chip belongs to T8.

**Users of the crate:** the simulator and the two examples. The firmware does not link it yet.

**Test board.** There is one. It was erased on 2027-01-01 and holds no firmware. One board can show that the device starts, sends and runs CAD; receiving needs a second sender.

**Knowledge-base scope.** The operating model has no row for 12.16. The three radio documents and the root `AGENTS.md` change; the configuration specification changes in check 22 (D5).

**From the last chores.** In DEC-528 the tests that existed before found only 3 of 21 deliberate faults: run the mutants early. Cargo starts in the crate's folder. No `Cargo.toml` or `.cargo/config.toml` in the root or in `crates/`.

### References

- `_bmad-output/planning-artifacts/epics.md`, Stories 12.16, 12.17, 12.6
- `_bmad-output/implementation-artifacts/deferred-work.md`, 587, 593, 625, 1018, 1024
- `moonblokz-info/moonblokz-radio-algorythm.md` C2, C6, D, E5, F, G, H; `moonblokz-radio-implementation.md`; `moonblokz-configuration-specification.md` §4 (identifiers 11 to 19), §6
- `moonblokz-info/moonblokz-algorithmic-risk-register.md` AR-024
- Decisions DEC-234, 326, 377, 419, 429, 592, 621, 643, 670, 678, 679, 680, 682

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6

### Debug Log References

**Files reviewed (AC1)**, at e028ab5, corrections up to the commit of this record. Each file was asked the questions of AC1.2.

| File | Findings |
|---|---|
| `src/lib.rs` | F11 (one helper), lints, constant tests that failed with two profiles |
| `src/messages/radio_message.rs` | F1, F5, F10 |
| `src/messages/radio_packet.rs` | F6, S8 |
| `src/messages/mod.rs`, `src/node_scope.rs`, `src/radio_devices/mod.rs` | none |
| `src/relay_manager.rs` | F2, F3, F4, F11, S7, S8, S9, S11, N3 |
| `src/wait_pool.rs` | F5, F9, F11, F12, S12, N2 |
| `src/rx_handler.rs` | F6, F7, F8, S10, N1 |
| `src/tx_scheduler.rs` | F11, S4, S5, S6, N2; a unit in the module text (ms, not s) |
| `src/radio_devices/rp_lora_sx1262.rs` | S1, S2, S3, N1 |
| `src/radio_devices/simulator.rs` | none; it kept the packets of the busy pause already, so D3 brings the real device in line with it |
| `src/radio_devices/echo.rs`, `link_quality_calculations.rs` | none |
| both examples, `Cargo.toml`, `README.md`, `AGENTS.md`, `TODO.md` | callers of F1; a test-only time driver; the gate named in `AGENTS.md` |

**Found while building**
- N1: a packet index of 255 overflowed in a log line (`packet_index() + 1`): a panic in a build with overflow checks, a wrong number in a release build. In `rx_handler` and in the `*TM2*` line of the SX1262. Found by the test of AC2.2.
- N2: two log lines subtracted a time that could already have passed; a panic with a delay of 0 and the log level on.
- N3: an `Echo` or `EchoResult` naming its own sender overwrote the diagonal of the matrix.

**How the suspicions ended**

| | Result |
|---|---|
| S1, S3 | confirmed by reading, corrected; the device code has no unit test, the board run shows it still works |
| S2, S4 | confirmed, corrected as ratified (D3, D2) |
| S5, S7, S8, S10 | confirmed by a test, corrected |
| S6 | confirmed by reading; owner 13.3 |
| S9, S11, S12 | confirmed by reading; owner 12.17 |

**Measurements (AC6, AC7)**

Embedded example, SX1262, `memory-config-medium`, release: flash 95 752 → 95 792 B (+40), static RAM 73 972 → 74 092 B (+120). New fields: the request counter, one byte in each buffered fragment; the set of requestors, 16 bytes and a flag in each waiting message instead of 8 bytes.

Scene `100_random_nodes`, three blocks of 2000 B, ten times real speed. The simulator has no start without its window and no fixed seed for the radio channel (the nodes' seeds are their identifiers), so a throwaway start was added to a copy (`story-12-16-after/headless.py`) and the runs were repeated instead. Smallest and largest value, and the mean; single runs in `story-12-16-after/runs.txt`, "before" first.

| | before (12 runs) | after (12 runs) |
|---|---|---|
| block 1: nodes reached, of 99 | 99 to 99, mean 99 | 99 to 99, mean 99 |
| block 2: nodes reached, of 99 | 99 to 99, mean 99 | 99 to 99, mean 99 |
| block 3: nodes reached, of 99 | 96 to 99, mean 98 | 96 to 99, mean 97 |
| block 1: seconds until half of the nodes have it | 11 to 27, mean 18 | 12 to 92, mean 25 |
| block 2: seconds until half of the nodes have it | 10 to 36, mean 19 | 11 to 29, mean 19 |
| block 3: seconds until half of the nodes have it | 19 to 36, mean 26 | 15 to 31, mean 24 |
| block packets sent | 1118 to 1399, mean 1251 | 980 to 1193, mean 1084 |
| requests for missing parts | 0 to 12, mean 4 | 3 to 11, mean 5 |
| collisions, all traffic | 2157 to 2836, mean 2459 | 932 to 1586, mean 1238 |
| of these before the first block | 696 to 1078, mean 875 | 116 to 196, mean 154 |

Fewer collisions come from D2: echo answers are planned in whole seconds, so several nodes used to start at the same moment. How much each correction contributes to the number of packets was not measured; that part of AC6 is not met. In one of the 12 new runs the first block needed 92 s to reach half of the nodes (highest value before: 27 s). The cause is not known.

**Board run (AC4)**, RP2040 with SX1262, final code: the device starts, checks the channel before each packet (10 of 10 clear) and sends a block of 2013 B in 10 packets, each 350 ms on the air at SF7 and 125 kHz. Echo request and echo result went out. No error, no restart. Receiving was not shown.

**Gates:** `story-12-16-review.gates.log`, every group of `check.sh`. The new steps of `other` seen to fail on a needless `return` in the SX1262 device.

**Test ledger (DEC-402, DEC-592):** `story-12-16-after/mutants.log` names for each deliberate fault the tests that find it; 48 in the library, all found, and 2 in the configuration. Every fault named in the table of the criteria is among them. Without a deliberate fault: AC2.4 (device loop, no unit test reaches it).

**Effect of the decisions (DEC-680).** Cases that the text of a decision or criterion does not name; each is on the review page.

| | Case |
|---|---|
| D1 | each heard copy of a transaction draws the time of its relay again, as with blocks |
| D2 | the end of a reception does not restart the random delay; a reply without packets costs no pause |
| D3 | the pause (300 to 499 ms) is mostly too short for a full packet (350 ms). Decided by the Project Lead: a packet that has begun is received to its end, built in Story 12.12 (DEC-691) |
| D4 | all exhausted blocks go at the next check, not each at its own turn |
| AC3.5 | a reply keeps every node that asked, and stays for them when it is no longer worth relaying to everyone |
| AC3.5 | some parts of a block do not answer a request for all of it |
| none | an accepted message clears its remaining fragments; a neighbour that has not reported our link counts with the quality measured here |

**Code review (2027-01-01):** three independent reviewers. Findings and what became of each are in the table "Code review findings" of the review page.

### Completion Notes List

- Story context created 2027-01-01 (create-story).
- F1 to F12 are corrected, each with a test; D1 to D5 are built.
- Differs from the plan: the corrections are in one commit, not one per fault. They meet in the same functions of `rx_handler` and `wait_pool`.
- F9: a waiting reply keeps the set of nodes that asked for it. A first version turned it into a message for everyone; the review showed that both requestors could then be lost.
- F6: fragments with a forged count go when the application reports the block as new, not earlier: a checksum can be forged.
- Removed: `a_support_matches_nothing_without_the_full_message`. The search now takes the comparison itself, so the case can no longer be written.
- Not built: reception on hardware (Story 12.12); forged blocks that do not exist still take turns in the requests (Story 12.17). Both in `deferred-work.md`.

### File List

- `crates/moonblokz-radio-lib/`: `Cargo.toml`, `AGENTS.md`, `src/lib.rs`, `src/messages/radio_message.rs`, `src/messages/radio_packet.rs`, `src/relay_manager.rs`, `src/rx_handler.rs`, `src/tx_scheduler.rs`, `src/wait_pool.rs`, `src/test_support.rs` (new), `src/radio_devices/rp_lora_sx1262.rs`, `src/radio_devices/simulator.rs`, both examples' `src/main.rs`
- `crates/moonblokz-configuration/src/lib.rs`, `src/tests.rs`
- `tools/moonblokz-radio-simulator/src/simulation/network.rs`
- `crates/moonblokz-radio-lib/README.md`, `.github/copilot-instructions.md`
- `check.sh`, `AGENTS.md`
- `moonblokz-info/`: `moonblokz-radio-algorythm.md`, `-implementation.md`, `-concept.md`, `moonblokz-configuration-specification.md`, `moonblokz-decision-register.md`
- `_bmad-output/`: this file, `sprint-status.yaml`, `deferred-work.md`, `epics.md`, `chore-dec-321.md`, `reviews/story-12-16-create/`, `reviews/story-12-16-after/`, `reviews/story-12-16-review.{html,gen.py,gates.log}`

### Change Log

- 2027-01-01: dev-story: corrections, tests, gates, knowledge base.
- 2027-01-01: three reviewers, corrections, board run, all gates, review page. Status: review.
- 2027-01-01: the Project Lead read the review page and accepted every item of "Algorithmic changes nobody decided" as built. Status: done.
