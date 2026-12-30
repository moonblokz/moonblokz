# ADR-004: Durable Blockchain Storage Persistence Threshold

### Status
Accepted

### Context
MoonBlokz uses staged validation. A block may be worth retaining long before all state-dependent checks, and even before its signature can be verified, because the public-key material needed for signature verification may belong to a node that becomes known only once more chain context has been reconstructed. At the same time, durable storage must reject content that is already provably unusable so that persistent capacity is not wasted on garbage.

The blockchain truth model distinguishes between authoritative durable state and derived helper state. Durable storage therefore needs a persistence threshold that is **permissive during collection and processing** but **tightens once ready-state evidence becomes available**.

### Decision
Persistent blockchain storage holds every received block **unless the module has exact evidence that the block cannot be accepted**. At the current design level, the only forms of such exact evidence are:

1. **Parsing failure** — the received byte stream does not conform to the structural rules of any known block payload type.
2. **Contextually provable signature invalidity in ready state** — the module is in ready state, the relevant `snake_chain` history for the claimed creator is known, and the block's signature verifies as invalid against that known key material.

When neither form of evidence is available, the block is stored. In particular, blocks whose parents are missing, whose signature cannot yet be verified because the creator's key is not yet known, or whose semantic validity depends on still-unavailable chain context, are all retained.

Parent/child indexes, branch-navigation aids, and similar helper structures may exist, but they are treated as derived implementation support rather than primary durable truth.

### Consequences
#### Positive
- Aligns with staged validation: storage does not wait for information the module may not have yet.
- Supports missing-parent, missing-creator-key, and partial-ancestry conditions without discarding potentially useful blocks.
- Keeps durable truth narrow by expelling only content that is already provably wrong.
- Avoids treating helper indexes as canonical blockchain state.
- Gives the collection phase a larger working set so dominant-chain acquisition can converge faster.

#### Trade-offs
- Storage may briefly contain blocks whose signatures later turn out to be invalid, requiring deferred rejection once ready-state evidence becomes available.
- Requires explicit handling for the transition from "stored but unverified" to "stored and signature-valid" to "active-chain selected".
- Puts stronger weight on the block-status progression model (see Algorithm 21 in the algorithm document) because the persisted set is wider than the verified set.
- Raises the importance of defining minimum persisted metadata, including which verification stages the block has already passed.

### Follow-up implications
This decision implies that later design work must define:
- the minimum metadata stored alongside persisted blocks, including verification-stage markers,
- the rebuild expectations for derived helper indexes,
- the deferred-rejection path that removes stored blocks once ready-state evidence proves signature invalidity,
- the processing-phase deletion path that removes stored blocks proven invalid by full active-chain re-execution during the collecting → processing transition (signature invalidity against a now-known creator key, duplicate-transaction detection, negative-balance outcome, vote- or creator-rule violation, chain-config non-compliance, or `snake_chain` preservation failure), as a second deferred-rejection mechanism complementary to the ready-state signature path,
- and the state progression from persistable to fully semantically validated to active-chain selected.

The intake-time persistence threshold (the two exact-evidence forms above) and the post-storage deletion paths (ready-state signature evidence and processing-phase re-execution evidence) are distinct lifecycle events. The intake threshold remains permissive; the deletion paths apply only after the corresponding evidence has become available.
