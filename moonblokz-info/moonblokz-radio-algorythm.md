# MoonBlokz Radio Algorithm Model

## Purpose of This Document

This document provides a formal, algorithm-oriented description of the current MoonBlokz radio behavior as implemented in `moonblokz-radio-lib`.

Its purpose is to capture:

- the formal runtime pipeline used by the library,
- the current message and packet model,
- the actual implemented message set,
- the echo-mapping and connection-matrix update behavior,
- the TX scheduling and radio-device control rules,
- the RX reassembly, duplicate suppression, and recovery flows,
- the wait-pool scoring and relay timing rules,
- and the exact limits of what the current codebase still does not define.

This file is the **primary knowledge-base document for the current formal radio behavior**.

- Use [moonblokz-radio-concept.md](./moonblokz-radio-concept.md) for the higher-level explanation of goals, trade-offs, and architectural meaning.
- Use [moonblokz-radio-implementation.md](./moonblokz-radio-implementation.md) for public API details, feature flags, backend behavior, memory profiles, and engineering implications.

## Source Basis

This document is grounded primarily in the current `moonblokz-radio-lib` codebase, especially:

- `moonblokz-radio-lib/Cargo.toml`
- `moonblokz-radio-lib/src/lib.rs`
- `moonblokz-radio-lib/src/messages/radio_message.rs`
- `moonblokz-radio-lib/src/messages/radio_packet.rs`
- `moonblokz-radio-lib/src/tx_scheduler.rs`
- `moonblokz-radio-lib/src/rx_handler.rs`
- `moonblokz-radio-lib/src/relay_manager.rs`
- `moonblokz-radio-lib/src/wait_pool.rs`
- `moonblokz-radio-lib/src/radio_devices/*`

Where article-era descriptions and the current code differ, this file treats the code as authoritative.

## Scope and Limits

This file captures the algorithmic structure explicitly visible in the current library, including:

- compile-time feature gates that shape behavior,
- the queue-backed runtime pipeline,
- current message-type definitions,
- packet fragmentation and selective retransmission behavior,
- connection-matrix maintenance,
- adaptive relay scoring,
- query/reply handling,
- duplicate suppression,
- packet- and message-level CRC validation,
- and reactive fragment recovery.

It does **not** attempt to define:

- the full higher-level blockchain consensus algorithm,
- the simulator’s full network model,
- undocumented future message types,
- or any final protocol evolution not currently visible in the code.

## Core Terminology Used in This Document

To stay aligned with the companion radio files, this document uses the following terms consistently:

- **RadioMessage** — the higher-level logical message representation.
- **RadioPacket** — the fixed-size wire-level transmission unit.
- **Connection matrix** — the local directional link-quality matrix.
- **Wait pool** — the bounded delayed-relay store.
- **Message connections** — the best-known propagated coverage vector attached to a wait-pool message.
- **Relay score** — the score indicating how much this node can improve message reach.
- **Activation time** — the future instant when a queued relay becomes eligible for transmission.

## Algorithmic Problem Statement

The current radio library must solve the following combined problem:

1. accept logical application messages,
2. convert them into radio packets when necessary,
3. coordinate physical send/receive/CAD behavior through a single radio device,
4. reconstruct multi-packet messages on the receive side,
5. detect duplicates and already-known content,
6. consult application-layer processing outcomes,
7. relay or reply only when the node adds useful value,
8. recover missing fragments reactively,
9. and do all of this with bounded queues and deterministic resource use.

## Section A — Compile-Time and Runtime Structural Rules

## A1. Feature exclusivity rules

Exactly one radio-device feature must be active:

- `radio-device-echo`
- `radio-device-rp-lora-sx1262`
- `radio-device-simulator`

Exactly one memory configuration feature must be active:

- `memory-config-small`
- `memory-config-medium`
- `memory-config-large`

Compilation fails if these exclusivity rules are violated.

## A2. Core compatibility constants

The library defines these protocol-visible size constants:

- `RADIO_PACKET_SIZE = 215`
- `RADIO_MAX_MESSAGE_SIZE = 2028` (2013 until Story 12.4; DEC-419)
- `RADIO_MULTI_PACKET_MESSAGE_HEADER_SIZE = 13`
- `RADIO_MULTI_PACKET_PACKET_HEADER_SIZE = 15`
- `RADIO_MAX_PACKET_COUNT = ceil((RADIO_MAX_MESSAGE_SIZE - 13) / (RADIO_PACKET_SIZE - 15))` = 11

These values directly shape fragmentation and interoperability.

## A3. Memory-profile-dependent structural limits

The library currently uses compile-time memory profiles, and those profiles change the capacities of the connection matrix, packet buffers, wait pools, duplicate cache, and runtime queues.

That fact is algorithmically important because it means some behavior is capacity-shaped at build time rather than fully dynamic at runtime.

However, the exact per-profile capacities are implementation-facing configuration data rather than core algorithm flow. For the current concrete capacities in the small, medium, and large profiles, use [moonblokz-radio-implementation.md](./moonblokz-radio-implementation.md).

The RX state queue size is currently fixed at 20.

Small queues do not change what is sent, only when: a full queue loses nothing that can wait (B3, D3, F1, F6, F9; DEC-701). Lost are: a message of one packet, such as a support, when the incoming queue is full; the lowest-scoring relay when the wait pool is full; an echo reply pushed out of its full pool when the outgoing queue is full too (DEC-713); a message among the fragments when their buffer is full (F4).

## Section B — Public Runtime Pipeline

## B1. Task model

The library spawns three async tasks:

1. `radio_device_task`
2. `tx_scheduler_task`
3. `rx_handler_task`

These tasks are connected by channels created during `RadioCommunicationManager::initialize`.

## B2. Initialization algorithm

`RadioCommunicationManager::initialize_common` performs the following steps:

1. receive a `RadioConfigurationWatch`, `Spawner`, `RadioDevice`, node ID, and RNG seed,
2. take the set of parameters from the watch; without one initialization fails,
3. spawn the radio device task,
4. spawn the TX scheduler task,
5. spawn the RX handler task,
6. store channel handles in manager state,
7. transition the manager from `Uninitialized` to `Initialized`.

If any task spawn fails, initialization fails with a specific `RadioInitError`.

A newer set of parameters counts for what the tasks decide after it came; deadlines that run already stay (DEC-727).

## B3. Application-facing runtime flow

### Sending

1. application calls `send_message(message)`,
2. the message is inserted into `outgoing_message_queue` via `try_send`,
3. if the queue is full, the call fails with `SendMessageError::ChannelFull(message)`, which gives the message back. The library leaves one place to the application (F1, DEC-702).

### Receiving

1. application awaits `receive_message()`, or `ready_to_receive()` and then calls `try_receive_message()`,
2. receives either:
   - `IncomingMessageItem::NewMessage(RadioMessage)`
   - `IncomingMessageItem::CheckIfAlreadyHaveMessage(message_type, sequence, payload_checksum)`

### Reporting result

1. application calls `report_message_processing_status(result)`,
2. result is enqueued into `process_result_queue`; if that is full, the result comes back in the same way,
3. RX handler and relay manager consume it to decide relay/reply behavior.

## Section C — Current Message Model

## C1. Implemented message types

The current `MessageType` enum contains exactly these values:

1. `RequestEcho`
2. `Echo`
3. `EchoResult`
4. `RequestFullBlock`
5. `RequestBlockPart`
6. `AddBlock`
7. `AddTransaction`
8. `RequestNewMempoolItem`
9. `Support`

## C2. Message header rules

All messages begin with:

- byte 0: message type
- bytes 1..5: sender node ID

Some message types also carry:

- bytes 5..9: sequence or anchor sequence
- bytes 9..13: payload checksum or sender-specific extra field depending on type (for `Support`, the supporter node ID; `Support` has no payload checksum)

## C3. Packet header rules

All packets begin with the same logical message header. A packet of an unknown type, or one shorter than the fixed part of its type, is dropped on arrival: it registers no sender.

For multi-packet messages (`AddBlock`, `AddTransaction`), packet-local metadata follows:

- byte 13: total packet count
- byte 14: packet index

## C4. Single-packet vs multi-packet model

### Multi-packet messages in current code

Only these message types use the multi-packet path:

- `AddBlock`
- `AddTransaction`

### Single-packet messages in current code

All other message types are treated as single-packet messages.

Notably, the current codebase does **not** define a separate `RequestTransactionPart` message type yet, even though some earlier summaries described one. This should be read as a **not-yet-implemented** part of the protocol rather than as proof that the concept was abandoned.

## C5. Current constructor-level message semantics

### `RequestEcho`

Constructed with sender node ID only.

### `Echo`

Carries:

- sender node ID
- target node ID
- link quality

### `EchoResult`

Carries a list of items of the form:

- neighbor node ID
- send link quality
- receive link quality

Each item is 6 bytes and must fit in a single packet.

### `RequestFullBlock`

Carries:

- sender node ID
- requested block sequence
- hash of the requested block (32 B)

It is 41 B long; a request of any other length is dropped as malformed. Two requests are the same only if sequence and hash agree: on another branch there can be another block with the same sequence (DEC-706). It carries no payload checksum.

### `RequestBlockPart`

Carries:

- sender node ID
- block sequence
- payload checksum
- count of requested packet indices
- list of requested packet indices

### `AddBlock`

Carries:

- sender node ID
- sequence
- CRC32C payload checksum
- block payload bytes

The block bytes fit at most `RADIO_MAX_MESSAGE_SIZE − 13 = 2015` B, exactly the reference block capacity `MAX_BLOCK_SIZE = 2015` B, so a maximal block goes through `add_block_with` in 11 packets (DEC-419; built in Story 12.4, which closed the 2001–2016 B slice panic recorded by Story 6.15). `RADIO_MAX_MESSAGE_SIZE` is compatibility-critical: every node of a mesh runs the same value. radio-lib has no chain-types dependency, so the two numbers are tied by radio-lib's tests (a 2015 B round-trip); the build-time check `MAX_BLOCK_SIZE ≤ RADIO_MAX_MESSAGE_SIZE − 13` is in the board's firmware (`src/build_checks.rs`, built in Story 12.6), not in the node runtime, which also exists with larger blocks for the simulator (DEC-429).

### `AddTransaction`

Carries:

- sender node ID
- anchor sequence: the lowest block that the transaction refers to (DEC-731). For a complex transaction this is the lowest of the anchors of its balance inputs and the blocks of its UTXO inputs; one without inputs is never sent
- payload checksum, computed by `add_transaction_with`
- transaction payload bytes

### `RequestNewMempoolItem`

Carries:

- sender node ID
- zero or more items of 4 B, each the `hash_crc32` (FR30, FR43) of a transaction that the sender holds (DEC-728)

The constructor is currently named `get_mempool_state_with`, even though the message type is `RequestNewMempoolItem`.

### `Support`

Carries the header (type, sender, sequence, supporter; 13 B) ‖ proposer `u32` ‖ `deviation_block_hash` 32 B ‖ signature over `"MBSUP" ‖ proposer ‖ deviation_sequence ‖ deviation_block_hash` (45 B signed content: little-endian `u32` proposer and sequence, [ADR-015](./blockchain-adrs/ADR-015-approval-subgroup-selection.md) §Encodings, DEC-218), 113 / 97 / 145 B with Schnorr / `bls-min-sig` / `bls-min-pk`, one packet each (DEC-187, built in Story 6.5; per-scheme sizes DEC-251, built in Story 6.17). The constructor `support_with` refuses a signature that would make the message exceed one packet (`MessageError::MessageSizeOverflow`). Bytes `[5..len)` (sequence, supporter, proposer, hash, signature) are the hop-invariant body, served by `support_body()`, that the node runtime passes to the blockchain's `receive_support` (DEC-229).

The specified `TwinVote` (0x0A) was withdrawn (DEC-276, withdrawing DEC-202), and since DEC-503 a twin conflict has no approval round, so it sends no support of its own.

## C6. Message reply relationships currently implemented

`RadioMessage::is_reply_to` currently defines these reply relationships:

- `Echo` replies to `RequestEcho` when sender node IDs match,
- `AddBlock` replies to `RequestFullBlock` when sequence matches; the radio does not compute the hash of a block, so a request for another block of that sequence has to be repeated,

A mempool request has no reply in this sense (DEC-728): each one reaches the blockchain, which limits its answers itself (FR43). No other message types currently participate in `is_reply_to` matching.

## Section D — TX Scheduler Algorithm

## D1. Main loop

The TX scheduler asynchronously selects between:

- next outgoing message from `outgoing_message_queue`,
- RX state updates from `rx_state_queue`.

## D2. RX-state-aware delay rule

The scheduler tracks two time constraints:

- time since last full message transmission,
- any receive-side delay timeout caused by in-progress foreign multi-packet reception.

Before sending a new message:

1. compute remaining inter-message delay,
2. compute remaining RX-state delay,
3. take the maximum of the two,
4. add a random delay up to `tx_maximum_random_delay`. It is drawn once per message and also applies when nothing else has to be waited for (DEC-687): nodes that answer the same event would otherwise start together,
5. wait; an RX state update meanwhile moves the end of step 2. The end of a reception that no longer holds anything back changes nothing.

A message without packets (a reply to a request for parts that do not exist) is dropped and costs no pause.

## D3. Packet send rule

Once a message is eligible:

1. compute its packet count,
2. iterate over each packet number,
3. obtain the packet via `message.get_packet(i)`,
4. wait until `tx_packet_queue` has room, taking RX state updates meanwhile, and send it there,
5. wait `delay_between_tx_packets` between packets.

No packet is dropped when the device is behind, for example on a busy channel (DEC-701). The pause counts from handing over the packet, not from the end of its transmission.

## D4. RX-state update interpretation

### `PacketedRxInProgress(packet_index, total_packet_count)`

The scheduler extends its TX delay by approximately the remaining packet count times the inter-packet delay.

### `PacketedRxEnded`

The scheduler clears the RX-induced delay immediately.

## Section E — Radio Device Layer Rules

## E1. Single-operation device invariant

The radio device layer assumes the backend can do only one of the following at a time:

- receive
- transmit
- CAD

## E2. Backend set currently implemented

The current codebase contains three backend implementations:

- `echo`
- `simulator`
- `rp_lora_sx1262`

## E3. Echo backend algorithm

1. wait for packet on TX queue,
2. immediately enqueue the same packet into RX queue with link quality 63,
3. if RX queue is full, drop the packet.

## E4. Simulator backend algorithm

1. concurrently listen for:
   - messages from the simulator input queue
   - packets from TX queue
2. if packet arrives from simulator, forward it to RX queue,
3. if packet arrives from TX queue:
   - request CAD from simulator,
   - if busy, wait `300 ms + random(0..200 ms)` and retry,
   - if clear, emit `SendPacket` to simulator.

## E5. RP2040 SX1262 backend algorithm

1. initialize SPI, pins, PHY state, and LoRa parameters,
2. enter main loop,
3. race between receive and outgoing packet availability,
4. on receive:
   - decode packet,
   - compute link quality from RSSI/SNR,
   - send `ReceivedPacket` to RX queue,
5. on transmit:
   - run CAD,
   - if busy, receive for `300 ms + random(0..200 ms)` and retry,
   - if clear, transmit packet.

The device also receives during that pause (DEC-688); received packets go to the RX queue as usual and do not extend it. A packet still arriving when the pause ends is lost. A full packet takes about 340 ms on the air at SF7 and 125 kHz, so only one that starts early in the pause gets through, and at SF8 and above only shorter ones do. Story 12.12 changes this: a packet that has begun is then received to its end, once for each pause (DEC-691). That reception works on hardware is shown there too. A device that was never initialized stays silent and lets the other tasks run.

## E6. CAD timeout workaround

On the RP2040 SX1262 backend, CAD may occasionally never complete.

The current code applies a `CAD_TIMEOUT_MS = 1000` timeout and treats timeout as failure requiring retry, after the same pause as a busy channel.

## E7. Packet CRC rules

### Optional packet-level software CRC

When `soft-packet-crc` is enabled, the RP backend adds/checks a CRC-16-CCITT packet CRC in software.

### Full-message CRC

The message layer uses CRC32C for `AddBlock` and `AddTransaction` payload integrity.

## E8. Link quality calculation algorithm

The current code implements:

1. normalize RSSI from `[-120, -30]` to `[0, 63]`,
2. normalize SNR from `[-20, 10]` to `[0, 63]`,
3. compute `quality = (3 * norm_rssi + 7 * norm_snr) / 10`.

This yields a final `0..63` quality score.

## Section F — RX Handler Algorithm

## F1. Main event loop

The RX handler asynchronously selects among:

- `rx_packet_queue_receiver.receive()`
- `process_result_queue_receiver.receive()`
- a timer for what is due first: `relay_manager.calculate_next_timeout()` or the next incomplete message (F11)
- room in the outgoing queue, signalled by the TX scheduler for each message it takes
- room in the incoming queue, while a complete message waits for it (F9)

A due relay, echo message or request for missing packets is taken out of its place only while the outgoing queue has **two** free places (DEC-701, DEC-702). Until then it stays there with its time, and no link ages for an echo request that was not sent. So one place stays free for the application, whose new block would otherwise find none. The one exception is an echo reply that is pushed out of its full pool (G7): it has no place any more, may take the last one, and is lost if there is none. Waiting for room neither blocks reception nor keeps the task running.

## F2. Single-packet receive path

When a packet has `total_packet_count() == 1`:

1. build a `RadioMessage` using `RadioMessage::from_single_packet`,
2. call `process_message(...)` immediately.

## F3. Multi-packet receive path

When `total_packet_count() > 1`:

1. drop the packet if its packet count exceeds `RADIO_MAX_PACKET_COUNT`, its index is not below the count, or its length does not fit its place: every packet but the last is full, and the last one stays within the largest message,
2. send RX state updates to `rx_state_queue`,
3. notify relay manager through `process_received_packet`,
4. reject duplicate packet index if already buffered,
5. if this is the first packet of the message:
   - check the recent-message cache, and drop the packet if the message is known,
   - if unknown, send `CheckIfAlreadyHaveMessage` to the application queue,
6. if no empty packet-buffer slot exists, evict another message group by the rule of F4,
7. store packet with arrival timestamp and link quality,
8. check whether all packets for that message are now present,
9. if complete, and as soon as the incoming queue has room (F9):
   - build a new `RadioMessage`,
   - add each packet via `add_packet`,
   - clear the fragments from the packet buffer,
   - set the sender node ID and take the link quality of the packet that came last,
   - call `process_message(...)`.

Fragments belong together when type, sequence, payload checksum **and packet count** agree; the relay sender is left out. The count is not covered by the message's identity, so a forged one collects its own group and does not disturb the assembly of the real message. It does take turns with it in F11.

## F4. Packet-buffer eviction rule

If no empty slot is available:

1. choose among the other messages, never the one the new packet belongs to (there is always another one: the buffer is larger than any message), in this order (DEC-714): an incomplete one before a complete one that waits for the application; the one asked for most often since its newest fragment (F11); the one with the oldest fragment, where a request renews the age,
2. identify its message by the rule of F3,
3. remove all buffered packets belonging to that message,
4. reuse that slot for the new packet.

## F5. Recent-message duplicate cache rule

The RX handler tracks recently received messages in a circular buffer of:

- message type
- sequence
- payload checksum
- whether the application has accepted the signatures (DEC-724)

This cache is checked for the first packet of new multi-packet messages. Packets of an accepted block are dropped. A block that was only handed over is collected again when it is heard, but its missing packets are not asked for (F11).

F5, F6 and the cache part of F10 work for **blocks only**: a transaction carries an anchor sequence, which is not a sequence of its own, and the code gives none for it. For transactions of several packets they would save no airtime, because the wait pool already recognises copies (DEC-708).

## F6. Application duplicate-check rule

If the recent cache does not already know a multi-packet block:

1. extract `(message_type, sequence, payload_checksum)` from the packet,
2. send `IncomingMessageItem::CheckIfAlreadyHaveMessage(...)` to the application, but only if a place for a message stays free in the incoming queue; otherwise the question is left out and the block is assembled.

The application may later answer with `MessageProcessingResult::AlreadyHaveMessage(...)`, which causes all buffered fragments of that message to be dropped and the duplicate cache to be updated.

**What counts as held** (DEC-707): only a block whose signatures the application has accepted. It does not answer for a block that it holds but has not checked: sequence and checksum can be forged, and a forged block would hide the real one (AR-024).

## F7. Message-level CRC validation rule

In `process_message(...)`, the RX side validates full payload CRC for:

- `AddBlock`
- `AddTransaction`

If `check_payload_checksum()` fails, the message is dropped.

## F8. Relay-manager interaction rule

After CRC validation:

1. call `relay_manager.process_received_message(message, link_quality)`,
2. interpret result:
   - `None` → no immediate relay action,
   - `SendMessage(reply_or_generated_message)` → send to outgoing queue,
   - `AlreadyHaveMessage` → do not forward to application.

## F9. Application delivery rule

If the message type is one of:

- `AddBlock`
- `RequestFullBlock`
- `RequestBlockPart`
- `AddTransaction`
- `RequestNewMempoolItem`
- `Support`

and relay manager did not declare it already known, enqueue `IncomingMessageItem::NewMessage(message)` for the application.

While the incoming queue is full, a complete message of several packets stays among the fragments (DEC-701). It is handed over once, when there is room, the one that has been complete for longest first; packets of it heard meanwhile are duplicates, and nobody is asked for it. A full buffer gives it up only when it holds nothing incomplete to drop (F4). A message of one packet is lost.

A block that was handed over enters the cache of F5 at once, without accepted signatures, whatever the application makes of it. So the missing packets of a block that the application refused are not asked for either, until the entry is displaced by newer ones.

## F10. Processing-result feedback rule

When a `MessageProcessingResult` arrives:

- `NewBlockAdded` with accepted signatures and `NewTransactionAdded` clear all fragments with the identity of the message and are forwarded; such a block is also stored in the recent-message cache (F5),
- `NewBlockAdded` without accepted signatures is only forwarded: the packets of another block with the same identity are still received (DEC-707), but not asked for (DEC-724),
- `AlreadyHaveMessage` clears buffered fragments and updates recent-message cache,
- all other results are forwarded into `relay_manager.process_processing_result(...)`.

## F11. Missing-fragment rule

Each incomplete message has its own time (DEC-703): it is due when one retry interval has passed since its newest fragment or its last request, whichever is later (the interval counts as at least 1 second). For a message that is due:

1. if it was requested three times without a new fragment, drop it,
2. otherwise count one round; that is all for a transaction, for whose parts there is no request, and for a block that the application got already (DEC-724),
3. for a block construct `RequestBlockPart` with all missing packet indices and enqueue it into `outgoing_message_queue`, under the rule for room in F1.

Each buffered fragment carries the number of requests since it arrived; the count of a message is the lowest of its fragments, so a new fragment restarts it. A block that nobody has costs three requests (DEC-689). The number three is an estimate. A complete copy can still arrive later.

## Section G — Relay Manager Algorithm

## G1. Core state

`RelayManager` maintains:

- `connection_matrix`
- `connection_matrix_nodes`
- `connected_nodes_count`
- `wait_pool`
- `echo_responses_wait_pool`
- `relayed_requests`
- `next_echo_request_time`
- optional `echo_gathering_end_time`
- echo timing parameters
- own node ID
- RNG state

## G2. Connection matrix encoding

Each matrix cell is a `u8`:

- lower 6 bits = link quality
- upper 2 bits = dirty counter

`MAX_DIRTY_COUNT = 3`.

## G3. Node tracking rule

`connection_matrix_nodes` maps matrix indices to node IDs. Only the first `connected_nodes_count` places are in use; the others match no node, not even node #0.

If a new node is discovered when the matrix is full, the library may replace the currently weakest sender-visible node if the new node’s most recent quality is stronger. A node that has not reported our link to it counts with the quality measured here. Row and column of the replaced node are cleared; of the new one only the quality just measured is known. A message from a node that finds no place is still recognised as a copy of a waiting one.

## G4. Timed task rule

`RelayManager::process_timed_tasks()` performs one of these actions, in order:

1. periodic echo request generation,
2. echo gathering completion and `EchoResult` generation,
3. of the activated wait-pool relays and the due echo responses the one that is due for longest.

A request for missing packets (F11) that is due for longer than all of these goes before them. So with a full outgoing queue none keeps another waiting for ever.

## G5. Periodic echo request algorithm

The first request comes at a random time within 60 s after the start, a constant in the code (DEC-704): a node relays only over links it has measured, and one exchange teaches both sides their link, so each new node asks once, early. It is random because nodes start together after a power cut.

When `Instant::now() >= next_echo_request_time` and there is room (F1):

1. draw a random echo interval, below twice the larger of the adaptive interval (visible node count) and `echo_request_minimal_interval`, plus a random part of the gathering time; the configured minimum is thus an average, not a lower bound,
2. open a new echo gathering window ending at `now + echo_gathering_timeout`,
3. increment dirty counters for all non-diagonal non-zero matrix entries,
4. zero entries whose dirty counter exceeds `MAX_DIRTY_COUNT`,
5. schedule the next echo request time,
6. emit `RadioMessage::request_echo_with(own_node_id)`.

## G6. Echo gathering completion algorithm

When echo gathering timeout expires:

1. close the gathering window,
2. create empty `EchoResult`,
3. for every known neighbor other than self:
   - include it only if either directional dirty counter is zero,
   - include it only if at least one directional quality is non-zero,
4. stop if the single-packet `EchoResult` becomes full,
5. emit the `EchoResult`.

## G7. Echo response buffering algorithm

When handling `RequestEcho`:

1. create delayed `EchoResponseWaitPoolItem` with target node and measured quality,
2. if a free slot exists, store it,
3. otherwise replace the oldest pending echo response and immediately emit the displaced one (F1).

## G8. Processing ordinary received packets

`process_received_packet(packet, link_quality)`:

1. find sender index if known,
2. update sender→self quality in the connection matrix,
3. pass sender connection row to wait pool for possible score updates on matching messages.

## G9. Processing received messages

`process_received_message(message, last_link_quality)`:

1. ensure sender exists in connection matrix, adding or replacing if necessary,
2. if `RequestEcho`:
   - queue an echo response and possibly emit a displaced response,
3. if `Echo`:
   - update sender→self and target→sender qualities; a reported quality above 63 counts as 63, and a link of a node to itself is ignored,
4. if `EchoResult`:
   - integrate listed bidirectional qualities in the same way and add new nodes if there is room,
5. if the message is one of the relay-relevant types and already exists in wait pool (by full equality) or as a reply relation:
   - update its wait-pool scoring (the item is found by H7's matching rule),
   - return `AlreadyHaveMessage`,
6. otherwise return `None`.

## G10. Processing application results

`process_processing_result(result)` currently handles:

- `RequestedBlockNotFound(sequence, block_hash)` → enqueue a new `RequestFullBlock`, unless the same one (sequence and first 8 B of the hash) was enqueued within the last 90 s or 12 others were (DEC-715); otherwise a request that nobody can answer would go round for ever
- `RequestedBlockFound(message)` → enqueue found block for relay
- `RequestedBlockPartsFound(message, requestor_node)` → enqueue a targeted reply if requestor is known
- `NewBlockAdded { message, signatures_accepted, relay }` → if `relay` is set, enqueue block, accepted or not, for relay using sender connections if known; a node that collects its chain does not set it (DEC-726)
- `NewTransactionAdded(message)` → enqueue transaction for relay
- `SendReplyTransaction(message)` → enqueue transaction reply
- `NewSupportAdded(message)` → enqueue support message for relay
- `AlreadyHaveMessage(...)` → handled by RX handler, not relay manager

## Section H — Wait Pool Algorithm

## H1. Wait-pool item state

Each `WaitPoolItem` stores:

- `message`
- `activation_time`
- `message_connections`
- `requestor_index`

## H2. Link-quality class rule

The scoring logic classifies connection qualities into four categories:

- `0` = Zero
- `1` = Poor (`0 < quality < poor_limit`)
- `2` = Fair (`poor_limit <= quality < excellent_limit`)
- `3` = Excellent (`quality >= excellent_limit`)

## H3. Scoring matrix rule

`ScoringMatrix` contains:

- a 4×4 score matrix,
- `poor_limit`,
- `excellent_limit`,
- `relay_score_limit`.

The code also supports compact decoding from a 5-byte packed representation.

## H4. Relay score calculation rule

For each message in the wait pool:

1. compare this node’s connections against `message_connections`,
2. map both sides into quality classes,
3. sum the category-to-category scores from the scoring matrix.

A targeted reply scores only the connections of the nodes that asked for it.

## H5. Position calculation rule

To compute own relay position:

1. calculate own score,
2. for every other known node that likely received the message (`item_connections[i] >= poor_limit`, category Fair or better):
   - calculate that node’s score using the full connection matrix,
   - if that score is greater than own score, increment own position.

## H6. Adding a new wait-pool message

To add a new message:

1. initialize `message_connections` from the sender’s connection row,
2. force `message_connections[0] = 63` to indicate self has the message,
3. calculate own score,
4. if score is below `relay_score_limit` and this is not a targeted requestor message, discard it,
5. if score is zero, discard it,
6. calculate own position,
7. set activation time to:

`now + position * relay_position_delay + random_jitter`

8. insert into empty slot if available,
9. otherwise replace the currently weakest-scoring item only if the new message scores higher.

## H7. Updating an existing wait-pool message

An item is the same message when its type, sequence (for a transaction: anchor sequence) and payload checksum match. Blocks and transactions follow the same rule, for a whole message and for a single packet (DEC-686). A `Support`, which has no payload checksum, matches only by full equality of its bytes after the relay sender, so supports for one sequence from different supporters stay separate items, each scored on its own, and a forged copy never shadows the real message (DEC-234, built in Story 6.5).

When a message already in the pool is seen again:

1. merge sender connection qualities into `message_connections` using per-node max,
2. recalculate own score,
3. if score falls below threshold (or zero for targeted messages), remove it,
4. otherwise recalculate position,
5. update activation time accordingly. This happens with every copy, also one that reached no further node: the alternative is no faster and sends 3 to 7 % more block packets (DEC-709).

When the application hands over a message that is already waiting (for example a second request for the same block), the waiting item also takes up what the new one asks for: it sends the packets of both and keeps every node that asked. A targeted reply waits until each of them has it. An item that is for everyone and falls below `relay_score_limit` stays for those who asked. A waiting reply with only some packets of a block does not count as the answer to a `RequestFullBlock`.

## H8. Activation rule

A message becomes relay-ready when `Instant::now() >= activation_time`.

`get_next_activated_message()` removes and returns the first ready item found. It is called only while the outgoing queue has room (F1); until then the item stays and is still updated by H7.

## H9. Connection-matrix replacement rule

If a tracked node is removed from the connection matrix, the wait pool clears that index from all `message_connections`.

If the removed node was the last requestor of a targeted item, that wait-pool item is removed entirely.

## Relationship to the Radio Simulator Documents

Part VII/4 of the MoonBlokz series adds a network-level validation perspective to the formal radio behavior documented here.

In particular, the simulator article reinforces that the algorithm described in this file is intended to be observed under:

- topology-dependent propagation,
- contention and collisions,
- selective relay dominance by better-positioned nodes,
- saturated-region relay suppression,
- and explicit missing-fragment recovery in larger network scenarios.

Those observations do not replace the code-grounded algorithm described here, but they do show how it behaves when many node instances run together.

For that companion view, continue with:

- [moonblokz-simulator-concept.md](./moonblokz-simulator-concept.md)
- [moonblokz-simulator-algorythm.md](./moonblokz-simulator-algorythm.md)
- [moonblokz-simulator-implementation.md](./moonblokz-simulator-implementation.md)

## Main Algorithmic Conclusions

From the perspective of the MoonBlokz knowledge base, the current codebase establishes these formal conclusions:

1. the radio library is built as three queue-connected async tasks,
2. exactly nine message types are currently implemented,
3. only `AddBlock` and `AddTransaction` are fragmented into multiple packets,
4. duplicate suppression is application-assisted and uses both a recent-message cache and higher-layer duplicate checks,
5. relay timing is score-based, delayed, and dynamically updated,
6. connection quality uses a 0–63 directional metric carried through the connection matrix,
7. missing-fragment recovery is explicit, ends after three requests, and is currently implemented for block fragments,
8. application processing results directly influence relay and reply behavior,
9. bounded queues and bounded pools are part of the algorithm, not only implementation detail.

## Related Documents

- [`moonblokz-radio-concept.md`](./moonblokz-radio-concept.md) — conceptual role and design philosophy of the radio subsystem.
- [`moonblokz-radio-implementation.md`](./moonblokz-radio-implementation.md) — code-level API, memory configuration, and backend responsibilities for this flow.
- [`moonblokz-simulator-algorythm.md`](./moonblokz-simulator-algorythm.md) — exercises this flow at network scale (airtime, collisions, recovery).
- [Blockchain PRD FR55](./moonblokz-blockchain-prd.md) (Vote-target rule, `scoring_module` external) and [Blockchain Architecture §3.2 / §3.4](./moonblokz-blockchain-architecture.md) — define the radio-side scoring input distinct from the relay score in §H4.
- [`moonblokz-glossary.md`](./moonblokz-glossary.md) — disambiguates the overloaded "score" senses used here.
