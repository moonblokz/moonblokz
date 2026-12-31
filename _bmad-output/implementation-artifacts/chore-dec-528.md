# Chore DEC-528: approval evidence with many creators

**Date:** 2026-12-31. **Status:** built and reviewed, patches in, gates green; waiting for the Project Lead to read the review page (`reviews/chore-dec-528-review.html`). Branch `chore-dec-528-late-list-and-evidence-tests`, on top of DEC-324.

Tests only: no production code changed, so no answer of the node changes (DEC-680) and the firmware is the same.

## What was missing

An approval evidence block marks its signers in a bitmap and lists the nodes that were skipped. The test chains had 16 nodes at most and subgroups of up to six members, so nothing tested:

- a signer at rank 8 or above, which stands in a later byte of the bitmap;
- a list cut by the configured `block_size_limit`. The one test of a cut list used an artificial cap in the builder; the validator had none (N17).

## The new chain

`api/tests/large_roster.rs`: 43 registered nodes besides node #0, a window of 64 blocks, `required_support` 10 and a `block_size_limit` as small as genesis block #0 allows. The subgroup has 19 members (asserted, so there are at least 19 creators beside the two that cannot support). Node #43, registered last and without a vote, creates the deviation, so all 43 others rank above it, more than the list has room for in each of the three schemes.

**Differs from DEC-528's text:** it asks for at least 11 creators. The smallest limit that genesis block #0 fits still leaves room for up to 36 list entries with the BLS schemes, so the chain needs at least 38 nodes; it has 44. For that the test type `ChainCap` got the node cap as a parameter (16 everywhere else).

| Test | What it shows | A fault it finds |
|---|---|---|
| `an_evidence_with_high_ranks_and_a_cut_late_list_is_built_and_accepted` | the bitmap over three bytes; the list is the prefix in creator order that fits, and one entry more would not; another node accepts the block | every rank in the first byte |
| `a_subgroup_of_eight_fills_one_byte` | a bitmap of exactly one full byte | one bitmap byte too many at `m = 8` |
| `a_high_rank_named_wrongly_is_refused` | a bit moved to another rank, between or inside the bytes: refused | ranks above 7 mixed up |
| `a_wrong_vote_anywhere_in_the_late_list_is_refused` | every listed vote is checked | only the first late vote checked |
| `a_late_list_other_than_the_prefix_that_fits_is_refused` | one entry fewer, one more, or a node left out at the right length: refused; one more also where no vote is known | a left-out node accepted |
| `a_joining_node_judges_the_cut_list_before_its_lock` | the room comes from the configuration in force, also before the durable lock | room from the limit enforced after the lock |
| `tier1_refuses_a_signer_bit_beyond_m` (one case added) | the same rule in the last byte of a longer bitmap | the rule only in a one-byte bitmap |

The case where no vote is known uses a synthetic projection: a real one judges only above its anchor's window, which this chain does not reach.

## Checks

- **Deliberate faults, 21 of 21 found** by the new tests; the earlier tests find only 3 of them (a higher node never displaces a listed one; a shorter list accepted; the room one entry too large). Run with Schnorr, each against the whole suite of the crate. Log: `chore-dec-528.gates.log`.
- **Gates:** `check.sh` `fmt`, `other`, `miri` and `blockchain` in the three schemes, all exit 0. Blockchain 1 383 passed, 1 ignored, for each scheme, with logging off and on. Not run, because only tests changed: `crates`, `device`, `library`, `simulator`, the emulation, the footprint and a board.

**Old wording (DEC-624):** searched "DEC-528", "N17", "ranks ≥ 8" and "equivalent in" in the blockchain's sources, `moonblokz-info` and `epics.md`; the comment of `a_vote_trusted_late_list_past_its_room_is_refused` no longer calls the room rule untestable.

## Review Findings

Code review 2026-12-31: Blind Hunter (diff only), Edge Case Hunter (ran 1 380 tests against faults of its own), Acceptance Auditor (with the decisions and the documents). No layer failed. 15 findings, 13 after merging; no fault in production code, no decision needed.

- [x] [Review][Patch] P1: the check of the listed votes was tested only for the first entry.
- [x] [Review][Patch] P2: no unset rank in the second byte, so ranks 8 to 10 could be mixed up unnoticed, and no bit was moved into that byte.
- [x] [Review][Patch] P3: the N17 of Story 6.7 (the limit enforced only after the lock) was not found; only the build maximum was.
- [x] [Review][Patch] P4: Tier 1's rule on ranks beyond `m` had no case with a longer bitmap.
- [x] [Review][Patch] P5: no subgroup of exactly 8.
- [x] [Review][Patch] P6: no third bitmap byte.
- [x] [Review][Patch] P7: a comment said that a shorter list is refused also where no vote is known; it passes there.
- [x] [Review][Patch] P8: a comment said that all other nodes hold no vote; some hold a little from their liveness credits.
- [x] [Review][Patch] P9: an unexplained number in the synthetic projection.
- [x] [Review][Patch] P10: the fixture relied silently on a slot for its block with two votes; asserted now.
- [x] [Review][Patch] P11: this record named a wrong size of the earlier subgroups and a wrong count of creators.
- [x] [Review][Patch] P12: it gave an inexact reason for more than 40 nodes.
- [x] [Review][Patch] P13: the faults were not tied to the tests, and the scheme of their run was not named.
