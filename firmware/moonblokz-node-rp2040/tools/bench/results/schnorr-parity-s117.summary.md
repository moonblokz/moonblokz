# RP2040 timing bench — schnorr-parity-s117

Source log: `schnorr-parity-s117.log`. Times in µs (1 µs embassy timer).

Node-seed derivation (8 runs): min 335, median 348.5, max 1356

Signing, one `CryptoTrait::sign` (8 runs): min 159507, median 159546.0, max 160168

Core 0 painted high-water: 28068 B

Answers against the replay on the computer: 878 on the board, 0 differ or are missing.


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

Head line on the console, room in the queue: median 201.0 µs (max 236); full queue: median 8.5 µs, 8 of 737 lines lost.

- lost lines are counted: yes
- a notice stands before a line and has its level: yes
- a long line is cut and ended: yes

| Phase | Kind | n | outcomes | min | median | max | records |
|---|---|---:|---|---:|---:|---:|---|
| wealthy | tick | 12 | 1,3,6 | 3809 | 4225.5 | 463085 | 8..46 |
| wealthy | genesis | 1 | 1 | 2174771 | 2174771 | 2174771 | 4..4 |
| wealthy | local tx | 2 | 1 | 228695 | 334771.5 | 440848 | 6..18 |
| wealthy | balance | 4 | 1 | 13 | 15.5 | 20 | 29..41 |
| wealthy | utxos | 1 | 1 | 47 | 47 | 47 | 42..42 |
| wealthy | by hash | 1 | 1 | 2600 | 2600 | 2600 | 39..39 |
| wealthy | by sequence | 8 | 1,2 | 66 | 1340.0 | 2968 | 31..38 |
| wealthy | erase | 1 | 1 | 256525 | 256525 | 256525 | 2..2 |
| reads | tick | 2 | 1,6 | 4266 | 4492.0 | 4718 | 74..76 |
| reads | state | 1 | 4 | 3326 | 3326 | 3326 | 58..58 |
| reads | balance | 5 | 1,2 | 8 | 14 | 20 | 48..71 |
| reads | utxos | 2 | 1 | 46 | 48.0 | 50 | 57..72 |
| reads | by hash | 2 | 1 | 2572 | 2582.5 | 2593 | 56..69 |
| reads | by sequence | 13 | 1,2 | 67 | 2592 | 2982 | 51..68 |
| reads | restart | 1 | 2 | 597258 | 597258 | 597258 | 59..59 |
| reads | state | 1 | 4 | 3331 | 3331 | 3331 | 88..88 |
| reads | balance | 3 | 1,2 | 8 | 14 | 18 | 78..80 |
| reads | utxos | 1 | 1 | 50 | 50 | 50 | 87..87 |
| reads | by hash | 1 | 1 | 2582 | 2582 | 2582 | 86..86 |
| reads | by sequence | 5 | 1,2 | 73 | 2760 | 2908 | 81..85 |
| supporter | block | 9 | 2,4 | 284022 | 755936 | 2726339 | 93..137 |
| supporter | tx | 4 | 2 | 220988 | 224399.5 | 225306 | 105..111 |
| supporter | support | 4 | 1,2 | 8619 | 229563.0 | 233188 | 129..135 |
| supporter | tick | 3 | 1,6 | 2224 | 2454 | 105362 | 139..155 |
| supporter | request | 6 | 2,3 | 3726 | 5285.0 | 5520 | 113..123 |
| supporter | balance | 2 | 1 | 14 | 16.5 | 19 | 149..150 |
| supporter | utxos | 1 | 1 | 49 | 49 | 49 | 151..151 |
| supporter | by hash | 1 | 1 | 2632 | 2632 | 2632 | 148..148 |
| supporter | by sequence | 8 | 1,2 | 72 | 2818.0 | 2990 | 140..147 |
| supporter | erase | 1 | 1 | 256480 | 256480 | 256480 | 91..91 |
| reads | tick | 2 | 1,6 | 12942 | 13164.5 | 13387 | 190..192 |
| reads | state | 1 | 3 | 257 | 257 | 257 | 174..174 |
| reads | balance | 9 | 1,2 | 9 | 14 | 20 | 157..187 |
| reads | utxos | 2 | 1 | 49 | 50.5 | 52 | 173..188 |
| reads | by hash | 2 | 1 | 2632 | 2643.5 | 2655 | 172..185 |
| reads | by sequence | 16 | 1,2 | 72 | 2814.5 | 3032 | 164..184 |
| reads | restart | 1 | 2 | 2063985 | 2063985 | 2063985 | 175..175 |
| reads | state | 1 | 2 | 2999 | 2999 | 2999 | 211..211 |
| reads | balance | 7 | 1,2 | 9 | 13 | 19 | 194..200 |
| reads | utxos | 1 | 1 | 52 | 52 | 52 | 210..210 |
| reads | by hash | 1 | 1 | 2637 | 2637 | 2637 | 209..209 |
| reads | by sequence | 8 | 1,2 | 71 | 2796.5 | 2987 | 201..208 |
| spender | block | 7 | 2 | 497473 | 537624 | 1159338 | 216..230 |
| spender | tick | 2 | 1,6 | 8531 | 8614.0 | 8697 | 245..247 |
| spender | balance | 2 | 1 | 14 | 15.5 | 17 | 241..242 |
| spender | utxos | 4 | 1 | 3243 | 5782.5 | 5934 | 225..243 |
| spender | by hash | 1 | 1 | 2607 | 2607 | 2607 | 240..240 |
| spender | by sequence | 8 | 1,2 | 67 | 2796.0 | 3022 | 232..239 |
| spender | erase | 1 | 1 | 256386 | 256386 | 256386 | 214..214 |
| reads | tick | 2 | 1,6 | 13984 | 14205.5 | 14427 | 277..279 |
| reads | state | 1 | 2 | 289 | 289 | 289 | 261..261 |
| reads | balance | 5 | 1,2 | 10 | 17 | 20 | 249..274 |
| reads | utxos | 2 | 1 | 5572 | 5624.5 | 5677 | 260..275 |
| reads | by hash | 2 | 1 | 2606 | 2623.5 | 2641 | 259..272 |
| reads | by sequence | 15 | 1,2 | 69 | 2797 | 3056 | 252..271 |
| reads | restart | 1 | 2 | 2010259 | 2010259 | 2010259 | 262..262 |
| reads | state | 1 | 2 | 263 | 263 | 263 | 293..293 |
| reads | balance | 3 | 1,2 | 9 | 12 | 19 | 281..283 |
| reads | utxos | 1 | 1 | 5618 | 5618 | 5618 | 292..292 |
| reads | by hash | 1 | 1 | 2604 | 2604 | 2604 | 291..291 |
| reads | by sequence | 7 | 1,2 | 72 | 2799 | 2975 | 284..290 |
| late spender | block | 6 | 2 | 498818 | 524489.5 | 1165117 | 298..308 |
| late spender | tx | 1 | 5 | 230649 | 230649 | 230649 | 312..312 |
| late spender | tick | 2 | 1,6 | 2629 | 2657.0 | 2685 | 326..328 |
| late spender | local tx | 1 | 7 | 229326 | 229326 | 229326 | 310..310 |
| late spender | balance | 2 | 1 | 12 | 13.5 | 15 | 322..323 |
| late spender | utxos | 1 | 1 | 3020 | 3020 | 3020 | 324..324 |
| late spender | by hash | 1 | 1 | 2858 | 2858 | 2858 | 321..321 |
| late spender | by sequence | 8 | 1,2 | 68 | 2791.0 | 3028 | 313..320 |
| late spender | erase | 1 | 1 | 256484 | 256484 | 256484 | 296..296 |
| reads | tick | 2 | 1,6 | 2689 | 2884.5 | 3080 | 358..360 |
| reads | state | 1 | 3 | 277 | 277 | 277 | 342..342 |
| reads | balance | 5 | 1,2 | 12 | 14 | 19 | 330..355 |
| reads | utxos | 2 | 1 | 3005 | 3009.5 | 3014 | 341..356 |
| reads | by hash | 2 | 1 | 2856 | 2857.0 | 2858 | 340..353 |
| reads | by sequence | 15 | 1,2 | 67 | 2811 | 2988 | 333..352 |
| reads | restart | 1 | 2 | 1532053 | 1532053 | 1532053 | 343..343 |
| reads | state | 1 | 2 | 3272 | 3272 | 3272 | 374..374 |
| reads | balance | 3 | 1,2 | 11 | 13 | 19 | 362..364 |
| reads | utxos | 1 | 1 | 3000 | 3000 | 3000 | 373..373 |
| reads | by hash | 1 | 1 | 2846 | 2846 | 2846 | 372..372 |
| reads | by sequence | 7 | 1,2 | 66 | 2841 | 2967 | 365..371 |
| critic | block | 10 | 1,2,3,5,6 | 3608 | 622271.5 | 2730239 | 379..414 |
| critic | tx | 4 | 2,3,4,6 | 2787 | 4527.0 | 225081 | 400..410 |
| critic | tick | 2 | 3,6 | 89139 | 228200.0 | 367261 | 428..430 |
| critic | local tx | 3 | 5,6,8 | 2845 | 2949 | 6164 | 402..412 |
| critic | state | 1 | 4 | 3624 | 3624 | 3624 | 398..398 |
| critic | balance | 3 | 1,2 | 14 | 16 | 19 | 396..425 |
| critic | utxos | 1 | 1 | 49 | 49 | 49 | 426..426 |
| critic | by hash | 1 | 1 | 2625 | 2625 | 2625 | 423..423 |
| critic | by sequence | 9 | 1,2 | 69 | 2820 | 3051 | 397..422 |
| critic | erase | 1 | 1 | 256556 | 256556 | 256556 | 377..377 |
| reads | tick | 2 | 1,6 | 8006 | 8199.5 | 8393 | 465..467 |
| reads | state | 1 | 2 | 272 | 272 | 272 | 449..449 |
| reads | balance | 9 | 1,2 | 10 | 13 | 20 | 432..462 |
| reads | utxos | 2 | 1 | 49 | 50.5 | 52 | 448..463 |
| reads | by hash | 2 | 1 | 2621 | 2638.0 | 2655 | 447..460 |
| reads | by sequence | 16 | 1,2 | 74 | 2795.0 | 3013 | 439..459 |
| reads | restart | 1 | 2 | 1599637 | 1599637 | 1599637 | 450..450 |
| reads | state | 1 | 2 | 259 | 259 | 259 | 486..486 |
| reads | balance | 7 | 1,2 | 10 | 14 | 19 | 469..475 |
| reads | utxos | 1 | 1 | 53 | 53 | 53 | 485..485 |
| reads | by hash | 1 | 1 | 2617 | 2617 | 2617 | 484..484 |
| reads | by sequence | 8 | 1,2 | 72 | 2810.5 | 2961 | 476..483 |
| patient | block | 7 | 2,8 | 281316 | 755955 | 2728949 | 491..505 |
| patient | tx | 1 | 2 | 225150 | 225150 | 225150 | 503..503 |
| patient | tick | 14 | 1,2,4,6 | 2171 | 34019.0 | 253299 | 507..545 |
| patient | balance | 2 | 1 | 15 | 17.0 | 19 | 539..540 |
| patient | utxos | 1 | 1 | 49 | 49 | 49 | 541..541 |
| patient | by hash | 1 | 1 | 2638 | 2638 | 2638 | 538..538 |
| patient | by sequence | 8 | 1,2 | 71 | 2814.5 | 3009 | 530..537 |
| patient | erase | 1 | 1 | 256516 | 256516 | 256516 | 489..489 |
| reads | tick | 2 | 1,6 | 2461 | 2670.5 | 2880 | 580..582 |
| reads | state | 1 | 3 | 253 | 253 | 253 | 564..564 |
| reads | balance | 9 | 1,2 | 9 | 12 | 19 | 547..577 |
| reads | utxos | 2 | 1 | 50 | 51.0 | 52 | 563..578 |
| reads | by hash | 2 | 1 | 2624 | 2627.0 | 2630 | 562..575 |
| reads | by sequence | 16 | 1,2 | 73 | 2811.5 | 2978 | 554..574 |
| reads | restart | 1 | 2 | 1576896 | 1576896 | 1576896 | 565..565 |
| reads | state | 1 | 2 | 3029 | 3029 | 3029 | 601..601 |
| reads | balance | 7 | 1,2 | 9 | 12 | 18 | 584..590 |
| reads | utxos | 1 | 1 | 53 | 53 | 53 | 600..600 |
| reads | by hash | 1 | 1 | 2641 | 2641 | 2641 | 599..599 |
| reads | by sequence | 8 | 1,2 | 72 | 2812.5 | 2971 | 591..598 |
| stranger | block | 1 | 2 | 58311 | 58311 | 58311 | 617..617 |
| stranger | tx | 1 | 1 | 198 | 198 | 198 | 606..606 |
| stranger | local tx | 1 | 4 | 192 | 192 | 192 | 608..608 |
| stranger | request | 1 | 1 | 188 | 188 | 188 | 610..610 |
| stranger | state | 1 | 1 | 38 | 38 | 38 | 612..612 |
| stranger | balance | 1 | 2 | 9 | 9 | 9 | 613..613 |
| stranger | utxos | 1 | 2 | 8 | 8 | 8 | 615..615 |
| stranger | by sequence | 1 | 2 | 9 | 9 | 9 | 614..614 |
| stranger | erase | 1 | 1 | 256624 | 256624 | 256624 | 604..604 |
| reads | tick | 1 | 1 | 313 | 313 | 313 | 628..628 |
| reads | state | 1 | 1 | 42 | 42 | 42 | 625..625 |
| reads | balance | 2 | 2 | 9 | 11.5 | 14 | 619..620 |
| reads | utxos | 1 | 2 | 9 | 9 | 9 | 624..624 |
| reads | by hash | 1 | 2 | 5 | 5 | 5 | 623..623 |
| reads | by sequence | 2 | 2 | 7 | 7.0 | 7 | 621..622 |
| reads | restart | 1 | 3 | 266533 | 266533 | 266533 | 626..626 |
| reads | state | 1 | 1 | 44 | 44 | 44 | 636..636 |
| reads | balance | 2 | 2 | 6 | 10.0 | 14 | 630..631 |
| reads | utxos | 1 | 2 | 9 | 9 | 9 | 635..635 |
| reads | by hash | 1 | 2 | 4 | 4 | 4 | 634..634 |
| reads | by sequence | 2 | 2 | 7 | 7.5 | 8 | 632..633 |
| crowded | block | 6 | 2 | 64320 | 748792.0 | 2728226 | 641..661 |
| crowded | tx | 164 | 2,5 | 222302 | 227718.5 | 238718 | 665..1153 |
| crowded | tick | 14 | 1,2,3,5,6 | 702 | 9472.5 | 801819 | 643..1171 |
| crowded | local tx | 2 | 2,9 | 229797 | 231152.5 | 232508 | 1091..1155 |
| crowded | request | 3 | 2 | 6081 | 6097 | 6179 | 945..949 |
| crowded | stored | 1 | 1 | 2909 | 2909 | 2909 | 1103..1103 |
| crowded | state | 140 | 2,3 | 192 | 569.0 | 958 | 950..1089 |
| crowded | balance | 2 | 1 | 13 | 14.0 | 15 | 1165..1166 |
| crowded | utxos | 1 | 1 | 49 | 49 | 49 | 1167..1167 |
| crowded | by hash | 1 | 2 | 81 | 81 | 81 | 1164..1164 |
| crowded | by sequence | 8 | 1,2 | 72 | 2837.0 | 3010 | 1156..1163 |
| crowded | erase | 1 | 1 | 256507 | 256507 | 256507 | 639..639 |
| reads | tick | 2 | 1,6 | 4288 | 4502.5 | 4717 | 1206..1208 |
| reads | state | 1 | 2 | 3302 | 3302 | 3302 | 1190..1190 |
| reads | balance | 9 | 1,2 | 8 | 13 | 19 | 1173..1203 |
| reads | utxos | 2 | 1 | 49 | 51.0 | 53 | 1189..1204 |
| reads | by hash | 2 | 1,2 | 82 | 1351.5 | 2621 | 1188..1201 |
| reads | by sequence | 16 | 1,2 | 73 | 2817.5 | 2988 | 1180..1200 |
| reads | restart | 1 | 2 | 3177264 | 3177264 | 3177264 | 1191..1191 |
| reads | state | 1 | 2 | 3034 | 3034 | 3034 | 1227..1227 |
| reads | balance | 7 | 1,2 | 9 | 14 | 19 | 1210..1216 |
| reads | utxos | 1 | 1 | 53 | 53 | 53 | 1226..1226 |
| reads | by hash | 1 | 1 | 2640 | 2640 | 2640 | 1225..1225 |
| reads | by sequence | 8 | 1,2 | 73 | 2827.0 | 2993 | 1217..1224 |

Per-record times are in the log (`R <idx> <kind> <expect> <got> us=<t>`).
