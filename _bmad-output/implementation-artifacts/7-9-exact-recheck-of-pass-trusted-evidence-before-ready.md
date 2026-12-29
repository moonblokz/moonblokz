# Story 7.9: Exact Check of the Vote-Independent Evidence Content in a Window-Anchored FR3 Pass (FR3, FR27, FR71; DEC-177, DEC-259, DEC-262, DEC-396, DEC-397, DEC-398; supersedes DEC-389)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **RATIFIED (Project Lead, 2026-12-01): D1 (a) → DEC-396 (with D3 (a) and the D4 (d) rejection folded in), D2 (a) → DEC-397, D3 (a), D4 (d) — DEC-177 unchanged, AC10 / Task 2b dropped. All decisions settled; dev-story starts with Task 0.** Next free register numbers after Task 0: DEC-398, O-050.
>
> History: D1–D4 recommended at create-story (2026-11-30; D4 added 2026-12-01 at the Project Lead's request). The epic's shape (epics.md Story 7.9, registered as DEC-389) was explicitly "the create-story analysis, not yet ratified". This create-story found that its central premise does not hold (D1, finding F1) and recommends a smaller shape that delivers the story's purpose at the block's own step (finding F2). The story title above follows D1 (a); the sprint key keeps the epic's name.
>
> Register numbers on ratification: D1 → **DEC-396** (supersedes DEC-389's shape, amends DEC-262), D2 → **DEC-397**, D3 → no row of its own (a delivery-plan note in DEC-396), D4 → recommended (d): no row, its rejection joins DEC-396's rejected list (with (a) it would be **DEC-398**, amending DEC-177). Verified 2026-11-30: the register's highest numbers are DEC-395 and O-049. Next free after ratification **DEC-398** (DEC-399 with D4 (a)); next open item **O-050** (none planned).
>
> **Baselines (2026-11-30, `main`, all 7.8 PRs merged, branches deleted):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `e1c581d` | the change (`api/evidence.rs`, `api/fact.rs`, docs) and tests |
> | `moonblokz-info` | `5a31994` | Task 0 KB PR |
> | `moonblokz-vote` | `f03bf82` | read-only (the undo contract F1 rests on) |
> | `moonblokz-node-runtime` | `7d4ce4d` | build gate only |
> | `moonblokz-node-rp2040` | `d9128ba` | footprint run only (an untracked `tools/footprint/__pycache__/` is harmless) |

## Story

As a blockchain-module developer,
I want a window-anchored FR3 pass to check exactly every part of an approval evidence block (and of a round-opening twin fact block) that does not depend on the accumulated votes, as soon as the block's window lies in the segment,
so that a joining or restarting node no longer accepts on trust the most recent, still-switchable evidence blocks — above all their aggregate signature — merely because one node's vote is not yet known to the pass.

## Context

**The problem (epics.md Story 7.9, unchanged).** In a window-anchored pass (segment `[a, top]`, at least `W + H` long, DEC-177) an evidence block at `p` is checked exactly only when `p − W ≥ a`, the roster is known **and** every node's vote and every marked signer's key are seeded at `p − 1` (DEC-262). Otherwise `judge_evidence` returns `Ok(())` at once and the whole content — aggregate included — is trusted (DEC-388 said so explicitly). On a minimal segment (`top = a + W + H − 1`, every restart) the evidence blocks with `p − W ≥ a` lie in the top `H`, where the vote condition practically always fails: one node whose FR50 source lies in `[a, a + H)` is enough. So the most recent, still-switchable (FR58) evidence blocks a joiner or a restarted node accepts are trusted, not checked.

**F1 — the epic's rewind makes only one of the vote verdicts exact.** The epic proposed: at the pass's end, rewind the vote engine from `top` to `p − 1` (`vote_projection` generalized), because "the projection at `top` is complete … a scoped rewind from `top` is then exact down to any `p − 1 ≥ a + H − 1`". That premise fails:
- FR37's resets destroy information: the creator (step 3), a deviation's first-voted node, a fact block's equivocator and every node an evidence block lists are set to 0.
- `VoteEngine::undo_block` (`moonblokz-vote/src/lib.rs`) restores each reset node from a **snapshot the block carries** — header `consumed_votes`, `consumed_votes_from_first_voted_node`, the fact snapshot, the evidence's late values (I-50: "restored from its listed value on undo"). Its contract: "The snapshots must be true … the blockchain verifies them before applying."
- The pass verifies a snapshot only for a node whose vote it knows at that block: `check_header` in a partial projection checks a node's own value "once `is_seeded` holds for it, and the top identity is not checked"; I-43 rule 7 checks the fact snapshot only when `vote_seeded(c)`; the late values are checked only by the full evidence check.
- So a rewind from `top` through the evidence block `e` restores **e's listed nodes from e's own late list**: the at-tip comparison becomes the list against itself, and `B_k`, the order at `p − 1` and the late membership are computed from values the list itself supplied. Through an earlier block whose creator's vote the pass did not know, it restores that node from an unverified header claim.
- Stepping back from a later seed derives a node's value only up to its first reset: interest, credits, the liveness credit and the hold count invert from the state, while a reset maps every earlier value to 0 and the undo inverts it by adopting the block's snapshot — so below a reset the value is the block's claim, not a value derived from the later seed. So the rewind gives an exact `p − 1` value (relative to the node's later seed claim) only to a node unknown at `p − 1` that is **not** reset in `[p, x_n)` (`x_n` its next seed): never to `e`'s listed nodes (`e` resets them), nor to the proposer and `u` (`d` resets them).
- What that buys: an above-proposer node **left off** the list becomes detectable (see D1 (e)). A junk late value, a listed node that is not above the proposer, a junk `supporter_vote_sum` and a wrong `u` still pass, because they rest on the list and on `d`'s snapshots. The epic's test "a junk late list fails the pass" holds only for an omission.
- Example (`W = 6`, `H = 3`, segment `#1..#9`): X's entries at `#3` and `#9`, `d` at `#7`, `e` at `#8` listing X. Back from `#9`, X is 0 after `e` (the reset plus the hold) whatever its value before `e`; that value exists only in `e`'s list. The `#9` entry's 0 is checkable, but that is `#9`'s check, not `e`'s.

**F2 — the vote-independent half needs nothing the pass lacks at the block's own step.** Steps 1–2 and 4 of `judge_evidence` (`A'` at `p − 1`, `m`, `r_eff`, the bitmap's members, the signers' keys, the subgroup seed, the aggregate) read no vote:
- `A'` = creators of `[p − W, p − 1]` minus the proposer and `u` (`d`'s `first_voted_node`, a header field) — headers in the segment when `p − W ≥ a` (`build_active_set_over`, as today's exact path).
- The seed's currency at `p − 1`: DEC-385's recount at the step's tip `e − 1 ≥ a + W` (every balance FR50-seeded there) and DEC-386's walk down to `p − 1` — exactly what the exact path already does (`rank_subgroup` → `circulating_currency_at(tip, parent, false)` → `recount_currency`).
- The signers' keys: FR50 seeds every key in `[e − W, e − 1] ⊂ [a, e − 1]`. The existing key fallback stays as a guard for an FR50-incomplete segment (Story 9.3's content binding).
- A round-opening twin fact block's rule 6 is the same: `fact_subgroup_holds` (A at `P` without `c`, the twin seed) reads no vote once `j` is given; only computing `j` (the opener's rank at `q − 1`) and the normal-form opener's `j = 0` read the order.

DEC-262's single early return gives this half up only for the votes. So the story's purpose is met at the block's own step, with no end-of-pass machinery.

**What the source has today (`main` above).**
- `api/evidence.rs` `judge_evidence`: `trusted_zone = in_pass && !projection.complete`; one early `return Ok(())` when the window condition, the roster or `(0..=last_node).all(vote_seeded_below(n, p, w, projection))` fails; then `d`, `header_votes_at`, members (`fact_members` for a twin run, else `evidence_members`), the `evidence.m() / signer_count` check, the bitmap → `signers`, the key fallback (`trusted_zone && registered_key(s).is_none()` → `Ok`), step 3 inside `vote_projection(d_idx, tip, creator_d, true, …)` (the at-`p − 1` closure: `top_creator() == u` guard, `deviation_sum`, late membership; the at-tip closure: late values), step 4 `verify_evidence_aggregate`.
- `api/evidence.rs` `judge_evidence_step`: skips a block carrying bit 6; dispatches type 4 / type 5.
- `api/fact.rs` `judge_twin_fact` rule 6: `checkable = !trusted_zone || (s − W ≥ anchor && roster_bounded && all vote_seeded_below(n, q, w))`; when checkable: `j` from `ranks_above(n, view.creator())`, the normal-form `j != 0` → `TwinFactKind`, `proof.round() != Some(j)` → `TwinFactSubgroup`, `fact_subgroup_holds(tip, &proof, j, w, required_support, projection)`.
- `api/acquisition.rs` `run_processing_pass`: `clear_signatures_accepted` at entry; per block `derive_block` → `judge_evidence_step` → `commit_block` (which sets bits 5 + 6 via `mark_signatures_accepted`). The engine stands at the block's parent (`e − 1`) during `judge_evidence_step`.
- `api/acquisition.rs` `vote_seeded` (at the pass's current point) and `vote_seeded_below` (at `p − 1`, with DEC-388's clause).
- `api/proposer.rs` `circulating_currency_at` doc: "a trusted-zone check returns before it asks (DEC-262)" — becomes false for the vote-trusted zone.

## Acceptance Criteria

Notation: in a window-anchored pass (`trusted_zone`), the **window condition** is `p − W ≥ a` (a twin fact block: `s − W ≥ a`) together with `roster_bounded`; the **vote condition** is `(0..=last_node).all(vote_seeded_below(n, p, w, projection))` (a twin fact block: at `q`). The **window-trusted zone** fails the window condition; the **vote-trusted zone** meets it and fails the vote condition. Outside a window-anchored pass nothing changes.

**AC1 — Evidence, the split (D1; DEC-396).** In `judge_evidence`:
- The window-trusted zone returns `Ok(())` before `d` is resolved, exactly as today (no read, no verification; `the_window_condition_is_judged_before_d` stays green).
- In the vote-trusted zone the check runs steps 1–2 (`A'`, `m`, `n = r_eff`, the bitmap → signers), the key fallback (unchanged), and step 4 (the aggregate) exactly, with today's verdicts (`EvidenceSubgroup`, `EvidenceAggregate`) and today's local-fault mapping (`StorageRead`). It skips step 3 (`vote_projection`: `u` heads the order, `supporter_vote_sum`, the late membership and order), replaced by AC3's per-node late check.
- Where the vote condition holds (and outside the pass) the check is byte-for-byte today's.
- One code path: the vote condition becomes a `votes_known` boolean computed where the early return is today; step 3 runs under `if votes_known`. No new function, no new state, no new `ProcessingError` / `ValidationReason` variant.

**AC2 — Twin fact rule 6, the split (D1; DEC-396).** In `judge_twin_fact` rule 6 (a round-opening block, `m ≥ 1`):
- The window-trusted zone skips rule 6, as today.
- Where the window condition holds: when the vote condition holds, `j` is computed and the normal-form and `round() == Some(j)` checks run as today; otherwise `j = proof.round()` (`Some` by rule 5) and those two checks are skipped. Either way `fact_subgroup_holds(tip, &proof, j, …)` runs (`TwinFactSubgroup` on a mismatch; a local fault → `StorageRead`).
- Rules 1–5 and 7 unchanged.

**AC3 — Per-node late-list check in the vote-trusted zone (D2; DEC-397).** Where AC1 skips step 3, for each late entry `(id, vote)` (`0..late_count`):
- `id > last_node` → `Invalid { EvidenceLateList }` (the entry names no node; `roster_bounded` holds here);
- else, when `self.vote_seeded(id, projection)` (DEC-177's predicate at the pass's current point, `e − 1`, where the engine stands): `vote_engine.grown(accumulated_vote_of(id))` must equal `vote`, else `EvidenceLateList`; an engine error is a local fault (`StorageRead`), as in the exact path;
- an entry whose node is not vote-seeded at `e − 1` is trusted.

It runs after steps 1–2 and before the aggregate (cheap first), reads nothing, and does not rewind the engine.

**AC4 — Bit 6 and the pass.** No change: the block gets bits 5 + 6 at its commit (DEC-259; its content is final for this node — the vote-independent half checked, the rest trusted as DEC-262 / DEC-396 rule). No pending mark, no end-of-pass scan, no `vote_projection` change, no change to `run_processing_pass` or `promote_candidate_active`.

**AC5 — Docs.**
- `judge_evidence`: the "In a window-anchored FR3 pass …" paragraph states the split (window → whole check; votes → step 3 only, AC3's per-node list check instead).
- `judge_twin_fact` rule 6 comment; `vote_seeded_below` doc (it now gates only the vote-dependent parts).
- `circulating_currency_at`: "a trusted-zone check returns before it asks" → "a window-trusted check returns before it asks; a vote-trusted one asks at its own tip `≥ a + W` (DEC-385, DEC-396)". Same check in `recount_currency`'s doc.
- Cite code by file and function, never by line (DEC-266).

**AC6 — Tests** (`api/tests/evidence.rs`, `api/tests/fact.rs`; helpers `w8_evidence`, `judge_on`, `window_anchored`, `evidence_with`, `counted(&AGGREGATE_VERIFICATIONS)`, `fact_reason`, `fact_round`):
1. **Vote-trusted evidence, unit level** (on `w8_evidence`, a projection with the window condition met and one node not vote-seeded, e.g. `vote_seed_from: 1` as the existing "node #0 not vote-seeded" case):
   - the real evidence → `Ok`, exactly one aggregate verification;
   - a junk aggregate → `EvidenceAggregate`; a junk bitmap and a wrong `m` → `EvidenceSubgroup`;
   - a junk `supporter_vote_sum` → `Ok` (the vote projection trusted; pins DEC-396's residual).
2. **AC3** on the same fixture: a junk late value of a node vote-seeded at the tip → `EvidenceLateList`; a junk late value of a node not vote-seeded there → `Ok` (residual); a listed id above the watermark → `EvidenceLateList`.
3. **The window-trusted zone and the roster** (`p − W = a − 1`; `roster_bounded: false`): a junk aggregate → `Ok` with no aggregate verification. Update `a_window_anchored_pass_checks_its_exact_zone`: its "node #0 not vote-seeded" case now verifies the aggregate; its other two cases stay fully trusted. Say in the Completion Notes which assertions changed and why.
4. **The pointer-based fallback, isolated** (deferred-work, 7.6 code review, owner 7.9): every node vote-seeded by a source in `[vote_seed_from, p)` except one whose seed-source pointer is at or above `p`, with `p − W < vote_seed_from` (DEC-388's clause off). The vote projection is skipped (a junk sum `Ok`), the aggregate is checked (a junk aggregate refused). The w8 fixture cannot isolate it (node #0's source is #0); build a variant whose blocks in `[1, p − 1]` carry a balance entry for every node but the isolated one, or use AC6.6's fixture.
5. **Twin fact rule 6** (`api/tests/fact.rs`, a window-anchored projection with `s − W ≥ a` and a vote unknown at `q − 1`; a chain with `W ≤ s`, e.g. `support_chain_on(.., 8, ..)` extended past #8): the right members under the carried `j` → `Ok`; members of another round → `TwinFactSubgroup`; a wrong `j` with members recomputed for that `j` → `Ok` (residual pinned). With the vote condition met, `the_round_seed_is_bound_to_the_openers_rank`'s verdicts are unchanged.
6. **End to end (pass level).** A window-anchored segment of exactly `W + H` blocks past genesis (anchor `a ≥ 1`) with a deviation `d` at `p ∈ [a + W, a + W + H − 2]` and its evidence `e` in the top `H`, where some node's vote is unknown at `p − 1`. Admitted to a fresh node and driven through `drive_dominant_chain_acquisition` (or `initialize_from_storage` for a restart):
   - the real `e` → Ready, `e` carries bits 5 + 6, one aggregate verification in the pass, and every projection equals the genesis-anchored founder's at the top (`assert_same_state` / `assert_same_nodes`);
   - `e` with a junk aggregate (re-signed by its creator) → the pass fails with `Invalid { block_idx: e }`, FR5 deletes `e` (and its descendants), the node does not enter Ready on that segment.

   Build it on the existing multi-node helpers (`support_chain_on` / `support_chain_with` with `W = 6`, `H = 3`, extended with the W6 replay helpers `w6_balance_block` / `w6_config_anchor_block` as `currency.rs` does). If it proves infeasible within the test storage, stop and report to the Project Lead with what blocks it; do not silently replace it by a unit test.
7. **Local faults stay local:** a failed read while `A'` is built in the vote-trusted zone → `Err(None)` from `judge_on` (no `Invalid`, no aggregate verification). `a_window_read_fault_in_the_pass_is_local` pins this for a genesis-anchored pass projection on `replay_evidence` / `failing_observer`; add the vote-trusted variant (`complete: false`, the window condition met, one vote unknown) beside it.
8. **Unchanged:** every genesis-anchored and Ready evidence / fact test, `evidence_verdicts_are_replay_deterministic`, `twin_resolution_is_replay_deterministic`, the exact-zone cases.
9. **Mutation pass** over: the window gate vs the vote gate (swap, drop either), `votes_known` around step 3, AC3's `vote_seeded(id)` predicate, its `id > last_node` bound, rule 6's choice of `j` (carried vs computed) and the skipped rank checks. Memory: back up, byte-compare, restore with a fresh mtime; parse `cargo test` without `-q`; never trust a killed run. Log → `story-7-9-review.mutation.log`.

**AC7 — Measurements** (`footprint.py --scheme S --json`, `main` vs branch, same checkout path; memory: footprint same-path compare):
- static RAM unchanged per scheme (no field);
- flash delta per scheme (expected a few dozen bytes);
- node peaks: the pass already reaches `evidence_members` / `verify_evidence_aggregate` in its exact zone, so expected unchanged; record `judge_evidence`'s frame (read from the prologue on thumbv6m, memory: stack-frame method).

If a scheme fails the gate: stop and report. Results in the Completion Notes and `story-7-9-review.footprint.json`.

**AC8 — Gates.** Per scheme S ∈ {`schnorr`, `bls-min-sig`, `bls-min-pk`}, under `bash -c` (memory: zsh word splitting):
- `moonblokz-blockchain`: `cargo test --lib --no-default-features --features S,block-size-2016`; `cargo clippy --all-targets` (same features) `-- -D warnings`; `cargo +nightly miri test init_` from inside the repo (no `RUSTFLAGS`);
- `moonblokz-node-runtime`: tests and the `thumbv6m-none-eabi` release build;
- `moonblokz-node-rp2040`: release build, clippy, `footprint.py --scheme S` exit 0;
- `cargo fmt --check` in every touched repository.

Log → `story-7-9-review.gates.log`.

**AC10 — A reset fixes a vote (D4 (a); DEC-398). Applies only if D4 (a) is ratified; under the recommended D4 (d) AC10 and Task 2b drop out.** In a window-anchored pass a node's accumulated vote counts as known from the first block at or after `a + H` (`vote_seed_from`) that resets it — as a block's creator, a deviation's first-voted node, a twin fact block's equivocator, or a node an evidence block lists — as well as by DEC-177's seed.
- **The mark.** A pass-local `[bool; MAX_NODES]` on `run_processing_pass`'s frame (genesis-anchored passes and Ready carry none). A node is marked **after** the block's successful commit, so none of that block's own checks sees it; ids `≥ MAX_NODES` or above the watermark are skipped. The resetting nodes come from the block's bytes, the same set the vote crate's `apply_block` resets: the creator, `first_voted_node` when it differs, `TwinFactView::creator()`, the late entries. No vote-crate change.
- **The carrier.** It reaches the predicates through `Projection`, e.g. `vote_fixed: Option<&'a mut [bool]>` (`None` in `Projection::COMPLETE`), so no const generic enters `Projection`. A different carrier needs a reason in the Completion Notes; never a `Blockchain` field and never a spare bit of `seed_source_idx` (its FR50 meaning; Story 9.3 replaces it).
- **The predicates.**
  - `vote_seeded` (the pass's current point) gains `|| fixed(node)`. This reaches its three callers: `check_header`'s closure in `derive_block`, the balance entry's `vote_known` (a fixed node's entry is compared, not re-seeded), and twin rule 7.
  - The vote condition at `p − 1` (AC1) counts a fixed node as known **unless it is `creator_d` or `u`**: `d` and the run's replays reset exactly those two inside `[p, e − 1]`, so their mark may postdate `p − 1`. They keep DEC-262 / DEC-388's seed-based test. (Every other reset inside a run is impossible: a run holds only `creator_d`'s normal-form replays.)
  - Twin rule 6 at `q` (state `q − 1`, the current point): `vote_seeded_below(n, q, ..) || fixed(n)`. A fact block opens no run, so every mark predates `q`.
  - AC3's per-node late check uses `vote_seeded`, so it covers fixed nodes, `creator_d` and `u` included: at `e − 1` their values are exact, because `d` reset them at `p ≥ a + H`.
- **Exactness argument** (put it in the doc of the marking site):
  - After a reset the node's value is 0 whatever came before.
  - Every later step at `s > y ≥ a + H` is exact: interest is a function of the value; step-(2) credits come from the block's content; the liveness credit's target, the creator of `s − H ≥ a`, lies in the segment, and below `a + H` the pass applies no liveness credit (`liveness_candidate`); the FR72 drop reads fact blocks in `[s − H, s − 1]`; hold counts are exact from `a + L ≤ a + H` (`hold_exit_slot` from the anchor).
  - "Known" means, as for a seed, exact relative to the segment's own data. A reset applied from a trusted, junk block fixes the node at that block's 0, as a junk seed fixes it at its claim: DEC-396's residual, not a new one.
- **Tests** (`api/tests/acquisition.rs` or `evidence.rs`, on AC6.6's fixture where possible):
  1. A node with no seed at or after `a + H` before `p`, which creates a block at `y ∈ [a + H, p)`, counts as known at `p − 1`. With every other node known, the evidence's vote projection runs exactly: a junk sum gives `EvidenceVoteSum`, where without the creation it is trusted.
  2. The same node's later block with a junk `consumed_votes` is refused by `check_header` (`Invalid` at that block); its later balance entry with a junk `vote_count` gives `BalanceSnapshotMismatch` (the `#9` case of F1's example).
  3. A reset at `a + H − 1` fixes nothing.
  4. `creator_d` / `u` fixed only by `d` do not count as known at `p − 1` (a junk sum stays trusted), while `u`'s late value is checked at `e − 1` (AC3).
  5. A block's own checks never see its own reset mark (an evidence block listing a not-yet-known node: AC3 trusts that entry).
  6. Every path-equivalence test (pass vs head extension, restart vs fresh, `assert_same_state`) stays green: the mark changes checks only, never derived state.
  7. Mutation targets: the `vote_seed_from` bound of the mark, the after-commit ordering, each resetting role (creator, first-voted, equivocator, listed), the `creator_d` / `u` exclusion, the `|| fixed` in each predicate.
- **Measurement:** `run_processing_pass`'s frame grows by `MAX_NODES` B (1 000 / 258 / 211). Record the node peaks per scheme (AC7). If a gate fails, stop and report.

**AC9 — Knowledge base.** The Task 0 PR holds the ratified rows (DEC-396, DEC-397, DEC-398), every *KB divergence* below, and the operating-model rows in *Knowledge-base scope*, marked built at completion. After setting the story `done`, `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` reports no finding naming 7.9.

## Decisions

**§0.1 (DEC-139) checks:**
- **Ratified principles touched:**
  - DEC-262: "FR3 checks every FR6 invariant where it is checkable" (its rejected "trusting every evidence block") — D1 and D2 apply it per part instead of per block.
  - DEC-259: bit 6 is "final for this node", set at commit including trusted acceptance — unchanged (AC4).
  - DEC-177 / DEC-388: the vote-seeding predicates — reused, not changed.
  - DEC-385 / DEC-386: the stateless recount at `x ≥ a + W` and the walk — reused at the step's own tip.
  - DEC-238 / DEC-258: the scoped rewind and its restore — not touched (the epic's generalization is dropped).
  - DEC-389: the epic's shape — superseded by D1.
  - Vote crate undo contract ("the snapshots must be true"), I-50 — the reason F1 holds.
- **Incremental mechanism kept:** none replaced; no recomputation added beyond what the exact path already runs.
- **Event-time information before new state:** the step itself knows everything both halves need; no pending mark, no stored state (the Project Lead excluded any snapshot, DEC-389).

**D1 — The shape: split DEC-262's condition at the block's own step, or re-check at the pass's end? (RECOMMENDED: (a) → DEC-396.)**
- **(a, recommended)** Split at the step (AC1, AC2).
  - The window condition and the roster gate the whole check, as today. The vote condition gates only the vote-dependent parts: step 3 of the evidence check; rule 6's rank `j` and the normal-form opener check.
  - The vote-independent rest — `A'`, `m`, `r_eff`, members, keys, the seed's currency, the aggregate; the twin round's subgroup under its carried `j` — runs exactly where the window lies in the segment (F2).
  - Outcome on a failure: the pass's `Invalid { block_idx }` and the existing FR5 recovery, the verdict a Ready node gives; a local fault stays local.
  - Cost, where today the block costs nothing: per block at most `W` header reads for `A'`, DEC-385's recount (blocks with a set bit within `W`), DEC-386's walk (≤ `H` blocks, two reads each) and one aggregate verification (DEC-259 puts an evidence intake's verification at 13–52 s on the node). Bound: runs do not overlap and each holds at least `d` and `e`, so at most `⌊H/2⌋` evidence blocks lie in `[a + W, a + W + H)` (25 at `H = 50`); a genesis-anchored pass and the exact zone of a longer segment already pay this per evidence block. Every restart pays it for the evidence in its top `H`: an Epic 12 timing item.
  - Residual (written into DEC-396): in the vote-trusted zone a wrong `supporter_vote_sum`, `u` or late membership behind a valid aggregate is accepted, and a round-opening fact block's wrong `j` with members recomputed for that `j`. It takes a real proposer that gathered genuine supports and published a wrong block only to joining or restarting nodes; Ready nodes refuse it. Its effect on such a node: the claimed FR21 value (clamped, DEC-264) and the late resets / holds of a junk list (D2 narrows the latter).
  - Code: one boolean and a conditional around step 3; rule 6 takes `j` from the proof when the votes are unknown.
- **(b, rejected)** The epic's shape (DEC-389): at the pass's end, rewind from `top` to each pending block's `p − 1`, bit 6 left unset as the pending mark.
  - Of its vote verdicts only the omission of a non-reset above-proposer node becomes exact (F1, option (e)); a junk late value, an extra listed node, a junk sum and a wrong `u` pass it.
  - Its vote-independent part is (a)'s, deferred for nothing.
  - Its cost: `vote_projection` generalized to an engine standing above the tip (a second restore path, now inside the pass), a `BlockEntry` scan, a pending-mark meaning for bit 6, and about `2H` vote steps per candidate on top of (a)'s cost.
- **(c, rejected)** (b) limited to the aggregate: the same verdicts as (a), with the pending mark and the end-of-pass scan added for nothing (F2).
- **(d, rejected)** Keep DEC-262 unchanged: the most recent, still-switchable evidence of every restart stays wholly trusted, aggregate included, although every input of its aggregate check is in hand.
- **(e, considered, not recommended)** (a) plus an end-of-pass omission check.
  - How: rewind from `top` (the epic's generalized `vote_projection`). For every node unknown at `p − 1`, not on `e`'s list and not reset in `[p, x_n)`, require that it does not rank above the proposer at `p − 1`.
  - It catches: an above-proposer node left off the list, which would escape its reset and its hold.
  - It does not catch: a junk listed value, an extra listed node (the attacker resets more nodes instead), the sum, `u`. "Above the proposer" also compares against the proposer's value from `d`'s `consumed_votes` snapshot.
  - Cost: the epic's machinery — the generalized rewind with a restore inside the pass, the pending mark or a re-run over every vote-trusted block, about `2H` vote steps per candidate — plus a per-node "reset in `[p, x_n)`" determination (≤ `H` reads).
  - Not recommended: it covers one direction of one of the three vote claims, while the attacker keeps the other direction free, at the price of the full machinery.

**D2 — The late list where the votes are unknown (RECOMMENDED: (a) → DEC-397).** A late value is the snapshot the engine's undo restores the listed node from (I-50, the vote crate's undo contract). Accepted on trust, a junk value corrupts every later undo of the block on this node — a switch walk below `e` while `e` is still within FR58's bound.
- **(a, recommended)** Check each entry the pass can (AC3): an id beyond the watermark, and the value of every node whose vote the pass knows at `e − 1`, where the engine already stands.
  - This is the per-node rule the pass already applies to every other reset snapshot: `check_header` for `consumed_votes`, I-43 rule 7 for the fact snapshot.
  - No read, no rewind; a loop over `late_count` entries.
  - Residual: a node the pass does not know at `e − 1` (its only seed at or after `a + H` lies above `e`), and the list's membership (it needs every vote at `p − 1`).
- **(b, rejected)** Trust the whole list in the vote-trusted zone: leaves an exactly checkable snapshot unchecked, unlike every other reset snapshot the pass meets.

**D4 — A reset fixes a node's vote (added 2026-12-01 at the Project Lead's request; RECOMMENDED: (d), DEC-177 unchanged — revised the same day after the Project Lead's review; (a) would be DEC-398).** DEC-177 makes a node's vote known only from a seed (a balance entry at or after `a + H`, or a registration in the segment). But an FR37 reset at `y ≥ a + H` also fixes it: after the reset the value is 0 whatever came before, and every later step is exact (AC10's argument). The pass ignores this today.
- **(a, rejected)** Count a node as known from its first reset at or after `a + H` (AC10). Exact, but it guarantees nothing: the worst case (a node never reset, with its seed at `top`) is unchanged, so no evidence position of a minimal segment gains a guaranteed full vote check, and DEC-388's `p − 1 ≥ a + W + H − 1` stays the only bound. Its one deterministic gain is `u`'s late value at `e − 1`, a single entry. For that and a probabilistic gain it widens the predicate that gates every vote-dependent check of the pass, at `MAX_NODES` B of stack, a new `Projection` carrier and the `creator_d` / `u` exception. Its details:
  - The `vote_seeded` callers then check more: the creator's `consumed_votes` (`check_header`), the later balance entries of a fixed node (compared instead of re-seeded), the fact snapshot (rule 7), and AC3's late values (`creator_d` and `u` always, since `d` resets them at `p ≥ a + H`).
  - The vote condition at `p − 1` holds more often, so the full vote projection (sum, membership, `u`) runs. It holds when every node whose seed lies in `[p, top]` created a block, or was penalized, in `[a + H, p)` — at least `W − H` blocks.
  - Where it pays: a network whose nodes mostly create inside a window (`N` well below `W`), where nearly every restart's evidence becomes fully exact. A large network (`N > W`) always has nodes that create nothing in the window, so there the gain is partial (AC3's values, the header snapshots).
  - The worst case is unchanged: a node that is never reset and whose seed lies at the top (see *Worst case* in Dev Notes).
  - Cost: `MAX_NODES` B of pass-local stack (1 000 / 258 / 211), a mark loop per committed block, and an `Option` field in `Projection`; no persistent RAM, no read.
  - Risk: it widens a predicate that gates every vote-dependent check of the pass. A hole in the exactness argument would reject an honest chain, so the argument is written at the marking site and AC10's tests pin each role.
  - §0.1: event-time information — the reset set is in the block's bytes at its commit; the only new state is the pass-local array, because no existing per-node field may carry it (`seed_source_idx` has FR50 meaning; the vote engine's `late_held` uses its full `u8`).
- **(b, rejected)** Creator resets only: the same array and the same argument, with less coverage (the victim, equivocator and listed roles are as cheap to read from the block).
- **(c, rejected)** Find each node's resets at check time by reading headers back to `a + H`: up to `W` reads per check per node class, where the mark costs no read.
- **(d, recommended)** Leave DEC-177 as is.
  - Reasoning: what remains trusted after D1 is narrow — a real proposer with genuine supports publishing a wrong sum or list only to joining or restarting nodes, which Ready nodes refuse.
  - A guarantee-free, consensus-adjacent widening is not worth it against that residual (DEC-139: no unbounded "often" argument).
  - D2 stays: it adds no state and no read, follows the per-node snapshot rule the pass already applies, and its watermark bound is deterministic.
  - Cost of (d): a node the pass could know after a reset stays "unknown" until its seed or the Ready entry. From then on Ready checks everything exactly.

**D3 — Position relative to Story 8.5 (the epic leaves it to the Project Lead) (RECOMMENDED: (a), a note in DEC-396).**
- **(a, recommended)** Now, closing Epic 7, before Epic 8. D1 touches only the pass's check, which 8.5 does not change; the tests build evidence with the existing builder (`build_evidence_block`) and `aggregate_by`, as 6.7's do. 7.6 is merged, so its recount and walk are in place.
- **(b, rejected)** After 8.5: no dependency to wait for; the Epic 7 retrospective would wait instead.

## Tasks / Subtasks

- [x] **Task 0 — KB PR** (AC9). Branch `story-7-9-vote-independent-evidence-check` in `moonblokz-info`, draft PR against `main`.
  - Register the ratified decisions (draft rows below); mark DEC-389 *superseded by DEC-396* and DEC-262 *amended by DEC-396*.
  - Fix every *KB divergence* below.
  - PRD Provenance bullet: "2026-11-30 decisions (Story 7.9 create-story, DEC-396, DEC-397)".
  - `epics.md` Story 7.9: archive first (`_bmad-output/archive/epics-pre-7-9-dev-<date>.md`), then replace "The shape (create-story analysis)" with the ratified one, keeping the original as a struck "superseded (DEC-396)" note.
- [x] **Task 1 — Evidence** (AC1, AC3, AC5). Branch of the same name in `moonblokz-blockchain`, off `main`.
  - [x] 1.1 `judge_evidence`: the early return keeps the window / roster part; `votes_known` gates step 3.
  - [x] 1.2 AC3's per-node late check in the `!votes_known` branch, before the aggregate.
  - [x] 1.3 Docs (`judge_evidence`, `vote_seeded_below`, `circulating_currency_at`, `recount_currency`).
- [x] **Task 2 — Twin fact rule 6** (AC2, AC5) in `judge_twin_fact`.
- [x] ~~**Task 2b — The reset mark**~~ — not applicable: D4 (d) ratified, DEC-177 unchanged. (AC10; only if D4 (a) is ratified): the array and its carrier, the after-commit marking in `run_processing_pass`, the predicates at the five call sites (`derive_block` ×2, `judge_twin_fact` ×2, `judge_evidence`), the exactness argument in the doc; AC10's tests.
- [x] **Task 3 — Tests** (AC6 1–8). Existing tests stay green; name every changed assertion and why in the Completion Notes. Resolve the 7.6 deferred item (deferred-work.md, "The pointer-based trusted fallback …") with AC6.4.
- [x] **Task 4 — Mutation pass** (AC6.9).
- [x] **Task 5 — Measurements** (AC7): `main` first, then the branch, same path.
- [x] **Task 6 — Gates and PRs** (AC8): draft PRs against `main`, never stacked (memory): blockchain, KB.
  - Built statuses in the Task 0 PR (*Knowledge-base scope*); deferred-work: the 7.6 item resolved, the timing item added to the Epic 12 radio story's list.
  - Review page `story-7-9-review.html` (memory: overview diagram first):
    - an at-a-glance diagram of a minimal segment `[a, a + W + H − 1]` with the three zones (window-trusted, vote-trusted, exact) and which parts of the check run in each, before and after;
    - the "algorithmic changes nobody decided" panel;
    - the split check's procedure (evidence and twin rule 6);
    - worked examples: an honest evidence in the vote-trusted zone (what is read, what is verified); a junk aggregate there (FR5); a junk late value of a known and of an unknown node; F1's rewind through `e` shown on numbers (why the end-of-pass re-check would accept a junk list).
  - Status → review.

### Review Findings

Code review 2026-12-01: three layers (Blind Hunter, diff only; Edge Case Hunter, diff + read access; Acceptance Auditor, diff + story + KB), all completed. 1 decision-needed, 16 patch, 1 defer, 3 dismissed. RD1 (a) → DEC-398 and all 16 patches applied 2026-12-01 ("mehet minden egyben"). P7 uses `d` itself as the in-run seed event: node 2's pointer at `p` makes it unknown at `p − 1` and known at the tip, the same distinction a replay between `d` and `e` would make. RD1 (e) (the structure before the key fallback) is pinned by code order only: no fixture can unseed a signer's key without breaking FR50.

- [x] [Review][Decision] RD1 — RESOLVED (a) → DEC-398 (Project Lead, 2026-12-01): all of (a)–(g) built. Was: Vote-independent structure of the late list and the twin round is left unchecked in the vote-trusted zone — In the `else` branch only the watermark bound and known values are checked; the twin branch takes the carried `j` unbounded. Checkable without any vote (the exact path enforces each implicitly): (a) the proposer `creator_d` is never listed; (b) listed ids are distinct; (c) for a deviation run (not a twin run) the list is non-empty and its first entry is `u` (DEC-344; config check 20 guarantees room); (d) `late_count ≤ late_room(room, m, n)`; (e) these run before the key fallback (they need no key; today an unseeded signer skips even the watermark bound); twin rule 6: (f) a normal-form opener carries `j = 0` and a retry `j ≥ 1`; (g) `j ≤ last_node` (today `j` up to `u32::MAX` lets an opener grind ~2³² round seeds instead of ≤ N). Duplicates or a self-listing corrupt the undo of `e` like a junk value (DEC-397's own reasoning). Sources: blind 1–4, edge 1–3, 7–8. [src/api/evidence.rs `judge_evidence`; src/api/fact.rs `judge_twin_fact`]
- [x] [Review][Patch] P1 — `judge_twin_fact` doc still states the pre-DEC-396 rule-6 condition ("with the roster and every vote known … elsewhere it is trusted"; item 6 "j computed here") [src/api/fact.rs `judge_twin_fact`]
- [x] [Review][Patch] P2 — `judge_evidence` doc: "a signer without a seeded key still leaves the content trusted" overstates it (steps 1–2 and DEC-397 already ran; only the aggregate and the vote part stay unchecked); rewrap the two over-long doc lines [src/api/evidence.rs `judge_evidence`; src/api/window.rs `recount_currency`]
- [x] [Review][Patch] P3 — KB DEC-386 still says "`2H` for Story 7.9's re-check" (the superseded DEC-389 shape) [moonblokz-info decision register DEC-386]
- [x] [Review][Patch] P4 — KB I-15, I-43, FR digest FR3, ADR-015 and DEC-396 omit the roster gate and/or the unseeded-key fallback that the code (and PRD FR3) keep [moonblokz-info]
- [x] [Review][Patch] P5 — KB operating model §7.1 row 5: "(7.9, DEC-396, DEC-397)" is outside a `built (…)` span, so the built-check flags 7.9 as an open owner once done [moonblokz-info operating model §7.1]
- [x] [Review][Patch] P6 — `epics.md` 7.9 still opens with "not yet ratified" and states F1's disproved premise ("a scoped rewind from `top` is then exact") unmarked; the story title cites DEC-389, not DEC-396 / DEC-397 [epics.md, story file]
- [x] [Review][Patch] P7 — No fixture has a block between `d` and `e`: DEC-397's "known at the tip" (vs `p − 1`) is untested; add a run replay listing a node between `d` and `e` [src/api/tests/evidence.rs]
- [x] [Review][Patch] P8 — Watermark boundary not pinned: only id 99 is tried; add `last_node + 1` [src/api/tests/evidence.rs]
- [x] [Review][Patch] P9 — Test docs present synthetic projections as real (`vote_seed_from` 8 / 1 vs `a + H` 9 / 4; "DEC-388's bound" mislabels `vote_seed_from`); `..._late_values_it_knows` lacks the vote-unknown precondition [src/api/tests/evidence.rs]
- [x] [Review][Patch] P10 — Restart tests: the junk one ignores the `initialize_from_storage` outcome; neither says what shows the zone was vote-trusted (mutant M5, the pre-7.9 early return, fails both) [src/api/tests/evidence.rs]
- [x] [Review][Patch] P11 — `off_subgroup` (a bitmap bit at rank ≥ m) is Tier 1's structural rule, labelled as subgroup membership [src/api/tests/evidence.rs]
- [x] [Review][Patch] P12 — Read-fault test: name which read fails (the `A'` window walk reads #3 first) and assert the zone precondition on the observer [src/api/tests/evidence.rs]
- [x] [Review][Patch] P13 — AC6.3: the window-trusted / roster-unknown cases use a junk sum, not the junk aggregate the AC names [src/api/tests/evidence.rs `a_window_anchored_pass_checks_its_exact_zone`]
- [x] [Review][Patch] P14 — AC6.5: "members of another round → TwinFactSubgroup" untested (only a non-member is) [src/api/tests/fact.rs]
- [x] [Review][Patch] P15 — AC6.9 mutants missing: window / vote gate swap, fact `votes_known` forced false, the normal-form `j != 0` check dropped (plus RD1's points) [mutation]
- [x] [Review][Patch] P16 — Completion Notes: say why W8 not W6 (H = 3 puts `a2`'s registrations on clean slot #2), why projections and not `assert_same_state` are compared (block tables differ in slots / bits), and what makes the flash +164..180 B and the bls-min-sig +24 B frame [story file]
- [x] [Review][Defer] An FR50-incomplete segment (a node never seeded) makes the vote-trusted zone's currency recount omit a balance, so the subgroup check can misjudge and FR5 delete an honest `e` — the segment is invalid anyway (DEC-393: no code branch for invalid chains); Story 9.3's FR50 content binding refuses the omitting replay. 7.9 widens the exposure from the exact zone to the vote-trusted one. [src/api/evidence.rs `judge_evidence`] — deferred to 9.3

Dismissed (3): the shared aggregate counter (it is `thread_local`, so parallel tests cannot interfere); `StorageRead` for an unreadable late entry or a `grown` refusal (unreachable — Tier 1 frames the list, growth is capped — and it mirrors the exact path's at-tip closure); a junk `u` steering `A'` (a deviation's first-voted node is range-checked in `derive_block` and differs from the creator by definition; which node heads the order is DEC-396's stated residual).

## Dev Notes

### Draft register rows (Task 0, after ratification)

| DEC-396 | 2026-11-30 | 7.9 D1 (a): in a window-anchored FR3 pass DEC-262's condition is split. The window condition (`p − W ≥ a`; a twin fact block: `s − W ≥ a`) and the known roster gate the whole check, as before. The vote condition (every node's vote seeded at `p − 1`, DEC-388) gates only the vote-dependent parts — that `u` heads the order, `supporter_vote_sum` against `B_k − cv(d)`, the late list (DEC-397 checks its entries per node), and for a round-opening twin fact block the opener's rank `j` and the normal-form opener's `j = 0`. Where it fails, the vote-independent rest still runs exactly at the block's own step: `A'` at `p − 1` from the segment, `m`, `r_eff`, the bitmap's members, the signers' keys, the seed's currency at `p − 1` (DEC-385's recount at the step's tip `≥ a + W`, DEC-386's walk) and the aggregate; a twin round's carried subgroup recomputed under its carried `j`. A failure is the pass's `Invalid` (FR5); bit 6 is set at commit as before (DEC-259). Reasoning: every input of the vote-independent half is exact at the block's own position once its window lies in the segment, so DEC-262's single early return gave up the aggregate only for the votes; and the votes cannot be made exact later: FR37 resets destroy the reset node's value, and the vote engine's undo restores it from block-carried snapshots (header `consumed_votes`, the victim's snapshot, a fact snapshot, an evidence block's late values, I-50) that the pass verified only for nodes whose vote it knew at that block, so a rewind from the segment's top through the evidence block restores its listed nodes from its own list; stepping back from a later seed is exact only up to the node's first reset, which leaves just the omission of a non-reset above-proposer node checkable that way. Supersedes DEC-389's shape. Runs before Epic 8 (independent of Story 8.5). Cost: at most `⌊H/2⌋` evidence blocks lie in `[a + W, a + W + H)`, each `≤ W` reads for `A'`, the recount and walk, and one aggregate verification. Residual: in that zone, with a vote unknown at `p − 1`, a wrong `supporter_vote_sum`, `u` or late membership behind a valid aggregate, and a fact block's wrong `j` with members recomputed for it, are accepted (a real proposer publishing a wrong block only to joining or restarting nodes; Ready nodes refuse it). Rejected: DEC-389's end-of-pass rewind from the top with bit 6 left unset as a pending mark (of its vote verdicts it makes exact only the omission of a non-reset above-proposer node — a junk value, an extra listed node and the sum still pass — at the cost of a generalized rewind with a second restore path inside the pass, a scan and a pending mark); the same re-check limited to the aggregate (checkable at the step; deferring adds the mark and the scan for nothing); DEC-262 unchanged (the most recent, still-switchable evidence of every restart stays wholly trusted); counting a node's vote known from its first FR37 reset at or after `a + H` (7.9 D4, an extension of DEC-177: exact, but the worst case — a node never reset, with its seed at the segment's top — is unchanged, so no evidence position of a minimal segment gains a guaranteed vote check, for `MAX_NODES` B of pass stack and a widened predicate over every vote-dependent check of the pass). | FR3, FR27, FR71; DEC-177, DEC-259, DEC-262, DEC-385, DEC-386, DEC-388, DEC-389 | PRD FR3; ADR-015; operating model I-15, I-43, §7.1; story 7.9 D1, D3 | in force · 7.9 |

| DEC-397 | 2026-11-30 | 7.9 D2 (a): where DEC-396 leaves an evidence block's vote projection trusted, the pass still checks each late-list entry it can: an id above the watermark names no node, and the listed value of a node whose vote the pass knows at `e − 1` (DEC-177's predicate, where the engine stands) must equal its vote after the evidence's interest step — the per-node rule `check_header` applies to `consumed_votes` and I-43 rule 7 to a fact snapshot. Reasoning: a late value is the snapshot the engine's undo restores the node from (I-50); a junk one accepted on trust corrupts every later undo of the block on this node. No read, no rewind. Residual: the value of a node the pass does not know at `e − 1`, and the list's membership. Rejected: trusting the whole list (an exactly checkable snapshot left unchecked, unlike every other reset snapshot). | FR27, FR37; DEC-177, DEC-337, DEC-344, DEC-396; I-50 | operating model I-50; story 7.9 D2 | in force · 7.9 |

Only if D4 (a) is ratified (the recommendation is (d)):

| DEC-398 | 2026-12-01 | 7.9 D4 (a): in a window-anchored FR3 pass a node's accumulated vote is also known from the first block at or after `a + H` that resets it under FR37 — as its creator, a deviation's first-voted node, a twin fact block's equivocator, or a node an evidence block lists — not only from a DEC-177 seed. The mark is pass-local (one flag per node on the pass's stack), set after the block's commit so none of its own checks sees it. At an evidence block's `p − 1` it does not count for the run's creator and `u`, which `d` and the replays reset inside the run. Reasoning: after a reset the value is 0 whatever came before, and every later step at `s ≥ a + H` is exact — interest, content credits, the liveness credit (its target `s − H` in the segment), the FR72 drop and the hold counts (from `a + L ≤ a + H`) — so the pass knows the node exactly and can check its header snapshots, its later balance entries, a fact snapshot and its late value. It does not change the worst case (a node never reset, with its seed at the segment's top). Rejected: creator resets only (less coverage at the same cost); finding resets by reading headers at each check (up to `W` reads where the mark reads nothing); DEC-177 unchanged (a node the pass knows stays unchecked). | FR3, FR37, FR72; DEC-177, DEC-178, DEC-279, DEC-337, DEC-396 | PRD FR3; operating model §7.1; story 7.9 D4 | in force · 7.9 |

### Worst case: when a minimal segment becomes fully known (answer to the Project Lead, 2026-12-01)

Segment `[a, top]`, `top = a + W + H − 1`, not Ready, one forward pass. "Known after `x`" means exact for the checks of block `x + 1`. FR50: a node's balance entries are at most `W` apart, because the block at `y + W` drops the seed source `y` and owes its replay. With replays only, they are exactly `W` apart, so each node has one fixed position class mod `W`.

| State | Known from (worst case) | Why |
|---|---|---|
| roster bound (`max_known_node_id`) | `a` | the earliest balance block's `max_node_id`, read before the walk |
| run state (FR27 runs) | `a + H`, or a deviation / evidence block earlier | a run is at most `H` long (DEC-261) |
| liveness credit, FR72 drop | `a + H` | their sources lie `H` back (DEC-177, DEC-279) |
| late-node hold counts | `a + L`, `L = min(H, 255)` | evidence blocks `L` back |
| balance and key of every node | after `a + W − 1` | every node's first entry in the segment lies in `[a, a + W − 1]` |
| FR48 binding, UTXO references, `A'`, the currency recount | `a + W` | the dropped block, the referenced blocks and the window lie in the segment |
| vote of node `n` | after `σ_n`, its one entry in `[a + H, top]` (D4: or its first reset there, `ρ_n`, if earlier) | DEC-177; DEC-398 |
| **every vote** | **after `top`** | a node whose last entry below `a + H` is at `a + H − 1` gets its next one at `a + H − 1 + W = top`; if it never creates and is never penalized, D4 does not help |

Consequences:
- **The projection is complete only after the top block.** `[a + H, top]` is exactly one window, so FR50 gives every node an entry there: that is the Ready entry, and the epic's "complete at `top`".
- **An evidence block's full vote check needs every vote at `p − 1 ≤ top − 1`.** In the worst case no evidence block of a minimal segment gets it, with or without D4. DEC-388's static bound `p ≥ a + W + H` lies just outside the segment.
- **Typically,** with replays only, node `n` is known from `σ_n`, so the known fraction rises from 0 after `a + H − 1` to all after `top`. An evidence block at `p` gets the full check iff no node's `σ_n` lies in `[p, top]`, a stretch of at most `H` positions (with D4: or every such node created a block or was penalized in `[a + H, p)`). With many seed groups (registrations spread over time) some group almost always lies there; with few groups, or with D4 in a network whose nodes create within the window, it often does not.
- **What D1–D4 guarantee regardless:** from `p ≥ a + W`, the subgroup, the keys, the currency and the aggregate (D1); from `e − 1`, the late values of every node known there (D2; `u` always only with D4 (a)); the rest of the vote check whenever every vote is known at `p − 1`.

### KB divergences (fix in Task 0; from the create-story KB sweep)

1. **Decision register:** DEC-389 → *superseded by DEC-396*; DEC-262's status cell "· 7.9 (pre-Ready re-check of trusted evidence, DEC-389)" → "amended by DEC-396 (7.9): the vote condition gates only the vote projection"; DEC-388's rejected-alternative pointer "(Story 7.9 covers `[a + W, a + W + H)` at the Ready entry, DEC-389)" → "(DEC-396 checks the aggregate there at the block's own step)"; DEC-385's "and Story 7.9's pre-Ready re-check recount it" → "and the vote-trusted subgroup checks (DEC-396) recount it"; DEC-192's status amendment → add "split by DEC-396".
2. **PRD FR3** (the "An approval evidence block at `p` is checked exactly …" sentence): rewrite to the split — the window and roster condition gates the check; the vote condition gates only the vote-dependent parts, the rest (subgroup, signers' keys, aggregate) checked exactly; a twin fact block's rule 6 likewise. PRD Provenance line "Story 7.9 re-checks, before the Ready entry, the evidence a window-anchored pass trusted (DEC-389)" → the new bullet.
3. **ADR-015** window-anchored paragraph: "it is checked exactly when … and trusted otherwise" and "Story 7.9 re-checks, before the Ready entry … (DEC-389)" → the split; the subgroup check is exact whenever the evaluation point's window lies in the segment.
4. **FR digest** FR3 row: "otherwise it is trusted (DEC-262)" → the split (DEC-396).
5. **Operating model:** I-15 ("else trusted (DEC-262)"), I-43 (rule 6 in the pass), I-50 (the per-node late check, DEC-397), §7.1 row 5 ("approval evidence exact or trusted (DEC-262)").
6. **D4 (only if (a) → DEC-398 is ratified; under (d) nothing changes):**
   - DEC-177's status cell gains "amended by DEC-398: a reset at or after `a + H` also fixes a vote".
   - PRD FR3's per-node seed rule ("a node's accumulated vote is seeded only from its earliest seed source at or after `a + H` … until that seed, every check that depends on the node's accumulated vote … is auto-accepted") gains "or from its first FR37 reset at or after `a + H`".
   - FR digest FR3 (the DEC-177 sentence); operating model §7.1 row 5 ("the vote seeding at the earliest block + `H`").
   - The glossary's "pre-seed zone" entry, if it names the vote seed.
   - Check architecture §6.x for a `Projection` field list (the new carrier).
7. **deferred-work.md:** the 7.6 item "The pointer-based trusted fallback in `[a + W, a + W + H)` has no isolated test" → resolved by AC6.4; the Epic 12 timing list gains the restart cost of D1.

Checked, no change needed: architecture §6.2 / `flags` bit 6 (DEC-259's meaning unchanged), §6.5 (the rewind unchanged); the vote crate docs (F1 restates its contract); the risk register (AR-013 / AR-026 do not cite the trusted zone); the glossary (no "trusted zone" entry).

### Knowledge-base scope (operating model rows to update on completion)

- §5.2 I-15 (approval evidence): built (7.9) for the split.
- §5.2 I-43 (twin fact block, rule 6 in the pass): built (7.9).
- §5.2 I-50 (late-node list, the per-node pass check): built (7.9).
- §7.1 row 5 (forward traversal): "approval evidence exact or trusted (DEC-262)" gains "the vote-independent half exact wherever its window lies in the segment, built (7.9; DEC-396, DEC-397)".

A search of the operating model for "7.9" found only §7.9 *Twin Conflict* (a section number, unrelated).

### Architecture compliance and guardrails

- `Blockchain` logic stays in `api/<area>.rs` child modules (`api/evidence.rs`, `api/fact.rs`); `pub(super)` only where another child calls it. No new module, field or function is expected.
- §0: one boolean and a conditional per site; no new state, no new error variant, no new public API.
- DEC-136: no new read buffer on the step's frame. `evidence_members` and `verify_evidence_aggregate` keep their own frames (`#[inline(never)]`); AC3 reads nothing.
- FR63: the verdicts stay functions of the block bytes and the segment; no PRNG.
- Local faults are never evidence (`StorageRead`), and a pass-local failure never sets `reentry_due` (the existing `!in_pass` guard).
- The window-trusted zone must keep resolving nothing (`d` below the anchor is never read).

### Previous story intelligence (7.8, 7.6, 6.7)

- 7.6 built the stateless recount and the walk this story reuses (`recount_currency`, `circulating_currency_at`), and DEC-388's `vote_seeded_below` clause. Its code review P12 required a never-seeded node to count as not known (keep it). Its deferred item (the isolated pointer-fallback test) is this story's AC6.4.
- 6.7's evidence tests give the unit-level harness: `judge_on` runs `judge_evidence` on a scratch entry under any `Projection`; `window_anchored(a)` builds a pass projection; `counted(&AGGREGATE_VERIFICATIONS)` counts verifications; `w8_evidence` is a `W = 8` chain where `p − W = 0`.
- 6.13's fact tests: `fact_reason` runs `derive_block` + `judge_evidence_step` under `Projection::COMPLETE`; AC6.5 needs a window-anchored variant.
- Fixture traps (memory): Tier 1 refuses a registration and a complex transaction in one block; a full-W6 extension must be a snapshot; under `bls-min-pk` the test mempool fills by bytes at 15. An FR50-invalid fixture (node #0 omitted from replays) is fixed in the fixture, never in code (DEC-393).
- 7.8 workflow (memory): per-story branch off `main` in each repo's own directory, no worktree; draft PRs, never stacked; `bash -c` for multi-flag cargo loops; footprint same-path compare; mutation backup + `cmp` restore.

### Out of scope

- The vote-dependent residual of D1 / D2 (membership, sum, `u`, a fact block's `j`): not exactly checkable by a window-anchored node (F1); recorded in DEC-396 / DEC-397, no open item.
- The window-trusted zone (`p − W < a`, a run straddling `a + W`): unchanged (DEC-262; its `A'` needs creators below `a`).
- The key fallback on an FR50-incomplete segment: Story 9.3's content binding.
- Restart-latency mitigation: the DEC-319 ruling before the Epic 12 radio story; this story only adds the timing item.
- Any change to `vote_projection`, bit 6's meaning, `run_processing_pass` or the Ready entry. If a test shows one is needed, stop and report.

### References

- `_bmad-output/planning-artifacts/epics.md` Story 7.9 (the problem and the superseded shape).
- PRD FR3, FR27, FR37, FR50, FR58, FR71 (`moonblokz-info/moonblokz-blockchain-prd.md`); FR digest FR3.
- ADR-015 (`moonblokz-info/blockchain-adrs/ADR-015-approval-subgroup-selection.md`), the window-anchored paragraph.
- Operating model §5.2 I-15, I-43, I-50; §7.1 row 5.
- Decision register DEC-177, DEC-192, DEC-238, DEC-258, DEC-259, DEC-262, DEC-264, DEC-279, DEC-337, DEC-344, DEC-385, DEC-386, DEC-388, DEC-389.
- `moonblokz-blockchain/src/api/evidence.rs` `judge_evidence`, `evidence_members`, `verify_evidence_aggregate`, `judge_evidence_step`; `api/fact.rs` `judge_twin_fact`, `fact_subgroup_holds`; `api/acquisition.rs` `run_processing_pass`, `vote_seeded`, `vote_seeded_below`; `api/proposer.rs` `vote_projection`, `rank_subgroup`, `circulating_currency_at`; `api/window.rs` `recount_currency`, `build_active_set_over`; `api/step.rs` `commit_block`; `blocks.rs` `mark_signatures_accepted`.
- `moonblokz-vote/src/lib.rs` `undo_block` (the snapshot contract), `check_header` (the partial mode), `listed`.
- Tests: `api/tests/evidence.rs` `w8_evidence`, `judge_on`, `window_anchored`, `a_window_anchored_pass_checks_its_exact_zone`, `a_window_anchored_pass_trusts_an_evidence_without_its_window`, `the_window_condition_is_judged_before_d`, `a_window_read_fault_in_the_pass_is_local`; `api/tests/fact.rs` `fact_reason`, `fact_round`, `the_round_seed_is_bound_to_the_openers_rank`; `api/tests/currency.rs` `a_window_anchored_joiner_reads_the_founders_total`, `the_window_bound_needs_a_seeded_node`; `api/tests/fixtures.rs` `support_chain_on`, `support_chain_with`, `new_w6_chain`.
- `moonblokz-info/moonblokz-system-constraints.md` §0, §0.1.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (claude-opus-5-5)

### Debug Log References

- `story-7-9-review.gates.log` (25 gate commands, all exit 0), `story-7-9-review.mutation.log` (15 mutants), `story-7-9-review.footprint.json` (main vs branch, frames from the thumbv6m prologues).

### Completion Notes List

- **Code review (2026-12-01):** RD1 (a) → DEC-398 built: in `judge_evidence` the room / proposer / duplicate / `u`-first / empty-list checks join DEC-397's loop, which moved before the key fallback (`room`, `late_room`, `late_count` hoisted, read once for both branches); in `judge_twin_fact` the carried round must match the opener's form (normal form 0, a retry ≥ 1 — refused as `TwinFactSubgroup`, the verdict the exact branch gives the same block) and not exceed the watermark. Patches P1–P16 applied; KB info `#103` (DEC-398, DEC-386's stale bound, roster / key-fallback wording, §7.1's built span). Tests 737 → 740 per scheme (`a_vote_trusted_evidence_checks_its_late_list_shape`, `a_vote_trusted_late_list_past_its_room_is_refused`, `a_late_value_is_judged_at_the_tip_not_at_p_minus_one`; the fact test reworked for DEC-398 with a retry opener via the new `fact_form` helper).
- **After the review (gates, mutation, footprint):** all 25 gate commands green again (`story-7-9-review.gates.log`; 740 tests per scheme). Mutation pass 27 mutants, 25 killed, M20 / M22 (the room bound) equivalent in the six-node fixture world; the first "fact votes_known false" mutant was no mutant (operator precedence) and was corrected (`story-7-9-review.mutation.log`). Footprint vs `main`: node flash +344 / +356 / +348 B, static RAM unchanged, node peaks 0 / +32 / 0 B (bls-min-sig 46 800 B), margins 20 922 / 21 516 / 20 872 B, `max_nodes_fit` unchanged; `judge_evidence` frame 944 → 968 B (schnorr), 1 000 → 1 032 B (bls-min-sig), `judge_twin_fact` −8 B. Blockchain `d5b0f1c`, KB `19f8baf`; review page regenerated.
- **P16 — fixture and measurement notes:** AC6.6 runs on a W8 chain, not W6: with `H = 3` the clean slots are `s ≡ 2 (mod 3)`, which puts `a2`'s registrations on slot #2 (`SlotNotClean`), so the multi-node support chain cannot be built on W6; W8 (`H = 4`) is the existing `long_support_chain` world. The restart test compares `node_info`, the vote engine and the currency, not `assert_same_state`: the restarted block table holds other slots and bit states than the founder's. The flash growth (+164..180 B before the review) is the vote-trusted branch's own code — the per-node late loop and the hoisted room computation — plus the twin branch; the bls-min-sig peak (+24 B) is `judge_evidence`'s frame (1 000 → 1 024 B), which holds the new loop's locals on the deepest path (the pass's evidence check under BLS).
- **Ratification (2026-12-01):** D1 (a) → DEC-396 (D3 (a) and the D4 (d) rejection folded in), D2 (a) → DEC-397, D4 (d): AC10 / Task 2b not built.
- **Task 0 (info PR #103, draft):** DEC-396, DEC-397 registered in §3; DEC-389 superseded by DEC-396; DEC-262 / DEC-385 / DEC-388 / DEC-192 cross-references; PRD FR3's evidence sentence (with twin rule 6) and a Provenance bullet; ADR-015's window-anchored paragraph; FR digest FR3; operating model I-15, I-43, I-50 and §7.1 row 5 with the 7.9 built notes. `epics.md` 7.9: the ratified shape above the problem statement, the old shape marked superseded (archive `archive/epics-pre-7-9-dev-2026-12-01.md`). `moonblokz-index.md`: no file's scope changed.
- **Task 1–2 (blockchain PR #54, draft, 75f7f4e):** `judge_evidence` — the early return keeps the window / roster part, `votes_known` gates step 3 in place (the block re-indented under `if votes_known`, no new function), the `else` branch is DEC-397's loop (watermark bound, `vote_seeded(id)` value check; an unreadable entry or an engine refusal → `StorageRead`, as in the exact path). `judge_twin_fact` rule 6 — `window` gate, `votes_known` gates the rank checks, otherwise `j = proof.round()`. Docs: `judge_evidence`, `vote_seeded_below`, `circulating_currency_at`, `recount_currency`.
- **Task 3:** 730 → 737 tests per scheme. New (evidence.rs): `a_vote_trusted_evidence_checks_its_subgroup_and_aggregate`, `a_vote_trusted_evidence_checks_the_late_values_it_knows`, `a_read_fault_in_the_vote_trusted_zone_is_local`, `the_pointer_fallback_alone_still_judges_the_aggregate` (AC6.4, the 7.6 deferred item — resolved in deferred-work.md), `a_restart_judges_the_aggregate_of_its_vote_trusted_evidence` and `a_restart_refuses_a_junk_aggregate_in_its_vote_trusted_zone` (AC6.6: a restart over `#5..=#16`, a minimal W8 segment); (fact.rs) `a_vote_trusted_round_checks_its_subgroup_under_the_carried_round` (AC6.5). Fixtures: `w8_chain` (w8_evidence's blocks for a second observer), `w8_long_chain` / `w8_long_evidence` / `w8_long_segment` (support.rs's long W8 chain carried to #16; `support::normal_votes` made `pub(super)`). Changed assertion: `a_window_anchored_pass_checks_its_exact_zone`'s three trusted cases now count aggregate verifications (0 without the window or the roster, 1 with only a vote unknown) — the AC6.3 update. Every new test fails on `main` (red phase checked).
- **Task 4:** 15 mutants, 15 killed. M12 (the fact roster gate dropped) survived the first pass; a roster-unknown assertion was added to the fact test and kills it.
- **Task 5:** node flash +180 / +172 / +164 B; static RAM unchanged; node peaks 29 656 / 46 768 → 46 792 / 58 016 B (bls-min-sig +24 B); margins 20 922 / 21 556 → 21 526 / 20 872 B; `max_nodes_fit` unchanged. Frames (thumbv6m prologue, main → branch): `judge_evidence` 944 → 960 (schnorr), 1 000 → 1 024 (bls-min-sig); `judge_twin_fact` 216 → 208, 280 → 272; `evidence_members`, `verify_evidence_aggregate` unchanged.
- **Task 6:** all AC8 gates green (log above). Review page `story-7-9-review.html` (generator `story-7-9-review.gen.py`), checked in both themes. Its "nobody decided" panel lists: a read fault in the vote-trusted zone now fails the pass locally (it used to trust without reading); the DEC-397 loop's unreachable local faults; the unreachable missing round index; the unchanged key fallback. deferred-work.md: the Epic 12 restart-timing item added.
- Create-story 2026-11-30: ultimate context engine analysis completed; comprehensive developer guide created. F1 (the epic's rewind makes only an omitted, non-reset above-proposer node checkable; corrected 2026-12-01) and F2 (the vote-independent half is exact at the block's own step) found; D1–D3 recommended, awaiting ratification.

### File List

- `moonblokz-blockchain/src/api/evidence.rs`, `src/api/fact.rs`, `src/api/acquisition.rs`, `src/api/proposer.rs`, `src/api/window.rs` (modified)
- `moonblokz-blockchain/src/api/tests/evidence.rs`, `src/api/tests/fact.rs`, `src/api/tests/support.rs` (modified)
- `moonblokz-info/`: `moonblokz-decision-register.md`, `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-blockchain-operating-model.md`, `blockchain-adrs/ADR-015-approval-subgroup-selection.md` (modified)
- `_bmad-output/planning-artifacts/epics.md` (modified), `_bmad-output/archive/epics-pre-7-9-dev-2026-12-01.md` (new), `_bmad-output/implementation-artifacts/deferred-work.md`, `sprint-status.yaml` (modified)
- `story-7-9-review.html`, `story-7-9-review.gen.py`, `story-7-9-review.footprint.json`, `story-7-9-review.gates.log`, `story-7-9-review.mutation.log` (new, workspace root)

## Change Log

- 2026-12-01: code review — RD1 (a) → DEC-398 (the late list's structure and the carried twin round's bounds, checked without votes); 16 patches applied (blockchain d5b0f1c, KB 19f8baf); 740 tests per scheme; mutation 25/27 (2 equivalent); node flash +344 / +356 / +348 B vs main, bls-min-sig peak +32 B; status → done.

- 2026-12-01: dev-story — KB #103, blockchain #54 (drafts); 737 tests per scheme, 15/15 mutants, node flash +164..180 B, bls-min-sig peak +24 B; status → review.
- 2026-12-01: ratified — D1 (a) → DEC-396, D2 (a) → DEC-397, D3 (a), D4 (d).

- 2026-11-30: story created (create-story); D1–D3 recommended (D1 supersedes the epic's DEC-389 shape).
- 2026-12-01: D4 recommendation revised (a) → (d) after the Project Lead's review: no deterministic gain (the worst case and DEC-388's bound unchanged) for a widened predicate; AC10 / Task 2b apply only with (a); the rejection folded into DEC-396's rejected list.
- 2026-12-01: D4 added at the Project Lead's request (a reset at or after `a + H` fixes a vote, DEC-398); AC10; the minimal segment's worst case written into Dev Notes.
- 2026-12-01: F1 corrected after the Project Lead's question: stepping back from a later seed is exact up to the node's first reset, so the epic's rewind can catch an omitted, non-reset above-proposer node; D1 (e) added (considered, not recommended).
