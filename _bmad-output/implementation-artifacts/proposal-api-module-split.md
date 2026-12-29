# Proposal: split `moonblokz-blockchain/src/api.rs` into child modules

Status: **accepted** — Project Lead accepted D1–D4 as recommended (2026-11-19): (a) / (a) / (a) / (a). Added as Story 6.18 to `epics.md` and `sprint-status.yaml` (backlog).
Proposed story: **6.18 — `api.rs` module split (no behaviour change)**, a refactor story run on its own, after the Story 6.7 PRs merge and before the next feature story.

## Why

Measured at `22b1a7e` (Story 6.7 head):

| Part of `src/api.rs` | Lines | Size |
|---|---:|---:|
| Whole file | 26 707 | 1.2 MB |
| Inline `mod tests` (382 tests) | 17 276 (65 %) | ~750 KB |
| Production code | 9 430 | ~465 KB |
| — of which code / doc / comment / blank | 5 273 / 2 408 / 1 415 / 334 | |

The next-largest file is `chain_heads.rs` (88 KB). All production logic sits in one `impl Blockchain` with about 180 methods.

Each owning story put its logic in `api.rs` on purpose:

- the FR3 spine (Story 5.10);
- the per-block step (6.0);
- the chain switch (6.3, DEC-171);
- support emission and intake (6.4 / 6.5);
- the proposer side (6.6);
- the evidence check (6.7).

The stated reason was that the logic works on `Blockchain`'s private fields, and a *sibling* module could reach them only through wider field visibility. Architecture §4.1 still describes `api.rs` as "the public struct + 18 methods".

The size now costs:

- **Review:** every diff and review page points into one file.
- **Agents:** the file can only be read in slices, so context is spent on locating code.
- **Citations:** story citations of the form `api.rs:NNNN` go stale with every change.
- **Ownership:** the boundaries between responsibilities are not visible in the tree.

## The key fact: child modules, not sibling modules

Rust privacy is module-based. A private item is visible in its defining module **and in all of that module's descendants**. If `api.rs` becomes `api/mod.rs` and its logic moves into child modules (`api/switch.rs`, …), then:

- **Fields:** `Blockchain`'s fields stay private, and every child module still reads and writes them directly.
- **Methods called across child files:** a private method defined in one child file is visible only in that file. Such a method needs `pub(super)`, which makes it visible in `api` and its descendants and nowhere else.
  - Measured: **89 of 188** items are called from another proposed file.
  - No item becomes `pub(crate)` or `pub`, and nothing outside `api` sees a change.
- **Codegen:** the node and probe release profiles are `lto = true`, `codegen-units = 1`, `opt-level = "z"`. A file split does not change function boundaries or `#[inline(never)]` frames, so binary size and stack are expected to be unchanged. AC3 makes the footprint tool confirm this.

## Target layout — production

Sizes are line counts measured on the current spans, doc-comments included.

| File | Contents | ≈ Lines |
|---|---|---:|
| `api/mod.rs` | `Blockchain` struct, `use`s, `pub use` re-exports; shared private types (`Projection`, `Extension`, `ChildStep`, `SwitchOutcome`, `TailStep`, `BlockDerivation`, `SideWalk`, `APrime`, …); shared readers (`header_at`, `header_votes_at`, `view_retained`, `ancestor_at`, `delete_subtree_with_followup`) | ≈ 600 |
| `api/outcomes.rs` | Public result types (`NextCall`, `CallResult`, `ReceiveBlockOutcome`, `InitOutcome`, `RejectReason`, query errors, …), re-exported so `crate::api::X` paths are unchanged | ≈ 490 |
| `api/genesis.rs` | `init` / `new`, `process_genesis`, phase helpers | ≈ 535 |
| `api/acquisition.rs` | FR2 stopping condition and selection, the FR3 processing pass, FR5 recovery, `reset_vote_engine`, `vote_seeded` | ≈ 1 060 |
| `api/restart.rs` | FR59 `initialize_from_storage`, the rebuild scan, the tentative-configuration re-establish | ≈ 505 |
| `api/admission.rs` | `tier1_admit`, `persist`, `receive_block` (not `intake.rs`, which would collide with the sibling `crate::intake`) | ≈ 505 |
| `api/step.rs` | FR6 per-block step: `derive_block` / `commit_block`, transaction apply and inverses, signature and UTXO checks | ≈ 1 015 |
| `api/forward.rs` | Ready forward extension, side branches, `tier2_check`, connect | ≈ 620 |
| `api/switch.rs` | FR22 comparison, FR23 switch, re-entry to collecting | ≈ 680 |
| `api/window.rs` | FR48 / FR58 window, tail, horizon, active-set build | ≈ 395 |
| `api/support.rs` | FR12 / FR26 support emission and intake (6.4 / 6.5) | ≈ 730 |
| `api/proposer.rs` | 6.6 accumulator open and liveness, evidence builder, vote projection, `approval_step` (not `approval.rs`, which would collide with the sibling `crate::approval`) | ≈ 725 |
| `api/evidence.rs` | 6.7 run rules (the free functions, `check_run_rules`, `deviation_run_at`) and the evidence Tier 3 | ≈ 635 |
| `api/chain_config.rs` | FR7 / FR8 / FR17 configuration handling and the parameter readers | ≈ 560 |
| `api/calls.rs` | `on_tick`, transaction entry points, queries, chain info | ≈ 220 |

## Target layout — tests

The tests move to `api/tests/`, declared as `#[cfg(test)] mod tests;` in `api/mod.rs`:

- **Visibility:** each test file is a child of `api::tests` with `use super::*;`. Private fixtures in `api/tests/mod.rs` stay visible to every test file, so no fixture changes visibility.
- **Shared fixtures:** fixtures that later sections share move into `api/tests/fixtures/`. Today these are:
  - Story 6.2's real vote headers;
  - Story 6.4's multi-creator support chain.
- **File layout:** files mirror the production modules (D2), and the story numbers stay in the doc comments.

| File | From (current sections) | ≈ Lines |
|---|---|---:|
| `tests/mod.rs` | harness, backends, chain constructors, common builders | ≈ 1 190 |
| `tests/fixtures/vote_headers.rs` | 6.2 real vote headers | ≈ 880 |
| `tests/fixtures/support_chain.rs` | 6.4 multi-creator chain | ≈ 880 |
| `tests/admission.rs` | 4.2, 4.4, 5.1, 6.15 | ≈ 660 |
| `tests/acquisition.rs` | 5.2, 5.3, 5.5 (with their regressions) | ≈ 2 115 |
| `tests/chain_config.rs` | 5.9 | ≈ 875 |
| `tests/restart.rs` | 5.10 | ≈ 885 |
| `tests/window.rs` | 9.1, 6.14 | ≈ 1 450 |
| `tests/utxo.rs` | 6.8 | ≈ 900 |
| `tests/forward.rs` | 6.0, 6.1 | ≈ 1 295 |
| `tests/switch.rs` | 6.2 (FR22 / FR28), 6.3 | ≈ 1 925 |
| `tests/support.rs` | 6.4, 6.5 | ≈ 930 |
| `tests/proposer.rs` | 6.6 and its review | ≈ 1 595 |
| `tests/evidence.rs` | 6.7 and its review | ≈ 1 710 |

## Acceptance criteria

1. **No behaviour change.** The same tests, by name, pass under `schnorr`, `bls-min-sig` and `bls-min-pk`:
   - the sorted `cargo test -- --list` output is identical before and after, modulo the module path prefix;
   - 523 tests per scheme at `22b1a7e`, plus whatever has merged since.
2. **Visibility.**
   - No new `pub` and no new `pub(crate)`; the only added visibility is `pub(super)` inside `api`.
   - The public API is identical: the same `pub` items at the same paths (`crate::api::*` and the `lib.rs` re-exports), compared with a rustdoc item listing before and after.
3. **Footprint unchanged.**
   - **What is run:** `tools/footprint/footprint.py --base moonblokz-blockchain=<pre-split>` for each scheme.
   - **What must hold:** flash, static RAM, the stack per root and the Core 1 gate all match.
   - **If a byte differs:** it is explained before merge. With `codegen-units = 1` + LTO, any difference is unexpected and is a stop signal.
4. **Gates.**
   - `cargo clippy --all-targets -- -D warnings` under all three schemes.
   - `cargo fmt --check`.
   - Miri `init_`.
   - The dep-graph gate.
5. **Reviewable history.** Each commit builds and passes the suite:
   - `git mv src/api.rs src/api/mod.rs`: content identical, so rename detection is 100 %.
   - The tests move out, verbatim except the module headers and `use` lines.
   - The production split, one commit per target file or a few, verbatim except `pub(super)`, `use` lines and `mod` declarations.
   - The reviewer checks move-only with `git diff -M -C --color-moved=dimmed-zebra`, and a script compares the multiset of source lines before and after. The only allowed differences are visibility tokens, `use` lines and `mod` lines.
6. **Records.**
   - Architecture §4.1 lists `api/` and its child modules. §4.2 and §9.2 name `api/switch.rs` etc. instead of `api.rs`.
   - DEC-171's "the walk lives in `api.rs`" gets an as-built note.
   - A new decision row: child modules of `api` hold `Blockchain` logic with `pub(super)`, never sibling-module field widening.
   - `project-context.md` / AGENTS: cite code by file and function name, not by line number.
   - Done stories' `api.rs:NNNN` citations (33 story files) are history and are left unchanged.

## Non-goals

- No renames, no signature changes, no logic edits, no deduplication.
  - A duplicate noticed during the move is recorded in `deferred-work.md`.
- No moves into the existing sibling modules (`intake.rs`, `approval.rs`, `chain_heads.rs`, …).
- No split of other files (`chain_heads.rs` 88 KB, `staged_validation.rs` 62 KB).

## Risks

- **Conflicts with open branches.** The refactor touches every line of `api.rs`. Run it only when no story branch is open on `moonblokz-blockchain` (today PR #38 is open).
- **`git blame`.** Line history continues through `git blame -C -C` and `git log --follow` only if the move commits contain no edits, which is AC5's purpose.
- **Fixture ordering.** A later story section may call a fixture defined in an earlier one. Such fixtures go to `tests/fixtures/`. The compiler finds every case, and nothing changes silently.
- **Test-thread stack.** Test bodies move unchanged, so their frames are unchanged.

## Decisions for the Project Lead

- **D1 — production boundaries:** the table above (15 files).
  - (a) **as proposed**;
  - (b) fewer, coarser files: for example, merge `genesis` / `restart` / `acquisition` into a `lifecycle` file of about 2 100 lines;
  - (c) finer.
  - Recommendation: **(a)**. Each file is one FR area, and the largest is about 1 060 lines.
- **D2 — test layout.**
  - (a) **mirror the production modules**;
  - (b) one file per story.
  - Recommendation: **(a)**. A behaviour's tests sit next to its code. Story numbers stay in doc comments, and test names are unchanged.
- **D3 — placement.**
  - (a) **Story 6.18 right after the Story 6.7 PRs merge**;
  - (b) at the Epic 7 start reconciliation.
  - Recommendation: **(a)**. 6.9–6.13 and Epic 7 will add more code to `api.rs`, so every story waited costs more.
- **D4 — scope.**
  - (a) **`api.rs` only**;
  - (b) also split `chain_heads.rs`.
  - Recommendation: **(a)**. `chain_heads.rs` is a cohesive data structure at 88 KB.

## Effort

Mechanical: one dev session, plus the footprint runs for three schemes and the review. The risk is in the move discipline (AC5), not in the code.
