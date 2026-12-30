# Chore DEC-321: a tag before the signed chain configuration

**Date:** 2026-12-30. **Status:** built, all gates green; no independent review yet. Branch `chore-dec-321-content-signature-tag`, on top of the Epic 11 retrospective and Story 11.8.

## What changed

Node #0 signs `"MBCFG"` followed by the configuration content, no longer the content alone. The payload in the block stays as it was; only the signature differs.

- `sign_chain_config_content` (`moonblokz-chain-types`) is the one place that makes the signature. Genesis, the payload builder and through it `config-encoder` use it.
- `tier1_chain_config_block` (`moonblokz-blockchain`) is the one check. It copies tag and content into a buffer of about 2 KB in a frame of its own.
- The tests found no other place that signs or checks the content.

## Answers that change (DEC-680)

| Case | Before | Now |
|---|---|---|
| A configuration block whose signature is node #0's over a block preimage that parses as content (sequence 86·2¹⁶ + 2⁸ and similar) | accepted by the content check | refused, `chain-config-content-signature-invalid` |
| A configuration block of a chain founded before this change | accepted | refused, the same reason |
| Restart of a node that stores such a configuration | resumes | refused; erase the flash and found or join again |
| The configuration signature in block #1, and so the hashes of block #1 and all later blocks | | other bytes |

DEC-321 names the first case and "a wire change"; the others follow from that. No production chain exists. A board that holds a test chain has to be erased.

## Checks

- **Gates:** `check.sh` `fmt`, `other`, `miri`, and `crates`, `blockchain`, `device` in the three schemes, all exit 0. Blockchain 1 375 passed, 1 ignored, for each scheme, with logging off and on. Not run: `simulator` (it does not link these crates) and `library` (sees committed files only).
- **Emulated:** `schnorr`, 1 960 answers, 0 differ. The BLS schemes were not emulated.
- **Not run on a board.**
- **`DIGEST` (DEC-658)** changed in the three schemes: the sessions store configuration blocks, whose signature is another one. No other test needed new values.
- **Deliberate faults, all found:** another tag; the tag not written; the check without the tag; the check accepting both forms (found only by `a_block_signature_of_node_zero_is_no_content_signature`); genesis signing without the tag.

| Size | Schnorr | bls-min-sig | bls-min-pk |
|---|---:|---:|---:|
| Flash with / without logging | +144 / +144 B | +144 / +144 B | +136 / +144 B |
| Static RAM | 0 | 0 | 0 |
| Stack peak | 0 | 0 | +88 B |
| Margin of the gate | 31 721 B | 8 774 B | 4 888 B (−110) |

**Old wording (DEC-624):** searched "content region", "content signature", "content-signature", "DEC-321", "AR-028" and "domain tag" in the sources, `docs/` and `moonblokz-info`; corrected where the signed bytes are described.
