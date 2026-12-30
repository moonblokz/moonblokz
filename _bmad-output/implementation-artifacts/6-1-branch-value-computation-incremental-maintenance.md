# Story 6.1: Branch-Value Computation & Incremental Maintenance (FR21, FR19, FR9 Tier 2)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **Read "Decisions" and "What does not exist" before starting.** All decisions D1–D9 are **ratified** (Project Lead, 2026-10-19/20); the ACs are written to them. The ACs reconcile `epics.md` Story 6.1 (`:1118-1161`, including its 2026-10-09 reconciliation notes and the 2026-10-12 side-block Tier 2 AC) against the PRD and the source; where they differ, this file wins.
>
> **Baseline:** `moonblokz-blockchain` `main` = `a66a9c9` (after the Story 6.0 merges #25/#26/#27): `cargo test --lib` **295 passed**, clippy 0 warnings (measured 2026-10-19).

## Story

As a blockchain-module developer,
I want every Connected / Active branch to carry its FR21 branch value relative to the active-chain tail — seeded when the node enters Ready, kept current on every head extension and tail advance, and established for side branches when their blocks pass Tier 2 and become Connected,
so that the module has one deterministic scalar per branch, which Story 6.2 compares to trigger a chain switch and Story 9.6 uses to rank side branches for eviction.

## Acceptance Criteria

**AC1 — The value of a block and of a branch (D1, D2).**
- `branch_value.rs` holds the FR21 per-block value: a block contributes its header `consumed_votes` as `u64`. There is no payload-type special case in this story (D2): an essential-state replay block contributes 0 through its FR27 header override, and the approval-evidence `supporter_vote_sum` arm is added by Story 6.7 together with its validation.
- The value of a branch whose head is block `X` is the sum of the per-block values of the blocks on `X`'s ancestry with sequence in `(S_tail, X.sequence]` (`S_tail` exclusive, D1). Every Connected / Active branch shares `S_tail`, so values compare across heads.
- Sums are plain `u64` additions of `u32` values over at most `MAX_BLOCKS` blocks and cannot overflow; state this with a compile-time assertion next to the function, not a runtime check.

**AC2 — Where the values live (D3).**
- The active branch's value is one `Blockchain` field, `active_branch_value: u64` (+8 B). Reason: the active head is not always a `chain_heads` tip (a Stored child makes it interior, and its entry then names the child), so no entry reliably carries it.
- A side head's value lives in its `ChainHeadEntry.branch_value`. An entry's value is meaningful **iff its head block's status is `Connected`** (`BlockStatus`, `blocks.rs` flags). Entries whose head is Stored carry no value; the entry of the active head (when one exists) does not carry one either — `active_branch_value` is the single source. Document both on the field and remove the `#[allow(dead_code)]` that covers it (`chain_heads.rs:66`).
- No other new state: no per-block value cache, no flag, no persisted field.

**AC3 — Seeding at Ready entry (D5).**
- At every entry into Ready — the FR3 promotion (fresh join and FR59 restart) and `process_genesis` — `active_branch_value` = the value of the active chain over the final window `(S_tail, S_head]`.
- The FR3 forward walk already reads every candidate block, so it accumulates the sum for blocks above the window tail it will establish, `max(anchor_seq, tip_seq + 1 − W)` (`W` from `active_chain_length()`, the whole candidate when `None`). Compute that tail sequence in one helper shared with `establish_snake_chain_window` (`api.rs:4161`), so the two can never disagree. `process_genesis` seeds `consumed_votes(#1)` from the block in hand. No extra storage read and no new failure mode at Ready entry.
- Side heads are valued by the AC6 driver, which runs once at the end of every Ready entry.

**AC4 — Event (i): extension of the active head.**
- At the Story 6.0 call point (`promote_head_extension`, `api.rs:3984`), `active_branch_value += value(promoted block)`, once per promoted block, for both entry points: the direct extension (value from the `BlockView` in `tier1_admit`) and the continuation (return the value from `apply_stored_child` in `ChildStep::Applied`, so no second read). Replace the placeholder comment.
- No `chain_heads` value is touched (AC2).

**AC5 — Event (iii): tail advance subtracts the new tail's value (D1).**
- When a head extension advances the window, the block that **becomes** `S_tail` leaves every sum: subtract its value from `active_branch_value` and from every entry whose head is Connected. (The released block was never in any sum, because `S_tail` is exclusive.) Replace the placeholder comment at `api.rs:4317`; put the subtraction where the head-extension path calls the advance (`promote_head_extension`), not inside `advance_snake_chain_tail`, whose Ready-entry trim (`establish_snake_chain_window`) runs before AC3's seeding and must not subtract.
- Read the new tail's value in the window gate of `judge_head_extension` (`api.rs:3935-3973`), **before** anything is mutated, and carry it in `Extension::Valid` / `ChildStep::Applied`. A failed read is `Extension::Local` (no evidence, FR16; the block stays Stored and is retried, Story 6.0 AC6). The new tail is the current tail's active-chain child; when that is the extension itself (a two-block window), take its value from the view.
- Forks at the released block are already deleted by the advance (9.1, DEC-125), so no valued entry anchors below the new tail.
- The subtraction is exact by construction (every Connected / Active sum contains the new tail); use `saturating_sub` and let the AC9 equality tests pin exactness.

**AC6 — Side-block Tier 2 and Stored → Connected in Ready (DEC-038, D6, D7).**
- A **pending side head** is an entry whose `connected` cache flag is set (its ancestry reaches the active chain), whose head block is **Stored**, and whose lowest Stored block's parent is **not** the active head. Stored children of the active head stay with Story 6.0 (Tier 2 + 3 in one step); the driver must never mark one Connected, or the continuation — which only picks Stored children — would never extend into it.
- `connect_side_branches()` runs after every Ready admission, **after** `drive_forward_extension` (a promotion turns a sibling into a side block), and once at the end of every Ready entry (AC3). It handles every pending side head:
  1. Walk from the head down `parent_ref` to the connection point `c` (the first block with `is_on_active_chain`), reading each block once into one caller-owned buffer in its own `#[inline(never)]` frame (DEC-136). For each **Stored** block run the Tier 2 check (D6); for every block add its value to `Σ_branch`.
  2. Walk the active chain from the active head down to `c`, adding the values of the blocks strictly above `c` to `Σ_active` (one read per block, same buffer).
  3. **All Stored blocks pass:** set each to `Connected` (`BlockTable::set_status`; `Stored → Connected` is legal, `staged_validation.rs:80-89`), then `entry.branch_value = active_branch_value − Σ_active + Σ_branch` (PRD FR21 (ii)).
  4. **Exact evidence** on a block: delete the **lowest-sequence** failing block with its transitive descendants (`delete_subtree_with_followup`, `api.rs:4650`; FR9 "Stored → [deleted] on Tier 2 failure"). The node stays Ready and no derived projection is touched. Then re-run the driver over the remaining entries: the entry `on_blocks_deleted` retargeted to the failing block's parent is either pending again (its parent was Stored) or names a Connected block — value it with the same walk (steps 1–2 with no Stored block), which is FR21 (v) in Ready (D8).
  5. **Local failure** (a read error): stop for this head, change nothing; it stays pending and is retried at the next Ready admission.
- Bounded: each pass either connects a head, deletes at least one block, or leaves a head pending; at most `MAX_BRANCH_COUNT` heads per pass, each walk at most `MAX_BLOCKS` steps.
- A new side block whose parent is Connected or Active (not the active head) is judged before its write by D4 and does not reach this driver unless a read failed. The driver's blocks are those stored before their Tier 2 could run: orphans connected later, blocks retained while Collecting, and local-failure retries.
- FR64: leave the placeholder-comment convention (`intake.rs:163-165`) at the connect and the delete sites.

**AC7 — Chain switch and other events.**
- FR21 (iv), the chain switch, changes no value; nothing to build (6.3). Note in `branch_value.rs` what 6.3 must do: the new active head's value is its entry's value, and the old active head (if it has an entry) receives the old `active_branch_value`.
- FR19 eviction removes an entry and its value with it; nothing to build.
- FR5 runs only inside the FR3 pass, before any value exists (seeded at Ready entry), so FR21 (v) has no FR5 caller (D8).

**AC8 — Sibling order by the FR21 comparator (D9).**
- `branch_value.rs` holds the FR21 rank and its comparison: value, then the larger serialized tip size (`BlockEntry.len`), then the lowest tip creator node id, then the lowest tip hash read big-endian (PRD FR21; E6-9 / O-008).
- The continuation (`drive_forward_extension`, `api.rs:4005-4016`) chooses among several Stored children of the active head by this rank at the child level. All siblings share the active value, so `bv(Ci) = active_branch_value + v(Ci)` and comparing `v(Ci)` is comparing the FR21 values. Each candidate's value and creator come from one read of that child (one caller-owned buffer, own frame, DEC-136); the size and hash are RAM. *(Code review 2026-10-20, DEC-151:)* when any candidate's read fails, the loop stops as a local failure and retries at a later admission (Story 6.0 AC6) — an unreadable sibling is never skipped in favour of a readable one.
- This replaces the Story 6.0 D5 lowest-hash rule (DEC-021). Update the doc comments that announce it (`api.rs:4000`).
- The choice is greedy per level. A deeper sibling subtree that is heavier overall is reached by Story 6.2's FR22 trigger and a switch; nothing else here.
- Story 6.2 reuses the same rank for heads, reading the tip creator only on a value-and-size tie. The operational-admissibility predicate is built by Story 6.2, its first consumer: a child of the active head is always an admissible extension.

**AC9 — Equivalence and determinism (FR63, NFR5).**
1. After node A extends its chain past `W` through the driver (W4 fixture), `active_branch_value` equals a brute-force test helper that reads every active block in `(S_tail, S_head]`, and equals that of a fresh node B that received the same blocks while Collecting and went Ready through FR3, and that of `restart()` of A.
2. Every Connected side head's `branch_value` equals the brute-force sum over its own path, also after tail advances that subtract a new tail on which the side branch forks.
3. Two admission orders of the same block set (side branch before vs after the active extensions; orphan side branch child-first) give identical `active_branch_value`, entry values by head hash, and block statuses.

**AC10 — Tests.** Use `new_test_chain()` / `node_ready_from_the_mesh()` (`api.rs:9603`), `new_w4_chain()` (`:6937`), `restart()` (`:9589`); `salted_linked_block` (`:6684`) for distinct-hash siblings; `complex_tx_block` / `utxo_tx` (`:10953`, `:10988`) for UTXO inputs. Fixtures declare `active_chain_length` (Story 5.11 rule); do not use `NoCrypto`; do not let `consumed_votes: 0` everywhere mask the arithmetic — give blocks distinct non-zero `consumed_votes`.
1. Seeding: genesis node (`= consumed_votes(#1)`), mesh-joined node, restart (AC3, AC9.1).
2. Active extension, direct and continuation (AC4).
3. Window advance on W4: subtraction of the new tail from the active value and from a side head forked **at** the new tail (AC5); a failed new-tail read is a local failure: block Stored, nothing changed, extended at the next admission.
4. Side fork from an older active block: Tier 2 passes → every block Connected, value = brute force (AC6.3).
5. Orphan side branch whose missing parent arrives (event (ii)) → Connected and valued.
6. Sibling choice by the FR21 rank (AC8): the higher-value child wins over a lower hash; on equal value the larger block wins; on equal value and size the lower creator id, then the lower hash. The non-chosen sibling becomes a Connected side head valued `active − v(promoted) + v(sibling)`. A sibling whose read fails stops the continuation (DEC-151).
7. Tier 2 failures on a side block, each → deleted with descendants, active state byte-identical, node Ready, retargeted entry valued: `UtxoAmountMismatch`; `output_index` beyond the referenced block's outputs; reference more than `W` back (DEC-129).
8. Trusted pre-window reference (D6, DEC-129): a side block whose UTXO input references a block below `S_tail` but within `W` passes Tier 2 without a read and becomes Connected; the same reference more than `W` back is evidence (case 7).
9. Local read failure during the side walk → nothing changed, connected at the next admission.
10. A Stored child of the active head left by a local failure is not touched by the side driver and is still extended by the continuation once the fault clears.
11. Determinism (AC9.3).
12. D4 fast path: extending a Connected side head connects the new block, increments its entry by exactly `v(Y)` (equal to the brute force), and performs no read of `Y`. A UTXO-structural failure there is `Rejected(InvalidEvidence)` with nothing stored and storage unchanged. A `Y` that resolves a waiting orphan values the surviving entry through the walk. A FORK from an older active block, and one from an interior Connected block, are each judged before the write (a failure stores nothing) and valued by the walk equal to the brute force.
13. Negative check: deliberately subtract the released block instead of the new tail (or skip the side driver after the continuation) and confirm a test fails; record which in the Completion Notes.

**AC11 — Gates and knowledge base.**
- `cargo test`, `cargo build --release`, `cargo clippy --all-targets` (0 warnings), `cargo fmt --check`, `cargo tree -e normal | grep -iE 'embassy|alloc'` empty.
- Miri, module-scoped: `cargo +nightly miri test init_`, `chain_heads::`, `blocks::`, `lifecycle::`.
- Stack: re-measure the `receive_block` peak with the thumbv6m prologue method (the side walk adds a block buffer frame next to the resolver's and `delete_subtree_with_followup`'s 2.4 KB delete set; never nest them) and record it against DEC-137's 24 KB.
- KB and planning updates per Task 7.

## Decisions

Status: D1 (option A), D2, D3, D4 (revised), D5, D6 (revised), D7, D8 and D9 (revised) **ratified** (Project Lead, 2026-10-19/20). Each names the PRD text it touches.

- **D1 — RATIFIED (2026-10-19, option A): `S_tail` exclusive; the tail advance subtracts the value of the block that becomes the new `S_tail`.**
  - PRD FR21 defines the value as the sum "from `S_tail` (exclusive) up to the head", and the reconciliation note seeds the active head with Σ over `(S_tail, S_head]`. When the tail moves from `t0` to its child `t1`, the sum loses `t1`, not `t0`. FR21 (iii), FR19 (i) and FR22 (c) say "the dropped tail block's per-block value is subtracted", which is off by one against FR21's own definition. Because the same constant leaves every head, the ranking is the same either way; only exactness against the definition (AC9) and restart equality differ.
  - Recommendation: keep the definition; amend the three sentences to "the value of the block that becomes the new `S_tail`". The read is of a retained block, done in the window gate before any mutation (AC5).
  - *Rejected:* an inclusive definition `[S_tail, head]` subtracting the released block (equally one read, but contradicts the PRD definition and the seeding note); no subtraction at all with a fixed reference set at Ready entry (saves one read per steady-state extension and the code, but the absolute values then depend on when the node entered Ready, so restart and FR3-equivalence of values fail and the FR64 records in 11.2 carry history-dependent numbers).
- **D2 — RATIFIED (2026-10-19): every block contributes its header `consumed_votes`; the approval `supporter_vote_sum` arm moves to Story 6.7.**
  - The 2026-10-09 reconciliation note asks for a chain-types accessor (leading LE `u64` of the approval payload) here. Recommendation: do not add it in 6.1.
    - No node can build an approval payload before 6.6 (no format, no builder; `content_length` restarts only an all-zero approval payload). No legitimate approval block can exist before then.
    - The field is an unvalidated, attacker-chosen `u64` until 6.7 (I-15). `u64::MAX` overflows every sum and a forged block would win every comparison. `consumed_votes` is a bounded `u32`.
    - FR27 fixes an evidence block's header `consumed_votes = 0`, so "header `consumed_votes` for every block" gives an approval block 0 until 6.7 adds its real value. 6.1 needs no payload-type case and no chain-types change.
  - 6.7 adds the accessor and the arm together with the validation, so the value is never read unvalidated. E6-1 / O-001 then belong to 6.6 (format) and 6.7 (view).
  - **Recorded risk:** until E6-8 (6.2) and 6.7, every per-block value is an unvalidated header field (`consumed_votes` is checked nowhere, Story 6.0 "What does not exist"). A forged high `consumed_votes` on a side branch would rank it first once 6.2/6.3 act on values. This is pre-existing and owned there; 6.1 does not widen it.
  - *Rejected alternative:* the reconciliation note (accessor now, value read unvalidated, with a saturating sum).
- **D3 — RATIFIED (2026-10-19): `active_branch_value` on `Blockchain`; side values in the entries; validity = head status Connected.**
  - Reason: the active head's entry does not survive every path, because `chain_heads` indexes tips only. Two cases:
    - **Reverse arrival (the common one).** Orphan `C` is stored before its parent `P`, a direct extension of head `H`. Admitting `P` runs event (i) EXTEND (`H`'s entry moves to `P`), then event (ii) merges `C`'s tail onto `P`, which removes `P`'s own entry (`resolve_pending_tails`, `chain_heads.rs:582-586`). `P` is promoted with no entry, and the continuation then promotes `C`, whose orphan entry holds 0.
    - **Local failure.** A child of `H` stays Stored (`Extension::Local`, or a `Vote(NotParameterized)` after the write, `api.rs:2176`); `H`'s entry moves to it, and a later valid child gets a fresh FORK entry.

    One scalar (+8 B) holds the active value through all of these; recovering it from entries would need `W − 1` reads of the active chain.
  - No mirror into the active head's entry (two sources of truth). FR19 (g) says the Active head's entry is populated; the PRD's `active_chain_head_id` model assumes the active head is a tip. Recommendation: amend FR19 (g) to say the active branch's value is held once, beside `active_chain_head_id`.
- **D4 — RATIFIED (revised and extended, 2026-10-19/20): every side block whose parent is Connected or Active is judged at Tier 2 before storing; a Connected side head's extension is valued incrementally, every other side valuation uses the FR21 (ii) walk.**
  - **Fast path (FR21 (i) on a side branch).** In Ready, `tier1_admit` finds the new block `Y`'s parent `X` (`find_parent`). `X`'s status must be `Connected` or `Active`, and `X` must not be the active head (that case is Story 6.0's). `Y`'s ancestry then reaches the active chain at intake, so its Tier 2 verdict is final there. `Y` is therefore judged **before anything is stored**, as Story 6.0 D2 does for the active head ("check first, then write", DEC-019). This covers an EXTEND of a Connected side head and a FORK from an older active block or an interior Connected block alike:
    - The judgment is the Tier 2 check (D6) on the view in hand, so `Y` itself needs no read.
    - **Pass:** persist and set `Y` Connected, then value it:
      - **EXTEND** (`X` was a Connected side head): event (i) moves `X`'s entry to `Y`; `entry.branch_value = bv(X) + v(Y)`. Read `bv(X)` from `X`'s entry before `on_block_admitted` runs; `X` was a Connected head, so its value is valid (D3). No read.
      - **FORK** (`X` is an older active block or an interior Connected block): `Y` gets a fresh entry. Value it at once with the FR21 (ii) walk, the same function the driver uses, with no Tier 2 work since every block on the path is Connected or Active. `bv(X)` of an interior block is held nowhere, and the PRD prescribes the walk here.
    - **Exact evidence:** `Rejected(InvalidEvidence)`, nothing stored (`AdmitError::InvalidExtension`, the entry insert undone).
    - **Local failure:** `Y` is admitted as Stored. Its entry is then pending, and the AC6 walk handles it.
  - **A merge inside the same admission.** If `Y` resolves orphans waiting for it (event (ii)), `on_block_admitted` merges `Y`'s own entry away. Write the increment only if an entry still names `Y`. The surviving orphan entry is pending, and the walk values it through the now-Connected `Y`.
  - **A Stored parent** (a block left pending by a local failure): `Y` is stored as Stored without a pre-store judgment. Its parent has not passed Tier 2, so `Y` cannot become Connected; the driver handles the chain.
  - **What reaches the driver** is only what could not be judged before its write: orphans connected later (event (ii)), blocks retained while Collecting (first judged at Ready entry), and local-failure retries.
  - **The walk (FR21 (ii)) covers the rest:** the FORK valuation above, an orphan chain that connects, a retargeted entry after a deletion, and retries. In these cases the entry's field is not the parent's value, and the PRD prescribes the walk anyway.
  - **No stored state.** Whether an admission extended a Connected side head is known inside the admission. Story 6.2's slot report from `on_block_admitted` (its reconciliation note) can carry it; no flag bit is persisted.
  - **Cost:** a growing side branch costs no extra read per block. The walk would cost (`X − c`) + (`A − c`) reads, up to `W`.
  - **Today's evidence failures** are only the UTXO structural ones of D6: a reference more than `W` back, an `output_index` beyond the referenced block's outputs, or a declared amount that differs. A block with no UTXO input cannot fail it. Later Tier 2 owners (7.2, 7.3, 9.x) add more.
  - *Superseded first version (2026-10-19):* the walk for every side valuation, including extension. The Project Lead reopened it because it gave up the incremental maintenance `chain_heads` exists for, with no benefit beyond slightly less code. Its argument — that a persisted flag would be needed to tell the cases apart — was wrong: the information is available at the event.
- **D5 — RATIFIED (2026-10-19): seed the active value inside the FR3 forward walk.**
  - The walk already reads every candidate block. Recomputing at Ready entry would cost `W − 1` reads (up to 499 at the default `W`) and add a read-failure mode after the promotion, where nothing can be undone cleanly.
  - One shared helper for the window-tail sequence keeps the pass and `establish_snake_chain_window` in agreement. `process_genesis` has #1 in hand.
- **D6 — RATIFIED (2026-10-19): side-block Tier 2 content: what 6.1 builds, and where the rest goes.** PRD FR9 Tier 2 lists seven items. The table below says, for each one, whether the code already covers it, whether 6.1 builds it, or which story owns it.

  | FR9 Tier 2 item | Decision |
  |---|---|
  | Ancestry reaches the active chain | Structural: the `connected` cache flag (FR19) |
  | Block size, chain-config content | Already enforced at Ready intake. Tier 1 checks the size against the locked limit, and the FR17 gate discards a mismatching config. Not repeated. |
  | UTXO-input structural completion | **Built here.** The ancestor walk from the block's parent (side blocks, then the shared active chain below `c`). The `W` distance bound (DEC-129). The referenced block is read, `output_index` must lie in its output stream, and the declared amount must equal the output's (DEC-131). **No available-bit check:** the bits follow the active chain, so whether an output is spent on a side branch is a Tier 3 question (6.3). Share the walk/read/amount code with `resolve_and_spend_utxo` (`api.rs:3880`) — one implementation, with the spend wrapper adding the bit check and clear. |
  | Reference below `S_tail` but within `W` | **Trusted pre-window history** (DEC-129 / DEC-131), on the same grounds as in a window-anchored FR3 pass: the switch candidate is the shared active chain plus the side branch, and below `S_tail` it is released on this node, just as a window-anchored candidate is below its anchor. The input passes Tier 2 without a read; no bit is checked. Accepted risk, as in the FR3 trust zone: an amount mismatch or an earlier spend on the released shared chain is not detected (bounded by `W`). **Story 6.3 must apply the same trust** in the chain-switch replay — today's Ready resolver runs with `trust_below_anchor = false`, which is right for head extensions (a reference within `W` is always retained there) but would fail a valid switch and delete a valid block (E6-12). **PRD amendment:** FR9 Tier 2 and FR23: a UTXO reference below `S_tail` and within `W` is trusted pre-window history (DEC-129). *Superseded first version (2026-10-19):* "not evaluable, stays Stored" — it ignored the trust half of DEC-129. |
  | `mined_amount == mining_reward` | 7.2, for both paths (the head path lacks it too) |
  | Fee policy, registration price, custodian fee | 7.2 / 7.3 (D58, D47), both paths |
  | Approval threshold | 6.7 |
  | Structural `snake_chain` checks (FR49 / FR50 / FR51 / FR29) | 9.2 / 9.3 / 9.5 / 6.6 |
  | Registration `new_public_key` uniqueness "against the active chain's roster" | **Moved to Tier 3 (6.3).** On a side branch forked before the active chain registered the same key, the collision is not exact evidence: the side branch may legitimately register it. A Tier 2 deletion there would destroy a valid block — and, if that branch is the heavier one, the authoritative chain. Ratified option (b1): defer entirely; 6.3's Tier 3 replay catches a real duplicate and restores (E6-12), at the cost of at most one failed switch attempt. *Rejected (b2):* an exact partial check through the watermark at `c` (`w_c` = active watermark − registrations in the active blocks `(c, A]`). D4's fast path reads no active block, so (b2) would need extra reads or a stored `w_c`, for little gain. Amend FR9 Tier 2; the operating model I-24 side-block part moves to 6.3. |

  - The check is one function, `tier2_check`. Every later Tier 2 owner (7.2, 7.3, 9.x) extends it **and** the shared head step, so the two paths never diverge.
- **D7 — RATIFIED (2026-10-19, option a): the driver scans every pending side head after each Ready admission.**
  - Simpler than reporting the affected slots from `on_block_admitted`, and it needs no retry bookkeeping: a head left pending by a local failure is simply found again.
  - Cost per admission: one O(`MAX_BRANCH_COUNT`) RAM filter. Walks happen only for pending heads, which resolve at their first visit unless a read fails.
  - No permanent pending state exists: since the D6 revision a released reference within `W` is trusted, so only a transient local failure leaves a head pending. The not-evaluable re-walk amplification that the first version carried as a residual is gone, and the considered option (c), a spare `BlockEntry.flags` bit marking a not-evaluable block, is not needed.
  - *Rejected:* (b) driving the driver from a slot report out of the admission, the continuation and the retargets, plus a retry flag. A missed source would leave a branch silently unvalued.
- **D8 — RATIFIED (2026-10-20): FR21 (v) in Ready means the Tier 2 deletion's retargeted entry, not FR5.**
  - FR5 runs only in the FR3 pass, before any value exists.
  - In Ready, a deletion leaves a retargeted entry that needs a value only in the AC6 case (the failing block's parent is a Connected side block). In the Story 6.0 AC5 case the parent is the active head, whose value is the scalar. The tail-advance fork reclamation leaves no childless tip, and eviction removes its entry.
  - Amend FR21 (v) to say this.
- **D9 — RATIFIED (revised, 2026-10-20): the continuation chooses siblings by the FR21 comparator at the child level; the comparator is built here, admissibility in 6.2.**
  - DEC-021 ratified the lowest-hash order as interim, with "6.1 replaces". The PRD's FR21 makes the active branch the highest-value branch. Picking by hash and relying on a later switch would reach that outcome through a 6.3 backward/forward walk, would leave the wrong pick in place until 6.2 and 6.3 exist, and would let a hash-grinding attacker force a switch per event.
  - The rank: value → larger `BlockEntry.len` → lowest creator → lowest hash. The siblings share `active_branch_value`, so their own `v(Ci)` decides. The cost is one read per sibling, which also yields the creator. Two Stored siblings under one parent arise only from orphans or a local failure.
  - The choice is greedy per level. A heavier deeper subtree is still reached by Story 6.2's FR22 trigger; the common case — two competing blocks at one sequence — is right at once, with no switch.
  - The comparator is built here because the continuation is its first consumer; 6.2 reuses it for heads, reading the creator only on a value-and-size tie (E6-9 / O-008: the PRD rule, size from `BlockEntry.len`). The operational-admissibility predicate goes to 6.2, its first consumer.
  - *Superseded first version (2026-10-19):* keep the lowest-hash order as final and build the comparator in 6.2. It reversed DEC-021's ratified plan and replaced the PRD's highest-value rule with a switch detour.

## Tasks / Subtasks

- [x] **Task 1: Baseline.** Confirm `main` = `a66a9c9` + whatever merged since; 295 tests, 0 clippy warnings.
- [x] **Task 2: Value function and state (AC1, AC2; D1–D3)**
  - [x] 2.1 `branch_value.rs`: the per-block value (`consumed_votes` as `u64`), the FR21 rank and its comparison (AC8, D9), the overflow compile-time assertion, and the module doc (relative to `S_tail`, the validity rule, the 6.3 note of AC7, D2's 6.7 arm).
  - [x] 2.2 `active_branch_value: u64` on `Blockchain`: initialized in `init` / `new`, cleared at every reset site that clears `active_chain_head_idx` (grep `active_chain_head_idx = NONE_REF`).
  - [x] 2.3 `ChainHeadsTable`: minimal `pub(crate)` accessors, each with a caller: set an entry's value by head index, subtract from every entry whose head is Connected, and iterate pending side heads. Remove the `dead_code` allowance.
- [x] **Task 3: Seeding (AC3, D5)**: the shared window-tail helper; the FR3 forward walk's sum, handed through `run_processing_pass` → promotion; `process_genesis`; the driver at the end of every Ready entry.
- [x] **Task 4: Events (i) and (iii), and the sibling rank (AC4, AC5, AC8)**: the continuation's child choice by the FR21 rank; the value through `Extension::Valid` / `ChildStep::Applied`, the new-tail pre-read in `judge_head_extension` (failure → `Local`), the increment and subtraction in `promote_head_extension`.
- [x] **Task 5: Side-block Tier 2 — the D4 fast path in `tier1_admit` (judged before the write) and the driver (AC6; D4, D6–D8)**: `tier2_check` with the shared UTXO walk/read/amount code; `connect_side_branches()` and its call sites; FR64 placeholders.
- [x] **Task 6: Tests (AC9, AC10)** and the negative check.
- [x] **Task 7: Knowledge base and planning artifacts** (`moonblokz-info/AGENTS.md`; fix every restatement in the same change). The decisions themselves landed **ahead of development** in moonblokz-info draft PR #35 (2026-10-20), as Story 6.0's PRD amendments did (#18):
  - [x] 7.1 PRD: FR19 (i) / FR21 (iii) / FR22 (c) new-tail wording (D1); FR19 (g) single active value (D3); FR9 transitions + FR16 pre-store Tier 2 (D4); FR9 Tier 2 trusted below-`S_tail` reference and key uniqueness → Tier 3, FR39 replay trust (D6); FR21 (v) in Ready (D8); Provenance bullet; FR-index digests of FR9, FR16, FR19, FR21, FR39. *(PR #35)*
  - [x] 7.2 Decision register: D1 → DEC-142, D2 → DEC-143, D3 → DEC-144, D4 → DEC-145, D5 → DEC-146, D6 → DEC-147, D7 → DEC-148, D4/D8 → DEC-149, D9 → DEC-150; DEC-021 superseded by DEC-150; O-001 → 6.6 / 6.7; O-008 decided. *(PR #35)* At completion: DEC-038 and DEC-142..150 statuses → done (6.1).
  - [x] 7.3 Architecture §6.3 comment and §6.4 `active_branch_value`; algorithm doc Ready-phase sibling order (D9). *(PR #35)*
  - [x] 7.4 Operating model — behavior text updated in PR #35 (§4.2 Tier 2, §4.3 Stored → Connected, I-24, I-27, §6 head `branch_value`, §7.2 step 6, §7.4 step 7). **At completion**, set the delivered Built cells to `built (6.1)` with any remainder owned: §3 inbound block (L37); §4.3 Stored → Connected (L77) and → deleted (L83); I-27 (L145); §6 head `branch_value` (L192); §7.1 step 6 (L213); §7.2 steps 5 and 6 (L227, L228); §7.3 step 1 (L239); §7.4 step 7 (L261); §7.6 step 6 (L291). After setting the story `done`, `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` must report nothing naming 6.1.
  - [x] 7.5 `epics.md`: 6.1 create-story decision notes; 6.2 (reuses the comparator, builds admissibility), 6.3 (replay trust, key uniqueness, switch value hand-over), 6.7 (approval value arm and accessor) notes; E6-1 / E6-9 owners.
  - [x] 7.6 `deferred-work.md`: the create-story 6.1 section is written (value risk, 6.3 hand-offs, 9.6 ranking); at completion mark "create-story 6.0" item 4 resolved by 6.1.
- [x] **Task 8: Branch, PR and gates (AC11)**
  - In `moonblokz-blockchain`'s own checkout (no worktree): `git switch -c story-6-1-branch-value main`, then a draft PR with `gh pr create --draft`.
  - A separate KB PR in `moonblokz-info`. `_bmad-output` is outside git; edit it in place.

### Review Findings

Code review 2026-10-20 (Blind Hunter, Edge Case Hunter, Acceptance Auditor on Fable 5.1; diff `main…story-6-1-branch-value`).

- [x] [Review][Decision] (resolved 2026-10-20: option (b), DEC-151 — the continuation stops as a local failure; test `unreadable_sibling_stops_the_continuation`. Follow-up: releasing a slot that fails its integrity check and re-fetching the block is open decision O-026) An unreadable sibling is skipped, so a transient local read fault decides which sibling the continuation promotes — AC8 says "a sibling whose read fails is skipped", but every other local failure in the Ready path stops and retries (`Extension::Local`, FR16 / Story 6.0 AC6), and NFR5 wants the outcome independent of node-local faults. Options: (a) keep the skip — 6.2's FR22 trigger later switches to the skipped sibling if it outranks (an avoidable switch); (b) stop the continuation as a local failure when any candidate is unreadable, retrying at the next admission. Recommendation: (b).
- [x] [Review][Patch] The FORK valuation re-reads the block it just persisted: walk from the parent with the value in hand, which also drops the `judged` parameter and makes a read-back fault of the fresh slot harmless [src/api.rs `connect_judged_side_block`, `walk_side_branch`]
- [x] [Review][Patch] Restart values side heads before the FR8 lock-time cleanups (step 6); a cleanup deletion that retargets an entry onto a Connected block keeps the deleted head's value. Run the driver after every cleanup: at the end of a Ready entry in `receive_block` and after restart step 6, not inside the acquisition spine [src/api.rs `drive_dominant_chain_acquisition`, `initialize_from_storage`, `receive_block`]
- [x] [Review][Patch] Genesis seeding is dead code: `process_genesis` builds #1 with `consumed_votes = 0`, so the value is always 0; remove it and correct the field doc [src/api.rs `process_genesis`, `active_branch_value` doc]
- [x] [Review][Patch] Order-independence test delivers both orders with the side branch after `a3`; deliver the side branch before the active extensions (`f4` child-first, then `f3`, then `a4`/`a5`) [src/api.rs tests]
- [x] [Review][Patch] Mesh-join seeding asserts `0 == 0`; use a valued block [src/api.rs `branch_value_is_seeded_at_every_ready_entry`]
- [x] [Review][Patch] The `W = 1` extension (the new tail is the extension itself) is untested [src/api.rs `new_tail_value`, tests] — resolved by removal: on `W = 1` FR60 refuses every extension, so the branch was dead; the FR60 / `W = 1` gap is deferred (deferred-work)
- [x] [Review][Patch] Coverage gaps: the driver path for an out-of-range output index and a reference more than `W` back; the active available-UTXO bits in the driver test; a failing fork from an interior Connected block at intake; a Tier 2 local failure at intake retried by the driver [src/api.rs tests]
- [x] [Review][Patch] `drive_forward_extension` doc still says "one storage read" per pass [src/api.rs]
- [x] [Review][Patch] Operating-model Built cells omit owned remainders: §4.3 Stored → Connected (+6.6), §6 head `branch_value` (switch hand-over 6.3), §7.6 step 6 (evidence value 6.7) [moonblokz-info PR #36]
- [x] [Review][Defer] A side head with a permanent local fault (an unreadable or corrupt slot on its path) is re-walked at every admission until FR19 eviction removes it [src/api.rs `connect_side_branches`] — deferred, same class as the 6.0 deferral for a permanently unreadable FR3 candidate block; O-026
- [x] [Review][Defer] On `W = 1` FR60 refuses every extension, so such a chain never grows [src/intake.rs `snake_chain_window_verdict`] — deferred, pre-existing (9.1 / FR60), PL

## What does not exist (do not assume it)

- **No branch value anywhere.** `ChainHeadEntry.branch_value` is written 0 at every insert and never read (`chain_heads.rs:92, 105, 448, 509`). `branch_value.rs` is an empty skeleton.
- **No Connected status is ever set.** `BlockStatus::Connected` exists and `Stored → Connected` is declared legal, but there is no caller. In Ready a side block stays Stored forever, and the `chain_heads` `connected` flag is only the FR19 ancestry cache (`chain_heads.rs:54-58`), not Tier 2.
- **No Tier 2 function.** Tier 1 is `staged_validation.rs::tier1_gate`; the Tier-2-class checks the head path runs live inside the shared step (`derive_block`, the resolver), mixed with Tier 3.
- **No per-block `consumed_votes` in RAM.** `BlockEntry` has no such field (76 B). Every value not in hand costs one `read_block_into` (DEC-136: one caller-owned buffer).
- **No child index.** Child lookups are O(`MAX_BLOCKS`) `parent_ref` scans (`api.rs:4007-4016`).
- **No comparator, tie-break or admissibility predicate.** The comparator is built here (AC8); admissibility is 6.2's (D9).
- **No approval payload format and no `supporter_vote_sum` accessor** (6.6 / 6.7, D2). The step admits approval blocks without validation today (`api.rs` `derive_block`, the `_` arm).
- **No `consumed_votes` validation** (E6-8, 6.2). Values are unvalidated header fields (D2 risk).
- **No FR5 in Ready.** `recover_from_failed_pass` is Processing-only; Ready deletions go through `delete_subtree_with_followup`.

## Dev Notes

### Existing code to reuse
- Ready intake and the 6.0 driver: `tier1_admit` (`api.rs:2001`), `judge_head_extension` (`:3935`), `promote_head_extension` (`:3979`, placeholder `:3984`), `drive_forward_extension` (`:4005`), `apply_stored_child` (`:4042`), the `was_ready` call in `receive_block` (`:2287-2289`).
- Window: `establish_snake_chain_window` (`:4161`), `advance_snake_chain_tail` (`:4268`, placeholder `:4317`), `active_chain_length()` (`:5017`).
- FR3 forward walk: `run_processing_pass` (`:2903`, walk `:3108-3123`, one shared `buf`), promotion `promote_candidate_active` (`:4088`), call sites `:2422`, `:2433`; `process_genesis` (`:1061`, window `:1301`).
- UTXO: `resolve_and_spend_utxo` (`:3880`), `ancestor_at` (`:4067`), `available_utxo::utxo_output_at` (`available_utxo.rs:34`), `view_retained` (`:4613`, exact-length read).
- Deletion: `delete_subtree_with_followup` (`:4650`) → `ChainHeadsTable::on_blocks_deleted` (`chain_heads.rs:898`, retarget rule `:827-838`).
- `chain_heads.rs`: `locate_anchor` (`:244`), `slot_of_head` (`:230`), `recompute_caches` (`:293`), `on_block_admitted` (`:346`), `resolve_pending_tails` (`:541`), event-(iii) comment (`:771-784`).
- Status: `BlockTable::set_status` (`blocks.rs:647`), `is_legal_transition` (`staged_validation.rs:80`).
- Errors: `is_evidence` (`api.rs:645`); `ValidationReason::UtxoUnresolvable` / `UtxoAmountMismatch` (`:541`, `:581`).

### Pitfalls the Epic 5 and 6.0 reviews kept finding
- `debug_assert!` as the only guard; local I/O counted as evidence (a failed read in the side walk or the new-tail pre-read is `Local`, never a deletion).
- Index hygiene: `active_branch_value` must be cleared wherever `active_chain_head_idx` is.
- Vacuous tests and masking fixtures: compare against a brute-force sum, with distinct non-zero `consumed_votes`.
- Two block buffers alive at once: the side block's view and the referenced UTXO block each get their own frame (as `apply_stored_child` + the resolver do); drop the side block's buffer before any `delete_subtree_with_followup` (2.4 KB).

### Memory and binary size (system-constraints §0)
- +8 B (`active_branch_value`); no buffer beyond the existing per-frame block buffer; accessors only with callers; one Tier 2 function, one UTXO walk.

### Knowledge-base scope (operating model rows)
§3 L37; §4.3 L77, L83; §5 I-24 L137, I-27 L145; §6 L192; §7.1 step 6 L213; §7.2 steps 5–6 L227–L228; §7.3 step 1 L239; §7.4 step 7 L261; §7.6 step 6 L291 (Task 7.4).

### Out of scope
- FR22 trigger and admissibility (6.2); chain switch and Tier 3 for side blocks (6.3); approval value and validation (6.6 / 6.7); `mined_amount`, fee and price rules (7.2 / 7.3); FR57 side-branch eviction by value (9.6 — note there: Stored side heads have no value, and 9.6 must rank them); deep zone (9.7); D56 (6.2 + 9.7).

### Project Structure Notes
- `moonblokz-blockchain`: `branch_value.rs` (value function), `api.rs` (driver, seeding, events), `chain_heads.rs` (accessors). No chain-types change (D2). KB edits in `moonblokz-info` (own repo and PR).

### References
- [Source: `_bmad-output/planning-artifacts/epics.md` → Epic 6 header (E6-1, E6-8, E6-9), Story 6.1 `:1118-1161`, Story 6.2 `:1163-1197`]
- [Source: `moonblokz-info/moonblokz-blockchain-prd.md` → FR9 (L129: Tier 2, transitions), FR19 (L152: (g), events (i)–(v)), FR21 (L154–L160), FR22 (L161–L163), FR23 (L166), FR27 (L174), FR57, FR58, FR63, NFR4, NFR5]
- [Source: `moonblokz-info/moonblokz-decision-register.md` → DEC-005, DEC-021, DEC-038, DEC-125, DEC-126, DEC-129, DEC-131, DEC-136, DEC-137, DEC-138; O-001, O-007, O-008]
- [Source: `moonblokz-info/moonblokz-blockchain-algorythm.md` → Algorithm 8 (L781–L796), Ready phase (L126)]
- [Source: `moonblokz-info/moonblokz-blockchain-architecture.md` → §4.2, §6.2–§6.4, §8]
- [Source: `_bmad-output/implementation-artifacts/6-0-ready-state-active-head-forward-extension.md` (D2, D5, D7, AC3–AC7)]
- [Source: `_bmad-output/implementation-artifacts/deferred-work.md` → "create-story 6.0" item 4 (L414), D56, D52]
- [Source: `moonblokz-info/moonblokz-system-constraints.md` §0]

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`)
### Debug Log References

### Completion Notes List

- **Baseline (`main` = `a66a9c9`):** `cargo test --lib` 295 passed, clippy 0 warnings. **After:** 308 passed (+13), clippy 0 warnings, `fmt --check` clean, release build OK, dep-graph check empty. Miri: `init_` 6, `chain_heads::` 25, `blocks::` 23, `lifecycle::` 2, `branch_value::` 1 — all pass.
- **Task 2 (AC1, AC2):**
  - `branch_value::block_value` is the header `consumed_votes` (D2).
  - `branch_value::Rank::outranks` is the FR21 order.
  - `active_branch_value` is on `Blockchain`, written in `init` / `new` and cleared at the three active-head reset sites.
  - `ChainHeadsTable` gained `branch_value_of`, `set_branch_value`, `subtract_branch_value` and `connected_head_at`. The `dead_code` allowance now covers only `arrival_timestamp`.
  - **Deviation:** the overflow assertion sits in `walk_side_branch`, not in `branch_value.rs`. It needs the `MAX_BLOCKS` const generic, which the non-generic `branch_value.rs` cannot name; its doc points there.
- **Task 3 (AC3, D5):**
  - `window_tail_sequence` is shared by the FR3 walk's sum and `establish_snake_chain_window`, whose trim now loops up to that tail.
  - `run_processing_pass` returns `Result<u64, _>`, and `promote_candidate_active(tip, window_value)` writes it.
  - `process_genesis` seeds `v(#1)`, or 0 when `W = 1` makes #1 the tail (found while testing).
  - The driver runs after the FR3 Ready transition.
  - **Deviation:** genesis does not call the driver; its tree holds only #0/#1, as the code comment says.
- **Task 4 (AC4, AC5, AC8):**
  - `Extension::Valid.advance` and `ChildStep::Applied.advance` are `Option<u64>` carrying the new `S_tail` value. `new_tail_value` reads it in the window gate: the tail's active child, or the extension itself when the tail is the head. A failed read is `Extension::Local`.
  - `promote_head_extension(idx, value, advance)` adds the value, then subtracts the new tail's value after a successful advance.
  - `best_stored_child` / `child_rank` pick the next child by the FR21 rank, with no read when there is a single child. An unreadable sibling is skipped; when no candidate is readable, the loop stops.
- **Task 5 (AC6, D4, D6–D8):**
  - `locate_utxo_source` and `utxo_output_of` were factored out of `resolve_and_spend_utxo`. `tier2_check` uses them: a reference below `S_tail` within `W` is trusted, an absent output is `UtxoUnresolvable`, a different amount is `UtxoAmountMismatch`.
  - In `tier1_admit`, a block whose parent is Connected or Active, but not the head, is judged before the write. Evidence → `AdmitError::InvalidExtension` (`Rejected(InvalidEvidence)`). After `chain_heads` sees the block, `connect_judged_side_block` handles it:
    - merged away by an orphan → Connected;
    - extension of a Connected head → `bv(parent) + v`, with no read;
    - fork → walk.
  - `connect_side_branches` runs after the continuation in `receive_block` and at Ready entry. `is_pending_side_head` excludes Stored children of the active head. `walk_side_branch` reads each block once, runs Tier 2 on Stored blocks and reports the lowest failure with its partial sum. On a failure, the passed blocks below it become Connected, the failing block's subtree is deleted, and the retargeted Connected parent takes `side_value(active, branch − through)` from the same walk (D8, no re-walk).
  - `staged_validation.rs` docs updated.
- **Task 6 (AC9, AC10):**
  - Tests:
    - `branch_value_is_seeded_at_every_ready_entry`
    - `tail_advance_subtracts_the_new_tail_everywhere`
    - `failed_new_tail_read_is_a_local_failure`
    - `branch_value_follows_direct_and_continuation_extensions`
    - `sibling_choice_follows_the_fr21_rank`
    - `unreadable_sibling_is_skipped`
    - `side_blocks_are_judged_before_their_write_and_valued` (the EXTEND case proves no read of `Y`: its slot's reads fail)
    - `side_block_failing_tier2_at_intake_is_not_stored`
    - `driver_deletes_a_failing_side_block_and_values_the_retarget`
    - `side_reference_below_the_tail_within_w_is_trusted`
    - `side_walk_read_failure_is_retried`
    - `branch_values_are_order_independent_and_survive_a_restart`
    - `branch_value::tests::rank_orders_by_value_then_size_then_creator_then_hash`
  - The 6.0 test `forward_extension_takes_the_lowest_hash_sibling` became `…_on_an_equal_rank`; the loser is now Connected.
  - **Coverage notes:**
    - AC9.1's restart leg runs on the genesis W16 chain with a side branch. The W4 fixture's configuration is pre-locked and never in the durable control plane, so it cannot restart. The W4 fixture covers the window advance and the fresh FR3 node.
    - AC10.10 is covered by the existing 6.0 test `read_failure_at_intake_stores_the_extension_and_retries_it`, which still passes with the driver in place.
    - The creator criterion of the rank is covered at unit level; an integration case needs a second seeded creator with its own signing key.
  - **Negative checks:**
    - Subtracting the released block instead of the new tail fails `tail_advance_subtracts_the_new_tail_everywhere` (24 ≠ 23) and `failed_new_tail_read_is_a_local_failure`.
    - Removing the driver call after the continuation fails 5 tests.
    - Both were restored.
- **Task 7:** the decisions landed ahead of development in moonblokz-info #35 (merged). Built cells and DEC statuses are in moonblokz-info draft PR #36 (`operating-model-built-check.py`: 0 findings; re-run after `done`). The deferred-work "create-story 6.0" item 4 is marked resolved.
- **Task 8 / AC11 — footprint** (`tools/footprint`, vs `main`):
  - flash +2.9 KiB (68.6 → 71.5 KiB);
  - static RAM +8 B;
  - `receive_block` stack peak 11.2 → 11.3 KiB;
  - worst-case peak 18.8 KiB (`process_genesis`) of the 24 KiB Core 1 stack (DEC-137).
- **PRs:** moonblokz-blockchain draft #28 (`story-6-1-branch-value`), moonblokz-info draft #36 (`story-6-1-built`).

### File List

- `moonblokz-blockchain/src/api.rs`
- `moonblokz-blockchain/src/branch_value.rs`
- `moonblokz-blockchain/src/chain_heads.rs`
- `moonblokz-blockchain/src/staged_validation.rs`
- `moonblokz-info/moonblokz-blockchain-operating-model.md`, `moonblokz-info/moonblokz-decision-register.md` (PR #36)
- `_bmad-output/implementation-artifacts/deferred-work.md`

## Change Log

- 2026-10-19: Story created (create-story). Decisions D1–D9 proposed for Project Lead ratification; status → ready-for-dev.
- 2026-10-19: D1 ratified by the Project Lead as option A (exclusive `S_tail`; the tail advance subtracts the new `S_tail` block's value; amend FR21 (iii), FR19 (i), FR22 (c)). The inclusive alternative (B) was rejected.
- 2026-10-19: D2 ratified by the Project Lead (header `consumed_votes` for every block; the `supporter_vote_sum` accessor and arm move to Story 6.7, the format to 6.6).
- 2026-10-19: D3 ratified by the Project Lead (`active_branch_value` scalar as the single source of the active value; side values in their entries, valid iff the head is Connected; no mirror into the active head's entry; amend FR19 (g)). Rationale extended with the reverse-arrival case.
- 2026-10-19: D4 ratified by the Project Lead (side heads always valued by the FR21 (ii) walk; the flag-bit shortcut is a possible later optimization).
- 2026-10-19: D4 reopened and revised by the Project Lead: a Connected side head's extension is FR21 (i) incremental and is judged at Tier 2 before storing (check first, then write; a failure is `Rejected(InvalidEvidence)`, not stored). The walk stays for FORK, connection, retarget and retries.
- 2026-10-19: D5 ratified by the Project Lead (the FR3 forward walk sums the window; one tail-sequence helper shared with `establish_snake_chain_window`; `process_genesis` seeds `v(#1)`).
- 2026-10-19: D6 ratified by the Project Lead: UTXO structural completion is the one Tier 2 check built; a released reference within `W` is not evaluable (PRD FR9 amendment); key uniqueness on a side branch moves to Tier 3 (option b1).
- 2026-10-19: D6 revised by the Project Lead: a released UTXO reference within `W` is trusted pre-window history (DEC-129 / DEC-131), not "not evaluable"; Story 6.3 applies the same trust in the switch replay. D7 ratified as option (a), full scan with no not-evaluable marker.
- 2026-10-20: D4 extended by the Project Lead: the pre-store Tier 2 judgment covers every side block whose parent is Connected or Active (not the active head), FORK included (DEC-019); a FORK is valued by the walk right after its write. The driver keeps only blocks stored before their Tier 2 could run.
- 2026-10-20: D8 ratified by the Project Lead (FR5 runs only before values exist; in Ready the driver re-values, by the (ii) walk, an entry its Tier 2 deletion retargets onto a Connected block; amend FR21 (v)).
- 2026-10-20: D9 revised and ratified by the Project Lead: the continuation chooses siblings by the FR21 rank at the child level (replacing DEC-021's lowest hash); the comparator is built here, admissibility in 6.2. All decisions D1–D9 are now ratified.
- 2026-10-20: Decisions written into the KB ahead of development (moonblokz-info draft PR #35: PRD, FR index, operating-model behavior rows, architecture, algorithm, DEC-142..150) and into `epics.md` / `deferred-work.md`.
- 2026-10-20: Implemented (dev-story): branch value (active scalar, side entries, seeding, events (i)/(iii)), pre-store side Tier 2, side-branch driver, FR21 sibling rank; 13 new tests (308 green); draft PRs moonblokz-blockchain #28, moonblokz-info #36. Status → review.
- 2026-10-20: Code review (Fable 5.1, three layers): 1 decision resolved (DEC-151, the continuation stops on an unreadable sibling), 9 patches applied (FORK valued from the parent with no read-back; the side-branch driver runs after the FR8 lock-time cleanups, including restart step 6; dead genesis seeding and the unreachable `W = 1` tail-is-head branch removed; tests strengthened: mesh seeding, side-first order, driver failure kinds incl. more than `W` back, active UTXO bits, interior-Connected fork refusal, Tier 2 read failure at intake); 2 deferred (permanent local fault re-walk → O-026; FR60 on `W = 1`); 10 dismissed.
