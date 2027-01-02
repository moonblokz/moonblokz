# Story 12.6: Radio and `NextCall` Loop

Status: in-progress

> All decisions are ratified (DEC-717 to DEC-732). Next free: DEC-733, O-065.

## Story

As the operator of a MoonBlokz node,
I want the blockchain and the radio of my node connected,
so that blocks, transactions and supports travel between real nodes.

Baseline: `main` facf21a. Sources: DEC-530, 591, 605, 612, 701, 706, 707. After 12.17, before 12.9.

## What Is Known

Read from the code on 2027-01-02, unless a source is named. Two trials: `_bmad-output/reviews/story-12-6-create/`.

### The two sides today

- **The runtime drops everything meant for the radio.** `tick` in `moonblokz-node-runtime` logs the created block, the released block, the support and both requests as "radio not wired; dropped". The two genesis blocks are only logged. A dropped support is never sent again, because the blockchain has already recorded it (deferred work 1073).
- **The runtime hears nothing.** Its loop waits for the next deadline and for a local command.
- **The radio is ready** (12.17): three calls, `receive_message`, `send_message` and `report_message_processing_status`. Both sending calls return the message when the queue is full.
- **The cores.** The blockchain runs on Core 0 and the radio on Core 1. The radio needs Core 1's spawner and also the node identifier and the seed, which only Core 0 knows after it has read the storage.

### What does not fit yet

| | Blockchain | Radio library |
|---|---|---|
| Item of a mempool request | 4 B `hash_crc32`, at most 19 / 22 / 14 items | 8 B: anchor and CRC32C of the payload |
| A waiting transaction answers a mempool request | not known | compared by those 8 B; the radio cannot compute `hash_crc32` (no SHA-256) |
| Sending a transaction | gives the bytes | wants anchor and CRC32C from the caller, but its checksum function is not public; with a wrong value the receivers drop the message |
| "Already have this block?" | no question by sequence and CRC32C; whether signatures are accepted is not public | asks exactly this (DEC-707) |
| Parameters ID 11 to 19 | change when the chain configuration arrives | copied into three tasks at the start, fixed afterwards |

### Results of the trials

- **The runtime builds with the radio library**, on the computer and for the RP2040, and a reference to the manager may go to the other core. Without a radio device the library does not build, so each build of the runtime has to name one. `check.sh device` names none today.
- **The flag "signatures accepted" is missing on the founder's own blocks #0 and #1.** All other active blocks have it in all tests, except in three that plant a block by hand. In the storage it is set; the entry in RAM lacks it until the next restart. A getter that reads the flag would until then deny the two genesis blocks on node #0.

### Memory and stack (12.17, 1 000 nodes, bytes)

| | schnorr | bls-min-sig | bls-min-pk |
|---|---|---|---|
| Margin, radio rows included, but not connected | 68 329 | 45 382 | 32 122 |
| Goal for the user's code | 50 KB | about 25 KB | about 25 KB |

- One `RadioMessage` takes 2 044 B. Each one the loop holds while it waits is static RAM.
- The receive task needs 16 680 B of stack. `CORE1_STACK` has 8 KiB today.

### Two kinds of board

The radio example knows two, chosen by the node identifier; the node's firmware has the pins of the first only (`radio_footprint.rs`).

| | RP2040-LoRa, one piece | RP2040 with a LoRa module |
|---|---|---|
| Radio pins, in the order of `RadioDevice::initialize` | 13, 23, 16, 18, 17; SPI 14, 15, 24 | 3, 15, 20, 2, none; SPI 10, 11, 12 |
| Oscillator (TCXO) | none | 1.7 V |
| Known identifiers | all others | 2754 (the test board), 6953 |

With the pins of today the radio of the test board would not start.

### Long calls

One approval-evidence check at 40 supporters takes about 15 s with `schnorr`, 1.5 min with `bls-min-sig` and 1.2 min with `bls-min-pk` (deferred work 1012). Core 0 takes no message in that time. The radio on Core 1 goes on, but its incoming queue has three places.

### Outside inputs (DEC-621)

No radio message names its sender in a way that can be checked.

| Input | What a sender achieves | Dealt with |
|---|---|---|
| A block, invented or repeated | one check; relayed only if the blockchain stores it | the outcome decides (table below) |
| A block with sequence and CRC32C of a real one | the real one is received again until its signatures are accepted | DEC-707, D6 |
| "Already have?" through an invented first packet | one search, and a read only if an accepted block has this sequence | D6 |
| A block request with an invented hash | one search, relayed once in 90 s | DEC-715 |
| A request for block parts in another node's name | an answer of up to 11 packets, sent for the named node | as before; D7 does not change it |
| A mempool request in another node's name | at most one transaction for the same request in the time of ID 22 | DEC-618 |
| A transaction from an unknown node | its signature cannot be checked; it takes mempool space | **D8**: not relayed |
| A support that cannot be checked | relayed once | AR-023, accepted |
| Withheld or lost messages | delay; a lost block is asked for once a descendant arrives | FR19 |

## The Mapping

"Sent" is `send_message`, "reported" is `report_message_processing_status`. Each message the node builds carries its own identifier as sender.

| From the radio | Call | Answer |
|---|---|---|
| `CheckIfAlreadyHaveMessage` | accepted block with this sequence and CRC32C (D6) | `AlreadyHaveMessage`, else nothing |
| `AddBlock` | `receive_block` | next table |
| `AddTransaction` | `receive_transaction` | `AcceptedToMempool`: `NewTransactionAdded`. All others: nothing (D8) |
| `Support` | `receive_support` | `Accepted`: `NewSupportAdded`. `Rejected`: nothing |
| `RequestFullBlock` | `query_block_by_hash` | found: `RequestedBlockFound`. `NotAvailable`, `Unreadable`: `RequestedBlockNotFound`, so the request travels on. `NotReady`: nothing (D9) |
| `RequestBlockPart` | held block with this sequence and CRC32C, an accepted one first (D7) | `RequestedBlockPartsFound`, else nothing |
| `RequestNewMempoolItem` | `receive_replenishment_request` | `SendTransaction`: `SendReplyTransaction`. Others: nothing |
| a payload that does not parse, or a header that names another sequence or anchor | none | nothing (DEC-313 for transactions, DEC-229 for supports) |

| `receive_block` | Reported | Sent |
|---|---|---|
| `AcceptedSilently` | `NewBlockAdded` with `signatures_accepted`; to be relayed only if the node is Ready after the call (D9) | |
| `AcceptedAndSendSupport` | the same | the support |
| `AcceptedAndSendReDisseminatedTx` | the same | the transaction, if it is still held |
| `DuplicateKnown`, `Deferred` | `AlreadyHaveMessage` if the signatures are accepted, else nothing | |
| `Rejected`, every reason | nothing (DEC-463) | |

| `on_tick`, genesis | |
|---|---|
| `SendCreatedBlock` | sent |
| `RelayReleasedBlock` | reported as `NewBlockAdded`. The own identifier is no neighbour, so the radio weighs it as from an unknown sender. This also holds for an own block that was left Stored (1044) |
| `SendSupport` | sent |
| `SendParentRecoveryRequest` | `RequestFullBlock` with sequence and hash, sent |
| `SendMempoolReplenishmentRequest` | the items of `replenishment_snapshot`, sent |
| blocks #0 and #1 after genesis | sent, #0 first |

## Decisions

**D1: What belongs to this story.** The timing list (DEC-591) has nine measurements under three schemes. It needs the bench and not the radio; only the item about flash reads (1010) is related.
- (a) All here.
- (b) The timing list becomes its own story, 12.19, directly after this one. Here: connection, memory, stack, one board.

**Recommended (b).** The list changes other files, needs hours on the only board and can be reviewed alone. Price: one more story; the figures owed since Epic 9 come after the connection.

**RATIFIED (b)** — Project Lead, 2027-01-02 → DEC-717. The run takes place at night, unattended.

**D2: The proof on two boards (1253).** One board can show sending, the channel check and a running node, but not that another node understands it.
- (a) One board here, two boards in 12.12.
- (b) This story waits for a second board.
- (c) Two boards here. The Project Lead has a second one.

**RATIFIED (c)** — Project Lead, 2027-01-02 → DEC-718. Both boards may be erased; one has a LoRa module (2754), the other is of one piece (3094, found by the check of D12 on 2027-01-02; named as a module board before). The USB connector of 3094 broke the same day; 6953, with a LoRa module, took its place. The Project Lead also has the one-piece kind, so the firmware needs both (D12). First the radio example alone, then two nodes.

**D3: How the runtime reaches the radio.**
- (a) It depends on `moonblokz-radio-lib` and takes `&RadioCommunicationManager`. The board or the simulator chooses the device.
- (b) A trait of its own, implemented by each board.

**Recommended (a).** One mapping for board and simulator, no further layer. Price: who uses the runtime has to choose a radio device; `check.sh` is adapted.

**RATIFIED (a)** — Project Lead, 2027-01-02 → DEC-719.

**D4: A full queue.** (Rewritten 2027-01-02 after the Project Lead's objection; the first recommendation was (a).)
- (a) The loop waits until there is room.
- (b) One message waits beside the loop, which goes on; 2 044 B of static RAM.
- (c) The message is dropped and counted. The loop never waits for the radio.

**Recommended (c).** The protocol is built for lost messages: overload is to end in bounded loss (radio concept), and a message dropped here is no different from one lost on the air, which the sender never learns of. With (a) a radio that stops would stop the node for good.

What follows when the node's own message is dropped:

| Message | Then |
|---|---|
| parent request | repeated after ID 8 (FR19) |
| mempool request | repeated after 2 × ID 22 (DEC-617) |
| transaction sent again (FR13) | other nodes hold it; mempool requests bring it |
| support | one support fewer in this round; this node does not send it again |
| created block | the others do not know it; the next rank creates after its grace period, or a later block makes them ask for it |
| result of a received message | this node does not relay it; neighbours do |
| blocks #0 and #1 | both fit: the queue is empty at genesis |

It is rare: the queue has three places, and relays leave one to the application (DEC-702), so only a second own message within about 10 s (a block of 11 packets, 4.5 s on the board, and the pause of 5 s) is at risk. Price: a created block can be lost although it lies in the storage. If the counters or 12.11 show this, the next step is to remember only its reference and send it in a later round; that costs no message buffer.

**RATIFIED (c)** — Project Lead, 2027-01-02 → DEC-720.

**D5: Order when several things are due.**
- (a) Deadline, local command, radio.
- (b) Radio first. Constant traffic, or a sender who makes it, would keep the node from ever creating a block.
- (c) Radio first, but after three messages a deadline that is due gets its turn. Needs a counter and an exception in FR46.

**RATIFIED (a)** — Project Lead, 2027-01-02 → DEC-721. The number of deadlines is bounded (FR46), the number of messages is set by others. Price: when a grace period ends while the awaited block lies in the queue, the next rank creates a block for nothing; this happens as well while a block is still on its way, and the choice of the chain settles it. 12.11 counts such blocks with BLS; (c) can be added. After each message the loop yields once, so that the radio can take the result.

**D6: "Already have this block?"** Two new read-only calls of the blockchain:
- whether the block with this sequence and hash has accepted signatures, from RAM;
- the accepted block at a sequence that a given test picks, read into the caller's buffer. The runtime tests the CRC32C.

(Options rewritten 2027-01-02: the first text said that (b) would claim a check that did not happen. That was wrong.)
- (a) Accepted means the flag, or, in Ready, a place on the active chain, which covers the founder's #0 and #1.
- (b) Accepted means the flag. Genesis sets it in RAM too.
- (c) Keep the CRC32C in the block table: 4 B for each of 654 blocks, 2 616 B.
- (d) Do not answer. The radio then collects old blocks it hears again and asks for their missing packets, up to three times.

**Recommended (b).** At genesis the founder runs the ordinary per-block step over both blocks, and the storage gets them with the flag set (DEC-420). Only the entry in RAM lacks it, until the next restart. Two lines close this gap, and the getter needs no second rule. One test states the old value and changes with it (`the_fr3_pass_equals_the_head_extension_under_the_new_rules`). Price: one flash read and one CRC32C over the block for each question about a known sequence.

**RATIFIED (b)** — Project Lead, 2027-01-02 → DEC-722.

**D7: Who answers a request for block parts.** (Rewritten 2027-01-02. The first recommendation was (b), for the sake of side blocks; but a received block gets the flag only as an extension of the active head, `admission.rs`, so (b) would hardly ever serve one.)
- (a) Blocks of the active chain, in Ready, as FR42 says for every retrieval.
- (b) In Ready, blocks with accepted signatures.
- (c) Every block the node holds, in each phase. If two have the same sequence and CRC32C, the accepted one.

**Recommended (c).** The asker has received a part of this block, names it by sequence and CRC32C, and checks it itself. Filling the gaps belongs to relaying, and the node relays these blocks too. With (a) a deviating block that is a sibling of an active one can be completed only by nodes that have it on their active chain. The second call of D6 gives the test the block and whether it is accepted, so one call serves both. FR42 gets a sentence: it speaks of whole blocks. Price: a request in a stranger's name makes the node send up to 11 packets, as with any block it serves today.

Measured 2027-01-02 in the simulator (`_bmad-output/reviews/story-12-6-create/`, blocks that reached all nodes, with the rule of D13):

| Side blocks, parts from | one block, 100 nodes | five at once | ten at once | labyrinth, 300 nodes |
|---|---|---|---|---|
| the creator only, (a) at worst | 32/100 | 25/150 | 45/300 | 11/30 |
| half of the nodes | 99/100 | 150/150 | 285/300 | 30/30 |
| every node that holds it, (c) | 100/100 | 149/150 | 297/300 | 30/30 |

It is not faster, but it is complete: the time to half of the nodes is the same, and without the answers 2 to 30 % of the nodes wait for the block.

**RATIFIED (c)** — Project Lead, 2027-01-02 → DEC-723.

**D8: Is a Deferred transaction relayed?** The PRD does not say.
- (a) No. Only `AcceptedToMempool` is relayed.
- (b) Yes.
- (c) Only one whose signatures are verified. Keeps out unknown senders, but a registered node could load the network with transactions it cannot pay for.

**Recommended (a).** If the initializer is unknown, the signature cannot be checked, and with (b) anyone could send invented transactions through the whole network. Price: a node that lags behind does not pass on a good transaction, and not later either, when it becomes valid. Other nodes, FR13 and the mempool requests make up for it.

**RATIFIED (a)** — Project Lead, 2027-01-02 → DEC-725.

**D9: Does a node relay while it is Collecting?** FR1 calls such a node a pure receiver but speaks of serving, not of relaying.
- (a) It relays each new block it stores, in each phase.
- (b) It relays neither new blocks nor other nodes' block requests until it is Ready. What counts is the phase after the call, so the block that makes it Ready is relayed.
- (c) As (a), but not the old blocks it asked for itself.

**Recommended (b)** (changed 2027-01-02 after an objection of the Project Lead to (a)). The network works with the nodes it has, and a new node only adds to it, so nothing may depend on a node that is still Collecting; repeating the old blocks it gathers would be needless traffic. A node that restarts with a sound store is Ready at once and is no gap. Price:
- A node that only hears a joining one gets the chain after that one is Ready, not along with it.
- At genesis every node is Collecting: #0 and #1 travel about two hops, and each later block brings the chain further, because a node asks for a missing parent.
- The radio must learn that a block is stored without relaying it, or it would collect it and ask for its packets each time it hears it (D13): a field of `NewBlockAdded`.

Supports are relayed in each phase as FR26 says, and parts of a held block are given in each phase (DEC-723).

**RATIFIED (b)** — Project Lead, 2027-01-02 → DEC-726.

**D10: Radio parameters.**
- (a) As configuration specification §10.2 says: the radio starts with the registry's defaults; a `Watch` carries a new set when it differs; running deadlines stay.
- (b) Read once at the start; a change takes effect at the next start.

**Recommended (a).** With (b) a joining node would use the defaults until someone restarts it.

**RATIFIED (a)** — Project Lead, 2027-01-02 → DEC-727.

**D11: The mempool request.** Its items become the 4 B `hash_crc32` of FR30 and FR43. The rule "a waiting transaction answers it" cannot be kept:
- (a) It goes. Each request reaches the blockchain, which limits its answers (DEC-618).
- (b) Every waiting transaction counts as an answer. Then a request is lost whenever any transaction waits.

**Recommended (a).** Changes the format on the air; no release exists.

**RATIFIED (a)** — Project Lead, 2027-01-02 → DEC-728.

**D12: How the firmware knows its board** (added 2027-01-02).
- (a) A cargo feature for each kind of board; exactly one has to be chosen.
- (b) By the node identifier, as the example does. Each new board needs a change of the code.
- (c) A value in the storage, written at provisioning.
- (d) The firmware finds out at the start: it resets the radio chip over the pins of one kind and reads a register with a known value, then over those of the other. The set that answers is the board; the oscillator setting follows from it.

**Recommended (d)** (changed 2027-01-02 after a question of the Project Lead; (a) before). One image for both kinds, nothing to choose and nothing to get wrong.
- By the pin lists, trying one set never drives a pin that the chip of the other kind drives. On the board with a module the trial can reset the chip (pin 15), which does no harm before the radio starts.
- `RadioDevice::initialize` cannot be used for the trial: it takes the pins for good and waits without an end for the busy pin. A small check of its own with a time limit comes before it.
- The result is logged. If no set answers, the node logs an error and runs without the radio.

Price: a little code; each further kind needs its pins in the list, and two kinds with the same pins but another oscillator cannot be told apart. Not tried yet: it is shown on one board of each kind before the rest of AC6 is built. If it is not reliable, (a) applies.

**RATIFIED (d)** — Project Lead, 2027-01-02 → DEC-730.

**D13: Packets of a block whose signatures are not accepted** (added 2027-01-02, from the measurement for D7; changes DEC-716). When such a block is heard again, for example from the next relay, the radio collects it anew and asks for the packets it did not hear, although the node holds the block. Every relay starts this again, and each answer is heard by others. DEC-716 accepted this without a figure.

| Parts from every node | block packets: today | with (b) | accepted block |
|---|---|---|---|
| one block, 100 nodes | 1 612 | 398 | 359 |
| ten at once | 13 736; 33 of 300 blocks reach all | 6 905; 297 of 300 | 5 136; 300 of 300 |
| labyrinth | 12 826 | 850 | 816 |

- (a) As today.
- (b) The radio remembers that it handed the block over, in the cache it has (one flag). It goes on collecting, so a real block is not hidden by a forged one (AR-024), but does not ask for the packets.
- (c) It drops the packets, as with an accepted block. Brings AR-024 back.

**Recommended (b).** It concerns side blocks, and every block that a Collecting node stores (D9). Price: if the block held is a forged one, missing packets of the real one are not asked for; the node gets it from relays, or whole through FR19.

**RATIFIED (b)** — Project Lead, 2027-01-02 → DEC-724.

**Small points** (RATIFIED — Project Lead, 2027-01-02 → DEC-731, DEC-732)
- **Long checks (1012):** nothing is changed here. Whether the radio's buffers bridge them is seen under load in 12.11.
- **Radio seed (933):** the first 8 B of `SHA-256("MoonBlokz/subseed/v1" ‖ node seed ‖ "radio")`, the form of DEC-377.
- **Anchor of a complex transaction in the radio header:** the lowest reference of its inputs: the anchor of a balance input, the block of a UTXO input (proposed by the Project Lead instead of 0). The lowest one decides when a transaction expires (DEC-174, DEC-196), as the single anchor of the other kinds does, so the field means the same for each kind; 0 would name block #0. It is the same at every node, because it follows from the content. A transaction without inputs (a carry-forward) counts as anchored at the block that carries it. Its bytes do not hold this sequence, so the function gives no value for it and the caller that has the block uses the block's sequence; on the radio there is no such caller, since it is never sent alone, and one that arrives alone is dropped (DEC-360). Price: one pass over the inputs, as a function of the transaction view in `moonblokz-chain-types`. Rejected: 0; the highest reference (decides the earliest block, not the expiry); the `hash_crc32`; no field at all (blocks and transactions share the header). **DECIDED** — Project Lead, 2027-01-02 → DEC-731.
- **The header has to match the content:** the runtime drops a block or a transaction whose header names another sequence or anchor than the content gives. Otherwise one transaction with changed headers would travel as several messages, and no relay would see that a neighbour has already sent it.
- **Architecture §3.1:** `is_block_known`, `is_transaction_known` and `snake_chain_tail_sequence` are removed; the mapping needs none of them.

## Acceptance Criteria

Adapted to the ratified decisions.

**AC1: Mapping.** Each row of the three tables is built, in one place, with a `match` that does not compile when an outcome is added. No outcome is logged as dropped because the radio is missing.

**AC2: Loop.**
1. The loop serves the deadline, a command and the radio, in this order when several are ready. Each blockchain call gives the next deadline.
2. The loop never waits for the radio. What finds a full queue is dropped, counted by kind and logged.
3. `after_call` follows each state-changing call, also those from the radio.
4. A radio that did not start is reported once as an error. The node then goes on without it.

**AC3: Blockchain.** The two calls of D6, without a change of state; the second gives the test of the caller every held block at the sequence and whether it is accepted (DEC-723). Accepted is true for an accepted side block, a held block that was judged, and the founder's #0 and #1; false for an unchecked side block and an unknown one. Both join the replay with a digest.

**AC4: Radio library.**
1. Items of the mempool request have 4 B; the largest request fits into one packet with each scheme. The radio no longer takes a waiting transaction for the answer (D11).
2. The application can build a transaction message without computing a checksum itself, and can read the CRC32C of a block message and the items and parts of a request.
3. A block handed over without accepted signatures is collected again when it is heard, and its packets are not asked for (D13).
4. A new parameter set takes effect for decisions made after it; running deadlines stay.
5. A block reported as stored but not to be relayed is not sent on, and point 3 holds for it (D9).

**AC5: Parameters.** The runtime implements `ConfigChangeSink` for ID 11 to 19 and publishes only a set that differs. After a restart the radio uses the stored configuration. The defaults have one source, the registry. When a tentative configuration is discarded, the radio returns to the defaults.

**AC6: Board.**
1. The firmware finds the kind of board at the start, within a time limit, and takes pins and oscillator from it (D12); the log names the board. If no radio answers, AC2 point 4 applies. Core 0 hands identifier and seed to Core 1, which starts the radio and hands back the reference.
2. The build fails if `MAX_BLOCK_SIZE > RADIO_MAX_MESSAGE_SIZE − 13` (1024) or if the storage has fewer slots than `MAX_BLOCKS` (1161).
3. `CORE1_STACK` is at least 1.25 times the deepest task on Core 1. `footprint.py` checks this (758).
4. The feature `radio-footprint`, its source file and its rows are gone; the radio is measured in the node itself.

**AC7: Budget.** `footprint.py` for the three schemes. Margins against the goals above; if one is missed, the Project Lead decides before the review.

**AC8: Shown on the computer.** Two runtimes connected by a test radio: node #0 founds the chain, the second receives both blocks and becomes Ready, a transaction reaches the other node and then a block, a lost block is fetched by request.

**AC9: Shown on two boards,** and point 0 on one board of each kind.
0. Before the rest of AC6 is built: the check of D12 names the right board after ten restarts and after one power-up (ten before; the Project Lead accepted one on 2027-01-02, because each check starts with a reset of the chip). **Restarts shown 2027-01-02** on both kinds (2754, 3094, 6953: no wrong answer); power-up on 2754 and 3094. Done.
1. Radio example on both: blocks of 11 packets arrive complete in both directions, and when both send at once each finds the channel busy and sends later (1253). **Shown 2027-01-02** with 2754 and 6953: 36 of 36 blocks complete, channel busy 37 times.
2. Two nodes: node #0 founds a chain, the other receives both blocks and becomes Ready; a later block arrives and is accepted.
3. One hour: no reset, no stack overrun (painted stack of both cores).

 Recorded: how many messages of each kind were dropped, and the effect of a flash erase on the radio, because it stops Core 1.

**AC10: Knowledge base,** in the same pull request: the places listed in the Dev Notes.

### Tests and mutants (DEC-592)

| AC | Test | Mutant it has to kill |
|---|---|---|
| 1 | one test for each row of the tables | the row reports nothing; another result |
| 1 | `Unstorable`, then the same block again: stored | `AlreadyHaveMessage` after `Rejected` |
| 1 | duplicate of an unchecked block: no answer | the flag ignored |
| 1 | released block: reported, not sent | `send_message` |
| 1 | Deferred transaction: nothing reported | relayed |
| 1 | header with another sequence or anchor, for a block and each kind of transaction; a complex one with both kinds of inputs, the lowest reference once in each; one without inputs, whatever its header says: no call, nothing reported | the header not compared; the first or the highest reference; UTXO inputs left out |
| 2.1 | all three ready: this order; constant traffic: each deadline is served; no deadline due: the radio is served | radio first; command after radio |
| 2.2 | a radio that never empties its queues: deadlines, commands and incoming messages are still served, the counters rise | waiting for room; the drop not counted |
| 3 | the founder's #0 and #1; an unchecked side block | genesis does not set the flag; the flag ignored |
| 3 | two blocks at one sequence | the first one taken without the test |
| 1 | parts of an unchecked side block: sent, also while Collecting; an unchecked and an accepted block with the same CRC32C: parts of the accepted one | only accepted blocks; only in Ready; the first one found |
| 1 | a block stored while Collecting: not relayed, and a request for another block is not passed on; the block that makes the node Ready: relayed (D9) | relayed in each phase; the phase before the call |
| 4.1 | largest request of each scheme; a waiting transaction and a request | 8 B items; the old rule |
| 4.3 | such a block heard again with a gap: no request; heard complete: handed over again; an unknown block with a gap: a request | the flag ignored; packets dropped; no request at all |
| 4.4 | change while a deadline runs | deadline computed again; old value kept |
| 4.5 | a block reported as not to be relayed, then heard again with a gap: nothing sent, no request | relayed; collected with requests |
| 5 | same values again: nothing published | always published |
| 5 | tentative configuration discarded: defaults published | no call of the sink, as today |
| 6.1 | no radio answers: the check ends in its time limit, one error, the node runs | waiting without an end |
| 6.2 | the check with a smaller size fails the build | no check |
| 6.3 | `footprint.py` with a stack of 8 KiB fails | the task not found counts as 0 |

## Tasks / Subtasks

- [x] **T0** All decisions ratified (DEC-717 to DEC-732), criteria adapted, Story 12.19 and the new owners in `deferred-work.md`
- [x] **T1** Radio library (AC4): packets of a held block (D13), a block stored but not relayed (D9), request items, constructors and readers, parameters through a `Watch`
- [x] **T2** Blockchain (AC3): the two calls, with their replay records; the flag at genesis
- [x] **T3** Runtime (AC1, AC2, AC5): mapping, loop, sink; tests with a test radio (AC8)
- [x] **T4** Board (AC6): first the check for the kind of board, tried on one of each (AC9 point 0); then the start across the cores, build checks, stack; `radio-footprint` removed
- [x] **T5** `check.sh`: `device` names a radio device; `footprint.py` and its gate (AC7)
- [ ] **T6** Runs on the two boards (AC9); the example first, it needs nothing of this story
- [x] **T7** Knowledge base, deferred work; search for old wording (DEC-624)
- [ ] **T8** Effect of the decisions (DEC-680), test ledger, mutants seen to fail (DEC-679), gates log, reviewers, review page (DEC-682)

## Dev Notes

**Where things are**
- `crates/moonblokz-node-runtime/src/lib.rs`: `run` with its `select`; `tick`, `relay_stored`, `request_replenishment`, `found_chain`; tests in `tests.rs` (`poll_once`, `MemoryBackend`)
- `crates/moonblokz-blockchain/src/api/query.rs`: `active_block`, the pattern for the second call of D6; `blocks.rs`: `find`, `FLAG_SIGNATURES_ACCEPTED`
- `crates/moonblokz-radio-lib/src`: `messages/radio_message.rs` (`add_transaction_with`, `add_mempool_item`, `MempoolIterator`, `is_reply_to`), `lib.rs` (`RadioConfiguration`, `initialize_common`), `relay_manager.rs`, `tx_scheduler.rs`, `rx_handler.rs`
- `firmware/moonblokz-node-rp2040/src`: `main.rs`, `radio_footprint.rs` (pins and settings of one kind of board; the other one is in `examples/moonblokz-radio-embedded-test`)

**Traps**
- **Stack and RAM.** The blockchain calls run out of line so that their buffers are gone before the next call (12.1 AC7). Keep this for each new call with a 2 KB buffer. A message held across an `await` is static RAM: hold one, not two.
- **One outcome, two messages.** `AcceptedAndSendSupport` and `AcceptedAndSendReDisseminatedTx` report the block and send something. The transaction has to be read before the next call into the blockchain.
- **The CRC32C of a transaction** covers its payload. A receiver drops a message whose value is wrong, without a sign at the sender.
- **`receive_message` in a `select`** is dropped and created again in each round. No message may be lost by this; a test shows it.
- **The sink is called inside a blockchain call.** It may only publish, never wait. `discard_tentative` (`moonblokz-configuration/src/lib.rs`) does not call it today, so the radio would keep the values of a configuration the node has dropped.
- **The test board** (2754) has transmitted the radio example of 12.16, which is older than 12.17; the packet format has changed since. Both boards get the same build. The example takes the pins of the module only for the identifiers 2754 and 6953; if the second board has another one, it has to be added first.

**Rules that apply here**
- `#![forbid(unsafe_code)]` in runtime and radio library, no heap. Start cargo in the folder of the crate.
- A new public call joins the replay: record kind and outcome code in `bench_inputs.rs` and `replay.rs`, and the list in `the_variant_reaches_its_answers`. No log line contains the node's own identifier.
- FR66: the runtime keeps no copy of blockchain state.
- None of the decisions is in the scope of the formal model (DEC-509).

**Not in this story**
- Timing list: 12.19 (DEC-717). Four boards: 12.12. Load, long checks and airtime with many nodes, and the cost of a question the radio left out (1297), and how fast the mempool requests fill a gap (DEC-729): 12.11.
- Local commands 12.9, introspection 12.10, genesis recovery 12.7, vote target 12.8, duty cycle 13.3.

**Moved to 12.19:** deferred work 1010, 1133, 1137, 1147, 1181, the FR40 scan at a reference about `W` deep (E10-1) and the address query over a full window (E10-5), on the bench of 12.5, three schemes.

**From earlier stories.** 12.17: inside the radio library full queues lose nothing that can wait, and one outgoing place is the application's. 12.16: a test has to be seen to fail once. 12.5: figures from the board and from the emulator are not mixed.

**Knowledge-base scope.** Operating model: the row "Tick — mempool replenishment" and the rows whose outcome goes to the radio. PRD FR1 (D9), FR14 (D8), FR42 (D7). Architecture §3.1 and the runtime part. Radio algorithm: mempool request, answers, parameters. Radio implementation. System constraints §3.2: the radio rows. Configuration specification §10.2: built. Risk register AR-024: the answer is built.

### References

- `_bmad-output/planning-artifacts/epics.md`, Stories 12.6, 12.11, 12.12
- `_bmad-output/reviews/story-12-6-create/`
- `_bmad-output/implementation-artifacts/12-17-external-interface-and-buffer-sizes-of-the-radio-library.md`
- `_bmad-output/implementation-artifacts/deferred-work.md`, entries 758, 933, 1010, 1012, 1024, 1037, 1044, 1073, 1133, 1137, 1147, 1161, 1181, 1253, 1297
- PRD FR1, FR10, FR13, FR14, FR19, FR26, FR42, FR43, FR46, FR66
- Decisions DEC-229, 313, 377, 463, 530, 591, 605, 612, 618, 688, 691, 701, 702, 706, 707, 714, 715, 716, 717, 718, 719, 720, 721, 722, 723, 724, 725, 726, 727, 728, 729, 730, 731, 732

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6

### Debug Log References

- `_bmad-output/reviews/story-12-6-create/`: simulation of D7 and D13, board check and radio example (AC9 points 0 and 1), trial with two nodes (AC9 points 2 and 3)

### Completion Notes List

- Story context created 2027-01-02 (create-story).
- **T1, radio library.** As decided. 13 deliberate faults, all found.
- **T2, blockchain.** The digest of the replay (`rerun.rs`) changed on purpose: the two new questions are in it; without them the old value comes out. 8 deliberate faults, all found.
- **T3, runtime.** All of the mapping is in `bridge.rs`. A block that came early and is held back is checked already, so it is answered with `AlreadyHaveMessage` and reported as new when it is released. 33 deliberate faults, all found.
- **T4, T5, board and budget.**
  - The loop has one `await`. With a second one the compiler built the 90 KB future of `run` on the stack (poll frame 181 KB); `footprint.py` catches this.
  - A message stays in the radio's queue until the function that serves it takes it out (`ready_to_receive`, `try_receive_message`). This keeps 2 KB out of both tasks and brings the receive task from 18 752 to 13 048 B.
  - Margins for 1 000 nodes: 74 299 / 51 538 / 38 428 B (schnorr / bls-min-sig / bls-min-pk), goals 50 / 25 / 25 KB. Flash 353 444 / 416 568 / 413 192 B. Core 1 needs 16 310 of its 16 384 B, so 74 B are left to the gate; a larger stack costs RAM one to one.
  - Build checks seen to fail: a storage of 655 slots too few (linker), a radio message one byte too short (compiler), `CORE1_STACK` of 8 KiB and a radio task that was not found (`footprint.py`).
- **Not tested, with the reason:** the time limit when no radio answers (needs a board without a radio; both boards have one); `Unreadable` at a block request (the same arm as `NotAvailable`); the newest parameters when a complete block waited for room (one relay time).
- **Left as it is:** `SCORING_MATRIX_DEFAULT` of the radio library, used by its examples and tests only; the node takes the registry's value.

### Review (three independent reviewers, 2027-01-02)

| Finding | Result |
|---|---|
| A block stored and then found invalid in the same call (comparison of branches) was reported as new and relayed, and could go round without end | real, corrected: `has_accepted_signatures` says `None` for a block that is not held, and nothing is reported of it |
| A complete block that waited for room was judged by old parameters | real, corrected |
| `footprint.py` passed if it had measured no radio task | real, corrected |
| Without a radio two errors in the log instead of one | real, corrected: the cause is a warning |
| README of the runtime, a command in `AGENTS.md`, old wording in five documents, four status cells of the register | corrected |
| A block heard before `/G_` makes the genesis impossible | real, not in any decision: deferred work, owner 12.7, for the Project Lead |
| Three small losses of whole-block requests | deferred work, owner 12.11 |
| A released block is not relayed; a request for parts fails the checksum test | wrong: the own identifier counts as unknown sender; the test is made for blocks and transactions only |
| Found by the bench check, not by a reviewer: the two build checks stood in `profile.rs`, which the bench's program for the computer also uses, so that no longer built | corrected: they are in `build_checks.rs` |
| A created block can be lost at a full queue | the accepted cost of DEC-720 |

### Effect of the decisions (DEC-680)

Cases whose answer changes and that the text of the decision does not name. For the Project Lead.

| Decision | Case |
|---|---|
| DEC-724 | A block the node refused also enters the memory: its missing packets are not asked for either, until newer blocks push it out (20 places in the medium profile). FR19 still asks for it whole |
| DEC-724 | Unchecked blocks share these places with accepted ones, so an accepted block is forgotten sooner; the radio then asks the node again, one flash read |
| DEC-722 | Accepted includes blocks whose signatures the FR3 pass takes on trust when a node joins |
| DEC-722 | The flag is in RAM. After a restart or a return to Collecting, blocks beside the chain count as not accepted again and are collected again when heard |
| DEC-726 | Nothing is reported of a block that the same call deleted as invalid |
| DEC-730 | The node also runs without its radio if the chip answers the check but does not start within 2 s |
| none | A foreign block heard before `/G_` stops the genesis (see above) |

### File List

- AGENTS.md
- _bmad-output/implementation-artifacts/12-6-radio-and-nextcall-loop.md (new)
- _bmad-output/implementation-artifacts/deferred-work.md
- _bmad-output/implementation-artifacts/sprint-status.yaml
- _bmad-output/planning-artifacts/epics.md
- _bmad-output/reviews/story-12-6-create/README.md (new)
- _bmad-output/reviews/story-12-6-create/board/at-once.txt (new)
- _bmad-output/reviews/story-12-6-create/board/board.rs (new)
- _bmad-output/reviews/story-12-6-create/board/first.py (new)
- _bmad-output/reviews/story-12-6-create/board/main.patch (new)
- _bmad-output/reviews/story-12-6-create/board/picoboot.py (new)
- _bmad-output/reviews/story-12-6-create/board/two_boards.py (new)
- _bmad-output/reviews/story-12-6-create/parts.py (new)
- _bmad-output/reviews/story-12-6-create/parts.txt (new)
- _bmad-output/reviews/story-12-6-create/parts_probe.py (new)
- _bmad-output/reviews/story-12-6-create/two-nodes/build.py (new)
- _bmad-output/reviews/story-12-6-create/two-nodes/two_nodes.py (new)
- check.sh
- crates/moonblokz-blockchain/src/api/genesis.rs
- crates/moonblokz-blockchain/src/api/outcomes.rs
- crates/moonblokz-blockchain/src/api/query.rs
- crates/moonblokz-blockchain/src/api/tests/bench_inputs.rs
- crates/moonblokz-blockchain/src/api/tests/bench_inputs/parity.rs
- crates/moonblokz-blockchain/src/api/tests/query.rs
- crates/moonblokz-blockchain/src/api/tests/rerun.rs
- crates/moonblokz-blockchain/src/api/tests/rules.rs
- crates/moonblokz-blockchain/src/api/tests/switch.rs
- crates/moonblokz-chain-types/src/chain_config.rs
- crates/moonblokz-chain-types/src/transaction.rs
- crates/moonblokz-configuration/src/lib.rs
- crates/moonblokz-configuration/src/tests.rs
- crates/moonblokz-node-runtime/Cargo.toml
- crates/moonblokz-node-runtime/README.md
- crates/moonblokz-node-runtime/src/bridge.rs (new)
- crates/moonblokz-node-runtime/src/lib.rs
- crates/moonblokz-node-runtime/src/parameters.rs (new)
- crates/moonblokz-node-runtime/src/tests.rs
- crates/moonblokz-node-runtime/src/tests/radio.rs (new)
- crates/moonblokz-radio-lib/examples/moonblokz-radio-embedded-test/src/main.rs
- crates/moonblokz-radio-lib/examples/moonblokz-radio-std-test/src/main.rs
- crates/moonblokz-radio-lib/src/lib.rs
- crates/moonblokz-radio-lib/src/messages/mod.rs
- crates/moonblokz-radio-lib/src/messages/radio_message.rs
- crates/moonblokz-radio-lib/src/relay_manager.rs
- crates/moonblokz-radio-lib/src/rx_handler.rs
- crates/moonblokz-radio-lib/src/test_support.rs
- crates/moonblokz-radio-lib/src/tx_scheduler.rs
- crates/moonblokz-radio-lib/src/wait_pool.rs
- crates/moonblokz-storage/src/backend_rp2040.rs
- firmware/moonblokz-node-rp2040/Cargo.toml
- firmware/moonblokz-node-rp2040/README.md
- firmware/moonblokz-node-rp2040/memory.x
- firmware/moonblokz-node-rp2040/src/build_checks.rs (new)
- firmware/moonblokz-node-rp2040/src/bin/bench.rs
- firmware/moonblokz-node-rp2040/src/main.rs
- firmware/moonblokz-node-rp2040/src/profile.rs
- firmware/moonblokz-node-rp2040/src/radio.rs (new)
- firmware/moonblokz-node-rp2040/src/radio_footprint.rs (deleted)
- firmware/moonblokz-node-rp2040/src/replay.rs
- firmware/moonblokz-node-rp2040/tools/footprint/footprint.py
- firmware/moonblokz-node-rp2040/tools/footprint/probe/build.rs
- firmware/moonblokz-node-rp2040/tools/footprint/probe/src/main.rs
- moonblokz-info/moonblokz-algorithmic-risk-register.md
- moonblokz-info/moonblokz-blockchain-architecture.md
- moonblokz-info/moonblokz-blockchain-operating-model.md
- moonblokz-info/moonblokz-blockchain-prd.md
- moonblokz-info/moonblokz-configuration-specification.md
- moonblokz-info/moonblokz-decision-register.md
- moonblokz-info/moonblokz-radio-algorythm.md
- moonblokz-info/moonblokz-radio-implementation.md
- moonblokz-info/moonblokz-system-constraints.md
- tools/moonblokz-radio-simulator/src/simulation/node_task.rs

## Change Log

- 2027-01-02: story created, decisions DEC-717 to DEC-732 ratified.
- 2027-01-02: T1 to T5 and T7 built; three reviewers, corrections. Open: the run with two nodes (T6) and the review page (T8).
