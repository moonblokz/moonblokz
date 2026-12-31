# Proposal: capacity profile of the RP2040 (Story 11.8, DEC-676)

2026-12-30. **Accepted by the Project Lead on 2026-12-30 → DEC-678**, with a goal for the user's own code: 50 KB of RAM with `schnorr`, about 25 KB with the BLS schemes, at the end of Epic 16. That needs the smaller radio buffers of Story 12.17. After the change the gate measures 31.7 / 8.8 / 5.0 KB free (`_bmad-output/reviews/story-11-8-profile/`).

Correction to "Flash": Epic 16 plans OTA for the ESP32-S3, so the RP2040 needs room for one image, not two. Each figure is marked **M** measured (from the built image), **C** calculated from measured values, or **A** assumed. 1 KB = 1 000 B. Nothing was run on a board.

## Proposal

| | `schnorr` | `bls-min-sig` | `bls-min-pk` |
|---|---:|---:|---:|
| `MAX_NODES` today | 1 000 | 258 | 211 |
| **`MAX_NODES` proposed** | **1 000** | **1 000** | **500** |
| `MAX_BLOCKS` (unchanged) | 654 | 654 | 654 |
| Free RAM, radio linked (C) | 30.7 KB | 7.7 KB | 5.0 KB |
| Free flash beside one image with `logging` (M) | 434 KB | 371 KB | 375 KB |

1. **Nodes 1 000 / 1 000 / 500.** `bls-min-pk` with 1 000 nodes is 4.5 KB short with today's radio buffers. Decide it again after Story 12.17, which sets the buffer sizes.
2. **Blocks 654.** More slots take 2 048 B of flash and 52 B of RAM each and would use up the room for a second image.
3. **Chain defaults (D2) unchanged:** `max_node_count` 1 000, `W` = 504, `H` = 50. `bls-min-pk` then cannot join a chain with the default `max_node_count`, as today.
4. **The footprint gate counts the measured radio**, not the three estimated rows (75.8 KB): they are about 15.8 KB too low.

**Condition:** the radio receive task has to build its state in place (see below). Without that no scheme fits.

## What the radio-linked build showed

A throwaway build linked the radio library (`memory-config-medium`) on Core 1 and every public call of the blockchain. The patches and results are in `_bmad-output/reviews/story-11-8-radio/`.

- **The radio's receive task needs 64 352 B of stack (M); Core 1 has 8 192 B.** It is linked nowhere in the node today, so nothing is broken now, but Story 12.6 would overflow the stack. The task builds its relay manager (22 KB) on the stack and then copies it. Built in place, in the throwaway copy only, the peak is 26 504 B (M). With the usual 25 % on top, Core 1 needs 33 130 B (C).
- The radio and its connecting code take about 66.6 KB of static RAM (M), against the 61.4 KB row.
- No static RAM was found for the 4 096 B "crypto-lib scratch" row; the crypto works on the stack, which is measured. The row is left out below.

## RAM

Free = 270 336 B − static RAM − 1.25 × Core 0 peak − (1.25 × Core 1 peak − 8 192 B already in static RAM), with `logging`, radio state built in place.

| | `schnorr` | `bls-min-sig` | `bls-min-pk` |
|---|---:|---:|---:|
| Static RAM at today's `MAX_NODES` (M) | 175 912 | 161 128 | 162 392 |
| Core 0 peak × 1.25 (M × 1.25) | 38 745 | 62 520 | 72 500 |
| Core 1 beyond its present 8 192 B (C) | 24 938 | 24 938 | 24 938 |
| **Free at today's `MAX_NODES` (C)** | **30 741** | **21 750** | **10 506** |

Free RAM by profile (C; 19 B a node, 52 B a block slot):

| `MAX_NODES` | `MAX_BLOCKS` | `schnorr` | `bls-min-sig` | `bls-min-pk` | `bls-min-pk`, small radio buffers |
|---:|---:|---:|---:|---:|---:|
| 300 | 654 | 44 041 | 20 952 | 8 815 | 36 901 |
| 500 | 654 | 40 241 | 17 152 | **5 015** | 33 101 |
| 1 000 | 604 | 33 341 | 10 252 | −1 885 | 26 201 |
| 1 000 | 654 | **30 741** | **7 652** | −4 485 | 23 601 |
| 1 000 | 754 | 25 541 | 2 452 | −9 685 | 18 401 |
| 1 500 | 654 | 21 241 | −1 848 | −13 985 | 14 101 |
| 2 000 | 654 | 11 741 | −11 348 | −23 485 | 4 601 |

The rest of Epic 12 (message exchange between the cores, local interface) gets a reserve of 8 KB (A). So for the user's own code about 22.5 KB remain with `schnorr`, and nothing yet with the BLS schemes: `bls-min-sig` just covers the reserve, `bls-min-pk` with 500 nodes is 3 KB short of it. That room has to come from Story 12.17: the queues carry whole 2 KB messages by value, and `memory-config-small` alone frees 28 KB (M). Whether so small buffers work in the field is not known.

## Flash

The code region is 745 472 B (728 KiB).

| | `schnorr` | `bls-min-sig` | `bls-min-pk` |
|---|---:|---:|---:|
| Image with radio, with `logging` (M) | 311 436 | 374 436 | 370 628 |
| Image with radio, without `logging` (M) | 263 436 | 326 820 | 322 916 |
| Free beside one image, with / without (M) | 434 / 482 KB | 371 / 419 KB | 375 / 423 KB |
| Free in each half for two images, with (C) | 61.3 KB | −1.7 KB | 2.1 KB |
| Free in each half for two images, without (C) | 109.3 KB | 45.9 KB | 49.8 KB |

Until the OTA update (Story 16.4) all schemes have at least 371 KB for the reserve and the user's code. With two images of equal size only the builds without `logging` leave a useful reserve in every scheme. 604 slots would add 51 KB to each half, but give up the room for a longer rival branch (DEC-560). That choice belongs to Story 16.4. The rest of Epic 12 will enlarge the images; by how much is not known.

## Added at the code review (AC1.1)

- **Largest `MAX_BLOCKS` from the flash (C).** Beside one image with the radio and `logging`, and without any reserve, about 211 / 181 / 183 slots more: 865 / 835 / 837. Each also takes 52 B of RAM. With 100 KB kept for the user's code, and room for the code still to come, about 750 (726 as the cautious value).
- **Balance blocks in the window (C).** Every node is listed once in `W` = 504 blocks: 26 blocks with `schnorr` and 1 000 nodes, 63 with `bls-min-sig` and 1 000, 18 with `bls-min-pk` and 500.
- **Join time (C).** A joining node verifies the window. It grows in proportion to `W`: 750 slots with `W` = 600 would add about a fifth. With `W` unchanged it does not change.
- **Flash shares.** 100 KB for the user's code; the rest, about 334 / 271 / 275 KB with `logging`, for the code up to Epic 16 and as a reserve. How they divide is not known yet.

## Alternatives

- **(b) `bls-min-pk` with 300 nodes:** covers the 8 KB reserve now, but gives a smaller network.
- **(c) 1 000 nodes with every scheme:** `bls-min-pk` would pass today's gate with its estimated rows, but not fit once the radio is linked.
- **(d) `schnorr` with 2 000 nodes:** fits with 11.7 KB; useful only on a chain with a higher `max_node_count`, and balance blocks take 52 of the 504 positions.
- **(e) 604 blocks:** the least that holds the default chain (`W + 2·H`); 2.6 KB of RAM and 102 KB of flash more.

## To decide

1. The profile: 1 000 / 1 000 / 500 nodes and 654 blocks?
2. The in-place construction of the radio state: in Story 12.17 with the buffers (proposed), or at once as its own small change?
3. The footprint gate with the measured radio rows from now on?
