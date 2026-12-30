# Story 6.18: `api.rs` Module Split — Child Modules of `api`, No Behaviour Change (refactor; AR3)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **All decisions are RATIFIED (Project Lead, 2026-11-19).** D1–D4 come from the proposal `proposal-api-module-split.md` ((a) / (a) / (a) / (a)); D5 and D6 are create-story rulings, ratified as recommended.
> - **D5 (a):** the 102 shared test fixtures go to one file, `api/tests/fixtures.rs`, with `pub(super)`. A `pub(super)` item in a `tests/fixtures/x.rs` directory would not be visible in `tests/switch.rs`.
> - **D6 (a):** each new file gets a `//!` header of 1–3 lines.
>
> **Read "What the measurement changed" and "Decisions" before starting.** This file reconciles `epics.md` Story 6.18 (`:1954-2002`) and the proposal against the source at `a85fb12`. Where they differ, this file wins.
>
> **Baselines (2026-11-19, after the Story 6.7 merges):**
> - `moonblokz-blockchain` `main` = `a85fb12` (merge of PR #38). Its tree is identical to `22b1a7e`, where the proposal measured, so every proposal number still applies.
>   - `src/api.rs` is 26 707 lines. Production code runs `:1-9429` and `mod tests` runs `:9430-26707`.
>   - The suite is 523 tests (`cargo test --lib -- --list`, `schnorr`, measured): 382 in `api.rs` and 141 in the other modules.
>   - Only `main` exists locally and on `origin`, and no PR is open, so the proposal's precondition holds.
> - `moonblokz-info` `main` = `945c066` (PR #83, the 6.7 built status).
> - Next free register numbers: **DEC-266**, **O-043**.
> - The measured mapping is in `implementation-artifacts/6-18-split/`:
>   - `split_map.py` is the mapping script;
>   - `production-map.txt` lists every item with its span, target file, users and `pub(super)` flag;
>   - `test-map.txt` gives the test sections and every shared fixture with its users.
>
> Line numbers below are for `a85fb12`.

## Story

As a blockchain-module developer and reviewer,
I want `src/api.rs` split into child modules of `api` by responsibility, with its tests in `api/tests/` mirroring them,
so that each FR area can be read and reviewed on its own, without widening any field's visibility and without changing behaviour or footprint.

## Acceptance Criteria

**AC1 — No behaviour change.**
- Under `schnorr`, `bls-min-sig` and `bls-min-pk`, the same 523 tests pass, plus any that merge before this story.
- Each test is checked by name. The sorted `cargo test --lib --no-default-features --features S,block-size-2016 -- --list` output is identical before and after once `api::tests::<file>::` is folded to `api::tests::`. The command for the fold is in Dev Notes.
- The Miri filter `init_` selects the same tests before and after. No new module name contains `init_`.

**AC2 — Visibility and public API.**
- **Production.** The only added visibility token is `pub(super)`, on the items listed in Dev Notes (85 measured; the compiler decides). No new `pub` or `pub(crate)`. `Blockchain`'s fields stay private in `api/mod.rs`.
- **Unchanged paths.**
  - The public outcome types move to `api/outcomes.rs` and are re-exported by name from `api/mod.rs`. `crate::api::X` and the `lib.rs` re-exports (`lib.rs:48-53`) keep working unchanged.
  - The `pub(crate)` crate-error types (`AdmitError`, `SnakeChainWindowError`, `ProcessingError`, `UtxoSpendError`, `ValidationReason`) stay in `api/mod.rs`. `intake.rs:25` keeps importing `crate::api::AdmitError`.
- **Public API identical.** Check it against `cargo doc --no-deps` (`schnorr`) output before and after:
  - the sorted list of `target/doc/moonblokz_blockchain/**/*.html` file names;
  - the sorted `id="(method|associatedconstant)\.…"` anchors in `api/struct.Blockchain.html`.
  - The `cargo doc` warning count is unchanged.
- **Tests.** Test items may gain `pub(super)` (D5 (a)); no other visibility form is added.

**AC3 — Footprint.**
- **Run:** `python3 tools/footprint/footprint.py --scheme S --base moonblokz-blockchain=a85fb12` for each of the three schemes.
- **Must match:** static RAM, every root's stack and the Core 1 gate.
- **Flash:** any difference is explained before merge. Flash is expected to differ only by panic-location file-name strings in `.rodata`; see "Footprint" in Dev Notes. `.text` should match; a `.text` difference, or one that is not path strings, is a stop signal and goes to the Project Lead.
- **Record:** save the JSON as `story-6-18-review.footprint.json` at the workspace root.

**AC4 — Gates.** For each scheme `S`:
- `cargo test --lib --no-default-features --features S,block-size-2016`;
- `cargo clippy --all-targets --no-default-features --features S,block-size-2016 -- -D warnings`.

Once:
- `cargo fmt --check`;
- `cargo +nightly miri test init_`;
- the dep-graph gate: `cargo tree -e normal | grep -iE 'embassy|alloc'` is empty;
- `cargo build --release`.

**AC5 — Reviewable history.**

Commits, in order. Each one builds and passes the `schnorr` suite, and the last one passes all three schemes:
1. **The rename.** A pure `git mv src/api.rs src/api/mod.rs`: content identical, rename similarity 100 %.
2. **The test move, in two commits.**
   - **2a:** `mod tests { … }` becomes `#[cfg(test)] mod tests;` at the end of `api/mod.rs` (clippy `items_after_test_module`), and the body moves to `api/tests/mod.rs`, dedented by four spaces and run through `cargo fmt`. `git diff -w` then shows only the module lines.
   - **2b:** `api/tests/mod.rs` is split into the files of AC6 and `api/tests/fixtures.rs` (D5).
3. **The production split.** One commit per target file, or a few files per commit, in the AC6 order. Each commit moves code and adds `pub(super)` only where the moved code is called from outside its file.

The move check, for commits 2a, 2b and 3:
- **Script.** It compares the multiset of items before and after. An item is a top-level item or an `impl` method together with its doc and attribute lines; `split_map.py`'s `item_starts` finds them.
- **Normalization.** Each item is compared with all whitespace removed and with the `pub(super)` / `pub(in crate::api::tests)` tokens dropped. This tolerates rustfmt re-wrapping a line that the dedent or an added `pub(super)` brings under or over 100 columns.
- **Allowed differences:**
  - `use` items;
  - `mod` items and `#[cfg(test)]`;
  - each child file's copy of the 21-line `impl<…> Blockchain<…> {` header (`api.rs:1265-1285`) and its closing `}`;
  - each new file's `//!` header (D6, 1–3 lines).
  - The script prints anything else, and the expected output is empty.
- **Inside a file:** items keep their original relative order, including the story banner comments (`// --- Story 4.2 …`).
- **Reviewer view:** `git diff -M -C --color-moved=dimmed-zebra --color-moved-ws=allow-indentation-change`.
- **Script location:** dev-story scratch (`$CLAUDE_JOB_DIR/tmp` or `implementation-artifacts/6-18-split/`), never the crate.

**AC6 — Layout.**
- **Production:** the 15 files of D1, with the item mapping of `6-18-split/production-map.txt`. The table is in Dev Notes.
- **Tests:** the files of D2 as corrected below, plus `api/tests/fixtures.rs` (D5):
  - `tests/mod.rs` holds only the harness, with no `#[test]`;
  - every `#[test]` sits in the file that mirrors the production code it exercises.

**AC7 — Records.**
- **Architecture (`moonblokz-info`):**
  - §4.1 (`:496-556`): the title, and the `api.rs` node shown as `api/` with its child modules. The "18 methods" is already stale: there are 15 `pub` methods plus `BUILD_LIMITS`.
  - §4.2 `:570` and `:582`;
  - §8 table `:852`, `:856`;
  - §9.2 `:891`.
  - Each names the child file instead of `api.rs`.
- **Decision register:**
  - DEC-171 (`:116`) gets an as-built note: the walk lives in `api/switch.rs`.
  - New row DEC-266: `Blockchain` logic lives in child modules of `api` with `pub(super)`, never through sibling-module field widening.
  - DEC-267 (D5) and DEC-268 (D6).
  - DEC-153 (`:104`) is history and is left unchanged.
- **Index** `:226`: the module list names the `api/` child modules.
- **`project-context.md`:** a rule to cite code by file and function name, not by line number.
- **Source comments** that point at `api.rs` move to the child file, in one commit after the move commits:
  - `blocks.rs:383`;
  - `chain_heads.rs:132`, `:171`;
  - `reconciliation.rs:3-8`;
  - `staged_validation.rs:11`, `:65`, `:274`;
  - inside the moved code, `api.rs:6615` and `:8765` (in their new files).

  This commit changes comments only.
- **Done stories:** their `api.rs:NNNN` citations (33 story files) are history and stay unchanged.

## What the measurement changed (against the proposal)

- **`pub(super)` count:**
  - **Measured:** 85 items, out of 176 `impl` methods plus 72 top-level items.
  - **Breakdown:** 73 are called from another production file, and 12 are called only from tests: `exact_view`, `rebuild_block_tree_from_storage`, `switch_target`, `switch_toward`, `undo_active_head`, `previous_seed_sources`, `promote_replayed`, `judge_evidence`, `extension_preserves`, `creator_block_at`, `in_subgroup_at`, `chain_info_at_head`.
  - **Why the tests count:** a test in `api::tests::*` sees a private item of `api::switch` only if it is `pub(super)`. The proposal's "89 of 188" did not count test callers separately.
  - **Approximate:** the scan matches names, and the compiler decides.
- **Shared private types stay in `api/mod.rs`:** a private type used by two or more files, tests included, stays there. That covers `AboveP`, `PrePass`, `Projected`, `BlockDerivation`, `ConfigPreload`, `NO_OPEN_RUN` and `SwitchOutcome`, so no struct field needs a visibility token.
- **Single-user private types move with their user:**
  - `RebuildStats` → `restart.rs`;
  - `SideWalk` → `forward.rs`;
  - `MAX_BALANCE_ENTRIES` → `switch.rs`;
  - `ChainInfoAtHead` + its `impl` → `chain_config.rs`.

  So `mod.rs` is about 806 lines, not 600, and includes the 160-line `ValidationReason` / `ProcessingError` block.
- **Shared test fixtures:**
  - **Measured:** 102 non-test items (1 821 lines) from 11 story sections are used by another test file:
    - `TestChain`, `new_w6_chain`, `Chain16`, `receive`, `head_of`;
    - the 6.2 vote-header helpers and the 6.4 support chain;
    - 6.6's `proposer_chain` / `evidence_of` / `plant`, among others.
  - **What the proposal missed:**
    - It named two fixture files.
    - Its "6.2 real vote headers" and "6.4 multi-creator chain" sections also hold 13 and 25 tests. Those tests go to `tests/forward.rs` (FR21 branch value) and `tests/support.rs`.
- **Fixture visibility:** under D2's `tests/fixtures/` directory, a `pub(super)` item is visible only inside `tests::fixtures`; hence D5 (a), a flat `tests/fixtures.rs`.
- **The harness block holds 17 tests** (`:9430-10617`), so the D2 mirror rule gives them files:
  - 12 init / walking-skeleton tests → `tests/genesis.rs`, which the proposal lacks;
  - 5 configuration / chain-info tests → `tests/chain_config.rs`: `code_baked_defaults_reproduce_the_retired_stub`, `unconfigured_node_falls_back_to_the_framing_bound_and_idles`, `chain_info_reaches_the_scheduler_in_ready`, `chain_info_reads_the_derived_watermark`, `chain_info_is_declined_while_collecting`.
- **AC5's "verbatim except visibility, `use` and `mod`" cannot hold literally:**
  - each child file repeats the `impl` header;
  - the tests dedent by four spaces;
  - rustfmt may re-wrap.

  AC5 therefore compares whitespace-free items.

## Decisions

**Ratified (Project Lead, 2026-11-19):**
- **D1** (a) — 15 production files.
- **D2** (a) — tests mirror the production modules, story numbers stay in the doc comments, and shared fixtures are separated.
- **D3** (a) — this story runs right after the 6.7 merge.
- **D4** (a) — `api.rs` only.

**D5 — shared test fixtures (RATIFIED (a), Project Lead, 2026-11-19; proposed DEC-267).** 102 items, 1 821 lines.
- **(a) Chosen:** one file, `api/tests/fixtures.rs`, a direct child of `api::tests`.
  - Visibility: the items are `pub(super)`, which reaches every test file; `tests/mod.rs` has `use fixtures::*;`. This keeps AC2's single visibility token.
  - Order: the items keep their original order and story banners, so the move check stays order-preserving.
  - Cost: at about 1 820 lines it is larger than any production file. Test files of 1 400–1 900 lines already exist.
- **(b) D2's directory:** `api/tests/fixtures/{chains,blocks,vote_headers,support_chain,proposer}.rs`, grouped by content.
  - Cost: the items need `pub(in crate::api::tests)`, a second visibility form (test-only, narrower than `pub(crate)`), and the grouping is a judgment the reviewer must check.
- **(c) No moves:** fixtures stay in their story file with `pub(super)`, and other test files import them from there (`use super::forward::{head_of, receive};`).
  - Benefit: the smallest move.
  - Cost: test files depend on each other, which D2's "shared fixtures go to `api/tests/fixtures/`" rules out.

**D6 — new-file headers (RATIFIED (a), Project Lead, 2026-11-19; proposed DEC-268).**
- **(a) Chosen:** each new file gets a `//!` header of 1–3 lines naming its FR area and owning stories (for example `//! FR23 chain switch: comparison, backward / forward walk, restore (Stories 6.2, 6.3).`).
  - Why: it makes the boundary visible in the tree, which is the proposal's "Ownership" motive.
  - Cost: about 30 lines in total, comments only.
- **(b)** No headers; the move stays strictly mechanical.

## Tasks / Subtasks

- [x] **Task 0 — Preconditions (AC5).**
  - [x] `main` is up to date, and no other `moonblokz-blockchain` branch or PR is open.
  - [x] Create branch `story-6-18-api-module-split` off `main`, in the repo's own directory (no worktree).
- [x] **Task 1 — Baselines (AC1–AC3).** At `a85fb12`, per scheme, save the following to the job scratch:
  - [x] the sorted test list;
  - [x] the Miri-filter list (`cargo test init_ -- --list`);
  - [x] the doc file and anchor lists, and the `cargo doc` warning count;
  - [x] the footprint JSON (taken by the AC3 run itself: `--base moonblokz-blockchain=a85fb12` builds the baseline).
- [x] **Task 2 — Move-check script (AC5).**
  - [x] Write it, using `split_map.py`'s parser: whitespace-free item multisets, visibility tokens dropped, the allowed classes.
  - [x] Prove it on a deliberate one-line edit: it must report the edit.
- [x] **Task 3 — Commit 1: `git mv src/api.rs src/api/mod.rs` (AC5.1).**
  - [x] Build, test, `git show --stat -M` (100 %).
- [x] **Task 4 — Commit 2a: tests to `api/tests/mod.rs` (AC5.2).**
  - [x] Dedent, `#[cfg(test)] mod tests;` at the end of `mod.rs`, `cargo fmt`.
  - [x] The move check is empty, and the suite passes.
- [x] **Task 5 — Commit 2b: test files (AC5.2, AC6).**
  - [x] Split `tests/mod.rs` into the test table below and `tests/fixtures.rs` (D5; shared items in their original order with their story banners, `pub(super)`, and `use fixtures::*;` in `tests/mod.rs`).
  - [x] The 17 harness tests go to `genesis.rs` / `chain_config.rs`.
  - [x] The 13 + 25 fixture-section tests go to `forward.rs` / `support.rs`.
  - [x] Each file starts with `use super::*;`; add `pub(super)` where the compiler asks.
  - [x] The move check is empty, and the AC1 list is equal.
- [x] **Task 6 — Commits 3…: production split (AC2, AC5.3, AC6).**
  - [x] One commit per target file, in this order: `outcomes`, `genesis`, `acquisition`, `restart`, `admission`, `step`, `forward`, `switch`, `window`, `support`, `proposer`, `evidence`, `chain_config`, `calls`.
  - [x] Per commit:
    - move the file's items, in their original order;
    - open the `impl` block with the copied header;
    - add `use super::*;`;
    - add `pub(super)` only on items called from outside the file;
    - run the move check, build, and run the `schnorr` suite.
  - [x] `outcomes`: add `pub use outcomes::{…}` in `mod.rs` with the 17 public types.
- [x] **Task 7 — Verification (AC1–AC4).**
  - [x] All gates under the three schemes.
  - [x] The test lists, the Miri list and the doc lists are equal to the Task 1 baselines.
  - [x] The footprint for the three schemes; explain any flash difference (the `.rodata` path strings, Dev Notes).
  - [x] Confirm that the final `pub(super)` set is exactly what the compiler required: removing any one fails the build.
- [x] **Task 8 — Comment pointers (AC7).**
  - [x] One commit, `docs(blockchain): point comments at the api/ child modules`, comments only.
- [x] **Task 9 — Knowledge base and records (AC7).**
  - [x] `moonblokz-info` PR: architecture §4.1 / §4.2 / §8 / §9.2, DEC-171 note, DEC-266, index `:226`. D5 and D6 stay story-only, with no DEC-267 / DEC-268 (register scope; Project Lead accepted at code review, 2026-11-19).
  - [x] Add the `project-context.md` rule.
  - [x] Run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` at review: no finding names 6.18. Rerun it after `done`, when the post-merge cleanup runs.
- [x] **Task 10 — PRs.**
  - [x] Push, then open draft PRs against `main`: blockchain, and moonblokz-info. They are not stacked.
  - [x] The blockchain PR body carries the commit list, the move-check output, the test-list equality and the footprint table.

### Review Findings

Code review 2026-11-19, three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor), review mode "full". Result: 2 decision-needed, 9 patch, 0 defer, 10 dismissed. All resolved on 2026-11-19: both decisions accepted and all 9 patches applied.
- **Blockchain:** `9f9d5b6` (order) and `4be506e` (comments).
- **KB:** `998e7be`.
- **Tooling:** `movecheck.py` hardened, with `movecheck_selftest.py` proving it.
- **Records:** this file, and the footprint JSON enriched with the function counts and bytes.

- [x] [Review][Decision] **No DEC-267 / DEC-268 rows for D5 / D6** — RESOLVED (Project Lead, 2026-11-19): (a) accepted. D5 and D6 stay story-only, and Task 9's text is corrected.
  - Original finding: — AC7 and Task 9 name them, but the register's own scope (`moonblokz-decision-register.md:5`) keeps implementation-detail rulings that change no behaviour in the story files. Task 9 is ticked although the rows are absent.
  - (a) Accept: D5 and D6 stay story-only, and Task 9's text is corrected.
  - (b) Add DEC-267 and DEC-268 to the register.
- [x] [Review][Decision] **AC2 / AC3 literal deviations** — RESOLVED (Project Lead, 2026-11-19): (a) accepted both. They were re-measured after the fixes and are unchanged.
  - Original finding: **AC2 / AC3 literal deviations: `.text` +4 B, and 17 rustdoc redirect stubs** — AC3 sends any `.text` difference to the Project Lead.
  - **The +4 B.** `.text` is +4 B in each scheme. It is inter-function alignment padding: `.rodata`, `.data` and `.bss` are equal, and the function-size multisets are equal (467 / 454 / 463 functions). AC5's order rule forces the new function order.
  - **The stubs.** AC2's doc file list gains 17 `api/outcomes/*.html` redirect stubs, the same mechanism as `lifecycle/enum.LifecyclePhase.html`. The anchors and the warning count are equal.
  - (a) Accept both as explained.
  - (b) Investigate further before merge.
- [x] [Review][Patch] **Harden the move check, then rerun it on all 18 commits** [`6-18-split/movecheck.py`]. Its blind spots:
  - a code line joined onto a `//` comment;
  - whitespace inside string literals (keeping Rust's `\`-continuation semantics);
  - the trailing-comma rule, which should drop a comma only before a newline and a closer;
  - brace pairing, which should be limited to `|…| { e }` → `|…| e`;
  - attributes attached to `use` / `mod` units, and `#[cfg(test)]` directly above `mod tests;`;
  - units moving between production and the test tree;
  - an empty original-header set.
- [x] [Review][Patch] **`ChainInfoAtHead` and its impl precede the `Blockchain` impl** [`src/api/chain_config.rs:8-20`]. AC5 requires the original relative order, which put them after it.
- [x] [Review][Patch] **`tests/utxo.rs` header names a nonexistent `api/utxo.rs`** [`src/api/tests/utxo.rs:1`]. The UTXO checks are in `api/step.rs`.
- [x] [Review][Patch] **`tests/mod.rs` header claims a one-to-one mirror and "chain constructors"** [`src/api/tests/mod.rs:1-3`]. `utxo.rs` has no production twin; `calls`, `step` and `outcomes` have no test file; most constructors are in `fixtures.rs`.
- [x] [Review][Patch] **The `saw_balance_block` pointer was dropped instead of moved** [`src/api/step.rs:779`]. It should name the `derive_block` branch.
- [x] [Review][Patch] **"deleted the third one with `chain_config.rs`" now reads as `api/chain_config.rs`** [`src/chain_heads.rs:173`]. The sentence means the old crate-level module.
- [x] [Review][Patch] **The `proposer.rs` header omits part of the file's contents** [`src/api/proposer.rs:1-2`]: the grace seam, the circulating-currency stub and the re-entry after a failed restore.
- [x] [Review][Patch] **KB wording** [`moonblokz-info` architecture §4.1 / §4.2, DEC-266].
  - The `reconciliation.rs` row still says "private `Blockchain` methods in `api/switch.rs`", although several of them are `pub(super)` now.
  - The §4.1 note and DEC-266 cover only cross-file callers. They omit the items that are `pub(super)` for the tests only, and the two types returned by `pub(super)` functions.
- [x] [Review][Patch] **Story record accuracy** [this file].
  - `mod.rs` is 874 lines, not 876.
  - The "after `done`" built-check rerun is ticked although it is still pending.
  - The footprint JSON lacks the per-function evidence (function counts and the size-multiset check).

## What does not exist (do not assume it)

- **No `cargo-public-api`.** It is not installed. AC2 uses `cargo doc` output instead.
- **No `api/` directory, and no other split precedent in the crate.** Every module is a single file.
- **No line-number citations inside the source.** `grep 'api\.rs:[0-9]'` over `src` is empty. Only the eight prose pointers of AC7 name `api.rs`.
- **No `#[path]`, `include_*!` or `macro_rules!` in `api.rs`.** Three `cfg(feature …)` attributes travel with their items.
- **No use of `ParentRecoveryRequest`'s private fields outside its own `impl`.** The `missing_parent_hash` hits in `chain_heads.rs` are a different struct's field, so the type moves to `outcomes.rs` safely.

## Dev Notes

### Rust visibility mechanics (why this works)

Verified on 2026-11-19 on a toy crate with the same shape (rustc / clippy 1.91, `-D warnings`):
- **Unused imports:** an import in `api/mod.rs` that only a child uses through `use super::*;` raises no `unused_imports`.
- **Flat fixtures:** a test in `api/tests/switch.rs` reaches a `pub(super)` fixture in the flat `api/tests/fixtures.rs`, a `pub(super)` method in `api/child.rs`, and a private field of a struct in `api/mod.rs`.
- **Fixture directory:** the same fixture in `api/tests/fixtures/x.rs` with `pub(super)`, re-exported by `pub(super) use x::*;`, fails with E0425 in `switch.rs`.

- **Private items.** A private item is visible in its module and in every descendant.
  - `Blockchain`'s fields and every private type and function that stays in `api/mod.rs` are visible to each `api::<child>` and to `api::tests::*`.
  - A private method defined in `api/switch.rs` is visible only in `api::switch`.
  - `pub(super)` on that method makes it visible in `api` and every descendant, tests included.
  - Inherent-method visibility does not depend on the module path, so a `pub fn` in `api/calls.rs` is still public API.
- **Fixture directory.** `pub(super)` in `api/tests/fixtures/x.rs` means "visible in `api::tests::fixtures`" and does not reach `api::tests::switch`. A glob re-export cannot widen it. This is D5's reason.
- **Glob imports.**
  - `use super::*;` in a child imports the parent's private items and its private `use` imports. Each production child and each test file can therefore start with `use super::*;` instead of restating import lists.
  - An import used only through a child's glob counts as used, so `api/mod.rs` keeps its current import block.
  - Two globs that bring the same name are a loud ambiguity error (E0659) at the point of use, never a silent re-binding. A name defined in the test file itself still shadows a glob.
- **Placement of `#[cfg(test)] mod tests;`.** It goes last in `api/mod.rs`; clippy's `items_after_test_module` fires otherwise.

### Production layout (D1, measured at `a85fb12`)

Lines include doc comments. Spans and users are in `6-18-split/production-map.txt`. "S" marks the `pub(super)` items.

| File | Lines | Items (S = needs `pub(super)`) |
|---|---:|---|
| `mod.rs` | ≈ 806 | imports `:21-68` (incl. `pub use LifecyclePhase`); the crate-error enums `SnakeChainWindowError`, `AdmitError`, `ProcessingError`, `UtxoSpendError`, `ValidationReason`; `APrime` + `impl`; `UTXO_BITFIELD_WIDTH` + its assert; `Projection` + `impl`, `TailStep`, `Extension`, `ChildStep`, `SwitchOutcome`, `PrePass`, `NO_OPEN_RUN`, `is_evidence`, `AboveP`, `Projected`, `BlockDerivation`, `ConfigPreload`; the `Blockchain` struct (`:1076-1264`); the shared readers `header_at`, `header_votes_at`, `ancestor_at`, `view_retained`, `delete_subtree_with_followup`; `mod` declarations, `pub use outcomes::{…}`, `#[cfg(test)] mod tests;` |
| `outcomes.rs` | ≈ 347 | `NextCall`, `CallResult`, `GenesisRejectReason`, `GenesisBlocks`, `InitOutcome`, `RestartRejectReason`, `ReceiveTransactionOutcome`, `LocalTransactionOutcome`, `BalanceQueryError`, `BlockQueryError`, `TransactionState`, `TxStateQueryError`, `ReceiveBlockOutcome`, `ReceiveSupportOutcome`, `RejectReason`, `ParentRecoveryRequest` + `impl`, `TickOutcome` (all `pub`; re-exported) |
| `genesis.rs` | ≈ 609 | `BUILD_LIMITS`, `init`, `new`, `process_genesis`, `abandon_genesis`, `current_phase`, `set_lifecycle_phase`, `is_ready` |
| `acquisition.rs` | ≈ 1 073 | `evaluate_stopping_condition`, `drive_dominant_chain_acquisition`, `reset_vote_engine` S, `recover_from_failed_pass`, `run_processing_pass`, `vote_seeded` S, `vote_seeded_below` S |
| `restart.rs` | ≈ 510 | `RebuildStats`, `initialize_from_storage`, `exact_view` S, `durable_blocks_present`, `durable_scan_limit`, `rebuild_block_tree_from_storage` S, `seed_missing_parent_hashes` S, `unlink_dangling_parents` S, `previous_hash_of`, `reestablish_tentative_chain_config` |
| `admission.rs` | ≈ 505 | `tier1_admit`, `persist`, `receive_block` |
| `step.rs` | ≈ 997 | `fees_and_utxo_outputs` S (free fn), `validate_and_derive_block` S, `derive_block` S, `commit_block` S, `apply_transaction`, `apply_complex`, `invert_transactions` S, `invert_complex`, `check_vote_target`, `check_node_id_in_range`, `verify_block_creator_signature` S, `key_is_branch_independent` S, `signatures_accepted` S, `verify_tx_signature`, `resolve_and_spend_utxo`, `locate_utxo_source` S, `utxo_output_of` S |
| `forward.rs` | ≈ 553 | `SideWalk`, `tier2_check` S, `judge_head_extension` S, `dropped_by_extension`, `promote_head_extension` S, `drive_forward_extension` S, `connect_side_branches` S, `is_pending_side_head`, `walk_side_branch`, `side_value`, `mark_connected`, `connect_judged_side_block` S, `best_stored_child`, `child_rank`, `apply_stored_child` S |
| `switch.rs` | ≈ 738 | `MAX_BALANCE_ENTRIES`, `head_rank`, `active_rank`, `is_admissible_head`, `consider` S, `switch_target` S, `compare_and_switch` S, `reenter_collecting` S, `switch_toward` S, `abort_switch`, `unwind_virtual_advances`, `releases_will_succeed`, `common_ancestor`, `in_place_switch_allowed`, `next_toward`, `switch_signature_prepass`, `undo_active_head` S, `balance_owners`, `previous_seed_sources` S, `undo_committed_block`, `promote_replayed` S, `commit_switch`, `restore_original`, `on_path_to`, `stop_restore`, `delete_offender` |
| `window.rs` | ≈ 403 | `new_tail_step` S, `tail_successor` S, `tail_step_at`, `promote_candidate_active` S, `window_tail_sequence` S, `establish_snake_chain_window` S, `build_active_set`, `build_active_set_over` S, `reclaim_out_of_bound` S, `delete_forks_at`, `horizon_root` S, `advance_snake_chain_tail`, `release_beyond_horizon` |
| `support.rs` | ≈ 834 | `receive_support`, `support_is_acceptable`, `is_own_tuple`, `accumulate_support`, `registered_key` S, `approval_live` S, `approval_live_ram` S, `approval_live_reads`, `approval_live_reads_with` S, `holds_own_evidence`, `holds_evidence_at`, `evidence_deviation`, `on_chain_support_holds`, `off_chain_u_block_stops`, `support_signature_holds`, `support_verifies`, `evaluate_support` S, `extension_preserves` S, `active_above` S, `creator_block_at` S, `in_subgroup_at` S, `parent_set_correction` S, `sign_support` |
| `proposer.rs` | ≈ 629 | `open_approval`, `ranked_subgroup`, `rank_subgroup` S, `physical_counter_tail` S, `approval_parent_holds` S, `build_evidence_block`, `aggregate_supports`, `post_deviation_header`, `vote_projection` S, `reenter_after_failed_restore` S, `vote_step`, `approval_step`, `grace_admits` S, `circulating_currency_at` S |
| `evidence.rs` | ≈ 602 | free fns `run_after` S, `run_before` S, `deviation_sum` S, `late_room` S, `is_late` S, `run_rules` S, `slot_rule` S; methods `judge_evidence` S, `evidence_members`, `verify_evidence_aggregate`, `deviation_run_at` S, `check_run_rules` S, `judge_evidence_step` S |
| `chain_config.rs` | ≈ 556 | `held_chain_config_content` S, `scan_candidate_chain_config` S, `candidate_block_exceeding_size_limit` S, `reevaluate_retained_blocks_against_lock` S, `commit_durable_chain_config` S, `delete_mismatching_chain_config_blocks` S, `candidate_chain_config_readable_match` S, `chain_config_block_matches_lock`, `chain_config_block_content_verdict`, `adopt_candidate_chain_config` S, `durable_chain_config_content`, `active_chain_length`, `verification_horizon`, `max_node_count` S, `held_max_utxo_outputs` S, `enforceable_max_utxo_outputs` S, `block_size_limit` S, `enforceable_block_size_limit` S, `parent_recovery_intervals` S, `chain_info_at_head` S, `ChainInfoAtHead` + `impl ChainInfoSource` |
| `calls.rs` | ≈ 224 | `local_node_id`, `on_tick`, `receive_transaction`, `submit_local_transaction`, `next_parent_recovery_call` S, `current_active_head`, `query_balance`, `query_block_by_hash`, `query_block_by_sequence`, `query_transaction_state`, `active_snake_chain_window` S, `block_tree_contains`, `block_tree_len` |

**Visibility already in place.** The 18 `pub(crate)` methods that move are visible already, so their tokens stay as they are: `new`, `set_lifecycle_phase`, `is_ready`, `evaluate_stopping_condition`, `tier1_admit`, `open_approval`, `build_evidence_block`, `approval_step`, `drive_dominant_chain_acquisition`, `recover_from_failed_pass`, `run_processing_pass`, `resolve_and_spend_utxo`, `advance_snake_chain_tail`, `block_tree_contains`, `block_tree_len`, `durable_chain_config_content`, `active_chain_length`, `verification_horizon`. The same holds for the 15 `pub` methods and `BUILD_LIMITS`.

**Placement calls the proposal left open:**
- `local_node_id` → `calls.rs`;
- `chain_info_at_head` / `ChainInfoAtHead` → `chain_config.rs`, since its only production caller is the configuration resolution;
- the tail-step helpers `new_tail_step` / `tail_successor` / `tail_step_at` → `window.rs`.

A different placement in review is fine if the move check stays empty and the proposal's FR area holds.

### Test layout (D2, corrected; sizes before D5's fixture extraction)

| File | From (sections at `a85fb12`) | Tests |
|---|---|---:|
| `tests/mod.rs` | harness `:9430-10617` minus its 17 tests | 0 |
| `tests/genesis.rs` | 12 harness tests (init, walking skeleton) | 12 |
| `tests/admission.rs` | 4.2 `:10618`, 4.4 `:10733`, 5.1 `:10949`, 6.15 `:21448` | 24 |
| `tests/acquisition.rs` | 5.2 `:11132`, 5.3 `:11642`, 5.5 `:12321` | 41 |
| `tests/chain_config.rs` | 5.9 `:13245` + 5 harness tests (5.8, 5.12) | 25 |
| `tests/restart.rs` | 5.10 `:14121` | 22 |
| `tests/window.rs` | 9.1 `:15006`, 6.14 `:20782` | 26 |
| `tests/utxo.rs` | 6.8 `:15791` | 23 |
| `tests/forward.rs` | 6.0 `:16689`, 6.1 `:17918`, the 13 tests of 6.2 "real vote headers" `:17982` | 34 |
| `tests/switch.rs` | 6.2 FR22 / FR28 `:18859`, 6.3 `:19706` | 30 |
| `tests/support.rs` | 6.4 `:21591`, the 25 tests of "6.4 fixtures" `:21700`, 6.5 `:22582` | 61 |
| `tests/proposer.rs` | 6.6 `:23400`, 6.6 review `:24660` | 38 |
| `tests/evidence.rs` | 6.7 `:24996`, review `:25720`, follow-up `:26518` | 46 |
| **Total** | | **382** |

Shared fixtures go to `tests/fixtures.rs` (D5). `test-map.txt` lists all 102 items with their sections and users; non-shared helpers stay with their tests. The fixtures per origin section, in lines:

| Section | Lines |
|---|---:|
| 4.2 / 4.4 / 5.1 | 106 |
| 5.2 / 5.3 / 5.5 | 399 |
| 5.10 | 12 |
| 9.1 / 6.14 | 51 |
| 6.8 | 114 |
| 6.0 / 6.1 | 336 |
| 6.2 vote headers | 232 |
| 6.2 / 6.3 | 44 |
| 6.4 / 6.5 | 57 |
| 6.4 chain | 332 |
| 6.6 | 138 |

The scan matches names and may over-count a few common names (`slot`, `held`, `v`), so the compiler decides.

### Verification commands

- **Test list.** Run per scheme:

  ```sh
  cargo test --lib --no-default-features --features S,block-size-2016 -- --list 2>/dev/null \
    | grep ': test$' | sed -E 's/^api::tests::[a-z_0-9]+::/api::tests::/' | sort
  ```

  - Run it under `bash -c` for the three-scheme loop (zsh does not word-split).
  - Baseline: 523 lines.
  - The `sed` folds the new file level. Test names are unique inside today's single `api::tests`, so the fold cannot merge two tests.
- **Miri list:** `cargo test --lib init_ -- --list`, equal before and after. Then the gate itself, `cargo +nightly miri test init_`.
- **Docs:**

  ```sh
  cargo doc --no-deps --no-default-features --features schnorr,block-size-2016
  find target/doc/moonblokz_blockchain -name '*.html' | sort
  grep -oE 'id="(method|associatedconstant)\.[A-Za-z_0-9]+"' target/doc/moonblokz_blockchain/api/struct.Blockchain.html | sort
  ```

  The `[src]` links change and are not compared.

### Footprint (AC3): what may differ, and how to show it

- **Panic locations (unverified hypothesis).**
  - The node and probe builds are `panic = "abort"`, with no `-Zlocation-detail=none`. Every surviving panic site (bounds checks, `unwrap`, arithmetic in debug-asserted paths) keeps a `core::panic::Location` in `.rodata` that points at its file-name string.
  - Today that string is one `…/src/api.rs`. After the split it is one per child file that still contains a surviving panic site, so `.rodata` may grow by the bytes of up to 14 new path strings. That is a few hundred bytes with absolute paths.
  - Line and column change, but `Location`'s size does not.
- **How to show it.**
  - Compare section sizes (`arm-none-eabi-size -A` on the probe ELF the tool builds).
  - Compare `strings -a` output filtered to `moonblokz-blockchain/src/api`.
  - The `.rodata` delta must equal the added path bytes plus alignment.
- **`.text`.**
  - It should be identical. Function order inside the single LTO unit can still change with module order (symbol hashes include the def path), so 2-byte alignment shifts are possible.
  - Any `.text` difference goes to the Project Lead with a per-symbol comparison (`arm-none-eabi-nm --size-sort`), before merge.
- **Stack and static RAM.** Stack frames per root and static RAM must be identical: no function body changes and no `#[inline(never)]` moves.

### Pitfalls

- **Re-wrapping is not an edit.** rustfmt may join or split lines after the dedent or a `pub(super)` insertion, which is why AC5 compares whitespace-free items. Do not hand-edit formatting.
- **Do not "fix" anything during the move.** A duplicate, a stale comment or a dead branch found in the move goes to `deferred-work.md` under a "Story 6.18" heading. The only comment edits are AC7's pointer commit.
- **Order matters for review.** Keep each item's relative order and its story banner. Reordering defeats `--color-moved` and `git blame -C -C`.
- **Glob ambiguity.** Fix it by moving the fixture to `tests/fixtures.rs` or by an explicit `use`, never by renaming.
- **Doc links.** `[`Blockchain::init`]`-style intra-doc links in `outcomes.rs` need `Blockchain` in scope; the `use super::*;` provides it. The `cargo doc` warning count must not rise.
- **Mutation-run hygiene does not apply.** There is no mutation testing in this story, so the backup / restore rule is not triggered.
- **Test-thread stack.** Test bodies are unchanged, so their frames are unchanged. A stack overflow after the move means a body changed.

### Memory and binary size (system-constraints §0)

- **RAM, `.text` and stack:** unchanged by construction (AC3).
- **Flash:** at most the panic-path strings above.
- **Code:** no new code, only module structure.

### Knowledge-base scope (rows to update at build time, Task 9)

- **Operating model:** no row names `api.rs`, Story 6.18 or a module file, so nothing to update. Searched for "6.18", "api.rs" and "api/".
- **Architecture:**
  - §4.1 `:496-556`;
  - §4.2 `:570` (`receive_support` → `api/support.rs`) and `:582` (step and forward driver → `api/step.rs` / `api/forward.rs`);
  - §8 `:852`, `:856` (spine → `api/restart.rs` / `api/acquisition.rs`);
  - §9.2 `:891` (`switch_toward` → `api/switch.rs`).
- **Decision register:** DEC-171 `:116` as-built note; DEC-266 (child-module rule), DEC-267 (D5), DEC-268 (D6).
- **Index:** `:226`.
- **Outside the KB:** `_bmad-output/project-context.md`, the citation rule.

### Divergences found (report, do not resolve silently)

- **The proposal's counts.** "89 of 188" and "two fixture files" are superseded by the measurement: 85 `pub(super)`, of which 12 are needed only by tests, and 102 shared fixtures. `epics.md:1973` repeats "89 of 188".
- **AC5's literal wording** in `epics.md:1985-1991` and the proposal: see AC5; the clarification is unavoidable in Rust.
- **D2's `tests/fixtures/` directory conflicts with "the only added visibility is `pub(super)`."** D5 (a) resolves it with a flat `tests/fixtures.rs`.
- **The proposal's test table** has no `tests/genesis.rs`, and it files the two fixture sections' 38 tests as fixtures.
- **Architecture §4.1's "public struct + 18 methods"** is already stale: 15 `pub` methods plus `BUILD_LIMITS`, 18 `pub(crate)`, 176 in all.
- **The `mod.rs` size.** The proposal's ≈ 600 lines omits the 160-line crate-error block and the imports; the measured figure is ≈ 806.

### Out of scope

- Renames, signature changes, logic edits and deduplication.
- Moves into the sibling modules (`intake.rs`, `approval.rs`, `chain_heads.rs`, …).
- Splitting `chain_heads.rs` (88 KB) or `staged_validation.rs` (62 KB) (D4).
- Rewriting done stories' `api.rs:NNNN` citations.

### Project Structure Notes

- **`moonblokz-blockchain`:**
  - `src/api.rs` → `src/api/mod.rs` + 14 child files;
  - `src/api/tests/mod.rs` + 13 test files + `tests/fixtures.rs`;
  - comment-only edits in `blocks.rs`, `chain_heads.rs`, `reconciliation.rs`, `staged_validation.rs`.
  - `lib.rs` is unchanged (`pub mod api;` resolves `api/mod.rs`).
- **No other crate changes.** `chain-types`, `vote`, `mempool`, `configuration`, `crypto-lib`, `storage` and `moonblokz-node` are untouched.
- **`moonblokz-info`:** the architecture, decision register and index.
- **Commits:**
  - `refactor(blockchain): …` for the moves;
  - `docs(blockchain): …` for the pointer commit.
  - Each carries a "Story 6.18 (ACn)." trailer and the Co-Authored-By line.
  - The branch is `story-6-18-api-module-split`.
  - Open a draft PR with `gh pr create --draft --base main`, never stacked.

### References

- `_bmad-output/implementation-artifacts/proposal-api-module-split.md` (accepted D1–D4; layout tables, AC1–AC6, risks).
- `_bmad-output/implementation-artifacts/6-18-split/`: `split_map.py`, `production-map.txt`, `test-map.txt`.
- `_bmad-output/planning-artifacts/epics.md` Story 6.18 `:1954-2002`.
- `moonblokz-blockchain/src/api.rs` at `a85fb12`:
  - imports `:21-68`;
  - outcome types `:69-506`;
  - crate errors `:513-679`;
  - private types `:680-1075`;
  - `Blockchain` `:1076-1264`;
  - `impl` header `:1265-1285`;
  - methods `:1286-9411`;
  - `ChainInfoAtHead` `:9414-9429`;
  - tests `:9430-26707`.
- `moonblokz-blockchain/src/lib.rs:27-53`; `src/intake.rs:25`, `:229`; `src/chain_heads.rs:54`.
- `moonblokz-info/moonblokz-blockchain-architecture.md` §4.1 `:494-556`, §4.2 `:558-582`, `:852`, `:856`, §9.2 `:891`.
- `moonblokz-info/moonblokz-decision-register.md` DEC-153 `:104`, DEC-171 `:116`.
- `moonblokz-info/moonblokz-index.md:226`.
- `moonblokz-info/moonblokz-system-constraints.md` §0, §0.1.
- `tools/footprint/footprint.py` (`--base`, `--scheme`, `--json`).
- `moonblokz-node/Cargo.toml:53-60` (release profile: `lto`, `opt-level = "z"`, `codegen-units = 1`, `panic = "abort"`).

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), dev-story 2026-11-19.

### Debug Log References

- Baselines at `a85fb12` (job scratch): 523 tests per scheme, Miri filter `init_` 6 tests, 27 doc pages, 23 `Blockchain` anchors, 9 `cargo doc` warnings.
- Tools in `6-18-split/`:
  - `split618.py`: the generator. It moves units verbatim from `a85fb12:src/api.rs`.
  - `units.py`: the shared unit parser.
  - `rustlex.py`: finds lines that start inside a literal.
  - `movecheck.py`: the AC5 move check.
  - `visloop.py`: derives `pub(super)` from compiler errors.
  - `minimality.py`: the AC2 one-at-a-time removal.
  - `fp_sections.sh`: the AC3 same-path footprint comparison.
  - `vis-tests.txt`, `vis-prod.txt`: the derived visibility sets.
- Bash 3.2 has no associative arrays. The first commit loop mislabelled one local, unpushed commit; it was reset to `db774c4` and redone.

### Implementation Plan

- **Generator, not hand edits.** The split is generated from the pre-split file. Units are items with their attached docs, attributes and comments, plus standalone comment banners. They partition the file losslessly, and an assert checks that.
- **Visibility from the compiler.** `pub(super)` is not taken from the name scan:
  1. generate with no tokens;
  2. map the privacy and not-found errors to their definitions;
  3. add the tokens and repeat until the build is clean.
- **Commits.** Each production file is one commit, generated incrementally with the final visibility set. Each commit passed clippy `-D warnings`, the 523 `schnorr` tests and the move check.

### Completion Notes List

- **Built:** AC1–AC7.
- **Commits.** `moonblokz-blockchain` `story-6-18-api-module-split` has 18 commits on `a85fb12`, in draft PR #39:
  - `f999bc6`: the rename;
  - `10f70ff` (2a) and `db774c4` (2b): the test move;
  - `c947519` … `25816d4`: one commit per production file, 14 in all;
  - `a45bba1`: the comment pointers.
- **KB.** `moonblokz-info` `kb/story-6-18-api-split` `2e41403`, draft PR #84.
- **Tests (AC1).** 523 passed under `schnorr`, `bls-min-sig` and `bls-min-pk`.
  - The sorted test lists, folded to `api::tests::`, equal the baselines.
  - The Miri filter selects the same 6 tests, and `cargo +nightly miri test init_` passes.
- **Visibility (AC2).**
  - **Production:** 87 `pub(super)` tokens, of which 85 are exactly the measured set. The other two are `RebuildStats` and `ChainInfoAtHead`: `pub(super)` functions return them, and a private type cannot appear in a wider interface.
  - **Tests:** 113 `pub(super)` tokens in `tests/fixtures.rs`.
  - **Minimal:** removing any one of the 200 tokens breaks the build (`minimality.py`, restores byte-compared, `RESTORED-OK`).
  - **Public API:** the doc anchors are equal and the warnings stay at 9 → 9. The only new doc files are 17 rustdoc redirect stubs, `api/outcomes/*.html`, that point at the unchanged pages. They come from the same mechanism as the `LifecyclePhase` re-export.
- **Footprint (AC3).** Measured on the same workspace path, `a85fb12` against the branch:
  - static RAM, every stack root, Core 1 and `MAX_NODES` fit (1087 / 258 / 211) are byte-identical;
  - flash is +4 B in each scheme.
  - **Cause of the +4 B:** `.text` alignment padding only.
    - `.rodata`, `.data` and `.bss` are identical.
    - The multiset of function sizes is identical in every scheme (467 / 454 / 463 functions); only the function order changed with the module paths.
  - **The story's hypothesis did not hold.** It predicted `.rodata` panic-path strings, but the probe contains no `api/*.rs` paths.
  - **Why same-path:** `footprint.py --base` builds the baseline under another path, which shifts it by 4 B, and it refuses `--base` for BLS.
  - **Record:** `story-6-18-review.footprint.json`.
- **Gates (AC4).** All clean:
  - clippy `-D warnings` under the three schemes;
  - `cargo fmt --check`;
  - the dep-graph check (no `embassy` / `alloc`);
  - `cargo build --release`.
- **Move check (AC5).** CLEAN for every commit.
  - rustfmt removed the redundant braces of two closure bodies when the tests were dedented (`|x| { e }` → `|x| e`). The check pairs and lists them.
  - The test dedent leaves literal contents unchanged: the 4 multi-line strings use `\` continuations.
- **Layout (AC6).**
  - **Production:** 14 child files. The largest are `acquisition` (1 099 lines) and `step` (1 023); `mod.rs` has 874 lines.
  - **Tests:** 13 test files plus `fixtures.rs` (105 items). The banners travel with their sections.
  - **Divergences from the story tables:**
    - the five section-local `use` blocks (9.1, 6.4, 6.6, 6.7) move to `tests/mod.rs`, because a `use` anywhere in the old single module applied to all of it;
    - two helpers used by exactly one other test file move to that file, not to the fixtures: `chained_node_transfer_block` → `acquisition.rs`, `bound_violating_config_builder` → `chain_config.rs`.
- **Records (AC7).**
  - **Architecture:** §4.1 (the `api/` note), §4.2 (`intake`, `reconciliation`, `approval` rows, the 6.0 note), §8 (2) and (6), §9.2.
  - **Decision register:** DEC-171 as-built note, DEC-196 code pointer, new DEC-266.
  - **Index:** the module list.
  - **`project-context.md`:** a "Citing code" section.
  - **Source:** 9 comment pointers.
- **Divergence from AC7: no DEC-267 / DEC-268 for D5 / D6.** The register's own scope says "implementation-detail rulings that change no behavior stay in their story files", and `moonblokz-info` governance wins. Both decisions are recorded here.
- **Deferred** (`deferred-work.md`, "6-18" section):
  - `api/mod.rs`'s stale Story 1.3 module doc;
  - `chain_heads.rs`'s `MAX_BLOCK_SIZE` assertion claim.
- **Operating model.** `operating-model-built-check.py` reports 3 pre-existing findings (owners 6.4 / 6.5), none naming 6.18. Its rerun after `done` remains.

### File List

- **`moonblokz-blockchain`:**
  - `src/api.rs` → `src/api/mod.rs`;
  - new: `src/api/{outcomes,genesis,acquisition,restart,admission,step,forward,switch,window,support,proposer,evidence,chain_config,calls}.rs`;
  - new: `src/api/tests/{mod,fixtures,genesis,admission,acquisition,chain_config,restart,window,utxo,forward,switch,support,proposer,evidence}.rs`;
  - comments only: `src/blocks.rs`, `src/chain_heads.rs`, `src/reconciliation.rs`, `src/staged_validation.rs`.
- **`moonblokz-info`:** `moonblokz-blockchain-architecture.md`, `moonblokz-decision-register.md`, `moonblokz-index.md`.
- **Workspace root:** `story-6-18-review.footprint.json`.
- **`_bmad-output`:**
  - `project-context.md`;
  - `implementation-artifacts/deferred-work.md`, `sprint-status.yaml` and this story file;
  - `implementation-artifacts/6-18-split/` (tools and visibility sets).

## Change Log

- 2026-11-19: create-story.
  - Reconciled epics 6.18 and the accepted proposal against `a85fb12`.
  - Measured the item mapping, `pub(super)` set and shared fixtures (`6-18-split/`).
  - Corrected the test layout (genesis file, the two fixture sections' tests).
  - Made AC5's move check whitespace- and rustfmt-tolerant.
  - Flagged the `.rodata` path-string footprint hypothesis.
  - Raised D5 (fixture placement) and D6 (file headers) for the Project Lead.
- 2026-11-19: Project Lead ratified D5 (a), one `api/tests/fixtures.rs` with `pub(super)`, and D6 (a), a `//!` header of 1–3 lines per new file. All decisions are settled, and dev-story can start with Task 0.
- 2026-11-19: dev-story: Tasks 0–10 done; status → review.
  - Blockchain PR #39 (18 commits) and KB PR #84 are open as drafts against `main`.
  - 523 tests pass under all three schemes, and every gate is green.
  - Footprint: identical apart from +4 B of `.text` alignment padding.
  - 200 `pub(super)` tokens, each one required.
- 2026-11-19: Code review.
  - **Layers:** Blind Hunter, Edge Case Hunter and Acceptance Auditor (mode "full").
  - **Triage:** 2 decisions, 9 patches, 10 dismissed. The dismissed items include the `.ok()` hidden by the diff filter, the `#[cfg(test)]` on `mod tests;`, the imports, the fixture visibility and argument order (each proven), and the codegen units (LTO, CGU = 1).
  - **Decisions:** the Project Lead accepted both. D5 and D6 get no DEC rows, and the `.text` +4 B padding and the 17 rustdoc redirect stubs stand.
  - **Patches applied:**
    - blockchain `9f9d5b6` (`ChainInfoAtHead` order) and `4be506e` (headers and pointers, comments only);
    - KB `998e7be` (`pub(super)` wording);
    - `movecheck.py` hardened (lexer, comment sentinel, verbatim literals, newline-only trailing commas, closure-only braces, `#[cfg(test)]` and tree checks, `--order`); `movecheck_selftest.py` catches all six reviewer cases;
    - the story-record corrections and the footprint JSON with function counts and bytes.
  - **Re-verified:**
    - 523 tests under each scheme, with the lists equal;
    - clippy 0, fmt, dep-graph, release build, Miri 6/6, doc anchors and warnings (9);
    - the hardened move check is CLEAN on every move commit;
    - footprint unchanged: `.text` +4 B per scheme, with function counts and bytes identical (padding outside the symbols).
  - **Status → done.**
