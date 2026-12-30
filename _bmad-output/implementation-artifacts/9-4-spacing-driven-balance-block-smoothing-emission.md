# Story 9.4: Spacing-Driven Balance-Block Smoothing Emission (FR50 Trigger 2; FR45, FR47, FR71; DEC-519, DEC-535, DEC-543, DEC-544)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **All decided (Project Lead, 2026-12-21): D1 RATIFIED (b) → DEC-543, D2 RATIFIED (b2) → DEC-544; D3 and D4 withdrawn (moot under D1 (b)).** D1 was first ratified (a) the same day and re-ruled to (b) by the Project Lead: a mandatory kind admits no substitute, so where trigger 2 holds only the balance block is valid and a due fact block waits. Story 9.4 is in DEC-509's scope (FR47 grace arming, FR71 fact-block precedence). The `lifecycle.qnt` increment ran before the decisions: `moonblokz-model` PR #9 (results under **Model increment**, including the `T2_FIRST` random runs D1 (b) required). Each decision is checked against system-constraints §0.1 (DEC-139) and states its reasoning, the alternatives it rejects and why. Already ratified: DEC-519 (trigger 2 mandatory, a creation trigger; its condition (v) and "fact first" reversed by DEC-543), DEC-517 (the canonical set, shared with trigger 1), DEC-535 (a due obligation arms the grace schedule, "9.4 adds its kind"), DEC-540, DEC-539, DEC-515, DEC-392, DEC-393. Dev-story starts with Task 0. The ACs follow the ratified options.
>
> **Register numbers.** The next free numbers are **DEC-543** and **O-057** (verified 2026-12-21: the register's highest rows are DEC-542 and O-056; no open `moonblokz-info` PR; no story file uses them). Re-verify before Task 0: a parallel KB session may take them.
>
> **Baselines (2026-12-21, `main` after Story 9.3; every repo clean and level with `origin/main`):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `9987aa9` | All production work: the trigger-2 predicate, the obligation kind, the binding row, the creator, the arming, the support rule, the FR3 pass; tests; fixture re-checks |
> | `moonblokz-model` | `aec5b18` | The DEC-509 increment: PR #9 (draft, branch `story-9-4-spacing-balance-smoothing`) |
> | `moonblokz-info` | `148a41d` | Task 0 KB PR (register rows, PRD, operating model) and the completion rows |
> | `moonblokz-configuration` | `a0df7d2` | Read only: ID 3 `block_size_limit`, ID 21 `W`, ID 30 `H`, `clean_slot_spacing` |
> | `moonblokz-chain-types` | `22213cc` | Read only (`BALANCE_HEADER_SIZE`, payload types) |
> | `moonblokz-node-runtime` | `80ffc3b` | Read only. No `TickOutcome` change: a trigger-2 block is a `SendCreatedBlock`. Its suite and `thumbv6m` builds run as a gate |
> | `moonblokz-node-rp2040` | `d45006c` | Footprint and the bench run (the predicate's cost, DEC-519 / E9-10). `bench_inputs.rs` must still build |
> | `moonblokz-vote`, `moonblokz-mempool`, `moonblokz-storage` | — | Untouched |

## Story

As a blockchain-module developer,
I want FR50's trigger 2 built on both sides:
- every validator judges, at `s − 1`, whether trigger 2 holds — the chain is `W` long, no replay is due, `s` is neither a clean slot nor inside a run, and more than `⌈W / ⌈N_active / K_max⌉⌉` blocks separate the head from the latest balance block — and refuses every other kind of block there, a fact block included (DEC-519, DEC-543);
- trigger 2 is the existing balance obligation (`TailObligation::Balance`, renamed from `SeedSource`), derived from the position where the drop owes nothing (DEC-544), so the eligible creator makes the canonical balance block at once, with an empty mempool too, before a due twin fact block and never inside a run (DEC-519, DEC-543, FR45);
- a due trigger 2 arms the FR47 grace schedule directly and inside a balance-opener run exactly as trigger 1 does (DEC-535, DEC-540), and supporters judge it by DEC-539 unchanged;

so that balance blocks spread evenly across the window instead of following registration drop-out timing (Algorithm 16), and mandatory work is done while the chain is quiet, not when traffic arrives.

## Context

**What the epic asks (epics.md Story 9.4, its Reconciliation notes 2026-12-16 and the E9 table; where a note and an AC disagree, the note wins).**
- The ACs' "optional" trigger is void: DEC-519 makes trigger 2 **mandatory** — any other block kind at a trigger-2 position is invalid — and a **creation trigger** (E9-10). The user-story line in epics.md still says "optional"; the note supersedes it (the divergence is listed below).
- Conditions, judged at `s − 1` for the next sequence `s` (PRD FR50 trigger 2 (i)–(v)): (i) chain length `W`; (ii) no mandatory replay due (trigger 1, FR49, FR51); (iii) `s` not a clean slot; (iv) `s` not a position inside a run; (v) no twin fact block due — the fact block goes first (DEC-506: its carrier must land by `s + H`). **Reversed by DEC-543 (D1 (b)):** (v) is dropped; trigger 2 goes first and a due fact block waits.
- Spacing: `N_active = max_node_id + 1` (the watermark), `K_max = (block_size_limit − HEADER_SIZE − BALANCE_HEADER_SIZE) / NODE_INFO_SIZE` (9.3's `balance_k_max`), `expected = ⌈W / ⌈N_active / K_max⌉⌉`, `blocks_since = S_head − seq(latest balance block in the window)` (or `S_head − S_tail + 1` when there is none), fires on strict `>`. With `N_active ≤ K_max` the spacing is `W` and trigger 2 never fires.
- Content: 9.3's canonical prefix (DEC-517, E9-8) — trigger 2 adds a predicate, not a packing rule.
- DEC-535 / O-054: trigger 2 arms the grace schedule as a due obligation does; PRD FR45's no-progress sentence counts it among pending obligations.
- DEC-509: model first on O-054's increment with trigger 2 as an obligation; the lifecycle twin instances re-run for the fact-block precedence. E9-10: measure the predicate's cost on 12.5's bench binary.
- No open deferred-work entry is owned by 9.4. The only one ever pointed here (dev-story of 9-3, "`N_active > K_max` under trigger 1 … waits for 9.4's bonus pack") was withdrawn at the 9.3 review.

**What create-story found.** A production-code mapping pass and a KB / register / deferred-work sweep ran as subagents; the `lifecycle.qnt` increment was run (below). No production repository was changed.

- **F1 — Nothing evaluates trigger 2.** The validator's presence rule is the trigger-1 half (9.3): `snake_chain.rs` `tail_drop_binding`'s `None` row refuses a balance block; a balance block where trigger 2 would hold is refused today, and any other block there is accepted. The creator never makes one. Forward references name 9.4 in `snake_chain.rs` (module doc, `tail_drop_binding`), `api/mod.rs` (`node_info` field), `api/support.rs` `evaluate_support`, `api/grace.rs` `replay_due_at_awaited`, `tests/window.rs` `snake_released_seed_source_does_not_follow_the_slot`.
- **F2 — Condition (v) is local knowledge.** `twin.rs` `due_twin_fact` scans the node's whole block table for a held, non-active sibling with the active block's creator at `s ∈ [f − H, f − 1]` — stored side blocks, possibly unverified. A validator cannot derive "a fact block was due at `s`" from the chain. A type-5 block's own validity (`fact.rs` `judge_twin_fact`: the branch's block at `s` has the proof's creator and parent and differs from the proof, the proof's signature, rule 4a `s + W > f`, unique per `(c, s)` in the window, the snapshot) proves that a twin **existed** within `W` — not that it was "due" in the `H`-bounded sense. → D1, resolved (b): (v) is dropped, so the rule is chain state only.
- **F3 — The precedence is reversed against trigger 1.** `api/creation.rs` `creation_instant` (`replay_due() || fact_due_at_head(scan)`) and `api/proposer.rs` `create_own_block` (`replay_due` → `emit_replay` before `due_twin_fact`) put a due replay **before** a due fact block (DEC-532's short-circuit). Trigger 2 must let the fact go first. A single "SeedSource-like" obligation cannot carry both orders. → D1 (b) removes the difference (trigger 2 goes first too), so one kind carries both (D2 (b2)).
- **F4 — Where the obligation lives.** `TailObligation` (`None | ChainConfig | SeedSource | Utxo`, 1 B; `Option<TailObligation>` 1 B by niche) is written into `next_obligation` only by `api/schedule.rs` `settle_call` (from `creation.rs` `obligation_for_next_block` = `api/branch.rs` `obligation_after(head)`), read by `creation_gate_open`, `replay_due`, `grace.rs` `replay_due_at_awaited`, `proposer.rs` `evidence_run_tip`, `replay.rs` `emit_replay`. The validator sites compute the drop's obligation in place: `api/forward.rs` `judge_extension` (Ready head extension, switch replay via `apply_stored_child`, DEC-537's branch projection) and `api/acquisition.rs` `run_processing_pass`. Trigger 2 depends on the **position** (spacing, slot, run), not on the dropping block, so `classify_tail_drop` is the wrong place for it. DEC-538's `run_obligation` classifies run positions only — inside a run trigger 2 never holds, so it stays as built.
- **F5 — Chain length.** In `judge_extension` the switch replay's virtual tail starts at the physical tail and is not lowered by the backward walk, so `S_head − S_tail + 1` is short of `W` mid-replay; `dropped_by_extension` already uses `ancestor_at(head, s − W)`. Condition (i) must read "`s ≥ W`" (a dropped block exists), and the "no balance block in the window" case must use `W`, not the tail. → C1.
- **F6 — The spacing is RAM.** `BlockEntry` caches `parent_ref` and `payload_type()`; `api/mod.rs` `ancestor_at` walks `parent_ref`. The latest balance block within the last `expected + 1` positions needs at most `expected + 1` RAM steps and no read (DEC-519's "RAM scan, no read, no field"). In the FR3 pass (`marked[0] = tip … marked[count − 1] = anchor`, iterated anchor-first) a per-step walk costs `O(count · expected)`; a local "latest balance sequence" kept while the pass walks forward costs `O(1)` per step. → C2, C3.
- **F7 — Run and slot state at the sites.** Validator: `active_open_run` (the parent's run or `NO_OPEN_RUN`; `step.rs` `run_after`, undone by `switch.rs` `run_before`); in the window-anchored pass the run state is unknown below `a + H` (`run_unknown_below`), exact from `a + W ≥ a + H`. Slots: `evidence.rs` `is_clean_slot(sequence, h)` (`K = clean_slot_spacing(H)`); a balance block at a slot is already `SlotNotClean`. Creator: `creation_gate_open` requires `active_open_run == NO_OPEN_RUN`.
- **F8 — Arming as built.** `api/grace.rs` `settle_grace` arms on `count > 0 || replay_due_at_awaited() || fact_due_direct(scan)`. `replay_due_at_awaited`: direct case `next_obligation ∈ {ChainConfig, SeedSource}`; run case (DEC-540) the opener at `p` is a balance block, or block `p − W` is chain-config. A run opened by a **fact block** at a trigger-2 position (fact first, a fallback's deviation form) is not armed: the model reproduces the stall. → D3, withdrawn: under D1 (b) no fact block stands at a trigger-2 position, so the balance-opener test is exact.
- **F9 — Support as built (DEC-539).** `api/support.rs` `evaluate_support` step (4): `x` balance ⇔ `y = ancestor_at(head, p)` balance, else no support; a non-balance `x` also needs `extension_preserves`. Under D1 (a) a fact block and a balance block could both be valid at one trigger-2 position. → D4, withdrawn: under D1 (b) only a balance block is, so the biconditional is exact.
- **F10 — Pacing.** `api/pacing.rs` `pace_wait` / `is_held_child` pace only `PAYLOAD_TYPE_TRANSACTION`: a trigger-2 balance block is exempt by type (FR9, DEC-521). Nothing to build.
- **F11 — Tier 2.** `api/forward.rs` `tier2_check` binds only the ChainConfig kind (DEC-515). Trigger 2 needs `N_active`, `K_max` and condition (ii) from the branch's projection, like SeedSource: Tier 3 / switch replay only. → C4.
- **F12 — Test worlds.** `TEST_W = 16`, `TEST_H = 8` (`K = 4`, slots `≡ 3 mod 4`), W6 (`H = 3`, `K = 3`); every world but 9.3's cut worlds has `N_active ≤ K_max` (the 2015 B tier: 39 / 16 / 28 entries) — trigger 2 dormant. The cut worlds (`tests/balance.rs` `cut_world`, `cut_world_with`, `seed_run_world`, `off_chain_balance_world`, `cut_world_to_a_free_position`; 20 call sites, all in `balance.rs`) have `N_active = K_max + 1`, so `expected = ⌈16 / 2⌉ = 8`: after #16's balance replay, trigger 2 first holds at #26 (no other obligation, not a slot). The positions their tests use (#17–#22, by the fixtures' docs) stay below it — to be confirmed per scheme (C9). A trigger-2 world is a cut world driven past #25.
- **F13 — Defaults (cost).** `W` = 500, `H` = 50 (`K` = 25), `block_size_limit` 2015; expected spacing at the node profiles (1 000 / 258 / 211 nodes; `K_max` 39 / 16 / 28) = 20 / 30 / 63 blocks. The predicate walks at most that many RAM entries per evaluation.

**Divergences found (to fix or note at Task 0; none changes a rule):**
- epics.md Story 9.4's user-story line says "optional" (voided by its own note and DEC-519).
- PRD Provenance (2026-12-19 bullet) still says O-054 "stays open"; DEC-535 decided it (the 2026-12-20 bullet says so).
- PRD FR64 and epics.md (FR64 coverage line) count "bonus-pack-included transactions"; a balance block carries none.
- FR-index FR46 digest: "none while an obligation is due until Epic 9, DEC-448" — stale since 9.2 / 9.3.
- epics.md Epic 9 "What the source shows" lists 9.3 items as not built (a dated snapshot; leave, it is the 2026-12-16 record).
- Algorithm 16 omits the no-balance-block fallback and the `N_active` definition (the PRD is complete; Algorithm 16 is background).
- "Trigger 2" also names FR35's chain-switch reconciliation (a name clash in the PRD; the code says "spacing").

### Model increment (DEC-509; `moonblokz-model` `lifecycle.qnt`, branch `story-9-4-spacing-balance-smoothing`)

New constants, instantiated in every module (all off in the 48 earlier instances, whose 19 scenario tests re-run and pass unchanged):
- `SPACING`: trigger 2, judged at the parent `h` of `q = h.seq + 1`: no open run at `h`, no `OBLIG` due at `q`, `q` no clean slot, and more than `SPACING` positions between `h` and the latest balance block on `h`'s chain. A block carries `bal` (a normal block or a deviation made where trigger 2 holds — content abstracted). `OBLIG` replays are other kinds and do not reset the spacing.
- `QUIET_T2`: the mempool is empty wherever trigger 2 holds (the creation trigger: the top makes it at once, a lower rank once its schedule is armed).
- `T2_FIRST`: trigger 2 before a due fact block (DEC-519's rejected alternative).
- `PENALTY`: hold-free penalty fact blocks (DEC-503..505): a node outside a run holding both twins of `(c, s, P)` with `s ≥ q − H` makes one at `q` — normal form by the top, an ordinary deviation run otherwise; DEC-200's sibling re-proposes it. (Before this story the hold-free instances made no fact block: the penalty is content.)
- `ARM_OWED`: inside a run, the sibling's schedule is armed when the opener's position owed trigger 2, whatever the opener's kind (the rejected D1 (a) + D3 (a)); `false` = a balance opener only (DEC-540 as built, the ratified rule).
- Witnesses `noTrigger2`, `noFactBlock`.

| Instance | Test / property | Result |
|---|---|---|
| `lifecycleT2QuietUnarmed` (trigger 2 arming nothing) | `t2SilentTopStallsTest` | passes: at the quiet trigger-2 position 4 the silent top's balance block is made by no one; nothing happens until traffic |
| `lifecycleT2QuietArmed` | `t2ArmedFallbackTest` | passes: rank 1 makes it in deviation form, its run closes at 5, every honest head converges, the spacing restarts |
| `lifecycleT2Run` | `t2VoidInsideARunTest` | passes: inside a run opened at an ordinary position trigger 2 does not hold though the spacing is exceeded; it holds after the approval evidence, and the next top's block is the balance block |
| `lifecycleT2FactFirst` (`H = 6`, slots `K = H/2`, replays everywhere but 9 and 12) | `factFirstLandsThePenaltyTest` | passes: an honest deviation run (DEC-506's one-run budget) ends at the slot 8; at 9 trigger 2 holds, the top is silent, rank 1 holds both twins and makes the fact block at `9 ≤ s + H`; its run closes at 11 and the top makes the balance block at 12 |
| `lifecycleT2First` (same, `T2_FIRST`) | `t2FirstLosesThePenaltyTest` | passes: rank 1's balance block at 9 opens a second run; past its approval evidence at the slot 11 no node can make the fact block (its last position `s + H = 11` is gone) — the penalty is lost, as DEC-519 / DEC-506 argued |
| `lifecycleT2FactOpenerKind` (`ARM_OWED = false`, as built) | `factOpenerStallsTest`, `balanceOpenerArmsTheSiblingTest` | pass: a fact block opening a run at a quiet trigger-2 position, its proposer silent, arms nothing — no DEC-200 sibling, quiescent; the control with a balance opener arms by its kind (DEC-540) and converges |
| `lifecycleT2FactOpenerOwed` (`ARM_OWED = true`) | `factOpenerSiblingConvergesTest` | passes: the owed position arms the sibling, which re-proposes the fact block (DEC-505); its run closes at 9 and trigger 2 holds at 10 |
| `lifecycleT2QuietSlots` (one equivocator, `H = 5`, slots, replays at every fourth position, `SPACING = 2`, `QUIET_T2`, `PENALTY`, `ARM_OWED`) | `livenessNoHold`, random (`--max-steps 60 --max-samples 30000 --seed 0x9401 --backend=rust`) | holds (30 000 runs, 257 s); the witnesses `noTrigger2` and `noFactBlock` are reached within seconds |
| `lifecycleT2QuietSlotsKind` (the same, `ARM_OWED = false`) | same | **violated in 190 s** (≈ 22 000 runs): the fact-opener stall — the equivocator #5 proves its own twin as a fallback fact block at the quiet trigger-2 position 6 and falls silent with its package complete; every honest head sits in its run, no sibling is armed |
| `lifecycleT2QuietSlotsUnarmed` (the same, `ARM_DUE = false`; the control) | same | **violated in 192 s** (the control: a silent top at a quiet trigger-2 position) |
| `lifecycleT2NoHoldH5Replays` (the twin instance with trigger 2 and traffic: one equivocator, `H = 5`, replays with gaps, `SPACING = 1`, `PENALTY`) | same | holds (30 000 runs, 257 s) |
| `lifecycleT2H5L1` (`LAG = 1`, the hold-free `H = 5` twin setting) | same | holds (30 000 runs, 251 s) |

**After D1 (b): the ratified rule (`T2_FIRST`, `ARM_OWED = false`).** The creator puts trigger 2 before a due fact block; no fact block then stands at a trigger-2 position, so the balance-opener arming (DEC-540 as built) is the whole arming.

| Instance | Test / property | Result |
|---|---|---|
| `lifecycleT2FirstQuietSlots` (`lifecycleT2QuietSlots` with `T2_FIRST`, `ARM_OWED = false`) | `livenessNoHold`, random (same flags) | holds (30 000 runs, 260 s) |
| `lifecycleT2FirstNoHoldH5Replays` (the same change) | same | holds (30 000 runs, 252 s) |
| `lifecycleT2FirstH5L1` (the same change) | same | holds (30 000 runs, 254 s) |

The `FactOpener*` instances and `ARM_OWED` stay in the model as the record of why D1 (a) would have needed D3. `t2FirstLosesThePenaltyTest` is the residual D1 (b) accepts (D1 below).

What the model shows and does not: trigger 2's interplay with runs, slots, siblings, arming and the fact block's position is in its scope; block validity and the supporter's content check are not — `canSupport` checks no content, and every block an honest node makes at a trigger-2 position is, by construction, of the right kind.

## Acceptance Criteria

1. **The trigger-2 predicate (DEC-519; C1, C2, C5).**
   - One `#[inline(never)]` function, judged at a parent index for the sequence `s` after it, RAM only (no storage read, no field): true iff a block drops at `s` (`s ≥ W`, C1); the drop owes nothing (the classification is `None`); no run is open at the parent (the site's run state, F7); `s` is not a clean slot (`is_clean_slot`); and none of the `expected + 1` blocks from the parent down (by `parent_ref`, cached `payload_type()`) is a balance block, with `expected = ⌈W / ⌈N_active / K_max⌉⌉`, `N_active = max_known_node_id + 1` at the parent, `K_max = balance_k_max(block_size_limit)` from the held configuration (in the FR3 pass, the candidate's preloaded configuration, DEC-542's precedent).
   - `expected ≥ W` (that is `N_active ≤ K_max`) answers false without a walk (the walk would reach the dropped block's position; `S_head − S_tail + 1 = W` is never `> W`).
   - Tests (a cut world driven past #25, F12): it holds exactly at `blocks_since = expected + 1` and not at `expected` (strict `>`); dormant with `N_active ≤ K_max`; not at a clean slot (it holds at the slot's successor); not at a position inside a run (it holds after the approval evidence); not where a chain-config or seed-source replay is due; not below `W` on a genesis-anchored chain; a world whose window holds no balance block fires by `W > expected`.
2. **The obligation kind (D2 (b2), DEC-544).**
   - `TailObligation::SeedSource` is renamed `TailObligation::Balance` ("a balance block is owed"), its doc covering both triggers: the drop of a seed source (trigger 1, FR51) and the position (trigger 2). Every use is renamed — 39 lines in 13 files of `moonblokz-blockchain` (15 in production code), found by `grep -rn SeedSource`; no other repository names it in code. The 1 B layout is unchanged.
   - One wrapper returns the drop's classification, or `Balance` where that is `None` and AC1 holds. `obligation_for_next_block` (hence `settle_call`'s `next_obligation`) and every binding site (AC3) call it; `obligation_after(tip)` for DEC-538's run classification does not (trigger 2 never holds inside a run). The wrapper's doc states that `Balance` may come from the position, not only from the drop.
   - No consumer changes behaviour: `creation_gate_open`, `replay_due` (replay before a fact block), `replay.rs` `build_replay_into` (9.3's `build_balance_replay_into`), `grace.rs` `replay_due_at_awaited`, `proposer.rs` `evidence_run_tip` / `run_step`, `support.rs` treat trigger 2 as trigger 1 (the rename only). The site list comes from `grep -rn 'TailObligation::\|next_obligation\|obligation_after'`, not from the compiler (`matches!` is not exhaustiveness-checked); each is re-read and its doc updated where it says "seed source" for the obligation.
   - `run_obligated = Some(obligation != None)` at the binding sites (`forward.rs` `judge_extension`, `acquisition.rs` `run_processing_pass`) is read only by `evidence.rs`'s DEC-484 run-content rule, and only when a run is open at the parent — where trigger 2 never holds and the wrapper equals the drop classification; at a run's opener it is not read. DEC-484 is unchanged; the wrapper's doc says so.
   - Tests: `next_obligation` is `Balance` exactly where AC1 holds (and where trigger 1 does) and is recomputed when the head changes; `classify_tail_drop` returns `Balance` only for a seed-source drop.
3. **The presence rule, trigger-2 half (DEC-519, DEC-543).**
   - `tail_drop_binding`'s `Balance` row (the renamed `SeedSource` row: a balance block only) now also binds the position-derived obligation; every other kind — a fact block included — is `Invalid` (`TailDropUnpreserved`, C7). The `None` row stays (no balance block where nothing is owed). No new row.
   - Sites: the Ready head extension and the switch replay (`judge_extension` via `judge_head_extension` / `apply_stored_child`), DEC-537's branch projection (same function), and the FR3 pass in its exact zone — every step of a genesis-anchored segment, and from `a + W` in a window-anchored one (DEC-204's zone; below it trusted both ways, as the trigger-1 half is). Not Tier 2 (C4).
   - Tests: a transfer block and a valid fact block at a trigger-2 position are each refused in Ready (deleted, the head stays), on the switch replay and in the FR3 pass (FR5); the same fact block is admitted at `s + 1`; the canonical balance block is admitted at the trigger-2 position and credits `mined_amount + replay_block_reward`; a non-canonical balance block there fails `BalanceNotCanonical` (9.3's check runs unchanged); a window-anchored pass trusts both shapes below `a + W` and judges them at `a + W` (the probe at exactly `a + W`, 9.3 P12's lesson).
4. **The creator: a creation trigger, balance first (DEC-519, DEC-543, FR45).**
   - With `Balance` due from trigger 2 the as-built paths apply unchanged: `creation_instant` returns `now.max(earliest)` with an empty mempool (`replay_due`); `create_own_block` makes the canonical balance block by 9.3's builder before a due fact block (`replay_due` → `emit_replay` before `due_twin_fact`, DEC-532's order) — normal form for the top, deviation form with `open_approval` for a fallback (`creation_header`); the fact block follows at `s + 1`. A DEC-200 sibling of a balance opener copies it as built (9.3).
   - Tests: the top makes the balance block at once with an empty mempool (no traffic, no pacing hold — F10); with a due fact block the balance block goes first and the fact block follows at `s + 1`; a fallback makes the deviation-form balance block at its rank instant; at the FR53 ceiling nothing is made; with `N_active ≤ K_max` nothing changes against 9.3 (dormant).
5. **Grace arming (DEC-535, DEC-540).** No production change: the direct case arms on `next_obligation == Some(Balance)`, the run case on a balance opener — both now cover trigger 2. Tests mirroring the model: a silent top at a quiet trigger-2 position — rank 1 makes the balance block at its rank instant with an empty mempool (`t2ArmedFallbackTest`); a node whose schedule is unarmed inside a quiet balance-opener run at a trigger-2 position makes the sibling (`balanceOpenerArmsTheSiblingTest`); the nothing-owed control arms nothing.
6. **Support at a trigger-2 position (DEC-539).** No production change; the biconditional is exact for trigger 2 (only a balance block is valid there). Tests: `x` balance where `y` is the balance block at a trigger-2 position is supported; `x` transfer there is refused (the presence converse); `x` a fact block there is refused.
7. **The FR3 pass (C3, amended by dev-story decision DS1).** The pass calls the same predicate as Ready and the branch projection (`with_spacing` at the step's parent, on the state the pass has derived up to it) where the drop lies in the segment (`s ≥ a + W`); below it does not judge trigger 2. At most `expected + 1` RAM steps per judged step, no storage read. Test: a Ready node and a node running the FR3 pass over the same segment agree on every trigger-2 position (a genesis-anchored segment, and a window-anchored one judged from `a + W`).
8. **FR63.** A fixed event sequence that reaches the spacing threshold with no obligation pending is run twice from identical construction inputs: the same firing position, the same block bytes, the same `NextCall` sequence and heads.
9. **Fixture re-check (C9; DEC-393).** Every test world with `N_active > K_max` (the cut-world family, any reduced `block_size_limit` world, `bench_inputs.rs`) is re-checked per scheme against the new rule; a block now standing at a trigger-2 position with the wrong kind is an FR50-invalid fixture, fixed in the fixture, never in the code; each repaired test keeps its purpose (stated in its doc).
10. **Mutation run.** Backed up and restored by byte comparison with a fresh mtime; each mutant has a named killer: M1 the strict `>` (→ `>=`); M2 each ceiling in `expected` (→ floor); M3 the `expected ≥ W` shortcut; M4 the slot exclusion; M5 the run exclusion; M6 the replay-due exclusion (trigger 2 over a due SeedSource); M7 `s ≥ W`; M8 the wrapper's `None` → `Balance` step (dropped); M9 the wrapper at a binding site (the drop classification only); M10 the wrapper in `obligation_for_next_block` (the drop classification only); ~~M11 the pass's local reset (C3)~~ (withdrawn with C3, dev-story decision DS1).
11. **Gates, footprint and the bench.**
    - The DEC-255 matrix per scheme for blockchain (`cargo test --lib`, clippy `-D warnings`, `bench_inputs`), node-runtime (tests, `thumbv6m` build, `cargo fmt --check`); Miri `init_` for blockchain; gates logged with exit codes in `story-9-4-review.gates.log`.
    - `footprint.py` per scheme against same-path `main`: the predicate's frame and whether it lies on the deepest task-poll path; static RAM unchanged (D2 adds no byte).
    - **Bench (E9-10):** the predicate's cost on 12.5's bench binary — one `settle_call` with trigger 2 evaluated at the default spacing (20 / 30 / 63 RAM steps), and the FR3 pass's per-step cost (the shared predicate, DS1) — on the RP2040 (the Project Lead's board, the 12.5 procedure, `tools/bench/bench.py` + `analyze.py`); figures in the Completion Notes and the register's DEC-519 status cell. If the board is not available at dev-story, the run is a deferred-work item owned by the next bench run, named in the story (not ticked).
12. **Housekeeping (no behaviour change):** the forward references F1 lists, each updated to the built state; the `SeedSource` → `Balance` rename (AC2) with every doc that says "seed source" for the obligation; the `binding_covers_every_row` table renamed (no new row).
13. **KB completion.**
    - Operating-model rows under **KB scope** written `built (9.4)`; the remaining work keeps its owner (9.5 carry-forward).
    - Register status cells: DEC-519 (trigger 2 built; condition (v) and "fact first" reversed by DEC-543), DEC-535 (trigger 2 arms as `Balance`), DEC-517 (trigger 2's set), DEC-506 (the trigger-2 fallback run in its two-run residual), DEC-488, DEC-265 (the `· 9.4` tail), plus DEC-543 / DEC-544's rows.
    - PRD FR50 (trigger 2's (v) dropped, balance first), FR71 (a due fact block waits behind a trigger-2 position), FR45 / FR47, the Provenance bullet; the FR index; Task 0's divergence fixes.
    - `operating-model-built-check.py` and `terminology-check.py` report 0 findings.

## Decisions

Both were checked against system-constraints §0.1 (DEC-139): neither adds stored state; D2 keeps the obligation byte. Ratified constraints they build on: DEC-519 (mandatory, creation trigger), DEC-535 (a due obligation arms, directly and in a run), DEC-540 (the balance opener's kind), DEC-539 (the support biconditional), DEC-515 (Tier 2 is ChainConfig only), DEC-532 (a due replay before the twin scan).

**D1 — Trigger 2 and a due twin fact block (DEC-519 (v); FR50, FR71; F2).** **RATIFIED (b)** — Project Lead, 2026-12-21 → DEC-543. First ratified (a) the same day; re-ruled to (b) by the Project Lead: it is not good practice to make a block mandatory and then admit something else in its place.
- **(a) A trigger-2 position admits a balance block or a type-5 fact block;** the creator keeps DEC-519's fact first.
- **(b) Only the balance block is valid at a trigger-2 position; a due fact block waits.** Condition (v) is dropped from trigger 2 for the creator and the validator alike, and DEC-519's "fact first" is reversed: the creator makes the balance block, the fact block follows at `s + 1`.
- **(c) Admit any kind where a fact block could be due:** no validator can tell, so trigger 2 would be optional — DEC-519's rejected form.
- **Ratified: (b).**
  - **One meaning of "mandatory":** where trigger 2 holds exactly one kind is valid, for every validator alike. Under (a) the creator's rule (fact first, with (v)) and the validator's rule (balance or fact) differed, and a fact block took the place of a mandatory block.
  - **Exact for the validator:** (i)–(iv) and the spacing are chain state at `s − 1`; (v) was the only local-knowledge condition (F2), and it is gone.
  - **Simpler on both sides:** trigger 2 behaves as trigger 1 against a fact block (DEC-532's replay-first order), so D2 needs no separate kind and D3 / D4 have nothing to decide.
  - **Accepted cost (the model's `t2FirstLosesThePenaltyTest`):** the FR72 penalty is lost when two runs stand back to back between the equivocation and `s + H` — one honest deviation run already open (DEC-506's one-run budget) and, right after it, a trigger-2 position whose top is silent, so a fallback's deviation-form balance block opens a second run. A trigger-2 run alone does not lose it: the fact block lands at the next position after the run, with a silent top too. DEC-506 already accepts "two consecutive full runs" as a residual; the trigger-2 fallback run joins that class (its status cell says so). Trigger-2 positions are predictable from the public spacing, but the case also needs a silent top at both positions, which the vote order picks.
  - **Model:** the `T2_FIRST` random instances hold over 30 000 runs each (Model increment, after D1 (b)).
- **Rejected:** **(a):** a substitute for a mandatory block — two rules for one position, the creator's and the validator's; it also needed D3 (a fact-block opener's arming) and left DEC-539 inexact (D4). **(c):** an optional trigger 2.

**D2 — How trigger 2 enters the obligation machinery (F3, F4).** **RATIFIED (b2)** — Project Lead, 2026-12-21 → DEC-544.
- **(a) A new kind `TailObligation::Spacing`,** each consumer deciding it explicitly.
- **(b) The existing balance kind,** returned by a wrapper where the drop owes nothing and trigger 2 holds; (b1) keeping the name `SeedSource`, (b2) renaming it `Balance`.
- **(c) A separate predicate beside `next_obligation`,** evaluated by each consumer when it needs it.
- **Ratified: (b2).**
  - **After D1 (b) the two triggers differ only in where they are computed** (the drop vs the position). The gate, the order against a fact block, the binding (a balance block only), the builder, the reward, the pacing exemption, the arming (DEC-535 / DEC-540) and the support rule (DEC-539) are the same; a separate kind would be a duplicated arm at every consumer.
  - **The name is part of the reasoning:** `SeedSource` would mislead once it also means trigger 2; `Balance` says what is owed.
  - **Carriers first:** `next_obligation` is the per-head carrier computed once per head change (8.4, `settle_call`; DEC-448); nothing is added.
  - **DEC-538 and DEC-484 untouched:** `run_obligation` classifies run positions, where trigger 2 never holds; `run_obligated` is read only inside a run (AC2).
  - **Telemetry:** FR64's trigger reason, when built, is derived (the drop classification `None` with `Balance` owed = trigger 2).
- **Rejected:** **(a):** a duplicated arm with no behavioural difference. **(b1):** a misleading name. **(c):** the walk at every consumer per root (gate, instant, arming), against DEC-532's "compute once, hand on", or a cache — duplicated state.

**D3 — Arming inside a run whose opener is a fact block at a trigger-2 position.** **WITHDRAWN** (Project Lead, 2026-12-21): moot under D1 (b) — no fact block stands at a trigger-2 position, so DEC-540's balance-opener test is exact. A quiet fact-block run at an ordinary position waits for traffic as built (unchanged; not this story's scope).

**D4 — Support where a fact block and a balance block meet at a trigger-2 position.** **WITHDRAWN** (Project Lead, 2026-12-21): moot under D1 (b) — only a balance block is valid there, so DEC-539's biconditional is exact.

**Choices this story makes that no decision names** (stated for the Project Lead's review; each follows from a ratified rule):
- C1 — Condition (i) is "`s ≥ W`" (a dropped block exists), and an empty window counts as `blocks_since = W`, never `S_head − S_tail + 1` (the switch replay's virtual tail, F5).
- C2 — The spacing walk stops after `expected + 1` entries or at the first balance block, whichever is first; `expected ≥ W` skips it (dormant).
- C3 — ~~The FR3 pass tracks the latest balance sequence as a local (no field), so the pass stays `O(count)` in RAM steps.~~ Replaced by dev-story decision DS1: the pass calls the shared predicate (one implementation; at most `expected + 1` RAM steps per judged step).
- C4 — Trigger 2 is judged at Tier 3 / the switch replay only, like SeedSource (DEC-515).
- C5 — `K_max` and `N_active` come from the parent's state and the held (or, in the pass, preloaded) configuration — the same sources as 9.3's canonical check.
- C6 — The trigger-2 block is 9.3's canonical balance block, byte for byte the builder's output; nothing new in chain-types.
- C7 — A wrong kind at a trigger-2 position reuses `TailDropUnpreserved` (the binding's reason); no new `ValidationReason`.
- C8 — `replay_due` keeps its meaning (a replay that goes before a fact block) and now covers trigger 2 through `Balance`.
- C9 — The fixture re-check (AC9) is a per-scheme run of the cut-world family with the rule on; no world is widened to make trigger 2 fire except the new tests' own cut world past #25.

## Tasks / Subtasks

- [x] **Task 0 — KB PR, after ratification** (`moonblokz-info`, branch `story-9-4-spacing-balance-smoothing`, draft PR against `main`) (AC: 13)
  - [x] Re-verify the free numbers (DEC-543.., O-057).
  - [x] Register rows DEC-543 (D1 (b), with its re-ruling from (a) recorded) and DEC-544 (D2 (b2)); amendment cells: DEC-519 (condition (v) and "fact first" reversed), DEC-506 (the trigger-2 fallback run in the two-run residual), DEC-535 / DEC-540 (trigger 2 arms as `Balance`). No O-057.
  - [x] PRD: FR50 trigger 2 ((v) dropped, balance first), FR71 (a due fact block waits behind a trigger-2 position), FR45 / FR47 if wording changes, a Provenance bullet; the FR index.
  - [x] Divergence fixes (Context): Provenance O-054 wording, FR64's transaction count, FR46 digest; epics.md 9.4 "optional".
  - [x] Operating model: the rows under **KB scope** whose rule text D1 / D2 change, and the two rows naming `SeedSource` (block creation, grace period); `operating-model-built-check.py` 0; `terminology-check.py` 0.
- [ ] **Task 1 — Model PR** (`moonblokz-model`): the README paragraph already records the constants, instances and results, D1 (b)'s `T2_FIRST` runs included; mark the draft PR ready; merge (Project Lead); record in the Change Log.
- [x] **Task 2 — The predicate, the rename and the wrapper** (AC: 1, 2): the trigger-2 function; `SeedSource` → `Balance` everywhere; the wrapper; every site re-read.
- [x] **Task 3 — The wrapper at the binding sites** (AC: 3).
- [x] **Task 4 — The creator through `obligation_for_next_block`** (AC: 4).
- [x] **Task 5 — Arming and support tests** (AC: 5, 6): no production change.
- [x] **Task 6 — The FR3 pass** (AC: 7).
- [x] **Task 7 — Fixture re-check** (AC: 9): per scheme, the cut-world family and any `N_active > K_max` world; repairs with purpose-preserving docs.
- [x] **Task 8 — FR63 and the test ledger** (AC: 8).
- [x] **Task 9 — Housekeeping** (AC: 12).
- [x] **Task 10 — Mutation run** (AC: 10).
- [ ] **Task 11 — Gates, footprint, bench** (AC: 11). Gates and footprint done; the RP2040 bench not run (no board in this session) → deferred-work, owned by the next bench run (not ticked, per AC11).
- [x] **Task 12 — Completion** (AC: 13): the test ledger (DEC-402); KB completion rows; deferred-work (the bench item if not run); draft PRs against `main`, never stacked; story → review.

### Review Findings

Code review 2026-12-21 (blockchain `4c17784`, KB `02ff065`, model PR #9; Blind Hunter, Edge Case Hunter, Acceptance Auditor). 1 decision-needed, 16 patch, 2 defer, 7 dismissed.

- [x] [Review][Decision] RD1 — RATIFIED (a) by the Project Lead 2026-12-21: an unjudged drop is trusted both ways, as below `a + W` (DEC-330 / DEC-340 applied to trigger 2; no union rule; Ready unaffected — only the window-anchored pass declines) → patch P17, DEC-545. Rejected: (b) the union of the two obligations (stricter than the ratified trust, new rule); (c) as built (refuses a valid carry-forward); (d) no spacing on `None` (refuses a valid trigger-2 balance block). — A declined UTXO drop becomes trigger 2 in a window-anchored pass — `window.rs` `tail_judgement` maps a `Utxo` class whose custodian-fee read declined (chain-info program, `served = false`) to `None` ("not judged", DEC-330 / DEC-340); `acquisition.rs` then applies `with_spacing`, so where trigger 2 holds the pass demands a balance block, while a Ready node (served) owes `Utxo` there when the fee is above: a valid carry-forward would be refused (`TailDropUnpreserved`, FR5 deletes). Reachable once 9.5 builds carry-forwards.
- [x] [Review][Patch] P1 PRD FR45 and its FR-index row still put the fact block before a trigger-2 balance block (DEC-543) [moonblokz-blockchain-prd.md:317, -prd-fr-index.md:78]
- [x] [Review][Patch] P2 AC6: support at a trigger-2 position with `x ≠ y` (active balance deviation `y`, sibling balance `x` supported, sibling transfer `x` refused by support) [src/api/tests/spacing.rs]
- [x] [Review][Patch] P3 AC3: the fact block on the switch replay [src/api/tests/spacing.rs]
- [x] [Review][Patch] P4 AC7: assert the trigger-2 position lies in the genesis-anchored pass's `#0..=#31` [src/api/tests/spacing.rs]
- [x] [Review][Patch] P5 AC7: `pass_agrees` comment says the transfer is at `a + W` (it is at the segment top); assert the refusal by the head, not only the absence [src/api/tests/spacing.rs]
- [x] [Review][Patch] P6 AC1: the run exclusion with a real run (trigger 2 false inside, holds after the approval evidence), not only the forced field [src/api/tests/spacing.rs]
- [x] [Review][Patch] P7 AC11: record `spacing_due`'s frame and explain the `bls-min-sig` node peak +8 B [story Completion Notes, story-9-4-footprint/]
- [x] [Review][Patch] P8 Completion Notes: AC4's dormant evidence (the cut worlds are not dormant); AC1's shape split across `spacing_due` / `with_spacing` recorded [story]
- [x] [Review][Patch] P9 AC1 / AC2: the drive's `fired >= 1` cannot fail; assert the position at `blocks_since = expected` owes nothing and that a drop never classifies `Balance` at a pure trigger-2 position [src/api/tests/spacing.rs]
- [x] [Review][Patch] P10 AC8: compare a `NextCall` sequence (balance block, then the fact block), not one call [src/api/tests/spacing.rs]
- [x] [Review][Patch] P11 KB / model text: `T2_FIRST` called the rejected order (lifecycle.qnt comments, README); PRD FR46 body's "until the Epic 9 generator exists"; operating model §7.9 step 4 and its residual (DEC-543's trigger-2 fallback run); DEC-535 stray space; DEC-513 names `SeedSource` [moonblokz-model, moonblokz-info]
- [x] [Review][Patch] P12 Code docs: `spacing_due` "`expected + 1 < W`" (it is `≤ W`); `node_info.rs` `is_seed_source` called "the `Balance` test"; `tests/window.rs` doc claims trigger 2 covers a node above the watermark [src/api/balance.rs, src/node_info.rs, src/api/tests/window.rs]
- [x] [Review][Patch] P13 Ready refusals assert deletion only; assert the reason (`TailDropUnpreserved` by `step_reason`) and the twin's admission [src/api/tests/spacing.rs]
- [x] [Review][Patch] P14 AC4 "at once": assert the creation instant equals the head's accept instant [src/api/tests/spacing.rs]
- [x] [Review][Patch] P15 `spacing_world`: assert `2 · K_max + 1 ≤ MAX_NODES` and `s < 40` (the twin amounts `40..104`); the twin doc vs its `expect` [src/api/tests/spacing.rs]
- [x] [Review][Patch] P16 AC1 oracle: compute the clean slot independently (`s mod 4 = 3` under `TEST_H`), not by the production `is_clean_slot`; the doc's "every expected spacing" overclaim and the forced watermarks beyond `MAX_NODES` stated [src/api/tests/spacing.rs]
- [x] [Review][Patch] P17 RD1: `tail_judgement` reports an unjudged (declined) drop; the FR3 pass then skips the binding and `with_spacing` at that step; test (carry-forward and trigger-2 balance block both admitted there), mutant on the flag; register DEC-545 [src/api/window.rs, src/api/acquisition.rs, moonblokz-info]
- [x] [Review][Follow-up] F1 (Project Lead's question after the review, "is `tail_obligation`'s 'not judged = owes nothing' right?"; done 2026-12-21, blockchain `1bf5bb1`) — the wrapper loses its `served` flag (every production caller passed `true`; only a test passed `false`) and maps an unjudged drop to `Err(TailUnreadable)`, the reading the Ready extension (`forward.rs`, `Extension::Local`) already has, instead of `TailObligation::None`. Unreachable, proven: the host declines an unregistered chain-info identifier or a wrong argument count before the source (`moonblokz-configuration` `ActiveConfig::call`), so a served read falls back to the default and the drop is judged (probe and test `a_served_custodian_fee_read_does_not_decline`). Were it reached, 'owes nothing' would have let the creator make a block every Ready peer holds Stored. Rejected: keep and document (three readings of one state); an `Option` to each caller (the same decision three times, unreachable). No KB change: DEC-545 already states every other caller serves. [src/api/window.rs, branch.rs, support.rs, replay.rs, tests]
- [x] [Review][Defer] W1 The model's spacing is not reset by a trigger-1 balance replay (`OBLIG` replays are other kinds) [moonblokz-model lifecycle.qnt] — deferred, model abstraction (code tests cover trigger-1 precedence and the reset)
- [x] [Review][Defer] W2 The model's sibling re-derives `bal` at `p` instead of copying `d.bal` (agrees while honest openers only) [moonblokz-model lifecycle.qnt] — deferred, model abstraction

Dismissed (7): the pass's run state is per step (`derive_block` `run_after`, the pass reset); a missing configuration at a site that already holds `W` is unreachable; Ready implies a configuration; `set_grace_admits` is thread-local in `roomy`'s thread; `s as u32` (Tier 1 refuses `u32::MAX`); KB commit hashes survive merge commits; "dead fixtures" (clippy `-D warnings` passes).

## Dev Notes

### Code map (production, `moonblokz-blockchain` @ `9987aa9`; cite by file and function, DEC-266)

- **`snake_chain.rs`**: `TailObligation`, `classify_tail_drop` (unchanged: trigger 2 is not a drop kind), `tail_drop_binding` (the `Balance` row, renamed), `is_replay_bearing` (unchanged).
- **`api/branch.rs`**: `obligation_after(tip)` (drop classification; DEC-538's run classification keeps it), `branch_projection` (DEC-537; its `judge_extension` call gets the binding through the wrapper).
- **`api/creation.rs`**: `obligation_for_next_block` (calls the wrapper), `creation_gate_open`, `replay_due`, `creation_instant`, `creation_header`, `fill_bound`.
- **`api/schedule.rs`**: `settle_call` (writes `next_obligation` when the head changes).
- **`api/forward.rs`**: `judge_extension` (the binding before `derive_block`; `full` / `Ok(None)` below `W`), `judge_head_extension`, `apply_stored_child`, `dropped_by_extension`, `tier2_check` (unchanged, C4).
- **`api/acquisition.rs`**: `run_processing_pass` (exact zone, `run_unknown_below`; the shared predicate per step, DS1).
- **`api/proposer.rs`**: `create_own_block` (replay → fact order, unchanged), `run_step` / `evidence_run_tip` (rename only), `post_deviation_header`.
- **`api/replay.rs`**: `emit_replay`, `build_replay_into` (`Balance` → `build_balance_replay_into`, rename only).
- **`api/balance.rs`**: `balance_k_max`, `next_canonical`, `build_balance_replay_into`, `balance_is_canonical` (all unchanged).
- **`api/grace.rs`**: `settle_grace`, `replay_due_at_awaited` (rename only; trigger 2 arms as `Balance`), `grace_position`, `fact_due_direct`.
- **`api/support.rs`**: `evaluate_support` (unchanged, AC6), `extension_preserves`.
- **`twin.rs`**: `due_twin_fact`; **`fact.rs`**: `judge_twin_fact` (D1's admitted fact block is judged here, unchanged).
- **`evidence.rs`**: `is_clean_slot`, `slot_rule`, `check_run_rules`.
- **`api/mod.rs`**: `ancestor_at`, `active_chain_length`, `active_open_run`.

### Test map (`src/api/tests/`)

- **New:** a trigger-2 world — the cut world (`balance.rs`) driven by its tops past #25 with transfers; the predicate's boundary tests (AC1) on it; binding, creator, arming and support tests (AC3–AC6); the pass agreement test (AC7); FR63 (AC8).
- **Keep green / re-check:** `balance.rs` (the cut-world family, F12), `snake_chain.rs` `binding_covers_every_row` (the new row), `replay.rs` (the replay-before-fact order for trigger 1 stays), `grace.rs` / 9.3's AC9 tests, `support.rs` (DEC-539 tests), `bench_inputs.rs`.
- **Traps:** `reference_moonblokz_blockchain_test_fixture_traps` (TEST_W slots every 4th position; Tier 1 registration / complex exclusion; byte-full mempool at 15 under `bls-min-pk`); `K_max` in the cut world is 1–3 by scheme, so a world's shape differs per scheme — assert the scheme-independent facts (the firing position follows `expected = 8` for every scheme, since `⌈N_active / K_max⌉ = 2`). Three-`LongStorage`-node bodies run on a 64 MB thread (`roomy`).

### KB scope (operating-model rows naming 9.4 / trigger 2; update on completion)

- **§3** "Tick — block creation" (trigger 2 9.4), "Tick — grace period" (trigger 2 9.4).
- **I-11** (trigger 2 9.4), **I-33** (the trigger-2 presence rule 9.4), **I-54** (the `K` spacing row's `· 9.4` tail).
- **§7.4** steps 3 and 5 ("not built (9.4)").
- **§7.5** the trigger line, steps 2 and 3.

### Previous story intelligence (9.3)

- 9.3's builder, gate lift, canonical check and arming are reused unchanged; only the predicate, the kind and the fact-first order are new.
- 9.3 P12: probe a zone boundary at exactly `a + W`, and give the boundary its own mutant.
- 9.3's gate runs found scheme-dependent test shapes twice (`K_max` 1–3 in the cut world; a value tie under `bls-min-pk`): run every new test under all three schemes before the gate log.
- 9.3 review P1: a stored tip index can be refilled; trigger 2 stores nothing, so there is nothing to invalidate — keep it that way.
- Footprint: compare against same-path `main`; never edit a path-dep crate while measuring.

### Git intelligence

- **blockchain:** `9987aa9` (merge #69, Story 9.3), `bf26e9e` (`MissingSeedKey`), `a049847` / `3693588` (9.3 review patches).
- **info:** `148a41d` (merge #131, 9.3 completion). **model:** `aec5b18` (merge #8, E9-3).

### Flow

- No worktree. In each repo, branch `story-9-4-spacing-balance-smoothing` off `main`, in the repo's own directory. Draft PRs against `main`, never stacked.
- Gate logs record exit codes. Mutation runs: back up, restore by `cmp`, fresh mtime. Footprint in the same path.

### References

- **Decision register:** DEC-519, DEC-535, DEC-539, DEC-540, DEC-517, DEC-506, DEC-503..505, DEC-281, DEC-306, DEC-515, DEC-532, DEC-537, DEC-538, DEC-514, DEC-204, DEC-542, DEC-392, DEC-393, DEC-511, DEC-509; O-054.
- **PRD:** FR50 (trigger 2, the presence rule, the bonus pack), FR45, FR46, FR47, FR9, FR12 (4), FR27, FR48 (clean slots), FR71, FR72.
- **Algorithm:** Algorithm 16 (background; the PRD wins).
- **epics.md:** Story 9.4 with its notes; the Epic 9 E9 table (E9-10) and the DEC-509 marking.
- **`moonblokz-model`:** `lifecycle.qnt` (branch above).

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (claude-opus-5-5)

### Debug Log References

### Completion Notes List

- Ultimate context engine analysis completed - comprehensive developer guide created (create-story, 2026-12-21).
- **Built (blockchain `38f765b`, branch `story-9-4-spacing-balance-smoothing`).** `TailObligation::SeedSource` → `Balance` (39 lines, 13 files; D2 (b2), DEC-544). `api/balance.rs` `spacing_due` (AC1: `#[inline(never)]`, RAM only, `s ≥ W`, no open run, not a clean slot, `expected + 1` cached entries walked by `parent_ref`, dormant without a walk at `expected ≥ W`; a `K_max == 0` guard for check 20, DEC-511) and `with_spacing` (AC2: the drop's classification, else `Balance` where trigger 2 holds). Called by `creation.rs` `obligation_for_next_block`, `forward.rs` `judge_extension` (Ready head extension, switch replay, DEC-537's projection) and `acquisition.rs` `run_processing_pass` (the dropped branch, `s ≥ a + W`); not by `obligation_after` (DEC-538). No consumer changed (AC3–AC6): the gate, `replay_due`, the builder, the arming and the support rule treat trigger 2 as trigger 1.
- **Deviation from C3 / AC7 — RATIFIED by the Project Lead as dev-story decision DS1 (2026-12-21).** The FR3 pass does not keep a local "latest balance sequence"; it calls the same `with_spacing` per step. Reason: one predicate for Ready, the projection and the pass (no mirrored logic, feedback rule); the walk is exact there because the pass's derived state is the step's and the walk stays inside the segment (`s ≥ a + W`, `expected + 1 ≤ W`). Cost: at most `expected + 1` RAM steps per judged step instead of `O(1)` (bench item in deferred-work). Mutant M11 (the local's reset) is therefore N/A.
- **Tests (`api/tests/spacing.rs`, 12; all three schemes).** The spacing world: node #0 under 9.3's cut limit registers `2 · K_max` nodes at free positions (past `W` too), so `N_active = 2 · K_max + 1` and `expected = 6` under every scheme (`K_max` 6 / 2 / 6 for schnorr / `bls-min-sig` / `bls-min-pk`; the cut-world doc's "1 to 3" was stale, fixed); driven by the tops (`top_extension`, the production builder) until trigger 2 alone is due. AC1: an oracle sweep over every held position for every watermark `0..=16 · K_max` (strict `>`, both ceilings, slot, `s ≥ W`), a run, and the dormant case on a one-node chain at #15 (a walk would pass #0). AC2: the drive to #64 checks `next_obligation` at every head (drop, else trigger 2) and that the top's block is a balance block exactly where owed. AC3: transfer and valid fact block refused at `s` (Ready: deleted, head stays; locked pass `TailDropUnpreserved`); canonical block admitted with `mined_amount + replay_block_reward`; the fact block admitted at `s + 1`; the switch replay; a short listing `BalanceNotCanonical`. AC4: the top makes the canonical block at its creation instant with an empty mempool, also holding a due twin (balance first, fact at `s + 1`). AC5: silent top → rank 1's deviation form; unarmed node in a balance-opener run makes the sibling. AC6: balance deviation supported; transfer deviation and fact block refused. AC7: locked genesis-anchored pass to #31; window-anchored joiner with `s = a + W` exactly adopts; transfer at the segment top refused. AC8: FR63 twice-run creation (bytes, `NextCall`, head).
- **AC3 residual — accepted as covered by construction (dev-story decision DS2, 2026-12-21).** The wrong kind at exactly `a + W` (and trusted below it) is not built as a test: no valid node extends a transfer at a trigger-2 position (DEC-393: no seam for an invalid fixture). The zone boundary is 9.3's (pinned for trigger 1); the wrapper sits in that branch (M9b killed). The predicate is not called below `a + W`, so the trust there is structural (DEC-511 enumeration); the deferred-work item is closed.
- **AC4 / AC5 notes (corrected in code review, P8).** The dormant case (`N_active ≤ K_max`: trigger 2 never holds, no walk) is evidenced by `a_dormant_spacing_walks_no_block` (a one-node chain at #15) and by the rest of the suite passing unchanged — one fixture excepted, repaired under DEC-393 because trigger 2 did hold there. 9.3's cut worlds are **not** dormant (`N_active = K_max + 1`, so `expected = 8 < W`); trigger 2 is never due alone there under schnorr / `bls-min-pk`, so they stay green unchanged. The FR53-ceiling case runs on the as-built path; the nothing-owed arming control is 9.3's.
- **AC1's shape (P8).** AC1 states one predicate that includes "the drop owes nothing"; it is built as two functions: `spacing_due` (the position: `s ≥ W`, no open run, not a clean slot, the walk) and `with_spacing` (applies it only where the drop's classification is `None`, and lets every other classification through). The behaviour is AC1's; the split keeps the drop's classification computed once by each caller (DEC-532), and lets an unjudged drop skip both (DEC-545).
- **Fixture repair (AC9, DEC-393).** `chain_config.rs` `fr9_size_limit_is_reevaluated_at_the_durable_lock`: its 10-entry balance block under the small limit made `N_active > K_max = 1`, so trigger 2 owed a balance block from #103 and the pass refused before the lock. Node #0 alone now (one-entry balance block at #100, the oversized complex transaction at #102), as `utxo.rs` `fr9_lock_time_size_rollback_leaves_no_available_utxo_bit`; the purpose (FR9 re-evaluation at the lock) is kept. No other fixture changed under any scheme.
- **Mutation (AC10, `story-9-4-mutation.log`, `38f765b`, full suite per mutant):** M1–M10 (M2 as M2a outer and M2b inner, M9 as M9a forward and M9b pass) 12 / 12 killed, each with named killers; M11 N/A (C3 deviation). A first run exposed a masked boundary (M1, M2a survived: the spacing world's threshold falls on a clean slot) — the oracle sweep was added; and a drive loop that did not check admission hung under M9a / M10 — fixed.
- **Gates (AC11, `story-9-4-review.gates.log`):** at `4c17784` every command exit 0 — fmt; per scheme clippy `-D warnings`, 1003 passed / 1 ignored, `bench_inputs` 1 passed; node-runtime 9 passed, clippy, thumbv6m release build ×3; Miri `init_` 6 passed. The first run at `38f765b` failed clippy (101 ×3) on `int_plus_one` in the test oracle; fixed in `4c17784`, full re-run logged.
- **Footprint (AC11, `story-9-4-footprint/`, `footprint.py --scheme S`, blockchain `main` `9987aa9` against `4c17784` in the same path):** node flash +560 / +504 / +552 B (schnorr / `bls-min-sig` / `bls-min-pk`); static RAM, chain pool, task poll frame and `max_nodes_fit` unchanged (D2 adds no byte); node peak unchanged / +8 / unchanged B (29 688 / 47 408 / 58 088 B); the probe's `receive_block`, `on_tick`, `initialize_from_storage` +8 B each — `spacing_due` is `#[inline(never)]` and not on the node's deepest path.
- **Stack frame (code review P7, `story-9-4-footprint/review/frame-*.txt`, node ELF prologues per the memory method):** `spacing_due` is 96 B (`push {r4–r7, lr}` 20 B + `sub sp, #76`) under schnorr and `bls-min-sig`; `with_spacing` 8 B (`push {r7, lr}`). Neither is on a deepest path — 96 B would show there — so the +8 B on the probe roots and on the `bls-min-sig` node peak (47 400 → 47 408 B) is a caller-side frame, the size of `with_spacing`'s, not the walk.
- **Code review (2026-12-21): RD1 ratified (a) → DEC-545, P1–P17 applied** (blockchain `655483f`, clippy `1df3236`; KB `c48376c`; model `b065c4a`). P17: `window.rs` `tail_judgement` returns `None` for an unjudged drop (a `Utxo` class whose fee read declined); `acquisition.rs` `run_processing_pass` then skips the binding and `with_spacing` at that step; every other caller serves, so it unwraps `Some` (`forward.rs`) or maps `None` to "owes nothing" as before (`tail_obligation`). Tests: 15 in `spacing.rs` (new: the unjudged drop with a chain-info custodian fee — Ready refuses the trigger-2 balance block where the carry-forward is owed, the window-anchored pass trusts the carry-forward and the balance block; a real approval run; `x ≠ y` support). Mutation re-run (full suite per mutant, schnorr): 14 / 14 killed incl. M12 / M12b on the P17 flag. Gates at `1df3236`: every command exit 0, 1006 passed / 1 ignored per scheme (a first run at `655483f` hit one clippy lint, interrupted, fixed). Footprint `main` `9987aa9` vs `1df3236` (`story-9-4-footprint/review/`): node flash +608 / +528 / +572 B (P17 +48 / +24 / +20 B over dev-story); static RAM, pool, poll frame, `max_nodes_fit` unchanged; node peak ±0 / +8 / ±0 B; `bls-min-sig` budget margin 20 886 → 20 876 B. KB checks 0.
- **PRs (draft, against `main`):** blockchain #70, KB #132, model #9.
- **KB.** Algorithm docs (`moonblokz-blockchain-algorythm.md`, `-algorithm-summary.md`) still listed "no twin fact block due" — fixed for DEC-543 (`50d883f`). Completion rows on the same PR #132 (`02ff065`; one PR avoids a second branch off `main` editing the same rows): operating model §3 creation / grace, I-11, I-33 and I-54 (now built), §7.4 step 5, §7.5 steps 2–3; register DEC-265, -488, -506, -517, -519, -535, -540, -543, -544. Both KB checks 0.

- **Post-review follow-up F1 (2026-12-21, blockchain `1bf5bb1`).** `tail_obligation` always served; an unjudged drop there is `Err(TailUnreadable)` (was "owes nothing", reachable only from a test). New test `a_served_custodian_fee_read_does_not_decline` (an unregistered identifier and a wrong argument count both fall back and judge). Mutants (schnorr, full suite): M12, M12b re-killed; M13 (the host's arity check removed, path-dep `moonblokz-configuration`) killed by the new test; `ok_or` itself unreachable, not mutated. Gates at `1bf5bb1`: every command exit 0, 1007 passed / 1 ignored per scheme, node-runtime 9 + thumbv6m ×3, Miri 6. Footprint: node flash −8 B per scheme vs `1df3236` (vs `main`: +600 / +520 / +564 B); RAM, peak, stacks unchanged (`production-after-1df3236-*.txt` keeps the review measurement).

### File List

- `moonblokz-blockchain` (branch `story-9-4-spacing-balance-smoothing`, `38f765b`, `4c17784`, review `655483f`, `1df3236`, follow-up `1bf5bb1`; the follow-up adds `src/api/branch.rs`): `src/api/balance.rs` (`spacing_due`, `with_spacing`), `src/api/creation.rs`, `src/api/forward.rs`, `src/api/acquisition.rs`, `src/snake_chain.rs` (the rename, docs, binding table), `src/api/grace.rs`, `src/api/mod.rs`, `src/api/proposer.rs`, `src/api/replay.rs`, `src/api/support.rs`, `src/node_info.rs` (rename / docs); tests: `src/api/tests/spacing.rs` (new), `mod.rs`, `balance.rs` (`cut_limit` / `cut_config` / `locked_pass` `pub(super)`, rename, `K_max` doc), `chain_config.rs` (fixture repair), `bench_inputs.rs`, `crediting.rs`, `fixtures.rs`, `proposer.rs`, `replay.rs`, `window.rs` (rename / docs)
- `moonblokz-info` (PR #132): decision register, PRD, FR index, operating model, `moonblokz-blockchain-algorythm.md`, `moonblokz-blockchain-algorithm-summary.md`
- `moonblokz-model` (PR #9): `lifecycle.qnt`, README
- `_bmad-output`: `planning-artifacts/epics.md`, `implementation-artifacts/sprint-status.yaml`, `deferred-work.md`, `story-9-4-mutation.log`, `story-9-4-review.gates.log`, `story-9-4-footprint/`, this file

### Change Log

- 2026-12-21: post-review follow-up F1 (Project Lead): `tail_obligation` always served, an unjudged drop there a local failure (`1bf5bb1`); 1 new test; M12, M12b, M13 killed; gates green; flash −8 B.
- 2026-12-21: code review. RD1 RATIFIED (a) → DEC-545 (an unjudged drop is trusted both ways in the pass, trigger 2 included). P1–P17 applied and verified (14 / 14 mutants killed, gates green at `1df3236`, footprint re-measured, P7 frame recorded); W1, W2 deferred (model abstractions); 7 dismissed. Status → done.
- 2026-12-21: dev-story decisions, one at a time, all RATIFIED by the Project Lead. **DS1 (a)** — the FR3 pass calls the shared predicate (C3's local tracker not built; AC7 and C3 rewritten, M11 withdrawn). Rejected: (b) the C3 tracker (a second implementation of the spacing rule, faster only on the rare pass path); (c) a stored `latest_balance_seq` field (new state with a switch rewind). DEC-519 already specifies a RAM search inside the window; C3 was story-level only, so no register row. **DS2 (a)** — the AC3 test residual (the wrong kind at exactly `a + W`) accepted as covered by construction; deferred-work item closed. Rejected: (b) a production test seam for an invalid chain (DEC-393); (c) a hand-built invalid chain (brittle, mirrored state). **DS3 (a)** — the RP2040 bench deferred to the next bench run, together with 9.2 P18 and 9.3 AC15, at the latest before the Epic 9 retrospective. Rejected: (b) holding three PRs for a bounded cost; (c) dropping the measurement (DEC-519 promises a figure). **DS4 (a)** — one KB PR (#132) for the decisions and the completion rows. Rejected: (b) split after merging #132 (ordering + a force-push on an open PR); (c) a stacked completion PR.
- 2026-12-21: dev-story. Trigger 2 built (blockchain `38f765b`, clippy fix `4c17784`); 12 spacing tests; one fixture repaired (DEC-393); 12 / 12 mutants killed (M11 N/A, C3 deviation); gates green at `4c17784`; KB completion on PR #132 (`50d883f`, `02ff065`); bench deferred (no board in this session). Status → review. Blockchain PR #70 (draft).
- 2026-12-21: D1 RATIFIED (a), then re-ruled by the Project Lead to **(b)** → DEC-543 (only the balance block at a trigger-2 position; a due fact block waits; DEC-519's (v) and fact first reversed). D2 RATIFIED **(b2)** → DEC-544 (the existing kind, `SeedSource` renamed `Balance`). D3, D4 withdrawn (moot). Model: three `T2_FIRST` random instances added to PR #9, each holding over 30 000 runs.
- 2026-12-21: create-story. F1–F13; the `lifecycle.qnt` increment (`SPACING`, `QUIET_T2`, `T2_FIRST`, `PENALTY`, `ARM_OWED`; 8 new scenario tests; random runs); D1–D4 proposed (awaiting Project Lead ratification); C1–C9 stated; model PR `moonblokz-model` #9 (draft, branch `story-9-4-spacing-balance-smoothing`, `lifecycle.qnt` + README).
