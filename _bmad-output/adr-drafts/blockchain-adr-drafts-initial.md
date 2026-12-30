# Initial ADR Drafts for `moonblokz-blockchain`

These drafts are based on the BMAD brainstorming session output and are intended as starting points for formal ADR documents.

---

## ADR-001: `moonblokz-blockchain` Is a Semantic Event State Machine

### Status
Draft

### Context
The blockchain module is the central stateful core of MoonBlokz, but it must operate under unreliable radio communication, bounded storage, staged validation, and strict resource constraints. A key architectural question is whether the module should be modeled around transport-facing message handling or around higher-level semantic blockchain events.

The brainstorming session established that the module should not directly own communication transport, fragment handling, serialization adapters, or other boundary mechanics. Instead, it should react to blockchain-relevant semantic inputs from network, local, and timer directions.

### Decision
`moonblokz-blockchain` is modeled as a **stateful semantic event state machine**.

It:
- consumes blockchain-relevant semantic events,
- maintains blockchain-relevant internal state,
- produces semantic decisions or responses,
- and serves read-only local queries.

It is not defined as a transport-aware byte-processing component.

### Consequences
Positive:
- keeps the blockchain module focused on domain logic rather than adapters,
- cleanly separates protocol meaning from transport representation,
- improves testability and determinism,
- matches the staged-validation and partial-knowledge model well.

Trade-offs:
- requires explicit adapter layers around the module,
- requires a clear semantic event vocabulary,
- may force additional boundary design work between radio, storage, and blockchain layers.

Open follow-up:
- define the minimal semantic event families supported by the module.

---

## ADR-002: Responsibility Boundary of `moonblokz-blockchain`

### Status
Draft

### Context
The blockchain module touches many adjacent concerns: communication, crypto, storage, radio-observation-based creator scoring, local query serving, and chain-state management. Without a clear boundary, implementation risks pulling transport and infrastructure concerns into the blockchain core.

The brainstorming session established that a narrow, domain-centered boundary is required.

### Decision
The blockchain module owns:
- blockchain decisions,
- staged validation logic,
- known-block and branch knowledge,
- active-chain selection,
- runtime mempool handling,
- vote / next-creator state,
- and local blockchain-facing query answers.

The blockchain module does **not** own:
- communication transport,
- fragment handling,
- serialization / deserialization adapters,
- storage implementation mechanics,
- crypto backend implementation,
- or radio-derived score computation used as creator-selection input.

### Consequences
Positive:
- preserves a clean domain boundary,
- prevents transport and persistence details from contaminating blockchain logic,
- makes the module easier to reason about and evolve,
- aligns with the broader MoonBlokz subsystem separation.

Trade-offs:
- pushes complexity into boundary adapters and contracts,
- requires explicit interfaces for score input, block persistence, and local queries,
- may initially feel less convenient than a monolithic blockchain engine.

Open follow-up:
- define the exact contracts between blockchain and its surrounding adapters.

---

## ADR-003: Authoritative vs Derived State in `moonblokz-blockchain`

### Status
Draft

### Context
The blockchain module needs to maintain many kinds of useful state: known blocks, mempool contents, active chain, balances, UTXOs, vote state, and operating mode. Under bounded resources and staged validation, not all of these should be treated as equally authoritative durable truth.

The brainstorming session converged on a deliberately small authoritative core.

### Decision
The module distinguishes between **authoritative state** and **derived operational state**.

Authoritative state:
- known blocks,
- mempool,
- operation mode.

Derived operational state:
- active chain,
- balance / UTXO truth,
- vote / next-creator state.

Derived state may be incrementally maintained for performance, but it is not the primary durable truth source.

### Consequences
Positive:
- keeps the durable truth model compact,
- makes recovery and restart behavior clearer,
- aligns with staged validation,
- supports explicit recomputation or reconciliation after chain switch.

Trade-offs:
- requires clear rules for when and how derived views are corrected,
- may increase complexity around cache invalidation and reconciliation,
- requires good invariants for verifying derived-state correctness.

Open follow-up:
- define the reconcile workflow for derived state during active-chain changes.

---

## ADR-004: Durable Blockchain Storage Persistence Threshold

### Status
Draft

### Context
MoonBlokz uses staged validation. A block may be worth retaining long before all state-dependent checks, and even before its signature can be verified, because the public-key material needed for signature verification may belong to a node that becomes known only once more chain context has been reconstructed. At the same time, durable storage must reject content that is already provably unusable so that persistent capacity is not wasted on garbage.

### Decision
Persistent blockchain storage holds every received block **unless the module has exact evidence that the block cannot be accepted**. At the current design level, the only forms of such exact evidence are:

1. **Parsing failure** — the received byte stream does not conform to the structural rules of any known block payload type.
2. **Contextually provable signature invalidity in ready state** — the module is in ready state, the relevant `snake_chain` history for the claimed creator is known, and the block's signature verifies as invalid against that known key material.

When neither form of evidence is available, the block is stored. In particular, blocks whose parents are missing, whose signature cannot yet be verified because the creator's key is not yet known, or whose semantic validity depends on still-unavailable chain context, are all retained.

Parent/child indexes, branch-navigation aids, and similar helper structures may exist, but they are treated as derived implementation support rather than primary durable truth.

### Consequences
Positive:
- aligns with staged validation: storage does not wait for information the module may not have yet,
- supports missing-parent, missing-creator-key, and partial-ancestry conditions without discarding potentially useful blocks,
- keeps durable truth narrow by expelling only content that is already provably wrong,
- avoids treating helper indexes as canonical blockchain state,
- gives the collection phase a larger working set so dominant-chain acquisition can converge faster.

Trade-offs:
- storage may briefly contain blocks whose signatures later turn out to be invalid, requiring deferred rejection once ready-state evidence becomes available,
- requires explicit handling for the transition from "stored but unverified" to "stored and signature-valid" to "active-chain selected",
- puts stronger weight on the block-status progression model because the persisted set is wider than the verified set.

Open follow-up:
- define the minimum metadata stored alongside persisted blocks, including verification-stage markers,
- define the deferred-rejection path that removes stored blocks once ready-state evidence proves signature invalidity,
- define the processing-phase deletion path that removes stored blocks proven invalid by full active-chain re-execution during the collecting → processing transition.

---

## ADR-005: Chain Knowledge Core Is the Primary Orchestration Source

### Status
Draft

### Context
The blockchain module contains multiple internal concerns: known blocks, branch handling, active-chain selection, recovery, approval, `snake_chain` preservation, mempool behavior, vote state, and derived economic state. The architecture needs a clear internal organizing principle so these do not become loosely coupled competing centers of truth.

The brainstorming session converged on one dominant pattern: one core truth source orchestrating several derived or working subsystems.

### Decision
The module is internally organized around a **Chain Knowledge Core** as the primary orchestration source.

The Chain Knowledge Core owns:
- known blocks,
- branch and connectivity knowledge,
- active-chain selection,
- operation mode,
- and embedded recovery / approval / `snake_chain` consequences.

Derived or working subsystems such as:
- the economic state cache,
- the mempool registry,
- and the vote engine

may maintain their own internal state, but the Chain Knowledge Core remains the source that drives correction and reconciliation when active-chain truth changes.

### Consequences
Positive:
- gives the module a clear internal backbone,
- avoids multiple competing truth sources,
- makes chain-switch handling conceptually cleaner,
- supports a consistent reconciliation model for derived subsystems.

Trade-offs:
- makes the Chain Knowledge Core architecturally critical and therefore design-sensitive,
- may centralize too much logic if internal boundaries are not kept disciplined,
- requires carefully designed update and reconcile flows.

Open follow-up:
- define the internal representation and invariants of the Chain Knowledge Core.

---

## ADR-006: `moonblokz-blockchain` Uses a Single-Threaded Synchronous Core

### Status
Draft

### Context
The blockchain module maintains authoritative and derived state under staged validation, bounded resources, and occasional active-chain changes. Hidden concurrency inside the blockchain core would increase the risk of race conditions, inconsistent derived-state updates, and hard-to-reproduce correctness bugs.

The brainstorming session explicitly converged on a model where the blockchain core itself remains single-threaded and synchronous, even if the surrounding system is asynchronous.

### Decision
`moonblokz-blockchain` is implemented as a **single-threaded, synchronous, deterministic core**.

Asynchronous orchestration, parallelism, and multicore concerns may exist around the module, but they remain outside the blockchain core boundary.

### Consequences
Positive:
- simplifies reasoning about correctness,
- aligns well with the semantic event state machine model,
- reduces race-condition risk,
- makes staged validation and chain-switch reconciliation easier to reason about.

Trade-offs:
- may reduce raw throughput headroom,
- requires external orchestration layers to serialize work before invoking the module,
- may create pressure to keep the core efficient and bounded under worst-case event bursts.

Open follow-up:
- define acceptable per-event processing cost so the single-threaded model remains practical.

---

## ADR-007: Vote Engine Consumes Radio-Derived Score Input

### Status
Draft

### Context
MoonBlokz creator selection depends on vote-relevant signal originating from radio-observed behavior. A key architecture question is whether the blockchain module should compute that score directly from low-level radio observations or consume it as higher-level input from another module.

The approved design direction is that the score computation is outside the blockchain module.

### Decision
The blockchain module does **not** compute vote-eligibility score directly from raw radio-layer observation.

Instead, a separate module computes radio-derived score input and the blockchain vote engine consumes that input as part of creator-selection logic.

### Consequences
Positive:
- preserves the blockchain/radio boundary,
- keeps radio observation complexity outside blockchain logic,
- reduces coupling between creator selection and radio internals,
- makes vote logic easier to test using semantic inputs.

Trade-offs:
- requires an explicit score-input contract,
- requires confidence that the external scoring layer is deterministic enough for blockchain use,
- adds one more boundary where integration errors are possible.

Open follow-up:
- define the exact semantic shape and update cadence of radio-derived score input.

---

## ADR-008: Local Query Surface Is Active-Chain-Centered

### Status
Draft

### Context
The blockchain module needs a local-facing query surface that higher-level payment or application logic can use. Internally, MoonBlokz may retain branches, staged validation state, and other non-final blockchain knowledge. Exposing all of that by default would make the local interface complex and harder to use as a product-facing truth surface.

The brainstorming session converged on a deliberately active-chain-centered local query model.

### Decision
The local query surface of `moonblokz-blockchain` is **active-chain-centered** by default.

This means:
- block queries resolve only against the active chain,
- transaction status distinguishes at least between unknown, in mempool, and in active chain,
- transaction answers in active chain also expose sequence depth,
- balance queries support a simple current answer and may optionally expose active-chain depth/context.

The default local surface is not a full branch-observability API.

### Consequences
Positive:
- keeps the local interface simple and payment-facing,
- provides useful operational truth without leaking all internal branch complexity,
- aligns with the product boundary discussed in the brainstorming.

Trade-offs:
- may require separate diagnostics or debugging interfaces later,
- hides some internal ambiguity by default,
- requires careful definition of depth and confidence semantics.

Open follow-up:
- define the exact query payloads and meanings of active-chain depth values.

---

## ADR-009: Mempool Is Independent but Chain-Governed

### Status
Draft

### Context
The mempool must accept pending transactions and supply candidates for block creation, but it cannot become an independent source of blockchain truth. Active-chain changes may invalidate, confirm, or reactivate transactions depending on which branch is selected.

The brainstorming session converged on a model where the mempool is an independent registry, but one whose reconciliation is driven by chain truth.

### Decision
The mempool is modeled as an **independent registry** with its own runtime behavior, but it remains **chain-governed**.

Normal responsibilities:
- accept pending transactions,
- retain them while relevant,
- propose block candidates.

When active-chain truth changes, the Chain Knowledge Core drives mempool correction by:
- removing transactions now confirmed in the new active chain,
- and reintroducing transactions that fell out of the previously active chain when they remain eligible.

### Consequences
Positive:
- keeps mempool logic practical and modular,
- preserves blockchain truth as the controlling source,
- makes chain-switch consequences explicit.

Trade-offs:
- requires clear eligibility rules for reintroduction,
- may create non-trivial reconcile behavior under branch changes,
- requires the mempool to tolerate restart loss without breaking durable blockchain truth.

Open follow-up:
- define mempool reintroduction and stale-transaction policy in more detail.

---

## ADR-010: Randomized Mempool Eviction Under Capacity Pressure

### Status
Draft

### Context
The mempool is capacity-bounded and may need to evict transactions under congestion. Deterministic eviction policies would tend to make many nodes discard similar transactions, reducing the chance that the network as a whole preserves a diverse transaction set.

The brainstorming session identified randomized eviction as a deliberate network-level resilience strategy.

### Decision
When mempool capacity is exceeded, eviction should be **randomized** rather than purely deterministic.

The purpose is to maximize the likelihood that different nodes retain different subsets of transactions, improving whole-network transaction survival under congestion.

### Consequences
Positive:
- improves diversity of retained transactions across the network,
- aligns with MoonBlokz’s best-effort distributed operating model,
- avoids synchronized local eviction patterns.

Trade-offs:
- may feel less intuitive than fee- or age-based deterministic policies,
- may complicate local explainability,
- requires care if some future transaction-priority model is introduced.

Open follow-up:
- define whether eviction is fully uniform random or constrained by eligibility classes.

---

## ADR-011: Chain-Switch Reconciliation Is a Structured Workflow

### Status
Draft

### Context
Active-chain switches are rare in MoonBlokz, but they are legitimate and must be handled correctly. A chain switch affects more than the active-chain pointer: vote state, derived balances / UTXOs, and mempool contents may all require correction.

The brainstorming session established that chain switch should be treated as a first-class correction event orchestrated by the Chain Knowledge Core.

### Decision
Active-chain switch is handled as a **structured reconciliation workflow** rather than as a small side effect of changing the selected branch.

The Chain Knowledge Core:
- identifies the common ancestor,
- walks backward as needed,
- then walks forward along the new active branch,
- and drives incremental correction of derived subsystems such as vote state, economic cache, and mempool.

### Consequences
Positive:
- makes chain-switch consequences explicit,
- aligns with the authoritative-vs-derived state model,
- provides a coherent way to repair multiple dependent subsystems.

Trade-offs:
- requires careful definition of common-ancestor handling,
- may still be expensive in rare worst-case situations,
- needs clear invariants to confirm post-switch correctness.

Open follow-up:
- define when incremental reconcile is sufficient and when a broader rebuild is required.

---

## ADR-012: Verification Horizon Must Be Explicit Under Bounded Retention

### Status
Draft

### Context
MoonBlokz uses bounded retention through `snake_chain`, but rare chain switches and staged validation still require enough retained knowledge to keep active-chain corrections verifiable. If retention is too narrow, later branch changes may become too expensive or too weakly checkable.

The brainstorming session identified verification horizon as one of the core unresolved architecture decisions.

### Decision
MoonBlokz must define an explicit **verification horizon policy** rather than relying only on the active-chain window as an implicit validation boundary.

This policy determines how much retained chain knowledge or equivalent validation support is needed so that rare active-chain changes remain verifiable and manageable under bounded resources.

### Consequences
Positive:
- makes the storage/verification trade-off explicit,
- improves architecture clarity around rare chain changes,
- supports more predictable revalidation behavior.

Trade-offs:
- may increase storage and helper-index pressure,
- requires design work to define the minimal acceptable retained horizon,
- may expose tension between correctness margin and embedded limits.

Open follow-up:
- define the retained information needed beyond the immediate active-chain window.

---

## ADR-013: Bounded UTXO Retention Requires an Explicit Preservation Strategy

### Status
Draft

### Context
MoonBlokz combines bounded blockchain history with UTXO-based address privacy. This creates direct pressure between preserving live address-state and keeping the chain usable for normal operation. The brainstorming session identified bounded UTXO handling as one of the most dangerous architecture points.

### Decision
MoonBlokz requires an explicit **bounded UTXO preservation strategy** rather than treating UTXO carry-forward as an incidental implementation detail.

That strategy must define:
- how live UTXOs are identified for carry-forward,
- how they compete with normal transaction capacity,
- how custodian-fee reduction participates in state pressure relief,
- and what happens when UTXO preservation threatens normal chain progress.

### Consequences
Positive:
- treats one of the core bounded-history tensions explicitly,
- supports clearer reasoning about stall conditions,
- keeps UTXO handling aligned with `snake_chain` realities.

Trade-offs:
- may reveal difficult trade-offs between privacy support and throughput,
- requires careful block-capacity policy design,
- may require simulator or model-based validation.

Open follow-up:
- define the carry-forward policy and saturation thresholds more concretely.

---

## ADR-014: Mode Transitions May Require Representation-Aware Design

### Status
Draft

### Context
MoonBlokz blockchain behavior includes collection, processing, and ready-like operational phases. A key open question is whether these modes can share one dominant internal representation or whether some of them require distinct helper structures or transitional representations.

The brainstorming session identified this as a real architecture question, not just a naming issue.

### Decision
Mode transitions must be treated as **representation-aware design points**. It is not safe to assume up front that all operational modes can share one unchanged internal structure with only a flag difference.

The architecture must explicitly evaluate which data structures:
- are shared across modes,
- change meaning across modes,
- or require mode-specific support.

### Consequences
Positive:
- prevents underestimating lifecycle complexity,
- helps avoid accidental misuse of structures across modes,
- keeps lifecycle-driven design explicit.

Trade-offs:
- may increase implementation complexity,
- may require transitional representations or conversion steps,
- delays premature simplification of lifecycle handling.

Open follow-up:
- decide whether collection, processing, and ready can share one dominant representation model.

---

## Recommended Next Step

Convert these drafts into either:
1. separate ADR files under an `adr/` directory, or
2. a reviewed architecture note before splitting into formal ADRs.
