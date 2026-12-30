# Story 10.2: Value-State Queries: Node Balance and Address UTXOs (FR41)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 is ratified: (a)** (Project Lead, 2026-12-24) → DEC-610. The epic-level decisions are ratified: DEC-597 (`Unreadable`), DEC-599 (balance and vote, `UnknownNode`, no depth), DEC-600 (entries delivered one at a time).
>
> **Register numbers.** Next free after this story: **DEC-611** and **O-058**, checked 2026-12-24 against the register and `_bmad-output`. Check again before use.
>
> **Baselines (2026-12-24, `main`, clean):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `ada4751` | The two queries, the shared output iterator, tests |
> | `moonblokz-info` | `dffb53b` | Decision row, PRD FR41, architecture, operating model |
> | `moonblokz-chain-types`, `moonblokz-vote` | `04d4e08`, `e843d0a` | No change expected |
> | `moonblokz-node-rp2040`, `moonblokz-node-runtime` | `7698342`, `80ffc3b` | No change expected; footprint and build only |

## Story

As a local application on a node,
I want to ask for a node's balance and for the unspent outputs of an address,
so that I can show and spend the value the active chain holds, and nothing from a side branch (FR41).

## Context

`query_balance` exists as a gate in `api/query.rs`: `NotReady` outside Ready, `todo!()` inside, with the return type `u64`. The address query does not exist. Both follow the contract Story 10.1 set: `&self`, no `NextCall`, a small value or a caller's function, `Unreadable` for a slot that cannot be read. All the state they need is there: the FR34 balances and votes in RAM, and the available-UTXO bits of the block table (ADR-016). Neither query adds state.

### Findings of create-story

Each says how it was established. "Tried" means run on 2026-12-24 in a throw-away copy of `ada4751`, Schnorr only; nothing of it is in the repository.

- **F1: The bits below the window stay set.** *Tried.* A block of the verification horizon keeps its available-UTXO bits (DEC-206). In the W6 world, after #9 carried the outputs of #3 forward, a walk without the tail bound listed both the new outputs at #9 and the old ones at #3: the same money twice. The walk must stop at `S_tail`.
- **F2: An output in the oldest block of a full window can no longer be spent.** *Tried, and code reading.* The next block has the sequence `S_head + 1`, and a reference `W` or more below it is refused (`utxo_outside`, DEC-196). With the head at #8 and `W = 6`, a transaction spending the output at #3 was `Rejected`. The output is still unspent: the next block carries it forward, less the custodian fee, or it is discarded when its amount is at most the fee. See D1.
- **F3: Amounts after a carry-forward need no extra work.** *Tried.* The query reads them from the block that now holds the output: 5000 and 3000 at #3 became 4999 and 2999 at #9.
- **F4: The walk over a block's UTXO outputs is written out five times.** *Code reading.* Four times in `available_utxo.rs` and once in `build_carry_forward_into` (`api/window.rs`). The query would be the sixth copy. *Tried:* one shared iterator replaces all five; the full Schnorr suite passed.
- **F5: The vote is a `u32`.** *Code reading.* `accumulated_vote_of` (`moonblokz-vote`) answers 0 for an id it does not know, and `balance_of` does the same. The query must check the id first, or an unknown node would read as an empty account.
- **F6: No consumer calls the queries yet.** *Search.* Neither the node runtime nor the footprint probe uses them, so the footprint will not contain them.

**Model scope (DEC-509):** none. The story reads state and changes no rule.

## Acceptance Criteria

*Written for D1 (a), ratified.*

**AC1: The contract.**
1. `query_balance(&self, node_id: u32) -> Result<NodeBalance, BalanceQueryError>`, with `NodeBalance { balance: u64, accumulated_vote: u32 }` and the errors `NotReady` and `UnknownNode`.
2. `query_address_utxos(&self, address: &[u8; PUBLIC_KEY_SIZE], entry: impl FnMut(AddressUtxo)) -> Result<(), UtxoQueryError>`, with `AddressUtxo { block_sequence: u32, output_index: u16, amount: u64 }` and the errors `NotReady` and `Unreadable`.
3. Outside Ready both return `NotReady`, in Collecting and in Processing, and `entry` is not called.
4. Neither returns a `NextCall`, and neither changes anything but the note of a corrupt slot (DEC-588).

**AC2: The node balance (DEC-599).**
1. For an id up to the highest registered one it returns the balance and the accumulated vote at the head. No storage read.
2. An id above the highest registered one gives `UnknownNode`: tested with the first free id, with `MAX_NODES` and with `u32::MAX`.
3. A registered node with balance 0 and vote 0 gives an answer, not an error.
4. After a chain switch the answer is that of the new branch. A side branch never shows in it.

**AC3: The address query (DEC-600).**
1. `entry` is called once for each unspent output that pays `address` in a block of `[S_tail, S_head]`, with the block's sequence, the output's position in the block's UTXO-output stream and the amount the block holds. That pair is the reference a UTXO input needs: a transaction built from an entry above the tail block is accepted (AC3.5 for the tail block).
2. Order: from the head block down, ascending `output_index` inside a block.
3. Not reported: a spent output, another address's output, an output of a side branch, and an output of a block below `S_tail` (F1).
4. After a carry-forward the output appears once, at the carrying block, with its reduced amount.
5. An output of the block at `S_tail` is reported, also when it can no longer be spent (F2, D1).
6. One read for each block with a set bit, none for any other block. An address that owns nothing is `Ok(())` without a call of `entry`, at the same cost.

**AC4: A block that cannot be read (DEC-597, DEC-600).**
1. It is skipped, the walk goes on, and the call ends with `Unreadable`. Every entry delivered is valid. Tested with an I/O error and with a failed integrity check, on a block between two readable ones that hold entries.
2. Blocks without a set bit are not read, so a fault there does not matter.
3. After a failed integrity check the next state-changing call releases the slot (DEC-584); the query itself releases nothing.

**AC5: One iterator over a block's UTXO outputs (F4).** `utxo_output_at`, `unspent_sum`, `carries_output_above`, `carry_forward_matches`, `build_carry_forward_into` and the query use the same one. No behavior changes: the existing tests pass unedited.

**AC6: The documentation of the functions says:**
1. Balance: it is the one at the head, a switch can still change it, and `query_transaction_state` is the query for the safety of one payment.
2. Address: a pair is valid only on the current active chain and must be resolved again after a chain switch or a carry-forward; the mempool is not looked at, so an output a waiting transaction spends is still listed; an output `W − 1` below the head can no longer be spent as it stands (D1); after `Unreadable` the list is incomplete; `entry` runs while the 2 KB block buffer is on the stack and cannot wait.

**AC7: Quality.** Two nodes fed the same events give the same answers in the same order, and asking changes neither the answers nor the next block (FR63). The gates per scheme, Miri `init_`, the footprint against `main` in the same path. All logged with exit codes.

## Decision

Checked against system-constraints §0.1 (DEC-139): ratified principles (DEC-206, DEC-330, DEC-600), the mechanism in place (the bits and the window), no new state in any option.

### D1: Is an output listed when it can no longer be spent? (F2)

For the time of one block, the outputs of the block at `S_tail` are unspent but cannot be spent: the next block carries them forward or drops them.

- **(a) List them, and say so in the documentation (recommended).** Reasoning: FR41 asks for the unspent outputs, and the bit says unspent. The list then agrees with the circulating currency, which counts the whole window. An owner's money does not vanish for one block and come back. A wallet has to expect a stale reference anyway: a transaction built from an output a few blocks above the tail can also come too late. Cost: a caller who spends such an entry gets the transaction rejected, and asks again after the next block.
- **(b) Leave them out.** Tempting, because every listed entry could then be spent in the next block. Rejected: the sum an owner sees drops for one block at every carry-forward, which looks like a loss. It also protects only against the last block of the window, not against a transaction that waits longer.
- **(c) List them with a mark, or with the number of blocks left.** Rejected: DEC-600 fixes the entry's three fields, and no consumer asks for more. It can be added when a wallet needs it.

**RATIFIED (a)** — Project Lead, 2026-12-24 → DEC-610

## Tasks / Subtasks

- [x] **Task 0: After ratification** (`moonblokz-info`, branch `story-10-2-value-state-queries`, draft PR against `main`): register row DEC-610 with the rejected options; PRD FR41 with D1, its Provenance and the FR index.
- [x] **Task 1: The iterator (AC5).** `utxo_outputs(view)` in `available_utxo.rs`, returning `Option<impl Iterator<Item = UtxoOutputView<'a>>>`, `None` when the block has no transaction list. Replace the five copies. Run the full suite before going on.
- [x] **Task 2: The types** in `api/outcomes.rs`, exported in `api/mod.rs` and `lib.rs`: `NodeBalance`, `AddressUtxo`, `UtxoQueryError`, and `UnknownNode` in `BalanceQueryError`. Derives as on the neighbours (`Debug` in tests only).
- [x] **Task 3: `query_balance` (AC2).** Ready check, then the id against `max_known_node_id`, then `balance_of` and `accumulated_vote_of`.
- [x] **Task 4: `query_address_utxos` (AC3, AC4)** in `api/query.rs`: the window from `active_snake_chain_window`, a walk by `parent_ref` from the head down to `S_tail`, at most `MAX_BLOCKS` steps, one buffer. A missing entry inside the window ends the walk with `Unreadable`.
- [x] **Task 5: Tests and documentation (AC1–AC4, AC6, AC7).** In `api/tests/query.rs`. Extend `collecting_gates_ready_only_queries` (`admission.rs`) with the address query. Bring the notes in `lifecycle.rs` and at `BalanceQueryError` up to date.
- [x] **Task 6: Mutation run (DEC-592),** before the review. At least: no Ready check in either query; the id check missing, `>=` for `>`, and against `MAX_NODES` instead; balance and vote of another node; the walk without the tail bound, one block short, one block long; the head block left out; the bit ignored; the address ignored; the index counted over the matching outputs only; the index counted per transaction; a fault ends the walk; a fault forgotten; a read of a block without a set bit.
- [x] **Task 7: Gates and footprint (AC7).** Log in `story-10-2-review.gates.log`, with the exit code of every command and the head commit. The three schemes do not depend on each other: run them side by side.
- [x] **Task 8: Completion.** Test ledger with the mutant each test kills (DEC-402, DEC-592); the knowledge-base rows below; draft PRs against `main`, never stacked; `operating-model-built-check.py` and `terminology-check.py` without a finding.

### Review Findings

Code review, 2026-12-24 (three independent layers, every finding checked in the code): 0 decisions, 8 patches, 2 deferred, 7 dismissed. No fault in the production code.

- [x] [Review][Patch] **P1** — AC3.3 was ticked without evidence for the side branch: the only side block in the tests has no UTXO output, and a query that listed side-branch outputs passed every test. New test `an_output_of_a_side_branch_is_not_listed`, mutant `side-branch-leaks`; the comment that claimed it is corrected.
- [x] [Review][Patch] **P2** — `UtxoQueryError::Unreadable` advised asking again after a state-changing call. After a corrupt block of the active chain that call takes the node out of Ready (DEC-584); after a read error no such call is needed.
- [x] [Review][Patch] **P3** — `moonblokz-blockchain-concept.md` still said "node balance with optional depth" (DEC-599 removed it).
- [x] [Review][Patch] **P4** — the FR41 digest stated DEC-610 without its condition, a chain at least `W` long.
- [x] [Review][Patch] **P5** — two sub-items without a test: AC2.1 (no storage read) and AC7 (asking does not change the next block, for a block the node creates itself).
- [x] [Review][Patch] **P6** — `an_output_leaving_the_window_is_listed_once` did not show that the age of the output is what refuses the spend (mutant `tail-output-spendable` added), and no output at most the fee was in it.
- [x] [Review][Patch] **P7** — the flash figures of the first iterator version had no file; they are in `story-10-2-footprint/`.
- [x] [Review][Patch] **P8** — stale text: `moonblokz-index.md` (the module `queries`, removed in 10.1), the note and the lint exception at `balance_of`.
- [x] [Review][Defer] **W1** — on a build with `MAX_NODES` above 65,536 a failed confirm read inside a vote projection leaves the node Ready with an untrusted vote engine until the next tick, due at once; `query_balance` can show that vote. Older than the story, no current profile is affected.
- [x] [Review][Defer] **W2** — a held slot that reads as `BlockAbsent` is not noted and not released, unlike a failed integrity check. Older than the story (9.9); the errors the RP2040 flash driver reports do not lead there (DEC-589).

Dismissed: a set bit without a matching output in the bytes read is not reported (reproduced only by overwriting a slot of the memory backend; the RP2040 backend checks the slot's hash on every read); no mark on the tail outputs (DEC-600, DEC-610); a watermark that stays after a switch (the undo rewinds it; mutant `undo-keeps-watermark` dies); a stream that yields again after its end (neither inner iterator does); node #0's balance compared with its own source (node #1's is independent); the two untested exits of the walk (not reachable, disclosed); the wording of the PRD provenance line.

## Dev Notes

### What exists and must be used

| Need | Use | Where |
|---|---|---|
| Ready check and `(S_tail, S_head)` in one | `active_snake_chain_window` | `api/calls.rs` |
| Whether a block still holds an unspent output | `BlockTable::has_available_utxo` | `blocks.rs` |
| One output's bit | `BlockEntry::utxo_available` | `blocks.rs` |
| Reading a slot, with the corrupt-slot note | `view_retained` | `api/mod.rs` |
| Highest registered id, balance | `max_known_node_id`, `balance_of` | `node_info.rs` |
| Accumulated vote | `accumulated_vote_of` | `moonblokz-vote` |

### Traps

- **The active flag and the bits are not the window.** Both stay on horizon blocks (DEC-206). Bound the walk by sequence.
- **`output_index` counts every UTXO output of the block,** across its transactions, balance outputs left out. Enumerate first, filter by bit and address after.
- **Do not reuse `ancestry_carries`.** It reads every transaction block and hands out transactions, not outputs with their position.
- **Do not call `utxo_output_of` per output.** It reads the block each time; the query reads it once.
- **One 2015 B buffer in the frame** (DEC-136), none beside it.
- **AC5 touches consensus code.** `carry_forward_matches` and `build_carry_forward_into` decide what a valid carry-forward is. Change the iteration and nothing else.
- **A fixture no valid chain could hold is a wrong fixture,** never a reason for a branch in the code (DEC-393).

### Fixtures

| Case | Fixture |
|---|---|
| Two outputs at the tail, then their carry-forward | `world` (`api/tests/carry_forward.rs`): `W = 6`, `H = 3`, the mint at #3, the carry at #9. Give amounts above `CX_FEE` (1000) if a test spends them. The spike used `[5000, 3000]` |
| An output spent before the tail reaches it | the same, with `spend` |
| An output only on a side branch | `utxo_side_fixture`, `side_spend` (`fixtures.rs`) |
| I/O error, and the number of reads | `FailingReadStorage` (`failing_slot`, `reads`) |
| Failed integrity check | `FaultyStorage`, or the pattern in `head_mark.rs` (`a_query_leaves_the_release_to_the_next_call`) |
| A switch that changes balances | `w6_node_one_deviation` and `w6_node_one_prefix` (`switch.rs`) |

`world` and its helpers are private to `carry_forward.rs`; make them `pub(super)` instead of copying them.

### Cost

The balance costs no read. The address query reads each block of the window that still holds an unspent output, whoever owns it. The worst case is a full window, about 0.9 to 1.1 s by Story 12.3's figures (DEC-421), accepted in DEC-600. No new RAM.

### Knowledge-base scope

- Register: the status of DEC-597, DEC-599 and DEC-600.
- PRD: FR41 and its digest.
- Architecture §3.1: the note that names Stories 10.2 and 10.3 as open. The signatures there already match AC1.
- Operating model §2, row *Queries*: the FR41 part is built, and which outputs are listed (D1).

### Not in this story

FR42 (10.3), FR43 (10.4), FR55 (10.5): their gates stay as they are. No depth on the balance (DEC-599), which voids that part of the epic's acceptance criteria. No filter for outputs a mempool transaction spends. No wallet logic.

### Learned in Story 10.1

- The review found acceptance criteria ticked without a test (two copies, replay). Fill the test ledger while writing the tests.
- A test that names two cases can hide that only one is covered. One case, one test, one mutant.
- Test both kinds of read fault: an I/O error keeps the slot, a failed integrity check releases it later.
- Restore a mutated source from a backup, compare it byte by byte, and give it a fresh modification time.
- No new dependency and no library question in this story, so no web research was done.

### References

- `epics.md`, Epic 10: *Epic-start reconciliation (2026-12-23)*, E10-2, E10-4, E10-5; Story 10.2
- `moonblokz-blockchain-prd.md`: FR34, FR41, FR51, FR66
- `moonblokz-blockchain-architecture.md`: §3.1, §4.2
- `moonblokz-decision-register.md`: DEC-132, 136, 196, 206, 330, 584, 588, 597, 599, 600
- ADR-016 (the reference model), ADR-008 (the query surface)
- Story 10.1: `10-1-read-only-query-contract-transaction-state-query.md`

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6

### Debug Log References

- `story-10-2-review.gates.log`, `story-10-2-mutation.log`, `story-10-2-footprint/`

### Completion Notes List

- **Task 0:** DEC-610 registered (KB draft PR #142).
- **Task 1:** `utxo_outputs` is one step function (`core::iter::from_fn`), not an adapter chain. The chain was built first and cost 812–828 B more flash than `main`, because each kind of consumer compiled its own loop. The step function costs 836–840 B less than `main`.
- **Tasks 2–4:** as planned. `query_balance` changes its return type from `u64` to `NodeBalance`; it had no caller outside the tests.
- **Task 5:** ten new tests in `api/tests/query.rs`, the Collecting gate test extended. `address`, `carry_tx` and `world` of the carry-forward tests are now visible to the other test modules; no existing assertion changed.
- **Mutation:** 23 mutants, 23 killed, on the final code; the first run had no survivor either.
- **Gates**, every command exit 0: 1185 passed / 1 ignored per scheme, Miri `init_` 6 passed, clippy, fmt, the `bench_inputs` self-check, node-runtime with its thumbv6m build. They ran on `391e1e2`; `d9c60b1` after it changes a comment only.
- **Footprint** against `main`, same path (schnorr / bls-min-sig / bls-min-pk): node flash −840 / −836 / −836 B; static RAM, deepest task poll and the measured call stacks unchanged.
- **Code review:** no decision, 8 patches applied, 2 items deferred. 1186 passed / 1 ignored per scheme, 28 of 28 mutants killed, every gate exit 0 on `f7e2ad0`; the footprint is unchanged by the review.
- **Limits of the evidence:** the footprint does not contain the two queries, because neither the node nor the probe calls them yet. The two exits of the walk for a missing block-table entry and for a chain without a tail have no test: a Ready node holds its whole window, so no input reaches them. They bound the loop. The time of a full-window query was not measured; 0.9 to 1.1 s is an estimate from Story 12.3.

**Test ledger (DEC-402, DEC-592).** Tests are in `api/tests/query.rs` unless a file is named; the mutants are in `story-10-2-mutation.log`.

| AC | Tests | Mutants |
|---|---|---|
| AC1.3 | `value_state_is_answered_only_in_ready`; `collecting_gates_ready_only_queries` (`admission.rs`) | `balance-no-ready`, `utxo-no-ready` |
| AC2.1, 2.2 | `a_registered_node_has_a_balance_and_a_vote` | `id-*`, `balance-other-node`, `vote-other-node` |
| AC2.3 | `an_empty_account_is_not_an_unknown_node` | `id-ge`, `id-unchecked` |
| AC2.4 | `value_state_follows_the_active_branch` | `head-left-out`, `id-ge`, `undo-keeps-watermark` |
| AC3.1, 3.2 | `the_outputs_of_an_address_are_listed_from_the_head_down` | `index-*`, `address-ignored`, `first-*`, `order-bottom-up-in-block`, `amount-less-one`, `head-left-out` |
| AC3.1, 3.3 (spent) | `an_entry_can_be_spent_and_is_then_gone` | `bit-ignored` |
| AC3.3 (side branch) | `an_output_of_a_side_branch_is_not_listed` | `side-branch-leaks` |
| AC3.3 (below the tail), 3.4, 3.5 | `an_output_leaving_the_window_is_listed_once` | `no-tail-bound`, `tail-one-short`, `tail-one-long`, `tail-output-spendable` |
| AC2.1 (no read), 3.6, 4.1 (I/O), 4.2 | `an_unreadable_block_leaves_the_list_incomplete` | `balance-reads-storage`, `reads-every-block`, `fault-ends-walk`, `fault-forgotten` |
| AC4.1 (integrity), 4.3 | `a_corrupt_block_is_released_after_the_query` | `fault-ends-walk`, `fault-forgotten` |
| AC5 | the existing carry-forward and UTXO tests | `first-output-skipped`, `carry-bit-ignored` |
| AC7 | `the_value_answers_are_deterministic` | `query-notes-a-good-slot` dies in the other query tests; none kills this test alone |

### File List

- `moonblokz-blockchain`: `src/lib.rs`, `src/lifecycle.rs`, `src/available_utxo.rs`, `src/node_info.rs`, `src/api/{mod,outcomes,query,window}.rs`, `src/api/tests/{admission,carry_forward,query}.rs`
- `moonblokz-info`: `moonblokz-blockchain-architecture.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-decision-register.md`, `moonblokz-blockchain-concept.md`, `moonblokz-index.md`
- `story-10-2-review.html`
- `_bmad-output`: this file, `story-10-2-review.gates.log`, `story-10-2-mutation.log`, `story-10-2-footprint/`, `deferred-work.md`, `sprint-status.yaml`

### Change Log

- 2026-12-24: created; D1 open.
- 2026-12-24: D1 (a) ratified (DEC-610); built; status review.
- 2026-12-24: code review; eight patches applied; status done.
