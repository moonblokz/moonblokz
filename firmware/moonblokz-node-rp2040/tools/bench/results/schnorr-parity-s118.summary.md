# RP2040 timing bench — schnorr-parity-s118

Source log: `schnorr-parity-s118.log`. Times in µs (1 µs embassy timer).

Node-seed derivation (8 runs): min 347, median 360.5, max 1363

Signing, one `CryptoTrait::sign` (8 runs): min 159408, median 159532.5, max 160083

Core 0 painted high-water: 28132 B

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

Head line on the console, room in the queue: median 179.5 µs (max 230); full queue: median 8.5 µs, 8 of 171 lines lost.

- lost lines are counted: yes
- a notice stands before a line and has its level: yes
- a long line is cut and ended: yes

| Phase | Kind | n | outcomes | min | median | max | records |
|---|---|---:|---|---:|---:|---:|---|
| wealthy | tick | 12 | 1,3,6 | 3796 | 4217.5 | 469554 | 8..46 |
| wealthy | genesis | 1 | 1 | 2179200 | 2179200 | 2179200 | 4..4 |
| wealthy | local tx | 2 | 1 | 228790 | 336182.5 | 443575 | 6..18 |
| wealthy | balance | 4 | 1 | 16 | 16.5 | 20 | 29..41 |
| wealthy | utxos | 1 | 1 | 47 | 47 | 47 | 42..42 |
| wealthy | by hash | 1 | 1 | 2644 | 2644 | 2644 | 39..39 |
| wealthy | by sequence | 8 | 1,2 | 67 | 1371.5 | 2894 | 31..38 |
| wealthy | erase | 1 | 1 | 256429 | 256429 | 256429 | 2..2 |
| reads | tick | 2 | 1,6 | 4283 | 4502.0 | 4721 | 74..76 |
| reads | state | 1 | 4 | 3363 | 3363 | 3363 | 58..58 |
| reads | balance | 5 | 1,2 | 11 | 14 | 20 | 48..71 |
| reads | utxos | 2 | 1 | 46 | 46.5 | 47 | 57..72 |
| reads | by hash | 2 | 1 | 2626 | 2637.5 | 2649 | 56..69 |
| reads | by sequence | 13 | 1,2 | 66 | 2668 | 2895 | 51..68 |
| reads | restart | 1 | 2 | 599652 | 599652 | 599652 | 59..59 |
| reads | state | 1 | 4 | 3377 | 3377 | 3377 | 88..88 |
| reads | balance | 3 | 1,2 | 11 | 12 | 20 | 78..80 |
| reads | utxos | 1 | 1 | 48 | 48 | 48 | 87..87 |
| reads | by hash | 1 | 1 | 2626 | 2626 | 2626 | 86..86 |
| reads | by sequence | 5 | 1,2 | 71 | 2781 | 2834 | 81..85 |
| supporter | block | 9 | 2,4 | 282669 | 762067 | 2748178 | 93..137 |
| supporter | tx | 4 | 2 | 224188 | 227622.0 | 228393 | 105..111 |
| supporter | support | 4 | 1,2 | 8766 | 231369.0 | 236325 | 129..135 |
| supporter | tick | 3 | 1,6 | 2198 | 2440 | 109673 | 139..155 |
| supporter | request | 6 | 2,3 | 6793 | 8356.5 | 8618 | 113..123 |
| supporter | balance | 2 | 1 | 14 | 15.0 | 16 | 149..150 |
| supporter | utxos | 1 | 1 | 48 | 48 | 48 | 151..151 |
| supporter | by hash | 1 | 1 | 2700 | 2700 | 2700 | 148..148 |
| supporter | by sequence | 8 | 1,2 | 70 | 2820.0 | 2944 | 140..147 |
| supporter | erase | 1 | 1 | 256376 | 256376 | 256376 | 91..91 |
| reads | tick | 2 | 1,6 | 13126 | 13357.5 | 13589 | 190..192 |
| reads | state | 1 | 3 | 255 | 255 | 255 | 174..174 |
| reads | balance | 9 | 1,2 | 8 | 14 | 20 | 157..187 |
| reads | utxos | 2 | 1 | 48 | 49.0 | 50 | 173..188 |
| reads | by hash | 2 | 1 | 2702 | 2708.0 | 2714 | 172..185 |
| reads | by sequence | 16 | 1,2 | 69 | 2832.0 | 2971 | 164..184 |
| reads | restart | 1 | 2 | 2084366 | 2084366 | 2084366 | 175..175 |
| reads | state | 1 | 2 | 3064 | 3064 | 3064 | 211..211 |
| reads | balance | 7 | 1,2 | 10 | 13 | 19 | 194..200 |
| reads | utxos | 1 | 1 | 52 | 52 | 52 | 210..210 |
| reads | by hash | 1 | 1 | 2688 | 2688 | 2688 | 209..209 |
| reads | by sequence | 8 | 1,2 | 69 | 2846.0 | 2926 | 201..208 |
| spender | block | 7 | 2 | 495429 | 525806 | 1165374 | 216..230 |
| spender | tick | 2 | 1,6 | 8599 | 8624.5 | 8650 | 245..247 |
| spender | balance | 2 | 1 | 15 | 16.0 | 17 | 241..242 |
| spender | utxos | 4 | 1 | 3153 | 5692.0 | 5950 | 225..243 |
| spender | by hash | 1 | 1 | 2673 | 2673 | 2673 | 240..240 |
| spender | by sequence | 8 | 1,2 | 67 | 2832.5 | 2943 | 232..239 |
| spender | erase | 1 | 1 | 256460 | 256460 | 256460 | 214..214 |
| reads | tick | 2 | 1,6 | 13882 | 14114.0 | 14346 | 277..279 |
| reads | state | 1 | 2 | 286 | 286 | 286 | 261..261 |
| reads | balance | 5 | 1,2 | 11 | 16 | 20 | 249..274 |
| reads | utxos | 2 | 1 | 5609 | 5627.5 | 5646 | 260..275 |
| reads | by hash | 2 | 1 | 2670 | 2678.5 | 2687 | 259..272 |
| reads | by sequence | 15 | 1,2 | 67 | 2856 | 2938 | 252..271 |
| reads | restart | 1 | 2 | 2015037 | 2015037 | 2015037 | 262..262 |
| reads | state | 1 | 2 | 258 | 258 | 258 | 293..293 |
| reads | balance | 3 | 1,2 | 11 | 14 | 21 | 281..283 |
| reads | utxos | 1 | 1 | 5584 | 5584 | 5584 | 292..292 |
| reads | by hash | 1 | 1 | 2700 | 2700 | 2700 | 291..291 |
| reads | by sequence | 7 | 1,2 | 69 | 2855 | 2915 | 284..290 |
| late spender | block | 6 | 2 | 501376 | 525654.0 | 1161384 | 298..308 |
| late spender | tx | 1 | 5 | 230543 | 230543 | 230543 | 312..312 |
| late spender | tick | 2 | 1,6 | 2592 | 2614.0 | 2636 | 326..328 |
| late spender | local tx | 1 | 7 | 229172 | 229172 | 229172 | 310..310 |
| late spender | balance | 2 | 1 | 14 | 16.0 | 18 | 322..323 |
| late spender | utxos | 1 | 1 | 2980 | 2980 | 2980 | 324..324 |
| late spender | by hash | 1 | 1 | 2807 | 2807 | 2807 | 321..321 |
| late spender | by sequence | 8 | 1,2 | 68 | 2810.0 | 2974 | 313..320 |
| late spender | erase | 1 | 1 | 256421 | 256421 | 256421 | 296..296 |
| reads | tick | 2 | 1,6 | 2634 | 2837.5 | 3041 | 358..360 |
| reads | state | 1 | 3 | 260 | 260 | 260 | 342..342 |
| reads | balance | 5 | 1,2 | 10 | 16 | 19 | 330..355 |
| reads | utxos | 2 | 1 | 2947 | 2975.5 | 3004 | 341..356 |
| reads | by hash | 2 | 1 | 2798 | 2803.0 | 2808 | 340..353 |
| reads | by sequence | 15 | 1,2 | 68 | 2783 | 2918 | 333..352 |
| reads | restart | 1 | 2 | 1534172 | 1534172 | 1534172 | 343..343 |
| reads | state | 1 | 2 | 3270 | 3270 | 3270 | 374..374 |
| reads | balance | 3 | 1,2 | 9 | 14 | 19 | 362..364 |
| reads | utxos | 1 | 1 | 2961 | 2961 | 2961 | 373..373 |
| reads | by hash | 1 | 1 | 2769 | 2769 | 2769 | 372..372 |
| reads | by sequence | 7 | 1,2 | 72 | 2777 | 2889 | 365..371 |
| critic | block | 10 | 1,2,3,5,6 | 6629 | 625493.5 | 2748323 | 379..414 |
| critic | tx | 4 | 2,3,4,6 | 6094 | 7733.0 | 228326 | 400..410 |
| critic | tick | 2 | 3,6 | 93411 | 234129.5 | 374848 | 428..430 |
| critic | local tx | 3 | 5,6,8 | 6087 | 6272 | 9133 | 402..412 |
| critic | state | 1 | 4 | 3567 | 3567 | 3567 | 398..398 |
| critic | balance | 3 | 1,2 | 14 | 16 | 17 | 396..425 |
| critic | utxos | 1 | 1 | 49 | 49 | 49 | 426..426 |
| critic | by hash | 1 | 1 | 2658 | 2658 | 2658 | 423..423 |
| critic | by sequence | 9 | 1,2 | 71 | 2811 | 2967 | 397..422 |
| critic | erase | 1 | 1 | 256404 | 256404 | 256404 | 377..377 |
| reads | tick | 2 | 1,6 | 8141 | 8354.0 | 8567 | 465..467 |
| reads | state | 1 | 2 | 277 | 277 | 277 | 449..449 |
| reads | balance | 9 | 1,2 | 10 | 15 | 20 | 432..462 |
| reads | utxos | 2 | 1 | 49 | 49.5 | 50 | 448..463 |
| reads | by hash | 2 | 1 | 2664 | 2676.0 | 2688 | 447..460 |
| reads | by sequence | 16 | 1,2 | 70 | 2831.0 | 2965 | 439..459 |
| reads | restart | 1 | 2 | 1616428 | 1616428 | 1616428 | 450..450 |
| reads | state | 1 | 2 | 251 | 251 | 251 | 486..486 |
| reads | balance | 7 | 1,2 | 9 | 13 | 19 | 469..475 |
| reads | utxos | 1 | 1 | 50 | 50 | 50 | 485..485 |
| reads | by hash | 1 | 1 | 2625 | 2625 | 2625 | 484..484 |
| reads | by sequence | 8 | 1,2 | 70 | 2822.5 | 2884 | 476..483 |
| patient | block | 7 | 2,8 | 282672 | 765853 | 2748797 | 491..505 |
| patient | tx | 1 | 2 | 228321 | 228321 | 228321 | 503..503 |
| patient | tick | 14 | 1,2,4,6 | 2154 | 35707.5 | 257759 | 507..545 |
| patient | balance | 2 | 1 | 13 | 15.0 | 17 | 539..540 |
| patient | utxos | 1 | 1 | 49 | 49 | 49 | 541..541 |
| patient | by hash | 1 | 1 | 2657 | 2657 | 2657 | 538..538 |
| patient | by sequence | 8 | 1,2 | 71 | 2845.0 | 2979 | 530..537 |
| patient | erase | 1 | 1 | 256443 | 256443 | 256443 | 489..489 |
| reads | tick | 2 | 1,6 | 2447 | 2659.5 | 2872 | 580..582 |
| reads | state | 1 | 3 | 249 | 249 | 249 | 564..564 |
| reads | balance | 9 | 1,2 | 10 | 13 | 20 | 547..577 |
| reads | utxos | 2 | 1 | 49 | 49.5 | 50 | 563..578 |
| reads | by hash | 2 | 1 | 2635 | 2668.5 | 2702 | 562..575 |
| reads | by sequence | 16 | 1,2 | 68 | 2806.0 | 2940 | 554..574 |
| reads | restart | 1 | 2 | 1592435 | 1592435 | 1592435 | 565..565 |
| reads | state | 1 | 2 | 3055 | 3055 | 3055 | 601..601 |
| reads | balance | 7 | 1,2 | 11 | 13 | 19 | 584..590 |
| reads | utxos | 1 | 1 | 50 | 50 | 50 | 600..600 |
| reads | by hash | 1 | 1 | 2698 | 2698 | 2698 | 599..599 |
| reads | by sequence | 8 | 1,2 | 67 | 2825.5 | 2886 | 591..598 |
| stranger | block | 1 | 2 | 57611 | 57611 | 57611 | 617..617 |
| stranger | tx | 1 | 1 | 195 | 195 | 195 | 606..606 |
| stranger | local tx | 1 | 4 | 182 | 182 | 182 | 608..608 |
| stranger | request | 1 | 1 | 178 | 178 | 178 | 610..610 |
| stranger | state | 1 | 1 | 38 | 38 | 38 | 612..612 |
| stranger | balance | 1 | 2 | 8 | 8 | 8 | 613..613 |
| stranger | utxos | 1 | 2 | 7 | 7 | 7 | 615..615 |
| stranger | by sequence | 1 | 2 | 7 | 7 | 7 | 614..614 |
| stranger | erase | 1 | 1 | 256506 | 256506 | 256506 | 604..604 |
| reads | tick | 1 | 1 | 320 | 320 | 320 | 628..628 |
| reads | state | 1 | 1 | 42 | 42 | 42 | 625..625 |
| reads | balance | 2 | 2 | 10 | 12.5 | 15 | 619..620 |
| reads | utxos | 1 | 2 | 8 | 8 | 8 | 624..624 |
| reads | by hash | 1 | 2 | 5 | 5 | 5 | 623..623 |
| reads | by sequence | 2 | 2 | 5 | 6.0 | 7 | 621..622 |
| reads | restart | 1 | 3 | 266205 | 266205 | 266205 | 626..626 |
| reads | state | 1 | 1 | 40 | 40 | 40 | 636..636 |
| reads | balance | 2 | 2 | 9 | 11.5 | 14 | 630..631 |
| reads | utxos | 1 | 2 | 9 | 9 | 9 | 635..635 |
| reads | by hash | 1 | 2 | 4 | 4 | 4 | 634..634 |
| reads | by sequence | 2 | 2 | 6 | 6.5 | 7 | 632..633 |
| crowded | block | 6 | 2 | 71997 | 753443.5 | 2746306 | 641..661 |
| crowded | tx | 164 | 2,5 | 225148 | 230525.5 | 241979 | 665..1153 |
| crowded | tick | 14 | 1,2,3,5,6 | 718 | 17934.0 | 814504 | 643..1171 |
| crowded | local tx | 2 | 2,9 | 233630 | 235861.0 | 238092 | 1091..1155 |
| crowded | request | 3 | 2 | 8811 | 8823 | 8859 | 945..949 |
| crowded | stored | 1 | 1 | 2976 | 2976 | 2976 | 1103..1103 |
| crowded | state | 140 | 2,3 | 200 | 575.0 | 964 | 950..1089 |
| crowded | balance | 2 | 1 | 14 | 14.5 | 15 | 1165..1166 |
| crowded | utxos | 1 | 1 | 49 | 49 | 49 | 1167..1167 |
| crowded | by hash | 1 | 2 | 80 | 80 | 80 | 1164..1164 |
| crowded | by sequence | 8 | 1,2 | 70 | 2850.0 | 2971 | 1156..1163 |
| crowded | erase | 1 | 1 | 256570 | 256570 | 256570 | 639..639 |
| reads | tick | 2 | 1,6 | 13244 | 13500.0 | 13756 | 1206..1208 |
| reads | state | 1 | 2 | 3312 | 3312 | 3312 | 1190..1190 |
| reads | balance | 9 | 1,2 | 10 | 14 | 18 | 1173..1203 |
| reads | utxos | 2 | 1 | 48 | 48.5 | 49 | 1189..1204 |
| reads | by hash | 2 | 1,2 | 80 | 1361.5 | 2643 | 1188..1201 |
| reads | by sequence | 16 | 1,2 | 68 | 2812.5 | 2918 | 1180..1200 |
| reads | restart | 1 | 2 | 3201577 | 3201577 | 3201577 | 1191..1191 |
| reads | state | 1 | 2 | 3065 | 3065 | 3065 | 1227..1227 |
| reads | balance | 7 | 1,2 | 10 | 14 | 18 | 1210..1216 |
| reads | utxos | 1 | 1 | 51 | 51 | 51 | 1226..1226 |
| reads | by hash | 1 | 1 | 2707 | 2707 | 2707 | 1225..1225 |
| reads | by sequence | 8 | 1,2 | 69 | 2815.5 | 2896 | 1217..1224 |

Per-record times are in the log (`R <idx> <kind> <expect> <got> us=<t>`).
