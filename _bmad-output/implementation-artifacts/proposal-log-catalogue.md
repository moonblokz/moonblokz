# What the Node Logs (FR64 catalogue, derived from the code)

**Date:** 2026-12-25 · **For:** decision E11-3 of the Epic 11 epic-start pass (`epics.md`) · **Status:** RATIFIED by the Project Lead, 2026-12-25 (with the rules of §2)
**Method:** the non-test source of the blockchain (`265b822`), mempool (`1b615f1`), vote (`e843d0a`) and node-runtime (`80ffc3b`) crates was read in full by three readers who were told not to use FR64 as a source. The main claims (§3) were checked again in the code by the author. FR64 is compared only in §5. Names are illustrative; Story 11.1 settles them. Since the ratification PRD FR64 holds the catalogue (DEC-628); this file keeps the derivation.

## 1. The questions a log has to answer

1. **Different chains:** where did two nodes part, and why does each stay on its own?
2. **Stuck:** why does the head not move, or why is the node still Collecting?
3. **Silent:** it was this node's turn; why is there no block?
4. **Lost:** where did a transaction or a block go?
5. **Local fault:** what did the code swallow?
6. **Outside load:** what can a stranger make the node do, or write?

## 2. Rules that follow from the code

- **One record per outcome, with its cause.** Not one record per check.
- **The cause has to be carried to the outcome.** The code reduces it early: a block's validation error becomes `Invalid` / `Local`, a storage error becomes `None`, about 20 failures of block creation become `Refused`, about ten causes set one flag `reentry_due`. The check itself also runs in trials, so it cannot write the record. Proposed: a cause type that is a number with logging on and has size zero with logging off, returned in those types. No cost in a build without logging, no stale value.
- **What repeats is written at an event, not when polled.** "Why do I not create a block" is asked at every tick. One record at each head change answers it, without remembering what was written last.
- **Whatever a stranger can cause is `debug!` at most.** Otherwise one sender pushes the important records out of the console's queue of ten.
- **A state that must not occur is `error!`, under one event name with a site code.** Some guards return silently today and the node goes on with a wrong value.

## 3. The most dangerous silent places (checked)

| Place | What happens today |
|---|---|
| `creation_gate_open` (`creation.rs`) | Not Ready, unknown obligation, open run, sequence ceiling, wrong or unregistered key, own block already stored: all give the same `None`. The node looks healthy and never creates |
| `Creation::Refused` (`creation.rs`, `replay.rs`, `twin.rs`) | A block that is due cannot be made or is refused by the node itself. A due replay or fact block that fails also stops ordinary blocks |
| `switch_target`, `switch_toward` (`switch.rs`) | A better branch is not taken (too short, too deep, read error). The next comparison comes only with another block |
| `drive_forward_extension` (`forward.rs`), `best_stored_child` | The next block is held but cannot be judged for a local reason. The head stops while every call answers "accepted" |
| `commit_durable_chain_config` (`chain_config.rs`) | A complete valid chain is dropped because the configuration could not be locked, and the whole pass runs again at the next block |
| `parent_recovery_tick` (`calls.rs`) | Without a configuration the node never asks for a missing parent, and answers `Idle` |

## 4. The catalogue

Levels as ratified in E11-2. "Q" is the question of §1 it answers.

| # | Record | Level | Carries | Q |
|---|---|---|---|---|
| **Node and phase** | | | | |
| 1 | boot start / end | info, error if refused | blocks found, slots skipped, links repaired, configuration (locked / loaded / none), phase, head, `W`, `H` | 2, 5 |
| 2 | phase change | info | from, to, cause, head, transactions dropped | 2, 5 |
| 3 | still collecting | debug | best chain's tip and length, length needed, reason (too short, no configuration, excluded by head marks, broken link) | 2 |
| 4 | full check start / progress / end | info, warn if failed | tip, length, position, failing block and exact reason, blocks deleted | 1, 2 |
| 5 | configuration loaded / dropped / locked / lock failed | info, error if failed | source block, digest of the content, cause | 1, 2 |
| **Blocks** | | | | |
| 6 | block received | debug | sequence, hash, creator, kind, result (head, side, orphan, held, known, refused), exact cause | 1, 4, 6 |
| 7 | new head, one per block | info | sequence, hash, creator, kind, transactions, creator's vote before, outputs spent / added, branch value, tail | 1 |
| 8 | what comes next, once per call that changed the head | debug | next sequence, first creator, own rank, what the block owes, why this node may not create, next wake-up and its reason | 2, 3 |
| 9 | held block released | debug | hash, result | 2 |
| 10 | head stalled: the next block is held but cannot be judged | warn | block, cause | 2, 5 |
| 11 | blocks deleted | debug | first block, count, cause (invalid, forged, configuration, head marks, out of reach) | 1, 4 |
| 12 | branch evicted for room | debug | its tip, blocks removed, value, the block that needed the room | 1, 4, 6 |
| 13 | corrupt or empty slot released | error | slot, block, whether it was on the active chain | 4, 5 |
| **Branches** | | | | |
| 14 | side branch joined | debug | tip, value, active value | 1 |
| 15 | branch comparison | debug | best other tip, both values, decision or why it cannot be taken | 1 |
| 16 | switch start / end | info, warn if abandoned | old and new tip, common ancestor, blocks undone / applied, cause | 1 |
| **Own blocks** | | | | |
| 17 | block created | info | hash, kind, rank, transactions, fill | 3 |
| 18 | block due but not made | warn, error if the node refuses its own block | kind, step, cause | 3, 5 |
| 19 | grace: started, next rank admitted | debug | start, cause, rank | 3 |
| **Deviation and support** | | | | |
| 20 | own deviation opened / not opened / given up | info, warn | sequence, supports held / needed, cause | 3 |
| 21 | support sent / withheld (deviating blocks only) | debug | block, reason | 1, 3 |
| 22 | support received | debug | sender, block, counted (held / needed) or refused with cause | 3, 6 |
| 23 | support switched off until the next Ready entry | error | cause | 3, 5 |
| **Twins** | | | | |
| 24 | twin found / forgery deleted | debug | creator, sequence, both hashes | 1, 6 |
| 25 | credit drop starts / ends | info | creator, sequence, vote before | 1 |
| **Transactions** | | | | |
| 26 | transaction received | debug | hash, radio or local, result, exact cause | 4, 6 |
| 27 | transaction leaves or changes state | debug | hash, evicted / expired / confirmed / deferred / promoted / returned by an undone block (and whether it fitted), cause | 4 |
| **Messages between nodes** | | | | |
| 28 | missing parent asked for, or impossible | debug, warn if impossible | hash, sequence, cause | 2, 4 |
| 29 | transaction requested; request answered or not | debug | hash or cause | 4, 6 |
| 30 | transaction sent again (FR13) | debug | hash | 4 |
| **Faults** | | | | |
| 31 | storage error | error | slot, operation, kind | 5 |
| 32 | impossible state | error | site code, values | 5 |
| **Computation** | | | | |
| 33 | trial start / end, vote steps, mempool moves during a switch | trace | reason, verdict; node, vote before / after | 1 |

The seed's fingerprint is a short record of its own, written in `init` before record 1: the module does not keep the seed (E11-5).

At `info` a healthy node writes about one line per block, two for its own.

A storage error (31) can repeat, because a scan reads the same slot again; Story 11.1 decides how it is limited. Queries write nothing of their own; their storage errors appear as 31.

## 5. Compared with FR64

**In both (kept):** block intake and status, trust-anchor and configuration violations (as causes of 6 and 26), phase changes, restart, genesis, configuration, chain switch, eviction, reclamation, twins and penalty, grace, block creation, balance and carry-forward blocks (kinds of 17 and 7), approval evidence (a kind of 17), transaction intake, mempool changes, parent recovery, failed full check, initialization with the seed's fingerprint.

**In FR64, not here:**
- creator-order refresh, creator-role transition: no such event in the code; record 8 names the next creator and the own rank;
- single UTXO bits and recomputation counts: counts in 7 and 16;
- intake suspension markers: the restart is one call;
- the scoring module's commit decision: it follows from the outcome (DEC-620), so it repeats 26;
- tail advance as an event of its own: a field of 7;
- vote updates at `debug!`: `trace!` (E11-2).

**Here, not in FR64:** 3, 8, 9, 10, 15, 18, 20, 21, 22, 23, 28 (impossible), 29, 30, 31, 32; the causes and counts of 5, 11 and 13; the outcome of transactions returned by an undone block (27).

**Different level:** FR64 puts a refused block and an eviction at `warn!`; here they are `debug!`, because a stranger can cause any number of them. Two of FR64's `error!` events, the trust-anchor mismatches at intake, go the same way for the same reason.

## 6. Found on the way, not part of the logging decision

- **`initialize_from_storage`:** if the control plane is unreadable and no slot reads back as a block, the node answers `StartedCollecting`, as a fresh node, even when the slots failed with an error and are not empty. The path with a readable control plane refuses the same store (`NoUsableTree`). The RP2040 firmware reads the control data itself before it starts the blockchain, so the case needs a read that fails only the second time.
- **Currency total out of range (`step.rs`)** is reported as a storage read error: the name misleads.
- **Not proven by the readers:** a transient read error at restart may leave a parent request with an all-zero hash until the next rebuild (`seed_missing_parent_hashes`); a candidate the block builder refuses may re-arm creation at once (`creation.rs`, the fill).
