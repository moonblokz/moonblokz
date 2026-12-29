# Story 11.1: Structured-Log Sink, Severity Taxonomy & the Zero-Cost Feature Gate (FR64)

Status: done
<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1–D4 are ratified: (a)**, D3 amended (Project Lead, 2026-12-25) → DEC-635..638. The epic-level decisions are ratified: DEC-625 (the `log` crate, a feature per crate), DEC-626 (three crates, the logger writes the node identifier), DEC-627 (levels), DEC-628 (catalogue of 33 records), DEC-629 (the split of 11.1, 11.2 and 11.6).
>
> **Register numbers.** D1–D4 take **DEC-635..638**; next free after them: **DEC-639** and **O-065** (checked 2026-12-25, no open PR in `moonblokz-info`). Check again before use.
>
> **Baselines (2026-12-25, equal to `origin/main`, clean):**
>
> | Repository | Commit | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `265b822` | The feature, the logging module, records 2 and 7, tests |
> | `moonblokz-mempool`, `moonblokz-vote` | `1b615f1`, `e843d0a` | The feature only; their records come in 11.6 |
> | `moonblokz-node-runtime` | `80ffc3b` | Forwards the feature; its genesis line |
> | `moonblokz-node-rp2040` | `886108c` | Turns the feature on, gives the console the identifier, `footprint.py` |
> | `moonblokz-radio-lib` | `1377ed2` | Its log calls lose the identifier; the host wrapper |
> | `rp-usb-console` | `de8c963` | The prefix, the end of a cut line, the full queue |
> | `moonblokz-radio-simulator` | `d52a472` | Its logger takes the identifier from the wrapper |
> | `moonblokz-info` | `0318e0b` | Decision rows, PRD FR64, architecture |
>
> The local checkouts of `rp-usb-console` and `moonblokz-radio-simulator` stand on the branch `chore/rustfmt-default`; switch them to `main` and pull first. The remote of `rp-usb-console` is named `github`.

## Story

As a developer of the blockchain module,
I want its log records to go through the `log` crate, behind a feature that costs nothing when it is off, with the node's identifier written by the receiving logger,
so that a silent or stuck node can be diagnosed on the board, in the simulator and in tests, without the log ever changing what the node does (FR64).

## Context

This story builds the means and the first two records of the catalogue: 2 (phase change) and 7 (new head). Stories 11.2 and 11.6 write the other 31 with the same means. No crate of the three depends on `log` today.

### Findings (create-story, 2026-12-25)

*Tried* means built and run in a scratch copy of the repositories (Schnorr); *code reading* means read only.

- **F1: Off costs nothing.** *Tried.* A prototype with both records and the carried causes, compared with `main` in the same path: node flash 186 684 B, static RAM 139 688 B, the task pool 123 464 B, the peak 29 680 B and the stack of all 17 public calls are equal. The two binaries are not the same byte for byte: equal functions stand in another order, which shifts call addresses. So the measure is size and stack, not the file.
- **F2: On costs little.** *Tried.* With the first two records (five call sites): flash +3 240 B, RAM +8 B, peak +64 B (one frame of the node runtime, not of a record). The flash region is 728 KiB, of which about 182 KiB is used.
- **F3: The footprint tool does not see the logger's stack.** *Tried.* The macro calls the logger through a table of functions, which `stack_depth.py` cannot follow: the ELF shows no caller of the console's `log`. Read by hand, the console needs 656 B for its own frame and about 1.1 KB with the formatting below it. The deepest place found that writes one of the two records stands at 12 744 B, so today the sum stays far below the peak. A later record in a deep place could exceed it unnoticed.
- **F4: Both suites pass.** *Tried.* The prototype passes the whole suite with the feature off (1241 passed) and on (1243, two trial tests included).
- **F5: The cause of leaving Ready is lost today.** *Code reading.* Ten places ask for the return to Collecting by setting one flag, `reentry_due`; the root acts on it later. The flag does not say who set it. The cause has to travel beside it.
- **F6: A log call can change the node's behaviour.** *Code reading.* A storage read notes a corrupt slot (`corrupt_slot`), which the end of the call releases. A read made only for a record would do the same, only with logging on. So a record uses only what is in RAM or already in hand.
- **F7: At a chain switch the facts of record 7 are gone when the switch is final.** *Code reading.* Creator, kind, transactions and votes are in the block's bytes, and each block's buffer is freed before the next is applied. In RAM remain the sequence and the hash. This is D2.
- **F8: A cut line swallows the next one.** *Code reading.* `LogMessage::push_str` writes `...` over the last three bytes at 255, the line end included. The reader then sees two records as one line.
- **F9: The console formats a line before it knows whether there is room for it,** and drops it without a trace. With nobody connected the queue stays full, and every record is formatted for nothing. *Code reading.*
- **F10: The radio's measurement lines are `debug!`.** *Code reading.* TM1, TM2 and TM4 are `debug!`, TM5 is `trace!`. The firmware starts the console at `Debug`; a lower start level would silence them.
- **F11: The radio library's test firmware prints the identifier too.** *Code reading.* `examples/moonblokz-radio-embedded-test` writes `[{}]` into TM3, TM6 and TM7 and one more line. The probe reads this firmware's lines, so it changes together with the library. The probe's own TM8 line does not go through the console and stays.

A captured run of the prototype (the test logger puts level and module in front; the hashes are still shortened here):

```
[INFO] moonblokz_blockchain::api::genesis: phase from=processing to=ready cause=valid head=1 hash=433dd8570afc07c2
[INFO] moonblokz_blockchain::api::forward: head seq=5 hash=d015619a5547f86e creator=0 kind=1 txs=1 votes=0 spent=0 added=0 value=0 tail=0
```

**Model scope (DEC-509):** none. No rule about blocks changes.

### Outside inputs (DEC-621)

| Input | Who controls it | What it can cause here | Answer |
|---|---|---|---|
| A valid block | Its creator, in turn | One record 7 (`info!`) | One per block; the chain's pace bounds it |
| A branch that wins | Whoever extends it | One line per adopted block, in a burst | At most as many as FR58's switch bound allows; the console may lose lines, D4 makes that visible |
| A corrupt block in the own storage | The hardware | Record 2 | Once per loss |
| A refused block, transaction or support | Any sender, any number of times | No record in this story; from 11.2 `debug!` at most (DEC-628) | The radio's rate bounds it: checking a signature takes 0.24 s or more, a line far less. The full-queue check comes before the formatting (AC5) |
| Text in a received message | The sender | Nothing | No record contains received text (FR64) |
| A hash made to look like another one | A creator who searches for it | Nothing: the whole hash is shown | D1 |
| Console commands | Whoever holds the USB cable | The level | As today |

No residual is left that a sender controls.

## Acceptance Criteria

*Written for D1 to D4 as ratified.*

**AC1: The feature.**
1. `moonblokz-blockchain`, `moonblokz-mempool` and `moonblokz-vote` have a cargo feature `logging`, off by default, with `log` as an optional dependency. The blockchain's feature turns the other two on.
2. `log`'s own level features are not used in any repository of the node (DEC-625). *(Except the radio library's embedded test firmware, whose `log-trace` is older and never part of a node.)*
3. In the blockchain crate `cfg(feature = "logging")` stands only in `src/logging.rs` and in tests (DEC-634).
4. With the feature off, the arguments of a record are still type-checked, and never evaluated.

**AC2: Off costs nothing, and logging changes nothing.**
1. Same-path builds of the node and of the probe against `main`, for each of the three schemes: flash, static RAM, the task pool, the peak and the stack of every public call are equal.
2. A carried cause or fact has size zero with the feature off (a compile-time assertion).
3. The whole suite passes in both builds, for each scheme.
4. A test runs one fixed sequence of calls (blocks, a tick, a switch, a corrupt block) and compares the outcomes, the `NextCall`s and the number of storage reads with pinned values. The same values hold in both builds (F6).

**AC3: The records' form (D1).**
1. `name key=value key=value`, in a fixed order; the name is a constant word. No free text and no received text.
2. A hash is shown whole, 64 hexadecimal digits *(D1)*. The genesis line of the node runtime takes the same form. A block is always named by sequence and hash, as one value `<sequence>:<hash>` *(RD1, DEC-639)*, never by its slot in the storage.
3. No record contains the node's own identifier, the seed or a stream's secret.
4. Levels follow DEC-627 and DEC-628.

**AC4: Records 2 and 7.**
1. **Record 2**, `phase`, `info!`: one per phase change, after it took effect, genesis included. It carries from, to, cause, the head *(on entering Processing the tip that is checked instead, DEC-641)* and, on leaving Ready, the head that was given up and the number of transactions dropped.
2. Its causes, each tested:

   | Change | Causes |
   |---|---|
   | Collecting → Processing | a candidate qualifies |
   | Processing → Ready | the full check passed |
   | Processing → Collecting | the check failed; the candidate's configuration was adopted and the check starts again; the configuration could not be locked |
   | Ready → Collecting | a switch or a projection could not be restored; the vote engine reported a fault; the window's recount failed; a corrupt slot on the active chain |
   | Collecting → Ready | genesis |

3. If two faults ask for the return in one call, the first one is the cause.
4. **Record 7**, `head`, `info!`: one per block that becomes the active head and stays it at the end of the operation: a received block, a stored child, a held block released, and each block of a completed switch, lowest first. A switch that is undone writes none. After a full check, record 2 names the new head and record 7 is not written.
5. It carries sequence, hash, creator, kind, number of transactions, the creator's votes before the block, outputs spent and added, the branch value and the sequence of the tail. In a completed switch it carries sequence and hash only (D2).

**AC5: The USB console** (`rp-usb-console`; D4).
1. A call gives it a prefix, a short text it knows nothing about (Project Lead, 2026-12-25: the console stays general, so it is a log prefix and not a node identifier). The firmware passes `[<id>] `; from then on every line has the form `[LEVEL] module: [<id>] text`, without exception. Before the call there is no prefix. Identifier 0 is a valid one.
2. A line holds 384 bytes *(D1)*; a longer one ends in `...` **and** its line end. The buffer for received commands keeps its size.
3. If the queue is full, the line is counted and not formatted. The next line that gets through is preceded by one that states how many were lost, at its level *(DEC-642)*.
4. The commands `/LT` to `/LO` and `/LM` work as today.

**AC6: The identifier leaves the text.**
1. No log call of `moonblokz-radio-lib` and its examples prints the node's own identifier (F11). Other nodes' identifiers stay. *(So does the sender field of `*TM7*`: it is part of the measurement.)*
2. `moonblokz-node-rp2040` and the radio's test firmware hand it to the console as soon as they know it. The bench does not, so its lines stay as they are.
3. In the `std` build the radio library wraps each of its tasks: the current node is set before every poll and the previous one restored after it. The wrapper and a function that reads the current node are public, for the simulator and for Story 12.11.
4. The simulator's logger takes the identifier from there, for its own capture and for the text it prints. `extract_node_id` in `log_capture.rs` goes away. The analyzer reads the printed text as before, and so does the probe on the board.
5. Tested on the host: two wrapped futures that take turns each keep their own identifier; a nested wrapper restores the outer one; outside a wrapper there is none.

**AC7: The node firmware (D3).** `logging` is a feature of the firmware, on by default; the console starts at `Debug`, as today. The firmware also builds and runs without the feature. `bench` builds without it.

**AC8: The measurement (NFR13, NFR14).**
1. `footprint.py` measures the node with logging on and with logging off, because both will ship *(D3)*.
2. It counts the logger into the stack: a place that writes a record is followed by the depth of the console's `log`, the formatting included. It fails if it finds a record but no logger (F3).
3. Flash, RAM and stack with logging on are recorded for each scheme, and the 264 KB inequality still holds.
4. The time of one record 7 on the board is measured, once with room in the queue and once with a full queue. *(Open: no board was attached, `deferred-work.md`.)*

**AC9: Quality.** One test and one mutant per record and cause (DEC-592). The gates per scheme, with the feature off and on; Miri `init_`; the build of the node runtime, the firmware with the feature on and off, the radio's two examples and the simulator. All logged with exit codes.

## Decisions

Checked against system-constraints §0.1 (DEC-139): FR64's text, RAM and flash, the catalogue, the stack margin (DEC-137).

### D1: How long a console line is, and how much of a hash a record shows

A line holds 255 bytes today, about 70 of which go to the level, the module's path and the identifier. A chain-switch record names three blocks. With whole hashes it needs about 328 bytes, with eight bytes of each about 184. The node runtime's genesis line needs about 322 and is cut today: in the board run of Story 12.1 the hash of block #1 is incomplete and the next line sticks to it.

- **(a) A line of 384 bytes, and whole hashes everywhere, in plain hexadecimal.** Reasoning: the longest planned record fits (328 bytes). A hash copied from the log can be looked up on a node, whose query takes the whole hash. No two blocks can be made to look alike. There is one rule and no exception. Cost: about 1.3 KB of RAM for the ten queue slots, about 130 B of stack per log call, 48 characters more per hash on the console and in the telemetry, and a somewhat longer formatting time (AC8.4 measures it).
- **(b) 384 bytes and the first eight bytes of a hash, the genesis line excepted.** Ratified first and replaced the same day, at the Project Lead's question. Rejected: once the line is longer, the reason for shortening is gone; a short hash cannot be looked up, and the genesis line needs an exception.
- **(c) 255 bytes and eight bytes of a hash** (the first proposal). Rejected: the genesis line stays cut, and every later record has to be counted.
- **(d) The first four bytes.** Rejected: two blocks that agree can be found in about 65 000 attempts, so a pair of twins could be made to look like one block in the log.
- **(e) 512 bytes.** Rejected: 2.5 KB of RAM, and no line needs it.

**RATIFIED (a)** — Project Lead, 2026-12-25 → DEC-635. The longer line and the whole hash are the Project Lead's proposals.

### D2: What record 7 carries for the blocks of a chain switch (F7)

- **(a) One line per block with sequence and hash, written when the switch is final.** Reasoning: this answers the question of the record, which chain the node holds, for every block. The other fields are in the block. It needs no memory and no read. Story 11.6 writes the switch's steps at `trace!`, where the bytes are still in hand and the full facts can be shown.
- **(b) All fields, kept in memory until the end of the switch.** Rejected: 24 B for each of up to `H` blocks, about 1.2 KB of stack at the default `H = 50`, for the log alone.
- **(c) All fields, read from the storage again.** Rejected: the read can note a corrupt slot, and the node would behave differently with logging on (F6). It also costs a read per block.
- **(d) The new tip only.** Rejected: the catalogue asks for one per block (DEC-628), and the blocks between the ancestor and the tip would never appear in the log.

**RATIFIED (a)** — Project Lead, 2026-12-25 → DEC-636

### D3: Whether the node firmware is built with logging on (F2, F10)

- **(a) On, starting at `Debug` as today.** Reasoning: a node that has stopped can be diagnosed where it stands, without flashing another firmware and losing the state in RAM. The cost is measured: 3.2 KB of flash for the first two records, 8 B of RAM, no more stack at the peak. For all 33 records I expect 15 to 25 KB of flash, an estimate, of about 540 KB free. The level can be lowered on the console. A lower start level would silence the radio's measurement lines.
- **(b) On, starting at `Info`.** Rejected: TM1, TM2 and TM4 are `debug!`. The probe can raise the level, but a node without a probe would lose them.
- **(c) Off, with a separate build for diagnosis.** Rejected: the fault that has to be explained has then already happened on a silent node.
- **(d) Decide only after 11.6, when all records are there.** Rejected as the rule, kept as a check: 11.2 and 11.6 measure again, and if the inequality of AC8 fails, the question returns.

**RATIFIED (a), amended** — Project Lead, 2026-12-25 → DEC-637. For now the firmware is built with logging on. Later, nodes that are not connected to anything over USB, which will be most of them, get a firmware built without it: nobody reads their log. So both builds are shipping builds, and both are built and measured from this story on. Which node gets which build is settled with the first release (Epic 13, `deferred-work.md`).

### D4: What the console does when it cannot keep up (F8, F9)

- **(a) Keep the line end of a cut line, test for room before formatting, count the lost lines and say so.** Reasoning: the log is read to learn why something did **not** happen. A line that is missing without a trace gives a false answer to that. The test for room makes a node with nobody connected almost free of formatting cost. Cost: 4 B of RAM and a few lines of code. Limit: with nobody connected the queue keeps its ten oldest lines, as today; the count then tells how many followed.
- **(b) The first two, without the count.** Rejected: a gap stays invisible. The first lines that can be lost in a burst are those of a long chain switch.
- **(c) A larger queue.** Rejected: 384 B of RAM per line, and some burst is always longer.
- **(d) Wait for room.** Rejected: it stops the blockchain when nobody reads.
- **(e) Leave the console as it is.** Rejected: a cut record makes the next one unreadable as well.

**RATIFIED (a)** — Project Lead, 2026-12-25 → DEC-638

## Tasks / Subtasks

- [x] **Task 0: After ratification** (`moonblokz-info`, branch `story-11-1-log-sink`, draft PR against `main`): register rows for D1–D4 with the rejected options; PRD FR64 (the form, the hash, record 7 in a switch) and its digest; architecture §3.5 and §10.
- [x] **Task 1: The console (AC5)** in `rp-usb-console`: the call for the log prefix, the line of 384 bytes, the line end, the test for room, the count; README. No version step and no release: the workspace links it by path, and publishing is the Project Lead's step.
- [x] **Task 2: The radio library and its examples (AC6)**: the wrapper with its tests first, then the log calls. Where the identifier was a parameter only for the log, the parameter stays if the wrapper needs it and goes otherwise.
- [x] **Task 3: The simulator (AC6.4)**: the logger; the node's own task is wrapped as well, because it calls the library directly.
- [x] **Task 4: The means (AC1, AC2, AC3)** in `moonblokz-blockchain`: the feature, `src/logging.rs`, the capture logger for tests; the empty feature in the mempool and the vote crate; the forwarding and the genesis line in the node runtime.
- [x] **Task 5: Record 2 (AC4.1–4.3)**: one function asks for the return to Collecting and stores the first cause; every place that sets `reentry_due` in Ready uses it.
- [x] **Task 6: Record 7 (AC4.4, AC4.5).** Remove the two comments that mark its place.
- [x] **Task 7: The firmware (AC7) and `footprint.py` (AC8).**
- [x] **Task 8: Mutation run (DEC-592),** before the review. At least: each cause replaced by its neighbour; the last cause instead of the first; the record before the change instead of after it; genesis without a record; the dropped count read after the pool is emptied; a line for each block of an undone switch; a completed switch from the top down; the tip only; the slot instead of the sequence; a storage read inside a record; a record's argument evaluated with the feature off; the wrapper without restoring; a prefix cut in the middle of a character.
- [ ] **Task 9: Gates and measurements (AC8, AC9).** *(Done but for AC8.4, the time on a board.)* Log in `story-11-1-review.gates.log` with the exit code of every command and the head commits. Schemes and features do not depend on each other: run them side by side.
- [x] **Task 10: Completion.** Test ledger (DEC-402); the logging rules in `project-context.md`; draft PRs against `main`, never stacked; `operating-model-built-check.py` and `terminology-check.py` without a finding; a search for the old wording (DEC-624); the entries of `deferred-work.md` this story closes.

**Merge order:** `rp-usb-console` first, then `moonblokz-radio-lib` and `moonblokz-radio-simulator` together (between them the simulator shows no node logs), then the mempool and the vote crate, the blockchain, the node runtime, the firmware. `moonblokz-info` is independent.

## Dev Notes

### The logging module, as tried

One type carries every cause and fact, one macro writes every record. Both know the feature; nothing else does.

```rust
/// A value carried only for a record: no size, and the closure does not run, with logging off.
#[derive(Clone, Copy)]
pub(crate) struct Note<T>(
    #[cfg(feature = "logging")] T,
    #[cfg(not(feature = "logging"))] core::marker::PhantomData<T>,
);

#[cfg(feature = "logging")]
macro_rules! record { ($level:ident, $($arg:tt)+) => { ::log::$level!($($arg)+) }; }
#[cfg(not(feature = "logging"))]
macro_rules! record { ($level:ident, $($arg:tt)+) => { if false { let _ = ::core::format_args!($($arg)+); } }; }
```

`Note::new(|| …)` takes a closure; `Display` prints the value with logging on and nothing with it off. The cause is a `Note<&'static str>`.

### Where the records are written

| Record | Place |
|---|---|
| 2 | `set_lifecycle_phase` (`api/genesis.rs`), which gets the cause; `build_and_commit_genesis` writes the phase itself and needs its own call |
| 2, leaving Ready | `leave_ready` (`api/switch.rs`): old head and number of transactions are read before they are cleared. Callers: `reenter_collecting`, `reenter_after_failed_restore` (`api/proposer.rs`), `release_corrupt_slot` (`api/head_mark.rs`) |
| 7 | the end of `promote_head_extension` (`api/forward.rs`); its three callers hand over the facts, two of them through `ChildStep::Applied` |
| 7, switch | after `commit_switch` (`api/switch.rs`), over the parents in RAM from the new head to the common ancestor |

The cause beside `reentry_due` is set in `branch.rs`, `evidence.rs`, `pacing.rs` (two places), `proposer.rs`, `replay.rs`, `sibling.rs`, `step.rs`, `switch.rs` and `window.rs`, and for `SwitchOutcome::RestoreFailed` in `switch_with_retry`. `settle_call` (`api/schedule.rs`) sets the flag only outside Ready, where no phase changes; it needs no cause.

The prototype is kept as `story-11-1-prototype.diff` (against blockchain `265b822`): a trial, not the solution. It keeps the last cause instead of the first, writes leaving Ready as two lines, counts all inputs as spent outputs, prints the tail's slot, and shortens the hashes.

### Traps

- **A record's arguments may not read the storage or draw a random number** (F6). `log` skips them when the level is too low, so a side effect there would even depend on the level.
- **`promote_replayed` is not the place for record 7.** It also runs in a switch that is undone and in the restore of the old chain.
- **`commit_switch` returns early** when a tail advance fails; the new head stands then too.
- **The tail is a slot index** (`snake_chain_tail_idx`); print its sequence.
- **A new field in `Blockchain`** has to go into `init`, into `new` and into the three tests that take the structure apart (`tests/genesis.rs`). Miri `init_` checks it.
- **The test logger is one per process, the tests are many threads:** keep the lines per thread, as `Capture` in the node runtime's tests does. Do not change the global level in a test.
- **On the RP2040 only the `_racy` functions of `log` exist** (no compare-and-swap); the console uses them already. The prefix is set from Core 0 and read on both cores: put it under the console's critical section.
- **`set_lifecycle_phase` is called by tests directly**, about ten times; they need a cause too.
- **The bench reads its lines with a pattern anchored at the end** (`bench.py`, `LINE`); that is why the bench does not set the identifier.
- **`cargo … $FLAGS` with several flags in one variable** is one word in zsh; run such loops under `bash -c`.

### Fixtures

| Case | Fixture |
|---|---|
| Joining node: Collecting → Processing → Ready, then four new heads | `world()` (`tests/head_mark.rs`) |
| Corrupt block of the active chain | `corrupt` and `meet` (`tests/head_mark.rs`) |
| Completed switch of two blocks | `tie_fork_chain(20)`, then `g3`, `g4` (`tests/switch.rs`) |
| Switch undone on evidence | `a_failed_switch_goes_on_to_the_next_ranked_head` (`tests/switch.rs`) |
| Return to Collecting after a failed restore | `a_failed_restore_re_enters_collecting` (`tests/branch.rs`), `a_failed_restore_in_the_evidence_check_reenters_at_the_root` (`tests/evidence.rs`) |
| Failed recount | `a_failed_ready_entry_walk_asks_for_the_re_entry` (`tests/currency.rs`) |
| Held block released | `a_tick_marks_the_head_and_retries_a_failed_mark` (`tests/head_mark.rs`) |

### Cost

| | Off | On, two records (Schnorr, tried) |
|---|---|---|
| Node flash | 0 | +3 240 B |
| Static RAM | 0 | +8 B |
| Peak stack | 0 | +64 B |

The two BLS schemes and the time on the board were not measured. The console's own changes are not in these numbers; the longer line adds about 1.3 KB of RAM and 130 B of stack per call (calculated).

### Library facts (checked 2026-12-25, `log` 0.4)

The macros compare the level with the global maximum before the arguments are evaluated. `set_logger_racy` and `set_max_level_racy` exist on every target. The features `max_level_*` hold for the whole binary, because cargo merges features. The optional key-value interface (`kv`) is not used: the console prints text, and the fields are part of it.

### Knowledge-base scope

- Register: the rows of D1–D4; the status of DEC-625, 626 and 629 (built in part).
- PRD: FR64 (form, hash, record 7 in a switch), the FR index.
- Architecture §3.5 and §10. Operating model: the row of the log records.
- `moonblokz-radio-implementation.md` and `moonblokz-simulator-implementation.md`, where they describe the identifier in the log text.

### Not in this story

The other 31 records (11.2, 11.6); the seed's fingerprint (11.2); the test that keeps `cfg` out of the rest of the code (11.5); the wrapper around the node runtime (12.11); level and stream control over the radio.

### References

- `epics.md`, Epic 11: *Epic-start reconciliation (2026-12-25)*, E11-1 to E11-4; Stories 11.1, 11.2, 11.5, 11.6, 12.11
- `proposal-log-catalogue.md`
- `moonblokz-blockchain-prd.md`: FR1–FR5, FR20, FR23, FR48, FR58, FR62–FR65; NFR13, NFR14
- `moonblokz-blockchain-architecture.md`: §3.5, §10
- `moonblokz-decision-register.md`: DEC-137, 139, 205, 322, 390, 509, 584, 587, 592, 621, 622, 625–629, 634

## Review Findings (code review, 2026-12-26)

Three independent reviews (diff only, edge cases, acceptance), each finding checked in the code.

**Decisions**

- [x] [Review][Decision] **RD1: How a record names a block.** A block takes two fields, `<field>=<sequence> hash=<hash>`. The record for leaving Ready names two blocks and so has the key `hash` twice; Stories 11.2 and 11.6 bring records with three. **RATIFIED (a)** — Project Lead, 2026-12-26 → DEC-639: one value per block, `<sequence>:<hash>`.
- [x] [Review][Decision] **RD2: What `votes` of record 7 is.** DEC-627 says the creator's vote before the block. The code prints the header's `consumed_votes`, which already has this block's interest. **RATIFIED (a)** — Project Lead, 2026-12-26 → DEC-640: the header's value stays, the texts are corrected.

**Patches**

- [x] [Review][Patch] **P1: Under steady load the console prints only "1 lines lost".** With one free slot the notice takes it and the record is lost (`USBLogger::log`, `rp-usb-console`). While lines are lost, two free slots are needed; the rule goes into `src/line.rs` with a host test and a mutant.
- [x] [Review][Patch] **P2: After a failed restore of a switch, `given_up` names the block where the walk stopped,** not the head from before the call (`compare_and_switch`, `api/switch.rs`; reproduced). The name is taken before the walk; the test compares it.
- [x] [Review][Patch] **P3: A line that is being sent when the USB connection breaks is lost and not counted** (`usb_tx_task`).
- [x] [Review][Patch] **P4: A cut line is exactly six full USB packets,** and the end of a transfer needs a shorter one: send an empty packet after a line whose length is a multiple of 64.
- [x] [Review][Patch] **P5: `stack_depth.py --logger` passes silently if it recognizes no logger or no record** in a build with logging. It fails then, also for records in the mempool and the vote crate.
- [x] [Review][Patch] **P6: Tests that assert too little:** the dropped count can be 0 in `a_lost_head_says_what_is_given_up`; no test hears the record of a stored child that becomes the head; the cause tests do not compare the head.
- [x] [Review][Patch] **P7: Texts:** PRD FR64 row 2 lacks the head given up; DEC-637's cost is the prototype's; DEC-625 is not marked as amended by DEC-635 and DEC-638; the table of system constraints section 3.2 is older than its new paragraph; the simulator implementation says the captured entry has the prefix; old wording in the firmware's README, `bench.rs`, `epics.md` and `deferred-work.md`; AC1.2 and AC6.1 name their exceptions (the radio's test firmware, TM7's sender field); an entry in `deferred-work.md` for what AC5 leaves to a board; the note on the operating model; empty `# Parameters` sections in `rp_lora_sx1262.rs`; the log of the refused ELF.

**Dismissed**

- [x] [Review][Decision] `cause=candidate` names a placeholder as head, not the chain that is checked. First dismissed, reopened by the Project Lead on the review page. **RATIFIED** — Project Lead, 2026-12-26 → DEC-641: `tip` in place of `head`.
- [x] [Review][Decision] The line of lost lines is always `WARN` and appears on a console set to errors only. **RATIFIED** — Project Lead, 2026-12-26 → DEC-642: it takes the level of the line that follows.
- [x] [Review][Defer] A corrupt slot can appear as its consequence — dismissed: the first fault is the cause (AC4.3); the slot gets its own record 13 in Story 11.2.
- [x] [Review][Defer] The simulator captures all lines of a running node, not only the radio library's — dismissed: intended, Story 12.11 needs the blockchain's.
- [x] [Review][Defer] `HeadFacts` is computed for replayed blocks too — dismissed: with logging on only, and Story 11.6 prints them there.
- [x] [Review][Defer] `tail=0` for a missing tail, a skipped line in `record_new_heads` — dismissed: a head always has a tail and its ancestors.
- [x] [Review][Defer] A cut line can split a character that is not ASCII — dismissed: the records are ASCII, and it was so before.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6

### Debug Log References

`story-11-1-review.gates.log`, `story-11-1-mutation.log`

### Completion Notes List

- **Tasks 1–6:** as planned. The console got a log prefix instead of a node identifier (Project Lead, 2026-12-25): it stays general, the firmware passes `[<id>] `.
- **Two existing tests did not test what their names say** and are corrected: `a_failed_restore_re_enters_collecting` (`branch.rs`) and `a_failed_restore_in_the_evidence_check_reenters_at_the_root` (`evidence.rs`). Two return paths had no test and have one now (`fallback.rs`, `late_hold.rs`).
- **AC2.1:** with logging off the node and the probe are equal to `main` in all three schemes: flash, static RAM, pool, peak and the stack of every call. The first version was 4 to 12 B larger, because two places set a flag that the next step clears; the cause is now named without touching the flag (`name_reentry`). The whole branch with logging off differs from `main` in the console (+1 424 B of RAM) and the genesis line.
- **Footprint with logging (AC8.3):** `moonblokz-system-constraints.md` §3.2; the 264 KB inequality holds with a margin of 15 756 B or more.
- **Gates:** `story-11-1-review.gates.log`, every command exit 0 except the radio library's `std` example, which fails on `main` as well. 1251 passed / 1 ignored per scheme, with logging off and on.
- **Mutation:** `story-11-1-mutation.log`. Blockchain: 52 of 56 killed; the four survivors are places of `vote-fault` that no test can reach. Console, radio library and simulator: 13 of 13. Four mutants survived a first run: the block's own value for the branch's, spent and added swapped, a missing head, and a module path nobody reads. The first three have a test now, the fourth line is gone. A fifth, a cause named when nothing is due, was equivalent, and its condition is gone as well.
- **Not built:** AC8.4 (no board attached); a test of AC5.3 and AC5.4, which needs a board as well.
- **Code review (2026-12-26):** RD1 → DEC-639, RD2 → DEC-640, seven patches applied. 1252 passed / 1 ignored per scheme with logging off and on; blockchain mutants 56 of 60 killed (the same four places of `vote-fault`), the others 16 of 16. With logging off every public call has the stack of `main` in all three schemes. Margin with logging 15 536 B or more; `bls-min-sig`'s peak is 176 B higher than before the review. The two decisions made on the review page (DEC-641, DEC-642) are in these numbers; the mempool, the vote crate, the radio library and the simulator did not change after the first run. The operating model has no entry on logging: records change no behavior.
- **Old wording (DEC-624):** searched `LogSink`, `log sink`, `defmt`, `extract_node_id`, `[{}]`, `255-byte`, `set_node_id` in the sources, `moonblokz-info` and `epics.md`. The markers of records still to come now name Stories 11.2 and 11.6; `defmt` stands only in the history.

**Test ledger (DEC-402, DEC-592).** Tests are in `api/tests/logging.rs` of the blockchain unless a file is named. The mutant names are those of `story-11-1-mutation.log`.

| AC | Tests or checks | Mutants |
|---|---|---|
| AC1.1, 1.2, 1.4 | the builds with the feature on and off; both forms of `record!` type-check the arguments | `args-evaluated-when-off`, `record-macro-silent` |
| AC1.3 | by reading; Story 11.5 makes it a test (DEC-634) | none |
| AC2.1 | the same-path measurement in the gates log | none |
| AC2.2 | the assertion in `src/logging.rs` | none: it is a compile error |
| AC2.3 | the suite per scheme, off and on | none |
| AC2.4 | `records_change_nothing` | `storage-read-in-record`, `args-evaluated-when-off` |
| AC3.1–3.3 | every test that compares whole lines; the genesis line: `node_zero_founds_the_chain_on_genesis` (`moonblokz-node-runtime`) | `hex-short`, `hash-cut`, `slot-for-sequence`, `switch-slot`, `none-word` |
| AC4.1 | `a_joining_node_says_how_it_became_ready`, `genesis_is_a_phase_change`, `a_lost_head_says_what_is_given_up` | `candidate-head-for-tip`, `candidate-word`, `candidate-no-record`, `given-up-where-stopped` (the test of `switch-restore`), `from-after-change`, `to-before-change`, `no-genesis-record`, `genesis-from-after`, `no-leave-record`, `dropped-after-clear`, `given-up-*`, `leave-head-is-given-up`, `phase-word` |
| AC4.2 | `candidate`, `valid`: `a_joining_node_says_how_it_became_ready`; `pass-failed`: `a_balance_block_below_w_is_refused` (`balance.rs`); `config-adopted`, `lock-failed`: `chain_config.rs`; `switch-restore`: `fr23_restore_failure_on_the_new_branch_reenters_collecting` (`switch.rs`); `projection-restore`: `branch.rs`, `fallback.rs`, `evidence.rs`; `recount-failed`: `currency.rs`; `corrupt-slot`: `a_lost_head_says_what_is_given_up`; `vote-fault`: `a_failed_undo_of_a_held_blocks_votes_reenters_collecting` (`late_hold.rs`) | `cause-*`: one per place in the code. **Not built:** a test for four of the five places of `vote-fault` (`cause-switch-2`, `cause-step-1`, `cause-pacing-1`, `cause-proposer-1` survive), see `deferred-work.md` |
| AC4.3 | `the_first_fault_is_the_cause` | `last-cause`, `due-ignored` |
| AC4.4 | `a_joining_node_says_how_it_became_ready`, `a_stored_child_has_its_own_record`, `a_switch_names_each_adopted_block`; an undone switch: `fr23_restore_failure_on_the_new_branch_reenters_collecting` (`switch.rs`) | `head-no-record`, `head-parent`, `stored-child-twice`, `switch-*` |
| AC4.5 | `a_head_names_its_value_votes_and_tail`, `a_head_counts_the_outputs_it_spends_and_adds` | `facts-*`, `head-value-own`, `head-tail-zero` |
| AC5.1, 5.2 | five tests in `src/line.rs` of `rp-usb-console` | `line-*`, `prefix-*`, `full-last-packet` |
| AC5.3 | the rule: `a_notice_never_takes_the_last_slot` (`src/line.rs`); the queue itself and a line lost with the connection need a board | `notice-takes-last-slot`, `room-always-two` |
| AC5.4 | **No test:** the commands need the device; to be seen on a board together with AC8.4 | none |
| AC6.3, 6.5 | the three tests in `src/node_scope.rs` of `moonblokz-radio-lib` | `wrapper-*` |
| AC6.4 | `a_nodes_line_is_printed_with_its_identifier_and_captured` (`log_capture.rs` of the simulator) | `sim-*` |
| AC7 | the firmware's builds with and without the feature; the bench's build | none |
| AC8.1–8.3 | `footprint.py` per scheme; an ELF without a logger or without records is refused (gates log, last block of the review run) | none |
| AC8.4 | **Not built:** no board was attached, see `deferred-work.md` | none |

### File List

- **rp-usb-console:** `src/line.rs` (new), `src/lib.rs`, `README.md`
- **moonblokz-radio-lib:** `src/node_scope.rs` (new), `src/lib.rs`, `src/relay_manager.rs`, `src/rx_handler.rs`, `src/tx_scheduler.rs`, `src/wait_pool.rs`, `src/radio_devices/{echo,rp_lora_sx1262,simulator}.rs`, the embedded example
- **moonblokz-radio-simulator:** `src/simulation/{log_capture,network,node_task}.rs`, `src/main.rs`
- **moonblokz-mempool, moonblokz-vote:** `Cargo.toml`
- **moonblokz-blockchain:** `src/logging.rs`, `src/api/tests/logging.rs` (new); `src/api/*.rs`, `src/api/tests/*.rs`, `src/intake.rs`, `src/prng.rs`, `Cargo.toml`
- **moonblokz-node-runtime:** `Cargo.toml`, `src/lib.rs`, `src/tests.rs`
- **moonblokz-node-rp2040:** `Cargo.toml`, `src/main.rs`, `README.md`, `tools/footprint/{footprint,stack_depth}.py`
- **moonblokz-info:** the register, PRD, FR index, architecture, system constraints, simulator implementation

### Change Log

- 2026-12-25: created; D1–D4 open.
- 2026-12-25: D1 ratified, with the line of 384 bytes → DEC-635; amended the same day to whole hashes. D2 ratified (a) → DEC-636. D3 ratified (a), amended → DEC-637. D4 ratified (a) → DEC-638; dev-story started.
- 2026-12-26: after the review, the change to Processing names the tip that is checked → DEC-641; the line of lost lines takes the level of the next line → DEC-642.
- 2026-12-26: code review; RD1 (a) → DEC-639, RD2 (a) → DEC-640, seven patches → done. AC8.4 goes to Story 11.5.
- 2026-12-25: dev-story finished → review. The console's call is a log prefix (Project Lead).
