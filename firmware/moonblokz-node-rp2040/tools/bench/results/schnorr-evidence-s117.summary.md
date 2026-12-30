# RP2040 timing bench — schnorr-evidence-s117

Source log: `schnorr-evidence-s117.log`. Times in µs (1 µs embassy timer).

Node-seed derivation (8 runs): min 348, median 355.5, max 1364

Signing, one `CryptoTrait::sign` (8 runs): min 159434, median 159511.5, max 160101

Core 0 painted high-water: 21524 B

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

Head line on the console, room in the queue: median 199.0 µs (max 245); full queue: median 10.0 µs, 8 of 751 lines lost.

- lost lines are counted: yes
- a notice stands before a line and has its level: yes
- a long line is cut and ended: yes

| Phase | Kind | n | outcomes | min | median | max | records |
|---|---|---:|---|---:|---:|---:|---|
| E3 erase | erase | 1 | 1 | 256435 | 256435 | 256435 | 2..2 |
| E3 #1 collecting | block | 1 | 2 | 277970 | 277970 | 277970 | 4..4 |
| E3 #0 genesis pass | block | 1 | 2 | 1381049 | 1381049 | 1381049 | 6..6 |
| E3 #2 tx | block | 1 | 2 | 2732077 | 2732077 | 2732077 | 8..8 |
| E3 #3 tx | block | 1 | 2 | 519422 | 519422 | 519422 | 10..10 |
| E3 #4 tx | block | 1 | 2 | 967909 | 967909 | 967909 | 12..12 |
| E3 #5 tx | block | 1 | 2 | 756542 | 756542 | 756542 | 14..14 |
| E3 #6 tx | block | 1 | 2 | 748313 | 748313 | 748313 | 16..16 |
| E3 #7 tx | block | 1 | 2 | 1185965 | 1185965 | 1185965 | 18..18 |
| E3 #8 balance | block | 1 | 2 | 299971 | 299971 | 299971 | 20..20 |
| E3 #9 config | block | 1 | 2 | 515432 | 515432 | 515432 | 22..22 |
| E3 #10 tx | block | 1 | 2 | 528081 | 528081 | 528081 | 24..24 |
| E3 #11 tx | block | 1 | 2 | 529366 | 529366 | 529366 | 26..26 |
| E3 #12 tx | block | 1 | 2 | 752097 | 752097 | 752097 | 28..28 |
| E3 #13 deviation | block | 1 | 2 | 527967 | 527967 | 527967 | 30..30 |
| E3 #14 evidence signers=3 | block | 1 | 2 | 1544230 | 1544230 | 1544230 | 32..32 |
| reads | state | 1 | 2 | 261 | 261 | 261 | 52..52 |
| reads | balance | 7 | 1,2 | 7 | 13 | 18 | 34..40 |
| reads | utxos | 1 | 1 | 49 | 49 | 49 | 51..51 |
| reads | by hash | 1 | 1 | 2804 | 2804 | 2804 | 50..50 |
| reads | by sequence | 9 | 1,2 | 68 | 2814 | 2981 | 41..49 |
| E4 erase | erase | 1 | 1 | 256449 | 256449 | 256449 | 54..54 |
| E4 #1 collecting | block | 1 | 2 | 279895 | 279895 | 279895 | 56..56 |
| E4 #0 genesis pass | block | 1 | 2 | 1379581 | 1379581 | 1379581 | 58..58 |
| E4 #2 tx | block | 1 | 2 | 2732553 | 2732553 | 2732553 | 60..60 |
| E4 #3 tx | block | 1 | 2 | 524231 | 524231 | 524231 | 62..62 |
| E4 #4 tx | block | 1 | 2 | 1189914 | 1189914 | 1189914 | 64..64 |
| E4 #5 tx | block | 1 | 2 | 528577 | 528577 | 528577 | 66..66 |
| E4 #6 tx | block | 1 | 2 | 519107 | 519107 | 519107 | 68..68 |
| E4 #7 tx | block | 1 | 2 | 523291 | 523291 | 523291 | 70..70 |
| E4 #8 balance | block | 1 | 2 | 295908 | 295908 | 295908 | 72..72 |
| E4 #9 config | block | 1 | 2 | 518819 | 518819 | 518819 | 74..74 |
| E4 #10 tx | block | 1 | 2 | 526361 | 526361 | 526361 | 76..76 |
| E4 #11 tx | block | 1 | 2 | 526911 | 526911 | 526911 | 78..78 |
| E4 #12 tx | block | 1 | 2 | 524514 | 524514 | 524514 | 80..80 |
| E4 #13 deviation | block | 1 | 2 | 528292 | 528292 | 528292 | 82..82 |
| E4 #14 evidence signers=4 | block | 1 | 2 | 1891781 | 1891781 | 1891781 | 84..84 |
| reads | state | 1 | 2 | 256 | 256 | 256 | 106..106 |
| reads | balance | 9 | 1,2 | 7 | 13 | 19 | 86..94 |
| reads | utxos | 1 | 1 | 50 | 50 | 50 | 105..105 |
| reads | by hash | 1 | 1 | 2822 | 2822 | 2822 | 104..104 |
| reads | by sequence | 9 | 1,2 | 67 | 2817 | 2986 | 95..103 |

Per-record times are in the log (`R <idx> <kind> <expect> <got> us=<t>`).
