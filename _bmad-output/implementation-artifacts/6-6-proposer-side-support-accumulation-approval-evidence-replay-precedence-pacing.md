# Story 6.6: Proposer-Side Support Accumulation, Approval Evidence Block & Replay-Precedence Pacing (FR27, FR29)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 is SUPERSEDED (Project Lead, 2026-11-14): DEC-194 moves to the new Story 6.16 (k256 Schnorr backend, zkcrypto BLS, allocating backends removed), which runs before this story's dev-story. AC1 and Task 3 are built there; this story consumes the resulting `aggregate_signatures(signatures, key bytes, message)`. After 6.16, refresh the baselines, AC1's citations, the stack figures (k256 types, not crypto-bigint's) and AC7's aggregation frame. D2 and D3 are RATIFIED (Project Lead, 2026-11-14) as recommended; D4 is RATIFIED (2026-11-16) as option (c), the in-place rewind; D5 is RATIFIED (2026-11-16) as option (a); D6 is RATIFIED (2026-11-16) as option (a); D7 is RATIFIED (2026-11-16) as option (b), creators only; D8 is RATIFIED (2026-11-16): `late_count u16`; D9 is RATIFIED (2026-11-16) as recommended. All decisions are settled.** Dev-story starts only after Story 6.16 is done (it runs first); then Task 1 (the KB ratification change) comes first. Each AC names the decision it depends on, and the ACs follow the ratified options.
>
> **Refreshed 2026-11-17 (after Story 6.16 merged; Project Lead: Story 6.17 runs first).** This story's dev-story starts after **6.16 (done)** and **6.17 (BLS on the chain)**; re-take the baselines from the 6.17 merge commits at dev-story start. What changed for this story:
> - **AC1 is built** (6.16): `aggregate_signatures(signatures, public_keys: &[&[u8; PUBLIC_KEY_SIZE]], message)` with the DEC-194 seed over all `r`, all keys and the message (no count), big-endian `count u16 ‖ s ‖ r₁…r_k`, a full point check, no multiscalar call. BLS takes the keys and ignores them. The crypto-bigint figures below (128 B parsed signatures, 96 B parsed keys, `r_bytes`) no longer apply: k256 types hold bytes only.
> - **Two preconditions the crypto crate states and does not check** (6.16 review): every contribution is verified against its key before aggregating, and the signers are distinct. D3's intake verification and D2's "one support per rank" satisfy both; keep them that way and say so in the builder's doc.
> - **Stack baselines after 6.16** (Schnorr, `story-6-16-review.footprint.json`): `receive_block` 18 612, `initialize_from_storage` 22 364, `process_genesis` 25 692 (the peak), `on_tick` 1 008, `receive_support` 10 724 B; Core 1 **32 768 B** (DEC-137 amended). 6.17 sets a Core 1 per BLS scheme.
> - **Measured aggregation cost** on the built trait (QEMU, 40 signers; instructions / painted stack): Schnorr aggregate 1.5 M / 1.1 KB, verify 1.02 G / 6.1 KB; min-sig aggregate 1.06 G / 9.8 KB; min-pk aggregate 2.86 G / **22.7 KB**. AC7's frame estimates are restated below.
> - **BLS is in scope** (after 6.17): the accumulator, the builder and the payload are written once, scheme-generic, from the crypto constants; this story's tests run under all three schemes in 6.17's matrix (D13). See AC4, AC7, AC9 and "What does not exist".
>
> **Read "Decisions" and "What does not exist" before starting.** This file reconciles `epics.md` Story 6.6 (`:1428-1504`) against the PRD (FR12, FR16, FR27, FR29, FR58, FR63), the decision register, the architecture, the operating model, ADR-015 and the source. Where they differ, this file wins.
>
> **Baselines (2026-11-14):**
> - `moonblokz-blockchain` `main` = `79ba625` (Story 6.5 merge #34). 429 tests. `api.rs` is 20 956 lines; production code ends at about `:7651`, and `mod tests {` is at `:7654` (its `#[cfg(test)]` at `:7653`). The Story 6.5 test banner is at `:20175` and runs to the end of the file. `approval.rs` is 1 014 lines (`mod tests` `:633`).
> - `moonblokz-crypto-lib` `origin/main` = `367c5e1` (PR #1, rustfmt-default). The local checkout is still on the merged branch `chore/rustfmt-default` (`d7b7cdf`, content identical) and its local `main` ref is stale (`d1cabaf`). **Task 2 switches it to `main` and fast-forwards before branching.** Crypto line numbers below are for `367c5e1`.
> - `moonblokz-chain-types` `main` = `50d52d0`, `moonblokz-vote` `main` = `6737de1`, `moonblokz-configuration` `main` = `774d928` (no change expected), `moonblokz-mempool` `main` = `2bcaad3` (no change).
> - `moonblokz-info` `main` = `af47afb` (PR #72, the 6.5 ratification and built status).
> - Footprint after 6.5 (`story-6-5-review.footprint.json`): blockchain static RAM 104 976 B, flash 56 688 B; stack `receive_block` 12 008, `initialize_from_storage` 15 808, `process_genesis` 19 152 (the peak), `on_tick` 1 008, `receive_support` 4 016; Core-1 reservation 24 576 B.
> - Next free register numbers: **DEC-235**, **O-039**, **AR-025**.
>
> Line numbers below are for these commits.

## Story

As a blockchain-module developer,
I want the FR27 proposer-side accumulator that collects the subgroup's Accepted supports for the local node's own deviation, the builder of the signed approval evidence block (DEC-194 aggregation, DEC-195 layout as amended here, DEC-216 value, DEC-184 late-node list), the evidence half of the FR12 resolution stop, and the FR29 precedence-and-pacing decision function,
so that a deviation proposer can turn a subgroup majority into a valid evidence block within bounded memory, in a deterministic order, without its own replay blocks closing the proposal, and Epic 8 only has to emit what this story builds (FR27, FR29, FR12, FR63, NFR1, NFR5).

## Acceptance Criteria

**AC1 — DEC-194 aggregation in `moonblokz-crypto-lib` (D1). MOVED to Story 6.16 (2026-11-14); kept below as the requirement 6.16 inherits. The interoperability bullet lapses with the malachite and num-bigint-dig backends removed.**
- `CryptoTrait::aggregate_signatures` (`lib.rs:366`) becomes:
  ```rust
  fn aggregate_signatures(&self, signatures: &[&MultiSignature], public_keys: &[&[u8; PUBLIC_KEY_SIZE]], message: &[u8]) -> Result<AggregatedSignature, CryptoError>;
  ```
  - The keys are passed as their **32 B wire bytes** (D1): the aggregation only hashes them, and a parsed crypto-bigint `PublicKey` is 96 B and costs a square-root decompression each (`schnorr_crypto_bigint_signer.rs:24-32`, `:63-82`); at 50 signers the parsed form would add 4.8 KB of stack and 50 decompressions.
  - `signatures.len() != public_keys.len()` is an error, as are an empty slice and more than `MAX_AGGREGATED_SIGNATURES` (today's checks, `schnorr_crypto_bigint_signer.rs:627`).
  - `verify_aggregated_signature` (`:373`) keeps its signature (it already takes `&[&PublicKey]`, which it needs as points); it hashes each key's wire bytes for the seed.
- **The Schnorr weight seed** (all three Schnorr backends: crypto-bigint aggregate `:622-666` / verify `:668-749`; malachite aggregate `:626` / `:649` / `:659`, verify `:677` / `:699`; num-bigint-dig aggregate `:554` / `:577` / `:587`, verify `:600` / `:617`):
  - is `tagged_hash("aggregate", r₁ ‖ … ‖ rₙ ‖ P₁ ‖ … ‖ Pₙ ‖ message)`, where `rᵢ` is the 32 B x-coordinate wire form and `Pᵢ` the 32 B public key, in slice order (crypto algorithm doc `:394-402`);
  - replaces `tagged_hash("aggregate", r_sum, r_sum, message)`. The per-signer weight derivation from the seed (`H("rand", seed, i, i) mod (n−1) + 1`) is unchanged;
  - is computed by streaming the hash (no `n × 64 B` concatenation buffer);
  - is recomputed identically by verification from the aggregate's `r` list and the passed keys.
- **BLS** takes the keys and ignores them (it ignores `message` already, `:227`). The constant sizes are unchanged.
- **Schnorr-backend interoperability (D1, ratified).** The three Schnorr backends must produce byte-identical aggregates from the same inputs and must verify each other's aggregates.
  - **The known difference:** the `"rand"` index encoding. Index 0 is `[]` in crypto-bigint (`trim_u32_le_bytes` `:317`) and in malachite, but `[0]` in num-bigint-dig (`BigInt::to_bytes_le`, `schnorr_num_bigint_dig_signer.rs:583`), so `s` differs today whenever index 0 is weighted (always).
  - **Canonical form:** crypto-bigint's (the shipped backend). Align the others to it in the same crypto-lib PR, on both the aggregate and the verify side. The DEC-194 seed uses the fixed 32 B wire forms of `rᵢ` and `Pᵢ` (no trimming).
  - **Audit the whole aggregate path** (seed, weight derivation, the `mod (n − 1) + 1` reduction, the `s` accumulation, serialization) for any further encoding difference, and fix each the same way. If single-signature or multi-signature signing / verification also differs across backends, record it as a divergence (not in this story's scope) and tell the Project Lead.
- **Tests (crypto-lib):**
  - round trip per backend;
  - a swapped key order, a swapped signature order, a wrong key and a dropped signer each fail verification;
  - **cross-backend:** fixed serialized `MultiSignature` bytes and keys fed to all three backends give the same seed and the same aggregate bytes, pinned as one vector; an aggregate made by each backend verifies in the other two. Write these first and see them fail on `main` (the index-0 difference);
  - `./run_tests.sh` green (it covers every backend feature); `./run_miri.sh` green (BLS backend).
- **Doc:** the crypto algorithm doc `:192` (signature) and `:394-395` (old seed) move to built (KB); in the crypto-lib repo, `README.md:103` (example call) and `docs/schnorr-implementation-model.md:45` (old seed).
- **Callers:** the blockchain's `NoCrypto` stub (`api.rs:7979`) gains the parameter. The workspace scratch crate `test_crypto/src/main.rs` also calls it (not a gated crate; fix it or note it). Nothing else calls `aggregate_signatures` today.

**AC2 — chain-types: the approval payload (D7, D8; E6-1; closes deferred-work D52).**
- `BlockBuilder` gains `approval_payload_mut(&mut self, len: usize) -> Result<&mut [u8], BlockError>`: it sets the payload length and hands out the builder's own payload buffer, so the blockchain writes the evidence (and the crypto lib serializes the aggregate) straight into it, with no second 1.9 KB payload buffer on the stack. Header-type handling follows `set_chain_config_payload` (`block.rs:675-694`): accepted when the header's type is 0 or 4, refused otherwise and when `len > MAX_PAYLOAD_SIZE`. (Departs from the copy-in setter pattern for the stack reason only; record it in the doc.)
- **`content_length`'s type-4 arm** (`block.rs:293-298`) frames the DEC-195 layout (D7, ratified: the bitmap stays) structurally from its own fields: `8 + 4 + 1 + ⌈m/8⌉ + agg_len(n) + w + 8·L`, where `m` is the `m u8` (refused above `2·MAX_AGGREGATED_SIGNATURES − 1`), `n` the bitmap's population count, `agg_len` the backend's aggregated-signature length (`AGGREGATED_SIGNATURE_CONSTANT_SIZE + AGGREGATED_SIGNATURE_VARIABLE_SIZE · n`, the crypto-lib constants; on Schnorr the aggregate's leading `count u16` must equal `n`), `w = 2` (`late_count u16`, D8) and `L` the `late_count`. Bits beyond `m` are not checked here (that is 6.7's Tier 1).
  - It returns `None` when the framed length exceeds the stored payload, `n == 0`, `n > MAX_AGGREGATED_SIGNATURES`, or `L` overflows the frame. Trailing bytes beyond the framed length are padding and are ignored, exactly as for the other types. This is what closes D52: a bit flip in padding no longer loses the block.
  - The empty payload (length 0) is no longer accepted: a type-4 block always carries its content.
  - The two pinning tests flip: chain-types `content_length_answers_an_empty_approval_and_refuses_a_populated_one` (`:1252-1266`) and blockchain `fr59_restart_skips_a_slot_whose_length_cannot_be_recovered` (`api.rs:12562`, whose unmeasurable fixture becomes a type-4 payload whose framed length exceeds the slot).
- **`ApprovalView<'a>`** (chain-types, next to `BlockView`) with `from_payload(&'a [u8]) -> Option<Self>` (the same framing as `content_length`) and **one** accessor, `deviation_sequence() -> u32`. That is the only reader 6.6 needs (AC6); Story 6.7 adds the rest (`supporter_vote_sum`, signers, aggregate, late list, DEC-143). No derives.
- No Tier-1 change: the DEC-195 Tier-1 structure checks are 6.7's (`staged_validation.rs:305` stays a no-op arm).

**AC3 — vote crate: what the projection needs (D4).**
- No `Clone` and no copy of the engine (D4, ratified (c)): the projection rewinds and restores the live engine in place (AC7).
- A public `grown(&self, value: u32) -> Result<u32, VoteEngineError>` exposing the FR37 step-1 interest of the private `apply_growth_to_value` (`lib.rs:257-260`) under the engine's parameters (the DEC-156 post-interest snapshot `I(av)`). It fails like that function does: on overflow and on an unparameterized engine (`params()` `:196`).
- A public order predicate `ranks_above(&self, a: u32, b: u32) -> bool` implementing exactly the creator-order rule (accumulated vote descending, ties by ascending node id, as `is_creator_within_rank_ties_follow_ascending_node_id` `:1751` pins). Refactor `top_creator` (`:600`), `creator_at_rank` (`:623`) and `is_creator_within_rank` (`:670`) onto it so the rule exists once; their tests stay unchanged.
- No other change. `undo_block` (`:429`) and `apply_block` (`:323`) are used as they are.

**AC4 — The accumulator and its open seam (FR27; D2, D5).**
- `approval.rs` gains `ApprovalAccumulator` (one `Blockchain` field, `approval`, written in `init` through an in-place `init(&mut MaybeUninit)` like `ActiveSetCounter`, `api.rs:1151-1203`; `new` and both exhaustive constructor tests extended, `:8090`, `:8170`):
  ```rust
  pub(crate) struct ApprovalAccumulator {
      p: u32,                                          // deviation_sequence; NONE_SEQ (u32::MAX) = no accumulator
      hash: [u8; HASH_SIZE],                           // hash(d)
      m: u8, r_eff: u8, held: u8,
      members: [u32; 2 * MAX_AGGREGATED_SIGNATURES - 1], // subgroup in rank order (ascending node_value), first m valid
      ranks: [u8; MAX_AGGREGATED_SIGNATURES],          // rank of each held support, first `held` valid
      sigs: [[u8; MULTI_SIGNATURE_SIZE]; MAX_AGGREGATED_SIGNATURES], // serialized wire form, never parsed structs
  }
  ```
  - About 3 686 B with Schnorr (396 + 50 + 3 200 + 40); with BLS the `sigs` field follows `MULTI_SIGNATURE_SIZE`: about 2 886 B under `bls-min-sig` (48 B × 50) and 5 286 B under `bls-min-pk` (96 B × 50). Document all three in architecture §7.1 (replacing the ~3.4 KB Schnorr estimate and the KB's BLS "`MAX_BLOCK_SIZE` buffer" row, which D2's wire-form storage supersedes).
  - `MAX_AGGREGATED_SIGNATURES` is imported from the crypto-lib (the blockchain does not import it today).
- **`open_approval(&mut self, d_idx: u32) -> bool`** (`pub(crate)`, `#[cfg_attr(not(test), allow(dead_code))]` with a doc naming its consumers, Stories 8.3 / 8.5, which call it when the local node creates a deviation block):
  - requires Ready, a valid active-set counter, the active configuration, `d` held with creator `local_node_id` in deviation form (`creator ≠ first_voted_node`), its parent `p − 1` on the active chain, `p + H > S_head`, and **`p > F`** (`non_conflict.floor()`); otherwise `false` and nothing changes. `p > F` is DEC-214's soundness bound: blocks at or below the ready-entry head were validated with an incomplete projection, so their `cv` / `cvf` snapshots, which D4's rewind undoes, are not verified; and no supporter on this chain supports `p ≤ F` anyway;
  - computes the subgroup **once** (event-time, D2): `A'` at `p − 1` by the existing `p − 1` correction of `in_subgroup_at` (`api.rs:3190`), `r_eff`, `m` and the `m` member ids sorted by ascending `node_value` (ADR-015).
    - **Algorithm:** one pass over the ids `0..=last_node` that pass the existing membership predicate (`A'` at `p − 1`), keeping the `m` smallest `node_value`s by bounded insertion into a transient `[u64; 2·MAX_AGGREGATED_SIGNATURES − 1]` (792 B, beside the existing transient `[bool; MAX_NODES]`), then writing the ids (the low word of `node_value`) into `members`.
    - **Share only the predicate:** factor the `A'`-at-`p − 1` membership computation (the correction and the `[bool; MAX_NODES]`) into one helper that both paths call. 6.4 / 6.5 keep their single-node rank count (`in_subgroup`, `approval.rs:107`, no array), so their frames and results stay byte-identical;
  - in the DEC-200 sibling case (the active block at `p` is another proposer's approval-less deviation `y@p`, with only its proposer's blocks above) the same correction applies, with `y`'s creator as the creator above `p − 1`;
  - replaces any previous accumulator (one at a time; a new deviation supersedes, FR27 "a new accumulator is created only if the local node again becomes a deviation proposer");
  - `|A'| = 0` (no approval can form, ADR-015) returns `false`.
- **Not durable.** The constructor value is "none". `reenter_collecting` (`:5578`, DEC-205) and the FR5 recovery (`recover_from_failed_pass`, `:3723`) clear it. FR59 restart constructs a fresh module, so nothing else is needed.

**AC5 — Accumulation at intake (FR26 / FR27; D3).**
- `support_signature_holds` (`:2896`) and `support_is_acceptable` (`:2748`) report whether the signature was **verified** or **deferred** (a private tri-state or `Option<bool>`; no public change). `receive_support`'s public outcome is unchanged.
- **The own tuple skips (iv-b).** When an accumulator is open and the support's `(deviation_sequence, hash, proposer)` equals `(p, hash, local_node_id)`, FR26's (iv-b) (`in_subgroup_at`: `|A'|` SHA-256 hashes plus reads) is not run: step 2 below answers the same question from `members` (D2's reason, §0.1 rule 2). All other FR26 checks run as before.
- In `receive_support` (`:2722`), after all FR26 checks pass and **before** the dedupe insert (`:2738`), for that own tuple:
  1. **RAM-only liveness check** of the accumulator (AC6, the RAM half). If it fails, clear the accumulator (this is a `&mut` site) and continue as a plain relay decision.
  2. **Rank (authoritative FR27 subgroup check, DEC-200 / DEC-233):** the supporter's rank `j` is its position in `members[..m]`. Not a member: **`Rejected`** (D3).
  3. **Already complete** (`held == r_eff`) or rank `j` already held (nonce freedom: one support per rank, the first one wins): not stored; the outcome stays `Accepted`.
  4. **Signature:** if step-7 verification was deferred, verify now against the supporter's registered key (`node_info.public_key_of`; a registered key never changes, `node_info.rs:124` takes `watermark + 1` only, so the head's key is the key at `p − 1`). A failure is **`Rejected`** (D3). A verified support is not verified again.
  5. Store `ranks[held] = j`, `sigs[held] = body signature bytes`, `held += 1`.
- Supports for any other tuple are untouched (relay only, FR26).
- Cost: at most one extra multi-signature verification per accumulated support, only where FR26 deferred it (the DEC-200 sibling case), and none on the direct case.

**AC6 — Lifecycle predicate and the evidence half of the resolution stop (FR12, FR27; D5).**
- **`approval_live(&self) -> bool`**, the single **pure** predicate for "discard / release / stop". It never mutates. Its callers `build_evidence_block` and `approval_step` only return `None` / `Hold` on `false` (they never clear the accumulator); the accumulator is cleared only at `&mut` sites (the AC5 intake hook, `open_approval`, re-entry to collecting, FR5 recovery).
  - RAM half (checked first, also at every AC5 add): an accumulator exists; `blocks.find(p, &hash)` holds `d`; `d`'s parent is flagged on the active chain at `p − 1` (window membership by sequence, not by the flag alone — the 6.14 pitfall); `p > F` (AC4); and, **only while `held < r_eff`**, `p + H > S_head` (D6: a complete package may be carried past the bound by its own replays).
  - Read half (checked before a deferred verification in AC5 and in AC7 / AC8): no **validated** evidence block for any deviation at `p` is held (`holds_evidence_at(p)`), and no **validated** block by `u = first_voted(d)` at `p` that is a child of `p − 1` (`creator_block_at(.., validated_only = true)`, `:3140`).
  - "Validated" = on the active chain or signature-verified (the RAM flags 6.5 uses). Unverified blocks never stop or discard (liveness, DEC-233 precedent).
  - The proposer's own emitted evidence, once held, makes the predicate false: that is the FR27 **release**. The discard and the release are one rule.
- **`holds_evidence_at(p) -> Option<bool>`:** a RAM scan of the block table for payload type 4 (`blocks.rs:205`) whose entry is validated, then one read per hit; require the read header's `payload_type() == 4` before `ApprovalView::from_payload` (test-only `stamp_payload_type` entries, `api.rs:20389`, `:20524`, carry transaction payloads that could frame by chance), then compare `deviation_sequence()` (AC2). A failed read gives `None`.
  - **For the discard** `None` counts as "not held": local I/O never discards.
  - **For emission** (below) `None` counts as "held" (no support), the conservative side of 6.4's `!= Some(false)` (`api.rs:3044`).
- **6.4's emission stop gains the evidence half** (`evaluate_support` `:2961`, step 6, today the `u`-block half only, doc `:2945`): a node holding a validated evidence block for any deviation at `p` emits no support at `p` (DEC-183).
- **In the same change the emission's `u`-block half moves to `validated_only = true`** (D5; closes deferred-work "6.4's emission stop counts unverified `u`-blocks"). This amends ratified DEC-233 ("6.4's emission keeps stopping at any held `u`-block", register `:179`) and the 6.4 doc at `api.rs:3042` ("the signer's conservative side"). The 6.5 test `an_unverified_u_block_stops_emission_but_not_relay` (`api.rs:20620`, its N13 / N15) flips its emission assertion; rename it accordingly.
- **FR12 replay-completion at `p` (D6).** 6.4's check (4) (`api.rs:3007-3015`) no longer looks at the drop of the next head extension. It checks the drop that the candidate `x` itself makes at `p`: the block at `p − W` (none while `p < W`, i.e. while the chain was shorter than `W` at `p`), found as `ancestor_at(x_parent, p − W)`, must give `tail_drop_binding(classify_tail_drop(..), &x) == Advance` (`snake_chain.rs:63`, `:96`).
  - For an `x` on the active chain this is already guaranteed by its Tier 3 (`judge_head_extension`); for a side `x` it is the same rule checked early.
  - `p > S_head − H` keeps the block within the horizon retention (`p − W ≥ S_tail − H`). An unreadable or released block (`TailUnreadable`, or not found) gives no support (local I/O never endorses).
  - The 6.4 test `no_support_while_an_obligation_is_due_at_the_head` (`api.rs:19856`) flips: on `W = 7`, `x` at #6 drops nothing, so it is now supported although the next extension would drop #0's seed source. Keep it as the D6 pin, renamed; add the converse (an `x` whose own drop is obligated and that does not carry the replay gets no support).
- **Every other 6.4 / 6.5 test stays green unchanged.**

**AC7 — The evidence block builder (FR27, FR21 value, DEC-184, DEC-194, DEC-216; D4, D7, D8).**
- **`build_evidence_block(&mut self, tip_idx: u32, now: u64) -> Option<Block>`** (`pub(crate)`, `#[cfg_attr(not(test), allow(dead_code))]`, consumer Story 8.3 / 8.4), where `tip_idx` is the current tip of the deviation-bearing branch (`d` or the proposer's last replay block above it):
  - requires `approval_live()` (read half included) and `held == r_eff`; otherwise `None`;
  - is reachable only from a root whose stack allows it: `on_tick` (Epic 8's creation pull, `NextCall::At(now)`), **never from `receive_block`** (refreshed 2026-11-17: `receive_block` is 18 612 B with k256; the builder adds its `BlockBuilder` and the projection's read buffer, about 4 KB, plus the aggregation, about 5 KB on Schnorr and 9.8 / 22.7 KB on min-sig / min-pk, which no Core 1 with DEC-137's 25 % margin over the deepest root covers). Record this rule in its doc;
  - requires the tip to be `d` or a block above `d` on `d`'s branch, all by `local_node_id`; otherwise `None`.
- **The projection (D4, ratified (c)): a scoped in-place rewind of the live vote engine.** One private helper in `api.rs` owns the whole rewind and its restore, so no caller can leave the engine rewound; Story 6.7 (Tier 3 of an incoming evidence) and Story 8.5 (the sibling's `cv` / `cvf`) reuse it. No copy of the engine is made.
  1. **Pre-check (RAM, before any mutation):** every active block in `(p − 1, S_head]` and, in the sibling case, every block of the proposer's branch in `[p, tip]` is held in the block table. Otherwise `None` with nothing changed.
  2. **Rewind:** `undo_block` on the live engine over the active blocks above `p − 1`, from the head down, one read per block (at most `H − 1` while the package is incomplete, D6, plus the replays emitted after completion).
     - A failure here (a read or a refused undo) **restores**: re-apply, bottom-up, the blocks already undone in this call (their reads have just succeeded; storage is not written during the call). Then return `None`.
  3. **Read at `p − 1`:** the creator order (`ranks_above`): `u` must equal `first_voted(d)` (else a local inconsistency: restore, `None`); the proposer's rank `k ≥ 1`; `B_k = h · Σ_{j=0..k} (s_j + vs)` with `h = ⌊m/2⌋ + 1`, `s_j = grown(av_{p−1}(n_j))`, `vs = vote_scale`; `supporter_vote_sum = B_k − cv(d)`, checked `u64` (overflow: restore, `None`; DEC-216). The late-node ids (the nodes ranked above the proposer except `u`, in creator order) are written straight into the payload's late-entry id slots (AC2's buffer), as many as fit (step 5). O(`MAX_NODES`), no sort.
  4. **To the tip:**
     - **direct case** (the tip is the active head): re-apply, bottom-up, the blocks undone in step 2. The engine is back at the head, which is the tip.
     - **DEC-200 sibling case:** `apply_block` over the proposer's own branch `d ..= tip` (blocks the live engine has never applied). Read the late values (step 5). Then `undo_block` them top-down, and re-apply the active blocks undone in step 2.
     - A failure while applying the proposer's own branch first undoes what of it was applied, then re-applies the active blocks; the result is `None`.
  5. **Late values:** each late entry's vote is `grown(av_tip(n))` (after the evidence block's interest step, DEC-184). The count `L` is the largest prefix with `8 + 4 + 1 + 4·r_eff + agg_len(r_eff) + 4 + 8·L ≤ block_size_limit() − HEADER_SIZE` (ID 3, `api.rs:7550`).
  6. **A failure while restoring the active chain** (re-applying a block undone in this call) is the 6.3 `RestoreFailed` case: the engine no longer matches the projection, so the node re-enters collecting (`reenter_collecting(now)`, DEC-205, the `compare_and_switch` precedent `api.rs:5549-5560`) and the result is `None`. Expected only on a transient hardware read fault: the call writes no storage, so a block read moments earlier reads again.
  - **Invariant, tested:** after every outcome except step 6, the live engine is byte-identical to its state before the call.
- **The aggregate (D1, D2).** Build `MultiSignature::new(&sigs[i])` and take the 32 B registered key bytes (`node_info.public_key_of`) for the held supports **in ascending rank order**, then call `aggregate_signatures(&sig_refs, &key_refs, &support_message_bytes(local, p, &hash))` once (`support_message_bytes`, `approval.rs:129`) and serialize the result straight into the payload slice (`AggregatedSignatureTrait::serialize(&mut [u8])`). A crypto error returns `None`.
- **The payload (D7, D8), little-endian:**
  ```
  supporter_vote_sum u64 ‖ deviation_sequence u32 ‖ m u8 ‖ signer bitmap (⌈m/8⌉ B)
  ‖ aggregated signature (crypto-lib serialization, signers in ascending rank) ‖ late_count u16 ‖ late entries (node_id u32 ‖ accumulated_vote u32) × late_count
  ```
  - **The bitmap (DEC-195; bit order fixed here, D7):** subgroup rank `j` (ascending `node_value`) is bit `j % 8` (value `1 << (j % 8)`) of byte `j / 8`, LSB-first; bits at positions `≥ m` are zero. Exactly `r_eff` bits are set (D2).
  - At `required_support = 40` with Schnorr (`m = 79`): fixed part 8 + 4 + 1 + 10 + 1 314 + 2 = 1 339 B, room for 69 late entries in a 2016 B block. At `required_support = 50` (`m = 99`): 1 662 B, room for 29. Under BLS the aggregate is constant (6.17's derived layouts): `bls-min-sig` 8 + 4 + 1 + 10 + 50 + 2 = 75 B, room for 229 late entries (payload 1 910 B); `bls-min-pk` 123 B, room for 217 (payload 1 862 B). All of it computed from the constants, never written as literals.
- **The header (FR27 overrides, FR45 for the rest):** the current block `version`, `sequence = tip.sequence + 1` (refused at `u32::MAX`), `creator = local_node_id`, `consumed_votes = 0`, `first_voted_node = local_node_id`, `consumed_votes_from_first_voted_node = 0`, `previous_hash = hash(tip)`; signed with `BlockBuilder::build_signed(&self.crypto)` (`block.rs:824`, the `process_genesis` precedent; it refuses version 0).
  - **`mined_amount` is not an FR27 override** (FR27: "Only the header overrides above … apply"). It follows FR45: the chain-config `mining_reward` (ID 5, DEC-084 / DEC-217) at the block's sequence. Until Story 7.2 adds its accessor it is the code-baked default 0; 7.2 replaces it in the helper (add a 7.2 epics note).
  - **`payload_type`** is set by the payload setter, not by the helper (replays use types 1–3, the evidence 4).
  - Factor the header into one helper, `post_deviation_header(tip_seq, tip_hash)`, the one place that encodes I-11's header rule (consumers: this builder; Epic 9's replay creation reuses it).
- **No lasting state change** (except step 6's re-entry). The builder rewinds and restores the vote engine, and does not admit, emit or release anything: the created block goes through the shared acceptance path when Epic 8 emits it (FR45: created-then-accepted ≡ inbound-accepted), and that admission releases the accumulator (AC6).
- **Stack.** All transient. The `BlockBuilder` (about 2 KB, holding the payload) lives in the builder's frame. Two further `#[inline(never)]` frames run one after the other, never nested:
  - **the projection:** one `MAX_BLOCK_SIZE` read buffer per step in the rewind helper's frame (about 2 KB), no engine copy;
  - **the aggregation** (refreshed for the 6.16 types), at `r_eff = 50`: 50 parsed `MultiSignature`s in their wire size (`MULTI_SIGNATURE_SIZE`: 3 200 / 2 400 / 4 800 B for Schnorr / min-sig / min-pk), the key-byte and signature reference slices (about 400 B), the `AggregatedSignature` result (Schnorr about 1 640 B: `count`, `s`, 50 × 32 B `r`; BLS one point), plus the crypto call's own frame, measured at 40 signers as 1.1 KB (Schnorr), 9.8 KB (min-sig) and 22.7 KB (min-pk): about 5 KB, 12 KB and 28 KB.
  - **Expected peak** (refreshed): the builder frame plus the aggregation, about 7 KB (Schnorr), 14 KB (min-sig) and 30 KB (min-pk) above the calling root; `build_signed`'s 2 016 B local runs after the aggregation returns and does not add to it (but signing under min-pk is itself 41.3 KB, the deepest crypto frame: compare both). From `on_tick` (1 008 B) that is within the 32 KiB Schnorr Core 1; under BLS it must fit the per-scheme Core 1 that 6.17 sets. Measure it per scheme (AC10).

**AC8 — The FR29 decision function (FR27, FR29, FR58; D6, D9).**
- ```rust
  pub(crate) enum ApprovalStep { Evidence, Replay, WaitUntil(u64), Hold }
  pub(crate) fn approval_step(&self, tip_seq: u32, obligation: Result<TailObligation, TailUnreadable>, last_emit_ms: u64, now: u64) -> ApprovalStep
  ```
  `#[cfg_attr(not(test), allow(dead_code))]`, consumer Story 8.4 (which owns the deadline and the emission) and Stories 9.2–9.5 (which build the replay content). `obligation` is the `snake_chain::classify_tail_drop` (`snake_chain.rs:63`) result for the block the next extension of the branch would drop, computed by the caller. `last_emit_ms` is the time the deviation block or the last replay block on this branch was emitted.
- **Rules, in order:**
  1. `!approval_live()` → `Hold` (nothing to do for this proposal).
  2. `Err(TailUnreadable)` → `Hold`. An unreadable tail is never treated as `TailObligation::None` (the doc at `snake_chain.rs:43-45`).
  3. `Ok(TailObligation::None)` (the next extension drops no obligated tail): `held == r_eff` → `Evidence`; otherwise `Hold` (wait for supports). The evidence is never delayed by the pacing (FR29) and never gated by FR45's fill threshold or timer (FR27).
  4. A replay is due and **`held < r_eff`**: if the replay block at `tip_seq + 1` would put `p ≤ (tip_seq + 1) − H` (it would close `p` by the support floor `F` and FR58) → **`Hold`** (D6 (a) 2: supports keep arriving under the amended FR12, and the obligated tail block is not dropped because nothing extends). With `held == r_eff` the cap does not apply.
  5. Otherwise `now ≥ last_emit_ms + deviation_replay_insertion_delay_ms()` → `Replay`, else `WaitUntil(last_emit_ms + delay)` (saturating). The delay is read at the active head's post-state (DEC-197) through `active_configuration()`; a missing configuration → `Hold`.
- **Precedence is not re-implemented.** A type-4 block can only extend where the drop is clean (`tail_drop_binding`, `snake_chain.rs:96-116`, enforced by `judge_head_extension`, `api.rs:5204`), so the tail-fallout order of the replays is forced by Story 9.1's binding; rule 2 / 3 only read it. The FR3-pass ordering AC (`epics.md:1477`) is met by the same binding in the pass: pin it with a test (AC9), no new code.
- **No new state.** The last-emission time is the caller's (D9: the FR29 insertion delay becomes FR46's fifth tracked deadline, owned by 8.4).

**AC9 — Tests (FR63 / NFR5).** In `approval.rs` (units) and `api.rs` (behind a "Story 6.6" banner after the 6.5 tests). Every rejection or stop test mutates one thing of a passing fixture; every deferred test pins that the deferred check *would* have failed.
1. **Open:** direct case (head = `p − 1` and head = `d`) and sibling case (`y@p` active, `x@p` held off-chain) give the same `members` as an independent recomputation; every refusal precondition of AC4 returns `false` with no state change (including `p ≤ F`); a second open replaces the first.
2. **Accumulate:** feed `support_by(..)` (6.5 fixture, `api.rs:20193`) supports in a fixed order: a non-member → `Rejected` and not stored; a duplicate rank with a fresh valid signature → `Accepted`, not stored; a bad signature in the sibling case → `Rejected`; past `r_eff` → `Accepted`, not stored; a support for another tuple → untouched. In the direct case no second verification runs (count verifications with a counting crypto double or by the verified/deferred tri-state).
3. **Lifecycle:** each discard trigger clears the accumulator (validated evidence at `p` for another deviation; validated `u`-block at `p`; `p − 1` leaves the active chain by a switch; `d` deleted; re-entry to collecting); an **unverified** `u`-block and an **unverified** evidence block do not; the proposer's own evidence, admitted, releases it; a sibling whose active head is a heavier approval-less `y@p` keeps it (DEC-200).
4. **6.4 changes:** a validated evidence at `p` stops emission, an unverified one does not, a failed evidence read stops it; an unverified `u`-block no longer stops emission (the flipped 6.5 test); FR12 replay-completion at `p` (the flipped 6.4 test and its converse, AC6). In the own-tuple path the (iv-b) helper is not called (count calls or assert on a fixture where it would fail).
5. **Builder:** at threshold, `build_evidence_block` yields a block that (a) `content_length` frames exactly, (b) a second node admits through `receive_block` as a direct extension of `d`, (c) has the override header, (d) whose bitmap has exactly the held ranks set (LSB-first, nothing at or beyond `m`) and whose aggregate verifies with `verify_aggregated_signature` against those signers' keys in rank order, (e) whose `supporter_vote_sum` equals an independently hand-computed DEC-216 value on a fixture with `k ≥ 2` and a credit in `d`, (f) whose late list equals the hand-computed prefix and values, truncated at a small `block_size_limit`. Direct case and sibling case. Below threshold → `None`.
6. **`content_length`:** structural framing, padding bit flips ignored (D52), every `None` case of AC2.
7. **FR29:** every branch of `approval_step`, including the D6 cap exactly at the boundary while incomplete (`p = tip_seq + 1 − H` holds, `p = tip_seq + 2 − H` replays), the cap lifted with `held == r_eff` and an obligated drop (replays proceed, and `approval_live` stays true past the bound), `TailUnreadable`, the delay before the first replay (relative to `d`), between replays, and none before the evidence.
8. **Ordering pin:** an evidence block offered where the next drop is obligated is refused at Ready (`judge_head_extension`) and in the FR3 pass.
8b. **The scoped rewind (D4):** after a successful build, the live engine is byte-identical to its state before (compare every node's accumulated vote); a read failure injected during the rewind (`FailingReadStorage` with an attempt counter, the 6.5 fixture) gives `None` and a byte-identical engine; a failure on the sibling branch's first application gives `None` and a byte-identical engine; a failure injected while re-applying an undone active block re-enters collecting; a refused pre-check (a block above `p − 1` not held) changes nothing.
9. **AR16 replay:** a fixed support stream (with duplicates, non-members, a bad signature) and a fixed tick sequence, run twice on fresh modules, give byte-identical evidence blocks and `approval_step` results.
10. **Negative checks (mutation runs; back up and byte-compare the mutated file, never trust a killed run).** Each mutation must fail at least one test: N1 store a non-member; N2 skip the deferred verification; N3 verify twice in the direct case (count); N4 accept a second support for a held rank; N5 aggregate in arrival order instead of rank order; N6 drop `vs` from `B_k`; N7 use `av` instead of `grown(av)`; N8 include `u` in the late list; N9 late values before the interest step; N10 off-by-one in the D6 cap; N11 apply the delay before the evidence; N12 count an unverified `u`-block in the discard; N13 forget the evidence half in `evaluate_support`; N14 `content_length` accepting trailing non-zero beyond the frame as content; N15 the DEC-194 seed without the public keys (crypto-lib test); N16 read the order from the live engine instead of the rewound copy (sibling case); N17 skip the forward apply (late values at `p − 1`); N18 count an unverified evidence block in `holds_evidence_at`; N19 no clear in `reenter_collecting`; N20 threshold at `required_support` instead of `r_eff`; N21 drop the `p + H > S_head` / `p > F` RAM half; N22 the DEC-194 seed with the keys in arrival order; N23 keep the 6.4 replay-completion at the head (D6); N24 apply the D6 cap with `held == r_eff`; N25 no restore after a rewind-pass failure; N26 a failed restore not escalated to re-entry; N27 the sibling branch left applied after reading the tip values; N28 the bitmap written MSB-first; N29 a bitmap bit set for a non-held rank.
11. **Three schemes (refreshed 2026-11-17).** The whole Story 6.6 suite runs under `schnorr`, `bls-min-sig` and `bls-min-pk` (6.17's matrix, D13): fixtures size-generic (no 64-, 32- or 1 314-literals), the payload's fixed part and late-entry room asserted from the constants, the builder's evidence admitted by a second node under each scheme, and the aggregate verified (`verify_aggregated_signature`) against the held keys in rank order. Order-binding (a swapped rank order fails) is asserted under `schnorr` only: a BLS sum does not depend on the order.

**AC10 — Gates, footprint and KB (§0).**
- crypto-lib: no change expected (AC1 was built in 6.16; its `run_miri.sh` is gone, the crate forbids `unsafe`). chain-types, vote: `cargo test`, clippy `--all-targets -D warnings`, `cargo fmt --check`. Blockchain: `cargo test --lib` (debug; baseline from the 6.17 merge, 430 after 6.16), clippy `--all-targets -D warnings`, `cargo fmt --check`, `cargo +nightly miri test init_` (the new field's in-place init). mempool / vote / configuration builds unaffected.
- **Footprint** (`tools/footprint`, `--base` against the baselines, per scheme with 6.17's `--scheme`): static RAM must grow by the accumulator only (about 3.7 KB Schnorr, 2.9 KB min-sig, 5.3 KB min-pk); flash and the stack of every root reported. The builder has no production caller, so measure its frames (the scoped rewind, the aggregation) with a temporary probe root that calls it (removed after measurement, the Story 4.1 precedent), and record the path from each candidate root (`on_tick`, `receive_support`). Flag any path above 20 KB; the builder must not be reachable from `receive_block`.
  - **The BLS profiles have no slack after 6.17** (DEC-254: `MAX_NODES` 356 / 291 fill 264 KB to within 13 / 37 B; Core 1 49 / 70 KiB): the accumulator's 2 886 / 5 286 B comes out of the node count. Re-fit both profiles (`tools/footprint/probe/src/main.rs`; about −26 nodes min-sig at 114 B a node, about −81 min-pk at 66 B), and the Core 1 in `moonblokz-node/src/main.rs` if a root's peak moves; record them in the KB (system constraints §3.2 / §3.4, DEC-254, DEC-137). `--base` compares Schnorr only.
- KB built status (Task 9).

## Decisions

Status: D1 **SUPERSEDED** (Project Lead, 2026-11-14: moved to Story 6.16; it was ratified as option (a) with interoperability and no count in the seed, and the key-bytes and no-count parts carry over to 6.16). D2, D3 **RATIFIED** (Project Lead, 2026-11-14, as recommended). D4 **RATIFIED** (2026-11-16, option (c)). D5 **RATIFIED** (2026-11-16, option (a)). D6 **RATIFIED** (2026-11-16, option (a)). D7 **RATIFIED** (2026-11-16, option (b): creators only). D8 **RATIFIED** (2026-11-16, `u16`). D9 **RATIFIED** (2026-11-16, as recommended). All decisions are settled (create-story, 2026-11-14). Proposed register rows: DEC-235..243 for D1–D9 in order; O-037 is closed by D7.

Each decision was checked against system-constraints §0 and §0.1 (DEC-139):
- rule 1, ratified principles before local simplicity;
- rule 2, keep a specified incremental mechanism, and runtime cost counts;
- rule 3, event-time information before new state.

- **D1 — SUPERSEDED 2026-11-14 (moved to Story 6.16; the k256 backend replaces the three Schnorr backends, so the interoperability clause lapses). Previously RATIFIED (option (a)): DEC-194 lands in `moonblokz-crypto-lib` as this story's first code task, on its own branch and PR. The three Schnorr backends must interoperate (byte-identical aggregates, mutual verification; the `"rand"` index encoding is unified to crypto-bigint's in the same PR). The signer count is not added to the seed. (Proposed DEC-235.)**
  - **Ratification notes.**
    - **Interoperability** is a new requirement on the crypto lib: any Schnorr backend may verify an evidence block made by another. It brings the index-encoding fix into this story (AC1).
    - **No count in the seed.** `tagged_hash` concatenates without length prefixes, so `r₁ ‖ … ‖ rₙ ‖ P₁ ‖ … ‖ Pₙ ‖ message` does not fix `n` by itself. The count is carried in the aggregate's serialization (`count u16`), from which the verifier takes `n`, and the message is the fixed 45 B support content, so the split is unambiguous where it is used. DEC-194's formula stays as written.
    - **Key type:** the recommended wire bytes (i) below; the Project Lead did not choose otherwise.
  - **The gap.** DEC-194 is "in force · crypto-lib, before 6.6" and `epics.md:1487` makes it a precondition, but `367c5e1` still seeds the weights from `r_sum` and the message only, and `aggregate_signatures` takes no keys (`lib.rs:366`; crypto-bigint `:642`).
  - **Options:**
    - **(a)** build it here, on its own crypto-lib branch and PR, before the blockchain code (AC1). Recommended: the change is local to the aggregation and its verification, its only consumer is this story, and it fixes the evidence bytes 6.6 produces. An external cryptographic review stays recommended, not required (DEC-194).
    - **(b)** a separate chore story before 6.6. Same work, one more story in the sprint.
    - **(c)** build 6.6 on today's API and switch later. Rejected: the evidence bytes and 6.7's verification would change after the fact (§0.1 rule 1: DEC-194 is ratified).
  - **API shape, the keys (recommended: wire bytes).** DEC-194 says "`aggregate_signatures` takes the public keys" without a type.
    - **(i)** `&[&[u8; PUBLIC_KEY_SIZE]]`, recommended: aggregation only hashes the keys. Cost: none beyond the hash.
    - **(ii)** `&[&PublicKey]`, mirroring `verify_aggregated_signature`: a crypto-bigint `PublicKey` is 96 B (`Point { x, y: U256 }` plus 32 B bytes, `schnorr_crypto_bigint_signer.rs:24-32`) and each costs a square-root decompression (`:63-82`), so 50 signers add 4.8 KB of stack and 50 decompressions for values the aggregation never uses (§0.1 rule 2).
    - The signatures stay `&[&MultiSignature]` (the `s` values are needed as scalars).
  - **Interoperation (decided above):** today the `"rand"` index encoding differs (AC1); it is unified in the same crypto-lib PR.
  - **KB:** DEC-194 status → built (with the key type); DEC-235 (D1, including the interoperability requirement and the canonical encoding); crypto algorithm doc `:192`, `:394-402` (the seed, the key type, the canonical index encoding, the interoperability rule).

- **D2 — RATIFIED (Project Lead, 2026-11-14, as recommended): the ranked subgroup is computed once at open; exactly `r_eff` supports, one per rank, the first arrival wins; stored in the 64 B wire form; aggregation at build time (option (a)). (Proposed DEC-236.)**
  - **Options:**
    - **(a)** store the `m` member ids in rank order (396 B) at open. Recommended. A support's rank is then a lookup in `members`.
    - **(b)** store only the seed and recompute membership per support: `|A'|` SHA-256 hashes plus up to `2H` reads per support, about 79 supports per round. Rejected by §0.1 rule 2 (runtime cost counts) and rule 3 (the subgroup is known at the event, the deviation's creation). It also stops working once `p + H ≤ S_head` (the correction's bound, DEC-233).
  - **Threshold:** exactly `r_eff` supports, the first of each rank in arrival order (deterministic for a fixed stream, FR63). The epics' "at most `required_support`" is met (`r_eff ≤ required_support`). Tier 3 accepts any population `≥ r_eff`, so `r_eff` is the minimal valid evidence.
  - **Aggregate at build, not at threshold:** the result is identical (the aggregation is deterministic), and holding the 1.6 KB `AggregatedSignature` between threshold and emission would be new static state. Architecture `:715` ("writes the DEC-195 payload at emission") already says so; FR27's "at the threshold the signatures are aggregated once" is reworded to "once, for the evidence block".
  - **Serialized storage:** a crypto-bigint `MultiSignature` is 128 B in RAM (`r`, `s` as `U256` plus the 64 B wire bytes, `:126-130`); storing the 64 B wire form halves the field. Parsing is cheap (`MultiSignature::new` only parses, `:133-149`).
  - **RAM:** about 3 686 B with Schnorr, static. The epics' "open decision E6-4" is decided (O-004 → DEC-195); the stale sizing text is corrected in Task 1.
  - **KB:** FR27 (storage shape, "exactly `r_eff`", aggregation timing), architecture §6.5 sketch (`:696-705`) and §7.1 `:792`, operating model §6 `:211`, index `:228`; DEC-073 marked superseded (its "ascending id order" is DEC-195's rank order).

- **D3 — RATIFIED (Project Lead, 2026-11-14, as recommended): the accumulator's checks are part of classification for the proposer's own tuple: a non-member or a bad signature is `Rejected` (option (a)); a verified support is not verified again; a valid support for a held rank or past the threshold stays `Accepted` (not stored). (Proposed DEC-237.)**
  - **The gap.** `Accepted` does not tell a verified support from a deferred one (deferred-work :598); in the DEC-200 sibling case FR26 defers both (ii) and (iv-b), so every support for the sibling arrives unverified and unfiltered.
  - **Options:**
    - **(a)** the proposer evaluates FR27's authoritative subgroup check and, where FR26 deferred it, the signature (against the registered key, which equals the key at `p − 1`); a failure is `Rejected`, so the proposer does not relay what it has proven junk. Recommended: FR26 (ii) already says a derivable key that fails is `Rejected`, and FR26 names FR27's check authoritative for the proposer.
    - **(b)** keep `Accepted` (relay) and only skip storing. Rejected: it relays a proven-bad message.
  - **No double verification (§0.1 rule 3):** the intake already knows at the event whether it verified; the private tri-state carries that to the accumulator, so the direct case pays nothing extra (1.9 s per verification, DEC-180).
  - **A valid support for an already held rank, or past the threshold, stays `Accepted`:** it is a valid FR26 message; only storage is refused.
  - **KB:** FR26's proposer-accumulation exception and FR27 (the classification consequence).

- **D4 — RATIFIED (Project Lead, 2026-11-16, option (c)): the `p − 1` projection is a scoped in-place rewind of the live vote engine — undo to `p − 1`, read, go to the branch tip (re-apply, or in the sibling case apply the proposer's own branch and undo it again), restore — with a guaranteed restore on every path and DEC-205's re-entry to collecting if the restore itself fails. (Proposed DEC-238.)**
  - **The gap.** DEC-216's `s_j` and DEC-184's late-node prefix need the creator order and votes at `p − 1`, and the late values need the votes at the branch tip. The live engine holds only the active head; in the DEC-200 sibling case not even the tip.
  - **Options considered:**
    - **(a)** a transient working copy (`VoteEngine: Clone`, 4 B per node), rewound and forward-applied. Not taken: it duplicates the engine's memory.
    - **(b)** capture `B_k` and the late ids at open. Not taken: up to about 900 B of new state, and no tip values in the sibling case.
    - **(c)** rewind and restore the live engine in place. **Taken.**
    - **(d)** a sparse per-node back-computation from the live engine (inverse interest minus the deviation's credits, one read). Not taken: it duplicates the vote step's per-node rules in a second, consensus-critical code path that every future vote rule (7.2's liveness credit, DEC-184's late resets, FR72) would have to follow.
  - **Ratification note.** The Project Lead rejected both duplicated memory (a) and duplicated code (d) as contrary to MoonBlokz's design philosophy. (c) adds neither; its cost is a rare, bounded failure mode that the ratified 6.3 chain switch already accepts.
  - **Failure analysis (create-story discussion, 2026-11-15):**
    - **Reads** fail with `IntegrityFailure`, `BlockAbsent` or `Io(220)`. A persistent fault (a corrupt or missing slot) shows on the first read, during the rewind, where the restore is safe: the blocks to re-apply were read moments earlier, and the call writes no storage. Only a transient hardware fault on a second read of the same block can make the restore fail.
    - **Vote arithmetic** cannot fail on an exact inverse of blocks the engine applied (`undo_block` and `apply_block` both refuse atomically); a failure there is a bug and is handled like a read failure.
    - **The sibling branch** is applied for the first time, so it can fail like any first application; its partial application is undone before the active chain is restored.
    - **Power loss** mid-call is harmless (the engine is RAM-only and is rebuilt by FR59); there is no concurrency (`&mut self`, synchronous).
  - **A failed restore** re-enters collecting (DEC-205), as 6.3's `RestoreFailed` does. Its cost is an FR3 rebuild, much shorter with the Story 6.16 backend than the KB's 70 min – 5.5 h (malachite) figures.
  - **Reads:** about `2(H − 1)` in the direct case, about `2(H − 1) + 2·(branch length)` in the sibling case, once per evidence block.
  - **DEC-214 rejected "a temporary vote-engine undo" for 6.4.** That was for every supporter on every candidate; here it is the proposer once per evidence block, and 6.7's validator once per evidence block. Record the distinction.
  - **Stack:** one block buffer per step, no engine copy.
  - **KB:** FR27 / DEC-216 (where the projection comes from), architecture §6.5 (the scoped rewind helper), DEC-214 note.

- **D5 — RATIFIED (Project Lead, 2026-11-16, option (a)): DEC-200's rule is the only discard rule, release is the same lazy predicate, and only validated blocks stop — also 6.4's emission `u`-block half (DEC-233 amended); AR-025 is recorded. (Proposed DEC-239.)**
  - **The contradiction.** FR27 says both "discarded … if the deviation-bearing branch is demoted by FR23" (`PRD:205`, twice; `epics.md:1466`; operating model §6 `:211`) and, per DEC-200, "keeps its accumulator … also while a heavier approval-less sibling is its active head" and discards only on the stop or when `p − 1` leaves the active chain. A heavier `y@p` arriving demotes `x@p` by FR22 / FR23, so the two disagree on that exact case.
  - **(a), recommended:** one predicate (AC6): `d` held, `p − 1` on the active chain, `p + H > S_head`, no validated evidence for any deviation at `p`, no validated `u`-block at `p`. The proposer's own evidence, once admitted, is "a validated evidence at `p`", so release and discard coincide. Clear also at re-entry to collecting and FR5 recovery. The FR23-demotion sentences are deleted.
  - **Lazy, not hooked (§0.1 rule 3 checked):** the event-time alternative needs a hook at every deletion path (FR5, FR19, FR57, FR58 reclamation, the switch commit) and still misses a `u`-block that becomes validated later (a switch puts it on the active chain). The lazy predicate uses existing state only: its RAM half runs at every add, its read half (one scan plus about one read per type-4 or sibling candidate) only before a deferred verification and at build / step time.
  - **Validated only** (on the active chain or signature-verified), for the discard, the 6.4 emission stop and the new evidence half alike: a planted unverified block must not silence a deviation (the DEC-233 liveness argument). This changes 6.4's emission `u`-block half (`validated_only = false` today) and closes the deferred-work item that flagged it.
    - **It amends ratified DEC-233**, which says verbatim "6.4's emission keeps stopping at any held `u`-block" (register `:179`), and DEC-214's "the signer's conservative side". The 6.5 test `an_unverified_u_block_stops_emission_but_not_relay` (`api.rs:20620`) flips.
    - **Option (a′)** keeps 6.4's emission as ratified (any held `u`-block stops emission) and applies "validated only" to the proposer's discard and to the evidence half only. Then a planted unverified `u`-block silences supporters but cannot make the proposer discard. Weaker, but no amendment of DEC-233.
    - A failed evidence read in emission counts as held (no support), the conservative side (AC6).
  - **Residual risk (record, AR-025 proposed):** until Story 6.7 validates evidence content, a signature-verified type-4 block naming `p` stops support and discards the accumulator even if its content is junk. Any node with a derivable key can make one. 6.7 makes the evidence half exact (as DEC-233 noted for intake); production emission is off until 8.5 (`grace_admits` is false), so the window is pre-production.
  - **KB:** FR27 lifecycle sentences, operating model §6 `:211` and I-49 `:143`, DEC-183 (evidence half built, validated only), DEC-200 (proposer side built), DEC-233 and DEC-214 amendment notes (emission `u`-block half validated only).

- **D6 — RATIFIED (Project Lead, 2026-11-16, option (a)): FR12's replay-completion is evaluated at `p` (the candidate's own drop), not at the supporter's head, and the proposer's replays may not close `p` while its package is incomplete. (Proposed DEC-240.)**
  - **The dead end** (deferred-work :584, owner 6.6; DEC-219's FR58 flag; `epics.md:1500, 1504`). Two rules meet above an approval-less `d`:
    - **FR12 replay-completion** (`PRD:176`; 6.4 check (4), `api.rs:3007-3015`): no node supports anything while the block its next head extension would drop carries an obligation. Above `d` the head is the proposer's tip, so **while a replay is due, nobody supports `d`**, and the proposer must emit its replays before any support can arrive.
    - **The support floor** `F = S_head − H` (DEC-219) and FR58: once `H` blocks stand above `p − 1`, nobody supports `p` again, and neither a sibling nor `u`'s block can win (`D = p ≤ S_head − H`). Only the proposer may extend `d` (FR27).
    - So a run of about `H` consecutive obligated tail blocks after `d` closes `p` before any support is possible, and if the in-flight supports never reach `r_eff` the chain stops for good. A proposer-only cap does not help: the cap binds exactly when a replay is due, which is exactly when FR12 forbids every support at `p`, so holding freezes the chain unless `u` returns (create-story validation, 2026-11-14).
  - **Options:**
    - **(a)** two changes, recommended:
      1. **Amend FR12's replay-completion** to the deviation's own position: the check is that the block `d` dropped when it extended `p − 1` satisfied its obligation, which `d`'s validity already guarantees (Story 9.1's binding). Obligations that come due **above** `p − 1` no longer stop support. Rationale check (§0.1 rule 1): FR12's stated reason is that "the subgroup … would rest on replay-derived state (the circulating currency and `A`) that is not yet self-consistent". The subgroup is evaluated at `p − 1` (ADR-015, DEC-185), whose window and currency do not depend on a tail block that leaves above it. The principle holds; only its anchor moves. Change: 6.4 check (4) evaluates the drop at `p` instead of at the head (one call argument), and its pinning test flips.
      2. **Cap the proposer while its package is incomplete:** `approval_step` returns `Hold` instead of `Replay` when `held < r_eff` and the replay at `tip + 1` would make `p ≤ tip + 1 − H` (AC8 rule 3). With the amended FR12, supports keep flowing during the hold, and the next grace round's sibling (DEC-200) or `u`'s late block can still win inside the switch bound. **Once `held == r_eff`** the cap no longer applies: the replays proceed, closing `p` is harmless because the approval exists, and the evidence follows (`approval_live`'s `p + H > S_head` condition applies only while incomplete).
      3. **The two rules concern different drops (no conflict; clarified for the Project Lead, 2026-11-16).** Rule 1 looks at the drop `d` itself made when it extended `p − 1` (block `p − W`): if that block was obligated, `d` must carry its replay (a deviation block can be a replay block in deviation form), and a candidate that does not is invalid, so "no support" only says early what Tier 3 says anyway. The cap (rule 2) concerns the positions **above** `d`: holding means not extending, so nothing drops and no obligation is broken; the obligated block stays pending at the head, and the amended FR12 no longer looks at a pending obligation, so supports keep arriving during the hold. Example (`W = 8`, `H = 4`, `p = 20`): `d` must have carried block 12's replay if it was obligated; the hold at head 23 leaves block 16's obligation pending (the extension to 24 would drop it), and supports for `d` are still given.
    - **(b)** the cap alone, FR12 unchanged. Rejected: a stall whenever the cap meets a due obligation, broken only by `u`'s return.
    - **(c)** record it and do nothing. Rejected: a permanent stop with no operator-free recovery whenever `H` consecutive obligations follow a deviation.
  - **Residual (record):** after completion, the replays before the evidence can in principle exceed `W`, so that `p − 1` leaves the retained range; the builder then cannot form the `p − 1` projection (AC7 returns `None`) and neither could a validator (6.7). It needs a run of more than `W` consecutive obligated tail blocks; record it in deferred-work (owner 9.x / 6.7).
  - **Interaction:** while incomplete, the active chain above an approval-less `d` holds at most `H − 1` blocks, so 6.5's (iv-b) deferral "`p + H ≤ S_head`" (DEC-233) does not arise for an honest proposer; D4's rewind is at most `H − 1` blocks plus the replays emitted after completion.
  - **KB:** FR12 replay-completion (amended anchor), FR27 / FR29 (the cap), DEC-219 note, operating model §7.6 (support evaluation steps), deferred-work :584 resolved.

- **D7 — RATIFIED (Project Lead, 2026-11-16, option (b) "creators only"): evidence and verdict signers do not count in the active set `A`; `A` is the block creators in the window (as built in 6.4), minus the FR72 and late-node exclusions. DEC-195's signer bitmap stays, with its bit order fixed (LSB-first). O-037 is closed. (Proposed DEC-241; amends DEC-185.)**
  - **The problem (O-037, REG:318).** DEC-185 made evidence signers members of `A`, so the active-set counter (DEC-213) would have to subtract them when the evidence block leaves the window; under DEC-195 the signers are a bitmap over subgroup ranks, and decoding it needs `A` and the currency at `p − 1`, which are gone by then.
  - **Options considered:**
    - **(a)** the payload carries the signer ids instead of the bitmap (`signer_count u8 ‖ ids`). Not taken: +150 B at `r = 40` (late room 69 → 50; at `r = 50` 29 → 5, which weakens DEC-184's coalition defence), one read per evidence block leaving the window, signer counting in 6.7 and 6.13, and a wider counter assert.
    - **(b)** creators only. **Taken.**
    - **(c)** a decoded signer set kept per evidence block. Not taken: `W`-scaled RAM (duplicated state).
    - Also compared at the Project Lead's request: **creators plus transaction senders.** Not taken: an identity joins `A` for one transaction fee (Sybil), intermittent senders sleep through their subgroup slot (AR-008), and counting every sender of every block costs a read per tail advance and a `u32` counter.
  - **Ratification note.** For `N ≤ W` the creators already cover the network (ADR-015: with `vote_interest = 50` creation rotates); for `N > W` signer counting only prolongs the membership of nodes that were in `A` at `p − 1` anyway (a signer must be a subgroup member) and adds no new member, so it barely changes the coalition picture. Its costs were real and it weakened DEC-184.
  - **Consequences:**
    - the evidence keeps DEC-195's layout, with the bitmap's bit order fixed here (AC7);
    - no signer counting in 6.7 or 6.13;
    - the counter stays `u16` with the existing assert (`api.rs:1056`);
    - the twin verdict (6.13) keeps its bitmap.
  - **KB:** DEC-185 amended (signers removed), DEC-195 (bit order), O-037 closed, ADR-015 `:22-24` and `:105`, operating model I-51 `:145`, AR-008 wording ("`A` counts block creators"), algorithm §9 `:552` (the bitmap, not "the supporters"), epics E6-1 row (the id-list layout is superseded), FR12 / FR71 wording of `A`.

- **D8 — RATIFIED (Project Lead, 2026-11-16, option (b)): `late_count` is `u16`, a documented protocol bound of 65 535 late entries per evidence block (DEC-222 asked 6.6 to size it). (Proposed DEC-242.)**
  - **What bounds the list.** The late-node list is the ranks above the proposer except `u`, so it has `k − 1` entries for a proposer at rank `k`. A rank is only admitted by a grace expiry (the first after 4 minutes, then one every 15 minutes, DEC-203), so 65 535 entries would need about 1.9 years of failed rounds without pause. The fit bound decides long before that (69 entries in a 2016 B block at `required_support = 40`).
  - **The count and the ids are independent widths:** each entry keeps `node_id u32 ‖ accumulated_vote u32`; only the number of entries is `u16`, as the transaction count is `u16` while transactions carry `u32` ids (DEC-222's precedent).
  - **Options considered:** (a) `u32`, the node-count width (2 B more, no practical gain); (b) `u16`, **taken**; (c) `u8` (a limit of about 64 hours of grace rounds, which would cut DEC-184's list on a large-block profile, against 6.15's "no LoRa-only limits").
  - **The ids stay** (Project Lead question, 2026-11-16): forward application could derive them from the `p − 1` order that Tier 3 reconstructs anyway, but the FR23 undo cannot (the order at `p − 1` is reachable only after undoing the evidence block itself, and many nodes sit at 0), and neither can 7.2's exclusion lift when the block leaves the window. An id-free variant would need a 4 B per-node exclusion marker (about 4 KB RAM at 1 000 nodes) for a capacity (69 → about 139 entries) that the time bound makes unnecessary.
  - **Sizes (2016 B block):** `required_support = 40` (`m = 79`): fixed part 8 + 4 + 1 + 10 + 1 314 + 2 = 1 339 B, 69 late entries; `required_support = 50` (`m = 99`): 1 662 B, 29 entries.
  - **KB:** FR27 layout (`late_count u16`) and its figures (1 339 B, 69 entries; the stale "about 50" goes), DEC-195, DEC-222 note.

- **D9 — RATIFIED (Project Lead, 2026-11-16, as recommended): scope and seams as listed; the FR29 insertion-delay state (the last emission time) is FR46's fifth tracked deadline, owned by Story 8.4, not accumulator state. (Proposed DEC-243.)**
  - **Built here:** AC1–AC8. The open seam, the builder and the step function have no production caller until Epic 8; they carry `#[cfg_attr(not(test), allow(dead_code))]` with their consumers named (the `api.rs:489` precedent). The intake hook (AC5) and the 6.4 evidence half (AC6) are live code.
  - **Not built here:**
    - emission: the creation outcome carrying the block, local acceptance through the shared path, and the trigger (8.3 / 8.4 / 8.5);
    - the FR29 deadline's state (the last emission time): **FR46's fifth tracked deadline**, owned by 8.4 (FR46 and architecture §6.7 list four today);
    - replay content (9.2–9.5), which reuses `post_deviation_header`;
    - incoming evidence validation, the FR16 / FR27 creator-exclusivity check above a deviation, the override-header check (I-11) and the FR21 value arm (6.7; E6-7, DEC-143);
    - late-node resets and exclusion (7.2);
    - the grace seam (8.5).
  - **The FR3-pass FR29-ordering AC** (`epics.md:1477`) is met by Story 9.1's binding in the pass; 6.6 pins it with a test (AC9 test 8).
  - **KB:** FR46 / architecture §6.7 (the fifth deadline), epics 6.6 / 6.7 / 8.4 / 9.x notes, operating model I-11 (6.7 owns the check).

## Tasks / Subtasks

- [x] **Task 1: KB ratification change (after D1–D9 are ratified)** — `moonblokz-info`, own branch and PR (`kb/story-6-6-ratification`). A general-purpose subagent may do it; review its diff.
  - [x] 1.1 Decision register: DEC-235..243; O-037 closed (D7: creators only); amendment notes on DEC-073 (superseded), DEC-183 (evidence half, validated only), DEC-185 (signers removed from `A`, D7), DEC-184 (room 69), DEC-194 (built, key type), DEC-195 (D7, D8), DEC-200 (proposer side), DEC-214 (the D4 distinction; the emission `u`-block half per D5), DEC-216 (projection source), DEC-219 (D6), DEC-222 (`late_count`), DEC-233 (emission `u`-block half per D5); AR-025 in the risk register (D5 residual, owner 6.7).
  - [x] 1.2 PRD: FR12 (replay-completion anchored at `p`, D6; the evidence half validated only, D5), FR27 (lifecycle per D5, storage shape and aggregation timing per D2, classification per D3, layout per D7 / D8 with the new byte figures, Tier 1 / Tier 3 wording, the D6 cap while incomplete), FR29 (the cap, the decision function's inputs), FR26 (proposer exception per D3; (iv-b) skipped for the own tuple), FR46 (fifth deadline, D9), FR12 / FR71 (`A` = creators, D7), the FR-index digests, a Provenance bullet.
  - [x] 1.3 Architecture: §6.5 accumulator sketch and §7.1 RAM (D2), §6.7 scheduler deadlines (D9), §12.1 BLS row, §14 row 22.
  - [x] 1.4 Operating model: §6 `:211` (D2, D5), I-11 `:117` (owners), I-49 `:143`, I-50 `:144`, I-51 `:145` (`A` = creators, D7), §7.5 / §7.6 steps naming the accumulator.
  - [x] 1.5 ADR-015 `:80`, algorithm doc §9 `:552`, crypto algorithm doc (D1), index `:228`.
  - [x] 1.6 `epics.md`: the 6.6 notes (D1–D9; supersede the FR23-demotion AC, the "open decision E6-4", the DEC-195 bitmap AC, the "Story 6.4 / FR12 formula"); 6.7 (no signer counting, D7; the exclusivity / override checks, the shared D4 projection, AR-025); 6.13 (no verdict-signer counting, D7); 8.3 / 8.4 (the open seam, the builder, `approval_step`, the fifth deadline); 9.2–9.5 (`post_deviation_header`); E6-1 and E6-4 rows.
  - [x] 1.7 **Adjacent stale text** (governance cleanup; flag each in the PR): epics `:1474` ("PRD FR27 has no replay-block-ordering rule" — it has one now); FR6 `:159` "every included support signature is valid" (aggregate wording); IDX `:51` "No FR44 or FR45 gating" (FR45 content priority still governs replays).
- [x] **Task 2: Baselines and branches.** Switch `moonblokz-crypto-lib` to `main` and fast-forward to `origin/main` (`367c5e1`); run each repo's suite once (blockchain expected 429). Branch `story-6-6-approval-evidence` off `main` in crypto-lib, chain-types, vote and blockchain. No worktree.
- [x] **Task 3: MOVED to Story 6.16 (2026-11-14).** Here: only verify that 6.16's API is in place and update `NoCrypto`'s stub if 6.16 did not. Original text: DEC-194 and backend interoperability (AC1, D1) in crypto-lib: write the order / key tests and the cross-backend vector and mutual-verification tests first and see them fail; then the DEC-194 seed in all backends and the unified `"rand"` index encoding (plus any further aggregate-path difference the audit finds); docs; `NoCrypto` and `test_crypto` in the workspace.
- [x] **Task 4: chain-types (AC2, D7, D8):** setter, `content_length` arm, `ApprovalView::deviation_sequence`, the flipped and new tests.
- [x] **Task 5: vote crate (AC3, D4):** `grown`, `ranks_above` with `creator_at_rank` / `top_creator` refactored onto it; the existing suite unchanged.
- [x] **Task 6: The accumulator and open (AC4, D2):** generalize the subgroup computation (6.4 / 6.5 suites stay green byte-for-byte), the field, the in-place init, the constructor tests, Miri `init_`, the clears at re-entry and FR5.
- [x] **Task 7: Intake hook and lifecycle (AC5, AC6, D3, D5):** the verified/deferred tri-state, the accumulation, `approval_live`, `holds_evidence_at`, the 6.4 evidence half and the `validated_only` change.
- [x] **Task 8: Builder and step (AC7, AC8, D4, D6, D7, D8, D9):** the projection frame, the aggregation frame, the payload, `post_deviation_header`, `build_evidence_block`, `approval_step`.
- [x] **Task 9: Tests, gates, footprint and KB built status (AC9, AC10).**
  - Tests 1–9 and the negative checks N1–N15.
  - Gates and the footprint JSON (`story-6-6-review.footprint.json`), including the temporary-probe measurement of the builder's frames.
  - KB built status: DEC-194 / DEC-195 / DEC-183 / DEC-200 statuses and D-rows, operating model I-49 / I-50 / I-51 / §6, architecture §7.1 (measured RAM), the crypto algorithm doc.
  - `deferred-work.md`: D52 resolved; :584 (liveness) resolved by D6; :588 (unverified `u`-blocks) resolved by D5; :598 (verified vs deferred) resolved by D3; new items as found. `sprint-status.yaml`.
  - Draft PRs per repo.

### Review Findings

Code review 2026-11-17, chunk 1 of 2 (production code; three layers: Blind Hunter, Edge Case Hunter, Acceptance Auditor — no AC violated). 1 decision-needed (resolved: deferred to 9.2), 8 patch, 1 defer, 13 dismissed. Patches applied 2026-11-17 (batch): P1 and P2 each pinned by a new test (`a_dead_accumulator_does_not_skip_the_subgroup_check`, `a_sibling_branch_with_a_wrong_vote_header_is_not_applied`; mutations N31 / N32 caught); P3 (one more FR22 comparison after a re-entry) by the existing re-entry test only.

- [x] [Review][Defer] A side `x`'s FR12 replay completion is judged on the active branch's state — `evaluate_support` step (4) → `extension_preserves` → `classify_tail_drop` reads the head's seed-source / UTXO flags. In the DEC-200 sibling case the active `y@p` already dropped `p − W`; if `y` carried the replay, `p − W` classifies `None`, so a sibling `x` that does not carry it is still endorsed (support for a block Tier 3 would refuse at a switch; safety holds, the support is wasted). AC6 assumed the same rule; exact classification needs the `p − 1` state [moonblokz-blockchain/src/api.rs:3338] — deferred (Project Lead, 2026-11-17, option 1): the exact off-chain obligation classification belongs to Story 9.2; production emission is off until 8.5, and Tier 3 keeps such an `x` off the active chain
- [x] [Review][Patch] The own-tuple (iv-b) skip must require a live accumulator: with a dead one the support passes neither (iv-b) nor the rank lookup and is relayed (key `own` on `approval_live_ram()`) [moonblokz-blockchain/src/api.rs:2801]
- [x] [Review][Patch] The sibling branch is applied in the rewind without `check_header` against the `p − 1` state; `undo_block` restores the creator from the header snapshot, so the restore is exact only if the header is — check before each sibling apply, a mismatch is an apply failure [moonblokz-blockchain/src/api.rs:3899]
- [x] [Review][Patch] The builder's restore-failure re-entry drops `reenter_collecting`'s result; the `compare_and_switch` precedent runs one more FR22 comparison after a re-entry that reaches Ready [moonblokz-blockchain/src/api.rs:3899]
- [x] [Review][Patch] The DEC-195 layout is stated twice: the writer hard-codes offsets 0 / 8 / 12 and the 2 B `late_count`, and `MAX_SUBGROUP` duplicates chain-types' `APPROVAL_MAX_SUBGROUP` — export them from chain-types and use them [moonblokz-blockchain/src/api.rs:3679]
- [x] [Review][Patch] No compile-time bound `MAX_SUBGROUP ≤ u8::MAX` for the `u8` `m` / rank / wire field [moonblokz-blockchain/src/approval.rs:613]
- [x] [Review][Patch] `build_evidence_block` evaluates the liveness RAM half twice and re-reads `d` (the read half already read its header) [moonblokz-blockchain/src/api.rs:3679]
- [x] [Review][Patch] `ApprovalStep` derives `PartialEq, Eq` in production with no production comparison (§0: test-only derives) [moonblokz-blockchain/src/approval.rs:759]
- [x] [Review][Patch] Doc comments: `accumulate_support` ("`false` only for the proposer's own tuple, …") and `receive_support` ("before any of it the liveness is checked" — the FR26 checks run first) [moonblokz-blockchain/src/api.rs:2773]
- [x] [Review][Defer] A signature-verified, framing-valid type-4 block naming `p` stops emission and kills the accumulator whatever its content or ancestry, and each one costs a read in the evidence scan [moonblokz-blockchain/src/api.rs:2952] — deferred, recorded residual AR-025 (D5, DEC-239), owner 6.7; ancestry scoping added to 6.7's scope

Code review 2026-11-17, chunk 2 of 2 (tests; same three layers). 0 decision-needed, 14 patch, 3 defer, 15 dismissed. Patches applied 2026-11-17 (batch): 9 new tests, 13 tightened; blockchain 461 → 471 tests on all three schemes.

- [x] [Review][Patch] FR29 / ordering pins assert exactly: `TailUnreadable` with a complete package → `Hold`; test 8 asserts `Replay` and the exact reject reason; pacing with distinct `last_emit_ms` / `now` and the `WaitUntil` boundary [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] Open refusals isolated and completed: not-ready alone, `p + H ≤ S_head` alone (floor reset), the sibling-shape refusals (`y` normal form / another `u`), positive boundary controls, and a second open resets `held` [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] Subgroup selection where `m < |A'|` (`required_support = 1`), with the oracle using `subgroup_size` [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] Lifecycle: DEC-200 keep after a heavier `y` arrives post-open; FR5 recovery clears; the dead-accumulator test asserts it is open before the intake; a deferred sibling support after a validated evidence clears it; a failed `d` header read keeps the evidence half only; a failed `u`-candidate read never discards; an evidence for another sequence does not stop [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] Builder refusals: complete but a validated `u`-block at `p`; a tip not on `d`'s branch; a foreign creator above `d` [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] Sibling branch longer than `d`: tip above `d` builds the direct-case block; a failure part-way through applying the branch restores; a failed undo of the applied branch re-enters collecting [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] Test 8b: a block above `p − 1` not held refuses with no vote step (exact read count, no fault armed); the direct fault test asserts where it failed [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] Truncation boundaries: the untruncated list has two entries; room = fixed part → zero entries; room below it → `None` [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] Late-entry room per scheme (69 / 229 / 217) asserted from the constants [moonblokz-chain-types/src/block.rs tests]
- [x] [Review][Patch] `an_obligated_own_drop_needs_its_replay`: the clean-block assertion unconditional, plus the unclassifiable (`Err`) case [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] The FR59 restart-skip fixture asserts its premise (`content_length` is `None`; with `late_count = 0` it frames) [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] The creator-order comparator in the DEC-216 test is a total order [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] Tier 1: a framed evidence block followed by a byte is refused [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] Completion Notes say test 3's switch gap is in deferred-work; record it there [deferred-work.md]
- [x] [Review][Defer] The D6 converse (an obligated own drop without its replay gets no support) is not observable end to end: for an active `x` Tier 3 refuses it first, for a sibling `x` the classification is the 9.2 item [moonblokz-blockchain/src/api.rs] — deferred, owner 9.2 (with the sibling classification)
- [x] [Review][Defer] The builder's bitmap for ranks ≥ 8 (`rank / 8`) is untested: it needs `|A'| ≥ 9`, more creators than the 16-node test chain holds (chain-types covers rank 8 in the framing) [moonblokz-blockchain/src/api.rs] — deferred, needs a larger fixture
- [x] [Review][Defer] A complete package carried until `p − 1` leaves the window is untested (`W` blocks above `d` exceed the 16-slot test storage) [moonblokz-blockchain/src/api.rs] — deferred, the recorded D6 residual (9.x / 6.7)

Dismissed (15): `engine_votes` covers the whole observable engine of `Chain16` (16 nodes; `params` never change); oracles reuse `node_value` / `grown` on an independent engine; seam reset on panic (a panicking test fails anyway; the existing `set_grace_admits` pattern); `node_four_evidence` does not depend on the grace seam; stack shadowing (the suite runs; the one overflow was split); the `+ 8000` storage slack (existing fixture pattern); duplicated fixtures; `evidence_of`'s caller-given signer count (bitmap asserted separately); the redundant init assertion; `run() == run()` (the project's AR16 template); counter deltas (exact by design); keep-first vs keep-last (deterministic signing; N4 caught); AC9 item 3 "clears" (AC6 makes clearing lazy, `&mut`-only); `approval_step` without a configuration (unreachable in Ready, where `approval_live` is false first); `evidence_of`'s internal layout assertion.

## What does not exist (do not assume it)

- **DEC-194 in the crypto lib.** `aggregate_signatures` takes no keys and seeds from `r_sum` (`lib.rs:366`, crypto-bigint `:642`), in all backends.
- **Any accumulator or evidence code.** The forward-tags are `approval.rs:8`, `:475` and `api.rs:2712-2717`.
- **An approval payload format.** `content_length` accepts only an all-zero type-4 payload (chain-types `block.rs:293-298`); `BlockBuilder` has no approval setter; there is no approval view.
- **A rank-returning subgroup function.** `in_subgroup` (`approval.rs:107`) and `in_subgroup_at` (`api.rs:3190`) return membership only; `subgroup_size` (`:94`) returns `m` only (`r_eff` is internal; `h = ⌊m/2⌋ + 1 = r_eff` always).
- **A vote projection at `p − 1`.** `VoteEngine` holds the head only (D4 rewinds it in place); `apply_growth_to_value` is private (`moonblokz-vote/src/lib.rs:257`).
- **Block creation outside genesis.** No outcome carries an outbound block (`ReceiveBlockOutcome` `:352`, `TickOutcome` `:466`); `emit_scratch.rs`, `scheduler.rs`, `creator.rs` are placeholders. The only signing of blocks is `process_genesis` (`:1417`, `:1444`).
- **Any check of FR16 / FR27 creator exclusivity or the override header** on incoming blocks. Any creator may extend a deviation today (6.7).
- **Signer counting in `A`.** `ActiveSetCounter` counts creators only (`approval.rs:473-476`).
- **A use of `deviation_replay_insertion_delay_ms`.** The accessor exists (configuration `lib.rs:1216`, ID 27, default 300 000 ms); nothing calls it.
- **Production emission of supports.** `grace_admits` is `false` until 8.5, so no deviation is created and no accumulator opens in production before Epic 8.
- **BLS-specific code.** None is needed (refreshed 2026-11-17): D2 stores the wire forms and aggregates at build time, which is the same code path for every scheme; BLS ignores the keys. Sizes come from `MULTI_SIGNATURE_SIZE`, `AGGREGATED_SIGNATURE_CONSTANT_SIZE` / `_VARIABLE_SIZE` and 6.17's derived layouts. This story's tests run under all three schemes (6.17's matrix), with size-generic fixtures.

## Dev Notes

### Existing code to reuse (`main` = `79ba625`)

- **Support code (6.4 / 6.5):** `approval.rs`: `SupportMessage` `:32`, `CIRCULATING_CURRENCY_STUB` `:56`, `support_message_bytes` `:129`, `subgroup_seed` `:69`, `node_value` `:82`, `subgroup_size` `:94`, `in_subgroup` `:107`, `SupportView` `:302` (its `signature()` `pub(crate)`), `ActiveSetCounter` `:478` (`in_set_at_parent` `:573`). `api.rs`: `receive_support` `:2722` (dedupe insert `:2738`), `support_is_acceptable` `:2748`, `on_chain_support_holds` `:2778`, `support_signature_holds` `:2896`, `evaluate_support` `:2961` (steps `:3007-3015` replay completion, resolution stop, emission `:3063-3091`), `active_above` `:3099` / `AboveP` `:390`, `creator_block_at` `:3140`, `in_subgroup_at` `:3190`, `circulating_currency_at` `:3267`, `header_at` `:3274`, `sign_support` `:3284`.
- **Window and tail:** `snake_chain.rs`: `TailObligation` `:32`, `classify_tail_drop` `:63`, `tail_drop_binding` `:96`; `api.rs`: `judge_head_extension` `:5204`, `dropped_by_extension` `:5267`, `ancestor_at`, `active_snake_chain_window`, `verification_horizon` `:7487`, `block_size_limit` `:7550`, `active_chain_head_idx`.
- **Vote:** `moonblokz-vote/src/lib.rs`: `apply_block` `:323`, `undo_block` `:429`, `accumulated_vote_of` `:574`, `top_creator` `:600`, `creator_at_rank` `:623`. The `vote_scale` parameter is in `VoteParams`.
- **Keys:** `node_info.public_key_of` (`node_info.rs:217`); registration `:124` (immutable keys).
- **Crypto:** `MultiSignatureTrait::new` / `serialize`, `PublicKeyTrait::new`, `verify_multi_signature`, `aggregate_signatures`, `verify_aggregated_signature`, `AggregatedSignatureTrait::serialize(&mut [u8]) -> Result<usize, _>`; constants `MULTI_SIGNATURE_SIZE`, `AGGREGATED_SIGNATURE_CONSTANT_SIZE`, `AGGREGATED_SIGNATURE_VARIABLE_SIZE`, `MAX_AGGREGATED_SIGNATURES` (crypto-lib `lib.rs:140-179`, `:265-379`). `CryptoError` derives nothing (use `.ok()` / `match`).
- **Blocks:** chain-types `BlockBuilder` `:551` (`header` `:627`, `set_chain_config_payload` `:675`, `build_signed` `:824`), `HEADER_SIZE` `:57`, `MAX_PAYLOAD_SIZE` `:80`, `PAYLOAD_TYPE_APPROVAL` `:89`; blockchain `BlockTable::find` (`blocks.rs:426`), `payload_type` `:205`, `stamp_payload_type` (`:483`, test-only; no longer needed where a real evidence block can now be built).
- **Configuration:** `ActiveConfig::required_support` (`:1140`), `deviation_replay_insertion_delay_ms` (`:1216`), `block_size_limit` (`:1079`).
- **Constructors:** `init` `:1151` (unsafe per-field writes `:1174-1203`; `field_slot` in `uninit.rs`), `new` `:1218`, the struct `:858-998` (last field `support_dedupe` `:981`), `init_sets_expected_defaults` `:8090`, `init_is_equivalent_to_new` `:8170`. Clears: `reenter_collecting` `:5578`, `recover_from_failed_pass` `:3723`.
- **Test fixtures (`api.rs` tests):** `Chain16` `:14538`, `support_chain_on` / `support_chain` `:19488` / `:19545` (at #5: `u = 1`, `A = {0,1,3,4}`), `long_support_chain_on` `:20068` (`W = 8`, head #11), `deviation_after` `:19551`, `normal_after` `:19558`, `local_node` `:19439`, `key_of` `:19433`, `support_by` `:20193`, `body_of` `:20179`, `intake` `:20214`, `on_chain_receiver` `:20226` (`A' = {0,3}`, `m = 2`), `u_block` `:20240`, `vote_snapshot` `:15808`, `verified` `:19250`, `reheader` `:19326`, the replay-determinism templates `:20024`, `:20911`, `set_grace_admits` (thread-local; reset at the end of each test).

### Pitfalls the Epic 5 and 6 reviews kept finding

- **The flag versus the window.** "On the active chain at `p − 1`" is window membership by sequence; the flag also covers the horizon.
- **Local I/O is not evidence.** A failed read defers or skips; it never rejects a support and never discards the accumulator.
- **Indexing before bounds.** A wire supporter id indexes nothing until it is found in `members`.
- **Vacuous tests.** Each negative test mutates one thing of a passing fixture; each "not stored" test asserts `held` before and after.
- **`debug_assert!` as the only guard.** Every check is a runtime check; the `u64` sum uses `checked_*`.
- **Doc overclaims.** The `receive_support` doc gains the proposer exception exactly (D3); the builder's doc states that it emits nothing.
- **Mutation runs:** back up the file, byte-compare after restore, never trust a killed run, parse `cargo test` without `-q`.

### Memory and binary size (system-constraints §0)

- **Static RAM:** the accumulator, about 3 686 B with Schnorr (2 886 B min-sig, 5 286 B min-pk). Nothing else.
- **Stack (transient, own frames, not nested):** the projection (a `MAX_BLOCK_SIZE` read buffer in the rewind helper; no engine copy); the aggregation (`r_eff` parsed signatures, key-byte references, the crypto lib's 1.6 KB local and 1.6 KB result); the payload is written into the `BlockBuilder`'s own buffer through `approval_payload_mut` (AC2; no second payload buffer); `build_signed` keeps its 2 016 B local. About 8 KB (Schnorr), 15 KB (min-sig) and 31 KB (min-pk) from `on_tick` (refreshed estimates, AC7); never under `receive_block`.
- **Code:** the accumulator and its add, the lifecycle predicate, the builder, the step function, the chain-types arm / setter / view, three small vote helpers, the crypto seed change. The intake verification is already linked (6.5).

### Knowledge-base scope (rows to update at build time, Task 9)

- **Decision register:** DEC-194 (built), DEC-195 (6.6 part built), DEC-183 (evidence half built), DEC-200 (proposer side built), DEC-216 (6.6 part), D1–D9 rows.
- **Operating model:** I-49 (evidence half), I-50 (6.6 part), §6 (accumulator built).
- **Architecture:** §7.1 measured RAM.
- **Crypto algorithm doc:** DEC-194 built.

### Divergences found (report, do not resolve silently)

- **DEC-194 is not built** although ratified "before 6.6" (D1).
- **FR27 contradicts itself on the discard** (FR23 demotion versus DEC-200), also `epics.md:1466` and operating model §6 (D5).
- **DEC-073** ("ascending id order") is still "in force · 6.6" against DEC-195's rank order; the epics E6-1 row still recommends the superseded id list; algorithm §9 `:552` says "then the supporters" (D2, D7).
- **"Open decision E6-4"** (`epics.md:1041`, `:1442`) is decided by DEC-195 (O-004); stale sizing in architecture §6.5 `:696-705`, §14 `:1052`, §12.1 `:987`, operating model §6 `:211`, index `:228`. The "required_support × 64 B" estimate also ignores that a parsed crypto-bigint `MultiSignature` is 128 B (D2 stores the wire form).
- **`late_count u8`** in FR27 / DEC-195 versus DEC-222 / `epics.md:1493` (D8); FR27's "about 50" (DEC-184) next to "about 69" (DEC-195).
- **The epics AC's "Story 6.4 / FR12 formula"** for `supporter_vote_sum` is superseded by DEC-216 (`epics.md:1496`).
- **The 6.7 epics preface says "Story 6.1 reads `supporter_vote_sum`"**: false in code; `branch_value.rs:24-31` gives an evidence block its header `consumed_votes` (0) until 6.7.
- **FR29's deadline has no FR46 home** (four deadlines in FR46 and architecture §6.7) and FR46 says pending replays "may be emitted immediately" while FR29 paces them on the deviation branch (D9).
- **`epics.md:1474`** says PRD FR27 has no replay-ordering rule; `PRD:207` now has one.
- **Creator exclusivity ownership**: the 6.6 epics AC (`:1450`) states it; the 6.7 AC, E6-7 row and I-11 assign the incoming check to 6.7 (D9 keeps it in 6.7).
- **The DEC-200 sibling's projection**: neither the KB nor the code says how a proposer gets the votes at `p − 1` or at its off-chain tip (D4). Story 8.5 needs the same `p − 1` values to write the sibling's header (`cv`, `cvf`); D4's scoped rewind serves it.
- **The sibling's replay obligations** are classified on the live (other branch's) projections by `classify_tail_drop`; whether that is exact for the off-chain branch is Epic 9's to settle (the caller passes `obligation`, AC8). Flag in the epics 9.x notes.
- **FR12's replay-completion anchor** (the supporter's head) makes a deviation followed by about `H` obligated tail blocks unapprovable; D6 moves it to `p`. 6.4 pinned the head anchor (`no_support_while_an_obligation_is_due_at_the_head`).
- **DEC-233 says 6.4's emission keeps stopping at any held `u`-block**; D5 recommends validated-only there too (option (a′) keeps it).
- **No acceptance check guarantees `block_size_limit ≥ HEADER_SIZE + the evidence fixed part at required_support`** (configuration spec §6). D7 raises the fixed part by about 150 B, so a chain with a small `block_size_limit` and a large `required_support` could never emit an evidence block. Owner: configuration / KB (record in deferred-work; propose a §6 check).
- **The Schnorr backends' `"rand"` index encoding differs** (index 0 is `[]` or `[0]`), so their aggregates differ today. D1 (ratified) requires interoperability and fixes it in this story; any other cross-backend difference found outside the aggregate path is reported, not fixed here.
- **Spec / code mismatch outside scope:** the configuration spec gives `inter_block_interval_ms` (ID 1) 900 000 and `grace_period_window_ms` (ID 2) 240 000 as defaults, the code registry 60 000 / 30 000 (`moonblokz-configuration/src/lib.rs:478-479`). Record in deferred-work (owner 8.3 / 8.5).

### Out of scope

- **6.7:** incoming evidence validation (Tier 1 structure, Tier 3 content), FR16 / FR27 exclusivity and the override header on incoming blocks, signer counting and the counter width, the `supporter_vote_sum` accessor and the FR21 value arm.
- **7.2:** applying the late-node resets and exclusions; 7.6: the real circulating currency (the stub stays, DEC-212).
- **8.3 / 8.4 / 8.5:** creating the deviation (and calling `open_approval`), emitting the evidence and replays, the FR29 deadline state, the grace seam.
- **9.2–9.5:** replay content.
- **6.13:** the twin verdict's own adoption of D7.

### Project Structure Notes

- **`moonblokz-crypto-lib`:** `src/lib.rs` (trait), the four backend files, tests, `moonblokz-crypto-algorythm.md` sync happens in the KB.
- **`moonblokz-chain-types`:** `src/block.rs` (setter, arm, `ApprovalView`, tests), `src/lib.rs` (re-export).
- **`moonblokz-vote`:** `src/lib.rs`.
- **`moonblokz-blockchain`:** `src/approval.rs` (accumulator, payload writer, step enum, units), `src/api.rs` (field, constructors, open, intake hook, lifecycle, builder, projection, 6.4 change, tests).
- **`tools/footprint`:** the temporary probe root (removed after measurement).
- **No change:** `moonblokz-configuration`, `moonblokz-mempool`, `moonblokz-storage`, `moonblokz-radio-lib`.
- **KB** in `moonblokz-info`, own PRs: the ratification (Task 1) and the built status (Task 9).
- **Commits:** `feat(crypto): …`, `feat(chain-types): …`, `feat(vote): …`, `feat(blockchain): …`, one behaviour per commit, a "Story 6.6 (ACn)." trailer and the Co-Authored-By line.

### References

- `_bmad-output/planning-artifacts/epics.md`: Epic 6 header `:1036-1072` (E6-1 `:1057`, E6-4, E6-7 `:1063`); Story 6.5 notes `:1418-1426`; Story 6.6 `:1428-1504`; 6.7 `:1506`; 8.3 `:2201`; 8.4 `:2249`; 8.5 `:2285`; 9.2 `:2402`.
- `moonblokz-info/moonblokz-blockchain-prd.md`: FR12 `:176`, FR16 `:180`, FR21 `:187`, FR26 `:204`, FR27 `:205`, `:207`, FR28 `:208`, FR29 `:209`, FR45 `:233`, FR46 `:234`, FR58 `:254`, FR59 `:257`, FR63 `:265`, NFR1 `:291`, NFR5 `:297`.
- `moonblokz-info/moonblokz-decision-register.md`: DEC-073 `:137`, DEC-183 `:152`, DEC-184 `:153`, DEC-185 `:154`, DEC-194 `:160`, DEC-195 `:161`, DEC-200 `:166`, DEC-213 `:171`, DEC-214 `:172`, DEC-216 `:173`, DEC-219 `:175`, DEC-222 `:214`, DEC-139 `:276`; O-037 `:318`.
- `moonblokz-info/moonblokz-blockchain-architecture.md`: §6.5 `:696-715`, §6.7 `:728-741`, §7.1 `:792`, §12.1 `:987`, §14 `:1052`.
- `moonblokz-info/moonblokz-blockchain-operating-model.md`: §6 `:211`, I-11 `:117`, I-49 `:143`, I-50 `:144`, I-51 `:145`, §7.5 `:295`.
- `moonblokz-info/blockchain-adrs/ADR-015-approval-subgroup-selection.md` `:58-80`; `moonblokz-crypto-algorythm.md` `:192`, `:394-402`; `moonblokz-configuration-specification.md` ID 10 `:141`, ID 27 `:149`, `:277`.
- `moonblokz-info/moonblokz-system-constraints.md`: §0, §0.1 (`:22-48`), `:65`, `:91`, `:124`.
- `_bmad-output/implementation-artifacts/`: `6-5-…md` (AC2, D3–D5, the fixtures), `6-4-…md` (subgroup, D3, D5, D8), `deferred-work.md` `:395` (D52), `:584`, `:588`, `:598`.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), dev-story 2026-11-17.

### Debug Log References

- Baselines at dev-story start (6.17 merges): blockchain `1d8756b` 431 tests, chain-types `37f1bf8` 88 + 9, vote `2da63a2` 58, crypto-lib `9f6a3d3` (no change), info `9113209`. Register: DEC-235 and DEC-244..255 were taken by 6.16 / 6.17, so D2..D9 → DEC-236..243 (D1 has no row); AR-025, O-037 as planned.
- A test holding about eight `Blockchain` values overflowed the test-thread stack; the refusal test was split.
- Mutation N2 first survived: the sibling-case test's first member was node #0, whose key FR26 always derives, so the accumulator's deferred check never ran. The test now uses a member whose key FR26 defers (asserted) and catches it.
- A zsh loop passed `--no-default-features --features …` as one argument (no word splitting); the final gate was re-run under bash.

### Implementation Plan

- chain-types: the layout is stated once (`approval_fixed_size`), shared by the framing and the blockchain writer; Schnorr's aggregate `count u16` (big-endian) must equal the bitmap population.
- vote: `key_above` is the one FR38 order; `ranks_above` and the three rank scans use it.
- blockchain: `APrime` + `parent_set_correction` are the one `A'`-at-`p − 1` predicate (6.4 emission, 6.5 intake, 6.6 open); `ranked_subgroup` keeps the `m` smallest node values by bounded insertion in its own frame. The intake passes FR26's verified / deferred answer to `accumulate_support`. `vote_projection` is the scoped rewind (pre-check RAM → undo to `p − 1` → `step` → re-apply or apply-and-undo the sibling branch → `step`), `vote_step` its one-read frame. The late ids go straight into the payload slots by bounded insertion in creator order; the aggregation has its own `#[inline(never)]` frame.
- Test-only seams in `approval::test_seams`: verification and (iv-b) counters (AC9 test 2 / 4, N3) and an evidence payload-room cap (test 5f: a chain `block_size_limit` small enough to truncate would refuse the fixture's own blocks).

### Completion Notes List

- **Built:** AC2 (chain-types `149646c`), AC3 (vote `fd61cde`), AC4–AC8 (blockchain `0df8bf6`); AC1 / Task 3 verified in place from 6.16 (`aggregate_signatures` takes key bytes; `NoCrypto` already updated). Live code: the intake hook, the lifecycle predicate, 6.4's evidence half and validated-only `u`-block half, FR12's replay completion at `p`. Seams with no production caller until Epic 8: `open_approval`, `build_evidence_block`, `approval_step` (`allow(dead_code)` outside tests).
- **Tests (AC9):** 26 new (blockchain 431 → 457: 24 in `api.rs` behind the "Story 6.6" banner, 2 accumulator units in `approval.rs`), chain-types +4 (88 → 92), vote +2 (58 → 60). Flipped pins: chain-types `content_length_refuses_an_empty_or_malformed_approval` (was `…answers_an_empty_approval…`), blockchain `support_ignores_an_obligation_due_above_the_deviation` (was `no_support_while_an_obligation_is_due_at_the_head`, D6), `an_unverified_u_block_stops_neither_emission_nor_relay` (D5); the FR59 unmeasurable-slot fixture is now a type-4 payload framed beyond its slot. All suites green under `schnorr`, `bls-min-sig`, `bls-min-pk`; clippy `-D warnings` and `fmt --check` clean; Miri `init_` green (blockchain 6, vote 2).
- **Negative checks:** N1–N14 and N16–N29 each fail at least one test (backed-up, byte-compared restores, all RESTORED-OK). N15 / N22 (DEC-194 seed) belong to the crypto lib, built and tested in 6.16.
- **Not constructible / covered differently:** test 1's "head = `p − 1`" (a Ready node promotes every direct extension it admits); test 3's "`p − 1` leaves the active chain by a switch" is driven by clearing the parent's flag; test 8's FR3-pass half relies on Story 9.1's pass binding (the Ready half is pinned). Recorded in deferred-work.
- **Divergences found (deferred-work, KB built-status PR):** AC6's unconditional `p > F` would void D6's lift (`F` follows `S_head − H`): built as `p > F` at open and, in the predicate, only while incomplete. AC7 step 5's fit formula is the superseded id-list layout; built from DEC-195 as ratified. The KB's "no trailing bytes" for the evidence versus AC2's padding (D52). No acceptance check guarantees room for an evidence block.
- **Footprint** (`story-6-6-review.footprint.json`): Schnorr static RAM +3 688 B (the accumulator), flash +1 168 B, roots ≤ +24 B, margin 4 381 B, Core 1 32 KiB unchanged. BLS profiles re-fitted in the footprint probe: `bls-min-sig` 356 → 330 nodes (margin 93 B), `bls-min-pk` 291 → 211 (margin 29 B); Core 1 49 / 70 KiB unchanged. `build_evidence_block` (temporary probe root, removed): 23 972 / 38 056 / 49 776 B; its deepest path is the D4 restore-failure re-entry (FR3 pass), as 6.3's switch, and stays below each scheme's `process_genesis` peak from `on_tick`. **Flag (> 20 KB):** the Schnorr builder path is ~25 KB from `on_tick`, within DEC-137's margin; splitting the re-entry out of the builder's frame would cut about 4 KB if Epic 8's emission path needs it.
- **KB:** ratification moonblokz-info PR #79; built status PR #80 (`operating-model-built-check.py`: 4 pre-existing findings, none for 6.6; none for 6.6 with the story set to done either). **PRs (draft, all against `main`):** chain-types #8, vote #10, blockchain #37.

### File List

- `moonblokz-chain-types/src/block.rs`, `moonblokz-chain-types/src/lib.rs`
- `moonblokz-vote/src/lib.rs`
- `moonblokz-blockchain/src/api.rs`, `moonblokz-blockchain/src/approval.rs`, `moonblokz-blockchain/src/staged_validation.rs` (Tier 1 exact payload framing, DEC-256)
- `tools/footprint/probe/src/main.rs` (BLS profiles re-fitted: 330 / 211; workspace, not in a repo)
- `moonblokz-node/src/main.rs` (comment: the profile counts; uncommitted local repo)
- `story-6-6-review.footprint.json` (workspace root)
- `moonblokz-info`: PR #79 (ratification, Task 1) — decision register, risk register, PRD, FR index, architecture, operating model, ADR-015, algorithm doc and summary, implementation doc, system constraints, index; built-status PR #80 (Task 9; includes #79's commit until it merges)
- `_bmad-output/planning-artifacts/epics.md` (6.6 / 6.7 / 6.13 / 7.2 / 8.3 / 8.4 / 8.5 / 9.2–9.5 notes, E6-1 / E6-4 rows)
- `_bmad-output/implementation-artifacts/deferred-work.md`, `sprint-status.yaml`, this story file
- Code review commits: chain-types `d5d770f`, `1071a34`; blockchain `7fa4c1a`, `043ee83`

## Change Log

- 2026-11-17: code review (two chunks, three layers each): production 8 patches (+2 pinning tests), 1 decision deferred to 9.2, 1 defer (AR-025); tests 14 patches (13 tightened, 9 new), 3 defers; blockchain 471 tests on all three schemes, mutations N1–N32 caught (N15/N22 crypto). Status → done.
- 2026-11-17: Project Lead: the builder's ~25 KB Schnorr stack path is accepted as is; configuration §6 check 20 (evidence room at acceptance) ratified as DEC-257, owner 6.7; the signer-id-era capacity text (system constraints §2, AR-007) restated (KB #80).
- 2026-11-17: Project Lead: (a) FR27 "no trailing bytes" is the Tier-1 wire check (KB `8785b44`), (b) the 6.7 AC states it; (c) a test confirmed that a transaction block with bytes after its payload was accepted live and lost at restart — fixed here (option 3): Tier 1 requires `content_length() == Some(len())` for every type (blockchain `1da31a6`, DEC-256 in KB `b3b423d`); +2 tests (459), mutation N30 caught.
- 2026-11-17: Project Lead ratified option (a) for the AC6 `p > F` divergence: the floor test applies at opening and only while the package is incomplete; folded into DEC-239's text and PRD FR27 (moonblokz-info #80, `fa353d2`).
- 2026-11-17: dev-story: Tasks 1–9 done; status → review. Code on `story-6-6-approval-evidence` (chain-types #8, vote #10, blockchain #37), KB #79 + #80; BLS profiles re-fitted (330 / 211); 26 new blockchain tests, N1–N14 / N16–N29 caught.
- 2026-11-17: Story 6.17 dev-story: the BLS profiles are measured with no slack (`MAX_NODES` 356 / 291, Core 1 49 / 70 KiB), so AC10 re-fits them for the accumulator.
- 2026-11-17: Refreshed after Story 6.16 merged; Story 6.17 runs first (Project Lead). AC1 marked built; the crypto preconditions (verified, distinct contributions) named; stack baselines and the aggregation frame restated from the k256 / BLS measurements (Core 1 32 KiB); BLS brought into scope as one scheme-generic code path (accumulator RAM, payload room and stack per scheme; the suite under all three schemes, AC9 item 11); crypto-lib gates dropped from AC10.

- 2026-11-16: D9 ratified as recommended (scope and seams; the FR29 deadline state belongs to 8.4 as FR46's fifth deadline). All decisions are settled: D1 superseded by Story 6.16, D2–D9 ratified (proposed DEC-236..243; DEC-235 goes to 6.16 for DEC-194). Dev-story waits for Story 6.16.
- 2026-11-16: D8 ratified: `late_count` is `u16` (the list length is the proposer's rank minus one, bounded by grace time, and the fit bound decides first); the entries keep their `u32` ids, which the FR23 undo and 7.2's exclusion lift need (an id-free variant would cost a 4 KB per-node marker). Layout figures: 1 339 B and 69 entries at `r = 40`.
- 2026-11-16: D7 ratified as option (b) after a comparison of three `A` variants requested by the Project Lead (creators only; plus transaction senders; plus evidence signers): `A` is the block creators; DEC-185 is amended; DEC-195's bitmap stays, with its bit order fixed LSB-first; O-037 is closed; no signer counting in 6.7 / 6.13. AC2's framing, AC7's layout and D8's figures revert to the bitmap (69 late entries at `r = 40`).
- 2026-11-16: D6 ratified as option (a): FR12's replay-completion is anchored at the candidate's own drop (block `p − W`), and the proposer holds a replay that would close `p` only while `held < r_eff`. The Project Lead's question (do rule 1 and the hold conflict?) is answered in D6 (a) 3: they concern different drops.
- 2026-11-16: D5 ratified as option (a): one lazy predicate (`approval_live`) discards and releases; DEC-200's rule replaces the FR23-demotion sentences; only validated blocks stop the proposer, the evidence half and 6.4's emission `u`-block half (DEC-233 amended; the 6.5 test flips); a failed evidence read counts as held for emission and never discards; AR-025 (unvalidated evidence content until 6.7) is recorded. Also clarified for the Project Lead: D4's pre-check is RAM-only (block-table entries along `parent_ref`), so a missing block is caught before any undo.
- 2026-11-16: D4 ratified as option (c): the `p − 1` projection rewinds and restores the live vote engine in place through one scoped helper (reused by 6.7 and 8.5), with re-entry to collecting if a restore fails (DEC-205 precedent). The Project Lead rejected duplicated memory (a, a working copy) and duplicated code (d, a sparse per-node back-computation) as contrary to MoonBlokz's philosophy. AC3 loses `Clone`; AC7's builder becomes `&mut self` with `now`; the rewind's failure handling, its byte-identical invariant, test 8b and mutations N25–N27 are added.
- 2026-11-14: D3 ratified as recommended: for the proposer's own tuple a non-member or a bad signature is `Rejected`; the intake's verified / deferred knowledge is passed on, so no support is verified twice; a valid support for a held rank or past the threshold stays `Accepted` and is not stored (no new "not needed" rejection reason in FR26).
- 2026-11-14: D2 ratified as recommended: the subgroup is computed once at open (option (a)), exactly `r_eff` supports are kept (one per rank, first arrival), aggregation happens at build time, and the signatures are stored in the wire form. Static RAM about 3 686 B, independent of the backend; AC7's aggregation stack is re-estimated after Story 6.16 (k256 types).
- 2026-11-14: Crypto backend review (Project Lead's rule: only `no_std`, allocator-free libraries qualify). Measured: crypto-bigint is the only allocator-free backend but is minutes per operation on an RP2040 and not constant-time; malachite and num-bigint-dig allocate; the BLS backend is forgeable. Project Lead decisions: `k256` 0.14 for Schnorr (no C code), malachite and num-bigint-dig removed, BLS kept on zkcrypto `bls12_381`, and a new Story 6.16 before this story's dev-story. **D1 is superseded:** DEC-194 (AC1, Task 3) moves to 6.16. Recorded in `epics.md` (Story 6.16) and `sprint-status.yaml`.
- 2026-11-14: D1 ratified as option (a): DEC-194 is this story's first code task in the crypto lib. The Project Lead added that the three Schnorr backends must produce the same aggregate (the `"rand"` index encoding is unified to crypto-bigint's in the same PR, with cross-backend vector and mutual-verification tests), and that the signer count is not added to the seed (the verifier takes `n` from the aggregate's `count`; the message is fixed-length). Keys as wire bytes per the recommendation. AC1, D1, Task 3 and the divergences are updated.
- 2026-11-14: Checklist validation by a fresh-context validator (1 blocker, 8 major, 11 minor; about 70 citations checked, all line numbers correct). Applied:
  - **B1, D6 rewritten:** the proposer-only cap binds exactly when a replay is due, which is when FR12's replay-completion (6.4 check (4)) forbids every support, so it froze the chain. D6 (a) now also re-anchors FR12's replay-completion at `p` (the candidate's own drop) and lifts the cap once the package is complete; 6.4's pin test flips.
  - **Majors:**
    - `approval_live` is pure; only `&mut` sites clear;
    - D5 names the DEC-233 / DEC-214 amendment, the flipped 6.5 test and option (a′), and a failed evidence read in emission counts as held;
    - `mined_amount` follows FR45 (`mining_reward`), not an override; `version` named; `payload_type` stays out of the helper;
    - `approval_payload_mut` replaces the copy-in setter (no second payload buffer); per-path stack figures; the builder is never under `receive_block`;
    - D1 keys as wire bytes (a parsed `PublicKey` is 96 B plus a decompression); no cross-backend vector equality (the `"rand"` index encoding differs); the interoperation question goes to the Project Lead;
    - `open_approval` and `approval_live` require `p > F` (DEC-214 soundness);
    - D7's decrement costs one flag-gated read of the leaving block (not "no new read");
    - `grown` returns `Result`; `is_creator_within_rank` joins the `ranks_above` refactor.
  - **Minors:** (iv-b) skipped for the own tuple; the ranked-list algorithm (`[u64; 99]` transient) and predicate-only sharing; the late ids written into the payload slots; `payload_type() == 4` before the view; `TailUnreadable` → `Hold`; the malachite / num-bigint-dig verify citations and crypto-lib docs, the `test_crypto` caller; the 29-entry figure; the `block_size_limit` acceptance divergence; mutations N16–N24; the `Clone` measurement with a `copy_into` fallback.
- 2026-11-14: Story created (create-story). D1–D9 proposed for Project Lead ratification (proposed DEC-235..243; O-037 closed by D7; AR-025 proposed by D5); status → ready-for-dev. Research covered:
  - the KB's FR27 / FR29 / DEC-183..DEC-234 state and 17 contradictions or gaps;
  - the post-6.5 blockchain source (no emission channel, membership-only subgroup helper, unverified `Accepted` supports in the sibling case, no projection at `p − 1`);
  - the sibling crates: DEC-194 is not built in the crypto lib, a parsed Schnorr `MultiSignature` is 128 B, chain-types has no approval setter or view, the vote crate exposes no post-interest helper.

  Ultimate context engine analysis completed - comprehensive developer guide created.
