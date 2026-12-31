# Chore DEC-528: approval evidence with many creators

**Date:** 2026-12-31. **Status:** built, gates running, review pending. Branch `chore-dec-528-late-list-and-evidence-tests`, on top of DEC-324.

Tests only: no production code changed, so no answer of the node changes (DEC-680) and the firmware is the same.

## What was missing

An approval evidence block marks its signers in a bitmap and lists the nodes that were skipped. The test chains had 16 nodes at most and subgroups of up to four members, so nothing tested:

- a signer at rank 8 or above, which stands in the second byte of the bitmap;
- a list cut by the configured `block_size_limit`. The one test of a cut list used an artificial cap in the builder; the validator had none (N17).

## The new chain

`api/tests/large_roster.rs`: 43 registered nodes besides node #0, more than 11 creators (asserted), a window of 64 blocks, `required_support` 6 and a `block_size_limit` as small as genesis block #0 allows. The subgroup has 11 members (ranks 0 to 10). Node #43, registered last and without a vote, creates the deviation, so all 43 others rank above it, more than the list has room for in each of the three schemes.

**Differs from DEC-528's text:** it asks for at least 11 creators. With the BLS schemes the smallest legal limit still holds a long list, so the chain needs over 40 nodes. For that the test type `ChainCap` got the node cap as a parameter (16 everywhere else).

| Test | What it shows |
|---|---|
| `an_evidence_with_high_ranks_and_a_cut_late_list_is_built_and_accepted` | the bitmap over two bytes; the list is the prefix in creator order that fits, and one entry more would not; another node accepts the block |
| `a_high_rank_named_wrongly_is_refused` | a bit moved between the two bytes, or inside the first, names another signer: refused |
| `a_late_list_other_than_the_prefix_that_fits_is_refused` | one entry fewer, one more, or a node left out at the right length: refused; one more also where no vote is known |

The case where no vote is known uses a synthetic projection: a real one judges only above its anchor's window, which this chain does not reach.

## Checks

- **Deliberate faults, 12 of 12 found** by the new tests. The earlier tests found only 3 of them. Not found before: every rank in the first byte, or the wrong bit of the second (builder); the second byte read as the first, or one rank off (validator); the room taken from the build maximum (builder, and N17 in the validator); no room rule while votes are unknown; the whole list asked for; a list that leaves a node out.
- **Gates:** running.

**Old wording (DEC-624):** searched "DEC-528", "N17", "ranks ≥ 8" and "equivalent in" in the blockchain's sources, `moonblokz-info` and `epics.md`; the comment of `a_vote_trusted_late_list_past_its_room_is_refused` no longer calls the room rule untestable.
