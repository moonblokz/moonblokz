# Story 5.13: Config-Bearing FR2 Candidates — No Head Loss for a Segment Naming No Configuration (FR2, FR8, FR5)

Status: done

> Appended 2026-10-08 by the Project Lead from the Story 5.11 code review. Implemented the same day. Stacked on Story 5.11, whose PRs are not yet merged.
>
> **Baseline:** `moonblokz-blockchain` branch `story-5-11-window-capacity-split` at `38ccd9e`, `cargo test --lib` = 223 passed.

## Story

As a blockchain-module developer,
I want FR2 to select only segments that carry a chain-config block,
so that a joining node never deletes a valid block because the segment it is collecting does not yet contain its configuration.

## Acceptance Criteria

1. **AC1:** A segment that is genesis-anchored or active-length-satisfying but carries no chain-config block is not an FR2 candidate. The node stays Collecting, nothing is deleted, and a later admission re-evaluates.
2. **AC2:** Once a chain-config block on that segment is admitted, the segment qualifies and proceeds through FR3/FR6/FR8 unchanged.
3. **AC3:** The check reads no storage. It is the in-memory `scan_candidate_chain_config` walk over the cached `payload_type` bits, and it runs only for a segment that would otherwise be selected.
4. **AC4:** `MissingChainConfigBlock` is unreachable from FR2-selected candidates and stays as the pass's guard for direct callers.
5. **AC5:** The PRD FR2 text is amended in both mirrors.

## Tasks / Subtasks

- [x] FR2 gate in `evaluate_stopping_condition`, plus docs (AC1, AC3)
- [x] `MissingChainConfigBlock` variant doc (AC4)
- [x] Tests (AC1, AC2)
  - New: `fr2_segment_naming_no_configuration_is_not_a_candidate`, which replaces `fr8_missing_config_block_is_not_retried`. The head-deletion behaviour that test pinned no longer occurs.
  - Reworked: `fr2_without_a_configuration_no_segment_qualifies`, which replaces Story 5.11's `…_only_genesis_anchored_qualifies`. A bare genesis now names no configuration.
  - Fixture-only: the four FR2 selection tests gain a chain-config block on each segment, at block #1 or as the tail.
- [x] PRD FR2 (planning mirror + `moonblokz-info/moonblokz-blockchain-prd.md`) (AC5)
- [x] `epics.md` story, `sprint-status.yaml`, `deferred-work.md` (Story 5.9 AC3 head-loss entry and Story 5.11 smaller-stray entry, both marked RESOLVED)

### Review Findings

Code review 2026-10-08 (Blind Hunter + Edge Case Hunter + Acceptance Auditor): 0 decision-needed, 6 patch, 1 defer, 9 dismissed.

- [x] [Review][Patch] On a corrupt tree (dangling `parent_ref`, cycle), the scan reports a config block, but the pass fails with `MissingBlock`/`MarkOverflow` and FR5 deletes a head on every re-qualification. Return `NONE_REF` unless the walk ended on `parent_ref == NONE_REF`. [moonblokz-blockchain/src/api.rs:3637]
- [x] [Review][Patch] The FR2 comment "walked only for a segment that would otherwise win" is false while waiting: every qualifying config-less segment is walked on every evaluation. State the real bound. [moonblokz-blockchain/src/api.rs:1299]
- [x] [Review][Patch] Stale comments: the retry-predicate `MissingChainConfigBlock` exclusion is now defensive; the pass preamble talks of "the single head deletion FR5 intends"; the acquisition doc says "FR2 accepts a genesis-anchored segment at any length". [moonblokz-blockchain/src/api.rs:2238,2256,2419,2700]
- [x] [Review][Patch] Strengthen `fr2_segment_naming_no_configuration_is_not_a_candidate`: tree length 5 after Ready (nothing deleted on the way), and assertion messages. [moonblokz-blockchain/src/api.rs]
- [x] [Review][Patch] KB/PRD consistency: FR2 should say "in scope" like FR3/FR8; FR3/FR8 rollback sentences should note the case FR2 now excludes (defensive guard); Algorithm 2A should list the third condition. [prd.md ×2, moonblokz-blockchain-algorythm.md:647]
- [x] [Review][Patch] Epics traceability: the 5.13 section lacks the PRD-amendment AC and the second resolved deferred entry (Story 5.11 smaller-stray). [epics.md]
- [x] [Review][Defer] A lower config-bearing candidate now wins at once over a higher config-less segment (e.g. {#0,#1} vs a window segment awaiting its replay config). The node goes Ready on the short chain and relies on the Epic 6 FR21–FR23 chain-switch. Correct under amended FR2. [api.rs:1305] — deferred, Epic 6 must cover it

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`)

### Completion Notes List

- **Gate placement:** the scan runs after the selection comparison (`better && carries config`). A losing segment is never walked, so the cost is at most one `O(segment)` walk per occupied head that would improve the current best.
- **Behaviour change:** a lone genesis block is no longer a candidate; it qualifies once block #1, the chain-config block FR54 emits, is present. Every real join receives block #1, so convergence is unchanged.
- **Retry exclusion:** the `MissingChainConfigBlock` exclusion in the acquisition loop's retry predicate is kept. It is now defensive, and `fr8_candidate_without_config_block_is_refused` still exercises the pass guard directly.
- **Gates:** `cargo test --lib` 223/223, clippy 0 warnings, `build --release` / `fmt --check` / dep-grep clean, `miri test lifecycle::` 2/2.

### File List

- `moonblokz-blockchain/src/api.rs`
- `moonblokz-info/moonblokz-blockchain-prd.md`, `_bmad-output/planning-artifacts/prd.md`, `_bmad-output/planning-artifacts/epics.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`, `deferred-work.md`, this file

## Change Log

- 2026-10-08: Story appended and implemented; status → review.
- 2026-10-08: Code review — 6 patches applied, 1 deferred to Epic 6; gates re-run (223/223, clippy 0, fmt/release/dep-grep clean, `miri lifecycle::` 2/2); status → done.
