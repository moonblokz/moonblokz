# Story 10.3: Block-Retrieval Query: Ready Only, Active Chain Only (FR42)

Status: done
<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 is ratified: (a)** (Project Lead, 2026-12-24) → DEC-611: the window and the horizon are served. The epic-level decisions are ratified: DEC-597 (`Unreadable`), DEC-601 (the caller's buffer, `NotAvailable`).
>
> **Register numbers.** D1 takes **DEC-611**; next free after this story: **DEC-616** and **O-065**, because the open KB PR #143 holds DEC-612 to DEC-615 and O-058 to O-064 (checked 2026-12-24). Check again before use.
>
> **Baselines (2026-12-24, `main`, clean, equal to `origin/main`):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `578ea94` | The two queries, tests |
> | `moonblokz-info` | `c991ce4` | Decision row, PRD FR42, architecture, operating model |
> | `moonblokz-chain-types`, `moonblokz-storage`, `moonblokz-configuration` | `04d4e08`, `a41b204`, `f6dfb18` | No change expected |
> | `moonblokz-node-rp2040`, `moonblokz-node-runtime` | `7698342`, `80ffc3b` | No change expected; footprint and build only |

## Story

As the radio layer or a local application on a node,
I want to fetch a block of the active chain by its sequence or by its hash,
so that I can send it to a peer that asks for it, or read its fields, and never get a block of a side branch (FR42).

## Context

`query_block_by_hash` and `query_block_by_sequence` exist as gates in `api/query.rs`: `NotReady` outside Ready, `todo!()` inside. Their return type `BlockView<'_>` borrows from the module, which holds no block in RAM; DEC-601 replaces it with a view over the caller's buffer. The answer needs one scan of the block table in RAM and one storage read.

The main consumer is the radio (Story 12.6): a peer's parent-recovery request (`ParentRecoveryRequest`: hash and sequence) is answered with `query_block_by_hash`. This is how a new node downloads the chain, and that is what D1 is about.

### Findings of create-story

Each says how it was established. "Tried" means run on 2026-12-24 in a throw-away copy of `578ea94`, Schnorr only; nothing of it is in the repository.

- **F1: Serving only the window delays every joiner by `H` blocks.** *Tried.* A joiner that does not reach block #0 needs `W + H` connected blocks to enter Ready (FR2, DEC-177). Every Ready node of a chain that long holds exactly these: the window and the `H` horizon blocks below it (FR58). DEC-601 excludes the horizon, so no peer hands it out. In the `W = 16`, `H = 8` joiner world, with one serving peer and two blocks given at the start (the head and a chain-config block):

  | Blocks served | Recovered from the peer | New blocks the joiner had to wait for |
  |---|---|---|
  | Window only (DEC-601 as written) | 14 | 8 (= `H`) |
  | Window and horizon | 22 | 0 |

  While it waits, the joiner keeps asking for a block that every peer holds and refuses. At the defaults (`H` = 50, `inter_block_interval_ms` = 15 min) that is up to 12.5 hours when blocks come from the timer, less when they fill earlier. *(Computed from the defaults, not measured.)*
- **F2: The same delay hits a node that lost a slot.** *Code reading.* A corrupt slot of the active chain sends the node to Collecting, and it asks its peers for that block (DEC-584). If the slot lay in the horizon, or the horizon was lost with it, no peer serves it, and until Ready the node creates and supports nothing.
- **F3: The active flag alone is the range of D1 (a).** *Code reading, and tried.* The flag means "on the retained active path" (DEC-206): window and horizon, one block per sequence, no side block. Option (a) therefore needs no comparison with `S_tail`; option (b) needs it.
- **F4: The bytes are the original ones, after a restart too.** *Tried.* A block's exact length is cached at admission and set again at a restart, so the view has no padding. All 24 retained blocks came back byte-identical after `initialize_from_storage`, and each one's hash matched its block-table entry.
- **F5: `BlockQueryError` holds only `NotReady`,** and its documentation announces a `NotFound`. DEC-601 names it `NotAvailable`. *Code reading.*
- **F6: `stored_block` is not a substitute.** *Code reading.* It answers for the block an outcome names, on any branch and in any phase, and folds a failed read into `None`.
- **F7: No consumer calls the queries yet.** *Search.* The footprint will not contain them.
- **F8: A joiner asks for nothing before it holds a chain configuration.** *Tried.* This is DEC-105, accepted, and not a subject of this story. It matters for the joiner test: give the joiner a chain-config block first.

The scratch version passed the whole Schnorr suite (1186 tests and the three trials).

**Model scope (DEC-509):** none. The story reads state and changes no rule of what a node stores, accepts or selects.

## Acceptance Criteria

*Written for D1 (a), ratified.*

**AC1: The contract.**
1. `query_block_by_hash<'b>(&self, hash: &[u8; 32], buf: &'b mut [u8; MAX_BLOCK_SIZE]) -> Result<BlockView<'b>, BlockQueryError>`, and `query_block_by_sequence<'b>(&self, seq: u32, buf: …)` with the same result.
2. `BlockQueryError` is `NotReady`, `NotAvailable` or `Unreadable`.
3. Outside Ready both return `NotReady`, in Collecting and in Processing, without a storage read.
4. Neither returns a `NextCall`, and neither changes anything but the note of a corrupt slot (DEC-588).

**AC2: What is served.**
1. By sequence: the block of the active chain at that sequence. By hash: the block with that hash, if it is on the active chain. Tested at the head, inside the window and at `S_tail`.
2. *(D1)* The `H` horizon blocks below `S_tail` are served too, down to the lowest retained one.
3. `NotAvailable`, without a storage read, for: a sequence above the head; a sequence or a hash below the lowest retained block; an unknown hash; the hash of a block held only on a side branch. The caller cannot tell these cases apart.
4. A sequence at which a side branch also holds a block returns the active one.
5. After a chain switch both queries follow the new branch: the abandoned block is `NotAvailable` by its hash, and its sequence returns the new block.

**AC3: The bytes.**
1. `serialized_bytes()` equals the bytes the node received, without padding, and `hash()` equals the requested hash. Tested for blocks of different lengths and types.
2. The same after a restart from storage (F4).
3. One storage read per answer.

**AC4: A block that cannot be read (DEC-597).**
1. `Unreadable`, tested with an I/O error and with a failed integrity check, for both keys.
2. A fault in another slot does not matter.
3. After a failed integrity check the next state-changing call releases the slot (DEC-584); the query itself releases nothing.

**AC5: A joiner completes from one peer** *(D1)*. A Collecting node that holds the peer's head and a chain-config block, and whose parent-recovery requests are answered only through `query_block_by_hash` of that peer, reaches Ready at the peer's head without any new block on the chain (F1).

**AC6: The documentation of the functions says:** the range served (D1); the view lives in the caller's buffer, whose content is unspecified after an error; what `NotAvailable` covers; `Unreadable` can pass, and what follows it (the wording of `UtxoQueryError::Unreadable`); after a chain switch the same sequence can name another block, and a hash can become available or unavailable *(corrected by the review, P8)*.

**AC7: Quality.** Two nodes fed the same events give the same answers and bytes (FR63). The gates per scheme, Miri `init_`, the footprint against `main` in the same path. All logged with exit codes.

## Decision

Checked against system-constraints §0.1 (DEC-139): ratified principles (DEC-177, DEC-206, DEC-584), the mechanism in place (the active flag), no new state in any option.

### D1: Which blocks do the queries serve? (F1, F2, F3)

DEC-601 and PRD FR42 say: the active-chain window, `[S_tail, S_head]`. The reason given for testing the sequence was that horizon blocks keep their active flag. What a joiner needs was not considered.

- **(a) Every retained block of the active chain: window and horizon (recommended).** Amends DEC-601 and FR42. Reasoning: FR2 asks a joiner for `W + H` blocks, and these are the blocks each Ready node keeps. If the horizon is served, one peer is enough and the joiner is Ready as soon as the download ends. The horizon blocks are as final as the chain gets: no switch reaches them (FR58). It is also the simpler code, one test less. Cost: a caller can receive a block whose transactions `query_transaction_state` calls `Unknown` and whose outputs `query_address_utxos` does not list, because those two answer from the window; the documentation says so.
- **(b) The window only, as DEC-601 says.** Tempting, because all queries then share one range. Rejected: every node that joins a grown chain, and every node that lost its horizon, waits for `H` more blocks (F1), repeating a request that no peer answers. Each such request and its relays use airtime. *If ratified:* AC2.2 becomes "a block below `S_tail` is `NotAvailable`, although the node holds it", and AC5 goes.
- **(c) The window for local callers, and a separate function for the radio.** Rejected: two functions with one body, and a rule that local callers gain nothing from.
- **(d) Lower FR2's demand to `W`.** Rejected: DEC-177 needs the `H` extra blocks, for the reserve below the tail and for exact votes.

**RATIFIED (a)** — Project Lead, 2026-12-24 → DEC-611

## Tasks / Subtasks

- [x] **Task 0: After ratification** (`moonblokz-info`, branch `story-10-3-block-retrieval-query`, draft PR against `main`): register row DEC-611 with the rejected options, the amendment noted at DEC-601; PRD FR42, its Provenance and the FR index.
- [x] **Task 1: The error (AC1.2).** `NotAvailable` and `Unreadable` in `BlockQueryError` (`api/outcomes.rs`), and its documentation, which still names `NotFound` and "Epic 10".
- [x] **Task 2: The queries (AC1–AC4, AC6)** in `api/query.rs`. Ready check, then one scan of the block table for an entry with the active flag and the asked sequence or hash, then `view_retained` into `buf`. Share the scan and the read between the two.
- [x] **Task 3: Tests (AC1–AC5, AC7)** in `api/tests/query.rs`. Adapt `collecting_gates_ready_only_queries` (`admission.rs`) to the new signatures. Bring the note in `lifecycle.rs` up to date.
- [x] **Task 4: Mutation run (DEC-592),** before the review. At least: no Ready check in either query; the active flag ignored, by hash and by sequence; *(D1)* the window's lower bound added; the head left out; the sequence off by one; a fault reported as `NotAvailable`; `NotAvailable` reported as `Unreadable`; the view over the whole padded buffer; the query releases the corrupt slot.
- [x] **Task 5: Gates and footprint (AC7).** Log in `story-10-3-review.gates.log`, with the exit code of every command and the head commit. The three schemes do not depend on each other: run them side by side.
- [x] **Task 6: Completion.** Test ledger with the mutant each test kills (DEC-402, DEC-592); the knowledge-base rows below; draft PRs against `main`, never stacked; `operating-model-built-check.py` and `terminology-check.py` without a finding.

### Review Findings

Code review, 2026-12-24 (three independent layers, every finding checked in the code): 0 decisions, 8 patches, 1 deferred, 4 dismissed. No fault in the production code; its only changes are comments.

- [x] [Review][Patch] **P1** — AC2.3 "without a storage read" was not tested for a held side block: a version that reads it first passed every test. `a_side_block_is_not_served` now counts reads; mutant `side-block-read`.
- [x] [Review][Patch] **P2** — no test showed that a passing read error leaves the slot alone (AC1.4, DEC-584): a version of the query that itself notes the slot on any fault, so that one read error would send a serving node to Collecting, passed every test. The shared read path was already covered by older tests. `a_block_that_cannot_be_read_is_unreadable` now checks the note and asks again after the error; mutants `query-notes-any-fault` (in the query) and `io-error-noted-as-corrupt` (in the shared read).
- [x] [Review][Patch] **P3** — the determinism test compared answers by sequence only (AC7). It now asks by both keys and compares the heads and the corrupt-slot note.
- [x] [Review][Patch] **P4** — both fault tests used a window block, although DEC-611 adds the horizon. New test `a_corrupt_horizon_block_is_released_too`; mutant `horizon-fault-as-not-available`.
- [x] [Review][Patch] **P5** — the joiner test ignored the outcome of each delivered block; it now asserts it. The side-block test's comment claimed AC2.4, which only the switch test decides; corrected.
- [x] [Review][Patch] **P6** — documentation of the functions and errors: a corrupt block is released by a *later* state-changing call, one per call, not always by the next (another slot can be noted first; corrected at `UtxoQueryError` too); the bytes are those received, signature included, not "those that were signed"; a switch can also make a block available.
- [x] [Review][Patch] **P7** — `moonblokz-info`: the architecture's module list ended at Story 10.2; the DEC-611 row lacked its condition (a chain at least `W + H` long) and did not mark the lost-slot case as code reading; the rule on raw content in the configuration specification did not name chain-info as its subject.
- [x] [Review][Patch] **P8** — `epics.md` gave the old range in two places; the wording of AC6 below ("by hash it can only disappear") was wrong and is corrected.
- [x] [Review][Defer] **W1** — a held slot that reads as `BlockAbsent` is not noted and not released (W2 of the 10.2 review, older, from 9.9). It now concerns these queries too, for horizon blocks as well. The RP2040 driver's known errors do not lead there (DEC-589). *Resolved the same day in a change of its own: DEC-616, branch `fix-blank-slot`.*

Dismissed: the shared function is generic over a closure and may be compiled twice (nothing links it yet; to be seen in Story 12.6's footprint); `Unreadable` covers a passing and a lasting fault (DEC-597); the below-horizon case would be empty if the fixture's constants changed (they give #24, and the test covers #0 to #23); a peer refusing a request in the joiner test is skipped (the joiner could then not reach Ready with the exact count).

## Dev Notes

### What exists and must be used

| Need | Use | Where |
|---|---|---|
| Ready check | `is_ready` | as in `query_balance`, `api/query.rs` |
| On the retained active path | `BlockEntry::is_on_active_chain` | `blocks.rs` |
| Sequence and hash of an entry | `sequence()`, `hash()` | `blocks.rs` |
| Reading a slot at its exact length, with the corrupt-slot note | `view_retained` | `api/mod.rs` |
| The pattern for the buffer and the lifetime | `stored_block` | `api/creation.rs` |

### Traps

- **Do not use `BlockTable::find`.** It needs sequence and hash together, and it finds side blocks too.
- **Do not walk down with `ancestor_at`.** It gives a result for a horizon block as well, and maps a broken walk to an error of its own. The flag answers in one scan.
- **Do not declare a buffer.** The caller's is the only copy (DEC-136, DEC-601).
- **`NotAvailable` before the read, `Unreadable` after it.** An absent block must not cost a read, and a held one must never be called absent.
- **A fixture no valid chain could hold is a wrong fixture,** never a reason for a branch in the code (DEC-393).

### Fixtures

| Case | Fixture |
|---|---|
| Window and horizon, a chain past `W + H` | `joiner_world` (`fixtures.rs`; run it inside `roomy`): head #47, `S_tail` #32, lowest retained #24, blocks of 218 to 418 B under Schnorr |
| The joiner of AC5 | `local_node(5, long_storage(5))`; give it #33 (a chain-config block) and #47, then loop `on_tick` → `query_block_by_hash` on the founder → `receive_block`. Move the clock past the retry interval in every round, and bound the loop |
| A small horizon | the `W = 6`, `H = 3` chain of `a_transaction_below_the_tail_is_unknown` (`query.rs`) |
| A side block beside the chain | `plant_sibling` (`query.rs`), or `utxo_side_fixture` with `side_spend` (`fixtures.rs`) |
| A chain switch | `w6_node_one_deviation`, `w6_node_one_prefix` (`switch.rs`) |
| I/O error, and the number of reads | `FailingReadStorage` (`failing_slot`, `reads`) |
| Failed integrity check | `FaultyStorage`, as in `a_corrupt_block_is_released_after_the_query` (`query.rs`) |

`long_chain` stops at #15: its plain blocks do not hold beyond `W`.

### Cost

One pass over the block table (654 entries) and one block read, 1.7 to 2.3 ms by Story 12.3's figures (DEC-421). No new RAM; the caller holds the 2015 B while it uses the block.

### Knowledge-base scope

- Register: DEC-611; the status of DEC-597 and DEC-601.
- PRD: FR42 (the range) and its digest.
- Architecture §3.1: the note that names Story 10.3 as open. The signatures there already match AC1.
- Operating model §2, row *Queries*: the FR42 part is built, and its range (D1).
- Algorithm document, the paragraph on block queries: check it against D1.

### Not in this story

The radio request itself: whether it carries the hash is decided in Story 12.6 (E10-6 note there). With a sequence alone, a peer on another branch answers with its own block. Also not here: FR43 (10.4), FR55 (10.5), serving side-branch blocks, and what a joiner does before it holds a configuration (DEC-105).

### Learned in Stories 10.1 and 10.2

- The 10.2 review found a ticked "not from a side branch" test whose side block had nothing to leak. Here, ask for the side block's own hash, and show first that the node holds it.
- One case, one test, one mutant: a test that names two cases can hide that only one is covered.
- Test both kinds of read fault: an I/O error keeps the slot, a failed integrity check releases it later.
- An adapter chain or a generic closure shared by several callers can compile once per caller. Measure if the flash matters; here nothing links the queries yet (F7).
- Restore a mutated source from a backup, compare it byte by byte, and give it a fresh modification time.
- No new dependency and no library question in this story, so no web research was done.

### References

- `epics.md`, Epic 10: *Epic-start reconciliation (2026-12-23)*, E10-2, E10-6; Story 10.3; Story 12.6
- `moonblokz-blockchain-prd.md`: FR1, FR2, FR42, FR48, FR58, FR66
- `moonblokz-blockchain-architecture.md`: §3.1, §4.2
- `moonblokz-decision-register.md`: DEC-105, 136, 177, 206, 421, 447, 584, 588, 597, 601
- ADR-008 (the query surface)
- Story 10.2: `10-2-value-state-queries-node-balance-address-utxo.md`

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6

### Debug Log References

- `story-10-3-review.gates.log`, `story-10-3-mutation.log`, `story-10-3-footprint/`

### Completion Notes List

- **Task 0:** DEC-611 registered; it amends DEC-601.
- **Tasks 1, 2:** as planned. Both queries share `active_block`: Ready check, one scan by the active flag, one read. The signatures changed; there was no caller outside the tests.
- **Task 3:** nine new tests in `api/tests/query.rs`, seen failing against an empty body first. The Collecting gate test takes the new signatures; no assertion changed.
- **Mutation:** 20 mutants, 20 killed. The listed mutant "the query releases the corrupt slot" was not run: with `&self` it does not compile. `a_corrupt_block_is_unreadable_until_it_is_released` asserts the behavior.
- **Gates**, every command exit 0, on `081509b`: 1195 passed / 1 ignored per scheme, Miri `init_` 6 passed, clippy, fmt, the `bench_inputs` self-check, node-runtime with its thumbv6m build.
- **Footprint** against `main`, same path: byte-identical under all three schemes.
- **Limits of the evidence:** the footprint does not contain the queries, because neither the node nor the probe calls them yet; their flash cost shows up with Story 12.6. The joiner test has one peer, no lost message and no new block during the download, and runs at `W` = 16, `H` = 8. The time of a query was not measured; it is one read by Story 12.3's figures.

**Test ledger (DEC-402, DEC-592).** Tests are in `api/tests/query.rs` unless a file is named; the mutants are in `story-10-3-mutation.log`.

| AC | Tests | Mutants |
|---|---|---|
| AC1.1, 1.2, 1.4 (no `NextCall`) | by the signatures | — |
| AC1.3 | `a_block_is_served_only_in_ready`; `collecting_gates_ready_only_queries` (`admission.rs`) | `no-ready-check` |
| AC1.4 (nothing changes), 4.1 (integrity), 4.3 | `a_corrupt_block_is_unreadable_until_it_is_released`; in the horizon `a_corrupt_horizon_block_is_released_too` | `fault-not-noted`, `fault-as-not-available`, `horizon-fault-as-not-available` |
| AC2.1, 2.2, 2.3 (absent), 3.1, 3.3 | `the_window_and_the_horizon_are_served` | `window-only`, `window-plus-one`, `horizon-one-short`, `head-left-out`, `sequence-*`, `hash-first-byte`, `first-slot-skipped`, `absent-as-unreadable`, `absent-costs-a-read`, `two-reads`, `padded-view` |
| AC2.3 (side branch) | `a_side_block_is_not_served` | `flag-ignored`, `flag-ignored-by-hash`, `side-block-read` |
| AC2.4, 2.5 | `the_blocks_served_follow_a_switch` | `flag-ignored-by-sequence`, `status-for-flag` |
| AC3.2 | `the_blocks_keep_their_bytes_over_a_restart` | `restart-loses-length` |
| AC1.4 (an I/O error leaves no note), 4.1 (I/O), 4.2 | `a_block_that_cannot_be_read_is_unreadable` | `fault-as-not-available`, `query-notes-any-fault`, `io-error-noted-as-corrupt` |
| AC5 | `a_joiner_completes_from_one_peer` | `window-only`, `horizon-one-short` |
| AC7 | `the_blocks_served_are_deterministic` | none kills this test alone |

### File List

- `moonblokz-blockchain`: `src/lifecycle.rs`, `src/api/{outcomes,query}.rs`, `src/api/tests/{admission,query}.rs`
- `moonblokz-info`: `moonblokz-blockchain-algorythm.md`, `moonblokz-blockchain-architecture.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-configuration-specification.md`, `moonblokz-decision-register.md`
- `_bmad-output`: this file, `story-10-3-review.gates.log`, `story-10-3-mutation.log`, `story-10-3-footprint/`, `epics.md`, `sprint-status.yaml`

### Change Log

- 2026-12-24: created; D1 open.
- 2026-12-24: D1 (a) ratified (DEC-611); built; status review.
- 2026-12-24: code review: 8 patches (blockchain `99a5f1e`, info `d97a8cf`), 1 deferred; 1196 tests per scheme, 24 of 24 mutants killed, all gates exit 0; status done.
