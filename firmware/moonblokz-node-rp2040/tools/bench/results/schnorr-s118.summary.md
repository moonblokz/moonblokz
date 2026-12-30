# RP2040 timing bench — schnorr-s118

Source log: `schnorr-s118.log`. Times in µs (1 µs embassy timer).

Node-seed derivation (8 runs): min 325, median 334.0, max 1347

Signing, one `CryptoTrait::sign` (8 runs): min 160058, median 160116.0, max 160623

Core 0 painted high-water: 28428 B

Answers against the replay on the computer: 375 on the board, 0 differ or are missing.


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

Head line on the console, room in the queue: median 183.0 µs (max 228); full queue: median 9.0 µs, 8 of 156 lines lost.

- lost lines are counted: yes
- a notice stands before a line and has its level: yes
- a long line is cut and ended: yes

| Phase | Kind | n | outcomes | min | median | max | records |
|---|---|---:|---|---:|---:|---:|---|
| A erase | erase | 1 | 1 | 256492 | 256492 | 256492 | 2..2 |
| A #1 collecting | block | 1 | 2 | 279881 | 279881 | 279881 | 4..4 |
| A #0 genesis pass | block | 1 | 2 | 1381060 | 1381060 | 1381060 | 6..6 |
| A #2 tx | block | 1 | 2 | 2747018 | 2747018 | 2747018 | 8..8 |
| A #3 tx | block | 1 | 2 | 523286 | 523286 | 523286 | 10..10 |
| A #4 tx | block | 1 | 2 | 970866 | 970866 | 970866 | 12..12 |
| A #5 tx | block | 1 | 2 | 760594 | 760594 | 760594 | 14..14 |
| A #6 tx | block | 1 | 2 | 753620 | 753620 | 753620 | 16..16 |
| A #7 tx | block | 1 | 2 | 1191251 | 1191251 | 1191251 | 18..18 |
| A #8 balance | block | 1 | 2 | 312727 | 312727 | 312727 | 20..20 |
| A #9 config | block | 1 | 2 | 520095 | 520095 | 520095 | 22..22 |
| A #10 tx | block | 1 | 2 | 532173 | 532173 | 532173 | 24..24 |
| A #11 tx | block | 1 | 2 | 532372 | 532372 | 532372 | 26..26 |
| reads | state | 1 | 2 | 252 | 252 | 252 | 46..46 |
| reads | balance | 7 | 1,2 | 9 | 13 | 21 | 28..34 |
| reads | utxos | 1 | 1 | 51 | 51 | 51 | 45..45 |
| reads | by hash | 1 | 1 | 2653 | 2653 | 2653 | 44..44 |
| reads | by sequence | 9 | 1,2 | 68 | 2770 | 2871 | 35..43 |
| A restart genesis-anchored 12 | restart | 1 | 2 | 1761766 | 1761766 | 1761766 | 48..48 |
| A #12 tx | block | 1 | 2 | 756349 | 756349 | 756349 | 50..50 |
| A #13 deviation | block | 1 | 2 | 534165 | 534165 | 534165 | 52..52 |
| A support member x3 | support | 3 | 1 | 233474 | 233825 | 236366 | 54..56 |
| A support non-member | support | 1 | 2 | 9162 | 9162 | 9162 | 58..58 |
| A support duplicate | support | 1 | 2 | 2597 | 2597 | 2597 | 60..60 |
| A #14 evidence | block | 1 | 2 | 1557328 | 1557328 | 1557328 | 62..62 |
| A #15 tx | block | 1 | 2 | 526988 | 526988 | 526988 | 64..64 |
| A #16 balance | block | 1 | 2 | 318588 | 318588 | 318588 | 66..66 |
| S #17 config replay | block | 1 | 2 | 522411 | 522411 | 522411 | 68..68 |
| S #18 scan n=1 d=1 r=0 | block | 1 | 2 | 547120 | 547120 | 547120 | 70..70 |
| S #19 scan n=1 d=8 r=4 | block | 1 | 2 | 538589 | 538589 | 538589 | 72..72 |
| S #20 scan n=18 d=8 r=4 | block | 1 | 2 | 4338737 | 4338737 | 4338737 | 74..74 |
| S #21 scan n=1 d=2 r=1 | block | 1 | 2 | 529882 | 529882 | 529882 | 76..76 |
| S #22 scan n=1 d=3 r=2 | block | 1 | 2 | 538846 | 538846 | 538846 | 78..78 |
| S #23 scan n=1 d=4 r=3 | block | 1 | 2 | 538807 | 538807 | 538807 | 80..80 |
| S #24 balance replay | block | 1 | 2 | 318711 | 318711 | 318711 | 82..82 |
| S #25 config replay | block | 1 | 2 | 517785 | 517785 | 517785 | 84..84 |
| S #26 scan n=1 d=5 r=2 | block | 1 | 2 | 541704 | 541704 | 541704 | 86..86 |
| S #27 scan n=1 d=6 r=3 | block | 1 | 2 | 543559 | 543559 | 543559 | 88..88 |
| S #28 scan n=1 d=7 r=4 | block | 1 | 2 | 543561 | 543561 | 543561 | 90..90 |
| S #29 scan n=1 d=8 r=5 | block | 1 | 2 | 543301 | 543301 | 543301 | 92..92 |
| S #30 scan n=18 d=8 r=5 | block | 1 | 2 | 4342574 | 4342574 | 4342574 | 94..94 |
| S #31 scan n=1 d=1 r=0 | block | 1 | 2 | 530722 | 530722 | 530722 | 96..96 |
| M #32 balance replay | block | 1 | 2 | 311352 | 311352 | 311352 | 98..98 |
| M #33 config replay | block | 1 | 2 | 520111 | 520111 | 520111 | 100..100 |
| M tx accept anchor h x80 | tx | 80 | 2 | 218718 | 223555.5 | 228119 | 102..181 |
| M tx accept anchor h+1-W x8 | tx | 8 | 2 | 235403 | 236487.0 | 240607 | 183..190 |
| M tx accept high fee x4 | tx | 4 | 2 | 224461 | 226255.5 | 227321 | 192..195 |
| M tx defer unknown node x12 | tx | 12 | 5 | 3466 | 3509.5 | 3615 | 197..208 |
| M tx defer short balance x12 | tx | 12 | 5 | 225444 | 226357.5 | 228706 | 210..221 |
| M tx defer vote target x12 | tx | 12 | 5 | 221482 | 223590.5 | 226245 | 223..234 |
| M tx duplicate in mempool x2 | tx | 2 | 4 | 2086 | 2096.5 | 2107 | 236..237 |
| M tx reject bad signature | tx | 1 | 6 | 225317 | 225317 | 225317 | 239..239 |
| M tx reject fee below minimum | tx | 1 | 6 | 2999 | 2999 | 2999 | 241..241 |
| M tx reject anchor below window | tx | 1 | 6 | 1993 | 1993 | 1993 | 243..243 |
| M tx already confirmed | tx | 1 | 3 | 6124 | 6124 | 6124 | 245..245 |
| M #34 pool block 13 tx | block | 1 | 2 | 403542 | 403542 | 403542 | 247..247 |
| M tx accept high fee x3 | tx | 3 | 2 | 223555 | 223978 | 223995 | 249..251 |
| M #35 pool block FR13 | block | 1 | 4 | 383854 | 383854 | 383854 | 253..253 |
| reads | state | 1 | 3 | 330 | 330 | 330 | 273..273 |
| reads | balance | 7 | 1,2 | 8 | 15 | 20 | 255..261 |
| reads | utxos | 1 | 1 | 52 | 52 | 52 | 272..272 |
| reads | by hash | 1 | 1 | 2767 | 2767 | 2767 | 271..271 |
| reads | by sequence | 9 | 1,2 | 71 | 2752 | 2881 | 262..270 |
| M restart window-anchored W8 | restart | 1 | 2 | 1020579 | 1020579 | 1020579 | 275..275 |
| reads | state | 1 | 2 | 3183 | 3183 | 3183 | 295..295 |
| reads | balance | 7 | 1,2 | 11 | 14 | 21 | 277..283 |
| reads | utxos | 1 | 1 | 54 | 54 | 54 | 294..294 |
| reads | by hash | 1 | 1 | 2778 | 2778 | 2778 | 293..293 |
| reads | by sequence | 9 | 1,2 | 69 | 2767 | 2900 | 284..292 |
| B erase | erase | 1 | 1 | 256386 | 256386 | 256386 | 297..297 |
| B #5 tx | block | 1 | 2 | 60989 | 60989 | 60989 | 299..299 |
| B #6 tx | block | 1 | 2 | 64610 | 64610 | 64610 | 301..301 |
| B #7 tx | block | 1 | 2 | 62608 | 62608 | 62608 | 303..303 |
| B #8 balance | block | 1 | 2 | 62400 | 62400 | 62400 | 305..305 |
| B #9 config | block | 1 | 2 | 284176 | 284176 | 284176 | 307..307 |
| B #10 tx | block | 1 | 2 | 66875 | 66875 | 66875 | 309..309 |
| B #11 tx | block | 1 | 2 | 59652 | 59652 | 59652 | 311..311 |
| B #12 tx | block | 1 | 2 | 63237 | 63237 | 63237 | 313..313 |
| B #13 tx | block | 1 | 2 | 60559 | 60559 | 60559 | 315..315 |
| B #14 evidence | block | 1 | 2 | 64856 | 64856 | 64856 | 317..317 |
| B #15 tx | block | 1 | 2 | 58431 | 58431 | 58431 | 319..319 |
| B #16 balance | block | 1 | 2 | 5084176 | 5084176 | 5084176 | 321..321 |
| reads | state | 1 | 2 | 259 | 259 | 259 | 341..341 |
| reads | balance | 7 | 1,2 | 11 | 14 | 19 | 323..329 |
| reads | utxos | 1 | 1 | 51 | 51 | 51 | 340..340 |
| reads | by hash | 1 | 1 | 2666 | 2666 | 2666 | 339..339 |
| reads | by sequence | 9 | 1,2 | 68 | 2756 | 2886 | 330..338 |
| B restart window-anchored W8 | restart | 1 | 2 | 5389317 | 5389317 | 5389317 | 343..343 |
| reads | state | 1 | 2 | 257 | 257 | 257 | 363..363 |
| reads | balance | 7 | 1,2 | 9 | 15 | 19 | 345..351 |
| reads | utxos | 1 | 1 | 50 | 50 | 50 | 362..362 |
| reads | by hash | 1 | 1 | 2647 | 2647 | 2647 | 361..361 |
| reads | by sequence | 9 | 1,2 | 67 | 2735 | 2891 | 352..360 |
| C erase | erase | 1 | 1 | 256446 | 256446 | 256446 | 365..365 |
| C #10 tx | block | 1 | 2 | 57508 | 57508 | 57508 | 367..367 |
| C #11 tx | block | 1 | 2 | 64560 | 64560 | 64560 | 369..369 |
| C #12 tx | block | 1 | 2 | 62281 | 62281 | 62281 | 371..371 |
| C #13 tx | block | 1 | 2 | 62404 | 62404 | 62404 | 373..373 |
| C #14 tx | block | 1 | 2 | 58911 | 58911 | 58911 | 375..375 |
| C #15 tx | block | 1 | 2 | 64475 | 64475 | 64475 | 377..377 |
| C #16 balance | block | 1 | 2 | 58659 | 58659 | 58659 | 379..379 |
| C #17 config | block | 1 | 2 | 282119 | 282119 | 282119 | 381..381 |
| C #18 tx | block | 1 | 2 | 61163 | 61163 | 61163 | 383..383 |
| C #19 tx | block | 1 | 2 | 63385 | 63385 | 63385 | 385..385 |
| C #20 tx | block | 1 | 2 | 59744 | 59744 | 59744 | 387..387 |
| C #21 tx | block | 1 | 2 | 59881 | 59881 | 59881 | 389..389 |
| C #22 tx | block | 1 | 2 | 59764 | 59764 | 59764 | 391..391 |
| C #23 tx | block | 1 | 2 | 62056 | 62056 | 62056 | 393..393 |
| C #24 tx | block | 1 | 2 | 62628 | 62628 | 62628 | 395..395 |
| C #25 tx | block | 1 | 2 | 64748 | 64748 | 64748 | 397..397 |
| C #26 tx | block | 1 | 2 | 61276 | 61276 | 61276 | 399..399 |
| C #27 tx | block | 1 | 2 | 64944 | 64944 | 64944 | 401..401 |
| C #28 tx | block | 1 | 2 | 62664 | 62664 | 62664 | 403..403 |
| C #29 tx | block | 1 | 2 | 62747 | 62747 | 62747 | 405..405 |
| C #30 deviation | block | 1 | 2 | 60582 | 60582 | 60582 | 407..407 |
| C #31 evidence | block | 1 | 2 | 67617 | 67617 | 67617 | 409..409 |
| C #32 balance | block | 1 | 2 | 57334 | 57334 | 57334 | 411..411 |
| C #33 config | block | 1 | 2 | 8890349 | 8890349 | 8890349 | 413..413 |
| reads | state | 1 | 2 | 259 | 259 | 259 | 441..441 |
| reads | balance | 7 | 1,2 | 9 | 14 | 19 | 415..421 |
| reads | utxos | 1 | 1 | 58 | 58 | 58 | 440..440 |
| reads | by hash | 1 | 1 | 2648 | 2648 | 2648 | 439..439 |
| reads | by sequence | 17 | 1,2 | 67 | 2798 | 2892 | 422..438 |
| C restart window-anchored W16 | restart | 1 | 2 | 9034969 | 9034969 | 9034969 | 443..443 |
| T #34 scan n=1 d=16 r=12 | block | 1 | 2 | 553663 | 553663 | 553663 | 445..445 |
| T #35 scan n=18 d=16 r=12 | block | 1 | 2 | 4365112 | 4365112 | 4365112 | 447..447 |
| T #36 scan n=1 d=8 r=4 | block | 1 | 2 | 539210 | 539210 | 539210 | 449..449 |
| T #37 scan n=1 d=16 r=12 | block | 1 | 2 | 567359 | 567359 | 567359 | 451..451 |
| T #38 scan n=18 d=16 r=12 | block | 1 | 2 | 4361401 | 4361401 | 4361401 | 453..453 |
| reads | state | 1 | 2 | 10503 | 10503 | 10503 | 481..481 |
| reads | balance | 7 | 1,2 | 10 | 16 | 19 | 455..461 |
| reads | utxos | 1 | 1 | 58 | 58 | 58 | 480..480 |
| reads | by hash | 1 | 1 | 2628 | 2628 | 2628 | 479..479 |
| reads | by sequence | 17 | 1,2 | 68 | 2835 | 2898 | 462..478 |

Per-record times are in the log (`R <idx> <kind> <expect> <got> us=<t>`).
