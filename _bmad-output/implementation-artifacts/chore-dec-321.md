# Chore DEC-321: a tag before the signed chain configuration

**Date:** 2026-12-30. **Status:** built and reviewed, all gates green; review page (`reviews/chore-dec-321-review.html`) read and its three open points accepted by the Project Lead, 2026-12-30: the block version stays 1; content too long is a malformed payload; the check copies the content. Branch `chore-dec-321-content-signature-tag`, on top of the Epic 11 retrospective and Story 11.8.

## What changed

Node #0 signs `"MBCFG"` followed by the configuration content, no longer the content alone. The payload in the block stays as it was; only the signature differs.

- `sign_chain_config_payload` (`moonblokz-chain-types`) is the one place that makes the signature. Genesis, the payload builder and through it `config-encoder` use it. The payload is built in the same buffer behind the tag, so genesis needs no second copy.
- `tier1_chain_config_block` (`moonblokz-blockchain`) is the one check. It copies tag and content into a buffer of about 2 KB in a frame of its own.
- The tests found no other place that signs or checks the content.

## Answers that change (DEC-680)

| Case | Before | Now |
|---|---|---|
| A configuration block whose signature is node #0's over a block preimage that parses as content (sequence 86·2¹⁶ + 2⁸ and similar) | accepted by the content check | refused, `chain-config-content-signature-invalid` |
| A configuration block of a chain founded before this change | accepted | refused, the same reason |
| Restart of a node that stores such a configuration under its durable lock (it was Ready once) | resumes | refused, `ChainConfigUnusable`; erase the flash and found or join again |
| Restart of a node that was still collecting and has such a configuration only in a block slot | resumes collecting with the configuration | resumes collecting without one; no refusal and no log record says why (RD1) |
| The configuration signature in block #1, and so the hashes of block #1 and all later blocks | | other bytes |

DEC-321 names the first case and "a wire change". The refusal of older chains was reported to the Project Lead with the build; the last restart case was found by the review. No production chain exists. A board that holds a test chain has to be erased.

## Checks

On the final code, after the review. Log: `chore-dec-321.gates.log`.

- **Gates:** `check.sh` `fmt`, `other`, `miri`, and `crates`, `blockchain`, `device` in the three schemes, all exit 0. Blockchain 1 376 passed, 1 ignored, for each scheme, with logging off and on. Not run: `simulator` (it does not link these crates).
- **Emulated:** `schnorr`, 1 960 answers, 0 differ. The BLS schemes were not emulated.
- **Not run on a board.**
- **`DIGEST` (DEC-658)** changed in the three schemes: the sessions store configuration blocks, whose signature is another one. No other test needed new values.
- **Deliberate faults, 7 of 7 found:** another tag; the tag not written; the check without the tag; the check accepting both forms; signing without the tag; the tag left in the payload; a restart that takes the old form.

| Size (`reviews/chore-dec-321-after/`) | Schnorr | bls-min-sig | bls-min-pk |
|---|---:|---:|---:|
| Flash with / without logging | +88 / +80 B | +80 / +80 B | +80 / +80 B |
| Static RAM | 0 | 0 | 0 |
| Stack peak | 0 | 0 | −8 B |
| Margin of the gate | 31 721 B | 8 774 B | 5 008 B (+10) |

Four entry points need more stack because of the copy in the check: `receive_support`, `receive_transaction` and `submit_local_transaction` 1.4 to 1.9 KB, `receive_replenishment_request` up to 640 B. All stay below the deepest one.

**Old wording (DEC-624):** searched "content region", "canonical bytes", "entry count", "content signature", "content-signature", "DEC-321", "AR-028" and "domain tag" in the sources, `docs/`, `moonblokz-info` and `epics.md`; corrected where the signed bytes are described.

## Review Findings

Code review 2026-12-30: Blind Hunter (diff only), Edge Case Hunter (with the repository), Acceptance Auditor (with the decision and the documents). No layer failed. 15 findings, 12 after merging; no fault in signing or checking was found.

- [x] [Review][Decision] RD1: A node that was still collecting when it stopped, and holds a configuration signed without the tag in a block slot, resumes without a configuration and says nothing. Only test boards from before this change can hold such a block. Its other blocks belong to the old chain too, so it has to be erased. (a) accept, erase the test boards; (b) write a log record when a stored configuration fails its signature check at the restart. **RATIFIED (a)** — Project Lead, 2026-12-30: accepted, the test boards are erased.
- [x] [Review][Patch] P1: the table of changed answers had one restart case instead of two; the changelog said "refused" too broadly. A test holds both cases now (`a_configuration_signed_without_the_tag_is_not_taken_at_a_restart`).
- [x] [Review][Patch] P2: the signing function held a second payload-sized buffer above the one of genesis. The attribute the review proposed made it worse (a frame of its own: `bls-min-pk` peak +1 800 B, margin 2 748 B); signing in the buffer of the payload removes the copy instead.
- [x] [Review][Patch] P3: the reason for the tag named block preimages only; it now names every message a node signs.
- [x] [Review][Patch] P4: `CONTENT_SIGNATURE_TAG` was public without a user outside its file; private now.
- [x] [Review][Patch] P5: old wording: the algorithm (block #1), the crypto algorithm and its comment in the Schnorr signer, the block structure document, four comments in the configuration and the blockchain.
- [x] [Review][Patch] P6: `epics.md` was left out of the search: the acceptance criterion of Story 5.9 and two lists that call the tag open.
- [x] [Review][Patch] P7: the size tables of the knowledge base kept the values from before the tag.
- [x] [Review][Patch] P8: no log of the gates: `chore-dec-321.gates.log`.

Dismissed (3): the text of DEC-321 speaks of a chore to come (a dated decision; its status says built); no test covered a store with an old block (taken into P1); the tests do not compile for the 65536 B tier (known, O-038).

**Closed 2027-01-01:** the only test board is erased (its whole 2 MB flash overwritten with 0xFF; not read back).
