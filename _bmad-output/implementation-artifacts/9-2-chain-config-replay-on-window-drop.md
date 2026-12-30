# Story 9.2: Chain-Config Replay on Window Drop (FR49; FR29, FR45, FR47; DEC-512..515, DEC-532, O-054, O-055)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **All decisions settled 2026-12-20 (Project Lead): D1 RATIFIED (a) → DEC-534 (closes O-055); D2 RATIFIED (a), arming in both the direct and the run case → DEC-535 (closes O-054). Register rows at Task 0.** Both are model first (DEC-509). The `lifecycle.qnt` increment ran before this file was written: `moonblokz-model` PR #7 (draft, branch `story-9-2-chain-config-replay`). Results are under **Model increment** below. Each decision is checked against system-constraints §0.1 (DEC-139) and states its reasoning, the alternatives it rejects and why. Everything else in this story is already ratified: DEC-512, DEC-513, DEC-514, DEC-515, DEC-532, DEC-459 and DEC-484, plus E9-20, which is verified here (see F7). Dev-story starts with Task 0, after ratification. Where a ratified option differs from the recommendation, the ACs follow the ratified option.
>
> **Register numbers.** The next free numbers are **DEC-534** and **O-056**. They were verified 2026-12-20 against the register (the highest rows are DEC-533 and O-055), `_bmad-output`, and the open `moonblokz-info` PRs (none). D1 → DEC-534 closes O-055, and D2 → DEC-535 closes O-054. Re-verify both before Task 0, because a parallel KB session may take them.
>
> **Baselines (2026-12-20, `main` after Story 12.5 and DEC-533; every repo clean and level with `origin/main`):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `e38f16a` | All production work: builder, gate, FR29 term, sibling, grace arming, DEC-514/515/532, RD-B; tests; seam retirement |
> | `moonblokz-model` | `48f1f66` | The O-054 / O-055 increment: PR #7 (draft, branch `story-9-2-chain-config-replay`) |
> | `moonblokz-info` | `a9832f5` | Task 0 KB PR (register rows, PRD, operating model) and the completion rows |
> | `moonblokz-chain-types` | `2a12d40` | Read only: `BlockBuilder::set_chain_config_payload`, `build_signed_into` |
> | `moonblokz-configuration` | `a0df7d2` | Read only: ID 27 `deviation_replay_insertion_delay_ms`, check 21 (no config drop on a clean slot) |
> | `moonblokz-node-runtime` | `80ffc3b` | Read only. No `TickOutcome` change: a replay is a `SendCreatedBlock`. Its suite and its `thumbv6m` builds run as a gate. |
> | `moonblokz-node-rp2040` | `d45006c` | Footprint only (the builder's stack peak, DEC-512). The bench generator `bench_inputs.rs` must still build. |
> | `moonblokz-vote`, `moonblokz-mempool`, `moonblokz-storage` | `e843d0a`, `6eed51a`, `7270b6b` | Read only |

## Story

As a blockchain-module developer,
I want the FR49 chain-config replay built end to end:
- the creator copies the dropping chain-config block byte-equal from storage (DEC-512);
- it is created single-block-ahead and as soon as the node is eligible, before a due twin fact block;
- inside a deviation run it is paced by FR29;
- with the DEC-200 sibling and the grace schedule working when runs carry replays (O-055, O-054);
- the side-block Tier 2 kind check is added (DEC-515);
- the evidence watermark is read at `p − 1` (DEC-514);
- the twin scan runs once per root (DEC-532);

so that a chain runs past `W` (DEC-448 stalled it within `W` blocks), the configuration never leaves the window, and a run that carries replays can neither stall nor freeze.

## Context

**What the epic asks (epics.md Story 9.2, its Reconciliation notes 2026-12-16 and the E9 table; where a note and an AC disagree, the note wins).**
- **AC1–AC4 (FR49).**
  - A dropping chain-config block is replayed in the next head block. The block is copied byte-equal from storage (DEC-512).
  - The replay is single-block-ahead only.
  - It takes precedence over ordinary content and over approval evidence.
  - It is independent of FR50 trigger 2.
- **AC5 and AC7 are built and only verified here.** AC5 is the inbound refusal (9.1 binding plus 5.9 content identity). AC7 is the FR3 pass, built in 6.14.
- **AC6:** FR63 reproducibility.
- **Reconciliation notes, built here:**
  - the builder;
  - the DEC-448 gate lifted for ChainConfig;
  - the replay before a due fact block;
  - the FR53 ceiling on the builder and on a fact block (deferred-work 1058);
  - the FR29 term (DEC-459, 1038);
  - the DEC-484 seam retired, with its 32 call sites (1057);
  - the `run_obligated` mutation run;
  - deferred-work 635, 675 and 666's slot-block drop;
  - RD-B (1050);
  - DEC-512..515;
  - O-054 and O-055 (model first);
  - E9-20 (D55);
  - the builder's credit check;
  - housekeeping 687 / 688 and two stale docs.
- **DEC-532 AC:** the twin scan runs once per root at an unchanged state.

**What create-story found.** Two read-only mapping passes covered the production and test code and the KB, decision and deferred-work text. A `lifecycle.qnt` increment (D1, D2) was also run. No production repository was changed.

- **F1 — Nothing creates a replay today.** `api/creation.rs` `creation_gate_open` refuses whenever `next_obligation != Some(TailObligation::None)`. `approval_step`'s only production caller is `api/proposer.rs` `evidence_tip`. It passes `last_emit_ms = 0` and keeps only `Evidence`. `ApprovalStep::Replay` and `WaitUntil` are `#[cfg_attr(not(test), allow(dead_code))]` in `approval.rs`, with the comment "Story 9.2's (DEC-459)". `create_own_block` (`api/proposer.rs`) has no replay arm.
- **F2 — The copy already exists.** `api/sibling.rs` `build_sibling_into` copies a chain-config payload with `set_chain_config_payload(view.payload())`. That copy includes node #0's content signature, which Tier 1 (`tier1_chain_config_block`) verifies and `api/step.rs` `derive_block` compares byte for byte against `held_chain_config_content()` (`ChainConfigMismatch`). So a byte-equal copy passes both by construction.
  - The same function holds the only pre-sign FR36 credit check (DEC-493).
  - `create_block` has none: an overflow surfaces as `AdmitError::InvalidExtension` and trips its `debug_assert!`. This is the reconciliation note's credit item.
- **F3 — Classification is RAM-only for this kind.**
  - `snake_chain.rs` `classify_tail_drop` returns `ChainConfig` from `BlockEntry::payload_type()` first, with no read.
  - `tail_judgement` reads only for `Utxo`.
  - The one-byte cache `Blockchain.next_obligation: Option<TailObligation>` is written only in `api/schedule.rs` `settle_call`.
  - The dropped block's slot is `api/forward.rs` `dropped_by_extension(head, tail, w)`: the tail when the window is full, else `ancestor_at(head, s − W)`.
- **F4 — The DEC-200 sibling needs an armed grace schedule.**
  - `api/sibling.rs` `sibling_due` requires `grace_rank(now) > 0`.
  - `api/grace.rs` `grace_rank` is 0 while `GraceState::Unarmed`.
  - Inside an open run, `settle_grace` arms only on `fill_level(active_open_run)`'s count (`fact_due_direct` is false while a run is open).

  So with an empty mempool, a node whose schedule is unarmed gets no sibling either. That happens after a restart, or when it joined the run by a switch. O-054's text names only the direct case; the model (D2) shows the run case matters too.
- **F5 — DEC-514's readers.**
  - The builder `api/proposer.rs` `build_evidence_into` reads `max_known_node_id()` at the active head.
  - The validator `api/evidence.rs` `judge_evidence` reads it where `node_info` stands, at the evidence's tip.
  - `api/support.rs` `watermark_below(p)` is hard-wired to `active_chain_head_idx`. It reads one block per transaction-type block in `p..=S_head` into its own `MAX_BLOCK_SIZE` buffer, and returns `None` past `H`.

  The validator also runs in the FR3 pass and in the switch walk, where the judged tip is not the active head. It therefore needs a tip-relative form, called outside any `vote_projection` closure (DEC-136: no nested block buffers).

  Two more readers sit at the head or tip and must be checked the same way:
  - `rank_members` (used by `open_approval` at the head and `evidence_members` at the tip);
  - `api/support.rs` `in_subgroup_at`.

  Inside a run only `d1` can carry a registration. Under DEC-449 a carry-forward block's complex transaction excludes registrations, and replays carry none. So the tip-relative walk reads at most `d1`.
- **F6 — `tier2_check` runs only on side blocks.** It is called by `api/admission.rs` side intake (a parent that is not the head and not Stored) and by the `api/forward.rs` connect walk. So DEC-515's kind check there is not a second check on the head path, where `judge_head_extension` judges the binding.
- **F7 — E9-20 / D55 verified: close it.** A side chain-config block is judged at the switch replay by `api/forward.rs` `apply_stored_child` → `judge_head_extension` → `api/step.rs` `derive_block`. There, `ChainConfigMismatch` condemns non-identical content against `held_chain_config_content()`. Every retained config block also passed `accept_content` at intake. A restart re-check would therefore give the same result. Deferred-work 400 (D55) is marked closed at this create-story. The deleted-block resurrection remark stays with DEC-056 / AR-002.
- **F8 — DEC-532's scan count, as built.**
  - A non-tick root's `settle_call` scans up to twice: `settle_grace` → `fact_due_direct` (unarmed, empty fill, no run), then `next_call` → `creation_instant`.
  - A tick that created nothing scans up to three times, adding `create_own_block`'s `creation_gate(now)` and `due_twin_fact`.
  - A due replay goes first (FR45). So `creation_instant` and the arming check can short-circuit before the scan whenever a ChainConfig replay is due.
- **F9 — The seam.** `crate::approval::test_seams::set_run_positions_obligated` has 32 call sites: evidence 11, late_hold 6, proposer 6, support 4, switch 2, crediting 1, mempool_drive 1, twin_producer 1. Its one reader is `api/evidence.rs` `check_run_rules`. The real producer of obligated run positions is a chain whose drops are chain-config blocks. The fixtures `w6_config_anchor_block` / `chain_config_block_mined` already build consecutive identical config blocks.

### Model increment (DEC-509; `moonblokz-model` `lifecycle.qnt`, branch `story-9-2-chain-config-replay`)

New constants, all instantiated in every module:
- `SIB_RUN`: `true` is the general DEC-200 rule every instance used so far; `false` is the as-built `sibling_due`, which requires the head to be the opener.
- `QUIET`: positions with an empty mempool, each carrying a due obligation.
- `ARM_DUE`: whether a due obligation arms the grace schedule.

At a quiet position:
- the top makes its replay at once;
- a lower rank makes its deviation-form replay only if `ARM_DUE`;
- the DEC-200 sibling of a quiet position's run also needs `ARM_DUE` (F4);
- runs and fact blocks are unaffected.

Existing instances keep `SIB_RUN = true, QUIET = Set(), ARM_DUE = true`, so their results are unchanged. All existing scenario tests were re-run and pass (`lifecycleByz`, `Tie`, `RunReplays`, `RunNoReplays`, `SlotH`, `SlotHalf`, `NoHoldTie`, `NoHoldByz`).

Scenario tests (all pass, 10 000 runs each):

| Instance | Test | Shows |
|---|---|---|
| `lifecycleSiblingAsBuilt` | `replayInRunFreezesTest` | As built: proposer #4 at 1 makes the due replay at 2 and falls silent with its package complete. No honest node may create or support anything: a freeze. |
| `lifecycleSiblingRun` | `siblingPastTheOpenerConvergesTest` | O-055: #2 re-proposes on the run's parent past the opener, its run carries its own replay and approval evidence, and every honest head follows. |
| `lifecycleQuietUnarmed` | `silentTopStallsTest` | As built: a due replay at a quiet position, with the top silent. No fallback is admitted, so nothing happens until traffic arrives. |
| `lifecycleQuietArmed` | `armedFallbackMakesTheReplayTest` | O-054 (a): rank 1 makes the replay in deviation form, it is approved, and every head follows. |
| `lifecycleQuietRunUnarmed` | `silentFallbackStallsTest` | Direct-case arming only: the fallback made the quiet replay and fell silent, and a node with an unarmed schedule gets no sibling. A stall. |
| `lifecycleQuietRunArmed` | `armedSiblingMakesTheReplayTest` | Arming in the run case too: #0's sibling re-proposes the replay and is approved, and every head follows. |

Random runs (`quint run --backend=rust --max-steps 60 --max-samples 30000 --seed 0x9201`, logs in the job tmp, summarised here):

| Instance | Rule | Property | Result |
|---|---|---|---|
| `lifecycleNoHoldH5Replays` | hold-free, `SIB_RUN = true` | `noPermanentSplit ∧ noFreeze` | holds (30 000 runs, 243 s) |
| `lifecycleNoHoldH5ReplaysAsBuilt` | hold-free, `SIB_RUN = false` | same | **violated** in 2.6 s: a freeze, every honest head on one block |
| `lifecycleH5Replays` | hold, `SIB_RUN = true` | `noFreeze`; `unapprovedBounded` | both hold (30 000 runs each) |
| `lifecycleH5ReplaysAsBuilt` | hold, `SIB_RUN = false` | `noFreeze`; `unapprovedBounded` | `noFreeze` **violated** in 2.7 s; `unapprovedBounded` holds |
| `lifecycleNoHoldReplays` / `…AsBuilt` | hold-free, H = 3 | `noPermanentSplit ∧ noFreeze` | both violated. The general rule fails after 45 s with a split (two approval evidences at position 5), and the base commit gives the **identical counterexample**: the README's small-`H` artifact. As built fails in 1.3 s. |
| `lifecycleQuietSlotsArmed` | `QUIET` at every due position, `ARM_DUE = true` | `noPermanentSplit ∧ noFreeze` | holds (30 000 runs) |
| `lifecycleQuietSlotsUnarmed` | the same, `ARM_DUE = false` | same | **violated** in 0.1 s: a stall, every honest head on one block |
| `lifecycleNoHoldByz`, `NoHoldThreeTwins`, `H5L1NoHold` | regression (DEC-514 re-run; the model has no registrations, so DEC-514 is outside its abstraction) | `noPermanentSplit ∧ noFreeze` | hold (30 000 runs each) |
| `lifecycleNoHoldTie`, `NoHoldTwoByz` | regression, H = 3 | same | violated with the **identical counterexample on the base commit** (`48f1f66`, same seed): pre-existing H = 3 artifact, unchanged |

## Acceptance Criteria

1. **The replay builder (FR49, DEC-512).**
   - A `#[inline(never)]` builder (for example `build_chain_config_replay_into(dropped, header, out)`) works in three steps:
     - It reads the dropping block through `view_retained` into its own `MAX_BLOCK_SIZE` buffer. The dropping block is the slot `dropped_by_extension` gives for the creating tip.
     - It checks that the block is `PAYLOAD_TYPE_CHAIN_CONFIG`.
     - It copies the whole payload with `BlockBuilder::set_chain_config_payload(view.payload())` and signs with `build_signed_into`.
   - A chain-config replay is always its own block: no transactions (FR45).
   - Header forms:
     - **Top, outside a run:** normal form, built like `assemble` builds it (`consumed_votes = grown(av(local))`, `mined_amount` = ID 5).
     - **Fallback rank `k > 0`:** deviation form (`first_voted_node` = the top, its grown snapshot). After admission at the head it calls `open_approval(idx)`, as `create_block` does for `rank > 0`.
     - **Inside the own run:** override form (`post_deviation_header(tip_seq, tip_hash)`).
   - **FR36 credit:** the DEC-493 pre-sign overflow check is shared with `build_sibling_into` as one helper (no second copy of the arithmetic). An overflow returns `Creation::Refused`, never the `create_block` `debug_assert!` path.
   - **A failed read** returns `Refused`. DEC-320's release and re-fetch is Story 9.9's (DEC-525); no new deletion path is added here.
   - Tests:
     - the replay's payload is byte-equal to the dropping block's;
     - a peer admits it (Tier 1 signature and `derive_block` content identity) and credits `mined_amount + replay_block_reward` (FR36 (c));
     - a forced credit overflow returns `Refused`;
     - an unreadable dropping block returns `Refused`;
     - the top's normal form, the fallback's deviation form (the accumulator is opened) and the in-run override form are each admitted at a peer.
2. **The gate lifted for ChainConfig, single-block-ahead and as soon as eligible (FR45, FR49, DEC-448 narrowed).**
   - `creation_gate_open` admits `next_obligation == Some(ChainConfig)`. SeedSource and Utxo stay gated until 9.3 / 9.5.
   - `creation_instant` returns `now.max(earliest)` for a due ChainConfig replay. It needs no fill and comes before the twin scan (F8).
   - `create_own_block` gains the replay arm ahead of `due_twin_fact` and `create_block`.
   - The obligation is computed only for the next block (`obligation_for_next_block`). There is no lookahead.
   - Tests:
     - the replay is created at once with an empty mempool (the top: `At(now)`);
     - no replay is made one block before the drop becomes imminent;
     - a due replay goes before a due twin fact block, and the fact block follows at the next position (deferred-work 1058);
     - the FR53 ceiling: at `S_head = u32::MAX − 1` neither the replay nor a fact block is built (the W6 ceiling world `w6_extended_to`; 1058);
     - `api/tests/window.rs` `creation_waits_out_an_owed_replay` is rewritten: its ChainConfig case now creates, while its SeedSource and balance cases still wait;
     - a peer does not pace-hold the replay (FR9 exemption for chain-config blocks, `api/pacing.rs`, DEC-521);
     - a pending replay is independent of FR50 trigger 2 (AC4). Trigger 2 is unbuilt (9.4), so this is a note in the test doc, not a fixture.
3. **The FR29 replay-insertion term (DEC-459, DEC-243, DEC-258; deferred-work 1038).**
   - The field `last_emit_ms: u64` (8 B) holds the last emission time on the proposer's branch. It is set:
     - when the local node's deviation is created, wherever an accumulator is opened for the node's own block (`create_block` at `rank > 0`, `emit_sibling`, the fallback's deviation-form replay, `emit_twin_fact` in deviation form);
     - at every own run replay.

     It is reset by `open_approval`. A restart leaves it 0, because no run survives a restart.
   - `approval_step` receives the field. One run-step evaluation replaces `evidence_tip`'s `Evidence`-only filter and feeds both `next_call` and the tick:
     - `Evidence` or `Replay` → `now`;
     - `WaitUntil(t)` → `t`;
     - `Hold` → no term.

     DEC-452 still applies: no term after `Creation::Refused`.
   - The tick builds the replay at the run tip, for both the direct run (tip = head) and the off-chain sibling run (`evidence_run_tip`), and returns `SendCreatedBlock`.
   - Tests:
     - the first replay comes no sooner than ID 27 after `d1`, and each later one ID 27 after the previous;
     - the approval evidence is not paced;
     - the DEC-258 hold at `tip + 1 ≥ p + H` holds whether the package is complete or not;
     - the sibling run's replay is built at its off-chain tip;
     - `approval_step_follows_fr29` stays green.
4. **RD-B (deferred-work 1050).**
   - `evidence_run_tip` returns `None` when the highest own block above `d` is Stored. It waits for that block's judgement; building lower would twin it.
   - Tests:
     - an evidence is emitted on a Connected own tip;
     - `schedule.rs` `the_sibling_run_tip_is_the_own_block_at_a_tied_height` is updated: its Stored own block now yields `None`.
5. **The DEC-200 sibling past the opener (O-055 → D1).** Built per the ratified option. Under (a):
   - `sibling_due`'s precondition becomes "the head lies in the run open at `p`". Then:
     - `d1 = ancestor_at(head, p)`;
     - the vote projection is `vote_projection(d1, head, creator, true, …)`;
     - the content is `d1`'s, as before (DEC-493).
   - The `build_sibling_into` doc states why the head's balance is still FR36's exact pre-credit balance for the local node: replays above `d1` credit only `d1`'s creator, a balance replay restates `s − 1` and a carry-forward touches no account.
   - Tests:
     - a proposer silent after one chain-config replay gets a sibling, a peer admits it, and it is approved (`siblingPastTheOpenerConvergesTest`);
     - the as-built freeze is reproduced on a variant with no sibling;
     - a run that is `d1` alone keeps its sibling;
     - the top is still excluded (DEC-496).
6. **Grace arming by a due obligation (O-054 → D2).** Built per the ratified option. Under (a):
   - `settle_grace` arms the schedule as an includable transaction does:
     - **direct case:** when `next_obligation == Some(ChainConfig)`;
     - **run case:** when the opener's position `p` owed a ChainConfig drop (block `p − W` on the anchor's chain is a chain-config block: `ancestor_at(anchor, p − W)` plus the payload flag, RAM only).
   - Each later Epic 9 kind adds its own condition in the same place (9.3 / 9.4 / 9.5, DEC-519 / DEC-521).
   - DEC-492's clean-slot filter is untouched, because configuration check 21 keeps a chain-config drop off a clean slot.
   - The same arming governs the peers' side: FR47's "a node that never held an includable transaction for `p` admits no fallback there and supports no deviation at `p`" (DEC-488, `grace_admits`) is satisfied by the due obligation, so peers with an empty mempool admit and support the fallback's replay deviation.
   - Tests, each mirroring its model test and run with an empty mempool:
     - the top silent, rank 1 makes the replay at its rank instant (`armedFallbackMakesTheReplayTest`);
     - a node with an unarmed schedule inside a quiet replay run makes the sibling (`armedSiblingMakesTheReplayTest`);
     - peers with an empty mempool admit the fallback's replay deviation and send their supports (without the `test_seams::grace_admits` override: `api/grace.rs` `grace_admits` reads `grace_rank`, 0 while unarmed);
     - as-built contrast: without the arming, `NextCall::Idle` (`silentTopStallsTest`).
7. **The evidence watermark at `p − 1` (DEC-514; deferred-work 671).**
   - The builder (`build_evidence_into`) and the validator (`judge_evidence`) both read the watermark at `p − 1`:
     - the builder through `watermark_below(p)`;
     - the validator through its tip-relative form, which walks from the evidence's parent down to `p` (F5).
   - Both are called outside the projection closures.
   - `rank_members` and `in_subgroup_at` are checked the same way. If a registration in `d1` can change the subgroup, they read at `p − 1`. If it cannot (the member filter excludes nodes registered at `p`), the code doc records why.
   - Tests:
     - a registration inside `d` on the DEC-200 sibling path, with a zero-vote tie, gives an approval evidence accepted by a peer and in the FR3 pass;
     - the pre-fix contrast was refused.
8. **Tier 2 ChainConfig kind check (DEC-515).**
   - `api/forward.rs` `tier2_check` gains the check:
     - `d = ancestor_at(parent_idx, s − W)`;
     - if `blocks.get(d).payload_type() == PAYLOAD_TYPE_CHAIN_CONFIG`, apply `tail_drop_binding(TailObligation::ChainConfig, view)`;
     - `Invalid` → the existing `TailDropUnpreserved` evidence.
   - It needs no read. The check is skipped when `s < W` or `W` is unknown.
   - `Ok(None)` (past the root) and `Err` are not evidence. The block stays Stored and Tier 3 judges it at the switch. The code doc enumerates when they can arise (DEC-511: pending side heads, Stored-unjudged blocks after a read fault, re-entry to Collecting, same-call FR22 passes).
   - Tests:
     - a side non-config block at a config drop is refused at side intake (`InvalidExtension`, deleted);
     - the same block is refused in the connect walk;
     - a side config replay is admitted;
     - SeedSource and Utxo side blocks are still not judged at Tier 2.
9. **ChainConfig is exact off the active branch (DEC-513).** One test: a DEC-200 sibling owes a chain-config replay that the active side already carried. `evidence_run_tip`'s and `extension_preserves`' classification gives `ChainConfig` for the sibling. The sibling's run carries the replay, and a peer admits it.
10. **One twin scan per root (DEC-532; deferred-work 1062).**
    - `settle_call` computes `due_twin_fact` at most once and hands the result to `creation_instant` and `fact_due_direct`.
    - A tick that created nothing hands its own scan to the root's closing `settle_call`.
    - Nothing is cached across roots. No field is added.
    - Test: a counting seam shows one scan per root in three cases:
      - a non-tick root with grace unarmed and an empty fill;
      - a tick that created nothing;
      - a root with a due replay, where no scan is needed.
    - `tests/bench_inputs.rs` (12.5) still builds and its self-check passes.
11. **Verification-only items (already built), each pinned by a test:**
    - **AC5:** a Ready node refuses an inbound non-config extension at a config drop (`TailDropUnpreserved`) and a config extension of other content (`ChainConfigMismatch`).
    - **AC7:** the FR3 pass binding (`fr3_pass_evaluates_the_binding_inside_the_segment`).
    - **635:** FR29's order inside the FR3 pass: an evidence over an obligated drop is refused in the pass.
    - **675:** 6.7 AC11, a run with `H − 1` obligated drops after `d`, with the evidence at the slot `≤ p + H`.
    - **666:** a slot block's drop classifies `None` end to end over `W` blocks.
12. **The DEC-484 seam is retired (deferred-work 1057).**
    - `set_run_positions_obligated`, its thread-local and its `#[cfg(test)]` reader in `check_run_rules` are removed.
    - The 32 call sites move to real fixtures whose drops are chain-config blocks (F9).
    - The `run_obligated` assignments in `api/forward.rs` `judge_head_extension` and in `api/acquisition.rs`'s FR3 pass are mutation-tested (AC14).
13. **FR63 (AC6).** A fixed event sequence that drops a chain-config block is run twice from identical construction inputs. Both runs give the same:
    - detection point;
    - replay sequence;
    - payload bytes;
    - `NextCall` sequence;
    - heads.
14. **Mutation run.** The run is backed up and restored by byte comparison with a fresh mtime. Each mutant has a named killer:
    - M1 `creation_gate_open` ChainConfig lift;
    - M2 the replay-before-fact order;
    - M3 `last_emit_ms` update;
    - M4 `WaitUntil` term;
    - M5 the widened sibling precondition;
    - M6 the O-054 arming, direct and run;
    - M7 the DEC-514 watermark;
    - M8 the Tier 2 kind check;
    - M9 the RD-B status check;
    - M10 the `run_obligated` assignments in `forward.rs` / `acquisition.rs`;
    - M11 DEC-532's hand-on;
    - M12 the builder's credit check.
15. **Gates and footprint.**
    - The DEC-255 matrix runs per scheme for blockchain (`cargo test --lib`, clippy `-D warnings`) and node-runtime (tests, `thumbv6m` build, `cargo fmt --check`).
    - The Miri `init_` gate runs for blockchain.
    - `footprint.py` runs per scheme against same-path `main`. It reports the builder's frame and whether it is on the deepest task-poll path (DEC-512). Flash rises; static RAM rises by `last_emit_ms` (8 B plus padding).
    - The gates are logged with exit codes in `story-9-2-review.gates.log`.
16. **Housekeeping (no behaviour change):**
    - `api/mod.rs` module doc and the `Blockchain` struct comment (687);
    - `chain_heads.rs` `ChainHeadsTable::init` comment (688);
    - `api/tests/window.rs` `creation_waits_out_an_owed_replay` doc;
    - `api/pacing.rs` `is_ordinary` doc ("carry-forward (FR48)" → FR51);
    - the `snake_chain.rs` module and `tail_drop_binding` docs and the `approval.rs` `ApprovalStep` comment ("Story 9.2's") are updated to the built state.
17. **KB completion.**
    - The operating-model rows listed under **KB scope** are written `built (9.2)`, with the remaining work keeping its owner.
    - Register status cells: DEC-512..515, DEC-532, DEC-459, DEC-484, DEC-448 (narrowed: ChainConfig built), DEC-032, DEC-147, DEC-200 (D1), O-054 / O-055 → D1 / D2 rows.
    - PRD FR45 / FR47 (O-054's open sentence replaced) and FR29 / FR46 ("built by Story 9.2").
    - `operating-model-built-check.py` and `terminology-check.py` report 0 findings.

## Decisions

Both were checked against system-constraints §0.1 (DEC-139). Neither adds state: D1 changes a precondition and D2 one arming condition. Both close a freeze or stall that the model reproduces as built.

**D1 — The DEC-200 sibling of a run carrying replays (O-055; DEC-200, DEC-493, DEC-505; deferred-work 1066).** **RATIFIED (a)** — Project Lead, 2026-12-20 → DEC-534 (closes O-055; register row at Task 0).
- **(a) Widen the precondition (O-055's direction).** A node whose head lies in another proposer's open approval-less run at `p` (`d1` its opener, only that proposer's replay blocks above it) re-proposes `d1` on `p − 1`. The details are in AC5: `d1 = ancestor_at(head, p)`, the vote projection from the head down to `p − 1`, and `d1`'s content, as today.
- **(b) Keep "the head is `d1`" (as built).**
- **Recommendation: (a).**
  - **Model:**
    - As built, a proposer that falls silent after one replay freezes the branch (`replayInRunFreezesTest`). The H = 5 random runs find the freeze within seconds both with and without the hold.
    - Widened, the same state converges (`siblingPastTheOpenerConvergesTest`), and the H = 5 random runs hold (table above).
    - The H = 3 general-rule failure is the known small-`H` split (two approvals at one position, `lifecycleL1NoTwinControl`, README), not a freeze, and it is independent of this rule.
  - **Credit argument, verified:** for 9.2's kind it holds. A chain-config replay credits only its creator, which is `d1`'s creator, never the sibling's maker (`creator != local` in `sibling_due`). So the local node's balance at the head equals its balance after `d1`'s payload, FR36's exact pre-credit state. 9.3 and 9.5 hold too by construction: a balance replay restates `s − 1` and a carry-forward touches no account. No rewind and no new state.
  - **Cost:** one `ancestor_at` walk of at most `H` RAM steps. The projection already takes `d1` and the tip as separate arguments.
  - **FR27 wording:** the PRD already says "with only that proposer's replay blocks above it". The as-built rule is narrower than the PRD.
- **Rejected:**
  - **(b):** 9.2's own replays make the freeze reachable on a live chain: a config drop falls inside a run about once per `W / H` runs. "Rare" without a bound is no argument (DEC-139 rule 2).
  - **Keeping runs replay-free:** contradicts FR27 / FR29.
  - **A run-expiry timer** that discards an approval-less run after a delay (raised at ratification, 2026-12-20): new state and a new validity rule, while the sibling mechanism already exists for exactly this case.
  - **Cost note (for Task 11):** the widened `sibling_due` projection walks from the head down to `p − 1`, so its cost grows with the run's length (12.5 measured 44.4 / 20.4 / 19.8 ms for a one-block run); the footprint and timing notes report it.

**D2 — Does a due obligation arm the FR47 grace schedule? (O-054; DEC-488, DEC-492, DEC-505; F4).** **RATIFIED (a)** — Project Lead, 2026-12-20 → DEC-535 (closes O-054; both cases; origin as an includable transaction below the threshold).
- **(a) Yes, in both cases.** A due obligation arms the schedule as an includable transaction does:
  - **direct case** (`next_obligation == Some(ChainConfig)`, beside `fact_due_direct`);
  - **run case** (the opener's position owed a ChainConfig drop, read from RAM).

  9.3 / 9.4 / 9.5 add their kinds to the same condition (DEC-519, DEC-521).
  **The origin:** as an includable transaction below the fill threshold, exactly as a due fact block does today (`settle_grace`: `grace_base = max(grace_base, now)`, `reaches` false), so the origin is `t_accept(p − 1) + ID 1` and rank 1 is admitted one grace window later. The top makes the replay at once anyway (`At(now)`); the origin only times the fallback when the top is silent.
  **Retention, verified:** in the run case the block `p − W` stays in RAM for the whole run: `api/window.rs` `release_beyond_horizon` keeps a block while `tail_seq − root_seq ≤ H`, and the run ends by `p + H − 1`.
- **(b) The direct case only** (O-054's literal text).
- **(c) No (as built).** The schedule arms only on an includable transaction or a due fact block.
- **Recommendation: (a).**
  - **Model:**
    - (c) stalls a quiet chain whose top is silent until traffic arrives (`silentTopStallsTest`; random `lifecycleQuietSlotsUnarmed` fails at once).
    - (b) fixes that, but a node whose schedule is unarmed inside a quiet replay run gets no grace rank, so no DEC-200 sibling (`silentFallbackStallsTest`). That node may have restarted, or reached the run by a switch.
    - (a) converges in both scenarios, and `lifecycleQuietSlotsArmed` holds (table above).
  - **The supporting side:** a fallback's deviation needs the members' supports, and FR47 / DEC-488 let a node with an unarmed schedule neither admit the fallback nor support its deviation. Arming on the due obligation is therefore what lets the peers approve the replay, not only what lets the fallback create it. The model abstracts the support-side grace check; the story's AC6 tests cover it.
  - **Liveness note:** nothing is lost while stalled, because the tail advances only with a head extension. But mandatory work then waits for unrelated traffic, which DEC-519 already rejected for trigger 2.
  - **Cost:** the direct case is a one-byte compare. The run case is one `ancestor_at` walk (≤ `H`) and a flag read, only while unarmed with an empty fill.
- **Rejected:**
  - **(b):** the run-case stall above. It is reachable whenever a node's arming history differs from its peers'.
  - **(c):** a silent top stalls the chain until traffic arrives.
  - **(a′) Origin at the arming moment** (as a fill that reaches the threshold, `reaches` true): the fallback comes one ID 1 sooner, but this would be a second origin rule beside the fact block's, for a case where nothing is lost while waiting.
  - **Arming on the opener's payload type** (`d1` is a chain-config block) instead of the owed drop: a chain-config block at a position that owes nothing is not an obligation, so it would arm on the wrong condition. The owed drop is the exact one.

**Choices this story makes that no decision names** (stated for the Project Lead's review; each follows from a ratified rule):
- C1 — The replay is built ahead of the twin scan, so a due replay also saves the scan (FR45 order; DEC-532).
- C2 — The `last_emit_ms` lifetime: set at the own deviation (every form) and at each own run replay; reset by `open_approval`; 0 after a restart, where no accumulator survives. FR29 measures from the deviation block itself.
- C3 — A failed read of the dropping block returns `Refused`, with no release, until 9.9 (DEC-512 → DEC-320 / DEC-525). Peers can still make the replay.
- C4 — DEC-515's `Ok(None)` / `Err` from `ancestor_at` is "no Tier 2 verdict", never evidence. Tier 3 at the switch stays the backstop.
- C5 — The credit check becomes one helper shared by the sibling and the replay builder. The ordinary `create_block` path keeps its `debug_assert!` (out of scope).

## Tasks / Subtasks

- [x] **Task 0 — KB PR, after ratification** (done 2026-12-20: moonblokz-info #128, draft, commit 2bd5672) (`moonblokz-info`, branch `story-9-2-chain-config-replay`, draft PR against `main`) (AC: 17)
  - [x] Re-verify the free numbers (DEC-534.., O-056).
  - [x] Add register rows for D1 / D2.
  - [x] Set O-054 / O-055 status (closed → DEC-534 / 535).
  - [x] Update the DEC-200 / DEC-488 status cells.
  - [x] Update the PRD: FR45 ("Whether a due obligation arms …" → the D2 rule), FR47 (the arming sentence), FR27 / FR45 sibling wording (D1 — already worded so in FR27 / FR45; no change needed), FR50 trigger 2's arming, and a Provenance bullet; also the FR index (FR45, FR47) and the operating-model grace-tick and trigger-2 rows; `operating-model-built-check.py` 0.
  - [x] Update the operating-model §7.5 steps 1–2 text.
  - [x] Run `terminology-check.py`: 0 findings.
- [x] **Task 1 — Model PR** (done 2026-12-20: `moonblokz-model` #7 merged, de0a44b; the README rows were in the PR) (`moonblokz-model`): mark the PR ready for review after ratification, add the README rows (instances, results), merge, and record it in the Change Log.
- [x] **Task 2 — Builder and credit helper** (AC: 1) — `d1190f1`
- [x] **Task 3 — Gate lift, replay arm, precedence, ceiling** (AC: 2) — `d1190f1`
- [x] **Task 4 — FR29 term, `last_emit_ms`, run-step evaluation, tick arm; RD-B** (AC: 3, 4, 9) — `522d07d`
- [x] **Task 5 — Sibling per D1; grace arming per D2** (AC: 5, 6) — `0b44297`
- [x] **Task 6 — DEC-514 watermark; DEC-515 Tier 2 check** (AC: 7, 8) — `7c6dfbc`
- [x] **Task 7 — DEC-532 one scan per root** (AC: 10); re-run `bench_inputs` self-check under each scheme. — `1568f37` (default scheme; the per-scheme run is in Task 11)
- [x] **Task 8 — Verification tests and seam retirement** (AC: 11, 12, 13); fixtures with chain-config drops; delete the seam. — `0a76827`, `1b48c77`, `9f9d59d`, `d10ed2e`, `39fc1ef`
- [x] **Task 9 — Housekeeping** (AC: 16). — `422a128`, `3ea3c38`
- [x] **Task 10 — Mutation run** (AC: 14). — `71973bc`; `story-9-2-mutation.log`
- [x] **Task 11 — Gates and footprint** (AC: 15). — `30950a8`; `story-9-2-review.gates.log`, `story-9-2-footprint/`
- [x] **Task 12 — Completion** (AC: 17) — KB #129 (`d854fa9`), blockchain #68:
  - the test ledger (DEC-402);
  - KB completion rows;
  - deferred-work closures (635, 666 part, 671, 675, 687, 688, 1038, 1050, 1057, 1058 part, 1062, 1066);
  - draft PRs against `main`, never stacked;
  - story → review.

### Review Findings

Code review 2026-12-20 (blockchain `bcb3f0d`, KB `e06517a`): Blind Hunter, Edge Case Hunter and Acceptance Auditor, all three layers completed (20 + 5 + 15 raw findings). After merging and verification: 2 decision-needed, 26 patch, 0 defer, 6 dismissed. The three items the Project Lead decided before the review (O-056 → DEC-536, item 675, the W6 `b5` fixture) were not re-raised. **Resolved:** RD1 (a) and RD2 (a) decided by the Project Lead; all 26 patches applied (batch, Project Lead): blockchain `f9da188` (RD2's guard and regression test, P1–P14, P17, P26) and `9c152b6` (P22–P24); KB `dd29a16`, `8e8dcb9` (P14–P16, DEC-451 for RD2); deferred-work 635, 1057, 1058 corrected and three items added under "code review of 9-2" (RD1 → 9.3, P12 → 9.5, P18 → the next bench run); `story-9-2-mutation.log` mutant definitions (P20). RD2 was reproduced first: the byte-equal rebuild tripped `insert_at`'s FR11 debug assert. Final gates at `9c152b6` (`story-9-2-review.gates.log`): fmt 0; per scheme clippy 0, 958 passed / 1 ignored, `bench_inputs` 1 passed; node-runtime 9 passed, clippy 0, thumbv6m build 0 per scheme; Miri `init_` 6 passed. Mutation re-run at `9c152b6`: 22 / 22 killed (M13 RD2's guard and M14 P2's stamp order added, both killed by `a_stored_own_run_replay_is_not_rebuilt`). Footprint re-measured (`story-9-2-footprint/production-review-*`): flash −40 / −56 / −28 B against Task 11 (schnorr / bls-min-sig / bls-min-pk; the shared `fr36_credit`), static RAM, node peak, margin and `max_nodes_fit` unchanged. **P18 follow-up (option b, Project Lead), blockchain `0b5e551`:** `run_step`'s direct-case early exit and two tests (`an_incomplete_direct_run_owing_nothing_reads_nothing`, `an_off_chain_runs_replay_is_due_while_the_active_head_owes_nothing`); gates at `0b5e551`: fmt 0, per scheme clippy 0, 960 passed / 1 ignored, `bench_inputs` 1 passed; node-runtime unchanged and green; Miri `init_` 6 passed; mutants M15a–d killed (26 / 26 in all); footprint re-measured (`production-review-*` overwritten at `0b5e551`): flash +32 / +36 / +36 B against `9c152b6`, static RAM, node peak, margin and `max_nodes_fit` unchanged.

- [x] [Review][Decision] RD1 (decided 2026-12-20, Project Lead: (a) doc correction, deferred to 9.3; rejected: an exact payload-difference computation now, which would mirror the transaction application, and off-chain replays only for DEC-200's sibling, which would cost the own run its replays) — `own_branch_credit` is exact only when the off-chain run's `d` carries the active `p`'s payload (DEC-200's sibling). For the local node's own deviation `d` beside a heavier `y` (`replay.rs` `an_off_chain_runs_replay_counts_its_own_branch_credit`), the head balance holds `y`'s payload effects on the local node and lacks `d`'s, so FR36's pre-sign check differs from the peers' exact Tier 3 by that payload difference (only within it of `u64::MAX`). Its doc claims exactness, and `extra` was not itself a decided choice [api/sibling.rs `own_branch_credit`; api/replay.rs `emit_run_replay`]
- [x] [Review][Decision] RD2 (decided 2026-12-20, Project Lead: (a) `holds_own_child` guard in the direct branch, with the regression test; rejected: FR11's lookup in `admit_created`, which would still rebuild and sign on every state-changing call, and a tick retry of the Stored child, which would re-read on every tick under a persistent fault, against DEC-452) — A direct own run has no DEC-451 / RD-B analogue: when the local node's run replay is stored under the head unemitted (`Extension::Local`, a local fault), `run_step` answers `Replay` on the same head again (paced from the failed attempt's stamp, P2). The rebuild is byte-equal (override form, byte-equal payload, deterministic signature), and `admit_created` skips FR11's duplicate lookup ("the block is new"), so the second admission inserts a second entry with the same (sequence, hash): `blocks.rs` `insert_at`'s debug assert fires ("caller must FR11-dedup before admission"; reproduced: a read fault of the new tail #9 in the replay's head step, then the next tick); a release build keeps a duplicate entry and a second durable write. The Stored child is retried only by `drive_forward_extension`, after the next Ready admission [api/proposer.rs `evidence_run_tip`, direct branch; api/admission.rs `admit_created`]
- [x] [Review][Patch] P1 — `emit_replay` passes `creation_header`'s `Err(Creation::Open)` on (no head entry, or no `creation_parameters`), against its doc ("a failure is `Refused`"); with a due ChainConfig `creation_instant` answers `At(now)` without the parameters, so an `Open` would re-call at once. Map it to `Refused` [api/replay.rs `emit_replay`]
- [x] [Review][Patch] P2 — `emit_run_replay` stamps FR29's origin (`last_emit_ms`) before its direct-not-head and `reentry_due` refusals, so a replay that was not emitted moves the origin; `admit_own_head` and `emit_sibling` stamp only on success [api/replay.rs `emit_run_replay`]
- [x] [Review][Patch] P3 — `emit_run_replay` drops the "a created block was refused" `debug_assert` the shared `admit_own_head` keeps for the replay outside a run [api/replay.rs `emit_run_replay`]
- [x] [Review][Patch] P4 — The two FR3-pass refusals assert only `Invalid { .. }`: an evidence over an owed replay is refused by FR48's kind binding (`TailDropUnpreserved`), padding at a non-obligated position by DEC-484 (`RunContent`); assert the reason and say in the doc that the binding is what keeps FR29's order (deferred-work 635) [api/tests/replay.rs `the_fr3_pass_refuses_an_evidence_over_an_owed_replay`, `the_fr3_pass_refuses_padding_at_a_non_obligated_run_position`]
- [x] [Review][Patch] P5 — The `W`-block loop `continue`s past every other drop and never shows that both kinds were checked [api/tests/replay.rs `a_slot_blocks_drop_owes_nothing_over_w_blocks`]
- [x] [Review][Patch] P6 — The doc claims the creation term stays off until the next state-changing call (DEC-452); the test discards the `NextCall` [api/tests/replay.rs `an_overflowing_credit_refuses_the_replay`]
- [x] [Review][Patch] P7 — The replay case claims "DEC-535 arms without the scan" but asserts no grace state [api/tests/replay.rs `one_twin_scan_per_root`]
- [x] [Review][Patch] P8 — The bench's `Armed.evidence` now reads `run_step(now).is_some()` (evidence, replay or pacing) under the old name and doc [api/tests/bench_inputs.rs]
- [x] [Review][Patch] P9 — FR36's credit sum exists twice (`own_credit_fits`, `block_credit`), against AC1's "one helper"; the replay builder reads the replay reward directly instead of `replay_reward` [api/sibling.rs; api/replay.rs `build_chain_config_replay_into`]
- [x] [Review][Patch] P10 — `FailingLongStorage` repeats `LongStorage`'s size by hand [api/tests/fixtures.rs; api/tests/fact.rs]
- [x] [Review][Patch] P11 — Two touched docs are wrong: `is_ordinary`'s exemption is removed by DEC-521 (Story 9.5); the chain-config content identity is 5.9's (I-31), not 9.2's [api/pacing.rs `is_ordinary`; snake_chain.rs `tail_drop_binding`]
- [x] [Review][Patch] P12 — `watermark_below_from` says a run's walk "reads at most `d`"; it reads every transaction block in `p ..= S_tip`, which is only `d` today, but each FR51 carry-forward replay (type 1, Story 9.5) adds a read, and DEC-536's cost with it [api/support.rs `watermark_below_from`]
- [x] [Review][Patch] P13 — `judge_evidence`'s "`None` is a failed read: local" rests on the run rules' `p + H` bound without the DEC-511 enumeration (the window-anchored pass, whose run rules are trusted below `run_unknown_below`) [api/evidence.rs `judge_evidence`]
- [x] [Review][Patch] P14 — `dropped_by_extension`'s `>=` → `==` is a defect fix DEC-513's test exposed, not a decided change, and its argument for the unchanged callers lacks the enumeration (`W` is locked for the chain's lifetime, so the active window and a switch walk's virtual window never exceed it); DEC-513's status credits "the fix" against its text ("only a test") [api/forward.rs `dropped_by_extension`; register DEC-513]
- [x] [Review][Patch] P15 — DEC-514's text also says the subgroup ranking is "checked the same way"; the code reaches it through `A'` at `p − 1` with the head's watermark only bounding the range, which its status does not say [register DEC-514]
- [x] [Review][Patch] P16 — Stale or inconsistent KB cells: §7.4 step 9 keeps "no production caller yet" beside "the replay caller built (9.2)"; DEC-488's status still names DEC-535 as pending; O-056 lists FR21, DEC-536 only FR27; the "Tick — grace period" row cites DEC-535 without a 9.2 credit or 9.3–9.5 owners; §7.4 step 3's creator side lacks 9.2's narrowing [operating model; register]
- [x] [Review][Patch] P17 — A refused or deleting fact attempt leaves no `TwinScan` memo, so the root's settle scans again; correct (the `Forged` branch deletes `y`), but DEC-532's "once per root" doc does not say it [api/twin.rs `fact_due_at_head`]
- [x] [Review][Patch] P18 — `run_step` lost `evidence_tip`'s `!is_complete()` early exit: every root and tick with a live own accumulator now runs `evidence_run_tip` (in the sibling case a `MAX_BLOCKS` scan with a header read per own block above `d`), and each off-chain replay reads every own block (`own_branch_credit`); neither is in the cost note [Completion Notes]. **Follow-up, decided by the Project Lead (2026-12-20, option b):** the direct case exits from RAM again — `d` on the active chain, the package incomplete and `next_obligation` not `ChainConfig` answer `None` before `holds_own_evidence` and `holds_own_child` (blockchain `0b5e551`); the sibling case keeps the scan (its obligation is known only once its tip is found). Rejected: keeping the cost until the bench (a); caching the sibling tip in a field (duplicated state).
- [x] [Review][Patch] P19 — The final head ran `cargo test --lib` on the default scheme only: the per-scheme matrix, `bench_inputs` and node-runtime were not re-run [story-9-2-review.gates.log]
- [x] [Review][Patch] P20 — The mutation log names outcomes but never says what each mutant replaces [story-9-2-mutation.log]
- [x] [Review][Patch] P21 — The ledger's AC6 contrast is a nothing-owed control, not "without the arming"; AC5's as-built freeze and "`d1` alone keeps its sibling" name no test. State the mutants that pin the contrasts and name the `fallback.rs` sibling tests [Completion Notes, test ledger]
- [x] [Review][Patch] P22 — AC8 requires that SeedSource and Utxo side blocks are not judged at Tier 2; only SeedSource has a test [api/tests/replay.rs]
- [x] [Review][Patch] P23 — AC2's ceiling test builds neither a replay nor a fact block, but no fact block is due in it; deferred-work 1058's closure claims the ceiling and the due-obligation cases [api/tests/replay.rs `no_replay_is_made_at_the_sequence_ceiling`; deferred-work 1058]
- [x] [Review][Patch] P24 — AC3: DEC-258's hold at `tip + 1 ≥ p + H` is mapped to no test (`proposer.rs` `a_run_ends_by_the_bound_complete_or_not` is not in the ledger), and the direct run's pacing is tested only from a hand-set origin (`last_emit_ms = …`); pin one direct run from the production stamp [api/tests/replay.rs `the_direct_runs_replays_are_paced_by_fr29_and_the_evidence_is_not`, `direct_run_events`]
- [x] [Review][Patch] P25 — Deferred-work 1057's closure says all 32 seam tests run on real chain-config drops; `a_switch_to_an_evidence_below_the_old_head` has no run and `a_deviation_run_refuses_padding_at_a_non_obligated_position` feeds `run_obligated` directly [deferred-work 1057]
- [x] [Review][Patch] P26 — `tier2_check`'s doc still lists "the structural `snake_chain` checks (9.2 / 9.3 / 9.5 / 6.6)"; DEC-515 narrowed Tier 2 to the ChainConfig kind [api/forward.rs `tier2_check`]

Dismissed (6): the DEC-515 Tier 2 walk reusing `dropped_by_extension` (its tail shortcut would classify a Stored fragment without its ancestry, which DEC-515's "no ancestor is no evidence" excludes; Tier 2 runs for side blocks only, so the head path checks once); `creation_gate_open` admitting ChainConfig "by call order" (`create_block` has the one caller, which emits the replay first); `run_step` evaluated twice per tick (the registry reads the state after the tick's own creation; its cost is P18's); `config_run_chain_on`'s `top` (the filler's own value by design, the crediting variants pass others); RD2's "twin risk" (the rebuild is byte-equal; the real consequence is the duplicate entry, RD2); `extra` as an undecided choice (part of RD1).

## Dev Notes

### Code map (production, `moonblokz-blockchain` @ `e38f16a`; cite by file and function, DEC-266)

- **`api/creation.rs`**
  - `creation_gate_open` is the DEC-448 gate: `next_obligation != Some(None)` or an open run returns `None`.
  - `creation_instant` (rank > 0 → `rank_instant`; `due_twin_fact` → `now.max(earliest)`; else `fill_bound` and the triggers).
  - `obligation_for_next_block`.
  - `create_block`: `assemble`, then `admit_created`, then `open_approval` if `rank > 0`, with the `debug_assert!` on refusal.
  - `assemble`: the header form.
  - `unbuilt_block`: the one block slot.
  - `stored_block`.
- **`api/proposer.rs`**
  - `approval_step(tip_seq, obligation, last_emit_ms, now)`.
  - `evidence_tip`, the only caller, with `last_emit_ms = 0`.
  - `evidence_run_tip`: the direct case `(head, next_obligation)`; the sibling case is the highest own descendant of `d`, any status (RD-B).
  - `create_own_block`, whose order is: evidence → sibling → reentry → fact → create.
  - `post_deviation_header`.
  - `open_approval`.
  - `build_evidence_into`, which reads `last_node` at the head (DEC-514).
  - `rank_members`.
- **`api/sibling.rs`**
  - `sibling_due`: `d1.sequence() != p` → `None` (O-055); `grace_rank(now) > 0`; `creator != top`, `!= local`; `vote_projection(head, head, …)`.
  - `build_sibling_into`: the copy pattern and the DEC-493 credit check.
  - `create_sibling` → `emit_sibling`.
- **`api/schedule.rs`**
  - `settle_call`: `t_accept`, then `next_obligation`, then `settle_replenishment`, then `settle_grace`, then `next_call`.
  - `next_call`: the min of the recovery, create, release, evidence, grace and replenishment terms.
- **`api/calls.rs`** `on_tick` precedence: release, create_own_block, re-entry, then (nothing created) grace / recovery / replenishment, then `settle_call`.
- **`api/grace.rs`**
  - `settle_grace`: arms on `count > 0 || fact_due_direct(head)`, and in the run case on `fill_level(active_open_run)`.
  - `fact_due_direct`.
  - `grace_position`: `(p, anchor)` in a run.
  - `rank_instant` and `grace_rank` (0 while `Unarmed`).
- **`api/twin.rs`** `due_twin_fact`: an O(`MAX_BLOCKS`) RAM pass, header reads and `fact_unique`.
- **`api/forward.rs`**
  - `tier2_check`, called only by the `admission.rs` side intake and the connect walk (F6).
  - `judge_head_extension`: the window gate, then `tail_judgement`, then `run_obligated`, then `derive_block`.
  - `dropped_by_extension`.
  - `apply_stored_child`: the switch replay.
- **`api/acquisition.rs`**: the FR3 pass `run_obligated` assignments.
- **`api/evidence.rs`**
  - `judge_evidence`: `last_node` at the tip.
  - `check_run_rules`: `RunContent`, plus the test-seam reader.
- **`api/support.rs`**: `watermark_below(p)` (from the active head), `in_subgroup_at`, `extension_preserves`.
- **`api/window.rs`**: `tail_obligation` / `tail_judgement`.
- **`snake_chain.rs`**: `TailObligation`, `classify_tail_drop`, `tail_drop_binding`, `is_replay_bearing`, `next_sequence`, `SEQUENCE_CEILING`.
- **`api/mod.rs`**: `view_retained`, `ancestor_at`, `Blockchain.next_obligation`.
- **`api/step.rs`** `derive_block`: `ChainConfigMismatch` and the FR36 `BalanceOverflow`.
- **`approval.rs`**: `ApprovalStep` (`allow(dead_code)` goes) and `test_seams`.

### Test map (`src/api/tests/`)

- **Keep green:**
  - `proposer.rs`: `approval_step_follows_fr29`, `an_evidence_over_an_obligated_drop_is_refused`;
  - `window.rs`: `fr3_pass_evaluates_the_binding_inside_the_segment`;
  - `schedule.rs`: the registry tests;
  - `bench_inputs.rs`: the 12.5 generator.
- **Rewrite:**
  - `window.rs` `creation_waits_out_an_owed_replay` (ChainConfig now creates);
  - `schedule.rs` `the_sibling_run_tip_is_the_own_block_at_a_tied_height` (RD-B);
  - the 32 seam sites (F9).
- **Fixtures:**
  - `fixtures.rs`: `W6 = 6`, H = 3, clean slots ≡ 2 mod 3; `new_w6_chain[_as]`, `w6_config_anchor_block`, `chain_config_block_mined`, `extend_active_head`, `support_chain_on`;
  - `window.rs`: `w6_founder`, `w6_extension[_at]` (residue 0 mod 6 → config replay), `w6_extended_to` (`CEILING_BASE = u32::MAX − 11`), `w6_submit_and_tick`;
  - `mod.rs`: `TEST_W = 16`, `window_config_builder`.
- **Traps:**
  - See `reference_moonblokz_blockchain_test_fixture_traps` (TEST_W slots every 4th position, Tier 1 registration/complex exclusion).
  - A run fixture needs `W` consecutive chain-config drops for obligated positions.
  - `d1` itself must then be a chain-config block (the binding at `p`).

### KB scope (operating model rows naming 9.2 / FR49; update on completion)

- **I-31** (FR49): the side Tier 2 and the creator.
- **I-30**: content 9.2.
- **I-11**: the obligated-position half.
- **I-16**: replay-content genuineness.
- **§3**: "Tick — block creation" (replay 9.2).
- **§4.3**:
  - "Stored → Connected" (the FR49 kind at Tier 2);
  - "Active tail → dropped" (replay content).
- **§7.1** step 5.
- **§7.4** steps 3, 4 and 9.
- **§7.5** steps 1–3.
- **§7.6** step 5.

### Previous story intelligence (12.5, 8.7)

- 12.5 measured the registry on the RP2040: each co-armable term adds 3.3 ms to a root (3.5–3.7 ms in the open-run case). The twin scan costs 5.3–5.7 ms per deviation-sibling candidate and 8.4–8.6 ms per real twin. DEC-532 is the only sharing ruled.
- Verify a review's "runs twice" claim in the code: it was state-dependent (grace unarmed plus an empty fill).
- 8.7: the DEC-200 sibling re-proposes a deviation-form fact block (DEC-505). Twins are ordinary siblings, and `lifecycle.qnt` with `HOLD = false` is the reference.
- Footprint: compare against same-path `main` (`footprint.py --base` shifts by build path). Never edit a path-dep crate while measuring.

### Git intelligence

- **blockchain:** `e38f16a` (merge #67, the 12.5 bench generator).
- **info:** `a9832f5` (merge #127, DEC-533), `084f0d4` (merge #126, the Epic 9 reconciliation DEC-512..532).
- **model:** `48f1f66` (merge #6, the hold-free lifecycle).

### Flow

- No worktree. In each repo, work on branch `story-9-2-chain-config-replay` off `main`, in the repo's own directory.
- Open draft PRs against `main`, never stacked.
- Gate logs record exit codes.
- Mutation runs: back up, restore by `cmp`, fresh mtime.
- Re-measure the footprint in the same path.

### References

- **Decision register:** DEC-512..515, DEC-532, O-054, O-055, DEC-459, DEC-484, DEC-448, DEC-200, DEC-493, DEC-505, DEC-488, DEC-489, DEC-492, DEC-258, DEC-330, DEC-147, DEC-320, DEC-525.
- **PRD:** FR49, FR45, FR29, FR27, FR46, FR47, FR9, FR53.
- **Configuration spec:** §3.1 (payload envelope), ID 27, check 21.
- **epics.md:** Story 9.2 with its notes, and the Epic 9 E9 table (E9-1..E9-6, E9-20).
- **deferred-work.md:** 400, 635, 666, 671, 675, 687, 688, 1038, 1050, 1057, 1058, 1062, 1066.
- **`moonblokz-model`:** `lifecycle.qnt` (branch above).

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (claude-opus-5-5)

### Debug Log References

### Completion Notes List

- Ultimate context engine analysis completed - comprehensive developer guide created (create-story, 2026-12-20).
- Tasks 2–3 (`d1190f1`): `api/replay.rs` builds the replay byte-equal from storage (`build_chain_config_replay_into`, `emit_replay`); `own_credit_fits` / `own_branch_credit` share the DEC-493 credit check with the sibling; `creation_header` extracted from `assemble`; `admit_own_head` is the one admit + accumulator path for `create_block`, `emit_twin_fact` and `emit_replay`. The gate admits `ChainConfig` (SeedSource / Utxo stay gated for 9.3 / 9.5); the replay goes before a due fact block (FR45); FR53 ceiling via `next_sequence`.
- Task 4 (`522d07d`): `last_emit_ms` (8 B) is stamped right after every own `open_approval` (`admit_own_head` at `rank > 0`, `emit_sibling`) and at each own run replay — this is how "reset by `open_approval`" is realized, since `open_approval` has no clock. `run_step` replaces `evidence_tip`; Replay / WaitUntil are mapped to a term only for a ChainConfig obligation, so the 9.3 / 9.5 kinds arm no loop. `emit_run_replay` serves the direct and the off-chain sibling run (credit `extra` = the own branch's credit off-chain).
- **Finding (DEC-513, fixed in Task 4):** `forward.rs` `dropped_by_extension` returned the tail whenever `S + 1 − S_tail ≥ W`. For an off-chain run tip above the active head (the creator's sibling-run classification passes the active tail) it named the tail instead of block `S + 1 − W`: the sibling's replays all copied the tail, and the evidence's position was taken as owing a replay (`WaitUntil` instead of `Evidence`). Identical chain-config payloads hid the first symptom. The shortcut now applies only at `= W`; on the active head or a walk's virtual tail the difference never exceeds `W`, so those callers are unchanged. Peer-side judgement of side blocks classifies on the walk's projection and was not affected. Pinned by `the_sibling_runs_replays_are_built_at_its_off_chain_tip` (exact dropped block per position). **Code review P14:** this is a defect fix DEC-513's test exposed, not a decided change; the earlier callers cannot see a difference above `W` (`W` is locked for the chain's lifetime, FR8, and the active window and a switch walk's virtual window hold at most `W` blocks), which `dropped_by_extension`'s doc now states; DEC-513's status says so.
- New fixture `config_run_chain` (Task 8 groundwork): the 6.4 support chain past `W` = 16 on `LongStorage`, chain-config blocks at #8..=#10 (a chain-config block is never clean, so at most three fit between two clean slots `≡ 3 (mod 4)`), the owed replays at #16..=#18 made by the top; a deviation at #23 has run positions #24..=#26 owing chain-config replays. Sibling tests use node #0 (27 votes) against node #2 (10) so `y` outweighs `d` by value — never a scheme-dependent hash tie.
- Task 5 (`0b44297`): `sibling_due` takes `d1 = ancestor_at(head, p)` and projects `d1 ..= head` (DEC-534); `settle_grace` arms on `replay_due_at_awaited` (DEC-535: direct = `next_obligation`, run = block `p − W` on the anchor's chain, payload flag in RAM), placed before the fact scan. `siblingPastTheOpenerConvergesTest` and `armedSiblingMakesTheReplayTest` are one test: the run case alone re-arms an unarmed schedule (the direct case shares the anchor at `p − 1`, so the test unarms it first). An existing AC9 test needed its intake assertion widened: the owed replay now arms peers, which support the replay deviations (DEC-535's peer side, as intended). Bodies with three `LongStorage` nodes run on a 64 MB thread (`roomy`, the `bench_inputs` precedent).
- Task 6 (`7c6dfbc`): `watermark_below_from(tip, p)` is the tip-relative form; the builder reads `watermark_below(p)` (the active chain shares `d`'s ancestry below `p`, sibling case included), `judge_evidence` walks from the evidence's parent; both outside the projection. A `None` in the validator is a read fault only (the run rules' `RunBound` refuses an evidence past `p + H` first). `rank_members` / `in_subgroup_at` keep the head's watermark as a range bound, with the doc reason (`A'` at `p − 1` holds no node registered at or above `p`). DEC-515 sits after the run rules in `tier2_check`, RAM only, with the DEC-511 enumeration of the no-ancestor cases.
- **Finding for the Project Lead (DEC-514, AC7's contrast):** the pre-fix contrast cannot be produced for an honest evidence. Ties in the creator order go to the lower id (`ranks_above`), and a node registered at or above `p` has the highest id and 0 votes at `p − 1`, so it never ranks above a proposer that existed before `p`: `k`, DEC-216's sum and the late-node list are the same over either range (checked with both reads reverted; the registration test still passes). **Corrected at the review:** the validator's range also decides DEC-397's per-entry check in the vote-trusted zone, where a late entry naming a node registered inside `d` is refused only by the range at `p − 1`; mutant M7b survived because no test forged that entry. **Decided: O-056 → DEC-536 (Project Lead, 2026-12-20): DEC-514 stays**; the test `evidence.rs` `a_late_entry_registered_inside_d_names_no_node_at_p_minus_one` (`bcb3f0d`) pins the trusted-zone refusal (by the range alone) and the exact refusal at a fresh Ready judge, and kills M7b.
- Fixtures that DEC-515 now refuses as protocol-invalid (a non-config block at a chain-config drop) were repaired, not the code: `switch.rs` `fr22_admissibility_follows_the_w6_window` (`n106` replays #100), `fr23_tail_advances_wait_for_the_commit` (its failure case is now a forged #8 snapshot that fails at Tier 3 after the advances, instead of #7 skipping #1's replay), `window.rs` `snake_advance_refuses_a_tail_off_the_active_path` (the fork at #106 is a chain-config replay). `proposer.rs` `the_rewind_restores_or_reenters_collecting` counts the watermark walk's read of `d` / `d7`. Both DEC-515 refusal tests fail with the check disabled (checked, sources restored `cmp`-identical).
- Task 7 (`1568f37`): the root's scan is a `TwinScan` memo (head mark + `due`, ~40 B on the root's stack, no field): `fact_due_at_head` scans once per head mark, shared by `fact_due_direct` and `creation_instant`; the tick's create arm seeds it when no fact was due. A head that moved (a creation, a re-entry) invalidates it. `one_twin_scan_per_root` fails with the memo disabled (2 scans in the non-tick root; checked, restored `cmp`-identical). Two read-count tests that pinned the double scan now expect one (`switch.rs` `fr22_non_triggers_compare_nothing` 4 → 3, `twin.rs` `a_failed_read_deletes_nothing` 4 → 3 and 9 → 7).
- Task 8 (part, `0a76827`): the replay worlds move to `fixtures.rs` (shared with the seam retirement). AC11 pins: the Ready refusals at a config drop (the extension gate's `TailDropUnpreserved` reaches `receive` as `Rejected(InvalidEvidence)`, nothing stored; `ChainConfigMismatch` from the step, via `step_reason`); AC7 is the existing `window.rs` `fr3_pass_evaluates_the_binding_inside_the_segment`; 635 — a fresh node's FR3 pass condemns an evidence built straight on `d` at #24, which owes #8's replay; 666 — over `W` top-made blocks every slot drop owes nothing and every config drop its replay; 675 — the direct run's evidence lands on the clean slot #27 ≤ `p + H`. **675's wording ("`H − 1` obligated drops after `d`") cannot occur with the test configuration**: the clean-slot spacing is `K` = 4 < `H` = 8, and a slot position always drops a slot block (configuration check 21), which owes nothing — at most `K − 1` = 3 consecutive obligated positions precede the slot. AC13: `a_replay_run_is_deterministic` (the direct run's event sequence twice: created bytes, `NextCall` instants, heads, recorded obligations).
- Seam retirement (AC12): with the seam's reader forced off, exactly the 32 listed tests fail (915 / 947 pass). They sit on growth-phase worlds (`proposer_chain(4)`: `d` at #6, nothing dropped), so each is re-homed on a world past `W` whose run positions drop chain-config blocks; done in four sequential batches by file.
- Seam batch 1 (`1b48c77`, `evidence.rs`, 11 tests): new fixtures `config_run_chain_on` / `peer_on` (generic storage), `FailingLongStorage`, `run_replay_by` / `run_replays_by`, `accumulate_package`, `config_run_evidence`. `a_switch_to_an_evidence_below_the_old_head` stays on the pre-`W` world: past `W`, FR21 admissibility (DEC-205, `tip ≥ tail + W − 1`) admits no tip below the head, so the scenario exists only before the window fills; its old branch is now the top's own blocks (lighter by value than the evidence's claim), not a run, so it needs no seam. Seam-off check after the batch: 21 failures left, none in `evidence.rs`.
- Seam batch 2 (`9f9d59d`, `late_hold.rs` 6 + `crediting.rs` 1): new fixtures `config_run_chain_crediting` (picks the top at #22 so `u` can earn its liveness credit inside its own run: replays carry no votes, so #24's liveness credit to #16's creator is the only in-run credit) and `owed_replay` (shared with `top_through`). The late-hold world runs with `L = H = 8`; `the_evidence_resets_u…` checks the in-run credit as the liveness credit (`> 0`, its source pinned) instead of a vote credit (`≥ 1000`), which no replay can carry; the hold test skips the "unlisted node credited" control at the replay positions #32–#34 (no transactions) and pins the six vote-carrying positions. Seam-off check after the batch: 14 failures left.
- Seam batch 3 (`d10ed2e`, `proposer.rs` 6 + `twin_producer.rs` 1): **no real run reaches `p + H` under `TEST_H` = 8** — the clean-slot spacing `K` = 4 puts a slot (owing nothing, open only to the evidence) among any 4 consecutive run positions, so every run closes by `p + 4`; the two `p + H` boundary tests (`open_refuses_past_the_horizon`, `a_run_ends_by_the_bound_complete_or_not`) move to an `H` = 4 world (`short_run_chain_on`, `SHORT_H`; replays at `p + 1 ..= p + H − 1`, evidence at `p + H`). New fixtures `config_run_chain_horizon`, `run_replay_on` / `run_replays_on`, `step_reason_obligated`. The padding control in `a_deviation_run_refuses_padding_at_a_non_obligated_position` now sets the step's obligation input directly (test-side call only; intake is not overridden): not owed → `RunContent`, owed → passes. In `the_rewind_restores_or_reenters_collecting` the tip's re-apply is its 2nd read (was 3rd): the DEC-514 watermark walk reads only transaction blocks, and the tip is now a chain-config replay. Seam-off check after the batch: 7 failures left.
- Seam batch 4 and deletion (`39fc1ef`, `support.rs` 4 + `switch.rs` 2 + `mempool_drive.rs` 1): **a run whose positions drop nothing holds only its evidence** — on the W6 world (tail not past `W`) the old run block `b5` sat on the clean slot #5, which owes nothing; with no supporter there is no evidence, so `w6_node_one_deviation` ends at the deviation `b4` (and asserts `b5` refused). `the_active_set_is_taken_at_the_parent` needs a node outside `A` at `p − 1`, which `config_run_chain` lacks (every node creates in #7..=#22): `newcomer_chain` registers node 6 at #22, with a control that a member of `A` does endorse. The seam's thread-local, setter and reader in the run rules are deleted: the run rules read `run_obligated` only from the projection. Gates after the deletion: 951 passed, clippy exit 0, fmt exit 0.
- Task 9 (`422a128`, `3ea3c38`, AC16): `api/mod.rs` module doc and the `Blockchain` struct's scaffold `#[allow(dead_code)]` (687; clippy confirms no dead field); `chain_heads.rs` points at chain-types' `MAX_BLOCK_SIZE <= u32::MAX` assertion (688); `is_ordinary` cites FR51; the `snake_chain` module, `tail_drop_binding`, `approval_step` and `ApprovalStep` docs name the built state (the step checks a chain-config replay's content region against the held configuration). The `window.rs` `creation_waits_out_an_owed_replay` doc was rewritten in Task 4.
- The RD-B emission check moved from `schedule.rs` (its `normal_after` own block is not a valid run block, DEC-484) to the sibling-run test on real replays.

- **Mutation run (Task 10, AC14; `story-9-2-mutation.log`).** M1–M12 as 20 mutants on `3ea3c38`; backups restored by copy (fresh mtime) and `cmp`-checked after each. First pass: 16 killed, 4 survived — M3c (the sibling's `last_emit_ms`), M10d (the FR3 pass's `run_obligated = Some(true)`), M12b (the run replay's own-branch credit) and M7b. Killers added (`71973bc`): the sibling convergence test now asserts `WaitUntil(at + delay)` from the sibling's emission; `the_fr3_pass_refuses_padding_at_a_non_obligated_run_position`; `an_off_chain_runs_replay_counts_its_own_branch_credit`. Re-run: all three killed. **M7b** survived the run; at the review (DEC-536) the vote-trusted late-entry test (`bcb3f0d`) kills it — all 20 mutants are killed.
- **Footprint (Task 11, AC15; `story-9-2-footprint/`).** `footprint.py --scheme S`, blockchain `main` (`e38f16a`) against the branch (`71973bc`) in the same path; node-rp2040 `d45006c`, node-runtime `80ffc3b` unchanged. schnorr / `bls-min-sig` / `bls-min-pk`:
  - flash +2 576 / +2 676 / +2 600 B (blockchain +2 468 / +2 504 / +2 440 B);
  - static RAM +8 B each (`last_emit_ms`; the pool 120 216 / 98 200 / 84 824 B);
  - node peak 29 688 (+0) / 47 416 (+32) / 58 088 (+8) B; `on_tick` +56 / +48 / +40 B, `receive_block` +40 B each;
  - margin 21 010 / 20 866 / 20 902 B; `max_nodes_fit` 1 436 / 439 / 522 — profiles 1000 / 258 / 211 fit; DEC-327 passes (exit 0).
  - The builder's frame (thumbv6m, schnorr, prologue): `build_chain_config_replay_into` 4 152 B, under `emit_run_replay` 2 544 B / `emit_replay` 2 336 B; `watermark_below_from` 2 096 B, `block_credit` 2 072 B. The creation path is **not** on the node ELF's deepest task-poll path, which stays the evidence path (`emit_evidence → … → judge_evidence → verify_evidence_aggregate`); the `bls-min-sig` peak's +32 B is `node_runtime::tick` +40 B and `judge_evidence` +8 B against `build_evidence_into` −16 B.
- **Cost note (Task 11).** The widened sibling projection (DEC-534) rewinds `d1 ..= head` once per sibling built: one read per block, at most the run's replays above `d1` — at most `K − 1` before the slot, 3 in the test configuration. The DEC-514 walk (`watermark_below_from`) reads each transaction block in `[p, tip]` once per evidence built or judged; a run's replays are chain-config blocks and are not read, so it is `d`'s read in practice (9.5's carry-forward replays add one read each, deferred-work). Neither is on a per-block path. **Added at the code review (P18):** `run_step` no longer exits early on an incomplete package (replays run before it completes), so every root and tick with a live own accumulator runs `evidence_run_tip` — RAM in the direct case (plus RD2's `holds_own_child` scan), in DEC-200's sibling case a `MAX_BLOCKS` scan with a header read per own block above `d` — and each off-chain replay reads every own block (`own_branch_credit`). Story 12.5's open-run registry figures predate this; the next bench run re-measures it (deferred-work). **P18 follow-up (Project Lead, option b):** the direct case exits from RAM before the scans while the package is incomplete and no chain-config replay is due, so only a direct run owing a chain-config replay, a complete package and DEC-200's sibling case pay the evaluation.
- **Gates (Task 11, `story-9-2-review.gates.log`).** Blockchain `30950a8` (DEC-255 matrix): `fmt --check` 0; per scheme clippy `-D warnings` 0, `cargo test --lib` 953 passed / 1 ignored, the `bench_inputs` self-check 1 passed. node-runtime `80ffc3b`: `fmt --check` 0; per scheme 9 passed, clippy 0, thumbv6m release build 0. Miri `init_`: 6 passed, exit 0. The first matrix run failed two gates for reasons outside the code under test: three no-op `drop(chain)` calls in `support.rs` (seam batch 4) tripped `drop_non_drop` under BLS, where the type has no drop glue (removed, `30950a8`), and the run lacked `MOONBLOKZ_BENCH_INPUTS`; both are logged.
- **PRs (draft, against `main`, not stacked):** blockchain #68, info #129 (completion rows, O-056; #128 merged), model #7 merged.
- **Review decisions:** O-056 → **DEC-536** (DEC-514 stays; KB #129 `e06517a`, blockchain `bcb3f0d`). 675's wording (`H − 1` obligated drops) cannot occur when `K` < `H` (`H ≥ 6`): closed as delivered with no KB change (Project Lead, 2026-12-20) — the KB rules hold in both regimes and the `H` = 4 tests pin the literal case. The 8.6 W6 run block `b5` cannot exist under real rules (a run whose positions drop nothing holds only its evidence): the fixture fix (`w6_node_one_deviation` ends at `b4`; `fr23_tail_advances_wait_for_the_commit` and `a_committed_switch_expires_at_the_new_heads_bound` keep their purpose) is accepted as built, no code or KB change (Project Lead, 2026-12-20).
- **Test ledger (DEC-402).** Tests are in `moonblokz-blockchain` `src/api/tests/replay.rs` unless another file is named.
  - AC1: `the_top_makes_the_replay_at_once_and_a_peer_admits_it`, `an_overflowing_credit_refuses_the_replay`, `an_unreadable_dropping_block_refuses_the_replay`, `an_off_chain_runs_replay_counts_its_own_branch_credit`.
  - AC2: `no_replay_is_made_before_its_drop`, `no_replay_is_made_at_the_sequence_ceiling` (extended at the code review, P23: a fact block is genuinely due at the ceiling, neither it nor the replay is built), `a_due_fact_block_waits_out_an_owed_seed_source_replay` (P23, 1058's due-obligation case; the Utxo half is 9.5's), `a_due_replay_goes_before_a_due_fact_block`; `window.rs` `creation_waits_out_an_owed_replay`; `forward.rs` `window_extension_past_w_advances_and_binds`.
  - AC3: `an_incomplete_direct_run_owing_nothing_reads_nothing` and `an_off_chain_runs_replay_is_due_while_the_active_head_owes_nothing` (the P18 follow-up's direct-case exit, M15a–d), `the_config_run_chain_owes_chain_config_replays_above_p`, `the_direct_runs_replays_are_paced_by_fr29_and_the_evidence_is_not`, `the_sibling_runs_replays_are_built_at_its_off_chain_tip`, `a_direct_runs_first_replay_is_paced_from_the_deviations_emission` (code review P24: from the production stamp, no test-set origin); DEC-258's hold at `tip + 1 ≥ p + H`, complete or not: the creator's step `approval_step_follows_fr29` (unit), the validator's bound and the evidence at `p + H` `proposer.rs` `a_run_ends_by_the_bound_complete_or_not` on the `H` = 4 world (P24); a tick-level hold cannot arise in a real run, since `K ≤ H` puts a clean slot, which owes nothing, at or below `p + H` (item 675's decision).
  - AC4: `schedule.rs` `a_stored_own_tip_arms_no_evidence_until_it_is_judged`, `the_sibling_run_tip_is_the_own_block_at_a_tied_height`.
  - AC5: `a_silent_tops_replay_is_made_by_rank_one_in_deviation_form`, `a_silent_proposer_past_its_opener_gets_a_sibling_that_converges` (now also pins the sibling's emission as FR29's origin), `the_top_makes_no_sibling_past_the_opener`. A run that is `d1` alone keeps its sibling: the 8.5 tests `fallback.rs` `the_sibling_is_d1_with_three_fields_replaced`, `a_peer_holding_d1_admits_the_sibling`, `a_failed_round_is_followed_by_rank_twos_sibling` (unchanged, passing). The as-built freeze is pinned by mutant M5 (the as-built `d1`-is-the-head precondition restored: no sibling past the opener), which `a_silent_proposer_past_its_opener_gets_a_sibling_that_converges` kills (code review P21; `the_top_makes_no_sibling_past_the_opener` is DEC-496's top exclusion, not the freeze).
  - AC6: the direct case `a_silent_tops_replay_is_made_by_rank_one_in_deviation_form`, the run case `a_silent_proposer_past_its_opener_gets_a_sibling_that_converges`; `nothing_owed_and_an_empty_mempool_arm_no_fallback` is the nothing-owed control. The as-built contrast ("without the arming") is pinned by mutants M6a (direct, killed by `a_silent_tops_replay_is_made_by_rank_one_in_deviation_form` and `one_twin_scan_per_root`) and M6b (run case, killed by the sibling test) (code review P21).
  - AC7: `a_registration_inside_the_siblings_d_keeps_the_evidence_valid`; the pre-fix contrast cannot be produced for an honest evidence; `evidence.rs` `a_late_entry_registered_inside_d_names_no_node_at_p_minus_one` pins the range's effect (DEC-536).
  - AC8: `a_side_block_at_a_config_drop_must_be_a_config_block_at_intake`, `a_side_block_at_a_config_drop_is_refused_in_the_connect_walk`, `a_side_block_at_a_seed_source_drop_is_not_judged_at_tier_2`, `a_side_block_at_a_utxo_drop_is_not_judged_at_tier_2` (code review P22).
  - AC9: `a_sibling_owes_the_chain_config_replay_its_active_twin_carried`; the exact block above the active tail in `the_sibling_runs_replays_are_built_at_its_off_chain_tip`.
  - AC10: `one_twin_scan_per_root`.
  - AC11: `a_ready_node_refuses_an_extension_that_does_not_replay_the_config`, `the_fr3_pass_refuses_an_evidence_over_an_owed_replay` (635), `the_fr3_pass_refuses_padding_at_a_non_obligated_run_position`, `a_slot_blocks_drop_owes_nothing_over_w_blocks` (666), the evidence at the slot `≤ p + H` in `the_direct_runs_replays_are_paced_by_fr29_and_the_evidence_is_not` (675); AC7's FR3-pass binding is `window.rs` `fr3_pass_evaluates_the_binding_inside_the_segment`.
  - AC12: the 32 seam tests re-homed (evidence 11, late_hold 6, crediting 1, proposer 6, twin_producer 1, support 4, switch 2, mempool_drive 1); the seam deleted.
  - AC13: `a_replay_run_is_deterministic`.
  - AC14: M1–M12 run as 20 mutants (M3a–c, M6a/b, M7a/b, M10a–d, M12a/b), each killer named in `story-9-2-mutation.log`; M7b killed by the DEC-536 test.
  - **Not built:** none.

### File List

- `moonblokz-blockchain`: `src/api/replay.rs` (new); `src/api/{admission,calls,creation,evidence,forward,genesis,grace,mod,pacing,proposer,restart,schedule,sibling,support,twin}.rs`, `src/approval.rs`, `src/chain_heads.rs`, `src/snake_chain.rs`; tests `src/api/tests/replay.rs` (new), `src/api/tests/{bench_inputs,crediting,evidence,fact,fallback,fixtures,forward,genesis,late_hold,mempool_drive,mod,pacing,proposer,schedule,support,switch,twin,twin_producer,window}.rs`
- `moonblokz-info` (#128 merged; completion branch `story-9-2-completion`): decision register, PRD, operating model
- `moonblokz-model` (#7 merged): `lifecycle.qnt`, README
- Workspace: `story-9-2-review.gates.log`, `story-9-2-mutation.log`, `story-9-2-footprint/`; `_bmad-output` `deferred-work.md`, `sprint-status.yaml`

### Change Log

- 2026-12-20: create-story. F1–F9; the `lifecycle.qnt` increment (O-054 / O-055: 6 scenario tests, random runs); D1–D2 proposed (awaiting Project Lead ratification); C1–C5 stated; model PR `moonblokz-model` #7 (draft); E9-20 / D55 verified and closed in deferred-work.md.
- 2026-12-20: D1 RATIFIED (a) — the sibling past the opener → DEC-534 (closes O-055); the run-expiry timer added to the rejected list.
- 2026-12-20: D2 RATIFIED (a) — a due obligation arms the grace schedule in the direct and the run case, origin `t_accept(p − 1) + ID 1` → DEC-535 (closes O-054). All decisions settled; Task 0 started.
- 2026-12-20: Task 0 done — moonblokz-info #128 (draft, 2bd5672): DEC-534 / DEC-535 rows, O-054 / O-055 decided, DEC-200 / DEC-488 status cells, PRD FR45 / FR47 / FR50 / Provenance, FR index, operating model; terminology-check 0, operating-model-built-check 0. Numbers re-verified free (no open KB PR, no other use in `moonblokz-info` or `_bmad-output`). Next: Task 1 (model PR #7 ready + merge), then dev-story from Task 2.
- 2026-12-20: moonblokz-model #7 (76a4f79) and moonblokz-info #128 (2bd5672) marked ready for review (Project Lead); Task 1 completes at the #7 merge.
- 2026-12-20: merged — moonblokz-model #7 (de0a44b), moonblokz-info #128 (ce72d3e); heads verified in origin/main, story branches deleted local + origin. Task 1 done; dev-story starts with Task 2.
- 2026-12-20: Tasks 2–3 committed (`d1190f1`, 933 tests); Task 4 committed (`522d07d`, 938 passed, clippy / fmt exit 0) incl. the DEC-513 `dropped_by_extension` fix and the `config_run_chain` fixture. Task 5 next.
- 2026-12-20: Task 5 committed (`0b44297`, 942 passed, clippy / fmt exit 0). Task 6 next.
- 2026-12-20: Task 6 committed (`7c6dfbc`, 946 passed, clippy / fmt exit 0); DEC-514 contrast found unreachable (finding for review). Task 7 next.
- 2026-12-20: Task 7 committed (`1568f37`, 947 passed, clippy / fmt exit 0, `bench_inputs` self-check ok). Task 8 next.
- 2026-12-20: Task 8 part committed (`0a76827`: AC11 pins, FR63); seam batch 1 (`1b48c77`, evidence.rs 11 tests). Batch 2 (late_hold, crediting) running.
- 2026-12-20: seam batch 2 (`9f9d59d`, late_hold 6 + crediting 1). Batch 3 (proposer, twin_producer) running.
- 2026-12-20: seam batch 3 (`d10ed2e`, proposer 6 + twin_producer 1). Batch 4 (support, switch, mempool_drive) running.
- 2026-12-20: seam batch 4 + seam deleted (`39fc1ef`, AC12); Task 9 housekeeping (`422a128`, `3ea3c38`). Tasks 8–9 done; Task 10 mutation run started.
- 2026-12-20: Task 10 (mutation: 20 mutants, killers for M3c / M10d / M12b in `71973bc`, M7b → O-056); Task 11 (gates green at `30950a8`, footprint same-path, Miri); Task 12 (deferred-work closures, test ledger, KB #129 with O-056, blockchain #68). Status → review.
- 2026-12-20 (review): O-056 → DEC-536, DEC-514 kept; the vote-trusted late-entry test (`bcb3f0d`) kills M7b; KB #129 `e06517a`.
- 2026-12-20 (code review): three layers, 2 decisions (RD1 doc + deferral to 9.3; RD2 the direct run's `holds_own_child` guard) and 26 patches applied (blockchain `f9da188`, `9c152b6`; KB `dd29a16`, `8e8dcb9`); gates, Miri, 22 / 22 mutants and footprint at `9c152b6`. Status → done.
- 2026-12-20 (P18 follow-up): the Project Lead chose option b — `run_step`'s direct-case early exit before the scans (blockchain `0b5e551`, two tests, M15a–d killed); gates, Miri and footprint (flash +32 / +36 / +36 B) at `0b5e551`. No KB change (no protocol effect; no register row names the cost).
