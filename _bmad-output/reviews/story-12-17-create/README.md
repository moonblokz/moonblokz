# Measurements for the create-story of Story 12.17

Throwaway: `probe.py` changes a copy of the simulator and the radio library, `measure.py` runs it. Nothing of it goes into the code. Scene `100_random_nodes` unless named otherwise, 300 virtual seconds after the first block. With its default settings the probe gives the same trace as the simulator of `main` 4208f6b (20 seeds compared).

| File | Question |
|---|---|
| `profiles.txt` | buffers of large, medium and small; the application busy for 0, 250 and 14 000 ms with each new block or support |
| `hold.txt` | a relay stays in the wait pool while the outgoing queue is full |
| `missing-packets.txt` | when a node asks for missing packets |
| `redraw.txt` | a heard copy moves a waiting relay only if it reached a further node |
| `candidate.txt` | the recommended sizes and rules together |
| `one-more.txt` | one place more in one buffer |
| `outgoing.txt` | two, three or four outgoing places, all loads, up to 120 seeds |
| `incoming.txt` | 2, 3, 5 or 10 incoming places; the application busy for 250 ms to 14 s |
| `full-incoming.txt` | the sizes of D2; a question leaves a place free (`ask`), a complete message waits among the fragments (`keep`) |
| `missing-packets-2.txt`, `missing-packets-3.txt` | when to ask, with the sizes of D2; `-3` also leaves one outgoing place to the application |
| `defaults.txt` | the default timings of the configuration; which buffer loses blocks |
| `reserve.txt` | one outgoing place left to the application |

| `delays.txt`, `delays-combined.txt`, `delays-echo.txt`, `delays-start.txt`, `delays-proposal.txt` | the delays of the radio at 250 and 125 kHz, run by `delays.py`, which begins after the first echo messages; its head explains the letters |
| `echo-start.txt` | the first echo request on its own delay: all nodes start together, or join one after the other |
| `bandwidth.txt` | 125 against 250 kHz, with 3 dB less noise at 125 kHz, in denser and sparser networks (scene copies with a changed noise floor and path loss) |
| `redraw-2.txt` | as `redraw.txt`, with the delays of D11 at 125 kHz |
| `finished.txt` | the finished code after each task against `main`, run by `finished.py`; the last part, with the sizes of D2, is the result of the story. `probe_finished.py` adds only the load and the counters, and gives the same numbers as the plain build |
| `evict.txt`, `probe_evict.py`, `evict_model.py` | which message a full fragment buffer drops: five rules in the simulator, and a model of them and a sixth under forged packets, single ones and pairs that make a complete block |

The files of the two rows with the default timings above (`-2`, `-3`, `defaults`, `reserve`) began 280 s after the start, in the middle of the first echo messages: a network under load, not the normal case.

`delay5`, `defaults` and `defaults-scoring` are copies of `100_random_nodes` with `relay_position_delay` 5; with 10 and `delay_between_tx_messages` 20; and with the default `scoring_matrix` as well. The echo interval stays that of the scene (3 minutes, default 1440), so there is more echo traffic than on a real chain.

Loads: `one` block; `five` blocks from five nodes, 5 s apart; `round`, one block that 40 nodes support. In the lists of losses the number is the message type (5 part request, 6 block, 9 support, 15 a question or an answer without a message).

Limits: the receive packet queue and the queue of receive states were not limited. The five-block load is heavier than any expected traffic. 14 000 ms stands for a BLS check and is an assumption for blocks and supports alike. Losses in the incoming queue count every copy, also of a support the node already has.

## `stack/`: static memory and stack of the radio

Whole node, linked with the radio in a throwaway copy (`../story-11-8-radio/radio_patch.py`; since 12.16 its two calls that build a message also need an `unwrap_or_else`). `schnorr`, with records. `cut.py` makes the two changes to the code, `drive.py` builds and measures, `again.py` reads the stack again with the corrected tool (`stack_radio.diff`). They expect the copies side by side in a folder named `scratchpad`.

`results.txt`: `node` is today's code, `inplace` the patch of Story 11.8, `A` separate functions, `B` the `const` value, `z` or `3` the level; `L1`, `L2`, `Ls`, `o3lib` only the library at that level; `D2o3` is `o3lib` with the sizes of D2. Not run on a board.
