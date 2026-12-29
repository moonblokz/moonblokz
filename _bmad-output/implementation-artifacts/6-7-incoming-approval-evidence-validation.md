# Story 6.7: Incoming Approval-Evidence Validation (FR6, FR9 Tier 1 / Tier 3, FR12, FR16, FR21, FR27, ADR-015)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **All decisions are RATIFIED (Project Lead, 2026-11-18/19; proposed DEC-258..265). Dev-story starts with Task 1, the KB ratification change.** Each AC names the decision it depends on and follows the ratified option.
> - **D1:** the `p − 1` state comes from DEC-238's rewind, generalized; a run's non-evidence blocks end by `p + H − 1`, its evidence by `p + H`; the proposer holds replays at the bound, complete or not.
> - **D2:** the claimed `supporter_vote_sum` counts before Tier 3; `BlockEntry` bit 6 is "signatures accepted" for every Tier-3 signature check, set together with bit 5 by one marker.
> - **D3:** only active-chain evidence stops support; the proposer's own evidence that descends from its `d` releases its accumulator.
> - **D4:** the run rules run at intake for every block whose parent is held, at connect, and in every forward step; an `active_open_run` field, with a header walk for side blocks and the pass anchor.
> - **D5:** the pass's hybrid exact / trusted rule (the window by position; votes and keys by run-time seed state).
> - **D6:** inline verification, measured per scheme; a BLS Core 1 increase is reported to the Project Lead before any re-fit.
> - **D7:** each evidence block's value is clamped at the build constant `VALUE_CAP`.
> - **D8:** `W`-aligned clean slots, `K = H` (configuration check 21); at a slot without clean content the creator waits as with an empty mempool; the creator side is Story 8.3's (with 9.4 and 8.5).
>
> **Read "Decisions" and "What does not exist" before starting.** This file reconciles `epics.md` Story 6.7 (`:1519-1566`) against the PRD (FR3, FR6, FR9, FR12, FR16, FR21, FR23, FR27, FR58), the decision register, the operating model, ADR-015, the configuration specification and the source. Where they differ, this file wins.
>
> **Baselines (2026-11-17, after the Story 6.6 merges):**
> - `moonblokz-blockchain` `main` = `a16b37e` (PR #37). 471 `#[test]` in `src` (`api.rs` 334). `api.rs` is 23 449 lines; the Story 6.6 test banner is at `:21959`, the 6.6 code-review tests at `:23120`.
> - `moonblokz-chain-types` `main` = `08c8f11` (92 tests); `moonblokz-vote` `main` = `f87caf7` (60); `moonblokz-configuration` `main` = `ae62bc5` (68 + config-encoder 25); `moonblokz-crypto-lib` `main` = `9f6a3d3` (no change expected).
> - `moonblokz-info` `main` = `9ee5d56` (PR #80, the 6.6 built status).
> - Footprint after 6.6: AC12.
> - Next free register numbers: **DEC-258**, **O-043**, **AR-026**.
>
> Line numbers below are for these commits.

## Story

As a blockchain-module developer,
I want every incoming approval-evidence block checked in full wherever the protocol can check it: its structure at Tier 1, the FR27 rules about a deviation-bearing branch at intake, and its content at Tier 3 on a Ready forward extension, on the FR23 walk and in the FR3 pass, with the FR21 value arm reading the validated `supporter_vote_sum`,
so that a deviation-bearing branch gains branch value and stops support only through evidence that a real subgroup majority signed, and every node reaches the same verdict on the same chain (FR6, FR9, FR12, FR21, FR27, FR63).

## Acceptance Criteria

**AC1 — Configuration §6 check 20 (DEC-257) in `moonblokz-configuration`.**
- Pass 3 of `accept_content` (`lib.rs:1624-1658`) gains `block_size_limit ≥ HEADER_SIZE + approval_fixed_size(2·required_support − 1, required_support)`.
  - Measure it on the declared-or-default values (`declared_or_default`, `:1629`), as check 16 (`check_window_horizon`, `:1798-1817`) is measured.
  - Capture `required_support`'s and `block_size_limit`'s values in the pass-2 `match spec.id` (`:1590-1597`). Today `required_support` is only a bool (`required_support_declared`, `:1572`, `:1596`), and `block_size_limit` is not captured at all.
  - Call `moonblokz_chain_types::approval_fixed_size` (a `pub const fn`, already a dependency, `Cargo.toml:16`; `HEADER_SIZE` is imported at `lib.rs:44`). No constant is duplicated.
- **Ordering and errors.**
  - Check 2 (`required_support ≥ 1`) runs in pass 2, so `2r − 1` cannot underflow in pass 3. Keep that order and say so in a comment.
  - The refusal is `ChainConfigError::BoundViolation(parameter::BLOCK_SIZE_LIMIT)`: the limit is the parameter that is too small for the evidence.
- **Tests** in `src/tests.rs`, modelled on check 16's (`:1162`):
  - at the boundary and one byte under it, per scheme. The boundary values (`HEADER_SIZE + fixed part`) are:

    | Scheme | `r = 40` | `r = 50` |
    |---|---|---|
    | Schnorr | 1 461 | 1 784 |
    | `bls-min-sig` | 181 | 184 |
    | `bls-min-pk` | 277 | 280 |

  - each computed from the constants, never written as literals;
  - declared and absent forms of both parameters;
  - the defaults (2 016 B, 40) pass under every scheme.
- **Check 21 (D8, new): `verification_horizon ≥ 3` and `active_chain_length mod verification_horizon == 0`.** Ratified as `≥ 2`; raised to `≥ 3` at build time and confirmed by the Project Lead 2026-11-19.
  - At `H = 1` every position would be a slot, genesis included (a chain-config block, never clean), and no block could ever create a UTXO; at `H = 2` block #1, the chain-config genesis block (FR54), would be a slot.
  - It goes in `check_window_horizon` (`:1798-1817`), next to checks 15 and 16: the same two literal-only parameters, measured on the declared-or-default values.
  - Check 14 (`H ≥ 1`) runs first, so the modulus is never zero.
  - The refusal is `BoundViolation(parameter::VERIFICATION_HORIZON)`, as check 16's is.
  - The defaults pass (500 mod 50 = 0).
  - Tests: a divisible and a non-divisible pair (e.g. `W = 500`, `H = 30`), `H = 1` refused and `H = 2` accepted, declared and absent forms.
  - KB: CFG §6 gains check 21, and ID 30's row names it.
- KB: CFG §6's check lists (`:359`, `:363`, `:368`) name check 20 among the acceptance-only checks.

**AC2 — chain-types: the `ApprovalView` readers (DEC-143; DEC-195, DEC-241, DEC-242).**

`ApprovalView` (`block.rs:405-423`) gains the readers 6.7 consumes:
- `supporter_vote_sum() -> u64` at offset 0, with an `APPROVAL_SUPPORTER_VOTE_SUM_OFFSET` constant next to the others (`:330-347`);
- `m() -> u8`;
- `signer_count() -> u32` (the bitmap population);
- `bitmap() -> &[u8]`;
- `aggregate() -> &[u8]` (the slice `[13 + ⌈m/8⌉ .. fixed − 2]`);
- `late_count() -> u16`;
- `late_entry(i) -> Option<(u32, u32)>`, both little-endian; `None` for `i ≥ late_count`.

Rules for the readers:
- **One framing.** `approval_content_len` (`:372-399`) is the only place that computes `m`, the bitmap range and `n`. Factor it so that `from_payload` keeps what it computed. No second parser.
- **Minimal surface (§0).** Add only what an AC below reads: no iterator type unless a consumer needs one, and no derives.
- The framing stays padding-tolerant (D52) and does not judge bits at or beyond `m` (AC3 does that).
- **Tests:** each accessor on a payload from the existing `write_approval` / `approval_block` fixtures (`:1381`, `:1430`), per scheme; a rank-8 bitmap (`m ≥ 9`) read LSB-first.

**AC3 — Tier 1: the DEC-195 structure from the bytes alone (FR27, DEC-256).**
- The `PAYLOAD_TYPE_APPROVAL` arm of `tier1_gate` (`staged_validation.rs:322-325`, a no-op today) refuses a type-4 block whose bitmap has a set bit at a position `≥ m`. That is exact evidence: `Tier1Failure::MalformedPayload`, or a new variant if the existing reasons are typed per check.
- Everything else FR27 lists for Tier 1 is already built:
  - lengths, `m ≤ 2·MAX_AGGREGATED_SIGNATURES − 1`, `1 ≤ n ≤ MAX_AGGREGATED_SIGNATURES`, all in chain-types framing;
  - the aggregate's `count` equal to `n`, which framing checks under Schnorr only (`block.rs:384-391`). Under BLS the aggregate also carries a `count`, and only `verify_aggregated_signature`'s `count ≠ keys.len()` check (BLS `:423`) catches a mismatch at Tier 3 (AC5 step 5). Pin it with a BLS test;
  - no trailing bytes, by DEC-256 (`:335-337`).
  - Pin each one with a type-4 Tier-1 test (one mutated byte of a passing evidence block per test), so that the full FR27 Tier-1 list is pinned in one place.
- `content_length` and `ApprovalView::from_payload` stay padding-tolerant (FR59 restart, D52). The restart path does not re-run Tier 1 (`api.rs:1860-1900`), so the bits-beyond-`m` rule must live here, not in the framing.
- Fix the stale `_`-arm comment in `derive_block` (`api.rs:5292-5298`: "the subgroup primitive … is unbuilt"), which this story replaces anyway (AC5).

**AC4 — The FR27 rules for a deviation-bearing branch, at intake and in every forward step (D4; FR16, FR27, I-11).**

Definitions:
- An **open deviation run** on a branch: a block `d` in deviation form (`creator ≠ first_voted_node`), followed by zero or more blocks by `d`'s creator in **override form**, with no type-4 block among them.
  - Override form (I-11) is `first_voted_node == creator && consumed_votes == 0`. The third override field, `consumed_votes_from_first_voted_node = 0`, is already refused otherwise by Tier 1's `VoteHeaderForm` (`staged_validation.rs:284-292`) whenever `first_voted == creator`, so AC4 does not re-check it. A normal-form block with `cv = 0` is byte-identical to override form; that is sound, because the rules forbid every non-run block above an open run.
  - The run is **closed** by its evidence block.
- For a block `b` whose parent `q` is held, let `run(q)` be the open run ending at `q`, if any.

Rules, each exact evidence of invalidity:
1. **Exclusivity (FR16, FR27):** if `run(q)` is open, `b.creator() == d.creator()`.
2. **Override header (I-11):** if `run(q)` is open, `b` is in override form.
3. **Evidence placement (FR27; new, D4):** a type-4 block `e` must close an open run: `run(q)` is open, `e.creator() == d.creator()`, and `deviation_sequence() == d.sequence()`. A type-4 block with no open run below it, or naming another sequence, is invalid.
4. **Position bound (D1):** if `run(q)` is open, a non-evidence block needs `b.sequence() ≤ p + H − 1`, and the closing type-4 block needs `e.sequence() ≤ p + H`, where `p = d.sequence()` and `H` is `verification_horizon()` (`api.rs:8339`).
   - Why the replay limit is one lower: a replay at `p + H` would make every sibling at `p` unswitchable by FR58 (`D ≥ S_head − H + 1 = p + 1`), leave only the proposer able to extend (rule 1), and leave no valid position for its evidence. That would halt the chain for good. The limit matches `approval_step`'s hold at `tip_seq + 1 ≥ p + H` (`api.rs:4106`, AC11).
   - `H` is chain configuration. If the configuration is tentative only, a violation is not Invalid (FR9: chain-config-derived checks invalidate only after the durable lock); the block stays unjudged, as for AC5's tentative case.
   - With rule 5 a run never reaches these limits on a conforming chain (D8). Rule 4 stays as the stated bound the validator relies on.
5. **Clean slot (D8, ratified; FR48):** every block at a sequence `s` with `s mod H == H − 1` must be **clean**: its drop off the tail can never carry an obligation (`TailObligation::None`, `snake_chain.rs:32-63`). This applies to any block, inside or outside a run. Clean means one of:
   - a type-4 approval evidence block;
   - a type-1 transaction block that holds no registration (tx type 2) and creates no UTXO output. Only node transfers (tx type 1) qualify, plus complex transactions with `output_count() == 0` if Tier 1 admits such a transaction at all; verify this and say which in the doc.
   - Balance (2) and chain-config (3) blocks are never clean.
   - **Why it always holds:** `H` divides `W` (check 21), so the block a slot block drops (`s − W`) is itself a slot block, hence clean. A slot therefore never has a due replay, and every `H` consecutive tail drops include a clean one. Genesis (`s = 0`) is not a slot, because check 21 requires `H ≥ 2`, so `H − 1 ≠ 0`.
   - **Tier and timing.** The rule is decidable from the bytes, the sequence and the locked `H`, so it is Tier 2: at intake when the parent is held, at connect otherwise, and in every forward step (the same sites as rules 1–4). Under a tentative-only configuration a violation is not Invalid.
   - **Consequence for runs:** the proposer stops replaying at the first clean drop after `d`, which is at most `H` positions away, so its tip waits at `≤ p + H − 1` and its evidence lands at `≤ p + H` (AC11).

Detection (D4, ratified option (c): one active-chain field plus a header walk for the rest):
- **`active_open_run: u32`** (a `Blockchain` field, 4 B): the sequence `p` of the deviation block whose run is open at the active head, or `NONE` (`u32::MAX`) when the head is not in an open run. The run's creator is not stored. In the rare open case, one read of `d`'s header gives it.
- **Maintained at event time, from the bytes of the block being applied or undone, with no read:**

  | Event | New value |
  |---|---|
  | Head commit: Ready extension, stored child, the walk's forward step, the pass's forward step | deviation-form block → its sequence; type-4 block → `NONE`; any other block → unchanged |
  | Undo: FR23 backward step, restore | undoing the deviation `d` (`seq == active_open_run`) → `NONE`; undoing an evidence block → its `deviation_sequence()`; any other block → unchanged |
  | Ready entry | the pass's final run state |
  | Constructor (`new`, in-place `init`), `reenter_collecting`, FR5 recovery | `NONE` |

- **The inverse is exact because of the rules.** A deviation cannot start inside an open run (rules 1–2), so the state below `d` was `NONE`. An evidence block names its `p` (rule 3), so undoing it reopens exactly that run. No saved previous value and no read is needed (§0.1 rule 3; FR23 inverse).
- **Where it answers `run(q)`:**
  - the Ready direct extension and the stored child of the head (`q` = head): RAM only; 0 reads in the normal case, 1 read of `d` when a run is open;
  - the FR23 walk: after the backward undos the field holds the common ancestor's state, so the forward steps need no helper call;
  - the FR3 pass: the field is computed forward (it replaces a per-site local).
- **The header walk, `deviation_run_at(q) -> Result<Option<Run>, LocalFault>`, only where the field does not apply:** side blocks (`q` is not the head) and the window-anchored pass anchor.
  - The walk stops on the RAM type-4 flag (`blocks.rs:105`): no open run.
  - It reads `q`'s header. Deviation form means open, with `d = q`.
  - Override form means the run may continue, so it moves to the parent while the creator is the same and the header is in override form.
  - Normal form with `cv ≠ 0`, a different creator, or a block outside the retained range means no open run.
  - A failed read is a `LocalFault` (never evidence).
  - It reads at most `H + 1` headers (rule 4).
  - **The header reader:** extend `header_at` (`api.rs:4124`) to return `cv` as well, and fold `deviation_votes` (`:3825`) into it. That is a net reduction; add no new reader.
- **The window-anchored pass anchor.** The blocks below `a` are not held, so the run state at `a` is unknown. A run is at most `H` long, so from `a + H` on the state is certain. In the pass, the run state has a third value, *unknown*, from `a` up to the first block that settles it (a deviation-form block opens a run; a type-4 block closes one; position `a + H` ends any run begun below `a`). While it is unknown, rules 1–4 are **trusted**, like D5's trusted zone; rule 5 (the slot) and Tier 1 still apply. A genesis-anchored pass starts at `NONE`. The *unknown* value lives only in the pass; Ready never holds it.

Where the rules run (D4, ratified):
- **Intake.** In `tier1_admit` (`api.rs:2316`), after parent resolution (`:2349-2350`) and before the slot write and `insert_at` (`:2473`), for **every** block whose parent is held: the direct extension and side blocks alike.
  - FR16 lists exclusivity as intake-time exact evidence. FR9 Tier 1 names only the direct extension; I-11 adds T2. D4 settles the wording.
  - A violation is `RejectReason::InvalidEvidence` through a new `Tier1Failure` variant (the `CreatorSignatureInvalid` precedent, "produced in `tier1_admit`").
  - A block whose parent is not held is judged when it connects. Put the same call in the connect path (`connect_judged_side_block`, `:7154`) and in `apply_stored_child`. A violation found there is exact evidence: delete the block and its subtree through the existing invalid-child path (`ChildStep::Invalid` → `delete_subtree_with_followup`, `:6236-6238`, `:7959`). A `LocalFault` there leaves the block Stored.
- **FR3 pass and FR23 walk (Tier 3):** every forward step applies the rules against `active_open_run`, and updates it.
- **Tests:**
  - each rule at intake (direct extension and side), at connect, on the walk, and in the pass;
  - a foreign creator above `d`; a proposer block above `d` in deviation form; a proposer block with `cv ≠ 0`;
  - a type-4 block with no run below it; a type-4 naming the wrong `p`; a type-4 by another creator;
  - the run limits: a replay at `p + H − 1` (accepted) and at `p + H` (refused); an evidence block at `p + H` (accepted) and at `p + H + 1` (refused);
  - the clean slot: at a slot, a node-transfer-only block and an evidence block are accepted, while a block with a UTXO output, a registration, a balance or a chain-config payload is refused. The same blocks are accepted at a non-slot position. A slot block's drop classifies `None` (an end-to-end check over `W` blocks if a fixture can hold it; otherwise unit-level with `classify_tail_drop`);
  - a read fault during the walk (the block stays out and is not judged invalid; `FailingReadStorage`);
  - `active_open_run` after each event in the table, including an exact restore: a switch that undoes an evidence block and a `d` and then restores gives the original value;
  - 0 reads in the normal case on the hot path (Ready direct extension, counted); exactly 1 read with an open run; the side-block walk's count;
  - the window-anchored pass: rules trusted while the run state is unknown, exact from the settling block (or `a + H`) on;
  - the constructor tests (`init_sets_expected_defaults`, `init_is_equivalent_to_new`) and Miri `init_` cover the new field.

**AC5 — The Tier-3 evidence check (FR6, FR9, FR12, FR27, DEC-172, DEC-184, DEC-216; D1, D6).**

One function, `judge_evidence(&mut self, e: &BlockView, tip_idx) -> EvidenceVerdict`, called from `derive_block` for a type-4 block.

- The `_` arm at `api.rs:5292-5298` becomes an empty `PAYLOAD_TYPE_APPROVAL` arm, and `judge_evidence` is called at the **end** of `derive_block`, after the I-09 header check (`:5323-5333`) and the credit check (`:5337-5350`). That keeps the cheap checks first (D6). So the check runs at every Tier-3 site (AC6).
- It runs after AC4's rules hold, so `d = ancestor_at(tip, p)` is the run's deviation, by `e.creator()`.
- **Configuration.** Every chain-parameter read (`H`, `block_size_limit`, `required_support`, `vote_scale`) uses the configuration the step checks against: the candidate segment's in the FR3 pass (FR3), the active one at Ready.
  - A mismatch found against a **tentative-only** configuration is not Invalid. FR9: chain-config-derived checks invalidate only after the durable lock. The verdict is `LocalFault` (unjudged), never `Invalid`.
  - Do **not** use `enforceable_block_size_limit()` (`:8431-8436`): it returns `MAX_BLOCK_SIZE` without a durable lock, and its doc (`:8398-8401`) is for upper-bound checks. The late-list length is an equality, so an over-large room would mark a valid evidence block Invalid in a joining node's pass.

**Order (cheap first; the aggregate verification last, D6):**
1. **`A'` at `p − 1`.** The shared membership predicate (`APrime`, `api.rs:412`) with `proposer = e.creator()`, `u = first_voted(d)`, and the counter corrected to `p − 1` (AC8 item 2).
   - **The correction must follow the counter's actual window.** On the FR23 walk the counter's tail stays at the physical tail while the head moves: `undo_active_head` only removes creators (`:6767`), `promote_replayed` adds (`:6904`), and the virtual tail advances only past the old head (`:6538-6552`). `parent_set_correction` (`:3507-3535`) assumes the window `[tip − W + 1, tip]`, which is wrong for an evidence block replayed below the old head's sequence. AC8 generalizes it.
   - In the FR3 pass the counter is not valid: AC7 builds it directly at `p − 1`.
   - At a direct extension, the window at `p − 1` reaches `p − W`, which is retained because AC4 rule 4 bounds `e ≤ p + H` (`p − W ≥ S_tail − H`; D1). On a switch, retention is measured from the node's own head; an unretained reference is a local non-switch (D1's switch residual).
   - `|A'| = 0` makes the block invalid: no evidence can exist (ADR-015).
2. **`m` and `r_eff`.** `m` must equal `subgroup_size(required_support, |A'|)` (`approval.rs:95`). `r_eff = ⌊m/2⌋ + 1`, derived in **one** place, which the accumulator's `open` (`approval.rs:680`) also uses.
   - The bitmap population `n` must satisfy `r_eff ≤ n` (the upper bound and the Schnorr `count` are already Tier 1).
   - FR27 accepts any `n ≥ r_eff`; the proposer writes exactly `r_eff` (DEC-236). State this in the doc.
3. **The ranked subgroup.** The `m` smallest `node_value`s over `A'`, seeded by `subgroup_seed(p, circulating_currency_at(parent), proposer)`. Use the stub currency until 7.6 (DEC-212). This is the same core as 6.6's `ranked_subgroup` (`:3567`); see AC8 for the factoring.
   - Bitmap rank `j` maps to `members[j]`. Distinct ranks give distinct node ids, which give distinct keys (roster uniqueness, FR6). That is the signer-distinctness precondition the crypto lib does not check (`lib.rs:357-358`; deferred-work `:607`). State it in the doc.
4. **The vote projection (D1: DEC-238's scoped rewind, generalized, AC8).** The engine is at `tip = e`'s parent: `derive_block` runs before `commit_block`.
   - **At `p − 1`:**
     - `top_creator() == Some(u)` and the proposer's rank `k ≥ 1`. Both are implied by `d`'s accepted I-09 header; keep them only as cheap guards that return `LocalFault` (a local inconsistency), and say so in the doc;
     - `B_k = h·Σ_{j=0..k}(grown(av(n_j)) + vote_scale)` with `h = r_eff`, checked `u64`;
     - `supporter_vote_sum() == B_k − cv(d)`, else invalid (overflow is invalid too, because the proposer must have written a value).
     - The expected late ids are the nodes ranked above the proposer except `u`, in creator order, truncated to the room `L = min(k − 1, ⌊(room − approval_fixed_size(m, n)) / 8⌋)`, where `room = block_size_limit − HEADER_SIZE` from the configuration the step checks against (see "Configuration" above). `late_count() == L`, and each listed id equals its expected id in order, else invalid.
   - **At the tip:** each listed vote equals `grown(av_tip(id))` (DEC-184), else invalid.
5. **The aggregate (D6).** Parse it with `AggregatedSignature::new(e.aggregate())`; a parse failure is invalid.
   - Parse the marked members' registered keys (`registered_key`, `:2886`, then `PublicKey::new`) **in ascending rank order**. A failed key parse is invalid: a registered key was accepted at registration.
   - Call `verify_aggregated_signature(&support_message_bytes(proposer, p, &hash(d)), &aggregate, &keys)`; `false` is invalid.
   - This runs in its own `#[inline(never)]` frame, **after** the projection has returned. The judged block's own 2 KB buffer (in `apply_stored_child`, `:7227`, or the pass loop's `buf`) is unavoidably below it. `vote_step`'s second buffer must never be.
   - Under BLS this call is also the `count` check (AC3).

**`EvidenceVerdict`:**
- `Valid`;
- `Invalid(ValidationReason::…)`, exact evidence. Add the variants to `ValidationReason` (`:563-653`): one per check family, `EvidenceSubgroup`, `EvidenceVoteSum`, `EvidenceLateList`, `EvidenceAggregate`, unless the existing reasons already cover one.
- `LocalFault`: a failed read, a missing block in the rewind pre-check, a guard of step 4, or a mismatch under a tentative-only configuration. This is never evidence (DEC-168):
  - at intake, the block stays Stored;
  - on the walk, it takes the restore-without-delete path;
  - in the pass, it takes the pass's existing local-fault path, not FR5.
- `RestoreFailed`: the projection could not restore the engine. It surfaces to the root, which re-enters collecting after its step (DEC-205, DEC-238; AC8). At intake the inserted entry stays Stored (unjudged, never deleted), and the FR3 pass re-judges it.

**Never** `debug_assert!` as the only guard; every arithmetic step is checked.

**AC6 — The Tier-3 sites and the accepted mark (D2).**

`judge_evidence` runs wherever FR9 evaluates Tier 3, through the shared step (`derive_block`), with no per-site code:
- the Ready direct extension (`judge_head_extension` `:6054`, from `tier1_admit` `:2478-2495`);
- an already-stored child of the active head (`apply_stored_child` `:7225`);
- the FR23 forward replay (`switch_toward` `:6483` → `apply_stored_child`);
- the FR3 pass (`run_processing_pass` forward loop `:5001-5045`; AC7).

**The accepted mark (D2, ratified with its generalization):**
- `BlockEntry` flag bit 6 (`blocks.rs:77-114`, unused today) is **"signatures accepted"**: the block's Tier-3 signature checks are final for this node. That covers:
  - every transaction signature (node transfer and registration, `derive_block` `:5428`, `:5503`);
  - the evidence check (`judge_evidence`, whose cost is its aggregate signature);
  - Epic 7's UTXO input signatures when they land (Story 7.1 note).
- Bit 5 (`FLAG_SIGNATURE_VERIFIED`, the creator signature, DEC-157) stays separate. It is set at Tier 1 (`:2463`) and by the switch prepass (`:6714-6731`), before any Tier-3 check is possible, and the 6.4 sibling emission (`:3222-3228`) and the FR12 `u`-block stop (`creator_block_at`, `:3427`) rely on that "creator only" state. Bit 6 implies bit 5.
- **When it is set:** when the block is committed after a successful `derive_block` (the direct extension, the stored child, the walk's forward step, the FR3 pass). That includes checks the pass accepted on trust (an unseeded initializer's transaction signature, `:5426`; an evidence block in its trusted zone, AC7): the original chain must restore without being judged again. It is RAM-only and never durable: FR59 restart re-runs FR3.
- **One marker:** add `is_signatures_accepted` on the entry and a table-level `mark_signatures_accepted(idx)` that sets **bits 5 and 6 together**, following `is_signature_verified` / `mark_signature_verified` (`blocks.rs:214`, `:689`). There is no path that sets bit 6 alone. The creator-signature check keeps reading bit 5 only. Document both bits in the `flags` table.
- **What it skips:** with bit 6 set, `derive_block` does not call `verify_tx_signature` and does not call `judge_evidence`. Every other check and every effect runs as today; they are cheap and produce the state changes.
  - This covers the FR23 restore of the original branch (`restore_original` `:6956-7000`), which today re-applies through the same `apply_stored_child`, and any later walk over the same blocks.
  - Without it, a restore of `k` blocks with 10 transactions each re-verifies about 2 s per block under Schnorr (208 ms a signature), several times that under BLS, plus 13–52 s per evidence block. A trusted evidence block could also end `Invalid` / `LocalFault` and then `RestoreFailed`.
- **Why it is sound:** the DEC-157 argument. The signer's key comes from the block's own ancestry, a block's ancestry never changes, and a registered key never changes (`node_info.rs:124`). So the verdict holds for the block's lifetime.
- Cost: 0 B RAM, two small accessors, and one condition at each verification site.

**No verification at side connect (D2):** a side evidence block is judged at Tier 3 only when a switch walks it. Its FR21 value until then is AC9's.

**Tests:**
- a valid evidence admitted by a second node as a direct extension;
- a valid evidence reached as a stored child, on a switch, and in the pass;
- each invalid family refused at each site, with the right consequence:
  - intake: rejected, not stored;
  - walk: restore in place, then the block and its descendants deleted;
  - pass: FR5.
- the bit set after `Valid` and after trusted acceptance, and never on `Invalid` / `LocalFault`; `mark_signatures_accepted` sets bit 5 as well;
- no second verification on an aborted switch's restore: neither of the evidence aggregate (6.6's `VERIFICATIONS` seam, `approval.rs:776`) nor of any transaction signature (count `verify_tx_signature` calls with a counter in the same `test_seams` pattern);
- a switch whose evidence block lies **below the old head's sequence** (the walk's counter correction, AC5 step 1);
- after a restart, the pass re-judges.

**AC7 — The FR3 pass (D5).**
- **Which segments.** A **genesis-anchored** segment has a complete projection, so every evidence block in it is checked exactly. Otherwise a restarting node would accept evidence that a Ready node refuses (FR63). The trust below applies to **window-anchored** segments only (`projection.complete == false`, `:4966-4980`).
- **Exact or trusted on a window-anchored segment (D5, ratified hybrid).** An evidence block is checked exactly when all of these hold at `p − 1`; otherwise it is **trusted**:
  1. **The window, by position:** `p − W ≥ a`, so the whole window `[p − W, p − 1]` lies in the segment (DEC-192 / ADR-015 `:40` trust subgroup checks in the first `W` positions).
  2. **The votes, at run time:** the roster is known (`projection.roster_bounded`, after the segment's first balance block), and every registered node (`0..=max_known_node_id`) is vote-seeded (`vote_seeded`, the same predicate the pass already uses for I-09, DEC-177). One unseeded node could rank anywhere in the creator order, so `B_k` and the late list need all of them.
  3. **The keys, at run time:** every signer the bitmap marks has a seeded key.
  - This follows the pass's existing per-node, run-time trust (DEC-177), not a new positional rule.
  - By `p − 1 ≥ a + H + W − 1` conditions 2–3 always hold: seeds count only from `a + H` (DEC-177 / DEC-210), and FR50 keeps every node's latest seed source within the last `W` blocks. That is the worst case.
  - With dense seed sources, everything above `a + W` is exact: in practice the segment's top about `H` blocks, the recent range within switch depth.
  - Cost: one O(`MAX_NODES`) RAM scan of the seed state per evidence block (rare).
  - **What stays trusted:** an evidence block below the segment's top about `H` blocks lacks its window in a window-anchored pass, so it is always trusted. That is the same trust model as DEC-192 and the pre-seed zone: Ready nodes checked it at intake. D7 bounds a forged candidate's inflated value.
- **The trusted zone.** The AC4 rules and the Tier-1 structure still apply. Rule 3 reads the payload's `deviation_sequence`, which is a byte read, not projection state. The trusted evidence block's commit sets the "signatures accepted" bit (AC6).
- **`A'` in the pass.** The active-set counter is valid only at Ready (`build_active_set` `:7417`, run at ready entry `:7410`). For an exact-zone evidence block, the pass builds the counter directly over the window at `p − 1`, reusing `build_active_set`'s walk with the anchor factored out (ready entry calls it with the head). With `above = 0`, no correction is needed. That is at most `W` header reads per evidence block in the pass, which is rare (one per deviation).
  - The counter field is reused, so there is no new state.
  - Ready entry rebuilds the counter as it does today.
- **Votes in the pass.** The pass engine is at `e − 1`. AC8's generalized rewind goes down to `p − 1` over `d ..= e − 1` (at most `H` blocks by AC4 rule 4) and restores. The pass's blocks are linked (`parent_ref`) and held, so `ancestor_at` serves.
- **Tests:**
  - a pass over a window-anchored chain with an evidence block in the exact zone (verified);
  - the same evidence block trusted (accepted, bit set) when each condition fails alone: `p − W = a − 1`; one registered node not vote-seeded at `p − 1`; one marked signer's key not seeded; the roster not yet known;
  - exactness above `a + W` before `a + H + W − 1` when every node is seeded (dense seed sources);
  - a genesis-anchored pass with an invalid evidence block near the anchor (refused, FR5);
  - an invalid exact-zone evidence block that triggers FR5 (`recover_from_failed_pass` `:4573`);
  - the FR3-pass FR29 ordering pin that 6.6 left at Ready only (deferred-work, 6.6 implementation list), if a fixture can reach it.

**AC8 — Shared code with Story 6.6 (no duplicated logic; D1).**

The Project Lead rejects duplicated state and duplicated logic. Each of these is refactored so that the builder (6.6) and the validator (6.7) call the same function. The 6.6 tests stay green unchanged.
1. **`vote_projection`** (`api.rs:3911`):
   - It takes the run's `creator` as a parameter instead of the hard-coded `local_node_id` (`:3949`, `:3955`, `:3973`). The builder passes `local`, 6.7 passes `e.creator()`, and 8.5 passes its own.
   - It works with the engine at any `tip` on the walked chain, not only at the active head:
     - The caller states the mode (direct: the engine is at `tip` and `d ..= tip` is applied; sibling: the builder's case) and `tip`. Today the mode comes from `d.is_on_active_chain()` (`:3925`), but blocks in the FR3 pass are never flagged, so the pass would fall into sibling mode with `check_header` over a partial projection.
     - Every use of the active head becomes `tip`: the rewind start (`:3932`, `:3954-3958`, `:3990-3992`) and the pre-check `ancestor_at(head, p − 1)`.
     - The pass and the walk call it with their current tip.
   - It returns a tri-state, `Done | Refused | RestoreFailed`, instead of re-entering collecting inline (`reenter_after_failed_restore` `:3993`):
     - the builder (on `on_tick`) keeps today's behaviour by escalating `RestoreFailed` itself;
     - `judge_evidence` maps it to `EvidenceVerdict::RestoreFailed`, which surfaces to the root;
     - the root re-enters collecting after its step: `receive_block` at its end, the switch through its existing `RestoreFailed` handling (`:7012-7025`, handled in `compare_and_switch` `:6399`, which calls `reenter_collecting` `:6428`), the pass as a local fault.
     - Re-entering collecting from inside `derive_block` (an inserted but uncommitted entry) or from inside a switch is forbidden.
   - The builder's sibling mode is unchanged.
2. **`parent_set_correction`** (`:3507-3535`):
   - It takes the walked `tip` instead of `active_chain_head_idx`.
   - It corrects from the counter's **actual** window: the range `[p − W, counter_tail_seq − 1]` measured from the counter's real tail, not `[p − W, s_head − W]` with `s_head = p + above − 1`. On the FR23 walk the counter's tail is the physical one (AC5 step 1).
   - Retention then holds by FR58 whenever `p ≥ D`.
   - 6.4 / 6.5 / 6.6 callers (head = tip, counter tail = `S_head − W + 1`) get byte-identical results.
3. **`build_active_set`** (`:7417`) with its anchor (and so its tail) factored out, for AC7.
4. **The ranked subgroup core.** Split `ranked_subgroup` (`:3567`) into:
   - the builder's local-only preconditions (Ready, `creator_d == local`, `p + H > S_head`, `p > F`, the DEC-200 sibling shape);
   - a core `rank_subgroup(p, parent, proposer, u, above, w, required_support, out) -> Option<u8>` that both call.
5. **The `p − 1` values.** Lift the builder's at-`p − 1` closure body (`:3737-3800`) and its at-tip fill (`:3751-3757`) into functions over `&VoteEngine`: `(proposer, u, vote_scale, r_eff, cv_d, late_room)` → `supporter_vote_sum` and the ordered late ids.
   - The builder writes the ids into its payload slots, as today.
   - The validator compares them against the payload.
   - Both use one ordering (`ranks_above`, vote `:594`, whose order rule is stated once in `key_above` `:714`). If the in-place insertion that reads back placed ids cannot serve both, the shared function takes a slot writer or comparer. No second copy of the bounded insertion.
6. **`late_room(limit, m, n)`** in one place. The builder computes it from `block_size_limit()` (`:3705-3712`), the validator from the configuration it checks against (AC5). The limit is passed in.
7. **`r_eff` from `m`** in one place (AC5 step 2).
8. **`header_at` returning `cv`**, with `deviation_votes` folded into it (AC4).

**AC9 — FR21: the evidence block's value (D2, D7; DEC-143, DEC-216).**
- `block_value` (`branch_value.rs:31-33`) gains the type-4 arm: `ApprovalView::from_payload(view.payload()?)?.supporter_vote_sum()`. A block that does not frame is 0; it cannot exist past Tier 1.
- Every intervening replay block stays 0 through its override header (I-11, AC4).
- **Unvalidated values (D2, recommended (a)):** the arm returns the **claimed** sum for every type-4 block, as FR21 states. A side branch's evidence counts before its Tier 3, and a junk claim costs one switch attempt: walk, Tier-3 failure, restore, delete (DEC-168).
  - Record the residual as **AR-026** (risk register; owner none, simulator confirmation with AR-007).
  - The DEC-143 sentence "so the value is never read unvalidated" (`epics.md:1525`) is false for side branches: correct it in Task 1.
- **Overflow (D7, ratified (a″)).** Today every block value is at most `u32::MAX`, and `walk_side_branch` asserts `MAX_BLOCKS · u32::MAX ≤ u64::MAX` (`api.rs:7079`) before its unchecked `+=` (`:7093`, `:7118`). `active_branch_value += value` runs at `:6182` and `:6903`. A `u64` claim breaks that: a junk `u64::MAX` panics in debug and wraps in release, which corrupts FR22's ranking.
  - **The clamp:** the type-4 arm returns `min(supporter_vote_sum, VALUE_CAP)` with the build constant `VALUE_CAP = MAX_AGGREGATED_SIGNATURES · MAX_NODES · (u32::MAX + u16::MAX)` (in `branch_value.rs`). There is no protocol rule.
  - **Honest values are never clamped:** `B_k ≤ h · (k + 1) · (u32::MAX + u16::MAX)` with `h ≤ MAX_AGGREGATED_SIGNATURES` and `k + 1 ≤ max_node_count ≤ MAX_NODES` (check 18).
  - **The inverse stays exact:** the clamped value is a pure function of the block's bytes, so `+=` and `−=` use the same number. This differs from a saturating sum, which has no inverse.
  - **Where it applies:** everywhere `block_value` is used, including the FR3 pass's `window_value` (`:5041`). That is the only place a value is summed before the durable lock (a first-time joiner's pass, with a trusted evidence block); everything else that keeps values is Ready-only (`:2502-2512`).
  - **The compile-time assertion** (`:7079`) becomes `MAX_BLOCKS · VALUE_CAP ≤ u64::MAX` (about 2^57 at 600 blocks and 1 087 nodes). It now bounds build profiles: `MAX_BLOCKS · MAX_NODES` must stay under about 8.9 · 10⁷. Check every profile in `tools/footprint` and the node.
  - The `branch_value.rs:23-30` doc states the clamp and why it never touches an honest value.
  - Tests: a `u64::MAX` claim counts as `VALUE_CAP` and undoes exactly (a switch over it and a restore leave every branch value as before); a claim of exactly `VALUE_CAP` and one below it count unchanged.
- **Coherence:** every `block_value` caller already passes the view:
  - intake `:2599`, side connect `:2602`, the FR3 sum `:5041`;
  - the tail step `:6159`, child rank `:7216`, `apply_stored_child` `:7238`;
  - the pre-pass `:6727`, `undo_committed_block` `:6863`;
  - `walk_side_branch` `:7093`, `:7118`.

  The FR23 cross-check (`branch_value_of(head) != active_branch_value`, `:6574`) must hold with evidence on both branches. Test it.
- Fix `branch_value.rs:23-30` (the DEC-143 interim note) and the `blocks.rs:480-481` forward tag.

**AC10 — The evidence half of the FR12 stop and the proposer's discard (D3; AR-025 closed).**
- **"Validated evidence"** for `holds_evidence_at` (`api.rs:2961`) becomes an evidence block **on the active chain** for `p`:
  - an active type-4 entry above `p` (RAM flags) whose `deviation_sequence() == p` (one read);
  - "signature-verified" is dropped from the evidence half (`:2961-2981`).
- An active evidence block passed Tier 3, or lies in the pass's trusted zone. It descends from the active `p − 1` by construction, so the ancestry scoping that deferred-work `:643` asks for holds with no extra check.
- **Consequences:**
  - A junk side type-4 block no longer stops emission (6.4 step 6, `:3307`) or discards an accumulator (`approval_live_reads_with` `:2945`). AR-025 is closed.
  - A real side evidence block stops support once FR22 switches to it.
- **The proposer's own release.** FR27 keeps the accumulator "while a heavier approval-less sibling is its active head", so the proposer's own evidence can be admitted as a **side** block, and the active-only rule would not see it. Then `approval_live` stays true, `approval_step` returns `Evidence` again, and `build_evidence_block` (`:3688`), which accepts any local tip above `d`, would build a second type-4 block above a closed run, which AC4 rule 3 refuses. So:
  - `approval_live` is also false when a held type-4 block descends from the accumulator's own `d` (`ancestor_at(e, p) == d_idx`; the RAM type-4 flag finds candidates). This is the ancestry scoping deferred-work `:643` asks for, applied to the proposer's own deviation;
  - `build_evidence_block` refuses a tip with a type-4 block on `d ..= tip` (RAM flags).
- `creator_block_at`'s `u`-block half (`:3405`) is unchanged (DEC-239).
- FR26 (iv-a) (`on_chain_support_holds` `:3002`, `active_above`) is exact with no code change (DEC-233): an active type-4 block above `d` passed AC4 rule 3 and Tier 3.
- **Tests:**
  - a signature-verified junk side evidence block at `p` stops neither emission nor the accumulator (the flipped AR-025 behaviour; find the 6.6 tests that pin the old one);
  - a real evidence block, once active, stops both;
  - an evidence block at `p` on another fork with a different `p − 1` stops nothing;
  - the proposer's own evidence admitted as a side block (heavier `y@p` active) releases the accumulator, and the builder refuses a tip above it.

**AC11 — The proposer side follows the position bound (D1; amends DEC-240's lift).**
- AC4 rule 4 makes an evidence block above `p + H` invalid, so the proposer must keep room for it:
  - `approval_step` (`api.rs:4060`) returns `Hold` for a due replay when `tip_seq + 1 ≥ p + H`, **complete or not**. That is 6.6's cap (AC8 rule 4) without the `held == r_eff` lift.
  - `approval_live_ram` (`:2913-2930`) loses its `is_complete()` branch: `p > F` and `p + H > S_head` both apply whether the package is complete or not. This also ends DEC-239's complete-package exemption from `p > F` (FR27: "A complete package is not tested against `F`"; DEC-239's 2026-11-17 note). Amend both in Task 1.
  - `build_evidence_block` refuses a tip with `tip_seq + 1 > p + H`.
- The 6.6 tests that pin the lift flip: `a_complete_package_outlives_the_bound` (`:22813`, renamed `a_run_ends_by_the_bound_complete_or_not` in the code review) and test 7's "the cap lifted with `held == r_eff`". Rename them and keep them as the pins of the new rule.
- **No residual left (D8).** With clean slots, every `H` consecutive drops include a clean one:
  - while the package is incomplete, the proposer holds at the first clean drop after `d` (`approval_step` rule 3), with its tip at `≤ p + H − 1`;
  - once the package is complete, the evidence goes there, at `≤ p + H`.
  - The cap above never binds on a conforming chain. It stays as the builder's guard against producing an invalid block.
  - DEC-240's "> W" residual and its lift are moot. Close deferred-work `:630` / `:650` in Task 9.
  - What remains is the ordinary incomplete-package case: supports that never reach `r_eff`. Liveness then rests on `u`'s return or a grace sibling at `p` (DEC-240).
- Test: a run with `H − 1` obligated drops after `d`; the evidence lands at the slot, `≤ p + H`.

**AC12 — Stack, CPU and footprint (D6; NFR1).**
- **Baselines after 6.6** (`story-6-6-review.base.footprint.json` Schnorr, `story-6-6-review.footprint.json` BLS), Schnorr / min-sig / min-pk:

  | Item | Schnorr | min-sig | min-pk |
  |---|---|---|---|
  | `receive_block` | 18 620 B | 32 712 B | 42 336 B |
  | `initialize_from_storage` | 22 372 B | 36 448 B | 45 960 B |
  | `process_genesis` (the peak) | 25 692 B | 39 840 B | 56 544 B |
  | Core 1 | 32 KiB | 49 KiB | 70 KiB |
  | `MAX_NODES` profile | 1 087 | 330 | 211 |
  | Budget margin | 4 381 B | 93 B | 29 B |

  `on_tick` is about 1 KB under every scheme. The Schnorr headroom under DEC-137's gate is about 0.5 KB (32 768 / 1.25 = 26 214 against 25 692).
- **Frames:**
  - The judged block's own 2 KB buffer is below every Tier-3 site (`apply_stored_child` `:7227`, the pass loop's `buf` and `marked` array). That one is allowed.
  - `vote_step`'s buffer must have returned before the aggregate verification.
  - The aggregate frame holds:
    - the parsed keys (`[PublicKey; MAX_AGGREGATED_SIGNATURES]`: 1.6 / 4.8 / 2.4 KB);
    - the reference array;
    - the `AggregatedSignature` (Schnorr about 1 640 B);
    - the crypto call, painted at 6.1 / 25.9 / 35.6 KB with 40 signers.
  - 6.6's builder doc already records that the about 5 KB Schnorr aggregation does not fit above `receive_block` within DEC-137's margin (`:3681-3684`); the verification may not either. Make no estimate: measure.
- **Measure** every root per scheme (`tools/footprint/footprint.py --scheme S --base …`):
  - `receive_block`: the direct extension and the switch walk both run under it;
  - `initialize_from_storage`: the pass, the likelier new peak under BLS;
  - the others.
  - Gate: Core 1 ≥ 1.25 × the deepest root (DEC-137).
- **If a scheme's peak moves (D6, ratified):**
  - **Stop and report to the Project Lead first** (D6's condition), with the measured roots per scheme, the Core 1 each scheme then needs, and the `MAX_NODES` each BLS profile would lose. Schnorr can absorb about 4.4 KB of Core 1 in its RAM margin without losing nodes; the BLS profiles have 93 / 29 B of slack, so every KiB costs nodes (about 9 / 15 a KiB).
  - After the Project Lead's go-ahead: raise that scheme's Core 1 (`moonblokz-node/src/main.rs`), re-fit its `MAX_NODES` profile (`tools/footprint/probe/src/main.rs`), and record both in the KB (system constraints §3.2 / §3.4, DEC-137, DEC-254).
- **CPU:** one verification per evidence block per node, blocking the call. Measured times are about 13.3 s for Schnorr, 51.6 s for `bls-min-sig` and 42.6 s for `bls-min-pk` (RP2040, 40 signers; `6-16-crypto-eval/final/`, `6-17-ac0/`).
  - The cheap checks (AC4, AC5 steps 1–4) run first, so only an evidence block correct in every cheap field reaches the verification.
  - Record the DoS residual (a registered proposer with crafted cheap fields and a junk aggregate) with AR-026.
- **Static RAM:** +4 B (`active_open_run`, D4) and +1 B (`reentry_due`, AC8; code review decision 2026-11-19), +8 B measured with padding; the accepted bit reuses a spare flag bit. Flash grows by the checks. Report both.

**AC13 — Tests, gates and negative checks (FR63 / NFR5).**

Tests go in `api.rs` behind a "Story 6.7" banner after the 6.6 code-review tests (`:23120`); units go in `approval.rs` and `staged_validation.rs`; chain-types and configuration tests in their crates. Each rejection test mutates one thing of a passing fixture.

1. **Fixtures.** Reuse `proposer_chain`, `node_four_evidence` (`:22119`), `evidence_of` (`:22013`), `aggregate_verifies_at` (`:22037`) and `the_evidence_block_carries_the_approval` (`:22551`); the last becomes the first green Tier-3 path with `proposer ≠ local`.
   - A fixture with `|A'| ≥ 9` (ranks ≥ 8; deferred-work `:649`) is needed for the bitmap's second byte. Build a larger chain type if the 16-node `Chain16` (`:15521`) cannot hold it, and record its cost.
   - A real switch with an open accumulator, and a switch over evidence (deferred-work `:651`), come from AC6 / AC10.
2. **The ACs' tests**, as listed in each AC.
3. **AR16 replay:** a fixed block stream with valid and invalid evidence, run twice on fresh modules, gives byte-identical verdicts, heads and branch values.
4. **Three schemes:** every 6.7 test runs under `schnorr`, `bls-min-sig` and `bls-min-pk`, with size-generic fixtures. Order-binding (swapped key order fails) is asserted under `schnorr` only.
5. **Negative checks** (mutation runs: back up the file, byte-compare after restore, never trust a killed run, parse `cargo test` without `-q`). Each must fail at least one test:

   | # | Mutation |
   |---|---|
   | N1 | skip the bits-beyond-`m` check |
   | N2 | skip exclusivity |
   | N3 | skip `first_voted == creator` in the override check |
   | N4 | skip `cv == 0` in the override check |
   | N5 | accept a type-4 block with no open run |
   | N6 | accept a type-4 naming another `p` |
   | N7 | off-by-one in either run bound (a replay at `p + H`; an evidence block at `p + H + 1`) |
   | N8 | `m` not compared with `subgroup_size` |
   | N9 | population threshold `> r_eff` |
   | N10 | `r_eff` from `required_support` |
   | N11 | keys in bitmap order but built from `A'` order instead of rank order |
   | N12 | message with `local` instead of the proposer |
   | N13 | `B_k` without `vote_scale` |
   | N14 | `av` instead of `grown(av)` |
   | N15 | late list including `u` |
   | N16 | late values at `p − 1` instead of the tip |
   | N17 | room from `enforceable_block_size_limit()` (a pass without a durable lock refuses a valid evidence block) |
   | N18 | the accepted bit set on `Invalid` |
   | N19 | the accepted bit ignored on restore for the evidence (verification count) |
   | N20 | the window condition off by one (`p − W ≥ a`), a skipped seeded-node or seeded-key condition, or the trust applied to a genesis-anchored segment |
   | N21 | `holds_evidence_at` still counting signature-verified side evidence |
   | N22 | the value arm returning header `consumed_votes` |
   | N23 | `RestoreFailed` mapped to `Invalid` |
   | N24 | a `LocalFault` mapped to `Invalid` |
   | N25 | check 20 measured on declared values only |
   | N26 | `approval_step` keeping the lift |
   | N27 | `parent_set_correction` measured from `s_head` instead of the counter's tail (the switch-below-the-old-head test) |
   | N28 | no `VALUE_CAP` clamp (the `u64::MAX` test panics or wraps) |
   | N29 | `judge_evidence` before the I-09 check (verification count on an I-09-invalid evidence block) |
   | N30 | the proposer's own side evidence not releasing the accumulator |
   | N31 | a tentative-only mismatch mapped to `Invalid` |
   | N32 | the slot class off by one (`s mod H == 0`, which also hits genesis) |
   | N33 | a block with a UTXO output accepted at a slot |
   | N34 | check 21 accepting `W mod H ≠ 0` or `H = 1` |
   | N35 | the accepted bit ignored for transaction signatures on restore (`verify_tx_signature` count) |
   | N36 | `mark_signatures_accepted` not setting bit 5 (a later creator-signature check runs again) |
   | N37 | undoing an evidence block leaves `active_open_run` at `NONE` (the restore test) |
   | N38 | `reenter_collecting` not resetting `active_open_run` |
   | N39 | the pass's unknown state treated as `NONE` (a run open across the anchor refuses a valid block) |

6. **Gates:**
   - per scheme `S`: `cargo test --no-default-features --features S,block-size-2016` in chain-types, configuration (plus `-p moonblokz-config-encoder`), vote (if touched) and blockchain (`--lib`);
   - `cargo clippy --all-targets … -- -D warnings`;
   - `cargo fmt --check`;
   - `cargo +nightly miri test init_` in blockchain;
   - run multi-flag loops under `bash -c` (zsh does not split words) and check the printed counts.

**AC14 — Knowledge base (Task 1 ratification, Task 9 built status).** Listed under "Knowledge-base scope" below.

## Decisions

Status: **D1–D8 RATIFIED** (Project Lead, 2026-11-18/19); all decisions are settled (create-story, 2026-11-17). Proposed register rows: DEC-258..265 for D1–D8 in order; AR-026 (the D1 switch residual and the D2 / D6 residuals); AR-025 closed by D3.

Each decision was checked against system-constraints §0 and §0.1 (DEC-139): rule 1, ratified principles before local simplicity; rule 2, keep a specified incremental mechanism, and runtime cost counts; rule 3, event-time information before new state.

- **D1 — RATIFIED (Project Lead, 2026-11-19, option (a)): the `p − 1` state comes from DEC-238's scoped rewind, generalized (creator parameter, any tip, caller-given mode, tri-state result), with `A'` from the counter corrected from its actual tail; a run's non-evidence blocks end by `p + H − 1` and its evidence by `p + H`; the proposer holds replays that would pass the bound, complete or not. (Proposed DEC-258.)**
  - **The constraint.** To check membership, the validator needs `A` at `p − 1`: the creators of the window `(p − 1 − W, p − 1]`. The counter is corrected to `p − 1` by reading the blocks that left the window since (`parent_set_correction`, DEC-213). Those are retained only down to `S_tail − H` (FR58), so at a direct extension the correction exists iff `p − W ≥ S_tail − H`, that is iff `e ≤ p + H` for an evidence block `e` on the head.
    - Above that, no rewind can rebuild `A` at `p − 1`: a released block's creator is gone, and a replay carries the proposer as creator.
    - Validity must not depend on local retention: the pass and a Ready node must agree (FR63). So the bound must be a protocol rule, or the information must be kept.
  - **Options:**
    - **(a) Ratified.** DEC-238's scoped rewind, generalized (AC8, with `parent_set_correction` measured from the counter's actual tail), plus a validity rule (AC4 rule 4): a run's non-evidence blocks end by `p + H − 1`, and its evidence by `p + H`. The proposer holds replays that would leave no room (AC11), which withdraws DEC-240's lift and DEC-239's complete-package floor exemption.
      - No new state. One rewind helper serves the builder and the validator. The rule is decidable from positions and the locked `H` (Tier 2-like), so the pass and Ready agree.
      - **Why `p + H − 1` for replays:** with a replay at `p + H`, FR58 (`D ≥ S_head − H + 1 = p + 1`) makes every sibling at `p` unswitchable, rule 1 leaves only the proposer able to extend, and its evidence would sit at `p + H + 1`. No valid extension would exist, and the chain would halt for good.
      - **Cost 1 (liveness): removed by D8 (ratified).** Without clean slots, `p` could not be approved whenever every tail drop from completion to `p + H` is obligated. With slots every `H` positions, the evidence always fits (AC11).
      - **Cost 2 (switch residual):** on a switch, retention is measured from the node's own head. A candidate that forks inside `d`'s run (`p < D`) can carry an evidence block `e'` whose `p − W` lies below this node's `S_tail − H`, although FR58 admits the switch. Such a switch is a **local non-switch** by DEC-204 (FR58: "a switch whose references are not all retained does not run"): no delete, no retry loop. Only the proposer can build such a branch (exclusivity), by building twice over its own `d` (one aggregate serves both); an honest proposer never does. Record it in AR-026, and point Stories 6.12 / 6.13 (equivocation) at it.
    - **(b) An event-time deviation record.** When `d` is applied forward (any site), capture `p`, `hash(d)`, the proposer, `m`, the ranked members (396 B), the expected `supporter_vote_sum` (8 B), and a SHA-256 of the expected late-id prefix (32 B). That is about 480 B static. It needs an exact population (`n == r_eff`) so that the prefix length is fixed at `d`.
      - It removes the rewind from validation and the retention bound.
      - Not recommended: the record has no FR23 inverse. Undoing a later deviation `d₂` clears it, and a competing branch that forks inside `d`'s run then cannot be validated. That makes the verdict depend on local history, which breaks FR63, unless about `H/2` records (about 12 KB) are kept.
      - (a) has a gap of the same kind (cost 2), but (a)'s is a non-switch decided by FR58's retention rule, which every node applies the same way to its own head. (b)'s depends on which deviations the node happened to undo.
      - Like 6.6's D4 (b), it is new captured state, which the Project Lead rejected there.
    - **(c) Record only the ranked members** (about 400 B) at `d` and rewind for the votes. This lifts the bound to `e − p < W` (DEC-240 as ratified), but has (b)'s inverse hole for the members. Not recommended.
  - **§0.1:**
    - Rule 1: DEC-238 names this helper for 6.7, and (a) follows it.
    - Rule 3: (b) is the event-time option, but its inverse fails FR23 reversibility (rule 1: DEC-019's "verdict final" and FR63).
    - Rule 2: (a) costs about `2(e − p) ≤ 2H` reads per evidence verification, once per deviation.
  - **KB:** FR27 (the run bounds, the evidence placement, the complete-package floor sentence), FR9 Tier 2/3 lists, FR29 (the hold applies complete or not), FR58 (the switch residual), DEC-240 amended (lift withdrawn; residual restated), DEC-239 amended (floor exemption withdrawn), DEC-238 (generalized: creator parameter, tri-state, any tip, the correction from the counter's tail), operating model I-11 / I-15 / I-50.
- **D2 — RATIFIED (Project Lead, 2026-11-18, option (a) and the accepted mark, generalized): where evidence content is verified, the accepted mark, and the value of unverified evidence. (Proposed DEC-259.)**
  - **Sites:** the FR9 Tier-3 sites only (AC6): direct extension, stored child, FR23 forward replay and the FR3 pass. There is no verification at side connect.
  - **The mark (generalized at ratification):** a RAM-only `BlockEntry` bit (bit 6, unused), "signatures accepted". It covers every Tier-3 signature check of the block (transaction signatures, the evidence check, later Epic 7's UTXO input signatures), not only the evidence. Bit 5 (creator signature) stays separate because three states are needed: nothing / creator only (Tier 1, prepass) / all; one marker sets both. It is set at commit, including the pass's trusted acceptance, so that an aborted switch's restore and later walks do not judge the block again (13–52 s each). §0.1 rule 3: the verdict is known at the event, and the bit costs no byte.
  - **The value, options:**
    - **(a) Ratified:** the claimed `supporter_vote_sum` for every type-4 block, as FR21 says. A junk claim costs a switch attempt and is then deleted (DEC-168). Residual AR-026.
    - **(b)** 0 until verified. Rejected: a real approval on a side branch would practically never outweigh the active branch, so FR22 would practically never switch to it (FR28 needs the pair to compete).
    - **(c)** Verify side evidence at connect when its `p − 1` is on the active chain (the rewind's sibling mode), and count its value only then. This moves 13–52 s of CPU into every side-evidence intake, including junk, and still needs (a) for deeper forks. Not recommended: it adds a Tier-3 site FR9 does not have, for a cost the switch pays anyway when it matters.
  - **KB:** FR21 (claimed until Tier 3; DEC-143's "never unvalidated" corrected), FR9 Tier 3 (the accepted mark), AR-026, the operating model's blocks table (flag bits).
- **D3 — RATIFIED (Project Lead, 2026-11-18, option (a)): "validated evidence" for the FR12 stop and the proposer's discard means "on the active chain"; the proposer's own held evidence that descends from its `d` also releases its accumulator. (Proposed DEC-260.)**
  - **Today** (DEC-239): on the active chain **or** signature-verified, with no content check and no ancestry check (AR-025).
  - **Options:**
    - **(a) Ratified:** active-chain evidence only (AC10). It is content-validated (Tier 3, or the pass's trusted zone) and descends from the active `p − 1` by construction, so the ancestry scoping that deferred-work `:643` asks for comes free.
      - The proposer's own release also counts its own held evidence that descends from its `d`, so that a side-admitted own evidence block ends the accumulator and the builder (AC10).
      - Cost: a real evidence block on a side branch stops support only after FR22 switches to it. Until then supporters may send supports that will not be used, which is harmless.
      - AR-025 is closed; DEC-239 and FR12 are amended.
    - **(b)** Keep signature-verified side evidence and add an ancestry check plus D2 (c)'s connect-time verification. Rejected with D2 (c).
  - **KB:** FR12 resolution stop, FR27 lifecycle, DEC-239 amended, AR-025 closed, operating model I-49.
- **D4 — RATIFIED (Project Lead, 2026-11-18/19): the run rules run at intake for every block whose parent is held, at connect otherwise, and in every forward step; detection is option (c), an `active_open_run` field with an exact rule-derived inverse, plus the header walk for side blocks and the pass anchor. (Proposed DEC-261.)**
  - **Where:** at intake for every block whose parent is held (direct and side), and in every forward step (AC4). FR16 lists exclusivity as intake-time exact evidence. FR9 Tier 1 names only the direct extension. I-11 says T1 / T2 / pass. All three are reconciled to "at intake when the parent is held; at connect otherwise; in every forward step".
  - **Also new: evidence placement** (AC4 rule 3). No rule today requires a type-4 block to close an open run or to name its `d`. Without it, a type-4 block can sit anywhere, and the FR21 value arm would count it.
  - **Detection, options:**
    - **(a)** A bounded header walk everywhere: at most `H + 1` reads; exactly 1 per admitted block in the normal case. No new state. Not taken as the only mechanism: with deviations rare, its whole cost falls on the normal case (about 1 ms a block, estimated), which (c) removes for 4 B; it remains for side blocks and the pass anchor.
    - **(c) Ratified: `active_open_run: u32`**, the active chain's open deviation sequence (AC4). Kept at event time from the applied or undone block's own bytes. Its inverse is exact by the rules: no deviation starts inside a run, and the evidence names its `p`. 0 reads on the hot path; it also replaces the pass's and the walk's per-site state; 4 B. The header walk remains for side blocks and the window-anchored pass anchor (trusted while unknown). The Project Lead's question on the deviation's rarity weighed it: a rare event should not cost a read on every block when an exact 4 B field removes it.
    - **(b)** A RAM flag bit (bit 7) "inside an open run", set at insertion from the block's own header and the parent's bit. Zero reads, but it must be computed on every path that inserts or connects a block (intake, restart load, side connect, orphan adoption). The orphan case needs the parent's bit, which is not known until the parent arrives. It is also the last spare bit, which 6.12 / 6.13 may need.
  - **§0.1 rule 2:** (a) costs one header read per admitted block, about one every 15 minutes at the default interval, plus at most `H` inside a run. Bounded and small.
  - **KB:** FR9 Tier 1 / Tier 2 lists, FR16, FR27 (placement, end point at the evidence), operating model I-11.
- **D5 — RATIFIED (Project Lead, 2026-11-19, the hybrid): the FR3 pass checks an evidence block exactly on a genesis-anchored segment, and on a window-anchored one when the window at `p − 1` lies in the segment (`p − W ≥ a`, positional) and the roster, every node's vote and every marked signer's key are seeded at `p − 1` (run time, DEC-177's predicate); otherwise it is trusted. `A'` comes from `build_active_set` anchored at `p − 1`. (Proposed DEC-262.)**
  - **Options:**
    - **(a′) Ratified, the hybrid (AC7):** the window condition by position; the vote and key conditions at run time from the pass's existing seed state. This follows DEC-177's per-node, run-time trust, and checks the segment's recent top about `H` blocks exactly when seed sources are dense. Worst case: (a)'s bound. Cost: one O(`MAX_NODES`) scan per evidence block.
    - **(a) A static bound, not taken:**
      - Genesis-anchored segments: always exact.
      - Window-anchored segments: exact when `p − 1 ≥ a + H + W − 1`, trusted below that. With a segment of about `W + H` blocks this is almost only its top block.
        - The subgroup is trusted in the first `W` positions (DEC-192).
        - Votes are seeded only from sources at or after `a + H` (DEC-177 / DEC-210), and FR50 guarantees every node's latest source only within the last `W` blocks.
        - Trusted evidence gets the "signatures accepted" bit at its commit.
      - `A'` comes from `build_active_set` anchored at `p − 1` (at most `W` reads per evidence block, no correction).
      - Votes come from the generalized rewind.
    - **(b)** Keep the active-set counter during the whole pass. That means event-time maintenance (§0.1 rule 3), but a second maintenance path for the window counter in the pass, used only for evidence blocks (rare). Not recommended.
    - **(c)** Trust every evidence block in the pass. Rejected: FR3 requires every FR6 invariant checked where it is checkable.
  - **KB:** FR3 (the evidence's exact / trusted rule on window-anchored segments), ADR-015 `:40` and DEC-192 (the vote and key conditions at run time, worst case `a + H + W − 1`), operating model I-15.
- **D6 — RATIFIED (Project Lead, 2026-11-19, option (a)): verify inline at Tier 3, in its own frame after the cheap checks; measure per scheme; if a BLS root needs a larger Core 1, bring the numbers (Core 1, nodes lost) to the Project Lead before re-fitting. (Proposed DEC-263.)**
  - **Options:**
    - **(a) Ratified:** inline, in its own frame after the cheap checks (AC5 order, AC12). Measure per scheme. If a BLS root passes its Core 1 gate, raise that Core 1 and re-fit `MAX_NODES`.
      - One code path, no new state, no new deadline.
      - Cost: under BLS, possibly a larger Core 1 and fewer nodes (the profiles have no slack). Blocking calls of 13–52 s once per evidence block per node.
    - **(b)** Defer: a direct-extension evidence block is admitted Stored, and `on_tick` (about 1 KB root) runs its Tier 3 as an already-stored child of the head. This needs a pending marker (the stored-child path exists, but nothing drives it from `on_tick` today), FR46 has no deadline for it, and a switch walk under `receive_block` would still verify inline. Not recommended unless (a)'s measurement shows a BLS Core 1 increase the Project Lead will not accept.
  - **KB:** system constraints §2.1 (the per-evidence CPU cost), §3.2 / §3.4 (Core 1, profiles, if they move), DEC-137 / DEC-254 notes, AR-026 (CPU residual).
- **D7 — RATIFIED (Project Lead, 2026-11-19, option (a″)): clamp each evidence block's value at the build constant `VALUE_CAP`, so branch values cannot overflow; no protocol rule (AC9). (Proposed DEC-264.)**
  - **The gap.** Branch-value sums are unchecked `u64` additions, proven safe by `MAX_BLOCKS · u32::MAX ≤ u64::MAX` (`api.rs:7079`). The FR21 arm adds a `u64` claim, and D2 (a) counts it before Tier 3.
  - **Where values are kept:** only in Ready, where the configuration is durably locked (side judgment and promotion are gated on Ready, `:2502-2512`; FR2 in collecting ranks by segment length and tip hash, not value). The one exception is the FR3 pass's `window_value` (`:5041`), which a first-time joiner sums before its lock (`:4205`, `:4243`).
  - **Options:**
    - **(a″) Ratified:** the per-block clamp `min(supporter_vote_sum, VALUE_CAP)` with `VALUE_CAP = MAX_AGGREGATED_SIGNATURES · MAX_NODES · (u32::MAX + u16::MAX)`, plus the compile-time proof `MAX_BLOCKS · VALUE_CAP ≤ u64::MAX`.
      - It never touches an honest value (check 18).
      - Its inverse is exact, because the value is a pure function of the bytes.
      - It also covers the tentative pass sum, with no special case.
      - Cost: one `min`, 0 B.
      - Junk above the cap ranks at the cap until the switch's Tier 3 deletes it (AR-026, unchanged). Builds with different `MAX_NODES` can rank junk differently, never honest blocks.
    - **(a) A Tier-2 protocol bound with `max_node_count`.** Not taken. It would need a special case for the tentative pass, a chain-config-derived rule cannot invalidate before the lock (FR9), and it adds nothing against a crafted claim just below it.
    - **(b)** Saturating sums. Rejected: a saturated sum has no exact inverse, so the tail step and the FR23 undo (`−=`) would drift (FR21 incremental maintenance, §0.1 rule 2).
    - **(c)** Checked sums, with an overflowing branch left unranked. Rejected: a new failure path at every value site, for a value no honest block can carry.
    - **(d)** `u128` sums. Not taken: about 330 B of RAM (the 40 `chain_heads` entries and the active value) and slower arithmetic on M0+, where the BLS profiles have no slack.
  - **KB:** FR21 (the clamp; honest values unaffected), the architecture's branch-value arithmetic note and the build-profile bound (system constraints §1).
- **D8 — RATIFIED (Project Lead, 2026-11-18): `W`-aligned clean slots, `K = H`; the creator waits at a slot without clean content. (Proposed DEC-265.)**
  - **The problem.** Obligated tail drops force replays, and a replay that carries UTXOs forward is itself obligated `W` blocks later. Runs of obligated drops therefore reproduce with period `W` and can grow until an evidence block no longer fits by `p + H` (D1). A head-only rule ("insert a clean block when needed") cannot work: when the dropping tail block is obligated, the new block must be its replay and cannot be clean. The rule has to look at the tail and the head together.
  - **The rule (AC4 rule 5):** a block at `s ≡ H − 1 (mod H)` is clean (approval evidence, or a transaction block with no registration and no UTXO output). Its drop is `s − W`, which is in the same class because `H | W` (check 21), so a slot never meets a due replay. The invariant holds by induction from genesis. Every `H` consecutive drops include a clean one.
  - **`K = H`** (no new parameter). The cost: about 2 % of block positions at the defaults (`W = 500`, `H = 50`) cannot carry UTXO-creating transactions; at worst about `H − 1` paced replays (ID 27, 5 min each) precede an evidence block.
  - **Creator side (Story 8.3, with 9.4):**
    - at a slot, FR45's triggers count only slot-eligible (clean) transactions;
    - with none, the creator waits exactly as with an empty mempool (no empty block is emitted for the slot);
    - 9.4's balance-seed smoothing never schedules a seed at a slot (a slot never has a due replay anyway);
    - Story 8.5 settles how the grace schedule treats a slot that waits for clean content, consistently with "as if the mempool were empty".
  - **Consequence to record (8.3):** a workload made only of UTXO-creating transactions pauses at each slot until a clean transaction (for example a node transfer) arrives. The Project Lead accepted this: the node waits as it would with no transactions at all.
  - **KB:**
    - FR48 / FR45 (the slot rule, the creator's wait);
    - FR9 Tier 2 list;
    - configuration spec §6 check 21 and ID 30's row;
    - operating model (a new invariant row for the slot, built by 6.7; the creator side owned by 8.3);
    - system constraints §2 / §5 (the 2 % capacity at the defaults);
    - DEC-240 note (residual removed).

## Tasks / Subtasks

- [x] **Task 1: KB ratification change (after D1–D7 are ratified; D8 is).** In `moonblokz-info`, on its own branch and PR (`kb/story-6-7-ratification`). A general-purpose subagent may do it; review its diff.
  - [x] 1.1 Decision register:
    - DEC-258..265 (D1–D8);
    - amendment notes on DEC-143 (claimed value, clamped at `VALUE_CAP` by D7), DEC-192 (the evidence's vote and key conditions at run time in the pass, D5), DEC-238 (generalized), DEC-239 (validated = active; the complete-package floor exemption withdrawn), DEC-240 (lift withdrawn; residual restated);
    - AR-025 closed (`moonblokz-algorithmic-risk-register.md:45`), AR-026 added (the D2 switch-attempt cost, the D6 CPU residual, D1's switch residual).
  - [x] 1.1c D2's mark: a DEC-157 note (bit 5 creator signature, bit 6 every Tier-3 signature check; one marker sets both); the architecture's `BlockEntry` flags row.
  - [x] 1.1b D8 (ratified): DEC-265; PRD FR48 and FR45 (the clean-slot rule, the creator's wait); configuration spec §6 check 21 and ID 30's row; a new operating-model invariant row (the slot, built 6.7; creator side 8.3); system constraints (about 2 % of positions at the defaults); DEC-240 note (residual removed).
  - [x] 1.2 PRD:
    - FR27: run bound, evidence placement, end of exclusivity at the evidence, Tier 1 / Tier 3 lists, exact framing;
    - FR9: Tier 1 / 2 / 3 lists (the run bounds and the slot rule at Tier 2), the accepted mark; and FR9 Tier 3's "evidence size bounded by `MAX_AGGREGATED_SIGNATURES`", which is byte-decidable and so Tier 1 by DEC-011 (`:23`);
    - FR16: tier wording;
    - FR21: the claimed value;
    - FR12: the resolution stop on active evidence only;
    - FR3: the evidence exact zone;
    - FR6: list `m`, `supporter_vote_sum` and the late list next to membership / aggregate / count;
    - FR29: the hold applies complete or not;
    - the FR-index digests; a Provenance bullet.
  - [x] 1.3 Operating model:
    - I-11, I-15, I-36 (the Tier-2 "approval threshold" is vacuous: `required_support` is the locked literal, refused at acceptance by check 3);
    - I-49 (AR-025 closed), I-50, I-51 (6.7's share of the exclusions: none until 7.2, DEC-184);
    - §4.2 Tier 1 summary (`:67`, exact framing missing);
    - §7.2 step 3, §7.6 steps 6–7.
  - [x] 1.4 ADR-015 `:40` and `:80` (`n ≥ r_eff` accepted; the proposer writes exactly `r_eff`).
    - Algorithm doc §9: verification also on the direct extension, not only "chain-switch reconciliation or processing-pass time".
    - Configuration spec §6 check lists `:359`, `:363`, `:368` (check 20).
    - Architecture §6.5 `:711`: the rewind is also reached from Tier 3 under `receive_block`, which supersedes "never from `receive_block`" for the validator.
  - [x] 1.5 `epics.md`:
    - the 6.7 notes (D1–D8; the DEC-143 sentence corrected; the "Tier 1 built in 6.6" over-claim: the bits-beyond-`m` check is 6.7's);
    - the Epic 6 header's stale "NOT present in chain-types" paragraph (`:1039`) and the E6-7 row's stale cites (`:1063`);
    - 8.3 / 8.4 (the hold applies to complete packages; the builder's tip bound);
    - 9.4 (the obligation-run residual).
  - [x] 1.6 **Adjacent stale text** (governance cleanup; flag each in the PR):
    - deferred-work `:636` ("no trailing bytes" vs padding) is resolved by DEC-256: close it;
    - the DEC-137 "24 KB" comment in `recover_from_failed_pass` (`api.rs:4614-4618`) against the 32 KiB Core 1 (code comment, fixed in Task 7);
    - FR27's "little-endian" next to the Schnorr aggregate's big-endian `count`: state that the aggregate keeps the crypto lib's serialization.
- [x] **Task 2: Baselines and branches.** Check every repo against the baselines above and run each suite once (blockchain 471). Branch `story-6-7-evidence-validation` off `main` in configuration, chain-types and blockchain (and vote, only if a change proves necessary). No worktree; open every PR against `main` (no stacked PRs).
- [x] **Task 3: Configuration checks 20 and 21 (AC1; D8).**
- [x] **Task 4: chain-types readers (AC2).**
- [x] **Task 5: Tier 1 bits-beyond-`m`, the run rules, `active_open_run` and the clean-slot rule (AC3, AC4; D4, D8).**
- [x] **Task 6: Shared-code refactor (AC8; D1).** The 6.6 suite stays green unchanged, apart from AC11's flips and the D3 / D4 conversions of about ten 6.4–6.6 tests (renamed in the code review), which belong to Task 8.
- [x] **Task 7: `judge_evidence`, the Tier-3 sites, the accepted mark, the pass (AC5, AC6, AC7; D1, D2, D5).**
- [x] **Task 8: FR21 value arm, the stop / discard on active evidence, the proposer bound (AC9, AC10, AC11; D2, D3, D1).**
- [x] **Task 9: Tests, gates, footprint and KB built status (AC12, AC13).**
  - Footprint JSON `story-6-7-review.footprint.json` per scheme; Core 1 / profile re-fit if needed (D6).
  - KB built status: I-11, I-15, I-49, I-50 rows; §7.6 step 7; DEC-143 / DEC-195 / DEC-216 / DEC-241 / DEC-242 / DEC-243 / DEC-257 built; the D-rows.
  - Run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` after setting the story to `done`; it must report no finding that names 6.7.
  - `deferred-work.md`: resolve or re-own, and add new items as found:
    - `:405` (the E6-7 pending note);
    - `:465` (branch values on unvalidated fields: the evidence part now claimed, bounded and walk-checked, D2 / D7);
    - `:607` (signer distinctness, AC5 step 3);
    - `:630` / `:650` (DEC-240 residual, superseded by AC11);
    - `:636`;
    - `:643` (AR-025, AC10);
    - `:649` (ranks ≥ 8);
    - `:651` (switch with an accumulator).
  - Update `sprint-status.yaml`.
  - Draft PRs per repo.

### Review Findings

Code review 2026-11-19, chunk 1 of 2 (production code; three layers: Blind Hunter, Edge Case Hunter, Acceptance Auditor). 1 decision-needed, 15 patch, 1 defer, 14 dismissed.

- [x] [Review][Decision] `reentry_due` (1 B field) vs surfacing `RestoreFailed` as a return value — AC5 / AC8 say the verdict "surfaces to the root" (`EvidenceVerdict::RestoreFailed`); the code uses an event-time flag consumed by the root, which adds 1 B of state (+8 B static RAM total against AC12's +4 B) but needs no new variant through `Extension`, `ChildStep`, `AdmitError` and the pass — resolved (a), keep the flag (Project Lead 2026-11-19); AC12 records +8 B
- [x] [Review][Patch] A window-anchored pass resolves `d` before the D5 position test, so an evidence whose `d` lies below the anchor is a local fault on every retry instead of trusted [moonblokz-blockchain/src/api.rs judge_evidence]
- [x] [Review][Patch] `judge_head_extension` passes `u32::MAX` as `counter_tail` when the tail entry is missing, which `evidence_members` reads as the FR3 pass and so rebuilds and invalidates the Ready active set [moonblokz-blockchain/src/api.rs judge_head_extension]
- [x] [Review][Patch] `evidence_members` uses the counter outside the pass without checking it is valid; an invalid counter gives a wrong `A'` and an `Invalid` verdict [moonblokz-blockchain/src/api.rs evidence_members]
- [x] [Review][Patch] `reentry_due` is set in the FR3 pass too (a second, spurious re-entry), is not consumed at the end of `initialize_from_storage`, and a nested re-entry's switch can set it again after the root cleared it [moonblokz-blockchain/src/api.rs judge_evidence, receive_block, initialize_from_storage]
- [x] [Review][Patch] `holds_own_evidence` counts any held type-4 descendant of `d`, including one stored unjudged after a walk fault; require the local node as its creator [moonblokz-blockchain/src/api.rs holds_own_evidence]
- [x] [Review][Patch] `late_room` and `r_eff = ⌊m/2⌋ + 1` are computed twice (builder / validator, accumulator `open` / validator) against AC8 items 6–7 [moonblokz-blockchain/src/api.rs, src/approval.rs]
- [x] [Review][Patch] D5's vote-seeded condition reads the seed sources at the tip, not at `p − 1`: a node whose latest source lies in `[p, e − 1]` may be judged on an inexact vote; treat it as unknown (trusted) [moonblokz-blockchain/src/api.rs judge_evidence]
- [x] [Review][Patch] Stale comments the story names: the `_` arm of `derive_block` ("unbuilt"), the `stamp_payload_type` forward tag, `recover_from_failed_pass`'s "24 KB" [moonblokz-blockchain/src/api.rs, src/blocks.rs]
- [x] [Review][Patch] `deviation_sum`'s `None` mixes an engine refusal (local) with an overflow (evidence); the validator maps both to `EvidenceVoteSum` [moonblokz-blockchain/src/api.rs deviation_sum, judge_evidence]
- [x] [Review][Patch] The at-tip step keeps reading late entries after the `p − 1` step has found a verdict [moonblokz-blockchain/src/api.rs judge_evidence]
- [x] [Review][Patch] Header-walk faults skip every rule: `deviation_run_at` reports genesis as unknown (it is never in a run), `tier2_check` connects a block whose walk failed (should stay Stored, local), intake skips the slot rule on a walk fault [moonblokz-blockchain/src/api.rs deviation_run_at, tier2_check, tier1_admit]
- [x] [Review][Patch] `signatures_accepted` was inserted between `verify_tx_signature`'s doc comment and its `fn` [moonblokz-blockchain/src/api.rs]
- [x] [Review][Patch] Doc scope: `Tier1Failure::DeviationRun` and `deviation_run_at` still say "outside Ready" / omit Ready intake on a Stored parent; `slot_rule`'s `h > 1` filter and a broken doc line [moonblokz-blockchain/src/staged_validation.rs, src/api.rs]
- [x] [Review][Patch] The builder writes `supporter_vote_sum` at a literal offset although `APPROVAL_SUPPORTER_VOTE_SUM_OFFSET` is exported for it [moonblokz-blockchain/src/api.rs build_evidence_block]
- [x] [Review][Patch] `Projected` derives `Clone, Copy, PartialEq, Eq` with no consumer (§0); the pass's `Projection` reads the anchor's sequence three times [moonblokz-blockchain/src/api.rs]
- [x] [Review][Defer] `last_node` (the `deviation_sum` / `is_late` range) is read at the builder's head (the DEC-200 sibling case) and at the validator's tip; a registration inside `d` widens it on one branch, which can change `k` only for zero-vote ties with a zero-vote proposer [moonblokz-blockchain/src/api.rs] — deferred: the range at `p − 1` needs `node_info`'s watermark there, which the rewind does not restore

Dismissed (14): the `VALUE_CAP` DoS lever and build-dependent junk ranking (ratified D2 / D7, AR-026); bit 5 on trusted acceptance and the merged trusted / verified bit (ratified, Project Lead 2026-11-19); config-derived rules in the pass under the preloaded candidate configuration (recorded precedent); `h == None` in the pass (the pass needs a configuration); `run_before` after a trusted-zone commit (beyond FR58's switch depth, never undone); `holds_own_evidence` scan cost and not comparing `p` (the first evidence closes the run); stack of `verify_evidence_aggregate` (measured, D6); test seams in production functions (project pattern); `deviation_run_at` read cost and a cached creator (ratified D4 field); configuration `w + 2·h` (u32 values widened to u64) and `2·r − 1` (r ≥ 1 by check 2); unvalidated late ids at the tip (`accumulated_vote_of` returns 0 out of bounds; the short-circuit is a patch); the late-list check as predicates rather than the builder's insertion (no second copy of the insertion, AC8 item 5); `header_at` kept as a wrapper of the one reader; the slot rule's balance outputs (DEC-265 says "no UTXO output").

Code review 2026-11-19, chunk 2 of 2 (test code; three layers; the Edge Case Hunter measured line coverage with `cargo llvm-cov`). 0 decision-needed, 18 patch, 7 defer, 15 dismissed.

- [x] [Review][Patch] The D5 seed-source arm is never true in a test: the review delta made `seeded_from_zero` trusted (node 2's source is `d`), so no case is exact through `(vote_seed_from..p)`, and `seeded_from_one` no longer fails one condition alone; use `first_segment_registration = 2` (node 2 registered in the segment, nodes 0 / 1 through their sources) for the exact case and its single-condition variants (AC7) [api.rs a_window_anchored_pass_checks_its_exact_zone]
- [x] [Review][Patch] Test names that now assert the opposite: `no_support_with_another_creator_above_p`, `a_foreign_creator_above_the_deviation_defers_the_subgroup_half`, `a_deep_deviation_defers_only_the_subgroup_half`, `open_refuses_another_creator_above_the_parent`, `the_builder_refuses_a_resolved_or_foreign_branch`, `a_complete_package_outlives_the_bound` (AC11 asks for its rename), configuration `the_horizon_divides_the_window_and_is_at_least_two` (H ≥ 3)
- [x] [Review][Patch] `a_local_fault_leaves_the_evidence_unjudged` faults `d`'s header, which `check_run_rules` reads first, so `judge_evidence`'s own `d` read fault (coverage 0) is never reached; give the run rules their read and fail the next one [api.rs]
- [x] [Review][Patch] N23's doc says the continuation retries the stored evidence and is refused; the root skips the continuation while `reentry_due` is set (coverage 0 at the loop guard) [api.rs a_failed_restore_in_the_evidence_check_reenters_at_the_root]
- [x] [Review][Patch] The late-list predicates never decide a refusal alone: an id above `last_node`, a non-late id, a gapped prefix (each with the right `late_count`) [api.rs, AC5 step 3]
- [x] [Review][Patch] The pass's own counter fault (`build_active_set_over` leaves the set invalid) is untested; a pass projection with a window read fault gives `Err(None)` [api.rs evidence_members]
- [x] [Review][Patch] `slot_rule`'s `all()` is tested only on one-element lists: a slot block with a clean transfer and a registration, and a complex with a balance and a UTXO output, are unclean [api.rs]
- [x] [Review][Patch] Configuration: check 21's loops assert only `is_err()` (check 15 refuses most of those pairs), and an absent `block_size_limit` with `r = MAX_AGGREGATED_SIGNATURES` is not pinned against check 20 [moonblokz-configuration src/tests.rs]
- [x] [Review][Patch] AC10's ancestry condition is untested: `an_evidence_on_another_fork_stops_nothing` plants node 4's evidence, which the creator check already skips; the local node's own evidence on another fork must not release [api.rs]
- [x] [Review][Patch] The unknown run state's evidence-settles arm (coverage 0) and the pass's `run_unknown_below = a + H` are not pinned; the trusted case would pass with unknown treated as no run [api.rs an_unknown_run_state_trusts_rules_one_to_four]
- [x] [Review][Patch] AC13.4: no validator test refuses a swapped signer order under Schnorr (BLS aggregation is order-free, so `cfg(feature = "schnorr")`) [api.rs]
- [x] [Review][Patch] `run_violations`' deviation-form case does not isolate rule 2's `first_voted == creator` from `cv == 0` (its `cv` is not 0) [api.rs]
- [x] [Review][Patch] `a_failed_restore_in_the_pass_marks_no_reentry` has no positive control: the same budget under `ready_projection` sets the flag [api.rs]
- [x] [Review][Patch] `an_unreadable_ancestry_still_judges_the_slot_at_intake` checks only that the clean block is held (assert Stored, off chain, unmarked); `a_foreign_evidence_above_d_does_not_release`'s doc names a walk fault the test does not make [api.rs]
- [x] [Review][Patch] `a_wrong_aggregate_is_refused`: `aggregate[1] += 1` can overflow, and the Schnorr comment claims a Tier-1 refusal the test does not tell apart [api.rs]
- [x] [Review][Patch] Test docs that do not match their bodies: `evidence_verdicts_are_replay_deterministic` (no late-value case), `fr2_active_length_is_the_configured_w_not_the_capacity` (fourteen slots), `fr22_admissibility_follows_the_w6_window` (#107), `test_horizon` ("compile time"; `w ≥ TEST_W` returns 8 for any `w`), `only_an_active_evidence_stops_the_accumulator` (one case per test; the unused `verified` column), `a_ready_node_refuses_unclean_content_at_a_slot` ("the same registration") [api.rs]
- [x] [Review][Patch] Scratch-entry helpers differ: the `judge` closures in `an_unknown_run_state_trusts_rules_one_to_four` and `run_rule_reads` omit the payload type (the walk's RAM flag); two "no fault" sentinels (`u32::MAX` / `NONE_REF`) [api.rs]
- [x] [Review][Patch] Records: AC1 / AC4 rule 5 still say `H ≥ 2`; Completion Notes and deferred-work list non-Ready `DeviationRun` as not constructible (`a_tentative_intake_judges_only_rules_one_to_three` constructs it); Task 6's "unchanged apart from AC11's flips" omits the D3 / D4 conversions; deferred-work :651 (a switch with an open accumulator) is not re-owned; review patch 2 (a missing tail) has no test and is not constructible in Ready [story, deferred-work.md]
- [x] [Review][Defer] No real window-anchored FR3 pass judges an evidence block: the D5 zones and the trusted acceptance's bit 6 are tested only through `judge_on` with hand-built projections — deferred: needs a restart over a window-anchored segment holding `d` and its evidence
- [x] [Review][Defer] AC6 / AC4 site matrices: invalid evidence as a stored child, the walk's descendant deletion, the pass's local-fault path; every rule on the FR23 walk and at side connect; rule 4 on the walk (`p + H`, `p + H + 1`) — deferred: the units and the direct-intake path pin each rule; the remaining sites share the code
- [x] [Review][Defer] `reentry_due` on the continuation loop and on the switch walk (`compare_and_switch`'s new arm) is not exercised — deferred: needs a restore failure on a stored child or mid-walk
- [x] [Review][Defer] AC11's required test (a run with `H − 1` obligated drops after `d`, the evidence at the slot `≤ p + H`) is missing — deferred: needs a `W`-aligned fixture with obligated drops; the slot rule's acceptance of an evidence and the `p + H` bound are pinned separately
- [x] [Review][Defer] `tier2_check`'s walk-fault arm never refuses an unclean slot block (all hits clean) — deferred: needs a side block at a slot over an unreadable ancestry
- [x] [Review][Defer] `fr23_tail_advances_wait_for_the_commit` still lacks the failure after the ancestor's own release, though the fourteen-slot backend now has room
- [x] [Review][Defer] The `MaybeUninit` + `init` + `assume_init` harness is copied eight times, each building a discarded `test_backends()` storage, with two configuration sources (`ready_genesis_w6` vs `new_w6_chain`)

Dismissed (15): `open_refuses_past_the_horizon` / `no_support_after_the_head_advanced_past_the_horizon` with two refusal causes (since D1 an active chain reaching `p + H` above `d` holds its evidence: the causes coincide by construction); `support_chain` vs `proposer_chain` identity (deterministic fixtures, the head check pins it); `step_reason` before `receive` (it inverts an accepted derive, and D1 restores a refused one); the foreign evidence's borrowed payload (the release is RAM plus header by design); `r as u8` (`MAX_AGGREGATED_SIGNATURES` < 256); the registration counter scope (`verify_tx_signature` counts node transfers and registrations); `n5`'s credit comment (it describes the state after the switch); `assert_same_nodes` (it compares every observable `node_info` field, remapping slot pointers); `snake_drive_past_w`'s precondition on a twin (deterministic fixture); the node-0-signed transfers (the initializer is node 0); `0..16` loops (the 16-entry table, not the storage slots); stack pressure (green on all three schemes); the seams (`thread_local`, `#[cfg(test)]` increments); late-list truncation (N17), the `|A'| ≥ 9` fixture, N27's empty correction and the unreachable defensive branches (`|A'| = 0`, the `u`-heads guard, overflow, keyless signers, a bit at rank `≥ m` after Tier 1), already recorded in deferred-work; `reenter_collecting → NONE` (N38, recorded equivalent).

## What does not exist (do not assume it)

- **Any Tier-3 evidence check.** The `_` arm of `derive_block` (`api.rs:5292-5298`) applies an evidence block's vote effects and checks nothing. The second node in `the_evidence_block_carries_the_approval` (`:22551`) admits the evidence unvalidated today.
- **The bits-beyond-`m` Tier-1 check.** Framing counts those bits (`block.rs:381-382`), and nothing refuses them (`staged_validation.rs:322-325`). The epics text "built in Story 6.6" over-claims.
- **Any FR27 run rule on incoming blocks.** Any creator may extend a deviation, in any header form, and a type-4 block may sit anywhere.
- **A way to tell "above a deviation" from RAM.** `BlockEntry` holds no creator or first-voted node (`blocks.rs:94-105`); only the 2-bit payload-type code.
- **A validator-usable projection.** `vote_projection` enforces `creator == local_node_id` (`:3961`, `:3976`), requires `tip == head` in the direct case, and re-enters collecting inline on a failed restore (`:3993-3999`). `ranked_subgroup` requires `creator_d == local_node_id` (`:3589-3590`). `post_deviation_header` hard-codes `local` (`:3866-3884`).
- **An active-set counter in the FR3 pass.** It is built at ready entry only (`build_active_set` `:7417`).
- **A `supporter_vote_sum` reader, or any `ApprovalView` reader besides `deviation_sequence()`.**
- **The FR21 approval arm.** `block_value` is `consumed_votes` for every type (`branch_value.rs:31-33`).
- **An "evidence verified" mark.** Bit 5 is the creator signature (DEC-157); bits 6–7 are free.
- **Check 20.** `required_support` is captured only as a bool and `block_size_limit` not at all in `accept_content`'s pass 2.
- **Signer-distinctness checks in the crypto lib.** Neither `aggregate_signatures` nor `verify_aggregated_signature` refuses a repeated key (`moonblokz-crypto-lib/src/lib.rs:340-343`, `:357-358`).
- **Late-node exclusions.** They are 7.2's (DEC-184): the builder and the validator both compute `A` and the order without them, which is consistent between nodes until 7.2.

## Dev Notes

### Existing code to reuse (`main` = `a16b37e`)

- **Tier 1 / intake:** `tier1_gate` `staged_validation.rs:267` (type switch `:314-327`, DEC-256 `:335-337`), `Tier1Failure` `:104`; `tier1_admit` `api.rs:2316` (parent resolution `:2349-2350`, creator signature `:2365-2387`, `insert_at` `:2473`, the head-extension judge `:2478-2495`); `intake::classify_block` `intake.rs:109`, `tier1_admit` mapping `:210-214`.
- **Shared step:** `validate_and_derive_block` `:5066`, `derive_block` `:5104` (type arms `:5167-5299`, I-09 `:5323-5333`), `commit_block` `:5359`; `judge_head_extension` `:6054`; `apply_stored_child` `:7225`; `ProcessingError` `:524`, `ValidationReason` `:563-653`, `is_evidence` `:834`.
- **Switch:** `compare_and_switch` `:6399`, `switch_toward` `:6483`, `promote_replayed` `:6899`, `abort_switch` / `restore_original` `:6956-7000`, `RestoreFailed` `:7012-7025`, the FR21 cross-check `:6574`.
- **Pass:** `drive_dominant_chain_acquisition` `:4157`, `run_processing_pass` `:4757` (forward loop `:5001-5045`), `recover_from_failed_pass` `:4573`, partial projection `:4966-4980`, `establish_snake_chain_window` (floor) `:7405-7409`, `build_active_set` `:7417`.
- **Approval (6.4–6.6):**
  - `approval.rs`: `support_message_bytes` `:130`, `subgroup_seed` `:70`, `node_value` `:83`, `subgroup_size` `:95`, `ActiveSetCounter` `:479` (`in_set_at_parent` `:574`), `MAX_SUBGROUP` `:614`, `ApprovalAccumulator::open` `:680`, `test_seams` `:776` (`VERIFICATIONS`, `PAYLOAD_ROOM`).
  - `api.rs`: `APrime` `:412`, `registered_key` `:2886`, `approval_live` `:2898`, `approval_live_ram` `:2913`, `approval_live_reads_with` `:2945`, `holds_evidence_at` `:2961`, `evidence_deviation` `:2987`, `on_chain_support_holds` `:3002`, `evaluate_support` `:3204` (step 6 `:3307`), `active_above` `:3364`, `creator_block_at` `:3405`, `in_subgroup_at` `:3455`, `parent_set_correction` `:3507`, `ranked_subgroup` `:3567`, `build_evidence_block` `:3688` (room `:3705-3712`, closure `:3737-3800`), `deviation_votes` `:3825`, `aggregate_supports` `:3836`, `post_deviation_header` `:3866`, `vote_projection` `:3911`, `vote_step` `:4015`, `approval_step` `:4060`, `header_at` `:4124`, `circulating_currency_at` `:4117`.
- **Window / config:** `ancestor_at` `:7255`, `verification_horizon` `:8339`, `enforceable_block_size_limit` `:8431`.
- **Vote:** `grown` `:261`, `apply_block` `:331`, `undo_block` `:437`, `check_header` `:530`, `accumulated_vote_of` `:582`, `ranks_above` `:594`, `top_creator` `:618`, `key_above` `:714`.
- **Crypto:** `AggregatedSignatureTrait::new` (parses from the front, refuses `count` 0 / > 50 / short, BLS invalid points), `PublicKeyTrait::new` (validates the key), `verify_aggregated_signature(&self, message, &AggregatedSignature, &[&PublicKey]) -> bool` (it returns `false` if `count ≠ keys.len()`).

  Constants per scheme (`lib.rs:106-171`):

  | Constant | Schnorr | `bls-min-sig` | `bls-min-pk` |
  |---|---|---|---|
  | `PUBLIC_KEY_SIZE` | 32 | 96 | 48 |
  | `AGGREGATED_SIGNATURE_CONSTANT_SIZE` | 34 | 50 | 98 |
  | `AGGREGATED_SIGNATURE_VARIABLE_SIZE` | 32 | 0 | 0 |

  `MAX_AGGREGATED_SIGNATURES` = 50.
- **chain-types:** `ApprovalView` `block.rs:405`, `approval_content_len` `:372-399`, `approval_fixed_size` `:354`, layout constants `:330-347`, `read_u64_le` `:1005`, fixtures `write_approval` `:1381` / `approval_block` `:1430`.
- **Configuration:** `accept_content` `lib.rs:1517` (pass 2 `:1579-1597`, pass 3 `:1624-1658`), `check_bound` `:1703`, `check_window_horizon` `:1798`, `ChainConfigError` `:773-800`, tests `TEST_LIMITS` `tests.rs:40`, `frame`, check 16 test `:1162`.
- **Test fixtures (`api.rs`):** `Chain16` `:15521`, `SupportChain` `:20470`, `support_chain_on` `:20480`, `proposer_chain` `:21969`, `expected_members` `:21980`, `engine_votes` `:21994`, `Evidence` / `evidence_of` `:22002` / `:22013`, `aggregate_verifies_at` `:22037`, `plant` `:22101`, `node_four_evidence` `:22119`, `evidence_naming_seven` `:23145`, `FailingReadStorage` (6.5), `set_grace_admits` (thread-local; reset per test).

### Pitfalls the Epic 5 and 6 reviews kept finding

- **Local I/O is not evidence.** A failed read, or a block missing from the rewind pre-check, is a `LocalFault`. The epics' "any failure is exact evidence" (`:1535`) excludes these.
- **The flag versus the window.** "On the active chain at `p − 1`" means window membership by sequence; the flag also covers the horizon.
- **Indexing before bounds.** A bitmap rank indexes `members` only below `m`; a late id is compared, never used as an index before its range check.
- **Building versus checking.** The validator reads `block_size_limit`, `H` and `required_support` from the configuration it checks against (the candidate segment's in the pass), never `enforceable_block_size_limit()` (it returns `MAX_BLOCK_SIZE` without a durable lock). A mismatch under a tentative-only configuration is never `Invalid` (FR9).
- **Vacuous tests.** Each negative test mutates one thing of a passing fixture and asserts the exact reason.
- **Stack shadowing.** A test holding many `Blockchain` values overflows the test thread (6.6); split such tests.
- **Mutation runs:** back up the file, byte-compare after restore, never trust a killed run, parse `cargo test` without `-q`.

### Memory and binary size (system-constraints §0)

- **Static RAM:** +4 B, `active_open_run` (D4). The accepted mark uses `BlockEntry` bit 6.
- **Stack:** the projection's one 2 KB buffer (as in 6.6). The aggregate frame holds the parsed keys (1.6 / 4.8 / 2.4 KB), the `AggregatedSignature` and the crypto call (6.1 / 25.9 / 35.6 KB painted at 40 signers). Measure it (AC12).
- **Code:** check 20; seven readers; the Tier-1 bit check; the run helper and rules; `judge_evidence`; the value arm. The refactors replace 6.6 code rather than adding parallel copies.

### Knowledge-base scope (rows to update at build time, Task 9)

- **Operating model:** I-11 (run rules on incoming blocks: built), I-15 (evidence validation: built), I-36 (approval threshold: vacuous at Tier 2), I-49 (exact evidence half), I-50 (verified), §4.2 (`:67`), §7.2 step 3 (`:242`), §7.6 steps 6–7 (`:308-309`).
- **Decision register:** DEC-143, DEC-172, DEC-184 (Tier 3 part), DEC-192, DEC-195, DEC-216, DEC-241, DEC-242, DEC-243, DEC-257 built; D1–D8 rows; AR-025 closed.
- **Architecture:** §6.5 (the rewind's callers), §7.1 (no RAM change), §12 (Core 1 if moved).
- **Configuration spec:** check 20 built.

### Divergences found (report, do not resolve silently)

- **FR21 / DEC-143 vs FR9.** A side evidence block's value is necessarily read before its Tier 3 (`walk_side_branch` `:7093`). `epics.md:1525` says "never read unvalidated" (D2).
- **The retention bound.** No rule bounds an evidence block's distance from `p`, but the validator cannot rebuild `A` at `p − 1` beyond `e ≤ p + H`. DEC-240's lift lets a complete package pass it (D1).
- **Creator exclusivity has no end point and no tier agreement.** FR27 / FR9 say "any further block … above it"; FR16 gives no tier; FR9 says Tier 1 only for the direct extension; I-11 says T1 / T2 / pass (D4).
- **No placement rule for a type-4 block** (D4).
- **Branch-value arithmetic is proven for `u32` block values only** (`api.rs:7079`); FR21's `u64` claim breaks the proof (D7).
- **`parent_set_correction` assumes the counter window ends at the head**, which is false on the FR23 walk (the counter's tail stays physical) and in the pass (AC5 step 1, AC8 item 2).
- **AR-025** counts signature-verified side evidence, with no ancestry check (D3).
- **The FR3 pass** has no active set and only a partial projection; the KB trusts subgroup checks but says nothing about vote-dependent checks or unseeded keys (D5).
- **Architecture §6.5 `:711`** says the rewind is "never from `receive_block`". That holds for the builder, but Tier 3 of a direct extension runs under `receive_block` (D6).
- **"Tier 1 built in Story 6.6"** (`epics.md:1553`) over-claims: the bits-beyond-`m` check is not built.
- **FR6 and FR9's lists are incomplete** against FR27 / I-50 (`m`, the late list, `supporter_vote_sum`). FR9 Tier 3's "evidence size bounded" is byte-decidable, so Tier 1 by DEC-011.
- **I-36's Tier-2 approval threshold is vacuous** (check 3, the locked literal).
- **I-51 / DEC-185** name 6.7 for late-node exclusions, while DEC-184 gives them to 7.2.
- **Stale cites and comments:**
  - the E6-7 row (`epics.md:1063`: `staged_validation.rs:256-260`, `api.rs:3209-3212`) points at code now at `:322-325` and `:5292-5298`;
  - the `_`-arm comment calls the subgroup primitive "unbuilt";
  - the Epic 6 header says the field is absent from chain-types (`:1039`);
  - the `recover_from_failed_pass` comment cites a 24 KB stack against the 32 KiB Core 1.
- **deferred-work `:636`** ("no trailing bytes" vs padding) was settled by DEC-256 and is still open.
- **FR27 "little-endian"** while the Schnorr aggregate's `count` is big-endian (the crypto lib's serialization).

### Out of scope

- **7.2:** late-node resets and exclusions in `A` and the order; `mined_amount`.
- **7.6:** the real circulating currency (the stub stays, DEC-212).
- **8.3 / 8.4 / 8.5:** emission; the grace seam (`grace_admits` stays `false`, so production creates no deviations before Epic 8).
- **9.2:** the sibling's off-chain obligation classification (6.6 review defer).
- **6.12 / 6.13:** twins, the twin verdict's own bitmap validation.
- **The LRU / validated-key cache** (6.16 D5): it would cut BLS verification from about 41 s to about 9 s. Out of scope; note it in the D6 measurement if BLS CPU binds.

### Project Structure Notes

- **`moonblokz-configuration`:** `src/lib.rs` (check 20), `src/tests.rs`.
- **`moonblokz-chain-types`:** `src/block.rs` (readers, constant, tests), `src/lib.rs` (re-export).
- **`moonblokz-blockchain`:**
  - `src/staged_validation.rs` (Tier 1 arm, new failure variant);
  - `src/blocks.rs` (bit 6);
  - `src/branch_value.rs` (value arm);
  - `src/approval.rs` (`r_eff` helper, shared value functions if placed here, units);
  - `src/api.rs` (run helper and rules, `judge_evidence`, the refactors, the pass and switch wiring, `holds_evidence_at`, `approval_step` / `approval_live` / builder bound, tests).
- **`moonblokz-vote`:** no change expected; a change only if AC8's shared value function needs an engine accessor the crate lacks.
- **`moonblokz-crypto-lib`, `moonblokz-mempool`, `moonblokz-storage`:** no change.
- **`tools/footprint`, `moonblokz-node/src/main.rs`:** only if D6 moves Core 1 / profiles (`moonblokz-node` is an uncommitted local repo).
- **Commits:** `feat(configuration): …`, `feat(chain-types): …`, `feat(blockchain): …`, one behaviour per commit, with a "Story 6.7 (ACn)." trailer and the Co-Authored-By line.

### References

- `_bmad-output/planning-artifacts/epics.md`: Epic 6 header `:1035-1073` (E6-7 `:1063`); Story 6.6 `:1428-1518`; Story 6.7 `:1519-1566`.
- `moonblokz-info/moonblokz-blockchain-prd.md`: FR3 `:159`, FR6 `:162`, FR9 `:165`, FR12 `:179`, FR16 `:183`, FR21 `:190-196`, FR23 `:200-204`, FR27 `:208-210`, FR28 `:211`, FR58 `:257`, FR59 `:260`.
- `moonblokz-info/moonblokz-decision-register.md`: DEC-011 `:23`, DEC-143 `:143`, DEC-172 `:148`, DEC-184 `:153`, DEC-185 `:154`, DEC-192 `:158`, DEC-195 `:161`, DEC-212 `:170`, DEC-213 `:171`, DEC-216 `:173`, DEC-233 `:179`, DEC-238..243 `:183-188`, DEC-256 `:189`, DEC-257 `:190`; `moonblokz-algorithmic-risk-register.md` AR-025 `:45`.
- `moonblokz-info/moonblokz-blockchain-operating-model.md`: §4.2 `:67-68`, I-11 `:117`, I-15 `:121`, I-36 `:180`, I-49 `:143`, I-50 `:144`, I-51 `:145`, §6 `:206`, `:211`, §7.2 `:242`, §7.6 `:308-309`.
- `moonblokz-info/blockchain-adrs/ADR-015-approval-subgroup-selection.md` `:22-28`, `:33-41`, `:48-60`, `:68-86`, `:103`.
- `moonblokz-info/moonblokz-configuration-specification.md`: ID 3 `:134`, ID 10 `:141`, ID 30 `:151`, §6 `:361`, `:368`, check 3 `:371`, check 16 `:384`, check 20 `:388`.
- `moonblokz-info/moonblokz-system-constraints.md`: §0, §0.1 (DEC-139).
- `_bmad-output/implementation-artifacts/`:
  - `6-6-…md` (AC2, AC4–AC8, D4, D6, the review findings);
  - `6-16-…md` and `6-16-crypto-eval/final/` (verification cost and stack);
  - `6-17-…md` and `6-17-ac0/` (BLS hardware runs);
  - `deferred-work.md` `:607`, `:630`, `:636`, `:643`, `:649-651`.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), dev-story 2026-11-19.

### Debug Log References

- Baselines at dev-story start: configuration `ae62bc5` 68 + encoder 25, chain-types `08c8f11` 92 + 9, blockchain `a16b37e` 471 (all three schemes), info `9ee5d56`. Register free: DEC-258, O-043, AR-026.
- Check 21 as ratified (`H ≥ 2`) puts genesis #1 (the chain-config block, FR54) on a slot at `H = 2`; raised to `H ≥ 3` (configuration `383a25a`, KB #82 `2381f25`), deferred-work 6.7 section. To confirm with the Project Lead.
- The new checks invalidated most test chain configurations (`TEST_H` 7, `H = 1` below `TEST_W`, the W4 harness) and the slot / run rules many fixtures: two fixture passes (W6 harness, `TEST_H` 8, `required_support = 1` beside small block limits); tests whose intent became impossible pin the new refusal (listed in the commits).
- A test holding several `Blockchain` values overflowed the test-thread stack (the 6.6 lesson); split into per-case helpers.
- The test-suite pass found a bug in my `check_run_rules`: an unreadable `d` header fell through to acceptance; fixed (local fault) with a regression test and its mutation.
- Footprint: the evidence check inside `derive_block` put the aggregate verification on `process_genesis`'s static path; moved to its two Tier-3 drivers in its own frame.
- zsh does not split flag variables: scheme loops run under `bash -c`.

### Implementation Plan

- configuration: check 20 `check_evidence_room` (pass 3, declared-or-default, `approval_fixed_size`), check 21 in `check_window_horizon`.
- chain-types: one framing (`approval_frame`) shared by `content_length` and `ApprovalView`, whose readers cover every field.
- blockchain:
  - Tier 1 `tier1_approval_block` (bits ≥ `m`).
  - Run rules as free functions (`run_rules`, `slot_rule`), with `run_after` / `run_before` keeping `active_open_run` at commit / undo; `check_run_rules` in the step, `deviation_run_at` (header walk) in `tier2_check` and non-Ready intake.
  - `judge_evidence` (+ `evidence_members`, `verify_evidence_aggregate`) called by `judge_evidence_step` from `judge_head_extension` and the FR3 pass loop.
  - Shared with 6.6: `parent_set_correction(tip, p, counter_tail, …)`, `rank_subgroup`, `vote_projection(…, creator, direct) -> Projected`, `deviation_sum`, `is_late`, `header_votes_at`; `build_active_set_over` for the pass.
  - Bit 6 and the value clamp; AC10 / AC11 changes; `reentry_due`.

### Completion Notes List

- **Built:** AC1 (configuration `619ee5e`, `383a25a`), AC2 (chain-types `ef679f5`), AC3–AC11 (blockchain `bc5d04a`, `e3edb68`, `ed20382`, `5ab5be8`, `cea648c`; fixtures `e72e73d`). **PRs (draft, against `main`):** configuration #10, chain-types #9, blockchain #38; KB ratification moonblokz-info #82, built status #83.
- **Tests:** blockchain 471 → 515 per scheme, 523 after the code review (38 Story 6.7 tests behind the banner, 6 + 2 from the review, 4 Tier-1 units, the converted 6.4–6.6 tests); chain-types 92 → 93; configuration 68 → 70. All green under `schnorr`, `bls-min-sig`, `bls-min-pk`; clippy `-D warnings` and `fmt --check` clean; Miri `init_` green (6).
- **Negative checks:** 56 runs over N1–N39 (backed-up, byte-compared restores, all RESTORED-OK): 41 caught at first; N23, N24a, N31 and N35b then pinned by new tests; N30b's code was redundant and removed. Remaining survivors are equivalent on a valid chain (N18, N24c, N26b, N29, N38) or need a larger fixture (N17, N20e, N27, N29b), recorded in deferred-work.
- **Late fixes found by the test and KB passes:** an unreadable `d` header fell through to acceptance (now a local fault); a block on a held but Stored parent in Ready was not judged at intake (D4, now the header walk); after a failed restore the continuation and FR22 could still run on the stale engine (now skipped until the root re-entry).
- **Footprint** (`story-6-7-review.footprint.json`): Schnorr peaks unchanged (receive_block 18 652, initialize_from_storage 22 396, process_genesis 25 692 B), flash +8 124 B, static RAM +8 B; `bls-min-pk` peak unchanged (process_genesis 56 552 B); `bls-min-sig` peak becomes the FR3 pass (46 584 B) → Core 1 49 → 57 KiB, `MAX_NODES` 330 → 258 (Project Lead, 2026-11-19, D6), margin 101 B (`moonblokz-node` uncommitted local, `tools/footprint` probe).
- **Divergences from the story text (deferred-work 6.7 section):** check 21 `H ≥ 3`; the `MAX_BLOCKS · MAX_NODES` bound ≈ 8.6 · 10⁷; config-derived rules are exact in the FR3 pass (preloaded candidate configuration, the FR48 precedent) instead of "tentative → no verdict" there; the evidence check runs after `derive_block` (its two drivers), not inside it; the slot rule's "no UTXO output" counts complex outputs that are UTXOs only (a balance output is clean).
- **Not constructible:** listed in deferred-work (ranks ≥ 8, the walk's full-window counter correction, the pass's exact zone end to end, an unseeded signer key). Non-Ready `DeviationRun` is constructed (`a_tentative_intake_judges_only_rules_one_to_three`).

### File List

- `moonblokz-configuration/src/lib.rs`, `src/tests.rs`
- `moonblokz-chain-types/src/block.rs`, `src/lib.rs`
- `moonblokz-blockchain/src/api.rs`, `src/staged_validation.rs`, `src/blocks.rs`, `src/branch_value.rs`, `src/approval.rs` (test seams), `src/intake.rs` (test constant)
- `moonblokz-node/src/main.rs` (Core 1 `bls-min-sig` 57 KiB; uncommitted local repo)
- `tools/footprint/probe/src/main.rs` (`bls-min-sig` profile 258; workspace, not in a repo)
- `story-6-7-review.footprint.json` (workspace root)
- `moonblokz-info`: PR #83 (built status: decision register, operating model, architecture, system constraints, configuration spec, PRD Provenance, risk register, crypto docs, index); PR #82 (ratification; decision register, risk register, PRD, FR index, operating model, configuration spec, architecture, ADR-015, algorithm doc and summary, implementation doc, system constraints, glossary)
- `_bmad-output/planning-artifacts/epics.md`, `_bmad-output/implementation-artifacts/deferred-work.md`, `sprint-status.yaml`, this story file

## Change Log

- 2026-11-19: Code review chunk 2 (test code): 18 patches applied — blockchain `22b1a7e` (523 per scheme; clippy `-D warnings`, fmt clean under every scheme; each new case mutation-checked: the evidence check's `d` read fault, `is_late`, the pass counter fault, `slot_rule`'s two `all()`, AC10's ancestry, the run state settled by an evidence, rule 2's `first_voted`), configuration `a9d793e` (70 per scheme); 7 + 2 deferred (gapped late prefix needs three late nodes; review patch 2 not constructible), 15 dismissed. Only test code changed: footprint as after chunk 1. Status → done.
- 2026-11-19: Code review chunk 1 (production code): 1 decision (`reentry_due` kept, AC12 +8 B), 15 patches applied in blockchain `77edcca` with six mutation-checked regression tests (521 per scheme; clippy, fmt clean), 1 deferred (`last_node` position), 14 dismissed. One test expectation changed with the code: a side block whose run walk cannot read its ancestry stays Stored (local), and D5 trusts a node whose latest seed source lies at or above `p`. Footprint: flash +168 / +132 / +168 B (Schnorr / `bls-min-sig` / `bls-min-pk`), static RAM and Schnorr / `bls-min-sig` stacks unchanged, `bls-min-pk` `receive_block` / `initialize_from_storage` +8 B (peak still `process_genesis` 56 552 B), margins 4 373 / 101 / 21 B.
- 2026-11-19: Project Lead: `H ≥ 3` confirmed; bit 5 on trusted acceptance kept; the restart-projection finding owned by 6.7 — investigated: no production gap (only an unseeded node's inexact vote differs; the shared fixture is not FR50-complete); pinned by `a_restart_equals_a_fresh_node_once_every_vote_is_seeded` with a diverging control (blockchain `691c593`, 515 tests per scheme).
- 2026-11-19: dev-story: Tasks 1–9 done; status → review. Code on `story-6-7-evidence-validation` (configuration #10, chain-types #9, blockchain #38), KB #82 (ratification, incl. the `H ≥ 3` correction) and #83 (built status). Project Lead decision during dev-story: `bls-min-sig` Core 1 49 → 57 KiB, `MAX_NODES` 330 → 258 (D6 measurement). Blockchain 514 tests per scheme; mutations N1–N39 run.
- 2026-11-19: Project Lead ratified D1 (a). All decisions D1–D8 are settled (proposed DEC-258..265; AR-025 closed by D3; AR-026 for the D1 switch residual, the D2 switch-attempt cost and the D6 CPU cost). Dev-story starts with Task 1, the KB ratification change.
- 2026-11-19: Project Lead ratified D7 (a″): each evidence block's FR21 value is `min(supporter_vote_sum, VALUE_CAP)`, with `VALUE_CAP = MAX_AGGREGATED_SIGNATURES · MAX_NODES · (u32::MAX + u16::MAX)` and the compile-time proof `MAX_BLOCKS · VALUE_CAP ≤ u64::MAX`. No protocol rule. It covers the first-time joiner's tentative pass sum, the only value kept before the durable lock (the Project Lead's question). AC9 and N28 restated.
- 2026-11-19: Project Lead ratified D6 (a): inline verification in its own frame after the cheap checks, measured per scheme. If a BLS root needs a larger Core 1, dev-story stops and reports the numbers (Core 1, `MAX_NODES` lost) to the Project Lead before re-fitting (AC12).
- 2026-11-19: Project Lead ratified D5, the hybrid (a′): in a window-anchored pass, exactness needs the window at `p − 1` in the segment (`p − W ≥ a`, positional) and, at run time, the roster, every node's vote and every marked signer's key seeded at `p − 1` (DEC-177's predicate). Otherwise the evidence is trusted. A genesis-anchored pass is always exact. AC7's seeded-vote guard became this criterion; tests and N20 restated.
- 2026-11-19: Project Lead ratified D4: the run rules at intake (every held-parent block), at connect and in every forward step; detection by option (c), the `active_open_run` field (the active chain's open deviation sequence, 4 B, exact rule-derived inverse, 0 reads on the hot path), with the header walk kept for side blocks and the window-anchored pass anchor (rules trusted while the run state is unknown). Added from the Project Lead's question on deviation rarity.
- 2026-11-18: Project Lead ratified D3 (a): only active-chain evidence stops support at `p` and ends another proposer's accumulator; the proposer's own held evidence descending from its `d` releases it (AC10). AR-025 closes; DEC-239 is amended in Task 1.
- 2026-11-18: Project Lead ratified D2: option (a), the claimed `supporter_vote_sum` counts before Tier 3 (AR-026 recorded), and the "evidence accepted" bit. Then ratified (same day, with the Project Lead's question whether bits 5 and 6 can merge: no, three states): generalize bit 6 to "the block's Tier-3 signature checks are final" (transaction signatures `api.rs:5428` / `:5503`, the evidence aggregate, later Epic 7's UTXO input signatures), so restores and repeated walks skip them; bit 5 (creator signature, DEC-157) stays separate because it is set at Tier 1.
- 2026-11-18: Project Lead ratified D8: `W`-aligned clean slots with `K = H`, no new parameter; at a slot without clean content the creator waits as with an empty mempool; the validity rule and configuration check 21 (`H ≥ 2`, `W mod H == 0`) are this story's, the creator side 8.3's (with 9.4; grace handling 8.5). Added: AC4 rule 5, AC1 check 21, D8; AC11's residual and D1's cost 1 removed (DEC-240's residual moot); N32–N34. Raised by the Project Lead's question on D1's `p + H` bound (the bound follows from the window at `p − 1` reaching `p − W` while retention reaches `W + H` below the head).
- 2026-11-17: Checklist validation by a fresh-context validator (4 blockers, 10 majors, 10 minors; about 160 citations checked, 8 wrong and corrected). Applied:
  - **Blockers:**
    - **B1:** a run's replays end by `p + H − 1`, and only its evidence may sit at `p + H`. A replay at `p + H` would halt the chain for good: FR58 makes every sibling at `p` unswitchable, and only the proposer may extend.
    - **B2:** `parent_set_correction` is generalized to the counter's actual tail, so the FR23 walk computes `A'` correctly.
    - **B3:** the pass's exact zone is `p − 1 ≥ a + H + W − 1`, on window-anchored segments only; a genesis-anchored segment is always exact.
    - **B4:** the new D7 adds a Tier-2 bound on `supporter_vote_sum`, so branch-value sums cannot overflow.
  - **Majors:**
    - D1's switch residual (local non-switch, DEC-204), and a fair comparison with option (b);
    - the late-list room, `H` and the other chain parameters come from the configuration the step checks against; a tentative-only mismatch is not `Invalid`;
    - the proposer's own side evidence releases the accumulator, and the builder refuses a tip above a type-4 block;
    - AC4's read cost is exactly one read in the normal case; `header_at` gains `cv` and absorbs `deviation_votes`;
    - override form is `first_voted == creator && cv == 0`, because Tier 1's `VoteHeaderForm` already covers `cvf`;
    - `vote_projection`'s mode and every head use are supplied by the caller;
    - AC12 measures instead of estimating, and names `initialize_from_storage`;
    - AC11 drops DEC-239's complete-package floor exemption and restates the residual;
    - the pass's trusted evidence also gets the accepted bit;
    - `judge_evidence` runs after the I-09 check.
  - **Minors:**
    - the citations;
    - the BLS `count` check at Tier 3;
    - `late_entry` returns `Option`; the marker is table-level;
    - `RestoreFailed` at intake keeps the block Stored; a connect-time violation deletes the subtree;
    - the pass builds the counter directly at `p − 1`;
    - deferred-work `:405` and `:465`;
    - the I-09 guards are documented as redundant;
    - D2 (b) wording; the baselines moved to AC12.

- 2026-11-17: Story created (create-story). D1–D7 are proposed for Project Lead ratification (proposed DEC-258..264; AR-025 closed by D3; AR-026 proposed by D1 / D2 / D6); status → ready-for-dev. Research covered:
  - the KB's FR3 / FR6 / FR9 / FR12 / FR16 / FR21 / FR27 state, DEC-143..DEC-257, operating-model I-11 / I-15 / I-36 / I-49..I-51, ADR-015, configuration check 20; 14 contradictions or gaps;
  - the post-6.6 blockchain source: the `_` arm in the shared step, the local-only rewind and subgroup helpers, no active set in the pass, side values read before Tier 3, no run detection;
  - the sibling crates: chain-types framing (bits beyond `m` unchecked), the crypto verification API and its measured cost (13–52 s, 6–36 KB per 40-signer verification), and the configuration crate's pass 3 (check 20 needs both values captured).

  Ultimate context engine analysis completed - comprehensive developer guide created.
