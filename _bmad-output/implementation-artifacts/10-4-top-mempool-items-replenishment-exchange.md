# Story 10.4: Top-Mempool-Items Replenishment Exchange, the Responder (FR43)

Status: done
<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 is ratified: (f)** (Project Lead, 2026-12-24) → DEC-617: a node asks every 2 × ID 22, and the responder's limit stays ID 22. The epic-level decisions are ratified: DEC-602 (a state-changing call), DEC-603 (only includable transactions, judged before they are sent).
>
> **Register numbers.** D1 takes **DEC-617**; next free after this story: **DEC-618** and **O-065**, because the open KB PR #143 holds DEC-612 to DEC-615 and O-058 to O-064 (checked 2026-12-24). Check again before use.
>
> **Baselines (2026-12-24, `main`, clean, equal to `origin/main`):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-mempool` | `6eed51a` | The choice without own preference, the floor, `top_n_for_exchange` removed |
> | `moonblokz-blockchain` | `4ad1675` | The responder, its stream and its rate limit; the request period (D1); tests |
> | `moonblokz-info` | `071f94f` | Decision row, PRD FR43, architecture, operating model, AR-011 |
> | `moonblokz-node-rp2040`, `moonblokz-node-runtime` | `7698342`, `80ffc3b` | No change expected; footprint and build only |

## Story

As a node whose neighbour asks for mempool content,
I want to answer with one transaction it does not hold yet, drawn at random and still valid,
so that transactions spread over the network and every node has content for a block when it becomes the creator (FR43).

## Context

The request side is built: below the fill threshold a node sends the `hash_crc32` values of its includable transactions every ID 22, which D1 changes to 2 × ID 22 (`replenishment_snapshot`, `api/schedule.rs`; DEC-461). Nothing answers. This story builds the answer up to the outcome and corrects the period of the request; the radio messages belong to Story 12.6.

The epic's AC that names a read-only `query_top_mempool_items` and the iterator `top_n_for_exchange` is replaced by DEC-602 and DEC-603.

### Findings of create-story

Each says how it was established. "Tried" means run on 2026-12-24 in a throw-away copy of the baselines, Schnorr only; nothing of it is in the repositories.

- **F1: The rate limit as written refuses honest requests.** *Tried.* DEC-189 allows one answer per requester and ID 22. An honest requester asks exactly every ID 22 (DEC-461). The radio adds a random delay to every message, so a request that travelled faster than the last answered one arrives a little under ID 22 after it and gets nothing. One requester, 4 000 requests, uniformly distributed delay:

  | Request period | Limit | Refused | Mean time between two answers |
  |---|---|---|---|
  | ID 22 | ID 22 (as written) | 37 % | 1.58 × ID 22 |
  | ID 22 | ID 22 / 2 | 0 | 1 × ID 22 |
  | ID 22 | 2 × ID 22 | 61 % | 2.58 × ID 22 |
  | **2 × ID 22** | **ID 22** | **0** | **2 × ID 22** |

  Spreads of 1, 10 and 60 s gave the same shares. The first two rows were measured on the trial responder (4 000 requests), and all four in a separate simulation of the rule (300 000 requests). This is D1.
- **F2: The FR13 loop can be shared.** *Tried.* The part from the copied choice to the verdict (dry-run, verified bit, Deferred mark, draw again) moves into one function that takes the choice as a parameter. FR13's tests pass unchanged; the whole suite gave 1200 passed, 0 failed, three trial tests included.
- **F3: The mempool's choice needs two changes.** *Code reading, tried.* `choose_eligible` always prefers own entries, which FR43 must not, and it does not hand the stored `hash_crc32` to the predicate. Without that value the predicate would hash every entry, twice per draw.
- **F4: The fee floor needs an accessor.** *Code reading.* FR43 takes the lowest fee-per-byte "among the responder's own mempool transactions" that the snapshot names. That is every such entry, a Deferred one too: the requester lists only what it can include, so the entry is part of its content whatever the responder's marker says. No accessor returns fee and `hash_crc32` of every entry.
- **F5: A ring in answer order is enough for the limit.** *Code reading.* A requester is answered again only after its last entry has run out, so an entry never has to be refreshed or moved. Storing the instant until which the requester waits, instead of the instant of the answer, makes 0 the natural empty value: no marker and no special case for node id 0 or for a clock near 0.
- **F6: `[(u32, u64); 32]` takes 512 B, not 384.** *Tried (`size_of_val`).* The padding is a quarter of it. Two arrays, or packed 12 B entries as in `SupportDedupe`, take 384 B.
- **F7: A variant can be sent in vain.** *Code reading.* If the responder holds a transaction with the same uniqueness key but other bytes (another fee, say) than the requester, its `hash_crc32` is not in the snapshot. The requester answers `DuplicateInMempool`. Only the signer can make such variants, and a block that confirms one removes both. Accepted as it is; the snapshot cannot tell.
- **F8: Nothing calls the responder yet.** *Search.* `moonblokz-node-runtime` has no arm for the radio's `RequestNewMempoolItem`. The footprint will show the new state and the changed FR13 path, not the responder's code.
- **F9: What the longer period moves.** *Tried.* With the period doubled in `replenishment_tick`, three tests fail, all of which pin the old period: `the_first_request_waits_the_seeded_jitter_then_every_interval` and `an_excursion_above_never_requests_sooner_than_the_interval` (`tests/schedule.rs`), `a_parent_recovery_comes_before_a_replenishment` (`tests/pacing.rs`). `tests/bench_inputs.rs` also expects a request at `ID22`, one ID 22 after the one sent at 0 (lines 1435 and 1674); under the new period only the ones at `2 * ID22` are due. The trial's `cargo test --lib` **did not show it**, because that test is ignored by default; it runs as the gate's `bench_inputs` self-check. *(Code reading; the self-check was not run in the trial.)*

**Model scope (DEC-509):** none. The mempool is not part of the formal model, and the story changes no rule of what a node accepts, stores or selects as chain.

## Acceptance Criteria

*Written for D1 (f), ratified.*

**AC1: The contract.**
1. `receive_replenishment_request(&mut self, requester: u32, snapshot_hash_crc32s: &[u32], now: u64) -> CallResult<ReplenishmentRequestOutcome>`.
2. `ReplenishmentRequestOutcome` is `NotReady`, `Nothing` or `SendTransaction([u8; 32])`, the hash of the chosen transaction. `mempool_transaction` returns its bytes after the call.
3. Outside Ready, in Collecting and in Processing: `NotReady`, with no draw and nothing recorded.
4. It is a root like `receive_transaction`: `begin_call` first, `settle_call` last, in every outcome. The pending deadlines come back in the `NextCall`, and a node whose content falls below the threshold because the call marked entries Deferred schedules its own request.

**AC2: The candidates (DEC-603).**
1. Only transactions includable in the next block (`includable`). Left out, each tested with an entry that would otherwise be drawn: a Deferred one, an expired one, one whose reference lies above the next block, an unclean one at a clean slot.
2. An entry whose stored `hash_crc32` is in the snapshot is never returned.
3. An empty snapshot is valid: every candidate is open. A snapshot that names every candidate gives `Nothing`; so does an empty mempool.
4. Values the responder does not hold, repeated values and any order change nothing.
5. No size check: a candidate is returned although it would not fit beside the snapshot's transactions in one block.

**AC3: The choice (FR43).**
1. The floor is the lowest fee-per-byte among the responder's entries the snapshot names, Deferred ones included (F4), compared as a ratio, not by the fee alone. Tested with two lengths for which the two orders differ.
2. If candidates lie strictly above the floor, one of them is drawn, each with the same chance.
3. If none does, or the snapshot names no entry of the responder, one is drawn from all candidates, each with the same chance. Equal to the floor is not above it.
4. Own transactions have no preference. FR13 keeps its own preference.

**AC4: The judgement before sending (DEC-603).**
1. The drawn transaction passes FR14's chain half (`judge_on_chain`, without the scan) before it is returned.
2. One FR14 would not accept now is marked Deferred, stays in the mempool, and the draw is repeated, the entries above the floor first again. When none is left: `Nothing`.
3. A dry-run that verified every signature sets the entry's verified bit (DEC-374).
4. FR13 and this call use one implementation of the loop. FR13's tests pass without a changed assertion.

**AC5: The rate limit (DEC-189, D1).**
1. After an answer at `t` the same request — requester and snapshot, DEC-618 (code review) — gets `Nothing` until `t + ID 22`, and is served again from that instant on. Both sides of the boundary are tested.
2. Only `SendTransaction` counts. `Nothing` and `NotReady` leave no record: a requester with nothing to get is served as soon as something arrives.
3. Another requester is not affected.
4. 32 answers are remembered. The 33rd replaces the oldest, and no other.
5. A refused request draws nothing and judges nothing.
6. An honest requester is always answered: requests every 2 × ID 22, each with its own delay of up to a tenth of ID 22 (F1).
7. ID 22 is the value at the active head, read as the request side reads it (`replenishment_interval`). Tested with a configured value that is not the default.

**AC10: The request period (FR46, D1).**
1. While the content stays below the threshold, the next request comes 2 × ID 22 after the last one, without jitter.
2. The first request after a drop, a Ready entry or a restart still waits a uniform `j ∈ [0, ID 22]`.
3. A scheduled instant in the future survives an excursion above the threshold, so no request comes sooner than 2 × ID 22 after the last one.
4. The doubling cannot overflow at the largest ID 22 (`u32::MAX`).

**AC6: The random stream (DEC-377).**
1. The draws come from a stream of their own, a `Xoshiro256PlusPlus` seeded with the full `exchange` sub-seed. The label is pinned in `prng.rs`'s golden test and in the label-separation test.
2. The same seed and the same calls give the same answers; different seeds give different ones (FR63).
3. The stream moves only when there is a candidate, and no other stream moves with it.

**AC7: The unused iterator goes.** `top_n_for_exchange` and `TopNIter` are removed from `moonblokz-mempool`. Their tests of the FR45 order (fee-per-byte, own first, `hash_crc32`, bytes, no repetition) check `top_after` instead; none is dropped without a counterpart.

**AC8: The documentation of the call says:** the bytes are read in the same task, and `None` there means the entry left; the requester id is not signed, so the limit does not stop a sender that invents ids or snapshots (AR-011, DEC-618); the choice differs between nodes on purpose; what counts against the limit.

**AC9: Quality.** The gates per scheme in `moonblokz-mempool` and `moonblokz-blockchain`, Miri `init_` in both (new fields in `Blockchain::init`), `init` equal to `new`, the build of `moonblokz-node-runtime`, the footprint against `main` in the same path. All logged with exit codes.

## Decision

Checked against system-constraints §0.1 (DEC-139): the requester's schedule in place (DEC-461), the purpose of the limit (DEC-189, AR-011), the radio's load, and no new state in any option.

### D1: The request period and the responder's limit (F1)

DEC-189, PRD FR43 and the epic say: at most one answer per `mempool_replenishment_interval_ms`. The requester's period is the same value, fixed later (DEC-461); the two were not looked at together.

- **(f) Ask every 2 × ID 22, limit ID 22.** Amends DEC-461; DEC-189 stays as it is. Reasoning: an honest request then comes a whole ID 22 after the limit has run out, so the radio's delay cannot bring it under the limit. The network carries half as many requests as today, and half as many requests and answers as with (a); the Project Lead considers (a)'s traffic an unnecessary load on the radio. Cost: a node gets one transaction per neighbour every 2 × ID 22 (about 16.7 min at the default) instead of 1.58 × ID 22 under the rule as written, or 1 × ID 22 under (a). A chain that needs faster exchange sets a smaller ID 22. The first request's jitter stays `[0, ID 22]`, so a node whose content has just dropped is not made to wait longer.
- **(a) Limit of half the interval, period unchanged** (the first recommendation). Rejected: twice the radio traffic of (f) at the same ID 22.
- **(b) Both at the full interval, as written.** Rejected: about 37 % of the honest requests to a neighbour get nothing, and each of them has used airtime.
- **(c) The full interval less a fixed margin.** Rejected: the right margin depends on the radio's delays, which the blockchain does not know.
- **(d) Count by a schedule,** from when the last answer was due. Rejected: needs a rule for how early a request may come, which is (c)'s margin again.
- **(e) A new parameter.** Rejected: one more value every chain must set right in relation to ID 22.
- **(g) Period unchanged, limit 2 × ID 22.** Rejected: 61 % refused; the limit falls on a multiple of the period again.

**RATIFIED (f)** — Project Lead, 2026-12-24 → DEC-617

## Tasks / Subtasks

- [x] **Task 0: After ratification** (`moonblokz-info`, branch `story-10-4-replenishment-responder`, draft PR against `main`): register row DEC-617 with the rejected options, the amendment noted at DEC-461, and a note at DEC-189; PRD FR43 and FR46, their Provenance and the FR index.
- [x] **Task 1: The mempool (AC2, AC3, AC7)** in `moonblokz-mempool/src/lib.rs`, a branch and draft PR of its own.
  - [x] `choose_eligible`: whether own entries are preferred becomes a parameter, and the predicate also receives the stored `hash_crc32`.
  - [x] An accessor for the floor: fee and length of the entry with the lowest fee-per-byte among those whose `hash_crc32` a predicate accepts, Deferred ones included.
  - [x] Remove `top_n_for_exchange` and `TopNIter`; move their tests to `top_after`; correct the comments that name them.
- [x] **Task 2: The shared loop (AC4)** in `api/redissemination.rs`. FR13 first, with its tests green, before the responder is added.
- [x] **Task 3: State and stream (AC5, AC6).** The `exchange` label and stream, the ring of answers, in `api/mod.rs`, `api/genesis.rs` (`init` and `new`), `prng.rs` (module text, golden vector, separation test).
- [x] **Task 4: The call (AC1–AC6, AC8).** The outcome in `api/outcomes.rs`; the call and its rule in a new file `api/exchange.rs`.
- [x] **Task 4a: The request period (AC10)** in `api/schedule.rs` (`replenishment_tick`), with the comments there and at `replenishment_at` in `api/mod.rs`. Adapt the three tests of F9. In `bench_inputs.rs`, drop the two ticks at `ID22` that expect a request (F9), keep those at `2 * ID22`, and run its self-check, which `cargo test --lib` skips; its generated inputs then change for the next board run (12.6).
- [x] **Task 5: Tests (AC1–AC6)** in `api/tests/exchange.rs`; adapt `genesis.rs` (field lists) and `fees_of` in `mempool_drive.rs:870`, which reads each entry's stored fee through `top_n_for_exchange`: `top_after` returns no fee, so take it from the floor accessor, asked for that entry's `hash_crc32` alone. The fee must stay in the comparison.
- [x] **Task 6: Mutation run (DEC-592),** before the review. At least: no Ready check; the limit checked after the draw; the limit at half and at twice the interval; the request period at 1 × ID 22; the jitter up to 2 × ID 22; the boundary off by one; `Nothing` recorded; an answer not recorded; the ring one shorter; the ring replacing the newest; the requester ignored; the snapshot ignored; the snapshot's complement; the floor over includable entries only; the floor by fee instead of ratio; the floor as the highest; equal counted as above; no fallback; the fallback always; own preferred; own not preferred in FR13; `includable` left out; the dry-run left out; a refused entry not marked; a refused entry ends the call; the verified bit not kept; the draw from FR13's stream.
- [x] **Task 7: Gates and footprint (AC9).** Log in `story-10-4-review.gates.log`, with the exit code of every command and the head commit. The three schemes do not depend on each other: run them side by side.
- [x] **Task 8: Completion.** Test ledger with the mutant each test kills (DEC-402, DEC-592); the knowledge-base rows below; draft PRs against `main`, never stacked; `operating-model-built-check.py` and `terminology-check.py` without a finding; close the FR43 signature item in `deferred-work.md` (answered by DEC-602).

**Merge order:** the mempool PR and the blockchain PR belong together, because `choose_eligible` changes its signature. Mempool first, blockchain right after it; between the two, `main` of the blockchain does not build. The KB PR is independent.

### Review Findings

Code review, 2026-12-25 (three independent layers, every finding checked in the code): 2 decisions, 10 patches, 1 deferred. No wrong choice, floor, limit or period was found against the acceptance criteria.

- [x] [Review][Decision] **RD1 — a request forged in another node's name uses up that node's answer.** The wait is kept per requester id, and the id is not signed. A stranger that sends one request with the id of node X shortly before X asks makes every responder in range refuse X. Run: X served 0 of 20 times. AR-011 and DEC-602 accept only the opposite case, invented ids that get past the limit. The sender controls the trigger.
  - **(a), recommended:** the wait belongs to the requester *and* its snapshot: the entry keeps the first 4 bytes of a salted SHA-256 over both instead of the id, as the support relay does (DEC-230). Tried in a scratch copy: X served 20 of 20 times. If the stranger replays X's own snapshot, X's request is refused, but the answer sent instead is one X lacks, and it goes out on the radio X hears (20 of 20). Cost: no RAM for the ring, one or two hashes per request, 8 B for a salt of its own.
  - **(b)** accept it and state it in AR-011.
  - **(c)** no limit at all: saves the ring; a node repeating the same request is then answered every time.
  - **RATIFIED (a)** — Project Lead, 2026-12-25 → DEC-618. Only an answer starts the wait, as before (DEC-602).
- [x] [Review][Decision] **RD2 — "Deferred entries count for the floor" has no decision row.** Finding F4 and AC3.1 say it, the code does it, and PRD FR43 now states it, but only D1 was ratified. Recommended: ratify as built and register it. The alternative, only ordinary entries, sets the floor too high when the requester holds a transaction that is Deferred here, so better transactions are not preferred.
  - **RATIFIED as built** — Project Lead, 2026-12-25 → DEC-603 clarified.
- [x] [Review][Patch] **P1** — AC1.4 was proved for `Nothing` only: with the `NextCall` dropped after an answer and after `NotReady`, the whole suite passes. The one existing check accepts any earlier instant.
- [x] [Review][Patch] **P2** — "an honest request is never refused" (PRD FR43 and Provenance, algorithm document, DEC-189, a comment in `api/schedule.rs`) holds only between two requests of one stay in Ready with an unchanged ID 22. After a restart or a re-entry to Ready the next request comes within ID 22 and can be refused once.
- [x] [Review][Patch] **P3** — no test joins the real request schedule to the real wait of the responder: `an_honest_requester_is_always_answered` writes the period by hand.
- [x] [Review][Patch] **P4** — the documentation of the outcomes: `Nothing` also covers a local failure; `SendTransaction` can come from a call that left Ready because of a corrupt block (the bytes are then gone).
- [x] [Review][Patch] **P5** — the documentation of `draw_valid` names only entries a block invalidated; a failed read marks one Deferred too.
- [x] [Review][Patch] **P6** — without a floor the first pass over the pool cannot differ from the second; it is skipped when there is no floor.
- [x] [Review][Patch] **P7** — architecture: two size tables, the "LRU" that is a ring (also PRD FR43, AR-011, DEC-189, system constraints), the module list, and the status of DEC-377.
- [x] [Review][Patch] **P8** — six stale comments (`moonblokz-mempool/src/lib.rs`: three; `api/calls.rs`, `api/creation.rs`, `api/tests/bench_inputs.rs`).
- [x] [Review][Patch] **P9** — DEC-617 says answers cost half the airtime; against the rule as it was, requests halve and answers fall by about a fifth.
- [x] [Review][Patch] **P10** — not tested: the number of draws when an entry is refused and when the fallback is used; that the waits survive a re-entry to Collecting.
- [x] [Review][Defer] **W1** — a passing read error while an entry is judged marks a valid UTXO-spending transaction Deferred until the next block's re-evaluation. FR13 and the block fill (FR45) do the same since Epics 7 and 8; new is only that a request can lead there. The fault itself is the node's own.

Dismissed: a request with the node's own id (only a forged one can arrive; it costs what an invented id costs); the wait recorded when the same call finds a corrupt block (one lost round after a hardware fault); the cost of a very long snapshot (one radio packet bounds it, Story 12.6).

## Dev Notes

### What exists and must be used

| Need | Use | Where |
|---|---|---|
| Frame of a state-changing call | `begin_call`, `settle_call(before, now, Creation::Open, false, None)` | as in `receive_transaction`, `api/calls.rs` |
| Next block's head, height and sequence | `next_block` | as in `choose_redissemination` |
| Includable in the next block | `includable(tx, s, w, clean_slot)`, with `active_chain_length` and `is_clean_slot(s, verification_horizon)` | `api/creation.rs`; call it as `replenishment_snapshot` does |
| The dry-run | `judge_on_chain(&tx, next, false)` | `api/transaction_intake.rs` |
| Ratio comparison | `ratio_at_least` | `api/redissemination.rs` |
| ID 22 at the head | `replenishment_interval` (private today) | `api/schedule.rs` |
| Marks | `defer_where`, `mark_verified_where` by exact bytes | mempool |
| Pattern of a small ring with a cursor | `SupportDedupe` | `approval.rs` |
| Bytes of the answer | `mempool_transaction` | `api/calls.rs` |

### The rule in one place

1. Not Ready: `NotReady`.
2. An entry of the ring with this requester and `now < until`: `Nothing`.
3. Compute the floor once. The loop does not change it: an entry it marks Deferred is not in the snapshot.
4. Draw among the candidates above the floor; if there is none, among all candidates; if there is none, `Nothing`.
5. Judge the drawn one. Refused: mark it Deferred and go back to 4.
6. Record `(requester, now + ID 22)`, return the hash.

### Traps

- **Do not compute a CRC32.** The index entry holds it; hashing 128 entries twice per draw is wasted time.
- **Do not check the limit by comparing instants of answers.** Store the end of the wait (F5). Add with saturation.
- **Do not take the floor from `eligible_iter` or `top_after`.** Both leave Deferred entries out (F4).
- **One loop, one copy of its code.** It holds a `MAX_TRANSACTION_SIZE` buffer and reaches the deep dry-run. A generic closure compiles it twice; Story 10.2 lost about 1.6 KB of flash that way. In the trial a `&mut dyn FnMut` for the choice compiled and passed. Keep it `#[inline(never)]`, and compare FR13's stack path in the footprint with `main`.
- **Do not clear the ring on a re-entry to Collecting.** It holds instants, no chain state; the neighbours' waits stay true. A restart starts empty (FR59).
- **`Mempool::choose_eligible` calls its predicate twice per entry,** so the predicate must be pure.
- **An entry put straight into the pool must be one a real node could hold.** A fixture no valid node could reach is a wrong fixture, never a reason for a branch in the code (DEC-393).

### Fixtures

| Case | Fixture |
|---|---|
| Several valid transfers at different fees, a seed per node | `faulty_utxo_genesis_seeded(seed)` with `one(fee, 4, n)` and `own(…)` (`tests/redissemination.rs`), added by `submit` |
| An entry a block made invalid | the registration pair of `a_candidate_the_block_invalidated_is_not_sent` (`tests/redissemination.rs`); FR13 may already have marked it, so check that it is still ordinary before the request |
| Clean slot, future reference, Deferred entry | `the_snapshot_lists_the_includable_set_in_fr45_order` (`tests/schedule.rs`) |
| Expired entry | `the_snapshot_excludes_an_expired_entry` (`tests/schedule.rs`) |
| Different lengths for the ratio | a transfer and a registration or complex transaction |
| `hash_crc32` in a test | `crc32_ieee(&hash_of(bytes))` (`tests/schedule.rs`) |
| Collecting node | `new_test_chain` |
| Two nodes end to end | one node's `replenishment_snapshot` as the other's request |

The test mempool is full by bytes at 15 entries under `bls-min-pk`; keep the pools small. For equal chances, run many seeds or many requesters and assert that each candidate appears; do not assert frequencies tightly.

### Cost

- **RAM:** 384 B for the ring, 1 B for its cursor, 32 B for the stream, plus padding. The tightest scheme has a margin of 17.7 KB (`bls-min-sig`, Story 10.3's footprint). Architecture §7.1 already budgets the ring.
- **Time:** *estimated, not measured.* A few passes over 128 entries in RAM, then one dry-run. Usually no signature check, because the entry carries the verified bit; after a switch cleared the bits, one check per entry, once (0.24 / 13.4 / 14.2 s, Story 12.3).
- **Airtime:** every neighbour answers one request. Spacing their answers is the radio's subject (12.6).

### Knowledge-base scope

- Register: DEC-617; the status of DEC-189, DEC-602 and DEC-603.
- PRD: FR46 (the period, D1), FR43 (the floor counts Deferred entries, F4) and their digests.
- Configuration specification §4.1, ID 22: it is the responder's limit and the bound of the first delay; the request period is twice that.
- Architecture §3.1, §3.2 (the outcome), §3.3 (`choose_eligible`, the floor accessor, `top_n_for_exchange` gone), §7.1 (measured sizes).
- `moonblokz-blockchain-implementation.md`: the paragraph that names `top_n_for_exchange`.
- Operating model §2, the rows *Queries* and *Tick — mempool replenishment* (the period), and step 7 of the transaction flow.
- AR-011: built. Algorithm document, *Mempool replenishment*: the period.

### Not in this story

The radio layout of the request and the mapping of the answer to `AddTransaction` (12.6); the rest of the request side (built, 8.4); FR55 (10.5); a preference for what a requester lacks most.

### Learned in Stories 10.1 to 10.3

- One case, one test, one mutant: a test that names two cases can hide that only one is covered.
- An exclusion test needs an entry that would be chosen if the exclusion were missing. Show that first, for example with a second request that does not exclude it.
- Assert the outcome of every setup step (`submit`, `receive_block`), not only the last one.
- Restore a mutated source from a backup, compare it byte by byte, and give it a fresh modification time.
- No new dependency and no library question in this story, so no web research was done.

### References

- `epics.md`, Epic 10: *Epic-start reconciliation (2026-12-23)*, E10-7, E10-8; Story 10.4; Story 12.6
- `moonblokz-blockchain-prd.md`: FR1, FR13, FR14, FR15, FR30, FR43, FR45, FR46, FR63
- `moonblokz-blockchain-architecture.md`: §3.1, §3.2, §3.3, §7.1
- `moonblokz-decision-register.md`: DEC-189, 316, 368, 374, 376, 377, 378, 379, 382, 461, 602, 603
- `moonblokz-algorithmic-risk-register.md`: AR-011
- Story 10.3: `10-3-block-retrieval-query-ready-state-gated-active-chain-only.md`

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6

### Debug Log References

- `story-10-4-review.gates.log`, `story-10-4-mutation.log`, `story-10-4-footprint/`

### Completion Notes List

- **Tasks 0, 8:** DEC-617 registered; the knowledge base changed as the scope lists.
- **Task 1:** as planned. The order tests of the removed iterator check `top_after`; the "a prefix" assertion went with the count argument it tested.
- **Task 2:** the loop is `draw_valid` in `api/redissemination.rs`. FR13's tests passed on it before the responder existed, without a changed assertion.
- **Tasks 3, 4:** `api/exchange.rs`. The ring is two arrays and a cursor (392 B).
- **Task 4a:** the period is doubled; the three tests of F9 are adapted and the largest ID 22 has a test. The `bench_inputs` self-check passes; its generated inputs change for the next board run (12.6).
- **Mutation:** 42 mutants, 41 killed, 1 equivalent. The run found two test gaps, both closed: the start of the root, and FR13's preference for own transactions, which no blockchain test had pinned.
- **Gates**, every command exit 0, on blockchain `1b9bf1d` and mempool `ff5ca6b`: 1225 passed / 1 ignored and 59 passed per scheme, clippy, fmt, Miri `init_`, the `bench_inputs` self-check, node-runtime with its thumbv6m build.
- **Footprint** against `main`, same path: static RAM +424 B; the peak stack unchanged; node flash +48 / −20 / +264 B (Schnorr / `bls-min-sig` / `bls-min-pk`). Smallest margin 17 296 B.
- **After the code review** (blockchain `339c5fb`, mempool `a117b47`, knowledge base `fad44df`): 1231 passed / 1 ignored and 59 passed per scheme, all 28 gates exit 0 on `52bb300`, tests, clippy and fmt again on the head; 53 of 53 mutants killed (one first survived, the test was extended). Footprint against `main`: static RAM +432 B; the peak stack unchanged; node flash −140 / +108 / +344 B; smallest margin 17 288 B. The figures above are those of the dev story.
- **Limits of the evidence:** no node calls the responder yet, so its flash and stack are not in the footprint; they show up with Story 12.6. Its time was not measured on a board. The exchange of two nodes was tested without loss or delay on the radio.
- **Accepted residual (F7):** a fee variant of a transaction the requester holds can be sent in vain.

**Test ledger (DEC-402, DEC-592).** Tests are in `api/tests/exchange.rs` unless a file is named.

| AC | Tests | Mutants |
|---|---|---|
| AC1.1, 1.2 | `the_answer_is_read_by_its_hash` | by the signature |
| AC1.3 | `nothing_is_answered_outside_ready` | `no-ready-check` |
| AC1.4 | `a_call_that_empties_the_content_schedules_a_request`, `every_outcome_carries_the_pending_deadlines` | `no-begin-call`, `jitter-double`, `no-settle-with-an-answer`, `no-settle-when-not-ready`, `next-call-at-once` |
| AC2.1 | `a_deferred_entry_is_no_candidate`, `an_expired_entry_is_no_candidate`, `a_reference_above_the_next_block_is_no_candidate`, `an_unclean_entry_is_no_candidate_at_a_clean_slot` | `deferred-drawn`, `expiry-left-out`, `reference-left-out`, `clean-slot-left-out`, `includable-left-out` |
| AC2.2, 2.4 | `a_named_transaction_is_never_returned` | `snapshot-ignored`, `snapshot-complement` |
| AC2.3 | `the_snapshot_decides_what_is_open` | `snapshot-complement` |
| AC2.5 | `a_candidate_that_would_not_fit_beside_the_snapshot_is_returned` | `size-check` |
| AC3.1 | `the_floor_is_a_ratio_not_a_fee`, `a_named_deferred_entry_sets_the_floor`; `the_floor_is_the_lowest_ratio_among_the_accepted_entries` (mempool) | `floor-by-fee`, `floor-highest`, `floor-without-deferred`, `floor-over-all-entries` |
| AC3.2 | `the_draw_is_among_those_above_the_floor` | `fallback-always`, `equal-is-above` |
| AC3.3 | `without_one_above_the_floor_every_candidate_is_open` | `no-fallback`, `equal-is-above` |
| AC3.4 | `own_transactions_are_not_preferred`; `an_own_candidate_goes_first` (`redissemination.rs`) | `own-preferred`, `own-not-preferred-in-fr13` |
| AC4.1, 4.2 | `an_invalid_candidate_gives_way_to_a_valid_one_above_the_floor`, `only_invalid_candidates_give_nothing_and_start_no_wait` | `dry-run-left-out`, `refused-ends-the-call`, `refused-removed` |
| AC4.3 | `the_dry_runs_verification_is_kept` | `verified-bit-not-kept` |
| AC4.4 | FR13's tests in `redissemination.rs` | — |
| AC5.1, 5.3, 5.7 | `a_requester_waits_the_interval_after_an_answer` | `no-limit`, `limit-half`, `limit-double`, `limit-default-interval`, `boundary-*`, `requester-ignored`, `answer-not-recorded` |
| AC5.2 | `nothing_to_get_starts_no_wait` | `nothing-recorded` |
| AC5.1 (DEC-618) | `a_forged_request_does_not_use_up_the_nodes_answer`, `the_request_key_covers_the_whole_request`; `the_seed_labels_are_pinned` (`genesis.rs`) | `key-*`, `wrong-salt-label` |
| AC5.4 | `the_ring_forgets_the_oldest_answer_only`, `the_waits_survive_a_re_entry` | `ring-one-shorter`, `ring-replaces-newest`, `waits-cleared-at-re-entry` |
| AC5.5 | `a_refused_request_draws_nothing` (a judgement follows a draw) | `limit-after-the-draw` |
| AC5.6 | `an_honest_requester_is_always_answered`, `the_request_schedule_never_meets_the_wait` | `limit-double`, `period-once` |
| AC6 | `the_choice_replays_from_the_seed`, `the_stream_moves_alone_and_only_for_a_candidate`, `every_choice_is_one_draw`; `the_seed_labels_are_pinned` (`genesis.rs`), `sub_seeds_are_pinned` (`prng.rs`) | `fr13-stream`, `draw-without-candidate`, `extra-draw-in-the-fallback`, `wrong-label` |
| AC10 | `the_first_request_waits_the_seeded_jitter_then_every_interval`, `an_excursion_above_never_requests_sooner_than_the_interval`, `the_request_period_is_twice_the_largest_interval` (`schedule.rs`) | `period-once`, `period-u32`, `jitter-double` |
| both sides | `a_requester_catches_up_answer_by_answer` | `snapshot-ignored` |

### File List

- `moonblokz-mempool`: `src/lib.rs`, `README.md`
- `moonblokz-blockchain`: `src/api/{calls, creation, exchange (new), genesis, mod, outcomes, redissemination, schedule}.rs`, `src/prng.rs`, `src/api/tests/{exchange (new), bench_inputs, genesis, mempool_drive, mod, pacing, redissemination, schedule}.rs`
- `moonblokz-info`: decision register, PRD, FR index, architecture, algorithm, implementation, operating model, configuration specification, system constraints, risk register
- `_bmad-output`: this file, `sprint-status.yaml`, `deferred-work.md`, `epics.md`, the logs above

### Change Log

- 2026-12-24: created; D1 open.
- 2026-12-24: D1 (f) ratified (DEC-617); the request period added to the scope (AC10, Task 4a).
- 2026-12-24: built; status review.
- 2026-12-25: code review: RD1 (a) → DEC-618, RD2 → DEC-603 clarified, 10 patches, 1 deferred; status done.
