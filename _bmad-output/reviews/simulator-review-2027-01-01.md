# Code review of the radio simulator, 2027-01-01

Whole folder `tools/moonblokz-radio-simulator` at da330c4, one reviewer (`/code-review high`). Each finding was then checked against the code by reading; "measured" and "not seen" refer to the probe of Story 12.18. No code changed. The Project Lead accepted the last column on 2027-01-01; those not in 12.18 stand in `deferred-work.md`.

| | Finding | Where | Checked | Owner |
|---|---|---|---|---|
| 1 | A packet is evaluated before its airtime is over | `network.rs` `find_next_packet_to_process` | measured: 34 % of packets | 12.18 (F1) |
| 2 | The capture rule destroys the stronger packet | `network.rs` `process_packet_reception` | measured | 12.18 (F2, D3) |
| 3 | dBm compared with dB: a receiver locked to a packet still receives the next | same | read | 12.18 (F3, D3) |
| 4 | A CAD response that finds the node's queue full is lost; the node then never sends again | `network.rs` `process_cad_requests` | read; not seen in 80 runs (two scenes, 40 seeds) | 12.18 |
| 5 | Scenes of 1001 to 10 000 nodes are accepted, but only 1000 nodes can start; the network task later stands still | `validate_scene`, `initialize_nodes` | read | 12.18 |
| 6 | Network task and node can wait for each other's full queue for ever | `network.rs`, three `send().await` to a node | read; not seen in the same 80 runs | 12.18 |
| 7 | Replay drops the waiting event when a command arrives; the specification wants the inner loop to go on | `analyzer/task.rs` | read | 12.18 |
| 8 | Replay subtracts real time from scaled time | `analyzer/task.rs` | read | 12.18 (D1 changes the clock) |
| 9 | Live log: a half-written line is taken as a whole one | `log_loader.rs` `next_line` | read | Epic 16 |
| 10 | One byte that is not UTF-8 ends the replay as if the file were finished | `log_loader.rs` `next_line` | read | Epic 16 |
| 11 | Long timestamp followed by `:[LEVEL]` is not recognised; the line is ignored | `log_parser.rs` `parse_timestamp` | read | Epic 16 |
| 12 | Sending a command stops the analyzer for up to 30 s, and a failure shows only in the log | `analyzer/task.rs` `handle_ui_command` | read | Epic 16 |
| 13 | On Windows, lowering the speed can throw virtual time back | `time_driver.rs` `set_simulation_speed_percent` | read | 12.18 (gone with D1 (c)) |
| 14 | A new, earlier deadline can be noticed up to 25 ms late (real time) | `time_driver.rs` `scheduler_thread` | read | 12.18 (gone with D1 (c)) |
| 15 | The radius of a circle is in metres but compared with world units | `geometry.rs` | read; no shipped scene is affected | chore |
| 16 | World without extent, width or height not positive, negative radius are accepted; the window can hang in `draw_grid` | both scene validators | read | chore |
| 17 | Correct rectangles are refused in latitude/longitude scenes | both scene validators | read | chore |
| 18 | After a scene that cannot be loaded the program has to be restarted | `network_task`, `analyzer_task`; `reset_to_mode_selector` is never called | read | 12.18 |
| 19 | Measurement events are lost when the window does not draw | `network.rs`, `analyzer/task.rs` | read | 12.18 (collector); analyzer: Epic 16 |
| 20 | A matrix with a missing row is shown with the values at the wrong nodes | `connection_matrix.rs` | read | 12.18 (the port returns matrices) |
| 21 | Two matrices arriving interleaved destroy each other | `connection_matrix.rs` | read | 12.18 |
| 22 | With the log level at WARN or ERROR no matrix arrives | `top_panel.rs` | read | 12.18 |
| 23 | Live mode: the distribution times contain the delay of the telemetry | `top_panel.rs`, `app_state.rs` | read | Epic 16 |
| 24 | Live mode: a measurement can be started without a connection to the hub | `right_panel.rs` | read | Epic 16 |
| 25 | The inspector can go on showing the node selected before | `app_state.rs` | read | chore |
| 26 | Simulation time and throughput include the time spent choosing the file | `app_state.rs`, `top_panel.rs` | read | 12.18 (D1, D2) |
| 27 | The minimal scene of the README does not load (`tx_maximum_random_delay` missing; one type is wrong) | `README.md` | read | chore |
