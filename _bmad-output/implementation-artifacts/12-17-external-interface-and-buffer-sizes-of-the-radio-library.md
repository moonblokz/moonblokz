# Story 12.17: External Interface and Buffer Sizes of the Radio Library

Status: done

> D1 to D12 are ratified (DEC-699 to DEC-711), Project Lead, 2027-01-01 and 2027-01-02; DEC-712 to DEC-716 followed from the finished program and its review. Next free: DEC-717, O-065.

## Story

As the developer who connects the blockchain to the radio (Story 12.6),
I want a settled interface and buffers that are as small as the traffic allows,
so that the radio fits on the node beside the blockchain and leaves room for the user's own code.

Baseline: `main` 4208f6b. Sources: DEC-643, DEC-678, DEC-681, DEC-686. After 12.18, before 12.6.

## What Is Known

Measured 2027-01-01 with the simulator of Story 12.18 in a throwaway copy; scripts, results and limits are in `_bmad-output/reviews/story-12-17-create/`.

### What the buffers cost (RP2040 target, bytes)

Sizes of the types, read from a build for `thumbv6m-none-eabi`. `RadioMessage` has 2 044 B, `RadioPacket` 220 B.

| | small | medium | large | D2 (b), calculated |
|---|---|---|---|---|
| outgoing queue | 4 120 | 6 164 | 16 384 | 4 120 |
| incoming queue | 4 120 | 6 164 | 20 472 | 4 120 |
| processing results | 4 136 | 10 292 | 20 552 | 4 136 |
| packets to send | 3 552 | 7 072 | 14 112 | 472 |
| received packets, receive states | 572 | 796 | 1 244 | 796 |
| relay manager with wait pool and matrix | 10 696 | 22 264 | 54 248 | about 11 720 |
| fragments | 4 800 | 7 200 | 12 000 | 7 200 |
| **together** | **31 996** | **59 952** | **139 012** | **about 32 560** |

D2 (b) saves about 27 390 B against medium; a linked build has 27 360 B less static RAM. The ratified D2 (c) has one more outgoing and one more incoming place: about 36 640 B together, 23 300 B less than medium. The goal of DEC-678 is about 28 KB; the rest comes from the stack (D10).

### Static memory and stack

Static is everything that lasts: the queues (30 488 B with medium), the state of the receive task (29 976 B, with the relay manager and the fragments in it), of the send task (2 296 B) and of the SX1262 task (1 544 B); together 64 304 B. The stack is work space. All tasks of Core 1 share it, so the deepest one counts, not the sum.

Linked builds of the whole node, `schnorr` with records, 2027-01-01 (`stack/` beside the other measurements). Worst case in bytes, from the disassembly, the logger included:

| Variant | receive task | send task | task of the application (throwaway) | flash |
|---|---|---|---|---|
| today: everything with `opt-level = "z"` | **66 440** | 11 392 | 15 288 | 313 132 |
| relay manager in place, with `unsafe` (patch of Story 11.8) | 33 592 | 11 392 | 15 288 | 313 260 |
| relay manager from a `const` value, filled in its place, no `unsafe` | 33 592 | 11 392 | 15 288 | 335 404 |
| the same, and each branch of the loop a function of its own | 27 888 | 11 392 | 15 288 | 335 040 |
| only the radio library with `opt-level = "s"` | 26 448 | 9 320 | 15 240 | 319 596 |
| only the radio library with `opt-level = 1` | 26 984 | 7 232 | 15 544 | 337 076 |
| **only the radio library with `opt-level = 2`** | **16 648** | **9 080** | **13 208** | **338 628** |
| only the radio library with `opt-level = 3` | 16 688 | 9 088 | 13 208 | 344 036 |
| `3`, `const` value and separate functions | 18 648 | 9 088 | 13 208 | 367 972 |

- **The optimisation level matters more than the code.** At `z` the compiler keeps copies of whole messages and of the relay manager; at `2` most of them disappear. The two changes to the code bring nothing on top of that.
- **The copy of the relay manager is made once, at the start, but its room is taken on every run**, because it belongs to the same function.
- **The buffer sizes hardly change the stack** at this level (16 640 B with D2 and `3`).
- **The next one is the application.** Its throwaway task needs 13 208 B. Bringing the receive task below that frees nothing unless Story 12.6 keeps its own task small.
- **The number in DEC-678 and in `footprint.py` is out of date:** 26 504 B for the task built in place is 33 592 B today.
- **`stack_depth.py` loses the logger at these levels**, because the library then calls it through a register. Without the correction used here it reports 14 176 instead of 16 688 B at `3`.

### What small buffers do to the network

60 seeds, 100 nodes, the application busy for 250 ms with each new block or support (236 ms is a `schnorr` check). "All" counts the blocks that reached all nodes within the time measured.

| | One block: all, median s to all | Five blocks at once: all of 300, s | Support round: supports received, s to all |
|---|---|---|---|
| large | 60/60, 103.7 | 288, 149.8 | 3 847, 144.9 |
| medium | 60/60, 100.9 | 276, 159.2 | 3 614, 156.9 |
| small (matrix 10) | 60/60, 79.7 | 251, 132.0 | 3 372, 174.0 |
| small, matrix 30 | 60/60, 105.3 | 232, 160.1 | 3 472, 175.9 |
| sizes of D2 (b) and rule D3 | 60/60, 102.6 | 273, 150.8 | 3 416, 141.4 |
| **the same and D4 with 30 s** | **60/60, 47.6** | **300, 105.2** | **3 378, 127.2** |

- **The matrix of 10 costs airtime.** One block takes 588 block packets instead of 407, and there are 1 846 collisions instead of 1 092.
- **Twenty fragment places are too few** for several blocks at once: about 18 packets per run are lost; with 30 it is 0.6.
- **The queue of packets to send is not needed at its size.** With 2 places and a scheduler that waits, results stay within the scatter.
- **More places bring little.** A third incoming place: +0.4 % supports. Wait pool 7 or 10 instead of 5: none. A third outgoing place: +5 % supports, for 2 044 B.
- **Price of D2 (b):** in a support round about 6.5 % fewer supports arrive than with medium. All blocks still reach all nodes.
- **Labyrinth** (300 nodes, one block, 60 seeds): medium 58/60 and 201.5 s, D2 to D4 60/60 and 180.9 s.

**With BLS buffers do not help.** If each new block and support occupies the application for 14 s, a support round stops working with every size: even large reaches all nodes in 1 of 60 runs. 40 supports are then over nine minutes of computing. This belongs to Stories 12.6 and 12.11, not to the size of a queue.

### When a node asks for missing packets

| | One block, 100 seeds: median s to all, slowest to half | Five blocks, 40 seeds: all of 200, s to all, part requests, collisions |
|---|---|---|
| today: fixed grid of 60 s | 100.0, 108 | 183, 149.1, 21, 8 340 |
| by age, 60 s | 73.1, 87 | 200, 119.1, 23, 8 641 |
| **by age, 30 s** | **47.4, 57** | **200, 103.2, 39, 9 797** |
| by age, 15 s | 41.2, 53 | 200, 103.8, 101, 12 243 |
| by age, 10 s | 39.9, 39 | 200, 119.2, 227, 17 004 |
| by age, 5 s | 38.2, 39 | **139**, 165.0, 797, 27 342 |

Below 30 s the requests become a load of their own when several blocks are under way.

That scene waits 5 s between messages and 1 s per relay position; the defaults (ID 15 and 16) are 20 s and 10 s. First measurements with the defaults (`missing-packets-2.txt`, `-3`, `defaults.txt`, `reserve.txt`) began 280 s after the start, while the first echo messages were still being sent with 20 s between them. They show a network under that load, not the normal case; the measurements for D11 begin after 15 minutes or an hour.

### What the code does today

- **Messages are taken out before there is room for them.** `rx_handler` calls `process_timed_tasks` and only then `try_send`. With `small` and matrix 30 a support round loses 236 supports and 10 blocks per run this way; with rule D3 it is 4 supports, and the wait pool loses 10.
- **A caller loses its message when a queue is full.** `send_message` and `report_message_processing_status` take it by value and return only `ChannelFull`.
- **A question can cost a message.** `CheckIfAlreadyHaveMessage` shares the incoming queue. A lost question costs only reception; a lost message is a whole block.
- **The relay manager is built on the stack** (`RelayManager::with`, `WaitPool::with`) and copied. Core 1 has 8 192 B of stack today.
- **A block request of more than 12 bytes is misread.** `payload_checksum` of `RadioPacket` lists `RequestFullBlock` and reads bytes 9 to 12. Today the message has 9 bytes, so it returns `None`. With a hash in it, its first four bytes would count as a checksum. To check in `RadioMessage` too.

### Outside inputs (DEC-621)

| Input | What a sender achieves | Dealt with |
|---|---|---|
| A forged block with the sequence and CRC32C of a real one (AR-024) | the node drops the packets of the real block | D6 |
| A block request for a block that nobody has | nodes look it up and relay it, again each time they hear it: it went round for ever | each node relays it once in 90 s (DEC-715) |
| Many first packets of blocks that do not exist | questions fill the incoming queue | AC3.3 |
| Forged fragments | take places and turns in the requests | residual as before (deferred work, 1277 and 1278); D4 makes the turns shorter |

## Decisions

**D1: How a message travels.**
- (a) The three calls stay and messages go by value, in short queues.
- (b) Processing results without the message. Saves next to nothing by itself: three results (requested block, requested parts, reply transaction) bring a message the radio does not have, so the places keep their size. For the others the radio would have to keep the message until the answer comes.
- (c) Wait pool and results hold only the identity; the radio fetches the bytes when it sends. Would save about 14 KB more. The radio on Core 1 would wait for Core 0, which is busy for 236 ms with a check and for about 14 s with BLS.
- (d) One shared store of messages with handles. Saves copies, but needs its own rules for who frees a place.

**RATIFIED (a)** — Project Lead, 2027-01-01 → DEC-699. With D2 and D10 the goals of DEC-678 are reached without it, and (c) and (d) bring new ways to fail between two cores. Accepted cost: 12.6 builds on this interface, so a later change costs work there too. (b) to (d) are not measured; (c) is the way out if the room runs short with BLS.

**D2: Sizes of `memory-config-medium`.**
- (a) As today.
- (b) Outgoing 2, incoming 2, results 2, wait pool 5, fragments 30, packets to send 2, received packets 3, matrix 30: 27 390 B less.
- (c) As (b) with 3 outgoing and 3 incoming places: about 23 300 B less.
- (d) `memory-config-small` as it is: slightly smaller than (b), but with the matrix of 10 and 20 fragments.

**RATIFIED (c)** — Project Lead, 2027-01-01 → DEC-700. The third outgoing place brings the supports back to the level of today's medium (90 % of all arrive within 300 s, 85 % with two; `outgoing.txt`). The third incoming place covers an application that is busy for longer than one check: at 1 s a support round loses 267 instead of 794 copies of supports (`incoming.txt`). Five incoming places change no result up to 3 s. `small` and `large` stay. With BLS more places help the blocks, not the support round; that is looked at again in 12.6 and 12.11.

**D3: A full queue.**
- (a) As today: the message is lost, with a line in the log.
- (b) Nothing is taken out before there is room. A due relay or echo request stays in its place; the scheduler waits for room for the next packet; a question is only asked if a place for a message stays free; the two calls of the application give the message back with the error.

- (c) As (b), and a complete message of several packets stays among the fragments while the incoming queue is full. It is handed over as soon as there is a place. Nobody asks for its packets meanwhile.

**RATIFIED (c)** — Project Lead, 2027-01-02 → DEC-701. No further memory. Measured with the sizes of D2, 30 seeds (`full-incoming.txt`):

| Application busy for | Load | (b) without the rule for questions: blocks at all nodes, copies of blocks lost | with it | (c) |
|---|---|---|---|---|
| 1 s | support round | 30/30, 0.3 | 30/30, 0.3 | 30/30, 0 |
| 3 s | support round | 29/30, 13.2 | 30/30, 12.4 | 30/30, 0 |
| 14 s | five blocks | 148/150, 73 | 149/150, 36 | 149/150, 0 |
| 14 s | support round | 0/30, 133 | 0/30, 126 | **22/30**, 0 |

In the last row a block reaches 99 nodes on average instead of 78. Supports have one packet and never lie among the fragments: they are still lost when the queue is full (about 6 600 copies per run in that row). Price: a waiting block holds up to 11 of the 30 places.

**Addition to D3: one outgoing place stays free for the application. RATIFIED** — Project Lead, 2027-01-02 → DEC-702. Relays and echo messages are taken out only while two places are free. Found on 2027-01-02 with the default timings, while the echo messages of the start were still being sent (`defaults.txt`, `reserve.txt`): as ratified, waiting messages fill every place at once, and a new block of the application finds none. Of five blocks at once about a third never left its sender (64.5 nodes reached on average, 99.8 with today's medium). With the free place it is 99.7, and in the support round of the faster scene 97 % of the supports arrive instead of 92 %. Price: more relays are pushed out of the wait pool (61 instead of 16 supports per run in the round with the defaults). The delays of D11 shorten that phase; the rule is still needed whenever more waits than the radio can send.

**D4: Missing packets.**
- (a) As today, 60 to 120 s.
- (b) By the age of the newest packet of each message, and after each request again after the same time; default of `retry_interval_for_missing_packets` (ID 18) 30 instead of 60 s. Still at most three requests.
- (c) The same rule, the default stays 60 s.
- (d) The same rule, default 45 s.

**RATIFIED (d)** — Project Lead, 2027-01-02 → DEC-703, together with D11. With the delays of D11, 40 seeds (`delays-combined.txt`; five blocks at once):

| | 250 kHz: all of 200, s to all, part requests | 125 kHz: the same |
|---|---|---|
| 15 s | 200, 105, 115 | 200, 214, 329 |
| 30 s | 200, 108, 40 | 200, 177, 102 |
| **45 s** | **200, 110, 29** | **200, 179, 64** |
| 60 s | 198, 120, 22 | 199, 183, 47 |
| 90 s | 194, 153, 15 | 197, 195, 35 |

45 s is as fast as 30 s with fewer requests at both bandwidths. Until 2027-01-02 this story recommended (b), then (c), on measurements that did not fit the defaults.

**D5: The block request.**
- (a) Only the sequence, as today. A peer on another branch answers with its own block at that height.
- (b) Sequence and the 32 B hash: 41 B instead of 9 B, still one packet. Two requests are the same only if both agree. A block that waits for relaying still answers a heard request by its sequence alone; if it was the wrong one, the blockchain asks again after its interval. (Corrected during the implementation: this said that a heard block ends a waiting request. The code never did that, and it was not added.)
- (c) As (b), but the radio also computes the hash of a heard block before it ends the request. Needs SHA-256 in the library.

**RATIFIED (b)** — Project Lead, 2027-01-02 → DEC-706. It changes the packet format on the air.

**D6: The forgeable identity of a block (AR-024).**
- (a) Accept it.
- (b) The application answers "already have" only for a block whose signatures it has accepted, and says with `NewBlockAdded` whether they are. Only such a block enters the cache of recent messages. A forged side block then no longer hides the real one. Price: packets of a block not yet checked are received again.
- (c) Part of a hash instead of CRC32C. Changes the format, and four bytes can still be found by trying.

**RATIFIED (b)** — Project Lead, 2027-01-02 → DEC-707. What remains: fragments of both blocks mix in the fragment buffer, and a waiting forged relay stands for the real one in the wait pool. Both end with the message concerned; AR-024 is rewritten to this residual.

**D7: Cache and question for transactions of several packets (DEC-686).** (a) blocks only, as today; (b) transactions too. **RATIFIED (a)** — Project Lead, 2027-01-02 → DEC-708. (b) saves no airtime beyond the wait pool and brings them the identity of AR-024.

**D8: A heard copy moves a waiting relay (1282).** (a) always, as today; (b) only if it reached a further node. **RATIFIED (a)** — Project Lead, 2027-01-02 → DEC-709. With the delays of D11 at 125 kHz (`redraw-2.txt`) both are equally fast: one block 92 against 91 s to all, five blocks 175 against 180 s, support round 191 against 199 s, labyrinth 355 against 356 s. (b) sends 3 to 7 % more block packets and has 4 to 25 % more collisions. With the delays of the scenes (b) was also slower in the labyrinth (217.8 against 193.4 s, 23 % more block packets; `redraw.txt`).

**D9: What Story 12.8 needs from the radio.** The matrix belongs to the receive task on Core 1.
- (a) Shared memory behind a lock.
- (b) A request and an answer over the two existing queues: node identifiers with both link qualities, at most 29 neighbours with `medium`, far below the size of a message.

- (c) Not at all (proposed by the Project Lead, 2027-01-02). The vote target follows from who delivered the most correct messages, not from the links. Each message already carries the node it was heard from (`sender_node_id`; with packets from several nodes, the sender of the last one), so the radio's interface needs nothing new. A crate of its own on Core 0 counts and chooses, in two phases: it names the first node of its list, and removes that node once the transaction is in.

**RATIFIED (c)** — Project Lead, 2027-01-02 → DEC-710. It needs no traffic between the cores, rewards useful work instead of a good link, and matches the blockchain algorithm document ("directly observed valid messages"). For Story 12.8, whose criteria were rewritten with this decision (`epics.md`):
- Only a message the blockchain accepts as new counts, once, for the node that delivered it. Copies and rejected messages do not.
- A node that was named stays reserved until the transaction is accepted or refused; otherwise two transactions in a row name the same one. "In" is the moment of DEC-620 (`Created`, `Held(Waiting)`).
- Only valid targets: registered, not the node itself. Without an observation the fallback has to be decided.
- A fixed table for the neighbours (30 entries, about 240 B).
- To check on the vote model and in the simulator: nodes at the edge deliver little and get few votes; the sender in a packet is not signed, so it can be forged (the matrix has the same weakness).

**D10: The stack of the receive task.**
- (a) The firmware builds the radio library with `opt-level = 2`, the rest stays at `z`: 16 648 B, about 25 KB more flash. One entry in the `Cargo.toml` of the firmware, no change of the library. It relies on the compiler: a new version can bring the copies back, so the footprint gate has to measure it. Another firmware that uses the library needs the same entry.
- (b) Change the code, stay at `z`: `const` value and separate functions, 27 888 B, about 22 KB more flash. Better protected against the compiler, but 11 KB more stack.
- (c) Both: 2 KB more stack than `opt-level` alone (measured at `3`), and more flash.

**RATIFIED (a)** — Project Lead, 2027-01-02 → DEC-711. With the reserve of 25 % Core 1 then needs about 20 800 B, where `footprint.py` counts 33 130 B today: about 12 300 B less. (b) is the way back if a compiler breaks (a).

**D11: The delays of the radio.** Asked for by the Project Lead, 2027-01-02. They are values of the chain configuration (ID 11 to 19), so every node of a chain uses the same.

Airtime of a full packet (215 B, coding rate 4/5, calculated; 350 ms measured on the board at SF7, 125 kHz): SF7 250 kHz 169 ms, SF7 125 kHz 338 ms, SF8 125 kHz 605 ms, SF9 125 kHz 1 066 ms. A block has 11 packets. The simulator's scenes use 250 kHz, the example for the board 125 kHz; the configuration does not name the bandwidth.

| ID | Delay | Today | SF7, 125 kHz | SF7, 250 kHz | Rule for other settings |
|---|---|---|---|---|---|
| 14 | between packets | 200 ms | **400** | 200 | 1.2 × airtime of a full packet |
| 15 | between messages | 20 s | **5** | 5 | about one block |
| 16 | per relay position | 10 s | **5** | 3 | 1.1 to 1.4 × duration of a block |
| 18 | until missing packets are asked for | 60 s | **45** | 45 | about ten blocks |
| 19 | random part per message | 200 ms | 200 | 200 | no effect from 50 to 1 000 ms |
| code, new | first echo request after the start | as ID 11: 0 to 24 h | **0 to 60 s** | 0 to 60 s | random, for nodes that start together after a power cut |
| 11 | echo request, minimum, from the second on | 1 440 min | 1 440 | 1 440 | the links of a static network change slowly |
| 12 | echo, target per message | 100 s | 100 | 100 | not measured on its own |
| 13 | echo gathering | 10 min | 10 | 10 | answers are spread over its first half: at least 30 neighbours × ID 15 |
| code | pause after a busy channel | 300 to 499 ms | the same | the same | little effect from 50 to 900 ms |
| code | limit for a channel check | 1 000 ms | the same | the same | protects against a fault of the chip |

Measured (`delays*.txt`; 20 to 40 seeds):
- **The first echo request needs its own delay** (asked by the Project Lead, 2027-01-02; until then this story recommended 10 minutes for ID 11). Today it comes 0 to 24 hours after the start, and a node relays only over links it has measured. The normal case is a network whose nodes join one after the other. One exchange teaches both sides: the new node asks, the neighbours answer, and its result tells them both directions of each link. So it is enough that each new node asks once, early (`echo-start.txt`, 125 kHz, 100 nodes joining within 6 hours, a block 15 minutes after the last):

| | Nodes reached | s to all | Block packets | Echo packets until then |
|---|---|---|---|---|
| today | 25 | - | - | 143 |
| ID 11 at 10 minutes | 100 | 80 | 411 | 2 717 |
| **first request within 60 s, then daily** | **100** | **73** | **505** | **901** |
| the same with three early requests | 100 | 79 | 486 | 2 383 |

  The same holds when they join within a day, in the labyrinth (300 of 300 nodes) and when all start together. The price: a node that came late does not know the links between its neighbours until their next daily request, so the first day needs about a fifth more block packets than ID 11 at 10 minutes. A day later it is 376 against 351.
- **20 s between messages is too long for a support round.** All nodes get the block in 15 of 40 runs (250 kHz) or 7 (125 kHz), and 70 % of the supports arrive. With 5 s it is 40 of 40 and 97 %. 2 s is a little faster still, with about a fifth more collisions.
- **The pause between packets counts from handing over, not from the end.** At 125 kHz a packet takes longer than today's 200 ms: the packets follow each other without a gap, and other nodes believe the message ends earlier than it does.
- **A short relay step is fast, a long one saves airtime:** at 250 kHz 1 s needs 397 packets for a block, 3 s 334, 10 s 304.

The proposal for 125 kHz against today's delays, both with the links known (`delays-proposal.txt`, measured with ID 11 at 10 minutes in both):

| | One block, s to all | Five blocks, s to all | Support round: all of 40, supports | Labyrinth, s to all |
|---|---|---|---|---|
| 125 kHz, today | 127 | 234 | 7, 2 661 | 546 |
| 125 kHz, proposal | 89 | 182 | 40, 3 844 | 333 |
| 250 kHz, today | 108 | 165 | 15, 2 734 | 380 |
| 250 kHz, proposal for 125 kHz | 89 | 148 | 40, 3 846 | 350 |
| 250 kHz, its own values | 66 | 115 | 40, 3 848 | 201 |

- (a) Today's values.
- (b) The defaults of the column for 125 kHz; the rules in the configuration specification for other settings. They also work at 250 kHz, only slower.
- (c) The defaults of the column for 250 kHz.

**RATIFIED (b)**, with the first echo request on its own delay — Project Lead, 2027-01-02 → DEC-704. Price: more collisions, because more is sent in less time: for one block 1.3 times (125 kHz) and 2.1 times (250 kHz) as many, in a support round 3.3 and 3.7 times. Not covered: the legal limit of airtime (duty cycle, OG-001). A pause between messages does not ensure it; that needs a budget per hour (13.3). The simulator does not know the 350 ms of the board or other radio networks; two boards are in 12.12.

**D12: The default bandwidth.** Asked by the Project Lead, 2027-01-02. The example for the board uses SF7 at 125 kHz, the simulator's scenes SF7 at 250 kHz; nothing names a default.

Half the bandwidth means twice the airtime (full packet 338 instead of 169 ms) and about 3 dB more sensitivity, which is about 28 % more distance at the scenes' path loss exponent of 2.8. The simulator has a fixed noise floor and does not know the 3 dB; here 125 kHz got a noise floor 3 dB lower. Each bandwidth with its own delays from D11, 12 seeds, the same 100 nodes with the path loss of longer distances (`bandwidth.txt`):

| Distances | 125 kHz: nodes reached, s to all | 250 kHz: nodes reached, s to all |
|---|---|---|
| as in the scene | 100, 63 | 100, 64 |
| 1.25 times | 100, 75 | 100, 103 |
| 1.5 times | 100, 107 | 99.8, 409 |
| 1.75 times | 100, 225 | 8, - |
| 2 times | 62, - | 5, - |

Support round: 149 against 135 s in the scene as it is; at 1.5 times the distances all nodes in 12 of 12 runs against 8 of 12.

- (a) **125 kHz.**
- (b) 250 kHz.

**RATIFIED (a)** — Project Lead, 2027-01-02 → DEC-705. In a dense network both are equally fast, because 125 kHz needs fewer hops; in a sparse one 125 kHz still works where 250 kHz falls apart. Price: more airtime. The blocks of a support round cost a node 1.4 s on average against 0.9 s, supports not counted. Where the legal limit of airtime turns out to be the bottleneck (13.3), a dense network can change to 250 kHz with the column for it in D11. All nodes of a network need the same bandwidth. The measurements at 125 kHz in D4 and D11 were made without the 3 dB, so they show 125 kHz worse than it is. The band and its rules are open (OG-001): in the USA a single fixed channel of 125 or 250 kHz does not meet the 500 kHz that 47 CFR 15.247 asks of digital modulation, so this choice does not settle that.

**Small points, recommended without a change** (deferred work 1273 to 1275): `EchoResult` holds 35 neighbours, `medium` knows at most 29; a targeted reply to a node not yet measured is asked for again; the minimum of the echo interval stays an average. None of the three was measured on its own.

### Sizes of the finished program

Read from the linked builds of 2027-01-02 (`schnorr`, with records), in bytes.

| | small | medium | large |
|---|---|---|---|
| outgoing, incoming queue | 4 120 each | 6 164 each | 16 384, 20 472 |
| processing results | 4 136 | 4 136 | 20 552 |
| packets to send | 3 552 | 472 | 14 112 |
| received packets | 480 | 704 | 1 152 |
| state of the receive task: relay manager, wait pool, matrix, fragments | 15 856 | 19 464 | 66 928 |
| state of the send task and of the SX1262 task | 4 048 | 4 048 | 4 048 |
| **together** | **36 312** | **41 152** | **143 648** |

Read before the review; its corrections and DEC-715 added 216 B to the state of the receive task with `medium`, so together 41 368 B. With `medium` before: 64 304 B. The stack needs 16 680 B for the receive task, 9 096 for the send task and 4 880 for the SX1262 task.

## Acceptance Criteria

Checked against the ratified decisions on 2027-01-02.

**AC1: Stack.**
1. The firmware builds the radio library as ratified in D10. In a linked build for the node no task of the library needs more than 17 000 B, the logger included.
2. `stack_depth.py` follows the logger in the radio library at this level too; seen to fail without the correction (DEC-679).
3. The footprint gate fails if the stack of the radio grows beyond what is counted.
4. The library stays without `unsafe`. Its `README.md` names the setting for other firmware.

**AC2: Sizes.**
1. `memory-config-medium` as in D2. The sum of the buffers, read from the build, is in this file.
2. `small` and `large` keep their values, and all three build for the node.

**AC3: Full queues.**
1. A due relay, echo request or request for missing packets is not lost because the outgoing queue is full, and no link ages for a request that was not sent.
2. No packet of a message is left out because the device is behind. The pause between packets stays.
3. A question is asked only if a place for a message stays free afterwards.
4. `send_message` and `report_message_processing_status` return the message when the queue is full.
5. Waiting for room neither blocks reception nor keeps a task running in a loop.
6. A complete message of several packets is not lost because the incoming queue is full (D3 (c)). It waits among the fragments, is handed over once, and no request for its packets is sent.

**AC4: Missing packets.** A message is asked for once its newest packet is as old as the interval, at most 1 s late; then again after the interval; at most three times. The default is that of D11. A 0 still counts as 1 s (DEC-690).

**AC5: Block request.** Carries sequence and hash, 41 B. Two requests for one sequence with different hashes both wait. A request is never read as having a checksum. A request of any other length is refused. `RequestedBlockNotFound` carries both values.

**AC6: AR-024.** A block that is not accepted does not enter the cache, and the packets of a second block with the same sequence and checksum still reach the application. The interface says what the application has to answer. The getter in the blockchain and its use belong to 12.6.

**AC7: Shown in the simulator.** The finished program with `medium` against `main`, same seeds, at least 60 each: one block, five blocks and a support round with 100 nodes, one block in the labyrinth; the first three also with the default timings of the configuration. Blocks reach all nodes at least as often as before. Losses per buffer are listed. What differs from the tables above is explained. The simulator can be built with `medium`.

**AC8: Budget.** `footprint.py`: both radio rows from a new linked build, under all three schemes, the outdated 26 504 B and the note of DEC-681 removed. The flash still fits with the BLS schemes. With the new margins `MAX_NODES` of `bls-min-pk` (500) is put to the Project Lead again (DEC-678).

**AC10: Delays.** The defaults of ID 14, 15, 16 and 18 and the delay of the first echo request as ratified in D11, in the configuration crate, its specification and its tests; the rules for other radio settings in the specification. In the simulator a block reaches every node 15 minutes after the last node has joined, for nodes that join one after the other and for nodes that start together. A test shows that only the first request is early.

**AC11: Bandwidth.** The configuration specification names the default bandwidth ratified in D12. The simulator has a copy of `100_random_nodes` with that bandwidth and a matching noise floor; the existing scenes stay as they are, so that older results can still be compared.

**AC9: Knowledge base.** The places listed in the Dev Notes, in the same pull request.

### Tests and mutants (DEC-592)

| AC | Test | Mutant it has to kill |
|---|---|---|
| 3.1 | outgoing queue full, a relay is due; then one place | taken out before the check; the time drawn again |
| 3.1 | echo request due with a full queue: links unchanged | aged before the check |
| 3.2 | a message of 11 packets, a device that takes one per second | `try_send` without waiting |
| 3.3 | one place free: no question, the block arrives | `>= 1` for `> 1` |
| 3.4 | full queue: the same message comes back | an empty message returned |
| 3.6 | incoming queue full, a block becomes complete; then one place; its last packet heard again; the interval of D4 passes | fragments removed before the hand-over; handed over twice; a request for a complete message |
| 3.5 | packets arrive while the outgoing queue stays full | waiting inside the receive loop |
| 4 | newest packet just below, at and just above the interval; a later packet; the fourth request | the fixed grid; age of the first packet; no limit |
| 5 | same sequence, two hashes; lengths 9, 40, 41, 42; no checksum read | comparison by sequence; `RequestFullBlock` left in `payload_checksum` |
| 6 | forged block first, then the real one | the flag ignored; the cache filled in any case |

## Tasks / Subtasks

- [x] **T0** Ratification of D1 to D12, rows in the decision register; criteria adapted; O-015, DEC-530 and the two places of the blockchain architecture that expect a getter of the radio library (crate list, §13 task 7) follow DEC-710
- [x] **T1** Stack (AC1). First, a commit of its own: the optimisation level, then `stack_depth.py`, then a linked build. Only if 17 000 B are not reached: D10 (b), with the trace of 20 seeds unchanged
- [x] **T2** Full queues (AC3)
- [x] **T3** Missing packets (AC4)
- [x] **T3b** Delays and bandwidth (AC10, AC11)
- [x] **T4** Block request (AC5)
- [x] **T5** AR-024 (AC6)
- [x] **T6** Sizes (AC2); the simulator can choose the memory configuration
- [x] **T7** Measurement (AC7)
- [x] **T8** Linked build, footprint, `MAX_NODES` (AC8)
- [x] **T9** Knowledge base, documents, deferred work; search for old wording (DEC-624)
- [x] **T10** Effect of the decisions (DEC-680), test ledger, mutants seen to fail (DEC-679), gates log, reviewers, review page (DEC-682)

## Dev Notes

**Order.** T1 to T5 before T6: the small sizes hold only with the rules. Each of T2 to T5 is a commit with its own measurement.

**Where things are** (`crates/moonblokz-radio-lib/src`)
- `lib.rs`: queue sizes, `send_message`, `report_message_processing_status`, `MessageProcessingResult`, `IncomingMessageItem`
- `rx_handler.rs`: the loop with its four branches, `PacketBuffer`, `LastReceivedMessages`, the check for missing packets
- `relay_manager.rs`: `with`, `process_timed_tasks`, `process_processing_result`; `wait_pool.rs`: `with`
- `tx_scheduler.rs`: `send_message_to_radio`
- `messages/radio_message.rs`, `messages/radio_packet.rs`: block request, `payload_checksum`, comparison of messages

**Hints**
- For D10 (b): `stack/cut.py` beside the measurements shows both changes. The generators cannot be built in a `const`, so they are an `Option` there.
- The stack numbers come from the disassembly, not from a board. The first run with the radio on a board is in 12.6; compare there.
- The probe polls every 200 ms (relay) and 5 ms (packets) while a queue is full. That is for measuring only; AC3.5 wants a wake-up by the queue.
- The reading of `payload_checksum` above is a trap for AC5.

**Also to change:** the simulator's `node_task.rs`, both examples of the library, its `README.md` and `.github/copilot-instructions.md` (which already say "optionally parent hash"); `footprint.py`; the comment in the node's `profile.rs`; radio algorithm A3, B3, C4 to C6, D3, F1, F5, F6, F9 to F11, G1, G5 to G7, G10, H1, H6 to H8; the radio implementation and concept documents; system constraints §3.2 and §3.4; configuration specification ID 11 to 19; blockchain architecture, radio figures; risk register AR-024.

**Rules that apply here**
- `#![forbid(unsafe_code)]`, no heap. The form of the `*TM…*` lines does not change, and no log line contains the node's own identifier.
- Packet format and timing change only as ratified. Start cargo in the folder of the crate.

**Not in this story**
- Connecting the blockchain, its getter for AC6, the radio's seed, the check `MAX_BLOCK_SIZE ≤ RADIO_MAX_MESSAGE_SIZE − 13`: 12.6.
- The choice of the vote target: 12.8. Load with the real blockchain and wait pool against about 79 supports per round (AR-007, AR-023): 12.11. Real boards: 12.12. The pause between messages: 13.3.

**From earlier stories.** 12.18: same seed, same trace, so a change without effect on behaviour can be shown exactly. Measurements before DEC-696 cannot be compared. 12.16: a fault in a test has to be seen once.

**Knowledge-base scope.** To confirm at T0: no row for 12.17 was found in the operating model.

### References

- `_bmad-output/planning-artifacts/epics.md`, Stories 12.17, 12.6, 12.8
- `_bmad-output/reviews/story-12-17-create/`, `story-12-18-after/`, `story-11-8-radio/`
- `_bmad-output/implementation-artifacts/deferred-work.md`, entries with owner 12.17
- Decisions DEC-429, 592, 621, 624, 643, 678 to 682, 686, 690, 694, 696

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6

### Measured with the finished program (AC7, AC10)

Medium of `main` (4208f6b) against medium of this story, the same seeds, 100 nodes unless stated. "All" counts blocks that reached every node; the time is the median over those blocks. Measured again after the corrections of the review. Complete output: `finished.txt`.

| Load | Seeds | all: before | all: after | slowest node: before | after |
|---|---|---|---|---|---|
| one block | 60 | 60/60 | 60/60 | 95 s | 72 s |
| five blocks | 60 | 284/300 | 299/300 | 158 s | 118 s |
| support round | 60 | 60/60 | 60/60 | 153 s | 154 s |
| one block, labyrinth, 300 nodes | 200 | 200/200 | 200/200 | 183 s | 181 s |
| one block, default delays | 60 | 60/60 | 60/60 | 104 s | 90 s |
| five blocks, default delays | 60 | 296/300 | 300/300 | 193 s | 179 s |
| support round, default delays | 60 | 60/60 | 60/60 | 204 s | 186 s |
| the same, the application busy for 14 s per message | 30 | 0/30 | 27/30 | never | 329 s |
| nodes join one after the other within 6 h | 20 | | 20/20 | | 74 s |
| all nodes start together | 20 | | 20/20 | | 99 s |

With the default delays `main` was given an echo interval of 10 minutes; with its own of a day it would hardly know its links when the block is sent.

Losses per run:

| Load | Before | After |
|---|---|---|
| one block | 1 echo message | 21.5 echo replies |
| support round | 198 supports, 6 blocks in the outgoing queue | 21 supports, 0.5 blocks pushed out of the wait pool; 21.5 echo replies |
| support round, default delays | 64 supports, 2 blocks | 12 supports, 0.6 blocks; 30.8 echo replies |
| labyrinth | 98 echo messages | 17 echo replies |
| application busy for 14 s | 79 blocks, 182 requests, 6 915 supports | no block, 95 requests, 108 questions, 7 900 supports, 29 echo replies |

- **The echo replies** are lost because 100 nodes ask within one minute and no longer within three (DEC-704), not because of the sizes: with the first request drawn as before, none is lost. None is lost either when nodes join one after the other. They are 1 to 3 % of the echo messages, 7 % in the scene for 125 kHz, and change no result; without the exception of DEC-713 about twice as many are lost (41 instead of 22, 226 instead of 124); a pool of 30 instead of 5 loses none and is no faster.
- **Supports** are still lost when the application is busy: they have one packet (DEC-701). 12.6 and 12.11 look at it again.
- **The linked build** has margins of 68 329 / 45 382 / 32 122 B (schnorr / `bls-min-sig` / `bls-min-pk`, 1 000 nodes each), before 31 713 / 8 766 / 5 000 (`footprint.txt`). The goals of DEC-678, 50 KB and about 25 KB, are met before the blockchain and the radio are connected. With the radio the node takes 326 696 / 389 780 / 386 356 B of flash; 728 KB are there.

### Effect of the decisions (DEC-680)

| Decision | Effect in the finished program | As expected? |
|---|---|---|
| DEC-700, sizes | 22 936 B less for queues and task state | yes, calculated 23 300 |
| DEC-701, full queues | no packet, request or complete block is lost because a queue is full. A full wait pool still pushes out the lowest-scoring relay, and a full fragment buffer a message | yes; the text now names both |
| DEC-700, results | the queue of the results (2) is shorter than that of the incoming messages (3): an application that answers three in a row without a pause gets the third result back and must try again | not named; documented at the call, goes to 12.6. Simulator and example now let the radio run in between |
| DEC-701, DEC-702, echo replies | a reply that is pushed out of its full pool has no place to wait. It may take the outgoing place kept for the application, and is lost if that is taken too | not named, confirmed: DEC-713 |
| DEC-703, eviction (as built first) | a request also renewed the age by which a full fragment buffer chooses what to drop. So an incomplete message that was asked for outlived a complete one that waits for the application | not named; replaced by DEC-714 |
| DEC-703, order | each message has its own time; forged blocks no longer delay the request for a real one | yes, better than the residual in D4 |
| DEC-704, first echo request | when all nodes start together, 1 to 3 % of the echo messages are lost, 7 % in the scene for 125 kHz | new, no effect on the result |
| DEC-706, block request | a waiting block answers a heard request by its sequence | yes, the text of D5 was corrected: it also claimed that a heard block ends a waiting request |
| DEC-707, held blocks | a block reported without accepted signatures is still relayed. Whether it is reported at all is up to the application, 12.6 | yes, as before |
| DEC-715, remembered requests | two nodes relay an unanswerable request twice in all instead of without end; 192 B. The simulator never asks for a whole block, so the numbers above do not change and it is not measured in a network | yes |
| DEC-711, compiler setting | receive task 16 680 B, limit 17 000 | yes |

### What a full fragment buffer drops

Options. Every rule spares the message that the new packet belongs to.
- (a) As built first: the message with the oldest fragment; a request renews its age.
- (b) The same, a request does not renew it, as before the story. 240 B more.
- (c) Incomplete messages first, complete ones last; age as in (a).
- (d) As (c), and of the incomplete ones the one asked for most often first. No further memory.
- (e) As (c), with the age of (b). 240 B more.

100 nodes, default delays (`evict.txt`):

| | (a) | (b) | (c) | (d) | (e) |
|---|---|---|---|---|---|
| ten blocks at once, 60 seeds: blocks at all nodes, of 600 | 591 | 591 | as (a) | 598 | 591 |
| the same, the application busy for 180 s per block, 60 seeds | 486 | | | 479 | 506 |
| complete blocks dropped per run in that case | 44 | | | 12 | 11 |
| model, forged packets of incomplete blocks: a block with a missing packet survives one every | 5.9 s | 3.8 s | 5.9 s | 3.7 s | 3.8 s |
| a complete block survives, the application busy for 180 s, one every | 9.5 s | 9.5 s | 0.2 s | 0.2 s | 0.2 s |
| the same, each two forged packets make a complete block | 9.6 s | 9.6 s | 9.6 s | 9.6 s | 9.6 s |

**RATIFIED (d)** — Project Lead, 2027-01-02 → DEC-714. One block and a support round never fill the buffer. The differences in the first two rows are small; those under forged packets are not.

**Corrected by the review:** the last row was missing when this was decided, and the recommendation said that an attacker would need five packets per second. That holds only for forged blocks that stay incomplete. See RD2.

### Test ledger

| AC | Test (`rx_handler.rs` unless stated) |
|---|---|
| 1.2, 1.3 | `stack_depth.py` without the correction for the logger reports 14 184 instead of 16 648 B; `footprint.py` fails above the limit (seen with a limit of 16 000 B) |
| 3.1 | `a_due_relay_waits_for_the_second_free_place`, `a_due_echo_request_waits_for_room`, `an_echo_pushed_out_of_its_pool_may_take_the_last_place` |
| 3.2, 3.5 | `a_device_that_is_behind_loses_no_packet_and_blocks_no_receive_state` (`tx_scheduler.rs`) |
| 3.3 | `a_question_leaves_the_last_place_to_a_message` |
| 3.4 | `a_full_queue_gives_back_what_was_handed_over` (`lib.rs`) |
| 3.6 | `a_complete_block_waits_for_the_application_and_is_handed_over_once`, `a_message_has_the_sender_and_link_quality_of_its_last_packet` |
| 4 | `a_message_is_due_an_interval_after_its_newest_fragment_or_request`, `the_task_asks_at_the_interval_and_no_more_than_three_times`, `missing_parts_are_requested_in_turn_by_the_task`, `a_block_is_given_up_after_three_requests_without_a_new_fragment` |
| 3.6, DEC-714 | `a_full_buffer_drops_first_what_was_asked_for_in_vain_and_last_what_is_complete`, `a_buffer_full_of_complete_messages_drops_the_oldest` |
| 5 | `a_block_request_names_one_block_by_sequence_and_hash`, `noise_makes_no_neighbour`, `requests_for_two_blocks_of_one_sequence_both_wait` (`relay_manager.rs`) |
| review | `of_several_complete_messages_the_first_one_is_handed_over_first`, `a_fragment_with_a_wrong_length_does_not_spoil_a_block`, `a_request_for_missing_packets_is_not_kept_waiting_by_relays`, `the_message_that_is_due_first_goes_first` (`wait_pool.rs`), `of_relays_and_echo_responses_the_one_due_first_goes_first` (`relay_manager.rs`) |
| DEC-715 | `a_block_request_that_nobody_can_answer_does_not_go_round`, `many_block_requests_do_not_push_out_the_remembered_ones` (`relay_manager.rs`) |
| 6 | `only_a_block_with_accepted_signatures_hides_another_one_of_its_identity` |
| 10 | `only_the_first_echo_request_is_early` (`relay_manager.rs`), the tests of the configuration crate |

**Mutants:** 56 against the finished library, 54 found. The two others change nothing: "asked before the interval" (a second check follows in the task) and "shorter requests are taken" (the exact comparison of the length already refuses them).

### Debug Log References

`_bmad-output/reviews/story-12-17-review.gates.log`

### Completion Notes List

- Story context created 2027-01-01 (create-story); D1 to D12 ratified 2027-01-02.
- T0 to T10 done 2027-01-02; RD1 to RD3 decided the same day.
- Review page accepted by the Project Lead, 2027-01-02, with the 90 s and the limit of 12 requests of DEC-715.
- `MAX_NODES` of `bls-min-pk` is 1 000 (DEC-712): margin 32 122 B.
- What a full fragment buffer drops was decided before the review (DEC-714).

### Review findings (DEC-682)

Three independent reviews of commit 774c5d8: the change alone, its edge cases, and the criteria with the documents. Corrected in 724ce13 and the commits after it.

- [x] [Review][Decision] RD1: a block request that nobody can answer goes round for ever → (a), DEC-715, built
- [x] [Review][Decision] RD2: DEC-714 was decided on a claim that holds only for incomplete forged blocks → (a), it stays
- [x] [Review][Decision] RD3: packets of a block whose signatures are not accepted are collected and asked for again when they are heard → (a), DEC-716
- [x] [Review][Patch] A timer without an end (`Instant::MAX`) stops all timers with some versions of the time driver's queue — fixed
- [x] [Review][Patch] With a full outgoing queue, waiting relays were taken by place, so one could wait for ever; requests for missing packets came after all of them — fixed: what is due for longest goes first
- [x] [Review][Patch] One forged fragment of a wrong length destroyed the whole block it claimed to belong to — fixed: dropped on arrival
- [x] [Review][Patch] Of several complete messages the one in the first place was handed over, not the first one — fixed
- [x] [Review][Patch] Queue sizes below 2 would stop the radio silently — fixed: they do not compile
- [x] [Review][Patch] A returned result was ignored by the simulator and the example — fixed; documented at the call
- [x] [Review][Patch] Three tests did not check what their name says; missing tests for an unaccepted block that is relayed and for links with a full queue — fixed
- [x] [Review][Patch] `check.sh` did not check the build that the footprint gate measures — fixed
- [x] [Review][Patch] Old or wrong statements in the knowledge base, the epic of 12.6, README files and this story — fixed
- [x] [Review][Defer] A question "already have?" that was left out is not asked later — deferred → deferred-work.md
- [x] [Review][Defer] An unanswerable request for another block of a waiting sequence is answered by that waiting block — dismissed: accepted with DEC-706
- [x] [Review][Defer] `small` keeps 16 places for packets to send — dismissed: DEC-700 keeps `small`

**RD1.** Two nodes that do not have a block pass a request for it to each other without end: 1 000 transmissions in 1 000 turns in a test. The radio remembers no relayed request. The mechanism is older than this story, but with a hash in the request an invented one is enough, and it never ends by a block that appears.
- (a) The radio remembers the last relayed requests (sequence and hash) for some minutes and relays each once in that time. About 200 B. **RATIFIED** — Project Lead, 2027-01-02 → DEC-715. Two things were settled while building: 90 s instead of some minutes, because the blockchain repeats its request after 120 s; and with 12 remembered ones no further request is relayed, because overwriting would let 13 invented ones go round again.
- (b) The application limits it in 12.6: it does not report a request it has just reported as not found.
- (c) As it is.

**RD2.** Against forged blocks of two packets that are complete, no rule of the table helps, because the fragment buffer knows no more than a checksum.
- (a) Keep DEC-714 with the corrected reasoning. It helps against incomplete forged blocks and with many blocks at once, and costs nothing. **RATIFIED** — Project Lead, 2027-01-02.
- (b) Back to the rule before the story.

**RD3.** The price of DEC-707 named only receiving again. A node also asks for missing packets of such a block, up to three times, and hands it to the application again.
- (a) Accept and name it: it ends with the check of the signatures, and a cache entry before that is the fault AR-024 describes. **RATIFIED** — Project Lead, 2027-01-02 → DEC-716.
- (b) Collect, but do not ask for its packets. Needs a mark per message.

### File List

- `_bmad-output/implementation-artifacts/12-17-external-interface-and-buffer-sizes-of-the-radio-library.md`
- `_bmad-output/implementation-artifacts/deferred-work.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `_bmad-output/planning-artifacts/epics.md`
- `_bmad-output/reviews/story-12-17-review.gates.log`
- `_bmad-output/reviews/story-12-17-review.gen.py`
- `_bmad-output/reviews/story-12-17-review.html`
- `_bmad-output/reviews/story-12-17-create/` (measurements, described in its `README.md`)
- `check.sh`
- `crates/moonblokz-configuration/src/lib.rs`
- `crates/moonblokz-configuration/src/tests.rs`
- `crates/moonblokz-radio-lib/.github/copilot-instructions.md`
- `crates/moonblokz-radio-lib/Cargo.toml`
- `crates/moonblokz-radio-lib/README.md`
- `crates/moonblokz-radio-lib/examples/moonblokz-radio-embedded-test/src/main.rs`
- `crates/moonblokz-radio-lib/src/lib.rs`
- `crates/moonblokz-radio-lib/src/messages/radio_message.rs`
- `crates/moonblokz-radio-lib/src/messages/radio_packet.rs`
- `crates/moonblokz-radio-lib/src/relay_manager.rs`
- `crates/moonblokz-radio-lib/src/rx_handler.rs`
- `crates/moonblokz-radio-lib/src/tx_scheduler.rs`
- `crates/moonblokz-radio-lib/src/wait_pool.rs`
- `firmware/moonblokz-node-rp2040/Cargo.toml`
- `firmware/moonblokz-node-rp2040/src/main.rs`
- `firmware/moonblokz-node-rp2040/src/profile.rs`
- `firmware/moonblokz-node-rp2040/src/radio_footprint.rs`
- `firmware/moonblokz-node-rp2040/tools/footprint/footprint.py`
- `firmware/moonblokz-node-rp2040/tools/footprint/probe/src/main.rs`
- `firmware/moonblokz-node-rp2040/tools/footprint/stack_depth.py`
- `moonblokz-info/moonblokz-algorithmic-risk-register.md`
- `moonblokz-info/moonblokz-blockchain-algorythm.md`
- `moonblokz-info/moonblokz-blockchain-architecture.md`
- `moonblokz-info/moonblokz-configuration-specification.md`
- `moonblokz-info/moonblokz-decision-register.md`
- `moonblokz-info/moonblokz-glossary.md`
- `moonblokz-info/moonblokz-index.md`
- `moonblokz-info/moonblokz-radio-algorythm.md`
- `moonblokz-info/moonblokz-radio-concept.md`
- `moonblokz-info/moonblokz-radio-implementation.md`
- `moonblokz-info/moonblokz-simulator-algorythm.md`
- `moonblokz-info/moonblokz-simulator-implementation.md`
- `moonblokz-info/moonblokz-system-constraints.md`
- `tools/moonblokz-radio-simulator/.github/copilot-instructions.md`
- `tools/moonblokz-radio-simulator/Cargo.toml`
- `tools/moonblokz-radio-simulator/scenes/simulation/100_random_nodes_125khz.json`
- `tools/moonblokz-radio-simulator/src/simulation/node_task.rs`
