# Trials for the create-story of 12.6 (2027-01-02)

Made in a throwaway copy of `main` facf21a, scheme `schnorr`, block size 2015. Nothing was run on a board.

## 1. The node runtime with the radio library as a dependency

`moonblokz-radio-lib` was added with `default-features = false`, and a function that takes `&RadioCommunicationManager`, requires it to be `Send` and awaits `receive_message`.

| Build | Result |
|---|---|
| host tests, dev-dependency with `radio-device-simulator`, `memory-config-medium` | builds, the 9 tests pass |
| RP2040, `radio-device-rp-lora-sx1262`, `memory-config-medium` | builds |
| RP2040, no radio feature (what `check.sh device` builds today) | 17 errors in the radio library |

So the reference may go from one core to the other, and every build of the runtime has to name a radio device.

## 2. Does every block of the active chain have accepted signatures?

An assertion at the end of each state-changing call and in the block queries, only in Ready: every entry with the active flag also has `FLAG_SIGNATURES_ACCEPTED`. Run over the 1 383 tests of the blockchain crate.

| Assertion | Tests that fail |
|---|---|
| all blocks | 826, all at block #0 |
| without block #0 | 826, all at block #1 |
| without #0 and #1 | 3, all at block #7 |

- **#0 and #1** lack the flag on the node that founded the chain: genesis writes it into the storage but not into the entry in RAM. A test states the missing flag (`the_fr3_pass_equals_the_head_extension_under_the_new_rules`, "the founder's own", "never judged them"). The comment is not right: genesis runs the per-block step over both blocks (`build_and_commit_genesis`).
- **The three others** are tests in `proposer.rs` that put a block on the active chain by hand (`plant_on_chain`).

With the flag set at genesis (two lines) the assertion holds for all blocks, and of the other tests only the one named above fails.

So today the flag alone would make the founder answer "I do not have it" for its own two blocks.
This shows what the tests reach, not that no other path exists.

## 3. Who answers a request for block parts (D7, D13)

`parts_probe.py` changes a throwaway copy of the simulator and the radio library, `parts.py` runs it, `parts.txt` holds the results: profile `medium`, the default timings, 400 virtual seconds (ten blocks 700, labyrinth 900), 100 seeds for one block and 30 for the others.

- `accepted`: every node accepts the block's signatures. `side`: no node does, as with a side block or among nodes that are Collecting.
- `creator`, `half`, `all`: besides the creator, 0, 50 or 100 % of the nodes give parts of a block they received.
- `noask`: a block handed over without accepted signatures is still collected when it is heard again, but its missing packets are not asked for.

The setting `accepted-all` is the program of today. Times to all nodes count only the blocks that reached all.

Limits: that nobody accepts a side block is the extreme case. The request for a whole missing block (FR19), with which a later block repairs a gap, is not simulated. The application needs no time for its checks. Forged blocks were not simulated.

## 4. Which board is this? (D12)

`board/board.rs` and `board/main.patch` are for a throwaway copy of `crates/moonblokz-radio-lib/examples/moonblokz-radio-embedded-test`. At each start the example tries both sets of pins: it resets the chip, reads the LoRa sync word (`1424` after a reset), writes another value and reads it back. A set of pins counts only if both values fit. The example then goes on with the pins it found, so it runs on both kinds of board, whatever their identifier. After flashing it restarts itself ten times and logs the counts. The test block has 2 015 B, so that it takes 11 packets.

| Board | Starts | Found as module | Found as one piece |
|---|---|---|---|
| 2754, with a LoRa module, 2027-01-02 | 11, and 10 trials in one run before | 11 and 10 | 0 and 0 |
| 3094, one piece, 2027-01-02 | 11 | 0 | 11 |
| the same two after a loss of power, the first start at once | 11 each | 11 (2754), 0 (3094) | 0 (2754), 11 (3094) |
| 6953, with a LoRa module, 2027-01-02 | 11 | 11 | 0 |

A trial takes 25 ms with a chip and 62 ms without (time limit). A block of 11 packets left the board in about 4.5 s: the 400 ms between packets count from the start of a packet.

Single blocks of 11 packets arrived complete in both directions. The example restarted half a second after a received message when its own sending was switched off (`/S_0_`): the time of the next sending overflowed. Corrected in the example; the radio library was not the cause. `main.patch` also makes the example name the place of a panic after the restart, and logs the channel check at debug level.

`board/two_boards.py` is the test with both boards (AC9 point 1), run with 2754 and 6953 on 2027-01-02:

| | Blocks | Complete | Packets of the first sending |
|---|---|---|---|
| in turn, two runs | 12 | 12 | all |
| both at once, 12 rounds | 24 | 24 | 19 blocks whole; 5 blocks 2 to 7 of 11, complete after 66 to 81 s by one request each |

The channel check found the channel busy 37 times and never ended in an error or a time limit. The five blocks (`at-once.txt`) fall into rounds in which a board waited with a packet of its own: each new check breaks off the reception of the packet that is arriving (DEC-691, Story 12.12).

A second fault of the example was corrected: it answered a request for packets with other bytes than the block had been sent with, so the parts never fitted and a block was completed with the wrong content. `board/picoboot.py` programs a board when macOS does not mount its drive. Rounds have to be 16 s apart, or one board is still in its pause of 5 s and the two do not start together.
