# Story 5.9: Chain-Config Commitment — Content-Signature Gate, Tentative Load & Durable Set-Once Lock (FR7, FR8)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **Prerequisite: Stories 5.7 and 5.8 must be merged first.** Together they deliver the chain-config payload envelope in `moonblokz-chain-types`, the `moonblokz-configuration` crate (trait + real implementation + key registry + code-baked defaults + content acceptance with the three structural bound checks + the FR8 tentative/durable state surface), and the FR54 genesis durable lock. This story builds the *lifecycle* on top of that module. Re-validate the line references and the state-surface names below against what Stories 5.7 and 5.8 actually delivered before starting.

## Story

As a blockchain-module developer,
I want the FR7 chain-config content-signature commitment gate and the FR8 tentative-load / durable set-once lock lifecycle on the join path,
so that a node adopts a chain-config only when it is authentically node-zero-signed and structurally legal, holds it tentatively while still collecting, and locks it irrevocably exactly once at Ready.

## Acceptance Criteria

**AC1 — FR7 content-signature gate at Tier 1.**
`staged_validation::tier1_chain_config_block` (`staged_validation.rs:411-416`, a permissive `Ok(())` today) verifies `content_signature()` over the **content region** (`content()` — unmodified wire bytes; no re-serialization, so FR7's "canonical bytes" and FR49's replay byte-identity hold trivially) against `node_zero_public_key`, returning `Tier1Failure::ChainConfigContentSignatureInvalid` on failure (the variant is already declared, `staged_validation.rs:136-142`). The check runs on **every** chain-config block at intake — irrespective of connected ancestry, of FR50 balance coverage, and of the FR8 tentative-vs-durable state (FR7; FR69 Tier-1 trust-anchor check (iii)) — because `node_zero_public_key` is available from construction (`api.rs:495`). Story 5.7's malformed-envelope cases yield `Tier1Failure::MalformedPayload` and are checked **before** the signature. The FR6 block-creator signature requirement is independent and unchanged.

**AC2 — FR8 tentative load on the join path.**
The **first** chain-config block whose FR7 content-signature verifies **and** whose content the configuration module accepts is tentatively loaded, and the block is retained in the block-tree/durable storage. The three structural bounds are evaluated inside the configuration module against the raw declared values (Story 5.7, AC4); this story **surfaces** a rejection as exact evidence of invalidity per FR16 — the block does not enter durable storage and no tentative configuration remains loaded. Ordering is load-then-check-then-discard: only the configuration module parses content (FR56), so the bounds cannot be evaluated before the load; on rejection, discard the tentative.

Subsequent chain-config blocks arriving while Collecting are **stored in the block-tree subject to FR16 and do not override** the tentative configuration.

**AC3 — FR8 final check on the candidate segment.**
Before the FR4 Ready transition completes, the module verifies that the FR2 candidate segment contains **at least one** chain-config block in scope, and that **every** such block's content is byte-identical to the tentative configuration. A candidate with **no** chain-config block in scope cannot satisfy FR6 chain-config compliance and is rolled back per FR5.

**AC4 — FR8 durable set-once lock at the Ready transition.**
On a passing final check the durable commit happens **exactly once**, via `StorageTrait::set_chain_configuration(&block)` (`moonblokz-storage/src/lib.rs:285`) plus the configuration module's set-once promotion, after which the durable-lock status is `true` for the lifetime of the chain. A second promotion attempt is refused, not silently re-applied (the refusal itself is Story 5.7's; this story must not paper over it).

**AC5 — FR8 durable-lock mismatch cleanup.**
At the moment of locking, every chain-config block anywhere in the block-tree — on the candidate active chain, on retained side branches, or unconnected — whose content does not match the now-locked configuration is deleted, with transitive descendant deletion and the `chain_heads` follow-up per the FR5 policy (reusing `BlockTable::mark_subtree` `blocks.rs:701` + `ChainHeadsTable::on_blocks_deleted` `chain_heads.rs:744`). By AC3 the candidate's own config blocks match, so this deletes only off-candidate subtrees — the active chain is never damaged by the cleanup.

**AC6 — FR8 mismatch path: adopt the candidate's content and re-run the pass immediately (Decision #1).**
On a final-check content mismatch the module clears the configuration seam, removes the previous tentative chain-config block from durable storage (transitively, per the FR5 deletion policy — a `previous_hash`-chained descendant of a removed block is unverifiable), adopts the **first** in-scope chain-config block's content from the candidate segment as the new tentative (re-running the FR7 verification and the AC2 bound surfacing against it), and **re-runs the processing pass over the same candidate in the same `receive_block` call**. No partially-committed configuration is ever observable at any point.

The retry is **at most one per candidate**, and this is structural, not a counter: the newly-adopted tentative *is* the candidate's own first config block content, so that block cannot mismatch again. A candidate carrying two config blocks with **differing** contents can therefore never satisfy AC3 — it is a hard FR5 rollback with **no** adopt-retry, not a loop. Consequently the worst case is **three** full-chain passes per `receive_block` call (initial + the Story 5.5 `Invalid` retry + the config-adopt retry), from two independent single-use retry tokens. See Dev Notes "Why three passes is still bounded".

**AC7 — FR17 discard is correct across the tentative/durable boundary.**
Once — and only once — the configuration is durable-locked (per FR8 here or per FR54 genesis in Story 5.7), the intake gate (`intake.rs:169-184`) silently discards every chain-config block whose `content()` differs from the locked configuration. While merely **tentative**, that gate must **not** fire: FR8 explicitly retains non-overriding config blocks during Collecting, and a tentative-keyed discard would drop the very block the AC6 mismatch path needs to adopt.

**AC8 — FR5 recovery unloads a deleted tentative configuration.**
When an FR5 atomic recovery deletes the subtree containing the tentatively-loaded chain-config block, the tentative configuration is discarded with it (the Story 5.5 hand-off, recorded in its Dev Notes). A durable-locked configuration is never unloaded — the lock is irrevocable.

**AC9 — Replay determinism (FR63 / NFR5 / NFR18).**
The same block set replayed under AR16 in any arrival order produces the same tentative adoption, the same lock instant, the same mismatch-cleanup delete-set, the same retry decisions, and the same phase trace.

## Tasks / Subtasks

- [x] **Task 0 — re-validate against Story 5.7** — confirm the configuration module's delivered state-surface names, the envelope accessors, and every `api.rs` / `intake.rs` / `staged_validation.rs` line reference in this story. Story 5.8 touches all three files.
- [x] **Task 1 — FR7 Tier-1 gate (AC1)**
  - [x] Implement `tier1_chain_config_block` with `verify_signature_bytes` (`staged_validation.rs:174`) against `node_zero_public_key` — already threaded in.
  - [x] Check the malformed-envelope cases before the signature; map the failure through the Story 4.3 `RejectReason` path.
  - [x] Delete the "declared but not produced in Epic 4" note on `Tier1Failure::ChainConfigContentSignatureInvalid` and the deferral in `deferred-work.md:7`.
- [x] **Task 2 — join-path tentative load + FR16 surfacing (AC2)** — load, let the module accept/reject, surface a rejection as exact evidence, discard on rejection; guarantee the non-override rule for subsequent config blocks while Collecting.
- [x] **Task 3 — FR8 final check on the candidate (AC3)**
  - [x] Extend the `PAYLOAD_TYPE_CHAIN_CONFIG` arm of the processing pass (`api.rs:1999-2009`) to compare against the **tentative** content and count in-scope config blocks.
  - [x] At pass end, fail the pass when the count is zero, so the existing `Err` arm routes it into the FR5 recovery.
- [x] **Task 4 — durable lock + mismatch cleanup at the Ready transition (AC4, AC5)**
  - [x] Between `promote_candidate_active` and `set_lifecycle_phase(Ready)` (`api.rs:1194-1195`): promote to durable, call `set_chain_configuration`, then run the mismatch cleanup over the whole tree with `mark_subtree` + `on_blocks_deleted`.
  - [x] Assert (test) that the cleanup never deletes an on-active-chain block.
- [x] **Task 5 — FR8 mismatch path (AC6)**
  - [x] Clear the seam, transitively drop the old tentative block, adopt the candidate's first in-scope config content, re-verify, then re-run the pass over the same candidate.
  - [x] Add a **second single-use retry token** to the acquisition loop (`api.rs:1179`), independent of Story 5.5's `retries_left`, so the worst case is provably three passes and not more.
  - [x] A candidate with two differing config contents takes the hard FR5 rollback with no adopt-retry. Test that case explicitly — it is the only thing standing between "at most one adopt-retry" and a loop.
- [x] **Task 6 — FR17 tentative/durable correctness (AC7)** — verify the gate fires only when durable-locked; add the negative test (tentative present, mismatching config block still admitted).
- [x] **Task 7 — FR5 tentative unload (AC8)** — record which block index supplied the tentative content and discard the tentative when that index falls in an FR5 delete-set (`api.rs:1417`).
- [x] **Task 8 — tests (AC9 + every AC above)** — including the determinism replay and the AC3 fixture sweep (Decision #2: existing Ready-reaching fixtures gain a validly-signed config block; new tests cover the zero-config rollback and the AC6 mismatch retry).
- [x] **Task 9 — gates** — `cargo test`, `cargo build --release`, `cargo clippy --all-targets` (0 new warnings), `cargo tree -e normal | grep -iE 'embassy|alloc'` empty, and module-scoped Miri (`blocks::`, `chain_heads::`, `lifecycle::`) if `unsafe`-hosting code is touched.
- [x] **Task 10 — KB reconciliation** — the items in Dev Notes "KB / artifact divergences" not already closed by Story 5.7.

### Review Findings

Code review run 2026-09-20 (BMAD `code-review`, three adversarial layers: Blind Hunter / Edge Case Hunter / Acceptance Auditor, two of three on a different model than the implementer). 32 raw findings, 20 after dedup: 2 decision-needed, 10 patch, 3 deferred, 5 dismissed as noise.

**Decision needed — these gate several of the patches below.**

- [x] [Review][Decision] **PRD FR9's tentative-only-failure rule is unimplemented, and Story 5.9 is what made it reachable** — FR9 states that *"while the chain-configuration is only tentatively loaded per FR8's tentative phase, a tentative-only failure of any such check shall not transition the block to Invalid, shall not be deleted from durable storage, and shall be re-evaluated whenever the tentative is replaced per FR8's mismatch path or whenever the durable lock is performed."* No AC in this story mentions it and nothing implements it. Before 5.9 nothing on the join path loaded a tentative, so the rule was vacuous; the AC2 tentative load makes it live. Two concrete violations today: (i) `tier1_admit` passes `self.block_size_limit()` — which reads `active_configuration()`, tentative included — into `tier1_gate`, so a stray tentative declaring a small `block_size_limit` gets legitimate blocks **rejected at intake** (`BlockTooLarge` → never stored); (ii) the forward walk applies the same limit, deleting blocks. The FR3 preload added in this story closes only one manifestation. Remedy is ambiguous and is a Project Lead call: **(a)** make every chain-config-derived check fall back to the structural ceiling while the configuration is merely tentative (small, closes the destructive half, drops the re-evaluation half); **(b)** implement the full FR9 rule including re-evaluation on tentative replacement and at lock (correct, materially larger, arguably its own story); or **(c)** scope it to a follow-up story and record the gap. Note this also affects AC9: under (i) the retained tree differs by arrival order.
- [x] [Review][Decision] **A chain-config block that arrives while a configuration is already held enters durable storage with no content evaluation** — `tier1_admit` evaluates content only on the block that actually loads (`loads_tentative`). PRD FR8 states each bound violation *"is exact evidence of invalidity per FR16 and shall not enter durable storage"*, unconditionally; AC2 likewise says such blocks are stored *"subject to FR16"*. `moonblokz_configuration::accept_content` is already a pure exported function, so the fix needs no Story 5.7 amendment — but whether a **per-build** limit violation (`max_block_UTXO_output`, `W`) should condemn a block that is legal on other nodes is the same judgement as the decision above, so they should be settled together.

**Patch — unambiguous fixes.**

- [x] [Review][Patch] The acquisition loop can retry a pass with the configuration unloaded, and the FR5 fallback then deletes a good block [src/api.rs:1447-1640] — found independently by all three layers, confirmed in source. The `active_configuration().is_some()` gate is evaluated once, in the outer `if`. AC8 step 3b can retract the tentative *inside* the loop (when the FR5 delete-set contains the tentative's block); `retryable` was computed before the recovery ran, so the loop re-enters `run_processing_pass` unconfigured. That pass fails `Vote(NotParameterized)`, and `recover_from_failed_pass` maps non-`Invalid` variants to the **candidate head** — deleting a valid block for the node's own missing configuration, which is exactly the rule Story 5.8 ratified and this story's own comment quotes. Fix: after `recover_from_failed_pass`, break when `active_configuration()` is `None`.
- [x] [Review][Patch] AC3's existence check must run **before** the forward traversal, not at pass end [src/api.rs:2002,2155] — the preload guard is skipped when `first_config_idx == NONE_REF`, so a candidate carrying no chain-config block is forward-walked against a stale off-candidate tentative: a valid block dies as `BlockTooLarge`, `retryable` is true, and the retry then kills a second block via `MissingChainConfigBlock`. PRD FR3 puts this rollback before forward traversal precisely to bound it to one. This also falsifies two claims in the Completion Notes above — *"no candidate block is ever measured against a configuration the candidate does not carry"* and *"the outcome is identical … only the reported reason can differ"*; both must be corrected when the fix lands. Keep the check gated on a configuration actually being held, so Story 5.8's `processing_pass_refuses_without_configuration` keeps measuring what it was written for.
- [x] [Review][Patch] AC5 cleanup can delete the just-promoted active chain in release builds [src/api.rs:3113-3133] — `chain_config_block_matches_lock` returns `false` when `read_retained_block` fails, and the caller reads `false` as "mismatch → delete subtree". The only protection for an on-active-chain block is a `debug_assert!`, which compiles out. A transient read error on a *matching* on-chain config block therefore deletes it and every descendant, then the node transitions to Ready with `active_chain_head_idx` naming a freed slot. Fix: skip on-active-chain blocks at runtime, and never treat an unreadable block as a mismatch.
- [x] [Review][Patch] A storage-read failure on the candidate's first config block is converted into exact `ChainConfigMismatch` evidence [src/api.rs:3150-3170] — `candidate_chain_config_matches` returns `false` on a failed read, so the preload reports a mismatch; if the adopt path's re-read also fails, the FR5 recovery deletes that block **and its whole descendant subtree**. Before this story an unreadable candidate block was `ProcessingError::StorageRead` — head-only and non-retryable. I/O failure is not evidence against a block. Fix: distinguish unreadable from mismatching and route the former to `StorageRead`.
- [x] [Review][Patch] `delete_subtree_with_followup` clears neither `active_chain_head_idx` nor `tentative_config_block_idx` [src/api.rs:3035-3061] — both AC5 cleanup and the AC6 adopt path delete through it. If a delete-set contains the active head (a `sequence == 0` chain-config block reaches this), the head dangles into a freed slot that the next `save_block` reuses. If it contains the tentative's provenance block, the index goes stale and a later recovery fires the AC8 unload for an unrelated block. The field is also never cleared on promotion to durable. Fix: fold both clears into the helper so every deletion path honours them.
- [x] [Review][Patch] The FR3 preload returns before the spent-bit baseline is established [src/api.rs:2029-2051] — the early `return Err` sits above the entry `clear_spent_bits` and above the abort-path rollback, so spent-bits from an earlier uncommitted pass survive into the FR5 recovery. `recover_from_failed_pass`'s own documentation states it relies on the pass having zeroed them at entry and on abort. Fix: order the preload after the baseline, or clear on that path.
- [x] [Review][Patch] The durable-commit failure path reverts Processing→Collecting without the FR5 working-set rollback [src/api.rs:1503-1508] — the pass returned `Ok`, so `clear_spent_bits` never ran and `node_info` / `vote_engine` still hold the projection of a chain that was not adopted. Fix: reset the working set before reverting. (`promote_candidate_active` has not run on this path, so there is no marking to undo — that part of the layers' concern does not apply.)
- [x] [Review][Patch] `commit_durable_chain_config` writes bytes from a second storage read without re-checking them against the tentative it then promotes [src/api.rs:3084-3089] — if the two reads disagree, the control plane holds one content and the module locks another, irrevocably. Fix: verify the re-read content equals the tentative before writing, and fail closed.
- [x] [Review][Patch] `fr8_second_durable_commit_is_refused` does not test what it claims [src/api.rs:6655] — `MemoryBackend::set_chain_configuration` already returns `Err` on a second call, so `promote_durable` is never reached and the module's set-once refusal is never exercised. The Completion Note asserting otherwise is wrong. Fix: assert the module's refusal directly as well.
- [x] [Review][Patch] The AC6 adopt path does not re-parameterize the vote engine after replacing the configuration [src/api.rs:3218-3232] — harmless today because the re-run's pass entry calls `reset_vote_engine`, but if the re-evaluation yields no candidate the engine keeps FR37 values from the discarded configuration. Fix: `reset_vote_engine()` after `load_tentative`, matching step 3b's discipline.

**Deferred — real, but not caused by this change or not actionable now.**

- [x] [Review][Defer] AC3 makes a window-anchored joiner lose its candidate head repeatedly when no chain-config block falls inside the window [src/api.rs:2155] — deferred, ratified PRD FR8 text; interacts with FR49 window-drop replay (Story 9.2) and the Story 5.10 restart ordering.
- [x] [Review][Defer] AC9 as written ("any arrival order produces the same tentative adoption") is unsatisfiable against FR8's "the **first** chain-config block" — deferred, spec inconsistency for the Project Lead; the test asserts end-state convergence instead and says so.
- [x] [Review][Defer] `MissingChainConfigBlock` is a whole-candidate verdict carried on the per-block `Invalid` variant [src/api.rs:485] — deferred, pre-existing shape mandated by the story; latent misattribution risk for future `Invalid` consumers.

**Dismissed (5):** FR17 discard preceding the Tier-1 FR7 check at intake (pre-existing ordering, identical outcome); tentative loaded without provenance on an early return (verified: no fallible step between the load and the index write); adopt-retry skipping the FR5 step-4 marking restore (no promotion has occurred on that path); post-lock step 3b calling `reset_vote_engine` (re-parameterizes from the durable configuration — benign, and moot once the provenance clear lands); a test indexing the first two content bytes unchecked (an accepted envelope always carries them).

## Dev Notes

### The seam you are replacing (read this first)

Two places carry an explicit forward-tag to this story (Story 5.7 closes the third, the genesis `set_chain_configuration` seam at `api.rs:829`).

1. **The FR7 gate is a literal `Ok(())`** (`staged_validation.rs:411-416`) — `payload_type=3` is *recognized* so it is not `UnknownPayloadType`, and `node_zero_public_key` is already threaded in, but nothing is verified. Story 5.7 supplies the envelope accessors that made this impossible before.
2. **The FR6 chain-config compliance check only fires when a lock already exists** (`api.rs:1999-2009`):
   ```rust
   PAYLOAD_TYPE_CHAIN_CONFIG => {
       if let Some(locked) = /* durable content */
           && view.payload() != locked
       { return Err(invalid(ValidationReason::ChainConfigMismatch)); }
   }
   ```
   Story 5.4's own comment says it: *"Establishing the lock from the candidate (no lock yet) and the FR7 content-signature are Story 5.7"* — that reference now means **this** story (5.7) after the renumbering, and the comment should be corrected as you touch it.

Your Ready-transition insertion point is between `promote_candidate_active` and `set_lifecycle_phase(Ready)` at `api.rs:1194-1195`. Do not restructure the acquisition loop (`api.rs:1176-1240`) beyond adding the second retry token — it is Ratified Decision #1 of Story 5.5 as amended on 2026-07-30.

### Why three passes is still bounded (Decision #1)

Story 5.5 ratified "at most **two** full-chain validation passes per `receive_block` call". Decision #1 raises that to **three** by adding the config-adopt retry. That is a deliberate, ruled-on trade of per-call latency for convergence latency, and it stays bounded — but only if you implement the bound structurally rather than trusting a counter:

- **Two independent single-use tokens.** Story 5.5's `retries_left` covers the `Invalid`-recovery retry; add a separate one for the config adopt. Neither is ever replenished inside the loop, so the pass count per call is `1 + 1 + 1 = 3` regardless of interleaving (`Invalid → adopt` and `adopt → Invalid` both terminate at three).
- **The adopt-retry cannot recur for the same candidate by construction.** The tentative you adopt *is* the candidate's first in-scope config block content, so on the retry that block matches. No counter is doing the work here — the data is.
- **The one case that would loop is excluded explicitly.** A candidate carrying two config blocks with *differing* contents can never satisfy AC3 no matter which one you adopt. It must take the hard FR5 rollback with no adopt-retry. Miss this and you get an adopt→mismatch→adopt oscillation bounded only by the token; test it.

Cost to state plainly in the PR: the worst-case per-call work in the radio task grows by ~50% (three forward derivations over up to `MAX_BLOCKS = 600` blocks instead of two). The path is expected-rare — it needs a config-content boundary on the selected candidate.

### AC3 is a behavioural change with existing-test fallout — budget for it

Nothing today requires a candidate to contain a chain-config block in order to reach Ready. AC3 makes that mandatory, so every existing test that drives a hand-built candidate to Ready without a `payload_type=3` block will start failing into the FR5 recovery. Baseline before Story 5.7: **168 tests green** (measured 2026-07-30 on `main` at `3666a0e`).

This is the single largest regression risk in the story. Sweep the Ready-reaching tests (`api.rs:2610`, `:2780`, `:3092`, and the `run_processing_pass(...).expect("pass succeeds")` sites around `:3682/:3720/:3754`) and per Decision #2 add a validly-signed config block to each fixture, keeping its original purpose intact, plus dedicated new tests for the rollback and mismatch paths. Story 5.7's builder plus the harness `crypto` (already node #0's key, `api.rs:2484`) makes signing in tests free. Do **not** weaken AC3 to keep tests green — it is PRD FR8 text, and FR8 also supplies the reason (a segment with no config block cannot satisfy FR6 chain-config compliance).

### FR17 must stay durable-keyed, not tentative-keyed

The tempting simplification — "discard any config block that disagrees with what I currently hold" — is wrong twice over. FR8 explicitly says subsequent config blocks during Collecting "shall be stored in the block-tree subject to FR16 and shall not override the tentative configuration": they are *retained*, not discarded. And the AC6 mismatch path **needs** them retained, because the content it adopts comes from a candidate config block that disagrees with the current tentative. A tentative-keyed FR17 would discard exactly the block the recovery path depends on, turning a recoverable mismatch into a permanent inability to converge.

### What already exists — do not rebuild it

| Need | Existing primitive | Location |
|---|---|---|
| Signature verify over wire bytes (malformed ⇒ `false`) | `verify_signature_bytes` | `staged_validation.rs:174` |
| FR7 failure taxonomy slot | `Tier1Failure::ChainConfigContentSignatureInvalid` | `staged_validation.rs:142` |
| FR69 trust anchor | `Blockchain::node_zero_public_key` | `api.rs:495` |
| Content/signature split + TLV walk | Story 5.7 chain-types envelope view | `moonblokz-chain-types` |
| Config parameter values, defaults, acceptance, bounds, FR8 state | Story 5.7 `moonblokz-configuration` | `moonblokz-configuration` |
| Content equality at intake | `intake::chain_config_content_matches` (on `content()` after Story 5.8) | `intake.rs:73` |
| FR17 discard gate | `classify_block` step 3 | `intake.rs:169-184` |
| Durable set-once storage op | `StorageTrait::set_chain_configuration` | `moonblokz-storage/src/lib.rs:285` |
| Subtree delete-set discovery | `BlockTable::mark_subtree` | `blocks.rs:701` |
| `chain_heads` follow-up + ref-count recompute after deletion | `ChainHeadsTable::on_blocks_deleted` | `chain_heads.rs:744` |
| Slot release == durable deletion | `BlockTable::delete` | `blocks.rs:664` |
| FR5 recovery (rollback + reversion) | `recover_from_failed_pass` | `api.rs:1378` |
| FR2 candidate selection (pure) | `evaluate_stopping_condition` | `api.rs:948` |

For AC5 you need the *deletion* half of FR5 without the working-set rollback or the phase reversion — the candidate is valid, the node is going Ready. Call `mark_subtree` + `delete` + `on_blocks_deleted` directly; do **not** call `recover_from_failed_pass`, and do not refactor it into a shape that tempts a future caller to reuse the rollback where none is wanted.

### Durable deletion still has no storage call

`StorageTrait` has no delete (`moonblokz-storage/src/lib.rs:139-291`). Because `blocks[i] ⟷ storage_index = i` is 1:1, freeing the in-memory slot releases the durable slot and the bytes are overwritten by the next `save_block(i, …)`. FR8's "removed from durable storage" is satisfied by slot release. Do not propose `StorageTrait::delete_block` — it would touch the safety-critical rp2040 flash format for no benefit (ratified in Story 4.4, documented on `BlockTable::delete`).

### Out of scope — documented seams, not silent gaps

- **Everything Story 5.7 owns** — the envelope, the configuration crate, the key registry, the defaults, the acceptance/bound evaluation, the FR8 state surface, and the FR54 genesis lock. You *drive* that module; you do not extend it. If you find yourself adding a parameter accessor or a config key, stop: that is a Story 5.7 amendment.
- **The real FR56 mini-VM**, argument-taking accessors, and the governance change path — the mini-VM lands in Story 5.6 (`moonblokz-vm`) and argument-taking accessors in Story 5.7; the governance change path stays unbuilt.
- **FR49 chain-config replay on window drop** → Story 9.2. FR7's "reproduced byte-identically in every replay block" is a property the Story 5.7 framing already permits, not a code path you build.
- **FR64 structured logging** of `chain-config-mismatch-discarded` → Epic 11; the emission point is marked at `intake.rs:180-182`.
- **FR54's full bootstrap-exception conjunction** (sequence-AND-content-match) is still only sequence-gated at Tier 1 (`staged_validation.rs:217-224`, `deferred-work.md`). If you leave it, leave it recorded.
- **FR23 chain-switch across a config boundary** — out of scope per FR17 ("reconciliation across a chain-config content boundary is out of scope").

### Testing standards

Rust built-in harness, tests co-located in each module's `mod tests`. Deterministic inputs only; never assert on wall-clock. `#[cfg_attr(test, derive(Debug))]` for any new type needing test comparison (embedded minimalism — test-only derives). Test-only `Debug` quirks: chain-types `BlockError`/`BuildError` have **no** `Debug` even under test → use `.ok().expect()`. Miri is mandatory for `blocks.rs` / `chain_heads.rs` changes; run it module-scoped (`blocks::`, `chain_heads::`, `lifecycle::`) — a whole-suite Miri run does not finish in usable time.

Cases worth naming explicitly: a signature-invalid config block rejected at Tier 1; a valid-signature block whose content the module rejects on a bound; a second config block during Collecting that must **not** override the tentative *and* must **not** be discarded by FR17; a candidate with zero config blocks (AC3 rollback); a candidate with two differing config contents (hard rollback, no retry); a successful adopt-and-re-run; a mismatch cleanup where the mismatching config block sits on a side branch with descendants and a shared fork point; a lock attempt after the lock (AC4 refusal); an FR5 delete-set that contains the tentative block (AC8) and one that does not.

### Project Structure Notes

- `staged_validation.rs` — FR7 Tier-1 gate (Tier 1 stays state-free: block bytes + anchor key + `crypto` only).
- `api.rs` — the lock/mismatch/cleanup lifecycle at the Ready transition, the second retry token, the tentative-unload hook in the FR5 path (lifecycle policy lives in `api.rs` per architecture §4.2).
- `intake.rs` — FR17 tentative/durable correctness.
- No new module, no new crate, no new dependency beyond what Story 5.7 added; `snake_chain.rs` / `reconciliation.rs` stay stubs.

### KB / artifact divergences to reconcile (Task 10)

Story 5.7 closes the ADR-015 bound gap, the payload-layout addition, the key registry, the architecture §11 refresh, and the Decisions-log row 4 supersession. Remaining for this story:

1. **`epics.md` Story 5.9 AC1 is false as originally written** — "the mechanical signature check exists from Epic 4 Story 4.2". It never existed (`deferred-work.md:7`); Story 4.2 recorded exactly why. Correct the epics wording; the check is built here, on Story 5.7's envelope.
2. **The epics AC "the stub short-circuits `is_durable_locked() == true`" is obsolete.** `FixedChainConfig` is retired by Story 5.7 and the lock is real state. Re-word the AC: the configuration module is real, and what stays stubbed is the FR56 mini-VM / governance surface, not the lock.
3. **Source comments referencing "Story 5.7" for the commitment lifecycle** (`api.rs:2003`, `staged_validation.rs:221`, `:406`, `lifecycle.rs:13`, plus `deferred-work.md`) now mean **Story 5.7**. Fix them as you touch each file rather than in a separate sweep.

### References

- [Source: `_bmad-output/planning-artifacts/prd.md` FR7 `:103`] — content-signature contract, replay byte-identity, Tier-1 evaluability, "shall not enter durable storage" on failure, FR6 independence.
- [Source: `_bmad-output/planning-artifacts/prd.md` FR8 `:104`] — the two phases, the tentative non-override rule, the final-check/durable-lock rule, the lock-time mismatch cleanup, the mismatch adopt-and-restart path (whose "**or** return to collecting state" alternative Decision #1 chose against), the no-config-block-in-scope rule, and the tentative-visibility non-concern.
- [Source: `_bmad-output/planning-artifacts/prd.md` FR17 `:123`, FR56 `:192`, FR69 `:223`] — post-lock silent discard (FR8 **or** FR54); the blockchain owns no config parsing; the trust-anchor rule and its three Tier-1 check sites.
- [Source: `_bmad-output/planning-artifacts/epics.md` `:947-974`] — the five BDD ACs expanded above.
- [Source: `_bmad-output/planning-artifacts/architecture.md` §4.2 owner table, §11 `:900-938`] — lifecycle policy in `api.rs`; the `ChainConfigTrait` surface as refreshed by Story 5.7.
- [Source: `5-7-configuration-crate-and-chain-config-payload-envelope.md`] — **read this first**: the envelope layout, the key registry, the defaults, where the bound checks live, and the FR8 state surface this story drives.
- [Source: `5-5-atomic-recovery-...md`] — the FR5 recovery primitive, its ratified `head_ref_count` recompute, the "at most two passes per call" discipline this story amends, and the explicit FR8 tentative-unload hand-off (AC8).
- [Source: `deferred-work.md:7,:22`] — the FR69(iii)/FR7 blocker (closed by Story 5.7's envelope) and the FR17 whole-payload-equality note (closed by Story 5.8's `content()` re-key).

## Ratified Decisions (Project Lead, 2026-07-30)

1. **FR8 mismatch path — RATIFIED: adopt the candidate's content and re-run the pass immediately, in the same call.** This raises Story 5.5's per-call ceiling from two full-chain passes to three, accepted knowingly for the shorter convergence latency. PRD FR8 permits it explicitly ("restart the processing pass **or** return to collecting state"). The bound must be structural, not counter-based — see Dev Notes "Why three passes is still bounded", including the two-differing-config-blocks case that must take the hard rollback with no adopt-retry.
2. **AC3 test fallout — RATIFIED: hybrid.** Every existing Ready-reaching fixture gains a validly-signed chain-config block so it keeps testing what it was written for, **plus** dedicated new tests for the zero-config-block FR5 rollback and the AC6 mismatch path.
3. **FR7 verifier placement — RATIFIED: `CryptoTrait` at Tier 1, not `ChainConfigTrait`.** Architecture §11 originally put `validate_signature` on the config trait, but FR7/FR69 make this a Tier-1 trust-anchor check and Tier 1 is state-free with `crypto` plus the anchor already in hand. Story 5.7 updates architecture §11 accordingly.
4. **Bound-check placement — RATIFIED: in the configuration module, on raw declared values** (Story 5.7, AC4). This story only *surfaces* the rejection as FR16 exact evidence. Do not re-add a blockchain-side comparison against a narrowed accessor value — it could never fail.

## Dev Agent Record

### Agent Model Used

Claude Opus 5 (1M context) — `claude-opus-5[1m]`, via the BMAD `dev-story` workflow, 2026-09-20.

### Debug Log References

Gates run on branch `story-5-9-chain-config-commitment` in `moonblokz-blockchain`:

- `cargo test` — **193 passed, 0 failed** (baseline on `main` at `d5a3ef0`: 173).
- `cargo clippy --all-targets` — **0 warnings**.
- `cargo build --release` — clean.
- `cargo tree -e normal | grep -iE 'embassy|alloc'` — empty.
- `cargo +nightly miri test init_` — 6 passed (the in-place `init` gained a field).
- `cargo fmt --check` — clean.

### Completion Notes List

**Task 0 — re-validation.** Every primitive the story named exists as described; only line numbers had moved (Story 5.8 touched all three files). Notable: **AC7 was already satisfied on arrival** — Story 5.8 re-keyed the FR17 gate to `durable_chain_config_content()`, so the gate is durable-keyed by construction. Task 6 therefore reduced to proving it, in both directions, with the two contrasting tests.

**AC1 (Task 1).** `tier1_chain_config_block` verifies `content_signature()` over `content()` — the unmodified wire bytes, never a re-serialization — against `node_zero_public_key`. `MalformedPayload` is answered before the signature: a payload whose envelope does not frame has no content region to verify, and evidence about a block's shape is more specific than evidence about its authenticity. A new `Tier1Failure::ChainConfigContentRejected` carries the module's content refusal (AC2); it is produced in `tier1_admit`, like `DuplicateGenesis`, because reaching the module needs `&mut self`.

**AC2 (Task 2).** The tentative load sits in `tier1_admit` **after every other fallible pre-storage step and before the durable write**, so a refused content leaves neither a stored block nor a loaded configuration — FR8's two requirements met by ordering rather than by compensation. `load_tentative` supplies the second half for free (the module runs acceptance before it retains anything), and the durable write, the one remaining fallible step, undoes the load on failure. A new 4-byte `tentative_config_block_idx` field records provenance, which is the one question the FR5 recovery cannot otherwise answer (AC8): the module holds content, not the block it came from, and re-deriving it by content match would be both O(tree) and wrong, since two blocks can legitimately carry identical content.

**AC3 (Task 3), placed at pass end.** The existence check runs **after** the forward walk, not before. Running it early would be cheaper but would pre-empt every per-block failure, and those are the more specific evidence; checking last keeps the pass's "earliest offender wins" ordering, and keeps `processing_pass_refuses_without_configuration` measuring what it was written to measure. The content half is enforced per block in the walk, against the **held** configuration — durable when locked, tentative otherwise — so FR8's final check and FR6 compliance are one comparison differing only in comparand. `MissingChainConfigBlock` is excluded from the Story-5.5 retry predicate: it is not evidence against the deleted head, so the shortened branch still names no configuration and a retry is structurally certain to fail while eating a second good block.

**AC4/AC5 (Task 4) — one deliberate ordering deviation.** Task 4 says to place the durable commit between `promote_candidate_active` and `set_lifecycle_phase(Ready)`. It is placed **before** `promote_candidate_active` instead. Reason: the durable write can fail, and this is the last point at which a failure costs nothing — nothing is promoted yet, so the transition can be abandoned without undoing a marking the FR5 recovery explicitly documents itself as unable to undo. On failure the node stays Collecting with its blocks intact and retries on the next admission (Story 5.8's rule that local trouble is not charged to a valid block). The AC5 cleanup still runs **after** the promotion, so the marking its safety assertion reads is the final one. Storage-first-then-promote mirrors the FR54 genesis path.

**AC6 (Task 5) — replace, not discard-then-load.** FR8 describes clearing the seam and then adopting. `load_tentative` performs that as one step, which is strictly stronger than the literal two-step reading: a refusal leaves the previous tentative intact and no intermediate state is observable, where a literal `discard_tentative()` first would open a window in which the node holds nothing and, on refusal, leave it worse off than before. The FR7 signature is re-verified through the same state-free gate the intake path uses, so the two cannot drift.

One case the story's text does not cover and which would have been a live bug: **the previous tentative's block can itself be on the candidate.** A higher-sequence config block that arrives first loads the tentative; a lower-sequence one then arrives and becomes the candidate's first. Deleting the previous tentative unconditionally, as AC6 reads, would take the candidate's own tip subtree with it and dissolve the candidate the retry exists to re-run. The deletion is therefore conditioned on the block being **off-candidate**; an on-candidate one is left for the retry to condemn with exact evidence, which reaches the same end state through the FR5 path. The `fr8_two_differing_config_contents_take_the_hard_rollback` test drives exactly this ordering.

**AC8 (Task 7).** The unload is step 3b of the recovery, after the deletion. `reset_vote_engine()` is re-run after the discard: step 1 parameterized the engine from FR37 values that no longer have a source, so a second clear leaves it unparameterized and any later vote effect refuses rather than computing on a value nobody chose. No lock check is needed — `discard_tentative` is a no-op unless the commitment is `Tentative`, so a durable lock cannot be unloaded even by mistake.

**AC3 test fallout (Decision #2), as budgeted.** 29 of 173 tests failed on the AC3 tightening. Every fixture that drives a candidate to a pass gained a validly-signed chain-config block, placed as the segment's **anchor** wherever possible: at that position the shared FR37/FR36 tail runs against all-zero derived state, so the anti-capture interest is 0, the creator-vote reset overwrites a 0 with a 0, and `mined_amount = 0` credits nothing — each fixture still measures exactly what it was written to measure, provably rather than approximately. Genesis-anchored fixtures instead gained a block #1 chain-config, the real chain shape. Three admission tests (`receive_block_genesis_anchors_active_head`, `single_genesis_guard_rejects_second_seq0`, and the new preload test) moved to an unconfigured node: on a node that already holds a configuration, an admitted block can complete an FR2 candidate and run the whole Epic-5 lifecycle inside `receive_block`, which is exactly what an admission test must not have happening underneath it. No AC was weakened.

### Divergence found: PRD FR3's "candidate chain-config preload" is absent from this story's ACs

**This is the one substantive finding of the story and it should be reviewed first.**

PRD FR3 (`planning-artifacts/prd.md:99`, mirrored verbatim in the KB at `moonblokz-info/moonblokz-blockchain-prd.md:104`) requires a step the story's ACs never mention:

> *Candidate chain-config preload — immediately after the backward traversal and before forward traversal begins, the module shall locate the chain-config block(s) within the marked candidate segment [...] and use that candidate-segment configuration content as the basis for every chain-config-derived check [...] during the subsequent forward traversal; the tentatively loaded `configuration_module` content of FR8 **shall not be consulted** for these chain-config-derived checks during forward traversal.*

The story's AC3/AC6 instead have the forward walk compare against the *tentative*, and recover from a divergence by adopting and re-running. Those converge on the same end state, but not on the same intermediate one — and the intermediate one deletes blocks.

**The defect this exposed is real and destructive.** The forward walk reads `block_size_limit()` from the **held** configuration for the FR6 size invariant. With a stale tentative declaring a smaller limit, a legitimate candidate block is judged `BlockTooLarge` and the FR5 recovery **deletes it** — before the adopt-retry ever gets the chance to correct the configuration. Reachable whenever a block is admitted while the node holds no configuration (measured against the framing ceiling) and a stray off-candidate config block then loads a tentative with a tighter limit.

**Resolved by implementing the preload**, in the position PRD FR3 specifies: `run_processing_pass` compares the candidate's first in-scope chain-config block against the held configuration after the backward mark and **before** the forward traversal. The remedy stays the story's (Decision #1's adopt-and-re-run); only the detection point moves earlier, which also makes the first of the three passes nearly free. Cost: one storage read per pass. `fr3_preload_prevents_a_stale_tentative_from_condemning_a_valid_block` covers it and was confirmed to fail without the preload (the balance block is deleted).

> **Corrected after code review (2026-09-20).** Two claims written here originally were **false**, and both are recorded in the Review Findings above:
>
> - *"no candidate block is ever measured against a configuration its chain does not carry"* — the preload guard was skipped when the candidate carried **no** chain-config block at all, so such a candidate was still forward-walked against an unrelated tentative.
> - *"The outcome is identical (FR5 rollback either way) and only the reported reason can differ"* — it was not identical. The delete-set differed: a valid block died as `BlockTooLarge`, the failure was retryable, and the retry took a second block before the missing-config verdict was reached.
>
> Both are closed. The existence check now runs before the forward traversal, in the order PRD FR3 states, and PRD FR9 (below) removes the stale-limit exposure independently. PRD FR3's verification that the candidate's config blocks are byte-identical **to each other** remains realized transitively — the first is preloaded, the rest are compared against it during the walk — rather than as a separate up-front sweep.

### Concern raised (not blocking): AC3 makes a lone genesis self-destructive on an already-configured node

On a node that already holds a configuration but has no blocks, admitting a lone genesis completes an FR2 candidate (genesis-anchored segments qualify at any length) which now names no chain-config block, so FR5 **deletes the genesis it just received**. In the MVP flow this state is close to unreachable — a joining node holds no configuration until a config block arrives, so the FR2 gate keeps the pass from running; a founder creates both blocks itself; and the single-genesis guard blocks a second seq-0 once anchored. It becomes reachable when Story 5.10 restores a durable configuration from storage before rebuilding the block-tree, so **Story 5.10 should confirm its ordering against this**. Recorded here rather than worked around, because AC3 is ratified PRD FR8 text.

### Other notes

- The three-pass bound is implemented structurally, as ratified: two independent single-use tokens, neither replenished in the loop, plus the first-config-block guard that makes the adopt-retry non-recurring by construction rather than by counter. `fr8_two_differing_config_contents_take_the_hard_rollback` drives the adversarial ordering (`pass → adopt → pass → FR5 → pass`) and its termination is part of what it proves.
- `ValidationReason::ChainConfigContentRejected` was added, found to be unreachable (the FR5 target is identical either way, since the adopt guard already establishes `block_idx == first_config_idx`), and removed — per the crate's no-speculative-additions discipline.
- FR54's full bootstrap-exception conjunction remains sequence-gated, re-examined and deliberately left: the conjunction's content half is a candidate-relative fact and Tier 1 is state-free, so it belongs in the FR6 pass. Recorded at the gate and in `deferred-work.md`.
- Stack: the two new deletion paths take a `[u32; MAX_BLOCKS]` (2.4 KB at `MAX_BLOCKS = 600`) at the `receive_block` seam, where `run_processing_pass`'s equally-sized `marked` buffer is already released — the same budget the FR5 recovery reasons about, never live at the same time as it.
- RAM delta: **4 bytes** (`tentative_config_block_idx`). No new module, crate or dependency.

### File List

Modified (`moonblokz-blockchain`, branch `story-5-9-chain-config-commitment`):

- `src/staged_validation.rs` — FR7 Tier-1 content-signature gate; `Tier1Failure::ChainConfigContentRejected`; FR54 deferral note corrected; 5 new tests.
- `src/api.rs` — `tentative_config_block_idx` field (+ `init`/`new`/equivalence test); FR8 tentative load in `tier1_admit`; FR3 candidate chain-config preload, held-configuration comparison and AC3 existence check in `run_processing_pass`; `ValidationReason::MissingChainConfigBlock`; the FR8 helper set (`held_chain_config_content`, `scan_candidate_chain_config`, `read_retained_block`, `delete_subtree_with_followup`, `commit_durable_chain_config`, `delete_mismatching_chain_config_blocks`, `chain_config_block_matches_lock`, `candidate_chain_config_matches`, `adopt_candidate_chain_config`); AC4/AC5 lock + cleanup and the AC6 adopt-retry token in the acquisition loop; AC8 unload in `recover_from_failed_pass`; the AC3 fixture sweep and 15 new tests.
- `src/lifecycle.rs` — Epic-5 story map corrected for the renumbering.

Modified (BMAD artifacts):

- `_bmad-output/implementation-artifacts/deferred-work.md` — FR69 (iii) / FR7 deferral closed; FR54 entry's mis-citation corrected and its re-examination recorded; stale-reference entry marked partly actioned.
- `_bmad-output/implementation-artifacts/5-9-...md` — this record.

Not modified: `intake.rs` (AC7 was already durable-keyed by Story 5.8 — proven by test, not changed); `epics.md` (both listed divergences were already closed by Stories 5.7/5.8).

## Change Log

| Date | Change |
|---|---|
| 2026-09-20 | Story 5.9 implemented: FR7 Tier-1 content-signature gate; FR8 join-path tentative load; FR8 final check, durable set-once lock and lock-time mismatch cleanup at the Ready transition; FR8 adopt-and-re-run mismatch path on a second single-use retry token; FR5 tentative unload. 20 tests added (193 total, from a 173 baseline); AC3 fixture sweep across 29 tests per Decision #2. |
| 2026-09-20 | PRD FR3's "candidate chain-config preload" found missing from the story's ACs and implemented — it prevents a stale tentative's `block_size_limit` from getting a valid candidate block deleted. Divergence and residual gaps recorded above. |
| 2026-09-20 | Status: ready-for-dev → review. |
| 2026-09-20 | Code review (3 adversarial layers, 2 on a different model than the implementer): 32 raw findings, 20 after dedup. All 10 `patch` findings fixed and both `decision-needed` items resolved; 3 deferred to `deferred-work.md`, 5 dismissed. |
| 2026-09-20 | **PRD FR9 implemented (review decision (b)).** Chain-config-derived checks now produce Invalid/rejection only once the configuration is durably locked; the deferred enforcement is re-run at the lock, over the candidate before the commit and over the retained tree after it. New `enforceable_block_size_limit()` splits "may be enforced" from "the chain declares". |
| 2026-09-20 | **Every chain-config block's content is now evaluated at intake**, not only the one that loads (PRD FR8's "shall not enter durable storage" is unconditional). Taken as the assumed answer to review decision #2. |
| 2026-09-20 | Critical regression fixed: the acquisition loop could retry a pass after the FR5 recovery unloaded the configuration. 4 regression tests added, 2 of them confirmed to fail without their fix. 197 tests green. |

## Review Resolution (2026-09-20)

All 10 `patch` findings applied and both `decision-needed` items resolved.

**Decision 1 — PRD FR9's tentative-only-failure rule: remedy (b), implemented in full.** Chain-config-derived checks no longer produce Invalid classification or deletion while the configuration is merely tentative. `enforceable_block_size_limit()` answers the structural framing ceiling until the FR8/FR54 lock and the chain's declared value afterwards; `block_size_limit()` (the declared value) survives only where the configuration in force is the one the work commits to — the FR54 genesis path and the lock-time re-evaluation. The deferred enforcement is not dropped: FR9's "re-evaluated whenever the durable lock is performed" is realized as `candidate_block_exceeding_size_limit` (run **before** the commit and before promotion, so a violation is an ordinary FR5 rollback and not damage to an adopted chain) plus `reevaluate_retained_blocks_against_lock` for everything off the active chain. FR9's other trigger — re-evaluation when the tentative is replaced — is satisfied structurally: nothing destructive happens while tentative, so there is nothing to undo, and the adopt path's re-run re-evaluates every block against the new configuration.

**Decision 2 — content evaluation for non-loading chain-config blocks: yes.** *(Confirmed by the Project Lead in the Epic 5 retrospective, 2026-10-09.)* Taken as an assumption; the user answered decision 1 and not this one, and (b) signalled correctness over minimalism. `tier1_admit` now runs the configuration module's own exported `accept_content` on a chain-config block that does not load, so a structurally illegal configuration cannot occupy a slot in the bounded table and retention no longer depends on arrival order. FR56 is intact — the module still owns all parsing. **Trivially revertible** if the intended answer was no.

**Fixed, with the reasoning that changed:**

1. The acquisition loop re-checks that a configuration is still held after `recover_from_failed_pass`. Found independently by all three layers and the most serious finding of the review — my own AC8 step 3b could retract the configuration mid-loop while the retry token was still armed.
2. The AC3 existence check moved before the forward traversal (PRD FR3 ordering), bounding a no-config candidate to the single head deletion FR5 intends.
3. AC5's on-active-chain protection became a runtime `continue`; a `debug_assert!` is no protection in the release builds that actually run on the device.
4. A storage read that fails is no longer reported as a content mismatch. New tri-state `ConfigPreload` keeps "differs" (evidence about the chain) apart from "unreadable" (local I/O), which routes to `StorageRead` — head only, no retry — as it did before this story.
5. `delete_subtree_with_followup` now clears `active_chain_head_idx` and the tentative provenance itself, so every deletion path honours both; the provenance is also cleared on promotion to durable.
6. The FR3 preload runs after the spent-bit baseline, restoring the invariant `recover_from_failed_pass` documents itself as relying on.
7. The durable-commit failure path performs the FR5 working-set rollback before reverting to Collecting.
8. `commit_durable_chain_config` verifies the re-read bytes still carry what the module is about to lock, and fails closed.
9. `fr8_second_durable_commit_is_refused` now asserts the configuration module's own refusal, which the storage seam's set-once behaviour had been masking.
10. The adopt path re-parameterizes the vote engine after replacing the configuration.

**Regression tests added (4).** `fr5_retry_stops_when_recovery_unloads_the_configuration`, `fr9_tentative_block_size_limit_does_not_reject_at_intake`, `fr9_size_limit_is_reevaluated_at_the_durable_lock`, `fr8_bound_violating_content_is_refused_even_when_not_loading`. The first two were each confirmed to **fail** with their fix reverted; the review's own regression test from the FR3 preload was verified the same way.

**Gates after the fixes:** `cargo test` 197 passed / 0 failed (was 193); clippy 0 warnings; release clean; `cargo tree` free of `embassy`/`alloc`; Miri 6 passed; `cargo fmt --check` clean.
