---
stepsCompleted: [1, 2, 3]
inputDocuments:
  - moonblokz-info/moonblokz-blockchain-concept.md
  - moonblokz-info/moonblokz-blockchain-algorythm.md
  - moonblokz-info/moonblokz-blockchain-implementation.md
session_topic: 'MoonBlokz blockchain-handling as the next major module'
session_goals: 'Clarify the conceptual model, define module boundaries and responsibilities, and map high-level relationships toward radio and local-facing operation without dropping into concrete interface definitions.'
selected_approach: 'ai-recommended'
techniques_used:
  - First Principles Thinking
  - Constraint Mapping
  - Question Storming
ideas_generated: 20
technique_execution_complete: true
context_file: ''
facilitation_notes: 'Grounded in the existing MoonBlokz blockchain knowledge base. The session converged on a semantic-event-state-machine model, authoritative-vs-derived state split, and a core-orchestrated internal architecture.'
---

# BMAD Brainstorming Session Output

## Session Overview

**Topic:** MoonBlokz blockchain-handling as the next major module

**Goals:**
- clarify the module’s conceptual operating model
- define its boundaries and responsibilities
- map the expected high-level relationships toward radio and local-facing operation
- stay grounded in the existing MoonBlokz knowledge base
- avoid premature API/interface design

**Approach:** AI-recommended technique sequence

**Techniques used:**
1. First Principles Thinking
2. Constraint Mapping
3. Question Storming

---

## Distilled Executive Summary

The emerging `moonblokz-blockchain` design is a **single-threaded, synchronous, stateful semantic event state machine**.

It receives blockchain-relevant semantic events from:
- the network side,
- the local interface side,
- and local timer-driven triggers.

It serves read-only local queries for payment-facing and operational use.

The module’s **authoritative state** should remain deliberately minimal:
- known blocks
- mempool
- operation mode

From that authoritative base it maintains **derived operational views**:
- active chain
- balance / UTXO truth
- vote / next-creator state

The blockchain module should own:
- decisions
- staged validation logic
- chain knowledge
- active-chain selection
- mempool handling
- vote state
- queryable local blockchain truth

It should not own:
- communication transport
- fragment handling
- serialization / deserialization adapters
- storage mechanics
- crypto backend implementation
- radio-derived score computation used as creator-selection input

---

## Main Architectural Findings

### 1. Core module identity
The blockchain logic is the heart of MoonBlokz because it converts partial blockchain-relevant knowledge into the currently usable chain truth.

### 2. Semantic event model
The module is best understood as a state machine over semantic events plus read-only queries.

**External event directions:**
- network-facing events
- local commands
- timer-driven events

**Read-only query direction:**
- local blockchain-facing lookups

### 3. Authoritative vs derived state
**Authoritative:**
- known blocks
- mempool
- operation mode

**Derived:**
- active chain
- balance / UTXO state
- vote / next-creator state

### 4. Staged validation model
A block may be:
- signature-valid and therefore persistable,
- even if the parent is still missing,
- even if full state-dependent validation is not yet possible,
- and even if it is not yet part of the active chain.

This means the model must distinguish between:
- persistable
- fully semantically validated
- active-chain selected

### 5. Internal architecture pattern
The strongest internal pattern that emerged is:
- one **Chain Knowledge Core** as the main truth and orchestration source
- several **derived / working subsystems** that are incrementally maintained in normal operation but corrected by the core on chain switch

---

## Proposed Internal Logical Structure

### A. Chain Knowledge Core
Contains:
- known blocks
- branch / connectivity knowledge
- active-chain selection
- operation mode
- embedded handling of recovery, approval, and `snake_chain` preservation consequences

### B. Derived Economic State Cache
Contains:
- balance truth
- UTXO truth
- incrementally maintained derived cache for fast local use

### C. Mempool Registry
Contains:
- pending transaction registry
- block proposal candidates
- chain-driven corrections when active chain changes

### D. Vote Engine
Contains:
- creator-selection state
- vote accumulation and reset logic
- chain-switch-driven correction logic
- consumes radio-derived score input rather than computing it internally

---

## Boundary Decisions Captured in This Session

### Inside the blockchain module
- decision logic
- staged validation logic
- state tracking
- chain knowledge
- active-chain selection
- mempool handling
- vote handling
- local query answers

### Outside the blockchain module
- communication
- storage implementation mechanics
- crypto implementation
- radio-layer score computation used for voting input
- async multi-core orchestration

### Storage boundary
Durable storage should contain only received blocks that have crossed the persistence threshold, currently modeled as at least **signature-valid blocks**.

Parent/child indexes and similar helper structures may exist, but they are not the primary durable truth.

### Local query philosophy
The local surface should be **active-chain-centered**, not a full branch-observability API.

---

## Local Query Model Findings

### Transaction query
At minimum it should distinguish:
- unknown
- in mempool
- in active chain

If in active chain, it should also expose:
- sequence depth

### Block query
Blocks should be queryable only from the **active chain**.

### Balance query
Two useful levels emerged:
- simple current active-chain balance
- richer answer including how deeply the balance is supported in the active chain

---

## Mempool Findings

The mempool is an independent registry, but not an autonomous truth source.

Normal responsibilities:
- accept transactions
- propose transactions for new blocks

Chain-switch consequence:
- transactions falling out of the active chain may return to mempool
- transactions that became confirmed in the new active chain must be removed

### Congestion behavior
If capacity is exceeded, mempool eviction should be **randomized** rather than deterministic.

**Reason:** this maximizes the chance that the network as a whole preserves a more diverse transaction set.

---

## Chain Switch Interpretation

Chain switch is:
- rare
- legitimate
- and mandatory to handle correctly

Most likely causes:
- designated creator fails to produce in time
- produced block does not reach peers in time
- fallback creator logic activates
- temporary radio separation causes different local truths to be accepted

This is not normal steady-state behavior, but it is a realistic MoonBlokz event.

---

## Strong Constraints Identified

- unreliable, low-bandwidth radio environment
- no dependence on global time; only local elapsed-time logic is acceptable
- bounded storage / `snake_chain`
- few branches expected, but branch handling is mandatory
- only signature-valid blocks are persistable
- mempool is ephemeral across restart
- memory and compute are severely constrained

---

## Key Open Architecture Questions

### Must decide early
1. How should the Chain Knowledge Core represent blocks, branches, missing parents, and active-chain selection internally?
2. What verification horizon is required so rare chain switches remain verifiable under bounded storage?
3. How should derived state reconciliation work for active chain, balances / UTXOs, vote state, and mempool during chain switch?
4. How should bounded UTXO retention be implemented so preservation work does not consume the chain’s useful capacity?
5. What exactly counts as a non-operational cycle, and what recovery expectations exist from it?

### Can defer
6. Exact mempool capacity and detailed randomized eviction policy
7. Exact shape of radio-derived score input into the vote engine
8. Exact local query contracts and depth semantics
9. Detailed mode-transition representation across collecting / processing / ready

### Research needed
10. Complexity budgets for normal block handling, recovery, and chain switch
11. Memory budgets for known-block helper structures, mempool, vote engine, and caches
12. UTXO saturation behavior under realistic traffic
13. Practical frequency and cost of chain-switch events

---

## Prioritized Architecture Worklist

### Phase A — decide before architecture hardening
1. Chain Knowledge Core representation
2. Verification horizon policy
3. Derived-state reconcile workflow
4. Bounded UTXO strategy
5. Non-operational cycle definition

### Phase B — shape operational boundaries
6. Mempool policy
7. Vote input contract
8. Mode-transition model
9. Query surface refinement

### Phase C — empirical validation
10. Complexity measurement
11. Memory budgeting
12. UTXO saturation analysis
13. Chain-switch behavior analysis

---

## Candidate Reusable Concept Summary

`moonblokz-blockchain` is a single-threaded, stateful semantic event state machine that uses known blocks, mempool, and current operating mode as its authoritative base, and from that base incrementally maintains the active chain plus economic and creator-related derived working views.

The Chain Knowledge Core remains the main source of blockchain truth and orchestrates corrections of derived subsystems whenever the active chain changes.

---

## Recommended Next Steps

1. Turn the “Must decide early” section into explicit architecture decision records (ADRs).
2. Write a focused architecture note for the Chain Knowledge Core.
3. Define the chain-switch reconcile workflow as a separate design artifact.
4. Create a dedicated bounded-UTXO design exploration note.
5. Use simulator and telemetry replay later to validate chain-switch cost, saturation behavior, and complexity assumptions.
