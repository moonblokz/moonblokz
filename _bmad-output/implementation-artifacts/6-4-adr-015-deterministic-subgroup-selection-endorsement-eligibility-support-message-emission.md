# Story 6.4: ADR-015 Deterministic Subgroup Selection & Endorsement-Eligibility Support-Message Emission (FR12, FR56, ADR-015)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 is RATIFIED (Project Lead, 2026-11-09) in a modified form: a stub returns a fixed currency value until Story 7.6, so that the tests run. D2 is RATIFIED as recommended (2026-11-10). D5 is RATIFIED in a reworked form (2026-11-10): later grace rounds are strictly worth more. D8 is RATIFIED with a same-`p` reuse rule and the 4-byte key (2026-11-10). D3, D4, D6, D7 and D9 are RATIFIED as recommended (2026-11-11). All of D1–D9 are ratified.** Task 1, the KB change, runs only after ratification. The ACs are written for the recommended option of each decision, and the AC text names the decision it depends on. If a decision is ratified differently, update the AC before Task 3.
>
> **Story 6.15 (protocol sizing: `u32` W / H / block size, block size as build capacity) runs before this story's dev-story (Project Lead, 2026-11-10).** Before Task 2, refresh the baselines and line numbers below against the post-6.15 `main`, and re-check AC1 (the configuration types and checks 6.15 changes) and AC4's counter width assert, which becomes `SNAKE_CHAIN_LENGTH_MAX ≤ u16::MAX` over 6.15's `u32` capacity.
>
> **Read "Decisions" and "What does not exist" before starting.** This file reconciles `epics.md` Story 6.4 (`:1279-1356`) against the PRD (FR12, FR56), ADR-015, the decision register, the configuration specification and the source. Where they differ, this file wins.
>
> **Baselines (2026-11-09):**
> - `moonblokz-blockchain` `main` = `ddcb1ef` (Story 6.14 merge #31). 351 tests (debug), clippy clean. `api.rs` is 18 031 lines; production code ends near `:6731`, and `mod tests` starts at `:6733`.
> - `moonblokz-configuration` `main` = `d3f3d79` (65 tests + 1 doctest; `config-encoder` 24).
> - `moonblokz-vote` `main` = `921502e` (58 tests). No change is expected.
> - `moonblokz-crypto-lib` `main` = `d1cabaf`. The local checkout is on `chore/rustfmt-default` (`d7b7cdf`, one formatting commit ahead). Do not touch it; 6.4 needs no crypto change.
> - `moonblokz-info` `main` = `ed6b36c` (PR #68).
>
> Line numbers below are for these commits.

## Story

As a blockchain-module developer,
I want the deterministic ADR-015 subgroup primitive and the FR12 endorsement-eligibility checks that decide, when a deviating block at `p` arrives on top of the local active chain at `p − 1`, whether the local node returns a signed support message, and the configuration crate's `required_support` (ID 10) brought to the specification,
so that deviance endorsement is deterministic, grind-resistant and minimal-response, and the approval workflow (6.5–6.7) has exactly the support messages and threshold it needs (FR12, FR56, ADR-015, DEC-172, DEC-183, DEC-185, DEC-187, DEC-192, DEC-197, DEC-198, DEC-200).

## Acceptance Criteria

**AC1 — Configuration: ID 10 `required_support` to the specification, `max_aggregated_signatures` retired, ID 5 = `mining_reward` (`moonblokz-configuration`; DEC-075, DEC-173, DEC-197, DEC-109; D6).**
- **ID 10 becomes literal-only with default 40.**
  - `REGISTRY` `lib.rs:463`: `spec_of(parameter::REQUIRED_SUPPORT, 1, false, 40)`.
  - Add `REQUIRED_SUPPORT` to `PER_BUILD_LIMITED_IDS` (post-6.15 `lib.rs:567-574`), which therefore keeps 6 entries: ID 5 leaves (below) and ID 10 joins. The existing assert (`:542-557`: literal-only, literal default == fallback) then covers ID 10.
- **§6 check 3 is restored in `check_bound`** (`:1636-1691`). The `REQUIRED_SUPPORT` arm (`:1642-1647`) becomes `declared >= 1 && declared <= MAX_AGGREGATED_SIGNATURES as u64` (checks 2 and 3). The capacity is imported, so per spec §4.5 rule 4 the arm stays in `check_bound`, not `check_build_limit`. Rewrite the arm's comment: there is no clamp.
- **DEC-173 ("a build tuned below 40 aggregated signatures refuses chains that keep the default", `decision-register:228`):** an **absent** ID 10 is measured at acceptance by its default against check 3. Mirror the absent-default loop for `CALLER_LIMITED_IDS` (`:1552-1556`), as a `check_bound(REQUIRED_SUPPORT, default)` call when ID 10 is not declared.
  - It is **not** a compile-time assert: that would make such a build fail to compile instead of refusing the chain.
  - Move the `ceiling_fits` expressibility pin (`:612-615`) from ID 5 to ID 10.
  - `every_default_satisfies_its_own_bound` (`tests.rs:204`) then checks 40 against the new arm.
- **The clamp is removed.** `ActiveConfig::required_support(&self) -> u8` (`:1094-1112`) is `narrow_u8(self.resolve(parameter::REQUIRED_SUPPORT))`. Rewrite its doc: ADR-015 `r_eff = min(required_support, ⌊|A'|/2⌋ + 1)`, `m = min(2·r_eff − 1, |A'|)` (DEC-172); literal-only, so it binds no chain state (DEC-197).
- **`max_aggregated_signatures` is retired:**
  - the `MAX_AGGREGATED_SIGNATURES` registry row (`:448`);
  - the accessor (`:1062-1065`);
  - the `check_bound` arm (the withdrawn check 8, `:1648-1659`);
  - its `PER_BUILD_LIMITED_IDS` entry;
  - the `parameter::MAX_AGGREGATED_SIGNATURES` constant (`:251`).
- **ID 5 becomes `mining_reward` (D6).** Add `parameter::MINING_REWARD: u8 = 5` and the registry row `spec_of(parameter::MINING_REWARD, 4, true, 0)` (u32, L/B, default 0, spec §4.1).
  - Add **no accessor** and no check. Story 7.2 adds `mining_reward()` and the FR6 `mined_amount` rule (spec §4.1 note `:154`).
  - Registry density (`:509-519`) and positional lookup stay untouched.
- **Docs and stale text:**
  - `lib.rs:64-66`, `:250-263`, `:562-566`, `:609-611`, `:1094-1109`, `:1504` ("the aggregation ceiling"), `:1610-1617`;
  - `README.md:37` (`required_support` is computable) and `:57` (the clamp).
- **`config-encoder`** (`tools/config-encoder/src/lib.rs`): in `NAMES` (`:75-145`), `("max_aggregated_signatures", …)` (`:83-86`) becomes `("mining_reward", parameter::MINING_REWARD)`. `names_match_the_registry` (`:570-600`) enforces it. Nothing else in the encoder changes.
- **Downstream build break:** `moonblokz-blockchain/src/api.rs:7306` (`code_baked_defaults_reproduce_the_retired_stub`) calls `max_aggregated_signatures()`. Drop that assertion and assert `required_support() == 40` instead.
  - The same test asserts `vote_interest() == 5` (`:7308`). ID 7's default of 50 (DEC-176) is Story 7.2's, so leave it.

**AC2 — The outcome: `ReceiveBlockOutcome::AcceptedAndSendSupport(SupportMessage)` (FR12, AR4; D4).**
- **The type.** `approval.rs` gains a public owned type, re-exported from `lib.rs` next to `ReceiveBlockOutcome` (`lib.rs:43-48`):
  ```rust
  #[cfg_attr(test, derive(Debug))]
  #[derive(PartialEq, Eq)]
  pub struct SupportMessage {
      pub supporter_node_id: u32,
      pub proposer_node_id: u32,
      pub deviation_sequence: u32,
      pub deviation_block_hash: [u8; HASH_SIZE],
      pub support_signature: [u8; MULTI_SIGNATURE_SIZE],
  }
  ```
  - Public fields, with no getters and no `Clone`/`Copy` (system-constraints §0).
  - `support_signature` is the `MultiSignatureTrait::serialize()` bytes (64 B on Schnorr, 48 B on BLS). Never hold the backend `MultiSignature` value: it is about 128 B in memory on crypto-bigint.
  - The bridge (AR12, out of scope) frames it into the 113 B radio `Support` (DEC-187; Story 6.5 changes the radio-lib layout).
- **The variant.** It is added to `ReceiveBlockOutcome` (`api.rs:344-355`). The enum gets **no lifetime** (D4), so update the forward-tag doc (`:326-341`): the support variant is owned, and only Epic 8's `AcceptedAndSendBlock` would borrow.
- **The FR2 gates.** Support is decided once, at the end of `receive_block` (AC3). So the four `outcome == AcceptedSilently` gates (`:2520`, `:2526`, `:2534`, `:2542`) still see `AcceptedSilently` while they run, and the variant replaces it only in the return value. Replace the gate comment (`:2500-2507`) with that statement, so that Epic 8's relay variant knows the rule.
- **The size pin (deferred-work D8, closed here).** A test pins `size_of::<ReceiveBlockOutcome>()` and `size_of::<SupportMessage>()` for the test backend. Record the numbers in the completion notes: about 112 B with Schnorr, carried on the stack only by `receive_block`'s return.

**AC3 — When and on what support is evaluated (FR12, DEC-200; D3).**
- **Where.** Evaluation runs once, at the end of `receive_block`, after `compare_and_switch` (`api.rs:2541-2544`), and only when all of these hold:
  - the outcome is `AcceptedSilently`;
  - the node `is_ready()`;
  - `admitted` is `Some`.
- **Re-find the candidate.** Capture `x`'s `(sequence, hash)` from its admitted entry right after `classify_block`, and look it up again with `BlockTable::find(sequence, hash)` (`blocks.rs:426`).
  - The index cannot point at a reused slot, because nothing is inserted after `tier1_admit`. But the drive or a switch may have deleted the block, and a missing entry means no support.
  - `x`'s creator and `first_voted_node()` come from the `block` view in hand, with no read.
- **The candidate `x`** sits at sequence `p ≥ 1`. Its parent must be the active-chain block at `p − 1`, which must be flagged and lie at or above the horizon root.
- **Let `d` be the active-chain block at `p`** (`ancestor_at(head, p)`). Support is evaluated only in these two shapes (DEC-200):
  - **(a) `d == x`.** `x` is on the active chain, either as a direct head extension or because the switch made it active.
  - **(b) `d ≠ x`, `d.creator() ≠ x.creator()`, and `d` is an approval-less deviation by another proposer.**
    - The creator inequality excludes twins, which are 6.12 / 6.13's.
    - "Approval-less" means no active block above `p` has payload type 4 (the flags cache it).
  - **In both shapes, every active block in `(p, S_head]` must be created by `d`'s creator (`x`'s in shape (a)) and must not have payload type 4.**
    - FR27's "only the deviation creator may extend" is enforced only from 6.7, so this is a real check here. It reads the blocks above `p`: at most `H − 1` of them, because `p + H > S_head` (AC5).
    - A block above `p − 1` other than `d` and its proposer's own blocks is never displaced by support (DEC-200).
  - In every other shape there is no support. For example, `d` was created by `u`, or a block above `p − 1` comes from another creator.
- **The originally-top node `u` at `p − 1`** is read from a validated header. No vote-engine state is needed (D3):
  - in (a), `x.first_voted_node()`. `x` passed Tier 3, and `check_header` with a complete projection requires `first_voted == top_creator()` for a deviation (vote `lib.rs:522-546`);
  - in (b), `d.first_voted_node()` (`d` is active, hence validated).
  - **Why this is sound only above the floor.** Blocks up to a window-anchored joiner's Ready-entry head were validated with `complete = false` (`api.rs:3363-3364`), where `check_header` does not pin the top (vote `lib.rs:541`). Ready extensions and switch replays use `Projection::COMPLETE` (`:4491`, `:5515`).
    - AC5's floor check `p > F`, with `F ≥` the Ready-entry head (AC6), guarantees that `d` and `x` at `p` were validated complete.
    - State this in `evaluate_support`'s doc.
  - **A non-top creator's normal-form block** (`first_voted_node == creator`) passes `check_header` (vote `lib.rs:537-539`), because I-10 grace admission is local and unbuilt. It is therefore classed as a non-deviation and gets no support, which is the safe direction. Record it in the doc.
- **`x` is deviating iff `x.creator() ≠ u`.** In (a) that is `x.creator() ≠ x.first_voted_node()`. In (b), `x`'s own header is not yet validated (side block, Tier 2 only), so compare `x.creator()` with `u` from `d`.
- **`x`'s creator signature against the key at `p − 1` (FR12; "the FR16 intake deferral does not apply"; D3):**
  - **Tier 1 does the check.** `tier1_admit`'s DEC-157 check (`api.rs:2209-2227`) uses a new bound: the parent's sequence when the parent is a flagged active-chain block, and the tail's sequence otherwise.
    - **Soundness (verified at validation).** Any admitted block has `p − 1 ≥ S_head − H ≥ S_tail` (FR58 discard, `intake.rs:57`, with `H < W`), so the new bound is never stricter than today's.
    - A seed source only moves forward, to the newest balance block on the active chain (`commit_block` `:3770-3773`, `move_seed_source` `node_info.rs:178`). A source at or below `p − 1` therefore lies on `x`'s ancestry, and keys never change after registration (`:4219`).
    - `SEED_SOURCE_RELEASED` → independent is correct.
    - A failed signature is then `Rejected(Tier1Failure::CreatorSignatureInvalid)`, which maps to `InvalidEvidence` (`intake.rs:209-213`) at intake, before anything is written: FR16 exact evidence, the existing path.
    - This needs the parent lookup before the check. `find_parent` (`:2301`, a pure RAM lookup) runs after it today; move it ahead without changing the other early returns. The verified bit is set as today.
    - **Known safe case:** a balance block above `p − 1` that lists `x`'s creator (possible in shape (b)) moves the creator's seed source above `p − 1`. `x` then stays unverified and gets no support. Add it to AC9 test 4.
  - **At evaluation time,** `x`'s entry must carry `is_signature_verified()`, else there is no support. This covers a creator whose key is not branch-independent at `p − 1`: unknown, or seeded above `p − 1`.
  - In (a) the per-block step has already verified the signature (Story 6.0, `derive_block` step (c), `:3535-3556`). That closes the deferred-work item "FR16 Ready-state direct-extension signature check → 6.4" (`deferred-work.md:405`) as already built. Add a regression test only if none exists.
- **No support in Collecting or Processing** (FR12 is implicitly ready-state). There is no `A`, no active chain and no currency there.
- **Grace-expiry re-evaluation (DEC-203)** is Story 8.5's work (D9): the expiry timer, the `TickOutcome` variant and the choice of held candidates. The AC4/AC5 evaluation is one private function, `evaluate_support(&mut self, x_idx: u32) -> Option<SupportMessage>`, so that 8.5 calls the same code. Note it in its doc.

**AC4 — The ADR-015 subgroup (FR12, ADR-015, DEC-172, DEC-185, DEC-192; D1, D2, D7).** The math is pure functions in `approval.rs`. The blockchain supplies the inputs.
- **The active set `A` (D2): the specified per-node appearance counter**, operating model §6 `:205`, architecture §7.1 `:771`. `A` is the set of nodes whose count is above zero.
  - **The field.** `active_set: ActiveSetCounter<MAX_NODES>`, a `[u16; MAX_NODES]` (2 KB at 1000 nodes; 32 B on the test chains), plus `tail_creator: u32`, the creator of the current window tail.
    - Counts are checked (`checked_add` / `checked_sub`); an underflow or overflow is a local failure.
    - **Width:** creators only, so a count is at most `W ≤ u16::MAX`. Add a const assert that `SNAKE_CHAIN_LENGTH_MAX ≤ u16::MAX`. Signers (6.6) can double it, so 6.6 re-checks the width (O-037).
  - **Maintenance (Ready only).** The 6.0 / 6.3 steps already read every block they touch, so no step adds a storage read:
    - **Enter the window** (`promote_head_extension`, `promote_replayed`): `+1` for the block's creator. The view is in hand.
    - **Leave the window** (`advance_snake_chain_tail`, and the commit's deferred advances): `−1` for `tail_creator`.
      - Then set `tail_creator` from the new tail. Every advance already reads the new tail (`new_tail_value` → `block_value_at`, `api.rs:4506-4527`). Extend that read to hand back the creator, and do not add a second read (§0.1 rule 3).
    - **Undo** (`undo_active_head` → `undo_committed_block`, which reads the block): `−1` for the undone head's creator.
    - **Restore** (`restore_original`): the inverse of each step, by the same reads.
  - **Build at Ready entry.** `establish_snake_chain_window` (`:5644`), after the trim, walks the window once (`W` reads, `view_retained` `:6171` in one `#[inline(never)]` frame, DEC-136) and sets `tail_creator`.
    - The FR3 pass does not maintain the counter. 6.7 decides how the pass reads `A` at evidence positions.
  - **Reset** the counter and `tail_creator` with the projection: every site that resets `vote_engine`, including `reenter_collecting` `:4781-4782`. Initialize both in `new` / `init` (Miri `init_`, `init_sets_expected_defaults` `:7141`).
  - **`A` at `p − 1`.** In shape (a), and in shape (b) with blocks above `p − 1`, the counter is at the head's state. Correct it arithmetically with the blocks the shape check already read:
    - `−1` for each active block in `[p, S_head]`, by its creator;
    - `+1` for each block those extensions dropped, at sequences `[p − W, S_head − W]` when `≥ 0`. These lie in the horizon (`p + H > S_head`, AC5), with at most `H` reads.
    - Hold the corrections in a small stack list, at most `H` pairs, never a second counter. With the corrections applied to a node's count on the fly, `A` membership is O(1) per node.
  - **Alternative (D2, not recommended):** recompute `A` by a `W`-block walk from `p − 1` at evaluation time. It costs 0 B static, `MAX_NODES` B of stack and up to `W` reads per evaluation.
  - **Only block creators count in 6.4 (D2, D9).** Evidence-block signers, twin-verdict signers and the FR72 / late-node exclusions have no on-chain source yet (6.6, 6.7, 6.13, 7.2).
    - New O-037 records how a signer of a DEC-195 rank bitmap is recovered for the decrement when its block leaves the window, once its own subgroup state is gone.
- **Iterating `A'`.** Loop over node ids `0..=max_known_node_id` (`node_info.rs:240`) and test the corrected count. This is bounded by `MAX_NODES`, with no storage read.
- **`A' = A \ {proposer, u}`.**
  - `|A'|` must be bit-exact (O-030).
  - An empty `A'` means no support.
  - The local node must be in `A'`: `local ∈ A`, `local ≠ proposer` and `local ≠ u` (FR12, DEC-185; the epics AC's "∈ `A`" is corrected).
- **Threshold and size.** `r_eff = min(required_support, ⌊|A'|/2⌋ + 1)` and `m = min(2·r_eff − 1, |A'|)`. `required_support` comes from `self.chain_config.active_configuration()` (literal-only, DEC-197); a missing configuration means no support.
- **The seed (DEC-192, D1, D7).**
  - The preimage is `"MBSEED"` (6 ASCII bytes) ‖ `p` u32 LE ‖ `circulating_currency(p − 1)` u64 LE ‖ `proposer` u32 LE, 22 B in total.
  - `seed = calculate_hash(preimage)` (`moonblokz_chain_types::calculate_hash`, SHA-256, one shot over a stack buffer).
  - **The currency comes from one private stub (D1, ratified),** `fn circulating_currency_at(&self, idx: u32) -> u64`.
    - It returns one named constant, `CIRCULATING_CURRENCY_STUB: u64 = 0` in `approval.rs`, for every block until Story 7.6 replaces the body with the real projection.
    - It needs no test override. Tests run on the stub, and seed tests that need a different currency call the pure seed function with explicit inputs.
    - Its doc names Story 7.6, states that the seed loses its grind resistance until then (AR-013, DEC-192) and is the same on every node, and gives the ordering constraint (D1): 7.6 lands before 8.5 enables production emission.
    - The `idx` parameter is the block `p − 1` (the 7.6 projection is per position). Do not add an `Option`: 7.6 decides how an unserved position (a window-anchored pass's first `W`, DEC-107) is signalled.
- **`node_value(n) = (H(seed ‖ n u32 LE) mod 2³²) · 2³² + n` (D7).**
  - The preimage is 36 B. `mod 2³²` reads the digest as a big-endian unsigned integer, per the KB hash-order convention (`moonblokz-blockchain-algorithm-summary.md:15`), so it is `u32::from_be_bytes(digest[28..32])`.
  - The key is a `u64`. Ties cannot occur: the low word is `n`.
- **Membership is decided by rank counting, with no `m`-sized array** (epics note).
  - The local node is a member iff `#{n ∈ A' : node_value(n) < node_value(local)} < m`.
  - That is one pass over the set: `|A'|` hashes plus the local node's own.
  - Monotonic: growing `m` only adds members.
- **`supporter_vote_sum` is not built here (D5, D9).** No 6.4 code consumes it. 6.6 builds it and 6.7 validates it, with the D5 formula.

**AC5 — The FR12 eligibility checks: all must hold, in this order, RAM-only checks before any storage read. Any failure gives `AcceptedSilently` with no reason (minimal-response) (FR12, DEC-183, DEC-198, DEC-200; D1, D3, D8).** In production, check 2 (the grace seam) always fails, so a Ready block costs no storage read for support until 8.5.
1. **Live sequence (D8).** `p > F`, where `F` is AC6's monotone support floor, refreshed first to `max(F, S_head − H)`.
   - This implies `p + H > S_head`. A drive or switch inside the same `receive_block` can raise `S_head` past intake's FR58 check, and this check catches it.
   - It also makes the window of `p − 1` retained exactly: `p − W ≥ S_tail − H ⇔ p + H > S_head`.
2. **Grace eligibility (D3).** A private seam, `fn grace_admits(&self, creator: u32) -> bool`, called with `x.creator()` from the view, returns `false` until Story 8.5.
   - 8.5 implements it with the Algorithm-5 expansion window over the creator order at `p − 1`, the same order that 8.5's timers walk.
   - Tests override it through the AC9 seam.
   - Its doc amends DEC-200's "`expansion_rank()` seam" (D3).
3. **Non-conflict (AC6).** No live ring entry `(kind = support, proposer = x.creator(), p)` with a different hash key. RAM only.
4. **Replay-completion: no obligation is due at the head (FR12 "obligations that have come due").** Apply `judge_head_extension`'s rule (`api.rs:4449-4476`) with `sequence = S_head + 1`.
   - If `sequence ≥ W`, the block that would drop is the tail when the window is full, and `ancestor_at(head, sequence − W)` otherwise. `classify_tail_drop` (`snake_chain.rs:64`) on it must be `Ok(TailObligation::None)`.
   - If `sequence < W` nothing is due: the genesis growth phase, whose tail #0 is node 0's seed source (`api.rs:14095`).
   - `Err(TailUnreadable)` or a failed `ancestor_at` is local, so no support.
   - **Not** `classify_tail_drop(tail)` unconditionally. That would refuse all support while the chain is shorter than `W`, and every `ready_genesis` fixture is.
   - Factor the "which block drops next" computation out of `judge_head_extension` and share it. Do not duplicate it.
   - The epics note "replay-pending iff it classifies to an obligation" (`epics.md:1322`) omits the due condition; that is a divergence.
5. **Shape, deviation and `u` (AC3).** `ancestor_at` is RAM. Reading `d`'s header and the at most `H − 1` blocks above `p` are the first storage reads.
6. **Resolution stop (DEC-183, I-49), the part with a source in 6.4.** The node holds no retained block at `p` with parent `p − 1` created by `u`.
   - Scan the table for entries whose `parent_ref` is `p − 1`'s index (RAM). Read each child's creator, one read per sibling; `x` itself and `d` are already known.
   - The "holds an approval evidence block for a deviation at `p`" part is Story 6.6's, because the evidence payload format and its `deviation_sequence` accessor do not exist (D9). Today `content_length` accepts only an all-zero approval payload, so no such block can be held.
7. **`local ∈ A'` and local in the subgroup (AC4).** This includes the at most `H` dropped-block reads of the `p − 1` correction, and the `|A'|` hashes.

**AC6 — The non-conflict record (FR12, DEC-198; D8).**
- **The ring.** `NonConflictRing` in `approval.rs`, a field of `Blockchain`. It holds 16 entries of `(kind u8, proposer_or_c u32, sequence u32, key u32)`. Keep that entry layout so the KB's "16 × 13 B ≈ 208 B" stays true in spirit; record the real `size_of`, which padding makes 16 B per entry (256 B) unless packed as `[u8; 13]`. Prefer `[u8; 13]` entries if the code stays simple, and record the choice.
  - `kind`: 0 = support. `1` is reserved for Story 6.13's twin vote; **do not add the twin arm**, only the constant's doc.
  - `key`: the first 4 bytes of the deviation block hash, not `crc32(hash)` (D8). The hash is already a SHA-256 digest.
- **One monotone support floor `F` (D8), a `u32`.** It is the restart floor and the "resolved" boundary in one value.
  - **At every Ready entry** (`establish_snake_chain_window`, `api.rs:5644`), `F = max(F, active head sequence)`. That one function covers the genesis path (`:1455`), FR3 promotion (`:5583`), the restart and the DEC-205 re-entry.
  - **At every evaluation** (AC5 check 1), `F = max(F, S_head − H)`, saturating.
  - **No support at `p ≤ F`.**
  - **An entry at sequence `s` is resolved iff `s ≤ F`.** At that point intake refuses every block at `s` (Story 6.14's FR58 bound, `intake.rs:54`), or the node passed `s` at a Ready entry.
  - **Why monotone.** `S_head` is not monotone: a DEC-205 re-entry to collecting can come back on a lower head (a switch cannot: FR21 admits only tips at or above `S_tail + W − 1`, DEC-209; corrected in code review). A non-monotone "resolved" test could reuse a slot and later admit a conflicting candidate at the same `s`. Reuse only happens at insert, after `F` was raised to cover the reused slot, so `F` keeps that sequence closed forever. This closes the residual of a naive `s + H ≤ S_head` test.
- **Insert:** reuse an empty or resolved slot first. If all 16 are live, reuse a live **support** entry (`kind = 0`) with the **same sequence `p` and a different proposer** (D8, same-`p` reuse). Only if none exists, **abstain** (no support) rather than overwrite (DEC-198). Never reuse a live entry at another sequence, nor one with the same `(proposer, p)`.
- **Conflict:** a live entry with the same `(kind, proposer, sequence)` and a different key. Same key: the node already supported this exact block. **Re-sending** support for the same block is allowed. It costs nothing: FR26's relay dedupe drops duplicates, and re-emission after a lost packet helps.
- **Lifetime.** The ring and `F` are initialized only in `new` / `init`: an empty ring and `F = 0`. They are **never cleared** afterwards, not even by `reenter_collecting` (`:4781-4782`), which resets the projection.
  - A cleared ring after a DEC-205 re-entry to a lower head would allow a second, conflicting support at a sequence the node already supported.
  - Both are non-durable (FR59). A restart is a fresh `init`, so `F` comes from the Ready-entry head (DEC-198).
- **Constructor.** Update `init_sets_expected_defaults` (`api.rs:7141`, an exhaustive destructure) and `init_is_equivalent_to_new` (`:7208`), and run Miri `init_`.

**AC7 — Emission (FR12, DEC-187).**
- **The message.** Build `"MBSUP"` (5 ASCII bytes) ‖ `proposer` u32 LE ‖ `p` u32 LE ‖ `deviation_block_hash` [32], 45 B on the stack, in one `pub(crate) fn support_message_bytes(proposer, sequence, hash) -> [u8; 45]` in `approval.rs`. Story 6.5's intake verification reuses it.
- **The signature.** `self.crypto.multi_sign(&msg)`, then `.serialize()` into `support_signature`. Use `multi_sign`, not `sign` (epics note; ADR-015 aggregation).
  - Sign inside its own `#[inline(never)]` frame. The backend `MultiSignature` (about 128 B on crypto-bigint) and the signer's working set must not overlap the read buffers.
- **The rest.** Record the ring entry. Return `SupportMessage { supporter_node_id: self.local_node_id, … }` in `AcceptedAndSendSupport`.
- **No side effect on chain state.** Issuing support changes neither active-chain selection nor any branch value, `chain_heads` entry or durable state (FR12).

**AC8 — Determinism (FR63, NFR5).**
- **The subgroup is chain-derived.** It must not touch `Prng`: FR63's PRNG is only for randomized behaviour, and ADR-015's seed comes from the chain (DEC-192). Architecture §2.3 removed the vote sub-seed because the FR38 ordering is deterministic (`architecture:198`).
- **The replay test.** Two nodes built from the same blocks and the same seam values, receiving the same deviating block (one through the direct path, one after a sibling arrival order, where applicable), produce byte-identical `SupportMessage`s and identical emit / no-emit decisions. This holds independently of transport origin.

**AC9 — Tests (deterministic; no production divergence).**
- **The test seam** (D3): only `grace_admits` reads a `#[cfg(test)]` override. The currency stub (D1) needs none.
  - Use a `std::thread_local!` inside a `#[cfg(test)] mod test_seams` in `approval.rs`. `lib.rs:1` is an unconditional `#![no_std]`, so add `#[cfg(test)] extern crate std;` at the crate root. Production compiles to the constant: **0 B, no struct field.**
  - Every test that wants emission sets the grace override. The default is the production value.
- **The fixture gap.** Every fixture's local crypto key is node 0's `[1; 32]`, with local id 0 or 5.
  - `new_chain` (`api.rs:7095-7121`) has no `node_zero` parameter: it derives node 0's key from the passed crypto (`:7112`), so a distinct local key would replace the FR69 anchor. `process_genesis` refuses a non-zero local node (`:7567`).
  - **Add one helper** that calls `Blockchain::init` with an explicit node-0 key and the local node's own `Crypto` and id (the pattern at `:8569-8573`). Reach Ready the way `node_ready_from_the_mesh` (`:11242`) does: receive node 0's genesis blocks, then the blocks that register the local node and the other creators.
  - Build `A'` from several registered creators inside the window: `two_creator_chain` `:15687`, `register` / `registration_tx` `:13635` / `:13563`, `NODE_ONE_KEY` `:14796`.
  - Deviation blocks come from `headed(seq, prev, creator, key, consumed, first_voted, recorded, add)` (`:15649`).
- **Unit tests in `approval.rs`:**
  - **Seed preimage bytes.** Assert the 22 B and 36 B layouts byte by byte, not only the hash, with a non-zero currency passed explicitly to the pure function, so the currency field's position and endianness are pinned despite the stub.
  - **The `r_eff`/`m` table:** `|A'| ∈ {0, 1, 2, 3, 4, 100}` × `required_support ∈ {1, 2, 40}`. `|A'| = 0` means no subgroup.
  - **Membership.** Rank counting equals a test-only sort-based reference over random sets, with a deterministic seed. Growing `m` only adds members.
  - **The ring:** insert; conflict; same-hash resend allowed; a resolved slot (`s ≤ F`) reused first; 16 live entries with a same-`p`, other-proposer support entry → that entry is reused (the other entries untouched); 16 live entries without one → abstain; `F` monotone (a lower `S_head` after a raise never re-opens a sequence).
  - **The counter:** `+1` / `−1` and the checked arithmetic; the `p − 1` correction against a recomputed reference.
- **Integration tests in `api.rs`, in a new `// ---- Story 6.4 ----` banner at the end of `mod tests` (after `:18006`; the 6.14 banner is at `:17522`):**
  1. **Direct-extension deviation → `AcceptedAndSendSupport`.** The signature verifies with `verify_multi_signature` over AC7's 45 B against the local public key. Assert the fields.
  2. **Sibling case (b) → support.** `x`'s entry has the verified bit. `x` stays a side block unless FR22 switches to it. Also cover the case where `x` becomes active through the switch.
  3. **No support, one test per check, each with the otherwise-eligible fixture:**
     - Collecting;
     - `x` by `u` (no deviation);
     - local = proposer;
     - local = `u`;
     - local outside the window;
     - local not among the `m` smallest;
     - a conflicting second candidate at the same `(proposer, p)`;
     - `u`'s block at `p` held;
     - an obligation due at the head (a chain longer than `W` whose dropping block carries an obligation);
     - `p + H ≤ S_head` after an in-call head advance;
     - `grace_admits` false (the production default);
     - a block above `p` by another creator (shape (b) fails);
     - `p ≤ F` after a restart;
     - a 16-live ring;
     - a second support after a DEC-205 re-entry to a lower head (the ring survives).
  3b. **A growth-phase chain (`S_head + 1 < W`) emits.** Its tail #0 is a seed source, so this pins the AC5.4 "due" rule.
  3c. **The counter is maintained.** After extensions, a tail advance, a switch and its restore, the counter equals a recomputed window walk.
  3d. **An evaluation in production configuration costs no storage read.** Seams at their defaults; assert with a read-counting storage wrapper (`FaultyStorage` `:13954` is the pattern).
  4. **Tier 1 with a parent on the active chain.** A sibling whose key is seeded inside `(tail, p − 1]` with a bad signature is `Rejected(InvalidEvidence)` and not stored. The same sibling with a key seeded above `p − 1` is admitted unverified and gets no support.
  5. **AC8 replay test.**
  6. **The AC2 size pin.**
- **Configuration tests (`src/tests.rs`):**
  - Rework `empty_override_set_resolves_every_default` (`:169`, `:174`): ID 10 = 40; no ID 5 accessor.
  - Replace `required_support_is_floored_at_acceptance_and_clamped_at_resolution` (`:651-683`), `the_required_support_clamp_reads_the_chains_own_ceiling` (`:686-723`) and `a_computed_required_support_is_floored_by_fallback_and_capped_by_clamp` (`:1298-1334`) with:
    - **check 3** (50 OK, 51 → `BoundViolation(10)`, 0 → `BoundViolation(10)`), templated on `max_aggregated_signatures_is_bounded_by_the_backend_ceiling` (`:1091-1118`), which goes;
    - **literal-only** (bytecode under ID 10 → `BytecodeNotPermitted`);
    - **ID 5 accepts a `mining_reward` literal and bytecode.**
  - `the_aggregation_ceiling_is_uniform_across_backends` (`:1337-1349`) loses its reason, which was tied to the clamp. Replace it with AC1's compile-time assert, and say so in the completion notes.
  - `bytecode_under_a_literal_only_parameter_is_rejected` (`:581-607`) stays registry-driven. Its count is unchanged, because ID 5 leaves and ID 10 joins.
- **Negative checks.** Mutate each of these and confirm a test fails; record each in the completion notes:
  - M1: the `u` exclusion from `A'` removed;
  - M2: `≤` instead of `<` in the rank count;
  - M3: the digest's first 4 bytes instead of the last 4;
  - M4: the conflict check ignoring the hash key;
  - M5: the replay-completion check skipped;
  - M6: Tier 1's bound left at the tail;
  - M7: `A` from the current head instead of `p − 1` (shape (b) with a block above `p − 1` whose creator is otherwise outside the window);
  - M8: replay-completion as an unconditional `classify_tail_drop(tail)`, which test 3b must catch;
  - M9: `F` not monotone (the ring residual).

**AC10 — Gates and footprint.**
- **Gates:** `cargo test --lib` and `cargo clippy --all-targets -- -D warnings` in `moonblokz-blockchain`, `moonblokz-configuration` and `tools/config-encoder`; `cargo fmt --check` in each touched repo; `cargo +nightly miri test init_` in `moonblokz-blockchain` (new fields).
- **Footprint.** Run `tools/footprint` against `main` and add the JSON beside `story-6-14-review.footprint.json`. Expected:
  - **static RAM:** the ring (208–256 B), plus 4 B for `F`, plus the D2 counter (`2·MAX_NODES` B: 2 KB on the reference build, 32 B on the test chains), plus 4 B for `tail_creator`;
  - **flash:** a few KB;
  - **`receive_block` stack:** the read frames stay `#[inline(never)]` (DEC-136), and `multi_sign` gets its own frame (AC7). It must stay under `process_genesis`'s 19.2 KiB peak. Measure `establish_snake_chain_window` too: its window walk is a new read loop.
  - Use the stack-measurement method from the 6.x reviews: read the prologues, because `emit-stack-sizes` reports 0 for some M0+ frames.

## Decisions

Status: D1 **RATIFIED** (Project Lead, 2026-11-09, as a fixed-value stub). D2 **RATIFIED** (2026-11-10, as recommended). D5 **RATIFIED** (2026-11-10, in a reworked form: rounds strictly increasing). D8 **RATIFIED** (2026-11-10, with the same-`p` reuse, 4-byte key). D3, D4, D6, D7, D9 **RATIFIED** (2026-11-11, as recommended). All of D1–D9 are ratified. Proposed register rows: DEC-212..219 for D1–D8 in order. D9 is scoping, recorded in `epics.md` notes. The next free numbers are DEC-212, AR-023 and O-037.

Each decision was checked against system-constraints §0 and §0.1 (DEC-139):
- rule 1, ratified principles before local simplicity;
- rule 2, keep a specified incremental mechanism;
- rule 3, event-time information before new state.

- **D1 — RATIFIED (Project Lead, 2026-11-09, modified): until Story 7.6, `circulating_currency_at` is a stub that returns a fixed value (`CIRCULATING_CURRENCY_STUB = 0`), so the subgroup and its tests run. Story 7.6 replaces the stub with the real projection and must land before 8.5 enables production emission. The sprint order is unchanged. (Proposed DEC-212.)**
  - **Ratification note.** The Project Lead chose a fixed-value stub over the recommended `None` (abstain), so that the tests run without an override. 6.6, 6.7 and 6.13 compute the subgroup on the same stub, so it stays consistent across stories and nodes.
  - **What the stub costs:**
    - Until 7.6, the seed varies only with `p` and the proposer, so it is grindable: AR-013's pre-DEC-192 state, in code only.
    - Production emits nothing before 8.5 (the grace seam), and no chain exists, so nothing is exposed.
  - **Ordering:** 7.6 must land before 8.5, and the 7.6 story must replace the stub. Task 1.6 records this in the 7.6 and 8.5 notes.
  - **The analysis below** is the one the Project Lead ratified against. Options (a) and (c) were not taken; (a) was the `None` form of the same seam.
  - **The problem.** DEC-192 ratified the currency seed: every balance plus every unspent UTXO amount, a `u64`. No such projection exists (confirmed: no total anywhere; UTXO amounts are not in RAM, only the available bits).
    - 7.6 depends on 7.1's UTXO value cache and 7.2's incremental maintenance.
    - `epics.md` marks the dependency (`:1354`), but the order (6.4 before 7.6) is unaddressed. The KB gives no interim rule.
  - **Options:**
    - **(a) A seam that returns `None` until 7.6, so no support.** Production behaviour does not change: the grace seam (D3) already blocks every emission until 8.5. 0 B. The formula, the encodings and the tests are complete; only the source is pending.
    - **(b) Pull a running total forward.** By conservation, a block's net effect on the currency is `mined_amount + replay reward − burned registration prices`; transfers, fees and UTXO surpluses move value without creating any. That is cheap at the head (8 B, an exact negated inverse). But a **window-anchored** joiner cannot start the total without the sum of every unspent UTXO amount, which needs 7.1's value cache or a one-time read of every unspent output in the window. That is 7.6's scope, and it would duplicate 7.6's equivalence test.
    - **(c) Reorder: 7.1 → 7.2 → 7.6 before 6.4.** This is correct, but it moves three Epic-7 stories ahead of the Epic-6 deviance arc. 7.3–7.5 (the mempool) would still follow.
  - **Recommendation (a), with the ordering recorded:**
    - 6.6 (the evidence builder) and 6.7 (evidence validation) compute the subgroup too, as does 6.13 (the twin seed). With (a) they would carry the same `None` seam, so 6.7 could not validate any evidence block, and Tier 3 would have to refuse one as "not evaluable".
    - The Project Lead should decide the order now: either 7.1 / 7.2 / 7.6 run before 6.6, or 6.6–6.7 accept the seam.
    - **This is the one decision that changes the sprint order.** If the Project Lead prefers (c), 6.4 still lands first (it emits nothing either way), and the seam is replaced by 7.6.
  - **Checks:**
    - **§0:** 0 B.
    - **§0.1 rule 1:** DEC-192 is kept in form. The seed formula takes the currency; only its source is a stub, by Project Lead decision, and the stub is the same on every node.
    - **Rule 3:** no new state.
  - **KB:** DEC-192's owner note; FR12's "the Story 7.6 projection" sentence gains the interim rule; epics 6.6, 6.7, 6.13 and 7.6 get notes.

- **D2 — RATIFIED (Project Lead, 2026-11-10, as recommended). `A` is the specified per-node appearance counter (operating model §6 `:205`, architecture §7.1 `:771`), maintained at the window events, with the creator of the next block to leave the window cached from the read every tail advance already does. 6.4 builds creators only. (Proposed DEC-213.)**
  - **The conflict in the KB:**
    - Operating model §6 has both the counter row, "per node a count of appearances | Incremented when a block is applied, decremented when it leaves the window or is undone | per-node counter (about 2 KB at `MAX_NODES = 1000`) … not built (6.4)", and a second row, "Active-node set `A` | Creators inside the active window | Recomputed when evaluated | not stored".
    - Architecture §7.1 budgets the counter (1000 × 2 B).
    - The Epic 6 reconciliation note (`epics.md:1323`) says "`A` via a window walk with a `MAX_NODES`-bit bitmap".
    - FR12 itself says only "derived from active-chain state alone and bounded by `snake_chain_length`".
  - **§0.1 rule 2 (DEC-139)** reads: "When the PRD **or the architecture** specifies incremental maintenance … do not replace it with a recomputation to save code … a storage read per event is not free" (`system-constraints.md:45`). The counter is the architecture's specified mechanism, so the walk would need a bounded and measured cost advantage to replace it.
  - **Counter costs (re-measured at validation):**
    - **RAM:** `2·MAX_NODES` B static (2 KB at 1000) plus 4 B `tail_creator`.
    - **No extra read.** `BlockEntry` stores no creator, but every window advance already reads the new tail (`new_tail_value` → `block_value_at`, `api.rs:4506-4527`), so the next decrement's creator is cached from that read (§0.1 rule 3). The undo and the replay read their blocks anyway.
    - **One `W`-read walk per Ready entry.**
    - **Shape (b):** the counts at `p − 1` are corrected with at most `2H` reads. The blocks above `p` are read by the shape check anyway, and the dropped ones are horizon blocks.
    - **Evaluation cost:** O(`max_known_node_id`) RAM plus `|A'|` hashes.
  - **Walk costs:**
    - 0 B static.
    - `MAX_NODES` B of transient stack. The bitmap form needs `generic_const_exprs` for `(MAX_NODES + 7) / 8`, which is not stable (the reason the crypto generics refactor is deferred).
    - **Up to `W` reads (500 at the default) per evaluation**, after the cheap AC5 checks. Evaluations per `p` are bounded by the grace band, the ring (one per `(proposer, p)`) and the resolution stop, so the worst case is bounded.
    - Story 6.7 recomputes `A` at every evidence block, at Tier 3 and in the FR3 pass, and 6.13 at every verdict, so the walk's cost multiplies there. Those positions can lie below the retained window.
  - **Recommendation: the counter.** It follows the specified mechanism (rule 2), its steady-state cost is O(1) per block with no extra I/O (rule 3), and the walk's only gain is the 2 KB of RAM.
    - If the Project Lead prefers the RAM, the walk is a valid **override of the architecture**. Then the counter rows go from operating model §6 and architecture §7.1, and 6.7 / 6.13 must budget `W` reads per evidence block or verdict.
  - **Signers, recorded as O-037 for both options.** Evidence-block and twin-verdict signers also belong to `A` (DEC-185). Under DEC-195 they are a bitmap over subgroup ranks. Decoding it needs that earlier subgroup's `A` and currency at `p′ − 1`, which are gone by the time the evidence block leaves the window: the counter's decrement needs them, and so would the walk.
    - Owner 6.6 (the payload format): either the payload carries signer ids, or the counter's decrement takes a decoded form retained at admission.
    - 6.4 builds creators only, the only contributor with an on-chain source today.
  - **KB:** operating model §6 (drop the "recomputed" row); architecture §7.1 (unchanged); O-037; I-51's "creators" part becomes built; the epics reconciliation note superseded.

- **D3 — RATIFIED (Project Lead, 2026-11-11, as recommended). Support is evaluated once, at the end of `receive_block`. `u` is read from a validated header. The grace check is a boolean seam, `grace_admits(creator)`, that 8.5 implements over the creator order at `p − 1`. The sibling's signature at `p − 1` is checked at Tier 1, with the bound at the parent's sequence. (Proposed DEC-214; amends DEC-200's "`expansion_rank()` seam".)**
  - **Where:** at the end, after the drive and FR22. The state is then final, and AC3's shape test sees what the node will hold. The FR2 gates are untouched (AC2).
  - **The p − 1 state, by event-time information (rule 3):**
    - The creator order at `p − 1` is needed only for `u` and for the grace band.
    - `u` is in a validated header: `x`'s own in shape (a), `d`'s in shape (b), because `check_header` with a complete projection pins `first_voted_node` to the top at `p − 1`.
    - The **band** is the only remaining consumer of the vote state at `p − 1`.
      - Building it now means a temporary vote-engine undo and redo over the blocks above `p − 1` (shape (b)). That code would be exercised only by injected tests until 8.5.
      - 8.5 owns the Algorithm-5 window and computes the band where its timers already walk the order at `p − 1` (FR47, DEC-203). So the seam is boolean: "does the current expansion admit this creator?"
    - DEC-200's `expansion_rank()` (rank 0 = top only) is the same thing with the ranking moved into 6.4. **Recommend the boolean.**
  - **The signature (FR12: "the FR16 intake deferral does not apply"):**
    - A key whose seed source lies at or below `p − 1` on the active chain is the key of `x`'s branch. So Tier 1's DEC-157 bound can be `p − 1`, not `S_tail`, whenever the parent is a flagged active-chain block.
    - The check, and its exact-evidence rejection, then lands at intake with no new path, and it also tightens DEC-157 for every side block that forks off the active chain (more verified bits, fewer 6.3 pre-pass verifications).
    - A key seeded above `p − 1`, or unknown, leaves `x` unverified, so there is no support.
  - **Checks:**
    - **§0:** no vote-engine undo code, no new field.
    - **§0.1 rule 1:** DEC-157's soundness argument holds (a key on the shared ancestry is branch-independent). DEC-200's trigger is unchanged.
  - **KB:** DEC-200 (seam form); DEC-157 (bound); FR9 Tier 1 case (2) wording; FR12's signature sentence.

- **D4 — RATIFIED (Project Lead, 2026-11-11, as recommended). `SupportMessage` is owned, and `ReceiveBlockOutcome` gets no lifetime. (Proposed DEC-215; amends architecture §3.2's `SupportView<'a>`.)**
  - **The borrowed form** needs a 113 B static scratch buffer in the blockchain (`emit_scratch.rs` is a placeholder) plus a lifetime on every `receive_block` caller.
  - **The owned form** is about 108 B, carried transiently on the return path. The ratified preference is that transient data lives on the stack.
  - **Naming.** `SupportView` stays the name for 6.5's *inbound* borrowed view over received bytes (architecture §3.1 `receive_support`), so the outbound type is `SupportMessage`.
  - **Checks:**
    - **§0:** 0 B static, no derives beyond the enum's.
    - **§0.1:** no ratified principle is touched.
  - **KB:** architecture §3.2 (the variant, and the borrowing note).

- **D5 — RATIFIED (Project Lead, 2026-11-10, a form worked out in discussion, replacing the create-story proposal): an approved deviation at `p` is worth more than any normal block at `p`, and every grace round strictly raises it, so an older approval cannot appear later and win. With `h = ⌊m/2⌋ + 1`, `s_j = I(av_{p−1}(n_j))` the post-interest snapshot (DEC-156) of the node `n_j` at rank `j` of the creator order at `p − 1` (`n_0 = u`, `n_k` = the proposer, `k ≥ 1`), and `cvf = cvf(d) = s_0`: the branch contribution at `p` is `B_k = v(d) + v(e) = h·(cvf + 1) + Σ_{j=0..k} (s_j + 1)`, so `supporter_vote_sum = B_k − cv(d)`. KB only; no 6.4 code. (Proposed DEC-216; closes the deferred-work item "FR12 (a) contradicts FR21 / FR38", owner 6.4.)**
  - **AMENDED (Project Lead, 2026-11-12, code-review discussion): `B_k = h·Σ_{j=0..k} (s_j + vs)`** (`vs` = `vote_scale`, one credit), `supporter_vote_sum = B_k − cv(d)` unchanged. The analysis below records the 2026-11-10 form `h·(cvf + 1) + Σ (s_j + 1)` and why it was replaced:
    - **The cartel route it left open.** A, B and C (ranks 0, 1, 2) collude. A withholds; B is approved in round 1 but holds its evidence back; C is approved in round 2, and the network builds on it. Then B publishes its evidence, and C, D and E — not on B's late-node list (DEC-184 lists only the ranks above B) — extend B's branch at once. On C's branch the next creators are D and E, who withhold. The old form separated the rounds by only `s_2 + 1`, so a few top-ranked blocks reverse the chain: a double spend below `final`.
    - **With `h` on every term,** each later round adds `h·(s + vs)`, while each accomplice block is worth at most `s + vs` (its own votes plus one pumped credit, DEC-176). So about `h` accomplices are needed again, DEC-183's bound. `+vs` rather than `+1`: with `s = 0` a single pumped credit would beat `h·1`.
    - **Consequence accepted:** an approval now outweighs more than `h` of the largest normal blocks, so within `H` it beats any normal branch. Its reach below `final` is `H` (DEC-182). A near-even partition soon carries approvals on both sides, because the creator order alternates between them, and a split with both sides past `H` is AR-016's. The "`41 + k` vs `H`" deferred item is closed.
    - Rejected in the same discussion: a cap on the rounds (an older evidence could tie a later one and divert the chain); `+k` alone (the cartel route stays cheap).
  - **The problem with FR12 (a):**
    - It uses the pre-block votes at `p − 1`, `(⌊m/2⌋+1)·av(x) + av(u)`, and asserts `deviance_creator_vote ≥ 1` for any registered node.
    - **Zero-vote nodes are part of the order** (FR38, DEC-069), and a creator is reset to 0 by its own block (FR37), so a 0-vote fallback proposer is normal.
    - Since DEC-156 the block values are post-interest snapshots. The competing normal block by `u` is worth `I(av(u)) ≥ av(u)`, so with `av(x) = 0` the deviation side loses to it outright.
    - **Rounds are ordered the wrong way.** The value grows with the proposer's own vote, and the order is descending by vote, so a later round's approval is never worth more than an earlier one's.
    - The same claim is repeated in `moonblokz-blockchain-algorithm-summary.md:136-137`, `moonblokz-blockchain-algorythm.md:562` and AR-006.
  - **Why a later round must win (Project Lead, 2026-11-11):** otherwise an earlier round's evidence block, held back and submitted late, would easily divert the chain from the approval the network has since built on. With strictly increasing `B_k` a late older evidence loses at `p` and has fewer blocks above it. In the other direction a newer round can still win over an adopted older approval, but only by `B_k − B_j = Σ_{j<i≤k}(s_i + 1)`, about one block per round, and only with supports given before the DEC-183 stop (a node holding an evidence block for `p` supports nothing more at `p`).
  - **Why each term (Project Lead discussion, 2026-11-10):**
    - **`h·(cvf + 1)` is the DEC-183 withholding margin, in units of the largest normal block** (`u` tops the order, so no normal block at `p` is worth more than `cvf`). It keeps the "about 40 adjacent withholders" threshold DEC-183 ratified, independent of the round and of the proposer.
    - **`Σ_{j=0..k} (s_j + 1)` neutralises the skipped cluster and orders the rounds.** `u`, `x`, …, `n_{k−1}` are exactly the nodes that should have created at `p` (the potential withholders, and the nodes DEC-184 resets), and each can put about one block of value `s_j` on a withheld branch. The `+1` per term makes every round strictly larger, also when votes are 0: `B_{k+1} − B_k = s_{k+1} + 1 ≥ 1`.
    - **`− cv(d)`:** `v(d) = cv(d) = s_k` is fixed by `d`'s header. Without the subtraction the proposer would count twice, and a later, lower-voted proposer could again be worth less.
    - `supporter_vote_sum ≥ 0`, because `cv(d) ≤ cvf` (FR22 (f), DEC-156).
    - **Rejected: `h` on the whole sum** (`h·Σ`). The withholding threshold would grow by about `h` per round, which the `Σ` already makes unnecessary. The overturn depth (AR-006) would grow by about `h` blocks per round, unbounded for a colluding subgroup that picks a low-ranked accomplice (it need not wait for grace). The first-round margin would also swing between 1× and 2× with the proposer's vote.
    - **Rejected: the create-story proposal** `(⌊m/2⌋+1)·(cv(d)+1) + cvf(d)` (later rounds worth less), a pure rank term `+k` (does not neutralise the skipped cluster), and the pure point-value sum without `h` (no withholding margin: about 2–4 withholders would overturn an approval, which DEC-183 rejected).
  - **Example** (`h = 40`, `s_u = 105`, `s_x = 21`, `s_x' = 0`): round 1 `B_1 = 4240 + 128 = 4368`; round 2 `B_2 = 4369`; `u`'s normal block 105.
  - **Verification inputs (6.6 builds, 6.7 checks).** The `s_j` come from the creator order and votes at `p − 1`, the projection 6.7 needs anyway for DEC-184's late-node prefix and FR21's Tier 3 check. Do not compute them from the payload's late-node list: it is truncated (about 50 entries) and its values are taken after the evidence block's interest step, so monotonicity would break past the truncation. The sum is O(`k`) RAM; 6.6 defines its `u64` overflow as checked (flag).
  - **The create-story claim "no projection at `p − 1`" is withdrawn.** It held for the rejected form only, and DEC-184 needs that projection at 6.7 regardless.
  - **AR-006:** the confirmation depth becomes `⌊m/2⌋ + 2 + k` (in units of `cvf`): exact for round 1, and at most one block more per grace round, the inherent cost of "a later round beats every earlier one". Update the published number; do not just flag it.
  - **Ownership.** 6.4 owns the KB correction. 6.6 and 6.7 own the code.
  - **KB:** FR12 formula and consequences (a)/(b) (also `required_support` → `r_eff` in (b)); FR21's evidence-value sentence; FR27's formula sentence (`:205`); `moonblokz-blockchain-algorithm-summary.md:136-137`; `moonblokz-blockchain-algorythm.md:562`; AR-006 (`⌊m/2⌋ + 2 + k`); DEC-200's "the higher-ranked creator wins when both are approved" becomes "the later round (lower-ranked creator) wins, so a late-submitted earlier evidence cannot divert the chain" (amendment note); epics 6.6 / 6.7 notes (the `s_j` source, the overflow).
- **D6 — RATIFIED (Project Lead, 2026-11-11, as recommended). ID 5 is registered as `mining_reward` now (registry row only), not left as a hole. (Proposed DEC-217; refines DEC-109's split between 6.4 and 7.2.)**
  - **The problem.** The registry is dense and positional:
    - `REGISTRY[i].id == i + 1` is const-asserted (`lib.rs:509-519`);
    - lookup is `REGISTRY[id − 1]`;
    - `is_allocated(id)` is `id <= len`;
    - the encoder's `names_match_the_registry` requires every ID to be named.
    - Removing the row renumbers IDs 6–30.
  - **A hole** needs an unallocated-slot mechanism in all four places, which 7.2 would delete again.
  - **Registering `mining_reward`** (u32, L/B, default 0; spec §4.1) is a data row of about 16 B of flash. It makes the crate accept spec-conformant content that declares ID 5.
  - Story 7.2 keeps the accessor and the FR6 `mined_amount` rule (the visible consumer).
  - **Checks:**
    - **§0:** no speculative API; the row is the specification's registry.
    - **§0.1 rule 1:** spec §4.5 (identifiers are permanent once a chain exists; none exists).
  - **KB:** DEC-109 owner note; spec built status; epics 7.2 note ("ID 5 registered by 6.4; 7.2 adds the accessor and the FR6 check").

- **D7 — RATIFIED (Project Lead, 2026-11-11, as recommended). Byte encodings: integers little-endian, ASCII tags without terminators, and the hash taken mod 2³² as the digest's last 4 bytes, big-endian. (Proposed DEC-218; ADR-015 and FR12 gain the encodings.)**
  - **The gap.** The KB never fixes widths, endianness or the reading of `mod 2³²`.
  - **The conflict.** The epics note says `u32::from_le_bytes(H(…)[0..4])`. `moonblokz-blockchain-algorithm-summary.md:15` says "Hash order in tie-breaks: digest as big-endian unsigned integer"; under it, `mod 2³²` is the last 4 bytes, big-endian.
  - **Recommendation:** follow the KB's ratified hash-order convention, because a single rule for "a digest as a number" avoids a second one. The integers inside preimages are LE, as on every chain-types wire field.
  - **The layouts:**
    - seed: `"MBSEED" ‖ p u32 ‖ currency u64 ‖ proposer u32`, 22 B;
    - node value: `seed ‖ id u32`, 36 B;
    - support: `"MBSUP" ‖ proposer u32 ‖ p u32 ‖ hash[32]`, 45 B.
  - **Checks:** §0, nothing.
  - **KB:** ADR-015 (a new encodings section); FR12 and FR26 (ii) cite it; the radio doc's `Support` row cites the 45 B signed content.

- **D8 — RATIFIED (Project Lead, 2026-11-10, with the same-`p` reuse rule and the 4-byte key). The non-conflict ring keys on the hash's first 4 bytes, not `crc32(hash)`. "Resolved" becomes `s ≤ F`, where `F` is one monotone support floor: raised to the head at every Ready entry and to `S_head − H` at every evaluation. It is also DEC-198's restart floor. The ring is never cleared. (Proposed DEC-219; amends DEC-198's "resolved" definition.)**
  - **Key:**
    - The record is local and non-durable, so no other node reads the key.
    - The deviation hash is already a SHA-256 digest, so a 4-byte prefix is as collision-resistant as a CRC of it.
    - It avoids a crc32 implementation in the blockchain crate, which has none today (only private copies in the storage backends).
    - Story 6.5's LRU (`crc32(hash ‖ signature)`, DEC-199) decides its own key.
  - **Resolved:**
    - DEC-198 and FR12 call a sequence resolved when the DEC-183 stop holds for it (an evidence block, or `u`'s block at `p`, is held). Evaluating that per entry needs storage reads, and its evidence half has no source before 6.6.
    - FR58's bound (Story 6.14) gives an exact O(1) point instead: after `s + H ≤ S_head` intake refuses every block at `s`.
    - But `S_head` is not monotone: a DEC-205 re-entry can come back on a lower head (not a switch, DEC-209; corrected in code review). A naive `s + H ≤ S_head` test could therefore reuse a slot, and the node could later support a conflicting candidate at `s`.
    - `F = max(F, S_head − H)`, raised at each evaluation before any reuse, makes the boundary monotone, and no support is ever given at `s ≤ F`. One `u32` serves as both the boundary and the restart floor.
    - **Alternative:** keep DEC-198's DEC-183-based definition. That means per-entry reads, and the evidence half waits for 6.6.
  - **Floor:**
    - DEC-198 says "after a restart". Raising `F` at every Ready entry also covers the DEC-205 re-entry, where the ring survives, and so does `F` (it is a `max`). That is conservative: it costs at most the support for in-flight sequences.
    - **Never clear the ring** (AC6). A ring wiped at a re-entry to a lower head would allow a second, conflicting support.
  - **Grace rounds (Project Lead discussion, 2026-11-10):**
    - The key holds the proposer, so a later round's proposer at the same `p` is a new entry and can be supported (DEC-183 (b): rounds overlap; D5: a later round is worth more).
    - `F` does not close `p` while rounds run: rounds happen while no approved block exists at `p`, and the head moves only by the proposer's own replay blocks above `d` (FR27). Only a head `H` past `p − 1` raises `F` to `p`, and then FR58 already refuses every new block at `p` at intake; `F` adds no restriction there. (Flag for 6.6 / 6.7: `x`'s replay blocks above an approval-less `d` reaching `H` would close `p` by FR58.)
    - **The conflict found, and the fix: same-`p` reuse.** Below about 80 active nodes, `m = |A'|`, so every active node is in every round's subgroup and adds one live entry per round at the same `p`. After 16 failed rounds (about 4 min + 15 × 15 min) every node's ring would be full of live entries, every node would abstain, and the chain would stall at `p` for good. So a full ring reuses a live support entry with the same `p` and a different proposer.
    - **Why that is safe:** the evicted entry guarded another round's proposer `x_j`. If `x_j` later sends a second variant at `p` and the node signs it, the two blocks share creator, sequence and parent: twins, FR70 evidence against `x_j`, handled by 6.12 / 6.13 — the same residual DEC-198 accepts for the restart and the 4-byte key accepts for a ground collision. Entries at other sequences are never overwritten.
    - Rejected: (a) abstain and document (a hyper-local network could not recover by itself); (c) a larger ring (32 slots ≈ 7.5 h, +208 B; it only moves the limit).
  - **Key width (ratified 4 B):** a proposer can grind two deviation blocks with the same 32-bit key in about `2³²` offline attempts; this holds for `crc32(hash)` as well. The result is a twin, FR70 evidence against the grinder, handled by 6.12 / 6.13. An 8-byte prefix (+64 B) was offered and not taken.
  - **Checks:**
    - **§0:** 208–256 B plus 4 B, all ratified by DEC-198; the same-`p` reuse is a few lines, 0 B.
    - **§0.1 rule 1:** DEC-198's abstain-not-overwrite rule is amended for the same-`p` case only, with the twin residual DEC-198 already accepts; its "resolved" wording is amended, not ignored.
    - **Rule 3:** no per-entry state beyond the ring.
  - **KB:** DEC-198's text (the key, the resolved definition, the floor, the same-`p` reuse); FR12's ring sentence; operating model §6 non-conflict row; epics 6.6 / 6.7 note (the FR58 closure of `p` by `x`'s replay blocks).

- **D9 — RATIFIED (Project Lead, 2026-11-11, as recommended). Scope: what 6.4 does not build.** These are not register rows; the owners are recorded in `epics.md` (Task 1.6):
  - the evidence-holding half of the resolution stop → 6.6 (no payload format yet);
  - evidence and verdict signers in `A` → 6.6 / 6.7 / 6.13 (O-037);
  - FR72 and late-node exclusions from `A` → 6.13 / 6.7 / 7.2;
  - `supporter_vote_sum` code → 6.6 / 6.7 (D5);
  - the DEC-203 grace-expiry re-evaluation, the held-candidate selection and a `TickOutcome` support variant → 8.5 (architecture §3.2 has no tick variant for it: flag);
  - FR26 intake and the radio-lib layout → 6.5.

## Tasks / Subtasks

- [x] **Task 1: KB ratification change (after D1–D9 are ratified)** — `moonblokz-info`, own branch and PR (`kb/story-6-4-ratification`). The 6.14 pattern applies: a general-purpose subagent may do it, but review its diff.
  - [x] 1.1 Decision register:
    - DEC-212..219;
    - O-037 (signer decoding, owner 6.6);
    - DEC-192 / DEC-200 / DEC-157 / DEC-198 / DEC-109 amendment notes;
    - DEC-075 / DEC-173 / DEC-197 → built at Task 9.
  - [x] 1.2 PRD:
    - FR12: the interim currency stub, until 7.6 (D1); the formula and consequences (D5), `r_eff` in (b); the signature sentence (D3); the ring key and "resolved" (D8); encodings by reference (D7);
    - FR9 Tier 1 case (2) bound (D3);
    - FR21 evidence-value sentence and FR27's formula sentence (D5);
    - a Provenance bullet;
    - FR-index digest FR12.
  - [x] 1.3 ADR-015:
    - an encodings section (D7);
    - stale l.83 ("No grindable inputs") and l.92 (activity by transaction, contradicting DEC-185);
    - the creators-only build note (D2).
  - [x] 1.4 Architecture:
    - §3.2 `AcceptedAndSendSupport(SupportMessage)` (D4);
    - §4.2 `approval.rs` row;
    - §7.1: the ring's real size (D8); the counter row stays (D2), or goes if the walk is ratified.
  - [x] 1.5 Operating model:
    - §6: drop the "recomputed when evaluated" `A` row (D2: the counter row stays); the non-conflict row (D8);
    - I-37 "the code still clamps (6.4)" → built at Task 9;
    - I-49 (the `u`-block half), I-51 (the creators half) → built at Task 9.
  - [x] 1.6 `epics.md`:
    - the 6.4 notes (D1–D9);
    - 6.6 (evidence stop, `supporter_vote_sum` per D5, O-037, the currency stub);
    - 6.7 (the D5 check, validates on the currency stub until 7.6);
    - 6.13 (the currency, `kind = 1` in the ring, the D8 key, the D7 encoding for the twin seed);
    - 7.2 (ID 5 registered; accessor and FR6 only);
    - 7.6 (replaces the D1 stub; must land before 8.5);
    - risk register AR-013: "the code runs on a fixed-currency stub until 7.6 (D1)";
    - 8.5 (`grace_admits` seam, DEC-203 re-evaluation via `evaluate_support`, the `TickOutcome` variant).
  - [x] 1.7 **Adjacent stale text** (governance cleanup, flag each in the PR):
    - the old tail-hash seeds in `blockchain-adrs/ADR-INDEX.md:107`, `blockchain-implementation.md:363`, DEC-185's "(tail hash for the seed included)" and AR-008 (`risk register:138`);
    - system-constraints §2's "retired … (DEC-197)" → DEC-075;
    - the configuration spec's built-status note for check 3;
    - `moonblokz-blockchain-algorythm.md:562`'s "list of supporting node identifiers" (DEC-195 bitmap).
- [x] **Task 2: Baseline.**
  - Run `cargo test --lib` and clippy in `moonblokz-blockchain`, `moonblokz-configuration`, `tools/config-encoder` and `moonblokz-vote`, and record the counts (expected 351 / 65+1 / 24 / 58).
  - Branch `story-6-4-subgroup-support` off `main` in the blockchain and configuration repos. No worktree.
- [x] **Task 3: Configuration (AC1, D6).**
  - ID 10, check 3, the asserts, the clamp removal, the ID 5 retirement and the `mining_reward` row, the encoder, the README.
  - The AC9 configuration tests.
  - Fix `api.rs:7306` in the blockchain in the same change set; path-deps break the blockchain build otherwise.
  - Land the configuration PR first, or stack the PRs.
- [x] **Task 4: The outcome and the type (AC2, D4).** `SupportMessage`, the variant, the doc rewrite, the gate comment, the size pin. The suite stays green: no production path emits it yet.
- [x] **Task 5: Tier 1 bound (AC3 signature part, D3).** Reorder the parent lookup in `tier1_admit` and pass the parent's sequence when it is a flagged active-chain block. Write AC9 test 4. Run the full suite: the extra verified bits may change which 6.3 pre-pass verifications run. Record any rebased test with its reason.
- [x] **Task 6: `approval.rs` math (AC4, D7).** Seed, `node_value`, `r_eff`/`m`, rank counting, `support_message_bytes`, the test seams. Write the unit tests.
- [x] **Task 7: The ring, the floor and the counter (AC4, AC6; D2, D8).**
  - Ring and `F`: initialized in the constructor only, never cleared.
  - The counter and `tail_creator`: initialized in the constructor, reset with the projection, built at Ready entry, and maintained at the window events through the existing reads.
  - Miri `init_` tests. Write the unit tests and AC9 test 3c.
- [x] **Task 8: Evaluation and emission (AC3, AC5, AC7).** `evaluate_support`, the shape test, the resolution-stop scan, the `p − 1` counter correction, the call at the end of `receive_block`. Write the AC9 integration tests, AC8, and the negative checks M1–M9.
- [x] **Task 9: Gates, footprint and KB built status (AC10).**
  - Gates per AC10. Footprint JSON.
  - KB built status: operating model I-37 / I-49 / I-51 (parts), spec check 3, DEC rows; `deferred-work.md` (D8 closed; the FR16 direct-extension item closed as already built; the FR12 (a) item closed by D5; new items); `sprint-status.yaml`.
  - Draft PRs per repo.

### Review Findings

Code review 2026-11-11 (Fable: Blind Hunter, Edge Case Hunter, Acceptance Auditor). 2 decision-needed (1 dismissed, 1 resolved as b1), 20 patch, 2 defer, 21 dismissed.

- [x] [Review][Decision] `A` at `p − 1` after a switch to a shorter branch — **dismissed (Project Lead, 2026-11-11):** no switch can shorten a matured window (FR21 admissibility `tip ≥ S_tail + W − 1`, DEC-209); before maturity the tail is #0; the short window exists only inside the backward walk, and a DEC-205 re-entry rebuilds the window at the ready entry. The physical window is always `[max(0, S_head − W + 1), S_head]`, so the correction is exact.
- [x] [Review][Patch] D8 / DEC-219 justify the monotone `F` by "a switch to a shorter branch lowers `S_head`", which DEC-209 rules out: the reason is the DEC-205 re-entry to a lower head (and the restart) [story D8; moonblokz-info DEC-219; approval.rs `NonConflictRing` doc]
- [x] [Review][Decision] The mark-bit `p − 1` correction narrows the ratified bound — **resolved (Project Lead, 2026-11-11): option (b1)** — the returning creators go into a transient `[bool; MAX_NODES]` in the evaluation frame (about 1 KB of stack, under the `process_genesis` peak); the counter stays `u16` with `SNAKE_CHAIN_LENGTH_MAX ≤ u16::MAX`; no write to the counter during an evaluation; the DEC-213 note is removed. No story raises a build's window above `u16` (6.15 widened only the protocol; O-038 is about block size); 6.6 re-checks the width with signers.
- [x] [Review][Patch] Apply decision (b1): `[bool; MAX_NODES]` for the returning creators, `u16` counts, the `≤ u16::MAX` assert, drop the mark bit and the DEC-213 note [approval.rs, api.rs, moonblokz-info]
- [x] [Review][Patch] `commit_switch` returns early on a failed deferred advance, yet the caller still records the virtual tail's creator: invalidate the counter on that path [moonblokz-blockchain/src/api.rs `commit_switch`]
- [x] [Review][Patch] `delete_subtree_with_followup` clears the head and tail when it deletes the active head but leaves the counter valid: invalidate it there [moonblokz-blockchain/src/api.rs `delete_subtree_with_followup`]
- [x] [Review][Patch] Shape (b) accepts a side block `x` whose own `first_voted_node` is not `u` (normal form or a wrong top): require `x_first_voted == u`, the safe direction, as for shape (a) [moonblokz-blockchain/src/api.rs `evaluate_support`]
- [x] [Review][Patch] `F` is not raised when the counter is invalid or the configuration is missing: raise it before those early returns (AC6) [moonblokz-blockchain/src/api.rs `evaluate_support`]
- [x] [Review][Patch] `unwind_virtual_advances` reads storage even when the counter is already invalid: return early [moonblokz-blockchain/src/api.rs]
- [x] [Review][Patch] `creator_at` duplicates `header_at`: use `header_at(..).0` (one frame and one function less) [moonblokz-blockchain/src/api.rs]
- [x] [Review][Patch] Dead `p == 0 ||` in check 1 [moonblokz-blockchain/src/api.rs `evaluate_support`]
- [x] [Review][Patch] The ring's struct doc still says it "abstains rather than overwrite"; state the ratified same-`p` reuse [moonblokz-blockchain/src/approval.rs `NonConflictRing`]
- [x] [Review][Patch] Document the `evaluate_support(x_idx, x_creator, x_first_voted)` signature as a deviation from AC3's `(x_idx)` (Story 8.5 reads the header) [story completion notes; api.rs doc]
- [x] [Review][Patch] `no_support_for_a_conflicting_candidate` is refused by the twin shape check, not the ring: use two shape-(b) siblings by one proposer beside another proposer's `d` [api.rs tests]
- [x] [Review][Patch] `support_is_replay_deterministic` claims "whatever the arrival order" but feeds one order: test both orders, each on two nodes, and fix the doc (AC8) [api.rs tests]
- [x] [Review][Patch] `the_parent_correction_matches_a_recomputed_window` never returns a `creator_d` block (`returning_d = 0`) and its mark check is a tautology (`count` masks the bit) [approval.rs tests]
- [x] [Review][Patch] Test 3d counts reads of `d`'s slot only and does not set the seam on entry: count every read (AC9 3d) [api.rs tests]
- [x] [Review][Patch] `only_the_m_smallest_node_values_endorse` asserts only "exactly one": assert it is the one with the smaller `node_value` [api.rs tests]
- [x] [Review][Patch] AC9 test 4, second half, is vacuous (`x` on `b1` fails the shape anyway), and AC3's known safe case is missing (a balance block above `p − 1` listing `x`'s creator, in shape (b)) [api.rs tests]
- [x] [Review][Patch] The returning-blocks path of `local_in_subgroup` (reads below the tail, `returning_d`, the mark-failure exit) has no chain-level test [api.rs tests]
- [x] [Review][Patch] Leftover scaffolding in `no_support_after_the_head_advanced_past_the_horizon` (`let mut chain = [x]`), and its doc should state `H = 7` [api.rs tests]
- [x] [Review][Patch] Ring test: assert the other entries stay untouched after a same-`p` reuse and that a resolved slot is preferred over a same-`p` one; `r_eff`/`m` table: add `(0, 2)` [approval.rs tests]
- [x] [Review][Defer] The DEC-173 refusal path (a backend below 40 refusing an absent ID 10) cannot run on any shipped backend [moonblokz-configuration/src/tests.rs] — deferred, untestable without a sub-40 backend
- [x] [Review][Defer] Evaluation cost once the grace seam opens: `|A'|` SHA-256 hashes plus up to about `2H` reads inside `receive_block`, unmeasured [moonblokz-blockchain/src/api.rs] — deferred to Story 8.5 (first production evaluation)

## What does not exist (do not assume it)

- **No support code at all.** `approval.rs` is a 12-line placeholder (`pub(crate) struct ApprovalState;`). It has no `SupportView`/`SupportMessage` type, no `AcceptedAndSendSupport` variant, and no evidence, twin or verdict types anywhere.
- **No circulating currency.** There is no total, sum or supply anywhere. UTXO amounts are not in RAM (`utxo_output_of` `api.rs:4365` reads storage). `initial_total_network_currency` is not retained. Chain-info serves ID 1 only (`ChainInfoAtHead` `:6719`).
- **No creator in `BlockEntry`** (76 B: hash, parent_ref, sequence, available_utxo, head_ref_count, flags, len). Every creator read is a storage read.
- **No crc32, no incremental SHA-256, no node-id bitmap** in the blockchain crate or chain-types (`calculate_hash(&[u8]) -> [u8; 32]` only).
- **No grace or expansion window** (Story 8.5): `creator.rs`, `scheduler.rs` and `emit_scratch.rs` are placeholders. `TickOutcome` has `Idle` and `SendParentRecoveryRequest` only.
- **No `multi_sign` call in production.** The only production signing is `process_genesis` (content `crypto.sign` at `api.rs:1257`; `BlockBuilder::build_signed` at `:1322`, `:1349`). `self.crypto` is the local node's signer (FR68: it never exposes raw key bytes); the local id is `self.local_node_id` (`:819`).
- **No DEC-194 aggregation** in the crypto-lib: `aggregate_signatures` takes no public keys. This is irrelevant to 6.4 (it never aggregates) but blocks 6.6.
- **No approval payload format:** `content_length` accepts only an all-zero type-4 payload (`moonblokz-chain-types/src/block.rs:266-290`), and `derive_block`'s `_` arm defers type 4 (`api.rs:3684-3689`).
- **No `required_support()` caller** in the blockchain. `max_aggregated_signatures()` has one: the test at `api.rs:7306`.
- **No std-host harness crate.** AR16 tests are in-crate replay tests (`snake_drive_is_replay_deterministic` `:12549`, `horizon_switch_and_release_are_replay_deterministic` `:18006`).

## Dev Notes

### Existing code to reuse (`main` = `ddcb1ef`)

- **Intake:**
  - `receive_block` `api.rs:2471` (gates `:2520-2544`);
  - `classify_block` `intake.rs:109` (`Ok(idx) → AcceptedSilently` `:211`);
  - `tier1_admit` `:2174` (DEC-157 block `:2209-2227`, direct extension `:2316-2337`, side block `:2339-2362`).
- **Validation and the step:**
  - `derive_block` `:3501` (signature step (c) `:3535-3556`, header check `:3715`);
  - `commit_block` `:3751`;
  - `verify_block_creator_signature` `:4194` (`#[inline(never)]`, `Option<bool>`);
  - `key_is_branch_independent(creator, bound)` `:4226`.
- **Chain navigation:**
  - `ancestor_at(from, seq)` `:5538`;
  - `horizon_root()` `:5778`;
  - `active_snake_chain_window()` `:6063`;
  - `active_chain_length()` `:6576`, `verification_horizon()` `:6586`;
  - `view_retained(idx, &mut buf)` `:6171`;
  - `BlockEntry` flags (payload type in bits 3–4, verified bit 5; bits 6–7 free).
- **Tail obligation:** `classify_tail_drop` `snake_chain.rs:64` (`TailObligation::{None, ChainConfig, SeedSource, Utxo}`, RAM only).
- **Ready entry:** `establish_snake_chain_window` `:5644` (the floor goes here).
- **Configuration access:** `self.chain_config.active_configuration()` (see `:6578-6662` for W, H and the UTXO cap).
- **Crypto:**
  - `CryptoTrait::multi_sign(&self, &[u8]) -> MultiSignature`;
  - `verify_multi_signature(&self, msg, &MultiSignature, &PublicKey) -> bool`;
  - `MultiSignatureTrait::{new(&[u8]), serialize() -> &[u8; MULTI_SIGNATURE_SIZE]}` (`moonblokz-crypto-lib/src/lib.rs:265`, `:328-379`);
  - `MULTI_SIGNATURE_SIZE` = 64 (Schnorr), 48 (BLS).
- **Vote:** `VoteEngine::top_creator` / `is_creator_within_rank` (`moonblokz-vote/src/lib.rs:600`, `:670`). 6.4 does not call them (D3); 8.5 will.

### Pitfalls the Epic 5 and 6 reviews kept finding

- **The flag versus the window** (6.14). `is_on_active_chain` also covers the horizon. Window membership for the counter and the `p − 1` correction is by sequence (`[S_tail, S_head]`, `p − W`), never by the flag.
- **Local I/O counted as evidence.** A failed read in the Ready-entry counter build, the `p − 1` correction, the sibling scan or the shape check is local: no support, never a rejection.
- **Stale index after the drive/switch.** Re-find `x` by hash at the end of `receive_block`.
- **The verified bit means "verified under its own branch's key".** Set it only through Tier 1's check (D3), never in `evaluate_support`.
- **Vacuous tests.** Every no-support test must start from a fixture that does emit when the one condition is flipped: build one eligible fixture and mutate it.
- **Doc overclaims.** The `ReceiveBlockOutcome` forward-tag doc, `approval.rs`'s module doc, and the configuration docs listed in AC1.
- **`debug_assert!` as the only guard.** Every AC5 condition is a runtime check.

### Memory and binary size (system-constraints §0)

- **Static RAM:** the ring, 208 B (`[u8; 13]` entries) or 256 B (padded), plus 4 B for `F`, plus the D2 counter `2·MAX_NODES` B (2 KB at 1000; the architecture §7.1 budget) and the 4 B `tail_creator`. D1 / D3 seams are 0 B.
- **Stack:** the `p − 1` correction list (at most `H` pairs, or recompute lazily), and the read buffers `MAX_BLOCK_SIZE` in their own `#[inline(never)]` frames; seed and message buffers 22 / 36 / 45 B; the outcome grows by about 100 B.
- **Code:** the math, the ring, one evaluation function, the counter's maintenance at the window events plus its Ready-entry build, the shared "next dropped block" helper, the Tier 1 reorder.

### Knowledge-base scope (rows to update at build time, Task 9)

- **Operating model:** I-37 (check 3 built), I-49 (the `u`-block half built; the evidence half → 6.6), I-51 (creators built; signers and exclusions pending), §7.6 steps 1–3 (built, with the D3 seam and D9 split), §6 rows.
- **Configuration specification:** check 3 built; the ID 5 / ID 10 rows' built status.
- **Decision register statuses:** DEC-075, DEC-172 (6.4 part), DEC-173, DEC-185 (creators), DEC-187 (6.4 part), DEC-192 (formula built; source pending), DEC-197, DEC-198, DEC-200; the D1–D8 rows.
- **Risk register:** AR-006 (confirmation depth `⌊m/2⌋ + 2 + k`, D5), AR-013 (unchanged until 7.6).

### Divergences found (report, do not resolve silently)

- **FR12 (a)** is false for zero-vote proposers and under post-interest snapshots, and it values later grace rounds below earlier ones (D5).
- **The KB has two `A` mechanisms** (operating model §6's counter row and its "recomputed" row; the epics reconciliation note's walk) (D2).
- **The epics note "replay-pending iff it classifies to an obligation"** (`epics.md:1322`) omits FR12's "come due" condition (AC5 check 4).
- **DEC-173 vs a compile-time assert:** a build below 40 refuses chains with the default; it must not fail to compile (AC1).
- **The seed's currency has no source before 7.6** (D1, ratified as a fixed-value stub; 7.6 must precede 8.5).
- **The tail-hash seed survives** in ADR-INDEX, blockchain-implementation, DEC-185's text, AR-008 and the epics AC ("the seed's tail hash is taken at the same point"), all superseded by DEC-192 (Task 1.7).
- **Epics 6.4 says "local node ∈ `A`";** FR12 and DEC-185 say `A'`. This file follows `A'`.
- **Hash-to-integer:** the epics note (LE, first 4 bytes) versus the KB convention (BE digest) (D7).
- **Architecture §3.2:** `SupportView<'a>` (D4); no tick variant for DEC-203 support (D9 → 8.5).
- **Architecture §6.7** computes grace deadlines from the previous block's arrival timestamp; DEC-186 makes `E` local and mempool-based. Not 6.4's: flag for 8.5.
- **Algorithm 5 step 1** ("only the highest-voted node's block is accepted") reads as a validity rule, while DEC-183 and I-10 make admission local. Flag for 8.5.
- **PRD FR10's annotation** still lists `AcceptedAndSendParentRecoveryRequest`, which was removed in 2026-07 (architecture §3.2). Fix in Task 1.2.
- **FR71's size example** uses `required_support = 50`; the default is now 40. Flag for 6.13.

### Out of scope

- **6.5:** FR26 support intake, the radio-lib `Support` layout, the relay LRU.
- **6.6:** the accumulator, the evidence builder, `supporter_vote_sum`, the evidence half of the resolution stop, O-037, DEC-194 in the crypto-lib.
- **6.7:** evidence validation.
- **6.13:** twin votes (`kind = 1`).
- **7.2:** `mining_reward()` and FR6, the ID 7 default.
- **7.6:** the currency projection.
- **8.5:** `grace_admits`, the DEC-203 re-evaluation, the tick variant, IDs 1, 2 and 31.

### Project Structure Notes

- **`moonblokz-configuration`:** `src/lib.rs`, `src/tests.rs`, `README.md`, `tools/config-encoder/src/lib.rs`.
- **`moonblokz-blockchain`:**
  - `src/approval.rs`: the math, the ring, `SupportMessage`, the test seams, unit tests;
  - `src/api.rs`: the variant, the Tier 1 reorder, `evaluate_support`, the counter maintenance, the fields, the integration tests, the `:7306` fix;
  - `src/lib.rs`: the re-export.
- **`moonblokz-vote`, `moonblokz-chain-types`, `moonblokz-crypto-lib`:** no change.
- **KB** in `moonblokz-info`, own PRs: the ratification in Task 1 and the built status in Task 9.
- **Commits:** `feat(configuration): …` / `feat(blockchain): …`, one behaviour per commit, a "Story 6.4 (ACn)." trailer and the Co-Authored-By line.

### References

- `_bmad-output/planning-artifacts/epics.md`: Epic 6 header `:1035-1072` (E6-2, E6-3, E6-5, E6-14); Story 6.4 `:1279-1356`; 6.5 `:1358`; 6.6 `:1404`; 6.7 `:1469`; 7.2; 7.6 `:1961`; 8.5.
- `moonblokz-info/moonblokz-blockchain-prd.md`: FR9 `:159`, FR12 `:173`, FR16 `:177`, FR21 `:184`, FR26 `:201`, FR27 `:202`, FR37 / FR38 `:216-217`, FR44 / FR47 `:229-232`, FR56 `:247`, FR63 `:262`, FR71 / FR72 `:282-283`.
- `moonblokz-info/blockchain-adrs/ADR-015-approval-subgroup-selection.md` (all).
- `moonblokz-info/moonblokz-decision-register.md`: DEC-069, DEC-075, DEC-109, DEC-156, DEC-157, DEC-172, DEC-173, DEC-183..187, DEC-192, DEC-194, DEC-195, DEC-197..200, DEC-203; O-030, O-033, O-034.
- `moonblokz-info/moonblokz-blockchain-operating-model.md`: I-10, I-36, I-37, I-44, I-49..51; §6 `:204-212`; §7.2 step 7 `:246`; §7.6 `:299-307`.
- `moonblokz-info/moonblokz-blockchain-architecture.md`: §2.3 `:184-198`, §3.1 `:292-297`, §3.2 `:321-352`, §4.2 `:565`, §6.5 `:681-703`, §7.1 `:770-778`.
- `moonblokz-info/moonblokz-configuration-specification.md`: §4.1 `:130-158`, §4.5 `:206-238`, §4.6 `:240-286`, §6 `:349-400`.
- `moonblokz-info/moonblokz-radio-algorythm.md` `:294-305` (`Support`, DEC-187 113 B).
- `moonblokz-info/moonblokz-algorithmic-risk-register.md`: AR-002, AR-006, AR-008, AR-013.
- `moonblokz-info/moonblokz-system-constraints.md`: §0, §0.1, §2.
- `moonblokz-info/moonblokz-blockchain-algorithm-summary.md` `:15`, `:136-137`; `moonblokz-blockchain-algorythm.md` `:562`, `:726-743`.
- `_bmad-output/implementation-artifacts/`:
  - `6-14-…md` (the fixture conventions, the footprint method, the D2 `H < W` bound that AC5's "at most `H` blocks above `p − 1`" relies on);
  - `6-2-…md` (D5 / DEC-156 header snapshots, D6 / DEC-157);
  - `6-0-…md` (the per-block step);
  - `deferred-work.md` `:351` (D8), `:405`, `:482`, `:546`.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), dev-story 2026-11-11; Task 1 (KB) by a general-purpose subagent, diff reviewed.

### Debug Log References

- Baseline (post-6.15 `main`): blockchain `353bf47` 355 tests, configuration `8c223da` 68 + 1 doctest, `config-encoder` 24, vote `6737de1` 58; clippy clean in all.
- Task 5 full run: 356/357 — `fr23_signature_prepass` failed as the story predicted (its forged sibling of an active block is now refused at intake). Rebased, with the reason in its doc.
- First Story 6.4 integration run: storage too small (`Unstorable`) for the longer chains, and a debug-build stack overflow when one test held many fixtures; fixed with a 16-slot test backend and one test per no-support condition.

### Completion Notes List

- **AC1 (configuration, D6).** ID 10 literal-only, default 40, in `PER_BUILD_LIMITED_IDS` (still 6 entries after 6.15: IDs 3, 4, 10, 21, 30, 32). Check 3 restored in `check_bound`; an absent ID 10 is measured by its default at acceptance (DEC-173), a runtime check. The clamp, the accessor, the arm, the row and the constant of `max_aggregated_signatures` are gone; ID 5 is the `mining_reward` data row (no accessor). The encoder names it. `the_aggregation_ceiling_is_uniform_across_backends` is replaced by the compile-time `ceiling_fits(REQUIRED_SUPPORT, MAX_AGGREGATED_SIGNATURES)` pin: the ceiling is no longer on the resolution path, so backend uniformity is not needed. Configuration tests 68 → 67 (5 removed, 4 added).
- **AC2 (D4).** `SupportMessage` is 108 B and `ReceiveBlockOutcome` 112 B on Schnorr (92 / 96 B on BLS), pinned by `the_support_outcome_has_its_pinned_size`; carried only by `receive_block`'s return.
- **AC3 / D3.** Tier 1's DEC-157 bound is the parent's sequence (never below the tail) for a block on a flagged active-chain parent; `find_parent` moved ahead. `fr23_signature_prepass` rebased (its pre-pass case now forges a block on a side block; it reads nothing of the old branch). The FR16 direct-extension item is pinned by `a_forged_direct_extension_is_refused`.
- **AC4 / D2 — the `p − 1` correction (code-review decision b1):** the returning creators go into a transient `[bool; MAX_NODES]` in `local_in_subgroup`'s own frame (about 1 KB of stack at the reference build) instead of a `H`-sized list, which stable Rust cannot size. The counter stays `u16` with `SNAKE_CHAIN_LENGTH_MAX ≤ u16::MAX`, and nothing writes to it during an evaluation. (The first build used a mark bit in the counts; replaced in review.)
- **AC4 counter maintenance.** Head extensions and switch replays `+1`; tail advances `−1` for the cached tail creator, the new tail's creator read by the existing tail-step read (`TailStep { value, creator }`); undo `−1` (`undo_committed_block` returns the creator); a switch's virtual advances decrement eagerly and `commit_switch` only records the new tail creator; a failed switch unwinds them by re-reading up to `advances − 1` creators (failure path only). Built at every ready entry by one window walk; invalidated by every projection reset (`reset_vote_engine`). Window-walk checks after a tail advance, a committed switch with advances, a restore after advances, and a window-anchored entry.
- **AC5 / AC7.** `evaluate_support(x_idx, x_creator, x_first_voted)` runs checks 1–7 in the story order, RAM first; signing is in `sign_support` (`#[inline(never)]`). The "which block drops next" computation is the shared `dropped_by_extension` (also used by `judge_head_extension`).
- **AC6.** The ring is 16 packed `[u8; 13]` entries (208 B) plus `F` (4 B); same-`p` reuse per the ratified D8 addition.
- **AC8.** `support_is_replay_deterministic`: two nodes, same blocks, byte-identical messages (the Schnorr multi-signature is deterministic).
- **AC9 negative checks — every one fails a test** (re-run after the review fixes):
  - M1 `no_support_when_local_is_u`;
  - M2 `rank_counting_matches_a_sorted_reference`, `only_the_m_smallest_node_values_endorse`;
  - M3 `the_node_value_takes_the_digests_last_four_bytes`;
  - M4 `the_ring_records_and_detects_conflicts` (and, at chain level, M11 `no_support_for_a_conflicting_candidate`);
  - M5 `no_support_while_an_obligation_is_due_at_the_head`;
  - M6 `tier1_verifies_a_sibling_against_the_key_at_its_active_parent`;
  - M7: the leaving half by `the_active_set_is_taken_at_the_parent`; the returning half by `a_dropped_block_returns_its_creator_to_the_parent_window` and `a_returning_block_of_ds_creator_keeps_it_in_the_parent_window`;
  - M8 `a_direct_deviation_is_endorsed`;
  - M9 `the_support_floor_is_monotone`.
  - Review additions: M10 (verified bit ignored) `an_unverified_sibling_gets_no_support`; M12 (normal-form sibling) `no_support_for_a_normal_form_sibling`; M13 (another creator above `p`) `no_support_with_another_creator_above_p`.
- **3d** is asserted on the evaluation itself (a direct `evaluate_support` call), counting every read of every slot: `receive_block`'s FR22 comparison may read the active block at `p` regardless.
- **Code review (2026-11-11):**
  - **Code fixes:**
    - the counter is invalidated when `commit_switch` stops early and when the active head is deleted;
    - shape (b) requires `x`'s own `first_voted_node` to be `u`;
    - `F` is raised before the early returns;
    - `unwind_virtual_advances` skips its reads when the counter is invalid;
    - `creator_at` is folded into `header_at`.
  - **Tests:**
    - new: a W = 8 chain carried past genesis (`long_support_chain`), which runs the returning-blocks path;
    - new: the AC3 known safe case (a balance deviation moving `x`'s creator's seed source);
    - new: a normal-form sibling;
    - new: the other AC8 arrival order;
    - two tests now build `x` at `p − 1`'s state, so their shape check is not satisfied by accident.
  - **Documentation:** `evaluate_support` takes `x`'s creator and `first_voted_node`, not only `x_idx` as AC3 sketched; Story 8.5 reads them from the held candidate.
- **Flag for the Project Lead (from the Task 1 KB pass):** under DEC-216 the approval depth is `⌊m/2⌋ + 2 + k`, which reaches the default `H = 50` at `k ≈ 9` grace rounds (about 2 h of stall), while AR-006 / DEC-173 relied on "about 10 below `H`". Recorded in deferred-work, owner PL.
- **Gates (AC10):**
  - blockchain `cargo test --lib`: 393 after the review fixes (389 before; baseline 355);
  - configuration: 67 + 1 doctest;
  - `config-encoder`: 24;
  - vote: 58, unchanged;
  - clippy `--all-targets -D warnings` and `cargo fmt --check`: clean in each touched repo;
  - `cargo +nightly miri test init_`: 6 passed.
- **Footprint** (`story-6-4-review.footprint.json`, reference build against `main`):
  - static RAM 101 216 → 103 432 B (+2216 B = counter 2000 + tail creator 4 + ring 208 + `F` 4);
  - flash 51 504 → 53 248 B (re-measured after the review fixes; RAM and stacks unchanged);
  - `receive_block` stack 11 976 → 12 120 B;
  - `initialize_from_storage` stack 15 888 → 15 920 B;
  - `process_genesis` peak unchanged at 19 264 B, under the 24 KB Core 1 stack.
  - `establish_snake_chain_window`'s new window walk is inside `initialize_from_storage` and `process_genesis`; its read buffer has its own frame.
- **PRs (draft):** moonblokz-configuration #7, moonblokz-blockchain #33, moonblokz-info #70 (ratification and built status).

### File List

- `moonblokz-configuration/src/lib.rs`, `src/tests.rs`, `README.md`, `tools/config-encoder/src/lib.rs`
- `moonblokz-blockchain/src/approval.rs`, `src/api.rs`, `src/lib.rs`
- `moonblokz-info/`: decision register, blockchain PRD, PRD FR index, ADR-015, ADR index, architecture, operating model, algorithmic risk register, algorithm summary, algorythm doc, radio algorythm, configuration specification, system constraints, blockchain implementation, glossary
- `_bmad-output/planning-artifacts/epics.md`; `_bmad-output/implementation-artifacts/deferred-work.md`, `sprint-status.yaml`, this file
- `story-6-4-review.footprint.json`

## Change Log

- 2026-11-12: D5 amended by the Project Lead after the code review: `B_k = h·Σ_{j=0..k} (s_j + vs)` (the adjacent-cartel route through a late earlier-round evidence; `+vs` against a pumped credit). The approval now beats any normal branch within `H`, and the depth-vs-`H` deferred item is closed. KB only: DEC-216, DEC-183, DEC-182, FR12, FR21, FR27, AR-006, the algorithm docs, epics 6.4, 6.6 and 6.7.
- 2026-11-11: Code review (Fable: Blind Hunter, Edge Case Hunter, Acceptance Auditor). 2 decision-needed: the short-window finding dismissed (no switch shortens a matured window, DEC-209), the mark bit replaced by option (b1). 20 patches applied, 2 deferred, 21 dismissed. The D8 / DEC-219 rationale corrected (the DEC-205 re-entry, not a switch, lowers `S_head`).
- 2026-11-11: dev-story complete; status → review. Configuration, blockchain and KB changes in draft PRs (configuration #7, blockchain #33, KB #70). The D2 `p − 1` correction is built with a mark bit (`SNAKE_CHAIN_LENGTH_MAX ≤ 32 767`). The approval-depth vs `H` interaction is flagged for the Project Lead.
- 2026-11-11: D9 ratified as recommended; with it all of D1–D9 are ratified, and dev-story starts (Task 1 KB ratification first).
- 2026-11-11: D7 ratified as recommended (LE integers, unterminated ASCII tags, `mod 2³²` = last 4 digest bytes BE; the 6.13 twin seed follows the same encoding).
- 2026-11-11: D6 ratified as recommended (ID 5 registered as the `mining_reward` data row; accessor and FR6 check in 7.2; DEC-228's ID 31 precedent).
- 2026-11-11: D4 ratified as recommended (owned `SupportMessage`, no lifetime on `ReceiveBlockOutcome`).
- 2026-11-11: D3 ratified as recommended (after a walkthrough of where `u` comes from: the Tier 3-validated `first_voted_node` of `x` in shape (a) or `d` in shape (b), sound above the `F` floor). D5 rationale recorded: a later round must win so a late-submitted earlier evidence cannot divert the chain; DEC-200's "higher-ranked wins" sentence added to D5's KB amendments.
- 2026-11-10: D8 ratified with an addition found in discussion: a full ring reuses a live support entry with the same `p` and a different proposer before abstaining, so 16 failed grace rounds in a small network (`m = |A'|`) cannot stall the chain at `p`; the residual is a twin (FR70 evidence). 4-byte key kept (8-byte offered). AC6 insert rule and AC9 ring tests updated; the FR58 closure of `p` by a proposer's replay blocks flagged for 6.6 / 6.7.
- 2026-11-10: D2 ratified as recommended (the per-node counter). D5 ratified in a reworked form after Project Lead discussion: `B_k = h·(cvf+1) + Σ_{j=0..k}(s_j+1)`, `supporter_vote_sum = B_k − cv(d)`, so an approved deviation beats any normal block and every grace round strictly raises it; `h` only on the margin term; AR-006 depth becomes `⌊m/2⌋+2+k`; the "no projection at `p − 1`" claim withdrawn (DEC-184 needs it at 6.7). Also checked against post-6.15 `main`: DEC-212..219 and O-037 are still free (6.15 used DEC-220..228, O-038); AC1's `PER_BUILD_LIMITED_IDS` now has 6 entries (IDs 3, 4, 5, 21, 30, 32 after 6.15) and stays at 6 after the ID 5 / ID 10 swap.
- 2026-11-10: Story 6.15 (protocol sizing) was inserted ahead of this story's dev-story by the Project Lead; baselines and line numbers must be refreshed after it.
- 2026-11-09: D1 ratified by the Project Lead in a modified form: a fixed-value currency stub (`CIRCULATING_CURRENCY_STUB = 0`) until Story 7.6, so the tests run. AC4's seed bullet, AC5 (the currency check removed and the checks renumbered), AC9 (one test seam, the explicit-currency seed test) and Tasks 1.2 / 1.6 updated. 7.6 must land before 8.5; the sprint order is unchanged.
- 2026-11-09: Checklist validation by a fresh-context validator (6 major, 9 minor, no blocker; the D3 Tier 1 bound verified sound). Applied:
  - AC5.5 replay-completion uses the "due at the head" rule of `judge_head_extension` (not the bare tail);
  - AC6: one monotone floor `F` doubles as DEC-198's resolved boundary, and the ring is never cleared (closes the `S_head`-shrink and re-entry double-support holes);
  - AC1: DEC-173 is measured at acceptance for an absent ID 10, not by a compile-time assert;
  - the AC9 fixture recipe (`Blockchain::init` with an explicit node 0, `node_ready_from_the_mesh`);
  - **D2 reversed to the specified counter** under DEC-139 rule 2 (the architecture specifies it; the next tail's creator is cached from an existing read);
  - D8 worded as an amendment of DEC-198;
  - AC5 reordered RAM-first, plus `p + H > S_head`;
  - the AC3 floor dependency of the header-read `u`, and the I-10 note;
  - the shape (b) twin exclusion and the above-`p` rule for both shapes;
  - `BlockTable::find`; `extern crate std` for the seams; AC8's §2.3 attribution; the `multi_sign` frame;
  - corrected references (`build_signed`, `headed`, `lib.rs` re-export, KB file names, the test banner position).
- 2026-11-09: Story created (create-story). D1–D9 proposed for Project Lead ratification (proposed DEC-212..219, O-037); status → ready-for-dev. Research covered the blockchain intake, validation and window seams, the KB's FR12 / ADR-015 / decision-register state with its contradictions, and the configuration and crypto crates. Ultimate context engine analysis completed - comprehensive developer guide created.
