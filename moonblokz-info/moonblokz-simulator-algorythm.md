# MoonBlokz Simulator Algorithm Model

## Purpose of This Document

This document provides a formal, algorithm-oriented description of the MoonBlokz radio simulator **as currently implemented in `moonblokz-radio-simulator`**.

Its purpose is to capture:

- the actual top-level runtime structure,
- the mode-selection flow,
- the current scene-file model and validation rules,
- the simulation-side node/network event algorithm,
- the current signal-propagation and reception rules,
- the analyzer-side log replay and real-time tracking behavior,
- the UI-facing update contract,
- the stepped clock, speed and recordings,
- and the exact boundaries of what the codebase still does not model.

This file is the primary knowledge-base document for the current **formal simulator and analyzer behavior**.

- Use [moonblokz-simulator-concept.md](./moonblokz-simulator-concept.md) for the strategic role, system boundaries, and product-level meaning.
- Use [moonblokz-simulator-implementation.md](./moonblokz-simulator-implementation.md) for crate structure, implementation decisions, and engineering cautions.

## Source Basis

This document is grounded primarily in the current `moonblokz-radio-simulator` codebase, especially:

- `src/main.rs`
- `src/common/scene.rs`
- `src/common/connection_matrix.rs`
- `src/simulation/*`
- `src/analyzer/*`
- `src/control/*`
- `src/ui/*`
- `src/time_driver.rs`, `src/runner.rs`
- `src/remote/*`

Where earlier article-era descriptions differ from the current code, this document treats the code as authoritative.

## Scope and Limits

This document captures the behavior explicitly visible in the current simulator application, including:

- mode dispatch,
- scene parsing and validation,
- node and network queues,
- CAD and airtime-window processing,
- SNR and collision evaluation,
- analyzer log parsing and replay timing,
- simulator-side control invocation,
- and UI update semantics.

It does **not** attempt to define:

- undocumented internal intentions,
- a full RF-physics model,
- blockchain-layer consensus behavior,
- malicious-node simulation,
- or any future mode that is not present in the code.

## Core Terminology Used in This Document

To stay aligned with the companion simulator files, this document uses the following terms consistently:

- **Simulation mode** — the synthetic scene-driven in-process multi-node simulation.
- **Real-time Tracking mode** (`RealtimeTracking`) — analyzer mode that tails a live log file and may send Telemetry Hub commands.
- **Log Visualization mode** (`LogVisualization`) — analyzer mode that replays a historical log file from the beginning.
- **Node Task** — the per-node async task wrapping one radio-library instance.
- **Network Task** — the central simulation task responsible for propagation, CAD windows, and packet-delivery decisions.
- **Analyzer Task** — the async task that parses logs, reconstructs state, and drives the UI in analyzer modes.
- **Effective distance** — the deterministic precomputed range estimate used as a receive prefilter and UI range value.
- **Airtime waiting packet** — a queued receive-side candidate packet waiting until its simulated airtime completes and reception is evaluated.
- **Connection matrix parser** — the TM9 log decoder that reconstructs directional link-quality matrices.

## Algorithmic Problem Statement

The current application must solve the following combined problem:

1. start in one operator-selected mode,
2. load scene context and initialize the correct runtime pipeline,
3. either simulate many live nodes or reconstruct their activity from logs,
4. expose a common UI contract for map, metrics, node streams, measurements, and connection-matrix inspection,
5. optionally send remote out-of-band control commands in real-time tracking mode,
6. and maintain deterministic, bounded behavior at any speed and with many concurrent events.

## Section A — Top-Level Runtime Structure

## A1. Main-thread split

The current application runs two main execution domains:

1. the **UI thread** on the main thread using `eframe/egui`,
2. the **Embassy executor thread** for async simulation or analyzer tasks.

## A2. UI–executor channels

- `UIRefreshChannel` with capacity `500`, used runtime → UI. The runtime never waits for it: what does not fit is lost for the window.
- The command queue with capacity `100` (`CommandSender`), used UI → runtime and control port → runtime.

The collector (`simulation/collector.rs`) gets every event of a simulation before the window does and loses none. It holds the bounded histories, the counters and the measurements; the window and the control port read them there, without asking a task of the simulation.

## A3. Run loop

`Runner::run` (`src/runner.rs`) runs on the executor thread and owns the mode. It repeats:

1. poll the tasks until none has work left,
2. if somebody waits for the present virtual time, wake them and go back to 1,
3. file the captured log lines; answer waits whose moment has come; carry out the next command of a recording that is due; else take one command from the queue, and go back to 1 after any of these,
4. move virtual time (Section E), or sleep until the next deadline is due or a command comes.

`UICommand::StartMode` and the command `load` start one mode: the simulation (`network::start`) or the analyzer (`analyzer::start`). Scene and log are read first; if that fails nothing is started and the window asks again. A second scene needs a second program.

## A4. Start options and control port

`--port <n>` opens the control port on 127.0.0.1 (0: a free one; the number is the only line on standard output), `--headless` runs without a window, `--seed <n>` sets the seed, `--replay <file>` repeats a recording. The port takes one JSON command per line and answers each with one line, `{"ok":…}` or `{"error":"…"}`. The commands are listed in the README of the simulator. Rules:

- a line has at most 64 KiB, there are at most 8 connections, and the first line that is not a command ends the connection; a web page can therefore not control the simulator with an HTTP request,
- the analyzer modes are not controlled from outside (DEC-693); while one is active the port answers only `status` and `quit` (DEC-698),
- a `wait` ends when its client closes the connection, or its sending half,
- without a window virtual time stands still after loading; `wait` lets it run for a time or until a measurement has reached a share of the nodes, and stops it there (DEC-695).

## A5. Recording

Seed, scene (path and FNV-1a checksum) and the commands that act on the network (`measure`, `matrix`) with their virtual times in µs are the recording of a run. It is always kept. `--replay` carries the commands out at the same times. A new command that acts on the network ends the replay: the rest is dropped and the run goes on as a new one. Speed, pause and looking at a node are not part of it and do not change the run.

## Section B — Scene File Model

## B1. Shared scene semantics

The current codebase uses scene files in both simulation and analyzer workflows.

The scene file root currently supports these fields:

- `nodes`
- `obstacles`
- `world_top_left`
- `world_bottom_right`
- `width`
- `height`
- optional `background_image`
- optional `link_quality_weak_threshold`
- optional `link_quality_excellent_threshold`

## B2. Simulation-mode scene requirements

In `SceneMode::Simulation`, the scene must also contain:

- `path_loss_parameters`
- `lora_parameters`
- `radio_module_config`

Each node must provide at least:

- `node_id`
- `position`
- `radio_strength`

## B3. Analyzer-mode scene requirements

In `SceneMode::Analyzer`, the physics blocks are optional, but each node must provide:

- `effective_distance`

Analyzer mode uses these effective distances for map visualization rather than recomputing them.

## B4. Validation rules currently enforced

The shared scene loader currently validates at least the following:

- node count must be between 1 and 10000 in analyzer mode, between 1 and `MAX_NODE_COUNT` (1000) in a simulation: the radio library has tasks for so many,
- node IDs must be unique,
- node positions must remain within configured world bounds,
- in simulation mode, radio strength must stay within realistic range `[-50, 50] dBm`,
- in analyzer mode, every node must define `effective_distance`,
- spreading factor must be in `5..=12`,
- coding rate must be in `1..=4`,
- bandwidth must be positive,
- path-loss exponent must be positive,
- shadowing sigma must be non-negative,
- optional weak/excellent link-quality thresholds must satisfy `weak < excellent <= 63`,
- rectangle geometry must be valid,
- circle radius must be non-zero and remain within world bounds.

## B5. Precomputed scale rule

When a scene is loaded, the loader computes:

- `scale_x = width / (world_bottom_right.x - world_top_left.x)`
- `scale_y = height / (world_bottom_right.y - world_top_left.y)`

These are later used for world-distance calculations and map rendering.

## Section C — Simulation-Side Runtime Algorithm

## C1. Node initialization algorithm

When the simulation scene is loaded, `network::start`:

1. publishes link-quality thresholds to the UI using the encoded scoring matrix,
2. computes each node’s effective distance with `calculate_effective_distance(...)`,
3. publishes initial node positions and obstacles to the UI,
4. creates one `NodeInputQueue` per node,
5. spawns one `node_task` per node,
6. stores node runtime state in a `BTreeMap<u32, Node>`: the nodes are always visited in the same order.

All random numbers come from the seed of the run (DEC-694): the channel has one generator (`StdRng`), and each node a seed mixed from the seed of the run and its identifier.

## C2. Node task structure

Each node task runs a three-way async select among:

- `manager.receive_message()` from `moonblokz-radio-lib`,
- `NodeInputQueueReceiver.receive()` for commands from the network task,
- simulator radio-device output queue events.

## C3. Node input commands currently supported

The current `NodeInputMessage` set is:

- `RadioTransfer(ReceivedPacket)`
- `SendMessage(RadioMessage)`
- `CADResponse(bool)`
- `RequestConnectionMatrix`

## C4. Node output events currently supported

The current `NodeOutputPayload` set is:

- `RadioTransfer(RadioPacket)`
- `MessageReceived(RadioMessage)`
- `RequestCAD`
- `NodeReachedInMeasurement(u32)`
- `FullMessage(FullMessage)`, received or sent

## C5. Node-level AddBlock handling rule

The node task maintains an `arrived_messages` map keyed by block sequence.

For incoming `AddBlock` messages:

1. extract sequence from bytes `5..9`,
2. if already present, treat as duplicate and stop,
3. otherwise store the message,
4. emit `NodeReachedInMeasurement(sequence)`,
5. emit `FullMessage` with `is_outgoing: false`,
6. report `MessageProcessingResult::NewBlockAdded` back to the radio manager, with accepted signatures: the simulator checks none.

For outgoing `AddBlock` sends:

1. extract sequence,
2. store it in `arrived_messages`,
3. emit `FullMessage` with `is_outgoing: true`,
4. forward the message into the radio manager.

## C6. RequestBlockPart response rule

When a node receives `RequestBlockPart`:

1. extract requested sequence,
2. look up the stored AddBlock message,
3. decode requested packet indices from the iterator,
4. build a packet mask,
5. clone the original block message and add the requested packet list,
6. report `RequestedBlockPartsFound(response_message, requestor_node)` to the radio manager.

## C7. Network task main loop

The simulation `network_task` repeatedly:

1. computes the next interesting event time from all airtime and CAD windows,
2. waits on a three-way select among the next node output event, the next command (`NetworkCommand`) and the event time,
3. processes exactly one branch per iteration.

It never waits for a node: what does not fit into the input queue of a node is kept in order (at most 1000 entries) and handed over later. Otherwise node and network task could wait for each other for ever.

## Section D — Propagation and Reception Algorithm

## D1. RadioTransfer handling rule

When a node emits `NodeOutputPayload::RadioTransfer(packet)`, the network task:

1. reports the packet to the collector, which files and counts it,
2. creates a self-airtime entry marked `processed = true`,
3. notifies the UI about the transmission,
4. finds all target nodes within effective distance and with no blocking obstacle,
5. queues one `AirtimeWaitingPacket` per target node.

## D2. Target-node prefilter rule

A receiver candidate is considered only if:

- it is not the sender itself,
- squared scaled distance is below the sender’s cached effective-distance square,
- and `is_intersect(...)` reports no obstacle intersection.

## D3. RSSI calculation rule

For each target receiver, the network task computes:

- scaled physical distance from world coordinates,
- path loss via `calculate_path_loss(distance, params)`,
- RSSI via `tx_power - path_loss`.

Because shadowing is sampled inside `calculate_path_loss`, repeated packets over the same path may receive different sampled RSSI values.

## D4. Airtime calculation rule

The simulator uses a LoRa-style airtime calculation based on:

- bandwidth,
- spreading factor,
- coding rate,
- preamble symbols,
- CRC flag,
- low-data-rate optimization flag,
- payload size.

Payloads above 255 bytes are clamped to 255 for airtime estimation.

## D5. CAD request rule

When a node emits `RequestCAD`, the network task records a `CadItem` with:

- `start_time = now`,
- `end_time = now + get_cad_time(lora_parameters)`.

## D6. CAD completion rule

When a CAD window ends (`end_time <= now`; the clock stops exactly there), the network task declares channel activity if any airtime packet overlaps the CAD window and sends `NodeInputMessage::CADResponse(activity)` to the node.

## D7. Packet reception timing rule

A queued `AirtimeWaitingPacket` is evaluated only when its airtime window has ended.

Of several packets that have ended, the one that ended first is evaluated first. What is still on the air is not evaluated: a packet that starts before its end can still destroy it. Until 2027-01-01 about a third of the packets was evaluated too early.

## D8. Noise accumulation rule

For one candidate packet, the network task starts with baseline noise:

- `sum_noise = dbm_to_mw(noise_floor)`

Then for each overlapping packet it adds:

- `dbm_to_mw(other_packet.rssi)`

Finally:

- `total_noise = mw_to_dbm(sum_noise)`
- `sinr = packet_rssi - total_noise`

## D9. SNR limit rule

The decode threshold currently depends only on spreading factor:

- SF5 → `-2.5 dB`
- SF6 → `-5.0 dB`
- SF7 → `-7.5 dB`
- SF8 → `-10.0 dB`
- SF9 → `-12.5 dB`
- SF10 → `-15.0 dB`
- SF11 → `-17.5 dB`
- SF12 → `-20.0 dB`

## D10. Collision and capture rule

A receiver stays with the packet it is locked to (DEC-696). For two packets that overlap at a receiver:

- **Lock.** The earlier packet destroys the later one if it can be received at all (`rssi - noise_floor > snr_limit`), unless the later one is more than `CAPTURE_THRESHOLD = 6 dB` stronger.
- **Capture.** The later packet destroys the earlier one if it is more than 6 dB stronger.
- **Same moment** (DEC-697). Of two that start together only one that is more than 6 dB stronger is received.

A node's own transmission counts as a packet of the highest strength, so nothing is received during it.

This is a simplified heuristic, not a modem model, and the 6 dB are not measured on hardware. Results of simulations made before 2027-01-01 cannot be compared with later ones: until then a packet was destroyed for being the stronger one, and the lock compared dBm with dB. With the finished program the collisions rise from 398 to 1140 on average (100 nodes, 40 seeds); the median time to half of the nodes hardly changes, 17.4 s before and 16.6 s after.

## D11. Successful reception rule

A packet is delivered to the receiver node only if:

- `sinr >= snr_limit`,
- and no destructive collision was detected.

On success the network task:

1. computes link quality via `moonblokz_radio_lib::calculate_link_quality(packet_rssi, sinr)`,
2. records a non-collision `NodeMessage` with the collector, which counts it,
3. hands `NodeInputMessage::RadioTransfer(ReceivedPacket { packet, link_quality })` to the node.

## D12. Collision-record rule

If the packet was involved in collision and failed reception, the network task:

1. records a collision `NodeMessage` with the collector, which counts it,
2. does not deliver the packet to the node.

## Section E — Time Model

## E1. Stepped clock

The application registers a custom Embassy time driver. Virtual time does not follow the computer's clock (DEC-694): it stands still while any task has work, and then jumps to the next deadline. The time a computation takes on the computer is never part of a virtual time. The same seed, scene and commands at the same virtual times therefore give the same run, with and without the window.

Consequence: the computing time of a node counts as zero. Code whose computing time matters needs an explicit delay.

## E2. Speed

`set_speed` takes percent of real time (`1..=1000`) or `Max`. With percent, a jump waits until it is due in real time. Until then the present time moves along up to just before the deadline, in slices of at most 20 ms, so that the window moves and a command gets a present time; no task runs meanwhile. With `Max` nothing is held back.

## E3. Change of speed, pause

Only the run loop moves the present time. A change of speed or a pause takes a new pair of real and virtual time as its starting point; time never goes back.

## E4. A computer that is too slow

If a jump comes more than 20 ms too late, the loss is counted and the starting point moved: the simulation runs slower and its result stays the same. The window shows the time lost in the last second.

If no task waits for anything, as at the end of a visualized log, time still follows the chosen speed.

## Section F — Analyzer Algorithm

## F1. Scene and control initialization rule

`analyzer::start` loads the scene in `SceneMode::Analyzer` and opens the log; if one fails, nothing is started. The speed is set to 100 %. The analyzer task then:

1. builds a `node_id -> effective_distance` map,
2. if in Real-time Tracking mode (`RealtimeTracking`), looks for `config.toml` next to the selected scene,
3. if config exists and loads successfully, creates a `TelemetryClient`,
4. publishes control availability to the UI,
5. initializes UI nodes, obstacles, dimensions, and mode.

## F2. LogLoader behavior

The analyzer uses `LogLoader`.

### Real-time Tracking mode

- opens the log file,
- seeks to the end,
- polls every 50 ms for new lines.

### Log Visualization mode

- opens the log file,
- reads from the beginning,
- returns EOF when finished.

## F3. Main analyzer select rule

The analyzer main loop waits on a two-way select between:

- next log line,
- next UI command.

If a log line must be delayed to preserve playback timing, it enters a second select between:

- `Timer::at(end of the wait)`,
- next UI command; after it the wait goes on and the event is not lost.

## F4. Raw-log capture rule

For every log line that contains a `[node_id]` pattern, the analyzer attempts to capture:

- timestamp,
- node ID,
- raw content after the bracket,
- log level.

These are stored in per-node raw log history for the Log Stream tab.

## F5. Structured TM-event parsing rule

The current analyzer parses these structured telemetry events:

- `TM1` — packet transmitted,
- `TM2` — packet received,
- `TM3` — start measurement,
- `TM4` — full message received,
- `TM5` — packet CRC mismatch,
- `TM6` — AddBlock fully received,
- `TM7` — AddBlock sent,
- `TM8` — version information.

It also parses `TM9` through the shared `ConnectionMatrixParser` from raw log content.

## F6. Delay-tracking rule

The analyzer maintains a sliding window of the last 100 delay samples.

For each parsed log event after the first one:

1. compute time difference between current and previous log timestamps,
2. compute the virtual time elapsed since the previous processed event,
3. derive current delay,
4. update average delay,
5. if average delay is lower than current delay, reduce the next wait to 90% to catch up gradually.

This heuristic applies only to playback timing decisions, not to simulation-mode virtual time.

## F7. Event-to-UI mapping rule

### `SendPacket`

- store packet record,
- increment total sent count,
- emit `NodeSentRadioMessage(node_id, message_type, effective_distance)`,
- emit `RadioMessagesCountUpdated(...)`.

### `ReceivePacket`

- store packet record,
- increment total received count,
- emit `RadioMessagesCountUpdated(...)`.

### `StartMeasurement`

- set active measurement ID.

### `AddBlockReceived`

- if sequence matches active measurement, emit `NodeReachedInMeasurement(node_id, sequence)`,
- store `FullMessage { is_outgoing: false }`.

### `AddBlockSent`

- store `FullMessage { is_outgoing: true }`.

### `VersionInfo`

- store `(probe_version, node_version)` per node.

### `PacketCrcError`

- store packet history entry marked later as collision-like in the UI.

## F8. EOF behavior in log visualization

When EOF is reached in Log Visualization mode (`LogVisualization`):

1. emit `UIRefreshState::VisualizationEnded`,
2. stop log replay,
3. continue responding to UI commands indefinitely.

## Section G — Control Algorithm

## G1. Config discovery rule

In real-time tracking mode, control configuration is derived from the selected scene path by replacing the filename with `config.toml` in the same directory.

## G2. Current control config fields

`config.toml` currently provides:

- `api-key`
- `hub-url`

## G3. Current control affordance set

The simulator UI currently exposes typed control actions for:

- update interval changes
- log-level changes
- log-filter changes
- arbitrary node command forwarding
- measurement start

The exact command envelope, HUB validation, queueing semantics, and Probe execution behavior belong in [moonblokz-telemetry-algorythm.md](./moonblokz-telemetry-algorythm.md).

## G4. Transport boundary rule

The simulator currently sends control actions as authenticated HTTP requests to Telemetry Hub using JSON payloads derived from `ControlCommand::to_payload()`.

From the simulator’s perspective, this is simply an explicit out-of-band control path. The broader telemetry contract and fleet-routing semantics are intentionally documented in the telemetry files rather than duplicated here.

## Section H — UI Update Contract

## H1. Node inspector streams

The UI maintains three node-local history streams and one matrix view:

- Radio Stream
- Message Stream
- Log Stream
- Connection Matrix

## H2. Right-panel interaction rule

When a node is selected on the map:

1. the UI sends `RequestNodeInfo(node_id)`,
2. the runtime responds with detailed node-local histories,
3. the right panel renders virtualized tables newest-first.

## H3. Measurement milestones

The UI records milestone times and packet counts automatically when current reached-node percentage crosses:

- 50%
- 90%
- 99.9% (treated as 100%)

In a simulation the times come from the collector and are exact; in the analyzer modes the window measures them when it is drawn.

## H4. Connection matrix query rule

In Simulation mode or Real-time Tracking mode (`RealtimeTracking`) with control available:

- in Real-time Tracking mode opening the Connection Matrix tab for a node triggers a request if no matrix is already cached; in a simulation only the button does, because the request is part of the run,
- simulation mode requests it from the node task, which writes it into its log (`*TM9*`); these lines are produced whatever log level is shown,
- analyzer mode requests it by sending `/CM` through Telemetry Hub.

## Main Algorithmic Conclusions

From the perspective of the MoonBlokz knowledge base, the current codebase establishes these formal simulator conclusions:

1. the application is a mode-switched desktop runtime with one UI thread and one Embassy async executor thread,
2. scene files now serve both simulation and analyzer workflows,
3. simulation mode runs many real radio-library instances inside one process through node tasks and a central network task,
4. propagation uses effective-distance prefiltering, obstacle rejection, sampled path loss, LoRa-style airtime, SNR limits, and simplified collision heuristics,
5. replay and real-time tracking are first-class analyzer algorithms, not just future ideas,
6. virtual time is stepped from deadline to deadline, so a run can be repeated, and is only held back to the chosen speed,
7. connection-matrix reconstruction and visualization are now part of the formal runtime behavior,
8. remote control is explicitly out-of-band and Telemetry-Hub-based,
9. all important histories and queues remain bounded by design.

## Related Documents

- [`moonblokz-simulator-concept.md`](./moonblokz-simulator-concept.md) — conceptual role and scope of the simulator.
- [`moonblokz-simulator-implementation.md`](./moonblokz-simulator-implementation.md) — crate structure and engineering implications of this runtime.
- [`moonblokz-telemetry-algorythm.md`](./moonblokz-telemetry-algorythm.md) — the field-testing telemetry flow (Probe uploads, HUB ordering, Collector downloads, CLI routing, OTA) that feeds these analyzer behaviors.
- [`moonblokz-system-constraints.md`](./moonblokz-system-constraints.md) — authoritative home of the airtime model this simulator references.
