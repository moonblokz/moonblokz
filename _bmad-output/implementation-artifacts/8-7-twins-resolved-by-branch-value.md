# Story 8.7: Twins Resolved by Branch Value — Remove the Twin Hold and Approval Rounds (FR70, FR71, FR72; DEC-503)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **All decisions settled 2026-12-15 (Project Lead): D1–D5 RATIFIED (a) → DEC-504..508 (D1 DEC-504, D2 DEC-505, D3 DEC-506, D4 DEC-507, D5 DEC-508); D6 RATIFIED as listed (status cells, no own row).** Each is checked against system-constraints §0.1 (DEC-139) and states its reasoning and rejected alternatives. D2 and D6 also correct two points in DEC-503's own text and in the epics AC: the "fact-block sibling" cannot go while DEC-503 keeps "made by any admitted rank" (F4), and DEC-496 is listed as superseded although nothing in it is twin-specific (F11). Dev-story starts with Task 0, the KB PR, after ratification. Where a ratified option differs from the recommendation, the ACs follow the ratified option. **Register numbers:** the next free numbers are **DEC-504** and **O-054** (verified 2026-12-15 against the register, `_bmad-output` and open `moonblokz-info` PRs: none open). Re-verify them before Task 0, because a parallel session may take them (a parallel KB session may take them; scan `_bmad-output` story files too).
>
> **Baselines (2026-12-15, `main` after the Story 8.5 merge and `moonblokz-model` #6; every repo clean and level with `origin/main`):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `1bc322e` | Remove the hold, rounds, retries, twin run, grace `Twin` state, self-support and round validity. Narrow the producer to the penalty-only carrier. Add tests. |
> | `moonblokz-chain-types` | `1700297` | The carrier's layout (D1) |
> | `moonblokz-configuration` | `509c9b6` | Check 20's fact-block term (D4); `clean_slot_spacing` per D3 |
> | `moonblokz-vote` | `1735203` | Fixture only, if D1 (a) changes the layout. The twin reset reads only `creator()` and `snapshot()`. |
> | `moonblokz-info` | `647219e` | Task 0 KB PR (register rows and statuses, PRD, FR index, risk register, security and operating models, glossary, configuration spec, algorithm docs, ADR-015, architecture); completion rows |
> | `moonblokz-node-runtime` | `80ffc3b` | Read only. No `TickOutcome` change. Its suite and its `thumbv6m` builds run as a gate. |
> | `moonblokz-node-rp2040` | `ea37348` | Footprint measurement only |
> | `moonblokz-mempool` | `6eed51a` | Read only |
> | `moonblokz-model` | `48f1f66` | Read only. `lifecycle.qnt` `HOLD = false` and `sims/twin_reversal*` are the reference. |

## Story

As the Project Lead,
I want twins treated as ordinary siblings decided by FR21 branch value, with a twin conflict kept only as on-chain evidence for the FR72 penalty,
so that a single equivocator can no longer freeze or split the chain for good (O-053, AR-016 (4), DEC-475, DEC-476), and the hold, round, retry and run machinery built for twins goes (DEC-503).

## Context

**What the epic asked (epics.md Story 8.7; DEC-503, O-052, O-053).**
- No FR70 hold applies. Twins are siblings and FR21 decides. The hold-free lifecycle model (`moonblokz-model` #6, `HOLD = false`) is the reference, and the tie and nested-twin cases converge in a std-host test.
- A Ready node at the head of a chain where a twin is provable records the conflict as on-chain evidence. The carrier is settled here; DEC-503 names a penalty-only fact block. The FR72 penalty applies once and stays invertible under the FR23 undo. No round opens, no run holds replays, and no grace twin schedule runs.
- An honest node still never signs two children of one parent, and FR40 still reports a disputed position.
- The removed machinery's code, tests and configuration terms go or shrink to the evidence path. The footprint is re-measured and the KB is brought into line.
- Decisions left to this create-story by DEC-503:
  - the evidence carrier;
  - the fate of DEC-502;
  - check 20's fact-block term;
  - payee confirmation guidance and what FR40 reports;
  - the exact superseded list.
- Not here: a stronger penalty (O-052, post-MVP).

**What create-story found.** Three read-only mapping passes were run (production code, tests, KB), plus two throwaway experiments in a scratch clone that is now deleted; the real repos were untouched and verified clean:
- **(A) `twin_held` → `false`:** 904 tests pass, 51 fail.
- **(B) DEC-502 reverted** (`git revert` of blockchain `dc31bac` and configuration `94f750b`): both reverts apply cleanly, and both suites are green (955 / 0).

- **F1 — The removal is mostly deletion: about 1 030 production lines go and about 210 are rewritten. Static RAM barely moves, and stack and flash drop.**

  Per file (deleted / rewritten):

  | File | Deleted | Rewritten |
  |---|---|---|
  | `api/fact.rs` | ~450 | ~40 |
  | `api/twin.rs` | ~300 | ~45 |
  | `api/grace.rs` | ~45 | ~20 |
  | `api/switch.rs` | ~70 | — |
  | `approval.rs` | ~35 | — |
  | `api/support.rs` | ~30 | — |
  | `api/evidence.rs` | ~25 | — |
  | `api/proposer.rs` | ~25 | — |
  | `creation.rs` + `schedule.rs` | ~15 | — |
  | chain-types | ~15 | ~20 |
  | configuration | ~2 | ~10 |

  - **`Blockchain` fields:** none disappear. `grace_state` loses its `Twin` variant but keeps its size.
  - **Approval accumulator:** unchanged, because deviations use it.
  - **Crate-private variants that go:** `GraceState::Twin`, `ValidationReason::{TwinFactKind, TwinFactSubgroup}`, `Creation::FactSkipped`.
  - **Public outcomes:** no public outcome changes.
  - **Ring `kind = 1`:** goes. Once only `RING_KIND_SUPPORT` is left, the ring's kind byte is dead; dropping it saves 16 B of static RAM (13 → 12 B per entry, `RING_KIND_EMPTY` retired). See C2.
  - **Stack frames that go:**
    - `twin_subgroup`'s `rest: [u16; MAX_NODES]` (2 000 B at 1 000 nodes);
    - the `[u32; MAX_SUBGROUP]` member lists (396 B each in `fact_subgroup_holds`, `round_members`, `emit_twin_fact`, `emit_twin_retry`);
    - the retry and self-support frames on the tick path, which each sign and read a block.

    The `on_tick` peak (8.5 as merged, same-path `main`: 23 852 / 43 528 / 50 616 B) should drop.
- **F2 — What stays of the producer and the validity rules.**
  - **Detection (DEC-478):** the build-time scan over `s ∈ [max(1, f − H), f − 1]` (`due_twin_fact`), with no conflict state.
  - **Verify-then-build and forged deletion:** `switch.rs` `Twin` and `twin_of`, used by `emit_twin_fact`.
  - **At once:** a due fact block is `At(now)` (DEC-477).
  - **I-43 rules 1–4b and the snapshot (rule 7)** (`fact_own_twin`, `verify_fact_proof`, `fact_unique`), with the DEC-480 rule-3 skip by a verified match (`proof_is_verified_twin`).
  - **Fact may prove a fact:** Tier 1's proof type 1..=5 (DEC-483).
  - **FR72:** `CreditDrop`, the equivocator `u16` filter (DEC-280), and the vote crate's twin reset and its undo.
  - **Placement:** the type-5 refusal inside another open run, and clean at a slot (DEC-281's surviving half).
  - **Deviation machinery:** `RunContent` for deviation runs (DEC-484), and the whole deviation path (FR27, the accumulator, `approval_step`, `build_evidence_into`, `judge_evidence`, DEC-200 / DEC-493 siblings, `rank_members` via `rank_subgroup`).
  - **Where `k` is validated:** only in Tier 3 rule 6 (`api/fact.rs` 316–349). Rule 5 (`opens_round` ⇔ `f ≤ s + H − 1`, `TwinFactKind`) and rule 6 (`TwinFactSubgroup`, with its `every_vote_known(f)`) go entirely. Validity then asks for no members, by layout (D1).
- **F3 — Round-only helpers the deviation path never used.** None of these is shared with the deviation path:
  - `twin_subgroup`, `fact_subgroup_holds` (8.6's "one subgroup definition");
  - `twin_seed`, `TWIN_SEED_PREIMAGE_SIZE`;
  - `NonConflictRing::holds`, `ActiveSetCounter::count_of`, `creator_at`;
  - `evaluate_twin_support`, `on_chain_twin_support_holds`, `twin_member`, `twin_round_key`, `twin_round_of`;
  - `holds_twin_approval`, `fact_sequence`, `approved_against`, `fact_members`, `is_twin_round`, `opens_round_at`.

  Parameters that become constant and go:
  - `deviation_sum`'s `top_allowed` (always `false`: `k ≥ 1` is again DEC-216's only case);
  - `build_evidence_into`'s `twin` flag;
  - `restart_grace_if_moved`'s `rebase_twin`;
  - `RetryForm::round`.

  `opens_run` narrows to `creator != first_voted_node`, and `deviation_run_at` loses its type-5 clause.
- **F4 — The "fact-block sibling" cannot go while "made by any admitted rank" stays (D2).**
  - DEC-503 keeps the carrier "made by any admitted rank". Below the top, that is DEC-501 (a)'s deviation-form penalty-only fact block (`first_voted_node` = the top at `f − 1` with its snapshot), an ordinary deviation with its own FR27 run and approval.
  - DEC-501 (b), the DEC-200 sibling that re-proposes a silent proposer's penalty-only fact block byte-equal (`api/sibling.rs` `build_sibling_into` `PAYLOAD_TYPE_TWIN_FACT` arm, 191–198), is that run's only fallback:
    - the creation gate refuses inside an open run (8.6 AC2);
    - the top creates nothing at `p` while it holds another proposer's approval-less run (DEC-496);
    - `sibling_due` excludes only a *round-opening* fact block (99–105).
  - Removing the arm while keeping DEC-501 (a) recreates the freeze DEC-501 (b) closed, at will for a silent proposer.
  - The epics AC ("the fact-block sibling … gone") and the 2026-12-15 handoff note follow O-052's amendment ("the fact-block sibling … would go"), not this dependency; DEC-503 itself only lists DEC-501 among the rows superseded "in whole or part".
- **F5 — A behaviour change that follows, with no decision.**
  - `api/support.rs` `approval_live_reads_with` (277) today lets *any* type-5 `d` skip the `u` stop. That covers retries, and also a deviation-form penalty-only fact block.
  - With the round check gone, a type-5 deviation gets the ordinary deviation's `u` stop. That is DEC-183's rule for every ordinary deviation, which DEC-501 (a) says it is.
- **F6 — The hold is load-bearing in one fixture.**
  - `api/tests/fact.rs` `twin_chain` (210) asserts "y is held": `twin_y` is worth more than `a3`, so without the hold the node switches to `y`. In experiment (A) this alone fails 23 `fact.rs` tests.
  - The same applies to `twin_producer.rs` `twin_chain_long_as` (205).
  - Implicit hold dependencies:
    - `rules.rs:622`: a same-creator side block at #2 now outranks, is attempted, and is deleted by the replay;
    - `evidence.rs:1133` `a_second_evidence_of_one_deviation_is_a_held_twin`;
    - read counts in `switch.rs:1824`, `:1939` and `:2195`, which include the FR22 twin-check read.
- **F7 — Test gap: no test switches across a fact block.**
  - The FR72 undo is tested only by calling `vote_engine.undo_block` directly (`fact.rs:1051`, vote crate L2611).
  - The only FR23 switches that undo a fact block are in tests marked for deletion (`twin_producer.rs:1208`, `fallback.rs:456`).
- **F8 — DEC-502's stated reason goes, but a weaker one survives (D3).**
  - DEC-502's reasoning is entirely the twin round's `s + H − 1` deadline.
  - Without rounds the carrier is valid at any `f ≤ s + H`. But the producer can build it only while it holds the other twin (FR58 reclaims it at `f > s + H`, 8.6 F15), and a fact block is refused inside another run (DEC-281).
  - At `K = H`, a deviation run opened at `s + 1` whose replays fill it lands its evidence by `s + 1 + H`, so the carrier comes at `s + H + 2` and the conflict's penalty is lost on that branch.
  - At `K = ⌊H/2⌋` it comes at `s + K + 2 ≤ s + H` (from `H = 6`).
  - This is O-052's check (3), "the evidence always reaches the chain without a round", which O-052's results did not answer.
- **F9 — Check 20's penalty-only floor still binds (D4).**
  - **Penalty-only block** (8.6 layout): `2 · HEADER_SIZE + 37` = 281 / 249 / 345 B. Under D1 (a): 280 / 248 / 344 B.
  - **Check 20's evidence floor:** `HEADER_SIZE + approval_fixed_size(2r − 1, r) + 8` = `HEADER_SIZE + 23 + ⌈(2r − 1)/8⌉ + C + V · r`.
  - **Where the fact term binds:**
    - every `bls-min-sig` and `bls-min-pk` chain at every `r` (189 / 285 B at `r = 40`);
    - Schnorr at `r ≤ 3` (212 / 244 / 276 B at `r = 1..3`, 308 B at `r = 4`).
  - Every case is far below the 2 015 B default. The configuration test pins the exact boundary per scheme.
- **F10 — What FR40's disputed flag can and cannot do now (D5).**
  - **Today (FR40, DEC-274):** the flag is set while a block at or below the confirming block has a known twin within the FR58 switch bound *and no approved FR71 fact block lies on the active chain*.
  - **After DEC-503:** the approval clause is dead. The flag clears only by depth ≥ `H` or by the twin leaving the switch bound.
  - **It is a post-reveal signal only.** In DEC-503's reversal attack only the first divergent block is a twin; the coalition's later blocks have different parents. Until the reveal the private branch is unseen, so the flag cannot warn a payee beforehand. Depth is the protection.
  - **No numeric shallow-depth guidance exists in the KB.** There is only "a shallower depth is a caller's risk decision" (FR40, DEC-182). FR40 is Story 10.1's (epics L3490, L3524–3528).
- **F11 — The superseded list (D6).** Verdicts for every row DEC-503 names, plus those it misses, are in D6. In particular:
  - DEC-496 is listed but has no twin content.
  - DEC-470 (hold residuals), DEC-487 (`FactSkipped`) and DEC-284 (twin `k = 0` value) are not listed but are superseded whole.
  - DEC-163, DEC-273, DEC-445, DEC-494 and DEC-495 are superseded in part.
- **F12 — The model reference for the convergence tests.**
  - **`lifecycle.qnt` `noHoldTieConvergesTest`:** `N = 5`, Byzantine `{4}`, `H = 3`, `LAG = 2`.
    1. Nodes 1–3 make blocks 1–3 and all honest nodes sync.
    2. #4, the top at 4, makes id 4 on id 3 and its twin id 5.
    3. Delivery splits 2 / 2, then cross-delivers.
    4. All honest nodes adopt the FR21 winner.
    5. #0, the top at 5, extends it.

    Expected: one head everywhere, and `noFreeze`.
  - **`noHoldNestedConvergesTest`:** `N = 6`, Byzantine `{5}`.
    1. #5 (rank 4 at position 1) makes twin *deviations* id 1 and id 2 on genesis.
    2. Delivery splits 2 / 3, then all sync.

    Expected: every head is the FR21 winner.
  - **FR21 order:** the model breaks a value tie by the lower block id; Rust uses value, then larger `len`, then lower hash (`branch_value.rs:66`). The Rust tests compute the expected winner with Rust's order and do not hard-code it.
  - **Invariants:** `noPermanentSplit ∧ noFreeze` hold under random simulation for the `NoHold` modules (`H = 5`, `LAG = 1`).
- **F13 — DEC-502 revert mechanics, in case D3 goes (b).**
  - `dc31bac` touched 21 test files (about 1 100 lines): the window base config at #98 plus clean filler at #99, the UTXO genesis mint at #4, `support_to_clean_slot`, `slot_prefix_node_one_top`, `test_horizon`.
  - Both reverts are clean at `main` and green (experiment B). Revert as the first commit, before any 8.7 edit touches those fixtures.
  - The twin tests do not depend on `K`: slot #7 at `H = 8` is a slot under both `K = 4` and `K = 8`.

**KB divergences found (corrected in Task 0, no decision):**
- The PRD Notation legend has no entry for `K` (DEC-502), which the KB rules require. Fix it if D3 keeps `K`.
- The security model §4 L94 is stale ("before Story 8.6's create-story").
- deferred-work's owner table at L822–823 cites stale line numbers.

## Acceptance Criteria

1. **No hold; FR21 decides between twins (FR22, FR70; DEC-503).**
   - `api/switch.rs` `twin_held` and `unheld_switch_target` are gone, and `compare_and_switch` calls `switch_target` directly. `twin_of` stays for the producer (F2).
   - Tests:
     - `twin.rs` `a_twin_of_the_active_block_is_held` is rewritten: FR21 switches to the heavier twin.
     - A lighter twin stays a side branch.
     - A forged-value twin is attempted and deleted on the replay (`a_held_twin_yields_…` rewritten).
     - A restart resumes on the FR21-best twin.
     - The 6.12 deletion of a forged sibling is unchanged.
     - The replay-determinism test has its expected statuses updated.
2. **Hold-free convergence, mirroring the model (F12).** Std-host multi-node tests that only deliver blocks, written in the 8.6 `multi_member_world_on` / two-node driver style:
   - **Tie case:** an equivocating top's two equal-value twins, delivered 2 / 2 and then cross-delivered → every honest node's head is the FR21-best twin (computed with Rust's order); the next top extends it and every head is that block.
   - **Nested case:** a non-top proposer's twin deviations at `p`, delivered 2 / 3 and then cross-delivered → every head is the FR21-best twin.
   - Each test cites its `lifecycle.qnt` counterpart. Replayed twice from identical construction inputs, the outcomes are identical (AR16).
3. **The carrier: a penalty-only fact block, layout per D1.**
   - **chain-types:** the type-5 payload is `proof_header[HEADER_SIZE] ‖ proof_payload_hash[32] ‖ snapshot u32`, a fixed `TWIN_FACT_SIZE` (158 / 142 / 190 B). The frame is `TWIN_FACT_SIZE` whenever the payload is at least that long; a shorter payload does not frame. Bytes after the frame are padding, as for every other type (`content_length`, the 8.6 trailing-bytes test).
     - `write_twin_fact(out, proof_header, proof_payload_hash, snapshot)`.
     - `TwinFactView` keeps `proof_header`, `creator`, `sequence`, `proof_payload_type`, `parent_hash`, `proof_signature`, `proof_payload_hash`, `proof_signing_preimage` and `snapshot`; `m`, `round` and `member` go.
     - The per-scheme const asserts are restated.
     - Pre-release layout change: no version bump (DEC-430).
   - **Tier 1:** `tier1_twin_fact_block` keeps proof type 1..=5 (DEC-483), `0 < s < f` and the framing; the members-distinct check goes.
   - **Tier 3:** `judge_twin_fact` keeps rules 1–4b and 7; rules 5 and 6 and the `h` / `required_support` parameters go.
   - Tests:
     - round trip through the view;
     - a short payload refused (`MalformedPayload`), and trailing padding framed away;
     - the golden bytes;
     - `every_i43_rule_refuses_its_violation` keeps rules 1, 2, 3 and 7;
     - the vote crate's twin reset fixture builds the new layout and its tests stay green.
4. **Who makes it, and when (DEC-477, DEC-478, DEC-481 restated; D2).**
   - The scan's order key is the lowest `s` (`fact_rank` goes; the tie logic stays), over `s ∈ [max(1, f − H), f − 1]`.
   - The block is built at any `f ≤ s + H` (no round-opening boundary):
     - by the top in normal form;
     - per D2 (a), by an FR47-admitted lower rank in deviation form, as an ordinary deviation whose accumulator the producer opens (DEC-501 (a)).
   - A due conflict arms an unarmed grace origin in the direct case (DEC-501 (a), `fact_due_direct`).
   - `Creation::FactSkipped` and its fallback go.
   - Tests:
     - `twin_producer.rs` tests are rewritten to the penalty-only form: built at once (empty mempool → `At(now)`), at `f = s + 1`, `f = s + H − 1` and `f = s + H`;
     - the lower `s` first of two;
     - the byte-identical oracle against a hand-built `fact_on`;
     - the DEC-480 counting seams (zero proof verifications in the own admission, one at a peer without `y`);
     - a rank-1 node after the first expiry makes it in deviation form;
     - a peer admits both forms and applies FR72.
5. **The DEC-501 (b) sibling, per D2.**
   - `sibling_due` drops the `opens_round_at` read: a run opened by a type-5 `d1` gets DEC-200's sibling like any deviation. `build_sibling_into`'s type-5 arm, which copies the payload byte-equal, stays.
   - Tests:
     - `fallback.rs` `a_silent_penalty_only_proposer_gets_a_sibling` is kept, with no round fixture;
     - a sibling's fact block is admitted at a peer and applies FR72 exactly once on the winning branch.
6. **FR72 under the FR23 undo across a real switch (F7).**
   - A penalty-only fact block on one twin's branch, then FR21 switches the node to the other twin's (heavier) branch. The FR23 undo restores `c`'s accumulated vote from the snapshot, the credit drop no longer applies, and the vote state equals a fresh node's that received only the winning branch.
   - The reverse switch applies the penalty again exactly once.
   - Tested on the live `Blockchain`, not on `undo_block` alone.
7. **Rounds, retries, the twin run and self-support are gone (F1, F3).**
   - `api/fact.rs`, `api/twin.rs`, `api/grace.rs`, `api/support.rs`, `api/proposer.rs`, `api/evidence.rs`, `approval.rs`, `creation.rs`, `schedule.rs`, `calls.rs`, `admission.rs` and `mod.rs` lose the items listed in Dev Notes "Code map".
   - `approval_step` has no twin `Hold`.
   - `deviation_sum` has no `top_allowed`: `k = 0` is refused for every deviation.
   - `opens_run` is `creator != first_voted_node`.
   - `GraceState` is `Unarmed` / `Armed`.
   - `ValidationReason::{TwinFactKind, TwinFactSubgroup}` are gone.
   - No `#[allow(dead_code)]` or `cfg_attr(not(test), …)` is left on a removed item's leftovers. Clippy with `-D warnings` proves no dead code under every scheme.
   - Tests:
     - the round, retry, self-support, twin-run, DEC-474 and twin-schedule tests are deleted (Dev Notes "Test map");
     - a deviation's `k = 0` evidence is still refused;
     - a type-5 deviation gets the ordinary `u` stop (F5, `approval_live_reads_with`);
     - the 6.6 / 6.7 / 8.5 deviation suites stay green.
8. **Twin prevention and the disputed position unchanged (epics AC3).**
   - The existing prevention tests stay green unchanged: `creation.rs:923` `a_stored_own_child_blocks_a_second_child`, `pacing.rs:756`, `evidence.rs:2329`, `evidence.rs:794`.
   - The `fallback.rs:443` check, which dies with its test, is re-homed in a kept test: the own sibling never follows an own child of `p − 1`.
   - FR40 is Story 10.1's. This story changes only its KB definition (D5) and the 10.1 note in epics.md.
9. **Clean-slot spacing per D3.**
   - Under D3 (a): `clean_slot_spacing` stays. Its doc states the surviving reason: the carrier lands within FR58's horizon after a full deviation run, `s + K + 2 ≤ s + H` from `H = 6`. Check 21 is unchanged.
   - Under (b): revert `dc31bac` / `94f750b` as the story's first commits (F13) and re-run the suites before any other change.
10. **Check 20's fact-block term per D4.**
    - `check_evidence_room` requires `block_size_limit ≥ max(evidence, HEADER_SIZE + TWIN_FACT_SIZE)`, and the doc gives the per-scheme binding range (F9).
    - `config-encoder`'s floor test uses the same term.
    - The blockchain `fixtures.rs` `SMALL_BLOCK_SIZE_LIMIT` and its const assert move to the new floor; every fixture that moves is listed in the Completion Notes.
    - Tests: the boundary per scheme (one byte below refused, at the floor accepted); which term binds at `r = 1, 3, 4, 40` per scheme.
11. **The ring's kind byte (C2).**
    - `NonConflictRing` entries lose `kind` (13 → 12 B, −16 B static RAM).
    - An empty slot is sequence 0, which no deviation has (`p ≥ 1`), so `RING_KIND_EMPTY` / `RING_KIND_SUPPORT` / `RING_KIND_TWIN` go, and so does the `kind` parameter of `check` / `insert`.
    - The `approval.rs:1022` ring test is rewritten.
    - The footprint shows the static RAM delta.
12. **Mutation targets (DEC-402 test ledger).** Each is killed by a named test:
    - (M1) the FR70 hold restored (`compare_and_switch` skipping a same-creator, same-parent candidate) → AC1 / AC2;
    - (M2) the scan's order key inverted (highest `s` first) → AC4;
    - (M3) the scan's horizon `f − H` off by one → AC4's `f = s + H` build;
    - (M4) the type-5 arm of `build_sibling_into` removed → AC5;
    - (M5) `sibling_due` excluding every type 5 → AC5;
    - (M6) the FR72 undo skipped on the switch → AC6;
    - (M7) `deviation_sum` accepting `k = 0` → AC7;
    - (M8) `approval_live_reads_with` letting type 5 skip the `u` stop → AC7;
    - (M9) check 20's fact term removed → AC10;
    - (M10) the frame shortened or lengthened by one byte → AC3's golden bytes and short-payload test;
    - (M11) the ring's empty marker colliding with a live entry → AC11.

    Back up and byte-compare mutated sources, and restore with a fresh mtime. Parse `cargo test` without `-q`. Log to `story-8-7-review.mutation.log`.
13. **Gates and footprint.**
    - **Blockchain** under the DEC-255 matrix: `cargo test --lib --no-default-features --features S,block-size-2015` and `cargo clippy --all-targets` with the same features and `-- -D warnings`, for `S ∈ {schnorr, bls-min-sig, bls-min-pk}`; `cargo fmt --check`; `cargo +nightly miri test init_` from inside the repo.
    - **chain-types, configuration** (+ `cargo test -p moonblokz-config-encoder`) **and vote:** per scheme, with clippy and fmt.
    - **node-runtime:** per scheme, plus its `thumbv6m-none-eabi` builds.
    - **Footprint:** `footprint.py --scheme S` per scheme, in the same path, before (`main`, or `story-8-5-review.footprint.json`) and after. Report flash, static RAM, pool, node peak and `on_tick`. Expected: flash and the `on_tick` / node peak down, static RAM −16 B (AC11), pool unchanged or −16 B.
      - 8.5 baseline node peak (as merged, same-path `main`): 29 688 / 47 640 / 58 080 B.
      - Margins: 21 002 / 20 578 / 20 904 B.
      - `max_nodes_fit`: 1 436 / 437 / 522.
      - Profiles 1000 / 258 / 211 fit, and DEC-327 passes.
    - Gates are logged in `story-8-7-review.gates.log`: each repo's head commit, every command after `$`, and each exit code.
14. **Knowledge base (Task 0 and completion).**
    - **Register:** DEC-504.. for the ratified D1–D6. The status cells of every row in D6's list are updated in the register's partial wording ("superseded in part by DEC-503 (…); … in force"). DEC-503's own status → "in force; built (8.7)", with a note that D2 / D6 corrected its sibling and DEC-496 points. O-053 → closed by DEC-503 (built 8.7). O-052 stays open (the stronger penalty), its amendment marked "ratified as DEC-503, built (8.7)".
    - **PRD:** FR21 (twins are siblings; a value tie goes to the tie-break, which an equivocating coalition chooses); FR22, FR27, FR40 (D5), FR45, FR46, FR47, FR70, FR71 (rewritten to the evidence carrier), FR72; FR3, FR12, FR26, FR29, FR44, FR64's twin clauses; the Notation legend (`k`'s twin sense, "A twin conflict: `c`, `P`, `f`", and `K` if D3 (a)); a 2026-12-15 DEC-503 Provenance bullet with owner 8.7. The FR index follows.
    - **Risk register:**
      - AR-002 (row and note);
      - AR-016: the twin-round residuals (1)–(5) go; the hold-free model result is recorded; the penalty-horizon residual (two consecutive full runs) is restated;
      - AR-020: the hold sentence goes, and a reversal-depth row is added — about 2–4 / 4–7 / 7–15 / 9–30 overturned confirmations at a 10 / 20 / 30 / 40 % coalition, at most `H − 1`, from `moonblokz-model` `sims/twin_reversal_sweep.sh`;
      - AR-026's twin sentence;
      - the Analysis Models list gains the reversal sweep.
    - **Security model:** §1, §2, §3 (convergence, creator share), §4 (equivocation row, liveness with the hold-free result, the stale L94).
    - **Operating model:** §3 rows L44–46; I-43 (no `m`, `k`, members); I-51; I-54 (D3); §6 L209 / L216 / L217; §7.3 step 3; §7.5 (D5's order); §7.9 rewritten (the hold, round, approval-switch and retry steps go, "disputed" is redefined, "On failure" is rewritten).
    - **Glossary:** *twin fact block*, *support message*, *slot* (D3). The FR70 hold's sense of "hold" is retired; add a `terminology-check.py` rule only if a retired form would otherwise survive.
    - **Configuration spec:** check 20 (D4), check 21 (D3).
    - **Other docs:** the algorithm doc (L249, L753, L1042, L1172), the algorithm summary (L51, L87, L122, L140, L146, L174, L211, L236, L239), the architecture (L631, L634, L646, L802, L807), `moonblokz-radio-algorythm.md` L300, ADR-015's twin-round seed and evaluation point (L22, L39, L40, L76, L119), the implementation doc L367, and system constraints L90 (D3).
    - **Index:** `moonblokz-index.md` summaries re-checked.
    - **epics.md:** a create-story note under 8.7 (D1–D6 → DEC-504..). Story 9.2 L3221 (the twin run's replay hold is moot; DEC-484's half stays). Story 9.6 L3404 (eviction against the hold and the round goes). Story 9.8 L3458–3474 (`FR70 hold`, `unapprovedBounded`, `approvalLiftsHold`, the twin instances). Story 10.1 L3526 / L3528 (the disputed flag per D5, plus a payee-guidance AC if D5 (a)).
    - **deferred-work:** 721 and 735 are narrowed (the hold, round, approval and retry parts moot); 726, 732, 734, 740 / 846, 1028 and 1072 are moot. 1058's DEC-476 nested case and AC11 item are moot; its FR53, obligation and becoming-top items stay. 1067 and 1068's twin clauses are moot. The 822–823 owner table is re-checked.
    - **Checks:** `operating-model-built-check.py` reports no finding naming 8.7, and `terminology-check.py` reports 0.
15. **Nothing new.** No new `Blockchain` field, no new public API, no new configuration parameter, and no new outcome variant (system constraints §0).

## Decisions

All six were checked against system-constraints §0.1 (DEC-139). None adds state. D1, D4 and C2 shrink RAM, flash or block bytes, D3 is a no-code choice under (a), D5 changes only KB text, and D6 is register hygiene.

**D1 — The carrier's layout (F2; DEC-278, DEC-503).** **RATIFIED (a)**, Project Lead 2026-12-15 (register number at Task 0).
- **(a) Fixed layout:** `proof_header ‖ proof_payload_hash ‖ snapshot`, `TWIN_FACT_SIZE` = `HEADER_SIZE + 36` (158 / 142 / 190 B), a fixed frame (padding after it tolerated, as today). The `m` byte, `k` and the members leave the layout, the writer and the view. It is a pre-release layout change: no version bump, and a re-init rollback (DEC-430).
- **(b) Keep the 8.6 layout, `m = 0` required:** the framing (or Tier 1) refuses `m ≠ 0`; sizes stay 159 / 143 / 191 B; `twin_fact_size(m)` stays with a single valid argument.
- **Recommendation: (a).**
  - **Minimalism (system constraints §0):** under (b) the `m` byte carries one legal value, and a validity rule and a framing branch exist only to refuse the others. That is a field kept for a mechanism DEC-503 removed.
  - **Cost of (a):** the same code paths are touched under both options (writer, view, size asserts, vote fixture). (a) deletes `twin_frame`'s variable length and `round()` / `member()`, and saves 1 B per fact block.
  - **No live chain:** no chain is live (DEC-392, DEC-430), so a layout change costs nothing.
  - **The stronger penalty (O-052):** if it ever needs payload bytes, it will need its own design anyway. Keeping `m` would be speculative.
- **Rejected:**
  - **(b):** a dead field, plus a validity rule for it, in consensus bytes.
  - **Dropping the snapshot as well:** it is FR72's FR23 inverse (DEC-279), and the vote crate reads it.

**D2 — Who makes the carrier, and the DEC-501 sibling (F4; DEC-500, DEC-501, DEC-496, DEC-200, DEC-493).** **RATIFIED (a)**, Project Lead 2026-12-15 (register number at Task 0). With it, a type-5 deviation runs exactly the deviation logic of any other block (header, run, support, evidence, FR21, DEC-200 sibling); what differs is payload-level only (the creation trigger, the FR72 effect, clean at a slot, never inside another run).
- **(a) Any admitted rank, with the generic sibling:**
  - the top makes it in normal form;
  - an FR47-admitted lower rank makes it in deviation form, an ordinary deviation with its own FR27 approval (DEC-501 (a));
  - DEC-200's sibling re-proposes a silent proposer's type-5 deviation byte-equal, like any deviation: `sibling_due`'s type-5 exclusion goes, and `build_sibling_into`'s type-5 arm stays.

  This settles DEC-503's "DEC-501 … in whole or part" as "in part" and corrects O-052's amendment ("the fact-block sibling … would go") and the epics AC.
- **(b) Top only:** only the top makes the carrier, in normal form. Validity refuses a deviation-form fact block (a new rule), and grace-admitted ranks make ordinary deviations only.
- **(c) As O-052's amendment and the epics AC read:** keep DEC-501 (a) and remove the sibling (exclude every type 5 in `sibling_due`, delete the arm).
- **Recommendation: (a).**
  - It is DEC-503's own rule ("made by any admitted rank"), and the code already builds it (8.5).
  - The sibling is the liveness half: without it a silent proposer of a deviation-form fact block freezes its branch. The creation gate refuses inside the run, the top creates nothing at `p` (DEC-496), and no sibling comes — the freeze DEC-501 (b) closed. An equivocator can trigger it on purpose, by making the conflict itself and staying silent as the rank that records it.
  - The sibling arm is about six lines. Only the round check in front of it goes (F4).
- **Rejected:**
  - **(b):** the penalty is lost on that side whenever the top is silent at the conflict's horizon. It is also a new validity rule and a narrower DEC-503.
  - **(c):** a freeze a single silent proposer controls, which is exactly what DEC-503 removes elsewhere.

**D3 — The fate of DEC-502 (F8, F13; DEC-265, DEC-502, O-052 (3)).** **RATIFIED (a)**, Project Lead 2026-12-15 (register number at Task 0).
- **(a) Keep `K = ⌊H/2⌋` from `H = 6`, with its reason restated:** a deviation run's evidence lands by `p + K`, so a carrier delayed by one full run still lands by `s + K + 2 ≤ s + H`, inside the FR58 horizon where the producer still holds the other twin. The penalty reaches the chain: O-052's check (3), which DEC-503's results left open. The residual is two consecutive full runs (as before), and `H < 6` (`K = H`). No code change. The PRD Notation legend gains `K`.
- **(b) Revert to `K = H` (DEC-265):** revert `dc31bac` / `94f750b` (F13). Clean positions return to about 2 % at the defaults, and check 21 is `W mod H == 0` again (`H = 40` on `W = 500` is refused again).
- **(c) Allow the carrier inside another run:** a fact block as valid run content beside replays and the evidence.
- **Recommendation: (a).**
  - DEC-503 makes the penalty, with confirmation depth, the main protection ("a stronger penalty weighs more").
  - Under (b) the penalty is lost whenever a replay-filled deviation run follows the twin. That is not luck: the coalition DEC-503 prices can arrange it. One member equivocates at `s`, the next top is a silent member, an honest lower rank deviates at `s + 1`, and FR48's deterministic obligations fill the run. So the equivocation goes unpunished on the branch the coalition chooses.
  - The cost of (a) is small, because a clean slot is not lost capacity. It is a block position reserved for clean content: approval evidence, or transactions with no registration and no UTXO output — node-to-node balance transfers (DEC-265). When the mempool holds clean transactions, the slot block fills as any other (FR45 counts only clean candidates there), so a mixed workload loses nothing. The only cost is DEC-265's wait — a slot with no clean transaction pauses until one arrives, and no empty block is made — which hits a UTXO-only or registration-only workload at about 4 % of positions instead of 2 %. That wait was accepted when DEC-502 was ratified, and it is already built.
  - This is a weighing of what each option buys, not a frequency argument.
- **Rejected:**
  - **(b):** an attacker-controllable escape from the only twin penalty, traded for a wait that only a workload with no clean transactions ever feels.
  - **(c):** breaks DEC-281's run exclusivity and FR27's "replays and then the evidence" (DEC-484's `RunContent`). It is a new validity case for a gap (a) closes without code.

**D4 — Check 20's fact-block term (F9; DEC-482).** **RATIFIED (a)**, Project Lead 2026-12-15 (register number at Task 0). With D1 (a): the carrier block is 280 / 248 / 344 B; it binds on Schnorr at `r ≤ 3` (evidence floor 276 B at `r = 3`, 308 B at `r = 4`) and on every BLS chain at every `r ≤ 50` (evidence floor 180–192 / 276–288 B).
- **(a) Shrink to the carrier:** `block_size_limit ≥ HEADER_SIZE + TWIN_FACT_SIZE` beside the evidence term (280 / 248 / 344 B under D1 (a)). It binds on every BLS chain and on Schnorr at `r ≤ 3`.
- **(b) Drop the term:** the builder refuses a carrier that does not fit.
- **Recommendation: (a).** Check 20's own reason ("without it … could never be …") applies unchanged. On a chain where the carrier does not fit, no equivocation is ever penalised, and after DEC-503 the penalty is the main deterrent. The cost is acceptance-only, with no runtime code.
- **Rejected:**
  - **(b):** an acceptable chain with no twin penalty, on every BLS chain whose `block_size_limit` sits between the evidence floor and the carrier.

**D5 — FR40 and payee confirmation guidance (F10; FR40, DEC-182, DEC-274, DEC-503).** **RATIFIED (a)**, Project Lead 2026-12-15 (register number at Task 0): KB guidance, no new API. FR40 already names "an adjacent coalition cluster" and an approved deviation (about `required_support` blocks) among the below-`H` reversals; D5 adds DEC-503's coalition route and the post-reveal nature of the flag.
- **(a) KB rule and guidance, no new API:**
  - **The disputed flag:** FR40's flag loses its approval clause. It is set while a block at or below the confirming block has a known FR70 twin within the FR58 switch bound, and it clears only by depth ≥ `H` or by the twin leaving the bound.
  - **New text in FR40:** below `H` a confirmation can also be overturned by a coalition holding consecutive top positions (DEC-503). The disputed flag reports a revealed twin, not a pending reversal.
  - **The depth table:** in AR-020, with security model §3 citing it. A payee assuming a coalition share `φ` needs more than the depth that share can overturn (about 2–4 / 4–7 / 7–15 / 9–30 at 10 / 20 / 30 / 40 %), i.e. a depth of at least 5 / 8 / 16 / 31, from DEC-503's simulation: an estimate, not a bound, with `N` 30–300. `final` (`H`) stays the only irreversible point.
  - **Story 10.1** gains an AC: the flag per this definition, plus the text in its API doc.
- **(b) A new response field:** for example a "safe for share φ" depth computed per query.
- **(c) Only `final`:** advise waiting for `H` (50 blocks, about 12.5 h at the 15-minute default interval) and give no shallow-depth table.
- **Recommendation: (a).**
  - The depth is already in the FR40 response, so the payee's rule is a comparison the caller makes.
  - The table is a simulation estimate whose inputs (coalition share, `N`, traffic) the node cannot know, so it belongs in the KB as risk guidance, not in consensus code.
  - (a) also corrects a rule DEC-503 broke: FR40's "no approved FR71 fact block" can no longer happen.
- **Rejected:**
  - **(b):** an API field computed from an assumption the node cannot observe; new public surface (system constraints §0).
  - **(c):** correct but unusable for everyday payments, against the public positioning ("everyday use"). The table states what a shorter wait risks, and leaves the choice with the caller, as FR40 already does.

**D6 — The superseded list (F11; DEC-503).** **RATIFIED**, Project Lead 2026-12-15, as listed; no register row of its own (it is the status cells plus one sentence in DEC-503's status). D1–D5 → DEC-504..508 in order. The register status cells are set as follows.
- **Superseded whole by DEC-503:**
  - DEC-277 (its (b) penalty-only form survives only as this story's carrier, stated in the D-row);
  - DEC-282, DEC-283, DEC-284, DEC-470, DEC-474, DEC-475, DEC-476 (restated as the penalty-horizon residual in AR-016), DEC-479, DEC-487, DEC-490, DEC-498.
- **Superseded in part:**
  - **DEC-163:** the hold goes; no freeze and the disputed flag stay.
  - **DEC-273:** the FR22 hold goes; "no conflict state" and the twin predicate stay.
  - **DEC-276:** the run, freeze, round, support rule, hold exemption and retries go; detection and the fact block as the next block stay.
  - **DEC-278:** `m`, `k`, members, the kind check and the round sizes go; the layout per D1.
  - **DEC-281:** the round-opener's own run goes; clean at a slot, refused in another run, and the deviation-form run stay.
  - **DEC-445:** the twin run and its accumulator go.
  - **DEC-481:** rounds first goes; lowest `s` first stays.
  - **DEC-482:** the round term; per D4.
  - **DEC-483:** the hold-lift and round reasoning go; the Tier 1 bound and the scan stay.
  - **DEC-484:** the twin-run half goes; deviation runs stay.
  - **DEC-494:** the twin-retry hand-out goes.
  - **DEC-495:** the twin retries go.
  - **DEC-500:** (a)'s round and (c) go; (b) survives as DEC-501's "either kind arms".
  - **DEC-501:** "the penalty-only one, since round openers have retries" is reworded; (a) and (b) stay per D2.
  - **DEC-502:** per D3.
- **Unaffected (removed from DEC-503's list):** DEC-279, DEC-280, DEC-477, DEC-478, DEC-480 (their round reasoning is noted as moot in the status cell; the rules stay), and **DEC-496** (no twin content: the top's rule at `p` applies to every approval-less run).
- **Status notes only** (a twin clause becomes moot): DEC-183, 185, 192, 195, 198, 199, 203, 216, 218, 219, 230, 233, 258, 317, 329, 386, 388, 396, 398, 410, 442, 458, 459, 466, 491, 492, 493.
- **Recommendation:** as listed. This exceeds DEC-503's "(DEC-276..283, DEC-474..476, DEC-478..484, DEC-490, DEC-496, DEC-498, DEC-500, DEC-501, in whole or part)" by DEC-163, 273, 284, 445, 470, 487, 494 and 495, and drops DEC-479..480's whole-row reading (DEC-480 stays) and DEC-496.
- **Rejected:** applying DEC-503's range literally. It would mark rules in force (DEC-477, 478, 480, 496) as superseded and leave dead rules (DEC-470, 284, 487) in force.

**Choices made without a decision.** They are stated so the Project Lead can object; each follows from a ratified rule.
- **C1:** the scan orders conflicts by lowest `s`. It is DEC-481's within-rounds rule, now the only kind, and the nearest FR58 reclaim.
- **C2:** the ring's kind byte is dropped (AC11). Its only other value was `kind = 1`, so −16 B static RAM (system constraints §0).
- **C3:** a type-5 deviation gets the ordinary `u` stop (F5).
- **C4:** DEC-477 (at once) and DEC-480 (rule-3 skip) stay in force, though their round reasoning is moot. The penalty's timing and the peers' 13.4–14.2 s BLS verification still justify them.
- **C5:** `twin_of`'s verify-then-build and forged deletion stay in the tick (DEC-478 (2)).

## Tasks / Subtasks

- [x] **Task 0 — KB PR, after ratification** (done 2026-12-15: moonblokz-info #121, draft, commit a058ecf) (`moonblokz-info`, branch `story-8-7-twins-by-branch-value`, draft PR against `main`) (AC: 14)
  - [x] Re-verify the free numbers (DEC-504.., O-054); add register rows for the ratified D1–D6; set the D6 status cells; set DEC-503's and O-053's status.
  - [x] PRD, FR index, Notation and the Provenance bullet; then the risk register, security model, operating model, glossary, configuration spec, algorithm doc and summary, architecture, radio doc, ADR-015, implementation doc, system constraints and index (AC14 list).
  - [x] epics.md notes (8.7, 9.2, 9.6, 9.8, 10.1) in the workspace `_bmad-output`.
  - [x] `terminology-check.py` 0, and `operating-model-built-check.py` with no new finding.
- [x] **Task 1 — DEC-502 per D3** (AC: 9). Done: (a), configuration `clean_slot_spacing` doc (840f5d7). Under (b): revert first, run the suites, then continue. Under (a): only the doc.
- [x] **Task 2 — chain-types carrier layout** (AC: 3, D1) — done: chain-types 698665a, vote a81d928; writer, view, const asserts, tests; the vote crate's fixture.
- [x] **Task 3 — Configuration check 20** (AC: 10, D4): `check_evidence_room`, the `config-encoder` test, per-scheme boundary tests; then the blockchain `SMALL_BLOCK_SIZE_LIMIT`.
- [x] **Task 4 — Remove the hold** (AC: 1, 2): `switch.rs`; fix the `twin_chain` / `twin_chain_long_as` fixtures (make `twin_y` lighter, or build on the FR21 winner); the F6 dependents; the two convergence tests.
- [x] **Task 5 — Remove rounds, retries, the twin run and self-support** (AC: 7): the Code map, file by file; delete the tests in the Test map; rewrite the rest to the penalty-only form.
- [x] **Task 6 — Validity** (AC: 3): Tier 1 framing; `judge_twin_fact` rules 1–4b and 7; the `ValidationReason` variants.
- [x] **Task 7 — Producer and sibling** (AC: 4, 5, D2): `due_twin_fact` (order by `s`), `emit_twin_fact`, `build_twin_fact_into`, `opener_form`; `sibling_due`; the tests.
- [x] **Task 8 — Grace** (AC: 7): `GraceState` two-valued; `restart_grace_if_moved`, `settle_grace`, `rank_instant`; keep `fact_due_direct`; the tests.
- [x] **Task 9 — The ring's kind byte** (AC: 11, C2).
- [x] **Task 10 — FR72 across a real switch** (AC: 6, F7).
- [x] **Task 11 — Mutation run** (AC: 12).
- [x] **Task 12 — Gates and footprint** (AC: 13).
- [x] **Task 13 — Completion** (AC: 14): the test ledger (DEC-402), KB completion rows, deferred-work closures, draft PRs against `main` (never stacked), story → review.

### Review Findings

Code review 2026-12-15: Blind Hunter, Edge Case Hunter and Acceptance Auditor, all three layers completed. 0 decision-needed, 16 patch, 0 defer, 13 dismissed. All 16 applied (batch, Project Lead): blockchain 2e39cb1, configuration 25d32e1, story notes (P15). P1: the ticked node is the one whose own child of `p − 1` lost FR21 (the sibling maker under schnorr / bls-min-sig, node #0 under bls-min-pk); a `holds_own_child`-disabled mutant fails it, through `blocks.rs` `insert_at`'s FR11 dedup assert (deterministic signing makes the second own child byte-equal). P10: the scenario was moved to clocked, content-holding nodes delivered at #5's rank instant, so supports exist ([0, 1, 1, 0, 1]); a ring mutant that always answers Free fails it. P3's nine reads are derived in the test doc. Gates (42 / 42) and mutation (14 / 14) re-run at the final heads; production changed only in visibility and docs, so the footprint stands.

- [x] [Review][Patch] P1 — AC8's re-homed own-child check cannot fail for its stated reason. The ticked node `l`'s head is its own fact block, so `creator == local` refuses before DEC-451. Tick the sibling maker after its sibling, whose only stop is `holds_own_child` [api/tests/fallback.rs `a_silent_penalty_only_proposer_gets_a_sibling`]
- [x] [Review][Patch] P2 — Stale "(held by the caller)" in a kept test doc [api/tests/twin.rs `the_twin_check_is_unknown_when_a_read_fails`]
- [x] [Review][Patch] P3 — Placeholder messages "ATTEMPTS" / "READS" and an unexplained read count of 9. Derive each read and attempt in the doc and messages [api/tests/twin.rs `a_failed_read_deletes_nothing`]
- [x] [Review][Patch] P4 — New docs cite `lifecycle.qnt` by line number (DEC-266); the test names suffice [api/tests/twin_producer.rs `tie_converges`, `nested_converges`]
- [x] [Review][Patch] P5 — `pub(super)` left on items that lost their cross-file callers [api/support.rs `evidence_deviation`, `sign_support`; api/proposer.rs `rank_members`]
- [x] [Review][Patch] P6 — DEC-506 not cited where the Code map asked [api/mod.rs `ValidationReason::SlotNotClean` doc; api/evidence.rs `slot_rule` doc]
- [x] [Review][Patch] P7 — DEC-500 cited for the arming, whose surviving half is DEC-501 (a); "opener" round vocabulary in a doc [api/tests/switch.rs `fr22_non_triggers_compare_nothing`; api/tests/twin_producer.rs `a_node_that_is_not_the_top_waits_for_its_rank`, `the_producer_records_a_twin_fact_block`; api/tests/fallback.rs]
- [x] [Review][Patch] P8 — `twin_y`'s doc claims "`a3`'s value and size", but its vote differs and it rebuilds `a3` from the fixtures' parameters. Say what holds: FR21-lighter by `lighter_twin` [api/tests/fact.rs `twin_y`]
- [x] [Review][Patch] P9 — The restart test's doc claims an FR2-versus-adoption difference that no longer exists without the hold. Restate what it pins: the restart keeps the FR21 choice [api/tests/twin.rs `a_restart_resumes_on_the_fr21_best_twin`]
- [x] [Review][Patch] P10 — The nested convergence test never checks that no node supports both twin deviations (FR12 non-conflict, the ring without its kind byte) [api/tests/twin_producer.rs `nested_converges`]
- [x] [Review][Patch] P11 — Doc and comment disagree (#12 versus #13, the roles) [api/tests/fact.rs `deviation_fact_world`]
- [x] [Review][Patch] P12 — `votes_of` is defined twice; move it to fixtures [api/tests/fallback.rs, api/tests/twin_producer.rs]
- [x] [Review][Patch] P13 — A dead closure parameter `_r` [moonblokz-configuration src/tests.rs check-20 test]
- [x] [Review][Patch] P14 — `twin_chain_long_as` / `long_genesis_as` keep a `local` parameter whose only non-zero caller was deleted [api/tests/twin_producer.rs]
- [x] [Review][Patch] P15 — Completion Notes omit the `grace.rs` rewind test's fixture change (the Test map said "keep unchanged") and M10's actual killers [story file]
- [x] [Review][Patch] P16 — The `s + K + 2 ≤ s + H` reason is stated without its range: it holds from `H = 6`, and below it is DEC-506's residual [configuration `clean_slot_spacing` doc; api/evidence.rs `is_clean_slot` doc]

Dismissed (13):
- `settle_grace` stays Unarmed in an empty-mempool run. The FR47 arming is content-driven for every deviation run, as in 8.5; the chain idles, it does not freeze.
- `H < 6`: DEC-506's ratified residual (P16 states its range).
- The forged twin is now caught by the replay: AC1's decided behaviour.
- `trusted_zone` unused: clippy `-D warnings` is clean.
- The "penalty-only" test names: DEC-503's own term for the carrier.
- "Silent or support" matches: the receive outcome is incidental to those assertions, the established pattern.
- The approval `m` u8 assert: still present.
- The redundant size test.
- The vote fixture's zero payload hash: the vote crate never verifies a proof.
- The scheme-dependent `rules.rs` expectation: F12, the winner computed by Rust's order.
- The `k = 0` evidence path: unreachable under I-09; the helper kills M7.
- M10 killer naming: informational, folded into P15.
- The footprint peak: informational, folded into P15.

## Dev Notes

### Code map (production, `moonblokz-blockchain` @ `1bc322e`; cite by file and function, DEC-266)

**`api/fact.rs`**
- **Delete:** `TwinRound` (9–19), `fact_subgroup_holds` (471–499), `twin_subgroup` (501–569), `creator_at`, `evaluate_twin_support` (578–639), `twin_round_key` / `twin_round_of` (641–667), `on_chain_twin_support_holds` / `twin_member` (669–706), `holds_twin_approval` / `fact_sequence` (708–774), `approved_against` (776–823), `fact_members`, `is_twin_round` / `opens_round_at` (840–857); the `RING_KIND_TWIN` and `twin_seed` imports.
- **Narrow:** `judge_twin_fact` (206–368) loses rules 5 (270–273) and 6 (306–356) and its doc.
- **Keep:** `CreditDrop` and its kin (21–179), `fact_own_twin`, `proof_is_verified_twin`, `verify_fact_proof`, `fact_unique`.

**`api/twin.rs`**
- **Delete:** `DueRetry`, `fact_rank`, `round_members`, `create_twin_retry`, `twin_retry_due`, `emit_twin_retry`, `opener_proof`, `own_twin_round`, `self_support_due`, `make_self_support`.
- **Narrow:**
  - `due_twin_fact`: the order key becomes `s`.
  - `emit_twin_fact`: remove the members / `m` / `FactSkipped` block (171–185) and `if m > 0 approval.open` (221–222). Keep the `twin_of` settle, the forged deletion, and `rank > 0 → open_approval`.
  - `build_twin_fact_into`: the `members` parameter goes.
  - `opener_form`: the `round` parameter goes.
  - `RetryForm`: drop `round`.
  - The module doc.

**`api/grace.rs`**
- **Delete:** `GraceState::Twin`, `run_opener`, `twin_run_open`, `twin_opener_held`, the twin block in `restart_grace_if_moved` (156–165), and the `Twin` arm of `rank_instant`.
- **Narrow:** `restart_grace_if_moved` loses `rebase_twin` (callers `grace.rs:229`, `calls.rs:88`, `admission.rs:689`); `settle_grace` (230); docs 14–24, 30, 129–133, 216–222, 298.
- **Keep:** `fact_due_direct`.

**`api/switch.rs`**
- **Delete:** `twin_held` (163–214) and `unheld_switch_target` (216–232).
- **Change:** `compare_and_switch` (245) calls `switch_target`; the `Twin::Unknown` doc (24–26).

**`api/evidence.rs`**
- `opens_run` (5–13) narrows.
- `deviation_sum` (52–80) loses `top_allowed`.
- `judge_evidence` (316–335, 389, 398, 457): the carried / `twin` branches go.
- `deviation_run_at` (675–677).
- Docs 147 / 174 (D3).
- **Keep:** `run_rules`' type-5 refusal and `slot_rule`'s type-5-is-clean.

**`api/proposer.rs`**
- `build_evidence_into` (271–280, 372): the `twin` flag goes.
- `create_own_block` (494–545): the self-support line, the retry block and the `FactSkipped` fallback go; it becomes `return self.emit_twin_fact(head, f, due, rank)`.
- `approval_step` (855–888): the twin `Hold` goes.
- Docs 46–48 and 177–179.

**`api/support.rs`**
- The twin arms in `support_is_acceptable` (123–132, 143–152) and in `evaluate_support` (644–651) go.
- `approval_live_reads_with` (277, doc 261–263): F5.

**`api/sibling.rs`**
- `sibling_due` (99–105): the `opens_round_at` read goes.
- Doc 88–91.
- **Keep:** the `build_sibling_into` type-5 arm (D2).

**`approval.rs`**
- **Delete:** `twin_seed` / `TWIN_SEED_PREIMAGE_SIZE` (67–83), `RING_KIND_TWIN` (159–162), `NonConflictRing::holds` (267–274), `ActiveSetCounter::count_of` (598–603).
- **Under C2:** the kind byte and `RING_KIND_*`.
- **Docs:** 156–157, 278–279, 423.
- **Keep:** the accumulator, `ApprovalStep`, the seeds, `SupportDedupe`, and the test seams `FACT_PROOF_VERIFICATIONS` / `TWIN_MATCH_READS`.

**Other blockchain files**
- `creation.rs`: delete `Creation::FactSkipped`; simplify `creation_instant` (162, 175); docs 146–155, 207–214.
- `schedule.rs`: delete the `FactSkipped` arm (156) and `.or_else(self_support_due)` (160).
- `staged_validation.rs` `tier1_twin_fact_block` (382–411): the members check goes, the framing per D1, doc 382–386.
- `mod.rs`: delete the `ValidationReason::{TwinFactKind, TwinFactSubgroup}` variants (392–397); comments 367 and 746–752.
- `acquisition.rs` doc 1212.

**chain-types `block.rs`**
- 524–699: the constants, `twin_fact_size`, `write_twin_fact`, `twin_frame`, `TwinFactView`, the size asserts (546–558).
- The type-5 arm of `BlockView::content_length`.

**configuration `lib.rs`**
- `clean_slot_spacing` doc (177–181, D3).
- `check_evidence_room` (1905–1933, D4).
- Doc 1133 ("between twin retries (DEC-490)").
- `tools/config-encoder/src/lib.rs` 1113–1128.

**vote `lib.rs`**
- No production change: `twin_reset` reads `creator()` and `snapshot()`.
- The test fixtures (`make_twin_fact_block`, L2528–2611) build through the writer.

### Test map (`src/api/tests/`)

**`fact.rs` (1 586 lines)**
- **Delete:** L610, 624, 661, 687, 811, 831, 849, 864, 948, 1110, 1305, 1337, 1370, 1382, 1412, and the helpers `fact_round`, `opener_on_y`, `approval_on`, `approval_over` (≈ 660 lines).
- **Keep:** L336, 348, 584, 1233.
- **Rewrite:** L369, 428, 459, 527, 545, 643, 719, 748, 877, 900, 921 (its penalty half only), 1051, 1088, 1139, and the helpers `fact_with`, `fact_form`, `fact_form_raw`, `fact_on`, `fact_at`, `twin_chain` (F6).

**`twin.rs` (410 lines)**
- **Delete:** L288, 314.
- **Keep:** L86, 158 (rename), 193, 267, 340 (rename).
- **Rewrite:** L37, 109, 238 (read count 8 → 9), 358, 379.

**`twin_producer.rs` (1 272 lines)**
- **Delete:** L25, 503, 538, 629, 680, 822, 859, 1049, 1087, 1104, 1208, and the helpers `twin_round_end_to_end`, `follow`, `multi_member_world`.
- **Keep:**
  - the helper `multi_member_world_on`, the base for AC2;
  - L51, 91, 259, 274, 327, 366, 381, 571, 775, 1173.
- **Rewrite:** L76, 103, 119, 140, 290, 309 (it now records the lower `s`, penalty-only), 347, 422, 464, 610, 725 (DEC-483 without the evidence), 798, 1133 (penalty-only at `s + H − 1`, keep the proof counts), and the helper `twin_chain_long_as`.

**`fallback.rs` (1 040 lines)**
- **Delete:** L360, 407, 456, 529, 877, 904, and the helpers `round_zero`, `holding_round_zero`.
- **Keep:** L958, L991 (D2), `twin_of_a5`, `tops_to_the_late_side`, `on_the_late_side`, and the ~520 deviation-fallback lines.
- **Rewrite:** L779 ("conflict" instead of "round"), 794 (penalty-only at the first expiry), 840 (or delete; `fact.rs:1233` covers it), 1028.

**Other test files**
- `grace.rs:265`: delete.
- `evidence.rs:1133`: rewrite.
- `rules.rs:622`: rewrite.
- `switch.rs:1824`, `:1939`, `:2195`: rewrite the read counts.
- `approval.rs:1022`: rewrite (C2).
- `fixtures.rs` `SMALL_BLOCK_SIZE_LIMIT` (≈ 475–500): D4.
- Keep unchanged: `pacing.rs:406` and `:434` (DEC-477/478), `grace.rs:629`, `proposer.rs:1247`.

**Other crates**
- configuration `tests.rs:1347`: rewrite (D4). `tests.rs:1287` / `:1324` only under D3 (b).
- chain-types `block.rs` tests (L2712–2976): rewrite under D1 (a); delete L2773 `twin_view_reads_every_field_of_a_round_opening_block`.

**Reference:** the 51 tests that fail with the hold off (experiment A) are listed in the session's scratch notes. Re-derive them with the M1 mutant rather than trust the list.

### The carrier, end to end (AC3–AC6)

1. **Detection.** At `f`, the producer scans the active branch's `s ∈ [max(1, f − H), f − 1]` for a held sibling `y` of the active `x` (same `c`, same `P`, type 1..=5), with no type-5 fact block for `(c, s)` on the branch (`fact_unique`). It takes the lowest `s`.
2. **Verify.** In the tick, `twin_of` verifies an unverified `y` (bit 5); a forged `y` is deleted.
3. **Build.** The block is `y`'s header ‖ SHA-256(`y`'s payload) ‖ `grown(av(c))` at the head. The top builds it in normal form; an admitted lower rank builds it in deviation form and opens its accumulator. It goes through `admit_created` as `SendCreatedBlock`.
4. **Peers.** A peer runs Tier 1 (framing, proof type, `0 < s < f`) and I-43 rules 1–4b and 7, with the rule-3 skip on a verified match. FR72 then resets `c` and drops its credits for `H` blocks.
5. **Either side.** The node on `y`'s branch does the same with `x` as the proof.
6. **FR21 decides.** Whichever branch FR21 keeps carries its own side's evidence. A switch undoes the losing side's penalty (FR23) and applies the winner's.

### Previous story intelligence (8.5, 8.6)

- **8.6:**
  - The detection scan, builder, rule-3 skip, DEC-483 and DEC-484 survive; build on them, don't rewrite them.
  - 8.6's "one subgroup function" (AC10) was twin-only (F3), so it goes whole.
  - The `set_run_positions_obligated` seam stays for deviation runs (deferred-work 1057); the 6.13 fact test among its 32 users may vanish.
- **8.5:**
  - DEC-501's sibling arm and `fact_due_direct` stay (D2).
  - The grace `Twin` state, DEC-490/498 and the DEC-500 retries go.
  - 8.5's review found the twin re-base and the marker interplay (RD2 / RD3): the restart-on-head-move (DEC-499) stays and must keep its tests green once `rebase_twin` is gone.
- **Code review flow:** present decisions one at a time; a final "mehet" means apply all. The review HTML has an overview diagram first, then an "algorithmic changes nobody decided" panel, then worked examples; C1–C5 seed that panel.
- **Fixtures:**
  - Known fixture traps apply: registration plus complex in one block, a full-W6 extension must be a snapshot, Tier 2 may delete before a walk, the test mempool is byte-full at 15 under `bls-min-pk`, and `TEST_W` slots are #3, #7, … (DEC-502, D3 (a)).
  - Fix invalid fixtures, not code.

### Git intelligence

- **blockchain:** `1bc322e` (merge #65 story-8-5-grace), `dc31bac` DEC-502, `3ce33a5` DEC-501, `ca4069f` DEC-500, `d35a6db` 8.5 review.
- **configuration:** `509c9b6` (merge #22), `94f750b` DEC-502 check 21.
- **chain-types:** `1700297` (merge #20), `3adae17` the public writer (8.6 AC9).
- **model:** `48f1f66` (merge #6), `817b219` the reversal simulation, `30ee0fd` the hold-free lifecycle, `32ab7b3` the H / H/2 slot lifecycle.

### Flow

No worktree. Per repo, branch `story-8-7-twins-by-branch-value` off `main` in the repo's own directory. Open draft PRs against `main`, never stacked. Gate logs record exit codes. Re-measure the footprint after the dependency moves, in the same path (`footprint.py --base` shifts by build path).

### References

- DEC-503 and O-052 / O-053: `moonblokz-info/moonblokz-decision-register.md` L302, L602, L603.
- PRD: FR21 (L264–268), FR22 (L271), FR27 (L282), FR40 (L301), FR45–FR47 (L310–312), FR70–FR72 (L361–363).
- Operating model: I-43 (L121), §7.9 (L347–362).
- Risk register: AR-016 (L36, L208–219), AR-020 (L40, L237–259).
- Configuration spec: check 20 / 21 (L392–393).
- `moonblokz-model`: `lifecycle.qnt` `noHoldTieConvergesTest`, `noHoldNestedConvergesTest`, `sims/twin_reversal_sweep.sh`.
- Stories 8.5 and 8.6 in `_bmad-output/implementation-artifacts/`, and `deferred-work.md`.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (claude-opus-5-5)

### Debug Log References

### Completion Notes List

- Ultimate context engine analysis completed - comprehensive developer guide created (create-story, 2026-12-15).
- **Implementation (2026-12-15).** chain-types 698665a (DEC-504 fixed layout), vote a81d928 (fixture), configuration 840f5d7 (DEC-507 check 20, DEC-506 doc), blockchain 8e45cae, dfd27a1, f22bd9d, 36439f4, 4eedcf8 (+1143 / −3637). Renames: `RetryForm` → `FactForm` (no `round`), `opener_form` → `deviation_form`. `SMALL_BLOCK_SIZE_LIMIT` 289 / 257 / 353 → 280 / 248 / 344 B, pinned per scheme; no fixture block moved (chain_config.rs and utxo.rs assertion sites unchanged).
- **Gates** (`story-8-7-review.gates.log`, final heads, 42 / 42 rc=0): per scheme chain-types 113, configuration 77 + 1, config-encoder 33, vote 79, blockchain 927 (1 ignored), node-runtime 9 tests, every clippy `-D warnings` and thumbv6m build; fmt in all five repos; miri `init_` 6 passed.
- **Mutation** (`story-8-7-review.mutation.log`, schnorr, backed up, restored by cmp with a fresh mtime): 14 / 14 killed — M1, M2, M3a/b, M4, M5, M6 (vote `undo_block` ignoring the twin snapshot), M7, M8, M9, M10a/b/c, M11. M10's killers are the short-payload / padding test and the view test (`content_length_refuses_a_short_twin_payload_and_frames_padding_away`, `twin_view_reads_every_field`); the golden `twin_payload_layout_is_pinned` takes its length from the builder, so it pins the bytes, not the frame.
- **Footprint** (`story-8-7-review.footprint.json`, `main` vs branch in the same path): node flash −7 544 / −7 596 / −7 516 B; static RAM and pool −16 B (C2); `on_tick` −112 / −256 / −152 B; `receive_block` −528 / −728 / −624 B; node peak 29 688 / 47 384 (−256) / 58 080 B; margin 21 018 / 20 914 / 20 920 B; `max_nodes_fit` 1 436 / 439 / 523 (profiles 1000 / 258 / 211 fit); `stack_ok` and DEC-327 hold on every scheme.
- **Evidence notes (retro A3, 2026-12-16):** the footprint JSON was measured at the dev-story heads (blockchain 4eedcf8); the code-review heads changed production only by three `pub(super)` → private and docs, so it stands. The mutation log records verdicts and the clean heads, not each restore: `mut87.py` restores by copy + byte compare + fresh mtime. The configuration clippy gate ran with `-p moonblokz-configuration`; config-encoder clippy `-D warnings` was run on merged `main` (a0df7d2) per scheme: rc=0 ×3.
- **Test map deviation:** `api/tests/grace.rs` `the_run_cases_rewind_follows_the_ram_checks` ("keep unchanged" in the Test map) now builds its twin with `lighter_twin`: under bls-min-sig the old twin won FR21 once the hold was gone (F6).
- **Noted, no decision needed:** (a) a wire type-5 block with trailing bytes is still refused by Tier 1's FR27 no-trailing-bytes rule, as every type is; the chain-types frame cuts padding (AC3's "as for every other type"). (b) Twin fixtures pick their winner with Rust's own FR21 order (`lighter_twin`, `tip_rank`), since the size/hash tie-break differs per scheme (F12).
- **Test ledger (DEC-402).**
  - AC1 (the 6.12 forged-sibling deletion keeps its outcome but now happens on the switch's signature pre-pass / replay, not before any walk; the 6.12 test is replaced by `a_forged_sibling_is_deleted_on_the_switch`): `fr21_switches_to_the_heavier_twin`, `a_lighter_twin_stays_a_side_branch`, `a_forged_value_twin_is_attempted_and_deleted_on_the_replay`, `a_restart_resumes_on_the_fr21_best_twin`, `a_forged_sibling_is_deleted_on_the_switch`, `twin_handling_is_replay_deterministic`.
  - AC2: `twins_of_a_tie_converge_on_the_fr21_best` (`noHoldTieConvergesTest`), `twin_deviations_converge_on_the_fr21_best` (`noHoldNestedConvergesTest`), each replayed twice.
  - AC3: chain-types `write_twin_fact_round_trips_through_the_view`, `content_length_refuses_a_short_twin_payload_and_frames_padding_away`, `twin_payload_layout_is_pinned`, `write_twin_fact_matches_hand_placed_bytes`; blockchain `tier1_frames_the_fixed_payload`, `every_i43_rule_refuses_its_violation` (rules 1, 2, 3, 7); vote twin-reset tests green on the new fixture.
  - AC4: `a_side_twin_makes_the_fact_block_due_at_once` (At(now), empty mempool), `the_tick_builds_the_fact_block_and_opens_no_run` (f = s + 1, byte-identical to `fact_on`), `a_conflict_at_s_plus_h_minus_one_is_built_penalty_only`, `a_late_conflict_is_built_at_s_plus_h`, `of_two_conflicts_the_lower_sequence_is_recorded_first`, `a_verified_twin_spares_the_proof_verification` (DEC-480 seams), `rank_one_makes_the_fact_block_in_deviation_form_when_the_top_is_silent`, `a_peer_admits_the_penalty_only_form_and_applies_fr72`.
  - AC5: `a_silent_penalty_only_proposer_gets_a_sibling` (sibling admitted at a peer, FR72 once).
  - AC6: `fr72_is_undone_and_reapplied_across_a_real_switch`.
  - AC7: `a_deviation_sum_with_no_rank_above_the_proposer_is_refused`, `a_deviation_form_fact_block_gets_the_ordinary_u_stop`; deleted tests per the Test map; the 6.6 / 6.7 / 8.5 suites green.
  - AC8: `a_stored_own_child_blocks_a_second_child` and the other prevention tests unchanged; the `fallback.rs` own-sibling check re-homed in `a_silent_penalty_only_proposer_gets_a_sibling`.
  - AC9: configuration `clean_slot_spacing` doc; its tests unchanged.
  - AC10: `the_block_size_limit_holds_an_evidence_fixed_part_one_late_entry_and_a_fact_block` (boundary and one below per scheme; which term binds at r = 1, 3, 4, 40, 50), config-encoder floor test.
  - AC11: `an_empty_ring_slot_never_reads_as_a_live_support`, the rewritten ring tests.
  - AC12: M1–M11 above, run as 14 mutants (M3 and M10 split into M3a/b and M10a/b/c), each with its named killer in the log.
  - **Not built:** none.
- **PRs (draft, against `main`, not stacked):** chain-types #21, configuration #23, vote #17, blockchain #66, info #122 (completion rows; #121 merged).

### File List

- `moonblokz-chain-types`: `src/block.rs`, `src/lib.rs`
- `moonblokz-vote`: `src/lib.rs`
- `moonblokz-configuration`: `src/lib.rs`, `src/tests.rs`, `tools/config-encoder/src/lib.rs`
- `moonblokz-blockchain`: `src/api/{acquisition,admission,calls,creation,evidence,fact,grace,mod,proposer,schedule,sibling,support,switch,twin}.rs`, `src/approval.rs`, `src/staged_validation.rs`, `src/api/tests/{evidence,fact,fallback,fixtures,grace,pacing,rules,support,switch,twin,twin_producer}.rs`
- `moonblokz-info` (#121, #122): decision register, PRD, FR index, risk register, security and operating models, glossary, configuration spec, algorithm doc and summary, architecture, radio doc, ADR-015, implementation doc, system constraints
- Workspace: `story-8-7-review.gates.log`, `story-8-7-review.mutation.log`, `story-8-7-review.footprint.json`; `_bmad-output` `epics.md`, `deferred-work.md`, `sprint-status.yaml`

### Change Log

- 2026-12-15: create-story — F1–F13, D1–D6 proposed (awaiting Project Lead ratification), C1–C5 stated.
- 2026-12-15: D3 RATIFIED (a); its cost wording corrected (a clean slot is reserved for clean content such as node-to-node transfers, not lost capacity — Project Lead).
- 2026-12-15: D1 RATIFIED (a) — the fixed carrier layout.
- 2026-12-15: D2 RATIFIED (a) — any admitted rank; the DEC-200 sibling stays for a type-5 deviation (corrects O-052's amendment and the epics AC; the quote is theirs, not DEC-503's — found by the register edit).
- 2026-12-15: D4 RATIFIED (a) — check 20 at the carrier's size.
- 2026-12-15: D5 RATIFIED (a) — FR40 disputed flag without the approval clause, the depth table in AR-020, no new API; depths stated as at least 5 / 8 / 16 / 31.
- 2026-12-15: D6 RATIFIED — the superseded list; D1–D5 → DEC-504..508. Task 0 started.
- 2026-12-15: Task 0 done — moonblokz-info #121 (draft, a058ecf): DEC-504..508 rows, D6 status cells, PRD/FR index/models/risk register/glossary/CFG/algorithm docs; terminology-check 0, operating-model-built-check 0. Adjacent fixes: DEC-502 "chain config", security-model §4 timing row, system-constraints ring size. Workspace: epics.md notes (8.7, 9.2, 9.6, 9.8, 10.1), deferred-work.md swept.
- 2026-12-15: dev-story — Tasks 1–13 done; gates 42 / 42, mutation 14 / 14, footprint flash −7.5 KB per scheme; PRs chain-types #21, configuration #23, vote #17, blockchain #66, info #122; status → review.
- 2026-12-15: code review — 16 patches applied (blockchain 2e39cb1, configuration 25d32e1); gates 42 / 42 and mutation 14 / 14 at the final heads; status → done.
- 2026-12-16: Epic 8 retro A3 — evidence nits: same-path `main` baselines (bls-min-sig 47 640 / 20 578; `on_tick` 23 852 / 43 528 / 50 616), model citations by test name (DEC-266), AC12's 14 mutants, AC1's forged-sibling path, the dismissed list split to 13 bullets, evidence notes (footprint heads, mutation restore, config-encoder clippy).
