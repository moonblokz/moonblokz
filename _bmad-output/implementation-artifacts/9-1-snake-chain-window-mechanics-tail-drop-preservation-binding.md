# Story 9.1: Snake_chain Window Mechanics & the Tail-Drop Preservation Binding (FR48)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **Read "Ratified Decisions" and "What does not exist" before starting.** This story runs **ahead of Epic 6** (Epic 5 retro Decision 1). It is the first story after the Epic 6 epic-start reconciliation pass (2026-10-09). That pass found that the original `epics.md` ACs assumed two things that do not exist: an FR3-initialized tail and a Ready-state head-extension path. The ACs below are the reconciled version (`epics.md` → Story 9.1, rewritten the same day). The forward-extension driver that will call this story's window-advance step is **Story 6.0**, the next story.
>
> **Baseline:** `moonblokz-blockchain` `main` at `1496b76` (storage-backend fix merged on top of Story 5.12). `cargo test --lib` = **226** at the end of Epic 5 (retro §1). Re-measure before starting and record the count and the clippy warning count.

## Story

As a blockchain-module developer,
I want the FR48 bounded-window mechanism, made of:
- the `S_tail` derivation at every point the active head is established,
- the window-advance / tail-release step,
- the live FR60 window,
- the tail-drop classification and preservation-binding decision,

so that the active chain is bounded at length `W` at every instant and no tail block is ever dropped before its essential state has been preserved (FR48). `W` is the chain-configured window read through the configuration handle (Story 5.11), never the `SNAKE_CHAIN_LENGTH_MAX` capacity.

## Acceptance Criteria

**AC1 — The tail index is live and established wherever the active head is.**
- The dead `_snake_chain_tail_idx` (`api.rs:666`) becomes `snake_chain_tail_idx`, with `NONE_REF` meaning "no window". Today it is written only at construction, with `0`, at `api.rs:849` and `:889`, and `0` is a real slot index. Initialize it to `NONE_REF` in both constructors and update the two construction tests (`api.rs:4601-4623`, `:4674-4710`).
- Every site that leaves the node **Ready with an active head** establishes the tail:
  - `process_genesis`: active head = block #1 at `api.rs:1156`; the tail is block #0.
  - The Processing→Ready promotion: `promote_candidate_active`, `api.rs:3397-3414`, called at `api.rs:2151` and `:2161`.
- Establishment rule: `S_tail = max(anchor_seq, S_head − W + 1)`, i.e. the head's ancestor at depth `min(W − 1, distance to the anchor)`. Find it with a pure `parent_ref` walk; no storage reads.
- Every site that clears or resets the active head also clears the tail (`NONE_REF`):
  - FR5 recovery, `api.rs:2569`/`:2578`;
  - the `delete_subtree_with_followup` clear, `api.rs:3756-3760`;
  - the restart rebuild, `api.rs:1672`/`:1680`;
  - the Tier-1 genesis anchor, `api.rs:1940`.
- None of the reset sites is in Ready afterwards. A test asserts tail == `NONE_REF` whenever the phase is not Ready.

**AC2 — Bootstrap growth phase.**
While the active chain is genesis-anchored and shorter than `W`, the tail stays at block #0: nothing is released and no classification runs. `process_genesis` lands here whenever `W > 2` (true on every harness). Edge case: `W ≤ 2` is legal (acceptance check 7 only demands `W ≥ 1`), and then genesis is already at length `W`. `W = 1` would put the tail at block #1 and release block #0, the chain-config replay of which is FR49's business. Add a test for `W = 2` (tail #0, nothing released). For `W = 1`, either test it or record it as a known edge in the Completion Notes; do not silently special-case it.

**AC3 — Ready entry on a segment longer than `W` releases the excess.**
FR2 accepts a segment `≥ W`, and a restart can hold more. When the promoted segment is longer than `W`, the active-chain blocks below `S_tail` are released by the **same release step** as a steady-state advance (AC5). The node therefore enters Ready holding exactly the `W`-long active chain (plus `R = 0` retained blocks, AC9). Every such release is preceded by AC7's classification. No obligation can be met retroactively at Ready entry, so obligated blocks below `S_tail` are released too (Ratified Decision 4, ratified 2026-10-10).

**AC4 — FR60 goes live.**
- In Ready, `active_snake_chain_window()` (`api.rs:3595-3602`) returns `Ok((S_tail, S_head))`, read from the two indices' `sequence()`. The `SnakeChainWindowError::NotYetDerived` variant and its docs (`api.rs:259-266`, `:3585-3594`) are removed.
- The FR60 `OutOfWindow` path (`intake.rs:155-175`) is now reachable in production. `S_tail ≤ S_head` always holds; `snake_chain_window_verdict` relies on it.
- Tests:
  - An existing injected-window FR60 test still passes through the real path. Replace the injection seam if it no longer has a reason to exist (deferred-work D6).
  - A block `≥ S_head + W` is `OutOfWindow`.
  - A block `< S_tail` is `OutOfWindow`.

**AC5 — The window-advance / tail-release step (`snake_chain.rs`).**
- *Amended 2026-10-17 (Project Lead, DEC-125, DEC-126):* a side branch forked at the dropped block is **deleted whole** with `delete_subtree_with_followup` before the block is freed, not turned into a Stored root, and only the new tail is unlinked. At the end of the step, every Stored fragment whose lowest block's missing parent is at or below `S_tail` is deleted whole as well. The bullets below are the original text.
- Advancing the head by one block past length `W` advances the tail by one block **in the same step**.
- The dropped block is released (Ratified Decision 2):
  1. `is_on_active_chain` is cleared.
  2. The slot is freed with the ordinary lazy `BlockTable::delete` (`blocks.rs:778-790`; Ratified Decision 3).
  3. **Every surviving child** of the dropped block gets `parent_ref = NONE_REF`.
- After the release:
  - The new `S_tail` block stays on the active chain. It is the root of the active chain now, and its head must **not** schedule parent recovery for the dropped hash.
  - A side branch forked at the dropped block becomes a Stored root. Its `missing_parent_hash` is the dropped block's hash, which is in hand at release time (deferred-work D39 / D41).
- This is the first deletion whose delete-set is **not** closed under the child relation. It is a dedicated step, **not** `delete_subtree_with_followup`, and `chain_heads::on_blocks_deleted`'s assumptions (`chain_heads.rs:861-880`) must be checked against it (see Dev Notes).
- The production callers are the AC3 Ready-entry release (this story) and the Story 6.0 forward-extension driver (next story). Tests drive the step directly.

**AC6 — Side heads below the new tail are reclassified explicitly.** *Amended 2026-10-17 (DEC-125):* such a branch is deleted at the tail advance (FR58), so no Connected → Stored demotion arises, and the test pins the deletion.
When a tail advance leaves a side head's connection point below the new `S_tail`, its `chain_heads` classification is recomputed. Connected → Stored is now reachable, which reopens the Story 5.5 "demotion is unreachable" premise (`chain_heads.rs:754-761`; deferred-work `[CLOSED]` demotion entry). A test pins the outcome, and the stale comment is rewritten. Eviction of such heads is FR57 / Story 9.6 and stale reclamation is Story 9.7; neither is done here.

**AC7 — Tail-drop classification.**
- The dropping tail block classifies as exactly one of `{None, ChainConfig, SeedSource, Utxo}`:
  - **ChainConfig (FR49):** from the payload-type bits cached in `BlockEntry.flags` (`blocks.rs:190-200`). No storage read.
  - **SeedSource (FR50):** some registered node's `node_info.seed_source_idx` equals the tail slot (`node_info.rs:28`, O(`MAX_NODES`)). Add one minimal `pub(crate)` query for this, not a getter for the array.
  - **Utxo (FR51):** the block has an output whose spent bit is still clear. This needs one storage read for the output count (pattern: `spent_bits::resolve_utxo_bit`, `spent_bits.rs:35-57`).
- The categories are checked in a **fixed, documented order**. Single-block conservation (FR48 + the Tier-1 registration/complex mutual exclusivity) says at most one applies. The function returns the first match and must not depend on a `debug_assert!` for correctness (retro §3.5).
- A storage read failure is **not** "no obligation". It must surface as an error so the caller cannot advance (retro §3.5: a local I/O failure must never count against a valid block, or here, release an unpreserved one).
- The inputs are correct as of the FR3 snapshot. Keeping them current after Ready is Story 7.2.

**AC8 — The binding decision (pure function).**
Given the classification and a prospective head extension (its payload type, plus whether it carries a zero-input complex transaction, read from the block view), the decision is one of:
- **(a)** no obligation → **Advance**;
- **(b)** obligation, and the extension is the matching replay kind (chain-config block for FR49, balance block for FR50, a block carrying a zero-input complex transaction for FR51) → **Advance**. *Content* equivalence is checked in 9.2 / 9.3 / 9.5;
- **(c)** obligation, and the extension does not preserve it → **Invalid (FR16)**.

A unit test covers every row. Story 6.0 enforces (c) as a Tier-3 failure, and Story 8.3 consults it on the creator side.

**AC9 — Below-tail retention `R`.**
`R` is a compile-time code constant, `0` now. It is not chain configuration and not a const generic (system-constraints §0: no speculative generic). Document that Story 9.7 derives it from `H`. Do not build a retention buffer.

**AC10 — Tests and determinism.**
Use `new_w4_chain` (`W = 4`, `api.rs:5961-5972`) and `TestChain` (capacity 16). Required tests:
1. Genesis → tail = #0, window `(0, 1)`.
2. Ready entry on a genesis-anchored segment of length `W + k` releases exactly `k` blocks, and the window is `W` long.
3. Ready entry on a window-anchored segment of exactly `W` releases nothing.
4. A drive past `W` with the advance step, one block at a time: tail positions, released slots, `parent_ref` unlinks, and a side branch forked at a dropped block becoming a Stored root carrying the dropped hash. *(Amended 2026-10-17: the side branch is deleted whole, DEC-125.)*
5. FR60 production window (AC4).
6. Classification of each category, plus the I/O-error path.
7. Every binding row (AC8).
8. AR16 replay: the same event sequence twice gives identical tail positions, releases, classifications and decisions (FR63).
9. Reset sites clear the tail (AC1).

Negative check: deliberately break one invariant (for example, skip the unlink) and confirm a test fails. Record this in the Completion Notes; it is retro §2.5 practice.

**AC11 — Gates and knowledge base.**
- `cargo test`, `cargo build --release`, `cargo clippy --all-targets` (0 new warnings vs the measured baseline), `cargo fmt --check`, and `cargo tree -e normal | grep -iE 'embassy|alloc'` empty.
- No `unsafe` is touched, apart from the two constructor writes, which change value only. Run `cargo +nightly miri test lifecycle::` and `blocks::`, and `chain_heads::` if `chain_heads.rs` changed.
- KB updates per Task 7.

## Ratified Decisions (Project Lead, 2026-10-09 — epic-start reconciliation)

1. **R1: the Ready-state forward-extension driver is Story 6.0, which runs right after this story.** This story delivers the window state, the release step and the decision functions, not the Ready extension driver. Do **not** build a Ready-state "validate and promote a child of the active head" path here.
2. **R2: a dropped tail block has `is_on_active_chain` cleared and is released in this story,** with below-tail retention `R` = a code constant 0 until Story 9.7. The release includes the surviving-child `parent_ref` unlink and the `missing_parent_hash` fix (D39 / D41). Accepted consequence: Connected → Stored demotion becomes reachable (AC6).
3. **R3: durable resurrection is accepted (D13, won't-do).** The release is the lazy `BlockTable::delete`: slot `i` is storage slot `i`, and the bytes are overwritten by the next `save_block`. `StorageTrait` has no delete. After a restart the 5.10 rebuild may re-admit dropped blocks. They are released again at the next Ready entry (AC3), and anything invalid is caught by re-validation. Do not add tombstones or an eager erase.
4. **RATIFIED (Project Lead, 2026-10-10):** at Ready entry (AC3), blocks below the new `S_tail` are released even if they classify as obligated. The candidate segment already passed FR3/FR6 as a whole, and the essential state it seeds is in the derived projections. FR48's binding governs head *extensions*, not adoption. The release still runs the classification so the AR16 log is uniform. Rejected alternative: keep the obligated blocks at Ready entry. That would contradict "exactly `W`".

## Tasks / Subtasks

- [x] **Task 1: Tail state (AC1, AC2)**
  - [x] 1.1 Rename to `snake_chain_tail_idx` and initialize it to `NONE_REF` in both constructors. Update the construction tests and the field comment at `api.rs:660-666`.
  - [x] 1.2 Add the tail-establishment helper (a pure `parent_ref` walk of at most `W − 1` steps, stopping at the anchor). Call it at the end of `process_genesis` and in `promote_candidate_active`.
  - [x] 1.3 Clear the tail at every reset site listed in AC1.
- [x] **Task 2: Release step (AC5, AC6, AC9)**: `snake_chain.rs`
  - [x] 2.1 Replace the `SnakeChainState` placeholder with the real step. The state stays the two indices on `Blockchain`; the module holds functions plus the `R` constant.
  - [x] 2.2 Release = clear the bit, collect the surviving children (an O(`MAX_BLOCKS`) scan; `BlockTable` has no child index), delete, unlink. Add a value-based `parent_ref` setter on `BlockTable`, because `resolve_parent_ref` asserts only `NONE_REF → idx` (`blocks.rs:606-613`). Per the bidirectional-setter convention it is a plain value setter, not a one-way op.
  - [x] 2.3 chain_heads follow-up: the new root keeps its active head, and the side roots become Stored heads with `missing_parent_hash` = the dropped hash. Check `on_blocks_deleted`'s child-closed assumptions (the `reattach` logic, `recompute_caches`); add a dedicated entry point if they don't hold.
  - [x] 2.4 Rewrite the stale demotion comment at `chain_heads.rs:754-761`.
- [x] **Task 3: Ready-entry release (AC3; Ratified Decision 4).**
- [x] **Task 4: FR60 (AC4)**: remove `NotYetDerived`, return `Ok`, and update the docs at `api.rs:259-266` and `:3585-3594`, plus `intake.rs` as needed.
- [x] **Task 5: Classification and binding (AC7, AC8)**: pure functions in `snake_chain.rs`, with a typed error for the storage read.
- [x] **Task 6: Tests (AC10)**
- [x] **Task 7: KB and planning artifacts (AC11)**, per `moonblokz-info/AGENTS.md`
  - [x] 7.1 `moonblokz-blockchain-architecture.md` and the planning mirror `architecture.md`: the `snake_chain.rs` description (indices, not "head/tail sequence"), the release semantics, and `R`.
  - [x] 7.2 PRD note (both mirrors): FR6's "candidate is by construction exactly `snake_chain_length` long" vs AC3. Also FR19's "Connected→Stored cannot arise" annotation, which tail drop now makes reachable (AC6). *(Done in the KB on 2026-10-12: FR6 no longer claims an exact length (PR #20), FR19 event (v) records the tail-drop demotion (PR #18).)*
  - [x] 7.3 `deferred-work.md`: mark D6, D39 and D41 resolved by 9.1, and reopen-and-resolve the `[CLOSED]` demotion entry.
  - [x] Operating model (added 2026-10-12, `moonblokz-info/AGENTS.md` "Operating Model Maintenance"): update every row of `moonblokz-blockchain-operating-model.md` that names 9.1 — delivered parts as `built (9.1)`, remaining work with its owner story — and any row whose behavior this story changed; after setting the story to `done`, `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` must report nothing naming 9.1.
- [x] **Task 8: Branch, PR and gates**: `git switch -c story-9-1-snake-chain-window main` in `moonblokz-blockchain`'s own checkout (no worktree), then a draft PR via `gh pr create --draft`. Open a KB PR in `moonblokz-info` if it was touched.

### Review Findings

Code review of 2026-10-12. Three layers ran: Blind Hunter, Edge Case Hunter and Acceptance Auditor. Result: 3 decision-needed, 9 patch, 1 defer, 5 dismissed.

- [x] [Review][Decision] **Resolved 2026-10-13: Option A, fixed in 9.1 (DEC-122).** Should a Ready head entered without any release be refreshed in 9.1 (O-024)? — Source: auditor+blind. `promote_candidate_active` does not recompute `chain_heads`, so an exactly-`W` window-anchored Ready entry leaves the head Stored, requesting the anchor's parent. Live FR60 now always rejects that parent, so 9.1 turns a pre-existing defect into a permanent request loop. Option A: fix in 9.1 by recomputing every head once at the end of `establish_snake_chain_window` (no storage reads). Option B: keep it as O-024 for 6.0.
- [x] [Review][Defer] **Resolved 2026-10-13: Option A, accepted as specified (DEC-124); reason: the airtime cost is reclaimed by 9.6 / 9.7.** Should Stored heads keep requesting a parent below `S_tail`? — Source: blind+auditor+edge. This covers the demoted side roots (AC6), a late sibling of the new tail whose parent was released, and fragments resurrected by a restart (R3). FR60 refuses every answer, which wastes LoRa airtime until 9.6/9.7. Option A: accept as specified until 9.6/9.7. Option B: `select_parent_recovery` / `earliest_recovery_deadline` skip a head whose claimed parent sequence is below `S_tail`.
- [x] [Review][Decision] **Resolved 2026-10-13: Option A, keep the call; Decision 4 also covers unreadable blocks (DEC-123, documented in `establish_snake_chain_window`).** What should the Ready-entry classification do with an unreadable block, and is it worth its storage reads? — Source: blind+auditor. `let _ = classify_tail_drop(..)` discards the result, including `TailUnreadable`. Ratified Decision 4 covers *obligated* blocks, not *unreadable* ones. The call costs one storage read per released transaction block and feeds a log that does not exist until Epic 11. Option A: keep the call per AC3, and record that Decision 4 also covers unreadable blocks. Option B: drop the call until the AR16 log exists (Epic 11).
- [x] [Review][Patch] A released seed source leaves `seed_source_idx` naming the freed slot, so a reused slot classifies as a false `SeedSource` (blind+edge). Fix: in the release, rewrite matches to a "seeded, source released" sentinel that never equals a slot; `is_seeded` and `key_is_registered` keep their meaning. Add a slot-reuse test. [src/api.rs advance_snake_chain_tail; src/node_info.rs]
- [x] [Review][Patch] `advance_snake_chain_tail` does not check its preconditions at runtime: the tail must be on the active chain and be the root (`parent_ref == NONE_REF`). Story 6.0 will call it (blind). [src/api.rs advance_snake_chain_tail]
- [x] [Review][Patch] More UTXO outputs than the spent-bit capacity read as "spent", so the block is classified as no obligation (fail-open). Fix: classify as `Utxo` in that case (blind+auditor). [src/snake_chain.rs classify_tail_drop]
- [x] [Review][Patch] `active_snake_chain_window` silently fails open in Ready when a block is missing. Fix: add a `debug_assert!` so the invariant breach is surfaced in tests; the runtime fail-open stays (blind). [src/api.rs active_snake_chain_window]
- [x] [Review][Patch] `set_parent_ref` documents "never re-pointed" but does not assert it (blind). [src/blocks.rs set_parent_ref]
- [x] [Review][Patch] The updated `fr2_segment_naming_no_configuration_is_not_a_candidate` cannot tell a wrong deletion from the trim. Fix: assert that #100 is gone and #101–#104 are present (blind). [src/api.rs test]
- [x] [Review][Patch] The comment in `snake_fr60_window_is_live_in_ready` claims the block is "the block the window just released", but it is a different block at the same sequence (blind). [src/api.rs test]
- [x] [Review][Patch] The `delete_subtree_with_followup` case in `snake_reset_sites_clear_the_tail` runs in Ready, a state no production caller reaches. Fix: run it from Processing and assert "not Ready ⇒ `NONE_REF`" (auditor). [src/api.rs test]
- [x] [Review][Patch] The establishment helper deviates from the wording of Task 1.2: it walks to the root and then advances, instead of walking at most `W − 1` steps. Its worst-case cost (excess × (2·`MAX_BLOCKS` + `MAX_BRANCH_COUNT`·walk)) is not documented. Fix: document the bound in the code and in the Completion Notes (blind+auditor). [src/api.rs establish_snake_chain_window]
- [x] [Review][Defer] Released fragments resurrected by a restart can stay as Stored heads below `S_tail`, holding block-table and branch slots (edge) [src/api.rs rebuild_block_tree_from_storage] — deferred; this is the R3 consequence, and reclaiming below-tail items is 9.7.

### Review Findings — round 2 (2026-10-17, commits 930edd1 + dd114d7)

Three layers ran: Blind Hunter, Edge Case Hunter and Acceptance Auditor. Result: 1 decision-needed, 7 patch, 6 dismissed. The Auditor found no AC or decision violation in the code.

- [x] [Review][Decision] **Resolved 2026-10-17: Option A (DEC-127).** A stale genesis island survives an adoption that is not genesis-anchored — Source: edge. Confirmed against `tier1_admit` and `promote_candidate_active`. While Collecting, a genesis block is flagged `is_on_active_chain` as the bootstrap anchor. If FR2 then adopts a higher, window-anchored segment, the promotion flags only the candidate, so the genesis keeps its flag. Heads on the genesis branch stay Connected, so neither the fork deletion nor the fragment reclamation can ever reach them: a permanent leak. Option A (recommended): clear every stale flag in `promote_candidate_active`, and also run the stale-fragment reclamation once at Ready entry, after the recompute. The island would then go at once, before its heads can request a parent with a zero hash at sequence 0. Option B: clear the flags only, and let the island go at the next tail advance; in between, its Stored head requests a nonsense parent (zero hash, sequence 0).
- [x] [Review][Patch] Stale cost documentation. The `establish_snake_chain_window` "Cost" paragraph, the advance doc ("children are found by O(MAX_BLOCKS) scans") and the `delete_subtree_with_followup` stack comment ("at the receive_block seam") predate the fork and fragment deletions. The real worst case is O(excess × MAX_BRANCH_COUNT × MAX_BLOCKS²), with a 2.4 KB buffer per call (auditor+blind). [src/api.rs]
- [x] [Review][Patch] Architecture §6.4 says both "then every `chain_heads` entry is recomputed" (after the trim) and "recomputed before the trim"; the code recomputes before the trim (auditor). [moonblokz-info architecture §6.4]
- [x] [Review][Patch] AC5, AC6 and AC10.4 in this story file still specify the demotion; only `epics.md` carries the "Amended 2026-10-17" marks (auditor). [this file]
- [x] [Review][Patch] Two owner lines in `deferred-work.md` (restart-resurrected fragments → 9.7; below-`S_tail` requests → DEC-124) are not marked as superseded (auditor). [deferred-work.md]
- [x] [Review][Patch] The recompute-before-trim order is not pinned by any test, and the comments overstate why it is needed (auditor). Fix: pin it with the genesis-island test if Decision A is taken; otherwise soften the rationale. [src/api.rs establish_snake_chain_window]
- [x] [Review][Patch] Deleting during a scan is tested with only one item: there is one fork at the dropped block and one stale fragment. Fix: add a second fork at #101 and a second stale fragment (blind). [src/api.rs tests]
- [x] [Review][Patch] `s_tail` falls back to 0 with `map_or`, although the new tail was just found as a live block. Fix: take its sequence when it is found (blind). [src/api.rs advance_snake_chain_tail]

Dismissed, verified against the code:
- Slot iteration while `chain_heads` is mutated: entries are only emptied, never moved, and no retarget happens because the parent is `NONE_REF` or the released block.
- Missing runtime active-chain guard: a Stored tail-point is never an active block once the caches are current.
- Ignored partial deletion: `delete_subtree_with_followup` cannot refuse a present root.
- Index hygiene of the subtree deletions: the helper clears the head, the tail and the tentative provenance.
- Removed `head_idx == released` drop: the released block always has its active child, so it is never a tip.
- Churn of fragments above a deleted fork: they are reclaimed as the tail passes them.

## What does not exist (do not assume it)

- **No Ready-state head extension.** In Ready, `receive_block` runs dedup → FR60 → FR17 → `tier1_admit` and stores the block as **Stored**. The chain_heads EXTEND step moves the head entry's `head_idx` but **not** `active_chain_head_idx` (`chain_heads.rs:343-349`; test `:1307-1318`). `active_chain_head_idx` changes only at genesis, Ready promotion and the resets. That is Story 6.0.
- **No FR3-initialized tail.** The `epics.md` AC said "initialized by the Epic 5 FR3 reconstruction pass"; that was false.
- **No `seed_source_sequence`.** `node_info` holds `seed_source_idx`, a block-table **slot index**, filled by the FR3 pass. Sequence semantics belong to Story 9.3.
- **No `ChainConfigTrait::handle_window_drop_replay`.** The FR49 content call is defined by Story 9.2.
- **No child index in `BlockTable`.** Children are found by scanning `parent_ref`, as `mark_subtree` does.
- **No eager flash erase.** `StorageTrait` exposes no delete.

## Dev Notes

### Existing code to reuse

- **Window verdict:** `intake::snake_chain_window_verdict(s_new, s_tail, s_head, w)` (`intake.rs:44-61`) takes `w` widened. Only its input changes.
- **`W`:** `self.active_chain_length() -> Option<u32>` (`api.rs:4086`), read at the moment of use (FR56 no-caching). In Ready a durable lock always exists, so it is `Some`; the FR60 caller already `debug_assert!`s that. For the establishment helper, decide what `None` means and document it. It should not happen in Ready; treat it as "no window", like FR60's fail-open, and never fall back to the capacity (Story 5.11 Ratified Decision 2).
- **Ancestry walks:** `BlockTable::get(idx).parent_ref()`, bounded by `MAX_BLOCKS` (pattern: `promote_candidate_active`).
- **Subtree deletion and follow-up:** `delete_subtree_with_followup` (`api.rs:3729-3775`) shows what every deleting path owes: clear `active_chain_head_idx` / `tentative_config_block_idx` if they name a freed slot, and call the chain_heads follow-up. The release step owes the same two checks. A dropped tail can be the tentative config block's slot only in theory, because a Ready node is durably locked. Check it anyway; it costs one comparison.
- **Harnesses:** `new_test_chain()` (`api.rs:5214`, capacity 16) and `new_w4_chain()` (`api.rs:5972`, `W = 4`). Fixtures must declare `active_chain_length` (Story 5.11 fixture rule). Entry wire form: `[1, 0, parameter::ACTIVE_CHAIN_LENGTH, 2, w_lo, w_hi]`.

### Pitfalls the Epic 5 reviews kept finding (retro §3.5)

- `debug_assert!` as the only guard. It compiles out in release.
- A local I/O failure counted as evidence against a valid block. Here the equivalent mistake is releasing a block whose classification read failed.
- Index hygiene on deletion paths: any field naming a freed slot. The release frees slots while their children survive, which is new.
- Vacuous tests and fixtures that mask a defect. Every test must fail if its target behaviour is removed (AC10's negative check).

### Memory and binary size (system-constraints §0)

- No new RAM structure: the window is two `u32`s, and `R = 0` means no retention buffer.
- The surviving-children scan should use a small fixed buffer of at most `MAX_BRANCH_COUNT` (a child of the dropped block is a branch point) or two passes, never `[u32; MAX_BLOCKS]` on the stack (deferred-work D29 / the 2.4 KB `marked` precedent).
- No new public API. Everything is `pub(crate)`.

### Out of scope (documented seams)

- Calling the advance on a real Ready extension, and enforcing (c) at Tier 3 → Story 6.0.
- `branch_value` seeding at Ready and the tail-eviction subtraction (event (iii)) → Story 6.1. It will hook into the release step: leave a clear call point, not an empty hook.
- Replay content (9.2 / 9.3 / 9.5), FR57 eviction (9.6), horizon `H` / zones / stale reclamation (9.7), creator emission (8.3).
- Keeping `seed_source_idx` and spent-bits current after Ready → Story 7.2.

### Known interim effect (accepted in the reconciliation)

Between this story and 6.0, FR60 is live while a Ready node's `S_head` is frozen. Blocks more than `W` ahead of it are rejected `OutOfWindow` instead of being stored. Ready followers cannot follow the chain until 6.0 anyway.

### Project Structure Notes

- Touches `moonblokz-blockchain` only: `snake_chain.rs`, `api.rs`, `blocks.rs` (value setter), `chain_heads.rs` (follow-up and comment), `node_info.rs` (seed-source query), `intake.rs` (docs/tests).
- `moonblokz-info` gets KB edits (its own repo and PR). `_bmad-output` artifacts are outside git and are edited in place.

### References

- [Source: _bmad-output/planning-artifacts/epics.md → Story 9.1 (reconciled 2026-10-09); Epic 6 header → Epic-start reconciliation (R1–R3)]
- [Source: _bmad-output/planning-artifacts/prd.md → FR48, FR60, FR49/50/51 (classification), FR19 (chain_heads), FR16, FR63]
- [Source: _bmad-output/implementation-artifacts/epic-5-retro-2026-10-09.md §3, §5]
- [Source: _bmad-output/implementation-artifacts/deferred-work.md → Owner triage (D6, D13, D19, D39, D41) and the Story 5.5 `[CLOSED]` demotion / parent_ref-unlink entries]
- [Source: _bmad-output/implementation-artifacts/5-11-active-chain-window-capacity-split.md (W vs capacity, fixtures)]
- [Source: moonblokz-info/moonblokz-system-constraints.md §0]

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), BMAD dev-story workflow.

### Debug Log References

- Baseline re-measured on `main` @ `1496b76`: `cargo test --lib` = 226, clippy = 0 warnings.
- One pre-existing test changed meaning under AC3: `fr2_segment_naming_no_configuration_is_not_a_candidate` enters Ready on a 5-block segment with `W = 4`. It now holds 4 blocks, because #100 is released by the window trim, not by FR5. The assertion and its message were updated, and the window `(101, 104)` is now asserted too.
- Probe (reverted, not committed): after Ready entry on an exactly-`W` window-anchored segment, `chain_heads.has_stored_head()` is `true` and `on_tick` emits a parent-recovery request. Pre-existing; see Completion Notes, finding 1.

### Completion Notes List

- **Tail state (AC1/AC2):**
  - `snake_chain_tail_idx` is initialized to `NONE_REF` in both constructors; the construction tests are updated.
  - `establish_snake_chain_window()` runs at the end of `process_genesis` and of `promote_candidate_active`. It sets the tail to the active chain's root with a pure `parent_ref` walk, then advances with the ordinary release step until the chain is at most `W` long. That realizes `S_tail = max(anchor_seq, S_head − W + 1)`.
  - The tail is cleared at every listed reset site: recovery, `delete_subtree_with_followup`, restart rebuild, and the Tier-1 genesis anchor.
  - `W = None` in Ready means "no window" and no trim, never the capacity. This is documented.
  - `W = 1` is tested, not special-cased: genesis releases #0, and the tail is #1.
- **Release step (AC5/AC6/AC9):** `Blockchain::advance_snake_chain_tail()`. The guard returns `false` without change when there is no tail or the tail is the head. In order, it:
  1. finds the active child;
  2. clears the bit and frees the slot with the lazy `BlockTable::delete`;
  3. checks `tentative_config_block_idx` (the head check is the guard);
  4. runs `ChainHeadsTable::on_tail_released`;
  5. unlinks every surviving child through the new value setter `BlockTable::set_parent_ref`.

  It needs no buffer. The chain_heads follow-up runs *before* the unlink, so the affected heads are exactly those whose tail-point's `parent_ref` still names the released slot. Those demote to Stored with the dropped hash, `last_request_timestamp = 0` and `branch_value = 0`. Every other head goes through the usual `recompute_caches`. `head_ref_count` needs no recompute, because the released block is always the root.
  - A Story 6.1 call-point comment marks where the `branch_value` subtraction goes.
  - `R = BELOW_TAIL_RETENTION = 0` has a module-level const assertion tying it to the immediate free.
  - The stale "demotion unreachable" comments are rewritten: the event-(iii) block, `recompute_caches`, and `on_blocks_deleted`.
- **Ready-entry release (AC3, Ratified Decision 4):** this is the trim loop in `establish_snake_chain_window`. Each released block is classified first and the result discarded: it only feeds the AR16 log, Epic 11. Neither an obligation nor an unreadable block stops the release.
- **FR60 (AC4):** `NotYetDerived` is removed. Ready returns `Ok((S_tail, S_head))`. A Ready node missing either block fails open (`NotReady`). The `intake.rs` docs are updated. D6: the `window` parameter of `classify_block` is kept, because the dispatcher is stateless and is now fed by the live window. The real-path tests are in `snake_fr60_window_is_live_in_ready`.
- **Classification and binding (AC7/AC8):** in `snake_chain.rs`.
  - `classify_tail_drop` checks in a fixed order: ChainConfig (flags) → SeedSource (new `NodeInfoState::is_seed_source`, O(`MAX_NODES`)) → Utxo (one storage read, transaction blocks only).
  - It returns `Err(TailUnreadable)` on an empty slot or a read or framing failure.
  - `tail_drop_binding` matches the kind only. It is `allow(dead_code)` outside tests until Story 6.0.
- **Tests (AC10):** 16 new.
  - `snake_chain::tests`: 6 tests. Each category, the I/O-error path, and every binding row (4 obligations × 5 extension kinds).
  - `api::tests` `snake_*`: 10 tests.
    - Genesis with `W = 16`, `2` and `1`.
    - A genesis-anchored `W + 2` Ready entry.
    - A window-anchored Ready entry of exactly `W`.
    - The drive past `W` with a side branch demoting to Stored on the dropped hash, checked end to end through `on_tick`.
    - AR16 replay at two clock bases.
    - Live FR60.
    - The reset sites, each entered with a tail deliberately set.
    - Restart re-release of a resurrected tail block (R3).
- **Negative checks (retro §2.5):**
  - Skipping the child unlink fails 3 tests: `snake_genesis_at_w_one_…`, `snake_ready_entry_on_a_longer_genesis_…` and `snake_drive_past_w`.
  - Demoting with a zero hash instead of the dropped hash fails `snake_drive_past_w`.
  - Both were restored.
- **Gates (AC11):**
  - `cargo test`: 242 passed.
  - `cargo build --release`: ok.
  - `cargo clippy --all-targets`: 0 warnings.
  - `cargo fmt --check`: ok.
  - `cargo tree -e normal | grep -iE 'embassy|alloc'`: empty.
  - Miri, module-scoped on `lifecycle::` / `blocks::` / `chain_heads::`: 2 / 22 / 24 passed, no UB.
  - No `unsafe` touched, apart from the constructor value change.
- **KB (Task 7)**, in `moonblokz-info` PR #25:
  - All 16 operating-model rows naming 9.1 updated. `operating-model-built-check.py` reports 0 findings; it is to be re-run after `done`.
  - Architecture §6.4 and the module table updated, covering both mirrors through the symlink.
  - Decision register: DEC-055 and DEC-060 marked delivered, and new open item **O-024** added.
  - `deferred-work.md`: D6, D39 and D41 are resolved. The `[CLOSED]` demotion entry is reopened and resolved, and the D39 "Recorded, not a gap" note is annotated.
- **Findings flagged, not fixed (outside the story's tasks; in `deferred-work.md` → "Deferred / flagged from: implementation of 9-1"):**
  1. A Ready head entered without any release keeps a Stored `chain_heads` entry. It keeps requesting the anchor's parent, which is below `S_tail`. This is pre-existing since 5.4. Recommended owner: 6.0 (O-024, Project Lead ruling needed).
  2. `seed_source_idx` can name a released slot, and slot reuse then gives false `SeedSource` classifications. Owner: 9.3. 6.0 is exposed in the meantime.
- **Code PR:** petersallai/moonblokz-blockchain #22 (draft), branch `story-9-1-snake-chain-window`, commit `fe49caa`.

- **Code-review follow-ups (2026-10-13, commit `1f159b2`; KB `f9b2b03`):**
  - All 9 patches are applied, plus the O-024 fix: `ChainHeadsTable::recompute_all_caches` runs at Ready entry.
  - `SEED_SOURCE_RELEASED` sentinel, through `NodeInfoState::release_seed_source`.
  - Runtime root precondition in `advance_snake_chain_tail`.
  - Fail-safe `Utxo` classification for outputs beyond the spent-bit capacity.
  - Debug assertions in `set_parent_ref` and `active_snake_chain_window`.
  - The cost bound is documented.
  - Sharper tests, plus 2 new tests.
  - Negative check: removing either the head recompute or the seed-source release fails its test.
  - Gates:
    - `cargo test`: 244 passed.
    - `cargo clippy --all-targets`: 0 warnings.
    - `cargo fmt --check`: ok.
    - `cargo build --release`: ok.
    - Dependency tree: clean.
    - Miri: `lifecycle::` 2, `blocks::` 22, `chain_heads::` 24, `node_info::` 4 passed.
  - Decision register: DEC-122, DEC-123 and DEC-124 added, O-024 removed.

- **FR58 reclamation pulled forward (2026-10-17, Project Lead, DEC-125; commit `930edd1`, KB `story-9-1-snake-chain-window`):**
  - `advance_snake_chain_tail` first deletes every branch forked at the dropped block, whole, with `delete_subtree_with_followup`, while the block is still in place. It then frees the block and unlinks only the new tail.
  - `ChainHeadsTable::on_tail_released` and its demotion were removed, and Connected → Stored is unreachable again; the `chain_heads.rs` docs were updated to match.
  - `snake_drive_past_w` now checks that a two-block fork at #101 is deleted whole, that a fork at #102 is kept, and that no Stored head or recovery request is left.
  - Negative check: skipping the deletion fails the test.
  - Gates: `cargo test` 244 passed, `cargo clippy --all-targets` 0 warnings, `cargo fmt --check` ok, `cargo build --release` ok, dependency tree clean.
  - Miri: `lifecycle::` 2, `blocks::` 22, `chain_heads::` 24 and `node_info::` 4 tests passed.

- **Stale-fragment reclamation pulled forward (2026-10-17, Project Lead, DEC-126; commit `dd114d7`):**
  - At the end of every tail advance, each Stored fragment whose tail-point sequence is at most `S_tail + 1` is deleted whole, through `delete_subtree_with_followup`.
  - The `chain_heads` recompute now runs before the Ready-entry trim, so a Stored tail-point is never an active block. A runtime guard for that case was tried and removed: unreachable (negative check passed with it gone).
  - Test `snake_advance_reclaims_fragments_that_can_never_connect`: the fragment at `t = S_tail + 1` is deleted together with its child; the one at `t = S_tail + 2` is kept.
  - Negative checks: removing the reclamation fails the test, and so does narrowing the bound to `<= S_tail`.
  - Gates: `cargo test` 245 passed, `cargo clippy --all-targets` 0 warnings, `cargo fmt --check` ok, `cargo build --release` ok, dependency tree clean.
  - Miri: `lifecycle::` 2, `blocks::` 22, `chain_heads::` 24 and `node_info::` 4 tests passed.

- **Review round 2 (2026-10-17, commit `49164f9`; KB `00ffe50`, `722bf70`):**
  - Genesis island (DEC-127): `promote_candidate_active` first clears every stale `is_on_active_chain` flag. Stale-fragment reclamation moved into `reclaim_stale_fragments`, which now also runs at Ready entry, after the head recompute. New test: `snake_ready_entry_reclaims_a_genesis_island`.
  - Negative checks: removing the flag clearing fails the test, and so does removing the Ready-entry reclamation. Reversing the recompute-before-reclaim order deletes the adopted chain, and 4 tests fail.
  - Cost documentation updated. `s_tail` is now taken from the found new tail. The tests delete two forks and two fragments in one scan.
  - Documentation: architecture §6.4 order, story ACs amended, `deferred-work` lines superseded, FR20 / FR53 FR-number fix.
  - Gates: `cargo test` 246 passed, `cargo clippy --all-targets` 0 warnings, `cargo fmt --check` ok, `cargo build --release` ok, dependency tree clean.
  - Miri: `lifecycle::` 2, `blocks::` 22, `chain_heads::` 24 and `node_info::` 4 tests passed.

### File List

`moonblokz-blockchain`:
- `src/snake_chain.rs`
- `src/api.rs`
- `src/blocks.rs`
- `src/chain_heads.rs`
- `src/node_info.rs`
- `src/intake.rs`

`moonblokz-info`:
- `moonblokz-blockchain-operating-model.md`
- `moonblokz-blockchain-architecture.md` (also `_bmad-output/planning-artifacts/architecture.md`, via the symlink)
- `moonblokz-decision-register.md`

`_bmad-output/implementation-artifacts`, outside git:
- `deferred-work.md`
- `sprint-status.yaml`
- this story file

## Change Log

- 2026-10-09: Story created after the Epic 6 epic-start reconciliation pass; status → ready-for-dev.
- 2026-10-10: Ratified Decision 4 (Ready-entry release of obligated below-tail blocks) confirmed by the Project Lead.
- 2026-10-12: Implemented (dev-story): tail state, release step, Ready-entry trim, live FR60, classification and binding, 16 tests, and KB updates. Status → review. Draft PRs: moonblokz-blockchain #22, moonblokz-info #25.
- 2026-10-13: Code review: 3 decisions resolved, 9 patches applied, 1 item deferred to 9.7, 5 findings dismissed. Status → done.
- 2026-10-17: FR58 stale side-branch reclamation pulled forward from 9.7 (DEC-125): the tail release deletes branches forked at the dropped block instead of demoting them.
- 2026-10-17: Stored fragments that can never connect are reclaimed at the next tail advance (DEC-126).
- 2026-10-17: Code review round 2 (930edd1, dd114d7): 1 decision resolved (DEC-127), 7 patches applied, 6 dismissed. Status stays done.
