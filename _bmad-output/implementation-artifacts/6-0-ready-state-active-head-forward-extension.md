# Story 6.0: Ready-State Active-Head Forward Extension (FR9 Tier 3, FR6 incremental, FR48 wiring)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **Read "Decisions" and "What does not exist" before starting.** This story opens Epic 6 (Project Lead ruling R1, epics.md Epic 6 header). It runs **after Story 9.1 and Story 6.8**. It calls 9.1's window-advance step, tail-drop classification and binding decision, and it builds on 6.8's sequence-indexed UTXO input (ADR-016). **Do not start until both are merged.** The ACs below reconcile the `epics.md` text against the source; where they differ, this file wins. All decisions D1–D9 are ratified.
>
> **Baseline:** `moonblokz-blockchain` `main` **after the Story 9.1 and 6.8 merges**. On `1496b76` (pre-9.1) the baseline was `cargo test --lib` = 226 with clippy at 0 warnings. Re-measure on the post-9.1 `main` and record the test and warning counts in the Completion Notes.

## Story

As a blockchain-module developer,
I want every block that extends the active head to be fully validated (Tier 1–3) against the derived state. A direct extension is checked before it is stored. Any already-stored child of the head is checked once its parent becomes the head. A valid block is promoted to Active, and the active head and the `snake_chain` window advance,
so that a Ready node actually follows its chain. A direct head extension that fails is never stored. Every other Epic 6–9 story assumes this "same acceptance path".

## Acceptance Criteria

**AC1 — One per-block step, shared with FR3 (no second implementation).**
- Refactor `validate_and_derive_block` (`api.rs:2889-3232`) into a reusable per-block step that both the FR3 forward walk (`api.rs:2822-2862`) and the Ready driver call.
- Its pass-local inputs become explicit context:
  - `prev_hash`
  - the projection context (D3: pass-local in FR3, complete in Ready and genesis)
  - the UTXO scope (D4)
- The FR3 pass keeps its observable behaviour. All existing tests stay green unchanged, except tests that pin the two bugs fixed in AC2.

**AC2 — Per-block atomicity: a failed block leaves no trace (D1).**
- If the step returns `Err` for a block, `node_info`, the vote engine, every `BlockEntry.spent_bits` and the registration watermark must be byte-identical to their state before the step.
- Today checks and effects are interleaved; the full list is in Dev Notes → "Where effects precede checks today".
- Fix the two ordering bugs in passing:
  - Registration: debit at `:3088` before the `DuplicatePublicKey` check at `:3098`. Move the check first. The comment at `:3096` is false today.
  - `resolve_and_spend_utxo` (`:3374`): `let Ok(candidate) = self.storage.read_block(..) else { continue; }` turns a local read failure into `UtxoUnresolvable`, i.e. "invalid". It must surface as `ProcessingError::StorageRead` (retro §3 item 5).
- Mechanism: D1 (invertible operations; on failure the applied prefix is inverted). The vote-engine effect stays a single atomic `apply_block` call; moonblokz-vote preflights before mutating (`lib.rs:312-320`).

**AC3 — Entry point 1: direct head extension, validated before storing (D2).**
- In Ready, `receive_block` (`api.rs:1975-2028`) runs dedup, FR60, FR17 and the state-free Tier-1 gate first, unchanged. If the block's `previous_hash` then equals the hash of the block at `active_chain_head_idx`, it is a **direct head extension**, and it is decided **before anything is stored**:
  1. **Slot.** Determine the target slot first (`next_free_index`). The step writes `seed_source_idx = idx` for registrations and balance entries, so it needs the index. If the table is full, return `Unstorable` before the step.
  2. **Window gate (FR48, 9.1).** If extending would push the active chain past `W`, run 9.1's tail-drop classification for the current tail, then its binding decision for this block. Read `W` with `active_chain_length()` at the moment of use; never use the capacity.
  3. **The AC1 step**, run on the in-memory view against the live derived state. These are the full Tier 2 + Tier 3 checks with their effects.
  4. **Outcomes:**
     - **`Ok`:** store into the reserved slot (storage-first, as `tier1_admit` does). Then, all in one step:
       - `set_status(Active)` and `set_on_active_chain(true)`;
       - `active_chain_head_idx = idx`;
       - refresh the chain_heads entry (AC7);
       - if the gate said advance, call 9.1's window-advance step.

       Then run entry point 2 (AC4) for already-stored descendants.
     - **Binding `Invalid`, or step `Invalid` / `Vote(e ≠ NotParameterized)`:** the block is **not stored**. Derived state is byte-identical (D1). Return `Rejected(InvalidEvidence)`.
     - **Local failure** during the gate or the step (`StorageRead`, `Vote(NotParameterized)`): this is no evidence (FR16). The derived state is restored (D1), and the block is admitted normally as **Stored**. Entry point 2 retries it at a later admission.
     - **Save failure after a successful step:** invert the whole block with the D1 inverses and return `Unstorable`. The block is not blamed.
- Split `tier1_admit` (`api.rs:1809-1958`) so that the gate, the step and the store/insert can be sequenced like this. Keep one implementation of each part.
- No new `NextCall`; the AR4 return stays `(outcome, self.next_parent_recovery_call())`.

**AC4 — Entry point 2: continuation over already-stored children.**
- `drive_forward_extension()` runs:
  - after every Ready admission (the outcome is `AcceptedSilently` **and** the phase was `Ready` before the call; read the phase before the Collecting branch at `:2021-2026`, which can go Collecting→Ready inside the same call);
  - and after every AC3 success.
- It covers:
  - descendants stored earlier as orphans, which became children of the head once their parent arrived and was promoted (chain_heads event (ii), `chain_heads.rs:524-590`);
  - an AC3 local-failure retry.
- **Loop, at most `MAX_BLOCKS` times:**
  1. Collect the **Stored** children of `active_chain_head_idx` (an O(`MAX_BLOCKS`) `parent_ref` scan; there is no child index). Pick one by D5. No children → stop.
  2. Run the window gate as in AC3. A classification I/O error stops the loop with no mutation.
  3. Read the child (trim to `BlockEntry.len`; the pattern is at `api.rs:2836-2840`) and run the AC1 step.
  4. Act on the result:
     - **`Ok`:** promote it as in AC3, then loop.
     - **Binding `Invalid`, or step `Invalid` / `Vote(e ≠ NotParameterized)`:** the verdict is final (D2), so delete the child and its descendants (AC5), then loop.
     - **Local failure:** stop. The child stays Stored and is retried at the next admission.
- Leave a clear call point (a code comment naming Story 6.1 / FR19 event (i)) where the head's `branch_value` will be incremented. Do not add an empty function.

**AC5 — Deletion only for an already-stored head child (D2).**
- Use `delete_subtree_with_followup(child)` (`api.rs:3729-3775`). It is phase-agnostic, does no rollback and does not change the phase. It removes the child and every transitive descendant (FR9: "transitive descendant deletion").
- Afterwards:
  - the head is unchanged and stays the reattach target of its chain_heads entry;
  - no derived state was touched (D1);
  - the node stays Ready.
- Never call `recover_from_failed_pass`: it is Processing-only, wipes the projection and reverts to Collecting (`:2447-2593`).
- A direct head extension (AC3) is never deleted, because it is never stored.

**AC6 — Local failures never count against a block.**
- None of these reject or delete a block, mutate derived state, or count as evidence:
  - a storage read failure in the step or in 9.1's classification;
  - a missing vote parameterization;
  - a save failure.
- Tests:
  - An AC3 read failure (for example on a UTXO source): the block ends up Stored, the head and derived state are unchanged, and once the fault clears the next admission extends it.
  - An AC3 save failure: derived state is inverted to byte-identical, the outcome is `Unstorable`, and nothing is stored.

**AC7 — chain_heads consistency.**
- After promotion, the entry whose `head_idx` names the new active head must have current caches. Today the EXTEND step (`chain_heads.rs:343-349`) leaves `tail_or_connection_idx` pointing at the old head, and `recompute_caches` (`:292-322`) is private.
- Add one minimal `pub(crate)` entry point, consumed by the driver, that recomputes that one entry.
- Side heads forked at older active blocks are unaffected.
- After the driver runs, the `select_eviction_victim` exact-match exclusion (`:643`) protects the active tip again. Test this by extending `eviction_never_deletes_active_chain_root_after_extend` (`:1307-1346`) or adding a sibling test.

**AC8 — Genesis node gets a real projection (D6).**
- `process_genesis` (`api.rs:951-1180`) currently goes Ready with an empty `node_info` and blocks #0/#1 still `Stored` (comment `:1108-1114`). On that node every extension past #1 would fail `UnseededActor` (`:2940-2945`).
- `process_genesis` must run the AC1 step over #0 and #1 (complete context, D3/D6) and promote them to Active.
- Test: a genesis-authored node and a node that joined via the mesh (`node_ready_from_the_mesh`, `api.rs:8621`) hold identical derived state and statuses after the same extension sequence.

**AC9 — FR3 / restart / replay equivalence (FR63, NFR5, FR59).**
After node A extends its chain k blocks via the driver, all of the following must hold:
1. A fresh node B that receives the same blocks while Collecting and goes Ready through FR3 holds identical maintained projections:
   - `node_info`: keys, balances, `seed_source_idx` and the watermark;
   - vote-engine accumulated votes;
   - the spent bits of every active-chain block;
   - per-block status and `is_on_active_chain`;
   - `active_chain_head_idx` by hash.
2. `restart()` of A (`api.rs:8607`) yields the same state.
3. Running the same admission sequence twice gives identical results.

Scope it to the projections that exist. Chain-info currency beyond the watermark, FR36(c) and `seed_source_sequence` belong to 7.2 / 9.x; do not assert them.

**AC10 — Tests.**
Use `new_test_chain()` / `node_ready_from_the_mesh()` and `new_w4_chain()` (`W = 4`) for the window path. Fixtures must declare `active_chain_length` (Story 5.11 rule). Do not use `NoCrypto` (construction-only). Required tests:
1. Direct extension: k sequential children, each becoming Active and head on its own `receive_block` call; D19 `current_active_head()` advances.
2. Orphan-chain continuation: admit B (child of the missing A), then A; A is promoted at intake and B by continuation, both in the same call.
3. Sibling choice (D5): two pre-admitted children of a just-promoted block; the lower hash wins; the other stays a Stored/Connected side head.
4. Invalid direct head extension (AC3), for example `InsufficientBalance`, a `DuplicatePublicKey` with a debit earlier in the same block, or `UtxoAlreadySpent` after an earlier input:
   - the outcome is `Rejected(InvalidEvidence)`;
   - nothing is stored: no slot is used and the storage contents are unchanged;
   - the head is unchanged and derived state is byte-identical (AC2).
5. Invalid already-stored child (AC4/AC5): orphan B is stored, then its parent A arrives and is promoted, and B fails → B and its descendants are deleted, A stays the head, the node stays Ready.
6. Local-failure paths (AC6), both the I/O and the save failure.
7. Window path on W4:
   - an extension past `W` advances the tail in the same step;
   - a binding `Invalid` at intake is rejected and not stored;
   - a binding `Invalid` on a stored child deletes it;
   - a classification I/O error causes no mutation.
8. Genesis-node equivalence (AC8).
9. FR3, restart and double-run equivalence (AC9).
10. chain_heads cache and eviction protection (AC7).
11. Balance block (D9), in Ready and in FR3:
    - A matching snapshot is accepted. The listed entries leave `node_info` and votes untouched; only the block-level vote step and the creator credit apply, and the `seed_source_idx` pointers move.
    - A mismatching key, balance or `vote_count` each give `Invalid` → deletion, with derived state unchanged.
    - An entry for an unseeded node seeds it in a window-anchored FR3 pass, and is `Invalid` in Ready.
12. Complete context in Ready (D3): an extension whose creator or initializer is unseeded is `Invalid` → deleted. Today's FR3 trust zone does not apply.

Negative check: break one invariant deliberately (for example, skip one inverse in the prefix rollback, or promote before the step) and confirm a test fails. Record which one in the Completion Notes.

**AC11 — Gates and knowledge base.**
- `cargo test`, `cargo build --release`, `cargo clippy --all-targets` (0 new warnings vs the post-9.1 baseline), `cargo fmt --check`, and `cargo tree -e normal | grep -iE 'embassy|alloc'` empty.
- Miri, module-scoped: `cargo +nightly miri test init_`, `lifecycle::`, `blocks::`, and `chain_heads::` (chain_heads changes in AC7).
- KB and PRD-mirror updates per Task 7.

## Decisions

Status: all **ratified** by the Project Lead on 2026-10-10.

- **D1 — RATIFIED: atomicity through invertible operations, one logic shared with Story 6.3.**
  - **Model.** Every derived-state effect of the step is an operation with an exact inverse computed from **the block content plus the current state**. No before-images are stored. The forward and inverse functions live side by side in one place. Story 6.3 reuses the *same* inverses to undo whole committed blocks on a chain switch (E6-10: the inverses for the effects 6.0 touches move from 6.3 into 6.0; 6.3 adds the walk and the items under "Handed to 6.3").
  - **In-step failure.** If a check fails after some effects were applied, apply the inverses of the applied prefix in reverse order, including a partially applied transaction, then return `Err`. AC2's byte-identity test is the proof.
  - **Exactness preconditions (all mandatory):**
    1. **Checked arithmetic.** Every credit (receiver, complex output, creator) uses `checked_add`; overflow is `Invalid` (new `ValidationReason`). Debits are already preceded by a sufficiency check. The saturating `credit`/`debit` (`node_info.rs:127-140`) are not used by the step.
    2. **Registration and watermark (stride-1).** Node ids grow by exactly 1 per registration (`api.rs:3060-3071`). On a bounded roster the target slot `watermark + 1` is empty by construction, because the range checks keep every reference ≤ the watermark. The inverse is exact: clear the slot and set `watermark = id − 1`. A Ready projection is always bounded (D3), so this always holds in Ready. No new check is needed.
    3. **The unbounded region exists only inside the FR3 pass** (window-anchored segment before its first balance block; D3). A failure there resets the whole pass, so it needs no inverse. The FR3 stride/range gating stays as it is today.
    4. **Spent bit.** The check guarantees it was 0, so the inverse is "clear". Re-resolve it from the block content, or keep the `(block_idx, bit)` pair from the forward resolution while the step runs.
    5. **Commit tail.** Effects that no later check in the same block reads run after every fallible step, so they never need an in-step inverse:
       - `seed_source_idx` pointer moves (D9);
       - the FR3 floor `max_node_id`;
       - the FR36 creator credit (its overflow is pre-checked before the vote apply).
  - **Order inside the step:**
    1. block-level checks;
    2. per transaction: check, then invertible effects; on failure, invert the prefix;
    3. balance-block checks (D9); floor seeding of unseeded entries happens only in a non-complete FR3 projection;
    4. `vote_engine.apply_block`: the last fallible operation, and atomic;
    5. infallible commit tail.

    In Ready nothing non-invertible precedes the vote apply. moonblokz-vote is **not** changed.
  - **Handed to 6.3** (`deferred-work.md` → create-story 6.0 D1):
    - Restoring the previous `seed_source_idx` on a committed-block undo. The PRD specifies a bounded backward scan (≤ `W` by the FR50 coverage invariant) to the previous balance entry or registration of the node; 6.3 implements it.
    - `VoteEngine::undo_block` trusts the header `consumed_votes` / `consumed_votes_from_first_voted_node`, which nothing validates yet (E6-8). Close this before 6.3.
  - *Rejected:*
    - a before-image journal (a second rollback logic that 6.3 could not reuse);
    - an overlay/`BlockDelta` (a second read path);
    - a whole-`node_info` working copy (RAM).
- **D2 — RATIFIED (Project Lead, 2026-10-10): validate where the verdict is final; never store a failing head extension.**
  - **Principle.** A block's Tier 2 / Tier 3 verdict depends only on the derived state at its parent. The parent hash is fixed, and that state is deterministic. When the parent is the active head, the state is in hand and complete (D3), so the verdict is final and universal, not a local opinion.
  - **Ready intake:**
    - **Direct head extension:** all checks run *before storing* (AC3). If it fails, it is not stored: `Rejected(InvalidEvidence)`.
    - **Any other block:** only Tier 1 runs. If it fails, it is not stored (FR16, as today). If it passes, it is stored at Stored. Its Tier 2 runs at the Stored→Connected transition, and its Tier 3 at an FR23 chain switch. Failure there is a deletion with transitive descendants, because the block is already stored.
  - **Already-stored child of a new head (AC4):** its verdict is final at that point, so failure means deletion with descendants (AC5).
  - **No FR5 working-set rollback** (D1: nothing changed) and **no phase reversion** in Ready.
  - **Precedent:** the FR16 direct-active-chain-extension creator-signature exception uses the same reasoning; D2 extends it to the full Tier 2 + Tier 3 set.
  - **PRD changes (Task 7.3)** in `moonblokz-info/moonblokz-blockchain-prd.md`, which is the single source; the planning `prd.md` is a symlink to it:
    - **FR16:** the direct-extension exception covers the full Tier 2 + Tier 3 set (failure = intake-time exact evidence, not stored).
    - **FR9:**
      - Tier 3 is also evaluable for a direct head extension and for a stored child of the active head;
      - add a transition: a stored child of the active head that fails Tier 2/3 → [deleted, Invalid] with descendants;
      - Stored → Active directly for these (D7).
    - **FR5:** the working-set rollback and the return to Collecting apply to the FR3 pass only.
- **D3 — RATIFIED: a Ready projection is always complete. No persisted flags.**
  - The FR3 pass-local flags (`genesis_anchored`, `roster_bounded`, `saw_balance_block`; `api.rs:2762, 2808, 2819`) describe the *pass* and stay pass-local.
  - **Why Ready is always complete.** By the FR50 coverage invariant, every registered node has a seed source (a balance entry or its registration) inside any `W`-long window. Two consequences:
    - A window past block #0 must contain a balance entry for node #0, whose registration is in genesis #0. So every valid window-anchored segment that FR2 can promote (length ≥ `W`) contains a balance block, and the roster is bounded.
    - Every registered node is seeded by the end of the pass.
  - **Rule.** The Ready step (and `process_genesis`, D6) runs with the *complete* context:
    - the roster is bounded (range and stride checks on);
    - an unseeded creator, initializer or balance-block entry is `Invalid`; there is no trust zone.
  - No new field, no reset-site bookkeeping, and no restart caveat (5.10 restart re-derives through FR3, then Ready is complete again).
  - **Dependency, recorded in deferred-work:** FR50 coverage itself is not validated until Story 9.3. A node that became Ready on a coverage-violating (invalid) segment can stall, rejecting extensions that reference an unseeded node. This is the chain's invalidity, not a local fault.
- **D4 — RATIFIED: UTXO scope = ancestor walk, the ADR-016 resolution path.**
  - After Story 6.8 a UTXO input carries `(block_sequence, output_index)`. Replace the `marked: &[u32; MAX_BLOCKS]` parameter with a bounded `parent_ref` walk from the consuming block's parent to the block with `sequence == block_sequence`.
    - The walk is RAM-only, takes at most `W` steps, and stays within the ancestry only (FR39).
    - Then exactly one storage read, for the output's address and amount.
  - FR3 and Ready share it (one code path). In the AC3 intake path, the parent is the active head.
  - If 6.8 has already built this walk, reuse it. Do not write a second one.
  - The Ready driver needs no 2.4 KB buffer. Never hold the `read_block` copy (~2 KB) and `mark_subtree`'s buffer (deletion) at the same time: drop the block before deleting (6 KB task stack).
- **D5 — RATIFIED: interim sibling rule: lowest block hash (big-endian), RAM-only from `BlockEntry`.**
  - `epics.md`'s "first admitted" is not implementable deterministically: there is no admission order, and slots are reused (`blocks.rs:36-54`, `:524-530`).
  - Sibling choice arises only in continuation or retry; a first direct child is processed at once.
  - Story 6.1 replaces this rule with the FR22 tie-break (size → creator → hash).
- **D6 — RATIFIED: the genesis node runs the step over #0/#1 (AC8)**, in the complete context. This is consistent with PRD FR54: the genesis node enters Ready "with these two blocks as the starting active chain" with no FR3 pass, and the per-block step is not FR3. The FR54 genesis exemptions (#0 self-registration, no FR36 credit for #0/#1) already exist as `is_genesis` branches. This is one code path; special-casing node #0's trust zone is rejected.
- **D7 — RATIFIED (with D2): Stored → Active directly.**
  - Tier 2 and Tier 3 are evaluated together in one step.
    - A direct extension goes straight to Active when it is stored (AC3).
    - A stored child goes Stored → Active (AC4).
  - No Connected interim state is written.
  - This is part of the D2 FR9 amendment.
- **D8 — RATIFIED (with D2): outcome.**
  - `Rejected(InvalidEvidence)` when a direct head extension fails at intake (AC3).
  - `Unstorable` on an AC3 save failure.
  - `AcceptedSilently` for everything else that passes Tier 1, including an AC3 local failure (stored as Stored) and continuation deletions (a later effect).
  - No new `ReceiveBlockOutcome` variant. `AcceptedAndSendSupport` is 6.4.
- **D9 — RATIFIED, refined against PRD FR50: a balance block's *payload* repeats known state; it brings no new per-node information.**
  - **The rule** (PRD FR50 validation invariant; FR9 Tier 3):
    - Every NodeInfo entry is the node's state at `block.sequence − 1`, i.e. *before* this block's own effects.
    - For a seeded node, the `(balance, vote_count, public_key)` triple must be byte-equal to the derived pre-state. A disagreement is exact evidence of invalidity, so the result is `Invalid` and AC5 deletion.
    - `max_node_id` must equal the watermark. This is already enforced (`BalanceMaxNodeIdMismatch`, `api.rs:2965`).
    - For a seeded node, `seed_node` / `seed_from_balance_block` do **not** overwrite anything.
  - **Divergence fixed here.** Today's balance arm (`api.rs:2951-2977`) overwrites unconditionally and never compares, which violates FR50 in the FR3 pass as well. The same rule applies in both FR3 and Ready, in one step. The FR3 pass becomes stricter, as the PRD requires.
  - **An unseeded node's entry:**
    - In a complete projection (Ready, `process_genesis`, a genesis-anchored FR3 pass) it is `Invalid`. This follows from FR50 coverage and is not a new protocol rule (D3).
    - In a window-anchored FR3 pass, the entry seeds the node (floor seeding).
  - **The block still has effects, as every block does.** FR50: "applies the balance block's own acceptance effects … exactly as for any other block". These are:
    - the FR37 vote step: interest for all nodes and the creator reset, via the atomic `vote_engine.apply_block`;
    - the FR36(a) `mined_amount` creator credit;
    - head / status / window advance.
  - **Bookkeeping that must change.** The PRD mandates `seed_source_sequence[N] := block.sequence` for every listed node (PRD FR50 / FR35). Move `seed_source_idx` to the balance block for every listed entry, after all checks; this is infallible. It also keeps 9.1's SeedSource classification off a released slot.
  - **Not here:**
    - FR36(c) `replay_block_reward` (deferred, Epic 9);
    - completeness and canonical bonus-pack membership (9.3);
    - the `seed_source_idx` → `seed_source_sequence` representation (9.3).

## Tasks / Subtasks

- [x] **Task 1: Baseline.** Re-measure tests and clippy on `main` after the 9.1 and 6.8 merges. Read 9.1's actual API names (`snake_chain.rs`) and 6.8's UTXO resolution helper.
- [x] **Task 2: Step extraction (AC1, AC2, D1, D3, D4)**
  - [x] 2.1 Context struct holding `prev_hash` and the projection context. FR3 passes its pass-local flags; Ready and genesis pass "complete" (D3). The UTXO scope becomes an ancestor walk, and the `marked` parameter is removed.
  - [x] 2.2 Invertible operations (D1): forward and inverse per effect, side by side; prefix inversion on `Err`; checked credits plus a new overflow `ValidationReason`; commit-tail ordering. Write a unit test per inverse: `apply ∘ invert = identity` on the derived state.
  - [x] 2.3 Reorder: `DuplicatePublicKey` before the debit. Balance block per D9:
    - a seeded node must equal the pre-state; an unseeded node is seeded in a window-anchored FR3 pass and `Invalid` in a complete context;
    - then move the `seed_source_idx` pointers;
    - add the new `ValidationReason` variant(s) for the mismatch.
  - [x] 2.4 `resolve_and_spend_utxo` read failure → `StorageRead`.
- [x] **Task 3: Entry points (AC3–AC6, D2, D5, D8)**: the `tier1_admit` split and the intake head-extension path; `drive_forward_extension()` in `api.rs` (architecture §8: "the spine lives in `api.rs`").
- [x] **Task 4: Window wiring (AC4 step 2)**: call 9.1's classification, binding and advance.
- [x] **Task 5: chain_heads refresh entry point (AC7)**
- [x] **Task 6: Genesis projection (AC8, D6)**
- [x] **Task 7: Knowledge base and planning artifacts**, per `moonblokz-info/AGENTS.md` (fix every restatement in the same change)
  - [x] 7.1 `moonblokz-blockchain-algorythm.md`: Block Acceptance Pipeline step 7 (`:126-141`) and Ready phase (`:114-124`).
  - [x] 7.2 `moonblokz-blockchain-architecture.md` §4.2 module table (`:566-570`) and §8 scenario (2) (`:818`), plus the planning mirror `architecture.md` (`:841`).
  - [x] 7.3 PRD amendments in `moonblokz-info/moonblokz-blockchain-prd.md`, the single source (the planning `prd.md` is a symlink): FR16, FR9 and FR5 per D2/D7. *(Done in the KB ahead of development: moonblokz-info PR #18, 2026-10-12.)*
  - [x] 7.4 `deferred-work.md`: D19 resolved by 6.0; record the D3 dependency on FR50 coverage validation (9.3); D30 stays with 7.2 (no second caller of fee computation exists, because the step is shared, not duplicated).
  - [x] 7.5 `epics.md` Story 6.0: add a Reconciliation-notes block pointing to D1–D9 (6.0 has none yet).
  - [x] Operating model (added 2026-10-12, `moonblokz-info/AGENTS.md` "Operating Model Maintenance"): update every row of `moonblokz-blockchain-operating-model.md` that names 6.0 — delivered parts as `built (6.0)`, remaining work with its owner story — and any row whose behavior this story changed; after setting the story to `done`, `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` must report nothing naming 6.0.
- [x] **Task 10 (added 2026-10-12, Project Lead decisions; KB PRs #18, #20):**
  - [x] 10.1 A local failure inside the FR3 pass (storage read error, `Vote(NotParameterized)`) deletes nothing: discard the working set, stay in Collecting, retry on a later admission (amended FR5). Today `recover_from_failed_pass` deletes the candidate head on these.
  - [x] 10.2 Keep `Rejected(Unstorable)` for the save-failure path for now; Story 11.2 maps every radio outcome to the cause-free FR10 set (a storage failure reads as `Already-known`). Do not add new causes to radio outcomes.
- [x] **Task 8: Tests (AC10)** and the negative check.
- [x] **Task 9: Branch, PR and gates (AC11)**
  - In `moonblokz-blockchain`'s own checkout (no worktree): `git switch -c story-6-0-forward-extension main`, then a draft PR with `gh pr create --draft`.
  - Open a separate KB PR in `moonblokz-info` if it was touched.
  - `_bmad-output` is outside git; edit it in place.

### Review Findings

Code review 2026-10-18 (Blind Hunter, Edge Case Hunter, Acceptance Auditor on Fable 5.1; diff `main…story-6-0-forward-extension`).

- [x] [Review][Decision] (resolved 2026-10-19: option (a), DEC-138 — `on_block_admitted` now runs after `commit_block`, `2b02482`; test `local_vote_refusal_after_the_write_keeps_the_extension_stored`) Tier-3 vote apply runs after the durable write — an arithmetic vote refusal (`AccumulatedVoteOverflow`) stores the failing direct extension, then deletes it lazily (bytes stay in the freed slot; `on_block_admitted` may already have linked orphans / evicted a side head), contrary to AC3 / D2 "never stored". Options: (a) accept the residual, reorder so `on_block_admitted` runs only after `commit_block` succeeds (evidence path then touches no `chain_heads`), and fix the `InvalidExtension` doc; (b) add a non-mutating vote preflight to moonblokz-vote so the whole step runs before the write (changes moonblokz-vote, which D1 kept unchanged).
- [x] [Review][Patch] Registration fee credited to the creator only when the initializer is seeded — in a window-anchored pass this under-credits a seeded creator and the D9 snapshot check then rejects a valid balance block [src/api.rs `apply_transaction`, registration arm]
- [x] [Review][Patch] `amount + fee` / `price + fee` debit saturates — a self-transfer of `u64::MAX` mints the fee; use `checked_add` → `ValueOverflow` [src/api.rs `apply_transaction`]
- [x] [Review][Patch] `process_genesis` keeps the derived projection after a later storage / lock failure — reset it on every `Err` after the derivation [src/api.rs `process_genesis`]
- [x] [Review][Patch] `invert_transactions` doc overclaims committed-block undo — the commit tail (vote, creator credit, seed moves, output bits) is not inverted; state what 6.3 must add [src/api.rs `invert_transactions`]
- [x] [Review][Patch] Window gate `head.sequence() + 1 - tail.sequence()` is not saturating [src/api.rs `judge_head_extension`]
- [x] [Review][Patch] `unlink_dangling_parents` does not recompute `head_ref_count`s — run the event-(iv) follow-up with an empty delete set [src/api.rs `unlink_dangling_parents`]
- [x] [Review][Patch] Partial complex-transaction inversion untested — add a test failing a complex tx after a balance-input debit and a UTXO spend in the same tx [src/api.rs tests]
- [x] [Review][Patch] `BalanceOverflow` untested — add a test [src/api.rs tests]
- [x] [Review][Patch] `Projection` / `BlockDerivation` need not be `pub(crate)`; `apply_complex` needs `too_many_arguments` — carry the two progress counters in one argument [src/api.rs]
- [x] [Review][Patch] Balance-block `UnseededActor` arm is unreachable in a complete projection — label it as a defensive guard [src/api.rs `derive_block`]
- [x] [Review][Patch] Orphan-continuation test should also pin the `chain_heads` count (no zombie entry for the intermediate block) [src/api.rs tests]
- [x] [Review][Defer] Complex-transaction balance inputs are debited without a signature check [src/api.rs `apply_complex`] — deferred, pre-existing; owned by 7.1 (DEC-010)
- [x] [Review][Defer] A permanently unreadable block inside the dominant candidate makes every admission re-run the pass with no progress [src/api.rs `recover_from_failed_pass`] — deferred, consequence of DEC-037 / DEC-134
- [x] [Review][Defer] `MissingBlock` in Ready is a local failure with no repair path (`unlink_dangling_parents` runs only from FR5) [src/api.rs `is_evidence`] — deferred, index defects are unreachable by design
- [x] [Review][Defer] `drive_past_w`'s window-anchored W4 fixture violates FR50 coverage, so its Ready projection seeds only node #0 [src/api.rs tests] — deferred, 9.3

## What does not exist (do not assume it)

- **No Ready-state extension at all** (D19). `active_chain_head_idx` is written only at genesis, at `tier1_admit`'s genesis branch, by `promote_candidate_active`, and at the reset sites.
- **No admitted idx is returned from intake.** `intake.rs:198` matches `Ok(_)`. The driver does not need it (AC3).
- **No Tier-2 (Connected) driver** for side blocks. It is out of scope here; deferred-work records that it has no owner. There is also no per-head "Active" flag in chain_heads. Active membership is `head_idx == active_chain_head_idx` (`chain_heads.rs:52-56`).
- **No creator-eligibility (FR38) check, no `consumed_votes` verification and no `mined_amount` bound** in FR6. Do not "extract" them: the first two belong to Epic 8 / 6.2 (E6-8); the `mined_amount` = `mining_reward` (ID 5) check belongs to Story 7.2 (added 2026-10-12).
- **No approval-payload validation.** These are placeholders at `staged_validation.rs:256-260` and `api.rs:3208-3213`; it belongs to Story 6.7 (E6-7).
- **No per-block inverse except `VoteEngine::undo_block`.** D1 builds the inverses for the `node_info` / spent-bit / watermark / registration effects, and 6.3 reuses them. The walk, and the items under D1 "Handed to 6.3", stay in 6.3.
- **No FR50 coverage validation.** It is Story 9.3. D3 relies on the invariant; it does not check it.
- **No sequence-indexed UTXO input yet.** The wire format is still `tr_hash` until Story 6.8 (prerequisite).
- **No logging crate.** Use the FR64 placeholder-comment convention (`intake.rs:163-165`) at the promote and delete sites.
- **No admission timestamp per block**, and `NoCrypto` is construction-only.

## Dev Notes

### Where effects precede checks today (`validate_and_derive_block`)
- **Across transactions:** tx k's debits, credits, registrations, watermark changes and spent-bit flips persist when tx k+1 fails.
- **Registration:** the debit at `:3088` precedes the `DuplicatePublicKey` check at `:3098`.
- **Complex transaction:**
  - balance-input debits (`:3138`) and UTXO spent-bit flips (`:3380`) precede later inputs;
  - output credits (`:3167`) precede a later output's range check (`:3163`);
  - `InsufficientTransactionInputs` (`:3177`) comes after all of them.
- **Balance block:** watermark and roster seeding (`:2963-2976`) precede the fallible `vote_engine.apply_block` (`:3222`). In Ready, D9 makes this verification only, so the issue does not arise there; in FR3, the pass reset covers it.
- **Intra-block dependencies to preserve:**
  - a same-block duplicate key is caught because an earlier registration is already seeded (`:3093-3095`);
  - the watermark stride uses the running value;
  - a balance spent by tx 1 limits tx 2.

  D1's prefix inversion preserves all of these: effects apply in order, so later checks see them, and they are inverted only on failure.

### Existing code to reuse
- Promotion primitives: `BlockTable::set_status` (`blocks.rs:624`) and `set_on_active_chain` (`:639`), as in `promote_candidate_active` (`api.rs:3397-3414`).
- Deletion: `delete_subtree_with_followup` (`api.rs:3729-3775`). It already clears `active_chain_head_idx` / `tentative_config_block_idx` if they name a freed slot and calls `chain_heads::on_blocks_deleted`.
- Child scan pattern: `chain_heads.rs:878-884`.
- Exact-length read: `api.rs:2836-2840`.
- 9.1's API (names as merged): tail-drop classification, binding decision, window-advance/release step, `snake_chain_tail_idx`. `W` comes from `active_chain_length()` (`api.rs:4086`).
- Harness: `node_ready_from_the_mesh()` (`api.rs:8621`) and `restart()` (`:8607`).
- Block builders:
  - `chained_node_transfer_block` (`:5229`)
  - `linked_transfer_block` (`:5321`)
  - `salted_linked_block` (`:5719`), for distinct-hash siblings
  - `registration_block` (`:6180`)
  - `balance_block` (`:6382`)
  - `w4_config_anchor_block` (`:6269-6286`)
  - `new_w4_chain()` (`:5972`)

### Pitfalls the Epic 5 reviews kept finding (retro §3 item 5)
- `debug_assert!` as the only guard. Every inverse precondition (empty slot, bit was 0, no overflow) must be a real check.
- A local I/O failure charged as invalidity: `:3374` today, and 9.1's classification read.
- Index hygiene on deletion: any field naming a freed slot. `seed_source_idx` names block slots, and D9 moves it.
- Vacuous tests, and fixtures that mask defects (`mined_amount: 0`). AC2 tests must compare full derived state, not just the head.

### Memory and binary size (system-constraints §0)
- No new persistent state (D3), and D1 adds no buffer. Prefix inversion re-reads the block view already in hand.
- No new public API outside `pub(crate)`. moonblokz-vote is not changed.
- Single code path: FR3 and Ready share the step and the genesis path (D6).

### Known interim effects
- Chain-info: the step's registrations keep `max_known_node_id` current, so `REGISTERED_NODE_COUNT` (`chain_info_at_head`, `api.rs:4185`) now follows the head. Full chain-info currency is 7.2.
- No mempool removal (7.4), no branch value (6.1), no chain switch (6.3). A higher side branch is ignored until 6.2/6.3.

### Out of scope
- Chain switch (6.3)
- Branch value (6.1)
- Re-evaluation trigger (6.2)
- Support emission (6.4)
- Approval evidence (6.7)
- Mempool (7.4)
- FR35/FR36 completeness and FR36(c) (7.2 / 9.x)
- Creator-side emission (8.3)
- Pacing soft-fail / `Deferred` outcome (Epic 8)
- Deep-zone (9.7)

### Project Structure Notes
- Touches `moonblokz-blockchain`:
  - `api.rs`: step, driver, genesis;
  - `chain_heads.rs`: refresh entry point;
  - `node_info.rs`: checked credit, and a clear-slot inverse for registration.
- KB edits go to `moonblokz-info`, which has its own repo and PR.

### References
- [Source: _bmad-output/planning-artifacts/epics.md → Epic 6 header (R1, E6-10, E6-12), Story 6.0 (`:1225-1256`), 6.1 notes (`:1289-1296`), 9.1 (`:1888-1946`)]
- [Source: moonblokz-info/moonblokz-blockchain-prd.md (single PRD source; `_bmad-output/planning-artifacts/prd.md` is a symlink) → FR3, FR5, FR6, FR9 (Tier 1/2/3 and transitions), FR10, FR16, FR19, FR22, FR35, FR36, FR48, FR50, FR63, NFR5]
- [Source: _bmad-output/planning-artifacts/architecture.md §8 `:841-845`]
- [Source: _bmad-output/implementation-artifacts/9-1-snake-chain-window-mechanics-tail-drop-preservation-binding.md]
- [Source: _bmad-output/implementation-artifacts/deferred-work.md → D19 `:125/:362`, D30 `:186-190/:373`, 5.4 ratification `:196`, Tier-1 rule `:206`]
- [Source: _bmad-output/implementation-artifacts/epic-5-retro-2026-10-09.md §3, §5]
- [Source: moonblokz-info/moonblokz-system-constraints.md §0]

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`)

### Debug Log References

### Completion Notes List

- **Baseline (post-9.1/6.8/6.11 `main`, `c24bc2a`):** `cargo test --lib` 273 passed; clippy 0 warnings. **After:** 291 passed (+18), clippy 0 warnings, `fmt --check` clean, dep-graph empty, release build OK. Miri: `chain_heads::` 25, `blocks::` 23, `lifecycle::` 2, `init_` 6 — all pass.
- **Task 1:** 9.1's API used as merged: `classify_tail_drop` (no storage since 6.11; its only error is an empty tail slot), `tail_drop_binding`, `advance_snake_chain_tail`. 6.8's resolver reused; its walk was factored into `ancestor_at`, which the UTXO inverse re-resolves by. Task 2.4 (read failure → `StorageRead`) was already delivered by 6.8.
- **Task 2 (AC1, AC2, D1, D3, D4, D9):** `validate_and_derive_block` = `derive_block` (fallible half; inverts its applied prefix, newest transaction first, partial complex transactions included) + `commit_block` (atomic vote apply — on failure it inverts the derive half — then the commit tail: creator credit, D9 seed-source moves, the block's own available-UTXO bits). The split lets AC3 write the block between the halves, so a save failure never needs the vote `undo_block` (unvalidated `consumed_votes`, E6-8) or the seed-source backward scan (6.3). `Projection { complete, roster_bounded, saw_balance_block }` replaces the flags; `Projection::COMPLETE` for Ready and genesis. Credits are checked (`BalanceOverflow`); `node_info` credit/debit wrap and are exact inverses; `clear_node` inverts a registration (watermark `id − 1`); `move_seed_source` for D9. Every registration check now precedes its effects (`DuplicatePublicKey` before the debit). The fee total is checked in every transaction kind (`ValueOverflow`).
- **D9 as built:** in a complete projection every balance block needs `max_node_id == watermark` — this now includes the *first* balance block of a genesis-anchored FR3 pass (previously only later ones). An entry whose owner exceeds `max_node_id` is `NodeIdOutOfRange` (added so D1 precondition 2 — the registered slot `watermark + 1` is empty — holds after a window-anchored floor seeding). Seeded entry ≠ pre-state → `BalanceSnapshotMismatch`; unseeded → `UnseededActor` (complete) or floor seeding (non-complete). **Both strictness points were confirmed by the Project Lead on 2026-10-18 (DEC-135).**
- **Task 3 (AC3–AC6, D2, D5, D8):** `tier1_admit` now inserts the entry before the durable write and removes it on any refusal; in Ready a block whose parent is the head is judged by `judge_head_extension` (window gate, then the derive half) before the write. Invalid → `AdmitError::InvalidExtension` → `Rejected(InvalidEvidence)`, nothing stored; local → stored as Stored; save failure → derive effects inverted, `Unstorable`. After the write: `commit_block`, then `promote_head_extension` (Stored → Active, head, `refresh_head`, tail advance). `drive_forward_extension` runs after every Ready admission (`was_ready` read before the Collecting branch). Placeholders (comments) for 6.1's `branch_value` increment and the FR64 promote/delete events. **Residual:** a vote-arithmetic refusal *after* the write deletes the written block through ordinary lazy deletion (bytes stay in the freed slot); `u32` accumulated-vote overflow, practically unreachable.
- **Task 4:** the window gate fires when `S_head + 1 − S_tail ≥ W` (`W` read at use, never the capacity); an unreadable tail is a local failure.
- **Task 5 (AC7):** `ChainHeadsTable::refresh_head`.
- **Task 6 (AC8, D6):** `process_genesis` runs the step over #0/#1 before any write (vote engine parameterized from the tentative content); a refusal returns `InitialChainConfigRejected` (the configuration is the only input the derivation can refuse); #0/#1 are inserted Active; the post-lock `reset_vote_engine` was removed (it would have wiped the derived votes).
- **Task 10:** 10.1 — `recover_from_failed_pass` deletes nothing for `StorageRead` / `Vote(NotParameterized)` (DEC-037) and, after the Project Lead's 2026-10-18 ruling, for `MarkOverflow` / `MissingBlock` too (DEC-134, resolves O-021); after a `MissingBlock` it unlinks every `parent_ref` into a freed slot (`unlink_dangling_parents`; the FR59 hash seeding was factored into `seed_missing_parent_hashes` and is shared). Only an arithmetic `Vote` failure keeps the head fallback. Test: `missing_block_repairs_the_index_and_deletes_nothing`. 10.2 — `Unstorable` kept.
- **Tests changed (pinned old behaviour):** `fr5_non_invalid_error_deletes_only_the_candidate_head` (StorageRead / NotParameterized now delete nothing); the 9.1 `extend_active_head` helper and its users now go through the live path (the advance is automatic); `drive_past_w`'s second extension is a chain-config replay, because a Ready projection is complete (D3) and that window-anchored fixture seeds no node but #0 — the D3 coverage dependency observed directly.
- **Task 8 (AC10):** 1 `forward_extension_promotes_each_direct_extension`; 2 `forward_extension_continues_over_a_stored_orphan`; 3 `forward_extension_takes_the_lowest_hash_sibling`; 4 `invalid_direct_extension_is_not_stored_and_leaves_no_trace` (InsufficientBalance after an earlier transfer, DuplicatePublicKey after an earlier registration's debit, UtxoUnavailable after an earlier spend; twin-node byte identity of node_info, votes, block table, chain_heads, head/tail/phase, and the reserved storage slot); 5 `invalid_stored_child_is_deleted_with_its_descendants`; 6 `read_failure_at_intake_stores_the_extension_and_retries_it`, `save_failure_inverts_the_extension_and_is_unstorable`; 7 `window_extension_past_w_advances_and_binds`, `window_classification_failure_changes_nothing`; 8 `genesis_node_and_mesh_node_derive_the_same_state`; 9 `forward_extension_matches_fr3_restart_and_replay`; 10 `promoted_head_has_current_caches` + `chain_heads::refreshed_active_head_is_never_the_eviction_victim`; 11 `balance_block_repeats_the_pre_state_in_ready`, `balance_block_snapshot_is_checked_in_fr3`; 12 `ready_has_no_trust_zone`. Task 2.2: `step_inverses_restore_the_derived_state_exactly` (transfer, registration, complex with UTXO spend + balance input + balance output).
- **Negative check:** removing the prefix inversion from `derive_block`'s transaction loop makes `invalid_direct_extension_is_not_stored_and_leaves_no_trace` fail ("the probe left nothing behind: node_info"); restored.
- **PR:** moonblokz-blockchain draft PR #25 (`story-6-0-forward-extension`).
- **Task 7:** moonblokz-info draft PR #28 — operating model (35 cells; `operating-model-built-check.py` reports nothing, also with 6.0 simulated as `done`; re-run after `done`), algorithm Ready phase + acceptance pipeline, architecture §3.6 / §4.2 / §8 (2), decision-register statuses (no new DEC rows), deferred-work (D19 resolved, D30 → 7.2, new "implementation of 6-0" section), epics.md reconciliation notes extended (a block already existed). PRD unchanged.
- **Open for the Project Lead:** continuation/FR3 stack peak (two ~2 KB block copies, resolver read inside the step) not re-measured; operating model §7.4 step 2 "inputs kept current after Ready by 7.2" left as is.

### File List

- `moonblokz-blockchain/src/api.rs`
- `moonblokz-blockchain/src/chain_heads.rs`
- `moonblokz-blockchain/src/intake.rs`
- `moonblokz-blockchain/src/node_info.rs`
- `moonblokz-blockchain/src/snake_chain.rs`

## Change Log

- 2026-10-10: Story created; decisions D1–D8 proposed for Project Lead ratification; status → ready-for-dev.
- 2026-10-10: D9 ratified by the Project Lead (in Ready a balance block repeats known state: verify, do not seed); this removes D1's vote hard case. D9 then refined against PRD FR50 the same day: the snapshot must equal the pre-state (in FR3 too); block-level effects (vote step, creator credit) and the `seed_source` pointer update still apply.
- 2026-10-10: D1 ratified by the Project Lead as option (B): invertible operations shared with 6.3, no journal. Open: the registration empty-slot check, and floor seeding before the vote apply in Ready ((i) vote preflight vs (ii) protocol rule).
- 2026-10-10: Registration inverse resolved via the stride-1 rule (Project Lead): bounded roster → exact inverse, no new check. Proposed: the first registration in an unbounded region bounds the roster (with an empty-slot check there).
- 2026-10-10: Project Lead confirmed:
  - the unbounded region exists only in the FR3 pass;
  - D3 changed to "a Ready projection is always complete" (FR50 coverage), with no persisted flags;
  - an unseeded balance-block entry is `Invalid` in Ready;
  - the roster-bounding proposal and the vote-preflight option were dropped.

  The Decisions section was rebuilt: D2 and D4–D8 had been lost in an earlier edit and are restored unchanged.
- 2026-10-10: D2 / D7 / D8 ratified on a revised model:
  - a direct head extension is fully validated before storing and is never stored on failure;
  - an already-stored child of a new head is deleted with its descendants on failure;
  - other blocks get Tier 1 at intake, with Tier 2/3 at the Connected transition or a chain switch.

  AC3–AC6 and the tests were rewritten. The PRD is now the single KB file.
- 2026-10-10: D4, D5 and D6 ratified. D4 is based on ADR-016 (Project Lead: the code follows ADR-016, option A). New prerequisite Story 6.8 (sequence-indexed UTXO input) was appended to epics.md and sprint-status (before 6.0). The 6.3 note that would have rewritten FR39 is superseded, and D25 → 6.8.
- 2026-10-17: Delivered by Story 6.8: the sequence-indexed UTXO input ("No sequence-indexed UTXO input yet" no longer holds), the `pub(crate)` resolver `resolve_and_spend_utxo(parent_idx, consuming_seq, block_sequence, output_index)` returning `(address, amount)` with `UtxoSpendError`, and the removal of `marked` from `validate_and_derive_block` (Task 2.1). Decisions unchanged.
- 2026-10-17: Story 6.8 code review: also delivered here are Task 2.4 (the resolver's read failure is `StorageRead`) and the fix of the `:3374 continue` bug (line 32); the FR5 head fallback for `StorageRead` stays (DEC-037). The resolver is now `resolve_and_spend_utxo(parent_idx, consuming_seq, block_sequence, output_index, trust_below_anchor) -> Result<Option<(address, amount)>, UtxoSpendError>`: Ready passes `trust_below_anchor = false`, so `Ok(None)` cannot occur there; it enforces the `W` distance bound (DEC-129). It still flips bits with no rollback of its own, so the Ready path must undo the bits of a block it rejects.
- 2026-10-18: Story 6.8 (DEC-131) changed the resolver: `resolve_and_spend_utxo(parent_idx, consuming_seq, block_sequence, output_index, declared_amount, trust_below_anchor) -> Result<Option<address>, UtxoSpendError>`; it rejects a declared amount that differs from the output (`UtxoAmountMismatch`). The complex-transaction sum rule is now Tier 1 (`InputsLessThanOutputs`, declared amounts), so the Ready path only matches amounts; `InsufficientTransactionInputs` no longer exists.
- 2026-10-18: Delivered by Story 6.11 (DEC-132, DEC-133): the per-block bitfield now marks *available* outputs (`BlockEntry.available_utxo`, module `available_utxo.rs`; accessors `utxo_available` / `set_utxo_available` / `clear_available_utxo`). The shared per-block step sets a block's output bits as it derives it and holds its UTXO-output count to the held configuration's `max_block_utxo_output` (`TooManyUtxoOutputs`); the resolver rejects a bit-0 input before any read (`UtxoUnavailable` replaces `UtxoAlreadySpent`); `classify_tail_drop` takes no storage. D1 precondition 4 now reads: a spent input's bit was 1, and its inverse sets it back to 1; an output's bit was 0, and its inverse clears it. Decisions unchanged.
- 2026-10-18: Implemented (dev-story): shared two-half per-block step with prefix inversion, direct head extension judged before storing, continuation driver, chain_heads refresh, genesis derivation, D9 balance-block equality, DEC-037; 17 new tests; draft PR #25. Status → review.
- 2026-10-18: Project Lead ruling on O-021 (DEC-134): mark-overflow / missing-block FR3 failures are local (no deletion) and a dangling `parent_ref` is unlinked; implemented in PR #25 (`d5e2936`), KB in PR #28.
- 2026-10-19: Code review (Fable 5.1, three layers): 11 patch findings fixed (`c36e56d`, 294 tests green); 4 deferred; 1 decision pending (vote apply after the durable write).
- 2026-10-19: Review decision resolved (DEC-138, option a): commit before `chain_heads`; 295 tests green.
