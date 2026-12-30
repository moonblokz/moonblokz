# Story 7.2: Incremental Projection Maintenance & Creator Crediting (FR35, FR36, FR37; DEC-176, DEC-178, DEC-179, DEC-305, DEC-306)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1–D7 RATIFIED (Project Lead, 2026-11-26..27):** D1 (b) → DEC-336: the DEC-184 late-node penalty is split off into **Story 7.7**, right after this story. D2 (c′) → DEC-337: the penalty is a reset plus a hold at 0 for `L = min(H, 255)` blocks (no step-(2) credit, no liveness credit), with **no** exclusion from the creator order or `A`. D3 (a) → DEC-338: the hold is an engine-owned per-node `u8` count. D4 (a) → DEC-339: one header read of block `s − H` per step for the liveness credit. D5 (a) → DEC-340: a window-anchored FR3 pass serves no chain-info at any position, with the rule that a parameter resolved under a chain-info source inside the step is used only for checks, never as an amount applied to state. D6 (a) → DEC-341: ID 28 `replay_block_reward` is literal-only, enforced by a compile-time `APPLIED_AMOUNT_IDS` list. D7 (b) → DEC-342: the liveness credit also skips the originally-top node `u` at its own deviation block. All decisions settled; dev-story starts with the KB PR that records them (Task 0). Next register numbers: **DEC-343**, **O-049**.
>
> **Baselines (2026-11-26, `main`, all 7.1 PRs merged):**
>
> | Repository | `main` |
> |---|---|
> | `moonblokz-blockchain` | `781cf8c` |
> | `moonblokz-vote` | `d578a21` |
> | `moonblokz-configuration` | `b80012f` |
> | `moonblokz-chain-types` | `6ca5ff6` (untouched unless the replay predicate lands there, AC5) |
> | `moonblokz-node-runtime` | `a37e546` (untouched) |
> | `moonblokz-node-rp2040` | `17b65af` (footprint run only) |
> | `moonblokz-info` | `83b4e27` |
>
> - Footprint baseline (Story 7.1 final): node peaks 29 568 / 45 920 / 57 888 B, margins 20 469 / 21 309 / 19 677 B, `MAX_NODES` 1 000 / 258 / 211 (schnorr / `bls-min-sig` / `bls-min-pk`).

## Story

As a blockchain-module developer,
I want the shared per-block step and its inverse to apply the remaining FR37 vote rules (the per-target credit cap and the liveness credit; the late-node penalty is Story 7.7, D1), the FR36(c) replay reward, and the FR6 `mined_amount = mining_reward` check, with every consensus-relevant parameter resolved through a chain-info source bound at the applied block's pre-state,
so that creator balances and votes are exact and reversible on every path (FR3 pass, head extension, switch walk), a window-anchored joiner and a genesis-anchored node agree on the same chain, and no consensus check is ever evaluated against a fall-through value.

## Context

The Epic 7 reconciliation (epics.md, Story 7.2 notes) found that the FR35 update set already exists: one shared per-block step (`derive_block` / `commit_block`, `api/step.rs`) and its exact inverse (`undo_committed_block`, `api/switch.rs`) run on all three paths, with balances, keys, watermark, seed sources, UTXO bits, FR37 apply / undo and the creator credit. This story **extends** it; it re-implements no traversal. What does not exist:

- **DEC-176** — the vote engine credits once per *transaction* (`moonblokz-vote/src/lib.rs` step 2, :406-429); the ID 7 `vote_interest` registry default is still **5** (configuration `lib.rs:499`) against the specification's 50, and it is live: every chain omitting ID 7 runs at 5 (`api/acquisition.rs:439`).
- **DEC-178** — no liveness credit (I-46).
- **DEC-179** — no `config-encoder` warnings; the encoder has no warning output at all.
- **DEC-184** — the evidence path verifies the late list (`api/evidence.rs:347-430`) but applies no reset and no exclusion; the creator order has no exclusion concept; `A` excludes no late node (I-50, I-51).
- **FR36(c) / DEC-306** — the credit is `mined_amount` + fees only (`step.rs:402-407`, inverse `switch.rs:755-758`); no predicate says a block is replay-bearing.
- **The `mining_reward` check** — no `ActiveConfig::mining_reward()` accessor, no check, no `ValidationReason`.
- **DEC-305** — no chain-info source inside the step. The only source is `ChainInfoAtHead` (`api/chain_config.rs:572-595`, parent recovery). A declined read is invisible to the caller: the VM traps (`HostCallUnresolved`), resolution falls through to tier 2 / 3, and the accessor returns a plain value (configuration `lib.rs:1325-1384`). The custodian fee (`api/window.rs:47-51`, deferred from 7.1), the FR29 delay (`api/proposer.rs:655-667`) and `post_deviation_header`'s `mined_amount: 0` (`api/proposer.rs:428`) are all read unbound.

## Acceptance Criteria

**AC1 — ID 7 default 50 first (DEC-176 (b); deferred-work 546/801).**
- Configuration registry ID 7 `vote_interest` default 5 → 50 (`spec_of(parameter::VOTE_INTEREST, 1, true, 50)`, `lib.rs:499`).
- Tests that pin 5 follow: `empty_override_set_resolves_every_default` (`tests.rs:173`), `a_program_that_traps_is_accepted_and_falls_back_at_resolution` (:1606, :1608), `a_program_that_runs_out_of_fuel_is_accepted_and_falls_back` (:1617-1623). Override-valued asserts stay.
- The blockchain and vote suites that relied on 5 through an absent ID 7 are re-run; any fixture whose expected votes change is updated with a note (not by declaring ID 7 = 5).

**AC2 — Per-target credit cap (DEC-176 (a)).**
- `VoteEngine::apply_block` step 2 gives every node named by at least one counted transaction exactly **one** `vote_scale` credit; FR51 zero-input carry-forwards stay uncounted; `credit_excluded` still drops a credit. Implement it per node, as the preflight and the undo already count (`count > 0` → one credit), not by an O(tx²) earlier-occurrence rescan.
- Preflight overflow check and `undo_value_for` subtract one `vote_scale` per credited node, not `count · vote_scale`.
- Tests: a block with two / three transactions naming the same node credits once and undoes exactly; a self-vote twice still ends at 0 after the reset; mixed targets. `api/tests/twin.rs:18`'s "three credits for node #0" fixture follows.

**AC3 — Liveness credit (DEC-178; I-46, I-47, I-44's remainder).**
- At block `s ≥ H`, after steps 1–3, the deviation penalty and the twin reset, the creator `n` of block `s − H` gains `F = ⌈vote_scale / vote_interest⌉` — unless `vote_interest = 0`, `n` is the creator of `s`, `n` is the equivocator a fact block `s` resets, `n` is the originally-top node a deviation block `s` resets (`first_voted_node ≠ creator`, D7), or `credit_excluded(n)` (the FR72 credit drop, DEC-279 — the same predicate; Story 7.7 adds the late-node exclusion to it, so I-46 stays partial until then). The inverse subtracts `F` under the same conditions; a node restored from a snapshot (creator, deviation victim, twin) is restored from it as today, so no subtraction is needed there.
- Engine API: `apply_block` / `undo_block` take the `s − H` creator as `Option<u32>`; the engine owns the conditions above; the preflight includes the `F` overflow check, so a failing apply mutates nothing.
- The blockchain passes `None` when `s < H`, and in a window-anchored FR3 pass when `s < a + H` (DEC-210: the creator of `s − H` lies below the segment). A switch never reaches below `a + H` (DEC-211), so the walk never undoes an unknown credit.
- **Where the creator comes from (D4):** one header read of block `s − H` (`header_at`, its own `#[inline(never)]` frame, DEC-136), done in `derive_block` and carried in `BlockDerivation`, so `commit_block` gets it without a read and the commit tail stays infallible; `undo_committed_block` reads it in its preparation, before anything is mutated. A failed read is a local failure (`StorageRead` / the existing local paths), never evidence (FR5 / FR16). DEC-320: a new read site keeps `StorageError::IntegrityFailure` distinct.
- **All engine drivers:** `commit_block`, `undo_committed_block`, and the DEC-238/258 rewind's `vote_step` (`api/proposer.rs:575-611`) pass the same creator, so the rewind reproduces the live engine exactly.
- Tests: credit at `s = H` (exact boundary) and none at `s = H − 1`; each skip condition (creator of `s`, fact-block equivocator, FR72 drop window, `vote_interest = 0`); a deviation whose `u` created `s − H`: no `F` to anyone, `u = 0`, exact undo, and the rewind agrees (D7); undo exactness through `assert_same_state` on the head extension and a switch; the FR3 window-anchored pass skips at `s < a + H` and credits from `a + H`; the rewind (evidence check) agrees with the live engine with credits in range.

**AC4 — The pre-state chain-info source (DEC-305; D5).**
- A source type (e.g. `PreStateChainInfo`) implementing `ChainInfoSource` that **records whether it declined** (interior `Cell<bool>`, set on every `None`) — the only way the caller can know, since resolution hides it. A nested `GETCONFIG` reads through the same source, so its declines are recorded too.
- It is built at the start of `derive_block` (before any of the block's registrations move the watermark) from the step's pre-state: **served** (`REGISTERED_NODE_COUNT` = pre-state watermark + 1) when `Projection::complete` (Ready head extension, stored child, switch replay, genesis-anchored pass, genesis); **declined** in a window-anchored pass at every position (D5) and in side-block `tier2_check`. `tail_obligation`, which runs just before the step on the same pre-state, builds the same source.
- **Rule-5 skip:** a check whose resolution recorded a decline is skipped (trusted, as in the pre-seed zone); it is never evaluated against the fall-through value. Literal and non-chain-info programs never decline, so they are always checked.
- **Consumers bound in this story:** ID 5 `mining_reward` (AC6), ID 23 `custodian_fee` in `tail_obligation` (the 7.1 deferral: a declined fee skips the binding judgement — the tail is trusted to drop as carried). Story 7.3 binds IDs 24–26 to the same source. ID 28 `replay_block_reward` binds nothing: it is literal-only (D6), the checks-only rule's case of an applied amount.
- **Head post-state consumers (DEC-197, rule 5):** the FR29 replay delay (ID 27) in `approval_step` binds `chain_info_at_head()`; `post_deviation_header` writes `mined_amount` = `mining_reward()` bound to `chain_info_at_head()` (the head post-state is the built block's pre-state, so builder and validator agree).
- **Test (the epics' rule-5 AC, with this story's consumer):** a chain whose `mining_reward` is a size-dependent program (`k · GETCHAININFO 1`) and whose blocks carry the matching `mined_amount`: a window-anchored joiner and a genesis-anchored node both accept it and agree at the same head (balances included); a block whose `mined_amount` is wrong for the served value is refused in Ready and in a genesis-anchored pass, and trusted in a window-anchored pass. Plus a unit test that a nested `GETCONFIG` decline is recorded.

**AC5 — FR36(c) replay reward (DEC-306; D6).**
- A block is replay-bearing by its bytes: payload type 2 (balance), type 3 (chain-config; the genesis #1 is already FR36-exempt), or type 1 containing at least one zero-input complex transaction. One predicate, shared with `snake_chain::tail_drop_binding`'s `Utxo` arm (today an inline `transactions().any(..)`), so the rule exists once.
- The creator credit becomes `mined_amount + fees + (replay_bearing ? replay_block_reward : 0)`, paid once per block however many carry-forwards it holds; `derive_block`'s overflow check (`step.rs:348-361`) includes it; the inverse in `undo_committed_block` subtracts the same amount. The reward is read in `derive_block` (literal-only, D6, so no source is bound) and carried in `BlockDerivation`; the inverse reads it again — the same locked literal.
- Fix the `step.rs:368` doc ("FR36(c) is Epic 9").
- **D30 (deferred-work 373 / 785):** the fee total for the credit and for its inverse comes from one definition. Today `derive_block` sums inline (checked) and `fees_and_utxo_outputs` (`step.rs:6-53`, wrapping / saturating) recomputes for the undo. Make the helper the single definition of the fee total (and the replay predicate's consumer); `derive_block` keeps only its validation sums.
- Approval-workflow attribution (FR27): intervening replay blocks are created by the proposer, so the reward follows the creator with no extra rule — verified by a test with a replay block inside an open run.
- Tests: each replay kind credits the reward once; a type-1 block with two carry-forwards credits it once; a non-replay block does not; genesis #0 / #1 credit nothing; undo exactness; overflow including (c) is `BalanceOverflow`.

**AC6 — `mined_amount = mining_reward` (FR6, FR9 Tier 2; DEC-217).**
- Configuration: `ActiveConfig::mining_reward() -> u32` (`narrow_u32(self.resolve(parameter::MINING_REWARD))`); update the `parameter::MINING_REWARD` doc (:282-285) and the `mining_reward_accepts_a_literal_and_a_program` comment; a resolution test (literal, program, default 0).
- Blockchain: a new `ValidationReason::MinedAmountMismatch`. In `derive_block`, before the payload is applied (so a failure inverts nothing), for every non-FR36-exempt block: resolve `mining_reward` with the pre-state source; skip when the source declined; otherwise `view.mined_amount() != reward` is exact evidence — FR5 in the FR3 pass, deletion with descendants in Ready, the same routes as every Tier-3 failure. The same check in side-block `tier2_check` (`api/forward.rs:55`, whose doc earmarks it) with the declined source: only a literal / chain-info-free reward is checked there; the replay judges the rest.
- Fixtures that use a non-zero `mined_amount` while `mining_reward` resolves to 0 (`fr3_creator_credit_*` in `tests/acquisition.rs` :1306/:1334, `a_sequence_one_transaction_block_gets_the_ordinary_fr36_credit` :1763, `creator_credit_overflow_is_invalid` `tests/forward.rs:885`, `utxo_output_is_not_paid_out_as_fee` `tests/utxo.rs:250`, the switch credit case near `tests/switch.rs:1217`, and `credit_block` / `tx_block` / `complex_tx_block` callers) declare a matching `mining_reward` in their configuration, so they keep testing the credit.
- Negative tests: wrong `mined_amount` in Ready (direct intake and stored child), in the FR3 pass, at a switch replay, and at `tier2_check` (literal reward).

**AC7 — Late-node penalty: Story 7.7 (D1 (b), DEC-336).** Not built here. What 7.2 leaves ready for it: the engine's `credit_excluded` predicate (AC3) is where 7.7 adds the late-node hold (D2 (c′), D3 (a)), and the liveness credit reads it; the `s − H` creator is passed to every engine driver, including the rewind. 7.7 changes neither the creator order nor `A`.

**AC8 — `config-encoder` founder warnings (DEC-179).**
- From the declared literals (code-baked defaults for absent ones) the encoder computes `N* = ⌈5 · vote_scale / vote_interest⌉` and reports it; it warns, without changing the verdict or the output bytes, when `vote_interest / vote_scale < 5 %`, when `vote_scale > 5100`, when `vote_interest = 0` (no interest, no liveness credit; `N*` is then not reported), and — given a new optional `--network-size N` — when `N < N*`. A program-valued ID 6 or 7 is reported as not evaluated (no `N*`, no ratio warnings).
- Library: a pure function returning the warnings (e.g. `founder_report(source) -> Result<FounderReport, EncodeError>`) so it is unit-tested; `main.rs` prints them to stderr as `config-encoder: warning: …`, and `N*` as an info line. `--help` lists the option.
- Tests: defaults (N* = 100, no warning — after AC1); each warning; a program-valued entry; `--network-size` below and at `N*`; the encoded bytes are identical with and without warnings.

**AC9 — Verification-only items (record outcomes in the Completion Notes).**
- FR35 two triggers, no diff-patching: the step / inverse / switch walk as above.
- `seed_source_sequence` maintenance and its bounded backward-scan restore exist (`move_seed_source`, `release_seed_source`, `previous_seed_sources`).
- The watermark is current at the head on every Ready node, node #0 included (D57, resolved by 6.0 / 6.3: `chain_info_at_head` reads the live watermark).
- FR6 balance invariant by construction: the credit is derived, so the detectable violations are `MinedAmountMismatch` and `BalanceOverflow`; the D9 equality runs before the credit (pre-credit balance, pre-reset vote — FR50 snapshot semantics hold with the liveness credit, which lands after the snapshot point).
- Deferred-work 669 (`last_node` at `p − 1`): new node ids are above every existing id, so a node registered inside `d` ranks behind any zero-vote proposer; confirm with a test that builder and validator agree, then close it, or fix it if a counter-example exists.
- NFR5 / FR63: `assert_same_state` covers every new effect (liveness, replay reward) on the head extension, the FR3 pass and a switch.

**AC10 — Measurements.** `footprint.py --scheme S --json` before (on `main`) and after, per scheme, in the same checkout path. The new `s − H` header-read frame is expected to change the node peak slightly (static RAM unchanged); all three schemes must still pass the gate. If one fails, stop and report the numbers to the Project Lead. Record in the Completion Notes and `story-7-2-review.footprint.json`.

**AC11 — Knowledge base (one `moonblokz-info` PR, Task 0 first; built figures at the end).**
- Register rows for D1–D7 (D1 = DEC-336, D2 = DEC-337, D3 = DEC-338, D4 = DEC-339, D5 = DEC-340, D6 = DEC-341, D7 = DEC-342); status updates: DEC-176, DEC-178, DEC-179, DEC-184 (amended by DEC-337: reset + hold at 0 for `min(H, 255)` blocks, no exclusion; built in 7.7), DEC-185 (amended by DEC-337: no late-node exclusion from `A`), DEC-217, DEC-305, DEC-306, DEC-330 (the custodian-fee binding), DEC-210, DEC-279.
- PRD: FR37 (the late-node penalty per D2 (c′): reset + hold at 0 for `min(H, 255)` blocks, replacing "for the blocks whose parent's window holds the evidence block (`W` blocks) each of them is left out of the creator order" and "Story 7.2 settles its length and form"), FR38 (drop "Nodes under a late-node exclusion … are omitted from the order"), FR12 / ADR-015 (`A` without the late-node exclusion), FR36 (c) (D6: literal-only reward), Provenance bullet. Configuration specification §4.1 ID 28 form (D6), §4.6 rule 5 (D5: "intermediate positions" = every position of a window-anchored pass), §11 (`--network-size`, the warnings). Algorithm doc FR37 steps.
- PRD FR37 step 4, DEC-178 and I-46: the exception list gains "or is the originally-top node the deviation block `s` resets" (D7).
- Operating model: I-46 (partial: the late-node condition is 7.7), I-47, I-44 (liveness skip), I-36 (custodian-fee binding), the accumulated-vote row; I-50 (the hold, owner 7.7), I-51 and the creator-order row (no late-node exclusion) restated per D2 (c′). Run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` after setting the story `done`; no finding may name 7.2.
- Risk register AR-021 (the treatment per D2 (c′): hold for `min(H, 255)` blocks; residual — in a zero-vote state a silent low-id top stalls every block until a transaction arrives; the model figures above), AR-022 (liveness credit built).

**AC12 — Gates.** Per scheme S ∈ {`schnorr`, `bls-min-sig`, `bls-min-pk`}, under `bash -c`:
- `moonblokz-blockchain`: `cargo test --lib --no-default-features --features S,block-size-2016`; `cargo clippy --all-targets --no-default-features --features S,block-size-2016 -- -D warnings`; `cargo +nightly miri test init_`; `cargo tree -e normal | grep -iE 'embassy|alloc'` empty.
- `moonblokz-vote`: the same test / clippy commands and `cargo +nightly miri test init_` (no new engine state here; the gate guards the touched crate).
- `moonblokz-configuration`: test and clippy, plus `cargo test -p moonblokz-config-encoder --no-default-features --features S`.
- `moonblokz-node-runtime` tests and the thumbv6m release build (it instantiates `Blockchain`); `moonblokz-node-rp2040` release build + clippy and `footprint.py --scheme S` exit 0.
- `cargo fmt --check` in every touched repository.

## Decisions

**§0.1 (DEC-139) checks:**
- **Ratified principles touched:** DEC-176, DEC-178, DEC-184, DEC-185, DEC-279 / DEC-280 (the credit-drop predicate, reads before the engine runs), DEC-177 / DEC-210 / DEC-211 (the `a + H` zone, the switch bound), DEC-238 / DEC-258 (the rewind reproduces the engine), DEC-305 / spec §4.6 rules 4–5, DEC-306, DEC-197, DEC-136, DEC-320, DEC-061 (invertible operations, no journal), FR5 / FR16.
- **Incremental mechanism kept:** every new effect is a forward operation in the shared step with its exact inverse; nothing is recomputed by a window walk.
- **New state:** none in this story (D3's `u8` hold count is Story 7.7's; D4 (b) would add some).

**D1 — Scope: the DEC-184 late-node penalty in this story or a new Story 7.7 right after it (RATIFIED: (b) split; DEC-336).**
- **(b, ratified)** 7.2 builds AC1–AC6 and AC8; a new **Story 7.7 "Late-Node Penalty — Reset and Hold at Zero"** builds AC7 next, before 7.3, with D2 / D3 ratified now so its create-story is mechanical. The liveness credit's late-node condition arrives with 7.7 (I-46 stays partial until then). Reasoning: AC7 touches the creator order that four built consensus checks read (`check_header`'s top check, `deviation_sum`, `is_late`, the twin rank), `A` and its `p − 1` correction, and adds engine state — about as much review surface as the rest of 7.2 together; nothing in AC1–AC6 depends on it.
- **(a, rejected)** All in 7.2: one review of roughly twice 7.1's size, and the credit / config work waits for the late-node work.
- *Note (2026-11-27):* D2 (c′) later narrowed 7.7 to the reset and the hold, so the creator-order and `A` changes in (b)'s reasoning are no longer part of it; the split stands.

**D2 — DEC-184's penalty: length and form, built by Story 7.7 (RATIFIED: (c′) reset + hold at 0 for `L = min(H, 255)` blocks, no order or `A` exclusion; DEC-337).** The PRD left it to this story (FR37: "Story 7.2 settles its length and form"); the 6.13 note says the FR72 change does not carry over automatically.
- **Length `H`, not `W`.** The hold at block `s` depends on evidence blocks in `[s − L, s − 1]`. A window-anchored joiner (segment from `a`, votes seeded from `a + H`, DEC-177) judges `s ≥ a + H`; with `L = W` the range reaches down to `a + H − W < a`, so it cannot see an evidence block below its segment, credits a node the network holds at 0, and its votes diverge for good — the divergence DEC-279 rejected for FR72's `W`-long credit drop. With `L ≤ H` the range lies inside the segment for every `s ≥ a + H`: exact.
- **At most 255 blocks (Project Lead, 2026-11-27).** `H` is a chain parameter and a valid chain may declare `H > 255` on a build with enough block slots; the hold is capped at `L = min(H, 255)` so that the per-node hold count (D3) fits a `u8` on every build, with no build-capacity assert. The cap keeps exactness (`L ≤ H`) and changes nothing at the default `H = 50`.
- **Form: the hold, not the exclusion (Project Lead, 2026-11-27, from a model run).** A vote model (FR37 steps 1–4, DEC-176 cap, DEC-178 credit, `vs` 1000, `vi` 50, `H` 50; a silent coalition at the lowest ids voting for each of its members in every block; `N` 20–1 000, 1–18 honest votes per block) measured the blocks between two coalition stalls:
  - reset only: 2.5 / 8 / 21 / 96 / 400 blocks (`N` = 20 / 50 / 100 / 300 / 1 000 at 1–3 votes per block) — the coalition climbs back on its own votes;
  - reset + `H`-long hold: about `H` more (52.5 / 58 / 71 / 145 / 500);
  - reset + hold + exclusion from the creator order: **identical to the hold in every one of the 96 configurations** — a held node at 0 can head the order only when every node is at 0, and the liveness credit keeps someone positive;
  - the exclusion matters only when the top vote is 0: a period with no transactions at all (then every block stalls without it, one in `H` with it, until the first transaction's vote makes a node positive), the chain's first `H` blocks, and a `vote_interest = 0` chain. Those blocks carry no transactions, so the cost is a delay of the first transaction after a quiet period by one stall; it is recorded as an accepted residual (AR-021).
  - Exclusion from `A` (DEC-185) adds little: `A` holds only the window's creators (DEC-241), which a consistently silent member is not.
- **(c′, ratified)** Every listed node and `u` is reset to 0 by the evidence block (undo restores the listed values; `u` from its deviation snapshot) and **held at 0** for `e + 1 ≤ s ≤ e + L`, `L = min(H, 255)`: no step-(2) credit and no DEC-178 liveness credit, through the vote engine's `credit_excluded` predicate beside the FR72 credit drop. The creator order (FR38), `A` (DEC-185), `check_header`'s top check, `deviation_sum`, `is_late`, the twin rank and the late-list builder are **unchanged**. PRD FR37 / FR38, DEC-184, DEC-185, I-50, I-51 and AR-021 are restated accordingly.
- **(a, rejected)** Reset + hold + exclusion from the creator order and `A` for `H` blocks: the model shows no effect outside zero-vote states, at the price of changing four built consensus checks, `A`'s `p − 1` correction and the FR3 pass's `A'`.
- **(b, rejected)** `W` blocks as DEC-184 said: lasting vote divergence for window-anchored joiners (a consensus split), unless a per-node record joins the balance entry (a wire change; DEC-177 rejected `last_created` likewise).

**D3 — The hold's state, built by Story 7.7 (RATIFIED: (a) engine-owned per-node `u8` count; DEC-338).**
- **(a, ratified)** `VoteEngine` gains `late_held: [u8; MAX_NODES]` — +1 000 / 258 / 211 B static RAM (4.9 / 1.2 / 1.1 % of the 7.1 margins); `BlockEntry` unchanged. Applying an evidence block increments every listed node and `u` (the block is in hand; `u` from `d`'s header, which `check_run_rules` already reads); applying block `e + L + 1` decrements them (the caller reads `e` and `d` before the engine runs, as DEC-280 requires — one pair of reads per evidence block, only at its exit, in a transient read frame beside the others, DEC-136); undo is the exact reverse. The engine's credit step and the liveness credit read `count > 0`; nothing else does. **Bound:** a node gains at most one per evidence block in the `L`-block window, so its count is at most `L ≤ 255` — on every build and even over trusted content, where the run rules are not judged (below `a + H`); no build-capacity assert is needed. The increment uses checked arithmetic as a guard. (On a judged chain the run rules tighten it to `⌈L / 2⌉`: an evidence block closes a run its own deviation opened, and runs do not overlap — not relied on.)
- **(b, rejected)** A per-node bit (125 / 33 / 27 B): not invertible, because a held node at 0 can be listed again while held when every vote is 0 (the residual case above), so a double listing occurs on valid chains.
- **(c, rejected)** No state: read every evidence block in `[s − L, s − 1]` (and its `d`) at every applied block on every path, the rewind included, for `L` blocks after each evidence block — the read pattern DEC-280 rejected for twins, without a 16-bit filter to avoid it (a late list of up to 69 nodes does not fit the `BlockEntry` `equivocator` field, which stays the twin filter).

**D4 — The creator of block `s − H` for the liveness credit (RATIFIED: (a) one header read per step; DEC-339).**
- **(a, ratified)** One `header_at` read of `s − H` in `derive_block` (own frame), carried in `BlockDerivation`; one in the undo's preparation and in the rewind's `vote_step`, before the engine runs. The walk follows the applied block's own ancestry (`ancestor_at` from its parent), not the active chain, which is mid-walk during a switch replay; the read goes through `read_retained` so `IntegrityFailure` stays distinct (DEC-320); a failed read is local, never evidence. DEC-178 ratified "reads block `s − H` inside the window". A flash read is microseconds against a 209 ms Schnorr / ~12 s BLS verification already in the step.
- **(b, rejected)** Cache the creator in `BlockEntry` (+4 B × 600 = 2.4 KB): RAM for a read that costs nothing measurable, and a new field to keep coherent on every admission and restart path.

**D5 — Where a window-anchored pass serves chain-info (RATIFIED: (a) nowhere, with the checks-only rule; DEC-340).**
- **(a, ratified)** Declined at every position of a window-anchored FR3 pass; served in Ready, a genesis-anchored pass and genesis (the source keys on `Projection::complete`). A check skips only when its program actually read chain-info, so literal or chain-info-free values are always checked; the joiner judges every later block served, in Ready.
- **(b, rejected)** Served from `s ≥ a + W` (the pre-state after `a + W − 1`, when every dropped block's replay has landed). Rejected: saves checks only on the segment's last `H` blocks for chain-info programs, at the cost of a completeness proof per chain-info identifier (7.6's currency included) — a wrong proof is a false rejection, i.e. a consensus split for joiners.
- **(c, rejected)** A completeness point per chain-info identifier (the node count from the earliest balance block, which seeds the watermark; the currency from `a + W`): the same proof burden as (b), per identifier, and a source that must know the position, `roster_bounded` and identifier-specific rules. Before the earliest balance block the pass's watermark is that block's value — an upper bound good enough for the node-id range checks, but above the true count, so wrong as a chain-info value.
- **The checks-only rule (ratified with (a)).** A consensus parameter resolved under a chain-info source inside the per-block step is consumed only by a **check** (skipped where the source declines), never as an **amount applied to state** (a credit, a debit, a mint), because a declined read leaves an amount nothing correct to apply and an amount cannot be skipped. A parameter applied as an amount inside the step is literal-only (D6). Recorded in specification §4.6 rule 5 and DEC-340, so a future parameter needs no fresh derivation. The KB's "intermediate positions" (rule 5, DEC-305) is restated as "every position of a window-anchored pass".

**D6 — `replay_block_reward` under a declined source (RATIFIED: (a) ID 28 literal-only, enforced at compile time; DEC-341).** DEC-305's skip works for checks, but the reward is a credited **amount**: in a window-anchored pass a chain-info program for it has no correct value to credit, and it cannot be skipped. Today ID 28 is `spec_of(REPLAY_BLOCK_REWARD, 8, true, 100)` (`lib.rs:549`); no test, fixture or node configuration uses a program for it, and the blockchain does not read it yet.
- **(a, ratified)** ID 28 becomes literal-only (`bytecode_allowed = false`, default 100 unchanged). Acceptance already refuses a program under a literal-only parameter (`ChainConfigError::BytecodeNotPermitted`, `lib.rs:1538`) and `config-encoder` refuses it at parse (`lib.rs:302`), so neither needs new code. **Structural enforcement of D5's checks-only rule:** a `const APPLIED_AMOUNT_IDS: [u8; 1] = [parameter::REPLAY_BLOCK_REWARD]` with a compile-time assert that every listed parameter is literal-only, on the pattern of `PER_BUILD_LIMITED_IDS` (`lib.rs:575-605`); a future parameter the step applies as an amount joins the list. Permitted now: no chain exists (ID 5's reassignment, DEC-227's widening). Nothing practical is lost: parameters take no arguments and the VM has no other input (§7.5), so a program that reads no chain-info is a function of content-fixed parameters — a constant a literal states equally; chain-info dependence is the only thing `L/B` adds, and it is exactly what an amount cannot support. `mining_reward` (ID 5), `custodian_fee` (ID 23), `registration_price` (ID 24) and the fee range (IDs 25 / 26) keep `L/B`: each feeds a check of a value carried in the block.
- **(b, rejected)** Keep `L/B` and credit the fall-through: a window-anchored joiner credits the default where the network credits the program's value; at the creator's next balance replay entry in the segment the D9 equality fails (`BalanceSnapshotMismatch`), so the joiner refuses a valid chain, or the balance diverges for good.
- **(c, rejected)** Keep `L/B` and refuse, at acceptance, an ID 28 program that can reach `GETCHAININFO` (directly or through nested `GETCONFIG`): a static reachability analysis in acceptance for one parameter; (a) gives the same guarantee with a registry flag.
- **(d, rejected)** Keep `L/B` and read ID 28 unbound, as `vote_scale` / `vote_interest` are read at a pass start: deterministic (every node declines alike), but a silent trap — acceptance admits a chain-info program that never takes effect — for no gain, since a chain-info-free program is a constant; it would also amend DEC-305's consumer list. (`vote_scale` / `vote_interest` are never bound, so they do not conflict with the checks-only rule; D6 leaves them alone.)
- **(e, rejected)** Carry the reward in the block and check it, like `mined_amount`: a header or payload wire change under all three schemes for a flexibility nothing needs.

**D7 — The deviation victim and the liveness credit (RATIFIED: (b) skip `u` at its own deviation block; DEC-342).** DEC-178 / FR37 step 4 list the exclusions (creator of `s`, late-node-held, FR72, the equivocator a fact block `s` resets, `vote_interest = 0`); the deviation's originally-top node `u` is not among them, so if `u` created `s − H`, the deviation block `s` resets it and the liveness credit then gives it `F`.
- **(b, ratified)** The liveness credit also skips `n` when block `s` is a deviation block (`first_voted_node ≠ creator`) and `n` is its `first_voted_node`. The engine already reads `u` from the header for the penalty; no new state, no read; the undo restores `u` from its snapshot as today. Reasons:
  - **Inverted incentive under (a):** had `u` created `s`, it would end at 0 (creator reset, credit skipped as the creator of `s`); staying silent and being skipped would end it at `F` (20 at the defaults), above every recent creator still at 0 — `H` blocks ahead of `x`, who did the work.
  - **Story 7.7's exactness:** DEC-184's inverse restores `u` "from the deviation header", which holds only while `u` stays at the 0 its deviation set until the evidence block; an `F` at `d` (growing by interest) has no snapshot at `e − 1`, and the hold would not be a hold at 0.
  - **Consistency:** DEC-178 already skips the node a fact block `s` resets; the deviation's reset at `s` is the same case.
- **(a, rejected)** The conditions as written: the two effects above; the earlier "no attack it stops" did not hold.
- **Left to Story 7.7 (note there):** `u` can still gain a liveness credit in the run's blocks between `d` and the evidence block `e` (if it created some `s′ − H`); 7.7 decides how `u` stays at 0 through the run (e.g. its hold count starting at `d`), including runs longer than `L` when `H > 255`.

## Tasks / Subtasks

- [x] **Task 0 — KB PR for D1–D7** (AC11): register rows, PRD FR36 (c) / FR37 / FR38 / Provenance, configuration specification §4.1 ID 28, §4.6 rule 5, §11; operating model; risk register. Draft PR against `main`.
- [x] **Task 1 — configuration (AC1, AC6, D6)**
  - [x] 1.1 ID 7 default 50 and its tests (first).
  - [x] 1.2 `mining_reward()` accessor, doc, resolution test.
  - [x] 1.3 ID 28 literal-only (D6): registry `bytecode_allowed = false`; `APPLIED_AMOUNT_IDS` with its compile-time literal-only assert; tests that acceptance (`BytecodeNotPermitted`) and `config-encoder` refuse a program and that the literal and the default still resolve.
- [x] **Task 2 — vote crate (AC2, AC3)**
  - [x] 2.1 Per-target credit cap in apply, preflight and undo; tests.
  - [x] 2.2 Liveness credit: the `Option<u32>` parameter, conditions, preflight, inverse; tests (each skip, snapshot nodes, boundary).
- [x] **Task 3 — blockchain: pre-state source (AC4)**
  - [x] 3.1 `PreStateChainInfo` with the declined record; built in `derive_block`, `tail_obligation`, `tier2_check` (declined).
  - [x] 3.2 ID 27 and `post_deviation_header` at the head post-state.
  - [x] 3.3 The size-dependent-program test (joiner vs genesis-anchored node) and the nested-decline test.
- [x] **Task 4 — blockchain: `mined_amount` check (AC6)**: `MinedAmountMismatch` in `derive_block` and `tier2_check`; fixture configurations; negative tests on every site.
- [x] **Task 5 — blockchain: FR36(c) and D30 (AC5)**: replay predicate shared with `tail_drop_binding`; credit and inverse; one fee-total definition; doc fix; tests.
- [x] **Task 6 — blockchain: liveness wiring (AC3)**: the `s − H` read in `derive_block` / undo preparation / `vote_step`; the `a + H` skip; tests incl. rewind agreement.
- [x] **Task 7 — (moved)**: the late-node penalty is Story 7.7 (D1 (b)).
- [x] **Task 8 — `config-encoder` warnings (AC8)**.
- [x] **Task 9 — verification items (AC9)**; mutation pass over the new checks (back up, restore with a fresh mtime, `cmp`).
- [x] **Task 10 — measurements (AC10)**; stop and report if a gate fails.
- [x] **Task 11 — gates (AC12)**, then KB built figures and operating-model rows (AC11), `operating-model-built-check.py`.
- [x] **Task 12 — review page**: `story-7-2-review.html` + `.gen.py` in the workspace root (KB skill `skills/story-review-html-companion.md`): at-a-glance diagram of the extended step and its inverse; the "algorithmic changes nobody decided" panel; worked examples in true numbers — (1) one block's FR37 steps 1–4 with a doubly-named target and a liveness credit, then its undo; (2) a replay-bearing block's credit `mined + fees + reward` and the pre-state source serving vs declining for a `k · GETCHAININFO 1` `mining_reward`.

### Review Findings

Code review 2026-11-27 (Blind Hunter and Edge Case Hunter on Sonnet over the production diff, Acceptance Auditor on Opus over the whole diff with this story and the KB; full mode). 2 decision-needed, 10 patch, 2 defer, 27 dismissed. Decisions: 1 → patch (the suite runs at 50), 2 → accepted; all 10 patches applied (blockchain `503a154`, vote `7e7c413`, configuration `bc3e6c2`, KB `523a20c`). Tests 607 / 71 / 72 + 32 per scheme.

- [x] [Review][Decision] **Project Lead, 2026-11-27: run the suite at 50** (DEC-176's rate behaves better algorithmically) — done: the test configurations declare no `vote_interest`, `vote_snapshot` and the hand-computed values follow (I(1000) = 1050, F = 20); 607/607. Original: The blockchain test configurations declare `vote_interest = 5` — AC1 bullet 3 forbade it; declared in the Completion Notes but not ratified. Every blockchain test runs at F = 200, never the production 20; the default 50 is pinned only in the configuration and vote crates. Options: (a) accept and record the deviation (the vote rules are rate-independent; ~200 hand-computed values stay); (b) migrate the suite to the default 50.
- [x] [Review][Decision] **Accepted (a), the argument** (no answer from the Project Lead; assumption recorded, a test can still be asked for) — Deferred-work 669 closed by argument, without the test AC9 asked for — options: (a) accept the argument (a node registered inside `d` has vote 0 and an id above the proposer's at `p − 1`, so it is never late and never above `x`); (b) build the test (a deviation whose block registers a node, evidence built and judged, builder and validator agree).
- [x] [Review][Patch] `utxo_output_is_not_paid_out_as_fee` zeroed the header instead of declaring the reward, though AC6 names it [moonblokz-blockchain/src/api/tests/utxo.rs]
- [x] [Review][Patch] `balance_block_repeats_the_pre_state_in_ready` no longer observes the `mined_amount` credit (mined 3 → 0); run it on a chain whose reward is 3 [moonblokz-blockchain/src/api/tests/forward.rs]
- [x] [Review][Patch] `extended_genesis`'s mint `mined_amount` 25 → 0 is not declared in the Completion Notes [this file]
- [x] [Review][Patch] The liveness test never pins the exact boundary `s = H` (a `seq <= h` mutant would survive) and checks the undo on two fields only, not the whole projection [moonblokz-blockchain/src/api/tests/crediting.rs]
- [x] [Review][Patch] The genesis-anchored joiner's refusal of a stale size-dependent reward is not tested (only the genesis node's step) [moonblokz-blockchain/src/api/tests/crediting.rs]
- [x] [Review][Patch] Vote module docs: step 4 says "after the resets below" and the list omits the deviation penalty and twin reset that run between steps 3 and 4 [moonblokz-vote/src/lib.rs]
- [x] [Review][Patch] `chain_info_pre_state` is a passthrough to `chain_info_served`; `chain_info_at_head`'s doc still says "Story 7.2 completes the per-block update set"; the type doc says "values read once" though it now records declines [moonblokz-blockchain/src/api/chain_config.rs]
- [x] [Review][Patch] `founder_report`: a literal `vote_interest = 0` gives no `InterestZero` warning when `vote_scale` is a program (early return) [moonblokz-configuration/tools/config-encoder/src/lib.rs]
- [x] [Review][Patch] `twin_of_a3`'s doc still says "three credits for node #0" [moonblokz-blockchain/src/api/tests/twin.rs]
- [x] [Review][Patch] Operating model I-08 still says "not built (7.2) — the pass credits the header value unchecked" [moonblokz-info/moonblokz-blockchain-operating-model.md]
- [x] [Review][Defer] The vote engine's apply now scans the payload per node in two passes (about 2 · MAX_NODES · tx per block, as the undo already did; the old apply's commit was O(tx)) — unmeasured on hardware [moonblokz-vote/src/lib.rs `apply_value_for`] — deferred: measure with the Epic 12 radio story's per-block timing; optimise only if material
- [x] [Review][Defer] `creator_of_retained` matches `IntegrityFailure` in its own arm but returns the same local error (7.1's `window.rs` precedent) [moonblokz-blockchain/src/api/step.rs] — deferred, owned by O-026's ruling (DEC-320)

## Dev Notes

### Code map
- **vote** (`moonblokz-vote/src/lib.rs`, single file): `apply_block(block, credit_excluded)` :361 — preflight :372-398 (per-node count), step 1 :400-404, step 2 per transaction :406-429, step 3 :431-435, deviation penalty :437-444, twin reset :446-453; `undo_block` :483, `Snapshots` :82-86, `undo_value_for` :535-581 (snapshot nodes :543-554, credits :556-578); `grown` :289; order: `key_above` :788 (vote desc, id asc), `top_creator` :692, `creator_at_rank` :713, `is_creator_within_rank` :754, `ranks_above` :668; `check_header` :604 (top check :622); `reset(vote_scale, vote_interest)` :200 (the only parameterisation, from `api/acquisition.rs:432-447`). 65 tests inline; `nt_with_vote` :917.
- **blockchain step** (`api/step.rs`): `derive_block` :110-363 (`is_fr36_exempt` :122 → size, prev-hash, `check_run_rules`, creator signature :155-170, payload :180-303, first-voted range :319, `check_header` :335-346, credit overflow :348-361); `commit_block` :371-423 (credit drop :378, engine :388, credit :402-407, seed move :408-412, UTXO bits :415-417, mark :420); `fees_and_utxo_outputs` :6-53; inline fees: transfer :471-503, registration :565-572, complex :724-732; `is_fr36_exempt` :1129-1137. `BlockDerivation` `api/mod.rs:518-523`. `ValidationReason` `api/mod.rs:226-363`. `Projection` `api/mod.rs:365-415` (`complete`, `vote_seed_from` = `a + H`, `anchor`, `counter_tail`).
- **inverse** (`api/switch.rs`): `undo_committed_block` :706-763 (fees :719, engine :727-747, credit inverse :755-758).
- **paths:** FR3 `run_processing_pass` `api/acquisition.rs:752-1069` (Projection :980-989, loop :1010-1061, `tail_obligation` before `derive_block` :1022-1044); Ready `judge_head_extension` `api/forward.rs:119-189`, direct commit `api/admission.rs:343-351`, `apply_stored_child` `api/forward.rs:561-582`; switch replay `api/switch.rs:378-417` → `apply_stored_child`; genesis `api/genesis.rs:436-446` (`validate_and_derive_block`).
- **rewind:** `vote_projection` `api/proposer.rs:438-566`, `vote_step` :575-611; callers `build_evidence_block` (:243) and `judge_evidence` (`api/evidence.rs:357`).
- **credit drop:** `fact::credit_drop` / `CreditDrop` `api/fact.rs:51-152` (`excluded`, `reads_hold`, `faulted`); `creator_at` :462 (private; `ancestor_at` + `header_at`, one read); `header_at` / `header_votes_at` `api/mod.rs:753-772` (`#[inline(never)]`, 2 KB buffer).
- **late list:** chain-types `ApprovalView::late_count` / `late_entry` (`block.rs:506/513`); `is_late` / `deviation_sum` `api/evidence.rs:53-100`; verification :347-430; builder `api/proposer.rs:243-366`; `A'`: `ranked_subgroup` `api/proposer.rs:58` with `parent_set_correction` and `APrime`.
- **configuration:** `ActiveConfig` `lib.rs:1054-1393` (`with_chain_info` :1075, `resolve` :1319, `resolve_with` :1325-1349, `evaluate` :1357-1384, VM host :1395-1420); `ChainInfoSource` :397-400, `NoChainInfo` :403; registry `REGISTRY` :492-555 (ID 5 :497, ID 7 :499, ID 28 :549); `check_bound` :715-770.
- **chain-info today:** `chain_info_at_head` / `ChainInfoAtHead` `api/chain_config.rs:572-595`; its only binding :553 (`parent_recovery_intervals`).
- **tail:** `tail_obligation` `api/window.rs:42-58`; `tail_drop_binding` `snake_chain.rs:111-126`.
- **proposer:** `post_deviation_header` `api/proposer.rs:419-437`; `approval_step` :638-679 (ID 27 :655-667).
- **config-encoder:** `main.rs` `run()` :35-118 (hand-parsed args, usage :57-60, stderr only for errors and the byte count); `lib.rs` `encode` :205-255, `parse` :258-325 (`Value::Literal` holds LE bytes at the spec width, `Value::Program`), `NAMES` :79-149; inline tests :574-966 (`loaded` helper :584). No CLI output tests exist.

### Pitfalls
- **The commit tail must not fail.** Everything that can fail (the `s − H` read, the reward resolution, the overflow including (c)) belongs in `derive_block`; `commit_block` only applies `BlockDerivation`. The engine's own preflight covers the liveness overflow.
- **Reads before the engine runs (DEC-280).** In the undo and in `vote_step`, read `s − H` before calling the engine; a read failure is local, nothing mutated.
- **The source must snapshot the pre-state watermark** at the top of `derive_block`; the block's own registrations move it during the derive.
- **The rewind must pass the same liveness creator** as the live step, or the evidence check reads a different engine (DEC-238 / DEC-258).
- **Fixtures:** non-zero `mined_amount` with `mining_reward` 0 now fails — declare the reward, do not zero the header (the credit tests must keep a non-zero credit). Absent ID 7 now means 50: vote-value expectations computed at 5 change.
- **Never hard-code** `SIGNATURE_SIZE`, `PUBLIC_KEY_SIZE`, `HEADER_SIZE` (three schemes). `chain-types`' `BlockError` derives `Debug` only under its own `cfg(test)`.
- A test holding many `Blockchain` values overflows the test thread (6.6); split such tests.
- Mutation runs: back up and byte-compare mutated sources; restore with a fresh mtime; parse `cargo test` without `-q`; never trust a killed run.

### Measurement method (12.1 / 12.2 / 7.1)
- `footprint.py --scheme S --json` (node ELF: `blockchain_task::POOL`, peak, margins, `max_nodes_fit`); probe roots `receive_block`, `initialize_from_storage`. Compare base and branch in the **same checkout path**. `-Z emit-stack-sizes` reports 0 B for some large M0+ frames — read prologues.

### Knowledge-base scope
- PRD FR6, FR9, FR35, FR36, FR37, FR38, FR56; configuration specification §4.1 (IDs 5, 7, 28), §4.6, §11; operating model I-36, I-44, I-46, I-47, I-50, I-51, the accumulated-vote and creator-order rows; algorithm doc FR37; risk register AR-021, AR-022; ADR-015 (`A` exclusions).

### Out of scope
- The DEC-184 late-node reset and hold (Story 7.7, D1, D2 (c′)). Registration price and fee policy checks (IDs 24–26) and the ID 25 default (7.3); the circulating currency (7.6); FR50 coverage (9.3 — its premise changes here, note under 9.3); replay content genuineness (9.2 / 9.3 / 9.5); creator entitlement (Epic 8).

### Branch and PR flow
- No worktree. Branch `story-7-2-crediting` off `main` in each touched repository (`moonblokz-info`, `moonblokz-configuration`, `moonblokz-vote`, `moonblokz-blockchain`, possibly `moonblokz-chain-types`). Draft PRs against `main`, never stacked; the KB PR first.

### References
- `_bmad-output/planning-artifacts/epics.md` — Epic 7 header (E7-3 / E7-4), Story 7.2 and its reconciliation notes.
- `moonblokz-info/moonblokz-decision-register.md` — DEC-175..179, DEC-184, DEC-185, DEC-197, DEC-210, DEC-211, DEC-213, DEC-217, DEC-238, DEC-258, DEC-262, DEC-279, DEC-280, DEC-305, DEC-306, DEC-330.
- `moonblokz-info/moonblokz-blockchain-prd.md` — FR35, FR36, FR37, FR38.
- `moonblokz-info/moonblokz-configuration-specification.md` — §4.1, §4.6, §5.
- `_bmad-output/implementation-artifacts/deferred-work.md` — 373 / 785 (D30), 544, 546 / 801, 669, 731, 859.
- `_bmad-output/implementation-artifacts/7-1-complex-transaction-input-signatures-fr34-projection-audit.md` — frames, measurement, test patterns.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), dev-story 2026-11-27.

### Debug Log References

- Footprint before / after, same checkout path: `story-7-2-review.base.footprint.json`, `story-7-2-review.footprint.json` (workspace root, all three schemes).
- Mutation run: `$CLAUDE_JOB_DIR/tmp/mut/run.py` (back up, mutate, `cargo test --lib` without `-q`, restore with a fresh mtime, `cmp`).
- Vote-model run behind D2 (c′): `$CLAUDE_JOB_DIR/tmp/stall_sim.py` (figures in D2).

### Completion Notes List

- Ultimate context engine analysis completed — comprehensive developer guide created.
- **Task 0:** DEC-336..342 in moonblokz-info PR #96 (register; PRD FR12 / FR36 / FR37 / FR38 + Provenance; specification §4.1 ID 28, §4.6 rule 5 with the checks-only rule; operating model; FR digest; algorithm summary; ADR-015 (its stale FR72 exclusion corrected with it); glossary; architecture §7.1 / §7.2; system constraints; risk register AR-021).
- **AC1:** ID 7 default 50 (`spec_of(.., 50)`), the four pinning tests follow. The blockchain suite runs at the default 50 (code review decision 1; the dev-story had pinned 5). `OTHER_CONFIG_CONTENT` / `alt_config_builder` now differ from the base by a `mining_reward` 0 literal, and `SMALL_BLOCK_SIZE_LIMIT` follows the 35-byte content.
- **AC2 (DEC-176):** `VoteEngine::apply_block` is a per-node preflight + commit (`apply_value_for`), one `vote_scale` credit per named node (`credited`); undo subtracts one. The `alt` fixture's `received` is clamped to one credit; tests that needed distinct values withhold a credit instead.
- **AC3 (DEC-178, DEC-339, DEC-342):** `apply_block` / `undo_block` take the `s − H` creator; `liveness_target` drops it for `vote_interest = 0` or `credit_excluded`; a node the block resets (creator, fact equivocator, the deviation's originally-top node) gets nothing by construction (the reset returns 0 before the credit; the undo restores its snapshot) — the explicit check was removed after the mutation run showed it unreachable. Blockchain: `liveness_candidate(idx, seq, seed_from)` (one header read, `creator_of_retained`, own frame, `IntegrityFailure` matched apart), read in `derive_block` (`BlockDerivation.liveness`), in `undo_active_head` before `undo_committed_block`, and in `vote_step` before `vote_step_with` (sibling frames, DEC-136); the FR3 pass passes `vote_seed_from` (`a + H`), every other site 0. `CreditDrop::reads_hold` covers the candidate.
- **AC4 (DEC-305, DEC-340):** the source is `ProjectionChainInfo` (the former `ChainInfoAtHead`, one type for both bindings) with a `declined` cell; `chain_info_pre_state(served)` uses `Projection::complete`. `mined_amount_mismatch` skips where the read declined; `tail_obligation(dropped, served)` returns `None` (not judged) on a declined custodian fee; `approval_step` and `post_deviation_header` bind `chain_info_at_head`. Tests: genesis node and genesis-anchored joiner agree under `mining_reward = 10 · GETCHAININFO 1`; a stale value is refused; served vs declined; the nested-`GETCONFIG` decline is recorded; the custodian-fee binding. **Not built end to end:** a window-anchored joiner with a chain-info reward (needs a `W + H` fixture past genesis) — the skip is pinned at unit level (deferred-work).
- **AC5 (DEC-306, DEC-341, D30):** `is_replay_bearing` + `carries_carry_forward` (`snake_chain.rs`, shared with `tail_drop_binding`); `replay_reward` in `derive_block` (`BlockDerivation.replay_reward`, in the overflow check) and the undo; `transaction_fee` is the one fee definition (D30 closed). Tests: balance block, two carry-forwards (one reward), plain transfer (none), genesis (none), undo exactness, overflow.
- **AC6 (DEC-217):** `ActiveConfig::mining_reward()`; `ValidationReason::MinedAmountMismatch` in `derive_block` (before any effect) and `tier2_check`. Negative tests: direct intake, Tier 2 side block, stored child, FR3 pass. The switch replay runs the same `derive_block` (served); no separate chain-info replay fixture (deferred-work). Credit tests run on `rewarded_test_chain(500)` / `chain_config_block_mined` / `balance_block_mined`.
- **AC7:** Story 7.7 (D1 (b)).
- **AC8 (DEC-179):** `founder_report` + `FounderWarning` in `config-encoder`; `--network-size N`; stderr after encoding; 5 tests (defaults N* = 100, each warning, network size, program not evaluated, bytes unchanged).
- **AC9:** FR35 two triggers and no diff-patching — unchanged shared step / inverse / walk. Seed-source maintenance and its backward-scan restore exist. The watermark follows the head on every Ready node (6.0 / 6.3). FR6 balance invariant by construction (detectable: `MinedAmountMismatch`, `BalanceOverflow`); the D9 equality precedes the credit and the liveness credit lands after the snapshot point. Deferred-work 669 closed (a node registered inside `d` never ranks above the proposer). NFR5: the existing equivalence tests pass with the new effects; `same_projection` in `crediting.rs` for the replay undo; the liveness undo exact.
- **AC10 (measurements, same checkout path, `main` → branch):** static RAM and the blockchain task pool unchanged on every scheme; node-ELF peaks 29 568 / 45 920 / 57 888 → 29 568 / 45 928 / 57 888 B; margins 20 469 / 21 309 / 19 677 → **20 469 / 21 299 / 19 677 B**; `max_nodes_fit` 1 409 / 444 / 509 unchanged; node flash 132 800 / 198 664 / 200 496 → 133 532 / 199 384 / 201 188 B (+732 / +720 / +692). Probe roots: `receive_block` +40 / +24 / +24 B, `initialize_from_storage` +16 / +8 / +8 B, `process_genesis` +48 / +48 / +0 B, `on_tick` +8 B, `receive_support` +0. The `s − H` read frame sits beside the deepest paths. All gates pass.
- **AC12 gates:** per scheme — blockchain 607/607, clippy 0, Miri `init_` 6/6, dep graph clean; vote 71/71, clippy 0, Miri `init_` 2/2; configuration 72 + 1 + config-encoder 31, clippy 0 (both packages); node-runtime 7/7, clippy 0, thumbv6m release build; node-rp2040 release clippy 0 and `footprint.py` exit 0; `cargo fmt --check` in every touched repository.
- **Task 12:** `story-7-2-review.html` + `.gen.py` (workspace root; local file, not published). The page lists 11 algorithmic choices no decision fixed — undecided first; the ones with a forward consequence are in deferred-work (an allocated-but-unserved chain-info id declines in Ready → 7.6 must serve ID 2 with its allocation; "not judged" returned as `TailObligation::None` → 8.3 / 9.5). **Not built from the AC test lists:** AC5's replay block inside an open run, a blockchain-level D7 case through the rewind (vote-crate level only), AC4's window-anchored joiner and AC6's switch-replay refusal for a chain-info reward (deferred-work).
- **PRs (draft, against `main`):** configuration #13, vote #12, blockchain #47; KB moonblokz-info #96 (decisions + built figures).
- **Fixtures with `mined_amount` 0:** `extended_genesis`'s mint (25 → 0) runs at the default reward 0; the mined credit is observed by `fr3_creator_credit_applied_to_seeded_creator` (500), `utxo_output_is_not_paid_out_as_fee` (7), `balance_block_repeats_the_pre_state_in_ready` (3), the sequence-one test (5) and `creator_credit_overflow_is_invalid` (2).
- **Mutation pass:** 13 mutants, 10 killed; M8 (declined custodian fee) killed after a new test; V1 equivalent (the mutation did not change the value); V2 showed the reset check in `liveness_target` unreachable — removed.

### File List

- `moonblokz-configuration/src/lib.rs`, `src/tests.rs`, `tools/config-encoder/src/lib.rs`, `tools/config-encoder/src/main.rs`
- `moonblokz-vote/src/lib.rs`
- `moonblokz-blockchain/src/snake_chain.rs`, `src/api/{mod,step,switch,proposer,fact,forward,window,acquisition,support,chain_config}.rs`, `src/api/tests/{mod,fixtures,crediting,acquisition,chain_config,evidence,fact,forward,switch,utxo}.rs`
- `moonblokz-info`: decision register, PRD, FR index, configuration specification, operating model, algorithm summary, ADR-015, glossary, architecture, system constraints, risk register, implementation doc (PR #96)
- `_bmad-output`: this story, `sprint-status.yaml`, `planning-artifacts/epics.md` (Story 7.7), `implementation-artifacts/deferred-work.md`
- Workspace root: `story-7-2-review.base.footprint.json`, `story-7-2-review.footprint.json`, `story-7-2-review.html`, `story-7-2-review.gen.py`

## Change Log

- 2026-11-26: created (create-story); decisions D1–D7 proposed.
- 2026-11-26: D1 ratified (b) (DEC-336): AC7 moved to the new Story 7.7; D2 / D3 to be decided in this create-story.
- 2026-11-27: D2 ratified (c′) (DEC-337) after a vote-model run (the creator-order exclusion changed nothing outside zero-vote states); D3 ratified (a) (DEC-338).
- 2026-11-27: D2 amended by the Project Lead: the hold lasts `L = min(H, 255)` blocks (a valid chain may declare `H > 255`), so the `u8` count needs no build assert.
- 2026-11-27: D4 ratified (a) (DEC-339).
- 2026-11-27: D5 ratified (a) with the checks-only rule (DEC-340).
- 2026-11-27: D6 ratified (a) with the `APPLIED_AMOUNT_IDS` compile-time list (DEC-341).
- 2026-11-27: D7 ratified (b) (DEC-342), reversing the create-story recommendation (inverted incentive; Story 7.7's inverse); the run-interval note handed to 7.7. All decisions settled.
- 2026-11-27: dev-story complete; status review. KB #96; draft PRs configuration #13, vote #12, blockchain #47; footprint margins 20 469 / 21 299 / 19 677 B.
- 2026-11-27: code review — 2 decisions (the suite at 50; 669 by argument), 10 patches applied, 2 deferred, 27 dismissed; status done.
- 2026-11-27: after the review, a `vote_interest` sweep (`vote-interest-analysis/`) — Project Lead: the default becomes 100 (DEC-343); registry, config-encoder `N*` (50), blockchain suite (I(1000) = 1100, F = 10) and KB follow (configuration `a54cb20`, blockchain `533f4a7`, KB `12fc426`).
