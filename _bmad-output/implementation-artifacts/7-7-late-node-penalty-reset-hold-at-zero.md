# Story 7.7: Late-Node Penalty — Reset and Hold at Zero (FR27, FR37; DEC-184, DEC-337, DEC-338, DEC-344, DEC-345)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **All decisions RATIFIED (Project Lead, 2026-11-27): D1 (d) → DEC-344; D2 (a) → DEC-346; D3 → DEC-345; D4 (c) → DEC-347 (closes O-049).** Dev-story can start; Task 0's KB PR exists (#97).
> - D1 (d): the originally-top node `u` becomes the first entry of the evidence block's late-node list. The evidence block resets it from its listed value and holds it with the other listed nodes. Deviation blocks hold nobody.
> - D3: configuration §6 check 20 also reserves one late entry, so `u` always fits an honest evidence block.
> - D2 (a): the exit block reaches the vote engine as a second `BlockView`, read in a frame around the engine call.
> - D4 (c): Tier 3 accepts exactly `n = r_eff` signers, so extra signers can no longer shorten the late list or push `u` out.
>
> KB: moonblokz-info PR #97 (draft, branch `story-7-7-late-node-hold`: DEC-344..347, O-049 (closed) and the restatements). Next register numbers: **DEC-348**, **O-050**.
>
> **Baselines (2026-11-27, `main`, all 7.2 PRs merged, DEC-343 included):**
>
> | Repository | `main` |
> |---|---|
> | `moonblokz-blockchain` | `8c3c00b` |
> | `moonblokz-vote` | `f54d839` |
> | `moonblokz-configuration` | `d67df6d` (check 20, D3) |
> | `moonblokz-chain-types` | `6ca5ff6` (untouched; `ApprovalView`, `approval_fixed_size`, `APPROVAL_LATE_ENTRY_SIZE` exist) |
> | `moonblokz-node-runtime` | `a37e546` (untouched; build gate only) |
> | `moonblokz-node-rp2040` | `17b65af` (footprint run only) |
> | `moonblokz-info` | `f0fdc4e` |
>
> - Footprint baseline (Story 7.2 final): node peaks 29 568 / 45 928 / 57 888 B, margins 20 469 / 21 299 / 19 677 B, `max_nodes_fit` 1 409 / 444 / 509, `MAX_NODES` 1 000 / 258 / 211 (schnorr / `bls-min-sig` / `bls-min-pk`). Re-measure `main` first (AC12), same path to same path.

## Story

As a blockchain-module developer,
I want an approval evidence block to list the deviation's originally-top node `u` first in its late-node list, reset every listed node to 0 and hold them at 0 for `L = min(H, 255)` blocks, exactly and reversibly on every path (FR3 pass, head extension, switch walk, the DEC-238 / DEC-258 rewind), with chain acceptance guaranteeing room for `u`,
so that a silent cluster ranked ahead of the first honest proposer — its top included — is cleared by one approval and cannot climb straight back on its own votes (AR-021), while every node, a window-anchored joiner included, computes the same votes from the same chain.

## Context

Story 7.2 split this penalty off (D1 (b), DEC-336) and ratified its shape:
- **DEC-337:** the evidence block `e` resets each listed node to 0, and the held nodes get no step-(2) credit and no DEC-178 liveness credit for `e + 1 ≤ s ≤ e + L`, `L = min(H, 255)`. Nobody leaves the creator order (FR38) or `A` (DEC-185).
- **DEC-338:** the hold is `late_held: [u8; MAX_NODES]` in `VoteEngine`, incremented at the evidence block, decremented at the exit, and read as `count > 0` by the credit step and the liveness credit only.

DEC-342 left one question to this story: how `u` stays at 0 between its deviation block `d` and `e`, since DEC-184's inverse of `u` from `d`'s header needed it. **DEC-344 (D1) settles it differently:** `u` is listed, so `e` resets it from its own snapshot like every listed node. Whatever `u` gained between `d` and `e` is wiped at `e` and restored exactly by the undo.

What the source has today (`main` above):

- **The late list excludes `u`.**
  - The predicate is `is_late` (`api/evidence.rs:93-100`: `n != u && ranks_above(n, proposer)`).
  - The builder writes the creator-order prefix of the late nodes that fits (`build_evidence_block`, `api/proposer.rs:243-366`; `late_room` at `:279`, the insertion at `:349-366`).
  - Tier 3 expects `(k − 1).min(late_room)` entries, strictly descending in creator order at `p − 1`, each value `grown(av)` at `e`'s parent (`judge_evidence`, `api/evidence.rs:352-415`; `late_room` from the evidence's **actual** signer count `n`, `:318`, `:352`).
  - Entries are `(node_id u32, accumulated_vote u32)`, `late_count u16` (DEC-195 / DEC-242), read by `ApprovalView::late_count` / `late_entry` (chain-types `block.rs:506` / `:513`).
- **The builder writes exactly `r_eff ≤ r` signers with `m ≤ 2r − 1`; Tier 3 accepts any `n ≥ r_eff`.** Tier 1 caps `n` at `MAX_AGGREGATED_SIGNATURES` (50). Under Schnorr the aggregate grows 32 B per signer, so extra signers shrink the late room: at the default 2 016 B limit and `r = 40` from 69 entries to 29, and on a chain whose `block_size_limit` is below about `HEADER_SIZE + approval_fixed_size(m, min(m, 50)) + 8` (1 789 B at `r = 40`) down to none. BLS aggregates are constant-size (D4, O-049).
- **Check 20** (`check_evidence_room`, configuration `lib.rs:1867-1885`, called at `:1675-1682`; spec §6 check 20, DEC-257) requires the fixed part `HEADER_SIZE + approval_fixed_size(2r − 1, r)` with **no** late entry. Its test is `the_block_size_limit_holds_an_evidence_fixed_part` (`tests.rs:1276`).
- **No reset and no hold is applied anywhere:** the vote engine ignores `payload_type = 4`.
  - Per-node preflight + commit: `apply_block` (`moonblokz-vote/src/lib.rs:379`), `apply_value_for` (`:413`).
  - Resets in `reset_by` (`:453`); `liveness_target` (`:477`).
  - The undo: `undo_block` (`:512`), `undo_value_for` (`:581`), snapshot nodes in `Snapshots` (`:94`).
  - Construction: `init` (`:181`), `clear` (`:227`), test `new` (`:255`).
  - DEC-342's skip of `u` at `d` holds by construction: the reset returns 0 before the liveness credit.
- **Engine drivers.** Exactly three: `commit_block` (`api/step.rs:424-470`), `undo_committed_block` (`api/switch.rs:710-770`), `vote_step_with` (`api/proposer.rs:596-640`). Each runs the FR72 `CreditDrop::reads_hold` first, so a read failure is local with nothing mutated. DEC-339's `s − H` read lives in `derive_block` (`step.rs:212-218`, carried in `BlockDerivation`, `api/mod.rs:522-533`), in `undo_active_head` (`switch.rs:612-616`) and in `vote_step` (`proposer.rs:586-592`).
- **The exit can be found in RAM.** `BlockEntry::payload_type()` (`blocks.rs:248`) caches the payload type, so whether block `s − L` is an evidence block needs no read.
- **Window-anchored pass.** The engine applies every block from the segment start `a` (`Projection::anchor`, `api/mod.rs:404`). Votes are seeded at the first balance entry at or after `a + H` or at an in-segment registration (DEC-177 / DEC-210). `H` is literal-only and locked (`3 ≤ H < W`, `H | W`), so `L` never changes on a chain and block `s − L` lies inside the parent's window.

## Acceptance Criteria

**AC1 — `u` heads the late list (DEC-344).**
- `is_late` drops the `n != u` exclusion: the late nodes are all nodes ranked above the proposer at `p − 1`.
  - `u` is the top there (the `top_creator() == Some(u)` guard), so it is entry 0.
  - The builder writes and Tier 3 expects `min(k, late_room)` entries (was `(k − 1).min(late_room)`), with values as before (`grown(av)` at `e`'s parent, `u`'s included).
- A twin round opened by the top (`k = 0`, DEC-284) lists nobody. A twin retry (DEC-282) lists its `first_voted_node` (the first fact block's creator) first.
- `deviation_sum`, the `A'` / subgroup logic and the aggregate are unchanged.
- The late-list tests and fixtures follow: `a_wrong_late_list_is_refused`, `the_late_list_is_truncated_to_the_room` (`api/tests/proposer.rs:674`), the deferred-work 677 pins (`is_late` with `u` in front of node 0).

**AC2 — Check 20 reserves `u`'s entry (DEC-345).**
- `check_evidence_room` requires `block_size_limit ≥ HEADER_SIZE + approval_fixed_size(2r − 1, r) + APPROVAL_LATE_ENTRY_SIZE`. The refusal still names `block_size_limit`; doc comment and spec §6 check 20 follow.
- The boundary test moves by 8 B for `r` = 1, 40 and `MAX_AGGREGATED_SIGNATURES`, accepted at the boundary and refused one byte under. Defaults still pass (2 016 B, `r = 40`: 69 entries of room). `config-encoder` inherits the check through acceptance.
- **Builder consequence (test):** on a chain at the exact boundary limit, the builder's evidence (`r_eff ≤ r` signers, `m ≤ 2r − 1`) has `late_room ≥ 1` and lists `u`. This holds because `approval_fixed_size` is monotone in `m` and `n`.

**AC3 — Exactly `r_eff` signers (D4 (c), DEC-347).** Tier 3 refuses an approval evidence whose bitmap population `n` differs from `r_eff` (today `n < r_eff`; now `n ≠ r_eff`), with `EvidenceSubgroup`, before the vote projection and the aggregate. The late room is then always the builder's, so D3's guarantee holds for every accepted evidence. Tests: `n = r_eff + 1` refused (Schnorr and BLS); the builder's evidence accepted unchanged. The KB (PRD FR6 / FR9 / FR27, ADR-015, I-15, the FR digest, the algorithm summary) already states the rule (PR #97).

**AC4 — The evidence block's reset (DEC-184, DEC-337, DEC-344).**
- The vote engine resets every node `e` (`payload_type = 4`) lists to 0, `u` included, beside the creator reset, the deviation penalty and the twin reset (extend `reset_by`). A listed id at or beyond `MAX_NODES` is ignored; a duplicate counts once. The reset wins over a step-(2) credit and over the liveness credit, as every reset does.
- The undo restores each listed node from its listed value through `undo_growth_value`, as the creator and twin snapshots do (extend `Snapshots` / `undo_value_for`; no credit subtraction for a listed node). The listed value is the post-interest, pre-credit snapshot that Tier 3 verified where exact.

**AC5 — The hold (DEC-337, DEC-338; openers per DEC-344).**
- **Held set** — one definition in the vote crate, `held_by(block, node)` = `block` is an approval evidence block and lists `node`. It is used for both directions. Deviation blocks and fact blocks hold nobody.
- **Length** — held for `e + 1 ≤ s ≤ e + L`, `L = min(H, 255)`: no step-(2) credit and no liveness credit. The engine ORs `late_held[n] > 0` into its credit exclusion and into `liveness_target`, beside the caller's FR72 `credit_excluded`.
- **Unchanged:** the creator order, `A`, `check_header`'s top check, `deviation_sum`, the twin rank.
- **Between `d` and `e`** `u` is not held. A credit it gains there is wiped at `e` and restored by `e`'s undo (AC4). DEC-342's skip at `d` stays.
- **Count invariant (D2):** after block `s` is applied, `late_held[n]` = the number of evidence blocks `o ∈ [s − L + 1, s]` listing `n`, i.e. the holds in force at `s + 1`.
  - Apply `s`: credits read the **pre-apply** count, then the count becomes `count + held_by(s, n) − held_by(s − L, n)`.
  - Undo `s`: first the pre-apply count `count − held_by(s, n) + held_by(s − L, n)`, then the credits are undone against it.
  - Checked arithmetic in the preflight (a new `VoteEngineError` variant, e.g. `HoldCountOutOfRange`): an apply or undo that would overflow or underflow mutates nothing.
- **Bound:** at most one per evidence block in the `L`-block range, so a count is at most `L ≤ 255` on every build and over trusted content. On a judged chain it is at most `⌈L / 2⌉`, since a run is at least 2 blocks and runs do not overlap. No build-capacity assert; the checked increment is a guard.

**AC6 — The exit (D2 (a), DEC-346).**
- `apply_block` / `undo_block` gain `exit: Option<BlockView<'_>>`: block `s − L` on the applied block's own ancestry when its cached payload type is 4, else `None` with no read.
- Also `None` when `s < L`, without a configuration, and in a window-anchored FR3 pass when `s − L < a` (that block was never applied).
- Ready, the switch walk and the rewind never reach an exit below `a`: `s ≥ a + W + H − 1` in Ready; the switch bound keeps `A ≥ a + H` (DEC-211); in the pass a rewind runs only with `p − W ≥ a` (DEC-262).
- `derive_block` resolves the exit slot in RAM: `ancestor_at` from the parent, then the cached type. A failed walk is a local fault. The slot is carried in `BlockDerivation`.
- The commit, the switch undo and the rewind step read it in one `#[inline(never)]` frame that wraps the engine call, **before** the engine runs. A failed read is local, never evidence:
  - the commit inverts its derive and returns `StorageRead`;
  - the undo and the rewind step return their local failure with nothing mutated;
  - `IntegrityFailure` stays distinct (`read_retained`, DEC-320).
- The same exit is used at all three drivers, the rewind's undo, re-apply and DEC-200 sibling case included, so the rewind reproduces the live engine.

**AC7 — Reset with the projection; rebuilt by the pass.** `clear` (and so `reset`, the FR3 re-entry and the DEC-205 re-entry) zeroes `late_held`. `init` writes it in place (`write_bytes`; Miri `init_` gate), and the test-only `new` names it. The FR3 pass rebuilds it from the segment by the ordinary step. No persistence and no `BlockEntry` field.

**AC8 — Joiner exactness and NFR5 / FR63.**
- A window-anchored joiner and a genesis-anchored node holding the same chain agree on every vote at the same head when:
  - (i) an evidence block lies in `[a, a + H)` and its hold reaches past `a + H`;
  - (ii) its deviation lies below `a` (`d < a ≤ e`): the joiner learns `u` from `e`'s list.
- `assert_same_state` (the engine's `test-oracle` `PartialEq` now covers `late_held`) runs on the head extension, the FR3 pass and a switch that undoes and replays an evidence block and an exit block.

**AC9 — Tests.**
- **Vote crate:**
  - listed reset and its undo from the listed values (`u` with a credit gained after `d`, ids ≥ `MAX_NODES`, duplicates);
  - deviation, fact and normal blocks hold nobody;
  - a held node gets no step-(2) and no liveness credit while an unheld neighbour does;
  - the exit releases; the apply / undo round trip with an exit;
  - overlapping holds: a node listed by two evidence blocks within `L` reaches 2 and is released one at a time;
  - a would-underflow exit refuses atomically;
  - `init` / `new` / `clear` zero the counts.
- **Configuration:** AC2's boundaries.
- **Blockchain:**
  - AC1's lists (builder and Tier 3 agree with `u` first; a list without `u` is refused);
  - in Ready, a vote for a listed node (and for `u`) at `e + 1` and at `e + L` credits nothing, and at `e + L + 1` credits one `vote_scale`; the same boundaries for the liveness credit;
  - `u` credited between `d` and `e` is 0 after `e` and restored by its undo;
  - the undo of `e` and of an exit block restores the projection exactly;
  - AC8's joiner cases;
  - the evidence rewind of a second run whose `p − 1` lies inside the first evidence block's hold agrees with the live engine; also the 7.2-deferred blockchain-level D7 case (a deviation whose `u` created `s − H`, through the rewind);
  - an exit read failure is local on each driver;
  - AC2's boundary chain;
  - AC3 (`n = r_eff + 1` refused under every scheme);
  - `H = 50` and `H = 256` (`W = 512`, a test build with `MAX_BLOCKS ≥ W + 2H = 1 024`; the hold ends at `e + 255`; run in a thread with a larger stack if the fixture needs it).
- **AR-021 residual (documented, not prevented):** with every vote 0, a held node with a low id still heads the creator order. A pinned test keeps it visible.

**AC10 — Verification only (record outcomes in the Completion Notes).** DEC-342's skip at `d` still holds. `check_header`, `deviation_sum`, the twin rank and the FR72 `CreditDrop` path are untouched. I-46's late-node condition is now built (I-46 complete).

**AC11 — Knowledge base.**
- D1 / D3 / O-049 and their restatements are in moonblokz-info PR #97 (draft, branch `story-7-7-late-node-hold`; create-story, 2026-11-27).
- At dev-story: built statuses for DEC-184, DEC-337, DEC-338, DEC-342, DEC-344, DEC-345, DEC-346, DEC-347; operating model I-15 (the exact count); operating model I-46, I-50 and the accumulated-vote row; AR-021; architecture §6.2 / system-constraints §3 measured figures.
- Run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` after setting the story `done`; no finding may name 7.7.

**AC12 — Measurements.** `footprint.py --scheme S --json` on `main` and on the branch, per scheme, in the same checkout path. Expected:
- static RAM +`MAX_NODES` B (+1 000 / 258 / 211, DEC-338);
- node peak at most +`MAX_BLOCK_SIZE` plus frame overhead (D2's bounded worst case).

All three schemes must pass the gate; if one fails, stop and report the numbers to the Project Lead. Record in the Completion Notes and `story-7-7-review.footprint.json`.

**AC13 — Gates.** Per scheme S ∈ {`schnorr`, `bls-min-sig`, `bls-min-pk`}, under `bash -c`:
- `moonblokz-vote` and `moonblokz-blockchain`:
  - `cargo test` (`--lib` for blockchain) `--no-default-features --features S,block-size-2016`;
  - `cargo clippy --all-targets` with the same features `-- -D warnings`;
  - `cargo +nightly miri test init_` (new engine state: the gate is load-bearing);
  - blockchain `cargo tree -e normal | grep -iE 'embassy|alloc'` empty.
- `moonblokz-configuration`: test and clippy, plus `cargo test -p moonblokz-config-encoder --no-default-features --features S`.
- `moonblokz-node-runtime` tests and the thumbv6m release build; `moonblokz-node-rp2040` release build + clippy and `footprint.py --scheme S` exit 0.
- `cargo fmt --check` in every touched repository.

## Decisions

**§0.1 (DEC-139) checks:**
- **Ratified principles touched:** DEC-184 / DEC-195 / DEC-242 (the late list and its room), DEC-257 (check 20), DEC-337, DEC-338, DEC-342, DEC-177 / DEC-210 / DEC-211 (the `a + H` zone, the switch bound), DEC-279 (`H`-long so a joiner is exact), DEC-280 (reads before the engine runs), DEC-238 / DEC-258 (the rewind reproduces the engine), DEC-339 (the `s − H` read stays), DEC-136, DEC-320, DEC-061 (invertible operations, no journal), FR5 / FR16 (a read failure is local).
- **Incremental mechanism kept:** the hold is a forward count with its exact inverse in the shared step; nothing walks the window.
- **Event-time information before new state:** the evidence block carries every held node with its snapshot (`u` included, D1). The exit is found from the cached payload type and read only when it is an evidence block. Nothing new is stored beyond DEC-338's ratified count.
- **New state:** only DEC-338's `late_held` (+`MAX_NODES` B).

**D1 — How `u` is reset and held (RATIFIED: (d) `u` is the late list's first entry; DEC-344).** DEC-342 left it open: `u` can gain credits in the run's blocks between `d` and `e`, and DEC-337's hold of `u` from `e` needs `u`'s identity and value at `e`, which only `d`'s header and nothing at all give, respectively.
- **(d, ratified)** The late list is the creator-order prefix at `p − 1` of **all** nodes ranked above the proposer, so `u`, the top, is entry 0 with its value at `e`'s parent. `e` resets every listed node from its snapshot and holds them for `e + 1 … e + L`. Deviation blocks hold nobody. Reasons:
  - **Invertible without a run-long hold.** `u`'s listed value is its snapshot, so the reset at `e` inverts exactly whatever `u` gained after `d`. No run interval needs holding, and DEC-342's "`u` at 0 until `e`" premise disappears.
  - **Harmless interim credits.** A credit to `u` inside the run changes nothing else: only the proposer extends the run, its blocks' headers do not name `u`, no fact block may enter a run, and every node's vote depends only on its own value.
  - **Joiner-exact.** Every hold is keyed on an evidence block inside `[s − L, s − 1]`, with `L ≤ H`. A joiner whose segment starts inside the run (`d < a ≤ e`) learns `u` from `e`'s list.
  - **DEC-337 as written.** `u` and the listed nodes are held for exactly `e + 1 … e + L`, with no `H > 255` special case.
  - **Cheapest at runtime.** Only evidence blocks open holds, and their type is cached in `BlockEntry`, so the exit is found in RAM and read once per run (D2).
  - **Cost:** `u` takes one 8 B entry (68 other late nodes instead of 69 at `r = 40` with Schnorr). The built list semantics change: `is_late`, the 6.6 builder, the 6.7 Tier-3 check and their tests (AC1). No chain exists yet, so the change is permitted (7.2 D6 precedent). The room for `u` is guaranteed by D3 for the honest builder and by D4 against padding.
- **(a, rejected; the create-story recommendation)** Hold `u` for `d + 1 … d + L`, keyed on `d`. It is joiner-exact, but:
  - deviation-ness is not cached, so block `s − L` must be read at **every** applied block;
  - `u`'s hold after `e` shrinks to `L − (e − d)`;
  - with `H > 255` a long run lets `u` be credited before `e`.
- **(b, rejected)** `u` incremented at `d` and released at `e + L + 1` through `e → d` (DEC-338's literal reading). A joiner with `d < a ≤ e` cannot read `d`, so it never holds `u` and credits it in `[a + H, e + L]` where the network does not: a lasting vote divergence, i.e. a consensus split.
- **(c, rejected)** `e` resets `u` from a snapshot it does not carry: not invertible without a wire field.
- *Correction recorded:* the create-story first rejected (d) for needing a second mechanism (an open-run exclusion from `d` to `e`). It does not need one, because `u`'s listed snapshot makes the reset at `e` exact whatever `u` gained in the run.

**D2 — How the exit reaches the engine (RATIFIED: (a) the exit block as a second `BlockView`, read in a frame that wraps the engine call; DEC-346).**
- **(a, ratified)** `apply_block(block, exit, credit_excluded, liveness)` / `undo_block(…)` with `exit: Option<BlockView<'_>>` = block `s − L` when it is an evidence block. The count update `+ held_by(block) − held_by(exit)` happens inside the engine's existing per-node preflight + commit (AC5). This is DEC-338's "decrement at `e + L + 1`" moved to the end of `e + L`: the same hold, with the state after `s` describing `s + 1`. Reasons:
  - one `held_by` definition for both directions, so the exit is the exact inverse by construction (no mirrored logic);
  - one atomic engine call per step, as today; the read precedes every mutation, so no new escalation site;
  - one read per run, at the exit only (the cached type decides);
  - **bounded stack cost:** a second block buffer is live during the engine call where an applied block's buffer already is (the commit's caller, the undo's frame, the rewind step's frame). The worst case is +`MAX_BLOCK_SIZE` (2 016 B) on the node peak, about +2.5 KB against the 1.25 × peak gate. Margins would stay at about 16.9 / 18.5 / 16.9 KB after DEC-338's static RAM, measured by AC12.
- **(b, rejected)** A two-phase engine: `apply_block` without the exit, then `release(exit)` after a sibling-frame read; `reacquire` before `undo_block`. There is no nested buffer, but the atomic step splits into two calls with a read between them. A read failing after a successful apply needs a DEC-205 escalation (or a re-read and undo), and the ordering is mirrored in four places. All that saves at most 2 KB of stack on a path that runs once per run.
- **(c, rejected)** Extract the exit's listed ids into a fixed array and pass `&[u32]`. It is bounded only by the late entries a payload holds: about 230 ids (~0.9 KB) on the 2 016 B tier, but about 8 000 (~32 KB) on the `block-size-65536` tier, worse than the buffer it replaces. It is also a second encoding of the held set.

**D3 — Room for `u` (RATIFIED: check 20 reserves one late entry; DEC-345).**
- **(ratified)** `block_size_limit ≥ HEADER_SIZE + approval_fixed_size(2r − 1, r) + APPROVAL_LATE_ENTRY_SIZE`. The builder writes `r_eff ≤ r` signers with `m ≤ 2r − 1`, and the fixed part is monotone in both, so an honest evidence always has room for `u`.
  - Acceptance-only across two literal-only parameters, like check 20 itself (DEC-257) and check 16.
  - Under Schnorr, `r_max = 50` and the default 2 016 B leave 29 entries, so the reference chains are unaffected. Only a chain whose limit sits within 8 B of the old floor is refused.
- **Rejected:**
  - a separate check 22: the same inequality twice;
  - reserving the whole list (`k` entries): `k` is chain state, unknowable at acceptance;
  - no check: on such a chain `u` would go unpenalised and unheld while the rest of the list works.

**D4 — Evidence signer padding (RATIFIED: (c) exactly `n = r_eff` signers; DEC-347, closes O-049).**
- **The gap.** Tier 3 sizes the expected late list from the evidence's own signer count `n` (`api/evidence.rs:318`, `:352`), and FR27 / ADR-015 accept any `r_eff ≤ n ≤ MAX_AGGREGATED_SIGNATURES` (50), while the builder writes exactly `r_eff` (DEC-236). Each extra Schnorr signer adds 32 B to the aggregate, so a padding proposer (for example one colluding with the silent cluster) shortens the list it must carry, with `u` first, i.e. its tail is dropped:
  - at the default 2 016 B limit and `r = 40` (`m = 79`): 69 entries at `n = 40`, 29 at `n = 50` — 40 late nodes escape the reset and the hold; `u` always stays;
  - on a chain whose `block_size_limit` is below about `HEADER_SIZE + approval_fixed_size(m, min(m, 50)) + 8` (1 789 B at `r = 40`): down to none, `u` included;
  - each extra signer also costs every verifying node one more aggregate share, about 332 ms with Schnorr (up to +3.3 s at `r = 40`);
  - BLS aggregates are constant-size: no squeeze, only the bitmap differs.
  D3 guarantees room for `u` only at `n ≤ r_eff`.
- **(c, ratified)** Tier 3 requires `n = r_eff` exactly (`EvidenceSubgroup`, the existing reason for a wrong population). Reasons:
  - it closes the whole squeeze, not only `u`'s: the room is always the builder's, so D3's guarantee holds for every accepted evidence, and the late list is the full DEC-184 prefix that fits;
  - it removes the padding verification cost;
  - it costs no honest node anything: the only builder writes exactly `r_eff` (DEC-236), and nothing else in the evidence depends on `n` (`supporter_vote_sum` uses `h = ⌊m/2⌋ + 1 = r_eff`);
  - one comparison (`n < r_eff` → `n ≠ r_eff`), checked before the projection and the aggregate, so a padded evidence is refused cheaply;
  - cost: it amends the documented rule "a validator accepts any `n ≥ r_eff`" (PRD FR27, ADR-015, I-15). No chain exists yet, so the change is permitted.
- **(a, rejected)** Refuse only an evidence that lists nobody while `k ≥ 1`. `u` is always listed, but at the defaults padding still drops 40 of 69 late nodes and still costs +3.3 s of verification; same code size as (c).
- **(b, rejected)** Size the expected list at `n = r_eff` whatever `n` is. It closes the squeeze, but keeps a padded form valid (now only where the full list still fits beside it), so the verification cost and two valid encodings of one evidence remain, for no honest use.
- **(d, rejected)** Nothing: a padding proposer keeps `u` unpenalised on small-block chains and shortens the list everywhere, which defeats D1 and weakens DEC-184.
- *Correction recorded:* the first write-up of this D4 said padding empties the list at `r = 40`. Tier 1's cap of 50 signers bounds it to 29 entries at the default limit; only small-block Schnorr chains lose `u`.

## Tasks / Subtasks

- [x] **Task 0 — KB** (AC11): PR #97 already records D1 / D3 / O-049. Add D2 / D4 on ratification; built figures at the end.
- [x] **Task 1 — configuration (AC2)**: `check_evidence_room` + one late entry; doc; the boundary test.
- [x] **Task 2 — blockchain: the late list (AC1, AC3)**: `is_late`; builder `min(k, late_room)`; Tier 3 `min(k, late_room)` and `n = r_eff` (D4, DEC-347); tests and fixtures; the AC2 builder-boundary test.
- [x] **Task 3 — vote crate (AC4, AC5, AC7)**
  - [x] 3.1 `late_held: [u8; MAX_NODES]`: `init` (`write_bytes`), `new`, `clear`; the `init_` Miri tests.
  - [x] 3.2 `held_by`; the listed reset in `reset_by`; listed snapshots in the undo.
  - [x] 3.3 The `exit` parameter; the count update and the hold exclusion in `apply_value_for` / `undo_value_for` / `liveness_target`; the new error variant; module docs.
  - [x] 3.4 Vote-crate tests (AC9).
- [x] **Task 4 — blockchain: the exit (AC6)**: `L = min(H, 255)` in one place (beside `verification_horizon`); the exit slot in `derive_block` (`BlockDerivation`), with the cached-type test and the pass's `s − L < a` skip; the `#[inline(never)]` exit frame wrapping the engine call in `commit_block`, `undo_committed_block`, `vote_step_with` (plus `vote_step` / `undo_active_head` slot resolution); local-failure handling.
- [x] **Task 5 — blockchain tests (AC8, AC9)**.
- [x] **Task 6 — verification items (AC10)**; mutation pass over the new rules (back up, restore with a fresh mtime, `cmp`).
- [x] **Task 7 — measurements (AC12)**; stop and report if a gate fails.
- [x] **Task 8 — gates (AC13)**, then KB built figures (AC11), `operating-model-built-check.py`.
- [x] **Task 9 — review page**: `story-7-7-review.html` + `.gen.py` in the workspace root (KB skill `skills/story-review-html-companion.md`).
  - At-a-glance diagram of evidence → hold → exit on the per-block step and its inverse.
  - The "algorithmic changes nobody decided" panel.
  - Worked examples in true numbers:
    - (1) `H = 50`: `d` at 100 resets `u`; a vote for `u` at 102 credits it; `e` at 104 lists `u`, 7 and 9 with their values and resets them; all three are held 105–154 and released after 154 by reading block 104 (cached type 4); a vote for 7 at 154 and 155; the undo of 104 restores `u`'s credited value; the undo of 154.
    - (2) A joiner with `a = 102` (`d < a ≤ e`) reaching the same votes at `a + H = 152`.
    - (3) Check 20 at the boundary: the builder's room is exactly `u`.

### Review Findings

Code review 2026-11-27 (Blind Hunter and Edge Case Hunter on Sonnet over the production diff, Acceptance Auditor on Opus over the whole diff with this story and the KB diff; full mode). 1 decision-needed, 10 patch, 2 defer, 15 dismissed (duplicates merged). Decision 1 → (a), DEC-348; all 10 patches applied (vote `49d4cb6`, blockchain `71c6d82`, KB `13b0bf6`, this file, deferred-work). Tests 616 / 78 / 72+32 per scheme.

- [x] [Review][Decision] **Project Lead, 2026-11-27: (a) — keep it local, registered as DEC-348.** `HoldCountOutOfRange` classed as a local fault (`is_evidence`) — found during dev-story, no AC or decision fixed it; it changes intake (a block whose step hits it is no longer deleted as invalid). Options: (a) keep it local and register it (DEC-348: no block's bytes can cause it — only an exit for a hold the node never opened, i.e. the node's own inconsistent state); (b) revert to evidence (the pre-story default for every engine error but `NotParameterized`).
- [x] [Review][Patch] AC8 is only partly built and the notes read as done: the joiner test asserts one value against a hand-computed 3 310, no genesis-anchored node compares, `assert_same_state` runs on no path with an evidence or exit block — record it (the W6 segment is synthetic, no genesis history exists for it) [this file, Completion Notes; deferred-work]
- [x] [Review][Patch] AC9 "an exit read failure is local on each driver" is pinned on `run_vote_step` only, not through the commit / switch undo / rewind — record it (with `L = H` the `s − H` liveness read of the same slot fails first, so a driver-level test cannot isolate the exit read) [this file; deferred-work]
- [x] [Review][Patch] AC9's `H = 50` bullet is covered by the `H = 4` chain (`L = H < 255`), not by `H = 50` — record the substitution [this file; deferred-work]
- [x] [Review][Patch] AC9 (vote crate) "fact blocks hold nobody" has no test — add the fact-block case to `only_an_evidence_block_opens_a_hold` [moonblokz-vote/src/lib.rs]
- [x] [Review][Patch] The AC2 note calls the one-entry room "check 20's floor at `required_support = 2`" — it is the test seam `PAYLOAD_ROOM` on the default-`r` chain whose `r_eff = 2`; reword as a substitution [this file, Completion Notes]
- [x] [Review][Patch] AC10's "the FR72 `CreditDrop` path is untouched" omits that its three call sites moved into `run_vote_step` and 7.2's `liveness_target` became `liveness_candidate` + the per-node skip [this file, Completion Notes]
- [x] [Review][Patch] Naming drift: AC5 / DEC-346 say `held_by(block, node)`, the code's one definition is `listed()` (a held node = a listed node; `hold_moves` / `held_after` / `held_before`) — normalise the KB and the story to the code [moonblokz-info decision register DEC-346; this file]
- [x] [Review][Patch] deferred-work 677 is stale (`is_late`'s `u` pin is gone; proposer 2 now lists three nodes), and `a_wrong_late_list_is_refused`'s id loop puts `1` (= `u`, now listed) at `late[1]`, testing a duplicate instead of a non-late node — use a non-late id and update 677 [moonblokz-blockchain/src/api/tests/evidence.rs; deferred-work]
- [x] [Review][Patch] KB: the operating model's accumulated-vote storage cell still reads `VoteEngine.accumulated_vote` (4 KB) without the hold count; architecture §6.9's vote-engine recap and the §3 API sketch show no `late_held` / `exit` [moonblokz-info]
- [x] [Review][Patch] The Tier-3 late-list comment's "`L − 1` late nodes above the last one" now collides with the hold length `L` — say `late_count − 1` [moonblokz-blockchain/src/api/evidence.rs]
- [x] [Review][Defer] `listed()` re-frames the approval payload and scans the list per node (reset, both hold moves, the undo snapshot), about `MAX_NODES` × late-count work twice per evidence or exit block [moonblokz-vote/src/lib.rs] — deferred: measure with the Epic 12 radio story's per-block timing beside 7.2's per-node payload scan; optimise only if material (once per run, next to a 13 s aggregate check)
- [x] [Review][Defer] A persistently corrupt exit slot (`IntegrityFailure`) answers `Unread` on every retry, so the block never applies [moonblokz-blockchain/src/api/step.rs `run_vote_step`] — deferred: the same local-fault path as every read site; owned by O-026's release-and-re-fetch ruling (DEC-320)

## Dev Notes

### Code map
- **vote** (`moonblokz-vote/src/lib.rs`): `VoteEngine` :145-148; `init` :181-203; `reset` :212; `clear` :227; `new` :255; `apply_block` :379-399; `apply_value_for` :413-436; `credited` :441; `reset_by` :453-459; `liveness_credit` :463; `liveness_target` :477-485; `undo_block` :512-563; `undo_value_for` :581-619; `Snapshots` :94-98; `twin_reset` :84 (the pattern for reading a payload in the engine). Inline tests from :840 (`make_block_view` :863, `make_balance_block` :913).
- **chain-types:** `ApprovalView::from_payload`, `late_count` (`block.rs:506`), `late_entry(i) -> Option<(u32, u32)>` (`:513`); `approval_fixed_size` (`:394`); `APPROVAL_LATE_ENTRY_SIZE` (`:373`); `PAYLOAD_TYPE_APPROVAL`.
- **configuration:** `check_evidence_room` `lib.rs:1867-1885` (call :1675-1682); test `the_block_size_limit_holds_an_evidence_fixed_part` `tests.rs:1276`.
- **late list:** `is_late` `api/evidence.rs:93-100`; `late_room` :87-90; Tier-3 list check `judge_evidence` :352-415 (`expected` :404); builder `build_evidence_block` `api/proposer.rs:243-366` (`late_room` :279, insertion :349-366).
- **blockchain step** (`api/step.rs`): `derive_block` :142 (liveness read :212-218); `commit_block` :424-470 (CreditDrop :431-440, engine :441-455); `liveness_candidate` :511-530; `creator_of_retained` :533-542 (the read-frame pattern). `BlockDerivation` `api/mod.rs:522-533`. `Projection` `api/mod.rs:372-419` (`anchor` :404). `BlockEntry::payload_type` `blocks.rs:248`.
- **inverse** (`api/switch.rs`): `undo_active_head` :593 (liveness :612-616); `undo_committed_block` :710-770 (engine :734-752); `reset_vote_engine` :278.
- **rewind** (`api/proposer.rs`): `vote_projection` :466-560; `vote_step` :586-592; `vote_step_with` :596-640.
- **FR72 neighbour:** `fact::credit_drop` / `CreditDrop` `api/fact.rs:51-152` (unchanged).
- **fixtures:** `api/tests/evidence.rs` (`evidence_by` :9, `evidence_observer` :20, `evidence_block(seq, prev, creator, &Evidence)` :32 — custom late lists and signer counts; `window_anchored(anchor)` :124; `judge_on` :140); `api/tests/fixtures.rs` (`proposer_chain`, `support_chain` :1734, `Chain16` :879); configurable `W` / `H` in `api/tests/mod.rs:186-196`; the late-list fixture decoder `fixtures.rs:1908`.

### Pitfalls
- **The count invariant drives both directions.** Apply: credits read the **pre-apply** count, then `+ held_by(s) − held_by(s − L)`. Undo: first compute the pre-apply count, then undo the credits against it. An off-by-one shows at `e + L` / `e + L + 1`, and the boundary tests pin both sides.
- **`u` is not held between `d` and `e`.** Do not add a run-long exclusion: `e`'s listed snapshot makes the reset exact (D1). A test credits `u` inside the run on purpose.
- **Builder and Tier 3 must change together** (`min(k, late_room)`); every existing late-list fixture gains `u` as entry 0 with its tip value. Recompute, do not patch counts.
- **The exit is on the applied block's ancestry**, not the active chain (a switch replay is mid-walk; the sibling rewind is off-chain), exactly as `liveness_candidate`. Decide it from `BlockEntry::payload_type()`; read only type 4.
- **The pass's `s − L < a` skip** keeps the counts from underflowing on a window-anchored segment. Ready / switch / rewind never need it (AC6). A missing exit entry anywhere else is a local fault.
- **Reads before the engine runs (DEC-280):** the exit frame reads, then calls the engine.
- **`late_held` in `PartialEq`** (the `test-oracle` derive) makes every existing `assert_same_state` check it. Read a diff before "fixing" a fixture.
- **Never hard-code** `SIGNATURE_SIZE`, `PUBLIC_KEY_SIZE`, `HEADER_SIZE`, `MAX_BLOCK_SIZE` (three schemes, two tiers). A test holding many `Blockchain` values overflows the test thread (6.6): split such tests. The `H = 256` fixture may need a spawned thread with a larger stack.
- Mutation runs: back up and byte-compare mutated sources; restore with a fresh mtime; parse `cargo test` without `-q`; never trust a killed run.

### Measurement method (12.1 / 12.2 / 7.1 / 7.2)
- `footprint.py --scheme S --json` (node ELF: `blockchain_task::POOL`, peak, margins, `max_nodes_fit`); probe roots `receive_block`, `initialize_from_storage`, `process_genesis`, `receive_support`. Compare base and branch in the **same checkout path**. `-Z emit-stack-sizes` reports 0 B for some large M0+ frames, so read prologues. The rewind under `initialize_from_storage` (FR3 pass → evidence check) is where the nested exit buffer is most likely to show.

### Out of scope
- The creator order, `A`, `deviation_sum` and the subgroup (unchanged by DEC-337 / DEC-344).
- Evidence production on a live chain (8.5, which needs this story first).
- O-049's canonical late-list length (D4 (b)).
- Registration-price / fee checks (7.3).

### Branch and PR flow
- No worktree. Branch `story-7-7-late-node-hold` off `main` in `moonblokz-info` (exists, create-story), `moonblokz-configuration`, `moonblokz-vote`, `moonblokz-blockchain`. Draft PRs against `main`, never stacked; the KB PR first.

### Previous story intelligence (7.2)
- The engine is per-node preflight + commit. Keep every new effect inside that per-node function so the atomicity argument stays one sentence.
- 7.2's mutation run found an unreachable check in `liveness_target` and removed it. Expect the same for any explicit "a reset node gets no hold credit" check, since the reset already returns 0.
- The suite runs at the registry default `vote_interest` 100 (DEC-343): `F = 10`, `I(1000) = 1100`.
- Review-page convention (KB skill): at-a-glance diagram, the "algorithmic changes nobody decided" panel, algorithm procedures, then worked examples in true numbers.

### References
- `_bmad-output/planning-artifacts/epics.md` — Epic 7 header, Story 7.7.
- `_bmad-output/implementation-artifacts/7-2-incremental-projection-maintenance-creator-crediting.md` — D2 / D3 / D7, the code map, the measurement method.
- `moonblokz-info/moonblokz-decision-register.md` — DEC-136, DEC-177, DEC-184, DEC-185, DEC-195, DEC-210, DEC-211, DEC-238, DEC-242, DEC-257, DEC-258, DEC-262, DEC-279, DEC-280, DEC-282, DEC-284, DEC-320, DEC-337, DEC-338, DEC-339, DEC-342, DEC-344, DEC-345, O-049.
- `moonblokz-info/moonblokz-blockchain-prd.md` — FR27, FR37, FR38; `moonblokz-info/moonblokz-configuration-specification.md` §6 check 20; `moonblokz-info/moonblokz-system-constraints.md` §0.1; risk register AR-021.
- `_bmad-output/implementation-artifacts/deferred-work.md` — 677 (late-list predicates), 877 (per-block timing), the 7.2 "not built from the AC test lists" note (the rewind-level D7 case).

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), create-story and dev-story 2026-11-27.

### Debug Log References

- Footprint before / after, same checkout path: `story-7-7-review.base.footprint.json`, `story-7-7-review.footprint.json` (workspace root, all three schemes).
- Mutation run: `$CLAUDE_JOB_DIR/tmp/mut/run.py` (back up, mutate, `cargo test` without `-q`, restore with a fresh mtime, `cmp`).

### Completion Notes List

- Ultimate context engine analysis completed — comprehensive developer guide created.
- **Task 0 (AC11):** KB PR moonblokz-info #97 — DEC-344..347, O-049 (decided: DEC-347), the restatements (PRD FR6 / FR8 / FR9 / FR27 / FR37 / FR71 + Provenance, FR digest, configuration spec check 20, ADR-015, operating model I-15 / I-46 / I-50 / the accumulated-vote row, algorithm summary, AR-008 / AR-021, glossary) and the built figures (architecture §7.3 / §12.2, system constraints §3.2–§3.4). `operating-model-built-check.py`: 0 findings.
- **AC1 (DEC-344):** `is_late(engine, n, proposer)` = `ranks_above(n, proposer)`; builder and Tier 3 `min(k, late_room)`. The builder needed no other change: it already required `u` on top, so `u` lands first.
- **AC2 (DEC-345):** `check_evidence_room` + `APPROVAL_LATE_ENTRY_SIZE`; boundary test at `r` = 1 / 40 / 50. Builder side — **a substitution, not a boundary chain:** `the_late_list_is_truncated_to_the_room` sets the test seam `PAYLOAD_ROOM` to `approval_fixed_size(3, 2) + 8` on the default-`required_support` chain whose `|A'|` gives `m = 3`, `r_eff = 2`; that room equals check 20's floor formula at `r = 2`, and there the builder lists exactly `u`. The guarantee itself rests on `approval_fixed_size` being monotone in `m` and `n`.
- **AC3 (DEC-347):** Tier 3 `n != r_eff` → `EvidenceSubgroup`; a padded evidence (all three of `m = 3` signing, proposer 2) is refused before its aggregate.
- **AC4 / AC5 (vote crate):** `listed(block, node)` — one definition for the reset, the undo snapshot and both hold moves (the story's and DEC-346's `held_by` is this function; the KB now names it `listed`); `late_held` with `held_after` / `held_before` in `u16` arithmetic (`HoldCountOutOfRange`); credits and the liveness credit read the pre-apply count; a held node's FR72 predicate is not asked. `exit` is the **last** parameter of `apply_block` / `undo_block` (after `liveness`; the story's D2 text listed it second — order only). The undo snapshot precedence is creator → victim / twin → listed.
- **AC6 (DEC-346):** `late_hold_length` / `late_hold_length_of` (`L = min(H, 255)`), `hold_exit_slot` (RAM: ancestry + cached payload type; the pass passes `projection.anchor`), `BlockDerivation.hold_exit`, and one `#[inline(never)]` `run_vote_step` frame (exit read into its own buffer, FR72 `reads_hold`, the engine) that replaced the three copies in `commit_block`, `undo_committed_block` and `vote_step_with` (`VoteRun::{Ran, Unread, Faulted}`). Two behaviour notes: an already-parsed block that fails to re-parse is now `Unread` (local) where the old code skipped the engine silently (unreachable either way); `is_evidence` now classes `VoteEngineError::HoldCountOutOfRange` as local (no block's bytes cause it — an exit for a hold the node never opened), pinned by `a_hold_count_fault_is_not_evidence`.
- **AC7:** `init` (`write_bytes`), `new`, `clear`; Miri `init_` 2/2 (vote), 6/6 (blockchain).
- **AC8 (partly built — recorded in deferred-work):** `a_window_anchored_pass_holds_a_listed_node_past_a_plus_h` (W6, `a = 99`, `e@101` with its deviation at 97 below the segment, node 3 seeded at #102 and held through #104: 1 000 at #105 where no hold gives 3 310). Node-identity note: two nodes' `node_info` differ in seed-source slot indices, so projections are compared with a replica of the same node. **Not built:** a genesis-anchored node holding the same chain (the W6 segment is synthetic, so no genesis history exists for it — the 3 310 is a hand computation of the no-hold path, not a test), and `assert_same_state` on the head extension / pass / switch with an evidence and an exit block (the new tests compare `vote_engine ==`, which covers `late_held`, and `node_info` against a replica).
- **AC9 tests:** vote crate +7 (reset/undo, only evidence opens a hold, held credit/liveness, the exit after its block's credits, overlapping holds, unopened hold refuses atomically, AR-021 residual pinned); blockchain +9 (`late_hold.rs` ×8, `window.rs` ×1). The `H = 4` support-chain fixture (`support_chain_with`, `proposer_chain_h4`) fits a whole hold in the 16-slot test storage. **Not built** (deferred-work): `H = 256` end to end (unit-level `late_hold_length_of` only); `H = 50` (substituted by the `H = 4` chain, the same `L = H < 255` branch); a real chain switch across a hold; the blockchain-level liveness skip; the fact-block case is now in `only_an_evidence_block_opens_a_hold` (code review); the exit read failure per driver (pinned on `run_vote_step` only — with `L = H` the `s − H` liveness read of the same slot fails first, so a driver-level test cannot isolate it); 7.2's D7 rewind case.
- **Fixture change:** `a_second_evidence_of_one_deviation_is_a_held_twin` failed under `bls-min-sig` — its `x8` creator, node 5, is now reset by the evidence (the reset is new), so `x8` was worth 0; the twin branch gets `x8` (node 3 voting node 4) and `x9` (node 4, worth `I(1000)`).
- **AC10:** DEC-342's skip at `d` holds (unchanged reset-wins path); `check_header`, `deviation_sum` and the twin rank untouched; `fact.rs`'s `CreditDrop` unchanged, but its three call sites moved into `run_vote_step`, and 7.2's `liveness_target` became `liveness_candidate` plus a per-node skip (the FR72 predicate is now asked about a credited or candidate node only when it is not held or reset); I-46 complete.
- **Mutation pass:** 17 mutants, 17 killed (V1–V7 vote, B1–B9 blockchain, C1 configuration); B1 (an exit for any block type) first survived as a cost-only mutant and is killed by `the_exit_is_the_evidence_block_l_blocks_back`.
- **AC12 (footprint, `main` → branch, same path):** static RAM +1 000 / +264 / +216 B (the `u8` hold count, aligned), blockchain task pool 96 184 / 74 904 / 61 576 → 97 184 / 75 168 / 61 792 B; node-ELF peaks 29 568 / 45 928 / 57 888 → 29 560 / 45 960 / 57 888 B (−8 / +32 / 0 — the second block buffer around the engine is not on the deepest path; D2's bounded worst case was +2 016 B); Core 0 stack required 36 950 / 57 450 / 72 360 B; margins 20 469 / 21 299 / 19 677 → **19 479 / 20 995 / 19 461 B**; `max_nodes_fit` 1 409 / 444 / 509 → 1 405 / 440 / 501; node flash 133 532 / 199 384 / 201 188 → 133 756 / 199 688 / 201 484 B (+224 / +304 / +296). Probe roots: `receive_block` +32 / +16 / +16, `initialize_from_storage` +24 / +16 / +16, `process_genesis` +24 / +24 / 0, `on_tick` and `receive_support` 0. All gates pass.
- **AC13 gates (per scheme):** blockchain 616/616, clippy 0, Miri `init_` 6/6, dep graph clean; vote 78/78, clippy 0, Miri 2/2; configuration 72 + 1 + config-encoder 32, clippy 0 (both packages); node-runtime 7/7, clippy 0, thumbv6m release build; node-rp2040 release clippy 0 and `footprint.py` exit 0; `cargo fmt --check` clean in every touched repository.
- **Task 9:** `story-7-7-review.html` + `.gen.py` (workspace root; local, not published) — footprint panel, at-a-glance diagram, 10 undecided algorithmic changes (with the create-story corrections), four procedures, three worked examples (the `H = 4` hold, the W6 joiner 1 000 vs 3 310, check 20's floor), AC table, 30 change cards, tests and mutants, checklist. Two figures are derived by the generator, not pinned by a test (nodes 5 and 0's listed values; the per-scheme header/aggregate sizes) — marked on the page.
- **PRs (draft, against `main`):** configuration #14, vote #13, blockchain #48; KB moonblokz-info #97.

### File List

- `moonblokz-configuration/src/lib.rs`, `src/tests.rs`
- `moonblokz-vote/src/lib.rs`
- `moonblokz-blockchain/src/api/{mod,step,switch,proposer,evidence,chain_config}.rs`, `src/api/tests/{mod,fixtures,evidence,proposer,fact,window,late_hold}.rs`
- `moonblokz-info`: decision register, PRD, FR index, configuration specification, ADR-015, operating model, algorithm summary, risk register, glossary, architecture, system constraints (PR #97)
- `_bmad-output`: this story, `sprint-status.yaml`, `planning-artifacts/epics.md` (Story 7.7 note), `implementation-artifacts/deferred-work.md`
- Workspace root: `story-7-7-review.base.footprint.json`, `story-7-7-review.footprint.json`, `story-7-7-review.html`, `story-7-7-review.gen.py`

## Change Log

- 2026-11-27: created (create-story); decisions D1–D2 proposed (D1 recommended (a): hold `u` from `d`).
- 2026-11-27: Project Lead: D1 ratified as (d), `u` as the late list's first entry (DEC-344), reversing the recommendation (the open-run exclusion it was rejected for is unnecessary; only evidence blocks open holds, so the exit needs no per-block read). D3 added and ratified: check 20 reserves `u`'s entry (DEC-345). D4 proposed (Tier 3 refuses a list without `u`; padding gap O-049). D2 restated for evidence-only exits. KB PR #97.
- 2026-11-27: Project Lead: D2 ratified as (a) (DEC-346). D4 restated with corrected numbers (Tier 1 caps `n` at 50: padding shrinks the default list 69 → 29 and empties it only on small-block Schnorr chains); recommendation moved from (a) to (c), exactly `n = r_eff`.
- 2026-11-27: Project Lead: D4 ratified as (c), exactly `n = r_eff` (DEC-347, closes O-049). All decisions settled; dev-story starts with Task 0 (KB PR #97, already open).
- 2026-11-27: dev-story complete; status review. Draft PRs configuration #14, vote #13, blockchain #48; KB #97; margins 19 479 / 20 995 / 19 461 B; 17/17 mutants killed; `HoldCountOutOfRange` classed local (found during dev).
- 2026-11-27: code review — 1 decision (DEC-348, `HoldCountOutOfRange` local), 10 patches applied (fact-block hold test, a non-late id in the late-list test, a comment, KB naming / sketches / storage cell, the Completion Notes' unrecorded test gaps), 2 deferred, 15 dismissed; status done.
