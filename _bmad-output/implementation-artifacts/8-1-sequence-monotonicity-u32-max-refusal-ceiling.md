# Story 8.1: Sequence Ceiling on Every Creation Path (FR53; DEC-403)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **RATIFIED (Project Lead, 2026-12-03): D1 (a) → DEC-433, D2 (a) → DEC-434, D3 (a) → DEC-435, D4 (a) → DEC-436. All decisions settled; dev-story starts with Task 0.** Next free register numbers after Task 0: **DEC-437**, **O-051**.
>
> History: D1–D4 recommended at create-story (2026-12-03) and ratified as recommended the same day; with D2 the invariant's source was corrected before ratification (the three `insert_at` callers, not `ReservedSequence`, which only the test-side `insert` checks). Verified 2026-12-03: the register's highest numbers were DEC-432 and O-050.
>
> Title per DEC-403 (E8-1): the epics outline's "Sequence Monotonicity & the u32::MAX Refusal Ceiling" becomes "Sequence Ceiling on Every Creation Path"; the sprint-status key is unchanged.
>
> **Baselines (2026-12-03, `main` after the Story 12.4 merge):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `455fb70` | the next-sequence rule (D1), its two callers, the stale tags, the ceiling fixture and tests (D4) |
> | `moonblokz-info` | `c427805` | Task 0 KB PR (register rows, epics notes), completion rows (operating model I-04, §7.5 step 4) |
> | `moonblokz-node-rp2040` | `1d0993c` | footprint measurement only (no change) |
> | `moonblokz-chain-types` | `d8d61c2` | read only: `BlockHeader`, `BlockBuilder::build_signed` (no change, D1 (c) rejected) |

## Story

As the Project Lead,
I want every path on which the node creates a block to take its sequence from one rule that refuses `u32::MAX`,
so that the node never builds a block its own Tier 1 refuses, and Epic 8's builders inherit the ceiling instead of re-implementing it (FR53 (i)).

## Context

**What the epic asked (epics.md Story 8.1, its reconciliation notes, DEC-403).** ACs 1, 3 and 4 of the outline describe behaviour that is built (genesis `sequence 0`, the `+1` parent linkage, the Tier 1 `u32::MAX` refusal, no wrap code); they become verification-only. The deliverable is AC2: one next-sequence rule refusing `u32::MAX`, shared by `next_block` (already correct), `post_deviation_header` (defective) and every builder Epic 8 adds, with a test at a tip of `u32::MAX − 1` for each existing caller; remove the stale forward tags; decide whether the unchecked `head.sequence() + 1` in `api/forward.rs` stays.

**What create-story found (four findings shape D1–D4).**

- **F1 — two creation-side sequence computations, one defective.**
  - `api/transaction_intake.rs` `next_block`: `h.checked_add(1).filter(|s| *s != u32::MAX)` — `Err(ReceiveTransactionOutcome::Rejected)` at a head of `u32::MAX − 1`. Correct. Three callers: `classify_transaction` (FR14 — at the ceiling a transaction is `Rejected`), `mempool_drive.rs` `reevaluate_deferred` (FR15 — returns without a pass), `redissemination.rs` `choose_redissemination` (FR13 — `None`). **No test covers the ceiling branch** (no test in the crate builds a head near `u32::MAX`).
  - `api/proposer.rs` `post_deviation_header`: `sequence: tip_seq.checked_add(1)?` — returns a `u32::MAX` header for a tip at `u32::MAX − 1` (its doc says "`None` at `u32::MAX`", which no stored tip can be). Its only caller is `build_evidence_block` (test callers only until Epic 8 wires it), whose run bound `tip_seq + 1 ≤ p + H` is computed in `u64` and does not cap at the ceiling. The evidence block it would build is refused by its own Tier 1 (`Tier1Failure::SequenceCeiling`): DEC-403's defect.
  - The builders Epic 8 adds (8.3's ordinary header, the FR71 twin fact block, Epic 9's replay blocks on the proposer's run) take their sequence from these two or from the rule D1 introduces.
- **F2 — six unchecked `+ 1`s, not one.** The reconciliation note names only `api/forward.rs`. The unchecked `sequence() + 1` on a stored entry appears in: `api/forward.rs` `dropped_by_extension`; `api/switch.rs` `twin_held` and `next_toward`; `api/support.rs` (two parent-of-`p` checks); `chain_heads.rs` (the orphan-child check, `x_seq + 1`). Each adds 1 to the sequence of a block already in the block table. No such sequence is `u32::MAX`: every production entry reaches the table through `BlockTable::insert_at`, from exactly three sites, each of which excludes it — `api/admission.rs` `tier1_admit` (after `tier1_gate`'s `SequenceCeiling`, `staged_validation.rs`, checked before linkage), `api/genesis.rs` (literal sequences 0 and 1), and `api/restart.rs` `rebuild_block_tree_from_storage` (skips `sequence == NONE_REF` explicitly). `insert_at` itself only `debug_assert!`s the sentinel; the runtime `BlockTableError::ReservedSequence` check is in `BlockTable::insert`, which production does not call ("mainly tests"). The sums cannot overflow; none of them computes a sequence for a block to be created. The other sites already use `checked_add(1)` equality (`api/proposer.rs`, `api/fact.rs`) or `saturating_add(1)` (`api/mempool_drive.rs` `expire_mempool`, `api/acquisition.rs`, `api/window.rs`, `reconciliation.rs`, `api/duplicate.rs`).
- **F3 — the ceiling also has a trigger side.** FR53 (i): at the ceiling "head-advance is structurally suspended … with no replay obligation or ordinary mempool content forcing it past". A builder that only returns `None` is not enough once 8.3 / 8.4 wire triggers: a creation trigger that stays due while every builder refuses would make the FR46 scheduler return `NextCall::At(now)` again and again (a busy loop at the ceiling). The operating model §7.5 already lists "head below `u32::MAX − 1`" under *Needs*; no 8.3 / 8.4 AC states it.
- **F4 — a Ready chain at the ceiling is buildable end to end.** The W6 window-anchored join (`api/tests/acquisition.rs` `fr2_active_length_is_the_configured_w_not_the_capacity`: `w6_below()` #97–#99, `w6_config_anchor_block` #100, `linked_transfer_block` #101–#105 → Ready) takes every sequence as a parameter (`salted_linked_block`, `w6_config_anchor_block`, `linked_transfer_block`), except `w6_below()`'s fixed 97–99; `w6_clean_block` extends a Ready W6 head at any position, a clean slot included. Shifted by an offset `o ≡ 0 (mod 6)` (keeps every residue mod `W = 6` and `H = 3`, so the clean slots and the window arithmetic behave as in the original), e.g. `o = u32::MAX − 111`, the segment ends at `u32::MAX − 6`; five `w6_clean_block` extensions reach `u32::MAX − 1`, each through `receive_block` with a full window (an FR48 tail drop per extension). A debug test build panics on any `u32` overflow, so this run also checks the FR2 / FR3 / FR4 / FR48 / FR60 / FR14 arithmetic near the ceiling (outline AC1) — something no existing test does.

**Scope.** `moonblokz-blockchain` code and tests; KB rows; a footprint measurement. No wire change, no new RAM state, no configuration change, no chain-types change.

## Acceptance Criteria

1. **One next-sequence rule (FR53 (i), DEC-403, D1).** A pure function in `snake_chain.rs` (D1) returns the next sequence after a tip, `None` when that sequence would be `u32::MAX` (so `None` at tips `u32::MAX − 1` and `u32::MAX`). `next_block` and `post_deviation_header` take their sequence from it and from nothing else; Tier 1's `SequenceCeiling` and the rule name the same ceiling (D1). Its doc names the obligation for every future creation path (8.3's ordinary header, the FR71 fact block, Epic 9's replay blocks): a builder takes its sequence only from this rule. Unit test: the rule at `0`, `u32::MAX − 2` (→ `u32::MAX − 1`), `u32::MAX − 1` and `u32::MAX` (→ `None`).
2. **`post_deviation_header` refuses the ceiling (the DEC-403 defect).** At a tip of `u32::MAX − 1` it returns `None`, so `build_evidence_block` builds nothing; at `u32::MAX − 2` it returns a header at `u32::MAX − 1`. The doc's "`None` at `u32::MAX`" is corrected. Tests: both cases on a direct call (the `api/tests/crediting.rs` `the_post_deviation_header_carries_the_mining_reward` pattern), and, on the ceiling chain (AC4), the header for the head's position is `None`.
3. **The unchecked `+ 1`s stay (D2).** The six sites of F2 are unchanged; the invariant they rely on — a block-table entry's sequence is at most `u32::MAX − 1` — is stated once, on `BlockTable::insert_at` (the one production entry point), naming its three callers and what excludes `u32::MAX` at each (F2); each site's reliance is not commented individually.
4. **A Ready chain at the ceiling, end to end (D4).** A test fixture joins the W6 window-anchored segment shifted to end at `u32::MAX − 6` (F4) and extends it with `w6_clean_block`s through `receive_block` to a head at `u32::MAX − 1`; every step runs in the debug test build (overflow-checked). On that chain:
   - the join reaches Ready and each extension is accepted (the FR48 tail advances with each);
   - `receive_transaction` of an otherwise valid transfer returns `Rejected` (the FR14 ceiling, `next_block`), and the FR15 pass and FR13 choice do nothing (`reevaluate_deferred` returns early; `choose_redissemination` returns `None`) — the first asserted through the public outcome, the other two through their direct calls or the `FR15_PASSES` seam, whichever the code allows without a new seam;
   - a correctly linked, correctly signed child of the head at `u32::MAX` is `Rejected(InvalidEvidence)`, is not stored (no block-table entry, storage slots unchanged) and leaves the head, the tail and every projection unchanged (outline AC3 at the real ceiling, beside the existing unit test `tier1_rejects_sequence_ceiling`);
   - `post_deviation_header` at the head's sequence returns `None` (AC2).
   If the run exposes an overflow anywhere in the join or extension path, that is an FR53 defect inside this story: fix it with widened or saturating arithmetic (the `snake_chain_window_verdict` pattern), record it in Completion Notes, and add the failing step as a regression assertion.
5. **Verification-only ACs (outline ACs 1, 3, 4, 5).** Completion Notes cite, by file and function, where each is built: genesis `sequence 0` (`api/genesis.rs`), the `+1` parent linkage (`blocks.rs` `find_parent`, Tier 1), the Tier 1 refusal before linkage (`staged_validation.rs` `tier1_gate`, test `tier1_rejects_sequence_ceiling`), the absence of wrap handling (no modular comparison anywhere; `snake_chain_window_verdict`'s `u64` widening is correctness without relying on FR53, not wrap support), and determinism (the rule is a pure function of the tip; no clock or PRNG input). No new test for these beyond AC4.
6. **Stale tags removed.** `intake.rs` (`snake_chain_window_verdict` doc: "FR53's `u32::MAX` refusal is Epic 8") and `snake_chain.rs` (module doc: "The `u32::MAX` refusal rule is Story 8.1") are reworded to name what exists (Tier 1's refusal; the rule of AC1); `blocks.rs` `ReservedSequence`'s "FR53 … is expected to keep" is reworded to cite Tier 1. No other comment churn.
7. **The trigger side is owned (D3).** Task 0 adds an AC note to epics.md Stories 8.3 and 8.4: no creation trigger is due and no creation or grace deadline is armed while the rule returns `None` for the active head, so the scheduler never returns `NextCall::At(now)` for creation at the ceiling; each story tests it on AC4's fixture. 8.1 builds no trigger.
8. **Mutation targets (DEC-402 test ledger).** Each mutant is killed by a named test: the rule's ceiling filter removed (`checked_add(1)` alone) → AC1's unit test and AC4's FR14 assertion fail; `post_deviation_header` reverted to `tip_seq.checked_add(1)?` → AC2's test fails; `next_block` bypassing the rule with `saturating_add(1)` → AC4's FR14 assertion fails.
9. **Gates and footprint.** Blockchain under the DEC-255 matrix (`cargo test --lib --no-default-features --features S,block-size-2015` and `cargo clippy --all-targets` with the same features `-- -D warnings`, S ∈ {`schnorr`, `bls-min-sig`, `bls-min-pk`}), `cargo fmt --check`, `cargo +nightly miri test init_` (from inside the repository). `python3 moonblokz-node-rp2040/tools/footprint/footprint.py --scheme S` per scheme on the same path before and after: flash, static RAM, blockchain pool and node peak reported; profiles 1000 / 258 / 211 still fit; any delta explained (expected: none beyond padding — `post_deviation_header` has no production caller yet). DEC-327 gate passes. Gates logged in `story-8-1-review.gates.log` with each repo's head commit.
10. **Knowledge base (Task 0 and completion).** Register rows for the ratified D1–D4; DEC-403's status; operating model I-04 ("partial — intake built; creation ceiling 8.1") and §7.5 step 4 ("partial — …; 8.1, 8.3") updated to what 8.1 built; epics.md: Story 8.1's heading retitled per DEC-403, the D3 notes on 8.3 / 8.4. `operating-model-built-check.py` reports no finding naming 8.1; `terminology-check.py` clean.

## Decisions

All four checked against system-constraints §0.1 (DEC-139): the ratified principles each touches are named; none adds RAM state; event-time information is not involved (the rule is a pure function of the tip).

**D1 — Where the next-sequence rule lives, and what it shares with Tier 1.** **RATIFIED (a)** — Project Lead, 2026-12-03 → DEC-433.
- **(a) A pure function in `snake_chain.rs`** (the FR48–FR53 module of pure parts, whose doc already assigns "the `u32::MAX` refusal rule" to this story), e.g. `pub(crate) fn next_sequence(tip: u32) -> Option<u32>`, with one `pub(crate)` constant for the reserved sentinel that Tier 1's `SequenceCeiling` check (`staged_validation.rs`) also uses, so the creation side and the intake side cannot name different ceilings. `next_block` and `post_deviation_header` call it.
- **(b) A `Blockchain` method in an `api/` child** (`next_sequence_after(&self, idx)`) that reads the entry and applies the rule.
- **(c) A refusal inside chain-types' `BlockBuilder::build_signed`** (a new `BlockError` for `sequence == u32::MAX`).
- **Recommendation: (a).** The rule reads no `Blockchain` field, so DEC-266 puts it in a top-level module of pure parts, and `snake_chain.rs` is FR53's; one constant ties the two halves of FR53 together at zero cost (system constraints §0: no new state, no duplicate logic).
- **Rejected:** (b) — a method for a pure computation, and callers that already hold the tip sequence (`post_deviation_header` takes `tip_seq`) would re-read the entry; (c) — moves a blockchain consensus rule into the type library, still needs the creation-side check before assembly (F3: refusing at the last step leaves the trigger due), and is a second definition of the ceiling.

**D2 — The six unchecked `+ 1`s on stored entries (F2).** **RATIFIED (a)** — Project Lead, 2026-12-03 → DEC-434.
- **(a) Keep them**; state the invariant once, on `insert_at` (a block-table entry's sequence is at most `u32::MAX − 1`, by its three callers: Tier 1, genesis, the restart rebuild's skip).
- **(b) Route each through the rule**, with a `None` branch at each site.
- **(c) `checked_add(1).expect(…)`** at each site.
- **Recommendation: (a).** None of them computes the sequence of a block to be created — each relates a stored block to its child — and none can overflow (F2). DEC-325 removed defensive branches no input reaches, naming the rule that excludes them; (b) would add six such branches.
- **Rejected:** (b) — six unreachable `None` branches against DEC-325, more flash, and a rule meant for creation applied to parent/child relations; (c) — six panics on a path that cannot fail, each a new panic site in the `no_std` binary.

**D3 — The trigger side of the ceiling (F3).** **RATIFIED (a)** — Project Lead, 2026-12-03 → DEC-435.
- **(a) Assign it to 8.3 / 8.4 by an AC note now**: no creation trigger is due and no creation or grace deadline is armed while the rule returns `None` for the active head; tested on AC4's fixture when the triggers exist.
- **(b) Leave it implicit**: builders return `None`, the triggers follow later stories' judgment.
- **(c) Build a trigger stub in 8.1.**
- **Recommendation: (a).** FR53 (i)'s "structurally suspended" is a property of the trigger, not only of the builder; a builder-only refusal turns the ceiling into an FR46 busy loop once 8.4's scheduler exists. The fixture 8.1 builds (D4) is what those stories test on.
- **Rejected:** (b) — the busy loop is found (or not) by the 8.4 author; (c) — a trigger stub with no caller (system constraints §0: no speculative API).

**D4 — How the ceiling is tested.** **RATIFIED (a)** — Project Lead, 2026-12-03 → DEC-436.
- **(a) An end-to-end ceiling chain** (F4): the W6 window-anchored join shifted by `o ≡ 0 (mod 6)` to end at `u32::MAX − 6`, extended through `receive_block` to `u32::MAX − 1`; the FR14, FR13, FR15, Tier 1 and `post_deviation_header` assertions on it (AC4), plus unit tests of the rule and of `post_deviation_header` (AC1, AC2).
- **(b) State surgery**: `plant` a block-table entry at `u32::MAX − 1` and point `active_chain_head_idx` at it (the `fixtures.rs` `plant` pattern).
- **(c) Unit tests only** (the rule and `post_deviation_header` on literal tips).
- **Recommendation: (a).** It is the only option that reaches `next_block`'s three callers through real state and the only one that runs the join, the window arithmetic and the tail drop near `u32::MAX` under overflow checks — outline AC1's "simple unsigned ordering" verified, not asserted. The fixture costs one helper (an offset parameter on the W6 segment builder) and is the one 8.3 / 8.4 reuse (D3).
- **Rejected:** (b) — a head without a window, tail or projections behind it: `next_block` alone is reached, the FR13 / FR15 / Tier 1 assertions test a state no node can be in; (c) — leaves `next_block`'s ceiling branch reachable only by inspection, as today.

## Tasks / Subtasks

- [x] **Task 0 — KB PR (after ratification)** (`moonblokz-info`, branch `story-8-1-sequence-ceiling`, draft PR #110)
  - [x] Register rows DEC-433..436 for D1–D4 (draft rows in Dev Notes); DEC-403's status cell unchanged until completion.
  - [x] epics.md (workspace `_bmad-output`, not in git): Story 8.1's heading retitled "Sequence Ceiling on Every Creation Path (FR53)"; a note under 8.1 citing DEC-433..436 (this story file's ACs supersede the outline); the D3 AC notes under Stories 8.3 and 8.4.
- [x] **Task 1 — The rule (AC1, D1)** — `snake_chain.rs`: the function and the shared constant, with its doc naming every creation path's obligation; `staged_validation.rs` `tier1_gate` uses the constant; the unit test.
- [x] **Task 2 — The callers (AC1, AC2)** — `api/transaction_intake.rs` `next_block` and `api/proposer.rs` `post_deviation_header` take the rule; `post_deviation_header`'s doc corrected; AC2's direct-call tests.
- [x] **Task 3 — The invariant and the stale tags (AC3, AC6, D2)** — the one invariant statement; `intake.rs`, `snake_chain.rs`, `blocks.rs` wording.
- [x] **Task 4 — The ceiling fixture and its tests (AC4, D4)** — an offset parameter on the W6 window-anchored segment (keep the existing callers byte-identical: offset 0 reproduces #97–#105); the extension to `u32::MAX − 1`; AC4's assertions; any overflow found → fixed in scope, recorded (AC4).
- [x] **Task 5 — Mutation run (AC8)** — the three mutants, back up and byte-compare the mutated sources, restore with a fresh mtime; `cargo test` without `-q`; record killed-by test names.
- [x] **Task 6 — Gates and footprint (AC9)** — the DEC-255 matrix, fmt, Miri `init_`, footprint before / after per scheme on the same path; `story-8-1-review.gates.log`.
- [x] **Task 7 — Completion (AC5, AC10)** — verification citations (AC5); test ledger (DEC-402); KB completion rows (operating model I-04, §7.5 step 4; DEC-403 status "· 8.1"); `operating-model-built-check.py` and `terminology-check.py` clean; blockchain draft PR; story → review.

### Review Findings

Code review 2026-12-03 (patches applied 2026-12-04): three layers (Blind Hunter on the diff only; Edge Case Hunter with project access; Acceptance Auditor against this file and the logs) over blockchain #59 (`b10ac23`), KB #110 (`34cd398`) and the epics.md change. No acceptance criterion violated; no runtime defect found. 0 decision, 12 patch, 0 defer, 7 dismissed.

- [x] [Review][Patch] P1 — DEC-434 and the epics.md 8.1 note list "six" unchecked `+ 1`s; production has eleven on stored-entry sequences (also `api/forward.rs` `judge_head_extension`, `api/window.rs` `window_tail_sequence`, `api/evidence.rs` `evidence_members`, `api/proposer.rs` `ranked_subgroup` and the run-bound check). The `insert_at` invariant covers all; make the KB list complete. (auditor, edge) [moonblokz-decision-register.md DEC-434; epics.md] — fixed (moonblokz-info `6949506`; epics.md 8.1 note)
- [x] [Review][Patch] P2 — the Completion Notes cite "Rustdoc: 11 warnings before and after", which the gates log does not hold (DEC-402: gate figures only from the log); log the rustdoc run before and after. (auditor) [story-8-1-review.gates.log] — fixed (`story-8-1-review.gates.log` rerun at `97087dd` with the rustdoc count on `main` and the branch)
- [x] [Review][Patch] P3 — the `u32::MAX` child test asserts only `Rejected(InvalidEvidence)`, which every Tier 1 failure maps to, and no mutant removes Tier 1's `SequenceCeiling` check: assert the Tier 1 reason (`tier1_gate` → `SequenceCeiling`) for the same child, and add mutant M4 (the check removed) to the run. (blind, edge) [src/api/tests/window.rs `a_linked_block_at_the_sequence_ceiling_is_refused_unstored`] — fixed (moonblokz-blockchain `97087dd`; M4 in `story-8-1-review.mutation.log`)
- [x] [Review][Patch] P4 — the FR15 test's "below" case cannot tell a promotion from a removal: assert the entry is still held and no longer Deferred; also assert the due flag is consumed at the ceiling (`reevaluate_if_due` takes it, so no FR15 busy loop). (blind) [src/api/tests/window.rs `fr15_judges_nothing_at_the_sequence_ceiling`] — fixed (moonblokz-blockchain `97087dd`)
- [x] [Review][Patch] P5 — `SEQUENCE_CEILING` (`snake_chain.rs`) and `NONE_REF` (`blocks.rs`) are the same value with nothing tying them, while DEC-434's invariant needs both: one compile-time `assert!(SEQUENCE_CEILING == NONE_REF)` (no binary cost). (blind) [src/snake_chain.rs] — fixed (moonblokz-blockchain `97087dd`)
- [x] [Review][Patch] P6 — comments: the `Tier1Failure::SequenceCeiling` doc line is unwrapped past 100 columns; `w6_ready_on_segment_at` still says "#106 drops … #100" for any base; `next_sequence`'s doc names only a tip of `u32::MAX − 1` for `None` (also `u32::MAX`). (blind, auditor) [src/staged_validation.rs; src/api/tests/window.rs; src/snake_chain.rs] — fixed (moonblokz-blockchain `97087dd`)
- [x] [Review][Patch] P7 — the epics.md 8.1 note says the join is "shifted to `u32::MAX − 1`"; it is shifted to end at `u32::MAX − 6` and extended to `u32::MAX − 1`. (blind) [epics.md] — fixed (epics.md 8.1 note)
- [x] [Review][Patch] P8 — DEC-403's and DEC-433's status "in force; built (8.1)" hides that the rule binds builders not yet written: "in force; built (8.1); each later builder takes it (8.3, Epic 9)". (blind) [moonblokz-decision-register.md] — fixed (moonblokz-info `6949506`)
- [x] [Review][Patch] P9 — the ceiling chain's doc and the Completion Notes claim "no overflow anywhere in the FR2 / FR3 / FR4 / FR48 / FR60 arithmetic", but the join goes through `tier1_admit` + `drive_dominant_chain_acquisition` (not `receive_block`'s intake), and the switch, support, evidence-builder, restart and orphan-resolution paths are not reached near the ceiling: state exactly what the run covers (the eleven sites are covered by the invariant, not by the run). (auditor, edge) [src/api/tests/window.rs; story Completion Notes] — fixed (moonblokz-blockchain `97087dd` test doc; Completion Notes)
- [x] [Review][Patch] P10 — the refusal test compares blocks, chain heads, node info, votes, head and tail; add the remaining derived state the comparison can reach cheaply (branch value, circulating currency) so "every projection unchanged" holds as AC4 states. (auditor) [src/api/tests/window.rs] — fixed (moonblokz-blockchain `97087dd`)
- [x] [Review][Patch] P11 — the mutation log records kills but not the mutant patches or the restore check per mutant; log each mutant's old → new text and the byte-compare / fresh-mtime restore. (auditor) [story-8-1-review.mutation.log] — fixed (`story-8-1-review.mutation.log` rerun at `97087dd`)
- [x] [Review][Patch] P12 — the positive half of AC2 (a header at `u32::MAX − 1` on a real head of `u32::MAX − 2`) is checked only on a planted tip: assert it on the ceiling chain too. (blind) [src/api/tests/window.rs] — fixed (moonblokz-blockchain `97087dd`)
- [x] [Review][Patch] `seq + 1 == NONE_REF` could match an empty slot at a head of `u32::MAX − 1` — dismissed: no site uses the sum as a lookup key over empty slots; `BlockTable::find` skips empty slots, `ancestor_at` walks only stored entries' parent links, and the other sites compare it with a stored sequence, which is never `u32::MAX`. (blind)
- [x] [Review][Patch] FR14 / FR13 tests assert bare outcomes; the `next_block` change is a refactor — dismissed: the paired below-ceiling cases and mutants M1 / M3 show each outcome depends on the ceiling; AC4 asked for the test of the untested branch. (blind)
- [x] [Review][Patch] `post_deviation_header` reads the head's chain info before the ceiling check — dismissed: no observable effect, and the ceiling is unreachable in practice; reordering adds churn for nothing. (blind)
- [x] [Review][Patch] the ceiling chain is built about seven times — dismissed: the whole suite takes 1.2 s (schnorr) to 9.6 s (bls-min-pk) per the gates log. (blind)
- [x] [Review][Patch] no pointer comment at each unchecked `+ 1` site — dismissed: DEC-434 (D2) ratified one statement on `insert_at`, not per-site comments. (blind)
- [x] [Review][Patch] extensions are not all `w6_clean_block`s as AC4's text says — dismissed: FR48 requires the FR49 / FR50 replays at `+ 6` / `+ 8`; the Completion Notes say so. (auditor)
- [x] [Review][Patch] `expire_mempool` computes `s = h.saturating_add(1)` without `next_sequence` — dismissed: it creates no block (DEC-433 binds creation paths); at a head of `u32::MAX − 1` it expires against the saturated bound `u32::MAX`, and FR14 already refuses every transaction there, so nothing it removes could ever be included. (edge)

## Dev Notes

### Code map (cite by file and function, DEC-266)

| Where | What | 8.1 action |
|---|---|---|
| `snake_chain.rs` | FR48–FR53 pure parts; module doc names 8.1 | the rule + constant (D1); doc reworded (AC6) |
| `staged_validation.rs` `tier1_gate` | `block.sequence() == u32::MAX` → `Tier1Failure::SequenceCeiling`; test `tier1_rejects_sequence_ceiling` | use the shared constant; test unchanged |
| `api/transaction_intake.rs` `next_block` | `checked_add(1).filter(!= u32::MAX)`; FR14 `Rejected` at the ceiling | call the rule |
| `api/mempool_drive.rs` `reevaluate_deferred`, `api/redissemination.rs` `choose_redissemination` | `next_block` callers | none; asserted on the ceiling chain |
| `api/proposer.rs` `post_deviation_header` | `tip_seq.checked_add(1)?` — the defect | call the rule; doc |
| `api/proposer.rs` `build_evidence_block` | only caller of `post_deviation_header` (test callers) | none |
| `api/forward.rs` `dropped_by_extension`, `api/switch.rs` `twin_held` / `next_toward`, `api/support.rs` (2), `chain_heads.rs` | unchecked `+ 1` on stored entries | keep (D2) |
| `blocks.rs` `BlockTableError::ReservedSequence` | `NONE_REF == u32::MAX` sentinel; relies on FR53 | doc reworded (AC6); invariant statement (AC3) |
| `intake.rs` `snake_chain_window_verdict` | `u64`-widened FR60 / FR58 sums; stale "is Epic 8" | doc reworded (AC6) |
| `api/mod.rs` `NO_OPEN_RUN`, `approval.rs` `NONE_SEQ`, `chain_heads.rs` empty slot | other `u32::MAX` sentinels relying on FR53 | none |

### Test fixtures (AC4)

- `api/tests/fixtures.rs`: `w6_below()` (fixed #97–#99, `salted_linked_block`), `w6_horizon_block()`, `w6_config_anchor_block(seq, prev)`, `linked_transfer_block(seq, prev)` (its node transfer anchors at `seq − 1` via `saturating_sub`), `w6_clean_block(seq, prev, vote)` (anchors at `seq − 1`, valid at any position of a Ready W6 head), `w6_storage()` (14 slots), `extend_active_head`, `plant`.
- The join sequence to copy: `api/tests/acquisition.rs` `fr2_active_length_is_the_configured_w_not_the_capacity` (W = 6, H = 3; a window-anchored join needs `W + H = 9` blocks, DEC-177).
- Offset arithmetic: `u32::MAX ≡ 3 (mod 6)`, so `o = u32::MAX − 111 ≡ 0 (mod 6)`; the segment's #97 becomes `u32::MAX − 14`, #105 becomes `u32::MAX − 6`; extensions at `u32::MAX − 5 … u32::MAX − 1`. The clean slots `s ≡ H − 1 (mod H)` fall where they fall in the original (residues preserved). `w6_below()` needs the offset too (or a parameterized twin); keep the existing callers unchanged.
- Storage: W6Storage's 14 slots hold the 9-block join; five extensions add five blocks while the tail advances and the horizon releases — verify the slot count suffices (the lazy release of Story 6.14), or use a larger test storage.
- Inbound `u32::MAX` child: build it like `w6_clean_block` at `u32::MAX` on the head's hash (the builder does not refuse it — D1 (c) rejected), so the refusal is Tier 1's.
- Memory notes: test fixture traps (`reference_moonblokz_blockchain_test_fixture_traps`): a new test block that comes back `Rejected(InvalidEvidence)` — debug with `tier1_gate` / `step_reason`; fix an invalid fixture, never the code (DEC-393).

### Draft register rows (Task 0, after ratification)

- **DEC-433** (D1, RATIFIED (a) 2026-12-03): FR53's next-sequence rule is one pure function in `snake_chain.rs` with the ceiling constant Tier 1 also uses; every creation path takes its sequence from it. Rejected: a `Blockchain` method; a chain-types builder refusal.
- **DEC-434** (D2, RATIFIED (a) 2026-12-03): the unchecked `+ 1` on a stored entry's sequence stays (six sites); the invariant "an entry's sequence ≤ `u32::MAX − 1`" is stated once. Rejected: routing each through the rule (DEC-325's unreachable branches); `expect` panics.
- **DEC-435** (D3, RATIFIED (a) 2026-12-03): at the ceiling no creation trigger is due and no creation or grace deadline is armed; 8.3 / 8.4 own and test it. Rejected: leaving it implicit (an FR46 busy loop); a trigger stub in 8.1.
- **DEC-436** (D4, RATIFIED (a) 2026-12-03): the ceiling is tested on a real window-anchored Ready chain ending at `u32::MAX − 1`, which 8.3 / 8.4 reuse. Rejected: state surgery; unit tests only.

### Knowledge-base scope (operating model rows for FR53 / 8.1)

- Invariant catalog **I-04** "No block has `sequence == u32::MAX`; creation stops at `u32::MAX − 1`" — FR53; Tier 1; creator side — "partial — intake built; creation ceiling 8.1" → built (8.1) for the rule and its callers, with the trigger side owned by 8.3 / 8.4 (D3).
- **I-03** (`+1` linkage, built 4.4 / 5.4) — unchanged, cited by AC5.
- **§7.5 Block Creation**, *Needs* "head below `u32::MAX − 1`" (unchanged) and step 4 "Header: next sequence (refused at `u32::MAX` on every creation path, DEC-403) … — partial — the FR70 signature preimage built (6.12); 8.1, 8.3" → the next-sequence rule built (8.1); remaining 8.3.
- Decision register: DEC-403 status "in force · 8.1" → built in 8.1; DEC-433..436.
- No PRD change (FR53 already states (i) and (ii)); no architecture change (§4 table lists `snake_chain.rs` as FR48–FR53).
- Deferred-work: no item is owned by 8.1 (Epic 8 triage: "8.1: none in this file").

### Previous story intelligence (12.4, 12.3, Epic 7)

- 12.4 touched `api/admission.rs` `tier1_admit` (`persist(idx, block, flag)`), the storage API (`save_block(idx, block, flag)`, `read_block_into` → `Result<bool, …>`), and test doubles; any new test storage must implement the flagged API. The feature is `block-size-2015` (DEC-425).
- Test ledger (DEC-402) is mandatory from Epic 8 on: every AC test bullet and mutation target mapped to a test name or listed under **Not built** with its deferred-work entry; gate figures only from `story-8-1-review.gates.log`.
- Mutation runs: back up and byte-compare mutated sources; restore with a fresh mtime (`cp` not `copy2`); never trust a killed run without the test name; parse `cargo test` without `-q`. The Bash tool is zsh: run multi-flag cargo loops under `bash -c`.
- Footprint: compare in the same checkout path; equal function sizes plus a `.text` delta = padding; never edit a path-dep crate while measuring.
- Workflow: no worktree; per-story branch `story-8-1-sequence-ceiling` off `main` in each touched repo; draft PRs against `main` (never stacked); the KB PR first (Task 0).

### References

- PRD FR53 (`moonblokz-info/moonblokz-blockchain-prd.md`), FR14, FR45, FR46; FR index row FR53.
- Decision register DEC-403 (E8-1), DEC-325, DEC-266, DEC-139, DEC-255, DEC-402, DEC-422.
- epics.md Epic 8 header, "Epic-start reconciliation (2026-12-01)", Story 8.1 and its reconciliation notes, Stories 8.3 / 8.4 (D3 notes).
- Operating model I-03, I-04, §7.5.
- `_bmad-output/project-context.md` (story-file conventions, test ledger, citing code).

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), Claude Code.

### Debug Log References

- `story-8-1-review.gates.log` (workspace root): rerun after the code review at heads blockchain `97087dd`, info `6949506`, node-rp2040 `1d0993c` (main, measurement only).
- `story-8-1-review.mutation.log`, `story-8-1-review.footprint.json` (workspace root).
- Probe before the AC4 tests (removed): the same node-#0 self-transfer is `AcceptedToMempool` at a head of `u32::MAX − 2` and `Rejected` at `u32::MAX − 1`; FR13 chose nothing with a fee-1 entry (below the head block's fee per byte), so the FR13 test uses twice the block's fee.

### Completion Notes List

- 2026-12-03 — create-story: ultimate context engine analysis completed — comprehensive developer guide created. F1–F4; D1–D4 recommended.
- 2026-12-03 — D1–D4 RATIFIED (a) by the Project Lead → DEC-433..436; dev-story starts with Task 0.
- **Built.** `snake_chain.rs` `SEQUENCE_CEILING` and `next_sequence` (D1); `staged_validation.rs` `tier1_gate` uses the constant; `api/transaction_intake.rs` `next_block` and `api/proposer.rs` `post_deviation_header` call the rule — the DEC-403 defect is fixed. The invariant behind the eleven stored-entry `+ 1`s (listed in DEC-434) is stated once, on `blocks.rs` `BlockTable::insert_at` (D2); while checking it, create-story's first draft cited `BlockTableError::ReservedSequence`, which only the test-side `insert` checks — corrected before ratification (production enters through `insert_at` from `tier1_admit`, genesis and the restart rebuild). Stale tags reworded in `intake.rs` (`snake_chain_window_verdict`), `snake_chain.rs` (module doc), `blocks.rs` (`ReservedSequence`).
- **AC4 — no overflow found on the paths the run reaches.** The join and five extensions to `u32::MAX − 1` (an FR49 replay at `CEILING_BASE + 6`, an FR50 balance replay at `+ 8`, clean blocks otherwise — the existing `w6_extension` pattern) run under the debug build's overflow checks with no panic; the window is asserted at each step. Reached near the ceiling: Tier 1 and the FR3 pass over the join (`api/admission.rs` `tier1_admit`, `drive_dominant_chain_acquisition`), and `receive_block`'s intake, forward extension and FR48 tail drop for the extensions. Not reached: a chain switch, support evaluation, the evidence builder, the restart rebuild, orphan resolution — their stored `sequence + 1`s rest on the `insert_at` invariant (DEC-434), not on this run (review P9). No FR53 defect beyond DEC-403's.
- **Fixture.** `api/tests/fixtures.rs` `w6_below_under(base)` and `api/tests/window.rs` `w6_ready_on_segment_at(base, last)`, `w6_extension_at(base, …)`; the old names call them with 100, so the 28 existing `window` tests (and the other `w6_below` callers) see identical blocks. Ceiling helpers: `CEILING_BASE = u32::MAX − 11` (≡ 100 mod 6), `w6_extended_to(head)`, `ceiling_transfer(anchor, fee)`.
- **AC5 — verification-only, where each is built.** Genesis `sequence 0`: `api/genesis.rs` `genesis_block_zero` (block #1 at 1: `genesis_block_one`). The `+1` linkage: `blocks.rs` `BlockTable::find_parent` (parent looked up at `sequence − 1` by `previous_hash`), used by `api/admission.rs` `tier1_admit` and `api/restart.rs` `rebuild_block_tree_from_storage`. Tier 1 refusal before linkage: `staged_validation.rs` `tier1_gate` (`SequenceCeiling` right after the version check), test `tier1_rejects_sequence_ceiling`, and end to end `a_linked_block_at_the_sequence_ceiling_is_refused_unstored`. No wrap handling: no modular sequence comparison in the crate; `intake.rs` `snake_chain_window_verdict` widens to `u64` for correctness, not wrap support. Determinism: `next_sequence` is a pure function of the tip (no clock, no PRNG).
- **Test ledger (DEC-402).**
  - AC1 unit test → `snake_chain::tests::next_sequence_stops_below_the_ceiling`.
  - AC2 direct calls → `api::tests::proposer::the_post_deviation_header_stops_below_the_sequence_ceiling`; on the ceiling chain (a header at `u32::MAX − 1` on a head of `u32::MAX − 2`, none at `u32::MAX − 1`) → `api::tests::window::the_ceiling_chain_reaches_the_last_sequence`.
  - AC4 join and extensions to `u32::MAX − 1`, Ready, tail advancing → `the_ceiling_chain_reaches_the_last_sequence` (window asserted per step in `w6_extended_to`).
  - AC4 FR14 `Rejected` → `fr14_rejects_every_transaction_at_the_sequence_ceiling` (paired with `AcceptedToMempool` at `u32::MAX − 2`).
  - AC4 FR15 no pass → `fr15_judges_nothing_at_the_sequence_ceiling` (through `reevaluate_if_due` with the due flag; paired with the promotion at `u32::MAX − 2`, where the entry stays held and is no longer Deferred; the due flag is consumed at the ceiling as below it; no new seam).
  - AC4 FR13 `None` → `fr13_chooses_nothing_at_the_sequence_ceiling` (direct `choose_redissemination`; paired with a choice at `u32::MAX − 2`).
  - AC4 the `u32::MAX` child `Rejected(InvalidEvidence)` for Tier 1's reason (`tier1_gate` → `Tier1Failure::SequenceCeiling`), unstored, state unchanged → `a_linked_block_at_the_sequence_ceiling_is_refused_unstored` (slots, block table, chain heads, node info, votes, head, tail, active branch value, circulating currency compared with an identical node that never saw it).
  - AC4 `post_deviation_header` `None` at the head → `the_ceiling_chain_reaches_the_last_sequence`.
  - AC8 mutants (`story-8-1-review.mutation.log`): M1 the rule's filter removed → killed by 6 (`next_sequence_stops_below_the_ceiling`, the proposer test, `the_ceiling_chain_reaches_the_last_sequence`, FR14, FR15, FR13 tests); M2 `post_deviation_header` reverted to `checked_add(1)?` → killed by 2 (the proposer test, `the_ceiling_chain_reaches_the_last_sequence`); M3 `next_block` with `saturating_add(1)` → killed by 3 (FR14, FR15, FR13 tests); M4 Tier 1's `SequenceCeiling` check removed → killed by 2 (`a_linked_block_at_the_sequence_ceiling_is_refused_unstored`, `tier1_rejects_sequence_ceiling`). Run at `97087dd`; each mutant's old → new text and its restore (byte-identical, fresh mtime) are in the log.
  - **Not built:** none.
- **Gates (from `story-8-1-review.gates.log`, at `97087dd`).** `cargo test --lib` 758 passed, 1 ignored (pre-existing) under schnorr, bls-min-sig and bls-min-pk (main: 751; +7 tests); clippy `--all-targets -D warnings` clean ×3; `cargo fmt --check` clean; Miri `init_` 6 passed; rustdoc `--document-private-items` (schnorr) 11 warnings on `main` and on the branch (none from this change).
- **Footprint (AC9).** `footprint.py --json` per scheme, same path, before = blockchain `main` `455fb70`, after = `97087dd` (summary at the end of the gates log): every measurement identical (schnorr flash 147 916 / static 136 736 / pool 120 512 / peak 29 664; bls-min-sig 221 328 / 114 712 / 98 488 / 46 808; bls-min-pk 217 128 / 101 336 / 85 112 / 58 016); `max_nodes_fit` 1406 / 445 / 524 ≥ the profiles 1000 / 258 / 211; `vm_mnemonics` empty (DEC-327).
- **KB (AC10).** `moonblokz-info` #110: DEC-433..436 (DEC-434 lists the eleven stored-entry `+ 1` sites; DEC-403 / DEC-433 status "in force; built (8.1); each later builder takes the rule · 8.3, Epic 9", review P1 / P8) (DEC-435 in §3 beside the Epic 8 creator rows, the others after DEC-403); completion: operating model I-04 and §7.5 step 4, DEC-434 / 436 → "in force; built (8.1)", DEC-435 stays "· 8.3, 8.4". epics.md: 8.1 retitled, create-story decision note, DEC-435 AC notes under 8.3 and 8.4. `operating-model-built-check.py` 0 findings; `terminology-check.py` 0 findings.

### File List

- `moonblokz-blockchain` (branch `story-8-1-sequence-ceiling`, draft PR #59): `src/snake_chain.rs`, `src/staged_validation.rs`, `src/api/transaction_intake.rs`, `src/api/proposer.rs`, `src/blocks.rs`, `src/intake.rs`, `src/api/tests/fixtures.rs`, `src/api/tests/proposer.rs`, `src/api/tests/window.rs`.
- `moonblokz-info` (branch `story-8-1-sequence-ceiling`, draft PR #110): `moonblokz-decision-register.md`, `moonblokz-blockchain-operating-model.md`.
- Workspace (not in git): `_bmad-output/planning-artifacts/epics.md`, `_bmad-output/implementation-artifacts/sprint-status.yaml`, this story file, `story-8-1-review.gates.log`, `story-8-1-review.mutation.log`, `story-8-1-review.footprint.json`.

### Change Log

- 2026-12-03 — create-story; D1–D4 ratified (DEC-433..436).
- 2026-12-03 — dev-story: the FR53 next-sequence rule on every creation path, the `post_deviation_header` ceiling defect fixed, the ceiling chain and its tests; gates and footprint clean; status → review.
- 2026-12-04 — code review: 12 patches applied (blockchain `97087dd`, moonblokz-info `6949506`, epics.md, gates and mutation logs rerun), 7 dismissed; status → done.
