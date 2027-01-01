# Story 12.18: Control of the Running Simulator from Outside

Status: done

> D1 to D4 are ratified (DEC-694, 695, 696, 693), Project Lead, 2027-01-01. Next free: DEC-697, O-065.

## Story

As the developer who has to show in the simulator what a change of the radio does,
I want to control a running simulator from a script, with or without its window, and to repeat a run exactly,
so that two versions can be compared by measurement and not by single runs that differ by chance.

Baseline: `main` da330c4, Rust 1.101. Source: DEC-692. First user: Story 12.17 (smaller radio buffers).

## What Is Known

### How far two runs with one seed agree (measured 2027-01-01)

The epic asks for this. Measured in a throwaway copy with `_bmad-output/reviews/story-12-18-create/probe_seed.py`; single runs in `runs.txt` beside it. Scene `100_random_nodes`, one block of 2000 B, 400 s of virtual time.

| Clock | Two runs with seed 1 | Real time for 400 s |
|---|---|---|
| Today's: virtual time follows the computer's clock, ten times real speed | differ from the first packet on (1823 and 1915 packets sent) | 40 s |
| Stepped: time jumps to the next deadline once no task has work left | identical, every packet with its time | 0.1 s |
| Stepped, but held back to ten times real speed | identical to the stepped run | 40 s |

Three things had to change besides the seed:
- **The clock.** With today's clock the computing time of the host is part of every virtual time.
- **The order of the nodes.** `nodes_map` in `network.rs` is a `HashMap`; its order differs in every process, and with it the order in which nodes draw random numbers.
- **The end of a channel check.** `process_cad_requests` tests `end_time < now`. A clock that stops exactly at `end_time` never gets past it: the loop waits for a deadline that is already there. It has to be `<=`, and the `retain` below it `>`.

### Faults found in the channel

| | Fault | Where | Effect |
|---|---|---|---|
| F1 | A packet is evaluated, and delivered, before its airtime is over. Any event of any node triggers the evaluation of the first open packet of **every** node; its end is not checked. The knowledge base says otherwise (simulator algorithm D7) | `network.rs` `find_next_packet_to_process` | 34 % of all packets, on average 84 ms early, at most 168 ms. Packets that start in the missing time do not count as interference: 397 collisions instead of 864 (mean of 40 seeds) |
| F2 | The capture rule destroys a packet that is more than 6 dB **stronger** than a later one. By its purpose it is the other way round: a later packet that is much stronger takes the receiver. Code and knowledge base (D10) agree with each other | `network.rs` `process_packet_reception` | with F1 corrected: 864 collisions, with the rule turned round 653 |
| F3 | The rule for an earlier packet compares its signal strength in dBm (about −60 to −120) with the SNR limit in dB (−7.5 at SF7). From reading: only the node's own transmission can fulfil it. A receiver locked to one packet still receives the next | same function; D10 | with F1 and F2 corrected: 653 collisions, with F3 too 1075 |

Effect on the spreading of one block, 40 seeds each (smallest, mean, largest):

| | nodes reached, of 99 | runs that reached all | seconds to half of the nodes | collisions |
|---|---|---|---|---|
| as today, stepped clock | 92, 98, 99 | 27 | 9, 18, 37 | 191, 397, 607 |
| F1 corrected | 93, 99, 99 | 32 | 10, 15, 27 | 528, 864, 1221 |
| F1 and F2 corrected | 93, 98, 99 | 33 | 10, 17, 30 | 410, 653, 936 |
| F1, F2 and F3 corrected | 96, 98, 99 | 28 | 9, 19, 94 | 555, 1075, 1480 |

The same for the scene `labyrinth` is in `channel.txt` beside the probe.

All measurements of Story 12.16 were made with these faults. Its comparison used the same simulator on both sides; its absolute numbers do not hold.

### What the code does today and the story text does not say

- **The window throws events away.** It reads `UIRefreshState` only while it is drawn and only after a scene was chosen in it (`AppState::update` returns earlier). Most events are sent with `try_send`; the queue holds 500. A minimised window loses events, and during loading, which uses `send().await`, an unread queue stops the simulation.
- **A scene loaded from outside would not appear.** `mode_selected` and `scene_file_selected` are set by the buttons only.
- **The answer to `RequestNodeInfo` selects that node in the window** (`node_info = Some(…)`).
- **Commands that cannot be carried out are dropped in silence.** `StartMeasurement` on an unknown node does nothing. This happened to the probe of this story.
- **A scene can be loaded once per process.** `LoadFile` after the start is ignored; nodes cannot be stopped (leaked queues, tasks without an end).
- **A measurement number can be used once.** Nodes remember the sequence; a second block with it reaches nobody.
- **The speed does not go through `UICommand`.** The window calls `time_driver::set_simulation_speed_percent` directly.
- **The matrix is read from log lines** (`*TM9*`). With the log level of the window below Info (`log::set_max_level`) it never arrives.

### Outside inputs (DEC-621)

The port listens on 127.0.0.1 only. Every program of this computer can connect; there is no password.

| Input | What a sender achieves | Dealt with |
|---|---|---|
| A web page open in a browser on this computer can send an HTTP request to the port, with a command as its body | would control the simulation | AC2.4: the connection is closed at the first line that is not a command; an HTTP request always begins with one |
| Path of a scene | the simulator reads a file the user can read anyway; the error must not repeat its content | AC2.5 |
| A line without an end, many connections | memory, threads | AC2.3: limits |
| A command while the queue is full | waits or is lost | AC2.2: an error, never silence |
| Analyzer commands | would reach real nodes through the Telemetry Hub | D4 |

## Decisions

**D1: The clock.**
- (a) Only the seed; the clock stays. Draws repeat, runs do not (measured above). Comparing two versions then needs many runs of 40 s and statistics.
- (b) Stepped clock without the window, today's clock with it. Two clocks to maintain, and a run seen in the window cannot be repeated without it, or the reverse.
- (c) One stepped clock for both. With the window it is held back to the chosen speed. A run is the same with and without the window as long as the same commands come at the same virtual times.

**RATIFIED (c), with recordings** — Project Lead, 2027-01-01 → DEC-694. Both matter: a run can be repeated, and the window can intervene in it. (a) gives only the second, (b) the first only without the window.

**Recordings.** The program always keeps the commands that act on the network (`measure`, `matrix`), from the window and from the port, with their virtual times. Seed, scene (path and checksum) and commands together are the recording. It is kept from the start, because one sees only afterwards that a run was worth keeping. Speed, pause and looking at a node are not part of it: they must not change the result.

Other consequences:
- If the computer is too slow for the chosen speed, the simulation runs slower; today its events come late and the result changes. The delay warning then shows how far it is behind. "Auto speed" becomes "as fast as possible".
- The computing time of a node counts as zero. That is right for the radio. The blockchain (Story 12.11) then needs its computing times as explicit delays; today they would be those of a desktop computer, multiplied by the speed.
- The loop of the executor becomes the simulator's own (`raw::Executor`). This needs two `unsafe` places (`poll` and the name `__pender`), and the feature `std` of `moonblokz-radio-lib` no longer brings Embassy's desktop executor: a program that uses the library on a computer names it itself.
- The analyzer modes use the same clock, held back to real speed.

**D2: When time runs without a window.**
- (a) It runs from the start. A command lands at whatever virtual time has been reached: at full speed, seconds of virtual time pass between two commands, and a script cannot be repeated.
- (b) It stands still after loading. `wait` lets it run until its condition is met and stops it there; `run` and `pause` do it by hand. With the window time runs from the start, as today, and `pause` is available too.

**RATIFIED (b), and `load` can ask for a start with time standing still in the window too** — Project Lead, 2027-01-01 → DEC-695. Without (b) a new script meets a different state in each run; without the addition the same holds for a script that drives the window.

**D3: The faults of the channel.** F1 contradicts the knowledge base and is corrected in any case (AC6). Open are the two rules F2 and F3, which are documented as they are.
- (a) Both in this story: a later packet destroys an earlier one if it is more than 6 dB stronger; an earlier packet that can be received (its strength over the noise floor above the SNR limit) destroys a later one, unless the later one is more than 6 dB stronger.
- (b) Only F1 here; F2 and F3 go to `deferred-work.md` with owner 12.11.
- (c) Only F1 and F2.

**RATIFIED (a)** — Project Lead, 2027-01-01 → DEC-696. Built as a commit of its own. Story 12.17 chooses buffer sizes by what this channel loses. F3 raises the collisions by two thirds and hardly changes the spreading: median to half of the nodes 16.1 s without it, 16.8 s with it (numbers of the probe; those of the finished program are in the Dev Agent Record).

**D4: The analyzer modes.**
- (a) Not controlled from outside. The port answers with an error while one of them is active.
- (b) Reading only: nodes, traffic, matrices.
- (c) Everything, commands to real nodes included.

**RATIFIED (a)** — Project Lead, 2027-01-01 → DEC-693. Nobody needs it yet, and (c) would open the way to real nodes to every program of this computer. The analyzer is taken up again in Epic 16.

## Acceptance Criteria


**AC1: Start.**
1. `--port <n>` opens the control port; without it nothing listens. `--headless` starts without a window and needs `--port`. `--seed <n>` sets the seed. An unknown option or a port in use ends the program with a message and an exit code other than 0.
2. Port 0 takes a free port. The port is printed as the only line on standard output; the log stays on standard error.
3. Without any option the program behaves as before, apart from D1 and D3.
4. Without a window the program starts where there is no display.

**AC2: The port.**
1. One JSON object per line, one answer per line, in order: `{"ok":…}` or `{"error":"…"}`. The commands are those of the table below.
2. Every command is answered. Unknown node, unknown field, no scene loaded, scene already loaded, measurement number already used, analyzer mode active, queue full: each is an error that names the cause.
3. A line has at most 64 KiB and there are at most 8 connections. A `wait` blocks its own connection only.
4. The port is bound to 127.0.0.1. A line that is not a command is answered with an error and ends the connection.
5. A scene that cannot be read or is not valid gives the same reason as the alert of the window, without the content of the file.

**AC3: Collector.**
1. It receives every event before the window does, and loses none when the window is minimised, slow or missing.
2. For each measurement: nodes reached with their virtual times, times to 50, 90 and 100 %, packets sent. Counters of all traffic, and packets sent per message type.
3. Several measurements can run at once. The window goes on showing its own.
4. The histories stay bounded, and an answer says how many entries were dropped.

**AC4: With the window.**
1. A scene loaded through the port appears in the window, and the window stays usable.
2. A speed set through the port shows at the slider, and the reverse in `status`.
3. Reading a node or a matrix through the port does not change what the window has selected.

**AC5: A run can be repeated.**
1. Two headless runs with the same seed, scene and commands give the same trace, byte for byte; another seed gives another one.
2. A run with the window and one without give the same trace for the same commands at the same virtual times.
3. Every random number of the simulation comes from the seed: the channel, and each node's seed from it and the node's identifier. Without `--seed` one is drawn; `status` and the log name it.
4. A test shows AC5.1 and is part of `check.sh simulator`.
5. Changing the speed, pausing, and selecting or reading a node do not change the trace.
6. `--replay <file>` repeats a recording with or without the window, with the same trace. The window saves one with a button; the port returns it as an answer (`recording`) and writes no file. If the checksum of the scene differs, or a line is not valid, the replay is refused with a message.
7. During a replay the window can still change the speed, pause and look at nodes. A command that acts on the network ends the replay there: the rest of the recording is dropped, the window says so, and the run goes on as a new one with a recording of its own.

**AC6: The channel.**
1. No packet is evaluated before the end of its airtime, and packets that start in the meantime count as interference (F1).
2. The rules F2 and F3 as ratified.
3. Before and after for 40 seeds, as in the table above, in this file. The knowledge base says from which date on measurements can be compared.

**AC6b: Findings of the code review of 2027-01-01** (`reviews/simulator-review-2027-01-01.md`; the Project Lead accepted the owners). Corrected here, each with a test where one is possible: 1 to 8, 13, 14, 18 to 22, 26. The others stand in `deferred-work.md` with their owner.

**AC7: Client.** `moonblokz-radio-simulator send [--port <n>] '<command>' …` sends the commands one after the other and prints the answers. Exit code 0 only if every answer is `ok`; 2 if a `wait` ended by its time limit.

**AC8: First use.** A script in `_bmad-output/reviews/story-12-18-after/` runs the scene of Story 12.16 for at least 100 seeds and lists the seeds in which the first block needed longest to reach half of the nodes. For the slowest the cause is looked for with the port, and the result is recorded; "not found again" is a valid result.

**AC9: Knowledge base and documents.** Simulator algorithm D5 to D7, D10 and E, simulator concept and implementation, `README.md` and `AGENTS.md` of the simulator, and the root `AGENTS.md` (`unsafe` in the simulator and why Miri does not run there).

### Commands

| Command | Fields | Answer |
|---|---|---|
| `status` | | version, seed, scene, mode, paused, speed, virtual time, number of nodes, counters |
| `load` | `scene`, optional `paused` (default: true without a window, false with it) | number of nodes, once the nodes have started |
| `speed` | `percent` (1 to 1000) or `"max"` | the speed |
| `pause`, `run` | | virtual time |
| `measure` | `node`, optional `id` | `id` |
| `wait` | `seconds` (virtual, required), optional `measurement`, `percent` (default 100) | virtual time and whether the condition was met; with no measurement it waits for the time alone |
| `measurement` | `id` | AC3.2 |
| `node` | `node`, optional `last` (default 100) | position, packets, messages, log lines, links |
| `matrix` | `node` | identifiers and values |
| `recording` | | seed, scene with checksum, commands with their times |
| `quit` | | answer first, then the end of the program |

Form: `{"cmd":"measure","node":6000}`. Times are virtual milliseconds since the start.

### Tests and mutants (DEC-592)

| AC | Test | Mutant it has to kill |
|---|---|---|
| 1.1 | without `--port` nothing listens | the port always open |
| 2.2 | each error of the list | the unknown node answered with `ok` |
| 2.3 | a line of 64 KiB and one byte; the ninth connection; `status` beside a `wait` | no limit; one lock held during `wait` |
| 2.4 | an HTTP request with a command as its body: nothing is carried out | the connection goes on after the bad line |
| 3.1 | 2000 events without a reader of the window's queue | the collector behind `try_send` |
| 3.3 | two measurements at once | one shared set of reached nodes |
| 4.3 | reading a node leaves the window's events without a `NodeInfo` | the answer sent as `UIRefreshState::NodeInfo` |
| 5.1 | same seed, other seed | `HashMap` for the nodes; `thread_rng` in the channel |
| 5.3 | two nodes of one scene, one node under two seeds | the node's seed from its identifier alone |
| 5.5 | one run undisturbed, one with changes of speed, pauses and node queries: same trace | the query handled in the loop of the network |
| 5.6 | record a run with two measurements, replay it; a changed scene; a broken line | the time of a command rounded; the checksum not compared |
| 5.7 | a measurement during a replay | the rest of the recording still carried out |
| 6.1 | a packet of 100 ms, an event of another node after 50 ms, an interferer after 60 ms | the end of the airtime not checked |
| 6.2 | pairs just above and just below 6 dB, earlier and later | each comparison turned round |
| clock | deadlines in order; a deadline in the past; a channel check that ends exactly now | `<` for `<=` in `process_cad_requests` |
| 7 | exit codes 0, 1 and 2 | the error of an answer ignored |

## Tasks / Subtasks

- [x] **T0** Ratification of D1 to D4, rows in the decision register; criteria adapted
- [x] **T1** Clock and order (AC5, D1). A commit of its own
  - [x] `time_driver.rs`: `now`, `schedule_wake`, step; own loop with `raw::Executor` and pender
  - [x] `moonblokz-radio-lib`: `arch-std` and `executor-thread` out of `std`, into the dev-dependencies (`test_support.rs` uses the executor); check both examples and `check.sh library`
  - [x] Nodes in a `BTreeMap`; `process_cad_requests` with `<=`
  - [x] One generator for the channel; the seed of a node from seed and identifier
  - [x] Speed, delay warning, auto speed; analyzer modes still follow a log
- [x] **T2** Channel: F1, then F2 and F3, each with its measurement (AC6). A commit each
- [x] **T3** Collector in front of the window's queue (AC3)
- [x] **T4** Port and commands (AC2), start options (AC1), without a window (D2)
- [x] **T5** Recording and replay (AC5.5 to AC5.7)
- [x] **T5b** Window: a scene from outside, the speed, pause, saving a recording, no foreign selection (AC4). Seen once in the real window
- [x] **T6** Client (AC7)
- [x] **T7** `check.sh simulator` runs the repeat test; seen to fail on a deliberate fault (DEC-679)
- [x] **T8** First use (AC8)
- [x] **T9** Knowledge base and documents (AC9); search for old wording (DEC-624): "scaled", "host time", "scheduler thread", "auto-speed", "CLOCK"
- [x] **T10** Effect of the decisions (DEC-680), test ledger, gates log, three reviewers, review page (DEC-682)

## Dev Notes

**Order.** T1 and T2 first: they change the results, the rest only reads them. After T1 the run of the probe with seed 1 is a good check, but its trace will differ, because the seeds of the nodes change.

**Where things go**
- `src/control/` is the client of the Telemetry Hub. The port is something else: new folder `src/remote/` with the port, the commands, the collector and the client.
- `network_task` sends about 20 events through `ui_refresh_tx`. Replace the sender by one small type that first tells the collector, then the window if there is one. `UIRefreshState` is not `Clone`: the collector reads it by reference.
- Commands travel through `UICommand` (DEC-692). Those with an answer get a variant that carries the sender of the answer (`std::sync::mpsc`). `mode_dispatcher_task` handles the commands before a scene is loaded; it also drops unknown ones in silence today.
- The port runs in threads of its own, one per connection, and never touches the state of the simulation: everything goes through the queue and the collector. A command has to wake the loop also while time stands still.

**The loop**, as in the probe: poll until nobody is woken; take the waiting commands; if time runs, wait until the next deadline is due at the chosen speed, or until a command comes; step. With nothing to wait for it sleeps until it is woken.

**Dependencies.** None new. `serde_json` for the lines, `std::net` for the port, `rand` 0.8 is there (`StdRng::seed_from_u64`; its sequence may change with a new version of `rand`, so a trace is compared within one build, never with a stored file). The few options are read by hand.

**Rules that apply here**
- The `*TM…*` lines are read by the analyzer and the telemetry tools: do not change their form.
- No log line contains the node's own identifier; `in_node` stays around each node's future, also in the new loop.
- New files are free of clippy findings. The about 80 old ones stay with Story 12.11.
- The simulator is a desktop tool; the rules for RAM do not apply, those against code without a need do.

**Not in this story**
- The analyzer modes: Epic 16 (DEC-693).
- An MCP server; commands for chain, node state and transactions (12.11, 12.13, 12.14).
- Loading a second scene in one process: start another one. A run takes a tenth of a second.
- Buffer sizes and the radio's interface (12.17).
- `reset_to_mode_selector` leaves the old simulation running; seen while reading, goes to `deferred-work.md`, owner 12.11.

**From Story 12.16.** Its throwaway start (`headless.py`) measures from nodes 1, 7 and 42. The scene it names, `100_random_nodes`, has the nodes 6000 to 6099, so the recorded files alone do not reproduce its runs. AC8 therefore looks for slow runs by seed instead of repeating that one. With all three faults corrected one of 40 seeds of the probe took 94 s to half of the nodes (`channel.txt`), so a run as slow as that one can be repeated. Whether the cause is the same is open.

**Knowledge-base scope.** The operating model has no row for 12.18.

### References

- `_bmad-output/planning-artifacts/epics.md`, Stories 12.18, 12.17, 12.11
- `_bmad-output/reviews/story-12-18-create/` (probe and runs)
- `moonblokz-info/moonblokz-simulator-algorythm.md` D5 to D12, E; `moonblokz-simulator-implementation.md`; `moonblokz-simulator-concept.md`
- `_bmad-output/implementation-artifacts/12-16-full-code-review-of-the-radio-library.md`, measurements
- Decisions DEC-592, 612, 621, 624, 626, 679, 680, 682, 687, 692

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6

### The channel, before and after (AC6.3)

Finished program, 40 seeds each (`reviews/story-12-18-after/channel-before-after.txt`). Median time in virtual seconds.

| Rules | 100 nodes: collisions (mean) | to half | to all | Labyrinth: collisions (mean) | to half | to all |
|---|---|---|---|---|---|---|
| old | 398 | 17.4 | 96.8 | 552 | 77.4 | 196.1 |
| and F1 | 837 | 16.4 | 105.3 | 1449 | 77.0 | 195.8 |
| and F2 | 641 | 17.0 | 106.3 | 998 | 73.9 | 169.2 |
| and F3 | 1140 | 16.6 | 99.5 | 1535 | 80.1 | 182.8 |

### Effect of the decisions (DEC-680)

| Decision | Effect in the finished program | As expected? |
|---|---|---|
| DEC-694, clock | 120 runs of about 400 virtual seconds take a few seconds; the same run with the window, without it and as a replay (`window.txt`) | yes |
| DEC-694, recordings | a request for a connection matrix acts on the network, so in a simulation it is no longer sent by opening the tab, only by the button | **new**, found in the review |
| DEC-695, pause | a script gives the same run each time. A `wait` whose client has gone ends, otherwise time would run on | **new**, found in the review |
| DEC-693, analyzer | the port refuses everything but `status` and `quit`; the decision does not name these two. A speed set before does not apply to the analyzer | `status` and `quit`: confirmed, DEC-698 |
| DEC-696, channel | collisions 398 → 1140, decided on 397 → 1075 (probe). F3 alone: +78 %, decided on "two thirds". Spreading to half hardly changes | yes |
| DEC-696, gap | two packets that start at the same moment: both are lost unless one is more than 6 dB stronger. The decision does not name the case | confirmed, DEC-697 |

### Test ledger

| AC | Test (`c`: `tests/control.rs`) |
|---|---|
| 1.1 | `options_are_read`, `what_makes_no_sense_is_refused`, c `a_wrong_start_ends_with_a_message`; without `--port` nothing listens: seen once (`window.txt`) |
| 1.2 | c `only_the_port_is_on_standard_output` |
| 1.4 | the tests in `c` run on GitHub on a computer without a display |
| 2.1, 2.2 | `what_is_not_known_is_refused`, c `every_wrong_command_gets_an_error_that_names_the_cause`, `a_full_queue_is_an_error`, `what_the_window_sees` (analyzer) |
| 2.3 | c `a_line_has_at_most_64_kib`, `there_are_at_most_8_connections`, `a_wait_blocks_only_its_own_connection`, `an_abandoned_wait_ends` |
| 2.4, 2.5 | c `an_http_request_ends_the_connection`, `every_wrong_command…` |
| 3 | the four tests in `collector.rs` |
| 4 | `what_the_window_sees`; seen once in the real window (scene, speed, selection untouched) |
| 5.1, 5.3, 5.4 | c `the_same_seed_gives_the_same_run`, `the_seed_of_a_node_depends_on_run_and_node` |
| 5.2 | seen once (`window.txt`) |
| 5.5 | c `looking_on_does_not_change_the_run`, `a_pause_during_a_wait_changes_nothing` |
| 5.6 | c `a_recording_repeats_the_run`, `a_recording_that_does_not_fit_is_refused`; with the window once (`window.txt`). The button for saving was not pressed |
| 5.7 | c `a_command_ends_the_replay`, `what_the_window_sees` (the alert) |
| 6 | eight tests in `network.rs` |
| 6b | 4, 6: `a_busy_node_gets_everything_later`; 5: `a_scene_has_at_most…`; 14, 26 and the clock: `time_driver.rs`; 18: `what_the_window_sees`; 20, 21: `connection_matrix.rs`; 22: `a_matrix_does_not_depend_on_the_level_shown`. By reading only: 7, 8, 19 |
| 7 | c `the_client_tells_by_its_exit_code` |

45 of 45 deliberate faults found (`reviews/story-12-18-after/mutants.txt`). Gates on commit 770e86a: `check.sh fmt`, `library`, `simulator`, `other`, all without an error (`reviews/story-12-18-review.gates.log`). After it only documents and one test lock changed: GitHub showed that two unit tests used the log buffer at the same time (84 of 300 runs failed on this computer, 0 of 300 with the lock). That test therefore appears by chance beside other finders in `mutants.txt`; no fault was found by it alone.

### Reviews and corrections

Three independent reviewers (clock and loop; port, window and analyzer; documents and evidence), 2027-01-01. No case was found in which two runs or a replay differ (16 recordings compared). Corrected, each with a test unless noted:

1. An abandoned `wait` let time run on and kept its connection; eight of them locked everybody out.
2. Alerts were lost when the window was not drawn.
3. A speed set through the port also applied to an analyzer mode.
4. A scene loaded through the port was hidden when the window then loaded one too.
5. Two packets that start at the same moment could both be received.
6. An endless preamble stopped the run loop. The window now says when the loop has stopped (read only).
7. Unknown fields in a recorded command were ignored; `wait` cut off a microsecond.
8. At the end of a visualized log time stood still.
9. Opening the matrix tab ended a replay (read only). Lines outside a node ignored the log level (read only).
10. In an analyzer mode `measure` and `matrix` named the wrong cause (found by a test of these corrections).
11. The measurement of AC8 met one phase of the 60 s grid only; repeated with spread starts. Wrong statements in the documents.

Not built as planned: clock, collector and port are one commit, because the loop that steps the clock also takes the commands. The three corrections of the channel have a commit each.

### Completion Notes List

- Story context created 2027-01-01 (create-story).
- Review page accepted by the Project Lead 2027-01-01; the wait for missing packets goes to Story 12.17.
- Built and reviewed 2027-01-01. The cause of the slow runs (AC8) is found, `reviews/story-12-18-after/README.md`: it lies in the radio library and is no fault of the simulator.
- `reset_to_mode_selector` no longer leaves a running simulation behind: it is called only when nothing was started.

### Search for the old wording (DEC-624)

Searched in `moonblokz-info/`, the simulator, `AGENTS.md`, `project-context.md` and the planning documents: scaled driver/clock/time, time scaling, auto speed, speed adjuster, ring buffer. Corrected: the simulator documents, README and `.github/copilot-instructions.md` (only what this story made untrue). Left: the old specifications in the simulator folder (`analyzer_*_spec.md`, `control_functions*.md`), which describe plans of their time.

### File List

- `tools/moonblokz-radio-simulator/`: new `src/runner.rs`, `src/remote/{mod,command,port,client}.rs`, `src/simulation/collector.rs`, `tests/control.rs`; rewritten `src/time_driver.rs`, `src/simulation/network.rs`; changed `Cargo.toml`, `src/main.rs`, `src/analyzer/{mod,task}.rs`, `src/common/connection_matrix.rs`, `src/simulation/{mod,types,node_task,signal_calculations,log_capture}.rs`, `src/ui/{mod,app_state,top_panel,right_panel}.rs`, `README.md`, `AGENTS.md`, `.github/copilot-instructions.md`
- `crates/moonblokz-radio-lib/Cargo.toml`
- `moonblokz-info/`: the three simulator documents, decision register
- `AGENTS.md`, `_bmad-output/` (this file, sprint status, deferred work, epics, `reviews/story-12-18-*`, `reviews/simulator-review-2027-01-01.md`)
