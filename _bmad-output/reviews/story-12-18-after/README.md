# Story 12.18: measurements with the finished control

`seeds.py` and `follow_block.py` control the simulator through its port; how to run them is at their beginning. Each run: 280 to 339 virtual seconds to get to know the neighbours, then one block of 2000 bytes (10 packets) from one node. 120 runs take a few seconds.

| File | Content |
|---|---|
| `channel-before-after.txt` | the corrections of the channel one after the other, 40 seeds, two scenes (AC6.3) |
| `seeds-100-nodes.txt` | 120 seeds of `100_random_nodes`, block from node 6000 (AC8) |
| `seed-118.txt`, `seed-60.txt` | two of the slowest, every packet of the block (`follow_block.py`, 130 s) |
| `window.txt` | the same commands with the window, without it, and as a replay with the window: same trace (AC5.2, 5.6); nothing listens without `--port` (AC1.1) |
| `mutants.py`, `mutants.txt` | deliberate faults and the tests that found them |

## The slow runs (AC8)

Half of the nodes are reached after 17.6 s (median), in the slowest run, seed 118, after 111.9 s. The cause is found, and it is the same in the three slowest (118, 8, 60). Seed 60 as the example:

1. The block reaches 28 nodes in 18 s. To the rest of the scene it has to cross a gap with weak links.
2. Eight nodes beyond the gap hear the block, but not all of it. Four of them lack a single packet of ten, lost on the weak link and not by a collision (end of `seed-60.txt`). Who lacks a packet passes nothing on. After 20 s nobody sends any more.
3. The first requests for missing packets (type 5) come 80 s after the start of the block. The library looks for missing packets at fixed times, every `retry_interval_for_missing_packets` (60 s) since the start of the node, and then asks only for a message whose newest packet is at least 60 s old. So a node waits between 60 and 120 s, here 73 s.
4. Within 8 s after the requests the block has reached half of the nodes.

**This is not rare.** In 89 of 120 runs missing packets were asked for. Mostly half of the nodes are reached before; then the wait delays the rest: the median to all nodes is 101 s.

The slow run of Story 12.16 (92 s) and the one of the probe (94 s) fit this, but they were not examined; whether they had the same cause is not shown.

In the simulator all nodes start at the same moment and therefore ask at the same moment. Real nodes do not; the wait of 60 to 120 s is the same. How long a run takes depends on when the block starts within the 60 s; therefore `seeds.py` spreads the starts.

Whether the library should ask earlier is a question for the radio, not for this story (`deferred-work.md`).
