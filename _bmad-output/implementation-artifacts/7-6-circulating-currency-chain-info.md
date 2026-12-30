# Story 7.6: Circulating Currency as a Chain-Info Value (FR34, FR56; FR12, FR36, FR51, FR54, FR58, FR71; DEC-192, DEC-212, DEC-304, DEC-317, DEC-340)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 RATIFIED (a) → DEC-384 (Project Lead, 2026-11-29); D2 RATIFIED (a) → DEC-385, D3 RATIFIED (a) → DEC-386, D4 RATIFIED (f) → DEC-387, D5 RATIFIED (a) → DEC-388 (Project Lead, 2026-11-30). All decisions settled.** Register numbers on ratification: D1 → **DEC-384**, D2 → **DEC-385**, D3 → **DEC-386**, D4 → **DEC-387**, D5 → **DEC-388**. **DEC-383 is reserved for Story 7.8** (sprint-status, 2026-11-29); the register's maximum is DEC-382 / O-049 (verified), DEC-389 records Story 7.9 (Project Lead, 2026-11-30), so the next free numbers are **DEC-390** and **O-050**. Dev-story starts with Task 0 (the KB PR).
> - **D1 (a), DEC-384 (RATIFIED)** one per-block currency delta, computed from bytes by **one** function that the commit adds, the undo subtracts and the below-head walk subtracts: `+ mined_amount + replay reward` (non-exempt blocks) `+ FR54(d) genesis amount + Σ outputs of zero-input complex transactions − Σ registration_price − Σ set-bit amounts of block s − W`. The tail term follows the **logical** window (`dropped_by_extension`), never the physical tail.
> - **D2 (a), DEC-385 (RATIFIED)** the total is maintained in every complete projection (Ready, a genesis-anchored FR3 pass, genesis), from 0 before block #0. A window-anchored pass does not maintain it: its exact seed checks recount it at the step's tip, statelessly. Every Ready entry recounts it inside `establish_snake_chain_window`'s existing window walk, at no extra read cost. No static validity flag.
> - **D3 (a), DEC-386 (RATIFIED)** below the live position, the value is that position's total minus the D1 deltas of at most `H` blocks, walked per evaluation. No carried or memoised value: this amends DEC-317's "carried" and its "in the FR3 pass read in-step". A walk read failure is local at every site, never evidence.
> - **D4 (f), DEC-387 (RATIFIED)** the total is kept internally as a `u128` with checked arithmetic (it cannot overflow within the chain's lifetime, so a failed operation is an impossible state, a local error); every value exposed (the subgroup seeds, chain-info ID 2) is `min(total, u64::MAX)`. Never a validity condition, never wrapping. +8 B static RAM.
> - **D5 (a), DEC-388 (RATIFIED)** (added 2026-11-30) `vote_seeded_below` also answers true for every node when `p − W ≥ a + H`. FR50 gives each node a seed event in `[p − W, p − 1] ⊂ [a + H, p)`, whatever the current seed-source pointer says. This makes DEC-262's "always exact by `p − 1 ≥ a + H + W − 1`" true; today a balance replay inside the deviation run moves the pointer to `≥ p` and the check falls back to trusted. With Story 7.9 (the pre-Ready exact re-check) it is an optimization for segments longer than `W + H`.
>
> **Baselines (2026-11-29, `main`, all 7.5 PRs merged and branches deleted):**
>
> | Repository | `main` |
> |---|---|
> | `moonblokz-blockchain` | `2c44778` |
> | `moonblokz-configuration` | `529ca62` (chain-info ID 2) |
> | `moonblokz-chain-types` | `aa14006` (untouched) |
> | `moonblokz-vote` | `f03bf82` (untouched) |
> | `moonblokz-mempool` | `b69f8fd` (untouched) |
> | `moonblokz-node-runtime` | `7d4ce4d` (build / gates only) |
> | `moonblokz-node-rp2040` | `d9128ba` (build, clippy and footprint only) |
> | `moonblokz-info` | `9023f84` |
>
> - Footprint baseline (Story 7.5 final): node peaks 29 656 / 46 360 / 58 008 B; margins 20 938 / 22 082 / 20 898 B (schnorr / `bls-min-sig` / `bls-min-pk`). Re-measure `main` first, from the same checkout path (memory: footprint same-path compare).
> - Tests on `main`: blockchain **713** under `schnorr` (`cargo test --lib --no-default-features --features schnorr,block-size-2016`, measured 2026-11-29; the sprint log says 714, so count every scheme before the change).

## Story

As a blockchain-module developer,
I want the circulating currency (every node balance plus every available UTXO amount inside the active-chain window) kept as one consensus-exact running total (an exact `u128`, exposed as a `u64` clamped at `u64::MAX`, D4), readable at any position the subgroup seeds need and exposed to chain programs as chain-info identifier 2,
so that the approval and twin-verdict subgroup seeds stop running on the fixed stub before Story 8.5 enables support emission (DEC-212), and a chain's programs can tie rewards, fees or other parameters to the money actually in circulation (FR56, DEC-192, DEC-304).

## Context

What the source has today (`main` above). Findings from the create-story code sweep.

- **The stub.** `approval.rs` `CIRCULATING_CURRENCY_STUB: u64 = 0` (re-exported in `api/mod.rs`). `api/proposer.rs` `circulating_currency_at(&self, _idx: u32) -> u64` returns it. `idx` is a block-table slot (a `parent_ref`), documented as "the currency after the block at `idx`".
- **The callers** (every one passes a position below the live one, never more than `H` below it):

  | Site | Index passed | Projections stand at | Depth |
  |---|---|---|---|
  | `api/proposer.rs` `rank_subgroup`, from `ranked_subgroup` / `open_approval` (Ready) | `d.parent_ref()` = `p − 1` | the active head | `≤ H` (`p + H > S_head`); `0` when the head is `p − 1` |
  | `api/support.rs` `in_subgroup_at`, from `evaluate_support` (emission) and `on_chain_support_holds` (FR26 support intake, **once per support message**) | `x` / `d`'s parent = `p − 1` | the active head | `≤ H` (`F = max(F, S_head − H)`, `p > F`; intake defers at `s_head − p ≥ h`) |
  | `api/fact.rs` `fact_subgroup_holds` (twin seed, rule 6), from `judge_twin_fact`: Ready extension, switch walk, FR3 pass | `P = ancestor_at(tip, s − 1)` | the fact block's parent `tip` (its pre-state) | `≤ H − 1` (`q < s + H`) |
  | `api/evidence.rs` `evidence_members` → `rank_subgroup`, from `judge_evidence` / `judge_evidence_step`: Ready extension, switch walk, FR3 pass | `d`'s parent = `p − 1` | the evidence block's parent `tip` | `≤ H` (`run_rules`: evidence `≤ p + H`) |

  - **Ordering trap:** `judge_evidence` ranks the subgroup (step 1–2) **before** its vote rewind (`vote_projection`, step 3). That rewind undoes the vote engine only (`vote_step`), never balances or bits, so it gives no currency at `p − 1`.
  - **A window-anchored FR3 pass runs these seed checks exactly.** It does so when `p − W ≥ a` and DEC-262's seed conditions hold, or `s − W ≥ anchor` for the fact rule. The chain-info source declines there (DEC-340), but a seed is not a chain-info read and cannot be skipped. DEC-262's condition implies every registered node's balance is seeded at `p − 1`: a seed source implies `is_seeded` (`api/acquisition.rs` `vote_seeded_below`).
- **Value effects in the step** (`api/step.rs` `derive_block` / `apply_transaction` / `apply_complex` / `commit_block`; inverse `api/switch.rs` `undo_committed_block`). `node_info` `credit` / `debit` are `wrapping_add` / `wrapping_sub`; overflow is guarded per node in the step.
  - **Transfer:** the initializer pays `amount + fee`, the receiver gets `amount`, the creator gets `fee`. Net 0.
  - **Registration:** `registration_price` is **a field of the transaction bytes**, checked equal to ID 24 at the pre-state (DEC-312, skipped where declined). It is debited with the fee and credited to nobody: **a burn**. The new node starts at 0.
  - **Complex with inputs:**
    - balance inputs are debited;
    - UTXO inputs clear their bits; the declared `ui.amount()` must equal the referenced output (DEC-131), checked in complete projections;
    - UTXO outputs: `commit_block` sets the block's own bits `0..utxo_outputs`;
    - balance outputs are credited;
    - the fee `Σ in − Σ out` goes to the creator.

    Net 0.
  - **Zero-input complex (FR51 carry-forward):**
    - accepted at Tier 1 with ≥ 1 output (DEC-308) and exempt from the sum rule;
    - fee 0, exempt from the fee policy;
    - its UTXO outputs get bits and its balance outputs are credited;
    - **nothing binds its amounts to the dropping block**: `snake_chain` `tail_drop_binding` checks the kind only; content equivalence is Story 9.5;
    - intake refuses it, so only creators insert one.

    **Today it is an open mint.**
  - **Balance (2), chain-config (3), evidence (4), twin fact (5) blocks:** no value effect besides the creator credit. In a non-complete pass a balance block seeds only owners not yet seeded (`seed_node`). An already-seeded owner's entry is compared, and a mismatch is `BalanceSnapshotMismatch` (`derive_block`, D9).
  - **Creator credit** (`commit_block`, gated `!is_fr36_exempt(view) && is_seeded(creator)`): `mined_amount` (header `u32`) + fees + `replay_reward(&chain_config, view)` (ID 28, literal-only, DEC-341).
    - The undo **re-reads** the replay reward from the configuration. It is safe because the parameter is literal and the configuration is locked under a committed block (`held_chain_config_content`).
    - Fees are recomputed from bytes by `fees_and_utxo_outputs`, which shares `transaction_fee`.
    - `mined_amount` is credited even where its `mining_reward` check was skipped (DEC-340).
  - **Genesis #0** (`api/genesis.rs` `genesis_block_zero`): a registration of node 0 with price 0, plus the transfer `0 → 0` of `initial_total_network_currency` with `debits = false`. That credit **is the mint** (FR54(d)). Blocks #0 and #1 are FR36-exempt. A genesis-anchored FR3 pass re-applies #0 through the same step.
  - **No running total exists, and nothing sums balances** (`node_info` has per-node accessors only). Closest pattern: `active_branch_value`.
    - It is added at `promote_head_extension` / `promote_replayed` and subtracted with `checked_sub` before the infallible undo effects.
    - It is summed by the FR3 walk and reset at every re-entry and recovery site.
    - It sums `seq > S_tail` (W − 1 blocks), **not** the window, so do not reuse its tail arithmetic.
- **Window tail and bits** (`api/window.rs`, `api/forward.rs`, `snake_chain.rs`):
  - The window is `[S_tail, S_head]`, `W` blocks. `dropped_by_extension(head, tail, w)` gives block `S_head + 1 − W` wherever the walk stands: the physical tail, or a horizon block mid-switch. It returns `None` while `S_head + 1 < W`.
  - **The tail advance changes no bit.** `advance_snake_chain_tail` is RAM only, and the dropped block keeps its bits until `release_beyond_horizon` deletes its entry.
  - Block `s − W`'s bits are frozen from step `s` until `s` is undone, because `utxo_outside(b, s, W)` refuses spends from `b ≤ s − W`.
  - **On a switch nothing re-enters physically.** The undo never moves `snake_chain_tail_idx`. Mid-switch, `invert_complex` re-sets spent bits below the physical tail, and a replayed block at `s'` can spend from `[s' − W + 1, S_tail − 1]`.
  - Only the **logical** window `[s − W + 1, s]` keeps the total exact on every path.
  - Retention in Ready is `[S_head − W − H + 1, S_head]`. `switch_admitted` requires `ancestor + 1 − W ≥ root`, so every `s − W` an undo or walk needs is retained; a failed read is local.
  - FR51 / DEC-330: `tail_obligation(dropped, served)` reads the dropping block once (`dropping_block_carries_output_above`), and only when its class is `Utxo` (set bits) and the custodian-fee read was served. It sums nothing; it answers `any(available && amount > fee)`.
- **Chain-info** (configuration `src/lib.rs`, blockchain `api/chain_config.rs`):
  - In the configuration crate: `pub mod chain_info { REGISTERED_NODE_COUNT = 1 }`, `CHAIN_INFO_ARITY: [u8; 1] = [0]`, and a length assert by name. The VM host dispatches `GETCHAININFO` through `chain_info_arity`; config-encoder, vm-asm and vm-dis know no names.
  - The only source in the blockchain is `ProjectionChainInfo { registered_node_count: Option<u64>, declined: Cell<bool> }`, a snapshot taken when it is built:
    - `projection_chain_info(served)` builds it from `registered_count(served)`, and `chain_info_at_head()` = `projection_chain_info(self.is_ready())`;
    - the step snapshots `BlockDerivation.chain_info_count: Option<u64>` at the pre-state (`registered_count(projection.complete)`), which `fee_out_of_policy` / `registration_price_mismatch` rebuild;
    - FR14 intake uses `registered_count(true)` at the head's post-state;
    - side-block Tier 2 passes `None` / `false`.
  - **Deferred-work (7.2 review, owner 7.6):** an allocated but unserved identifier declines even in Ready. **Allocate ID 2 and serve it in the same change.**
- **Ready entry** (`window.rs` `establish_snake_chain_window`): root walk, `reclaim_out_of_bound`, trim, `raise_floor`, `build_active_set()`. `build_active_set_over(top, bottom)` already reads every window block once (`view_retained`), so a recount can share that loop. Genesis and the DEC-205 re-entry use the same spine.
- **Tests that hard-wire the stub or currency 0:**
  - `api/tests/proposer.rs` `expected_members_at`, `expected_members_rs`;
  - `api/tests/support.rs` `only_the_m_smallest_node_values_endorse`, `only_a_support_from_the_m_smallest_is_accepted` (`subgroup_seed(6, CIRCULATING_CURRENCY_STUB, 4)`);
  - `api/tests/fact.rs`: three literal `twin_seed(_, 0, _, _)` calls with no stub name, easy to miss.

  Evidence tests build through `build_evidence_block` and follow automatically. Fixture genesis currency: `fixtures.rs` `CURRENCY = 1_000_000_000`.
- **Sizes.** `W = 500`, `H = 50` by default (IDs 21 / 30). Blocks with UTXO outputs are type-1 blocks with complex transactions, at most `AVAILABLE_UTXO_BYTES · 8 = 32` outputs each. One block read is a `[u8; MAX_BLOCK_SIZE]` buffer (DEC-136: never two in scope at once).

## Acceptance Criteria

**AC1 — The per-block delta (D1), one definition.**
- A pure function in `api/step.rs` (name it, e.g. `currency_delta`) returns `(added: u64, removed: u64)` for a block from its view, its `replay_reward` and the dropped block's unspent sum.
  - **added:**
    - `mined_amount` + `replay_reward(&chain_config, view)` when `!is_fr36_exempt(view)`;
    - the `initial_total_network_currency` transfer of a genesis block #0 (FR54(d), keyed on the same `is_genesis_zero` predicate the step uses);
    - the amounts of every output (UTXO and balance) of every zero-input complex transaction.
  - **removed:**
    - Σ `registration_price` of the block's registrations (genesis #0's is 0);
    - `dropped_unspent`: Σ amounts of the set available-UTXO bits of block `s − W` (`dropped_by_extension` on the extension and on the switch replay; `marked[…]` in the FR3 pass; nothing while `s < W`).
- Transfers, complex transactions with inputs, and fees contribute nothing (net 0, stated in the doc with the reason).
- The function assumes a complete projection (every actor seeded), the only place D2 maintains the total.
- **Apply:** `commit_block` adds `added`, subtracts `removed` (`u128`, checked, D4), in its infallible tail beside the creator credit, only when the derivation says the total is maintained (D2).
- **Undo:** `undo_committed_block` subtracts `added` and adds `removed`, from the same function. The replay reward is re-read as the existing debit does (same literal, locked configuration).
- **Intake never moves it:** FR14's dry-run (`apply_transaction` / `invert_transaction`) does not touch the total; the update lives at the block level only.
- **The dropped block's sum (DEC-136):**
  - read before the block's own view exists, in its own frame: one read of `s − W` only when its RAM bits show a set bit (`has_available_utxo`), otherwise no read;
  - on the head-extension / switch-replay / FR3-pass paths, share the read `tail_obligation` already makes: one helper returns both the obligation's "any unspent output above the fee" and the unspent sum, so no step reads `s − W` twice;
  - when `tail_obligation` does not read (class `SeedSource` / `ChainConfig`, or the custodian-fee read declined), the helper still reads for the sum if a bit is set;
  - on the undo, read in `undo_active_head` before `undo_committed_block`'s buffer (the `liveness_candidate` / `hold_exit_slot` precedent);
  - a failed read is a local failure on every path (`Extension::Local`, the switch restores, the pass reports `StorageRead`).
- The carry-forward term follows from DEC-304's definition and is no new rule. A carry-forward adds its outputs and the drop removes the dropped unspent outputs, so the net burn is `k · custodian_fee` plus the discarded ≤-fee outputs. Until Story 9.5 binds the amounts (FR51 (iii)), a carry-forward's outputs enter whatever they are: the total reports the chain. State it in the doc and in the 9.5 note (Task 8).

**AC2 — Where the total is valid and maintained (D2).**
- `Blockchain` gains `circulating_currency: u128` (16 B, D4; `init`, `new`, `init_sets_expected_defaults`, `init_is_equivalent_to_new`). No validity flag in static RAM.
- **Maintained in every complete projection:**
  - Ready head extension, switch walk (commit, undo, restore), genesis: `Projection::COMPLETE`;
  - a genesis-anchored FR3 pass (`complete = genesis_anchored`).

  The genesis path and a genesis-anchored pass set it to 0 before block #0, whose delta is the mint. `derive_block` copies `projection.complete` into the derivation (e.g. the dropped sum as `Option<u64>`, `None` = not maintained), and `commit_block` follows it.
- **A window-anchored pass does not maintain it:** the derivation says `None`, and the value is meaningless until the Ready entry.
- **Ready entry recount** (`establish_snake_chain_window`, after the trim): `circulating_currency = Σ balances of nodes 0..=max_known_node_id + Σ set-bit amounts over [S_tail, S_head]`.
  - Folded into `build_active_set`'s existing window walk, so it adds no read: that walk already reads every window block.
  - Every Ready entry runs it: genesis, every FR3 pass (it equals the maintained value after a genesis-anchored one), the DEC-205 re-entry.
  - One shared helper, the "recount at `top`", sums one block's set-bit amounts from a view (the `carries_output_above` pattern: one read per block, not per output).
  - After a window-anchored pass the balance half relies on every registered node being seeded at Ready. FR50 coverage is assumed by every Ready projection today (`Projection::COMPLETE`), and its content binding is Story 9.3. Say so in the doc rather than adding a check.
- **In-pass exact seed checks on a window-anchored pass** (evidence `p − W ≥ a` plus DEC-262's seeds; fact rule `s − W ≥ anchor` plus seeds):
  - recount at the step's tip (Σ balances + Σ set bits over `[tip − W + 1, tip]`, at most `W` reads), then D3's walk down to the requested position;
  - store nothing;
  - DEC-262's condition guarantees every balance is seeded at the tip and every block in that range lies in the segment.
- **The epics' "how an unservable position is signalled to the subgroup":** no signal is needed. In a window-anchored pass every seed check is either in DEC-262's trusted zone, where the check returns before the subgroup (and so the currency) is computed, or in its exact zone, where the recount at the tip is exact. A Ready node is always maintained. State this in `circulating_currency_at`'s doc.
- Every reset site (`reenter_collecting`, FR5 recovery, pass abort, restart) needs no reset: the next Ready entry recounts. Say so in the field doc.

**AC3 — The value at a position below the live one (D3).**
- Replace the stub with `circulating_currency_at(&self, top: u32, idx: u32) -> Option<u64>`: the internal `u128` walk, exposed as `min(value, u64::MAX)` (D4).
  - `top` is where the live projections stand: the active head in Ready, the step's `tip` on the extension / walk / pass.
  - It returns `circulating_currency − Σ_{s = seq(idx)+1 ..= seq(top)} delta(s)` (`u128`, checked: a failure is local, D4), walking `ancestor_at(top, s)` down. Per block: the block's own read and, when its `s − W` has a set bit, that block's read, sequentially and never nested (DEC-136), in its own `#[inline(never)]` frame.
  - `idx == top` costs nothing.
  - `None` on a failed read or a missing ancestor.
- On a window-anchored pass the walk's start value is AC2's recount at the tip.
- **Every caller maps `None` to its local failure, never to evidence:**
  - `rank_subgroup` must stop returning `None` for "currency unreadable", because `evidence_members` maps a `None` from it to `EvidenceSubgroup`. Distinguish "empty `A'`" from "local" (e.g. `Result<Option<usize>, ()>`);
  - `in_subgroup_at` → `None`;
  - `fact_subgroup_holds` → its local error;
  - `ranked_subgroup` → `None`.
- Pass `top` at each site: `rank_subgroup` from `ranked_subgroup` (active head) and from `evidence_members` (`tip`); `in_subgroup_at` (active head, at both callers); `fact_subgroup_holds` (`tip`).
- Remove `CIRCULATING_CURRENCY_STUB`, its re-export and both stub docs (`approval.rs`, `proposer.rs`).
- No value is carried with an approval accumulator, a twin round or a support (D3). Opening, emission and intake each walk.

**AC4 — Chain-info identifier 2 (FR56, specification §4.6).**
- **Configuration:**
  - `chain_info::CIRCULATING_CURRENCY: u8 = 2` (doc: every balance plus every available UTXO amount inside the active-chain window, `u64`, DEC-192 / DEC-304);
  - `CHAIN_INFO_ARITY = [0, 0]`, its length assert against `CIRCULATING_CURRENCY`;
  - `an_unallocated_chain_info_identifier_is_declined` loops `[0, 3, 255]`, and a new test reads ID 2 (arity 0) through a source;
  - config-encoder: a test that `GETCHAININFO 2, 0` is accepted (it validates through `chain_info_arity`; ID 9's refusal test stays).
- **Blockchain:**
  - `ProjectionChainInfo` serves `CIRCULATING_CURRENCY` from a snapshot `Option<u64>` beside the node count (one constructor taking both, e.g. a small `ChainInfoSnapshot`);
  - `projection_chain_info(served)` = `served.then_some(min(self.circulating_currency, u64::MAX))` (D4: the clamp, one helper shared with the seed);
  - the step's pre-state snapshot (`BlockDerivation.chain_info_count`) widens to carry both values, at `derive_block` (pre-state, before the commit adds this block's delta);
  - FR14 intake takes the head's post-state;
  - side-block Tier 2 declines both.
- **Where it is served (rule 5):**
  - in Ready at the head's post-state and in the per-block step at the pre-state;
  - in a genesis-anchored pass;
  - declined at every position of a window-anchored pass (DEC-340), at side-block Tier 2, and in Collecting / Processing.

  `served` implies maintained (AC2), so a served read is always exact.
- No consumer reads ID 2 inside the blockchain today. Checks-only (DEC-340) binds any future consumer: a program reading it may feed a check, never an applied amount. No change to `APPLIED_AMOUNT_IDS`.

**AC5 — The equivalence and consensus properties (epics 7.6 AC2 / AC3).**
- **Exact inverse:** after any sequence of head extensions, switches (committed and restored) and undo, `circulating_currency` equals a test-side recount: Σ balances + Σ set-bit amounts over the logical window `[S_head − W + 1, S_head]`. Use an independent test helper that reads blocks, not the production helper.
- **Genesis-anchored node ≡ window-anchored joiner:**
  - one test builds a chain past `W + H` (small-`W` fixture, hand-built FR50 balance replays covering every node, and at least one UTXO output spent, one left unspent inside the window, one dropped unspent);
  - the joiner receives only the retained segment (FR3 window-anchored pass, Ready);
  - both read the same `circulating_currency` and the same chain-info ID 2 value at the same head;
  - both rank the same subgroup for a deviation at the head.
- **Below-head:** for every `idx` within `H` below the head on that chain, `circulating_currency_at(head, idx)` equals the total the genesis node held when `idx` was its head (recorded while extending).
- **Bit-identical across paths:** the head extension, the switch replay and the FR3 pass give the same total for the same block sequence (`assert_same_state` gains the field).

**AC6 — Tests** (new `api/tests/currency.rs` unless noted).
- **Delta per kind:**
  - transfer (0);
  - registration (−price);
  - complex with inputs (0, fee to creator);
  - carry-forward (+outputs, UTXO and balance);
  - balance, chain-config, evidence and fact blocks (+`mined_amount` only; + replay reward for replay-bearing);
  - genesis #0 (+initial currency, and #1 exempt).
- **Tail:**
  - no drop while `s < W`;
  - the drop of a block with partly spent outputs removes only the set bits' amounts;
  - a block whose bits are all clear removes 0 with **no read** (counted with the existing read counter);
  - the drop of a seed-source or chain-config block that also has set bits;
  - the obligation's read is shared (one read per step, counted);
  - a mid-switch replay at `s'` drops horizon block `s' − W` (the logical tail), and the total after the commit equals the recount.
- **Inverse:** undo after each kind restores the total. A switch over a carry-forward and a dropped block restores it exactly. A restore (failed switch) leaves it unchanged.
- **Intake:** a full FR14 dry-run leaves the total untouched.
- **D2:**
  - the genesis path and a genesis-anchored pass maintain from 0;
  - a window-anchored pass recounts at the Ready entry (and only then: no maintenance before);
  - an exact in-pass evidence check on a window-anchored pass recounts once at the tip and agrees with the genesis node (extend `a_window_anchored_pass_checks_its_exact_zone`);
  - a trusted-zone check reads nothing for the currency.
- **D3:**
  - `circulating_currency_at` at depth 0 (no read), 1 and `H`;
  - a read fault mid-walk (`FaultyStorage.failing_read_slot`) gives the local failure at each site: `judge_evidence` → `StorageRead`, not `EvidenceSubgroup`; `in_subgroup_at` → `None`; the fact rule's local error.
- **Seeds:**
  - the stub tests take the real value (expected-member helpers get a currency argument, read via `circulating_currency_at`);
  - the three literal-0 `twin_seed` calls in `fact.rs`;
  - a test that a different currency at `p − 1` (a registration burn in an otherwise identical chain) changes the ranked subgroup.
- **Chain-info:**
  - served at the head in Ready, in the step's pre-state (a `mining_reward` program reading `GETCHAININFO 2` is checked against the pre-state value), and in a genesis-anchored pass;
  - declined in a window-anchored pass, at side-block Tier 2 and in Collecting.
- **D4:** a chain whose total crosses 2⁶⁴ (a hand-set genesis amount near `u64::MAX` plus mined blocks): the internal `u128` stays exact through apply, undo and the walk; the seed and ID 2 read `u64::MAX` (clamped) and never a wrapped value; no block is refused for it.
- **D5** (`api/tests/evidence.rs`): a window-anchored segment longer than `W + H` with an evidence block at `p ≥ a + W + H` whose run carries a balance replay re-listing a node:
  - before the fix the check is trusted;
  - after it the check is exact (a junk `supporter_vote_sum` is refused, a real one verifies, the aggregate is verified once);
  - in `[a + W, a + W + H)` the pointer-based behaviour is unchanged (`a_window_anchored_pass_checks_its_exact_zone` stays green).
- **Mutation pass** (memory: back up, byte-compare, restore with a fresh mtime; parse `cargo test` without `-q`). Targets:
  - each term of the delta and each sign;
  - the `s < W` guard;
  - the logical vs physical tail;
  - the no-read RAM pre-check;
  - the maintained gate;
  - the Ready-entry recount;
  - the walk bounds (`seq(idx) + 1 ..= seq(top)`);
  - the local-vs-evidence mapping;
  - the served gate of ID 2.

**AC7 — Measurements** (`footprint.py --scheme S --json`, `main` then branch, same checkout path).
- Static RAM: `Blockchain` +16 B (`u128`, D4; alignment may differ on thumbv6m, report it). The `ProjectionChainInfo` / `BlockDerivation` snapshot is +8 B, transient.
- Stack:
  - the walk's frame (one `MAX_BLOCK_SIZE` buffer) under `rank_subgroup` / `in_subgroup_at` / `fact_subgroup_holds`;
  - the dropped-sum frame beside `tail_obligation`;
  - the pre-read in `undo_active_head`.

  The node peak should not move (the node does not call `receive_block` or the seed paths yet). If it does, report the path.
- Flash delta per scheme.
- Host timing (release): one Ready-entry recount at `W = 500` with 32 set bits in every window block, and one walk at depth `H = 50` with every `s − W` read. The RP2040 figures go to the Epic 12 radio story's timing list (deferred-work).
- If a scheme fails a gate: stop and report the numbers to the Project Lead. Record in the Completion Notes and `story-7-6-review.footprint.json`.

**AC8 — Gates.** Per scheme S ∈ {`schnorr`, `bls-min-sig`, `bls-min-pk`}, under `bash -c` (memory: zsh word splitting):
- `moonblokz-configuration`: `cargo test --no-default-features --features S,block-size-2016`, `cargo test -p moonblokz-config-encoder --no-default-features --features S`, clippy `--all-targets -D warnings`.
- `moonblokz-blockchain`:
  - `cargo test --lib --no-default-features --features S,block-size-2016`;
  - clippy `--all-targets` (same features) `-D warnings`;
  - `cargo +nightly miri test init_` from inside the repository (the new field is written by `init`);
  - `cargo tree -e normal | grep -iE 'embassy|alloc'` empty.
- `moonblokz-node-runtime`: tests and the thumbv6m release build. `moonblokz-node-rp2040`: release build, clippy, and `footprint.py --scheme S` exit 0.
- `cargo fmt --check` in every touched repository.

**AC9 — Knowledge base.**
- **Task 0 PR:** the ratified D1–D5 (DEC-384..388) and every divergence in Dev Notes.
- **At dev-story, built statuses:**
  - DEC-192 (7.6 part), DEC-212 (closed: the stub is gone), DEC-304, DEC-317 (as amended by D3);
  - operating model §6 "Circulating currency";
  - FR digest FR12 ("a fixed-value stub until Story 7.6" → built) and FR56 (chain-info registry ID 2);
  - specification §4.6 registry row 2 (the paragraph becomes the row) and its "consumers bound today" paragraph;
  - ADR-015 (no change in substance; check the built note);
  - architecture §7.1 / §7.2 RAM row "Circulating currency" (built) and the `Blockchain` field list;
  - deferred-work closures: `ProjectionChainInfo` ID 2 (7.2 review), the stub mentions;
  - the epics 8.5 precondition note (met).
- Run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` after setting the story `done`; no finding may name 7.6.

## Decisions

**§0.1 (DEC-139) checks:**
- **Ratified principles touched:**
  - DEC-192 (the seed's `circulating_currency(p − 1)`, consensus-relevant, per-block with its FR23 inverse);
  - DEC-304 (the in-window definition, one running total, one window scan, no amount cache);
  - DEC-317 (below-head derivation within `H`);
  - DEC-212 (the stub until 7.6, before 8.5);
  - DEC-262 (exact / trusted evidence checks in a window-anchored pass);
  - DEC-340 / specification §4.6 rule 5 (where chain-info is served; checks only);
  - DEC-341 (replay reward literal-only);
  - DEC-136 (one block buffer at a time);
  - the 6.6 D4 rule (no working copies, no mirrored logic);
  - system-constraints §0 (only needed code and state).
- **Incremental mechanism kept:** the total rides the shared per-block step (`commit_block` / `undo_committed_block`), the same three paths every projection uses. The dropped block's read is shared with the FR51 obligation's. The Ready-entry recount shares `build_active_set`'s existing window walk.
- **Event-time information before new state:**
  - every term is in the applied block's bytes or the dropped block's bits plus bytes;
  - nothing is cached per block (DEC-304's rejected `u64` per `BlockEntry`);
  - new state: one `u128` field (16 B, D4; 8 B were budgeted in architecture §7.1 / §7.2 and system-constraints §3.4 since 2026-10-28);
  - no flag, no memo.
- **Existing carriers checked** (memory: option analysis):
  - `tail_obligation` already reads `s − W` when it has set bits;
  - `build_active_set_over` already reads every window block at the Ready entry;
  - `parent_set_correction` already reads up to `H` horizon headers per support evaluation, so D3's walk sits beside an existing cost of the same order;
  - `undo_active_head` already pre-reads per-block inputs before the undo's buffer.

**D1 — The per-block delta: its terms and its tail (RATIFIED: (a), DEC-384, Project Lead 2026-11-29).** DEC-304 lists the delta as "mint (`mined_amount`, FR36(c), FR54(d)); burn: registration prices; outputs leaving the window at the tail". The operating-model row copies it.
- **The carry-forward term is missing.** Implemented literally, a carry-forward block would remove the dropped amount without adding the carried outputs, so the total drifts down by about the carried amount on every carry-forward.
- **"At the tail" is ambiguous on a switch:** the physical tail never moves back.
- **(a, recommended)** one byte-level function and a logical window:
  - added: `mined_amount + replay_reward` (non-exempt), the genesis #0 amount, and Σ outputs of zero-input complex transactions;
  - removed: Σ `registration_price` and Σ set-bit amounts of block `s − W` (`dropped_by_extension`; nothing while `s < W`);
  - the same function serves the commit (+), the undo (−) and the walk (−).

  Reasons:
  - **Exact on every path:** block `s − W`'s bits are frozen from step `s` until `s` is undone (`utxo_outside`). The undo of `s` therefore re-adds exactly what `s` removed, and a replay at `s'` drops exactly `s' − W`, whatever the physical tail does mid-switch.
  - **One definition (6.6 D4):** the commit cannot use a derivation-recorded delta, because neither the undo nor the walk has the derivation. Recomputing from bytes everywhere is the `fees_and_utxo_outputs` precedent (D30).
  - **Carry-forward:** the outputs are added because they are new money in the window, and the dropped outputs are removed because they leave it. The net is the true burn (`k · custodian_fee` + discarded ≤-fee outputs), with no `custodian_fee` read, so ID 23 stays checks-only (rule 5, DEC-340).
  - **Interim until Story 9.5:** carry-forward amounts are unbound (an open mint), and the total counts whatever the chain carries. That is correct by the definition; the economics wait for 9.5.
  - **Replay reward:** re-read from the configuration, as the creator-credit undo already does (literal, locked).
- **(b, rejected)** hook the drop into `advance_snake_chain_tail` (the physical tail): wrong mid-switch (deferred advances, a virtual tail, horizon spends), and the undo has no physical counterpart.
- **(c, rejected)** record the delta in `BlockDerivation` at the commit: the undo and the walk cannot see it. A second, byte-level definition would mirror the first.
- **(d, rejected)** derive the delta from state changes (balance writes): it is invisible to the walk, which must not mutate state.
- **Amends** DEC-304's and the operating model's delta wording (the carry-forward add, the logical window).

**D2 — Validity and initialisation (RATIFIED: (a), DEC-385, Project Lead 2026-11-30).** DEC-304 initialises "by one scan of the window at the Ready entry". DEC-317 reads "in the FR3 pass … in-step". But a window-anchored pass runs exact seed checks before its Ready entry (DEC-262), its intermediate projection is incomplete (unseeded actors skip effects, below-anchor inputs clear nothing), and chain-info must be served in a genesis-anchored pass (rule 5).
- **(a, recommended):**
  - Maintain the total in every complete projection (Ready, genesis, genesis-anchored pass), from 0 before block #0. The derivation carries whether it is maintained, so `commit_block` needs no static flag.
  - A window-anchored pass does not maintain it. Its exact in-pass seed checks recount at the step's tip (≤ `W` reads, beside DEC-262's own ≤ `W`-read `A'` build at the same check) and walk down; nothing is stored.
  - Every Ready entry recounts inside `build_active_set`'s existing window walk: no extra read, one rule for every entry.

  Reasons:
  - The served gate equals the maintained gate, so ID 2 is exact wherever it is served.
  - No mid-pass mode switch.
  - No correctness dependence on a window-anchored pass applying every effect after some point.
  - Frequency: exact in-pass checks happen only in the top part of a window-anchored segment (`p ≥ a + W`), on evidence and fact blocks, which deterministic creator selection makes expected-rare. Each already costs a `W`-read `A'` build.
- **(b, rejected)** initialise once mid-pass, at the first exact seed check, then maintain in-step for the rest of the pass.
  - It would be exact too. The init point is at or above `a + W`, where every balance is seeded (FR50), no later input can reference below `a` (`utxo_outside`), and an already-seeded owner's balance entry is compared, never written (corrected 2026-11-30; the create-story text wrongly claimed an overwrite hazard).
  - The difference is structural: a pass-local validity bit (in `Projection`) and a second maintained mode switched on mid-pass, to save the `W`-read recount when one pass holds several exact seed checks (rare) and the Ready entry's recount (free in (a)).
  - Story 7.9's pre-Ready re-check recounts at `top` once either way.
- **(c, rejected)** trust every subgroup check in a window-anchored pass until Ready: narrows ratified DEC-262.
- **(d, rejected)** a static validity flag (`Option<u64>` or `u64` + `bool`): state that duplicates what `Projection::complete` and the lifecycle already say.

**D3 — Below the live position: walk per evaluation, nothing carried (RATIFIED: (a), DEC-386, Project Lead 2026-11-30).** DEC-317 says: "computed once per open approval or twin round and carried with it; in the FR3 pass it is read in-step". The sites are listed in the Context table.
- **(a, recommended)** `circulating_currency_at(top, idx)` walks the D1 deltas down from the live position at every evaluation: at most `H` blocks, up to 2 reads each, sequential.
  - `open_approval`, the twin fact rule and emission are once per event anyway.
  - FR26 support intake walks once per support message: ≤ 100 reads at `H = 50`, beside `parent_set_correction`'s existing ≤ `H` reads and the support's signature verification (209 ms Schnorr, about 12 s BLS).
  - "In-step" does not hold literally: the step stands at the evidence block's parent, up to `H` above `p − 1`, and the vote rewind runs after the ranking. The walk from the tip is the in-step form.
- **(b, rejected)** carry it per round:
  - a memo keyed by `(p, parent, head)` in support intake, invalidated at every chain change;
  - the proposer's accumulator gains a field nobody else reads.

  It duplicates state the walk derives (6.6 D4).
- **(c, rejected)** fold the walk into `parent_set_correction`'s loop: the two loops read different ranges outside Ready, and the coupling buys a timing gain nobody has measured. Revisit on the Epic 12 timing list if the hardware figure demands it.
- **(d, rejected)** reorder `judge_evidence` so the currency comes from an extended `vote_projection` rewind: the rewind undoes votes only. Undoing balances and bits in place would be a second inverse path.
- **Amends** DEC-317's "carried" and "read in-step" clauses.

**D4 — Arithmetic (RATIFIED: (f), DEC-387, Project Lead 2026-11-30; the create-story recommended (a)).** DEC-192 says "a `u64`" without overflow semantics.
- Per-node balances are overflow-checked (`BalanceOverflow`), but their sum across nodes can exceed 2⁶⁴: the genesis amount is any positive `u64` (FR54), `mining_reward` is bounded by the full `u32` (ID 5), and `replay_block_reward` is any `u64` literal (ID 28).
- A configuration bound cannot exclude it cheaply. Over the FR53 lifetime (< 2³² blocks) `mining_reward` alone can mint about 2⁶⁴.
- **(f, ratified)** the internal total is a `u128` with checked arithmetic, and every exposed value (the subgroup seeds, chain-info ID 2) is `min(total, u64::MAX)`. Reasons:
  - **Exact value:** it never wraps and never fails. The worst case over a chain's lifetime is genesis ≤ 2⁶⁴ plus < 2³² blocks of at most about 2⁷⁰ minted each, ≤ 2¹⁰² ≪ 2¹²⁸. A failed checked operation is therefore an impossible state: a local error, never evidence.
  - **Exact inverse:** D1's commit, undo and walk work as before.
  - **No new validity rule.**
  - **A meaningful exposed value:** "at least `u64::MAX`", monotone, never wrapped. The DEC-218 seed encoding (`u64` LE) and the VM's `u64` stay.
  - **Cost:** +8 B static RAM over a `u64`, and software `u128` add / sub on thumbv6m in the commit, the undo and the walk.
- **(a, rejected)** wrapping `u64`: deterministic with an exact inverse and zero cost, but past 2⁶⁴ the seed and ID 2 carry a meaningless wrapped value (Project Lead: not acceptable in principle).
- **(b, rejected)** checked `u64` refusing the block: at the cap every non-exempt block mints (FR6: `mined_amount == mining_reward`) and replays are mandatory (FR48–FR51), so no honest block is valid any more. Even a chain-config block that sets `mining_reward` to 0 mints, so the halt is permanent and deterministic.
- **(c, rejected)** saturating `u64`: the inverse is no longer exact (a consensus split after a switch).
- **(d, rejected)** `u128` truncated to `u64` on exposure: the same meaningless value as (a).
- **(e, rejected)** a genesis or configuration bound making overflow unreachable: needs tighter registry bounds on IDs 5 / 28 (consensus-relevant, beyond this story).

**D5 — DEC-262's "always" zone and the seed-source pointer (RATIFIED: (a), DEC-388, Project Lead 2026-11-30; added 2026-11-30).** DEC-262, PRD FR3 and ADR-015 state that a window-anchored pass's evidence check is exact "always by `p − 1 ≥ a + H + W − 1`". The reason is true: FR50 gives every node a seed event in `[p − W, p − 1]`, and above `a + H` that event seeds the vote (DEC-177).
- **The code tests something else.** `vote_seeded_below` (`api/acquisition.rs`) checks the node's *current* seed-source pointer: it must lie in `[a + H, p)`, or the node must have been registered in the segment.
- A balance replay inside the deviation run (the run's positions are its proposer's replays, DEC-281; `d` itself can be one) moves the pointer of every node it lists to `≥ p`. The node then counts as not seeded, and the **whole** check, aggregate verification included, is trusted.
- In the "always" zone the replays inside a run list exactly the nodes whose source drops there, so any run carrying a balance replay is trusted.
- **Scope:**
  - the twin fact rule is unaffected (it tests at `q` on the state at `q − 1`, where no pointer can be `≥ q`), and so is the key condition;
  - restarts are unaffected (their segment is exactly `W + H`, so the zone lies above `top`);
  - only a joiner whose segment is longer than `W + H` is affected: the top `len − W − H` positions, at most about 50 at `MAX_BLOCKS = 600`.
- **(a, recommended)** add `p.checked_sub(w) ≥ Some(projection.vote_seed_from)` → true for every node (a window-anchored projection: `vote_seed_from = a + H`; `W` from the held configuration). Reasons:
  - O(1): one comparison, no read, no state;
  - it states exactly what FR50 guarantees, so DEC-262's sentence becomes true;
  - it is never weaker than today. Under a segment that breaks FR50 the exact check computes with wrong votes but still verifies the aggregate, whereas today's fallback trusts everything;
  - with Story 7.9 it saves that story's re-check work on long segments.
- **(b, rejected)** keep the code and reword DEC-262 / FR3 / ADR-015 to "exact unless a balance replay inside the run lists a node": it documents a needlessly wider trusted zone; Story 7.9 would then re-check these blocks too.
- **(c, rejected)** an exact predicate everywhere: for each node whose pointer is `≥ p`, search back for its last seed event before `p` (up to `W` reads per evidence block). It would also widen exactness in `[a + W, a + W + H)`, which Story 7.9 now covers at the Ready entry.
- **Amends** DEC-262's built behaviour (its text stands, now true); the register's DEC-262 row gains the 7.6 note.

## Tasks / Subtasks

- [x] **Task 0 — KB PR** (AC9). Register D1–D5 as DEC-384..388 (DEC-383 stays reserved for 7.8). Fix every *KB divergence* below. Branch `story-7-6-circulating-currency` in `moonblokz-info`, draft PR against `main`.
- [x] **Task 1 — Configuration** (AC4): `chain_info::CIRCULATING_CURRENCY`, `CHAIN_INFO_ARITY`, the length assert, tests (crate + config-encoder); README if it enumerates IDs (it does not today, so check).
- [x] **Task 2 — The delta and its reads** (AC1; D1, D4).
  - [x] 2.1 `currency_delta` in `api/step.rs` with its doc.
  - [x] 2.2 The dropped-unspent helper (RAM pre-check, one read, the `carries_output_above` pattern) shared with `tail_obligation`'s read. Thread the sum into the derivation on the extension, switch replay and FR3-pass paths.
  - [x] 2.3 `commit_block` / `undo_committed_block` apply and invert. The pre-read goes in `undo_active_head`.
- [x] **Task 3 — Validity and the recount** (AC2; D2): the `Blockchain` field in `init` / `new` and the two genesis tests; the maintained gate through the derivation; 0 before block #0 (genesis, genesis-anchored pass); the recount in `establish_snake_chain_window` folded into `build_active_set`'s walk; the field doc (no reset sites).
- [x] **Task 4 — The walk and the seed sites** (AC3; D3): `circulating_currency_at(top, idx)`; `rank_subgroup`'s local / empty split; the five call sites with `top`; the window-anchored in-pass recount at the tip; remove the stub.
- [x] **Task 4b — D5** (D5): the `vote_seeded_below` clause (it needs `W`: from the held configuration at the caller, or `Projection`), its doc (the FR50 argument), the AC6 D5 test.
- [x] **Task 5 — Chain-info ID 2** (AC4): `ProjectionChainInfo` snapshot, `projection_chain_info`, the step's pre-state snapshot, intake, side-block Tier 2.
- [x] **Task 6 — Tests** (AC5, AC6) in `api/tests/currency.rs`, plus the stub-test updates in `proposer.rs`, `support.rs`, `fact.rs`, `evidence.rs`; `assert_same_state` gains the field. Mutation pass.
- [x] **Task 7 — Measurements** (AC7): `main` first, then the branch, same path; `story-7-6-review.footprint.json`.
- [x] **Task 8 — Gates** (AC8); draft PRs against `main`, never stacked (memory): configuration and blockchain (node-runtime / node-rp2040 only if they change). KB built statuses (AC9) in the Task 0 PR. `epics.md` updates, with an archive copy first (`_bmad-output/archive/epics-pre-7-6-dev-<date>.md`):
  - the 7.6 reconciliation note's "until 9.5" sentence (divergence 5);
  - 8.5's precondition met;
  - a 9.5 note: re-verify AC5's equivalence once the carry-forward amounts are bound, and the D1 interim.

  Review page `story-7-6-review.html` (memory: overview diagram first): an at-a-glance diagram of the total's life (Ready-entry recount → per-block delta on commit / undo → the walk below the head → ID 2 served or declined), the "algorithmic changes nobody decided" panel, the delta and walk procedures, then worked examples: a carry-forward block with a partly spent dropped block; a switch with a mid-switch horizon drop; a support intake walk at depth 3; a window-anchored exact evidence check. Status → review.

### Review Findings

Code review 2026-11-30: three layers (Blind Hunter, diff only; Edge Case Hunter, diff + read access; Acceptance Auditor, diff + story + KB), all completed. 3 decision-needed, 17 patch, 6 defer, 9 dismissed.

- [x] [Review][Decision] RD1 — RESOLVED (a) → DEC-390 (Project Lead, 2026-11-30): ID 2 is served by the same rule as ID 1, with no active-set gate; a failed Ready-entry walk (the active set and the recount share it) escalates to the DEC-205 re-entry (`reentry_due`, consumed at every root that can enter Ready), so a Ready node never holds a stale total. Rejected: a currency validity flag (D2's rejected flag, and a decline is still trust on one node); a lazy recount at the next block (a flag plus a `W`-read inside a commit); keeping the gate (node-dependent validity and the stall). Was: Chain-info ID 2 declines in Ready while the active set is invalid, and a failed Ready-entry walk leaves the total stale (0 after a window-anchored pass). A node-local read fault then (a) skips every check whose program reads ID 2 on this node only — a local fault turned into trust, block validity node-dependent (DEC-340: never evaluate a declined value as trust where peers serve it) — and (b) lets later commits run on a stale base, so the first price burn or drop can underflow and stall the head until a re-entry that the stall prevents. The active set also goes invalid mid-switch (`unwind_virtual_advances`), where the total is exact. [api/chain_config.rs `chain_info_snapshot`, api/window.rs `build_active_set`]
- [x] [Review][Decision] RD2 — RESOLVED (a) → DEC-391, then SUPERSEDED by DEC-393 (Project Lead, 2026-11-30: FR50 covers node #0 too, so the seeded condition serves only an FR50-invalid chain; reverted in blockchain cca69c2, the two Story 6.14 fixtures now replay node #0). The original resolution: the D1 refinement is ratified and completed — the creator term is the whole FR36 credit (`mined_amount` + the block's fees + the replay reward), counted exactly when the credit applies (not FR36-exempt, creator seeded), decided where the credit / debit is (the commit at the credit, the undo on its starting state — the exact inverse), the walk on the live state (exact under FR50; the other unseeded-actor gates are 9.3's). Rejected: the pure byte-level D1 (the observed underflow and switch block on an FR50-incomplete segment); a `node_info`-maintained balance total (a second definition beside the walk's byte delta, 6.6 D4). Was: The D1 refinement (creator term gated on the credit's condition) is unratified, and incomplete: the commit credits `mined_amount + fees + replay reward` as one, so an uncredited creator also drops the block's fees (debited from initializers, credited to nobody) while the delta still nets them to zero (Edge: drift until the next Ready entry). The walk evaluates `is_seeded(creator)` on the live state, not at the block. The undo's debit decision moved before the seed-source moves (exact inverse of the commit, a change only in the corner where a balance block's creator is first seeded by it). Other unseeded-actor gates (receivers, initializers, the registration debit) are not mirrored. [api/step.rs `currency_delta` / `commit_block`, api/switch.rs `undo_committed_block`, api/proposer.rs `block_currency_delta`]
- [x] [Review][Decision] RD3 — RESOLVED → DEC-392 (Project Lead, 2026-11-30): no new 8.5 precondition. No working chain exists before Epic 9 lands, so the residuals close where they belong: the carry-forward grinding of the seed with 9.5's FR51 (iii) binding (and the refusal of an unowed carry-forward), the FR50-incomplete divergences with 9.3's FR50 content binding; both stories carry the note. Rejected: an 8.5 precondition on 9.3 / 9.5 (a constraint without effect while no live chain exists); an interim bound now (it only narrows the grinding, and 9.5 replaces it). Was: Until Story 9.5 binds carry-forward amounts (FR51 (iii)) — and nothing refuses a carry-forward in a block whose drop owes none — a creator can set the circulating currency after its block freely, so the next subgroup seed is grindable (the AR-013 vector DEC-192 closed). 8.5's only precondition is 7.6; FR50 content binding (9.3) likewise gates the window-anchored correctness RD2 depends on. [delivery plan; epics 8.5]
- [x] [Review][Patch] P1 — `balance_total` inserted between `balance_of`'s doc comment / `#[cfg_attr(not(test), allow(dead_code))]` and `fn balance_of`: the doc and attribute now sit on the wrong function [src/node_info.rs]
- [x] [Review][Patch] P2 — `api/proposer.rs` module doc still names "the circulating-currency stub" [src/api/proposer.rs]
- [x] [Review][Patch] P3 — DEC-136 / AC3: `block_currency_delta` holds its `MAX_BLOCK_SIZE` buffer while `dropped_unspent_of` → `scan_dropping_block` opens a second one in a nested frame; read the drop in the walk loop first, as `undo_active_head` does [src/api/proposer.rs]
- [x] [Review][Patch] P4 — The apply side sums the drop only for a `Utxo`-class block (`tail_judgement`), the undo / walk for any set bit (`unspent_of`): two definitions of one quantity; use one rule (`served` and a set bit; `unspent_sum` is 0 for a non-transaction block) [src/api/window.rs]
- [x] [Review][Patch] P5 — `tail_obligation` callers (FR12 `extension_preserves`, the approval step) now pay a read, with a new error path, for a sum they discard when the fee read declines; add a `want_sum` flag [src/api/window.rs]
- [x] [Review][Patch] P6 — `judge_head_extension` overwrites `currency_drop` unconditionally while the FR3 pass fills it only when `Some`; one contract (fill only when maintained) [src/api/forward.rs]
- [x] [Review][Patch] P7 — `currency_delta` silently treats a transaction block whose transactions do not parse as having none; the walk / undo then return a wrong value instead of a local failure (as `unspent_sum` does); return `Option` [src/api/step.rs]
- [x] [Review][Patch] P8 — The field doc says no reset site touches the total, while the pass and genesis set it to 0; it omits the AC2 FR50 reliance and (after RD1) the failure behaviour [src/api/mod.rs]
- [x] [Review][Patch] P9 — The undo's comment claims the seed-source moves cannot change the creator's seeding before the debit; they can — the condition is decided first because the starting state is the state the credit saw [src/api/switch.rs]
- [x] [Review][Patch] P10 — The in-pass `build_active_set_over` callers (evidence, fact) now parse and sum outputs they discard, and a parse failure newly invalidates the membership set; sum only at the Ready entry [src/api/window.rs]
- [x] [Review][Patch] P11 — DEC-387 consistency: sums that cannot overflow (≤ 2¹⁰²) use plain `+`, the operations that can underflow on an inconsistent state are checked; state it once and make `recount_currency` / `build_active_set` follow it [src/api/window.rs, src/api/step.rs]
- [x] [Review][Patch] P12 — D5 on an FR50-incomplete segment: a never-seeded node counts as vote-seeded under the new clause, so an exact check can reach a verdict on an unknown vote (a false `Invalid` deletes a block where the old rule trusted it); require the node seeded too [src/api/acquisition.rs `vote_seeded_below`]
- [x] [Review][Patch] P13 — Tests: `intake_never_moves_the_total` discards the outcome (assert the dry-run ran); the clamp test applies only a zero delta (undo #9 past 2⁶⁴); `w6_extension_of`'s dead parameter; the forged-sibling restore in `a_switch_undoes_seed_points_as_identity` does not compare the total; the exact-zone test's D5 message says `p − W ≥ a + H` where the fixture compares `vote_seed_from` [src/api/tests/currency.rs, window.rs, evidence.rs]
- [x] [Review][Patch] P14 — AC6 test not built: a `mining_reward` program reading `GETCHAININFO 2` judged at the step's pre-state (adapt 7.2's `a_size_dependent_reward_is_judged_at_the_pre_state`); deferred-work's "covered by" justification for it is wrong [src/api/tests/crediting.rs or currency.rs; deferred-work]
- [x] [Review][Patch] P15 — Mutation targets AC6 named but `mut76.py` lacked: the walk bound, ID 2's `served` gate (the no-read pre-check is performance-only — an equivalent mutant without a read counter); re-run them with the earlier survivors and keep the log [mutation]
- [x] [Review][Patch] P16 — Completion Notes accuracy: `currency.rs` holds 11 tests, not 12; the 724-per-scheme and clippy claims had no log at the final head (re-run at 08ac29e, logged); the M9 / M14 / M17 / M21 re-run is not in the cited log [story file]
- [x] [Review][Patch] P17 — KB: ADR-015 still says "until Story 7.6 the code takes the total from a stub" (present tense; AC9 asked a built note); the operating-model §6 row and the specification §4.6 sentence follow RD1 / RD2 [moonblokz-info]
- [x] [Review][Defer] FR50-incomplete segments: unseeded receivers / initializers (a transfer, a balance output, the registration debit) are not mirrored in the delta, and the Ready-entry recount leaves an unseeded node's true balance out, so ID 2 and the seeds differ from a genesis-anchored node's — the balances themselves already do [currency_delta, build_active_set] — deferred, pre-existing class; owner 9.3 (FR50 content binding)
- [x] [Review][Defer] The walk's `credited` reads the live seeding, not the block's: exact on FR50-complete chains (seeding only grows in Ready); differs only where RD2's class does [api/proposer.rs `block_currency_delta`] — deferred with RD2's class; owner 9.3
- [x] [Review][Defer] AC6 tests not built, each covered elsewhere or by argument: delta per kind for evidence / fact blocks (the same `mined_amount` term as #6 / #7); the counted "no read" for a clear block (performance only); the shared obligation read counted; seed-source / chain-config blocks with bits (impossible: registration + complex are exclusive, balance / config blocks carry no outputs); undo after each kind and a switch over a carry-forward (every switch test compares the total via `assert_same_state` / `assert_same_nodes`); "a trusted-zone check reads nothing"; a read fault mid-walk through `judge_evidence` and the fact rule (the mapping is pinned at the ranking and the subgroup helper; the fact helper is private) — owner none (coverage stated)
- [x] [Review][Defer] AC5's "both rank the same subgroup at the head" for the joiner: equal totals at equal heads give equal seeds (`subgroup_seed` is pure); a ranking assertion adds nothing — owner none
- [x] [Review][Defer] The pointer-based trusted fallback in `[a + W, a + W + H)` lost its isolated test when the exact-zone fixture's node-2 variant moved to D5 (the fixture cannot isolate it: node #0's source is #0) — owner 7.9 (its W + H fixture with a run in the top H)
- [x] [Review][Defer] AC7: the per-frame stack of the walk / the dropped-sum frame / the undo pre-read is measured only as probe totals; host timing at `W = 500` / `H = 50` extrapolated from W6 — owner the Epic 12 radio story's timing list (already listed)

Dismissed (9): `circulating_currency_at`'s maintained total vs `top` (every caller's `top` is the last committed block: the evidence / fact tip is the judged block's parent, judged before its commit); the commit's arithmetic failure as `StorageRead` (local, the same inversion as the vote-step failure path); the trim doc's "no read" (its loop calls the RAM-only `classify_tail_drop`); the proposer's `.ok()??` (an `open_approval` refusal is a `false` either way; logging is Epic 11); the config fixture's `self.0 * 1_000` (fixture value 12); the encoder test asserting acceptance only (its stated intent); `maintained` as a third parameter (an implementation detail of AC3); the pass mapping a tail-read failure to `MissingBlock` (pre-existing); the pass's derivation fill condition vs the extension's (folded into P6).

## Dev Notes

### KB divergences (fix in Task 0; from the create-story KB sweep)

1. **Operating model §6 "Circulating currency" and DEC-304's text:**
   - the delta omits the carry-forward outputs entering (D1) → add them;
   - "outputs leaving the window at the tail" → "the unspent outputs of block `s − W` (the logical window)";
   - "initialised by one window scan at the Ready entry" → D2 (maintained in complete projections, every Ready entry recounts, a window-anchored pass's exact checks recount at the tip).
2. **DEC-317:** "computed once per open approval or twin round and carried with it; in the FR3 pass it is read in-step" → D3. Status cell `in force · 7.6` → built at dev-story.
3. **Specification §4.6:**
   - the ID 2 paragraph becomes a registry row (`2 | circulating_currency — … | 0 | the Story 7.6 running total`);
   - add the delta's carry-forward term to its text;
   - the "consumers bound today" paragraph names ID 2 as served, no consumer.
4. **FR digest FR12:** "a fixed-value stub in code until Story 7.6 (DEC-212)" → the projection (built 7.6). Check FR56 / FR71 rows for the same.
5. **`epics.md` 7.6 reconciliation note:**
   - "Until 9.5, outputs dropped without a carry-forward leave the sum" is always true by DEC-304, not an interim;
   - the interim is that **carry-forward amounts are unbound until 9.5** (an open mint the total reports);
   - rewrite it, and AC1's "Story 7.1 UTXO value cache" (won't-do, DEC-304) in the story text.
6. **DEC-212:** its status becomes closed (the stub is removed); DEC-192's status note adds 7.6 built.
7. **Architecture §7.1 / §7.2 and system-constraints §3.4:** the "Circulating currency (7.6, DEC-192) | u64 | 8" row → `u128` | 16 (D4; no flag, D2), and the subtotals +8 B; mark it built. DEC-192's "a `u64`" → the exposed value is `min(total, u64::MAX)` of an exact `u128` total (D4); ADR-015 §seed and PRD FR12 likewise. The `Blockchain` field list gains `circulating_currency`.
8. **Stale code docs found by the sweep (fix in the code PR):**
   - `available_utxo.rs` module doc ("any bit set — neither needs a storage read"; "the FR34 UTXO cache … is Story 7.1"): DEC-330 reads once on a set bit; the cache is won't-do (DEC-304);
   - `blocks.rs` `has_available_utxo` doc ("decided without a storage read") likewise;
   - `window.rs` `establish_snake_chain_window` "Cost" ("each passed block costs one storage read"): its loop is RAM only. After D2 the recount rides `build_active_set`'s walk, so say that;
   - the stub docs in `approval.rs` / `proposer.rs` go with the stub.
9. **Deferred-work:** close the 7.2 item "`ProjectionChainInfo` counts any `None` as a decline … Owner: 7.6". Add the D3 walk's hardware timing and the Ready-entry recount timing to the Epic 12 timing list.
10. **D5 / DEC-262:** the register row, PRD FR3 and ADR-015 keep the "always by `p − 1 ≥ a + H + W − 1`" sentence (now true by D5); add the reason (FR50, independent of the current pointer) and the 7.6 built note.
11. **ADR-015's window-anchored paragraph** ("the total is not served before the pass has covered the window, so subgroup checks … in the segment's first `W` positions are trusted") → D2: the total is not *served* as chain-info in such a pass (DEC-340), but an exact in-pass seed check recounts it at the tip; the trusted zone is DEC-262's, unchanged by 7.6.

### Out of scope

- FR51 carry-forward content binding (amounts, the single dropping block, FR51 (i)–(iv)): Story 9.5. FR50 balance-replay content binding: 9.3. The total is exact by its definition regardless (D1 interim).
- `grace_admits` and production support emission: 8.5, whose precondition 7.6 satisfies.
- Any consumer of ID 2 inside the blockchain; the radio mapping (Epic 12).
- The vote rewind and the evidence check's structure beyond the `top` argument and the local / empty split (D3 (d)).

### Architecture compliance and guardrails

- `no_std`, no alloc, no new dependency, no new `unsafe` (the field is written by the existing `init` pattern; Miri `init_` covers it).
- One definition per rule: one delta function, one recount helper, `tail_obligation` and the sum share one read. No FR51 or fee logic is duplicated: the sum needs no custodian fee.
- DEC-136: a block buffer is never in scope while another is read. The dropped block is read before the applied block's view (extension, pass) or the undo's buffer (`undo_active_head`); the walk reads sequentially in its own frame.
- Local vs evidence: a read failure in the sum, the recount or the walk is never a `ValidationReason` (memory: test fixture traps; 6.7's `StorageRead` mapping).
- Embedded minimalism (system-constraints §0): one `u128` (D4); no getter beyond `circulating_currency_at` (crate-private) and the chain-info arm; no `Debug` / `Clone` additions in production.
- Cite code by file and function, never by line (DEC-266). `Blockchain` logic stays in `api/<area>.rs` child modules: the delta beside the step, the walk beside the seed code (`api/proposer.rs` or a new `api/currency.rs`, the dev's choice, `pub(super)`).

### Previous story intelligence (7.5)

- The derivation-as-report pattern (`BlockDerivation.signatures_verified`, `failed_utxo_ref`) is the model for carrying "maintained + dropped sum" from the derive to the commit.
- `test_seams` counters exist for reads and verifications. Add or reuse a read counter to prove the no-read cases (AC6).
- `FaultyStorage.failing_read_slot` drives read faults (`faulty_utxo_genesis`); DEC-370's and 7.5 D3's tests show the arm / disarm pattern.
- Memory traps:
  - registration and complex transactions in one block → `Rejected(InvalidEvidence)` at Tier 1;
  - a full-W6 extension must be a snapshot;
  - Tier 2 may delete before a walk;
  - debug with `tier1_gate` / `step_reason`.
- Mutation runs: back up, byte-compare, restore with a fresh mtime, never trust a killed run.
- Footprint: compare `main` and branch from the same checkout path; do not edit a path-dep crate while measuring. The configuration crate is a path dependency of the blockchain, so finish Task 1 before measuring.
- 7.5's review page shape (overview diagram, the "nobody decided" panel, worked examples) is expected.

### References

- PRD FR12 (subgroup seed), FR34, FR36 (a)–(c), FR51, FR54(d), FR56, FR58, FR71; specification §4.6 rules 1–5, checks-only, registry.
- Decision register DEC-136, DEC-185, DEC-192, DEC-212, DEC-218, DEC-262, DEC-277, DEC-304, DEC-305, DEC-312, DEC-317, DEC-330, DEC-340, DEC-341.
- ADR-015 (seed encoding, 22 B preimage); architecture §7.1 / §7.2 RAM rows; operating model §6.
- `epics.md` Epic 7 header (E7-2, E7-15), Story 7.6 and its reconciliation notes, Story 8.5's precondition.
- deferred-work: 7.2 review item (ID 2 served with its allocation), `tail_obligation` "not judged" note.
- Memory: 7.6 carry-forward currency delta (raised here as D1).
- Source:
  - `moonblokz-blockchain/src/api/{step,switch,forward,window,acquisition,proposer,support,fact,evidence,chain_config,genesis,transaction_intake,mod}.rs`;
  - `src/{approval,available_utxo,blocks,node_info,snake_chain}.rs`;
  - `moonblokz-configuration/src/lib.rs`, `src/tests.rs`, `tools/config-encoder/src/lib.rs`.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (claude-opus-5-5), Claude Code background session, 2026-11-30.

### Debug Log References

- Footprint: `fp-{main,branch}-<scheme>.json` combined in `/Users/slp/moonblokz/story-7-6-review.footprint.json` (`main` = 2c44778 / 529ca62, same checkout path).
- Mutation script and log: the job's scratch `mut76.py` / `mut76.out` (25 mutants, schnorr suite, backup + byte-compare + fresh mtime restore).

### Completion Notes List

- **Task 0 (2026-11-30):** moonblokz-info PR #101 (draft, branch `story-7-6-circulating-currency`): DEC-384..389 in the decision register (DEC-389 = Story 7.9's addition, a delivery-plan decision); status notes on DEC-192 / DEC-262 / DEC-304 / DEC-317; PRD Provenance, FR12, FR3; FR digest FR12; operating model §6; configuration specification §4.6 (the ID 2 registry row); ADR-015 (definition and the window-anchored paragraph); architecture §7.1 / §7.2 and system constraints §3.4 (16 B); index. Divergences 1–4, 7, 10, 11 done; 5 (epics) and 8 (code docs) belong to Tasks 8 / 2–5; 6 (DEC-212 closed) and 9 (deferred-work) at completion.
- **Task 1 (configuration #16, draft):** `chain_info::CIRCULATING_CURRENCY = 2`, `CHAIN_INFO_ARITY = [0, 0]`, the length assert on the new constant; tests: ID 2 read through a bound source, the unallocated probe moved to 3, the encoder accepts `GETCHAININFO 2`. Crate 72 → 73, encoder 32 → 33 per scheme.
- **Tasks 2–5 (blockchain #52, draft):**
  - `api/step.rs` `currency_delta(view, replay_reward, dropped_unspent, credited)` (DEC-384), applied in `commit_block` before the vote step (checked `u128`; a failure inverts the transactions and is `StorageRead`, local) and assigned in the infallible tail; `BlockDerivation` gains `currency_drop: Option<u128>` (`Some` in complete projections) and `chain_info: Option<ChainInfoSnapshot>` (replaces `chain_info_count`).
  - `api/window.rs` `tail_judgement` (the obligation plus the dropped block's unspent sum from the same single read; `tail_obligation` delegates), `scan_dropping_block` (replaces `dropping_block_carries_output_above`), `unspent_of`, `dropped_unspent_of`, `recount_currency`; `build_active_set_over` returns the walked blocks' unspent sum and `build_active_set` recounts the total at every Ready entry (DEC-385). `available_utxo.rs` `unspent_sum` (0 for a non-transaction block); `node_info.rs` `balance_total`.
  - `api/switch.rs`: `undo_active_head` pre-reads the dropped sum; `undo_committed_block` subtracts the same delta, checked, before any effect.
  - `api/forward.rs` `judge_head_extension` and `api/acquisition.rs` `run_processing_pass` fill `currency_drop`; the pass and the genesis path start the total at 0.
  - `api/proposer.rs` `circulating_currency_at(top, idx, maintained)` + `block_currency_delta` (DEC-386); `rank_subgroup` takes the live position and returns `Result<Option<usize>, ()>`; `in_subgroup_at` (support), `fact_subgroup_holds` (fact) and `evidence_members` read through it. `CIRCULATING_CURRENCY_STUB` removed.
  - `api/chain_config.rs` `ChainInfoSnapshot`, `chain_info_snapshot(served)` (ID 2 declined in Ready while the active set is invalid), `exposed_currency` (DEC-387 clamp); `ProjectionChainInfo` serves ID 2.
  - `api/acquisition.rs` `vote_seeded_below(node, p, w, projection)` with the D5 clause (DEC-388).
- **Dev-story finding, implemented and recorded on DEC-384 (raise at code review):** the creator term (`mined_amount` + replay reward) follows the credit's own condition (not FR36-exempt, creator seeded), decided where the credit or the debit is. Node #0 signs with its FR69 key while unseeded on a segment whose balance replays omit it; the byte-only undo of such a block subtracted a credit never applied, which underflowed and blocked a switch under `bls-min-sig` (`horizon_switch_and_release_are_replay_deterministic`). The undo now evaluates the debit's condition once, on its starting state — the post-commit state the credit saw — instead of after the seed-source moves: the exact inverse of the commit (a change only in the corner where a balance block's creator is an owner first seeded by it). The unseeded-receiver gates are not mirrored (deferred-work, owner 9.3).
- **Task 6 — tests:** 713 → 724 per scheme. New `api/tests/currency.rs` (12 tests) on a W6 founder chain with an independent byte-level oracle at every head; `assert_same_state` (forward.rs) and `assert_same_nodes` (window.rs) compare the currency, so every existing path-equivalence test (head extension vs pass, switch vs fresh, restart vs fresh) now checks it; the stub tests read the real value (`currency_after` / `seed_currency` fixtures); the evidence exact-zone test's node-2 variant now pins D5 (its base projection's `vote_seed_from` is 0 ≤ `p − W`); the twin-round test searches an opener whose round order differs (a 1-in-6 seed collision under the real currency).
  - Mutation pass (25 mutants): 24 killed. Survivor M22, the fact rule's `ok_or(())?` (a private function in `api/fact.rs`, untestable from the test module; the same mapping is pinned at the ranking, M14, and the subgroup helper, M21).
  - Not built: a `mining_reward` program reading `GETCHAININFO 2` checked at the step's pre-state (deferred-work); a dedicated switch test — covered instead by the currency comparison inside every existing switch-equivalence test.
- **Task 7 — measurements** (`footprint.py`, `main` → branch, same path; schnorr / bls-min-sig / bls-min-pk):
  - `Blockchain` static RAM +16 B (the `u128`); node static RAM +16 B; task pool +16 B.
  - Node flash 142 504 → 146 144 (+3 640) / 216 292 → 219 820 (+3 528) / 211 724 → 215 328 (+3 604) B — the delta, the walk, the recount and software `u128` arithmetic.
  - Node peak 29 656 (0) / 46 360 → 46 568 (+208) / 58 008 → 58 016 (+8) B: the deepest path is `initialize_from_storage` (the restart pass: `tail_judgement` and the `u128` locals in `run_processing_pass`), 22 612 → 22 844 / 42 312 → 42 520 / 49 024 → 49 232 B. Margins 20 922 / 21 806 / 20 872 B; `max_nodes_fit` 1 410 / 449 / 527 (profiles 1 000 / 258 / 211). Probe frames: `receive_block` +232 / +248 / +208 B.
  - Host timing (release, memory backend, W6): the walk at depth 3 429 ns (≈ 143 ns a step: two reads and a parse), the stateless recount 98 ns, the Ready-entry walk 257 ns. Extrapolated to `H = 50` about 7 µs per walk and to `W = 500` with a set bit in every block about 70 µs; the RP2040 figures go to the Epic 12 timing list (deferred-work).
- **Task 8 — gates:** per scheme blockchain tests 724 and clippy `-D warnings`; configuration tests and clippy; `cargo +nightly miri test init_` 6 / 6; `cargo tree -e normal` has no embassy / alloc; node-runtime tests 8 and the thumbv6m release build; node-rp2040 release build and clippy; `footprint.py --scheme S` exit 0; `cargo fmt --check` in all four repositories. KB built statuses in #101 (second commit); `epics.md` (archive `epics-pre-7-6-dev-2026-11-30.md`): the 7.6 note corrected, 8.5's precondition met, a 9.5 note; deferred-work: the 7.2 ID 2 item resolved, the FR50-incomplete note, the timing items, the not-built test.
- **Code review (2026-11-30):** three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor); RD1 → DEC-390, RD2 → DEC-391, RD3 → DEC-392 (KB #101, third commit); P1–P17 applied (blockchain b9ee38e, KB 2dd8485).
  - RD1: chain-info ID 2 has no active-set gate; a failed Ready-entry walk sets `reentry_due`, now also consumed by `initialize_from_storage`.
  - RD2: `currency_delta` returns `Option` and counts the whole FR36 credit (`mined_amount`, fees, replay reward) by the credit's condition; uncredited fees leave the total.
  - Patches: the walk reads the drop before the block (one buffer at a time); one rule for the drop's sum with a `want_sum` flag; one `currency_drop` contract; only the Ready entry sums in `build_active_set_over`; DEC-388's bound needs a seeded node; docs.
  - Tests 724 → 728 per scheme (`currency.rs` 11 → 14, `crediting.rs` +1: a `mining_reward` program reading `GETCHAININFO 2` at the pre-state). The dev-story claim "12 tests in currency.rs" was wrong (11), and the "724 per scheme, clippy" claim had no log at its head; both are now backed by `story-7-6-review.gates.log` (b9ee38e: 728 per scheme, clippy clean, Miri 6 / 6, node gates, footprint, fmt).
  - Mutation: 31 mutants, 29 killed (`story-7-6-review.mutation.log`). Survivors: M22, the fact helper's `ok_or(())?` (private, the same mapping as M14 / M21); M26, the walk bound `<=` → `<` (equivalent: an `idx` off `top`'s ancestry gives `None` either way).
  - Footprint after the review (`main` → b9ee38e; schnorr / bls-min-sig / bls-min-pk): `Blockchain` +16 B; node flash +4 168 / +3 724 / +4 168 B; node peak 29 656 (0) / 46 360 → 46 768 (+408) / 58 008 → 58 016 (+8) B — `initialize_from_storage` now links the DEC-205 re-entry path (42 312 → 42 560 B under bls-min-sig); margins 20 922 / 21 556 / 20 872 B, `max_nodes_fit` 1 410 / 447 / 527 (profiles 1 000 / 258 / 211).
  - **Follow-up (2026-11-30, Project Lead) → DEC-393 supersedes DEC-391:** node #0 cannot be omitted from the FR50 balance replays either, so in a complete projection every block creator is seeded and the creator credit always applies. `currency_delta` lost its `credited` parameter (DEC-384's byte-level form again), and the undo's debit decision is back at its 7.2 place. The two Story 6.14 fixtures whose seed block omitted node #0 (`a_switch_undoes_seed_points_as_identity`, `switch_across_a_vote_seed`) now replay it, so the segment is FR50-complete. Commit cca69c2; the KB records DEC-393 and the superseded DEC-391 (info 0f2e0f9). The dev-story's own diagnosis — that the underflow was a code defect — was wrong: the fixture modelled an invalid chain. Gates at cca69c2 (`story-7-6-review.gates.log`): 728 per scheme, clippy, Miri 6 / 6, node gates, footprint, fmt; mutation 27 / 29 (the DEC-391 mutants M20 / M28 left with the code; survivors M22, M26 as before); node flash +3 876 / +3 452 / +3 876 B vs `main`, RAM and peaks unchanged from the review figures.

### File List

- moonblokz-configuration: `src/lib.rs`, `src/tests.rs`, `tools/config-encoder/src/lib.rs`
- moonblokz-blockchain: `src/available_utxo.rs`, `src/approval.rs`, `src/node_info.rs`, `src/api/mod.rs`, `src/api/step.rs`, `src/api/window.rs`, `src/api/switch.rs`, `src/api/forward.rs`, `src/api/acquisition.rs`, `src/api/genesis.rs`, `src/api/proposer.rs`, `src/api/support.rs`, `src/api/fact.rs`, `src/api/evidence.rs`, `src/api/chain_config.rs`, `src/api/transaction_intake.rs`, `src/api/tests/mod.rs`, `src/api/tests/currency.rs` (new), `src/api/tests/fixtures.rs`, `src/api/tests/genesis.rs`, `src/api/tests/proposer.rs`, `src/api/tests/support.rs`, `src/api/tests/fact.rs`, `src/api/tests/evidence.rs`, `src/api/tests/forward.rs`, `src/api/tests/window.rs`, `src/api/tests/rules.rs`, `src/api/tests/mempool_drive.rs`
- moonblokz-info: `moonblokz-decision-register.md`, `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-configuration-specification.md`, `blockchain-adrs/ADR-015-approval-subgroup-selection.md`, `moonblokz-blockchain-architecture.md`, `moonblokz-system-constraints.md`, `moonblokz-index.md`
- _bmad-output: `planning-artifacts/epics.md`, `archive/epics-pre-7-9-add-2026-11-30.md`, `archive/epics-pre-7-6-dev-2026-11-30.md`, `implementation-artifacts/deferred-work.md`, `implementation-artifacts/sprint-status.yaml`, this story file
- Workspace: `story-7-6-review.footprint.json` (with the post-review `review` key), `story-7-6-review.gen.py`, `story-7-6-review.html`, `story-7-6-review.mutation.log`, `story-7-6-review.gates.log`

## Change Log

- 2026-11-29: create-story. D1–D4 recommended; 9 KB divergences listed for Task 0.
- 2026-11-29: D1 ratified (a) → DEC-384.
- 2026-11-30: D2 (b)'s balance-block overwrite argument withdrawn (an already-seeded owner is compared, not written).
- 2026-11-30: D5 ratified (a) → DEC-388.
- 2026-11-30: D2 ratified (a) → DEC-385.
- 2026-11-30: D3 ratified (a) → DEC-386.
- 2026-11-30: D4 ratified (f) → DEC-387 (`u128` internal, clamped exposure); all decisions settled.
- 2026-11-30: D5 added (the DEC-262 pointer divergence); Story 7.9 split off (pre-Ready exact re-check of pass-trusted evidence; `epics.md`, sprint-status).
- 2026-11-30: dev-story — Tasks 0–7 done; draft PRs configuration #16, blockchain #52, KB #101; tests 724 per scheme, mutation 24/25; creator-term refinement recorded on DEC-384.
- 2026-11-30: Task 8 — review page `story-7-6-review.html` (generator `story-7-6-review.gen.py`); status → review.
- 2026-11-30: code review — RD1 → DEC-390, RD2 → DEC-391, RD3 → DEC-392; P1–P17 applied; tests 728 per scheme, mutation 29/31; status → done.
- 2026-11-30: DEC-393 supersedes DEC-391 (the seeded condition served only an FR50-invalid fixture); reverted, fixtures fixed.
