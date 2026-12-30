# Chore DEC-324: a failed repair no longer hides the node's identity

**Date:** 2026-12-30. **Status:** built, the open points accepted; review running. Branch `chore-dec-324-storage-repair`, on top of DEC-321.

## What changed

The identity (key, node number, chain configuration) is stored in three copies.

- **A failed repair withholds nothing.** The rp2040 backend returns the valid copy, tries every bad copy, reads each repaired page back, and keeps the last failure for the new `take_repair_failure()`. The firmware reads it once after loading the identity and logs a warning.
- **The configuration block is no longer part of the check of a copy.** Only `load_control_data` decodes it. If it does not parse, that call answers `ControlPlaneIncompatible`; `load_private_key` still returns the key.
- A repair copies the valid entry as it is instead of decoding and encoding it again.
- The memory backend follows the same rules; its repair cannot fail.

## Answers that change (DEC-680)

| Case | Before | Now | Named in DEC-324 |
|---|---|---|---|
| `load_control_data` or `load_private_key`, one good copy, the repair of another fails | `BackendIo` | the data or the key; the failure separately | yes |
| `set_chain_configuration` that is refused, and a repair fails | `BackendIo` | the refusal; the failure separately | no |
| Two bad copies, the repair of the first fails | the second is not tried | it is tried | no |
| A repair that the flash did not take, without a driver error | nothing said | the failure separately (214) | no (OP1) |
| Stored configuration does not parse: `load_private_key` | `ControlPlaneCorrupted` | the key | yes |
| The same: `load_control_data` | `ControlPlaneCorrupted` | `ControlPlaneIncompatible` | no |
| The same: `set_chain_configuration` | `ControlPlaneCorrupted` | rp2040 `ChainConfigurationAlreadySet`, memory `ControlPlaneIncompatible` | no |
| The first copy's configuration does not parse, another copy's does | the first is overwritten from the other | the first is taken as intact | no |

Unchanged: a read error on any copy ends the load. The flash driver reports one only for an address outside the flash.

The four cases of a configuration that does not parse cannot occur today: a first byte of 0 means "no configuration", and `BlockView::from_bytes` refuses a block of this size only for a first byte of 0. So no test covers them.

## Open points, accepted by the Project Lead (2026-12-30)

- **OP1: the board did not notice a failed repair.** The driver (`embassy-rp` 0.8, `flash.rs`) returns an error for a wrong address, alignment or core, never for a page that did not take the data. **Accepted (a):** after a repair the page is read back and compared; a difference is `BackendIo` 214. Only the repair does this, not the first write of the identity or of the configuration.
- **OP2: a configuration that does not parse still stops the start.** The firmware needs the node number from `load_control_data` first, so it goes back to provisioning although the key could be read. **Accepted (a):** it stays, since the case cannot occur today.
- The other rows of the table are accepted too.

## Checks

- Storage tests, `schnorr`: rp2040 49 passed, memory 31 passed (doctests besides).
- **Deliberate faults in the rp2040 backend, 11 of 11 found.**
- Full gates, emulation and sizes: running, not yet recorded here.
- Not run on a board.
