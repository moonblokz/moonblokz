# Story 11.2: Log Records of the Node, the Blocks and the Branches (FR64)

Status: done
<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 (b), D2 (a), D3 (e), D4 (b), D5 (a) and D6 (a) are ratified** (Project Lead, 2026-12-26) → DEC-644..649; RD1 (a) and RD2 (a) of the code review → DEC-650, DEC-651. The epic-level decisions are ratified: DEC-627 (levels), DEC-628 (catalogue of 33 records), DEC-629 (the split of 11.2 and 11.6), DEC-630 (the seed's fingerprint), DEC-634 (the feature only in `src/logging.rs`), DEC-635..642 (form and means, Story 11.1).
>
> **Register numbers.** D1–D6 have **DEC-644..649**; the code review has **DEC-650, DEC-651**; next free: **DEC-652** and **O-065** (checked 2026-12-26, no open PR in `moonblokz-info`). Check again before use.
>
> **Baselines (2026-12-26, `main`, clean):**
>
> | Repository | Commit | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `24191fe` | The records, the restart fix, tests |
> | `moonblokz-info` | `8791fe4` | Decision rows, PRD FR64 and FR59, operating model, architecture |
> | `moonblokz-node-rp2040` | `fb98bee` | Measured only (`footprint.py`); no change planned |
>
> These two were compared with `origin/main`: `moonblokz-blockchain` and `moonblokz-info`. Pull the others before measuring.

## Story

As a blockchain-module developer,
I want the records of the node's phases, its blocks, its branches and its faults written at the place where each takes effect, with the exact cause,
so that the log explains why two nodes hold different chains and why a node is stuck (FR64).

## Context

Story 11.1 built the means (`src/logging.rs`) and records 2 (`phase`) and 7 (`head`). This story writes records 1, 3–6, 8–16, 31 and 32, and the seed's fingerprint. Story 11.6 writes the rest: created blocks, support, twins, transactions, requests and trials.

Most of the work is not the log lines. The code reduces its causes on the way: a rule fails deep inside, and the place that acts on it only learns "invalid" or "local". The cause has to be carried there.

### Findings (create-story, 2026-12-26)

*Tried* means built and run in a scratch copy of the blockchain (Schnorr; `story-11-2-trial.diff`); *code reading* means read only.

- **F1: An unreadable store starts as a fresh node.** *Tried.* With an unreadable control plane and a slot that fails its integrity check or its read, `initialize_from_storage` answers `StartedCollecting`. The node would then write over the blocks it could not read. `durable_blocks_present` counts only slots that read well. This is D3.
- **F2: One passing read error at restart can cut a branch off for good.** *Tried.* The restart reads each block again to link it to its parent and, for a waiting branch, to learn the missing parent's hash. If that one read fails and the storage works again afterwards: (1) the parent is held, but the child is never linked to it; (2) the parent is missing: every request asks for the all-zero hash, and if the parent arrives by itself it is stored but the child is not linked to it either. Afterwards the parent counts as known, so another copy changes nothing. Only a restart, or the deletion of the blocks, ends this. This is D4.
- **F3: A currency total out of range is reported as a storage read error.** *Code reading.* `commit_block` (`api/step.rs`) returns `ProcessingError::StorageRead` when the new total does not fit. Its comment calls it an impossible state. With records this would be a wrong statement in the log. AC9.2 gives it its own variant.
- **F4: Causes are lost at seven kinds of places.** *Code reading.*

  | Where | What remains | What is lost |
  |---|---|---|
  | `Extension`, `ChildStep`, `PrePass` | invalid / local | the `ValidationReason`, the read that failed, the missing entry (6 and 10, 5 and 6 places) |
  | `AdmitError::InvalidExtension` (7 places) | nothing | head-extension rule, Tier 2 rule, tail-drop rule, carry-forward, vote arithmetic |
  | `HeldVotes` (4 places) | invalid / local | the vote engine's error |
  | `Tier1Failure::DeviationRun`, `ChainConfigContentRejected` | one word | which run or slot rule, which configuration check |
  | `commit_durable_chain_config` | `Err(())` | which of five steps failed |
  | `switch_admitted`, `consider`, `switch_target` | `false` or `None` | too short, no value, lower rank, outside the switch bound, history not retained |
  | `creation_gate_open`, `evaluate_stopping_condition`, `next_call` | `None`, or the smallest instant | which gate closed, why no chain qualifies, which term won |

- **F5: One gate reads the storage.** *Code reading.* `creation_gate_open` calls `holds_own_child`, which reads a header for each stored child of the head. Asking the gate a second time for record 8 would read again, and a read can note a corrupt slot. So the gate itself has to say why it is closed.
- **F6: Several states repeat.** *Code reading.* A slot that cannot be read is met again by every scan and in every call. `drive_forward_extension` runs in every `receive_block` that stores a block in Ready, and stops at the same next block each time while that block cannot be judged. `mark_active_head` tries a failed head mark again at the end of every call. All three would be `error!` or `warn!` lines without an end. This is D2.
- **F7: A corrupt or empty slot already has its own record.** *Code reading.* `read_noting` notes the first such slot, and the end of the call releases it (record 13). An input / output error is not noted and nothing is released. So a slot is told either by record 13 or by record 31, not by both.
- **F8: Large buffers are alive where records belong.** *Code reading.* `delete_subtree_with_followup` holds its list of blocks (2.6 KB at 654 slots), `run_processing_pass` a list of the same size and a block buffer (2 KB). The console's `log` takes about 2.5 KB of stack under a record.
- **F9: The restart scan bypasses the noting reader.** *Code reading.* `rebuild_block_tree_from_storage` reads the storage directly, because no tree exists yet. A dead flash chip has up to one error per slot there, 654 in all.

**Model scope (DEC-509):** none. No rule about blocks changes. D3 changes when a restart is refused, which no model covers.

### Outside inputs (DEC-621)

| Input | Who controls it | What it can cause here | Answer |
|---|---|---|---|
| Any block: valid, invalid, repeated, out of the window | Any sender, any number of times | One record 6 per block, `debug!` | The radio's rate bounds it. No sender reaches a level above `debug!` with a refused block (DEC-628) |
| Its sequence, creator, kind, hash | The sender; unsigned until the signature is checked | They appear in record 6 as claimed | Numbers and a hash only, no text. The cause tells whether the signature was reached |
| A block whose content fails deep in the check | A registered creator, in turn | Records 4, 6 or 11 with its cause; `warn!` for a full check that failed | At most three passes run in one call; each costs the node a full check, far more than its lines |
| Blocks that never connect | Any sender | Record 12 when they push out a branch, `debug!` | FR57 decides who goes; the record changes nothing |
| A branch that outranks the active one | Whoever extends it | Records 15 and 16; `warn!` if abandoned | FR58's bound; an abandoned switch deletes the invalid block |
| A configuration block with another content | Any sender | Record 6, cause `chain-config-mismatch-discarded` | `debug!`; nothing is stored |
| A slot that fails | The hardware | Records 13, 31, 10 | D2 bounds the repetition |
| The seed | The own board | Its fingerprint | One-way over 256 bits; the seed is never shown |

A sender can speed up the repetition of a hardware fault, because its blocks cause calls. With D2 as recommended the number of lines does not depend on the number of calls for one bad slot. For two or more bad slots met in turn it does; that needs broken hardware, which the sender does not control. No other residual is left.

## Acceptance Criteria

*Written for D1 to D6 as ratified.*

**AC1: Form, for every record of this story.**
1. The rules of Story 11.1: `record!` only, a constant name, `key=value` in a fixed order, a block as `<sequence>:<hash>`, no own identifier, seed, secret or received text, never a slot in place of a block's name. Records 13 and 31 name the slot **as well**, because the slot is what failed.
2. No record reads the storage, draws a random number or keeps state in a build without logging. `records_change_nothing` is extended by the new paths and passes with the feature off and on.
3. One event is told once:

   | Event | Told by | Not by |
   |---|---|---|
   | A block refused at admission | 6 | 11 |
   | Blocks deleted after a failed full check | 4 (end) | 11 |
   | Blocks deleted for room | 12 | 11 |
   | A corrupt or empty slot | 13 | 31 |
   | A configuration that failed the lock | 5 | 32 |
   | The block that leaves the horizon at a new head | nobody: it is no deletion | 11 |

   Two records may name one event where they say different things: 6 and 31 for a failed save (the outcome for the block, the fault of the slot); 32 and the record of the operation that an impossible state ended.

**AC2: Construction and restart.**
1. **Fingerprint**, `seed`, `info!`: `fingerprint=`, the first 8 bytes of `SHA-256("MoonBlokz/seed-fingerprint/v1" ‖ node_seed)` in hexadecimal. Written once in `init`, before record 1. With logging off the hash is not computed. A golden value pins it.
2. **Record 1**, `boot` and `boot-end`, `info!`. `boot` is written when the tree is rebuilt and before the full check, which can take hours: blocks found, slots skipped, the first skipped slot and its error, links repaired, configuration (`locked`, `loaded`, `none`), `W` and `H`. `boot-end`: result, phase, head. A refused restart writes `boot-end` only, at `error!`, with the exact cause: already initialized, control plane (with the storage's error), configuration (which of the three checks), no usable block.
3. The scan writes no record 31 (F9); `boot` carries its counts.
4. **The restart fix (D3).** If the control plane cannot be read, for whatever reason, the restart is `Rejected(ControlPlaneUnreadable)`, and no slot is read. Tested: never written, corrupted, and a failed read, each with empty slots and with blocks; and an initialized store with empty slots, which still starts as `StartedCollecting`. The test `fr59_an_empty_store_is_a_fresh_join_even_without_a_control_plane` is turned round.
5. **The failed later read (D4).** A block whose read for the link or for the missing parent's hash fails is left out and counted as skipped. Tested: the parent held and the parent missing; in both cases the branch is whole again once the blocks arrive.

**AC3: The way to Ready.**
1. **Record 3**, `collecting`, `debug!`: written when a stored block or a restart leaves the node without a candidate. Best chain's tip and length, the length needed, reason: `too-short`, `no-configuration`, `excluded-by-marks`, `broken-link`. Not written by the evaluation at the end of a call (`settle_call`).
2. **Record 4**, `check` every 64 blocks and `check-end` *(D6: no start line)*. `check`: tip, position, length. `check-end`: `info!` if valid, `warn!` if not; tip, length, result, and on a failure the block, the exact `ValidationReason` or local fault, and the number of blocks deleted. One `check-end` per pass, at most three in a call. A pass that ends because the candidate's own configuration is adopted says so and is no failure.
3. **Record 5**, `config`, `info!`: `loaded`, `dropped`, `locked`; `error!` for `lock-failed`. Source block, whole digest of the content, cause. A failed lock names the step: unreadable, unparsable, differs from the loaded content, storage write, refused by the configuration module. Genesis writes `locked`.

**AC4: A received block.**
1. **Record 6**, `block`, `debug!`: exactly one per call of `receive_block`. Sequence and hash, creator, kind, result, cause.
2. Results: `head`, `held`, `side`, `orphan`, `stored` (kept, but a local fault prevented the judgement; with its cause), `known`, `refused`. In Collecting a stored block is `side` if its parent is held and `orphan` if not.
3. The cause of a refusal is exact: the `Tier1Failure`, with the run or slot rule and the configuration check named; the Tier 2 or Tier 3 `ValidationReason`; the tail-drop rule; the vote engine's error; no room; the storage's error; a refused restart.
4. FR17: cause `chain-config-mismatch-discarded`; hash, sequence and creator are in the record. FR60: `long-disconnect-detected` for a block too far ahead and `below-bound` for one below the switch bound, both with `window=<tail>..<head>`.
5. The outcomes carry no cause: `ReceiveBlockOutcome`, `ReceiveTransactionOutcome` and `ReceiveSupportOutcome` are unchanged, and a failed save stays `Rejected(Unstorable)` (DEC-463).

**AC5: The head.**
1. **Record 8**, `next`, `debug!`: once per call that changed the head, at its end. Next sequence, first creator, own rank, what the block owes, why this node may not create (`none` if it may), next wake-up and its reason. The gate returns its reason (F5).
2. **Record 9**, `released`, `debug!`: the held block, and `head`, `replaced` (another head at the end of the call) or `invalid` with its cause.
3. **Record 10**, `stalled`, `warn!`: the next block and the local cause, also for a held block whose release failed locally. Bounded by D2.

**AC6: Branches.**
1. **Record 11**, `deleted`, `debug!`: first block, count, cause: `invalid` with the rule, `forged`, `configuration`, `too-large`, `head-marks`, `out-of-reach`. One per subtree. Nothing deleted, no record.
2. **Record 12**, `evicted`, `debug!`: its tip, blocks removed, value (`none` if it had none), the block that needed the room (`none` at a restart).
3. **Record 13**, `slot-released`, `error!`: slot, block, whether it was active.
4. **Record 14**, `joined`, `debug!`: tip, value, active value.
5. **Record 15**, `compare`, `debug!`: one per comparison that has another tip. Tip, both values, decision: `taken`, `lower`, `too-short`, `no-value`, `no-common-block`, `out-of-bound`, `history-missing`, `forged`, `local:<cause>`. With several tips it names the highest-ranked one that may be taken. If none may, it names the refused one with the highest value, and among equal values the highest sequence; only the tip of a branch counts, not a block of the active chain or one inside a branch.
6. **Record 16**, `switch` and `switch-end`, `info!`; the end is `warn!` if abandoned. Old and new tip, common ancestor; at the end the blocks undone and applied, the result, and the cause if abandoned. The adopted blocks follow as `head` lines (DEC-636).

**AC7: Faults.**
1. **Record 31**, `storage-error`, `error!`: slot (`none` for the control plane), operation (`read`, `save`, `mark`, `read-mark`, `control-read`, `control-write`), kind, with the backend's code. Bounded by D2.
2. **Record 32**, `impossible`, `error!`: `site=` a constant word and the values at hand (D5).

**AC8: The repetition (D2).** Tested: one bad slot read in many calls gives one line; it gives a second one after it has worked in between; two bad slots give a line at each change between them; a stalled block gives one line until the head or the next block changes.

**AC9: Causes.**
1. Every word comes from a match without a catch-all arm, so a new variant does not compile without one. No two variants of one type share a word.
2. The currency total out of range gets its own `ProcessingError` variant (F3). It stays a local fault: no evidence, nothing deleted.
3. The verdict types carry the typed error in both builds (D1): `Extension`, `ChildStep`, `PrePass`, `AdmitError`, `HeldVotes`, the run rule and the configuration error in `Tier1Failure`; the lock's step, the switch bound and the creation gate return their own reason. Tests check the reason itself, in both builds.

**AC10: Cost (NFR13, NFR14).** Same-path measurement against `main` for each of the three schemes. Feature off: flash grows only by the typed errors (D1; measured at 1.5 KB together with the restart fixes and F3), static RAM is equal, the node's peak does not grow; single public calls need up to 8 B more stack, the restart up to 176 B, below the peak. Feature on: flash, static RAM, peak and margin recorded in system-constraints §3.2; the 264 KB inequality holds; `footprint.py` counts the logger's stack.

**AC11: Quality.** One test and one mutant per record and per cause (DEC-592); a cause that no test can reach is listed with the reason why. Gates per scheme with the feature off and on; Miri `init_`; the build of the node runtime and of the firmware with the feature on and off. All logged with exit codes.

## Decisions

Checked against system-constraints §0.1 (DEC-139): FR64's text, RAM and flash, the stack margin (DEC-137), the exact-evidence rule (DEC-019).

### D1: How the exact cause travels to the record (F4)

Measured on 2026-12-26 at the Project Lead's request: (a), (b) and (b′) built at the same places in a scratch copy, with the same three log calls, against `main` in the same path. A second measurement of `main` gave the same numbers. The variants compile; the test suite was not run on them.

| Difference to `main`, Schnorr / `bls-min-sig` / `bls-min-pk` | (a) | (b) | (b′) |
|---|---|---|---|
| Node flash, logging off | −16 / −12 / −12 B | +416 / +376 / +388 B | −16 / −12 / −12 B |
| Blockchain flash with every public call, logging off | −16 / −12 / −12 B | +496 / +476 / +464 B | −16 / −12 / −12 B |
| Static RAM; stack peak of the node and of every public call, logging off | 0 | 0 | 0 |
| Node flash, logging on (the three log calls included) | +3 416 / +3 320 / +3 324 B | +2 520 / +2 404 / +2 400 B | +2 520 / +2 404 / +2 400 B |
| Node stack peak, logging on | 0 / +72 / 0 B | 0 / +72 / 0 B | 0 / +72 / 0 B |

- **(a) A word (`Cause`) inside the existing variants: `Extension::Invalid(cause)` and so on.** Free with logging off. Rejected: about 900 B more flash than (b) with logging on, because the error is turned into a word at every place that makes a verdict; it carries no values, and the verdict has no error code of its own.
- **(b) The typed error itself in the variants, also without logging: `Extension::Invalid(ProcessingError)` and so on.** Reasoning (Project Lead): the error codes are cleaner and more logical, and no wrapper stands in the code that the behaviour does not need. The reason of a verdict is part of the verdict, not of the log; tests can check the exact reason in a build without logging too. The word is chosen in one place, where the record is written. Cost: 376 to 416 B of the node's flash with logging off, of about 540 KB free; no RAM, no stack; 40 to 50 places in the code change. Fields that nobody reads without logging need `allow(dead_code)`, as `ProcessingError` has today.
- **(b′) The typed error in a `Note`: `Extension::Invalid(Note<ProcessingError>)`.** Free with logging off, as cheap as (b) with it on. Recommended after the measurement; rejected by the Project Lead: it puts a wrapper that only the log needs into the verdict types, to save 0.4 KB.
- **(c) A field `last_cause` in `Blockchain`, written where a rule fails.** Rejected: small in code, but a trial or a second block overwrites it, and a forgotten reset names an old cause. A wrong cause is worse than none.
- **(d) A record where each rule fails.** Rejected: the same rule runs on trial, so the log would report refusals that did not happen (DEC-627).

**RATIFIED (b)** — Project Lead, 2026-12-26 → DEC-644. It amends FR64 and DEC-628, which ask that a cause carried for the log has size zero with logging off: **the typed error of a rule is part of the verdict and stays in every build; the records, and data gathered only for them, cost nothing with logging off.** `Note` and `Cause` stay for such data, for example the facts of the `head` record and the reason for leaving Ready.

### D2: How a repeating fault is bounded (F6, F7)

- **(a) A fault is written when it differs from the last one written; success at the same place forgets it.** One remembered pair (slot, operation) for record 31, one remembered block for record 10, both of size zero with logging off. Corrupt and empty slots are not written as record 31, because record 13 tells them. Reasoning: this is FR64's rule that a repeating state is written at the event that changes it. A slot that fails now and then shows each time it starts to fail again. Cost: about 16 B of RAM with logging on (calculated). Limit: two bad slots met in turn write a line at each change.
- **(b) Once per call.** Rejected: a permanently bad slot writes a line for every block received, and at `error!` a sender would set the pace.
- **(c) One mark per slot.** Rejected: 654 B of RAM (82 B as bits, whose array size stable Rust cannot derive from `MAX_BLOCKS`), to cover chips with several bad slots.
- **(d) No bound.** Rejected: one scan can meet a slot many times; the console's ten places would hold nothing else.

**RATIFIED (a)** — Project Lead, 2026-12-26 → DEC-645

### D3: The store that cannot be read (F1)

- **(a) Any slot error except "empty" counts as a block that is present.** The fix as it was proposed. Rejected: a corrupted control plane over empty slots still starts as a fresh node.
- **(b) As (a), and only a control plane that was never written allows a fresh start.** Recommended first. Rejected: two more conditions, and it still asks the slots a question whose answer does not matter.
- **(c) A story of its own, later; (d) leave it.** Rejected: the change is small and removes code, and record 1 names this cause anyway.
- **(e) Without a readable control plane the node is not initialized and does not start, whatever the slots hold.** Reasoning (Project Lead): the control plane is stored three times; if none of the copies can be read, that is reason enough to treat the node as uninitialized, and without its private key a node cannot work anyway. In the module it follows as well: the configuration lock is written into the control plane, so such a node could never reach Ready, and `process_genesis` refuses the same state already (`StorageNotInitialized`). The firmware does the same today: it goes back to provisioning, and asks for `/E_` first unless the control plane was never written. A new node is not affected: `/I_` has written its control plane, its slots are empty, and it starts as `StartedCollecting`. `durable_blocks_present` goes away. *Tried* (Schnorr): 1251 passed, 1 ignored, 1 failed: `fr59_an_empty_store_is_a_fresh_join_even_without_a_control_plane`, which pins the old rule.

**RATIFIED (e)** — Project Lead, 2026-12-26 → DEC-646

### D4: The branch cut off by a failed read at restart (F2)

- **(a) Story 11.6, with record 28.** Recommended first, when only the all-zero request was known. Record 28 reports a parent that cannot be asked for, but the lost link is a fault of the restart, not of the request.
- **(b) Here: a block whose repeated read fails at restart is left out, as one whose first read fails is today.** Reasoning: the restart already has the rule that a slot which cannot be understood is skipped and must not cost the node its chain; it only does not apply it to its later reads. Without the block its descendants wait for it by its hash, which they carry themselves, and the network supplies it again. So no block stays in the table without its link or its missing parent's hash, and no state has to remember a read that is still owed. The skipped slot is counted in record 1. Cost: one block to fetch again, after a read error that is rare. Not tried yet; the trial tests of F2 are the failing tests to begin with.
- **(c) Try the read again in every later call until it succeeds.** Rejected: it needs a mark for each branch and a check in every call, for a fault that belongs to the restart.
- **(d) Accept it.** Rejected: the branch, which may be the best one, stays unusable until the next restart.

**RATIFIED (b)** — Project Lead, 2026-12-26 → DEC-647

### D5: Which guards write record 32, and how a site is named

- **(a) Every guard that neither an input nor a storage fault can reach, and only those; the site is a constant word.** If the guard also ends an operation, that operation's own record follows as usual: record 6 is `debug!`, and a programming error must not depend on that level. The dev-story lists every candidate with the reason why it cannot be reached (DEC-511). Candidates from the code reading: the failed tail advance in `commit_switch` and in `promote_head_extension`, a restored value that differs from the recorded one in `restore_original`, the value check and the release check in `switch_toward`, `MarkOverflow` in the full check, a currency total out of range. A guard that a failed read can reach, such as `MissingBlock` in the pass or a dangling parent, is the cause of its outcome's record instead. Reasoning: record 32 means a programming error; it loses that meaning if a bad slot can cause it.
- **(b) Every defensive branch.** Rejected: dozens of places, most of them reachable by a failed read, so `error!` would point at the code where the hardware is at fault.
- **(c) File and line as the site.** Rejected: the paths cost flash, and a line number means something only together with the exact commit.
- **(d) Remove the unreachable guards instead.** Rejected: a guard goes only by its own decision (DEC-511), and these keep a damaged state from spreading.

**RATIFIED (a)** — Project Lead, 2026-12-26 → DEC-648

### D6: Whether record 4 keeps a start line

- **(a) No.** `phase from=collecting to=processing … tip=` is written at the same moment and names the tip (DEC-641). Position and length follow in the progress lines and at the end. This amends DEC-627, which asks for a start record of the pass: the `phase` line is that record.
- **(b) A start line with tip and length.** Rejected: two lines at the same instant that differ in one number.
- **(c) The length as a further field of the `phase` line.** Rejected: that line is shared by all phase changes and is already built and pinned. The length is in the first progress line.

**RATIFIED (a)** — Project Lead, 2026-12-26 → DEC-649. It amends DEC-627: the `phase` line is the start record of the full check.

## Tasks / Subtasks

- [x] **Task 0: After ratification** (`moonblokz-info`, branch `story-11-2-log-records`, draft PR against `main`): register rows for D1–D6 with the rejected options; the amendments of DEC-628 (D1) and DEC-627 (D6); PRD FR64 (the typed errors, the names, record 4, records 13 and 31, the repetition), PRD FR59 with its digest (D3); operating model T0 and the restart table, step 1 (unreadable: always `Rejected`) and the rebuild (a later failed read leaves the block out); architecture §3.6's outcome list and boot table. `epics.md`: the notes this story settles.
- [x] **Task 1: The causes (D1, AC9).** Words for `Tier1Failure`, `ValidationReason`, `ProcessingError`, `VoteEngineError` and `StorageError`; the typed error in the verdict types (D1); the run rule, the configuration check and the lock's step carried out. No record yet: both suites pass.
- [x] **Task 2: Construction and restart (AC2).** The failing tests of D3 and D4 first, from `story-11-2-trial.diff`; then the two fixes, the fingerprint and record 1.
- [x] **Task 3: The way to Ready (AC3).** Records 3, 4 and 5.
- [x] **Task 4: A received block (AC4).** Record 6. Remove the placeholders in `intake.rs`.
- [x] **Task 5: The head (AC5).** Records 8, 9 and 10; `creation_gate_open` returns its reason, `next_call` the term that won.
- [x] **Task 6: Branches (AC6).** Records 11 to 16. Remove the placeholders in `switch.rs`, `forward.rs`, `pacing.rs` and `twin.rs`; those in `twin.rs` keep a note for record 24 (11.6).
- [x] **Task 7: Faults (AC7, AC8).** Records 31 and 32, the bound, the list of unreachable sites.
- [x] **Task 8: Mutation run (DEC-592),** before the review. At least: each cause replaced by its neighbour; a deletion told twice; the count read after the deletion; the name read after the slot is freed; `boot` after the full check; a `check` at every block; `next` in a call that did not change the head; the gate asked twice; the bound never forgets, or always writes; a corrupt slot also as record 31; an unreadable control plane starts as a fresh node; the fingerprint without its domain; the start of a switch before its check.
- [x] **Task 9: Gates and measurements (AC10, AC11).** Log in `story-11-2-review.gates.log` with the exit code of every command and the head commits. Run schemes and features side by side.
- [x] **Task 10: Completion.** Test ledger (DEC-402); draft PRs against `main`, never stacked; `operating-model-built-check.py` and `terminology-check.py` without a finding; the entries of `deferred-work.md` this story closes: FR60 and FR17 records, promotion and deletion events, the placeholder in `commit_switch`, the reclamation and bound-discard records, the unreadable store. Last: a search for the old wording (DEC-624), "FR64 (Stories 11.2, 11.6)" and "Deferred" in the source included.

**Merge order:** none; the two PRs are independent.

### Review Findings

Code review of 2026-12-26 on blockchain `77f9033` and knowledge base `cccaeba`: Blind Hunter, Edge Case Hunter, Acceptance Auditor. No layer failed. "Tried" means run as a test on a copy.

- [x] [Review][Decision] RD1: A lasting local fault repeats `warn!`/`error!` lines at every received block — While the node collects, each accepted block starts the full check again. If the check fails each time by the node's own fault (a failed lock write, an unreadable block), each block gives `phase` twice at `info!` and `check-end` at `warn!` or `config result=lock-failed` at `error!`. A sender sets the pace, which DEC-628 and DEC-645 exclude; record 4 and 5 were not named there. (edge, tried) **Decided (Project Lead, 2026-12-26): (a) → DEC-650.** The first failure keeps its level; while the check fails again with the same cause, its lines are `debug!`; another cause or a success is written at the usual level. The key is the cause, not the tip, which changes with every block. Rejected: (b) no line for a repeat (the retries are not visible at `debug!` either); (c) no change (the console queue fills while the fault is being looked for).
- [x] [Review][Decision] RD2: One failed later read can end a restart — A store whose only usable block fails its second read now answers `NoUsableTree` and the node refuses every block until the next restart; before D4 it kept collecting. It follows from D4 and the older rule, but nobody decided it. (auditor) **Decided (Project Lead, 2026-12-26): (a) → DEC-651.** The restart is refused whenever slots were not empty and the tree ends empty, whichever read failed. Rejected: (b) refuse only when every first read failed (new blocks can be saved over old ones that a later restart may read); (c) a second scan before the refusal (code and tests for a passing read error that the RP2040 cannot report, DEC-589).
- [x] [Review][Patch] P1: The refusal `NoUsableTree` is bypassed when branches were evicted first: the tree is empty, the count is not, and the next block is saved over an old one; judge by the tree, not by the count (edge+blind, tried) [src/api/restart.rs:initialize_from_storage]
- [x] [Review][Patch] P2: A corrupt block left out at the restart stays noted as corrupt, so a second corrupt slot met by the full check is not released and the node waits without a deadline (edge+blind, tried) [src/api/restart.rs:leave_out]
- [x] [Review][Patch] P3: Record 15 names a block of the active chain, or one inside a side branch, as a tip that may not be taken, at every parent recovery (AC6.5) (edge+auditor, tried) [src/api/switch.rs:higher_refused]
- [x] [Review][Patch] P4: Two operations that fail on one slot (reading and writing the head mark) write two `error!` lines in every call; remember the failed operations of the slot, not one (AC7.1, DEC-645) (auditor) [src/api/fact.rs:SlotFaults]
- [x] [Review][Patch] P5: `records_change_nothing` was not extended by the new paths (AC1.2) (auditor) [src/api/tests/logging.rs]
- [x] [Review][Patch] P6: Record 10 is not forgotten when a switch or a return to Collecting changes the head (AC8) (all three) [src/api/forward.rs, src/api/switch.rs]
- [x] [Review][Patch] P7: Record 3 is missing when the node leaves Ready, releases a slot or loses its configuration in the check and has no candidate (AC3.1) (edge+auditor) [src/api/switch.rs:reenter_collecting_from, src/api/head_mark.rs, src/api/acquisition.rs]
- [x] [Review][Patch] P8: `boot blocks=` counts blocks that the bounding of the heads or the marks removed again (edge+blind, tried) [src/api/restart.rs]
- [x] [Review][Patch] P9: A refused restart does not write how many slots failed and with what error (blind) [src/api/restart.rs]
- [x] [Review][Patch] P10: Causes less exact than the fault: `undo` for three faults, `storage-read` for a vote engine that is not usable and for missing blocks in the window gate, a failed adoption of a configuration without a cause (AC6.6, AC9) (auditor+blind) [src/api/switch.rs:undo_active_head, src/api/pacing.rs:judge_held_votes, src/api/forward.rs, src/api/chain_config.rs]
- [x] [Review][Patch] P11: `check-end result=invalid` names no block for a vote error although the tip is deleted (blind) [src/api/acquisition.rs:recover_from_failed_pass]
- [x] [Review][Patch] P12: Record 9 says `head` when the call goes on to a return to Collecting (AC5.2) (auditor) [src/api/pacing.rs:release_tick]
- [x] [Review][Patch] P13: No record 8 after the genesis call (AC5.1) (auditor) [src/api: process_genesis]
- [x] [Review][Patch] P14: Unlisted RAM-only guards without record 32 (`judge_head_extension`, `in_place_switch_allowed`, `switch_signature_prepass`, `walk_side_branch`); a record or a listed reason for each (AC7.2, DEC-648) (auditor)
- [x] [Review][Patch] P15: Tests: `no-room`, the real path of `excluded-by-marks`, record 3 at a restart, a dropped configuration on a real path (AC11) (auditor+blind)
- [x] [Review][Patch] P16: `note_steps` subtracts without saturation on the paths where a block was lost (blind) [src/api/switch.rs:note_steps]
- [x] [Review][Patch] P17: Texts: AC6.5's rank of refused tips, AC10's figures (0.8 instead of 0.4 KB without logging; +8 B in single calls), the mutation rows, the PRD rows of records 1, 9 and 15, the misplaced comment in `eviction.rs` (auditor+blind)

Dismissed, 7: the release path without `release_call` (both ask the same predicate); equality by word in tests (the words are what the records show); a healthy branch evicted before an unreadable one is left out (rare, fetched again); the work of records 3 and 11 (only with logging); the fingerprint's wording (the seed has 256 bits, DEC-630); the inlining of `SupportDedupe::new` in every build (measured, stated); a missing active head in `switch_target` (cannot occur in Ready).

## Dev Notes

### Where the records are written

| Record | Place |
|---|---|
| fingerprint | `init` (`api/genesis.rs`); the function beside `derive_subseed` (`prng.rs`) |
| 1 | `initialize_from_storage` (`api/restart.rs`). `RebuildStats` has the counts; the first skipped slot is a `Note` in it. `unlink_dangling_parents` returns how many links it repaired |
| 3 | after `evaluate_stopping_condition` returned `None`, in `receive_block` and at a restart. `receive_block` does not evaluate at all without a configuration: that is the reason `no-configuration` |
| 4 | the forward walk of `run_processing_pass` (progress); `drive_dominant_chain_acquisition` (end) |
| 5 | `load_tentative` in `admit_resolved` (`api/admission.rs`), `adopt_candidate_chain_config` and `reestablish_tentative_chain_config`; every `discard_tentative` that had one loaded; `commit_durable_chain_config`; genesis |
| 6 | the exits of `classify_block` (`intake.rs`), and `receive_block` for a refused restart |
| 8 | the end of `settle_call` (`api/schedule.rs`), after its loop |
| 9 | `on_tick` / `release_tick` (`api/pacing.rs`) |
| 10 | `ChildStep::Local` in `drive_forward_extension` (`api/forward.rs`), `Release::Refused` |
| 11 | the callers of `delete_subtree_with_followup`: `drive_forward_extension`, `connect_side_branches`, `delete_offender`, `release_tick`, the two clean-ups at the lock, `adopt_candidate_chain_config`, `reclaim_out_of_bound` and `delete_forks_at` (`api/window.rs`); `drop_blocks_the_marks_exclude` (`api/head_mark.rs`) has its own loop |
| 12 | the three callers of `evict`: two in `api/admission.rs`, one in `rebuild_chain_heads` (`api/eviction.rs`) |
| 13 | `release_corrupt_slot` (`api/head_mark.rs`), name and flag taken before the delete |
| 14 | `connect_side_branches`, `connect_judged_side_block` |
| 15 | `switch_with_retry` / `switch_target`, and the refusals at the start of `switch_toward` (`api/switch.rs`) |
| 16 | `switch_toward`: the start after its pre-check, the end at each way out |
| 31 | `read_noting` (`api/fact.rs`), `persist`, `mark_active_head`, `is_marked`, `set_chain_configuration`, `load_control_data` |

### Traps

- **Take a block's name before its slot is freed.** `Name` copies sequence and hash, so it can be made first and written later.
- **Write no record while a large buffer is alive (F8).** `delete_subtree_with_followup` returns the count: write in the caller, after it returned. The progress line of the full check cannot avoid it; `footprint.py` shows what it costs.
- **A record in `read_noting` stands under every read,** so also at the deepest one. Put it out of line and cold. If the peak grows, this is the first suspect.
- **`read_noting` gets the cells, not `self`.** Put the remembered fault beside `corrupt_slot`, in one small type, instead of a further parameter at each call.
- **`record!` with the feature off still type-checks its arguments.** A value needed only for the record is a `Note`; a loop only for the record stands under `logging::ON`.
- **`switch_with_retry` goes through several targets** after a deletion: each comparison has its own record 15, each attempt its own pair of record 16.
- **`release_tick` promotes first and compares later:** decide between `head` and `replaced` at the end of the tick, not after the promotion.
- **The end of a call runs in a loop** (`settle_call`), once per released slot. Record 8 is written after the loop.
- **A trial writes nothing above `trace!`.** The pre-check of a switch, a side branch's walk and the vote step of a held block run on trial; their causes go to the outcome's record. A storage error is no trial: it is written wherever it happens.
- **An eviction inside a switch is final** and is written even if the switch is undone.
- **`Tier1Failure` and `ValidationReason` have variants with the same meaning,** for example a creator signature. The same word is fine across types; result and record tell where it was found.
- **A new field in `Blockchain`** goes into `init`, into `new` and into the three tests that take the structure apart (`tests/genesis.rs`). Miri `init_` checks it.
- **`cargo … $FLAGS` with several flags in one variable** is one word in zsh; run such loops under `bash -c`.

### Fixtures

Tests stand in `api/tests/logging.rs` and use `listen()` and `heard()`.

| Case | Fixture |
|---|---|
| Joining node: records 3, 4, 5, 6, 8 | `world()` (`tests/head_mark.rs`) |
| Failed full check, second pass, adopted configuration | `fr8_two_differing_config_contents_take_the_hard_rollback`, `fr8_mismatch_adopts_candidate_content_and_reruns_in_one_call` (`tests/chain_config.rs`) |
| FR17, FR9 size at the lock | `fr17_discards_mismatching_config_block_only_once_durably_locked`, `fr9_size_limit_is_reevaluated_at_the_durable_lock` (`tests/chain_config.rs`) |
| Held block, release, refused release | `a_small_early_block_is_deferred_with_the_exact_wait`, `a_persistently_refused_release_does_not_spin_the_tick`, `a_release_that_ends_on_another_head_through_the_retry_is_not_relayed` (`tests/pacing.rs`) |
| Next block that cannot be judged | `unreadable_sibling_stops_the_continuation`, `read_failure_at_intake_stores_the_extension_and_retries_it` (`tests/forward.rs`) |
| Invalid stored child, side branch joined or deleted | `invalid_stored_child_is_deleted_with_its_descendants`, `side_blocks_are_judged_before_their_write_and_valued`, `driver_deletes_a_failing_side_block_and_values_the_retarget` (`tests/forward.rs`) |
| Eviction | `one_eviction_frees_the_slot_and_the_entry` (`tests/eviction.rs`) |
| Corrupt slot, active and not; input / output error | `corrupt` and `meet`, `a_lost_side_slot_leaves_the_node_ready`, `a_lost_slot_is_noted_an_io_error_is_not` (`tests/head_mark.rs`) |
| Deleted by the head marks | `the_marks_drop_what_forks_below_the_bound` (`tests/head_mark.rs`) |
| Completed switch, undone switch | `tie_fork_chain(20)`, `a_failed_switch_goes_on_to_the_next_ranked_head` (`tests/switch.rs`) |
| Failed save | `save_failure_inverts_the_extension_and_is_unstorable` (`tests/forward.rs`) |
| Unreadable store | the trial tests in `story-11-2-trial.diff`; `FaultyStorage`, `FailingReadStorage` (`tests/fixtures.rs`) |

### Cost

Measured only for D1: carrying the causes, with three log calls. The records of this story were not built. Story 11.1 measured 3 240 B of flash (Schnorr) for its first two records and estimated 15 to 25 KB for all 33, with about 540 KB free. The margin to the RAM limit with logging on is 15 536 B at the tightest (`bls-min-sig`). A record at the deepest place adds up to about 2.5 KB to the peak.

### Library facts

`log` 0.4 as in Story 11.1; nothing new is used.

### Knowledge-base scope

- Register: the rows of D1–D6; the status of DEC-627, 628, 629 and 630 (built in part).
- PRD FR64 with its catalogue, FR59, the FR index. FR17 and FR60 keep their text: names and fields are those of the records.
- Operating model: T0, the restart table (step 1), the row on log records.
- Architecture §3.6 (when `ControlPlaneUnreadable` is returned), §3.5 and §10. System-constraints §3.2 (AC10).

### Not in this story

Records 17–30 and 33, and a refused candidate that may start creation again (`proposal-log-catalogue.md` §6): 11.6. The replay tests: 11.4. The test that keeps `cfg` out of the rest of the code, and the time of a record on the board: 11.5.

### References

- `epics.md`, Epic 11: Stories 11.1, 11.2, 11.6; E11-2 to E11-5
- `11-1-structured-log-sink-severity-taxonomy-zero-cost-feature-gate.md`; `proposal-log-catalogue.md`; `story-11-2-trial.diff`
- `deferred-work.md`: "Epic 11 epic-start reconciliation (2026-12-25)", "Story 11.2 create-story (2026-12-26)"
- `moonblokz-blockchain-prd.md`: FR2–FR5, FR8–FR11, FR16–FR23, FR44–FR46, FR57–FR60, FR63, FR64; NFR13, NFR14
- `moonblokz-blockchain-architecture.md`: §3.5, §3.6, §10
- `moonblokz-decision-register.md`: DEC-019, 136, 137, 139, 377, 402, 463, 509, 511, 584, 592, 616, 621, 624, 627–630, 634–642

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6

### Debug Log References

`story-11-2-review.gates.log`, `story-11-2-mutation.log`, `story-11-2-trial.diff` (create-story)

### Completion Notes List

- **Tasks 0–7** as planned. The words of the typed errors stand in one file, `src/why.rs`: 11 types, 114 words, each the variant's name in kebab case (one exception, `TableFull` → `no-room`). A value follows after a colon (`bound-violation:21`), a rule after its group (`invalid:<rule>`).
- **Additions to the acceptance criteria, made while building:** record 15 has the result `forged` (the check before the switch met a bad signature; record 11 follows), and a `local` result carries its cause (`local:<cause>`). Record 16's cause has five words of its own beside the typed errors: `undo` (the undo returns no type; the failed read is in record 31), `next-block`, `tail`, `value`, `release`. Record 32 also stands at two places that D5 did not name, `switch-next` and `switch-successor`: both look only at the block table in RAM.
- **AC2.3:** the scan writes no record 31. The read of a missing parent's hash after the scan does, at most one line per branch tail; the block is left out and counted as well (DEC-647).
- **AC10, a fault found by the measurement and removed:** without logging the peak was first 1.6 to 2.1 KB higher, because the control plane's answer (2.1 KB) lived until the end of `process_genesis` and stood twice in the restart. One function reads it now (`load_control_data`).
- **AC10, with logging:** the first record in `init` made the compiler build the relay filter's 1.5 KB twice in the node's topmost frame. `SupportDedupe::new` has a frame of its own now, one attribute; the peak is at most 400 B above `main` instead of 3.5 KB.
- **Footprint before the review:** With logging, against `main` (Schnorr / `bls-min-sig` / `bls-min-pk`): flash +25 052 / +25 144 / +25 032 B, static RAM +32 B, peak +32 / +400 / −72 B, margin 16 178 / 15 004 / 16 180 B; the 264 KB inequality holds. Without: flash +836 / +824 / +872 B, **about twice the 0.4 KB AC10 names** (D1 measured part of the places; the restart fixes and F3 are in it too), static RAM equal, peak −72 / −208 / −168 B. On its own `initialize_from_storage` needs up to 192 B more stack, below the node’s peak.
- **Gates:** `story-11-2-review.gates.log`, every command exit 0. 1277 passed / 1 ignored per scheme, with logging off and on; clippy and `cargo fmt --check` clean; Miri `init_` 6 passed. The firmware builds failed first, because the gate script did not name the two baked files; the rerun is in the log.
- **Mutation (DEC-592):** `story-11-2-mutation.log`: 202 mutants, 186 killed. The first run left 33 of 201; 18 of them were missing checks, which were added, with one record more (`switch-next`, `switch-successor`). The 16 that remain: four `none` that are always overwritten (equivalent), four places of `vote-fault` (Story 11.1), four sites of record 32 and four cause words, all listed below. Not run as a mutant: "the gate asked twice" of Task 8; `next_call` asks the gate once and returns its reason, by reading.
- **Record 32 (AC7.2, D5), every site with the reason why neither an input nor a storage fault reaches it (DEC-511).** In the whole suite no other test writes a line of record 32. 

  | Site | Why it cannot happen | Test |
  |---|---|---|
  | `extension-tail`, `switch-tail` | the tail is an active block, and the head was put on it one step before; RAM only | state set by hand |
  | `switch-value` | the replay adds the same block values the comparison ranked; the bytes of a slot do not change | state set by hand |
  | `restored-value` | the restore is the exact inverse of the walk | state set by hand |
  | `ancestry-cycle` | a parent is always one sequence lower | state set by hand |
  | `currency` | a complete projection never removes more than it holds, and a `u128` does not overflow (DEC-384, DEC-387) | state set by hand |
  | `switch-next`, `switch-successor` | the ancestry was walked before the switch, and nothing is deleted during it | none |
  | `switch-release` | the released blocks are the ones the virtual tail has just passed | none |
  | `unparsable-view` | the view was parsed at intake, and `Block::from_bytes` makes the same checks | none |
  | `side-walk` (code review) | a side branch is walked only when its blocks are linked down to the active chain; block table in RAM | state set by hand |
  | `check-without-configuration` | the check refuses a candidate without a configuration block before it reports it valid | none |

- **Causes without a test, with the reason:** `vote-fault` at four of its five places (Story 11.1, `deferred-work.md`); `unparsable` at the second read of a slot at a restart (the first read of the same bytes succeeded); `history-missing` as a result of record 15 (intake refuses such a branch before; the typed error is tested in `reconciliation.rs`); `next-block`, `tail` and `release` of record 16 (they stand beside record 32).

**Code review (2026-12-26): RD1, RD2 and P1–P17 applied.**

- **P14, guards without record 32.** `judge_head_extension`, `in_place_switch_allowed`, `switch_signature_prepass`, `judge_extension`, `tier2_check`, the undo, the liveness and hold rules, `tail_judgement` and `deviation_run_at` also read only the block table where they find a block missing. They return `ProcessingError::MissingBlock` (or `history-missing`), and the record of the operation they end (4, 6, 10, 15 or 16) always names it, so a second line would add nothing. `walk_side_branch` ends without a record of its own; it has the new site `side-walk`. `tail_obligation` ends in record 8 with `owes=unknown`.
- **A side effect in every build:** the full check repairs its index after `missing-block` (DEC-134). The liveness rule, the hold rule and the tail drop reported a missing block as `storage-read` before, so the check was only tried again; now the repair runs for them too. It cuts links into empty slots and is a walk over the table in RAM. No test reaches these three ways into it.
- **P15:** the cause `released` of a dropped configuration is reached by a state set by hand only: the node is Ready at a release, and then its configuration is locked.
- **Mutation:** 47 mutants on the changed code, 43 killed. The four others are the places of `vote-fault` that no test reaches (known since Story 11.1). Eleven survived at first: these four, and seven missing checks, which were added.
- **Footprint now** (against `main`, Schnorr / `bls-min-sig` / `bls-min-pk`): with logging flash +27 104 / +26 996 / +26 932 B, static RAM +56 B, peak +48 / +392 / −72 B, margin 16 134 / 14 990 / 16 156 B. Without: flash +1 500 / +1 488 / +1 536 B, static RAM equal, peak −72 / −216 / −168 B. The estimate of 15 to 25 KB for all records was too low: these 16 records alone need more.
- **Gates:** 1288 passed / 1 ignored per scheme, with logging off and on; clippy, fmt, Miri `init_`, node runtime and six firmware builds, all exit 0.

**Test ledger (DEC-402, DEC-592).** Tests are in `api/tests/logging.rs` unless a file is named; "words" are the mutants that replace each word of a record, "record" those that drop it.

| AC | Tests | Mutants |
|---|---|---|
| AC1.1 | every test that compares whole lines | words, record |
| AC1.2 | `records_change_nothing`, `records_change_nothing_on_the_other_paths` | none new |
| AC1.3 | the event lists of `said`: each names the records that must not appear beside the one expected | `corrupt slot also record 31`, `deletion told even if nothing went` |
| AC2.1 | `the_seed_fingerprint_is_pinned` (`prng.rs`), `a_restart_says_what_it_found_and_where_it_ended` | `fingerprint without domain` |
| AC2.2, 2.3 | `a_restart_says_what_it_found_and_where_it_ended`, `a_refused_restart_says_why`, `a_restart_goes_by_the_tree`, `fr59_restart_skips_a_slot_whose_length_cannot_be_recovered`, `fr59_restart_reestablishes_a_tentative_when_nothing_was_locked` (`restart.rs`) | `boot after the full check`, `unlinked not counted` |
| AC2.4 | `fr59_without_a_control_plane_no_node_starts`, `fr59_an_initialized_empty_store_is_a_fresh_join` (`restart.rs`) | `unreadable control plane starts`, `restart refusal not remembered` |
| AC2.5 | `fr59_a_failed_later_read_leaves_the_block_out` (`restart.rs`), `a_restart_counts_the_blocks_left_out` | `left out not counted as skipped`, `left out still admitted` |
| AC3.1 | `a_collecting_node_says_what_is_missing`, `a_node_without_a_candidate_always_says_so` | `collecting: longest first`, `P7 …` |
| AC3.2 | `a_long_check_says_how_far_it_is`, `a_check_that_cannot_read_says_so` | `check at every block`, `check at the end too` |
| AC3.3 | `a_configuration_says_what_became_of_it`, `a_lost_configuration_says_why`, `a_released_configuration_is_dropped`, `genesis_is_a_phase_change`; `chain_config.rs` | `digest of another content` |
| AC4 | `a_received_block_says_what_became_of_it`, `a_new_head_says_what_comes_next` (`result=head`), `a_refused_restart_says_why`; `pacing.rs`, `chain_config.rs` | words |
| AC5.1 | `a_new_head_says_what_comes_next`, `the_next_call_says_why`, `a_new_head_says_what_the_next_block_owes`; `no_root_projects_the_branch` (`branch.rs`) | `next without a new head` |
| AC5.2 | `pacing.rs` | words, `P12 …` |
| AC5.3 | `a_stalled_head_is_told_once`; `forward.rs` | `stalled always told`, `stalled not forgotten`, `stalled by slot only` |
| AC6.1 | `a_block_that_no_longer_fits_is_deleted`; `chain_config.rs`, `head_mark.rs`, `query.rs`, `twin_producer.rs`, `window.rs`, `switch.rs` | `count after`, `name read after the deletion`, `head marks: …` |
| AC6.2 | `eviction.rs` | `value without a judgement` |
| AC6.3 | `a_lost_active_slot_is_an_error`; `head_mark.rs` | `slot name after it is freed` |
| AC6.4, 6.5 | `a_comparison_says_what_it_led_to`, `a_block_that_is_no_tip_is_not_compared`; `forward.rs`, `switch.rs` | `refused: …` |
| AC6.6 | `a_switch_says_how_far_it_went`, `a_failed_undo_says_why`; `switch.rs`, `twin.rs` | `start of a switch before its check`, `steps …`, `undoing counted as applied` |
| AC7.1, AC8 | `a_repeating_fault_is_told_once`, `two_faults_of_one_slot_are_told_once`, `a_repeating_check_fault_is_a_warning_once`, `a_stalled_head_is_told_again_after_a_new_one`, `an_unreadable_mark_is_a_storage_error`; `head_mark.rs` | `fault never forgotten`, `fault always told`, `a good read forgets any fault`, `code not written`, `P4 …`, `P6 …`, `RD1 …` |
| AC7.2 | `what_cannot_happen_is_an_error` | record |
| AC9.1 | `a_word_is_its_variants_name` (`why.rs`); the matches have no catch-all arm | `two words swapped`, `group not written` |
| AC9.2 | `currency.rs`, `what_cannot_happen_is_an_error` | record |
| AC9.3 | the suites with logging off compare the typed reason | none |
| AC10, 11 | the gates log | none |

### File List

- **moonblokz-blockchain:** `src/why.rs` (new); `src/logging.rs`, `src/intake.rs`, `src/prng.rs`, `src/approval.rs`, `src/reconciliation.rs`, `src/staged_validation.rs`, `src/lib.rs`; `src/api/{acquisition,admission,branch,chain_config,creation,eviction,evidence,fact,forward,genesis,head_mark,mod,pacing,replay,restart,schedule,step,switch,twin,window}.rs`; `src/api/tests/{branch,chain_config,creation,crediting,currency,eviction,evidence,fact,fixtures,forward,genesis,head_mark,logging,pacing,query,replay,restart,switch,twin,twin_producer,window}.rs`
- **moonblokz-info:** register, PRD, FR index, architecture, operating model, system constraints
- **_bmad-output:** this story, `epics.md`, `deferred-work.md`, `sprint-status.yaml`, `story-11-2-review.gates.log`, `story-11-2-mutation.log`

### Change Log

- 2026-12-26: Story created (create-story). D1–D6 open.
- 2026-12-26: D1 measured at the Project Lead's request; option (b′) added and recommended instead of (a).
- 2026-12-26: D1 ratified: (b) → DEC-644; AC9.3, AC10 and Tasks 0 and 1 follow it.
- 2026-12-26: D2 ratified: (a) → DEC-645.
- 2026-12-26: D4 rewritten: the fault is worse than first found (F2), the fix is proposed here.
- 2026-12-26: D6 ratified: (a) → DEC-649.
- 2026-12-26: D5 ratified: (a) → DEC-648.
- 2026-12-26: D4 ratified: (b) → DEC-647.
- 2026-12-26: D3 ratified: (e), the Project Lead's rule → DEC-646; F1, AC2.4 and the trial diff follow it.
- 2026-12-26: Dev-story carried out, status `review`; draft PRs blockchain #83, moonblokz-info #153 (independent).
- 2026-12-26: Code review; RD1 (a) → DEC-650, RD2 (a) → DEC-651, 17 patches applied → `done`.
- 2026-12-26: Merged: blockchain #83 (`57c65fe`), moonblokz-info #153 (`6cdfb56`); story branches deleted.
