# Story 5.11: Active-Chain Window Capacity Split — `SNAKE_CHAIN_LENGTH_MAX` and the Chain-Configured `W` (FR56, FR8)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **Read "Ratified Decisions" before starting.** Story preparation found three questions the `epics.md` ACs do not answer — an unchecked default that lets a small build accept a window it cannot hold, the `W` the FR2 stopping condition uses while no configuration is held, and what to do with an unused `VERIFICATION_HORIZON` const generic that contradicts FR58. The Project Lead ruled on all three on 2026-10-08, before implementation.
>
> **Baseline:** `moonblokz-blockchain` `main` at `0fcbd60` (Story 5.10 merged). `cargo test --lib` = **219 passed / 0 failed** (measured 2026-10-08, ~74 s). `moonblokz-configuration` `main` at `eed5fe9`.

## Story

As a blockchain-module developer,
I want the active-chain window length to come from chain configuration, bounded by a compile-time capacity rather than *being* a compile-time constant,
so that every node on a chain retains the same window — which is what makes agreement about what has dropped out of it possible — while a node still allocates its structures at build time (FR56, FR8).

## Acceptance Criteria

**AC1 — Rename: the const generic is the build's capacity.**
`SNAKE_CHAIN_LENGTH` is renamed `SNAKE_CHAIN_LENGTH_MAX` everywhere in `moonblokz-blockchain` (struct, `impl`, `intake::classify_block` generics, the three test type aliases, doc comments) and re-documented as the local build's **capacity** of the active-chain window. Every window-length-sized structure stays sized by it, so the RAM budget is unchanged. **There are none today** — snake-chain state is two block-table indices (`api.rs:646-653`), not a `W`-sized array — so the "use only the first `W` entries" rule has no structure to apply to yet; state that in the field comment instead of inventing one. The rename alone changes no behaviour.

**AC2 — The `BuildLimits` seam passes the renamed capacity, and nothing else about it changes.**
`Blockchain::BUILD_LIMITS` (`api.rs:697-715`) passes `SNAKE_CHAIN_LENGTH_MAX` for `snake_chain_length_max`. No assertion is added and none is removed beyond the rename: the module holds no copy of the capacity to pin (spec §6; Project Lead 2026-09-03). The existing `u16`-fit assertion and Story 5.8's `limits_are_expressible` assertion keep covering it. Its doc bullet ("Before Story 5.11 the window length *is* the capacity…") is rewritten to say what is true after this story.

**AC3 — Acceptance bounds `W` by the capacity — including when the content does not declare it (Ratified Decision 1).**
`W ≤ SNAKE_CHAIN_LENGTH_MAX` is a structural acceptance bound per FR8: a chain whose window exceeds the local capacity is exact evidence of invalidity and the node cannot participate; a `W` below the capacity is permitted. The **declared** case already works (`moonblokz-configuration` `check_build_limit`, `lib.rs:1603-1622`, test `active_chain_length_is_bounded_by_the_compile_time_capacity`). This story closes the **absent** case: a content that does not declare a caller-limited parameter resolves it to the code-baked default, and acceptance must measure that default against `BuildLimits` exactly as it would a declared literal. Applies to both `CALLER_LIMITED_IDS` (`lib.rs:548-551`: `max_block_utxo_output`, `active_chain_length`). On `TEST_LIMITS`/reference limits (256, 500) nothing changes; on a build with capacity < 500, an empty content is now refused with `BoundViolation(ACTIVE_CHAIN_LENGTH)`.

**AC4 — Every site that means "the window" reads the configured `W` at the moment it is needed (FR56 no-caching).**
- **FR60 out-of-window intake classification** (`intake.rs:160-174`): inside the `Some((s_tail, s_head))` branch, read `W` from `bc.chain_config.active_configuration()` and pass `u32::from(config.active_chain_length())` to `snake_chain_window_verdict`. A window exists only in `Ready`, and `Ready` implies a durable lock, so a configuration is always present there; if it is not, skip the FR60 check (fail open exactly like `window == None`), never fall back to the capacity.
- **FR2 active-length stopping condition** (`api.rs:1225-1263`, the `segment_len >= SNAKE_CHAIN_LENGTH` test at `:1248`): see AC5. Not listed in the `epics.md` AC but it is the same "the window" reading (PRD FR2: "the configured active-chain length").
- **`S_tail` derivation and snake-chain tail-advance bookkeeping**: **do not exist** in source (`snake_chain.rs` is a placeholder; `active_snake_chain_window` returns `Err(NotYetDerived)` in `Ready`, `api.rs:3527-3534`). Nothing to thread — record in the `snake_chain.rs` module doc and on `SnakeChainWindowError::NotYetDerived` that Story 9.1 derives them from the configured `W`, not the capacity. Do **not** pre-build them.
- After this story **no code path** reads `SNAKE_CHAIN_LENGTH_MAX` as "the window"; its only reader is `BUILD_LIMITS`.
- The `const { assert!(SNAKE_CHAIN_LENGTH >= 1) }` in `classify_block` (`intake.rs:137-145`) is removed: the zero-width-window hazard it guarded is now a property of `W`, which acceptance check 7 (`W ≥ 1`) already guarantees. A capacity of 0 merely makes every configuration fail acceptance. Update `snake_chain_window_verdict`'s doc (`intake.rs:44-47`): `w` is the chain-configured `W`.

**AC5 — FR2 uses the held configuration's `W`; with none held, only genesis-anchored segments qualify (Ratified Decision 2).**
`evaluate_stopping_condition` reads `W` once per call from `self.chain_config.active_configuration()` (tentative or durable). A segment qualifies if it is genesis-anchored **or** (a `W` is available **and** `segment_len >= W`). With no configuration held, the active-length condition is not evaluated — the node cannot know the chain's window, and such a candidate could not pass the FR8 final check anyway (no chain-config block in scope ⇒ the tentative load would already have happened at its admission, `api.rs:1829-1833`). Update the method's doc comment (`api.rs:1197-1224`) and the comment at `api.rs:2187-2191`.

**AC6 — `VERIFICATION_HORIZON` is removed; `H` is derived by its first consumer (Ratified Decision 3).**
The `VERIFICATION_HORIZON` const generic is unused (no reader in source; `api.rs:656` says so) and its build-time default 20 contradicts FR58's `H = ⌊W / 10⌋` over the configured `W`. Remove it from `Blockchain`, its `impl`, `classify_block`, the three test type aliases and the `api.rs:437-440` defaults doc. Do **not** add a `verification_horizon()` helper — it would have no caller (system-constraints §0). The rule FR58 states — node-level, implementation-defined, default `⌊W / 10⌋` over the **configured** `W`, `0 ≤ H ≤ W` — is recorded in the `reconciliation.rs` module doc (which currently says `H = VERIFICATION_HORIZON`) as Story 9.7's obligation.

**AC7 — Tests cover the boundary and the configured-below-capacity behaviour (not held to behaviour neutrality).**
This story deliberately changes live arithmetic. Required tests:
1. `W == SNAKE_CHAIN_LENGTH_MAX` accepted, `W == SNAKE_CHAIN_LENGTH_MAX + 1` rejected at acceptance — through the **blockchain's** `BUILD_LIMITS` (e.g. tentative load / `accept_content` with `TestChain::BUILD_LIMITS`), not only the config crate's existing fixture.
2. Absent `W` on a sub-default-capacity build is rejected with `BoundViolation(ACTIVE_CHAIN_LENGTH)`; absent `W` on the reference (500) limits is accepted. Same pair for absent `max_block_utxo_output` against a `utxo_unspent_bits` below 255. (Config crate.)
3. FR60: on `TestChain` (capacity 16) locked on a content declaring `W = 8`, an injected window `(0, 5)` classifies seq 12 `InWindow` and seq 13 `TooFarAhead` — the configured length, not the allocated 16.
4. FR2: on a capacity-16 build configured with `W = 4`, a 4-block window-anchored segment triggers Processing and a 3-block one does not; with **no** configuration held, a window-anchored segment of capacity length is **not** a candidate while a genesis-anchored one still is.
5. Tail advance at the configured length: **not testable** — the driver does not exist (AC4). Say so in the Completion Notes instead of faking a test.

**AC8 — Gates and knowledge base.**
`cargo test` (blockchain + configuration + config-encoder), `cargo build --release`, `cargo clippy --all-targets` with **0 new warnings**, `cargo fmt --check`, and the dependency-graph grep (`cargo tree -e normal | grep -iE 'embassy|alloc'` empty) all pass. No `unsafe` is touched, so Miri inherits Story 5.10's clean run — confirm `init_in_place`/`blocks::`/`chain_heads::`/`lifecycle::` module-scoped runs only if a change lands in an `unsafe`-hosting module (the generic-list edit in `api.rs` `init` does touch `init`'s signature context; run `cargo +nightly miri test lifecycle::` as the cheap confirmation). KB updates per Task 7.

## Tasks / Subtasks

- [x] **Task 1 — Config crate: measure absent caller-limited parameters against `BuildLimits` (AC3, AC7.2)** — `moonblokz-configuration`, own branch + PR
  - [x] 1.1 In `accept_content` (`src/lib.rs` ~1446-1495), track which `CALLER_LIMITED_IDS` were declared as literals in Pass 2; after Pass 2, for each one **not** declared, run `check_build_limit(id, spec(id).fallback, limits)?`. Mirror Pass 3's existing "absent contributes its code-baked default" reasoning in the comment. (Bytecode is impossible for these IDs — they are literal-only, asserted at `lib.rs:553-564` — so "not declared as a literal" ≡ "absent".)
  - [x] 1.2 Tests in `src/tests.rs`: AC7.2 pairs; plus extend `a_smaller_build_refuses_what_the_reference_build_accepts` or add a sibling test for the empty content (`frame(&[])`).
  - [x] 1.3 `tools/config-encoder`: confirm its suite still passes (reference limits 256/500 ≥ defaults 255/500 — no change expected).
  - [x] 1.4 Spec `moonblokz-info/moonblokz-configuration-specification.md` §6 checks 1 and 6: add that an absent parameter is measured through its code-baked default (same sentence shape as check 13).
- [x] **Task 2 — Blockchain: rename to `SNAKE_CHAIN_LENGTH_MAX` (AC1, AC2)**
  - [x] 2.1 Rename across `api.rs`, `intake.rs`; fix prose in `blocks.rs:485-495`, `snake_chain.rs:1-10`, `api.rs:437-440`.
  - [x] 2.2 Rewrite the `_snake_chain_tail_idx` comment (`api.rs:646-653`): the `u32`-because-compared-to-sequences rationale is no longer true (it is now compared to nothing); keep the type `u32` (no churn — the `BUILD_LIMITS` `u16` assertion handles the fit) and state that the window width is the configured `W`.
  - [x] 2.3 Rewrite the `BUILD_LIMITS` doc bullet (AC2).
- [x] **Task 3 — Blockchain: remove `VERIFICATION_HORIZON` (AC6)**
  - [x] 3.1 Drop the const generic from `Blockchain`, its `impl`, `classify_block`, and the test aliases `api.rs:4916` `TestChain`, `api.rs:5557` `W4Chain`, `intake.rs:227` `TestChain` (positional — re-check every alias's argument order after removal).
  - [x] 3.2 Remove the `api.rs:656` "no placeholder" bullet; update `reconciliation.rs` module doc (AC6).
- [x] **Task 4 — Blockchain: thread the configured `W` (AC4, AC5)**
  - [x] 4.1 FR60 in `classify_block`; remove the `>= 1` const assert; update verdict doc.
  - [x] 4.2 FR2 in `evaluate_stopping_condition`; update docs at `:1197-1224` and `:2187-2191`.
  - [x] 4.3 `SnakeChainWindowError::NotYetDerived` doc + `snake_chain.rs` doc: Story 9.1 derives `S_tail` from the configured `W`.
- [x] **Task 5 — Blockchain: fixtures (consequence of Task 1)**
  - [x] 5.1 Every test content loaded on a build with capacity < 500 must now declare `active_chain_length` (`TestChain` = 16, `W4Chain` = 4). Affected: `EMPTY_CONFIG_CONTENT` (`api.rs:4104`, `intake.rs:241`), `OTHER_CONFIG_CONTENT` (`api.rs:4109`), `chain_config_anchor_block`, `small_limit_config_builder`, `locked_chain_config`/`empty_chain_config` users, `staged_validation.rs:618` (check whether its Tier-1 tests reach acceptance at all — signature-only gates may not). Entry wire form: `[count_lo, count_hi, key, len, value…]`, so `W = 16` is `[1, 0, parameter::ACTIVE_CHAIN_LENGTH, 2, 16, 0]`. Rename `EMPTY_CONFIG_CONTENT` to what it now is (e.g. `BASE_CONFIG_CONTENT`), and fix the doc comment that says "every parameter resolves to its code-baked default".
  - [x] 5.2 **No assertion weakened or deleted** to make fixtures pass — if a test's expected value changes, it is because `W` changed, and the test says so.
- [x] **Task 6 — New tests (AC7.1, 7.3, 7.4)**
- [x] **Task 7 — Knowledge base & planning artifacts (AC8)** — per `moonblokz-info/AGENTS.md`
  - [x] 7.1 `moonblokz-system-constraints.md` §7 D2 → resolved by Story 5.11 (rename landed; acceptance covers declared and absent `W`).
  - [x] 7.2 `moonblokz-blockchain-architecture.md` §5: remove the `VERIFICATION_HORIZON` generic (`:218`) and its catalog row (`:587`); state `H = ⌊W/10⌋` default, node-level, introduced by Story 9.7. Same for the planning mirror `_bmad-output/planning-artifacts/architecture.md` (`:243`, `:615`). Add a decisions-log row for the removal (2026-10-08).
  - [x] 7.3 `epics.md` Story 5.11: record the reconciliation (S_tail/tail-advance do not exist yet → Story 9.1; FR2 added as a W site; horizon → Story 9.7). Story 9.1 / 9.7 ACs: add "reads the configured `W`" / "derives `H` from configured `W`" if not already stated.
  - [x] 7.4 `deferred-work.md:15` entry → mark RESOLVED by Story 5.11, noting which parts moved to 9.1/9.7.
- [x] **Task 8 — Gates (AC8)**, per-repo branch + draft PR in each touched repo (`moonblokz-configuration`, `moonblokz-blockchain`), path-deps make the blockchain build against the local config change immediately.

### Review Findings

Code review 2026-10-08 (Blind Hunter + Edge Case Hunter + Acceptance Auditor): 1 decision-needed, 11 patch, 0 defer, 10 dismissed.

- [x] [Review][Decision] → **(b), resolved 2026-10-08 (Project Lead).** A larger stray `W_s` only *delays* FR2: a collecting node drops nothing from its block tree, and a live chain keeps producing blocks, so the segment reaches `W_s` within at most `W_s` block intervals and the existing adopt retry then switches to the candidate's own `W`. Ratified Decision 2 stands. Its one precondition, that the block table holds `W_s` blocks, is now a compile-time assert (`SNAKE_CHAIN_LENGTH_MAX <= MAX_BLOCKS` in `BUILD_LIMITS`). The smaller-stray case is deferred together with `deferred-work.md` (Story 5.9 AC3 head-loss). Original finding: A stray tentative's `W` sets the FR2 threshold — Ratified Decision 2 assumed a larger stray `W` only *delays* FR2 because the segment keeps growing. In practice Ready peers serve only about `W_c + H` blocks, so a window-anchored segment may never reach a larger stray `W_s`, and no candidate means no adopt retry, so the stall is permanent (the restart's `reestablish_tentative_chain_config` can also pick the stray). A smaller stray `W_s` makes short segments qualify early. They then fail with `MissingChainConfigBlock`, and FR5 deletes the valid tip repeatedly, which amplifies the pre-existing `deferred-work.md:305` issue. The doc comment at `api.rs:1227-1235` overclaims that the adopt retry resolves this. A stray requires a second node-#0-signed content (a founder fork or re-genesis). Options: (a) take the threshold per candidate from the candidate's own first in-scope config block (`scan_candidate_chain_config` exists, but it makes FR2 read storage per head); (b) keep the threshold, correct the doc, add a regression test for the larger-stray stall, and defer it with a note.
- [x] [Review][Patch] `u8` presence bitmask has no `CALLER_LIMITED_IDS.len() <= 8` const guard [moonblokz-configuration/src/lib.rs:1456]
- [x] [Review][Patch] Absent-default check measures `fallback` while resolution returns `default`; the const assert does not tie the two (`Literal(v)` with `v == fallback`) [moonblokz-configuration/src/lib.rs:562]
- [x] [Review][Patch] Removing the `>= 1` const assert lets a zero-capacity build compile; restore it in `BUILD_LIMITS` [moonblokz-blockchain/src/api.rs:707]
- [x] [Review][Patch] FR60 silently fails open if Ready ever holds no `W`; add `debug_assert!` [moonblokz-blockchain/src/intake.rs:970]
- [x] [Review][Patch] `SnakeChainWindowError::NotYetDerived` / `active_snake_chain_window` docs not updated although Task 4.3 is checked (AC4) [moonblokz-blockchain/src/api.rs:259]
- [x] [Review][Patch] Adopt-retry comment says re-evaluation returns the same tip; with a larger adopted `W` it may return `None` [moonblokz-blockchain/src/api.rs:2179]
- [x] [Review][Patch] Stale KB reference `VERIFICATION_HORIZON = 20` in ADR-INDEX [moonblokz-info/blockchain-adrs/ADR-INDEX.md:119,129]
- [x] [Review][Patch] AC8 names `cargo +nightly miri test lifecycle::`; only `init_` was run [gate]
- [x] [Review][Patch] intake fixtures hard-code `W as u8, 0` instead of `to_le_bytes` [moonblokz-blockchain/src/intake.rs:236]
- [x] [Review][Patch] Boundary test lacks the `utxo_unspent_bits == 255` (default) accept case [moonblokz-configuration/src/tests.rs]
- [x] [Review][Patch] Document the upgrade break: stored durable content without `W` on a build with capacity < 500 is refused at restart (no production chain exists) [story Completion Notes]

## Ratified Decisions (Project Lead, 2026-10-08)

1. **The absent-default gap is fixed in `moonblokz-configuration`, in this story — RATIFIED.** Acceptance measures only *declared* literals against `BuildLimits` (`lib.rs:1446-1470`). An absent `active_chain_length` resolves to its default 500, so a build with `SNAKE_CHAIN_LENGTH_MAX = 300` — a profile `moonblokz-system-constraints.md` lists — would accept a chain whose window it cannot hold and then run with `W = 500 > capacity`. FR8 says such a chain "is exact evidence of invalidity … because the local node could not retain the window the chain requires"; it does not matter whether the 500 was written or defaulted. Consequence knowingly accepted: blockchain test fixtures on 16/4-capacity harnesses must declare `W`.
2. **FR2 reads the held configuration's `W`; with no configuration only genesis-anchored segments qualify — RATIFIED.** Rejected alternative: fall back to the capacity. That would make the threshold build-dependent (two nodes with different capacities would disagree on when to stop collecting) — the very thing making `W` chain configuration was meant to remove. Known, accepted edge: the held configuration may be a stray tentative whose `W` differs from the candidate's own (the Story 5.9 adopt-retry path, see `fr3_preload_prevents_a_stale_tentative_from_condemning_a_valid_block`). A larger stray `W` only delays FR2 until the segment grows (no tail drops while collecting); a smaller one triggers a pass whose mismatch the existing adopt-retry/FR5 path already resolves. No new mechanism.
3. **`VERIFICATION_HORIZON` is removed now; `H` arrives with Story 9.7 — RATIFIED.** It has no reader, and a build-time `H` cannot honour FR58's `H ≤ W` for a `W` known only at runtime. Keeping it would be a speculative generic (system-constraints §0); introducing a runtime `H` now would be a no-caller helper. Architecture §5 (which lists it as a user-set generic, default 20) is corrected rather than followed.

## Dev Notes

### What exists — do not rebuild it

- **Acceptance of a declared `W`** — `check_build_limit` (`moonblokz-configuration/src/lib.rs:1603-1622`), check 7 `W ≥ 1` in `check_bound`, `limits_are_expressible` (`:122-130`), `CALLER_LIMITED_IDS` (`:548-551`) with the drift test `every_caller_limited_identifier_is_constrained`.
- **The accessor** — `ActiveConfig::active_chain_length() -> u16` (`lib.rs:1070-1074`). Read via `self.chain_config.active_configuration()` (`ChainConfigTrait`, `lib.rs:779`), which is `Some` for a tentative **and** a durable configuration.
- **The seam** — `Blockchain::BUILD_LIMITS` (`api.rs:697-715`), passed by every construction site; tests already build per-harness configs from `W4Chain::BUILD_LIMITS` (`api.rs:5569-5592`).
- **The FR60 verdict** — `snake_chain_window_verdict` (`intake.rs:48-61`) already takes `w` as a parameter, `u64`-widened; only its caller changes.

### Why FR2 is in scope although the epics AC omits it

The AC lists FR60, `S_tail` and tail advance as "the sites that read the const generic as the window". In source the only two such sites are FR60 and FR2 (`api.rs:1248`); the other two are not built. FR2 is PRD-defined over "the configured active-chain length" (FR2 text). Leaving it on the capacity would leave a node with capacity 500 on a `W = 50` chain unable to acquire a window-anchored chain until 500 blocks accumulate — functionally the bug this story exists to remove. Reconcile in `epics.md` (Task 7.3) rather than silently. See memory note on epics↔source divergence: reconcile against PRD FR-numbers + actual src.

### Out of scope — documented seams, not silent gaps

- `S_tail` derivation, tail advance, tail-drop, window-drop config replay → Stories 9.1 / 9.2.
- Any `W`-sized structure and its "first `W` entries" usage → whichever Epic-9 story first allocates one.
- Verification horizon `H` and the cheap/deep zone split → Story 9.7.
- The `MAX_BLOCK_UTXO_OUTPUT` const generic remains unwired (`SPENT_BITS_BYTES` is a fixed 32 in `blocks.rs:74`); Task 1's absent-default check covers its parameter anyway because both caller-limited IDs share the code path. Do not touch the generic.

### Testing standards

- Rust built-in harness; deterministic inputs. `TestChain`-style harnesses use `MaybeUninit` + `Blockchain::init` (see `new_w4_chain`).
- Test-only `Debug`: chain-types `BlockError`/`BuildError` have no `Debug` → `.ok().expect()`; `ChainConfigError` has `cfg(test)` Debug → `.expect()` directly (clippy `ok_expect` otherwise).
- Clippy baseline: confirm the current warning count on `main` before starting and report "0 new".
- Full `cargo test --lib` ≈ 75 s; whole-suite Miri does not finish — use module-scoped runs only.

### Project Structure Notes

- Two repos touched: `moonblokz-configuration` (Task 1) and `moonblokz-blockchain` (Tasks 2-6). Path-deps: the blockchain picks up the local config change immediately. Per-story branch off `main` in each repo's own checkout (no worktree); draft PR each, PR bodies cross-reference.
- BMAD artifacts and `moonblokz-info` live outside both repos' git (moonblokz-info is its own repo — check `git -C moonblokz-info status` and commit KB edits there per its AGENTS.md).

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 5.11] (lines 1089-1118)
- [Source: _bmad-output/planning-artifacts/prd.md — FR2, FR8 (Active-chain-capacity check), FR56, FR58, FR60]
- [Source: moonblokz-info/moonblokz-configuration-specification.md §6 checks 1, 6, 7, 13; §4 registry row 21]
- [Source: moonblokz-info/moonblokz-blockchain-architecture.md §5 const-generic catalog; decisions-log row 23]
- [Source: moonblokz-info/moonblokz-system-constraints.md §0, §7 D2]
- [Source: _bmad-output/implementation-artifacts/deferred-work.md:15]
- [Source: _bmad-output/implementation-artifacts/5-10-restart-equivalence-rebuild-from-durable-blocks.md] — previous story; established fixture patterns

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`)

### Debug Log References

- Baseline `cargo test --lib` on `main` `0fcbd60`: 219 passed. Final: 223 passed (~79 s).
- First post-change run: 80+ failures, all fixtures. Empty content on capacity-16/4 harnesses is now refused, as intended by Decision 1. Fixed by declaring `W` in every fixture content, with no assertion weakened.

### Completion Notes List

- Ultimate context engine analysis completed - comprehensive developer guide created (2026-10-08).
- **Config crate (Task 1):** `accept_content` records which `CALLER_LIMITED_IDS` the content declares. Each absent one is then checked as `check_build_limit(id, spec(id).fallback, limits)`. A new const assertion pins both IDs to literal defaults, so `fallback` is the value resolution returns. New test: `an_absent_capacity_parameter_is_measured_by_its_default`. Spec §6 checks 1 and 6 are updated.
- **Rename (Task 2):** the generic stays `u32`, and `BUILD_LIMITS`' `u16` assertion is unchanged. The `_snake_chain_tail_idx` comment no longer claims the capacity is compared against sequences.
- **Horizon (Task 3):** `VERIFICATION_HORIZON` is removed from the struct, impl, `classify_block`, the three aliases and all `Blockchain::<_, _, _, …>` turbofish sites in tests. There is no replacement helper; `reconciliation.rs` records the FR58 rule for Story 9.7.
- **Threading (Task 4):** one new `pub(crate) fn active_chain_length() -> Option<u32>` serves both readers. FR60 uses `if let … && let Some(w)` and stands down without a configuration. FR2 reads `W` once per evaluation.
- **Fixtures (Task 5):** api.rs has `TEST_W = 16` with `BASE_CONFIG_CONTENT` (renamed from `EMPTY_…`), `OTHER_CONFIG_CONTENT` (base + `vote_interest`), and `window_config_builder(w)`, which now underlies every builder. `W4 = 4` with `w4_config_anchor_block`, and `small_limit_config_builder(w)` is parameterized. `locked_chain_config` declares the window at the harness capacity. intake.rs has the same base/other contents. `staged_validation.rs` keeps its empty content, because its Tier-1 tests never reach acceptance (verified: green unchanged). One expected value changed, `fr8_lock_is_arrival_order_independent`'s fingerprint, from `[0,0]` to `[1,0]`, because the base content's entry count is now 1.
- **AC7.5:** tail advance at the configured length is **not tested**: the driver does not exist (Story 9.1). No test was faked.
- **Gates:** blockchain: test 223/223; clippy 0 warnings (equal to `main`); `build --release`, `fmt --check` and the dep-grep are clean; `miri test init_` 6/6. Configuration workspace: tests 59+20+1; clippy 0; fmt clean; dep-grep empty.
- **KB / artifacts (Task 7):** system-constraints D2 resolved and its H row removed; architecture §3.1/§5 plus decision #24 (the planning mirror gets §3.1/§5 only — it has no decisions-log row 23 either, a pre-existing mirror gap); spec §6; glossary. epics.md 5.11 has a reconciliation paragraph, and 9.1/9.7 now say "configured W". deferred-work.md:15 is resolved.
- **Pre-existing divergence, flagged and not fixed:** architecture §3.1 types `SNAKE_CHAIN_LENGTH_MAX` as `usize`; source has always used `u32`.
- **PRs (draft):** moonblokz-configuration#3, moonblokz-blockchain#18, moonblokz-info#9.
- **Upgrade break (review, documented):** a durable configuration whose content does not declare `active_chain_length`, stored by earlier firmware on a build with capacity < 500, is now refused by `load_durable` at restart (`RestartRejectReason::ChainConfigUnusable`): its `W` resolves to the default 500, which the build cannot hold. No production chain exists, so no migration is provided; any test or dev chain on such a build must be re-created with `W` declared.
- **Review follow-ups (2026-10-08):** 11 patches applied — config: `u8`-mask length assert, `default == Literal(fallback)` assert, at-default boundary test; blockchain: `SNAKE_CHAIN_LENGTH_MAX >= 1` restored in `BUILD_LIMITS`, FR60 `debug_assert!`, `NotYetDerived`/`active_snake_chain_window` docs, adopt-retry comment, `to_le_bytes` fixtures, doc rewraps; KB: ADR-INDEX; gates: `miri test lifecycle::` 2/2 and `init_` 6/6. Re-run: blockchain 223/223, config 59+20+1, clippy 0, fmt/release/dep-grep clean.

### File List

- `moonblokz-configuration/src/lib.rs`, `moonblokz-configuration/src/tests.rs`
- `moonblokz-blockchain/src/api.rs`, `src/intake.rs`, `src/blocks.rs`, `src/snake_chain.rs`, `src/reconciliation.rs`
- `moonblokz-info/moonblokz-blockchain-architecture.md`, `moonblokz-system-constraints.md`, `moonblokz-configuration-specification.md`, `moonblokz-glossary.md`
- `_bmad-output/planning-artifacts/architecture.md`, `_bmad-output/planning-artifacts/epics.md`
- `_bmad-output/implementation-artifacts/deferred-work.md`, `sprint-status.yaml`, this story file

## Change Log

- 2026-10-08 — Story created; three decisions ratified by the Project Lead before implementation.
- 2026-10-08 — Implemented; all gates green; draft PRs opened; status → review.
- 2026-10-08 — Code review: 11 patches applied; decision resolved as (b) plus a `SNAKE_CHAIN_LENGTH_MAX <= MAX_BLOCKS` compile-time assert; status → done.
