# Story 12.18: measurements with the finished control

`seeds.py` and `follow_block.py` control the simulator through its port; how to run them is at their beginning. All runs: 280 virtual seconds to get to know the neighbours, then one block of 2000 bytes (10 packets) from one node. 120 runs take two seconds.

| File | Content |
|---|---|
| `channel-before-after.txt` | the corrections of the channel one after the other, 40 seeds, two scenes (AC6.3) |
| `seeds-100-nodes.txt` | 120 seeds of `100_random_nodes`, block from node 6000 (AC8) |
| `seed-60.txt` | the slowest of them, every packet of the block |
| `mutants.py`, `mutants.txt` | deliberate faults and the tests that found them |

## The slowest run (AC8)

Seed 60 needs 87.5 s to half of the nodes, the median is 17.2 s. The cause is found:

1. The block reaches 28 nodes in 18 s. To the rest of the scene it has to cross a gap with weak links.
2. Eight nodes beyond the gap hear the block. Four of them lack a single packet of ten, lost on the weak link, not by a collision (none of them had one). Who lacks a packet passes nothing on. After 20 s nobody sends any more.
3. The requests for missing parts (type 5) come 80 s after the start of the block. The library looks for missing parts at fixed times, every `retry_interval_for_missing_packets` (60 s) since the start of the node, and then asks only for messages whose newest packet is at least 60 s old. So a node waits between 60 and 120 s, here 73 s.
4. Within 8 s after the requests the block has reached half of the nodes.

So a block that gets stuck at a weak crossing loses one to two minutes. This needs no collision and no fault of the simulator. The slow run of Story 12.16 (94 s) and the one of the probe (94 s) fit this, but they were not examined; whether they had the same cause is not shown.

In the simulator all nodes start at the same moment and therefore ask at the same moment. Real nodes do not; the waiting time of 60 to 120 s is the same.

Whether the library should ask earlier is a question for the radio, not for this story (`deferred-work.md`).
