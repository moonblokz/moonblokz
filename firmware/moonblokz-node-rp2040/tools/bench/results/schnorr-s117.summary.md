# RP2040 timing bench — schnorr-s117

Source log: `schnorr-s117.log`. Times in µs (1 µs embassy timer).

Node-seed derivation (8 runs): min 326, median 343.5, max 1362

Signing, one `CryptoTrait::sign` (8 runs): min 160396, median 160464.5, max 161003

Core 0 painted high-water: 28388 B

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
- closed for 10 s: lost lines counted: 144
- run passed

Head line on the console, room in the queue: median 200.0 µs (max 244); full queue: median 9.5 µs, 8 of 856 lines lost.

- lost lines are counted: yes
- a notice stands before a line and has its level: yes
- a long line is cut and ended: yes

| Phase | Kind | n | outcomes | min | median | max | records |
|---|---|---:|---|---:|---:|---:|---|
| A erase | erase | 1 | 1 | 256514 | 256514 | 256514 | 2..2 |
| A #1 collecting | block | 1 | 2 | 279904 | 279904 | 279904 | 4..4 |
| A #0 genesis pass | block | 1 | 2 | 1376561 | 1376561 | 1376561 | 6..6 |
| A #2 tx | block | 1 | 2 | 2732527 | 2732527 | 2732527 | 8..8 |
| A #3 tx | block | 1 | 2 | 520779 | 520779 | 520779 | 10..10 |
| A #4 tx | block | 1 | 2 | 965560 | 965560 | 965560 | 12..12 |
| A #5 tx | block | 1 | 2 | 758617 | 758617 | 758617 | 14..14 |
| A #6 tx | block | 1 | 2 | 750576 | 750576 | 750576 | 16..16 |
| A #7 tx | block | 1 | 2 | 1186152 | 1186152 | 1186152 | 18..18 |
| A #8 balance | block | 1 | 2 | 300131 | 300131 | 300131 | 20..20 |
| A #9 config | block | 1 | 2 | 517532 | 517532 | 517532 | 22..22 |
| A #10 tx | block | 1 | 2 | 528239 | 528239 | 528239 | 24..24 |
| A #11 tx | block | 1 | 2 | 528254 | 528254 | 528254 | 26..26 |
| reads | state | 1 | 2 | 256 | 256 | 256 | 46..46 |
| reads | balance | 7 | 1,2 | 8 | 11 | 19 | 28..34 |
| reads | utxos | 1 | 1 | 52 | 52 | 52 | 45..45 |
| reads | by hash | 1 | 1 | 2630 | 2630 | 2630 | 44..44 |
| reads | by sequence | 9 | 1,2 | 69 | 2787 | 2933 | 35..43 |
| A restart genesis-anchored 12 | restart | 1 | 2 | 1731456 | 1731456 | 1731456 | 48..48 |
| A #12 tx | block | 1 | 2 | 750252 | 750252 | 750252 | 50..50 |
| A #13 deviation | block | 1 | 2 | 531585 | 531585 | 531585 | 52..52 |
| A support member x3 | support | 3 | 1 | 231406 | 233574 | 233927 | 54..56 |
| A support non-member | support | 1 | 2 | 9337 | 9337 | 9337 | 58..58 |
| A support duplicate | support | 1 | 2 | 2616 | 2616 | 2616 | 60..60 |
| A #14 evidence | block | 1 | 2 | 1550039 | 1550039 | 1550039 | 62..62 |
| A #15 tx | block | 1 | 2 | 526959 | 526959 | 526959 | 64..64 |
| A #16 balance | block | 1 | 2 | 305157 | 305157 | 305157 | 66..66 |
| S #17 config replay | block | 1 | 2 | 520650 | 520650 | 520650 | 68..68 |
| S #18 scan n=1 d=1 r=0 | block | 1 | 2 | 543307 | 543307 | 543307 | 70..70 |
| S #19 scan n=1 d=8 r=4 | block | 1 | 2 | 538573 | 538573 | 538573 | 72..72 |
| S #20 scan n=18 d=8 r=4 | block | 1 | 2 | 4335020 | 4335020 | 4335020 | 74..74 |
| S #21 scan n=1 d=2 r=1 | block | 1 | 2 | 528686 | 528686 | 528686 | 76..76 |
| S #22 scan n=1 d=3 r=2 | block | 1 | 2 | 534982 | 534982 | 534982 | 78..78 |
| S #23 scan n=1 d=4 r=3 | block | 1 | 2 | 536251 | 536251 | 536251 | 80..80 |
| S #24 balance replay | block | 1 | 2 | 304150 | 304150 | 304150 | 82..82 |
| S #25 config replay | block | 1 | 2 | 518568 | 518568 | 518568 | 84..84 |
| S #26 scan n=1 d=5 r=2 | block | 1 | 2 | 539347 | 539347 | 539347 | 86..86 |
| S #27 scan n=1 d=6 r=3 | block | 1 | 2 | 539528 | 539528 | 539528 | 88..88 |
| S #28 scan n=1 d=7 r=4 | block | 1 | 2 | 541540 | 541540 | 541540 | 90..90 |
| S #29 scan n=1 d=8 r=5 | block | 1 | 2 | 542179 | 542179 | 542179 | 92..92 |
| S #30 scan n=18 d=8 r=5 | block | 1 | 2 | 4337117 | 4337117 | 4337117 | 94..94 |
| S #31 scan n=1 d=1 r=0 | block | 1 | 2 | 528782 | 528782 | 528782 | 96..96 |
| M #32 balance replay | block | 1 | 2 | 298196 | 298196 | 298196 | 98..98 |
| M #33 config replay | block | 1 | 2 | 519895 | 519895 | 519895 | 100..100 |
| M tx accept anchor h x80 | tx | 80 | 2 | 218724 | 223612.0 | 228137 | 102..181 |
| M tx accept anchor h+1-W x8 | tx | 8 | 2 | 235352 | 236533.5 | 240682 | 183..190 |
| M tx accept high fee x4 | tx | 4 | 2 | 221760 | 223473.5 | 224659 | 192..195 |
| M tx defer unknown node x12 | tx | 12 | 5 | 3503 | 3553.0 | 3657 | 197..208 |
| M tx defer short balance x12 | tx | 12 | 5 | 222702 | 223587.5 | 225945 | 210..221 |
| M tx defer vote target x12 | tx | 12 | 5 | 221488 | 223641.0 | 226293 | 223..234 |
| M tx duplicate in mempool x2 | tx | 2 | 4 | 2086 | 2104.0 | 2122 | 236..237 |
| M tx reject bad signature | tx | 1 | 6 | 225292 | 225292 | 225292 | 239..239 |
| M tx reject fee below minimum | tx | 1 | 6 | 3003 | 3003 | 3003 | 241..241 |
| M tx reject anchor below window | tx | 1 | 6 | 2027 | 2027 | 2027 | 243..243 |
| M tx already confirmed | tx | 1 | 3 | 6120 | 6120 | 6120 | 245..245 |
| M #34 pool block 13 tx | block | 1 | 2 | 394341 | 394341 | 394341 | 247..247 |
| M tx accept high fee x3 | tx | 3 | 2 | 223556 | 223963 | 224059 | 249..251 |
| M #35 pool block FR13 | block | 1 | 4 | 383062 | 383062 | 383062 | 253..253 |
| reads | state | 1 | 3 | 331 | 331 | 331 | 273..273 |
| reads | balance | 7 | 1,2 | 10 | 13 | 18 | 255..261 |
| reads | utxos | 1 | 1 | 50 | 50 | 50 | 272..272 |
| reads | by hash | 1 | 1 | 2762 | 2762 | 2762 | 271..271 |
| reads | by sequence | 9 | 1,2 | 67 | 2788 | 2943 | 262..270 |
| M restart window-anchored W8 | restart | 1 | 2 | 1009942 | 1009942 | 1009942 | 275..275 |
| reads | state | 1 | 2 | 3243 | 3243 | 3243 | 295..295 |
| reads | balance | 7 | 1,2 | 9 | 13 | 20 | 277..283 |
| reads | utxos | 1 | 1 | 51 | 51 | 51 | 294..294 |
| reads | by hash | 1 | 1 | 2785 | 2785 | 2785 | 293..293 |
| reads | by sequence | 9 | 1,2 | 67 | 2772 | 2979 | 284..292 |
| B erase | erase | 1 | 1 | 256411 | 256411 | 256411 | 297..297 |
| B #5 tx | block | 1 | 2 | 61069 | 61069 | 61069 | 299..299 |
| B #6 tx | block | 1 | 2 | 64644 | 64644 | 64644 | 301..301 |
| B #7 tx | block | 1 | 2 | 59963 | 59963 | 59963 | 303..303 |
| B #8 balance | block | 1 | 2 | 63007 | 63007 | 63007 | 305..305 |
| B #9 config | block | 1 | 2 | 282925 | 282925 | 282925 | 307..307 |
| B #10 tx | block | 1 | 2 | 62363 | 62363 | 62363 | 309..309 |
| B #11 tx | block | 1 | 2 | 59633 | 59633 | 59633 | 311..311 |
| B #12 tx | block | 1 | 2 | 61652 | 61652 | 61652 | 313..313 |
| B #13 tx | block | 1 | 2 | 62560 | 62560 | 62560 | 315..315 |
| B #14 evidence | block | 1 | 2 | 62974 | 62974 | 62974 | 317..317 |
| B #15 tx | block | 1 | 2 | 55053 | 55053 | 55053 | 319..319 |
| B #16 balance | block | 1 | 2 | 5047115 | 5047115 | 5047115 | 321..321 |
| reads | state | 1 | 2 | 260 | 260 | 260 | 341..341 |
| reads | balance | 7 | 1,2 | 11 | 14 | 19 | 323..329 |
| reads | utxos | 1 | 1 | 54 | 54 | 54 | 340..340 |
| reads | by hash | 1 | 1 | 2674 | 2674 | 2674 | 339..339 |
| reads | by sequence | 9 | 1,2 | 69 | 2814 | 2965 | 330..338 |
| B restart window-anchored W8 | restart | 1 | 2 | 5356182 | 5356182 | 5356182 | 343..343 |
| reads | state | 1 | 2 | 255 | 255 | 255 | 363..363 |
| reads | balance | 7 | 1,2 | 11 | 13 | 19 | 345..351 |
| reads | utxos | 1 | 1 | 55 | 55 | 55 | 362..362 |
| reads | by hash | 1 | 1 | 2643 | 2643 | 2643 | 361..361 |
| reads | by sequence | 9 | 1,2 | 70 | 2773 | 2936 | 352..360 |
| C erase | erase | 1 | 1 | 256496 | 256496 | 256496 | 365..365 |
| C #10 tx | block | 1 | 2 | 59641 | 59641 | 59641 | 367..367 |
| C #11 tx | block | 1 | 2 | 65962 | 65962 | 65962 | 369..369 |
| C #12 tx | block | 1 | 2 | 58920 | 58920 | 58920 | 371..371 |
| C #13 tx | block | 1 | 2 | 62818 | 62818 | 62818 | 373..373 |
| C #14 tx | block | 1 | 2 | 62278 | 62278 | 62278 | 375..375 |
| C #15 tx | block | 1 | 2 | 62751 | 62751 | 62751 | 377..377 |
| C #16 balance | block | 1 | 2 | 58684 | 58684 | 58684 | 379..379 |
| C #17 config | block | 1 | 2 | 283998 | 283998 | 283998 | 381..381 |
| C #18 tx | block | 1 | 2 | 61043 | 61043 | 61043 | 383..383 |
| C #19 tx | block | 1 | 2 | 63489 | 63489 | 63489 | 385..385 |
| C #20 tx | block | 1 | 2 | 57754 | 57754 | 57754 | 387..387 |
| C #21 tx | block | 1 | 2 | 60421 | 60421 | 60421 | 389..389 |
| C #22 tx | block | 1 | 2 | 59832 | 59832 | 59832 | 391..391 |
| C #23 tx | block | 1 | 2 | 62174 | 62174 | 62174 | 393..393 |
| C #24 tx | block | 1 | 2 | 60782 | 60782 | 60782 | 395..395 |
| C #25 tx | block | 1 | 2 | 63259 | 63259 | 63259 | 397..397 |
| C #26 tx | block | 1 | 2 | 61270 | 61270 | 61270 | 399..399 |
| C #27 tx | block | 1 | 2 | 63079 | 63079 | 63079 | 401..401 |
| C #28 tx | block | 1 | 2 | 62764 | 62764 | 62764 | 403..403 |
| C #29 tx | block | 1 | 2 | 64714 | 64714 | 64714 | 405..405 |
| C #30 deviation | block | 1 | 2 | 62655 | 62655 | 62655 | 407..407 |
| C #31 evidence | block | 1 | 2 | 66476 | 66476 | 66476 | 409..409 |
| C #32 balance | block | 1 | 2 | 55956 | 55956 | 55956 | 411..411 |
| C #33 config | block | 1 | 2 | 8827511 | 8827511 | 8827511 | 413..413 |
| reads | state | 1 | 2 | 264 | 264 | 264 | 441..441 |
| reads | balance | 7 | 1,2 | 10 | 13 | 19 | 415..421 |
| reads | utxos | 1 | 1 | 60 | 60 | 60 | 440..440 |
| reads | by hash | 1 | 1 | 2631 | 2631 | 2631 | 439..439 |
| reads | by sequence | 17 | 1,2 | 73 | 2800 | 2957 | 422..438 |
| C restart window-anchored W16 | restart | 1 | 2 | 8982857 | 8982857 | 8982857 | 443..443 |
| T #34 scan n=1 d=16 r=12 | block | 1 | 2 | 553836 | 553836 | 553836 | 445..445 |
| T #35 scan n=18 d=16 r=12 | block | 1 | 2 | 4366402 | 4366402 | 4366402 | 447..447 |
| T #36 scan n=1 d=8 r=4 | block | 1 | 2 | 540724 | 540724 | 540724 | 449..449 |
| T #37 scan n=1 d=16 r=12 | block | 1 | 2 | 564521 | 564521 | 564521 | 451..451 |
| T #38 scan n=18 d=16 r=12 | block | 1 | 2 | 4364627 | 4364627 | 4364627 | 453..453 |
| reads | state | 1 | 2 | 10582 | 10582 | 10582 | 481..481 |
| reads | balance | 7 | 1,2 | 9 | 13 | 19 | 455..461 |
| reads | utxos | 1 | 1 | 60 | 60 | 60 | 480..480 |
| reads | by hash | 1 | 1 | 2630 | 2630 | 2630 | 479..479 |
| reads | by sequence | 17 | 1,2 | 74 | 2831 | 2962 | 462..478 |

Per-record times are in the log (`R <idx> <kind> <expect> <got> us=<t>`).
