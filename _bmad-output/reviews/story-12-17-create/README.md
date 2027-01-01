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

Loads: `one` block; `five` blocks from five nodes, 5 s apart; `round`, one block that 40 nodes support. In the lists of losses the number is the message type (5 part request, 6 block, 9 support, 15 a question or an answer without a message).

Limits: the receive packet queue and the queue of receive states were not limited. The five-block load is heavier than any expected traffic. 14 000 ms stands for a BLS check and is an assumption for blocks and supports alike. Losses in the incoming queue count every copy, also of a support the node already has.
