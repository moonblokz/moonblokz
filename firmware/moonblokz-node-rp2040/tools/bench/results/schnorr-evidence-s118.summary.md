# RP2040 timing bench — schnorr-evidence-s118

Source log: `schnorr-evidence-s118.log`. Times in µs (1 µs embassy timer).

Node-seed derivation (8 runs): min 346, median 372.5, max 1366

Signing, one `CryptoTrait::sign` (8 runs): min 159514, median 159639.0, max 160190

Core 0 painted high-water: 21644 B

Answers against the replay on the computer: 72 on the board, 0 differ or are missing.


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

Head line on the console, room in the queue: median 178.0 µs (max 228); full queue: median 9.0 µs, 8 of 170 lines lost.

- lost lines are counted: yes
- a notice stands before a line and has its level: yes
- a long line is cut and ended: yes

| Phase | Kind | n | outcomes | min | median | max | records |
|---|---|---:|---|---:|---:|---:|---|
| E3 erase | erase | 1 | 1 | 256466 | 256466 | 256466 | 2..2 |
| E3 #1 collecting | block | 1 | 2 | 279936 | 279936 | 279936 | 4..4 |
| E3 #0 genesis pass | block | 1 | 2 | 1383219 | 1383219 | 1383219 | 6..6 |
| E3 #2 tx | block | 1 | 2 | 2747274 | 2747274 | 2747274 | 8..8 |
| E3 #3 tx | block | 1 | 2 | 521328 | 521328 | 521328 | 10..10 |
| E3 #4 tx | block | 1 | 2 | 970029 | 970029 | 970029 | 12..12 |
| E3 #5 tx | block | 1 | 2 | 762637 | 762637 | 762637 | 14..14 |
| E3 #6 tx | block | 1 | 2 | 755575 | 755575 | 755575 | 16..16 |
| E3 #7 tx | block | 1 | 2 | 1189201 | 1189201 | 1189201 | 18..18 |
| E3 #8 balance | block | 1 | 2 | 310545 | 310545 | 310545 | 20..20 |
| E3 #9 config | block | 1 | 2 | 521438 | 521438 | 521438 | 22..22 |
| E3 #10 tx | block | 1 | 2 | 530918 | 530918 | 530918 | 24..24 |
| E3 #11 tx | block | 1 | 2 | 532151 | 532151 | 532151 | 26..26 |
| E3 #12 tx | block | 1 | 2 | 754979 | 754979 | 754979 | 28..28 |
| E3 #13 deviation | block | 1 | 2 | 532839 | 532839 | 532839 | 30..30 |
| E3 #14 evidence signers=3 | block | 1 | 2 | 1552109 | 1552109 | 1552109 | 32..32 |
| reads | state | 1 | 2 | 256 | 256 | 256 | 52..52 |
| reads | balance | 7 | 1,2 | 8 | 14 | 19 | 34..40 |
| reads | utxos | 1 | 1 | 53 | 53 | 53 | 51..51 |
| reads | by hash | 1 | 1 | 2781 | 2781 | 2781 | 50..50 |
| reads | by sequence | 9 | 1,2 | 71 | 2827 | 2909 | 41..49 |
| E4 erase | erase | 1 | 1 | 256438 | 256438 | 256438 | 54..54 |
| E4 #1 collecting | block | 1 | 2 | 277942 | 277942 | 277942 | 56..56 |
| E4 #0 genesis pass | block | 1 | 2 | 1382359 | 1382359 | 1382359 | 58..58 |
| E4 #2 tx | block | 1 | 2 | 2749046 | 2749046 | 2749046 | 60..60 |
| E4 #3 tx | block | 1 | 2 | 529706 | 529706 | 529706 | 62..62 |
| E4 #4 tx | block | 1 | 2 | 1205703 | 1205703 | 1205703 | 64..64 |
| E4 #5 tx | block | 1 | 2 | 532600 | 532600 | 532600 | 66..66 |
| E4 #6 tx | block | 1 | 2 | 521838 | 521838 | 521838 | 68..68 |
| E4 #7 tx | block | 1 | 2 | 527918 | 527918 | 527918 | 70..70 |
| E4 #8 balance | block | 1 | 2 | 316741 | 316741 | 316741 | 72..72 |
| E4 #9 config | block | 1 | 2 | 515473 | 515473 | 515473 | 74..74 |
| E4 #10 tx | block | 1 | 2 | 530698 | 530698 | 530698 | 76..76 |
| E4 #11 tx | block | 1 | 2 | 529847 | 529847 | 529847 | 78..78 |
| E4 #12 tx | block | 1 | 2 | 528520 | 528520 | 528520 | 80..80 |
| E4 #13 deviation | block | 1 | 2 | 529765 | 529765 | 529765 | 82..82 |
| E4 #14 evidence signers=4 | block | 1 | 2 | 1904360 | 1904360 | 1904360 | 84..84 |
| reads | state | 1 | 2 | 257 | 257 | 257 | 106..106 |
| reads | balance | 9 | 1,2 | 10 | 14 | 19 | 86..94 |
| reads | utxos | 1 | 1 | 54 | 54 | 54 | 105..105 |
| reads | by hash | 1 | 1 | 2790 | 2790 | 2790 | 104..104 |
| reads | by sequence | 9 | 1,2 | 71 | 2845 | 2928 | 95..103 |

Per-record times are in the log (`R <idx> <kind> <expect> <got> us=<t>`).
