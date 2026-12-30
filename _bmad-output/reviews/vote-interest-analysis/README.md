# `vote_interest` sweep (2026-11-27)

**Outcome:** the default was raised from 50 to 100 (DEC-343, Project Lead, 2026-11-27).

Which FR37 `vote_interest` (`vi`, configuration ID 7) behaves best, under the rules as built in Story 7.2: interest `av += min(⌊av·vi/vs⌋, vs)`, one `vs` credit per named node per block (DEC-176), creator reset, the liveness credit `⌈vs/vi⌉` to the creator of block `s − H` (DEC-178, `H = 50`), and for E5 the DEC-337 late-node reset + hold. `vs = 1000`; only the ratio `vi/vs` matters (plus `F`'s rounding). Model: `src/main.rs` (`cargo run --release -- <private|steering|coalition|stall|rotation>`); results in `results-*.txt`. Like the KB's earlier vote models it has no timing, grace or approvals, uniform honest vote targets and heuristic coalition strategies — trends, not guarantees. E1 / E2 reproduce the KB's AR-020 / AR-003 tables within a few points, which validates the model.

## Results (20 % coalition unless stated; `N` = 30 / 100 / 300 / 1000)

| `vi` | E1 longest private run (cap 51) | E2 steering, popular 20 %, T=3 | E3 coalition share, T=1 | E4 honest share under censorship, T=1 | E5 blocks between stalls, T=3 | E6 p99 wait / `N`, T=3 |
|---:|---|---|---|---|---|---|
| 5 | 51 / 51 / 51 / 25 | 70 / 69 / 55 / 31 % | 80 / 83 / 66 / 23 % | 4 / 9 / 26 / 80 % | 55 / 55 / 58 / 111 | 2.4 / 2.4 / 2.1 / 1.3 |
| 10 | 51 / 51 / 51 / 8 | 68 / 63 / 45 / 25 % | 77 / 76 / 49 / 20 % | 7 / 15 / 44 / 95 % | 55 / 56 / 64 / 298 | 2.4 / 2.3 / 1.9 / 1.2 |
| 20 | 44 / 51 / 7 / 7 | 65 / 56 / 34 / 23 % | 71 / 65 / 28 / 20 % | 11 / 25 / 70 / 97 % | 55 / 58 / 101 / 407 | 2.3 / 2.2 / 1.5 / 1.1 |
| 30 | 28 / 41 / 7 / 7 | 63 / 50 / 30 / 22 % | 67 / 57 / 22 / 20 % | 15 / 34 / 81 / 97 % | 55 / 61 / 127 / 449 | 2.3 / 2.1 / 1.4 / 1.1 |
| **50** (default) | 14 / 7 / 6 / 6 | 59 / 44 / 27 / 21 % | 60 / 48 / 21 / 20 % | 21 / 45 / 86 / 97 % | 56 / 70 / 147 / 471 | 2.2 / 2.0 / 1.3 / 1.0 |
| 100 | 7 / 5 / 9 / 8 | 53 / 37 / 25 / 21 % | 51 / 39 / 21 / 20 % | 33 / 57 / 89 / 97 % | 57 / 80 / 163 / 500 | 2.2 / 1.7 / 1.2 / 1.0 |
| 255 | 5 / 7 / 9 / 8 | 44 / 32 / 23 / 21 % | 41 / 34 / 21 / 20 % | 50 / 64 / 90 / 97 % | 61 / 85 / 174 / 516 | 2.0 / 1.5 / 1.1 / 1.0 |

Fair shares: E2 vote-proportional ≈ 80 %, population 20 %; E3 fair 20 %; E4 honest population 80 %. Full tables (T = 1 / 3 / 18, mean runs, max waits): `results-*.txt`.

## Reading

- **Every safety and fairness metric improves with `vi`:** private reorg runs (E1), a coalition's dominance in quiet traffic (E3), censorship capture (E4 — despite the smaller liveness credit `F` at high `vi`), the silent-coalition stall cycle (E5) and rotation fairness (E6). The gain is large from 5 to 50 and small above 100 for `N ≥ 100`.
- **The one metric that falls is vote steering (E2):** how much more often the nodes users vote for (ADR-007: the radio scoring module's link-quality choice) create blocks. At 5 votes dominate (70 % for the popular 20 % at `N = 100`); at 50 they still matter (44 %); at 255 they barely do in large networks (21–23 % ≈ the population share).
- **`vi = 5` is unsafe below ~1000 nodes:** a 20 % coalition holds a 51-block private run at every natural fork up to `N = 300`, takes 70–83 % of blocks in quiet traffic, and under censorship leaves the honest majority 4–26 % of blocks.
- **The protection threshold is `N · vi / vs ≳ 5`** (E1, E3 at T=3): `vi ≈ 5000 / N` (`N*` of DEC-179). The default 50 protects from about 100 nodes; a smaller network needs more (100 at `N ≈ 50`, 167–255 at `N ≈ 30`).

## Recommendation

1. **Not 5.** 50 (or more) is better on every safety metric; 5 only maximises vote steering, at the price of the attacks above.
2. **Default:** 50 is sound for `N ≥ 100`. If the expected deployments are mostly 30–100 nodes (the BLS RP2040 profiles cap at 211 / 258), **100** is the better default: it protects down to `N ≈ 50` (E1 14 → 7 at `N = 30`, E4 21 → 33 %) and costs about 6–7 points of steering at `N = 30–100`, nothing measurable at `N ≥ 300`. A default change is consensus-relevant (configuration §5.1) and needs a decision before the first chain.
3. **Founders:** declare `vi ≈ ⌈5000 / N_expected⌉`, at least 50 and at most 255 (`config-encoder --network-size N` already warns below `N*`). Keep `vs = 1000`: only the ratio matters, and `vs > 5100` cannot reach `N* ≤ 100` at all.
4. **Not adaptive (yet):** a `vi` computed from the node count (O-031) would track this automatically but is sybil-inflatable and needs a per-block bound call site — still post-MVP.
