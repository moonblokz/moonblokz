# Proposal: twin resolution through the deviation machinery

Status: **accepted** (Project Lead, 2026-11-21): T1 (b), T2, T3, T4 (a) + (b) + (c), T5–T9, with the corrected T4 residuals. The withdrawn sibling form (T1 (a)) stays recorded below as a rejected alternative. Story 6.13 rewritten to this design (2026-11-21); while writing it, a gap in T4 (c) was found and is closed by 6.13 D11 (the round-opening fact block carries its ranked subgroup, because `A` at `P` is not recomputable at an approval placed up to `q + H`). The KB changes below go into 6.13's ratification PR.

## Why

Working through Story 6.13 against the current FR70–FR72 (DEC-162..165, DEC-202) showed five problems:

1. **The timing of the verdict.**
   - The twin evidence block carries an optional verdict, and I-43 allows one block per `(c, s)` in the window. A proof-only block emitted early therefore closes the branch's verdict for good. `c` or an accomplice can do that deliberately to keep the network split.
   - A wait rule (proof only not before `s + H`, the proposed 6.13 D10) closes that hole, but delays the penalty and leaves the creator a wait/no-wait choice.
2. **The subgroup must be bound to the conflict.** Two twins, two branches, two evidence blocks: if the vote were tied to an evidence block's position or creator, the two branches would sample different subgroups, lose the quorum intersection, and both could be "approved".
3. **One round, then a permanent split.** Without a quorum the hold stays and each side keeps its first twin. Once the sides pass `s + H`, the twin leaves the FR58 switch bound. The FR40 `disputed` flag clears, and both sides report `final` confirmations of **conflicting** histories, a lasting partition with finalized double spends, until a restart or a DEC-205 re-entry.
4. **New machinery.** It needs a radio message `0x0A TwinVote` (six radio-lib allow-lists), a vote intake, a twin dedupe key, and a verdict format and check. It also needs a second accumulator: about 3.7 / 2.9 / 5.3 KB, which does not fit the BLS margins of 101 / 21 B.
5. **Continuing the chain during the conflict.** Every block added on either side is a block that may roll back, and every confirmation in it is disputed.

**The Project Lead's direction (2026-11-20):**
- honest creators record the fact of the twin in a block;
- that block starts an approval round supported by the existing support messages;
- its creator, like a deviation proposer, carries the mandatory replays and places the approval;
- the chain does not grow on the twins meanwhile;
- if no approval comes, the next creator makes a deviation, admitted by the grace schedule with increasing weight, exactly as for a normal deviation, until one is approved.

## The mechanism (T1 (b): a fact block on top of the node's own branch)

**Revised 2026-11-20 (Project Lead).** The earlier recommendation, a deviation `d` at `s` as a sibling of both twins, is withdrawn.
- `d`'s parent `P` lies on every node's active chain, so every subgroup member may support `d` (FR12 trigger), whichever twin it stands on.
- Once approved, DEC-216's approval value beats any normal branch within `H`.
- A **late** twin would therefore let `c` roll the network back: `c` publishes `y` once `x` has grown `k` blocks. Detection, `d` and approval then drop all `k` blocks of `x`'s branch. One late signature erases up to `H` honest blocks.

**The governing property of the chosen form.** A subgroup member supports only a proposal whose parent lies on **its own** active chain (FR12, unchanged). An approval therefore forms only on a branch that a majority of the subgroup has already adopted. Resolution never takes a node off a branch the majority stands on.

```
        P (s − 1)
       / \
      x   y          c's twins; each node holds the one it adopted first (6.12 hold)
      |   |
     ...  ...        k / k' blocks made before detection (valid; small when both twins spread at once)
      |   |
      E   E'         fact blocks (payload_type 5): the next block each side's creator makes after detection
      |   |
    (run) (run)      E's creator only: due replays (FR27 / FR29), the freeze
      |   |
      A   A'         approval evidence (type 4) for E / E', placed by E's / E''s creator
```

1. **Detection.** A node holds both twins, or admits a type-5 block that proves the other twin.
2. **The fact block `E`.** The creator entitled at the head of a branch that carries a twin makes the type-5 block as its next block, after any due replay: the proof of the other twin.
   - It penalizes `c`: the reset with the snapshot, and the `H`-long credit drop (6.13 D5 (e), ratified).
   - It **opens a run**, as a deviation block does: only `E`'s creator extends the branch until the approval (the freeze).
3. **The approval round** is FR12 / FR26 / FR27, with `E` in the role of the deviation block:
   - but the subgroup is **conflict-bound and shared by both sides per round** (T4 (c)): it comes from `(c, s, P, j)`, and a member supports one side per round;
   - `Support` `0x09`, the ring (`kind = 1`), the dedupe;
   - one accumulator, `E`'s creator's own;
   - FR29 replays, and the type-4 approval evidence `A` placed by `E`'s creator.
   - Supporters support `E` only if its parent is on their active chain, so a late twin's side never gathers support.
4. **Fork choice.**
   - A candidate whose segment carries an approved fact block for `(c, s, P)` is exempt from the 6.12 hold (T7).
   - If only one side is approved, the other switches.
   - If both are approved, FR21 value decides, deterministically on every node.
5. **Failure.** No approval for `E` means the grace schedule (DEC-203) admits the next rank, which makes a **deviation on the fact block**: a type-5 block `E₂` at `E`'s position, a sibling of `E` with a new proposer and so a new subgroup, and its own run and approval. This repeats with increasing weight, exactly as for a normal deviation.
6. **The FR58 budget** (T4). A twin run emits nothing until its package is complete, and a round opens only at `q ≤ s + H − 1`, so a side without an approval keeps its head at `≤ s + H − 1` and can always switch. The shared per-round subgroup makes two approvals in one round impossible.

## What this reuses, and what disappears

| Piece | Current FR71 | This proposal |
|---|---|---|
| Vote message | new radio `0x0A TwinVote` (DEC-202) | existing `Support` `0x09`: **radio-lib untouched** |
| Vote intake, dedupe, ring | new `receive_twin_vote`, a second dedupe body, ring `kind = 1` | existing `receive_support`, `SupportDedupe`; ring `kind = 1` keyed `(c, s, j)` |
| Subgroup | conflict-bound twin seed, `A` without `c`, one round | the same twin seed plus the round index `j`, shared by both sides (T4 (c)) |
| Accumulator | a second one, or time-sharing (RAM) | the proposer's own (`E`'s creator) |
| Decision record | a verdict section in type 5, its own check | type-4 approval evidence for `E`; the 6.7 check, generalized from "deviation" to "deviation or fact block" |
| Hold exception | verdict lifts the hold | an approved fact block lifts the hold |
| Retry | none (one round) | DEC-203 grace: a deviation on the fact block |
| Late twin | resolved by a vote | harmless: the majority branch is approved, nothing rolls back |
| Partition after `s + H` | possible, with `final` double spends | only the T4 residuals: a cross-round race, a network partition, or late detection on both sides (AR-016) |

## Decisions

**§0.1 (DEC-139) checks:**
- **Ratified principles touched:**
  - DEC-163 (no freeze; the run is a branch-local freeze);
  - DEC-164 and DEC-202 (withdrawn);
  - DEC-203 (grace retries);
  - DEC-216 / FR28 (approval value);
  - DEC-258 (run bounds; T4 re-anchors them at `s` for a twin round);
  - DEC-273 (no conflict state; kept);
  - DEC-019, DEC-157.
- **Incremental mechanisms kept:** the support, accumulation, evidence, run and branch-value machinery.
- **Event-time information before new state:**
  - the hold exception reads the candidate's own segment;
  - the fact block carries its proof;
  - no conflict record.
- **New static RAM:** 0 B.

**T1 — Where the fact block goes. RECOMMENDED (b), on top of the node's own branch.** Project Lead, 2026-11-20: the sibling form lets a late twin roll the chain back; withdrawn.

**T2 — The fact block opens a run, as a deviation does (recommended).**
- `E`'s creator owns the branch until its approval evidence.
- `run_rules` (6.7) and `approval_step` (6.6) generalize from "the deviation block `d`" to "the run-opening block": a deviation, or a type-5 block.
- `E`'s FR21 value is its ordinary `consumed_votes`. The approval's value follows DEC-216.

**T3 — Who makes `E`, and when (recommended).**
- The creator entitled at the head, as its next block after any due replay (FR45 order: replay, then the fact block, then ordinary content).
- Validity does not depend on who detected what: any type-5 block with a valid proof at the head is valid.
- Building it is Story 8.3's (the creator path).

**T4 — The FR58 budget (analysed 2026-11-20; recommended (a) + (b) + (c)).**

*Facts used.*
- **FR58:** a node switches to a candidate only if the divergence point `D` satisfies `D ≥ S_head − H + 1`, measured against **its own** head. For twins `D = s`, so a side can still switch while its head is `h ≤ s + H − 1`. The winner's height does not enter.
- **FR48 / DEC-265:** a block at position `t` must first replay the obligation of the block it drops (`t − W`). A slot position `t ≡ H − 1 (mod H)` never has a due replay. Among any `H` consecutive positions, at least one has no due replay.
- **DEC-258:** a run's evidence lands by `p + H` (`p` the run-opening position). That holds whenever it can go to a non-obligated position after the package completes, because `p + 1 … p + H` contains a slot.
- Defaults: `W = 500`, `H = 50`.

*Where the earlier sketch failed.*
- A deviation run emits due replays while it waits for supports (FR29), so a side's head grows during the wait.
- A losing side could therefore pass `s + H − 1` before the winner's approval arrives, and then it can never switch.
- Anchoring the run bounds at `s` instead creates a deadlock whenever every position in `[q + 1, s + H − 1]` is obligated. No replay fits under the cap, and no approval fits at an obligated position.

*The rules.*

- **(a) A twin run emits nothing until its package is complete.**
  - The holder of `E` holds every replay until it has `r_eff` supports. Then it emits the due replays (FR29 pacing) and the approval at the first non-obligated position.
  - That position is `≤ q + H` by the slot guarantee. DEC-258's bound stays anchored at `q`, unchanged.
  - Holding is not skipping: no block is made, so DEC-204's "a skipped due replay is evidence" does not arise. While nothing is added, the tail does not move and nothing comes due.
  - **Effect:** a side that has not completed keeps its head at its fact block `q'` for as long as its round lasts. Retries are siblings at `q'`, so they add no height either.
- **(b) A fact block opens a round only at `q ≤ s + H − 1`.**
  - That is the Project Lead's original "within `H − 1` blocks".
  - A type-5 block above that position is a **penalty-only** block: it carries the reset and the credit drop, but opens no run and starts no round.
  - The two kinds are told apart by position alone, so the check is deterministic.
  - With (a), every side whose round has not completed has `h ≤ q' ≤ s + H − 1`, and **can always switch to an approved side**.
  - A late twin (`q > s + H − 1` on the majority side) needs no round. Nobody stands on the other twin.
- **(c) One subgroup per round, shared by both sides, so at most one side is approved per round.**
  - Each side runs its own round, with its own fact block, position and proposer. If the subgroup came from the proposer (the deviation seed), two disjoint majorities could approve both sides.
  - If both sides approve, each emits its approval and may pass `s + H − 1` (A ≤ q + H). Then neither can switch to the other: a permanent split.
  - The round's subgroup is therefore bound to the **conflict and the round index**: `seed = H("twin" ‖ s ‖ circulating_currency(P) ‖ c ‖ j)`, DEC-192's twin seed plus `j`. Here:
    - `A` is taken at `P` without `c`;
    - `r_eff` and `m` follow FR12;
    - `j` is the proposer's rank in the FR38 order at the round's parent, so 0 for the entitled creator's `E` and `j` for the `j`-th grace retry. It is derived, not carried, so it cannot be ground.
  - A member supports **at most one side per `(c, s, j)`**: the side it stands on, kept in the non-conflict ring as `kind = 1`, keyed `(c, s, j)`.
  - With `r_eff` a strict majority of `m`, two sides cannot both reach it in one round (quorum intersection, as DEC-172 intends).
  - The support message and the signed content stay `Support` / `"MBSUP" ‖ proposer ‖ q ‖ hash(E)`. Only the subgroup the supporter checks and the ring key change. The approval check (6.7) computes the subgroup from the twin seed when the run-opening block is type 5.

*Worked example* (`W = 500`, `H = 50`; twin at `s = 1 000`, so the switch limit is `h ≤ 1 049`):
- Side X detects at once: `E` at 1 001 (`j = 0`).
- Side Y has made one more block: `E'` at 1 002 (`j = 0`).
- Both hold. X's heads stay at 1 001, Y's at 1 002.
- Round 0's shared subgroup (`m = 79`, `r_eff = 40`) has 46 members on X, 28 on Y and 5 silent. X completes; Y cannot (28 < 40).
- X emits: the drop of 1 002 (block 502) is obligated, so a replay at 1 002, then `A` at 1 003. That is far below `q + H = 1 051`.
- Y admits `A` with its head at 1 002 ≤ 1 049, so the switch is allowed. Y switches to X; `y`, `E'` and Y's one extra block roll back.
- With a split of 37 / 37 / 5 silent, neither side completes. At the next grace expiry the rank-1 creators make `E₂` at 1 001 / 1 002 with `j = 1`, which gives a new shared subgroup, and so on.
  - The height stays at 1 001 / 1 002. The wait is time, not height.
  - Only absent members can keep a round open: with every member voting, `m` odd, one side always has `≥ r_eff`.

*Residuals (record under AR-016).*
1. **A cross-round race.** Side Y approves in round `j + 1` before side X's round-`j` approval has reached it. That needs a propagation delay longer than a grace step (`grace_period_step_ms`, 15 min). If both then pass `s + H − 1`, the split is permanent.
2. **A network partition** (corrected after the Project Lead's query, 2026-11-20). Each round draws a new subgroup from the whole of `A`, but a half collects supports only from its own members. Its chance per round is `P(Bin(m, f) ≥ r_eff)`, where `f` is its share of `A`. Exact, `m = 79`, `r_eff = 40`, one round per grace step of 15 min:

   | Share `f` | Per round | Expected rounds | ≈ time |
   |---:|---:|---:|---:|
   | 0.30 | 0.0001 | 10 169 | 106 days |
   | 0.40 | 0.036 | 28 | 7 h |
   | 0.45 | 0.19 | 5.4 | 1.3 h |
   | 0.50 | 0.50 | 2 | 30 min |
   | 0.55 | 0.81 | 1.2 | ≤ 1 round |
   | 0.60 | 0.96 | 1.0 | 1 round |

   - **The majority half resolves within a round or two** and carries on.
   - **The minority half stays frozen,** which is desirable: no conflicting `final` confirmations. When the partition heals, its head is still `≤ s + H − 1`, so it switches to the majority.
   - **The residual is a minority's lucky approval in a long partition** (a 40 % half in about 7 h, a 30 % half practically never). After it, both halves pass `s + H − 1`, and the healed network stays split.
   - This is exactly the risk a normal deviation in a partition already carries, since its retries also draw new subgroups (FR58's minority clause, AR-016). Twins add no new class.
3. **Late detection on both sides.** Both sides extend past `s + H − 1` before either detects. Each then makes a penalty-only block, and the split stays. This needs both twins to stay unseen by the other side for `H` blocks (about `H` normal block times).

*Rejected.*
- **Anchoring the run bounds at `s`:** a deadlock when obligations fill `[q + 1, s + H − 1]`.
- **A twin exception to FR48 replays:** DEC-204 makes a skipped replay exact evidence, and an exception reopens AR-018.
- **Raising the switch bound for twins:** it needs `2H` of retention (FR58's `W + 2H` storage check).

**T5 — The type-5 payload.**
- `header(y) ‖ H(y.payload) ‖ snapshot u32`: the other twin's proof, and `c`'s pre-reset vote for the FR23 inverse (6.13 D5 (e) and AC4).
  - 159 / 143 / 191 B with Schnorr / `bls-min-sig` / `bls-min-pk`.
  - No verdict section.
- The own twin `x` is on the branch, read with `ancestor_at`.
- **Tier 3:** `x` has creator `c`, sequence `s` and parent `P`. `y`'s header has the same three and differs (6.13 D3). `y`'s signature is valid under `c`'s key at `P`. `s ≥ S_tail`. One type-5 block per `(c, s)` in the window, counting **a run's retry siblings as alternatives, not as duplicates**.
- A deviation on the fact block (`E₂`) has the same payload.

**T6 — Approval evidence for a fact block.**
- The 6.7 check is generalized: `deviation_sequence` names the run-opening block's position.
- The signed support content stays `"MBSUP" ‖ proposer ‖ p ‖ hash`, with the proposer being `E`'s creator.
- The subgroup, the ranks the bitmap marks, is the T4 (c) twin subgroup for `(c, s, P, j)` when the run-opening block is type 5. Otherwise it is the deviation's.

**T7 — The hold exception.**
- 6.12's `twin_held` `Twin::Yes` arm does not hold when the candidate's segment carries a type-4 approval evidence whose run-opening block is a type-5 block proving `(c, s, P)` in favour of the candidate's twin.
- It is a RAM walk with the type cache, plus reads of type-4 and type-5 entries only.
- It reads the claim, which is verified on the switch replay (the DEC-259 pattern, 6.13 D7).

**T8 — Grace retries.**
- Without an approval, grace expiries (DEC-203) admit further ranks to make a deviation on `E` (a sibling type-5 block at `E`'s position).
- Overlapping rounds are settled by branch value (DEC-183).
- The anchor for the expiries is `E`'s local acceptance time.
- Built by Story 8.5.

**T9 — Story split.**
- **6.13 (consumer):**
  - type 5 (T5);
  - the run generalization at validation (T2, T6: `run_rules`, the evidence check);
  - the hold exception (T7);
  - the twin subgroup with its round index, and ring `kind = 1` on the support side (T4 (c));
  - the penalty-only versus round-opening split by position (T4 (b));
  - the `H` credit drop and the reset (D5 (e));
  - tests with test-built `E`, runs and approvals (the 6.6 / 6.7 fixture pattern).
- **Producer:**
  - the fact block and its run's emission go to 8.3 / 8.4 (`approval_step` generalized, with the hold-until-complete rule of T4 (a));
  - the retries and grace anchor go to 8.5;
  - intake detection goes to 8.3, its first consumer (the creator decides to make `E`). That supersedes DEC-274's "6.13".
- **No 6.19.** Radio-lib is untouched.

## Knowledge-base changes (on ratification)

- **Withdraw:** DEC-164 (twin vote, verdict) and DEC-202 (`0x0A`). Mark O-028 superseded, and revert the radio algorithm's "specified, not yet implemented `TwinVote`" paragraph.
- **Amend:**
  - DEC-163 (the run as a branch-local freeze);
  - DEC-258 (a twin run emits nothing before its package is complete, T4 (a));
  - DEC-192 (the twin seed gains the round index `j`, T4 (c));
  - DEC-219 (ring `kind = 1` keyed `(c, s, j)`);
  - DEC-203 (retry anchor);
  - DEC-274 (detection owner → 8.3);
  - DEC-165 / DEC-175 / DEC-185 (6.13 D5 (e)).
- **PRD:**
  - FR70: detection; the hold and its approval exception;
  - FR71: rewritten as the fact block, run and approval;
  - FR72: per D5 (e);
  - FR27 / FR29 (a run opened by a fact block);
  - FR44 / FR47 (retries);
  - FR index; provenance.
- **Operating model:** §7.9 rewritten; I-43 rewritten (T5); I-44 per D5 (e).
- **Architecture:** the twin paragraph; §6.2 (bit 7 as the type cache's high bit); `approval.rs` doc (ring kind 1 no longer reserved).
- **Risk register:** AR-002 (late twins are harmless; the equivocation stall costs about one round, as AR-021); AR-016 (the T4 residual).
- **New register numbers from DEC-276.**

## Open points for the Project Lead

1. T1 (b) is recommended after the late-twin objection. Confirm.
2. **T4, the FR58 budget** (analysed): (a) a twin run emits nothing until its package is complete; (b) a fact block opens a round only at `q ≤ s + H − 1`, and is penalty-only above it; (c) one subgroup per round, bound to `(c, s, P, j)` and shared by both sides. Three residuals go under AR-016.
3. T9: no 6.19, with the producer in 8.3 / 8.4 / 8.5?
