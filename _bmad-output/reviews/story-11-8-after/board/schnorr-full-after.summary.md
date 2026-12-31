# RP2040 timing bench — after

Source log: `schnorr-full-after.log`. Times in µs (1 µs embassy timer).

Node-seed derivation (8 runs): min 336, median 349.5, max 1370

Signing, one `CryptoTrait::sign` (8 runs): min 159508, median 159552.5, max 160082

Core 0 painted high-water: 21644 B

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
- closed for 10 s: lost lines counted: 141
- run passed

Head line on the console, room in the queue: median 180.5 µs (max 228); full queue: median 9.0 µs, 8 of 180 lines lost.

- lost lines are counted: yes
- a notice stands before a line and has its level: yes
- a long line is cut and ended: yes

| Phase | Kind | n | outcomes | min | median | max | records |
|---|---|---:|---|---:|---:|---:|---|
| F erase | erase | 1 | 1 | 256549 | 256549 | 256549 | 2..2 |
| F #1 genesis | block | 1 | 2 | 282805 | 282805 | 282805 | 4..4 |
| F #0 genesis | block | 1 | 2 | 1382608 | 1382608 | 1382608 | 6..6 |
| F #2 reg x5 | block | 1 | 2 | 2524298 | 2524298 | 2524298 | 8..8 |
| F #3 filler | block | 1 | 2 | 529496 | 529496 | 529496 | 10..10 |
| F #4 reg x9 | block | 1 | 2 | 4342752 | 4342752 | 4342752 | 12..12 |
| F #5 reg x9 | block | 1 | 2 | 4387270 | 4387270 | 4387270 | 14..14 |
| F #6 reg x9 | block | 1 | 2 | 4388389 | 4388389 | 4388389 | 16..16 |
| F #7 filler | block | 1 | 2 | 528092 | 528092 | 528092 | 18..18 |
| F #8 reg x6 | block | 1 | 2 | 3035555 | 3035555 | 3035555 | 20..20 |
| F #9 funding | block | 1 | 2 | 4337043 | 4337043 | 4337043 | 22..22 |
| F #10 filler | block | 1 | 2 | 524947 | 524947 | 524947 | 24..24 |
| F #11 filler | block | 1 | 2 | 521288 | 521288 | 521288 | 26..26 |
| F #12 filler | block | 1 | 2 | 523582 | 523582 | 523582 | 28..28 |
| F #13 filler | block | 1 | 2 | 527092 | 527092 | 527092 | 30..30 |
| F #14 filler | block | 1 | 2 | 525104 | 525104 | 525104 | 32..32 |
| F #15 filler | block | 1 | 2 | 526458 | 526458 | 526458 | 34..34 |
| F #16 full balance 39 | block | 1 | 2 | 399900 | 399900 | 399900 | 36..36 |
| F #17 config | block | 1 | 2 | 525667 | 525667 | 525667 | 38..38 |
| F #18 tx x18 by others | block | 1 | 2 | 4376904 | 4376904 | 4376904 | 40..40 |
| F #19 filler | block | 1 | 2 | 527646 | 527646 | 527646 | 42..42 |
| F #20 tx x18 by node 0 | block | 1 | 2 | 4339944 | 4339944 | 4339944 | 44..44 |
| F #21 tx x18 by others | block | 1 | 2 | 4389754 | 4389754 | 4389754 | 46..46 |
| F #22 tx x18 by node 0 | block | 1 | 2 | 4339402 | 4339402 | 4339402 | 48..48 |
| F #23 filler | block | 1 | 2 | 525250 | 525250 | 525250 | 50..50 |
| F #24 tx x18 by others | block | 1 | 2 | 4369809 | 4369809 | 4369809 | 52..52 |
| F #25 tx x18 by node 0 | block | 1 | 2 | 4324868 | 4324868 | 4324868 | 54..54 |
| F #26 tx x18 by others | block | 1 | 2 | 4410643 | 4410643 | 4410643 | 56..56 |
| F #27 filler | block | 1 | 2 | 526250 | 526250 | 526250 | 58..58 |
| F #28 tx x18 by node 0 | block | 1 | 2 | 4337779 | 4337779 | 4337779 | 60..60 |
| F #29 tx x18 by others | block | 1 | 2 | 4402922 | 4402922 | 4402922 | 62..62 |
| F #30 tx x18 by node 0 | block | 1 | 2 | 4328673 | 4328673 | 4328673 | 64..64 |
| F #31 filler | block | 1 | 2 | 526290 | 526290 | 526290 | 66..66 |
| F #32 full balance 39 | block | 1 | 2 | 402335 | 402335 | 402335 | 68..68 |
| F #33 config | block | 1 | 2 | 523594 | 523594 | 523594 | 70..70 |
| F #34 tx x18 by others | block | 1 | 2 | 4372108 | 4372108 | 4372108 | 72..72 |
| F #35 filler | block | 1 | 2 | 529804 | 529804 | 529804 | 74..74 |
| F #36 tx x18 by node 0 | block | 1 | 2 | 4320555 | 4320555 | 4320555 | 76..76 |
| F #37 tx x18 by others | block | 1 | 2 | 4359831 | 4359831 | 4359831 | 78..78 |
| F #38 tx x18 by node 0 | block | 1 | 2 | 4321303 | 4321303 | 4321303 | 80..80 |
| F #39 filler | block | 1 | 2 | 532106 | 532106 | 532106 | 82..82 |
| F #40 tx x18 by others | block | 1 | 2 | 4381344 | 4381344 | 4381344 | 84..84 |
| F #41 tx x18 by node 0 | block | 1 | 2 | 4322462 | 4322462 | 4322462 | 86..86 |
| F #42 tx x18 by others | block | 1 | 2 | 4381322 | 4381322 | 4381322 | 88..88 |
| F #43 filler | block | 1 | 2 | 533434 | 533434 | 533434 | 90..90 |
| F #44 tx x18 by node 0 | block | 1 | 2 | 4323430 | 4323430 | 4323430 | 92..92 |
| F #45 tx x18 by others | block | 1 | 2 | 4408193 | 4408193 | 4408193 | 94..94 |
| F #46 tx x18 by node 0 | block | 1 | 2 | 4326939 | 4326939 | 4326939 | 96..96 |
| F #47 filler | block | 1 | 2 | 525961 | 525961 | 525961 | 98..98 |
| F #48 full balance 39 | block | 1 | 2 | 395518 | 395518 | 395518 | 100..100 |

Per-record times are in the log (`R <idx> <kind> <expect> <got> us=<t>`).
