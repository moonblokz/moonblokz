# Story 5.10: Restart Equivalence — Rebuild-from-Durable-Blocks (FR59)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **Read "Ratified Decisions" before starting.** This story carries a hard, previously-unbuilt cross-crate prerequisite (exact block length recovery) and two questions no AC in `epics.md` anticipated (lazily-deleted slots resurrecting on restart; the restart outcome-arm name). All three were surfaced during story preparation and all three were ruled on by the Project Lead on 2026-09-20 before implementation began.
>
> **Baseline:** `main` at `f5b7eeb` (Story 5.9 merged). `cargo test --lib` = **197 passed / 0 failed** (measured 2026-09-20, ~89 s).

## Story

As a blockchain-module developer,
I want the FR59 `initialize_from_storage` restart path that rebuilds the entire in-memory state from the minimal durable footprint and re-runs the acquisition / reconstruction / validation spine,
so that a restarted node converges to a state semantically equivalent to a fresh reconstruction from the same blocks, with no reliance on persisted derived state.

## Acceptance Criteria

**AC1 — Exact serialized length is recoverable from block bytes alone (the prerequisite).**
`moonblokz-chain-types` gains a **structural, count-based** length recovery: `BlockView::content_length(&self) -> Option<usize>`, with a `Block::content_length()` delegate (the crate's established Owned/View delegation, `block.rs:10-12`). It walks the self-delimiting payload by declared counts and fixed item sizes — it is **never** a trailing-zero scan, because a block's real content may legitimately end in zero bytes. Per payload type:

| Type | Rule | Constants |
|---|---|---|
| 1 transaction | `HEADER_SIZE + 2 + Σ transaction_size(tx_i)` over the declared `transaction_count: u16` | `transaction.rs:807` `transaction_size`; `NODE_TRANSFER_SIZE = 101` `:30`, `REGISTRATION_SIZE = 189` `:33`, complex = `5 + 2 + Σ inputs + Σ outputs` with `UTXO_INPUT_SIZE = 98` `:36`, `BALANCE_INPUT_SIZE = 89` `:37`, `UTXO_OUTPUT_SIZE = 41` `:40`, `BALANCE_OUTPUT_SIZE = 13` `:41` |
| 2 balance | `HEADER_SIZE + BALANCE_HEADER_SIZE + count × NODE_INFO_SIZE` — pure arithmetic, no walk | `balance.rs:14` (`= 6`), `balance.rs:11` (`= 48`) |
| 3 chain-config | `HEADER_SIZE + content_end + SIGNATURE_SIZE`, where `content_end` comes from the per-entry walk `offset += 2 + payload[offset + 1]` | `chain_config.rs:104-129` |
| 4 approval | `Some(HEADER_SIZE)` **only when every byte after the header is zero**, else `None` — see AC1b | `block.rs:72` |

The walk returns `None` on any incoherence: a declared count that over-runs the slice, an unknown transaction/input/output discriminant, or a computed `content_end` exceeding the slice length. `None` is a refusal, never a guess.

**AC1b — The approval payload's absent format fails loudly, not silently.**
`PAYLOAD_TYPE_APPROVAL = 4` has **no wire format anywhere in the crate** — the constant at `block.rs:72` is its entire definition, Tier 1 deliberately gates nothing on it (`staged_validation.rs:256-260`), and a header-only approval block provably passes admission today (`staged_validation.rs:605`). Its length is therefore undecidable. The rule above answers `HEADER_SIZE` for the only shape that is constructible today (empty payload) and `None` the moment a non-zero payload appears. When Epic 6 (FR12/FR27) defines the approval framing, a restarted node holding an approval block will refuse to recover its length rather than silently truncate it to a header and compute a wrong hash. The zero check is a **validity assertion**, not the length source — the length is structural (`HEADER_SIZE`). A `// FR12/FR27 — Epic 6 must extend this arm when the approval payload gains a format` tag is left at the arm.

**AC2 — The durable footprint is read once, and the configuration is restored before anything consults it.**
`initialize_from_storage` reads `StorageTrait::load_control_data()` (`moonblokz-storage/src/lib.rs:291`) exactly once, obtaining `ControlPlaneData { private_key, own_node_id, init_params, chain_configuration: Option<Block> }` (`lib.rs:82-91`). When `chain_configuration` is `Some(block)`, its payload is loaded through `ChainConfigTrait::load_durable(payload)` (`moonblokz-configuration/src/lib.rs:786-788` — whose own doc already names this path: *"the startup path that finds a durable configuration in the control plane"*) **before** the block scan begins. `Option<Block>` being `Some` is the **only** durable evidence of the FR8/FR54 lock; no boolean is persisted. The control-plane block is itself returned zero-padded with no stored length, so its payload must be taken via AC1, not via `serialized_bytes().len()`.

Ordering is load-bearing in three independent ways, and all three point the same way — **configuration first**:
1. `parent_recovery_intervals()` returns `None` while unconfigured (`api.rs:3549`), so `next_parent_recovery_call()` answers `NextCall::Idle` (`api.rs:2916-2918`) and the restarted node would schedule no recovery until its first admission.
2. `enforceable_block_size_limit()` (`api.rs:3525`) answers the structural ceiling until a lock exists; restoring the lock first makes the FR9 re-evaluation meaningful.
3. Story 5.9's recorded concern (below) turns on exactly this ordering.

**AC3 — The block-tree is rebuilt at durable indices, structurally, without re-admission.**
The rebuild scans `0..min(MAX_BLOCKS, storage.capacity())` — `capacity()` (`moonblokz-storage/src/lib.rs:279`) has **no caller in the blockchain crate today**; this is its first consumer. For each slot `i`:
- `Err(BlockAbsent)` → empty, skip. `Err(InvalidIndex)` → stop. `Err(IntegrityFailure)` → skip the slot and count it (reachable on rp2040 via `backend_rp2040.rs:352-368`; **never** producible by `MemoryBackend`, so tests must stub it — see AC11).
- `Ok(padded)` → recover `n = content_length()` per AC1, build the view over `&full[..n]`, and take `view.hash()` from the **trimmed** bytes.
- Insert with `BlockTable::insert_at(i, entry)` — **at the durable index `i`, never `next_free_index()`**, because `blocks[i] ⟷ storage_index = i` is a 1:1 identity (`blocks.rs:341-343`). Set `sequence`, `hash`, `len` (the recovered `n`), `payload_type`, status `Stored`, `parent_ref = NONE_REF` initially.
- `save_block` is **not** called. The bytes are already there.
- No Tier-1 re-run: every byte in a slot got there through `tier1_admit`'s storage-first ordering (`api.rs:1378`) and therefore already passed `tier1_gate`. Re-verifying N Schnorr signatures at boot buys nothing the FR6 pass does not redo for the candidate.

Parent linkage is resolved in a **second pass** after all slots are inserted, because durable slot order is not topological: for each entry, `find_parent(previous_hash, sequence)` (`blocks.rs:551`) and `resolve_parent_ref(idx, parent_idx)` (`blocks.rs:606`, which debug-asserts the current value is `NONE_REF`). This requires each block's `previous_hash`, read from the trimmed view during the first pass.

**AC4 — `chain_heads` and branch bookkeeping are rebuilt from the completed tree.**
After linkage, the `chain_heads` table is built from the tree's tips — every block that is not any retained block's parent (FR19's defining invariant). `ChainHeadsTable::recompute_head_ref_counts(blocks)` (`chain_heads.rs:870`) is a full recompute from tree edges alone, takes no `&self`, and is exactly the primitive this needs; it and `recompute_caches` (`chain_heads.rs:292`) are **private today** and must be widened to `pub(crate)` or wrapped in a new `pub(crate) fn rebuild_from_blocks(...)` in `chain_heads.rs`. Prefer the bulk rebuild over replaying `on_block_admitted` per block: the incremental path restamps `arrival_timestamp`, performs fork/extend accounting that assumes live arrival, and would make the result order-dependent.

**Arrival timestamps cannot be recovered.** `arrival_timestamp` is head-scoped (FR18) and deliberately not a `BlockEntry` field (`blocks.rs:35-48`); nothing persists it. Every rebuilt head takes `arrival_timestamp = now` (the `now` argument, currently `_now` and unused at `api.rs:1225`) and `last_request_timestamp = 0`, which `insert_head` (`chain_heads.rs:393`) already means as "immediately eligible for parent recovery". State this in the doc comment: a restarted node's FR19 recovery schedule restarts, it does not resume.

**AC5 — Lifecycle: Collecting unconditionally, then the identical FR2/FR3 spine.**
`lifecycle_phase` is set to `Collecting` **unconditionally** (it already is, from `init` at `api.rs:753`) — PRD FR59 persists no lifecycle marker. The rebuild then re-evaluates `evaluate_stopping_condition()` (`api.rs:1166`) and, on a candidate, runs the **same** acquisition loop the join path runs: `set_lifecycle_phase(Processing)` → `run_processing_pass` (`api.rs:2029`) → FR6 → Ready, or `recover_from_failed_pass` (`api.rs:1866`) → Collecting. No restart-only validation logic is written. Both primitives are already `pub(crate)`, `now`-free and PRNG-free *specifically so this story can reuse them* (`api.rs:2021-2022`, `api.rs:1758-1760`).

Two transition traps, both already documented in-source:
- `recover_from_failed_pass` debug-asserts entry from `Processing` (`api.rs:1874-1877`), and its doc names this exact future reuse. Enter it only from `Processing`.
- `Collecting→Ready` is **illegal** (`lifecycle.rs:82-90`). A restart reaching Ready must pass through `Processing`; do not imitate the genesis direct write at `api.rs:1092` (that is justified as init-time establishment of a chain the node authored itself, which is not this case).

`InitOutcome` (`api.rs:150-154`, one variant today) gains the arms its own doc already promises (`api.rs:142-147`): `ResumedReady` when the spine reaches Ready, **`ResumedCollecting`** when the rebuild completed but no candidate qualified (renamed from the epics text's `ResumedProcessing` per ratified Decision 3 — the node is in Collecting, and the arm must not claim otherwise), and `Rejected(RestartRejectReason)` per AC11. The returned `NextCall` is `next_parent_recovery_call()` (`api.rs:2915`), which is meaningful only because AC2 restored the configuration first.

**AC6 — Mempool empty, intake suspended.**
The mempool is not durable (FR30) and is not reconstructed; it is empty on restart. Intake is suspended for the whole rebuild flow — satisfied structurally by the synchronous single-threaded model, and stated as an explicit contract in the method's doc comment so the radio/local-interface callers may rely on it independently of any future scheduling reorganization (FR59 states it for exactly that reason). No code enforces it; the doc comment *is* the deliverable here.

**AC7 — Side branches survive.**
Every retained durable block is rebuilt regardless of branch membership; no branch is collapsed, preferred, or discarded during the rebuild. The restarted node's multi-branch view matches the pre-restart view modulo the non-durable derived projection (FR20).

**AC8 — Restart equivalence, and non-resumability.**
The same durable footprint loaded by `initialize_from_storage` and the same blocks fed to a fresh node through `receive_block` reach the **same** active chain, the same `node_info` projection, and the same `chain_heads` set — modulo the two quantities that are provably unrecoverable and are asserted as such rather than papered over: head `arrival_timestamp` (AC4) and `last_request_timestamp`. The restart pass is **not resumable**: an interrupted restart re-runs cleanly from the durable footprint, because no partial derived state was ever written (FR3's closing rule, FR63/NFR5).

**AC9 — Lazily-deleted slots: the rebuild admits every readable slot, and says so.**
`StorageTrait` has **no delete** (six methods only). Deletion is slot release: `BlockTable::delete` (`blocks.rs:782`) frees the in-memory slot and the durable bytes survive until the next `save_block(i, …)` overwrites them (`blocks.rs:772-781`, `api.rs:3128-3131`, ratified Story 4.4). A restart scan therefore **resurrects blocks that FR5 recovery, FR19 eviction, or FR8 mismatch-cleanup deleted in the previous session**.

The rebuilt tree admits them, deliberately: the durable footprint is *what is readable*, storage cannot distinguish released from live, and every deletion driver is deterministic and re-derivable — the FR3/FR6 pass re-condemns an invalid block, the FR8 lock re-runs its mismatch cleanup (`delete_mismatching_chain_config_blocks`, `api.rs:1582`) and `reevaluate_retained_blocks_against_lock` (`api.rs:3227`), and FR19 eviction re-fires under capacity pressure. Convergence is therefore preserved; what is *not* preserved is a claim that the boot tree equals the pre-shutdown tree. A test must pin this: delete a block, restart, assert it returns, and assert the node still converges to the same active chain.

**AC10 — Replay determinism (FR63 / NFR5 / NFR18).**
The rebuild is a pure function of the durable footprint: same slots ⇒ same tree, same `chain_heads`, same candidate selection, same phase trace. The scan order is ascending slot index, and nothing in the rebuild reads the wall clock beyond the single caller-supplied `now` that stamps head arrival.

**AC11 — A corrupt or unusable store is refused, not panicked on.**
`InitOutcome::Rejected(RestartRejectReason)` covers: `load_control_data()` failing (including `ControlPlaneUninitialized`), and a store whose readable slots yield no usable tree. A slot that fails `content_length()` (AC1) or returns `IntegrityFailure` is **skipped, not fatal** — one bad slot must not cost the node its whole chain — and the count is surfaced. Architecture §3.6's precondition table already specifies restart as "`Rejected` outcome if the precondition fails; not a panic" (row 5). The `todo!()` at `api.rs:1230` is deleted.

**AC12 — The stale forward-tags are corrected as they are touched.**
Nine source comments say "Story 5.7" but mean **this** story; they predate the renumbering that inserted 5.6–5.8: `api.rs:145`, `:557`, `:1218`, `:1223`, `:1228`, `:1230`, `:1759`, `:1862`, `:1971`, `:2021`, `:2123`. Distinguish them from the *correct* 5.7 references (the configuration envelope: `intake.rs:67`, `:248`, `:453`, `api.rs:897`, `:3043`, `:3259`, `:3424`, `:7023`, `staged_validation.rs:146`). `lifecycle.rs:13-17` is the authority that restart is 5.10. Same correction in `deferred-work.md:224` (titled "Story 5.4 → Story 5.7 (FR59 restart)"), whose `api.rs:1121/839/853` citations are also stale — the current sites are `api.rs:1405`, `:1039`, `:1070`.

## Tasks / Subtasks

- [x] **Task 0 — re-validate every line reference in this story** against the working tree before starting. The references were taken at `f5b7eeb`.
- [x] **Task 1 — `content_length()` in `moonblokz-chain-types` (AC1, AC1b)** — the hard prerequisite; nothing else in this story works without it.
  - [x] Add `BlockView::content_length()` next to `len()` (`block.rs:180`) plus the `Block` delegate next to `Block::len()` (`block.rs:384`). **Name it distinctly** — `len()` on `BlockView`, `Block`, `BlockEntry` and `BlockTable` already mean four different things (slice length, owned length, exact byte length, occupied-slot count); a fifth near-synonym is a trap.
  - [x] Widen `transaction_size` (`transaction.rs:807`, private free fn) to `pub(crate)`, or add a `pub(crate) fn payload_content_len(payload: &[u8]) -> Option<usize>` beside it.
  - [x] **Refactor the chain-config walk to be padding-tolerant.** `ChainConfigBlockPayloadView::from_payload` asserts `offset + SIGNATURE_SIZE == payload.len()` (`chain_config.rs:127-129`) and therefore returns `None` on a padded read-back. Split the walk into `fn content_end(payload) -> Option<usize>`; `from_payload` keeps its exact-length assertion by wrapping it. Do **not** relax `from_payload` itself — that assertion is what makes the envelope strict, and `chain_config.rs:498-509` tests it in both directions.
  - [x] Add `Block::chain_config()` for symmetry if the delegate needs it (`block.rs:460-467` has only `transactions`/`balances`).
  - [x] Tests: a per-payload-type table; a complex tx with mixed input/output types; **a payload whose last real byte is `0x00`** (the anti-trailing-zero-scan case); `count == 0` transaction and balance payloads; a chain-config payload whose last `value` byte is zero; an over-running declared count returning `None`; and **a save-short-block / read-back / assert-byte-equality round-trip** — no such test exists in either repo today.
- [x] **Task 2 — durable footprint + configuration restore (AC2)** — `load_control_data()`, `load_durable(payload)`, ordering first. Rename `_now` to `now` at `api.rs:1225`.
- [x] **Task 3 — block-tree rebuild (AC3)** — the bounded scan, `insert_at(i, …)` at durable indices, the recovered `len`, the second linkage pass.
- [x] **Task 4 — `chain_heads` rebuild (AC4)** — widen `recompute_head_ref_counts` / `recompute_caches` or add `rebuild_from_blocks`; tip discovery; document the arrival-timestamp loss.
- [x] **Task 5 — lifecycle spine + `InitOutcome` arms (AC5, AC11)** — reuse `evaluate_stopping_condition` / `run_processing_pass` / `recover_from_failed_pass` unchanged; add `ResumedReady` / `ResumedCollecting` / `Rejected(RestartRejectReason)` (Decision 3); delete the `todo!()`. Note: **every new `Blockchain` field must be written in `init` (`api.rs:747-767`), in the `#[cfg(test)] new()` literal (`api.rs:791-807`), and asserted in `init_sets_expected_defaults` (`api.rs:3853-3886`)** — all three are compile-enforced by exhaustive destructuring. Prefer adding no field at all.
- [x] **Task 6 — the resurrection rule (AC9)** — implement as specified and pin it with the delete-restart-converge test.
- [x] **Task 7 — doc-comment contracts (AC6, AC8)** — intake suspension, non-resumability, and the two unrecoverable quantities, stated where a caller will read them.
- [x] **Task 8 — tests (AC10 + every AC above)** — see Dev Notes "Testing standards" for the restart-simulation trick and the named cases.
- [x] **Task 9 — gates** — `cargo test`, `cargo build --release`, `cargo clippy --all-targets` (0 new warnings), `cargo fmt --check`, `cargo tree -e normal | grep -iE 'embassy|alloc'` empty, and module-scoped Miri (`blocks::`, `chain_heads::`, `lifecycle::`) — mandatory if `blocks.rs`/`chain_heads.rs` change, which Task 4 does. Run the chain-types suite too (Task 1 touches it).
- [x] **Task 10 — artifact reconciliation (AC12)** — the stale story tags, `deferred-work.md:224`/`:226`, the architecture divergences in Dev Notes, and the `ResumedProcessing` → `ResumedCollecting` rename in both the epics AC (`epics.md:1061-1088`) and the `InitOutcome` doc (`api.rs:142-147`), per Decision 3.

### Review Findings

Code review run 2026-09-21 (BMAD `code-review`, three adversarial layers: Blind Hunter / Edge Case Hunter / Acceptance Auditor; the first two on a different model than the implementer). 33 raw findings, 25 after dedup: 2 decision-needed, 14 patch, 7 deferred, 2 dismissed. **Three findings were confirmed by direct execution** rather than accepted on the reviewers' word — the probes were run and then reverted (working tree verified clean).

**Decision needed — these gate two of the patches below.**

- [x] [Review][Decision] **The restored durable chain-config is locked irrevocably without re-verifying its node-#0 content signature** — `ChainConfigTrait::load_durable` runs only `accept_content` (structural acceptance); no signature check. So a restart takes the **irrevocable** FR8/FR54 lock from the control plane on trust, while the *revocable* tentative path in this same story (`reestablish_tentative_chain_config`) does run the full `tier1_chain_config_block` FR7 gate before adopting. The control plane's CRC32 is documented as bit-rot detection and explicitly *not* tamper-resistance (`moonblokz-storage/src/lib.rs:72-76`), and architecture's init-parameter rule makes `node_zero_public_key` a construction parameter *"precisely so a corrupted store cannot supply a false trust anchor"*. AC2 as ratified prescribes `load_durable`, so the shipped code satisfies the AC — the AC is the weak link. **(a)** Verify the control-plane block through the same state-free FR7 gate before `load_durable`, rejecting with `ChainConfigUnusable` on failure (recommended — small, closes an irrevocable-commitment hole, and removes an asymmetry that is hard to defend); **(b)** leave as ratified and record the trust assumption.
- [x] [Review][Decision] **AC9's convergence argument is false for off-chain blocks: the FR8 lock-time cleanups never run on a restart** — AC9's ratified justification for admitting resurrected blocks is that *"the FR8 lock re-runs its mismatch cleanup (`delete_mismatching_chain_config_blocks`) and `reevaluate_retained_blocks_against_lock`"*. Both have exactly one caller each (`api.rs:1923`, `:1926`), both inside `if !self.chain_config.is_durable_locked()` in `drive_dominant_chain_acquisition`. Step 2 restores the lock *before* the spine runs, so on every restart of a locked node the spine takes the `else` branch and neither fires; the FR17 intake gate is bypassed too, because the rebuild does not go through `tier1_admit`. **Proven by execution:** a validly-signed but content-mismatching chain-config block planted in a durable slot is refused by the live path and survives the restart permanently. The narrower on-candidate case *does* converge via FR3/FR6 + FR5. **(a)** Run the two cleanups once after a restart that restored a lock (recommended — it is what AC9 already promises, and otherwise mismatching config blocks and FR9-oversized blocks occupy bounded slots forever); **(b)** amend AC9 to claim convergence only for candidate-chain blocks, and record that off-chain resurrection is permanent.

**Patch — unambiguous fixes.**

- [x] [Review][Patch] **Restart destroys `missing_parent_hash`, killing FR19 parent recovery on every disconnected head** [src/chain_heads.rs `rebuild_from_blocks`] — **CONFIRMED BY EXECUTION** (live head `missing_parent_hash[0] == 0xAB`; after restart `== 0x00`). Every head is written with `missing_parent_hash: [0; 32]` and `recompute_caches(slot, blocks, NONE_REF, &[0u8; 32])`; the `Anchor::Tail` arm's `tail_idx == anchor_block_idx` can never hold with `NONE_REF`, and every sibling candidate was itself just zeroed, so the `unwrap_or` falls back to all-zeros. `select_parent_recovery` then emits `ParentRecoveryRequest` for the zero hash forever — the exact failure the crate already warns about twice (`api.rs:2161`, `:2295`). Found by the Acceptance Auditor; missed by all 13 new tests. The value is in hand: rebuild pass 2 already reads `view.previous_hash()` for precisely the blocks that become tail points. Fix: thread it through and seed each Stored head's cache with its tail-point's real `previous_hash`.
- [x] [Review][Patch] **The rebuild admits two genesis blocks; live intake admits one** [src/api.rs `rebuild_block_tree_from_storage` pass 1/pass 3] — **CONFIRMED BY EXECUTION** (`sequence-0 blocks in rebuilt tree = 2`). Pass 1 dedups on `(sequence, hash)`, so two *distinct* sequence-0 blocks both insert; the single-genesis guard lives in `tier1_admit`, which the rebuild bypasses. Pass 3 then anoints whichever has the lowest slot index, with no check that it is the one that was active. Reachable exactly via AC9 resurrection of a condemned genesis whose slot was never reused. Found independently by Blind Hunter and Edge Case Hunter. Fix: admit at most one sequence-0 block in pass 1 (first by index, matching the live first-come-wins rule), and correct the pass-3 comment.
- [x] [Review][Patch] **Three `debug_assert!`s are the only protection against a second `initialize_from_storage` call, and they compile out in release** [src/api.rs:1270, src/chain_heads.rs `rebuild_from_blocks`, src/api.rs `drive_dominant_chain_acquisition`] — `initialize_from_storage` is public with no already-initialized guard. A second call on a node with no durable config re-enters the rebuild: `insert_at`'s `is_empty_slot` assert is compiled out so occupied entries are overwritten, `rebuild_from_blocks` interleaves duplicate head entries, and the acquisition spine can run from `Ready`/`Processing` over a projection that already reflects an adopted chain. (With a durable config the second call happens to be caught, because `load_durable` refuses a re-lock — accidental, not designed.) Same class as Story 5.9's ratified finding that *"a `debug_assert!` is no protection in the release builds that actually run on the device"*. Fix: an explicit runtime guard at the top of `initialize_from_storage`.
- [x] [Review][Patch] **AC11's second `Rejected` trigger is unimplemented: a store whose every slot is unreadable reports `StartedCollecting`** [src/api.rs `initialize_from_storage`] — AC11 requires `Rejected` for *"a store whose readable slots yield no usable tree"*. `if rebuilt == 0 { return StartedCollecting }` means a node whose control plane read fine but whose every block slot is corrupt silently declares itself a fresh join and discards its whole chain — the precise outcome AC11 asked to be refused loudly. Untested in either direction.
- [x] [Review][Patch] **The mandated `IntegrityFailure` stub test was not written** [src/api.rs tests] — AC3 and the story's Testing Standards both call for it explicitly (*"never producible by `MemoryBackend`, so tests must stub it"*, with `BlockWriteFailsStorage` named as the template). The `IntegrityFailure` skip arm — the one that matters on real rp2040 hardware — is entirely unexercised, as is `durable_block_count` under it.
- [x] [Review][Patch] **The AC8 equivalence test omits both quantities AC8 names** [src/api.rs `fr59_restart_is_equivalent_to_a_fresh_node_fed_the_same_blocks`] — AC8 requires equivalence on *"the same active chain, the same `node_info` projection, and the same `chain_heads` set"*. The test compares `is_ready()`, `current_active_head()`, `blocks.len()`, `durable_content()` and two `find()` booleans over a two-block tree with no side branches and no disconnected heads. Had it compared `chain_heads`, it would have caught the `missing_parent_hash` bug above.
- [x] [Review][Patch] **The AC10 determinism test survives the feature being broken** [src/api.rs `fr59_restart_is_deterministic`] — it is one of the 5 of 13 that still pass with the exact-length trim reverted. It compares only `outcome`, `blocks.len()` and `current_active_head()`; AC10 asks for *"same tree, same `chain_heads`, same candidate selection, same phase trace"*. It would pass on a rebuild that produced a wrong-but-consistent tree.
- [x] [Review][Patch] **`rebuild_from_blocks`'s doc comment was spliced onto `insert_head`'s, deleting the latter's documentation** [src/chain_heads.rs:368-376] — **CONFIRMED by reading the file.** The new `///` block was appended with no separator, so `insert_head` is now undocumented and the FR59 doc opens with *"Insert a brand-new head entry (fork / new-stored / bootstrap)…"*. Mechanical, but it silently removed documentation.
- [x] [Review][Patch] **Three doc claims the control flow does not support** [src/api.rs `rebuild_block_tree_from_storage`, pass-3 comment, `drive_dominant_chain_acquisition`] — (i) *"the FR8 lock re-runs its mismatch cleanup"* is false on the restart path (decision 2); (ii) *"the single-genesis guard admits at most one block #0"* is false for the rebuild, the comment having been copied from `recover_from_failed_pass` where it *is* true; (iii) the *"identical acquisition / reconstruction / validation code paths"* quote is attributed to FR59 but comes from `epics.md:1075` — it is the load-bearing justification for the extraction, so a reader chasing it to the PRD will not find it. Fix all three as the code around them is touched.
- [x] [Review][Patch] **`StartedCollecting` is returned while the node already holds an irrevocable durable lock** [src/api.rs `initialize_from_storage`] — when the control plane carries a config but no blocks survive, step 2 locks and step 3 returns `StartedCollecting`, whose own doc promises a *"pure receiver"* that *"acquires the chain from the mesh"*. A durably-locked node is not that: it will reject any incoming chain-config that does not match. `ResumedCollecting` is the honest arm. (The Story 5.1 fresh-join test is unaffected — `initialized_storage` leaves `chain_configuration` `None`.)
- [x] [Review][Patch] **Surplus tips are dropped by index rather than evicted by policy** [src/chain_heads.rs `rebuild_from_blocks`] — when tips exceed `MAX_BRANCH_COUNT` the loop `break`s on `first_empty() == None`, silently dropping the highest-index tips, while the comment claims this matches `insert_head`, which performs FR19 bounded eviction *first* and only then gives up. The retained set is therefore index-biased rather than policy-selected. `select_eviction_victim` keys on lowest head sequence then lowest hash (not `branch_value`, which stays unpopulated until Epic 6), so the existing rule is available to call. Untested.
- [x] [Review][Patch] **`durable_block_count` cannot short-circuit** [src/api.rs] — `.filter(..).count()` forces a full-capacity scan although the result is only ever compared against `0`. It runs on the control-plane-unreadable path, i.e. exactly when the device has already suffered a storage fault. `.any()` is the one-line fix.
- [x] [Review][Patch] **AC1's "unknown discriminant" case is untested** [moonblokz-chain-types/src/block.rs tests] — tests cover an unknown *payload type* and an over-running count, but never an unknown transaction/input/output discriminant inside a well-framed payload (`transaction_size`'s `_ => return None` arms), which AC1 names explicitly.
- [x] [Review][Patch] **AC8's two unrecoverable quantities are documented only where no caller can see them** [src/api.rs `initialize_from_storage`] — Task 7 required them *"stated where a caller will read them"*; they appear only on `pub(crate) rebuild_from_blocks`. The public method's doc covers intake suspension, mempool emptiness and non-resumability but never says the FR19 recovery schedule restarts rather than resumes.

**Deferred — real, but not caused by this change or not actionable now.**

- [x] [Review][Defer] The rebuild sweeps durable storage up to four times per boot and `rebuild_from_blocks`'s tip discovery is O(MAX_BLOCKS²) — deferred, boot-path cost, and the `MAX_BLOCKS²` shape has precedent in `mark_subtree`.
- [x] [Review][Defer] A single bit-flip anywhere in an approval block's zero padding makes it unrecoverable, where other payload types are immune — deferred, narrow, and Epic 6 owns the approval arm.
- [x] [Review][Defer] A transient read failure in pass 2 leaves a block orphaned as a spurious head with no self-healing path — deferred, requires a read that succeeds in pass 1 and fails in pass 2.
- [x] [Review][Defer] FR59's *"flag indicating whether it has reached its final/locked form"* has no durable representation for the tentative case — deferred, inherited from the storage design, and it is the hole that forced `reestablish_tentative_chain_config`.
- [x] [Review][Defer] FR59 step (2) is unconditional in the PRD but gated on a configuration being held — deferred, consistent with Story 5.8's ratified rule; recorded as a deliberate letter-vs-spirit deviation.
- [x] [Review][Defer] `reestablish_tentative_chain_config` residuals: `accept_content` is not re-asserted over the other retained config blocks (the intake path does this), and the resurrected-tentative case is untested — deferred.
- [x] [Review][Defer] `deferred-work.md:138` still says "Story 5.7 (FR59)" and names `ResumedProcessing` — deferred, outside AC12's named scope.

**Dismissed (2):** the unchecked `view.len() as u16` cast (guarded by `const _: () = assert!(MAX_BLOCK_SIZE <= u16::MAX as usize)` at `api.rs:404` plus `BlockView::from_bytes`'s own `MAX_BLOCK_SIZE` bound, so unreachable); and the test comment asserting that Tier 1 rejects header-only type-1/2 blocks (the invariant holds — both payload views require their count field, so such a block fails Tier 1 as `MalformedPayload`).

## Ratified Decisions (Project Lead, 2026-09-20)

1. **The length-recovery prerequisite lands in this story, as Task 1 — RATIFIED.** It is a cross-crate change to `moonblokz-chain-types` that no 5.10 AC in `epics.md` mentions, and it was tagged in `deferred-work.md:224` to "Story 5.7" — a reference stale since the renumbering. It lands here because FR59 is strictly unimplementable without it (Dev Notes "Why this is blocked"), and because a separate story would either renumber 5.11/5.12 — which `deferred-work.md` explicitly warns against, having been bitten once — or append out of order behind its own consumer. The approach is the one the 2026-07-24 record already leaned to: **option (2), chain-types recomputation**, not option (1)'s storage-layer length record. The consequence to accept knowingly: this story is larger than its epic description implies, and its first task is in a different crate from its subject.
2. **A resurrected (lazily-deleted) block is admitted by the rebuild — RATIFIED.** AC9, with the convergence argument: the durable footprint is what is readable, storage cannot distinguish released from live, and every deletion driver is deterministic and re-fires. The rejected alternative is a durable tombstone, which needs `StorageTrait::delete_block` and touches the safety-critical rp2040 flash format — declined in Story 4.4 and again in Story 5.9's Dev Notes ("Do not propose `StorageTrait::delete_block`"). That prior refusal was recorded when the benefit was zero and FR59 is the first case with a real one, so this is a fresh answer rather than an inherited no. On rp2040 a tombstone is additionally awkward: the erased marker is all-`0xFF`, flash cannot flip 0→1 without a page erase, and a page holds two blocks (`backend_rp2040.rs:41`), so tombstoning one block rewrites its page-mate. **The costs being accepted:** re-validation work on every boot, and a boot tree that is not the pre-shutdown tree — which AC9 requires be stated, not glossed.
3. **The outcome arm is `ResumedCollecting`, not `ResumedProcessing` — RATIFIED.** The epics AC for this story pairs "sets `lifecycle_phase = Collecting` unconditionally" with "returns `InitOutcome::ResumedProcessing`", which would ship an enum arm contradicting the phase it reports. The name was inherited from architecture's superseded `InitRestartOutcome` (`architecture.md:474-478`), written when the phase was believed to be persisted. `ResumedReady` is unaffected. The epics wording is explicit, so the rename is recorded as an artifact correction in Task 10 rather than applied silently.

## Dev Notes

### Why this is blocked without Task 1 — read this before planning anything else

Durable backends store each block in a fixed `MAX_BLOCK_SIZE` slot, zero-padded, and record **no length** (`backend_memory.rs:346-362`, `backend_rp2040.rs:277-299`). On read-back:

- `Block::from_bytes(bytes)` sets `len: bytes.len()` (`block.rs:301-313`) — the length of the slice it was handed.
- `BlockView::len()` returns `self.bytes.len()` (`block.rs:180-182`).
- `BlockView::payload()` returns `&self.bytes[PAYLOAD_OFFSET..self.bytes.len()]` (`block.rs:235-237`).
- `MemoryBackend::read_block` hands it the **whole 2016-byte slot** (`backend_memory.rs:364-371`).

So a read-back block reports `len == 2016` and `block.hash()` computes `calculate_hash` over 2016 padded bytes — **not the block's real hash**. The tempting shortcut ("parse the padded buffer, then ask the view for its length") therefore silently produces a wrong hash for every block. It is wrong, and it is the single most likely way to get this story subtly broken.

Everything the rebuild must do depends on the true hash:
- the `(sequence, hash)` duplicate index, which is `BlockTable::find`'s linear scan (`blocks.rs:414`) — there is no auxiliary structure to build, but it is only correct if the hashes are;
- parent linkage, `find_parent(previous_hash, sequence)` (`blocks.rs:551`);
- every FR6 byte-exact check — `verify_block_creator_signature` (`api.rs:2703-2725`) zero-fills the signature field and verifies over `&preimage[..len]`, so a padded view yields the wrong preimage and the signature simply fails.

The live path never hits this because `tier1_admit` stamps `set_len(block.len())` from the **wire** bytes (`api.rs:1405`; genesis at `:1039`/`:1070`), and every trim site reads it back (`api.rs:2254`, `:2205`, `:3103`, `:3203`, `:3234`). On restart there is no entry to supply it. Note the padded-fallback arm of those trims (`_ => full.len()`) is **never exercised by any existing test** — no test in `api.rs` constructs a tree without going through admission — so there is no safety net here.

### The existing decision record

`deferred-work.md:224` is a full entry on exactly this, user-surfaced 2026-07-24, with the Project-Lead lean toward **option (2), chain-types recomputation**: *"a byte-exact `Block::content_length()` that walks the self-delimiting payload … must NOT be a trailing-zero scan — must be a structural count-based walk"*. It rejects option (1) (a storage-layer length record) as a cross-crate change to the safety-critical rp2040 flash format, and notes the send/relay path (FR26 rebroadcast, FR42 block-serve) needs exact bytes too, which is why "store the hash durably" is not an alternative. `deferred-work.md:226` is the companion open question on `u16` vs `u32` length representation — relevant to `content_length()`'s return type; `usize` internally with the existing `const _: () = assert!(MAX_BLOCK_SIZE <= u16::MAX as usize)` (`api.rs:404`) is sufficient and changes nothing.

Once `content_length()` exists, whether `BlockEntry.len` (`blocks.rs:132`) stays a live-path cache or is deleted is a genuine follow-up question. **Recommendation: keep it.** It is 2 bytes in an already-sized entry, it is on the hot read path, and `read_retained_block` (`api.rs:3100-3108`) is the single chokepoint that could be reimplemented on top of the new method later if desired. Deleting it is a separate refactor with its own regression surface.

### What already exists — do not rebuild it

| Need | Existing primitive | Location |
|---|---|---|
| Durable footprint (id, key, config block) | `StorageTrait::load_control_data` | `moonblokz-storage/src/lib.rs:291` |
| Slot count bound | `StorageTrait::capacity` | `moonblokz-storage/src/lib.rs:279` (**no caller yet**) |
| Restore the FR8 lock | `ChainConfigTrait::load_durable` | `moonblokz-configuration/src/lib.rs:786` (**tests only** today) |
| Insert at a known index | `BlockTable::insert_at` | `blocks.rs:453` |
| Parent resolution | `find_parent` + `resolve_parent_ref` | `blocks.rs:551`, `:606` |
| `(sequence, hash)` dedup | `BlockTable::find` | `blocks.rs:414` |
| `head_ref_count` full recompute from edges | `recompute_head_ref_counts` | `chain_heads.rs:870` (private) |
| Per-entry cache derivation | `recompute_caches` + `locate_anchor` | `chain_heads.rs:292`, `:242` |
| FR2 candidate selection (pure) | `evaluate_stopping_condition` | `api.rs:1166` |
| FR3 forward reconstruction | `run_processing_pass` | `api.rs:2029` |
| FR5 recovery | `recover_from_failed_pass` | `api.rs:1866` |
| Trim-a-padded-read helper | `read_retained_block` | `api.rs:3100` |
| Genesis re-anchoring loop (reusable shape) | FR5 step 4 | `api.rs:1988-1999` |
| Ready-transition sequence to mirror | acquisition loop | `api.rs:1498-1593` |

The genesis re-anchoring loop at `api.rs:1988-1999` is worth reading closely: it clears every `is_on_active_chain` / status, then re-establishes the single `sequence == 0` survivor as the active head. A rebuild needs the same establishment, and the FR5 path has already worked out the ordering.

### Ordering: Story 5.9's hand-off, confirmed

Story 5.9 recorded a concern explicitly addressed to this story:

> *On a node that already holds a configuration but has no blocks, admitting a lone genesis completes an FR2 candidate … which now names no chain-config block, so FR5 **deletes the genesis it just received**. … It becomes reachable when Story 5.10 restores a durable configuration from storage before rebuilding the block-tree, so **Story 5.10 should confirm its ordering against this**.*

**Confirmed and answered.** The hazard needs a configuration held *and* a tree that is empty-or-config-less at the moment FR2 fires. The rebuild avoids it structurally because the FR2 evaluation happens **after** the whole tree is rebuilt, not during it — the scan admits no block through `receive_block` and therefore never opens the per-admission FR2 gate (`api.rs:1475-1478`) mid-rebuild. The single FR2 evaluation at the end sees the complete tree, which carries its chain-config block if the chain has one. Do **not** implement the rebuild by feeding slots through `receive_block`: besides re-running signature checks and attempting `save_block`, it would evaluate FR2 after every block and walk straight into this.

The related deferral — *"AC3 can cost a window-anchored joiner its candidate head repeatedly when no chain-config block falls inside the window … Owning stories: 9.2 and 5.10 should each confirm their behaviour against this"* (`deferred-work.md:305`) — resolves the same way for the same reason, plus one more: a restarting node's durable set is the set it previously validated, so if it reached Ready before, its retained blocks contain the config block that let it. A node that never reached Ready is in the joiner case, which is 9.2's to answer.

### Divergences to reconcile (Task 10)

1. **`architecture.md:311-318` contradicts PRD FR59 on the central point.** It says `initialize_from_storage` *"Reads `own_node_id` + `node_zero_pk` from storage; resumes the previously persisted lifecycle phase (Processing → Ready)"*, and §3.6's table (`:452`) gives restart's precondition as *"previous lifecycle phase persisted"* and its phase-after as `Processing`. PRD FR59 (`prd.md:199`) says the opposite and says it twice: *"No separate lifecycle-state marker … is persisted"* and *"On restart the module enters collecting state unconditionally"*. The epics AC agrees with the PRD. **The PRD wins; the architecture text is stale.** Note also that `node_zero_public_key` must **not** come from storage — architecture's own init-parameter table row 1 (`:501`) rules it a construction parameter in all three init paths precisely so a corrupted store cannot supply a false trust anchor, and `init` takes it as an argument (`api.rs:729`). Fix the §3.1 and §3.6 text.
2. **`InitOutcome::ResumedProcessing` is a misnomer — renamed to `ResumedCollecting` per ratified Decision 3.** The epics AC1 for this story says the restart *"sets `lifecycle_phase = Collecting` unconditionally, returns `InitOutcome::ResumedProcessing`"* — a node in Collecting reporting that it "resumed processing". The name came from architecture's superseded `InitRestartOutcome` (`:474-478`), written when the phase was believed to be persisted. Correct the epics AC wording and the `InitOutcome` doc at `api.rs:142-147` (which also names the old arm) so the artifacts match the shipped enum.
3. **`architecture.md:292-298`'s `⚠️ INCONSISTENCY TO RECONCILE`** is still open and this story is its last Epic-5 consumer: the three-constructor model is superseded by single `init` + role-specific follow-up. Close the note.
4. **Architecture §8 row (6)** budgets the FR59 restart at ~3 KB stack via `lifecycle.restart_from_storage → reconciliation.reconstruct`. Neither function exists; `reconciliation.rs` is an 11-line stub and the spine lives in `api.rs`. Either implement in `api.rs` (consistent with where the lifecycle policy actually lives, architecture §4.2) and correct the row, or justify the move. **Recommend `api.rs`** — `run_processing_pass` and `recover_from_failed_pass` are `api.rs` methods over private fields, and reaching them from another module would mean widening the field surface for no gain.
5. **`deferred-work.md:224`** — retitle for the renumbering and refresh its three stale `api.rs` citations (AC12).
6. The storage trait's `read_block` doc says nothing about returning padded slots (`moonblokz-storage/src/lib.rs:200-203`). Worth an addendum there; it is the fact that makes this whole story necessary.

### Out of scope — documented seams, not silent gaps

- **The approval payload format** (FR12/FR27, Epic 6) — AC1b handles its absence; it does not define it.
- **A production boot caller.** Nothing constructs a `Blockchain` anywhere yet, and `moonblokz-node/src/main.rs` is stale against the current storage API (it calls `MoonBlokzStorage::new(...)` / `load_init_parameters()`, neither of which exists, and drops the parsed node id at a `// TODO: store node_id and private_key`). Wiring "read `ControlPlaneData` → build `Crypto` → build `Blockchain`" is bridge-layer work; this story delivers the library surface that wiring will call, and says so.
- **`StorageTrait::delete_block` / durable tombstones** — decision 2 above; not built.
- **Dropping `BlockEntry.len`** — a follow-up refactor, deliberately not bundled.
- **FR49 chain-config replay on window drop** → Story 9.2. **FR57 capacity-pressure eviction** → Epic 9. A rebuilt tree at capacity is Epic 9's to resolve.
- **FR60 out-of-window classification** is inert until Epic 9 — `active_snake_chain_window()` returns `Err(NotYetDerived)` even in Ready (`api.rs:3011-3018`) — so window interactions with the rebuild are latent, not live.

### Testing standards

Rust built-in harness, tests co-located in each module's `mod tests`. Deterministic inputs only; never assert on wall-clock. `#[cfg_attr(test, derive(Debug))]` for any new type needing test comparison. Chain-types `BlockError`/`BuildError` have **no** `Debug` even under test → use `.ok().expect()`. Miri module-scoped (`blocks::`, `chain_heads::`, `lifecycle::`); a whole-suite Miri run does not finish in usable time.

**The restart-simulation trick.** `MemoryBackend` is RAM-only, so "restart" means: build a node, drive it to a state, then **move the same backend value** into a freshly `init`-ed `Blockchain` and call `initialize_from_storage`. That is the only available shape and it is exactly what the equivalence test needs. `initialized_storage(private_key)` (`api.rs:3641-3650`) gives a backend whose control plane is initialized; `BlockWriteFailsStorage` (`api.rs:3601-3637`) is the template for a fault-injecting stub — copy it for a backend that returns `IntegrityFailure`, which `MemoryBackend` can never produce.

Cases worth naming explicitly: a restart that reaches Ready and one that stays Collecting (no qualifying candidate); the AC8 equivalence pair (restart vs. fresh node fed the same blocks, compared on active chain + projection + `chain_heads`); a store with a gap (slots 0, 2, 4 occupied) proving the scan is not "stop at first absent"; blocks whose durable order is **not** topological, proving the second linkage pass; a side branch surviving the restart with its fork point intact; a resurrected deleted block (AC9); an `IntegrityFailure` slot skipped without losing the chain; a block whose `content_length()` returns `None` skipped the same way; an uninitialized control plane → `Rejected`; a restart with a durable chain-config restoring the lock, and one with `chain_configuration: None`; and the determinism pair (same footprint twice ⇒ identical tree and phase trace).

### Project Structure Notes

- `moonblokz-chain-types/src/block.rs` — `content_length()` + delegate; `transaction.rs` / `balance.rs` / `chain_config.rs` — the per-type helpers and the chain-config walk split.
- `moonblokz-blockchain/src/api.rs` — the rebuild itself, the `InitOutcome` arms, `RestartRejectReason` (lifecycle policy lives in `api.rs` per architecture §4.2).
- `moonblokz-blockchain/src/chain_heads.rs` — the bulk rebuild entry point / visibility widening.
- `moonblokz-blockchain/src/blocks.rs` — likely untouched; if it changes, Miri is mandatory.
- No new crate, no new dependency. `reconciliation.rs` / `snake_chain.rs` stay stubs.

### References

- [Source: `_bmad-output/planning-artifacts/prd.md` FR59 `:199`] — the durable footprint enumeration, the unconditional collecting entry, the four rebuild steps, mempool-empty, intake suspension and its rationale, side-branch preservation, and the non-resumability rule.
- [Source: `prd.md` FR3 `:99`] — the processing pass this reuses, including its closing "not resumable … re-enters collecting per FR59" sentence; FR2 `:98` (stopping conditions); FR20 (side-branch retention); FR30 (mempool non-durable on restart); FR54 (genesis lock and the durable chain-config block); FR63 / NFR5 (determinism).
- [Source: `_bmad-output/planning-artifacts/epics.md` `:1061-1088`] — the five BDD ACs expanded above; Epic 5 intro `:759-765`.
- [Source: `_bmad-output/planning-artifacts/architecture.md` §3.1 `:311-318`, §3.6 `:444-505`, §4.2, §8 row (6) `:834`] — the init surface, the superseded three-constructor model, and the four divergences listed above.
- [Source: `5-9-chain-config-commitment-...md`] — **read the "Concern raised" section**: the ordering hand-off this story confirms, plus the FR8 lock lifecycle whose durable half this story restores.
- [Source: `5-1-lifecycle-state-machine-...md` `:138`, `:177`] — the ratified init split (`init_in_place` + a *safe* `initialize_from_storage`) and the explicit deferral of the `Resumed*` arms to this story.
- [Source: `deferred-work.md:224`] — the length-recovery dependency and the 2026-07-24 Project-Lead lean; `:226` (the `u16`/`u32` question); `:305` (the window-anchored-joiner deferral naming this story); `:138` (the init-split ratification).
- [Source: `moonblokz-chain-types/docs/block-data-structure.md:31-48`] — the normative header layout; `:191-206` the chain-config envelope framing.

## Review Resolution (2026-09-21)

Both `decision-needed` items ruled by the Project Lead and all 14 `patch` findings applied.

**Decision 1 — verify the control-plane chain-config before locking: RATIFIED (a).** The restored block now passes the same state-free `tier1_chain_config_block` FR7 gate the revocable tentative path uses, before `load_durable`, refusing as `ChainConfigUnusable`. The asymmetry the review found — the revocable path stricter than the irrevocable one — is gone. This deviates from AC2 as originally ratified, deliberately: the control plane's CRC32 is bit-rot detection and explicitly not tamper resistance, and `node_zero_public_key` is a construction parameter precisely so a corrupted store cannot supply its own trust anchor.

**Decision 2 — run the FR8 lock-time cleanups on a restart: RATIFIED (a).** `initialize_from_storage` gained a step 6 that runs `delete_mismatching_chain_config_blocks` and `reevaluate_retained_blocks_against_lock` when the lock was *restored* rather than newly taken. Without it AC9's ratified bargain was only half true: it held for candidate-chain blocks via FR3/FR6 + FR5, and failed for everything off it, which would have occupied slots in a bounded table forever.

**The two findings that should have blocked acceptance, both confirmed by execution before being accepted:**

1. **`missing_parent_hash` was destroyed by every restart** (live `0xAB…`, post-restart all-zero). Every rebuilt Stored head emitted FR19 parent-recovery requests for a hash that can never resolve — permanently. `BlockEntry` holds a block's own hash and its parent *index*, never its `previous_hash`, so the value needs a durable read that `ChainHeadsTable` cannot make; the rebuild now seeds it through the new `stored_head_tail` / `set_missing_parent_hash` pair. Caught by the Acceptance Auditor, missed by all 13 original tests — and it would have been caught by the AC8 equivalence test had that test compared `chain_heads`, as AC8 asks.
2. **The rebuild admitted two genesis blocks** (`sequence-0 blocks in rebuilt tree = 2`). Found independently by Blind Hunter and Edge Case Hunter. Pass 1 now enforces the single-genesis rule that `tier1_admit` owns, first-by-index matching the live first-come rule.

**Also fixed:** a runtime re-entry guard (`AlreadyInitialized`) replacing three release-compiled-out `debug_assert!`s; `NoUsableTree` so a damaged store is refused rather than reported as a fresh join; `ResumedCollecting` instead of `StartedCollecting` when a configuration was restored but no blocks survived; FR19-rule eviction instead of index-order dropping of surplus tips; `durable_blocks_present` short-circuiting; `insert_head`'s doc comment restored after the splice; and three false doc claims corrected (the AC9 cleanup claim, the single-genesis comment copied from `recover_from_failed_pass`, and a quote attributed to FR59 that is the epics').

**Tests added (8).** Blockchain (6): `fr59_restart_preserves_the_missing_parent_hash_of_a_stored_head`, `fr59_restart_admits_at_most_one_genesis`, `fr59_a_second_initialize_from_storage_is_refused`, `fr59_a_store_whose_every_slot_is_corrupt_is_refused` (via a new `CorruptSlotsStorage` stub — `MemoryBackend` cannot produce `IntegrityFailure`), `fr59_a_control_plane_config_failing_fr7_is_refused`, `fr59_restart_cleans_up_an_off_chain_mismatching_config_block`. Chain-types (2): the AC1 unknown transaction and complex-input discriminant refusals. The AC8 equivalence and AC10 determinism tests were strengthened to compare what their ACs actually name — `chain_heads`, the projection, the phase, and the per-slot tree.

**The first three were each confirmed to fail with their fix reverted.**

**Gates after the fixes:** blockchain `cargo test --lib` **216 passed / 0 failed** (was 210); chain-types **82 + 9 doctests** (was 80); clippy 0 warnings and `cargo fmt --check` clean in both; release builds clean; `cargo tree` free of `embassy`/`alloc`; Miri `init_` 6, `chain_heads::` 24, `blocks::` 22.

## Dev Agent Record

### Agent Model Used

Claude Opus 5 (1M context) — `claude-opus-5[1m]`, via the BMAD `dev-story` workflow, 2026-09-21.

### Debug Log References

Branch `story-5-10-restart-equivalence` in **both** `moonblokz-chain-types` and `moonblokz-blockchain` (the story spans two repos; `moonblokz-blockchain` path-depends on `../moonblokz-chain-types`, so a git worktree would have broken the dependency path and was deliberately not used).

`moonblokz-chain-types`:
- `cargo test` — **80 passed, 0 failed** (baseline on `main`: 69) + 9 doctests.
- `cargo clippy --all-targets` — **0 warnings** (baseline: 0).
- `cargo build --release`, `cargo fmt --check` — clean. `cargo tree -e normal` free of `embassy`/`alloc`.

`moonblokz-blockchain`:
- `cargo test --lib` — **210 passed, 0 failed** (baseline on `main` at `f5b7eeb`: 197).
- `cargo clippy --all-targets` — **0 warnings**.
- `cargo build --release`, `cargo fmt --check` — clean. `cargo tree -e normal` free of `embassy`/`alloc`.
- Miri: `cargo +nightly miri test init_` 6 passed; `chain_heads::` 24 passed; `blocks::` 22 passed.

**Non-vacuity check.** With the exact-length trim reverted (`exact_view` returning the padded view), **8 of the 13 new FR59 tests fail**. The prerequisite is load-bearing and the tests measure it.

### Completion Notes List

**Task 1 — the prerequisite, and why it really was one.** `Block::from_bytes` records `len: bytes.len()`, and the backends hand it the whole padded slot, so a read-back block reports `len == MAX_BLOCK_SIZE` and `hash()` covers the padding. Every restart consumer needs the true hash — the `(sequence, hash)` index, `find_parent`, and the FR6 byte-exact checks — so nothing downstream was implementable first. `BlockView::content_length()` walks the payload by declared counts and fixed item sizes and returns `None` rather than guessing. `transaction_size` was **not** widened as the task suggested; a `payload_content_len` helper was added beside it instead, which keeps the existing function's contract untouched. `Block::chain_config()` was **not** added — the conditional subtask ("if the delegate needs it") turned out not to, and adding it would have been a speculative API.

**The chain-config walk split is behaviour-neutral.** `from_payload` keeps its exact-length assertion — that strictness is what makes the envelope exact, and `chain_config.rs`'s existing padding-rejection tests still pin it in both directions; only the walk moved into `content_end`.

**AC1b — the approval hole is real and now fails loudly.** `PAYLOAD_TYPE_APPROVAL` is a bare constant with no format anywhere, and a header-only approval block passes Tier 1 today, so such a block can already be in durable storage. `content_length()` answers `HEADER_SIZE` only while the payload is entirely zero and `None` otherwise, so when Epic 6 defines the framing a restart refuses rather than silently hashing a truncated block. The arm carries an FR12/FR27 tag.

**The acquisition spine is shared, not copied (AC5).** The FR2/FR3/FR6 loop was extracted from `receive_block` into `drive_dominant_chain_acquisition`, which both callers now drive. FR59 demands the restart reuse "the identical acquisition / reconstruction / validation code paths… (no separate restart-only logic)"; sharing the body makes that true by construction rather than by review discipline. The extraction was verified behaviour-neutral on its own (197/197 green) **before** any restart code was written.

**An addition the ACs did not anticipate: FR8 tentative re-establishment.** A node that shut down before the durable lock held its configuration only tentatively, and the tentative is not persisted. The rebuild deliberately does not go through `tier1_admit`, so nothing would have re-loaded it: the restarted node would hold **no** configuration, the FR2 gate would refuse the derivation, `parent_recovery_intervals()` would answer `None` so the scheduler would sit idle, and the node could not converge until some *new* chain-config block happened to arrive. A fresh node fed the same blocks adopts one immediately — so without this, AC8's equivalence is simply false for any pre-lock node. `reestablish_tentative_chain_config` re-adopts from the retained tree through the same state-free FR7 gate the intake path uses. FR8's "the first" is arrival-ordered and a restart has lost arrival order, so the lowest durable index is used: deterministic, and sufficient for the property Story 5.9 already established is the one FR8 can actually guarantee across orderings (convergence on the same end state, not identity of the intermediate tentative).

**AC9 resurrection, as ratified.** Implemented and pinned by `fr59_restart_resurrects_a_deleted_block_and_still_converges`, which reproduces the post-deletion durable state exactly — bytes in a slot, no tree entry — and asserts both halves: the block comes back, *and* the node still converges on the same active head.

**AC11 — the reject shape.** `RestartRejectReason` carries two arms and no more: `ControlPlaneUnreadable` and `ChainConfigUnusable`. A never-initialized control plane is only an error when blocks are actually present — an empty store with no control plane is exactly what a fresh node looks like, and Story 5.1's join path had to keep working (`fr59_an_empty_store_is_a_fresh_join_even_without_a_control_plane` pins that). A slot that cannot be read or measured is skipped and not fatal, so one bad slot cannot cost the node its chain.

**AC6 is half vacuous today, stated rather than glossed.** The intake-suspension half is delivered as the documented contract FR59 asks for (the synchronous single-threaded model enforces it structurally; the doc comment is the deliverable). The mempool half has nothing to assert against: `Blockchain` has no mempool field yet — the `mempool_module` integration is Epic 7 (FR30/FR31). Nothing is reconstructed because nothing is there, which satisfies FR59 trivially; the real assertion belongs to the Epic-7 story that adds the field.

**A correction to this story's own Dev Notes.** "Testing standards" says chain-types `BlockError` has **no** `Debug` even under test, so `.ok().expect()` is required. That is wrong *inside* `moonblokz-chain-types`: `BlockError` carries `#[cfg_attr(test, derive(Debug))]` (`error.rs:14`), so within that crate's own tests `.expect()` works and clippy's `ok_expect` lint actively demands it. The rule is true only **across** the crate boundary — when `moonblokz-blockchain` compiles chain-types as a dependency, `cfg(test)` is off there. `CryptoError` and `StorageError` genuinely have no `Debug` in either position, and those call sites do need `.ok().expect()`. Both forms appear in the new tests for exactly these reasons.

**One AC not met literally, and why.** AC11 asks for the skipped-slot count to be "surfaced". It is not: surfacing it would mean carrying a counter no caller reads until Epic 11 builds the FR64 log sink, which is exactly the speculative-field addition §0 minimalism forbids. The skip sites instead carry a marked FR64 emission point, the same way `intake.rs:180-182` marks the `chain-config-mismatch-discarded` event. AC11's substantive half — skipped, not fatal — is implemented and tested. Also worth recording: AC3's "`Err(InvalidIndex)` → stop" is unreachable as written, because the scan is already bounded by `capacity()`; all read errors take the same skip path.

**Deliberate placements.** Task 1's save-short-block round-trip test lives in `moonblokz-blockchain` (`fr59_a_short_block_survives_the_storage_round_trip`), not in chain-types, because it needs a `MemoryBackend` and chain-types does not depend on storage. `rebuild_from_blocks` was added to `chain_heads.rs` rather than widening `recompute_head_ref_counts`/`recompute_caches` to `pub(crate)`: a bulk entry point keeps the table's invariants inside the module that owns them, and the incremental `on_block_admitted` path was **not** reused because it restamps arrival and does merge/fork accounting that assumes live arrival, which would have made the rebuild slot-order dependent.

**No new `Blockchain` field was added**, so the three compile-enforced construction sites (`init`, the `#[cfg(test)] new()` literal, `init_sets_expected_defaults`) needed no change. RAM delta: zero. No new crate or dependency.

### File List

Modified (`moonblokz-chain-types`, branch `story-5-10-restart-equivalence`):

- `src/block.rs` — `BlockView::content_length()` + `Block::content_length()` delegate; 11 new tests and two test helpers (`padded_slot`, `assert_recovers`, `signed_config_payload`).
- `src/transaction.rs` — `payload_content_len` beside `transaction_size`.
- `src/balance.rs` — `payload_content_len`.
- `src/chain_config.rs` — the entry walk split out of `from_payload` into the padding-tolerant `content_end`.

Modified (`moonblokz-blockchain`, branch `story-5-10-restart-equivalence`):

- `src/api.rs` — `InitOutcome::{ResumedReady, ResumedCollecting, Rejected}` and `RestartRejectReason`; the FR59 `initialize_from_storage` body; `exact_view`, `durable_block_count`, `durable_scan_limit`, `rebuild_block_tree_from_storage`, `reestablish_tentative_chain_config`; `drive_dominant_chain_acquisition` extracted from `receive_block`; 13 new tests and the `restart` / `node_ready_from_the_mesh` helpers; the eight stale "Story 5.7" restart tags corrected.
- `src/chain_heads.rs` — `rebuild_from_blocks`.

Modified (BMAD artifacts):

- `_bmad-output/planning-artifacts/architecture.md` — §3.1 restart signature and its persisted-phase claim, the §3.6 boot-mode table row, the `⚠️ INCONSISTENCY TO RECONCILE` note (closed), the superseded `InitRestartOutcome` block, and the §8 stack row's non-existent function names.
- `_bmad-output/planning-artifacts/epics.md` — Story 5.10 AC1's `ResumedProcessing` → `ResumedCollecting`.
- `_bmad-output/implementation-artifacts/deferred-work.md` — the length-recovery dependency marked resolved, its stale story number and `api.rs` citations corrected, and the `BlockEntry.len` keep/delete question answered.
- `_bmad-output/implementation-artifacts/5-10-…md` — this record.

Not modified: `src/blocks.rs` (the rebuild needed no new `BlockTable` API — `insert_at` / `find_parent` / `resolve_parent_ref` were sufficient), `src/intake.rs`, `src/staged_validation.rs`, `moonblokz-storage` (no trait change; `capacity()` gained its first caller).

## Change Log

| Date | Change |
|---|---|
| 2026-09-20 | Story created (BMAD `create-story`). Baseline `main` @ `f5b7eeb`, 197 tests green. Three items surfaced during preparation that no epics AC anticipated: the exact-length recovery prerequisite, the lazily-deleted-slot resurrection rule (AC9), and the `ResumedProcessing` misnomer. Four architecture divergences and the stale "Story 5.7" forward-tags recorded for Task 10. |
| 2026-09-20 | All three open questions ratified by the Project Lead before implementation: length recovery folds into this story as Task 1 (chain-types recomputation); resurrected deleted blocks are admitted and re-condemned deterministically; the outcome arm is `ResumedCollecting`. "Decisions needed" became "Ratified Decisions"; AC5 and divergence 2 updated accordingly. |
| 2026-09-21 | Story 5.10 implemented across two repos. `content_length()` in chain-types (the unbuilt prerequisite); `initialize_from_storage` rebuilds tree/linkage/heads from the durable footprint and drives the shared acquisition spine; FR8 durable lock restored from the control plane and the tentative re-established from the retained tree; AC9 resurrection implemented as ratified. 11 + 13 tests added (chain-types 69→80, blockchain 197→210); 8 of the 13 confirmed to fail without the length trim. All gates green in both crates, Miri included. |
| 2026-09-21 | Artifacts reconciled: five architecture divergences closed, the epics `ResumedProcessing` rename applied, the `deferred-work.md` length-recovery dependency marked resolved, and the eight stale "Story 5.7" restart tags in `api.rs` corrected. |
| 2026-09-21 | Status: ready-for-dev → review. |
| 2026-09-21 | Code review (3 adversarial layers, 2 on a different model than the implementer): 33 raw findings, 25 after dedup. Both decision-needed items ruled and all 14 patches applied; 7 deferred, 2 dismissed. Two AC violations were confirmed by execution before acceptance — a restart destroyed every Stored head's `missing_parent_hash` (killing FR19 recovery permanently) and the rebuild admitted two genesis blocks. 8 tests added, 3 confirmed to fail without their fix; AC8 and AC10 tests strengthened to assert what they cite. 216 blockchain / 82 chain-types tests green, all gates and Miri clean. |
| 2026-09-21 | **Post-review follow-up** (`88e6825`), raised by the Project Lead reading the restart-refusal states off the review page. A refused restart left the node looking fresh over a populated durable store, so a caller that ignored `Rejected(_)` kept feeding it: `next_free_index()` handed out slot 0 and `save_block` overwrote a durable block. `receive_block` now answers `Rejected(Unstorable)` until re-initialization, via a 1-byte `restart_refused` field. `AlreadyInitialized` deliberately does not set it. 3 tests added (219 total); two confirmed to fail without the guard. All gates and Miri green. |
