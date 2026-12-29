# Story 11.5: Single-Crate Simulator Parity & the Validation-Bypass Prohibition (FR62)

Status: done
<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 (a), D2 (a) and D3 (a) are ratified** (Project Lead, 2026-12-27) → DEC-661 to DEC-663; the review added DEC-664 (2026-12-28). Ratified before: DEC-612 (parity at the level of the crate), DEC-633 (the board bench compares digests), DEC-634 (the test that reads the sources), DEC-658 (the digest with logging off and on).
>
> **A board is needed** for AC4 and AC5. None was attached on 2026-12-27; the runs were made on 2026-12-27 and 2026-12-28. Everything else can be built and tested without one.
>
> **Register numbers.** D1 to D3 are **DEC-661..663**, RD3 of the review is **DEC-664**. Next free: **DEC-665** and **O-065** (checked 2026-12-28; no open pull request in `moonblokz-info` but this story's). Check again before use.
>
> **Baselines (2026-12-27, `main`, clean, equal to `origin/main`):**
>
> | Repository | Commit | Role |
> |---|---|---|
> | `moonblokz-blockchain` | `57c1135` | The test of the sources, the new sessions, the generator; `Debug` on the public answers (D1) |
> | `moonblokz-node-rp2040` | `fb98bee` | The bench on the board, the replay program (D2), `bench.py` |
> | `moonblokz-info` | `f98940c` | Decision rows, architecture §10, operating model |
> | mempool `da9680e`, vote `d37be3b`, configuration `f6dfb18`, vm `efa5547`, chain-types `04d4e08`, crypto `9f6a3d3`, storage `a41b204`, `rp-usb-console` `b3d97dc` | | Read or used, not changed |

## Story

As a blockchain-module developer,
I want proof that the same source gives the same answers on the RP2040 and on a computer, and a test that refuses any conditional compilation that could change them,
so that what the simulator and the tests exercise is the chain logic that ships on the device (FR62).

## Context

The story adds tests and tools. The node behaves as before. "The simulator" here means a program on the computer; putting the node runtime into `moonblokz-radio-simulator`, its time driver and the airtime check of AR-007 / AR-023 belong to Story 12.11 (DEC-612).

### Findings (create-story, 2026-12-27)

*Tried* means built and run in a scratch copy (`story-11-5-trial.diff`); *code reading* means read only.

- **F1: 32 and 64 bits agree today.** *Tried.* First with Schnorr. One replay program, built for the computer and for `thumbv6m-none-eabi`, ran on the computer and on an emulated Cortex-M3 (QEMU `mps2-an385`), both with the production profile (1 000 nodes, 654 slots, a mempool of 128 entries). It played all three existing bench variants and six sessions taken from Story 11.4. All 1 339 answers with their `NextCall` were equal. The emulated run took 24 s. The creation variant agreed with both BLS schemes too: 473 answers with `bls-min-sig` and 465 with `bls-min-pk`, about 12 minutes each, side by side; the board needs more than two hours for each. This is D2.
- **F2: The comparison finds a 32-bit fault only if a value needs more than 32 bits.** *Tried.* An accept time cut to 32 bits changed 284 answers. A balance cut to 32 bits changed none, because every session has a supply of 1 000 000 000. With a supply of 5 000 000 000 000 the same fault showed. So the new sessions need large amounts (AC3.3).
- **F3: The digest of Story 11.4 cannot run on the board.** *Code reading.* It hashes the `Debug` text of the answers, and the public answers have `Debug` only under `cfg(test)`. *Tried:* with `Debug` in every build the node's flash is unchanged, 190 332 B before and after (Schnorr, without logging). This is D1.
- **F4: The computer does not run the production profile today.** *Code reading.* The generator's self-check uses 16 nodes and 48 slots, the board 1 000 and 654. The trial shows that the production profile runs on the computer as it is.
- **F5: Some answers are reached by no session at all.** *Tried*, Schnorr, all variants and the six sessions: `AcceptedAndSendSupport`, `DuplicateKnown`, the refused blocks (`OutOfWindow`, `InvalidEvidence`, `Unstorable`), `Confirmed`, `OutputUnavailable`, `ResumedCollecting`, `NotReady`, `UnknownNode`, `MempoolFull`.
- **F6: The list of DEC-634 fits the code.** *Tried.* A test reads the 56 source files of the five crates and passes; 14 forbidden conditions, one for each class, are all found. The list needs three clarifications: `cfg_attr(not(test), allow(dead_code))` is harmless; `debug_assert!` is no condition of the list (it decides nothing, DEC-511); a macro call that makes test-only items is an item (`why.rs`).
- **F7: Two crates stand in neither list of DEC-634.** *Code reading.* `moonblokz-chain-types` decides which bytes are a block, `moonblokz-crypto-lib` which signature is valid. Neither is read by the test, and neither is among the parts that may differ. Both use only the scheme, the block size and `test` today; no condition asks for the target. This is D3.
- **F8: `cfg` in the source is not the only door.** *Code reading.* A `[target.…]` table in `Cargo.toml` or a build script would do the same. None of the seven crates has one.
- **F9: Many nodes in one process do not disturb each other.** *Tried.* The seven sessions of Story 11.4, run side by side in one thread, one event of each in turn, answered as each does alone.

**Model scope (DEC-509):** no rule changes; the model stays as it is.

### Outside inputs (DEC-621)

No production code changes its behavior, so no new input is handled.

## Acceptance Criteria

**AC1: No condition outside the list (DEC-634, D3).**
1. A test in the blockchain crate reads the sources of `moonblokz-blockchain`, `-mempool`, `-vote`, `-configuration` and `-vm`, and fails on every `cfg`, `cfg!` and `cfg_attr` outside this list, naming file and line:
   - the `introspection` feature on an item;
   - the `logging` feature, in `src/logging.rs` only;
   - `test`, and `any(test, feature = "test-oracle")`, on a whole item;
   - `cfg_attr` with one of these two conditions and a derive, and `cfg_attr(not(test), allow(dead_code))`;
   - `cfg(test)` inside a production function, only before a call of `test_seams::count`, and at the two named places `grace_admits` (`api/grace.rs`) and `payload_room` (`api/proposer.rs`).
2. *(D3)* It reads `moonblokz-chain-types` and `moonblokz-crypto-lib` too. There the scheme and block-size features are allowed as well, nothing else.
3. It fails on a `[target.…]` table and on a build script in these crates, and on a `cfg_if!` or `cfg_select!`. *(DEC-664)* It also reads the crates' `.cargo/config.toml`, where only the setting for Miri may stand.
4. Only a file that is reached through a `cfg(test)` module is left out, not every file whose path contains `tests`.
5. A second test gives it one example of each forbidden class, and each is found: target, scheme, block size, logging outside its module, `not(test)`, `cfg!(test)`, a test that returns or sets a value, `debug_assertions`, a condition over several lines, `cfg_attr` with a target, a condition after a test module, a target table, a build script.

**AC2: One digest of each answer (DEC-633, D1).**
1. The digest covers the complete answer with its `NextCall`. For a block that is read or to be sent, it covers the block's bytes; for genesis, both blocks.
2. *(Reworded in the review, RD2.)* It is computed after the time of the call is taken, and outside the functions whose stack `footprint.py --bench-inputs` measures. The deepest stack of the bench does not rise. Single entries do, because the timed function returns the complete answer; the notes say by how much, and these figures cannot be compared directly with those of Stories 12.3 and 12.5.
3. The `R` line gains `d=<8 hex digits>`, and stays within the console's 384 B. The run ends with one digest over all.

**AC3: The sessions.**
1. A new Schnorr variant `parity` with sessions that reach, on the production profile: genesis; a local transaction; an eviction from the full mempool of 128 entries; replenishment requests, answered and not; a chain switch. The recorded sessions of `api/tests/rerun.rs` are their source.
2. The same variant also reaches the answers of F5, but for `Unstorable`, which needs a fault of the storage or a full table. `MempoolFull` comes only for a transaction of another node given to the local entrance.
3. One session has a supply, an amount and a balance above 2³² *(F2)*.
4. Every session of every variant ends with the read calls: the balance of each known node, each block of the window by sequence, the head by hash, the outputs of an address, the state of a transaction.
5. A test checks what the sessions reach, as `the_sessions_reach_every_path` does.

**AC4: The comparison.**
1. The expected digests come from a run on the computer with the production profile *(F4)*. `bench.py` compares them with the board's in both directions: a digest that is missing on either side fails the run.
2. *(D2)* The same comparison runs on the emulated 32-bit processor, without a board. Every variant with Schnorr is a gate of each story that changes one of the linked crates (under a minute). The creation variant with each BLS scheme (about 10 minutes, side by side) runs in this story, in 11.7, and before a release.
3. On the board: Schnorr with all four variants (about 8 minutes), each BLS scheme once with the creation variant (about 2 h 10 min and 2 h 20 min, unattended).
4. Controls, each seen to fail: an accept time cut to 32 bits, a balance cut to 32 bits.

**AC5: Left over from Story 11.1, on the board.**
1. The time of one line with the fields of a head record (record 7) is measured with room in the queue and with a full queue (11.1 AC8.4). The bench writes such lines itself, so its build needs no `logging`.
2. A burst of more than ten lines gives a notice with the number of lost lines, followed by a line; the notice has the level of that line (11.1 AC5.3, DEC-642).
3. A line that is too long ends in `...` and its line end; the next one starts on its own line.
4. `/LT` to `/LO` and `/LM` work (11.1 AC5.4).
5. A line lost with the connection is counted. If closing the port on the computer does not break the connection, this needs a hand on the cable; then it stays open and says so.

**AC6: Logging changes nothing.** On the computer the `parity` variant gives the same digests with logging off and on. The `DIGEST` constants of Story 11.4 stay as they are.

**AC7: Many nodes in one process.**
1. The sessions of `rerun.rs`, side by side in one thread, answer as each does alone; so do they in threads of their own.
2. A node over a borrowed storage that is a local variable is built, used and dropped, and another one is built over the same storage: nothing needs `'static` or `Box::leak`.

**AC8: Production build.** Outside `#[cfg(test)]` only the derives of D1 change. The node's flash, static RAM and stack peak are unchanged in the three schemes, with `logging` off and on, measured in the same path.

**AC9: Quality.** Mutation run (DEC-592). Gates for the changed crates: three schemes, logging off and on; clippy, `cargo fmt --check`, Miri `init_`, the `thumbv6m` build, `footprint.py` for the node and for the bench. Logged with exit codes.

## Decisions

### D1: How are the answers digested on the board? (F3) — **RATIFIED (a)** — Project Lead, 2026-12-27 → DEC-661

- **(a) RATIFIED: the public answers get `Debug` in every build, and the digest is the hash of that text.** A new variant or field joins the digest by itself. It is the same text that the digest of Story 11.4 hashes. Cost on the node: none, 190 332 B of flash before and after, because nothing there uses it.
- (b) A function in the bench that turns each answer into bytes, and the same one in the program on the computer. Rejected: about 100 lines that must follow every change of an answer, and a forgotten field is not noticed, since both sides would leave it out.
- (c) Keep the outcome code and the `NextCall`. Rejected: DEC-633 asks for the complete outcome.

*Check against system-constraints §0:* it says "do not add `Debug` … unless a real consumer requires them". The bench firmware is such a consumer, and the reason is written at the derive. The risk is that a later log line on the node prints an answer with `{:?}` and pulls the text in; `footprint.py` shows that. `NextCall` keeps having no derive; the bench prints it itself.

### D2: Is the emulated 32-bit run a gate, next to the board? (F1) — **RATIFIED (a)** — Project Lead, 2026-12-27 → DEC-662

DEC-633 rejected an emulated target in place of the board, because it is not the node's own build, and kept it for the case that no board is there. It is now measured.

- **(a) RATIFIED: both.** The board runs in this story, as ratified, and before a release. The emulated run joins the gates, Schnorr in every story and BLS as AC4.2 says. The replay code exists once, in `moonblokz-node-rp2040`: the bench uses it on the board, and a small program uses it on the computer and in QEMU. Reasoning: a fault of 32 bits shows in every story, not once a year. Story 11.7 can compare before and after the move without a board. The program also gives the expected digests with the production profile, which the generator cannot do today. Cost: one small program (about 200 lines in the trial) and QEMU on the developer's computer.
- (b) The board only. Rejected: nobody attaches a board for every story, so the check would run once.
- (c) The emulated run only. Rejected in DEC-633, and still right: the flash storage, the node's build options and the real processor would stay unchecked.

*Limit of the emulated run:* another processor core (Cortex-M3 running code for the M0+), and the storage in RAM.

*Check:* tools only, no byte in the node. It amends DEC-633.

### D3: Does the test read `chain-types` and the crypto library too? (F7) — **RATIFIED (a)** — Project Lead, 2026-12-27 → DEC-663

- **(a) RATIFIED: yes, with the scheme and the block size allowed there.** These two features are what the two crates are for, and both sides of a comparison use the same choice (FR62). A condition on the target would be a bypass exactly where validity is decided. Cost: two more folders and one more line in the list. Both pass today (code reading).
- (b) The five crates of DEC-634. Rejected: a signature check that is weaker on the computer would pass.
- (c) The storage crate too. Rejected: its backends differ by design, and DEC-634 names them.

*Check:* tests only. It amends DEC-634.

## Tasks / Subtasks

- [x] **Task 0: Knowledge base** (`moonblokz-info`, branch `story-11-5-simulator-parity`, draft PR against `main`): register rows for D1 to D3 with the rejected options, the notes at DEC-633 and DEC-634; PRD FR62 and its row in the FR index (the crates that are read); architecture §10 ("It is the only run that shows a fault of the 32-bit `usize`" is no longer true with D2).
- [x] **Task 1: The test of the sources (AC1).**
- [x] **Task 2: `Debug` on the public answers (D1)**, `SupportMessage` and `StoredBlock` included, and the footprint before and after (AC8).
- [x] **Task 3: The replay code and its program (AC2, AC4.1, AC4.2, D2).** Then the bench on top of it.
- [x] **Task 4: The sessions (AC3)** in the generator.
- [x] **Task 5: `bench.py`**: the variant `parity`, the digest, the run on the computer and in QEMU; old logs can still be read.
- [x] **Task 6: Many nodes (AC7), logging (AC6).**
- [x] **Task 7: Mutation run**, before the review. At least: each class of AC1.5; each allowed place of AC1.1 taken out of the list; a digest without the `NextCall`, without the block's bytes, computed over the code alone; a missing digest that `bench.py` accepts; the two controls of AC4.4; a path taken out of a session.
- [x] **Task 8: The board (AC4.3, AC5).** Ask the Project Lead to attach it. Schnorr first; then the two BLS runs in the background.
- [x] **Task 9: Gates (AC9).** Log in `story-11-5-review.gates.log`, with the exit code of every command and the head commits. Run schemes and features side by side; check `df` first.
- [x] **Task 10: Completion.** Test ledger (DEC-402); draft PRs against `main`, never stacked; the `cfg` rule in `project-context.md` (E11-9); the QEMU gate in `AGENTS.md`; close the two entries of `deferred-work.md`; `operating-model-built-check.py` and `terminology-check.py`. Last: the search for old wording (DEC-624).

**Merge order:** the blockchain first, then `moonblokz-node-rp2040`, whose bench needs `Debug`. `moonblokz-info` is independent.

## Dev Notes

### Where the code goes

- `moonblokz-blockchain/src/api/tests/conditions.rs` (new): AC1. It finds the sibling crates from `CARGO_MANIFEST_DIR`, as the path dependencies do; Story 11.7 moves both together.
- `api/tests/bench_inputs.rs`: the variant and the read calls. Its format has room for new kinds (`0x14` onwards). `api/tests/rerun.rs`: the sessions, side by side.
- `moonblokz-node-rp2040`: the replay code (records, clock, one call, digest) without a dependency on the board; `src/bin/bench.rs` keeps the timer, the console and its `time_…` functions, which `footprint.py` knows by name. `src/profile.rs` stays the one place of the profile.
- The trial's program (`parity` in the diff) shows what compiles. It is a sketch.

### Traps

- **The profile must be the same on both sides.** `StoredBlock` contains a slot number, and the eviction depends on the size of the pool.
- **The mempool of the tests is small.** The session `filled` has 24 transactions, far fewer than 128 entries. The trial used 140: 12 were evicted or refused. They cost about 35 s on the board.
- **`faulty` and `worn` cannot run on the board:** its storage has no list of faults. They stay on the computer.
- **The clock.** Outside a clock session every record runs 2³² ms after the one before. The sessions of `rerun.rs` have their own times: put a CLOCK before each change, and after a RESTART count from the restart, because it ends the clock session.
- **Losing a line fails the run.** Keep one line per record and its pause of 30 ms; a build with `logging` would fill the queue.
- **QEMU and `cortex-m-rt`:** the storage crate brings in `embassy-rp` on ARM. Because of it the linker wants an interrupt table, and `critical-section` is fixed to a `u8` state. The trial has a table of its own and calls the host without `cortex-m-semihosting`.
- **`/BS` is slow under BLS**, and a board that dropped off USB has to be plugged in again with BOOTSEL held.
- **`footprint.py --base` fails today** (fresh versions break `moonblokz-radio-lib`): measure by checking out the base in place.
- **macOS has no `timeout`:** a stuck QEMU needs another limit (the trial used `perl -e 'alarm …'`).

### Library facts

No new dependency in a library crate. The program needs `cortex-m-rt` 0.7, which the firmware uses already. The trial ran with QEMU 9.2.2 from Homebrew.

### Knowledge-base scope

PRD FR62 and its digest in the FR index; decision register; architecture §10 (table row and "Parity check"). The operating model has no row for this story.

### Entries of `deferred-work.md` this story closes

The two of Story 11.1's dev-story with the owner 11.5: AC8.4, and AC5.3 with AC5.4.

### Not in this story

- The node runtime in the radio simulator, the time driver, the airtime of support messages: Story 12.11.
- A build server: Epic 13 (E11-9).
- The replay of a real device from its log: not possible (DEC-631).

### Previous story (11.4)

A story that changes behavior on purpose changes the three `DIGEST` constants; this one must not. The full disk that broke a build there came from many target folders at once.

### References

- `moonblokz-info/moonblokz-blockchain-prd.md` FR62, FR63, NFR13
- `moonblokz-info/moonblokz-decision-register.md` DEC-418, DEC-511, DEC-612, DEC-632 to DEC-634, DEC-638, DEC-642, DEC-658
- `epics.md` Story 11.5, decisions E11-8 and E11-9
- `moonblokz-blockchain`: `api/tests/bench_inputs.rs`, `api/tests/rerun.rs`, `api/outcomes.rs`; `approval.rs` `SupportMessage`, `test_seams`
- `moonblokz-node-rp2040`: `src/bin/bench.rs`, `src/profile.rs`, `tools/bench/bench.py`, `tools/footprint/footprint.py`
- `story-11-5-trial.diff`

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6 (claude-opus-5-6)

### Debug Log References

- Gates with exit codes and head commits: `story-11-5-review.gates.log`.

### Completion Notes List

- **AC1:** `src/api/tests/conditions.rs` follows the modules of the seven crates from their `lib.rs`. 38 forbidden examples, each found in both lists. It also reads the manifests, a `build.rs` and the cargo settings (DEC-664), and reports a source file that no module names.
- **AC2:** the replay code is `src/replay.rs` of `moonblokz-node-rp2040`, used by the bench and by `tools/parity`. The `time_…` functions moved there with it, and `footprint.py` names them there. The digest is the hash of the answer's text; an `R` line ends with `d=`, the run with `DIGEST`. The time of a read no longer includes its digest; the outputs of an address are read twice for that, once for the time and once for the digest.
- **AC2.2 (reworded in the review, RD2):** the digest is made outside the measured frames, but a `time_…` function now returns the complete answer and no longer its code. Single entries of the bench rise, Schnorr / `bls-min-sig` / `bls-min-pk`: `receive_block` 64 / 56 / 104 B, `receive_transaction` 80 / 80 / 88, `receive_support` 0 / 0 / 8, `on_tick` 272 / 216 / 376; `initialize_from_storage` falls by about 6 400. The deepest stack of the bench falls in all three schemes (by 4 616, 6 048 and 80 B). The node does not change.
- **AC3:** eight sessions, 878 answers. Three planned ones were dropped because no answer depended on them (the mutation run showed it): `founder` (contained in `wealthy`), `proposer` (the creation variant sends an approval evidence), `hasty` (`patient` holds a block as well). The chain switches are asserted by session name. Every record carries the outcome code the generator saw, so the board also checks that the aimed answers are reached with the production profile; of the crowd's 140 transactions 12 are evicted.
- **AC4.1, AC4.2:** `bench.py --emulated`, Schnorr: 1 960 answers of four variants, none differs. BLS creation variant: `bls-min-sig` 639 answers in about 10 minutes, `bls-min-pk` 631 in 11, none differs. Repeated after the review.
- **AC4.4:** a balance cut to 32 bits changes 11 answers of `parity`; an accept time cut to 32 bits stops the emulated replay (a block to be sent is missing).
- **AC4.3, on the board:** 3 230 answers, none differs. Schnorr: main 375, evidence 72, creation 635, parity 878. Creation variant: `bls-min-sig` 639, `bls-min-pk` 631. Schnorr and `bls-min-sig` were repeated with the firmware of the review on 2026-12-28 and 2026-12-29 (`tools/bench/results/*-s115r.*`); the digests are the same as before. The `bls-min-pk` run is the one of the dev-story (`*-s115.*`): the review changed none of its digests, but its log has no line of the script that the run passed, so `--summary-only` refuses it.
- **AC5, on the board, all six runs as expected:** a head line takes a median of 89 to 98 µs with room in the queue (at most 161) and 9 to 12 µs with a full one. *(Corrected in the review: that line was cheaper than the real record. Formatted like it, 182 to 195 µs with room, at most 256, and 8 to 17 µs with a full queue.)* The lost lines are counted, the notice has the level of the line after it, a long line is cut, and the level commands do what they say. A port closed for 10 seconds gives a notice with 138 to 141 lost lines.
- **The first board run found a fault in the bench:** the line that ends the burst was lost itself, and `bench.py` did not report it. The bench now sends lines until one is lost and then waits; a missing report fails.
- **Two `bls-min-sig` runs broke off before the third passed** (2026-12-28, 09:30 and 18:03): the board restarted in the middle of a signature check, at records 662 and 660, about 105 minutes after the start. All answers received until then were right. The cause is not proven. For a bad contact or a touched cable: after the second restart the board was away from USB twice for 9 seconds, which a restart by the firmware does not show; the third run with the same firmware passed both records, and so did the longer `bls-min-pk` run. Against it: the two times are alike. See `deferred-work.md`. The third run was started over the console with `/RS`, not by `bench.py`. A fourth, started by `bench.py` with the trace of RD1, passed on 2026-12-29 without a restart; so the cause stays unproven.
- **AC6:** `bench.py --logging`: the same 1 960 answers with the log records written. The `DIGEST` constants of Story 11.4 are unchanged.
- **AC7:** three tests in `rerun.rs`: seven nodes in one thread, seven in threads of their own, two after each other over one borrowed local storage.
- **AC8:** node flash, static RAM and stack peak equal to the byte in all three schemes, with and without logging, base and new measured in the same path (Schnorr 239 096 / 190 100 B of flash).
- **Mutation run:** the first one (49 mutants) showed the three redundant sessions above, a chain switch that nothing asserted and a missing forbidden example. Repeated on the final variant with the rules of the review: 74 mutants, none survives (`story-11-5-mutants.log`). It found that the check of the eviction also passed without one, and that nothing tested the level of an early notice; both are closed.
- **Footprint:** kept in `story-11-5-footprint.json`, node and bench, before and after, three schemes.
- **The search for old wording (DEC-624):** "the only run that shows a 32-bit fault", "five crates", "about a minute", "89 to 98 µs" and `virtual_now`'s old place, in the knowledge base, the epics, `project-context.md`, `AGENTS.md`, `deferred-work.md` and the sources; what remains is history (decision rows, change logs).

### Test ledger (DEC-402)

| AC | Test | Mutants |
|---|---|---|
| AC1.1, 1.2, 1.4 | `nothing_is_compiled_conditionally_outside_the_list` | `allow-*` |
| AC1.1, 1.3, 1.5 | `every_forbidden_condition_is_found` | the other mutants of `conditions.rs` |
| AC1.3, 1.4 | `a_crate_hides_nothing_beside_its_modules` | `tests-not-followed`, `unread-not-said`, `build-script`, `settings-*`, `files-unread` |
| AC2.1 | `a_digest_covers_the_answer_and_its_next_call`, `a_digest_covers_the_whole_text`, `a_block_counts_with_all_its_bytes` | `no-next`, `code-alone`, `text-start`, `block-header` |
| AC3.1 to 3.3, 3.5 | `the_variant_reaches_its_answers` | `without-*`, `small-gift`, `small-supply`, `evicts-nothing`, `codes-not-kept` |
| AC3.4 | `every_session_ends_with_reads` | `no-last-reads`, `no-reads-between`; `reads-move-next` (seen by the generator) |
| AC4.1 | `test_bench.py`, `Comparison`, `Summary` | `one-side`, `no-total`, `none-compared`, `board-only`, `host-only`, `passed-not-read`, `unfinished-ok` |
| AC4.2, 4.4 | `bench.py --emulated` | `CONTROL-accept-32`, `CONTROL-balance-32` |
| AC4.3, AC5 | `bench.py <scheme> --variant <v>` on the board; evaluation: `test_bench.py`, `Console` | `notice-level`, `notice-count`, `few-lines-ok` |
| AC6 | `bench.py --logging`, `the_sessions_end_as_they_always_did` | `no-log-records` |
| AC7 | `nodes_in_one_thread_do_not_disturb_each_other`, `nodes_in_threads_of_their_own_do_not_disturb_each_other`, `a_node_needs_nothing_static` | none |

### File List

- `moonblokz-blockchain`: `src/api/outcomes.rs`, `src/approval.rs` (derives); `src/api/tests/mod.rs`, `rerun.rs`, `bench_inputs.rs`; new `src/api/tests/conditions.rs`, `src/api/tests/bench_inputs/parity.rs`
- `moonblokz-node-rp2040`: `src/bin/bench.rs`, `tools/bench/bench.py`, `tools/bench/creation.py`, `tools/footprint/footprint.py`; new `src/replay.rs`, `tools/bench/test_bench.py`, `tools/parity/` (`Cargo.toml`, `build.rs`, `memory.x`, `src/main.rs`)
- `moonblokz-info`: decision register, PRD, FR index, blockchain architecture §10
- Workspace: `AGENTS.md`, `_bmad-output/project-context.md`, `_bmad-output/planning-artifacts/epics.md`

### Review Findings

Code review 2026-12-28: three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor), each finding checked in the code. Nothing found makes a board result wrong: the answers were compared again from the logs, and every outcome code the parity variant aims at occurs in the board's log.

**Decisions**

- [x] [Review][Decision] RD1: the two restarts of the board have no proven cause, and a panic of the bench leaves no trace. **RATIFIED (a) — Project Lead, 2026-12-28:** the bench keeps the place of a panic over the reset and prints it at the start with the cause of the last reset; then the `bls-min-sig` run is repeated with another cable and port. Rejected: leaving it to the next long run (a new restart would again have no cause); repeating without a trace (the same).
- [x] [Review][Decision] RD2: AC2.2 says the digest does not raise the measured stack peaks; three of the five entries rise by 56 to 368 B, because the timed function returns the complete answer. **RATIFIED (a) — Project Lead, 2026-12-28:** accepted, and AC2.2 is reworded: the digest is made outside the measured functions, the deepest stack of the bench does not rise, and the story states the rise of single entries. Limit: the entry figures cannot be compared directly with those of Stories 12.3 and 12.5. Rejected: a build of its own for the stack (two variants to keep, and not the one that runs on the board); further changes of the bench (the first one gained 24 B at most, and nothing depends on these figures).
- [x] [Review][Decision] RD3: `moonblokz-blockchain/.cargo/config.toml` has a `[target.'cfg(miri)']` table, which the test does not read and no decision mentions — **RATIFIED (a) — Project Lead, 2026-12-28 → DEC-664:** the test reads the file in all seven crates and allows this one setting. Limit: `RUSTFLAGS` in the environment is not seen. Rejected: leaving the files out as a stated limit; no exception, with the flag on Miri's command line.

**Patches: the test of the sources** (`src/api/tests/conditions.rs`; none of these forms is in the code today)

- [x] [Review][Patch] P1: only the first condition of a line is read (`cfg!(feature = "schnorr") && cfg!(unix)` passes in the two tiered crates and in `logging.rs`) [conditions.rs:134]
- [x] [Review][Patch] P2: `pub(super) mod` and `pub(in …) mod` are not followed; the number of files is no guard for six of the seven crates. Compare the files read with those in the folder [conditions.rs:121]
- [x] [Review][Patch] P3: a test-only `fn` four columns deep inside a top-level function passes as a method [conditions.rs:176]
- [x] [Review][Patch] P4: `not(feature = "introspection")` passes, so a function can exist twice; AC1.1 allows the feature on an item only [conditions.rs:145]
- [x] [Review][Patch] P5: also passing: `cfg_attr` with more after the derive, `cfg![…]`, a condition after a string with `//`, `option_env!`, an empty `mod x {}` for tests (hides the next item), `target.'…'` and `[lib] path` in a manifest. No example for the file `build.rs`; a manifest finding does not name file and line [conditions.rs:103-219]
- [x] [Review][Patch] P6: `debug_assert!` is not looked for, as decided (F6, DEC-511); the header of the test does not say so [conditions.rs:1]

**Patches: checks that can pass without checking**

- [x] [Review][Patch] P7: the parity records carry no expected outcome code, and the test of the reached answers runs on 16 nodes and 48 slots; with the production profile nothing checks what was reached. Write the code the generator saw [bench_inputs/parity.rs:208]
- [x] [Review][Patch] P8: no test asserts the eviction (AC3.1) [bench_inputs/parity.rs:232]
- [x] [Review][Patch] P9: `with_reads` replaces every recorded `next`, so the self-check compares the replay with itself. Replace only an instant from before the anchor [bench_inputs.rs:2218]
- [x] [Review][Patch] P10: `--logging` passes if no log record is written; count them [tools/parity/src/main.rs:92]
- [x] [Review][Patch] P11: `--emulated --logging` runs no emulator and ends with 0; empty inputs give "0 answers, 0 differ" and 0 [bench.py:145]
- [x] [Review][Patch] P12: `--summary-only` accepts a broken, a failed and an empty log; the results of the level commands are not in the summary; old files of an earlier run stay [bench.py:396]
- [x] [Review][Patch] P13: a board lost during the level commands ends in a traceback, a failed replay does not show its text, a missing `DIGEST` makes the count one too low, a few `LINE` times are enough for a median [bench.py:127, 318, 351, 457]
- [x] [Review][Patch] P14: a hard fault in the emulated program hangs for 30 minutes [tools/parity/src/main.rs:117]; the loop that waits for a lost line has no bound [bench.rs, `console_lines`]; a REQUEST with an incomplete word is accepted [replay.rs, `KIND_REQUEST`]

**Patches: measurements and records**

- [x] [Review][Patch] P15: the measured head line prints its hash as four words, the real record 7 as 32 bytes, so 89 to 98 µs is too low. Format it as the record does and measure again on the board; correct `deferred-work.md` (AC5.1) [bench.rs, `time_head_line`]
- [x] [Review][Patch] P16: the time of a read call includes its digest (AC2.2) [replay.rs, `time_other`]
- [x] [Review][Patch] P17: the footprint and the mutation run are not in the gate log and not kept; the control of AC4.4 was measured before three sessions were dropped; the third `bls-min-sig` run was started over the console and not by `bench.py`. Repeat, keep, and say so (AC8, AC9)
- [x] [Review][Patch] P18: texts: `virtual_now`'s place [bench_inputs.rs:1781], the two named places in `project-context.md`, one duration for the emulated gate, "the hash of that text" (it also depends on how the text arrives in pieces), "the session's last transaction", the DEC-624 search in the notes

Dismissed: 4 (all nested `Debug` implementations are derived, so no digest leaves a field out; a test-only `use` is an item, as AC1.1 allows; the closed port is only reported, as AC5.5 says; the size of the wide-value session meets AC3.3).

### Change Log

- 2026-12-27: create-story.
- 2026-12-27: D1 (a), D2 (a) and D3 (a) ratified.
- 2026-12-27: dev-story: everything but the board (Task 8).
- 2026-12-28: the runs on the board; status review.
- 2026-12-28: code review: RD1 to RD3 (a) ratified (RD3 → DEC-664), P1 to P18 applied.
- 2026-12-29: Schnorr and `bls-min-sig` repeated on the board; status done.
