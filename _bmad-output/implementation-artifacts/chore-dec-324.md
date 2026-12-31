# Chore DEC-324: a failed repair no longer hides the node's identity

**Date:** 2026-12-30. **Status:** built and reviewed, patches in; RD1 and RD2 decided and built (DEC-683, DEC-684); RD3 and RD4 accepted; a further independent review of RD1 and RD2: RD5 built (DEC-685), RD6 accepted; all gates green on the final code; review page (`reviews/chore-dec-324-review.html`) accepted by the Project Lead, 2026-12-31, and the pull request asked for. Branch `chore-dec-324-storage-repair`, on top of DEC-321.

## What changed

The identity (key, node number, chain configuration) is stored in three copies.

- **A failed repair withholds nothing.** The rp2040 backend returns the valid copy, tries every bad copy, reads each repaired entry back, and keeps the last failure for the new `take_repair_failure()` of `StorageTrait`. The firmware reads it once after loading the identity and logs a warning.
- **The configuration block is no longer part of the check of a copy.** Only `load_control_data` decodes it. If it does not parse, that call answers `ControlPlaneIncompatible`; `load_private_key` still returns the key.
- A repair copies the valid entry as it is instead of decoding and encoding it again.
- **Genesis does not start** while a copy cannot be repaired (RD1, DEC-683): `StorageRepairFailed`, nothing written, `/G_` can be given again.
- **A copy without the configuration is stale** when another copy of the same identity has it: that one is read, the stale one is rewritten (RD2, DEC-684).
- **`/I_` reads the three copies back** (RD5, DEC-685): if one did not take the identity, all are erased again and the command fails.
- The memory backend follows the same rules for the choice; its writes and repairs cannot fail.

## Answers that change (DEC-680)

| Case | Before | Now | Named in DEC-324 |
|---|---|---|---|
| `load_control_data` or `load_private_key`, one good copy, the repair of another fails | `BackendIo` | the data or the key; the failure separately | yes |
| `set_chain_configuration` that is refused, and a repair fails | `BackendIo` | the refusal; the failure separately | no |
| Two bad copies, the repair of the first fails | the second is not tried | it is tried | no |
| A repair that the flash did not take, without a driver error | nothing said | the failure separately (214) | no (OP1) |
| `/G_` while a copy cannot be repaired | a driver error: `StorageNotInitialized`; no driver error, as on the board: genesis ran | `StorageRepairFailed`, nothing written | no (RD1, DEC-683) |
| The first valid copy misses the configuration, another of the same identity has it: `load_control_data` | no configuration | the configuration; the stale copy is rewritten | no (RD2, DEC-684) |
| The same: `set_chain_configuration` | written to every copy | `ChainConfigurationAlreadySet`; the stale copy is rewritten | no (RD2, DEC-684) |
| A later copy misses the configuration, the first has it | the later one stays as it is | it is rewritten | no (RD2, DEC-684) |
| `init`, a copy did not take the record, no driver error | success | `BackendIo` 214; the copies are erased again | no (RD5, DEC-685) |
| `init`, the write of a copy reports an error | the error; the copies written before it stay | the error; the copies are erased again | no (RD5, DEC-685) |
| Stored configuration does not parse: `load_private_key` | `ControlPlaneCorrupted` | the key | yes |
| The same: `load_control_data` | `ControlPlaneCorrupted` | `ControlPlaneIncompatible` | no |
| The same: `set_chain_configuration` | `ControlPlaneCorrupted` | rp2040 `ChainConfigurationAlreadySet`, memory `ControlPlaneIncompatible` | no |
| The first copy's configuration does not parse, another copy's does | the data, or `ChainConfigurationAlreadySet`, from the other copy; the first is overwritten | the first is taken as intact: the key, but `ControlPlaneIncompatible` from `load_control_data`; the good copy is not consulted (RD4) | no |

Unchanged: a read error on any copy ends the load. The flash driver reports one only for an address outside the flash.

The four cases of a configuration that does not parse cannot occur today: a first byte of 0 means "no configuration", and `BlockView::from_bytes` refuses a block of this size only for a first byte of 0. So no test covers them.

## Open points, accepted by the Project Lead (2026-12-30)

- **OP1: the board did not notice a failed repair.** The driver (`embassy-rp` 0.8, `flash.rs`) returns an error for a wrong address, alignment or core, never for a page that did not take the data. **Accepted (a):** after a repair the entry is read back and compared; a difference is `BackendIo` 214. Only the repair did this at first; since RD5 the write of the identity does it too, the write of the configuration does not.
- **OP2: a configuration that does not parse still stops the start.** The firmware needs the node number from `load_control_data` first, so it goes back to provisioning although the key could be read. **Accepted (a):** it stays, since the case cannot occur today.
- The other rows of the table are accepted too.

## Checks

- Storage tests, `schnorr`: rp2040 54 passed, memory 32 passed (doctests besides); clippy clean.
- **Deliberate faults, 25 of 25 found (15 in the rp2040 backend, 3 for RD1, 3 for RD2, 4 for RD5):** a failed repair ends the pass; the failure not kept; never taken; kept over a later good pass, over `init`, over a configuration write; no repair at a load; none at a refusal; write after a failed erase; no read-back; only the first piece read back; a difference ignored; the whole page compared; the second read of the source unchecked; the rest of the page not zeroed; genesis that ignores the failure; a borrowed storage that does not pass it on; a backend that does not answer it; the first valid copy read whatever it holds; a stale copy not rewritten; the identity not compared; `init` that does not read back, hides the failure, leaves the copies after it, or erases only some of them.
- **Gates** (log: `chore-dec-324.gates.log`): `check.sh` `fmt`, `other`, `miri`, `library`, and `crates`, `blockchain`, `device` in the three schemes, all exit 0. Blockchain 1 377 passed, 1 ignored, for each scheme, with logging off and on. Not run: `simulator` (it does not link these crates).
- **Emulated:** `schnorr`, 1 960 answers, 0 differ. The BLS schemes were not emulated.
- **Not run on a board.**

| Size (`reviews/chore-dec-324-after/`), against DEC-321 | Schnorr | bls-min-sig | bls-min-pk |
|---|---:|---:|---:|
| Flash with / without logging | +552 / +616 B | +576 / +600 B | +544 / +560 B |
| Static RAM | +8 B | +8 B | +8 B |
| Stack peak with / without logging | 0 / −516 B | 0 / 0 | 0 / 0 |
| Margin of the gate | 31 713 B | 8 766 B | 5 000 B (−8 each) |

**Old wording (DEC-624):** searched "ControlPlaneCorrupted", "best-effort", "replica repair", "parses successfully" and "same errors" in the sources, `docs/`, `moonblokz-info` and `epics.md`; corrected in the storage algorithm (D2, C1, D4), the storage PRD, README, `error.rs` and a test comment. `crates/moonblokz-storage/docs/` holds older copies of the planning documents and stays.

## Review Findings

Code review 2026-12-30/31: Blind Hunter (diff only), Edge Case Hunter (with the repository), Acceptance Auditor (with the decision and the documents). No layer failed. 18 findings, 13 after merging; none is a severe fault that can occur on today's board.

- [x] [Review][Decision] RD1: Genesis can stop halfway when one copy refuses its write. Before, the failing repair stopped genesis before it wrote anything; now blocks #0 and #1 are saved first and `set_chain_configuration` then fails. Needs a driver that reports a write error; the present one does not. **DECIDED** — Project Lead, 2026-12-31: genesis refuses when the probe could not repair a copy (DEC-683). With the read-back this also happens on today's board: a permanently worn control-plane page keeps the board from founding a chain.
- [x] [Review][Decision] RD2: Copies that are all valid but differ are never brought together (older than this chore). A power loss while the configuration is written, or a page that silently keeps its old content, leaves a copy without the configuration; if that copy is chosen later, the durable lock is gone without a message. Key and node number are not affected. **DECIDED** — Project Lead, 2026-12-31: corrected now (DEC-684).
- [x] [Review][Decision] RD3: A repair that fails after the start, in the blockchain's own reads, is not logged; the next start tries the repair again and tells it. Since RD1 this is only the restart's one read, right after the two of the firmware, which tell a page that stays bad. **ACCEPTED** — Project Lead, 2026-12-31.
- [x] [Review][Decision] RD4: The last row of the table did not say that the good copy is no longer consulted. Cannot occur today, and every write puts the same configuration into all copies. **ACCEPTED** — Project Lead, 2026-12-31.
- [x] [Review][Patch] P1: a kept failure outlived a later good repair, `init` or configuration write, so the firmware could warn about a good copy.
- [x] [Review][Patch] P2: the read-back compared the whole page; a fault behind the entry, which nobody reads, counted as a failure.
- [x] [Review][Patch] P3: the firmware did not tell the failure when the key could not be read; its text claimed the copy "cannot be repaired".
- [x] [Review][Patch] P4: condition 7 of the validity list (storage algorithm, D2) still asked for a configuration that parses.
- [x] [Review][Patch] P5: `take_repair_failure()` missing from the API lists; no changelog entry; no provenance entry in the storage PRD; two source comments too narrow.
- [x] [Review][Patch] P6: this record named neither the deliberate faults nor the old-wording search.

**Further review, 2026-12-31**, of the code of RD1 and RD2 by one independent reviewer, who also cut the power at every step on the simulated flash (3 780 cases: the key was always right, a stored configuration never lost). No fault that today's firmware can reach.

- [x] [Review][Decision] RD5: A page that silently keeps its content through `/I_`. With the same identity on copy 2 or 3, RD2 let the old configured copy overwrite the two fresh ones (new); on copy 1 the old key came back (older), although DEC-684 said it does not. **DECIDED** — Project Lead, 2026-12-31: `init` reads the copies back (DEC-685).
- [x] [Review][Decision] RD6: `set_chain_configuration` can erase the only good copy when the other two cannot be repaired and the power fails in that moment (older). **ACCEPTED** as a known residual — Project Lead, 2026-12-31; `deferred-work.md`, owner 14.3.
- [x] [Review][Patch] P7: three documents left out "of the same identity"; two source comments and a variable said "invalid" where stale copies are meant too.

Dismissed (3): no test for a configuration that does not parse (it cannot be made); the write of the configuration is not read back (accepted with OP1); a worn page is erased again at each start (so it was before).

Found by the gates: clippy refused `chunks_exact` with a constant size; gone with P2.
