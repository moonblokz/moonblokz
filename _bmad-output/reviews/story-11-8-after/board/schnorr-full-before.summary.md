# RP2040 timing bench — before

Source log: `schnorr-full-before.log`. Times in µs (1 µs embassy timer).

Node-seed derivation (8 runs): min 384, median 408.5, max 1353

Signing, one `CryptoTrait::sign` (8 runs): min 159531, median 159564.5, max 160218

Core 0 painted high-water: 21524 B

Answers against the replay on the computer: 50 on the board, 0 differ or are missing.


What the script saw:

- /LT: as it says
- /LD: as it says
- /LI: as it says
- /LW: as it says
- /LE: as it says
- /LO: as it says
- /LI: as it says
- /LM bench,W: as it says
- /LM bench,-: as it says
- closed for 10 s: lost lines counted: 138
- run passed

Head line on the console, room in the queue: median 202.0 µs (max 242); full queue: median 9.0 µs, 8 of 915 lines lost.

- lost lines are counted: yes
- a notice stands before a line and has its level: yes
- a long line is cut and ended: yes

| Phase | Kind | n | outcomes | min | median | max | records |
|---|---|---:|---|---:|---:|---:|---|
| F erase | erase | 1 | 1 | 256762 | 256762 | 256762 | 2..2 |
| F #1 genesis | block | 1 | 2 | 279305 | 279305 | 279305 | 4..4 |
| F #0 genesis | block | 1 | 2 | 1382352 | 1382352 | 1382352 | 6..6 |
| F #2 reg x5 | block | 1 | 2 | 2507027 | 2507027 | 2507027 | 8..8 |
| F #3 filler | block | 1 | 2 | 524112 | 524112 | 524112 | 10..10 |
| F #4 reg x9 | block | 1 | 2 | 4284359 | 4284359 | 4284359 | 12..12 |
| F #5 reg x9 | block | 1 | 2 | 4303221 | 4303221 | 4303221 | 14..14 |
| F #6 reg x9 | block | 1 | 2 | 4285874 | 4285874 | 4285874 | 16..16 |
| F #7 filler | block | 1 | 2 | 526636 | 526636 | 526636 | 18..18 |
| F #8 reg x6 | block | 1 | 2 | 2950127 | 2950127 | 2950127 | 20..20 |
| F #9 funding | block | 1 | 2 | 4333704 | 4333704 | 4333704 | 22..22 |
| F #10 filler | block | 1 | 2 | 520292 | 520292 | 520292 | 24..24 |
| F #11 filler | block | 1 | 2 | 520468 | 520468 | 520468 | 26..26 |
| F #12 filler | block | 1 | 2 | 522918 | 522918 | 522918 | 28..28 |
| F #13 filler | block | 1 | 2 | 522334 | 522334 | 522334 | 30..30 |
| F #14 filler | block | 1 | 2 | 520123 | 520123 | 520123 | 32..32 |
| F #15 filler | block | 1 | 2 | 526412 | 526412 | 526412 | 34..34 |
| F #16 full balance 39 | block | 1 | 2 | 303060 | 303060 | 303060 | 36..36 |
| F #17 config | block | 1 | 2 | 522835 | 522835 | 522835 | 38..38 |
| F #18 tx x18 by others | block | 1 | 2 | 4317235 | 4317235 | 4317235 | 40..40 |
| F #19 filler | block | 1 | 2 | 535115 | 535115 | 535115 | 42..42 |
| F #20 tx x18 by node 0 | block | 1 | 2 | 4334654 | 4334654 | 4334654 | 44..44 |
| F #21 tx x18 by others | block | 1 | 2 | 4328042 | 4328042 | 4328042 | 46..46 |
| F #22 tx x18 by node 0 | block | 1 | 2 | 4333343 | 4333343 | 4333343 | 48..48 |
| F #23 filler | block | 1 | 2 | 522210 | 522210 | 522210 | 50..50 |
| F #24 tx x18 by others | block | 1 | 2 | 4312822 | 4312822 | 4312822 | 52..52 |
| F #25 tx x18 by node 0 | block | 1 | 2 | 4320594 | 4320594 | 4320594 | 54..54 |
| F #26 tx x18 by others | block | 1 | 2 | 4352380 | 4352380 | 4352380 | 56..56 |
| F #27 filler | block | 1 | 2 | 525374 | 525374 | 525374 | 58..58 |
| F #28 tx x18 by node 0 | block | 1 | 2 | 4331181 | 4331181 | 4331181 | 60..60 |
| F #29 tx x18 by others | block | 1 | 2 | 4347662 | 4347662 | 4347662 | 62..62 |
| F #30 tx x18 by node 0 | block | 1 | 2 | 4329198 | 4329198 | 4329198 | 64..64 |
| F #31 filler | block | 1 | 2 | 526453 | 526453 | 526453 | 66..66 |
| F #32 full balance 39 | block | 1 | 2 | 303995 | 303995 | 303995 | 68..68 |
| F #33 config | block | 1 | 2 | 519449 | 519449 | 519449 | 70..70 |
| F #34 tx x18 by others | block | 1 | 2 | 4317409 | 4317409 | 4317409 | 72..72 |
| F #35 filler | block | 1 | 2 | 528975 | 528975 | 528975 | 74..74 |
| F #36 tx x18 by node 0 | block | 1 | 2 | 4313478 | 4313478 | 4313478 | 76..76 |
| F #37 tx x18 by others | block | 1 | 2 | 4301802 | 4301802 | 4301802 | 78..78 |
| F #38 tx x18 by node 0 | block | 1 | 2 | 4319508 | 4319508 | 4319508 | 80..80 |
| F #39 filler | block | 1 | 2 | 529290 | 529290 | 529290 | 82..82 |
| F #40 tx x18 by others | block | 1 | 2 | 4323626 | 4323626 | 4323626 | 84..84 |
| F #41 tx x18 by node 0 | block | 1 | 2 | 4326234 | 4326234 | 4326234 | 86..86 |
| F #42 tx x18 by others | block | 1 | 2 | 4329943 | 4329943 | 4329943 | 88..88 |
| F #43 filler | block | 1 | 2 | 532104 | 532104 | 532104 | 90..90 |
| F #44 tx x18 by node 0 | block | 1 | 2 | 4315975 | 4315975 | 4315975 | 92..92 |
| F #45 tx x18 by others | block | 1 | 2 | 4345740 | 4345740 | 4345740 | 94..94 |
| F #46 tx x18 by node 0 | block | 1 | 2 | 4322291 | 4322291 | 4322291 | 96..96 |
| F #47 filler | block | 1 | 2 | 526296 | 526296 | 526296 | 98..98 |
| F #48 full balance 39 | block | 1 | 2 | 308566 | 308566 | 308566 | 100..100 |

Per-record times are in the log (`R <idx> <kind> <expect> <got> us=<t>`).
