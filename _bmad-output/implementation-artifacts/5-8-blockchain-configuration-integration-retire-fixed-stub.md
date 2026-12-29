# Story 5.8: Blockchain Configuration Integration — Retiring the AR14 Fixed-Value Stub (FR56, FR54, FR17)

Status: done

> **Prerequisite: Stories 5.6 and 5.7 must be merged first** — this story path-depends on `moonblokz-configuration`, which path-depends on `moonblokz-vm`, and consumes the chain-types payload envelope.
>
> **Design authority: `moonblokz-info/moonblokz-configuration-specification.md`**, particularly §5.2 (handle), §6 (acceptance), §8.2 (who calls storage).

## Story

As a blockchain-module developer,
I want `moonblokz-blockchain` to consume the real configuration module in place of the AR14 fixed-value stub, with genesis framing and signing Block #1's payload and the FR17 gate re-keyed onto content equality,
so that every chain-config-derived parameter comes from the module FR56 assigns it to.

**This story is deliberately behaviour-neutral.** It moves a seam; it changes no lifecycle decision. The bar is: the existing suite passes with no assertion weakened, and the only observable difference is that Block #1's chain-config payload now carries a node-#0 content-signature.

## Acceptance Criteria

**AC1 — Dependency wiring.**
`moonblokz-blockchain` gains the path-dep on `moonblokz-configuration` and forwards the single stack-wide crypto-backend feature exactly as it does for vote / chain-types / crypto / storage. `src/chain_config.rs` is deleted (prefer deletion over a re-export shim). The blockchain keeps generic-parameterizing over `X: ChainConfigTrait`, so it depends on the crate for the *trait* and never on a concrete configuration implementation.

**AC2 — `FixedChainConfig` retired.**
All construction sites across `api.rs`, `intake.rs`, `lib.rs` and the deleted `chain_config.rs` migrate to the real implementation (25 sites at the time of writing — re-count before starting). The configuration crate's code-baked defaults reproduce the stub's constants exactly, so an empty override set yields identical values and the suite stays green without edits to assertions.

**AC3 — Accessor call sites move to the handle.**
Every read of a chain-config-derived parameter goes through `active_configuration()` and the returned `ActiveConfig<'_>` handle, within the invocation that needs the value — no caching beyond that scope (FR56), and no holding the handle across a mutation of configuration state. Where a call site today assumes a value is always available, the `None` case is handled as the FR9 signal that the affected staged-validation step cannot yet run.

**AC4 — FR54 genesis: frame, sign, lock.**
`process_genesis` keeps taking raw configuration **content**. The module frames Block #1's payload as content plus a node-#0 content-signature it produces itself (at genesis the module's key *is* node #0's key — `api.rs:723` derives `node_zero_public_key` from `self.crypto`), tentatively loads the content, applies acceptance, and promotes it to the **durable lock** per FR54. The re-genesis guard (`api.rs:719`) moves onto the durable-lock status. Block #1 is wired through `StorageTrait::set_chain_configuration` (`moonblokz-storage/src/lib.rs:285`) — the seam `api.rs:829` forward-tags.

**AC5 — FR17 re-keyed onto content equality.**
`intake::chain_config_content_matches` (`intake.rs:73`) compares `content()` rather than the whole payload — necessary now that the payload carries a signature trailer — and the FR17 gate (`intake.rs:169-184`) reads the configuration module's durable-content and durable-lock accessors instead of `initial_chain_config_bytes()` and a hard-coded `true`. Post-genesis the gate fires exactly as it does today; for a joining node with no configuration it stands down exactly as it does today.

**AC6 — The build capacities, supplied rather than duplicated.**
Construct the module with a `BuildLimits` carrying this build's own values — `SPENT_BITS_BYTES * 8` for the spent-bit capacity, `SNAKE_CHAIN_LENGTH` for the window (before Story 5.11 the length *is* the capacity; 5.11 changes the value passed, not the seam). There is **no drift guard to write**, because the module keeps no copy: the two §6 checks read the value handed to `ChainConfiguration::new`. Ruled by the Project Lead on 2026-09-03, superseding the copy-plus-assertion shape this AC previously described.

The one compile-time assertion that remains is the relation the module cannot check for itself, since it owns the widths and this crate owns the capacities:
`const { assert!(moonblokz_configuration::limits_are_expressible(OUR_LIMITS)) }` — it fails the build if a capacity is raised to the top of its parameter's declared width, where a bound violation would stop being expressible and the check would go quiet. Verify it fires by temporarily breaking it, per the Story 5.5 precedent in `ChainHeadsTable::init`: this class of assert is invisible to `cargo check` while it passes.

**Do not** re-add a blockchain-side value comparison against the accessor: the bound is checked upstream on the raw declared value, where an out-of-range number is representable, and only legal values reach the `u16` accessor. (The accessor was widened `u8` → `u16` on 2026-08-19 precisely so the upstream check has something to refuse.)

**Carry-over from the `chain_config.rs` this story deletes (ruled 2026-09-19).** A doc fix for the blockchain-side `max_utxo_outputs` was written but never merged (`c8ccdff`), because AC1 deletes the file it lives in: it separated the two same-cased names — the const generic `MAX_BLOCK_UTXO_OUTPUT` is the *local build's capacity*, while the accessor returns the *chain's declared value*, which must fit inside it. Apply the equivalent distinction to `moonblokz-configuration`'s `ActiveConfig::max_utxo_outputs` doc instead. Note the name carries a **third** meaning there — `parameter::MAX_BLOCK_UTXO_OUTPUT` is the parameter id (`u8 = 4`, `lib.rs:236`) — so the doc has three things to keep apart, not two.

**AC7 — Behaviour neutrality and gates.**
The baseline suite passes with **no assertion weakened or deleted** to accommodate the move; `cargo build --release` and `cargo clippy --all-targets` are clean; `cargo tree -e normal | grep -iE 'embassy|alloc'` stays empty for the blockchain and for both new crates; module-scoped Miri (`blocks::`, `chain_heads::`, `lifecycle::`) runs if `unsafe`-hosting code is touched. No lifecycle decision changes.

## Tasks / Subtasks

- [x] **Task 1 — dependency wiring (AC1)** — path-dep + crypto-backend feature-forward in `Cargo.toml`; delete `src/chain_config.rs`.
- [x] **Task 2 — migrate construction sites (AC2)** — re-count the sites first; the defaults must reproduce the old constants exactly.
- [x] **Task 3 — handle-based reads (AC3)** — convert accessor call sites; handle the `None` case at each one deliberately rather than unwrapping.
- [x] **Task 4 — genesis frame + sign + lock (AC4)** — frame Block #1's payload, sign the content with `self.crypto`, tentatively load, accept, promote to durable, wire `set_chain_configuration`, move the re-genesis guard onto the lock status.
- [x] **Task 5 — FR17 re-key (AC5)** — `content()` comparison plus the real durable accessors; migrate the intake tests that fake a lock via `store_initial_chain_config_bytes` (`intake.rs:254-269`).
- [x] **Task 6 — pin the UTXO bound (AC6)** — the `const` assert; verify it fires. Also carry the capacity-vs-chain-value-vs-parameter-id naming distinction into the configuration crate's `max_utxo_outputs` doc.
- [x] **Task 7 — gates (AC7)** — full suite, release build, clippy, dep-graph grep for all three crates, scoped Miri if applicable.

## Dev Notes

### Behaviour neutrality is the acceptance bar — here is what must not change

The single most likely way to get this story wrong is to let the plumbing change a decision. Specifically:

- **`is_durable_locked()` becomes real state, and that must not change when FR17 fires.** Today it is hard-coded `true` and the gate is saved only by `initial_chain_config_bytes()` being `None` on a joining node (`intake.rs:177`, test `chain_config_no_locked_bytes_falls_through`) — so the *effective* predicate today is "genesis has run". AC4 preserves exactly that: genesis promotes to durable (FR54), a joining node has neither tentative nor durable. Post-genesis and join-path FR17 behaviour are both unchanged.
- **No tentative load on the join path in this story.** That is Story 5.9. If you wire it here, FR17 starts standing down where it previously fired, and the neutrality claim is false.
- **No FR7 gate in this story.** `tier1_chain_config_block` (`staged_validation.rs:411-416`) stays a permissive `Ok(())`; Story 5.9 implements it. Genesis blocks bypass Tier 1 by construction (`api.rs:822`), so signing Block #1 here creates no ordering problem.
- **No chain-configured `W`.** The window length keeps coming from the const generic until Story 5.11; only the acceptance bound for it exists (delivered in Story 5.7). Threading it here would change live arithmetic and destroy the neutrality bar.
- **Block #1's payload bytes do change** (content + signature trailer instead of content alone). That is the one intended observable difference, and it is why AC5's `content()` comparison must land in the same PR — a whole-payload comparison against a now-signed payload would break the FR17 replay-match path.

`clippy::new_without_default` on `FixedChainConfig` is the crate's one pre-existing warning; retiring the stub should remove it. Do not let a *new* warning take its place and call the count unchanged.

### The blockchain calls storage; the configuration module does not

Per `moonblokz-info/moonblokz-configuration-specification.md` §8.2, the storage handle stays with the blockchain and the configuration module is a pure state machine over content bytes. That is why AC4 puts `set_chain_configuration` on this side of the seam: the durable commit is bound to an FR8 lifecycle decision, which lives here, not to the module that holds the content.

### What already exists — do not rebuild it

| Need | Existing primitive | Location |
|---|---|---|
| Whole-payload content equality (becomes `content()`) | `intake::chain_config_content_matches` | `intake.rs:73` |
| FR17 discard gate | `classify_block` step 3 | `intake.rs:169-184` |
| Durable set-once storage op | `StorageTrait::set_chain_configuration` | `moonblokz-storage/src/lib.rs:285` |
| Genesis Block #1 construction | `process_genesis` | `api.rs:786-864` |
| Node #0 key at genesis | `*self.crypto.public_key().serialize()` | `api.rs:723` |
| Monomorphization-assert precedent | `ChainHeadsTable::init` const assert | `chain_heads.rs` (Story 5.5) |

### Out of scope

- **Everything Story 5.7 owns** — the envelope, the crate, the registry, defaults, resolution, acceptance, the FR8 state surface, the sink. You consume that module; you do not extend it. If you find yourself adding a parameter accessor or a registry entry, stop: that is a Story 5.7 amendment.
- **The FR7 / FR8 commitment lifecycle** → Story 5.9.
- **The chain-configured active-chain window `W`** → Story 5.11.
- **FR49 window-drop replay** → Story 9.2.
- **FR64 structured logging** → Epic 11; the emission point is already marked at `intake.rs:180-182`.

### Testing standards

Rust built-in harness, tests co-located. Deterministic inputs only. The decisive test is the unchanged baseline suite: if an assertion needs editing, the change is not neutral and the reason must be understood before it is accepted. Add a genesis round-trip where Block #1's `content()` verifies against `node_zero_public_key`, and keep the `chain_config_no_locked_bytes_falls_through` join-path case passing against the real module rather than the stub.

## Project Structure Notes

- `moonblokz-blockchain/Cargo.toml` — path-dep + feature forward.
- `moonblokz-blockchain/src/chain_config.rs` — deleted.
- `moonblokz-blockchain/src/api.rs` — genesis path, accessor call sites, the `const` assert.
- `moonblokz-blockchain/src/intake.rs` — FR17 re-key.

No new blockchain module, and no new blockchain dependency beyond the configuration crate.

## References

- [Source: `moonblokz-info/moonblokz-configuration-specification.md` §5.2] — the handle, its borrow semantics, and why no-caching is structural.
- [Source: `moonblokz-info/moonblokz-configuration-specification.md` §8.2] — the blockchain owns the storage handle; the configuration module has no storage dependency.
- [Source: `_bmad-output/planning-artifacts/prd.md` FR56, FR54, FR17, FR69] — the parameter-ownership boundary, the genesis lock, the content-mismatch discard, the trust anchor.
- [Source: `5-7-configuration-crate-and-chain-config-payload-envelope.md`] — the module this story wires in.
- [Source: `5-9-chain-config-commitment-content-signature-tentative-load-durable-lock.md`] — the lifecycle that follows; read its Ratified Decisions before changing anything in `intake.rs`.
- [Source: `deferred-work.md`] — the FR69(iii)/FR7 blocker closed by Story 5.7's envelope, and the note that `chain_config_content_matches` should switch to `content()` once the view lands (AC5 does exactly that).

## Ratified Decisions (Project Lead, 2026-08-14)

1. **Split out of the old combined Story 5.6** — building the configuration module and migrating the blockchain onto it are held to different bars (a new-capability bar and a behaviour-neutrality bar), and a reviewer cannot judge both in one diff.
2. **The blockchain calls storage** — the configuration module has no storage dependency; the durable commit stays bound to the FR8 lifecycle decision.
3. **The chain-configured `W` is explicitly excluded** — it changes live arithmetic and belongs to Story 5.11, precisely so this story can keep its neutrality bar.

## Dev Agent Record

### Agent Model Used

Claude Opus 5 (1M context) — `claude-opus-5[1m]`, BMAD `dev-story` workflow, 2026-09-19.

### Debug Log References

- Baseline before the story: **172** tests green on `main` (`04bd9b8`). After: **173** (169 at first commit, +1 review round 1, +1 the R4 parameterization, +2 review round 2). `moonblokz-vote`: 49 → 51. The delta is not a loss of coverage: the deleted `chain_config.rs` took its 5 stub-only tests with it, and 2 new ones replace what they pinned (`code_baked_defaults_reproduce_the_retired_stub`, `unconfigured_node_falls_back_to_the_framing_bound_and_idles`).
- Gates: `cargo test` 169 passed / 0 failed; `cargo fmt --check` clean; `cargo clippy --all-targets` **0 warnings** (the pre-existing `new_without_default` on `FixedChainConfig` left with the stub, and no new warning replaced it — the first shape of the FR17 gate did raise `collapsible_if`, which was collapsed rather than accepted); `cargo build --release` ok; `cargo tree -e normal | grep -iE 'embassy|alloc'` empty for `moonblokz-blockchain`, `moonblokz-configuration` and `moonblokz-vm`.
- Miri: `cargo +nightly miri test init_` 6 passed (~2 s). No `unsafe`-hosting code was touched; the run is cheap since the construction tests went crypto-free.
- AC6's const assert was verified to fire by instantiating a `SNAKE_CHAIN_LENGTH = 65535` blockchain: `error[E0080]: evaluation panicked: assertion failed: limits_are_expressible(Self::BUILD_LIMITS)`. The probe was removed afterwards.

### Completion Notes List

The stub is gone: `src/chain_config.rs` is deleted, `moonblokz-configuration` is a path-dep with the crypto backend forwarded on all three feature rows, and the crate stays generic over `X: ChainConfigTrait` — it never names `ChainConfiguration`.

- **AC1/AC2** 12 production reads and every test construction site migrated. `Blockchain::BUILD_LIMITS` is the one place this build's capacities are stated (`SPENT_BITS_BYTES * 8`, `SNAKE_CHAIN_LENGTH`), so a test or firmware caller hands the module *that* rather than restating numbers. `code_baked_defaults_reproduce_the_retired_stub` pins the neutrality claim itself: an empty override set resolves to the nine constants the stub returned.
- **AC3** every read goes through `active_configuration()` within the invocation that needs it; no handle is held across a mutation. The two block-size reads share `Blockchain::block_size_limit`, the two scheduler reads share `parent_recovery_intervals`, and the three FR37 reads share the free `vote_parameters`.
- **AC4** `process_genesis` frames Block #1's payload itself (content + node-#0 content signature), loads it, hands the block to `StorageTrait::set_chain_configuration`, and the re-genesis guard now reads the FR8 lock. `walking_skeleton_genesis_success` verifies the trailer against node #0's key.
- **AC5** `chain_config_content_matches` compares `content()`; the gate reads the module's durable content.
- **AC6** the const assert is in `init`, verified to fire. No drift guard was written — the module keeps no copy.

**Decisions and deviations, all flagged for review:**

1. **[Project Lead ruling, 2026-09-19] What a call site does when the module holds no configuration.** The spec's §5.2 rule ("the step that needs configuration does not run") is circular for intake: a joining node could admit no block, including the chain-config block that would end the window. Ruling: **the block-size check falls back to the framing bound `MAX_BLOCK_SIZE`** — not a policy value standing in for a chain value but the structural ceiling every node shares, so no two builds can diverge on it — and **the timers are not given a fallback**, so the parent-recovery scheduler simply stays idle until a configuration is loaded.
2. **The vote engine needed a third answer, which the ruling did not cover — and it was solved in the vote crate rather than here (Project Lead, 2026-09-19).** The first shape constructed `VoteEngine` with an arithmetically inert `(1, 1)` baseline, because the engine is a field and the FR37 values are chain configuration a node need not hold yet. Reviewed and rejected: a value nobody chose, kept off the read path by a gate, is a weaker guarantee than one that cannot exist. Considered and dropped on the way: a data-carrying `LifecyclePhase` (an enum is sized by its largest variant, so it saves no RAM, and initializing a variant payload in place needs unspecified enum layout), a field-level `Option<VoteEngine>` (the `None` → `Some` transition has no safe in-place form, so it would resurrect the by-value constructor the crate removed) and a `Ready` view type (correct but heavier than the problem). **Adopted:** `moonblokz-vote` constructs the engine unparameterized and every vote effect answers `VoteEngineError::NotParameterized` until `reset` supplies the FR37 values. `Blockchain::init` therefore reads no configuration at all, and `reset_vote_engine` either parameterizes from the handle or clears the working set and leaves the engine unparameterized. **Story 5.9 must still call it after the tentative load.**
3. **AC4 says "tentatively loads … and promotes it to the durable lock"; the implementation calls `load_durable` once.** Same end state in one step, and the configuration crate's own doc names `load_durable` as "the FR54 genesis lock". Flagged as a story-vs-source divergence rather than silently reworded.
4. **AC5 says the gate reads "the durable-content and durable-lock accessors"; it reads one.** `durable_content()` returns `Some` exactly when `is_durable_locked()` is true, so reading both is the same predicate twice — `Blockchain::is_chain_config_durable_locked` was therefore deleted rather than kept unused.
5. **`GenesisRejectReason::InitialChainConfigAlreadyStored` → `InitialChainConfigRejected`.** The old variant's cause is now the durable-lock guard (`StorageNotEmpty`); the new one carries what the stub could not produce — an FR8 acceptance refusal (malformed framing, unknown identifier, width mismatch, bytecode under a literal-only parameter, bound violation).
6. **Two test-fixture facts changed, neither an assertion.** Genesis content must now be *accepted configuration content* (the tests pass a framed empty override set, or a one-entry set where they need two distinct contents) — the stub validated nothing. And the `MemoryBackend` fixtures must be `init`ialized, because `set_chain_configuration` writes the control plane; an uninitialized backend refused it, which surfaced as `StorageSaveFailed`.
7. **`chain_config_content_matches` got stricter in one corner.** A payload that is not a framed envelope (a header-only block, say) now matches nothing; previously an empty payload "matched" empty locked bytes. The test was renamed and rewritten to pin the new rule.
8. **Task 6's doc half landed in the other repo** — `moonblokz-configuration` PR #2, since `ChainConfigTrait` now lives there and the identifier gives the name a third meaning.

**Open, for the owning stories:**

- **Story 5.9** — call `reset_vote_engine()` after the tentative load, or the engine keeps the inert baseline while the node processes with a configuration present. Until then a node that somehow reaches the FR3 pass with no configuration would accumulate votes on the baseline; nothing in the current lifecycle reaches that state in a configured deployment, and 5.9's load closes the window by construction.
- **Story 5.9** — a joining node's parent-recovery scheduler stays idle until it holds a configuration (decision 1); 5.9's tentative load is what starts it.

### Review Findings — self-review round 1 (2026-09-19)

Ran the `code-review` pass (high effort) over the story diff. Three findings; two fixed here, one is a consequence of decision 1 and needs the Project Lead.

1. **[FIXED, then made unrepresentable] The FR3 derivation could run on the inert vote baseline.** `reset_vote_engine` is called unconditionally at the top of `run_processing_pass`, and `evaluate_stopping_condition` is configuration-independent — so an unconfigured joining node that completed FR2 would derive the whole projection with `cap_threshold = 1` instead of the chain's `200_001`, and then go `Ready` on it. Deriving decision 2's window was right; calling it unreachable was not. The FR2 driver in `receive_block` now also requires `active_configuration().is_some()`: the block stays admitted, the node stays `Collecting`, and the next admission after a configuration loads re-evaluates FR2 over the same tree. Gated there rather than inside `run_processing_pass`, because a refusal there is a `ProcessingError` and would trigger FR5's block deletion — punishing a block for the node's own missing configuration. Pinned by `fr2_stays_collecting_without_configuration`, the twin of `fr2_genesis_anchored_triggers_processing`. **Follow-up (decision 2):** the baseline itself is gone, so the gate is now defence in depth rather than the only defence — a caller that bypasses it gets `ProcessingError::Vote(NotParameterized)`, pinned by `processing_pass_refuses_without_configuration`.
2. **[FIXED] Genesis engaged the set-once durable lock before any storage write.** `load_durable` ran before `save_block(0)`, so a storage failure left the module locked and every retry refused with `StorageNotEmpty` for the life of the process — contradicting the method's own "refusal leaves `self` unchanged". Now `load_tentative` runs first (acceptance still refuses bad content before anything is retained) and `promote_durable` runs after the last durable write, which is also what AC4's prose said all along — deviation 3 above is therefore withdrawn. `walking_skeleton_refuses_storage_save_failure` now asserts the module is left unlocked with its content tentative.
3. **[CLOSED — Project Lead ruling, 2026-09-19] Parent recovery is inert for a joining node for as long as it holds no configuration.** This is decision 1 working as ruled, and the review sharpened the consequence: because both `on_tick` and `receive_block` return `NextCall::Idle` while unconfigured, the bridge holds no deadline, so recovery resumes not on a timer but at the first admission after a configuration is loaded. **Ruled acceptable as it stands:** a configuration has to arrive for the node to move forward at all, and that same arrival is what tips the scheduler back on — so no pre-configuration cadence and no unconfigured `NextCall::At` re-arm. The reasoning is recorded on `parent_recovery_intervals`' doc comment, with an explicit "do not fix this" note, so a later reader does not reintroduce a per-build cadence standing in for a chain-governed one.

Two review notes recorded rather than changed: `active_configuration()` answers for a **tentative** commitment, so once Story 5.9 loads tentatively the parameter reads will use tentative values while the FR17 and FR6 checks keep reading `durable_content()` — an asymmetry 5.9 should decide deliberately (together with whether `discard_tentative` must re-run `reset_vote_engine`). And `chain_heads.rs`'s const-assert comment pointed at the deleted `chain_config.rs`; repointed.

### Review Findings — self-review round 2 (2026-09-19)

Second `code-review` pass, over the diff as it stood after the R4 parameterization. Three findings, all fixed.

4. **[FIXED] An uninitialized storage control plane bricked the bootstrap.** `set_chain_configuration` reads the control plane; `save_block` does not. On a backend that was never `init`ed, both genesis blocks persisted, the configuration commit then failed, and the non-empty-chain guard turned away every retry for the life of the process — with two orphan blocks in storage and no configuration. Round 1's fix (tentative-then-promote) did not cover this: it keeps the *module* retryable, not the chain. The precondition is now probed with the other pre-write guards (`GenesisRejectReason::StorageNotInitialized`). The method's contract said "a refusal never leaves a half-written chain"; that was false for a mid-sequence I/O failure even before this story, and the doc now says so and points at Story 5.10.
5. **[FIXED] Genesis could create a chain that rejects its own blocks.** The registry admits any `block_size_limit` above `HEADER_SIZE`, so a founder may declare one smaller than the blocks the bootstrap frames — legal content, `Ok(())` from `process_genesis`, and then every peer refuses Block #1 at Tier 1 (`BlockTooLarge`) while the founder's own restart refuses it at FR6. This is an exposure the story created: while the stub answered, the limit was the framing constant and the situation could not arise. Both blocks are now measured against the limit the just-loaded configuration declares, before any write (`GenesisBlockExceedsBlockSizeLimit`).
6. **[FIXED, test-only] A harness lent its capacities to a different chain.** The `W = 4` test chain was handed a configuration module built from `TestChain::BUILD_LIMITS`, whose window capacity is 16 — precisely the drift `BUILD_LIMITS` exists to make unrepresentable. The fixtures now take the receiving chain's own limits, and the harness has a `W4Chain` alias to name them.

The storage-failure test needed a purpose-built double (`BlockWriteFailsStorage`): `MemoryBackend` cannot express "control plane fine, block writes fail", because a backend large enough to initialize is large enough to hold blocks.

### File List

- `moonblokz-blockchain/Cargo.toml` — path-dep + feature forward.
- `moonblokz-blockchain/src/chain_config.rs` — **deleted**.
- `moonblokz-blockchain/src/lib.rs` — module and re-exports removed.
- `moonblokz-blockchain/src/api.rs` — `BUILD_LIMITS` + const assert, `vote_parameters`, `block_size_limit`, `parent_recovery_intervals`, genesis framing/load/storage seam, FR6 content comparison, accessor cleanup, tests.
- `moonblokz-blockchain/src/blocks.rs` — `SPENT_BITS_BYTES` is `pub(crate)`.
- `moonblokz-blockchain/src/intake.rs` — FR17 re-key + tests.
- `moonblokz-blockchain/src/chain_heads.rs` — const-assert comment repointed (review round).
- `moonblokz-configuration/src/lib.rs` — `max_utxo_outputs` doc (PR #2).
- `moonblokz-vote/src/lib.rs` — unparameterized construction, `VoteParams`, `NotParameterized`, `clear` (PR #3).

## Change Log

| Date | Change |
|---|---|
| 2026-09-19 | Story implemented; status → review. Project Lead ruling on the no-configuration window recorded in AC3 / decision 1. |
| 2026-09-19 | Self-review round 1: FR2 driver gated on a loaded configuration; genesis promotes the durable lock only after the last storage write. |
| 2026-09-19 | Project Lead closed the third finding: the unconfigured scheduler stays as ruled; rationale recorded at the seam. |
| 2026-09-19 | Project Lead ruled out the inert vote baseline: `moonblokz-vote` now constructs the engine unparameterized and refuses vote effects with `NotParameterized` (vote PR #3). |
| 2026-09-19 | Self-review round 2: genesis probes the storage control plane before writing, refuses blocks above the configuration's own `block_size_limit`, and the test fixtures stop lending one chain's capacities to another. |
| 2026-09-20 | Project Lead review complete; status → done. All three PRs ready for review: blockchain #15, vote #3, configuration #2. |
