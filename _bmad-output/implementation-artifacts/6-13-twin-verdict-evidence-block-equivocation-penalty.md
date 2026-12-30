# Story 6.13: Twin Fact Block, Twin Approval Round (Validation Side) & Equivocation Penalty (FR70, FR71, FR72)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **Rewritten 2026-11-21 to the accepted `proposal-twin-resolution.md`** (T1 (b), T2–T9; Project Lead). The earlier twin-vote / verdict design (DEC-164, DEC-202) is withdrawn.
>
> **What is settled:**
> - D1 (consumer here, producer elsewhere; no 6.19, per T9);
> - D5 (e) (penalty = reset + `H`-long credit drop);
> - the proposal's T1–T9.
>
> **Also RATIFIED (Project Lead):** D11 (the round-opening fact block carries its ranked subgroup) and D12 (a twin retry is an ordinary deviation), 2026-11-21; D6 (d) (a 16-bit filter of `c` in `BlockEntry`'s padding, read-confirmed on wide-id builds), 2026-11-22.
>
> **All decisions are now settled.** D8 (a) (placement) was RATIFIED 2026-11-22. Dev-story starts with the KB ratification PR (Task 2).
>
> Read "Decisions" first. This file reconciles `epics.md` Story 6.13, the PRD and the source after Story 6.12, and wins where they differ.
>
> **Baselines (2026-11-21):**
> - `moonblokz-blockchain` `main` = `6020852`; 546 `#[test]`.
> - `moonblokz-chain-types` `main` = `ec4a673`; 97 + 9. **Changed here** (type 5).
> - `moonblokz-vote` `main` = `f87caf7`; 60. **Changed here** (twin reset, credit-set input).
> - `moonblokz-info` `main` = `5a30042` (PR #88, post-MVP open items O-043..O-045, merged 2026-11-21). Branch `story-6-13-twin-evidence`, reset onto that `main`, holds the uncommitted AGENTS.md decision-rationale rule (Project Lead, 2026-11-21); it ships in this story's KB PR.
> - Unchanged: radio-lib `5403fdd` (**untouched**, T9), crypto-lib `9f6a3d3`, storage `53ce574`, mempool `b121a73`, configuration `22c884b`.
> - Next free numbers: **DEC-276**, **O-046**, **AR-027** (O-043..O-045 were taken by PR #88).
> - Footprint before: `story-6-12-review.footprint.json` (`after_review`). Static RAM margins: 4 373 / **101** / **21** B. Every option here adds 0 B of static RAM.

## Story

As a blockchain-module developer,
I want the twin fact block (`payload_type = 5`) framed, validated and applied, the run and approval round it opens validated through the existing deviation machinery with a conflict-bound per-round subgroup, and the equivocator penalized,
so that a twin conflict is resolved toward the branch the subgroup majority already stands on, a late twin rolls nothing back, and the equivocator pays identically on every node (FR70, FR71, FR72; `proposal-twin-resolution.md`).

## The design in one picture (accepted proposal)

```
        P (s − 1)
       / \
      x   y          c's twins; each node keeps the one it adopted first (6.12 hold)
      |   |
     ...  ...        blocks made before detection
      |   |
      E   E'         fact blocks (type 5), position q ≤ s + H − 1 opens a round (T4 (b))
      |   |
    (run) (run)      E's creator only: replays, held until the support package is complete (T4 (a), producer side 8.4)
      |   |
      A   A'         approval evidence (type 4) for E / E'
```

- **Supporters** support `E` only if `E`'s parent is on their active chain (FR12, unchanged). The round's subgroup is shared by both sides: `seed = H("twin" ‖ s ‖ circulating_currency(P) ‖ c ‖ j)`, with `A` at `P` without `c` (T4 (c)). A member supports one side per `(c, s, j)`.
- **Fork choice:** an approved fact block lifts the 6.12 hold. If both sides are approved, FR21 decides.
- **Retries:** a grace-admitted rank `j` makes a sibling `E_j` at `q` (producer side, 8.5).
- **Penalty:** `c` is reset at `E` (snapshot inverse), and its step-(2) credit is dropped for `H` blocks (D5 (e)).
- **Late twin:** nobody stands on the other twin, so no side but the majority's can gather support. Nothing rolls back.

## Acceptance Criteria

**AC1 — Payload type 5 in chain-types (T5, D11).**
- `PAYLOAD_TYPE_TWIN_EVIDENCE = 5`, re-exported next to 1–4.
- **Layout, little-endian:** `proof_header[HEADER_SIZE]` (the *other* twin's full header, signature included) ‖ `proof_payload_hash[32]` ‖ `snapshot u32` ‖ `m u8` ‖ `members[m] u32`.
  - `members` is the round's ranked subgroup, in ascending `node_value` order (D11).
  - A **penalty-only** block has `m = 0`; a **round-opening** block has `1 ≤ m ≤ APPROVAL_MAX_SUBGROUP` (T4 (b), checked at Tier 3 by position).
- `c`, `s` and `hash(P)` are the proof header's creator, sequence and `previous_hash`. They are not repeated.
- `content_length`: a structural type-5 arm (`m` frames the tail).
- `TwinEvidenceView<'a>`:
  - `from_payload`;
  - `proof_header()`, `creator()`, `sequence()`, `parent_hash()`, `proof_signature()`, `proof_payload_hash()`, `proof_signing_preimage() -> [u8; 90]`;
  - `snapshot()`, `m()`, `member(i)`.
- **One preimage function:** `BlockView::signing_preimage` and `proof_signing_preimage` share one private function over `(header[..SIGNATURE_OFFSET], payload_hash)`. `SIGNATURE_OFFSET` and `SIGNING_PREIMAGE_SIZE` stay crate-private (6.12 P12).
- `BlockBuilder::twin_evidence_payload_mut(len)`, the in-place writer. Its consumer is the test fixtures; 8.3's builder reuses it.
- **Sizes**, pinned by `const` assertions:

  | Scheme | Penalty-only | Round, `m = 79` | Round, `m = 99` |
  |---|---:|---:|---:|
  | Schnorr | 159 B | 475 B | 555 B |
  | `bls-min-sig` | 143 B | 459 B | 539 B |
  | `bls-min-pk` | 191 B | 507 B | 587 B |

**AC2 — Tier 1, the block-entry cache, placement (D8).**
- `tier1_gate` gets a type-5 arm, structural only (`MalformedPayload`):
  - framing;
  - the proof header's own payload type is not 5;
  - its sequence is `≥ 1` and below the fact block's own;
  - `m ≤ APPROVAL_MAX_SUBGROUP`;
  - members strictly distinct.
- **Payload-type cache.** Bits 3–4 hold `type − 1`, so type 5 would read back as 1, a silent bug. Bit 7 becomes the cache's high bit, giving a 3-bit field.
  - Every stamp site gets it: `admission.rs`, `restart.rs`, `snake_chain.rs`, `genesis.rs` ×2, `blocks.rs`.
  - Add a round-trip test over 1–5.
  - `BlockEntry` stays 80 B, and no flag bit stays free. Record that in architecture §6.2.
- **Equivocator filter (D6 (d)).** A new `u16` field in `BlockEntry`'s 2 B tail padding holds the low 16 bits of the type-5 block's `c` (0 for every other type). It is a filter, not the id: node ids are `u32`.
  - It is stamped at the same sites as the payload type, where the block is already in hand (admission, the restart rebuild, the snake-chain and genesis stamps).
  - `BlockEntry` stays 80 B (the size assert holds).
  - A match is confirmed by reading the type-5 block's proof header, except when `MAX_NODES ≤ 65 536`. Node ids are contiguous below `MAX_NODES`, so then the low 16 bits are the whole id. This is a `const` branch, so every current profile reads nothing.
  - Add a round-trip test, including restart re-stamping, and a confirm-path test on a build or seam with ids above 65 535.
- **Placement (D8):**
  - `slot_rule` treats type 5 as clean (it carries no obligation);
  - `classify_tail_drop` gives `None`;
  - inside an open run, type 5 is refused (`EvidencePlacement` or a new reason; justify the choice);
  - a round-opening type 5 **opens** a run (AC4).

**AC3 — Tier 3 and the FR3 pass: I-43 rewritten (T5, T4 (b), D6, D11).**

Checked at the four Tier-3 sites only (DEC-259), once per block, gated by bit 6. The block is `E` at position `q` on its branch, with `s` = `proof.sequence()` and `c` = `proof.creator()`.

1. **Own twin.** `x = ancestor_at(q − 1, s)` (one read) has creator `c` and `previous_hash = proof.parent_hash()`.
2. **"Differs"** (6.13 D3, accepted with T5): `proof_header ≠ header(x)`, or `proof_payload_hash ≠ H(payload(x))`. A block hash is not computable from a proof, and equal header plus equal payload hash means the same block.
3. **Proof signature** under `c`'s key at `P`: one verification.
4. **Window.** `s ≥ S_tail` at `E`. At most one type-5 block per `(c, s)` in `E`'s parent's window.
   - It is a RAM walk with the type cache and the equivocator filter. A header read happens only for a type-5 entry whose filter matches, to confirm `c` and compare `s`.
   - There is **no cap** on type-5 blocks (D6 (d)).
5. **Kind by position (T4 (b)):**
   - `q ≤ s + H − 1` ⇒ round-opening, so `m ≥ 1` is required;
   - `q > s + H − 1` ⇒ penalty-only, so `m = 0` is required.
6. **The round's subgroup (round-opening only; T4 (c), D11).**
   - `j` = the rank of `E`'s creator in the FR38 order at `q − 1` (0 for the top). The order is the vote engine's at the current tip.
   - The seed is `H("twin" ‖ s ‖ currency(P) ‖ c ‖ j)` by DEC-218: 24 B, the tag `"twin"` unterminated, the DEC-212 stub currency.
   - `A` is taken at `P`, without `c`. `r_eff` and `m` follow FR12 / DEC-172 with `required_support` at `P`.
   - `members` must equal the recomputed ranked subgroup, element by element.
   - **Generalize, don't copy:**
     - `rank_subgroup` takes the seed;
     - `parent_set_correction` takes the evaluation point `P` and subtracts each leaving block's own creator, not one run creator;
     - `in_subgroup` / `rank_of` work over a supplied ranked list.
   - At `E`'s Tier-3 site the head is at `q − 1 ≤ s + H − 2`, so `A` at `P` is computable from retained blocks (D11).
7. **Snapshot.** It equals `c`'s accumulated vote after `E`'s interest step and before the reset (AC6), checked as I-09 checks `consumed_votes`.
8. **FR3 pass, window-anchored with earliest block `a`** (DEC-262 pattern):
   - rule 1 is exact when `s ≥ a`;
   - rule 3 when `c`'s key is seeded at `P`;
   - rule 4 when `q − W ≥ a`;
   - rule 6 when `P − W + 1 ≥ a` and the roster is known;
   - rule 7 when `c`'s vote is seeded at `q`.
   - Otherwise the rule is trusted. A trusted block still gets the bit-6 mark.
- Every failure is exact evidence: FR16 deletion with descendants, FR5 in the pass. A local read or I/O fault is never evidence.

**AC4 — The twin run and its approval evidence (T2, T6, D11, D12).**
- **Run detection generalizes.** A run opens at a deviation block **or a round-opening type-5 block**. `run_rules`, `active_open_run` / `deviation_run_at` and `active_above` treat both alike:
  - blocks above `E` are by `E`'s creator, with the run header;
  - replays end by `q + H − 1`, the evidence by `q + H` (DEC-258, anchored at `q`).
- **The evidence check (`judge_evidence`) for a twin run.** The run-opening block is a type-5 `E`, so:
  - the subgroup is **`E`'s `members` list** (D11): no recomputation. `m` = `E.m()`, and `r_eff` = `required_signers(m)`;
  - the bitmap ranks index `E.members`;
  - the aggregate verifies over the unchanged signed content `"MBSUP" ‖ E.creator ‖ q ‖ hash(E)`;
  - `supporter_vote_sum` and the late list are checked as for a deviation (D12).
- `E`'s own FR21 value is its `consumed_votes`. The approval's value follows DEC-216, which is unchanged.

**AC5 — The support side for a twin round (T4 (c)).**
- **Emission (`evaluate_support`)** gets a twin arm, triggered when a round-opening `E` is admitted as a direct extension of the local active chain (FR12 trigger; "parent on the local chain" is the late-twin protection):
  - membership is a lookup in `E.members`, the local node's rank;
  - the ring key is `kind = 1`, `(c, s, j)`, so the node supports at most one side per round;
  - the support floor `F` applies as for supports (DEC-219);
  - the deviation stops (DEC-183 (a), DEC-233 (iv-c), keyed on the originally-top node's block at `p`) do not stop a twin round. A twin round's stop is: the node holds an approval evidence for a twin round of the same `(c, s, P)`;
  - the signed content is unchanged.
- **Intake (`receive_support`, 6.5):** on-chain classification checks membership against `E.members` when the supported block is a round-opening type 5. Everything else (dedupe, order of checks, outcomes) is unchanged.
- Define `RING_KIND_TWIN = 1` in `approval.rs`. The same-`p` reuse rule stays support-kind only.

**AC6 — The penalty (D5 (e), ratified; `moonblokz-vote`).**
- **Twin reset:** `apply_block` on a type-5 block, after steps 1–3, sets `c`'s accumulated vote to 0.
  - `snapshot` is the pre-reset (post-interest) value.
  - `undo_block` restores `c` through `undo_growth_value`, covered by the preflight.
  - If `c` is `E`'s creator, the resets coincide. Test it.
- **Credit drop:**
  - The equivocators at `b` are the `c` of type-5 entries in `[b − H, b − 1]` (D6 (d)). That is a RAM `parent_ref` walk over the filter; a matching entry is confirmed by a header read only on builds whose node ids can exceed 16 bits. No array.
  - The vote engine takes a predicate (`is_credit_excluded(node)`). It is false at once when the range holds no type-5 entry, which is the usual case.
  - In `apply_block` / `undo_block` / the preflight, the step-(2) credit to a node for which the predicate holds is dropped.
  - A transaction voting for `c` stays valid. `check_header` and the FR38 queries are unchanged: no creation or `A` exclusion.
- **Every path passes the same predicate:** `derive_block` / `commit_block`, `undo_committed_block`, the rewinds `vote_projection` / `vote_step`, the FR3 pass, and `restart.rs`. One helper builds it for a block index.
- **Exactness and retention:**
  - The set at `b` reads only `[b − H, b − 1]`. It is exact in the pass from `a + H`, and retained at every Ready site.
  - The effect ends exactly when the type-5 block leaves that range. A later rule that outlives the range it reads breaks this.
- **Hand-offs:** DEC-178's liveness skip (7.2) uses the same predicate. DEC-184 decides its own length and form in 7.2.

**AC7 — The hold exception (T7).**
- In `twin_held`'s `Twin::Yes` arm, do not hold when the candidate's segment above the divergence carries a type-4 evidence whose run-opening block is a round-opening type-5 block that:
  - proves `(c, s, hash(P))` of this pair;
  - has its own twin equal to the candidate's first divergent block `x`, so its proof equals the active block `y` (AC3 rule 2's comparison).
- Implementation: a RAM `parent_ref` walk with the type cache, reading type-4 and type-5 entries only.
- **Claimed, then verified** (DEC-259, 6.13 D7 accepted with T7): a junk approval fails on the switch replay with exact evidence, the block is deleted and the switch restores.
- No approval state is kept.
- Penalty-only blocks and unapproved fact blocks never lift the hold. If both sides are approved, FR21 decides.

**AC8 — Tests.**
- **chain-types:** layout golden for both kinds; framing refusals (truncated, `m > 99`, duplicate members, trailing bytes); `proof_signing_preimage` equals the twin's own `signing_preimage`; size assertions.
- **vote:** twin reset apply/undo (with `c` as `E`'s creator or not); a dropped credit applied and undone; preflight atomicity.
- **blockchain** (`api/tests/twin.rs`, extend):
  - **I-43** refusal and acceptance per rule:
    - not differing, wrong parent, bad proof signature;
    - `s < S_tail`, duplicate `(c, s)`; many type-5 blocks in one window (no cap) are accepted;
    - round-opening above `s + H − 1`, and penalty-only at or below;
    - wrong `j` / seed, a wrong member list (order, one member swapped), the wrong `A` (`c` included);
    - bad snapshot.
  - **Run:** replays above `E` by its creator are accepted, by another creator refused; the evidence at `q + H` is accepted, at `q + H + 1` refused.
  - **Evidence for a twin run:** accepted with bits over `E.members`; refused with a bit at rank `≥ m`, a population below `r_eff`, or an aggregate over another `hash(E)`.
  - **Support:**
    - a member emits for `E` on its chain, once per `(c, s, j)` (ring `kind = 1`), and not for the other side's `E'` in the same round;
    - a node on the other twin emits nothing for `E` (parent not on its chain: the late-twin property);
    - intake membership is checked against `E.members`.
  - **End to end** (test-built `E`, supports, `A`, the 6.6 / 6.7 fixture pattern):
    - twin → `E` on X → approval → a node on Y switches;
    - a late twin: everyone on X, a `y` released later, the X round approved, nothing rolls back;
    - both sides approved: FR21 decides;
    - a junk approval is deleted on the replay, with exactly one switch attempt.
  - **Penalty:** the credit to `c` is dropped at `q + 1 … q + H` and resumes after; a switch across `E` restores `c`'s vote exactly.
  - **Type cache:** every stamp site; restart re-stamps type 5.
  - **Slot / run placement:** type 5 at a slot accepted; type 5 inside another run refused.
  - **FR3 pass:** exact (genesis-anchored) and trusted (window-anchored) per AC3 rule 8.
  - **AR16 replay (FR63):** a fixed stream with twins, a penalty-only block, a round, supports and an approval, run twice. Equal outcomes, votes and entries.
- **Mutation run** (back up, `cmp` restore, no `-q`). Each mutant must die:
  - skip "differs"; skip the proof signature; skip uniqueness;
  - the kind-by-position check off;
  - `j` fixed at 0; `c` kept in `A`; members unchecked;
  - the twin evidence recomputing the subgroup at the head instead of `E.members`;
  - ring key without `j`; support for the off-chain side;
  - no credit drop; snapshot unchecked;
  - cache bit 7 ignored; the equivocator filter not stamped at restart; a filter match accepted without confirmation on a wide-id build; the predicate walking `W` instead of `H`;
  - no hold lift; lift on an unapproved `E`.
- Never weaken an existing assertion. If a 6.12 hold test changes, say why.

**AC9 — Knowledge base (Task 2 opens the PR first; the code PR flips the status).**
- **Withdraw:** DEC-164, DEC-202 (O-028 superseded). Revert the radio algorithm's "specified, not yet implemented `TwinVote`" paragraph.
- **New DEC rows** (from DEC-276), each with its reasoning and rejected alternatives (AGENTS.md rule):
  - the proposal (T1–T9);
  - D5 (e);
  - D6, D8, D11, D12 as ratified (D6 (d): the equivocator filter in `BlockEntry`, architecture §6.2 too).
- **Amend:**
  - DEC-163 (the run as a branch-local freeze);
  - DEC-165 / DEC-175 / DEC-185 (D5 (e));
  - DEC-192 (the round index `j`);
  - DEC-219 (ring `kind = 1`, `(c, s, j)`);
  - DEC-183 / DEC-233 (the twin round's stop);
  - DEC-258 (anchored at `q`; replays held until complete is producer-side, T4 (a));
  - DEC-274 (detection → 8.3);
  - DEC-162 status.
- **PRD:**
  - FR70: detection, the hold and its approval exception;
  - FR71: rewritten as the fact block, run and round;
  - FR72: per D5 (e);
  - FR12 (the twin round's trigger, subgroup and stop), FR27 / FR29 (runs opened by a fact block; held replays), FR37 (twin reset), FR38 / FR12 (no FR72 exclusion);
  - FR index; provenance.
- **Operating model:** §7.9 rewritten (detect, fact block, run, round, switch, retry); I-43 per AC3; I-44 per D5 (e); the `A` row.
- **Architecture:** the twin paragraph; §6.2 (bit 7); `approval.rs` (ring kind 1).
- **Algorithm and summary:** the type-5 layout.
- **Risk register:** AR-002 (late twins are harmless; the equivocation stall costs about one round, as AR-021); AR-016 (the T4 residuals with the partition table).
- **System constraints §3.1:** remove "exclusion markers 1 bit per node".
- **AGENTS.md:** the decision-rationale rule, already on the branch.
- **O-044** (monetary twin penalty, PR #88) cites "the DEC-165 `W`-block exclusion". Update it to D5 (e): a reset plus an `H`-long credit drop, with no exclusion.
- Run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` after the flip.

**AC10 — Gates and footprint.**
- Per scheme, under `bash -c`:
  - chain-types, vote, blockchain (`--lib`), mempool and configuration (+ config-encoder) tests with `--no-default-features --features S,block-size-2016`;
  - clippy `-D warnings`;
  - storage `./run_tests.sh`.
- `cargo fmt --check` everywhere touched. Miri `init_` in blockchain, vote and mempool.
- **Footprint** (same path as Task 1):
  - static RAM **equal**;
  - flash delta reported;
  - every root's stack reported. The twin subgroup computation runs at `E`'s Tier-3 site, next to 6.7's evidence check; keep the existing `#[inline(never)]` frames.
  - Stop and report if a peak passes its Core 1 reservation.
  - Save as `story-6-13-review.footprint.json`.

## Decisions

**§0.1 (DEC-139) checks:**
- **Principles:**
  - DEC-019, DEC-157, DEC-163, DEC-172, DEC-183, DEC-185, DEC-192, DEC-212, DEC-213, DEC-216;
  - DEC-218, DEC-219, DEC-233, DEC-241, DEC-258, DEC-259, DEC-262, DEC-265, DEC-273.
- **Kept:** the support, run, accumulation, evidence and branch-value machinery; the active-set counter; FR21.
- **Event-time information first:** `E` carries its proof and its ranked subgroup (D11), the hold reads the candidate's own segment, and no conflict or verdict state is kept.
- **New static RAM:** 0 B.

**Settled (ratified or accepted):**
- **D11 (a), RATIFIED 2026-11-21:** the round-opening fact block carries its ranked subgroup.
- **D12 (a), RATIFIED 2026-11-21:** a twin retry is an ordinary deviation.
- **D8 (a), RATIFIED 2026-11-22:** type 5 is clean at slots and refused inside another open run; a round-opening type 5 opens its own run.
- **D6 (d), RATIFIED 2026-11-22:** a 16-bit filter of `c` in `BlockEntry`'s padding, read-confirmed only when `MAX_NODES > 65 536`. There is no cap. The rejected options (a), (b), (c), (e), (f), (g1) and (g2) are recorded with their reasons below.
- **D1** (consumer / producer split): 6.13 is the consumer. Under T9 the producer is 8.3 / 8.4 / 8.5, and **no 6.19 exists**.
- **D5 (e):** the penalty is the reset plus the `H` credit drop, with no creation and no `A` exclusion. The reasoning and rejected options (a)–(d) are in the Change Log and in the proposal.
- **The proposal's T1–T9,** including D3 ("differs"), D7 (claimed, then verified) and D9 (the tag `"twin"`), which T5 / T7 / T4 (c) adopt.
- **Superseded by the proposal:** D2 (layout; now AC1), D4 (verdict window), D10 (proof-only timing).

**D6 — How the vote step learns the equivocators to drop credits for (RATIFIED (d), Project Lead, 2026-11-22).**
- **The need.** At every applied block `b` — forward, undo, the rewinds, the FR3 pass — the vote step must know which `c`s the type-5 blocks in `[b − H, b − 1]` name (D5 (e)). `c` lives in the type-5 payload, and `BlockEntry` does not hold it today.
- **(d) Recommended: a 16-bit filter of `c` in `BlockEntry`'s 2 B tail padding, confirmed by a read** (AC2).
  - It is stamped where the block is already in hand (admission, the restart rebuild). It costs 0 B of RAM, and the entry stays 80 B.
  - The predicate is a RAM walk over the type-5 entries in range:
    - a low-16-bit match is confirmed by one header read;
    - the read is compiled out when `MAX_NODES ≤ 65 536`, where the low 16 bits are the whole id. That holds for every current profile (1 000 / 258 / 211), so they stay RAM-only.
  - It is exact for any id width. There is no array and **no consensus cap**. The uniqueness rule uses the same filter.
- **(g2) Acceptable alternative (Project Lead suggestion, 2026-11-22): a fixed-size set that bounds the penalty, not validity.**
  - Every fact block stays valid and every round opens. The credit drop applies to the **nearest `K`** type-5 entries in `[b − H, b − 1]`, in walk order: `[u32; K]` on the stack, filled by one read per type-5 entry.
  - **Memory:** 0 B static. The set is rebuilt per applied block and holds only `c`; the range is the walk itself, so no position is stored.
    - Stack: `4·K` = 32 B on the `receive_block` / `initialize_from_storage` peak, which must fit `bls-min-sig`'s ~150 B Core 1 slack (measure it).
    - A persistent table would need `(c, e)`, `8·K` = 64 B static, plus switch / rewind / restart upkeep. It does not fit `bls-min-pk`'s 21 B margin. Rejected (Project Lead query, 2026-11-22).
  - It is consensus-safe, because every node uses the same `K` and the same order, and it leaves no liveness gap.
  - Beyond `K` in one `H` range the excess equivocators keep their credit; their reset at `E` still happens. That is a negligible gain for `K + 1` penalized equivocations.
  - **`K` must grow with the chain (Project Lead, 2026-11-22).** The set covers `[b − H, b − 1]`, and a large `W` implies a large `H` (`H | W`). A fixed `K = 8` would truncate early on large chains.
    - `K` cannot be derived from the build: different builds would truncate differently and break consensus.
    - So (g2) would need `K` as a chain parameter with a `BuildLimits` check, and stack growing as `4·K`. The earlier protocol-constant recommendation is withdrawn.
    - This dependence is the decisive argument for (d), which has no `K`.
  - Compared with (d): it leaves `BlockEntry` unchanged, but reads once per type-5 entry per applied block for `H` blocks after each equivocation, and the penalty can be truncated. (d) is preferred for an exact penalty without reads.
- **(g1) Rejected: the fixed size as a validity cap, even as a chain parameter.**
  - It is consensus-safe, but the liveness gap remains and becomes a lever: an attacker fills the cap with `K` cheap late twins (penalty-only blocks), then makes a simultaneous splitting twin whose fact block cannot be placed, so its round never opens and the split stays.
  - The parameter only raises the price (`K + 1` equivocations in one window).
- **(c) Rejected (2026-11-22):** `c` itself as `u16` in the padding. Node ids are `u32`, and a larger MCU's `MAX_NODES` may exceed 65 536 (Project Lead).
- **(e) Rejected:** a `[u32; 8]` stack cache with a read fallback beyond 8 type-5 blocks.
  - It is exact without a cap, but it reads once per type-5 entry in range at every block, even on narrow-id builds, and slows down progressively under attack.
  - (d) reads nothing in the normal case.
- **(f) Rejected:** reads only, with no cache: one header read per credited target per type-5 entry, for example 39 × 2 = 78 per block for `H` blocks, on the switch walk and the FR3 pass too.
- **(a) Rejected:** a `[u32; 8]` set bounded by a Tier-3 cap of 8 type-5 blocks per window.
  - **The cost is liveness.** A ninth quick twin can miss its `q ≤ s + H − 1` round deadline and leave a permanent split.
  - Without the cap the array grows to `H` (≤ 199, about 800 B of stack), against about 150 B of `bls-min-sig` Core 1 slack.
- **(b) Rejected:** a per-node exclusion bit. It needs 27 B against `bls-min-pk`'s 21 B margin, and historic points need a correction path.

**D8 — Placement (RATIFIED (a), Project Lead, 2026-11-22).**
- **(a) Recommended:**
  - type 5 is clean at slots (it carries no obligation, so DEC-265 holds);
  - it is refused inside another open run;
  - a round-opening type 5 opens its own run.
  - *Why:* a run's positions belong to its proposer (FR27). A fact block in another's run would need a second creator in the run.
- **(b) Rejected:** allowing type 5 inside a deviation run under the run header. That breaks the run's single-creator rule and the fact block's ordinary header.

**D11 — The round-opening fact block carries its ranked subgroup (RATIFIED (a), Project Lead, 2026-11-21; closes a gap in accepted T4).**
- **The gap.**
  - T4 (c) takes the subgroup from `A` at `P`, which is common to both sides; that is what makes the quorum intersection exact.
  - Computing `A` at `P` needs the blocks that left the window since `P`. They are retained only down to `S_tail − H`, so `A` at `P` is computable only while the validator's head is `≤ P + H = s + H − 1`.
  - T4 places the approval at up to `q + H`, with `q` up to `s + H − 1`. So the head can reach `s + 2H − 2` by then, and the approval's validators **could not recompute the subgroup**.
- **(a) Recommended:** `E` carries `m` and the ranked member ids (AC1).
  - `E` is validated at its own Tier-3 site, with head `q − 1 ≤ s + H − 2`, where `A` at `P` is computable. Its list is checked there element by element (AC3 rule 6).
  - The approval evidence then uses `E`'s list with no recomputation (AC4). On a switch replay, FR58 keeps the replaying node's head at `≤ s + H − 1`, so `E` is checkable there too.
  - Cost: `4m` bytes in `E` (316 B at `m = 79`, 396 B at 99); no RAM.
  - It is "event-time information before new state": the list is computed once, when it is computable, and carried in the block rather than stored.
- **(b) Rejected:** the approval must land by `s + H`, so that the subgroup is recomputable. That re-creates T4's rejected deadlock: when every position in `[q + 1, s + H]` has a due replay, no approval fits. The tail drops are the same blocks on both sides, so both sides would be stuck together.
- **(c) Rejected:** `A` at `q − 1` on each side (the deviation's own point). The two sides' windows differ by the blocks above `s`, so their subgroups can differ by even one member. Two disjoint majorities of 40 out of 79 are then possible, and the intersection is lost.

**D12 — A twin retry is an ordinary deviation for FR47 and DEC-184 (RATIFIED (a), Project Lead, 2026-11-21).**
- A retry `E_j` (`j ≥ 1`, a sibling of `E_0` at `q`) has a creator that is not the top at `q − 1`. By FR44 / FR47 it is a deviation: `first_voted_node` = the top (`E_0`'s creator), who is reset.
- Its approval's late list holds the ranks above `j` except `u` (DEC-184, 7.2 applies the resets).
- **(a) Recommended — no twin special case.**
  - Each skipped rank produced a fact block whose round failed. It used its turn, as a silent top does by not producing one.
  - The Project Lead asked for retries "exactly as for a normal deviation".
  - 6.7's late-list check applies unchanged.
- **(b) Rejected:** `late_count = 0` and no FR47 reset for twin retries. It needs a twin branch in the evidence check and in the vote step, and leaves ranks that already had their round at the top of the order after resolution.

## Tasks / Subtasks

- [x] **Task 1 — Baseline (AC10).**
  - Branch `story-6-13-twin-evidence` off `main` in chain-types, vote and blockchain. moonblokz-info already has it, with the AGENTS.md rule uncommitted.
  - Footprint at `6020852` / `ec4a673` / `f87caf7`, same path.
  - Full test counts per scheme.
- [x] **Task 2 — KB ratification PR first (AC9).**
  - In moonblokz-info: the AGENTS.md rule, the withdrawals, DEC rows (with reasoning and rejected alternatives), the PRD, operating model, architecture, algorithm, risk register and system constraints.
  - `epics.md`:
    - a 6.13 reconciliation note (this file wins);
    - notes for 7.2 (the credit set; DEC-184 decides itself), 8.3 (the fact-block builder, intake detection, the creator's order replay → fact block → ordinary content), 8.4 (`approval_step` for twin runs: hold replays until complete, T4 (a); the accumulator for a twin round), 8.5 (twin retries `E_j` and their grace anchor at `E`'s acceptance) and 10.1 (the disputed flag clears on an approval or by depth).
    - Remove nothing about 6.19: it was never added.
  - `deferred-work.md` rows.
- [x] **Task 3 — chain-types type 5 (AC1).**
- [x] **Task 4 — vote: twin reset and the credit-drop predicate input (AC6).**
- [x] **Task 5 — blockchain Tier 1, the type cache and the equivocator filter, placement (AC2).**
- [x] **Task 6 — blockchain Tier 3: I-43, the twin subgroup with `j`, generalized ranking and correction, the credit-drop predicate on every path (AC3, AC6).**
- [x] **Task 7 — Runs and evidence for twin runs (AC4).**
- [x] **Task 8 — Support side: emission arm, ring kind 1, intake membership (AC5).**
- [x] **Task 9 — Hold exception (AC7).**
- [x] **Task 10 — Tests and mutation run (AC8).** List every new or migrated test.
- [x] **Task 11 — Gates, footprint, KB flip (AC10, AC9).** Draft PRs against `main` in chain-types, vote, blockchain and info, **never stacked**, to merge together.

### Review Findings

Code review 2026-11-23 (three layers: Blind Hunter, Edge Case Hunter, Acceptance Auditor): 3 decision-needed, 14 patch, 1 defer, 9 dismissed.

- [x] [Review][Decision] **DN1 — The twin ring key collides across rounds with the same member list (blind + auditor).** **Resolved (a), Project Lead, 2026-11-23:** the round-opening fact block carries `j`, Tier 3 checks it against the opener's rank, and the ring is keyed `(c, s, j)`. This supersedes the earlier acceptance of the members-digest key. With `m = 1` the digest made every retry unsupportable after one lost support (a permanent stall on small networks). The members digest is equal for every round when `m = 1`, and often for tiny sets. A member that supported round 0 then refuses a retry round, so the retry cannot gather it. The KB also still says `(c, s, j)` everywhere. Options:
  - (a) carry `j` in the round-opening fact block (+4 B; Tier 3 checks it against the opener's rank) and key the ring `(c, s, j)`, as AC5 / the KB say;
  - (b) keep the members digest and accept the residual (a retry with the same subgroup cannot reuse a member's support);
  - (c) key on `(c, s, hash(E))` and drop the one-side-per-round guarantee.
- [x] [Review][Decision] **DN2 — The twin `A`-at-`P` correction is a second implementation beside `parent_set_correction` (auditor; AC3 "generalize, don't copy").** **Resolved (a), Project Lead, 2026-11-23:** keep both. The twin correction is the general form; the deviation's is its special case (every leaving block by one creator, no per-node array). The docs state the relation and the header walk is shared. Unifying would put a per-node `u16` array on the deviation paths, past `bls-min-sig`'s Core 1 reservation (a `MAX_NODES` re-fit, about 258 → 249). Options:
  - (a) keep it separate and document the deviation case as the special form (all leaving blocks by one creator, no per-node array);
  - (b) unify: the deviation paths would then carry the per-node `[u16; MAX_NODES]` array too, about +258 B on `bls-min-sig`'s evidence path, past its Core 1 reservation (58 210 of 58 368 B used).
- [x] [Review][Decision] **DN3 — DEC-216's vote sum at `k = 0` for a twin opener is a consensus change with no KB record (auditor).** **Resolved (a), Project Lead, 2026-11-23:** ratified as built. For a twin run `k = 0` is allowed and the formula is unchanged, `(r_eff − 1)·cv(E) + r_eff·vote_scale`; it is recorded as a DEC-216 amendment. With a small `r_eff` the approved side wins over a few blocks while the other side stays frozen inside the switch bound (T4). A round opened by the top has no node above it; the built value is `r_eff · (grown(av(opener)) + vote_scale) − cv(E)`. Options:
  - (a) ratify it as built and record it as an amendment of DEC-216;
  - (b) define another value for twin approvals.
- [x] [Review][Patch] **P1 — A deviation-form penalty-only fact block opens a run no approval can close (auditor + edge).** `judge_evidence` must treat it as an ordinary deviation (`twin` only when `m > 0`). [evidence.rs `judge_evidence`] **Fixed:** `judge_evidence` takes the twin path only for `m > 0`. Found while pinning it: the support side (`evaluate_support`, on- and off-chain intake) also treated every type-5 block as a round; it now routes a penalty-only one to the deviation arm. Test `a_penalty_only_fact_block_in_deviation_form_is_an_ordinary_deviation` (end to end, with a member's own support).
- [x] [Review][Patch] **P2 — A normal-form round opener by a non-top node passes Tier 3, but its approval can never pass (`top_creator ≠ u`: local fault forever) (edge).** Refuse it at Tier 3: a normal-form opener must be the top (`j = 0`). [fact.rs `judge_twin_fact`] **Fixed:** refused as `TwinFactKind`; pinned in `the_round_seed_is_bound_to_the_openers_rank`.
- [x] [Review][Patch] **P3 — The support arm cannot support a retry `E_j` (it requires the opener on the active chain), and off-chain intake still applies (iv-c) to it (auditor).** Use the deviation's rule (parent on the active chain, signature verified) and exempt twin openers from `off_chain_u_block_stops`. [fact.rs `evaluate_twin_support`; support.rs] **Fixed:** parent active with `parent + 1 = q`, signature verified; off-chain intake checks the carried subgroup. Tests `an_off_chain_round_takes_supports_from_its_members_only`, `an_unverified_opener_gets_no_support`.
- [x] [Review][Patch] **P4 — The twin round's stop counts unvalidated side approvals and keys on `(c, s)`, not `(c, s, P)` (auditor + edge).** Count active-chain approvals only (DEC-260's pattern), and match the proof parent too. [fact.rs `holds_twin_approval`] **Fixed:** active approvals only, matched on `(c, s, P)`. Test `only_an_active_approval_of_the_same_conflict_stops_the_round`.
- [x] [Review][Patch] **P5 — `undo_block` evaluates the credit predicate for every node, so it costs `MAX_NODES · H` walks and makes confirm reads `reads_hold` never made (blind + edge).** Ask only for nodes the block credited. [vote `undo_value_for`] **Fixed** (vote `007a22d`).
- [x] [Review][Patch] **P6 — The `u8` leaving counts saturate past 255 (`H > 256` builds) (blind + edge).** Use one exact `u16` per-node rest count (`count − leaving + returned`), at the same stack. [fact.rs `fact_subgroup_holds`] **Fixed:** one exact `u16` rest count, checked arithmetic. Test `a_node_that_entered_the_window_above_p_is_not_in_the_round`.
- [x] [Review][Patch] **P7 — The `CreditDrop` construction is repeated three times, with no fast path and inconsistent escalation (auditor + blind).** One helper per block index, an "any fact block in range" flag computed once, and `reentry_due |= is_ready()` everywhere. [step.rs, switch.rs, proposer.rs, fact.rs] **Fixed:** `fact::credit_drop`, the no-fact fast path in `CreditDrop::new`, `reentry_due |= is_ready()` in the switch undo.
- [x] [Review][Patch] **P8 — Add a `const` assert that `MAX_SUBGROUP == APPROVAL_MAX_SUBGROUP` (the member buffers) (blind).** **No change needed:** `MAX_SUBGROUP` is defined as `APPROVAL_MAX_SUBGROUP` (`approval.rs`), equal by construction.
- [x] [Review][Patch] **P9 — Tier 1 should require the proof's payload type in `1..=4` (blind).** [staged_validation.rs] **Fixed:** the proof type must be in `1..=4`. **Superseded (Story 8.6, DEC-483):** widened to `1..=5`, a fact block may prove a fact block.
- [x] [Review][Patch] **P10 — Stale or loose docs (blind + auditor):** **Fixed.**
  - `set_payload_type` "clamped";
  - the admission stamp doc;
  - `RING_KIND_SUPPORT`'s "1 is reserved";
  - `judge_twin_fact`'s rule-4 trust note;
  - `twin_held`'s "verdict";
  - why `required_support` and `c`'s key are read at the tip (literal-only, immutable keys).
- [x] [Review][Patch] **P11 — chain-types: pin the per-scheme sizes with `const` assertions, not only a test (auditor, AC1).** **Fixed** (chain-types `2aa68f4`, with the `j` field).
- [x] [Review][Patch] **P12 — AC8 test gaps (auditor + blind):** **Fixed:** 13 new tests (blockchain 578). Not added: both sides approved (FR21 only, covered by 6.12's FR21 tests), a switch across `E` restoring the vote (the undo inverse is pinned by `the_snapshot_restores_credits_banked_since_the_twin`), the FR3 pass's trusted zone, a population below `r_eff` (Tier 1 refuses an empty bitmap), and a bit `≥ m` (Tier 1). Rule 4a is judged on a scratch entry: a harness chain past `s + W` needs FR48 replays past the genesis.
  - I-43: rule 4a (`s + W ≤ q`), a round-opening block above `s + H − 1`, a valid penalty-only block accepted, many fact blocks in one window accepted, a wrong parent;
  - the run bound at `q + H` / `q + H + 1`;
  - evidence with a bit `≥ m`, a population below `r_eff`, and an aggregate over another `hash(E)`;
  - support: intake membership through `receive_support`, a retry's support;
  - end to end: a late twin, both sides approved (FR21), a junk approval's single attempt, a switch across `E` restoring the vote;
  - the FR3 pass's trusted zone;
  - AR16 extended to penalty-only and approval;
  - bit 7 surviving the other flag setters;
  - make "`c` is not in `A`" and the negative support tests discriminate;
  - drop the dead `y_idx`.
- [x] [Review][Patch] **P13 — Re-run the full mutation suite on the final code (auditor).** M11's anchor no longer applies after the confirm-read rewrite; M15 should walk `W`, not `2H`. **Done:** 39 mutants (25 updated + 14 for the patches), 38 killed, every source restored byte-exact with a fresh mtime. **Survivor M32** (the "returned" half of the `A`-at-`P` correction not added): it only matters once the window is full (head ≥ `W`), which in the harness needs FR48 replays past the genesis → deferred-work.
- [x] [Review][Patch] **P14 — KB consistency (auditor):** **Fixed** (info `3abe681`: DEC-283, DEC-284 and the listed rows).
  - the ring key everywhere (after DN1);
  - DEC-216 at `k = 0` (after DN3);
  - the DEC-162 text;
  - I-44 partial (the liveness skip is 7.2's);
  - the `A` row's twin correction;
  - DEC-281's refusal reason (`EvidencePlacement`);
  - AR-026 covering junk twin approvals.
- [x] [Review][Defer] **The proposer's accumulator for its own twin opener (`open_approval` / `ranked_subgroup`) computes the deviation subgroup, not the carried one (edge)** — deferred to 8.4, which owns the twin round's accumulator.

## What does not exist (do not assume it)

- **No type 5, no `TwinEvidenceView`, no ring kind 1, no twin seed.** Kind 1 is only a doc reservation in `NonConflictRing`.
- **No FR37 step (4)** (7.2). **No DEC-184 resets** (7.2): 6.7 only checks the late list.
- **No creator path, no fact-block builder, no `approval_step` for twin runs, no grace** (8.3 / 8.4 / 8.5). Tests build `E`, supports and approvals by hand (6.6 / 6.7 fixtures).
- **`rank_subgroup` hard-codes `"MBSEED"`. `parent_set_correction` assumes one run creator above `p`. `derive_block`'s `_ =>` arm assumes type 4.**
- **The payload-type cache has 2 bits.**
- **No conflict state and no approval state** (DEC-273). Keep it so.

## Dev Notes

### Code map (at `6020852` / `ec4a673` / `f87caf7`)

- **chain-types `block.rs`:** `PAYLOAD_TYPE_*`, `content_length`, `approval_frame`, `ApprovalView`, `BlockBuilder::approval_payload_mut`, `build_signed`, `BlockView::signing_preimage`; private `SIGNATURE_OFFSET` (58) and `SIGNING_PREIMAGE_SIZE` (90).
- **vote `lib.rs`:** `apply_block` (preflight, steps 1–3, FR47), `undo_block` / `undo_value_for` / `undo_growth_value`, `check_header`, the FR38 queries.
- **blockchain:**
  - `staged_validation.rs`: `tier1_gate`.
  - `api/step.rs`: `derive_block`, `commit_block`, `check_vote_target`.
  - `api/evidence.rs`: `judge_evidence_step` / `judge_evidence`, `evidence_members`, `verify_evidence_aggregate`, `run_rules`, `slot_rule`, `deviation_run_at`.
  - `api/proposer.rs`: `rank_subgroup`, `circulating_currency_at`, `vote_projection` / `vote_step`.
  - `api/support.rs`: `evaluate_support`, `receive_support`, `support_is_acceptable`, `on_chain_support_holds`, `in_subgroup_at`, `parent_set_correction`, `active_above`.
  - `approval.rs`: `subgroup_seed`, `node_value`, `subgroup_size`, `required_signers`, `in_subgroup`, `NonConflictRing`, `SupportDedupe`, `ActiveSetCounter`.
  - `api/mod.rs`: `APrime`, `ancestor_at`, `header_at`.
  - `api/switch.rs`: `twin_of`, `twin_held` (the `Twin::Yes` arm is AC7's site), `undo_committed_block`.
  - `blocks.rs`: flags, `set_payload_type`.
  - `snake_chain.rs`: `classify_tail_drop`.
  - `branch_value.rs`: `block_value` (type 5 is already ordinary).
- **Fixtures:** `api/tests/fixtures.rs`, `api/tests/twin.rs` (6.12), and the 6.6 / 6.7 support and evidence fixtures.

### Memory and binary size

- **RAM:** 0 B static.
- **Stack:**
  - no credit-set array (D6 (d): a RAM predicate over the equivocator filter);
  - the twin subgroup's ranked list (`[u32; 99]`, 396 B) at `E`'s Tier-3 site, as 6.7's evidence check has.
  - No nesting: reuse the existing frames.
- **Block bytes:** a round-opening `E` is 459–587 B; a penalty-only one is 143–191 B.

### Pitfalls

- **`A` at `P`, never at the head or at `q − 1`,** for the twin subgroup (D11 (c)).
- **`j` is derived, never read from the block.**
- **The twin evidence uses `E.members`, never a recomputation** (mutant).
- **Support only for a fact block whose parent is on the local chain.** That is the late-twin protection.
- **One credit-drop predicate helper on every path; stamp the equivocator filter at every stamp site, restart included; confirm a filter match by a read whenever ids may exceed 16 bits.**
- **A read failure is never evidence.**
- **Three schemes:** never hard-code `HEADER_SIZE` or signature sizes.
- **No stacked PRs.**

### Divergences found (report, do not resolve silently)

1. **The accepted T4 left `A` at `P` uncomputable for a late approval.** Closed by D11.
2. **The epics' Story 6.13 (twin vote, verdict, `0x0A`, the 6.19 split) is wholly superseded** by the proposal.
3. **FR71 / DEC-164 / DEC-202 / O-028 / the radio algorithm's `TwinVote` paragraph** are withdrawn (AC9).
4. **DEC-175's `W`-long credit drop** is not exactly computable by a window-anchored joiner. Resolved by D5 (e).
5. **System constraints §3.1's "exclusion markers"** were never built and are not needed.
6. **Only bit 7 of `BlockEntry.flags` was free.** It becomes the type cache's high bit.

### Out of scope

- The fact-block builder, intake detection and the creator order (**8.3**).
- `approval_step` and the accumulator for twin runs (**8.4**).
- Twin retries and their grace anchor (**8.5**).
- The liveness skip and DEC-184 (**7.2**).
- The disputed flag (**10.1**).
- FR64 (**11.2**).

### Project Structure Notes

- Commits: `feat(chain-types)`, `feat(vote)`, `feat(blockchain)`, `test(blockchain)`, `docs(info)`, with a `Story 6.13 (ACn).` trailer and `Co-Authored-By`.
- Branch `story-6-13-twin-evidence` in each repo.

### References

- `proposal-twin-resolution.md` (accepted 2026-11-21).
- `epics.md` 6.12 / 6.13 notes, 7.2, 8.3–8.5, 10.1.
- PRD FR12, FR21, FR22, FR27, FR28, FR29, FR37, FR44, FR47, FR48, FR58, FR70–FR72.
- Operating model §7.9, I-43, I-44.
- DEC rows listed under §0.1.
- Story files 6.4–6.7 and 6.12.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), dev-story 2026-11-22. Task 2 (the KB PR) ran in a forked agent in parallel with the code.

### Debug Log References

- Baseline (Task 1): blockchain 546 × 3 schemes, vote 60 × 3, chain-types 97 + 9 × 3.
  - The first footprint run picked up the chain-types edit midway (BLS flash +24 B, the `content_length` arm). It was re-measured with chain-types at `main`; the clean baseline equals the 6.12 `after_review` (schnorr flash 77 276 B).
- After the mutation run a full gate run failed `the_round_excludes_the_equivocator_from_a`, which passed alone. The cause: the mutation script restored with `shutil.copy2`, which brings back the backup's old mtime, so cargo kept the last mutant's build (M6, `c` kept in `A`).
  - The source was byte-exact. Every mutated file was touched, and all gates were re-run green.
  - The script now restores with a fresh mtime, and the mutation-run memory was updated.

### Implementation Plan

- chain-types: `PAYLOAD_TYPE_TWIN_FACT`, `TwinFactView`, `twin_fact_size`, `TWIN_FACT_PREFIX_SIZE`, one private preimage function, and `twin_fact_payload_mut` (one body with `approval_payload_mut`). The KB term is "twin fact block", so the story's `TwinEvidence*` names were aligned to it.
- vote: `apply_block` / `undo_block` take `credit_excluded: impl Fn(u32) -> bool`; the twin reset runs after step 3; `undo_block` takes the snapshot from a `Snapshots` set.
- blockchain: a new child module `api/fact.rs` holds:
  - the credit predicate;
  - `judge_twin_fact` (I-43) and its own-frame helpers;
  - the twin subgroup (`fact_subgroup_holds`: an exact counter correction to `A` at `P`, `twin_seed` with `j`);
  - the twin support arm and round key;
  - the hold exception.
- Generalized, not copied:
  - `rank_subgroup` → `rank_members(member, seed, …)`;
  - run detection via `opens_run`;
  - `judge_evidence_step` dispatches type 5;
  - `judge_evidence` reads a twin run's carried members.

### Completion Notes List

- **AC1:** chain-types type 5. 7 new tests (layout golden, both kinds, framing refusals, proof preimage, the per-scheme sizes 159 / 143 / 191 B and the 475–587 B rounds, and the builder).
- **AC2:**
  - Tier 1: the proof names another type and a sequence `1 ≤ s <` the block's own; members distinct.
  - The 3-bit type cache (bit 7 high).
  - The `u16` equivocator in the padding: `BlockEntry` stays 80 B.
  - Stamped through one `set_payload(&view)` at admission, restart and genesis.
  - `slot_rule` clean; `run_rules` refuses type 5 inside a run (`EvidencePlacement`, the existing placement reason); a round-opening block opens a run (`opens_run`); `deviation_run_at` recognizes it with one read.
  - `classify_tail_drop` needed no change: a type-5 entry has no seed source and no UTXO bit.
- **AC3:** `judge_twin_fact`, rules 1–7, with five new `ValidationReason`s (`TwinFactProof`, `TwinFactWindow`, `TwinFactKind`, `TwinFactSubgroup`, `TwinFactSnapshot`).
  - The `A`-at-`P` correction is exact: `n ∈ A(P) ⟺ returned(n) ∨ count(n) > leaving(n)`, with `u8` leaving counts and `bool` returns, in its own frame. The FR3 pass builds the counter over `P`'s window.
  - The FR3 pass applies the trusted / exact split per rule.
- **AC4:** `judge_evidence` takes a twin run's subgroup from the opener's members.
  - **Found while writing the tests:** DEC-216's vote sum refused `k = 0` (a top proposer), which is the normal case for a twin opener (`E_0` is the top's).
  - `deviation_sum` takes `top_allowed`, and the late-list expectation saturates at `k = 0`. The 6.6 builder passes `false`.
- **AC5:**
  - The twin arm of `evaluate_support` requires an active, verified opener, a local member, grace admission for a retry, and no held approval for `(c, s)`.
  - **Deviation from AC5's text:** the ring key is the round key, the first 4 bytes of the digest of the carried members, not `j`. At support time the engine stands after the opener, so `j` at `q − 1` is not at hand. The members digest identifies a round identically on both sides.
  - `NonConflictRing::holds` matches all four fields.
  - Intake checks a twin round's support against the carried members and the creator; the deviation's (iii) / (iv-c) do not apply.
- **AC6:** `fact::credit_excluded`, a RAM walk of `[b − H, b − 1]`, on every path (commit, undo, rewinds, the FR3 pass through the same step). The reset and the snapshot inverse are in the vote crate.
- **AC7:** `approved_against` in `twin_held`'s `Twin::Yes` arm.
- **D6 (d), the confirm read (Project Lead, 2026-11-23: nothing may rely on `MAX_NODES ≤ 65 536`).**
  - The first cut asserted that bound. It is removed.
  - `BlockEntry::equivocator_filter` holds the low 16 bits. Where ids can exceed them, `fact::CreditDrop` confirms a match by one read of the fact block (`fact_creator`, its own frame, compiled out on every current profile).
  - The engine's apply is atomic only with a stable predicate, so `CreditDrop::reads_hold` performs every confirm read the block's credits need before the engine runs; a failure there is a clean local fault.
  - A read failing only inside the engine raises `faulted()`, which the commit, the switch undo and the rewind escalate like a failed restore (`reentry_due`, DEC-205).
  - `fact_unique` and the twin round's stop compare the full creator from the block they already read.
  - O-046 decided. The ring key (members digest, not `j`) was accepted.
- **Tests:** 21 new in `api/tests/fact.rs` (the 21st: the wide-build confirm read, a 16-bit collision refused by the read, and a failed read's fault and pre-check):
  - cache; Tier 1; acceptance with support and reset; every I-43 rule; uniqueness both direct and end to end;
  - run creator and placement; slot; ring rounds; no support for the other twin's side;
  - credit drop and its `H` range; the snapshot and its undo;
  - round seed bound to `j` (a six-node world); `A` without `c` when `c` created in `P`'s window;
  - unapproved hold, approved switch, junk approval deleted; restart re-stamp; AR16 replay.
  - Vote: 4 new. chain-types: 7 new. No existing assertion changed; no 6.12 hold test changed.
- **Mutation run:** 25 mutants, all killed (24 on the blockchain suite, M23 "no twin reset" on the vote suite; M24 / M25 the wide-build confirm read and its fault).
  - The first pass left M3 (uniqueness only through the Tier-3 path), M6 (`c` in `A`) and M23 alive. They were closed by the end-to-end uniqueness test, the six-node `A`-without-`c` test and the vote crate's reset test.
  - Every mutated source was restored byte-exact, and the mtime trap above was fixed.
- **Gates:**
  - blockchain 567 / 567 for schnorr, `bls-min-sig`, `bls-min-pk`;
  - vote 64 × 3; chain-types 104 + 9 × 3; mempool 33 × 3; configuration 70 + 1 and config-encoder 25 × 3; storage `run_tests.sh` passed;
  - clippy `-D warnings` and `cargo fmt --check` clean everywhere;
  - Miri `init_`: blockchain 6/6, vote 2/2, mempool 2/2.
- **Footprint** (`story-6-13-review.footprint.json`, same path):
  - static RAM equal under every scheme (margins 4 373 / 101 / 21 B);
  - flash +7 180 / +7 176 / +6 984 B (the confirm-read form; about 200 B below the first cut, stacks equal);
  - `receive_block` +256 / +184 / +400 B;
  - `initialize_from_storage` +16 / +24 / +24 B (the `bls-min-sig` peak: 46 568 B, 1.25× = 58 210 ≤ 58 368);
  - `process_genesis` 0 / 0 / −8; `receive_support` −112 / −96 / −136.
  - No peak passes its Core 1 reservation.
- **KB (petersallai/moonblokz-info#89):**
  - DEC-276..282; DEC-164 and DEC-202 withdrawn; amendments; PRD, operating model, architecture, algorithm, risk register, system constraints, glossary, ADR-015, radio algorithm; the AGENTS.md decision-rationale rule.
  - Second commit: the built flip and O-046.
- **The fork's flags, left for the Project Lead:**
  - system constraints' exclusion-marker budget is kept as DEC-184-only (7.2), not removed;
  - KB-wide rename to "twin fact block";
  - historical PRD provenance bullets kept;
  - a pre-existing duplicate section in `deferred-work.md`;
  - DEC-216 / AR-026 not re-checked against fact blocks.
- **PRs** (draft, against `main`, merge together, none stacked): petersallai/moonblokz-chain-types#11, petersallai/moonblokz-vote#11, petersallai/moonblokz-blockchain#43, petersallai/moonblokz-info#89.

- **Code review (2026-11-23):** DN1–DN3 resolved (a) by the Project Lead; P1–P14 applied (see Review Findings).
  - The AC5 deviation above (the members-digest ring key) is superseded by DN1: the opener carries `j`, and the ring is keyed `(c, s, j)` as AC5 says (DEC-283).
  - O-046 / D6 (d): the confirm read is built (`CreditDrop`, `reads_hold`, fault → re-entry).
  - Gates: blockchain 578 × 3 schemes; vote 65 × 3; chain-types 104 + 9 × 3; mempool 33 × 3; configuration 70 + 1 × 3; clippy `-D warnings` and fmt clean; Miri `init_` 6/6, 2/2, 2/2.
  - Footprint `after_review`: static RAM equal; flash +516 / +524 / +744 B over the pre-review build; `receive_block` +32 B; `core1_ok` everywhere.
  - Mutation: 38 / 39 killed; M32 deferred.

### File List

- moonblokz-chain-types: `src/block.rs`, `src/lib.rs`
- moonblokz-vote: `src/lib.rs`
- moonblokz-blockchain:
  - `src/api/fact.rs` (new), `src/api/mod.rs`, `src/api/evidence.rs`, `src/api/step.rs`, `src/api/switch.rs`, `src/api/support.rs`, `src/api/proposer.rs`, `src/api/admission.rs`, `src/api/restart.rs`, `src/api/genesis.rs`
  - `src/approval.rs`, `src/blocks.rs`, `src/staged_validation.rs`
  - `src/api/tests/fact.rs` (new), `src/api/tests/mod.rs`
- moonblokz-info:
  - `AGENTS.md`, `moonblokz-decision-register.md`, `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-blockchain-architecture.md`
  - `moonblokz-blockchain-algorythm.md`, `moonblokz-blockchain-algorithm-summary.md`, `moonblokz-blockchain-implementation.md`, `blockchain-adrs/ADR-015-approval-subgroup-selection.md`
  - `moonblokz-algorithmic-risk-register.md`, `moonblokz-glossary.md`, `moonblokz-radio-algorythm.md`, `moonblokz-system-constraints.md`
- _bmad-output: `planning-artifacts/epics.md`, `implementation-artifacts/deferred-work.md`, `implementation-artifacts/sprint-status.yaml`, `implementation-artifacts/proposal-twin-resolution.md`, this story file
- workspace root: `story-6-13-review.footprint.json`

## Change Log

- 2026-11-23 — Project Lead: nothing may rely on `MAX_NODES ≤ 65 536`. DEC-280's confirm read is built (`CreditDrop`: reads before the engine, a fault inside it escalated as DEC-205), and the assert is removed. The ring key was accepted. 567 / 567; 25 / 25 mutants; footprint re-measured; KB and PRs updated (O-046 decided).
- 2026-11-23 — code review.
  - DN1–DN3 → (a); P1–P14 applied.
  - chain-types `2aa68f4`; vote `007a22d`; blockchain `8b7977e`, `06d9a15`; info `3abe681` (DEC-283, DEC-284).
  - Status → done.
- 2026-11-22 — dev-story.
  - Built: chain-types type 5; vote twin reset and credit drop; blockchain Tier 1, cache, placement, I-43, the twin-run approval, the support arm, the credit drop on every path, the hold exception.
  - 20 + 4 + 7 new tests; 23 / 23 mutants killed; gates and footprint green.
  - KB ratified and flipped (info#89).
  - Draft PRs chain-types#11, vote#11, blockchain#43.
  - Status → review.
  - Deviations for the Project Lead: the D6 (d) wide-build assert (O-046) and the ring's round key.
- 2026-11-22 — D8 RATIFIED (a). All decisions are settled; ready for dev-story (the KB ratification PR first).
- 2026-11-22 — D6 RATIFIED (d). Decisive: (g2)'s `K` would have to scale with `H` (large `W` ⇒ large `H`), so it would need a chain parameter, a `BuildLimits` check and stack growing with `K`; (d) has no `K`.
- 2026-11-22 — D6: the Project Lead suggested a fixed size as a chain parameter. Recorded as (g1), a validity cap, rejected because it remains a liveness lever: fill the cap with late twins, then split. Also recorded as (g2), a penalty-only bound with a protocol constant `K = 8`, acceptable. (d) is still recommended.
- 2026-11-22 — D6 (c) withdrawn: node ids are `u32` and need not fit 2 bytes (Project Lead). Re-recommended as (d): a 16-bit filter in the padding, confirmed by a read compiled in only when `MAX_NODES > 65 536`. Options (e) and (f) were added and rejected.
- 2026-11-21 — D11 (a) and D12 (a) RATIFIED. D6 explained at the Project Lead's request; on working it through, the recommendation moves from (a), a stack set with a cap of 8 per window, to (c), `c` cached in `BlockEntry`'s padding. The cap's liveness cost: a ninth quick twin could miss its round deadline and leave a permanent split. AC2, AC3, AC6 and AC8 are aligned.
- 2026-11-21 — Rewritten to the accepted `proposal-twin-resolution.md`. Status `ready-for-dev`, with D6, D8, D11 (new: the round-opening fact block carries its ranked subgroup; closes T4's `A`-at-`P` gap) and D12 (new: twin retries are ordinary deviations) proposed. Earlier entries are kept below as the record of the rejected designs.
- 2026-11-21 — `proposal-twin-resolution.md` ACCEPTED by the Project Lead (T1 (b), T4 (a) + (b) + (c), T9: no 6.19, producer in 8.3 / 8.4 / 8.5).
- 2026-11-20 — Story put ON HOLD. The Project Lead proposed resolving a twin through an approval round with grace retries. Written up in `proposal-twin-resolution.md`. The sibling form was withdrawn after the Project Lead's late-twin objection.
- 2026-11-20 — D10 added (proof-only timing). Superseded by the proposal.
- 2026-11-20 — D5 RATIFIED (e), with the `A` exclusion dropped as well. The FR72 penalty is the reset plus an `H`-long credit drop; it amends DEC-165 / DEC-175 / DEC-185.
  - Rejected: (a) creation and `A` exclusion at `W`: trusted below `a + W` in the FR3 pass;
  - (b) DEC-175's `W` credit drop: a joiner's vote diverges;
  - (c) / (d) every exclusion at `H`: a creation ban adds nothing over the reset except in zero-ties.
- 2026-11-20 — D1 ratified (a): consumer / producer split.
- 2026-11-20 — Created by create-story. D1–D9 proposed; twin-vote / verdict design (superseded).
