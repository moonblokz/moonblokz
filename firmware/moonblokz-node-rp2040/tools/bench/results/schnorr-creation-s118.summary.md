# RP2040 timing bench — schnorr-creation-s118

Source log: `schnorr-creation-s118.log`. Times in µs (1 µs embassy timer).

Node-seed derivation (8 runs): min 349, median 363.5, max 1344

Signing, one `CryptoTrait::sign` (8 runs): min 159452, median 159513.5, max 160064

Core 0 painted high-water: 24900 B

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

Head line on the console, room in the queue: median 180.5 µs (max 229); full queue: median 9.0 µs, 8 of 180 lines lost.

- lost lines are counted: yes
- a notice stands before a line and has its level: yes
- a long line is cut and ended: yes

| Phase | Kind | n | outcomes | min | median | max | records |
|---|---|---:|---|---:|---:|---:|---|
| K1 erase | erase | 1 | 1 | 256462 | 256462 | 256462 | 2..2 |
| K1 #1 collecting | block | 1 | 2 | 276559 | 276559 | 276559 | 4..4 |
| K1 #0 genesis pass | block | 1 | 2 | 1379700 | 1379700 | 1379700 | 6..6 |
| K1 #2 tx | block | 1 | 2 | 2750127 | 2750127 | 2750127 | 8..8 |
| K1 #3 tx | block | 1 | 2 | 523716 | 523716 | 523716 | 10..10 |
| K1 #4 tx | block | 1 | 2 | 976035 | 976035 | 976035 | 12..12 |
| K1 #5 tx | block | 1 | 2 | 761086 | 761086 | 761086 | 15..15 |
| K1 tick replenishment | tick | 1 | 6 | 14125 | 14125 | 14125 | 17..17 |
| K1 tx accept x128 | tx | 128 | 2 | 220060 | 228315.0 | 232542 | 20..147 |
| K1 tick create n=18 | tick | 1 | 3 | 533474 | 533474 | 533474 | 150..150 |
| reads | state | 1 | 3 | 479 | 479 | 479 | 169..169 |
| reads | balance | 7 | 1,2 | 10 | 14 | 20 | 152..158 |
| reads | utxos | 1 | 1 | 50 | 50 | 50 | 168..168 |
| reads | by hash | 1 | 1 | 2654 | 2654 | 2654 | 167..167 |
| reads | by sequence | 8 | 1,2 | 69 | 2818.0 | 2901 | 159..166 |
| K2 erase | erase | 1 | 1 | 256370 | 256370 | 256370 | 171..171 |
| K2 #1 collecting | block | 1 | 2 | 277857 | 277857 | 277857 | 173..173 |
| K2 #0 genesis pass | block | 1 | 2 | 1383234 | 1383234 | 1383234 | 175..175 |
| K2 #2 tx | block | 1 | 2 | 2747979 | 2747979 | 2747979 | 177..177 |
| K2 #3 tx | block | 1 | 2 | 531050 | 531050 | 531050 | 179..179 |
| K2 #4 tx | block | 1 | 2 | 972658 | 972658 | 972658 | 181..181 |
| K2 #5 tx | block | 1 | 2 | 758961 | 758961 | 758961 | 184..184 |
| K2 tick replenishment | tick | 1 | 6 | 14115 | 14115 | 14115 | 186..186 |
| K2 tx accept x128 | tx | 128 | 2 | 220014 | 228351.5 | 232394 | 189..316 |
| K2 tick fillshort n=18 pool=128 | tick | 1 | 1 | 211365 | 211365 | 211365 | 319..319 |
| reads | state | 1 | 3 | 514 | 514 | 514 | 337..337 |
| reads | balance | 7 | 1,2 | 8 | 13 | 20 | 321..327 |
| reads | utxos | 1 | 1 | 53 | 53 | 53 | 336..336 |
| reads | by hash | 1 | 1 | 2757 | 2757 | 2757 | 335..335 |
| reads | by sequence | 7 | 1,2 | 73 | 2770 | 2870 | 328..334 |
| K2b erase | erase | 1 | 1 | 256424 | 256424 | 256424 | 339..339 |
| K2b #1 collecting | block | 1 | 2 | 274623 | 274623 | 274623 | 341..341 |
| K2b #0 genesis pass | block | 1 | 2 | 1381586 | 1381586 | 1381586 | 343..343 |
| K2b #2 tx | block | 1 | 2 | 2749171 | 2749171 | 2749171 | 345..345 |
| K2b #3 tx | block | 1 | 2 | 531005 | 531005 | 531005 | 347..347 |
| K2b #4 tx | block | 1 | 2 | 972708 | 972708 | 972708 | 349..349 |
| K2b #5 tx | block | 1 | 2 | 759090 | 759090 | 759090 | 352..352 |
| K2b tick replenishment | tick | 1 | 6 | 14139 | 14139 | 14139 | 354..354 |
| K2b tx accept x20 | tx | 20 | 2 | 220000 | 228383.0 | 232035 | 357..376 |
| K2b tick fillshort n=18 pool=20 | tick | 1 | 1 | 36370 | 36370 | 36370 | 379..379 |
| reads | state | 1 | 3 | 290 | 290 | 290 | 397..397 |
| reads | balance | 7 | 1,2 | 10 | 14 | 20 | 381..387 |
| reads | utxos | 1 | 1 | 51 | 51 | 51 | 396..396 |
| reads | by hash | 1 | 1 | 2743 | 2743 | 2743 | 395..395 |
| reads | by sequence | 7 | 1,2 | 74 | 2771 | 2891 | 388..394 |
| K3 erase | erase | 1 | 1 | 256355 | 256355 | 256355 | 399..399 |
| K3 #1 collecting | block | 1 | 2 | 277901 | 277901 | 277901 | 401..401 |
| K3 #0 genesis pass | block | 1 | 2 | 1380961 | 1380961 | 1380961 | 403..403 |
| K3 #2 tx | block | 1 | 2 | 2750281 | 2750281 | 2750281 | 405..405 |
| K3 #3 tx | block | 1 | 2 | 523643 | 523643 | 523643 | 407..407 |
| K3 #4 tx | block | 1 | 2 | 974802 | 974802 | 974802 | 409..409 |
| K3 #5 tx | block | 1 | 2 | 761098 | 761098 | 761098 | 412..412 |
| K3 tick replenishment | tick | 1 | 6 | 14157 | 14157 | 14157 | 414..414 |
| K3 tick idle | tick | 1 | 1 | 13517 | 13517 | 13517 | 417..417 |
| K3 tx accept x2 | tx | 2 | 2 | 226111 | 227850.0 | 229589 | 420..421 |
| K3 tick create n=2 | tick | 1 | 3 | 255911 | 255911 | 255911 | 424..424 |
| reads | state | 1 | 4 | 3376 | 3376 | 3376 | 443..443 |
| reads | balance | 7 | 1,2 | 11 | 14 | 21 | 426..432 |
| reads | utxos | 1 | 1 | 49 | 49 | 49 | 442..442 |
| reads | by hash | 1 | 1 | 2660 | 2660 | 2660 | 441..441 |
| reads | by sequence | 8 | 1,2 | 70 | 2811.5 | 2888 | 433..440 |
| R erase | erase | 1 | 1 | 256439 | 256439 | 256439 | 446..446 |
| R #1 collecting | block | 1 | 2 | 275461 | 275461 | 275461 | 448..448 |
| R #0 genesis pass | block | 1 | 2 | 1381817 | 1381817 | 1381817 | 450..450 |
| R #2 tx | block | 1 | 2 | 2750093 | 2750093 | 2750093 | 452..452 |
| R #3 tx | block | 1 | 2 | 523809 | 523809 | 523809 | 454..454 |
| R #4 tx | block | 1 | 2 | 972335 | 972335 | 972335 | 456..456 |
| R #5 tx | block | 1 | 2 | 762411 | 762411 | 762411 | 459..459 |
| R tick replenishment | tick | 1 | 6 | 13567 | 13567 | 13567 | 461..461 |
| R0 Q x8 rep | tx | 8 | 6 | 5642 | 5672.5 | 5765 | 464..471 |
| R1 orphan #9 | block | 1 | 2 | 285180 | 285180 | 285180 | 474..474 |
| R1 tick recovery | tick | 1 | 5 | 13035 | 13035 | 13035 | 477..477 |
| R1 Q x8 rep+rec | tx | 8 | 6 | 5680 | 5704.5 | 5875 | 480..487 |
| R2 tx candidate | tx | 1 | 2 | 228174 | 228174 | 228174 | 490..490 |
| R2 Q x8 rep+rec+cre+gra | tx | 8 | 6 | 5962 | 5996.5 | 6099 | 493..500 |
| R3 #6 held by the top | block | 1 | 8 | 539132 | 539132 | 539132 | 503..503 |
| R3 Q x8 rep+rec+cre+gra+rel | tx | 8 | 6 | 8539 | 8581.0 | 8644 | 506..513 |
| R4 #5 sibling by 1 | block | 1 | 2 | 309157 | 309157 | 309157 | 516..516 |
| R4 tw1 Q x8 rep+rec+cre+gra+rel | tx | 8 | 6 | 14299 | 14362.0 | 14423 | 519..526 |
| R5 #5 sibling by 4 | block | 1 | 2 | 310706 | 310706 | 310706 | 529..529 |
| R5 tw2 Q x8 rep+rec+cre+gra+rel | tx | 8 | 6 | 19578 | 19635.0 | 19741 | 532..539 |
| reads | state | 1 | 2 | 275 | 275 | 275 | 557..557 |
| reads | balance | 7 | 1,2 | 10 | 14 | 19 | 541..547 |
| reads | utxos | 1 | 1 | 51 | 51 | 51 | 556..556 |
| reads | by hash | 1 | 1 | 2771 | 2771 | 2771 | 555..555 |
| reads | by sequence | 7 | 1,2 | 74 | 2786 | 2903 | 548..554 |
| RT erase | erase | 1 | 1 | 256429 | 256429 | 256429 | 559..559 |
| RT #1 collecting | block | 1 | 2 | 276746 | 276746 | 276746 | 561..561 |
| RT #0 genesis pass | block | 1 | 2 | 1377967 | 1377967 | 1377967 | 563..563 |
| RT #2 tx | block | 1 | 2 | 2752555 | 2752555 | 2752555 | 565..565 |
| RT #3 tx | block | 1 | 2 | 523706 | 523706 | 523706 | 567..567 |
| RT #4 tx | block | 1 | 2 | 972583 | 972583 | 972583 | 569..569 |
| RT #5 tx | block | 1 | 2 | 760920 | 760920 | 760920 | 571..571 |
| RT #6 fact | block | 1 | 2 | 531363 | 531363 | 531363 | 573..573 |
| RT #7 tx | block | 1 | 2 | 524115 | 524115 | 524115 | 575..575 |
| RT #8 tx | block | 1 | 2 | 523459 | 523459 | 523459 | 577..577 |
| RT #9 tx | block | 1 | 2 | 526743 | 526743 | 526743 | 579..579 |
| RT #10 tx | block | 1 | 2 | 520534 | 520534 | 520534 | 581..581 |
| RT #11 tx | block | 1 | 2 | 525051 | 525051 | 525051 | 583..583 |
| RT #12 fact | block | 1 | 2 | 525521 | 525521 | 525521 | 586..586 |
| RT tick replenishment | tick | 1 | 6 | 13564 | 13564 | 13564 | 588..588 |
| RT tx candidate | tx | 1 | 2 | 241448 | 241448 | 241448 | 591..591 |
| R6 Q x8 rep+cre+gra d=0 tw=0 | tx | 8 | 6 | 5929 | 5956.5 | 6061 | 594..601 |
| R7 #11 twin by 0 | block | 1 | 2 | 304570 | 304570 | 304570 | 604..604 |
| R7 Q x8 rep+cre+gra d=1 tw=1 | tx | 8 | 6 | 14190 | 14223.5 | 14295 | 607..614 |
| R8 #5 twin by 3 | block | 1 | 2 | 333632 | 333632 | 333632 | 617..617 |
| R8 Q x8 rep+cre+gra d=7 tw=2 | tx | 8 | 6 | 22521 | 22584.0 | 22644 | 620..627 |
| reads | state | 1 | 2 | 281 | 281 | 281 | 652..652 |
| reads | balance | 7 | 1,2 | 10 | 14 | 21 | 629..635 |
| reads | utxos | 1 | 1 | 59 | 59 | 59 | 651..651 |
| reads | by hash | 1 | 1 | 2817 | 2817 | 2817 | 650..650 |
| reads | by sequence | 14 | 1,2 | 72 | 2815.0 | 2909 | 636..649 |
| V erase | erase | 1 | 1 | 256386 | 256386 | 256386 | 654..654 |
| V #1 collecting | block | 1 | 2 | 278133 | 278133 | 278133 | 656..656 |
| V #0 genesis pass | block | 1 | 2 | 1387790 | 1387790 | 1387790 | 658..658 |
| V #2 tx | block | 1 | 2 | 2752065 | 2752065 | 2752065 | 660..660 |
| V #3 tx | block | 1 | 2 | 523600 | 523600 | 523600 | 662..662 |
| V #4 tx | block | 1 | 2 | 974726 | 974726 | 974726 | 664..664 |
| V #5 tx | block | 1 | 2 | 760886 | 760886 | 760886 | 667..667 |
| V tick replenishment | tick | 1 | 6 | 13574 | 13574 | 13574 | 669..669 |
| V tx candidate | tx | 1 | 2 | 228207 | 228207 | 228207 | 672..672 |
| V tick replenishment @1000000 | tick | 1 | 6 | 14202 | 14202 | 14202 | 675..675 |
| V tick deviation | tick | 1 | 3 | 251770 | 251770 | 251770 | 678..678 |
| V orphan #9 | block | 1 | 2 | 283932 | 283932 | 283932 | 681..681 |
| V tick recovery | tick | 1 | 5 | 53181 | 53181 | 53181 | 684..684 |
| V support x2 of m=3 | support | 2 | 1 | 225120 | 231409.5 | 237699 | 687..688 |
| V Q x8 rep+rec+gra+evi | tx | 8 | 6 | 8768 | 8806.5 | 8877 | 691..698 |
| V tick evidence | tick | 1 | 3 | 367084 | 367084 | 367084 | 701..701 |
| reads | state | 1 | 2 | 259 | 259 | 259 | 721..721 |
| reads | balance | 7 | 1,2 | 9 | 13 | 20 | 703..709 |
| reads | utxos | 1 | 1 | 53 | 53 | 53 | 720..720 |
| reads | by hash | 1 | 1 | 2830 | 2830 | 2830 | 719..719 |
| reads | by sequence | 9 | 1,2 | 74 | 2862 | 2918 | 710..718 |
| G1 erase | erase | 1 | 1 | 256388 | 256388 | 256388 | 724..724 |
| G1 #1 collecting | block | 1 | 2 | 279404 | 279404 | 279404 | 726..726 |
| G1 #0 genesis pass | block | 1 | 2 | 1384519 | 1384519 | 1384519 | 728..728 |
| G1 #2 tx | block | 1 | 2 | 2753964 | 2753964 | 2753964 | 730..730 |
| G1 #3 tx | block | 1 | 2 | 523635 | 523635 | 523635 | 732..732 |
| G1 #4 tx | block | 1 | 2 | 972865 | 972865 | 972865 | 734..734 |
| G1 #5 tx | block | 1 | 2 | 761225 | 761225 | 761225 | 737..737 |
| G1 tick replenishment | tick | 1 | 6 | 13520 | 13520 | 13520 | 739..739 |
| G1 tx candidate | tx | 1 | 2 | 228131 | 228131 | 228131 | 742..742 |
| G1 #6 deviation by 5 | block | 1 | 2 | 519337 | 519337 | 519337 | 745..745 |
| G1 tick replenishment @1000000 | tick | 1 | 6 | 2609 | 2609 | 2609 | 748..748 |
| G1 tick support m=3 | tick | 1 | 4 | 257732 | 257732 | 257732 | 751..751 |
| G1 tick sibling_due idle | tick | 1 | 1 | 49151 | 49151 | 49151 | 753..753 |
| reads | state | 1 | 3 | 250 | 250 | 250 | 772..772 |
| reads | balance | 7 | 1,2 | 10 | 14 | 19 | 755..761 |
| reads | utxos | 1 | 1 | 49 | 49 | 49 | 771..771 |
| reads | by hash | 1 | 1 | 2687 | 2687 | 2687 | 770..770 |
| reads | by sequence | 8 | 1,2 | 72 | 2807.0 | 2880 | 762..769 |
| G2 erase | erase | 1 | 1 | 256278 | 256278 | 256278 | 775..775 |
| G2 #1 collecting | block | 1 | 2 | 279333 | 279333 | 279333 | 777..777 |
| G2 #0 genesis pass | block | 1 | 2 | 1384574 | 1384574 | 1384574 | 779..779 |
| G2 #2 tx | block | 1 | 2 | 2745070 | 2745070 | 2745070 | 781..781 |
| G2 #3 tx | block | 1 | 2 | 534578 | 534578 | 534578 | 783..783 |
| G2 #4 tx | block | 1 | 2 | 968854 | 968854 | 968854 | 785..785 |
| G2 #5 tx | block | 1 | 2 | 760672 | 760672 | 760672 | 788..788 |
| G2 tick replenishment | tick | 1 | 6 | 13747 | 13747 | 13747 | 790..790 |
| G2 tx candidate | tx | 1 | 2 | 228256 | 228256 | 228256 | 793..793 |
| G2 #6 deviation by 5 | block | 1 | 2 | 514900 | 514900 | 514900 | 796..796 |
| G2 tick replenishment @1000000 | tick | 1 | 6 | 2728 | 2728 | 2728 | 799..799 |
| G2 tick support m=1 | tick | 1 | 4 | 257664 | 257664 | 257664 | 802..802 |
| G2 tick sibling_due idle | tick | 1 | 1 | 49195 | 49195 | 49195 | 804..804 |
| reads | state | 1 | 3 | 256 | 256 | 256 | 823..823 |
| reads | balance | 7 | 1,2 | 11 | 14 | 21 | 806..812 |
| reads | utxos | 1 | 1 | 49 | 49 | 49 | 822..822 |
| reads | by hash | 1 | 1 | 2672 | 2672 | 2672 | 821..821 |
| reads | by sequence | 8 | 1,2 | 69 | 2819.5 | 2897 | 813..820 |

Per-record times are in the log (`R <idx> <kind> <expect> <got> us=<t>`).
