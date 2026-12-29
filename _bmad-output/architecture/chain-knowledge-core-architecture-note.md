# Chain Knowledge Core Architecture Note

## Status
Draft for review

## Purpose

This note captures the current design direction for the **Chain Knowledge Core** inside `moonblokz-blockchain`.

It is intentionally written as a review-first architecture artifact under `_bmad-output/` rather than as a knowledge-base document. Its role is to consolidate the accepted ADR direction into one focused explanation of:

- what the Chain Knowledge Core is,
- what it owns,
- what it does not own,
- how it relates to authoritative and derived state,
- and which design questions still remain open.

---

## Why the Chain Knowledge Core Exists

The current blockchain architecture already distinguishes between:

- a **small authoritative truth base**, and
- several **derived operational views** maintained for runtime usefulness.

That split creates an immediate internal architecture need: one part of the blockchain module must own chain truth and orchestrate how all other blockchain-facing working state follows from it.

The Chain Knowledge Core exists to be that part.

Without it, MoonBlokz would risk drifting into several loosely coupled internal truth centers:
- block retention logic,
- branch handling,
- active-chain selection,
- mempool behavior,
- vote state,
- and derived economic state.

The accepted ADR direction rejects that shape. Instead, it treats the Chain Knowledge Core as the internal backbone that owns chain truth and drives correction of dependent subsystems.

---

## Position Inside the Blockchain Module

`moonblokz-blockchain` is already defined as a:

- stateful,
- single-threaded,
- synchronous,
- semantic event state machine.

Inside that module, the Chain Knowledge Core is the **primary orchestration source**.

It is not the whole module, but it is the part that:
- owns authoritative chain knowledge,
- decides which branch is active,
- and determines when dependent runtime state must be corrected.

Other internal parts, such as the mempool, vote engine, and derived economic cache, may maintain their own working state, but they do not outrank the Chain Knowledge Core.

---

## What the Chain Knowledge Core Owns

At current design level, the Chain Knowledge Core owns the following concerns.

### 1. Known-block world
This includes:
- known blocks,
- disconnected but persistable blocks,
- block-related metadata needed for later comparison,
- and the chain-facing meaning of retained block knowledge.

This is not merely a storage list. It is the blockchain-facing interpretation of what block knowledge currently exists.

### 2. Branch and connectivity knowledge
This includes:
- branch structure or equivalent chain-part knowledge,
- parent/child or equivalent connectivity understanding,
- unresolved ancestry tracking,
- and the retained relationship between known blocks.

This is the structural substrate from which active-chain decisions can be made.

### 3. Active-chain selection
The Chain Knowledge Core owns:
- which branch is currently treated as active,
- which common ancestor matters during branch change,
- and how selected chain truth is updated when the best branch changes.

### 4. Operating mode
The Chain Knowledge Core owns the current blockchain operating mode, including the lifecycle meaning of:
- collection,
- processing,
- ready / normal operation.

This matters because the same event may mean something different depending on lifecycle context.

### 5. Embedded chain-facing consequence logic
The Chain Knowledge Core also owns the chain-facing side of:
- recovery consequences,
- approval consequences,
- and `snake_chain` preservation consequences.

These do not need to be modeled as separate top-level truth centers. They are best understood as processes embedded in chain knowledge and active-chain maintenance.

---

## What the Chain Knowledge Core Does Not Own

The Chain Knowledge Core is central, but it is intentionally not everything.

It does **not** own:
- communication transport,
- fragment handling,
- serialization / deserialization adapters,
- storage mechanics,
- crypto backend implementation,
- mempool runtime policy as an independent concern,
- vote-target selection from radio-observed message counts,
- or the economic cache as a separate maintained view.

It also does not replace the broader blockchain module.

Instead, it provides the chain-truth backbone that the rest of the module must follow.

---

## Relationship to Authoritative and Derived State

The accepted state model is:

### Authoritative state
- known blocks
- mempool
- operation mode

### Derived operational state
- active chain
- balance / UTXO truth
- vote / next-creator state

This architecture note introduces one important nuance:

- the **Chain Knowledge Core** is the internal owner of the blockchain-side meaning of the authoritative chain-related state,
- while the **mempool** remains authoritative runtime state, but not part of the Chain Knowledge Core itself,
- and the **derived subsystems** remain dependent views or working state.

So the Chain Knowledge Core should be read as:
> the primary internal owner of authoritative chain truth,
> not as a synonym for every authoritative runtime structure in the module.

That distinction matters, because the mempool has its own operational identity even though chain truth ultimately governs it.

---

## Relationship to the Mempool

The mempool is:
- independent in runtime behavior,
- but chain-governed.

That means:
- it may accept transactions,
- retain them,
- and propose them for block construction,

but when chain truth changes, the Chain Knowledge Core decides the direction of correction.

Examples:
- transactions confirmed in the new active chain must leave the mempool,
- transactions that fall out of the old active chain may return if still eligible.

So the mempool is not a sub-view inside the core, but a separate internal registry whose correction is driven by the core.

---

## Relationship to the Vote Engine

The vote engine is also separate from the Chain Knowledge Core, but not independent of it.

There are two distinct layers:

### External vote-target selection
Outside the blockchain module, a score-calculation module determines which other node should receive the vote when a node accepts a new transaction.

That decision is based on local message visibility — effectively, which other node has sent the most messages to the current node and therefore matters most in its local network view.

### Blockchain-side vote accumulation
Inside the blockchain module, the vote engine handles:
- vote accumulation from accepted transactions and blocks,
- vote resets,
- creator-selection consequences,
- and reconciliation of vote state after chain change.

The Chain Knowledge Core governs the vote engine whenever active-chain truth changes.

---

## Relationship to the Derived Economic State Cache

The economic state cache maintains:
- current balances,
- current UTXO truth,
- and fast queryable economic state derived from active-chain truth.

It is an incrementally maintained cache, not a primary truth source.

The Chain Knowledge Core does not perform every economic calculation itself, but it determines:
- which chain the cache must follow,
- when the cache must be corrected,
- and when previous derived economic assumptions are no longer valid.

So the economic cache is best understood as a dependent subsystem that follows the core’s active-chain truth.

---

## Chain Switch as the Most Important Core Stress Case

Chain switch is the event that most clearly reveals why the Chain Knowledge Core must exist.

A branch change does not only mean:
- change the selected tip.

It also means:
- identify the common ancestor,
- determine what old active-chain assumptions are no longer valid,
- walk backward and then forward as needed,
- drive mempool correction,
- drive vote-state correction,
- and drive economic cache correction.

This is why chain switch must be treated as a **structured reconciliation workflow** and not as a minor local update.

The Chain Knowledge Core is the only reasonable place from which to orchestrate that correction consistently.

---

## Verification Horizon Pressure

The Chain Knowledge Core is also where verification-horizon pressure becomes most visible.

Because MoonBlokz uses bounded retention, the core cannot assume that unlimited historical context exists.

That means the Chain Knowledge Core must be designed with awareness of:
- how much past information remains available,
- how much branch comparison and correction can still be justified,
- and when retained information becomes too shallow for cheap or strong verification.

This note does **not** resolve the exact verification-horizon policy. It only states that the core must be designed in a way that can respect one.

---

## Core Invariants Suggested by the Current ADR Set

The accepted ADRs suggest several likely invariants for the Chain Knowledge Core.

### Invariant 1: One chain-truth source
There must not be multiple competing internal owners of active-chain truth.

### Invariant 2: Chain switch is core-governed
Any branch change that affects runtime meaning must be orchestrated from the core, not patched locally in each subsystem.

### Invariant 3: Derived state never outranks chain truth
Economic cache, vote state, and mempool state may be useful, but they do not override chain truth.

### Invariant 4: Embedded consequence logic stays embedded
Recovery, approval, and `snake_chain` consequences should not silently grow into separate truth centers unless the design later proves that unavoidable.

### Invariant 5: Representation must respect lifecycle
The core cannot assume that collection, processing, and ready operation all have identical representation needs.

These are architecture-level invariants, not final implementation rules.

---

## Main Open Questions

This note leaves several key questions intentionally unresolved.

### 1. Internal representation of branch knowledge
- Should the core use explicit branch points?
- Should it use chain-part structures?
- What is the minimal retained connectivity metadata?

### 2. Core metadata for persisted blocks
- What exact metadata must sit beside a persisted signature-valid block?
- Which helper indexes are rebuildable?
- Which must be maintained continuously?

### 3. Reconciliation depth and fallback
- When is incremental correction enough?
- When is broader rebuild required?
- What invariants prove that correction succeeded?

### 4. Lifecycle-specific structures
- Which structures are shared across collection, processing, and ready?
- Which only make sense in one mode?
- Is there one dominant representation model or several?

### 5. Verification horizon integration
- How much retained information must the core demand?
- Which core operations depend on that depth most critically?

---

## Recommended Next Artifact After Review

If this note is accepted directionally, the most useful next follow-up would be:

1. **Chain Knowledge Core internal representation note**
   - focused specifically on known blocks, connectivity, branch knowledge, and active-chain bookkeeping

After that:
2. **Chain-switch reconciliation note**
3. **Verification horizon note**

---

## Short Summary

The Chain Knowledge Core is the internal backbone of `moonblokz-blockchain`.

It owns authoritative chain truth, active-chain selection, lifecycle meaning, and embedded chain-facing consequence logic. It does not replace the mempool, vote engine, or economic cache, but it governs their correction whenever chain truth changes.

Its main architectural purpose is to ensure that MoonBlokz has one internal owner of chain truth even under staged validation, bounded retention, and rare but legitimate branch change.
