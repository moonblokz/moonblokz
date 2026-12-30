# Story 12.2: Node Stack Diet — Genesis Path, Storage Chain-Config RMW, Evidence Frame (NFR1; DEC-297)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **All decisions are RATIFIED (Project Lead, 2026-11-25).**
>
> - **D1:** the BLS curve crate stays at `opt-level = "z"`.
>   - A hardware experiment showed `"s"` saves 11 KB of min-pk stack but makes BLS 30–36 % slower.
>   - `opt-level = 2` costs +468 KB of flash, which is not acceptable.
> - **The targets come from our own code:**
>   - the storage chain-config write (D2);
>   - the genesis path (D4);
>   - the evidence-check frame (D5).
> - **D3:** restore exactly `MAX_NODES` 1 000 / 258 / 211.
>
> The story's sketch was then corrected by a fresh-context validation (2026-11-25), which measured with frame overrides on the 12.1 ELFs. D2 alone does not lower the Schnorr peak, because the genesis storage probe sits under the same frame. Schnorr needs D2 and D4 together.
>
> The title's "BLS Hash-to-G2" lever was dropped by D1; the story key keeps the original slug.
>
> **Baselines (2026-11-25, after Story 12.1 merged):**
>
> | Repository | `main` |
> |---|---|
> | `moonblokz-blockchain` | `2cfda7a` |
> | `moonblokz-storage` | `8117a77` |
> | `moonblokz-node-rp2040` | `c702853` |
> | `moonblokz-node-runtime` | `01a1e0b` |
> | `moonblokz-info` | `be99a7e` |
>
> - Next free register numbers: **DEC-298**, **O-048**.
> - Profiles today (DEC-297): `MAX_NODES` 800 / 240 / 95, margins 779 / 827 / 203 B, node-ELF peaks 39 880 / 50 504 / 66 152 B.

## Story

As a node-firmware developer,
I want the deepest stack paths that Story 12.1 measured on the node to shrink,
so that the RP2040 profiles return to the probe-model node counts (`MAX_NODES` 1 000 / 258 / 211) that Story 12.1 had to re-fit.

## Acceptance Criteria

**AC1 — The storage chain-config write works on bytes (D2).** `Rp2040Backend::set_chain_configuration` no longer decodes a `ControlRecord` and no longer copies the block into an owned `Block`. The contract is **the persisted bytes**, every byte of every replica's page.

- **(a) Validation, the same as today.** Each replica is classified by the rules `deserialize_control_record` applies:
  - all `0x00` or all `0xFF` → Uninitialized;
  - CRC mismatch → Corrupted;
  - version or size mismatch → Incompatible;
  - a non-zero chain-config first byte whose region fails to parse → Corrupted. Check the parse with a borrowed `BlockView::from_bytes(&region[..MAX_BLOCK_SIZE])`, with no 2 KB copy.

  **One entry validator** is shared with `deserialize_control_record`; do not write a second copy. The error priority stays Incompatible > Corrupted > Uninitialized.
- **(b) The patch.** Starting from the first valid replica's page in `page_buffer`:
  - zero the whole chain-config region `[CP_CHAIN_CONFIG_OFFSET, +MAX_BLOCK_SIZE)`;
  - copy `block.serialized_bytes()` into it;
  - zero `page[CONTROL_PLANE_ENTRY_SIZE..]`. The page tail is outside the CRC; today it is rewritten as zeros, and a byte copy would spread tail garbage to every replica;
  - recompute the CRC.

  Every replica then holds exactly what `serialize_control_record` of the decoded-and-updated record writes into a zeroed page.
- **(c) The replica scan.**
  1. Classify every replica first, into a small status array. A `BackendIo` read error on any replica still aborts.
  2. Re-read the first valid one into `page_buffer`.
  3. Refuse `ChainConfigurationAlreadySet` there.

  Today's path repairs the invalid replicas *before* that refusal. Keep it: on AlreadySet, write the unpatched valid page to the invalid replicas, then return the error.
  - **Flash writes:** each replica is written once; today an invalid replica is written twice. Only the persisted bytes are the contract.
- **(d) Errors.**
  - The `BlockView::from_bytes(block.serialized_bytes())` check that returns `BackendIo { code: 213 }` stays, and stays *after* the AlreadySet check.
  - The 211 / 212 codes from `erase_page` / `write_page` are unchanged.
- **(e) `RefCell` borrows.** Never hold `page_buffer.borrow_mut()` across a call to `read_control_record_from_replica` / `write_control_record_to_replica`: both borrow it, and a second borrow is a runtime `BorrowMutError` panic. `erase_page` / `write_page` borrow only `flash`.
- **(f) Unchanged:**
  - the 6.9 golden `control_plane_layout_matches_pre_split_bytes` and every repair test pass;
  - the memory backend (host-only) keeps its own logic.
- **New test** (E1). Compare **whole `FLASH_PAGE_SIZE` pages of every replica** against a zero-filled page passed through `serialize_control_record`. The test uses:
  - a *short* block (`HEADER_SIZE` + a small payload, like the real genesis block #1);
  - a corrupted replica 0, so the first valid replica is 1;
  - garbage written into the selected replica's page tail.

**AC2 — The genesis path's frame shrinks (D4).** `process_genesis` (inlined into the runtime's `found_chain`, an 18.6 KB frame on both the Schnorr and the min-pk peak) is restructured with **no behaviour change**.
- **Both blocks exist exactly once**, in the `GenesisBlocks` being returned. Two `#[inline(never)]` steps build them, each writing its block straight into the return value; no `Block` is copied or moved twice:
  - `genesis_block_zero` (its builder);
  - block #1 (payload, `load_tentative`, builder, `build_signed`).
- **The contract stays.** "Every check but the last runs before any storage write, and both blocks are built before either is saved." The refusal order stays:
  1. `LocalNodeIdNotZero`
  2. `KeyMismatch`
  3. `StorageNotEmpty`
  4. `StorageNotInitialized` (the storage probe)
  5. `InitialChainConfigTooLarge`
  6. `InitialChainConfigRejected` (load)
  7. `GenesisBlockExceedsBlockSizeLimit`
  8. `InitialChainConfigRejected` (derive, `abandon_genesis`)
  9. `StorageSaveFailed` (three sites)
- **Frame budgets** (validator, frame overrides on the 12.1 ELFs):
  - **min-pk:** the frames between the task poll and `build_signed` total ≤ about 12.5 KB (18 664 B today). `found_chain` at 9 000 B gives 56 488 B.
  - **Schnorr:** the residual `found_chain` frame plus the storage probe's subtree (17 176 B today: `load_control_data` 4 344 + repair 6 552 + read 4 232 + `Block::from_bytes` 2 048) ≤ about 28.4 KB above the poll.
- All genesis tests stay unchanged.

**AC2b — The evidence-check frame shrinks (D5).**
- **Where it is:** `verify_evidence_aggregate` (`api/evidence.rs`) is already `#[inline(never)]`. Its own frame is 13 408 B on the min-sig peak.
- **What it holds:**
  - `keys: [Option<PublicKey>; MAX_AGGREGATED_SIGNATURES]`, 50 × 97 B = 4 850 B. It is built in a `from_fn` temporary and then copied (a `memcpy` of 0x12f2 B in the disassembly);
  - the inlined crypto `verify_aggregated_signature`, whose `parse_sig` / `parse_key` are called from here.
- **The change:** build `keys` in place (for example `[const { None }; N]`, then fill it), with no temporary and no copy, then measure. Removing the duplicate meets min-sig's need: 980 B exactly; the 1.6 KB in Dev Notes is conservative.
- The evidence tests stay unchanged.

**AC2c — No change to any crate's optimization level (D1).** Flash grows only by the code the diet itself adds.

**AC3 — Re-fit (D3).** Run `footprint.py --scheme S` for each scheme.
- Set the board's `MAX_NODES` and the probe's `PROFILE_MAX_NODES` to **1 000 / 258 / 211**, kept in step.
- The gate holds: margin ≥ 0 and `stack_ok`.
- A scheme short of its target is reported with its measured maximum, for the Project Lead's word.
- Save the result as `story-12-2-review.footprint.json`.

**AC4 — Gates.**
- **Storage:**
  - `./run_tests.sh` (both backends × three schemes);
  - clippy with no new findings (rp2040 has 10 pre-existing; verify the baseline);
  - `cargo fmt --check`.
- **Blockchain:**
  - per-scheme `cargo test --lib`, clippy and fmt (count the baseline first);
  - Miri `init_`.
- **Runtime:** the per-scheme tests.
- **Board:** release and `stack-report` builds, and clippy, for the three schemes.
- **Footprint:** exits 0 for the three schemes (it fails on a negative margin since 12.1).
- **Mutation checks:**
  - (i) the chain-config patch at an off-by-one offset;
  - (ii) the region or tail zeroing skipped.

  Both must fail the AC1 page test. Back up and byte-compare the mutated files, and restore with a fresh mtime.

**AC5 — Hardware smoke (Project Lead).** The storage write path is safety-critical flash code, and the genesis and evidence paths are restructured. Reuse `hw-run-12-1/`, regenerated for the new `max_node_count` 1 000 / 258 / 211. For each scheme:
- node #0: provisioning → `/G_` → power-cycle → `boot: ResumedReady`;
- record the painted Core 0 high-water marks;
- record the genesis and restart times against 12.1: BLS genesis 60–85 s, BLS restart 66–72 s; 12.1 did not time the Schnorr restart. They must not regress.

AC2b's gain is static-only on hardware: a fresh genesis chain has no evidence block, so the min-sig worst path is not exercised.

**AC6 — Knowledge base** (in a `moonblokz-info` PR):
- **Decision register:**
  - DEC-298.. for D1–D5;
  - DEC-297 → "restored by 12.2", noting that D1 dropped its BLS hash-to-G2 lever.
- **Profile tables and peaks:**
  - system constraints §3.2 / §3.4;
  - architecture §7.3 / §8 / §12.2 and the §15 risk-table row (800 / 240 / 95 and the margins).
- **Storage write path:**
  - `moonblokz-storage-algorythm.md`, the `set_chain_configuration(block)` steps;
  - the storage implementation note.
- **The index profile line.**

## Decisions

**§0.1 (DEC-139) checks:**
- **Ratified principles touched:**
  - DEC-137 / DEC-254: profiles from measured peaks.
  - DEC-297: restore the counts.
  - 6.9 D2: record-level repair and writes, with byte-level "rejected for no gain".
  - The safety of the flash write path.
  - No duplicated logic: one entry validator.
- **Incremental mechanism:** none.
- **New state:** none.

**D1 — The BLS curve crate's optimization level (RATIFIED: keep `"z"`).**
- **Per-package `bls12_381` override, node-ELF peaks and `.text`** (create-story):

  | Opt-level | min-pk peak | min-pk `.text` | min-sig peak | min-sig `.text` |
  |---|---:|---:|---:|---:|
  | `"z"` (kept) | 66 152 B | 198 840 B | 50 504 B | 196 952 B |
  | `"s"` | 55 156 B | 332 432 B | 45 004 B | 309 280 B |
  | `2` | 57 256 B | 667 132 B | — | — |

- **Hardware, min-pk at `"s"`** (`hw-run-12-1/results.md`):
  - genesis peak 55 204 B against 66 200 B;
  - genesis about 110 s against 82 s;
  - restart 98 s against 72 s.

  That is 30–36 % slower BLS.
- **Rejected:**
  - `"s"`: the speed loss lands on every BLS signature and evidence verification.
  - `opt-level = 2`: +468 KB of flash (Project Lead).
  - A `bls12_381` fork: it means maintaining audited curve code.

**D2 — The storage chain-config write (RATIFIED: byte-level, AC1).**
- **The path:** `set_chain_configuration`'s record-level read-modify-write is 17 232 B:

  | Frame | Size |
  |---|---:|
  | trait forward | 4 352 B |
  | `load_primary_control_record_and_repair` | 6 552 B |
  | `read_control_record_from_replica` | 4 232 B |
  | `Block::from_bytes` | 2 048 B |

- **Where it sits:**
  - on Schnorr's genesis path (under `found_chain`);
  - statically on the restart path: restore → acquisition → `commit_durable_chain_config` (6 112 B) → `set_chain_configuration`, 28 120 B above the poll (32 152 B in total).

  That restart edge does not execute on node #0, because Step 2 of the restart restores the lock first.
- **Alone it gains nothing:** the genesis storage probe `load_control_data` (17 176 B) sits under the same `found_chain` frame, so D2 alone measures 39 872 B. Schnorr is restored by **D2 + D4 together**: D2 plus a `found_chain` of about 8 KB measures 29 448 B.
- **6.9 D2(b) is reversed for the write path only.** It held when the rewrite had no gain.
- **Further headroom, not needed for the targets:** taking the probe and the restart `load_control_data` byte-level too (all of 6.9 D2(b)) needs the Project Lead's word (O-048 if raised).
- **Rejected:** record-level with out-of-line staging, which gains at most about 4–6 KB.

**D4 — The genesis path (RATIFIED; AC2).** It is needed by **Schnorr** (with D2) and **min-pk**.
- **Rejected:**
  - "Save block #0 before building block #1": it breaks the documented both-built-before-any-save contract and `GenesisBlocks`.
  - Shrinking only the runtime wrapper: the frame is `process_genesis`'s own.

**D5 — The evidence-check frame (RATIFIED; AC2b).** Remove the in-frame duplicate of `keys`.
- **Rejected:**
  - "Moving temporaries out of line": the keys must be alive across both calls, and the frame is already out of line.
  - min-sig at its measured maximum, when a frame-local fix is likely enough.

**D3 — Re-fit policy (RATIFIED: exactly 1 000 / 258 / 211).** Any surplus stays as headroom for:
- Epic 7's mempool link (estimated today at 24 883 B);
- the radio story's `receive_block` / `receive_support` roots (probe 18 660 / 10 612 B under Schnorr, before the real storage reads).

A count is chain-compatibility-relevant (DEC-228).
- **Rejected:** the largest fit per scheme.

## Tasks / Subtasks

- [x] **Task 0 — KB ratification PR:** D1–D5 in the decision register; the DEC-297 note; the storage algorithm note on the chain-config write.
- [x] **Task 1 — Storage byte-level write** (AC1).
  - [x] 1.1 Shared entry validator.
  - [x] 1.2 Classify replicas, then re-read the selected one.
  - [x] 1.3 Patch with region and tail zeroing, and recompute the CRC.
  - [x] 1.4 AlreadySet repair, then the 213 check.
  - [x] 1.5 Write all replicas.
  - [x] 1.6 Page-comparison test and the two mutants.
- [x] **Task 2 — Genesis path** (AC2, D4).
  - [x] Measure `found_chain`'s contents.
  - [x] Two in-place build steps into `GenesisBlocks`.
  - [x] Refusal order unchanged; all tests green.
- [x] **Task 2b — Evidence frame** (AC2b, D5).
  - [x] Build `keys` in place.
  - [x] Measure the frame.
- [x] **Task 3 — Re-fit** (AC3).
- [x] **Task 4 — Hardware smoke** (AC5, Project Lead).
  - [x] Regenerate `hw-run-12-1/<scheme>` (`max_node_count` 1 000 / 258 / 211) and rebuild the UF2s.
- [x] **Task 5 — KB numbers and built status** (AC6); `operating-model-built-check.py`.

### Review Findings

Code review 2026-11-25 (Blind Hunter, Edge Case Hunter, Acceptance Auditor): 1 decision-needed, 8 patch, 0 defer, 16 dismissed.

- [x] [Review][Decision] AC2 / DEC-301 "both blocks exist exactly once" is not met — `process_genesis` fills a local `Result<GenesisBlocks>` and moves it once into the caller's slot, so `found_chain` holds the value twice (8 392 B); the min-pk budget is met with ~0.2 KB to spare (8 392 + 4 096 against ~12.5 KB). The in-place build also needed a new chain-types API, `BlockBuilder::build_signed_into`. Options: accept and reword DEC-301's decision sentence; or a caller-provided slot (public API change, the genesis tests change). **Resolved (PL, 2026-11-25): accepted** — DEC-301 reworded (built once in place, moved once into the caller's slot; the caller-slot alternative recorded as rejected).
- [x] [Review][Patch] The re-read source page is never re-validated before its CRC is recomputed and written to every replica (a bad second read gets sealed under a valid CRC) [moonblokz-storage/src/backend_rp2040.rs:843]
- [x] [Review][Patch] Refusal repair copies a None region with garbage behind it as is; the record-level path wrote a zeroed region (only on the unreachable 213 branch) [moonblokz-storage/src/backend_rp2040.rs:853]
- [x] [Review][Patch] The replica classification and the Incompatible > Corrupted > Uninitialized priority are a hand copy of `load_primary_control_record_and_repair`'s loop (duplicated logic) [moonblokz-storage/src/backend_rp2040.rs:806]
- [x] [Review][Patch] Block #0 (two signatures) is now built before the cheap `InitialChainConfigTooLarge` check [moonblokz-blockchain/src/api/genesis.rs:392]
- [x] [Review][Patch] The comment claims the returned local "is the caller's slot rather than a copy of it"; measured, it is copied once [moonblokz-blockchain/src/api/genesis.rs:360]
- [x] [Review][Patch] `build_signed_into`'s "on `Err`, `out` is unchanged" is tested on the `version == 0` branch only, not `InputTooLarge` [moonblokz-chain-types/src/block.rs:2525]
- [x] [Review][Patch] The refusal-repair test does not check that the valid replicas (1, 2) were left untouched [moonblokz-storage/src/backend_rp2040.rs:1346]
- [x] [Review][Patch] Dev Agent Record peak figures for Tasks 2 / 2b are intermediate (29 632 / 57 944 / 45 936) and disagree with the final 29 608 / 57 912 / 45 928 [story file]

## Dev Notes

### Measurements (create-story and validation, node ELF, `stack_depth.py` over the task-poll roots)

**Deepest paths today:**

| Scheme | Peak | Frames |
|---|---:|---|
| Schnorr | 39 880 B | poll 4 032 + `found_chain` 18 616 + `set_chain_configuration` RMW 17 232 |
| bls-min-sig | 50 504 B | poll 4 128 + restore 4 592 + acquisition 4 744 + `verify_evidence_aggregate` 13 408 + `G2Affine::from_compressed` 18 024 |
| bls-min-pk | 66 152 B | poll 3 976 + `found_chain` 18 664 + `build_signed` 2 216 + MinPk sign 9 488 + `hash_g2` 3 224 + `map_g2` 1 408 + `map_to_curve_simple_swu` 26 288 |

**Runner-up paths, the floors once each fix lands** (validator):

| Scheme | Runner-up | Depth |
|---|---|---:|
| Schnorr | restore → evidence (k256) | 25 908 B |
| bls-min-sig | genesis | 46 720 B |
| bls-min-pk | restore → evidence → `hash_g2` | 54 912 B |

**Exact need**, from (Δnodes × per-node − today's margin) / 1.25: **7 377 / 980 / 5 963 B** (Schnorr / min-sig / min-pk). The −8 / −1.6 / −6.1 KB used elsewhere are conservative.
- Per-node costs: 50 / 114 / 66 B.
- The 1.25 factor is DEC-137's.

**Hardware (Story 12.1):** genesis peaks 37 868 / 46 768 / 66 200 B. bls-min-pk ran 48 B over its static figure, which DEC-137's 1.25 covers.

### Code map
- **`moonblokz-storage/src/backend_rp2040.rs`:**
  - `set_chain_configuration`;
  - `load_primary_control_record_and_repair`;
  - `read_control_record_from_replica` / `write_control_record_to_replica`, both of which borrow `page_buffer`;
  - `serialize_control_record` / `deserialize_control_record`;
  - the `CP_*` offsets, `CONTROL_PLANE_ENTRY_SIZE`, `CONTROL_PLANE_COUNT`;
  - the 6.9 golden `control_plane_layout_matches_pre_split_bytes`, cfg-gated, CRC `0x9145_b0ec` under block-size-2016.
- **`moonblokz-blockchain/src/api/genesis.rs`:** `process_genesis` and `genesis_block_zero`; `GenesisBlocks` is in `api/outcomes.rs`.
- **`moonblokz-blockchain/src/api/evidence.rs`:** `verify_evidence_aggregate`.
- **Profile, kept in step:** `moonblokz-node-rp2040/src/main.rs` `MAX_NODES` and `tools/footprint/probe/src/main.rs` `PROFILE_MAX_NODES`. `fit()` exits on an implausible pool overhead.

### Pitfalls
- **Byte identity is the AC1 contract.** Watch especially the region and tail zeroing.
- **`page_buffer` borrows** (AC1 (e)): the hazard is the helpers that borrow it, not the flash calls.
- **Shell loops:** zsh does not split words, so use `bash -c` for scheme loops.
- **Mutation runs:** back up and byte-compare, and restore with a fresh mtime.

### Out of scope
- The probe and restart `load_control_data` byte-level (D2's further headroom, the Project Lead's word).
- The radio roots, which are not linked until the radio story; D3 keeps headroom for them.
- The memory backend's stack (host-only).
- Any crate's optimization level (D1).

### References
- Story 12.1: Dev Agent Record, `story-12-1-review.footprint.json`, `hw-run-12-1/results.md`.
- Decision register: DEC-137, DEC-228, DEC-254, DEC-297; story 6.9 D2.
- System constraints §3.2 / §3.4; architecture §7.3 / §8 / §12.2 / §15; storage algorithm (`set_chain_configuration`).

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (claude-opus-5-5)

### Debug Log References

- Deepest-path measurements: `footprint.py --scheme S` and a node-only helper (the same `NODE_ROOTS` + `stack_depth.py`), node ELF, task-poll roots.
- Mutation runs: backup + `cmp` restore with a fresh mtime, every source restored byte-identical.

### Completion Notes List

**Task 1 — storage byte-level write (AC1, DEC-299).** `moonblokz-storage` `36b6e7c`, `6a27531`.
- One entry validator, `validate_control_entry`, shared by `deserialize_control_record` and the new `classify_control_replica` (borrows `page_buffer` alone, `#[inline(never)]`).
- `set_chain_configuration` classifies every replica, re-reads the first valid one into `page_buffer`, zeroes its tail, refuses AlreadySet then 213, patches the zeroed region, recomputes the CRC, writes every replica.
- **Each replica is written once (AC1 (c)).** A refusal (AlreadySet or 213) still repairs the invalid replicas with the valid page, then returns; on success the patched write covers them.
- A mid-write I/O failure leaves a later invalid replica invalid rather than holding the unpatched page; at least one valid replica remains either way, which the load repairs.
- Tests: `chain_config_write_matches_the_record_level_pages` (whole pages of every replica against `serialize_control_record` over a zeroed page; a short block, corrupted replica 0, garbage behind the None region byte and in the source's tail) and `chain_config_already_set_still_repairs_invalid_replicas`.
- Mutants, all killed: (i) region offset +1; (ii) tail zeroing skipped; (ii′) region zeroing skipped — it survived the first test version, since `init` leaves the region zero, so the test now plants region garbage under a recomputed CRC; refusal repair skipped; refusal repair without tail zeroing.
- Alone it moves the Schnorr peak 16 B: the peak shifts to the genesis storage probe, as validation predicted (C1).

**Task 2 — genesis path (AC2, DEC-301).** `moonblokz-blockchain` and `moonblokz-chain-types`.
- `process_genesis` keeps checks 1–4, then builds its return value with `unbuilt_genesis()` (`#[inline(never)]`, two header-only blocks) and hands `&mut GenesisBlocks` to `build_and_commit_genesis`, which holds the rest unchanged. Every path after the probe returns that one local.
- Two `#[inline(never)]` steps build the blocks in place: `genesis_block_zero(…, out)` and `genesis_block_one(…, out)` (framing, the TooLarge check, `load_tentative`, the builder).
- **New chain-types API, `BlockBuilder::build_signed_into(&self, crypto, out: &mut Block)`.** `build_signed` is now its wrapper, so there is no second copy of the logic. Without it a step frame stays ~6–8 KB (the builder passed by value, the returned `Result<Block>`, and `build_signed`'s own 2 KB `data`), and min-pk cannot reach its need. `build_signed_into` writes `out.data` directly (frame 184 B, was 2 216). Test: `build_signed_into_overwrites_a_longer_block_exactly` (the no-`fill(0)` mutant killed).
- **Deviation from "exist exactly once".** The blocks exist once in `process_genesis` and are moved once into the caller's slot on return: `found_chain` holds two `Result<GenesisBlocks>` (8 392 B). Safe Rust has no way to fill the caller's return slot through `&mut`. Rustc does not merge a borrowed local into the return place, and LLVM's alloca merge is blocked because the blocks' address escapes (`BlockView`). Measured variants: owned locals 12 368 B; assembled `GenesisBlocks` 8 424 B; the runtime matching by reference −8 B (dropped).
- Block #0 is now built before the TooLarge / load refusals. It cannot be refused, so the refusal order is unchanged; a refused genesis only spends one more signature.
- The genesis tests are unchanged; the `genesis_zero_block` fixture builds into a header-only block.
- `found_chain` 18 616 → 8 392 B (step #1 frame 4 096 B, `build_signed_into` 184 B); the final peaks are in the Task 3 table.

**Task 2b — evidence frame (AC2b, DEC-302).** `keys` built with `[const { None }; MAX_AGGREGATED_SIGNATURES]`. `verify_evidence_aggregate` 13 408 → 8 840 B; the final min-sig peak is in the Task 3 table. Evidence tests unchanged.

**Task 3 — re-fit (AC3, DEC-300).** Board `MAX_NODES` and probe `PROFILE_MAX_NODES` = 1 000 / 258 / 211 (`moonblokz-node-rp2040` `927657b`). `footprint.py --scheme S` exits 0 for all three:

| Scheme | Peak (12.1 → 12.2) | Core 0 required | Pool | Margin | Largest fit | Flash Δ (same path) |
|---|---|---:|---:|---:|---:|---:|
| Schnorr | 39 880 → 29 584 B | 36 980 | 112 984 | 3 649 B | 1 072 | +308 B |
| bls-min-sig | 50 504 → 45 928 B | 57 410 | 91 704 | 4 499 B | 297 | +852 B |
| bls-min-pk | 66 152 → 57 904 B | 72 380 | 78 376 | 2 857 B | 254 | +416 B |

- Figures after the code-review fixes (re-measured 2026-11-25; before them: 29 608 / 45 928 / 57 912 B, margins 3 619 / 4 499 / 2 847 B).
- Saved `story-12-2-review.footprint.json` (workspace root): before = 12.1's after; a same-path rebuild of main reproduced its flash byte for byte.
- AC2c: no optimization level changed. The flash growth is the diet code itself (bls-min-sig `.text` +836 B: storage byte-level write about +460 B, genesis restructure about −50 B net, the rest LTO inlining shifts).
- Deepest paths now: Schnorr genesis → storage probe (`load_control_data` subtree 17 176 B under `found_chain` 8 392 B); bls-min-sig the FR3 restore pass → evidence; bls-min-pk genesis → `build_signed_into` → MinPk sign.

**Task 4 — hardware smoke (AC5): passed on all three schemes (2026-11-25, the code-review build).** Painted Core 0 genesis 27 596 / 36 464 / 57 952 B (12.1: 37 868 / 46 768 / 66 200), restart 25 856 / 37 552 / 48 168 B (unchanged), Core 1 2 424 B; genesis 3.0 / 64.8 / 81.5 s, restart (`booting` → `ResumedReady`) 1 / 66 / 72 s, unchanged against 12.1; no WARN / ERROR in any log. bls-min-pk runs 48 B over its static figure, as in 12.1. Run unattended by `hw-run-12-1/hwsmoke.py` (`/BS`, one firmware + storage-erase UF2, `/I_`, `/G_`, `/RS` as the restart); Schnorr also by hand with a real power-cycle, the same marks. Details: `hw-run-12-1/results.md`.

Preparation: `hw-run-12-1/<scheme>/chain.cfg` now has `max_node_count` 1 000 / 258 / 211; the encoder outputs (content, node-zero.pk, signed form) are regenerated with the same keys; the stack-report UF2s are rebuilt with `build.sh`; README step 6 carries the 12.2 required / static figures and the 12.1 timings to compare.

**Task 5 — KB (AC6).** `moonblokz-info` PR #93 second commit `dc8e0cc`: the system constraints §1 / §3.2 / §3.3 / §3.4, architecture §7.3 / §7.4 / §8 / §12.2 / §15, index, DEC-300..302 built notes, DEC-254 / DEC-297 status, storage algorithm + implementation note. `operating-model-built-check.py`: 2 findings, both pre-existing rows owned by Story 6.13 (Derived Projections "Non-conflict record", Chain Switch row 3), not 12.2's, left for triage.

**Gates.**
- Storage: `./run_tests.sh` rc 0; clippy memory 0, rp2040 7 (baseline 10; none in the new code); fmt.
- chain-types: tests ×3 schemes (105 + 9 each), clippy 0, fmt.
- Blockchain: `cargo test` ×3 schemes (580 each), release, clippy 0 (the memory's "1 pre-existing" is gone), `cargo tree` dep check empty, fmt, Miri `init_` (6 passed).
- Runtime (unchanged): tests ×3 schemes (7 each).
- Board: release and `stack-report` builds and clippy (0) ×3 schemes.
- Footprint: exits 0 ×3.
- The runtime is untouched: a by-reference `match` in `found_chain` saved only 8 B and was dropped.

**Code review fixes (2026-11-25).**
- Storage `9303056`: the re-read source page is validated again (a disturbed read → `ControlPlaneCorrupted`, nothing written; `cfg(test)` flip-on-read seam in the mock, the no-re-validation mutant killed); one classifier `classify_control_replicas` shared with `load_primary_control_record_and_repair` (the priority-swap mutant killed); a `None` region written all zero on every path; the refusal-repair test checks the valid replicas stay untouched. Re-run mutants: offset, tail, region, refusal repair, priority, re-validation — all killed.
- chain-types `8a36d40`: the `InputTooLarge` refusal also leaves `out` unchanged (the check-after-fill mutant killed).
- Blockchain `9ba89fc`: `InitialChainConfigTooLarge` is checked before anything is built or signed; the return-value comment states the measured single move.
- Gates re-run: storage `run_tests.sh` rc 0, clippy rp2040 6 / memory 0; chain-types 105 + 9, clippy 0; blockchain 580 ×3, clippy 0, fmt; runtime 7 ×3; footprint exits 0 ×3.

**PRs (draft, against main, merge together):** storage #10, chain-types #12, blockchain #45, node-rp2040 #2; KB #93.

### File List

- `moonblokz-storage/src/backend_rp2040.rs`
- `moonblokz-chain-types/src/block.rs`
- `moonblokz-blockchain/src/api/genesis.rs`, `src/api/evidence.rs`, `src/api/tests/fixtures.rs`
- `moonblokz-node-rp2040/src/main.rs`, `tools/footprint/probe/src/main.rs`
- `moonblokz-info/`: `moonblokz-system-constraints.md`, `moonblokz-blockchain-architecture.md`, `moonblokz-index.md`, `moonblokz-decision-register.md`, `moonblokz-storage-algorythm.md`, `moonblokz-storage-implementation.md`
- workspace: `story-12-2-review.footprint.json`; local, not in git: `hw-run-12-1/` (`*/chain.cfg`, encoder outputs, UF2/ELF, `README.md`, `build.sh`)

## Change Log
- 2026-11-25: Created (create-story) with measurements; D1–D3 proposed.
- 2026-11-25: Decisions ratified. D1 keeps `"z"`: `"s"` measured 30–36 % slower, and `opt-level = 2` costs +468 KB. D2 (a) and D3 (a) as proposed; D4 and D5 added.
- 2026-11-25: Fresh-context validation applied:
  - C1: D2 alone is −8 B; Schnorr needs D2 + D4.
  - C2: AC2 builds both blocks in place, with no save-first.
  - C3: AC2b builds `keys` in place, removing a 4 850 B duplicate.
  - C4: stale wording removed.
  - C5: AC1 validation, zeroing, scan order and 213 placement.
  - E1–E8: the page test, the borrow hazard, the restore basis, exact targets, runner-ups, AC5 notes, the KB list, the min-pk table.
- 2026-11-25: dev-story: Tasks 0–3, 5 done; Task 4 (hardware smoke) prepared for the Project Lead. Deviations: chain-types `build_signed_into` added for the in-place build; `GenesisBlocks` is moved once into the caller's slot (8 392 B `found_chain`, the safe-Rust floor). Status → review.
- 2026-11-25: Code review: DN1 accepted (DEC-301 reworded), 8 patches applied. AC5 hardware smoke passed on all three schemes. Status → done.
