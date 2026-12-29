# Story 6.9: Signing-Key Boundary — Storage Control-Plane Split (FR68, FR59; storage ST-FR11, ST-FR54)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **All decisions are RATIFIED (Project Lead, 2026-11-19): D1–D4 (a).** D1 and D3 change what the original epic said; `epics.md` is already updated (Story 6.9 AC3 and scope, the new Epic 12 / Story 12.1, the AR distribution). Read "Decisions" before anything else.
> - **D3 (a):** the node boot handoff moves to the new **Epic 12, Story 12.1** (AR12 node runtime bridge). In 6.9 the node gets a build check only.
> - **D4 (a)** was applied as the recommendation together with D3; the Project Lead's "(a)" answer covered the open choice.
>
> This file reconciles `epics.md` Story 6.9 (`:1600-1622`) with the source after the Story 6.18 split. Where they differ, this file wins.
>
> **Baselines (2026-11-19):**
> - `moonblokz-blockchain` `main` = `a6845b8` (merge of PR #39, Story 6.18). Only `main` exists locally and on `origin`.
> - `moonblokz-storage` `main` = `4a960fd`. A foreign worktree branch `deep-code-and-prd-review` (`/Users/slp/intent/workspaces/free-ptarmigan/moonblokz-storage`, head `522b345`, an old capacity-API line) exists. **Do not touch it**; branch off `main`.
> - `moonblokz-node` has **no commits and no remote** (pending a user-created GitHub repo). Under D3 (a) this story does not change it.
> - `moonblokz-info` `main` is clean.
> - Next free register numbers: **DEC-267**, **O-043**.
> - Footprint before (schnorr, from `story-6-18-review.footprint.json` "after"): blockchain stack `initialize_from_storage` 22 396 B, `process_genesis` 25 692 B (the Core 1 peak), static RAM 108 528 B.

## Story

As a blockchain-module developer,
I want the persisted private key reachable only through a dedicated storage call that the node runtime uses,
so that the blockchain module never holds or receives the signing key in any form (FR68), as storage ST-FR11 / ST-FR54 require.

## Acceptance Criteria

**AC1 — Storage: control-plane load without the key (ST-FR11).**
- `ControlPlaneData` (`moonblokz-storage/src/lib.rs:86`) loses `private_key`. It keeps `own_node_id`, `init_params` and `chain_configuration`.
- `load_control_data()` keeps its signature, error semantics (`ControlPlaneUninitialized` / `ControlPlaneCorrupted` / `ControlPlaneIncompatible`, the capacity check) and its best-effort replica repair.

**AC2 — Storage: `load_private_key()` (ST-FR54).**
- Both backends implement `load_private_key(&mut self) -> Result<[u8; PRIVATE_KEY_SIZE], StorageError>`. Where it lives is D1; the recommendation is an inherent method on `MemoryBackend` and `Rp2040Backend`, not on `StorageTrait`.
- It reads the same first valid replica as `load_control_data()`: the same errors and the same repair.
- **Unchanged:** the persisted control-plane layout (byte for byte), `CONTROL_PLANE_VERSION = 1`, the CRC, `init(private_key, own_node_id, init_params)` and `set_chain_configuration`. A device written before this story loads unchanged, so an OTA rollback needs no migration.
- **Regression test, both backends:** the key survives `set_chain_configuration`'s read-modify-write and a replica repair. Test: `init(K, …)`, `set_chain_configuration(b)`, corrupt replica 0, then check `load_private_key() == K` and that replica 0 is repaired.

**AC3 — Blockchain: no key reaches it (FR68, FR59).**
- `initialize_from_storage` (`api/restart.rs:101`) and the genesis not-initialized probe (`api/genesis.rs:350`) still call `load_control_data()`. No private-key value can reach the crate through them.
- Under D1 (a) the boundary is a type fact: the crate is generic over `S: StorageTrait`, which has no key method.
- The hand-written `StorageTrait` test doubles (`api/tests/mod.rs:225-305`) no longer construct a key in `ControlPlaneData`.
- No production file of `moonblokz-blockchain` mentions `private_key` or `PRIVATE_KEY_SIZE`. Today only test modules do (`snake_chain.rs:127`, `intake.rs:235`, `staged_validation.rs:613`); they build `Crypto` test instances, which is legitimate.

**AC4 — Node firmware (D3).**
- **D3 (a), recommended:** `moonblokz-node` is unchanged. Its only control-plane use, `storage.load_control_data().is_err()` (`main.rs:229`), keeps its meaning. It builds under the three schemes.
- The epic's handoff, `load_private_key()` → `Crypto::new(key)` at boot, moves to Story 12.1 (Epic 12, the AR12 node runtime bridge), the first node code that instantiates the crypto module.
- Provisioning (`/I_<node_id>_<key>_` → `storage.init`) is unchanged under either option.

**AC5 — Gates.**
- **Storage:** `./run_tests.sh` (both backends × three schemes, plus `check_backend_features.sh`); the doc-tests; `cargo fmt --check`; the std example builds and runs; the embedded example builds for `thumbv6m-none-eabi`.
- **Blockchain, per scheme `S`:**
  - `cargo test --lib --no-default-features --features S,block-size-2016`;
  - `cargo clippy --all-targets --no-default-features --features S,block-size-2016 -- -D warnings`;
  - `cargo fmt --check`.
- **Miri:** `cargo +nightly miri test init_` in `moonblokz-blockchain`.
- **Downstream:** `moonblokz-configuration`, `moonblokz-mempool` and `moonblokz-vote` still build; none of them implements `StorageTrait`.
  - The implementors (measured) are the two storage backends, the four doc-test dummies, the four blockchain test types (`api/tests/mod.rs:222`, `:269`; `api/tests/fixtures.rs:645`, `:872`) and the footprint probe's `Opaque` (`tools/footprint/probe/src/main.rs:34`).
  - The probe's `load_control_data` returns `Err`, so under D1 (a) it needs no edit. It must still build, because AC5's footprint run builds it.
- **Node:** the node builds per scheme.
- **Footprint:** `python3 tools/footprint/footprint.py --scheme S` for the three schemes, compared in the same workspace path (memory: `--base` shifts by build path and refuses BLS).
  - Expected: static RAM equal; stack roots equal or smaller (a `ControlPlaneData` temporary loses `PRIVATE_KEY_SIZE` bytes); flash within a few bytes.
  - An increase in any stack root is a stop signal.
  - Save the JSON as `story-6-9-review.footprint.json` at the workspace root.

**AC6 — Documentation and knowledge base.**
- **Storage repo:**
  - `README.md` `:103-127`: the method list and the `ControlPlaneData` field list; add `load_private_key()` as a backend method.
  - `lib.rs` doc comments: the "Security model" paragraph moves from `ControlPlaneData` to `load_private_key`.
  - `docs/prd.md` FR11 / new FR54 and `:116`, `:138` (D4).
- **KB (`moonblokz-info`):**
  - `moonblokz-storage-algorythm.md` §C1 `:172-179`: add `load_private_key()`, stating where it lives per D1.
  - §C2 `:181-190`: drop `private_key` and the "Decided 2026-10-12, not yet implemented" note.
  - `moonblokz-storage-prd.md:16`: "Implementation is pending" → built by Story 6.9.
  - `moonblokz-storage-implementation.md:374-381`: the integration flow names `load_private_key()` for the runtime → crypto step.
  - `moonblokz-decision-register.md` DEC-117 `:280`: status "in force · built 6.9", plus DEC-267 (D1) and DEC-268 (D3: the node handoff belongs to Story 12.1; AR12 gets Epic 12).
- Follow `moonblokz-info/AGENTS.md`. Run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` at review.

## Decisions

**§0.1 (DEC-139) checks for all four:**
- **Ratified principle touched:** DEC-117 (the blockchain never receives the key; `load_private_key()` serves the runtime). Every option below satisfies it; they differ in how strongly.
- **Incremental mechanism:** none involved.
- **New state:** none. No option adds a persisted field or flag, and the layout is unchanged.

**D1 — Where `load_private_key()` lives (RATIFIED (a), Project Lead, 2026-11-19; DEC-267).**
- **(a) Recommended: an inherent method on each backend struct** (`MemoryBackend<N>`, `Rp2040Backend<N>`), not on `StorageTrait`.
  - FR68 becomes a type fact. `moonblokz-blockchain` only ever sees `S: StorageTrait`, so it cannot even name the call.
  - The node uses the concrete `NodeStorage = MoonblokzStorage<FLASH_SIZE>` alias, so it can call it.
  - `src/conformance.rs` also tests through that alias, so one conformance test covers both backends.
  - Cost: two methods of about five lines each. No new public trait. No other `StorageTrait` implementor needs a new method: the four doc-test dummies (`lib.rs:115-318`), the blockchain test types and the footprint probe's `Opaque`.
- **(b) A required method on `StorageTrait`** (the epic's "trait" scope, read literally).
  - The boundary is then a convention: blockchain code could call `self.storage.load_private_key()`.
  - Every implementor must implement it, and each must return a key or an error stub: the 2 blockchain doubles, the 2 blockchain fixture wrappers (`api/tests/fixtures.rs:645`, `:872`), the 4 doc dummies and the footprint probe. This contradicts AC3's "test doubles no longer construct one".
  - The probe builds against both the base and the live workspace, so it would also need a new `cfg` switch like its existing `storage_read_into`.
- **(c) A separate public trait** (for example `PrivateKeyStore`) implemented by both backends.
  - Same type boundary as (a).
  - But it is a new public contract with no generic consumer: the node is concrete, and the simulator has no blockchain integration. §0 says "every new public API needs a visible consumer". If the AR12 bridge ever turns out to be generic over the backend, it can be introduced then.

**D2 — The backend-internal record that still carries the key (RATIFIED (a), Project Lead, 2026-11-19; story-only, no DEC).**

Today `ControlPlaneData` is also each backend's internal unit for serialize, deserialize, replica repair and `set_chain_configuration`'s read-modify-write (`backend_memory.rs:164-405`, `backend_rp2040.rs:497-755`). Repair and the rewrite both need the key.
- **(a) Recommended:** a crate-private record shared by both backends, `pub(crate) struct ControlRecord { private_key: [u8; PRIVATE_KEY_SIZE], data: ControlPlaneData }`, in `lib.rs` next to `ControlPlaneData`.
  - It replaces `ControlPlaneData` in `serialize_*` / `deserialize_*` / `load_primary_*_and_repair` / `write_*`.
  - `load_control_data()` returns `record.data` and `load_private_key()` returns `record.private_key`.
  - Every byte written stays identical. The change is mechanical, with no new derive.
- **(b)** Byte-level handling: repair copies the valid entry verbatim, `set_chain_configuration` patches the chain-config bytes and recomputes the CRC, and only `load_private_key` decodes the key.
  - Rejected: it rewrites the safety-critical rp2040 flash repair path for no gain.

**D3 — The node boot handoff (epic AC3) (RATIFIED (a), Project Lead, 2026-11-19; DEC-268).** The handoff goes to the AR12 bridge, which gets its own epic: Epic 12, Story 12.1 in `epics.md`. Its place in the build sequence is decided at the Epic 6 retrospective.
- **(a) Recommended: defer it to the AR12 bridge**, the first node code that instantiates the crypto module and the blockchain.
  - Today `moonblokz-node/src/main.rs` constructs neither. `core1_task` (`:58`) is an idle loop, and the node has no direct `moonblokz-crypto` dependency.
  - A `Crypto::new(load_private_key()?)` built now would have no consumer (§0), and would put the scheme backend into the firmware for nothing.
  - The node repo also has no remote, so no node change can go through a PR today.
  - The handoff and the bridge get their own epic: Epic 12, Story 12.1. The AR distribution's "AR12 → E1 + E11" was never built.
- **(b) Do it now:**
  - add `moonblokz-crypto` with the scheme features to `moonblokz-node/Cargo.toml`;
  - after the not-initialized check, call `storage.load_private_key()` and `Crypto::new(key)`;
  - move the instance into `core1_task`.
  - This needs the node GitHub repo first; the user creates it, never `gh repo create`.

**D4 — The storage repo's `docs/prd.md` mirror (RATIFIED (a), 2026-11-19; story-only).**
- The KB (`moonblokz-storage-prd.md`, authoritative) has had FR11 without the key and FR54 since 2026-10-12. `moonblokz-storage/docs/prd.md:116`, `:138`, `:355` still return the key, and the file has no FR54.
- The mirror is maintained: Story 6.15 updated its `:212` layout line.
- **(a) Recommended:** bring FR11 / FR54 and the two prose lines in line in the storage PR.
- **(b)** Leave it, and record the divergence.
- Either way, the historical `docs/moonblokz_storage_bmad_output/**` artifacts stay as they are.

## Tasks / Subtasks

- [x] **Task 0 — Preconditions.**
  - [x] D1–D4 ratified (2026-11-19).
  - [x] `main` up to date in `moonblokz-storage`, `moonblokz-blockchain` and `moonblokz-info`.
  - [x] Create branch `story-6-9-signing-key-boundary` off `main` in each repo's own directory (no worktree).
- [x] **Task 1 — Baselines (AC5).** Save to the job scratch:
  - [x] the storage and blockchain test counts per scheme;
  - [x] the three-scheme footprint JSON at `a6845b8` / `4a960fd`;
  - [x] the Miri `init_` list.
- [x] **Task 2 — Storage core (AC1, AC2, D1, D2).**
  - [x] `lib.rs`:
    - drop `ControlPlaneData::private_key`;
    - add the `pub(crate)` `ControlRecord`;
    - move the security-model doc text.
  - [x] `backend_memory.rs`, then `backend_rp2040.rs`:
    - switch the internal record type;
    - `load_control_data` returns `.data`;
    - add `load_private_key`.
  - [x] `init` builds a `ControlRecord`. Its signature does not change.
- [x] **Task 3 — Storage tests (AC2).**
  - [x] Update the existing assertions on `loaded.private_key` (`backend_memory.rs:544`, `backend_rp2040.rs:1147`) to use `load_private_key()`.
  - [x] Per backend:
    - add the AC2 regression test (key survives `set_chain_configuration` plus a repair);
    - uninitialized → `ControlPlaneUninitialized`;
    - corrupted / incompatible errors match `load_control_data()`.
  - [x] One conformance test in `src/conformance.rs` through `MoonblokzStorage`.
  - [x] A layout golden: for a fixed `init` + `set_chain_configuration`, the replica-0 entry bytes equal the bytes `main` writes. Capture the expected bytes at `4a960fd` via a test run; do not hand-write them.
- [x] **Task 4 — Storage docs (AC6, D4).**
  - [x] README `:103-127`;
  - [x] `docs/prd.md`;
  - [x] the examples: no code change is expected (they only test `is_ok` / `Err(Uninitialized)`). Build both to prove it.
- [x] **Task 5 — Blockchain (AC3).**
  - [x] `api/tests/mod.rs:257-305`: drop `private_key` from the two doubles' `ControlPlaneData`.
  - [x] Keep `initialized_storage(private_key)` (`:311`). It provisions storage through `init`, which still takes a key, as the node's `/I_` command does.
  - [x] Check the production comments in `api/restart.rs` / `api/genesis.rs` near the two calls; none mentions the key today.
- [x] **Task 6 — Node (AC4).**
  - [x] Build only, per scheme. No edit (D3 (a)).
- [x] **Task 7 — Verification (AC5).**
  - [x] All gates under three schemes.
  - [x] Footprint in the same path against Task 1.
  - [x] Miri.
  - [x] `grep -rn "private_key\|PRIVATE_KEY_SIZE" moonblokz-blockchain/src` shows test modules only.
- [x] **Task 8 — KB and records (AC6).**
  - [x] The `moonblokz-info` rows listed in AC6.
  - [x] DEC-117 built; DEC-267 (D1), DEC-268 (D3).
  - [x] Run the operating-model built-check.
- [x] **Task 9 — PRs.**
  - [x] Draft PRs against `main` in `moonblokz-storage`, `moonblokz-blockchain` and `moonblokz-info`; never stacked.
  - [x] Blockchain builds against storage by path, so the two code PRs must merge together. Say so in both bodies.
  - [x] Bodies carry the gate results, the layout-golden result and the footprint table.

### Review Findings

Code review 2026-11-19: three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor). 10 patch, 4 defer, 0 decision-needed, 10 dismissed.

- [x] [Review][Patch] **The memory layout golden proves nothing (blind + edge + auditor).**
  - `0x2144df1c` is the CRC-32 residue: the CRC32 of any entry with its own LE CRC appended. It passes on every valid record, even on the 65536 tier.
  - The goldens also cover `init` only, not `init` + `set_chain_configuration` as Task 3 requires.
  - Fix: pin the stored-CRC field, which is the CRC of the bytes before it, for `init` + `set_chain_configuration`, using a scheme-independent full-width config block. Capture the value at `main` (`4a960fd`) on both backends, and gate the tests on `block-size-2016`.
  - [`moonblokz-storage/src/backend_memory.rs` `control_plane_layout_matches_pre_split_bytes`; `backend_rp2040.rs` same]
- [x] [Review][Patch] **Error-parity tests are incomplete (auditor + blind).** Task 3 / AC2 ask for "the same errors". Missing:
  - memory: all-replicas `ControlPlaneCorrupted`;
  - rp2040: `ControlPlaneIncompatible` and `ControlPlaneCorrupted`.
  - [`backend_memory.rs`, `backend_rp2040.rs` tests]
- [x] [Review][Patch] **The repair test corrupts the version byte, which is caught by the CRC (blind).** It does not show that the key comes from the good replica. Corrupt a key byte of replica 0 instead. [both `private_key_survives_chain_configuration_and_replica_repair`]
- [x] [Review][Patch] **The conformance test checks only `load_control_data().is_ok()` (blind + edge).** Also assert `own_node_id` and that `chain_configuration` persisted. [`conformance.rs` `conformance_private_key_is_loaded_apart_from_control_data`]
- [x] [Review][Patch] **The type-level boundary of DEC-267 has no guard (blind).** Add a `compile_fail` doctest: a function generic over `S: StorageTrait` cannot call `load_private_key`. No binary cost. [`moonblokz-storage/src/lib.rs` `StorageTrait` doc]
- [x] [Review][Patch] **The operating model is stale (auditor).** `:340` still says "The control-plane load still returns the private key until Story 6.9". The Dev Agent Record claimed no change was needed. [`moonblokz-info/moonblokz-blockchain-operating-model.md:340`]
- [x] [Review][Patch] **"AR12 / Epic 8" restatements contradict DEC-268 (auditor).** Reconcile:
  - in the KB: DEC-254 (`moonblokz-decision-register.md:296`), `moonblokz-system-constraints.md:174`, `moonblokz-blockchain-architecture.md:1016`;
  - outside it, local and not in a PR: the comments in `moonblokz-node/src/main.rs:39` and `tools/footprint/probe/src/main.rs:7`.
- [x] [Review][Patch] **Register status terms (blind).**
  - The register uses `done (6.x)`, not "built 6.9".
  - DEC-117's runtime → crypto path is not built yet: it is Story 12.1.
  - DEC-267 → `done (6.9)`; DEC-117 → `in force · done (6.9) storage side; node handoff 12.1`.
  - [`moonblokz-decision-register.md` DEC-117, DEC-267]
- [x] [Review][Patch] **The PRD boot journey blurs the boundary (blind).** "Runtime calls `load_private_key()`" should name the node runtime, not the blockchain module. Fix both the KB PRD and the storage repo `docs/prd.md`.
- [x] [Review][Patch] **The plaintext-at-rest notice lost its general home (blind).** It survives only on the backends' `load_private_key`. Add one line to the README control-plane section and to the `init` doc. [`moonblokz-storage/README.md`, `src/lib.rs` `init`]
- [x] [Review][Defer] **An rp2040 repair-write failure makes `load_private_key` / `load_control_data` return `BackendIo`** even though a valid replica was read [`backend_rp2040.rs` `load_primary_control_record_and_repair`] — deferred, pre-existing (the same in `load_control_data` before 6.9).
- [x] [Review][Defer] **A chain-config block that fails `Block::from_bytes` in every replica hides the key** (`ControlPlaneCorrupted`) [both `deserialize_*`] — deferred, pre-existing (before 6.9 the key was lost the same way through `load_control_data`).
- [x] [Review][Defer] **`load_control_data` deserializes the full record, key included, in the caller's frame, and drops it without zeroizing** [both `load_control_data`] — deferred. Key zeroization is out of scope (NFR6; story "Out of scope"). This is strictly less exposure than before 6.9, when the key was returned outright.
- [x] [Review][Defer] **Boot runtime concerns for Story 12.1.**
  - `load_control_data()` + `load_private_key()` are two full validate-and-repair passes, possibly from different replica snapshots.
  - `load_private_key()` must be called before the storage is moved into the blockchain.
  - The call may write flash on rp2040 (XIP / core quiescence).
  - — deferred to Story 12.1 create-story.

## What does not exist (do not assume it)

- `api.rs:973` / `:1386` (cited by `epics.md`) are gone since Story 6.18. The calls are `api/restart.rs:101` and `api/genesis.rs:350`.
- The node does not instantiate `Blockchain`, `Crypto` or a radio bridge. `core1_task` is `loop { Timer::after_secs(1) }`.
- `moonblokz-node-runtime` (AR2 / AR12) is not a crate yet. Epic 12 (Story 12.1) builds it; it is not in this story.
- `StorageTrait` has no delete and no key method. Do not add a "clear key" or zeroize API: NFR6 puts encryption out of scope, and nothing consumes it.
- `StorageTrait` has no implementor outside `moonblokz-storage`, the blockchain tests and the footprint probe (`tools/footprint/probe/src/main.rs:34`).

## Dev Notes

### Why the change is small but must be exact

- `ControlPlaneData` is a public, trait-returned type, and it is also the backends' internal round-trip unit.
  - Dropping the field without D2 would silently write zeros as the key on the next repair or `set_chain_configuration`, destroying the node identity on flash.
  - The AC2 regression test exists for exactly this, on both backends.
- Byte-identical layout is the OTA-rollback argument: an older firmware reads the newer firmware's control plane and vice versa. The layout golden test proves it.

### Code map (at `a6845b8` / `4a960fd`)

- **Storage:**
  - `lib.rs`: `ControlPlaneData` `:74-95`, `StorageTrait` `:98-339`, `load_control_data` `:338`.
  - `backend_memory.rs`: serialize `:164`, deserialize `:195-257`, repair `:259-320`, write `:322`, `init` `:336`, `set_chain_configuration` `:392`, `load_control_data` `:407`, tests from `:415`.
  - `backend_rp2040.rs`: serialize `:497`, deserialize `:529-590`, replica read/write `:593-618`, repair `:620-676`, `init` `:680`, `set_chain_configuration` `:739`, `load_control_data` `:757`, tests `:1130-1190`.
  - `conformance.rs` tests through the `MoonblokzStorage` alias.
- **Blockchain:**
  - `api/restart.rs:101` (Step 1 of the FR59 rebuild; reads `control.chain_configuration` only);
  - `api/genesis.rs:350` (`is_err()` probe only);
  - test doubles `api/tests/mod.rs:222`, `:269`;
  - fixture wrappers `api/tests/fixtures.rs:645`, `:872` (delegate; no change needed beyond compiling).
- **Footprint probe:** `tools/footprint/probe/src/main.rs:34` (`Opaque`; `load_control_data` returns `Err`).
- **Node:** `main.rs:229` (`is_err()`), provisioning `:107-175`.

### Memory and binary size (system-constraints §0)

- **RAM:** no static change.
- **Stack:** every `ControlPlaneData` temporary shrinks by `PRIVATE_KEY_SIZE` (32 B for all three schemes).
- **Flash:** one small method per backend; the blockchain's flash should be unchanged or slightly smaller.
- **No new derives.** `ControlRecord` has none. `ControlPlaneData` keeps its deliberate no-`Debug` / no-`Clone` stance (`lib.rs:84`).

### Pitfalls

- The Bash tool is zsh: run the three-scheme loops under `bash -c`.
- `cargo test -q` hides counts. Parse the full output.
- Do not "fix" the foreign storage branch, and do not rebase onto it.
- The blockchain fixture wrappers delegate `init` with a `private_key` argument. That stays: `init` is unchanged (epic AC1).

### Divergences found (report, do not resolve silently)

- `epics.md:1602` cites `api.rs:973` / `:1386`, which are stale since 6.18. Corrected in `epics.md` at create-story.
- `epics.md` AC3 (the node handoff) assumed a crypto instance the node does not have. Resolved by D3: AC3 rewritten, Epic 12 / Story 12.1 added, and the AR distribution corrected (AR12 had been assigned to E1 + E11, neither of which built it).
- `epics.md` scope says "trait"; D1 (a) puts the method off the trait.
- `moonblokz-storage/docs/prd.md` FR11 contradicts the authoritative KB FR11 / FR54 (D4).
- `moonblokz-storage-concept.md:156`, `:181` correctly say the control plane *stores* the key. Storage is unchanged, so no edit.

### Out of scope

- Key zeroization, encryption at rest (NFR6) and the plaintext-key threat model.
- Changing `init`'s signature or provisioning.
- The FR68 public-key consistency check (`crypto.public_key()` vs `local_node_id`). It belongs to the creator-side stories (8.x).
- The AR12 bridge (Epic 12).

### Project Structure Notes

- **Commits:** `feat(storage): …` / `test(storage): …` / `refactor(blockchain): …` / `docs(…): …`. Each carries a "Story 6.9 (ACn)." trailer and the Co-Authored-By line.
- **Branch:** `story-6-9-signing-key-boundary` in each touched repo.

### References

- `_bmad-output/planning-artifacts/epics.md` Story 6.9 `:1600-1622`; Epic 6 header `:1041`.
- `moonblokz-info/moonblokz-blockchain-prd.md` FR68 `:284`, FR59 `:261`, decision note `:69`.
- `moonblokz-info/moonblokz-storage-prd.md` `:16`, `:99-100`, FR11 `:340`, FR54 `:341`.
- `moonblokz-info/moonblokz-storage-algorythm.md` §C1 / §C2 `:170-190`; `moonblokz-storage-implementation.md:374-381`.
- `moonblokz-info/moonblokz-decision-register.md` DEC-117 `:280`, DEC-111 `:274`.
- `moonblokz-info/moonblokz-system-constraints.md` §0, §0.1.
- Story 6.18 (`6-18-api-module-split-child-modules-no-behaviour-change.md`): the `api/` child-module layout (DEC-266) and `api/tests/fixtures.rs`.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), dev-story 2026-11-19.

### Debug Log References

- Baselines (job scratch): storage memory 23 unit + 7 doc, rp2040 31 unit + 4 doc (3 ignored), same under all three schemes; blockchain 523 tests per scheme; Miri `init_` list 6.
- Layout golden captured at `4a960fd` with a temporary test (file backed up and restored, byte-compared): memory entry CRC32 `0x2144df1c` (2163 B), rp2040 page CRC32 `0x719d220a`; identical under `schnorr` and `bls-min-pk`.
- The first schnorr footprint run failed on a crates.io network timeout; the rerun passed.

### Implementation Plan

- D1 (a): `load_private_key(&mut self)` is an inherent method on `MemoryBackend` and `Rp2040Backend`, delegating to each backend's existing `load_primary_*_and_repair`; same replica, errors and repair as `load_control_data`.
- D2 (a): `pub(crate) struct ControlRecord { private_key, data: ControlPlaneData }` in `lib.rs`, gated on a backend feature (the no-backend build would otherwise warn about dead code). It replaces `ControlPlaneData` in every internal serialize / deserialize / repair / write path. `load_control_data` returns `record.data`.
- Red → green: the tests were written first and failed to compile, then the code was applied.

### Completion Notes List

- Create-story 2026-11-19: ultimate context engine analysis completed - comprehensive developer guide created. D1–D4 ratified the same day.
- **Storage (AC1, AC2):**
  - `ControlPlaneData` has no key, and `load_private_key()` lives on both backends.
  - ~~Layout goldens pass on both backends, so the flash bytes are unchanged.~~ *Corrected at code review:* the first memory golden pinned `CRC32(entry)`, the CRC-32 residue `0x2144DF1C`, which any valid entry yields. It was vacuous. Both goldens now pin the stored CRC field for `init` + `set_chain_configuration`: memory `0x0ac7ba57`, rp2040 `0x9145b0ec`, captured on `main`, gated on `block-size-2016`. A symmetric key / node-id offset swap fails only them.
  - New tests, 4 per backend matrix run: key survival across `set_chain_configuration` and repair, uninitialized error, layout golden (per backend), and the conformance test. Incompatible-error parity is added to the existing test, and one doc example to `MemoryBackend::load_private_key` (storage FR51).
  - Counts: memory 23 → 27 unit and 7 → 8 doc; rp2040 31 → 35 unit; all three schemes.
- **Mutation check:** zeroing the key in `set_chain_configuration`'s rewrite fails 2 tests per backend (the backend survival test and the conformance test). Files restored and byte-compared afterwards.
- **Storage gates:**
  - `check_backend_features.sh` passes; the no-backend build passes; `cargo fmt --check` passes.
  - Clippy `-D warnings`: clean for memory. rp2040 has the same 8 findings as `main` (`is_multiple_of`, `needless_range_loop`, 5 × `redundant_pattern_matching`); the set comparison shows none is new. They are pre-existing and left alone (out of scope).
  - The std example runs; the embedded example builds for `thumbv6m-none-eabi` with no code change.
- **Blockchain (AC3):**
  - Test-only change: the two doubles drop the key field.
  - Per scheme: 523 passed, with a sorted test list identical to the baseline; clippy `-D warnings` clean; fmt clean.
  - Miri `init_`: 6 passed, same list.
  - No production mention of `private_key` / `PRIVATE_KEY_SIZE`.
- **Downstream and node (AC4, AC5):** configuration, mempool and vote build. `moonblokz-node` builds per scheme with no edit (D3 (a)). The footprint probe needed no edit.
- **Footprint (AC5)**, same workspace path, before → after:
  - static RAM and blockchain flash: equal;
  - `initialize_from_storage`: −64 B;
  - `process_genesis`: −32 B;
  - node flash: −32 B;
  - no stack root grew.
  - `bls-min-pk`'s computed `core1_required` falls 71 680 → 70 656; `CORE1_STACK_SIZE` is unchanged.
  - JSON: `story-6-9-review.footprint.json`.
- **KB (AC6):**
  - storage algorithm §C1 / §C2, PRD provenance and boot journey (it contradicted FR11), architecture, implementation;
  - DEC-117 built 6.9, DEC-267, DEC-268.
  - ~~The operating model is unchanged: it already says the key is never handed over.~~ *Corrected at code review:* §7.8 (`:340`) still said "until Story 6.9". It is fixed, and the AR12 → Epic 8 restatements (DEC-254, system constraints, architecture) now say Epic 12.
  - The built-check has 3 findings (6.4 / 6.5 rows); none names 6.9.
- **PRs (drafts, against `main`, not stacked):**
  - moonblokz-storage #8 and moonblokz-blockchain #40 must merge together (path dependency);
  - moonblokz-info #85.
- **Code review (2026-11-19):** three layers; 10 patch, 4 defer, 10 dismissed. All 10 patches were applied:
  - storage commit `9e8b5f2`: goldens, repair test on a key byte, error parity, conformance asserts, `compile_fail` doctest, plaintext notice, PRD journey;
  - moonblokz-info commit: operating model, AR12 → Epic 12, register statuses, PRD journey;
  - local comment fixes in `moonblokz-node/src/main.rs` (no remote) and `tools/footprint/probe/src/main.rs` (not in git).
  - After review:
    - storage per scheme: memory 27 unit + 8 doc + 1 `compile_fail`; rp2040 36 unit + 4 doc (4 ignored) + 1 `compile_fail`; the 65536 tier: 26;
    - rp2040 clippy set unchanged from `main`;
    - blockchain schnorr 523 passed; the node builds.
  - The 4 defers are in `deferred-work.md`.

### File List

- `moonblokz-storage/src/lib.rs`
- `moonblokz-storage/src/backend_memory.rs`
- `moonblokz-storage/src/backend_rp2040.rs`
- `moonblokz-storage/src/conformance.rs`
- `moonblokz-storage/README.md`
- `moonblokz-storage/docs/prd.md`
- `moonblokz-blockchain/src/api/tests/mod.rs`
- `moonblokz-info/moonblokz-storage-algorythm.md`
- `moonblokz-info/moonblokz-storage-prd.md`
- `moonblokz-info/moonblokz-storage-architecture.md`
- `moonblokz-info/moonblokz-storage-implementation.md`
- `moonblokz-info/moonblokz-decision-register.md`
- `moonblokz-info/moonblokz-blockchain-operating-model.md` (review)
- `moonblokz-info/moonblokz-system-constraints.md` (review)
- `moonblokz-info/moonblokz-blockchain-architecture.md` (review)
- `moonblokz-node/src/main.rs` (review; comment only, local, the repo has no remote)
- `tools/footprint/probe/src/main.rs` (review; comment only, not in git)
- `_bmad-output/implementation-artifacts/deferred-work.md` (review defers)
- `story-6-9-review.footprint.json` (workspace root)
- `_bmad-output/planning-artifacts/epics.md` (create-story: Story 6.9 AC3 / scope, Epic 12 / Story 12.1, AR distribution)
- `_bmad-output/implementation-artifacts/sprint-status.yaml`

## Change Log

- 2026-11-19: Story created (create-story); D1–D4 proposed.
- 2026-11-19: D1 (a) and D2 (a) ratified by the Project Lead; D3 placement under discussion.
- 2026-11-19: D3 (a) ratified: the node handoff goes to the new Epic 12 / Story 12.1. D4 (a) applied. `epics.md` and `sprint-status.yaml` updated.
- 2026-11-19: dev-story: storage key split, tests, docs, KB; gates green under three schemes; draft PRs storage #8, blockchain #40, moonblokz-info #85. Status → review.
- 2026-11-19: code review: 10 patches applied, 4 deferred, 10 dismissed. Status → done.
