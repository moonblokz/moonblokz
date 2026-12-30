# RP2040 timing bench — schnorr-creation-s117

Source log: `schnorr-creation-s117.log`. Times in µs (1 µs embassy timer).

Node-seed derivation (8 runs): min 342, median 363.5, max 1368

Signing, one `CryptoTrait::sign` (8 runs): min 159417, median 159521.5, max 160064

Core 0 painted high-water: 22988 B

NextCall check against the host self-check: 408 of 408 records match.

Answers against the replay on the computer: 635 on the board, 0 differ or are missing.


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

Head line on the console, room in the queue: median 199.0 µs (max 238); full queue: median 8.5 µs, 8 of 532 lines lost.

- lost lines are counted: yes
- a notice stands before a line and has its level: yes
- a long line is cut and ended: yes

| Phase | Kind | n | outcomes | min | median | max | records |
|---|---|---:|---|---:|---:|---:|---|
| K1 erase | erase | 1 | 1 | 256419 | 256419 | 256419 | 2..2 |
| K1 #1 collecting | block | 1 | 2 | 280609 | 280609 | 280609 | 4..4 |
| K1 #0 genesis pass | block | 1 | 2 | 1384877 | 1384877 | 1384877 | 6..6 |
| K1 #2 tx | block | 1 | 2 | 2729787 | 2729787 | 2729787 | 8..8 |
| K1 #3 tx | block | 1 | 2 | 517649 | 517649 | 517649 | 10..10 |
| K1 #4 tx | block | 1 | 2 | 966044 | 966044 | 966044 | 12..12 |
| K1 #5 tx | block | 1 | 2 | 754997 | 754997 | 754997 | 15..15 |
| K1 tick replenishment | tick | 1 | 6 | 4822 | 4822 | 4822 | 17..17 |
| K1 tx accept x128 | tx | 128 | 2 | 216867 | 225152.0 | 229392 | 20..147 |
| K1 tick create n=18 | tick | 1 | 3 | 522630 | 522630 | 522630 | 150..150 |
| reads | state | 1 | 3 | 488 | 488 | 488 | 169..169 |
| reads | balance | 7 | 1,2 | 10 | 12 | 20 | 152..158 |
| reads | utxos | 1 | 1 | 53 | 53 | 53 | 168..168 |
| reads | by hash | 1 | 1 | 2652 | 2652 | 2652 | 167..167 |
| reads | by sequence | 8 | 1,2 | 72 | 2815.0 | 2962 | 159..166 |
| K2 erase | erase | 1 | 1 | 256351 | 256351 | 256351 | 171..171 |
| K2 #1 collecting | block | 1 | 2 | 279268 | 279268 | 279268 | 173..173 |
| K2 #0 genesis pass | block | 1 | 2 | 1378419 | 1378419 | 1378419 | 175..175 |
| K2 #2 tx | block | 1 | 2 | 2735055 | 2735055 | 2735055 | 177..177 |
| K2 #3 tx | block | 1 | 2 | 523121 | 523121 | 523121 | 179..179 |
| K2 #4 tx | block | 1 | 2 | 964638 | 964638 | 964638 | 181..181 |
| K2 #5 tx | block | 1 | 2 | 753749 | 753749 | 753749 | 184..184 |
| K2 tick replenishment | tick | 1 | 6 | 4816 | 4816 | 4816 | 186..186 |
| K2 tx accept x128 | tx | 128 | 2 | 216887 | 225140.5 | 229255 | 189..316 |
| K2 tick fillshort n=18 pool=128 | tick | 1 | 1 | 201456 | 201456 | 201456 | 319..319 |
| reads | state | 1 | 3 | 524 | 524 | 524 | 337..337 |
| reads | balance | 7 | 1,2 | 9 | 13 | 20 | 321..327 |
| reads | utxos | 1 | 1 | 48 | 48 | 48 | 336..336 |
| reads | by hash | 1 | 1 | 2820 | 2820 | 2820 | 335..335 |
| reads | by sequence | 7 | 1,2 | 70 | 2812 | 2929 | 328..334 |
| K2b erase | erase | 1 | 1 | 256535 | 256535 | 256535 | 339..339 |
| K2b #1 collecting | block | 1 | 2 | 277935 | 277935 | 277935 | 341..341 |
| K2b #0 genesis pass | block | 1 | 2 | 1382753 | 1382753 | 1382753 | 343..343 |
| K2b #2 tx | block | 1 | 2 | 2730901 | 2730901 | 2730901 | 345..345 |
| K2b #3 tx | block | 1 | 2 | 525187 | 525187 | 525187 | 347..347 |
| K2b #4 tx | block | 1 | 2 | 966854 | 966854 | 966854 | 349..349 |
| K2b #5 tx | block | 1 | 2 | 755160 | 755160 | 755160 | 352..352 |
| K2b tick replenishment | tick | 1 | 6 | 4805 | 4805 | 4805 | 354..354 |
| K2b tx accept x20 | tx | 20 | 2 | 216851 | 225239.5 | 228813 | 357..376 |
| K2b tick fillshort n=18 pool=20 | tick | 1 | 1 | 26598 | 26598 | 26598 | 379..379 |
| reads | state | 1 | 3 | 298 | 298 | 298 | 397..397 |
| reads | balance | 7 | 1,2 | 10 | 14 | 21 | 381..387 |
| reads | utxos | 1 | 1 | 47 | 47 | 47 | 396..396 |
| reads | by hash | 1 | 1 | 2828 | 2828 | 2828 | 395..395 |
| reads | by sequence | 7 | 1,2 | 68 | 2802 | 2954 | 388..394 |
| K3 erase | erase | 1 | 1 | 256538 | 256538 | 256538 | 399..399 |
| K3 #1 collecting | block | 1 | 2 | 279148 | 279148 | 279148 | 401..401 |
| K3 #0 genesis pass | block | 1 | 2 | 1384653 | 1384653 | 1384653 | 403..403 |
| K3 #2 tx | block | 1 | 2 | 2731783 | 2731783 | 2731783 | 405..405 |
| K3 #3 tx | block | 1 | 2 | 517859 | 517859 | 517859 | 407..407 |
| K3 #4 tx | block | 1 | 2 | 967381 | 967381 | 967381 | 409..409 |
| K3 #5 tx | block | 1 | 2 | 757296 | 757296 | 757296 | 412..412 |
| K3 tick replenishment | tick | 1 | 6 | 4796 | 4796 | 4796 | 414..414 |
| K3 tick idle | tick | 1 | 1 | 4344 | 4344 | 4344 | 417..417 |
| K3 tx accept x2 | tx | 2 | 2 | 222997 | 224677.5 | 226358 | 420..421 |
| K3 tick create n=2 | tick | 1 | 3 | 245068 | 245068 | 245068 | 424..424 |
| reads | state | 1 | 4 | 3421 | 3421 | 3421 | 443..443 |
| reads | balance | 7 | 1,2 | 9 | 14 | 20 | 426..432 |
| reads | utxos | 1 | 1 | 52 | 52 | 52 | 442..442 |
| reads | by hash | 1 | 1 | 2673 | 2673 | 2673 | 441..441 |
| reads | by sequence | 8 | 1,2 | 74 | 2813.5 | 2941 | 433..440 |
| R erase | erase | 1 | 1 | 256462 | 256462 | 256462 | 446..446 |
| R #1 collecting | block | 1 | 2 | 276057 | 276057 | 276057 | 448..448 |
| R #0 genesis pass | block | 1 | 2 | 1382181 | 1382181 | 1382181 | 450..450 |
| R #2 tx | block | 1 | 2 | 2729469 | 2729469 | 2729469 | 452..452 |
| R #3 tx | block | 1 | 2 | 516660 | 516660 | 516660 | 454..454 |
| R #4 tx | block | 1 | 2 | 969014 | 969014 | 969014 | 456..456 |
| R #5 tx | block | 1 | 2 | 755238 | 755238 | 755238 | 459..459 |
| R tick replenishment | tick | 1 | 6 | 4347 | 4347 | 4347 | 461..461 |
| R0 Q x8 rep | tx | 8 | 6 | 2514 | 2528.5 | 2566 | 464..471 |
| R1 orphan #9 | block | 1 | 2 | 282053 | 282053 | 282053 | 474..474 |
| R1 tick recovery | tick | 1 | 5 | 3985 | 3985 | 3985 | 477..477 |
| R1 Q x8 rep+rec | tx | 8 | 6 | 2533 | 2570.5 | 2612 | 480..487 |
| R2 tx candidate | tx | 1 | 2 | 224946 | 224946 | 224946 | 490..490 |
| R2 Q x8 rep+rec+cre+gra | tx | 8 | 6 | 2752 | 2765.0 | 2783 | 493..500 |
| R3 #6 held by the top | block | 1 | 8 | 535553 | 535553 | 535553 | 503..503 |
| R3 Q x8 rep+rec+cre+gra+rel | tx | 8 | 6 | 5724 | 5758.0 | 5933 | 506..513 |
| R4 #5 sibling by 1 | block | 1 | 2 | 304007 | 304007 | 304007 | 516..516 |
| R4 tw1 Q x8 rep+rec+cre+gra+rel | tx | 8 | 6 | 11553 | 11642.0 | 11733 | 519..526 |
| R5 #5 sibling by 4 | block | 1 | 2 | 302164 | 302164 | 302164 | 529..529 |
| R5 tw2 Q x8 rep+rec+cre+gra+rel | tx | 8 | 6 | 17015 | 17103.5 | 17198 | 532..539 |
| reads | state | 1 | 2 | 281 | 281 | 281 | 557..557 |
| reads | balance | 7 | 1,2 | 10 | 14 | 19 | 541..547 |
| reads | utxos | 1 | 1 | 48 | 48 | 48 | 556..556 |
| reads | by hash | 1 | 1 | 2799 | 2799 | 2799 | 555..555 |
| reads | by sequence | 7 | 1,2 | 68 | 2796 | 2947 | 548..554 |
| RT erase | erase | 1 | 1 | 256512 | 256512 | 256512 | 559..559 |
| RT #1 collecting | block | 1 | 2 | 278042 | 278042 | 278042 | 561..561 |
| RT #0 genesis pass | block | 1 | 2 | 1382523 | 1382523 | 1382523 | 563..563 |
| RT #2 tx | block | 1 | 2 | 2733551 | 2733551 | 2733551 | 565..565 |
| RT #3 tx | block | 1 | 2 | 516373 | 516373 | 516373 | 567..567 |
| RT #4 tx | block | 1 | 2 | 968565 | 968565 | 968565 | 569..569 |
| RT #5 tx | block | 1 | 2 | 755110 | 755110 | 755110 | 571..571 |
| RT #6 fact | block | 1 | 2 | 518543 | 518543 | 518543 | 573..573 |
| RT #7 tx | block | 1 | 2 | 518250 | 518250 | 518250 | 575..575 |
| RT #8 tx | block | 1 | 2 | 519519 | 519519 | 519519 | 577..577 |
| RT #9 tx | block | 1 | 2 | 520161 | 520161 | 520161 | 579..579 |
| RT #10 tx | block | 1 | 2 | 518567 | 518567 | 518567 | 581..581 |
| RT #11 tx | block | 1 | 2 | 523830 | 523830 | 523830 | 583..583 |
| RT #12 fact | block | 1 | 2 | 520927 | 520927 | 520927 | 586..586 |
| RT tick replenishment | tick | 1 | 6 | 4374 | 4374 | 4374 | 588..588 |
| RT tx candidate | tx | 1 | 2 | 238177 | 238177 | 238177 | 591..591 |
| R6 Q x8 rep+cre+gra d=0 tw=0 | tx | 8 | 6 | 2723 | 2742.5 | 2780 | 594..601 |
| R7 #11 twin by 0 | block | 1 | 2 | 299716 | 299716 | 299716 | 604..604 |
| R7 Q x8 rep+cre+gra d=1 tw=1 | tx | 8 | 6 | 11270 | 11319.5 | 11426 | 607..614 |
| R8 #5 twin by 3 | block | 1 | 2 | 325861 | 325861 | 325861 | 617..617 |
| R8 Q x8 rep+cre+gra d=7 tw=2 | tx | 8 | 6 | 19594 | 19652.0 | 19733 | 620..627 |
| reads | state | 1 | 2 | 282 | 282 | 282 | 652..652 |
| reads | balance | 7 | 1,2 | 9 | 12 | 19 | 629..635 |
| reads | utxos | 1 | 1 | 54 | 54 | 54 | 651..651 |
| reads | by hash | 1 | 1 | 2816 | 2816 | 2816 | 650..650 |
| reads | by sequence | 14 | 1,2 | 69 | 2802.0 | 2979 | 636..649 |
| V erase | erase | 1 | 1 | 256642 | 256642 | 256642 | 654..654 |
| V #1 collecting | block | 1 | 2 | 279387 | 279387 | 279387 | 656..656 |
| V #0 genesis pass | block | 1 | 2 | 1377888 | 1377888 | 1377888 | 658..658 |
| V #2 tx | block | 1 | 2 | 2732067 | 2732067 | 2732067 | 660..660 |
| V #3 tx | block | 1 | 2 | 515824 | 515824 | 515824 | 662..662 |
| V #4 tx | block | 1 | 2 | 967497 | 967497 | 967497 | 664..664 |
| V #5 tx | block | 1 | 2 | 753628 | 753628 | 753628 | 667..667 |
| V tick replenishment | tick | 1 | 6 | 4372 | 4372 | 4372 | 669..669 |
| V tx candidate | tx | 1 | 2 | 224976 | 224976 | 224976 | 672..672 |
| V tick replenishment @1000000 | tick | 1 | 6 | 4977 | 4977 | 4977 | 675..675 |
| V tick deviation | tick | 1 | 3 | 246383 | 246383 | 246383 | 678..678 |
| V orphan #9 | block | 1 | 2 | 281947 | 281947 | 281947 | 681..681 |
| V tick recovery | tick | 1 | 5 | 49747 | 49747 | 49747 | 684..684 |
| V support x2 of m=3 | support | 2 | 1 | 222308 | 227080.5 | 231853 | 687..688 |
| V Q x8 rep+rec+gra+evi | tx | 8 | 6 | 5727 | 5755.0 | 5841 | 691..698 |
| V tick evidence | tick | 1 | 3 | 351713 | 351713 | 351713 | 701..701 |
| reads | state | 1 | 2 | 264 | 264 | 264 | 721..721 |
| reads | balance | 7 | 1,2 | 7 | 12 | 20 | 703..709 |
| reads | utxos | 1 | 1 | 50 | 50 | 50 | 720..720 |
| reads | by hash | 1 | 1 | 2819 | 2819 | 2819 | 719..719 |
| reads | by sequence | 9 | 1,2 | 71 | 2798 | 2960 | 710..718 |
| G1 erase | erase | 1 | 1 | 256398 | 256398 | 256398 | 724..724 |
| G1 #1 collecting | block | 1 | 2 | 277319 | 277319 | 277319 | 726..726 |
| G1 #0 genesis pass | block | 1 | 2 | 1384995 | 1384995 | 1384995 | 728..728 |
| G1 #2 tx | block | 1 | 2 | 2731741 | 2731741 | 2731741 | 730..730 |
| G1 #3 tx | block | 1 | 2 | 519222 | 519222 | 519222 | 732..732 |
| G1 #4 tx | block | 1 | 2 | 968816 | 968816 | 968816 | 734..734 |
| G1 #5 tx | block | 1 | 2 | 755133 | 755133 | 755133 | 737..737 |
| G1 tick replenishment | tick | 1 | 6 | 4384 | 4384 | 4384 | 739..739 |
| G1 tx candidate | tx | 1 | 2 | 225023 | 225023 | 225023 | 742..742 |
| G1 #6 deviation by 5 | block | 1 | 2 | 514650 | 514650 | 514650 | 745..745 |
| G1 tick replenishment @1000000 | tick | 1 | 6 | 2606 | 2606 | 2606 | 748..748 |
| G1 tick support m=3 | tick | 1 | 4 | 253352 | 253352 | 253352 | 751..751 |
| G1 tick sibling_due idle | tick | 1 | 1 | 45907 | 45907 | 45907 | 753..753 |
| reads | state | 1 | 3 | 267 | 267 | 267 | 772..772 |
| reads | balance | 7 | 1,2 | 9 | 13 | 19 | 755..761 |
| reads | utxos | 1 | 1 | 52 | 52 | 52 | 771..771 |
| reads | by hash | 1 | 1 | 2657 | 2657 | 2657 | 770..770 |
| reads | by sequence | 8 | 1,2 | 72 | 2799.0 | 2954 | 762..769 |
| G2 erase | erase | 1 | 1 | 256618 | 256618 | 256618 | 775..775 |
| G2 #1 collecting | block | 1 | 2 | 280645 | 280645 | 280645 | 777..777 |
| G2 #0 genesis pass | block | 1 | 2 | 1383976 | 1383976 | 1383976 | 779..779 |
| G2 #2 tx | block | 1 | 2 | 2731186 | 2731186 | 2731186 | 781..781 |
| G2 #3 tx | block | 1 | 2 | 523375 | 523375 | 523375 | 783..783 |
| G2 #4 tx | block | 1 | 2 | 962816 | 962816 | 962816 | 785..785 |
| G2 #5 tx | block | 1 | 2 | 754746 | 754746 | 754746 | 788..788 |
| G2 tick replenishment | tick | 1 | 6 | 4524 | 4524 | 4524 | 790..790 |
| G2 tx candidate | tx | 1 | 2 | 225040 | 225040 | 225040 | 793..793 |
| G2 #6 deviation by 5 | block | 1 | 2 | 512114 | 512114 | 512114 | 796..796 |
| G2 tick replenishment @1000000 | tick | 1 | 6 | 2715 | 2715 | 2715 | 799..799 |
| G2 tick support m=1 | tick | 1 | 4 | 253427 | 253427 | 253427 | 802..802 |
| G2 tick sibling_due idle | tick | 1 | 1 | 46033 | 46033 | 46033 | 804..804 |
| reads | state | 1 | 3 | 267 | 267 | 267 | 823..823 |
| reads | balance | 7 | 1,2 | 10 | 12 | 19 | 806..812 |
| reads | utxos | 1 | 1 | 54 | 54 | 54 | 822..822 |
| reads | by hash | 1 | 1 | 2649 | 2649 | 2649 | 821..821 |
| reads | by sequence | 8 | 1,2 | 73 | 2803.0 | 2955 | 813..820 |

Per-record times are in the log (`R <idx> <kind> <expect> <got> us=<t>`).
