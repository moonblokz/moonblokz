---
source_artifacts:
  - /Users/slp/moonblokz/_bmad-output/brainstorming/brainstorming-session-2026-04-04-21-55-distilled.md
  - /Users/slp/moonblokz/moonblokz-info/moonblokz-blockchain-concept.md
  - /Users/slp/moonblokz/moonblokz-info/moonblokz-blockchain-implementation.md
date: 2026-04-05
author: Craft Agent
workflow: "[CB] Create Brief"
topic: "MoonBlokz blockchain-handling as new moonblokz-blockchain module"
status: superseded
superseded_by: /Users/slp/moonblokz/_bmad-output/planning-artifacts/product-brief-moonblokz-blockchain.md
---

# Product Brief: moonblokz-blockchain

## Executive Summary

MoonBlokz needs a dedicated blockchain-handling module that can turn partial, delayed, and uncertain blockchain knowledge into the currently usable local chain truth. This is not a classical internet-connected blockchain-node problem. The target environment is a radio-based, low-bandwidth, best-effort, eventually consistent system where nodes may observe different partial realities, where branch handling is normal, and where bounded memory and bounded storage are part of correctness rather than just optimization.

The recommended framing is `moonblokz-blockchain` as a **single-threaded, synchronous, stateful semantic event state machine**. It receives blockchain-relevant semantic events from network-facing, local, and timer-driven directions, keeps a deliberately compact authoritative state, and maintains operationally useful derived views from that base. The authoritative state is: **known blocks, mempool, and operation mode**. The derived state is: **active chain, balance / UTXO truth, and vote / next-creator state**.

The module should be treated as the decision-making core that owns chain knowledge, staged validation, active-chain selection, mempool handling, vote handling, and local query answers. It should not absorb transport, fragmentation, serialization adapters, storage mechanics, crypto backend implementation, radio-derived score computation, or async multi-core orchestration. The immediate product value is not an external API surface; it is a stable conceptual and architectural center for the next major MoonBlokz module.

## The Problem

MoonBlokz currently needs a dedicated module that can answer a hard but central question: **given incomplete and delayed blockchain knowledge, what is the locally usable chain truth right now?**

That problem exists because MoonBlokz operates under constraints that differ materially from a conventional blockchain-node model:

- communication is radio-based and low-bandwidth,
- information arrives late, partially, or out of order,
- temporary divergence is normal,
- the system is best-effort and eventually consistent,
- storage and memory are bounded,
- and nodes cannot assume global-time or full-history availability.

In this environment, blockchain handling cannot be reduced to “receive a block, validate it once, append it to the chain.” A node may know blocks whose parents are missing, may persist blocks before full semantic validation is possible, may maintain multiple candidate branches, and may need to change the active chain when delayed information makes a different branch locally preferable.

The status quo risk is architectural ambiguity. Without a dedicated module boundary, blockchain truth, derived balances, vote state, mempool handling, and local query behavior risk being spread across surrounding components. That would make the system harder to reason about, harder to validate under constrained conditions, and more fragile when rare but legitimate chain-switch events occur.

## Recommended Primary Framing

**Primary framing:** `moonblokz-blockchain` as the **local blockchain truth engine** for constrained, radio-native operation.

This framing is recommended because it best matches the brainstorming outcome and the existing MoonBlokz knowledge base:

- it emphasizes the module’s job as turning partial knowledge into usable truth,
- it keeps the design centered on semantic events and read-only queries,
- it fits the authoritative-versus-derived state split,
- and it avoids importing assumptions from classical always-connected blockchain nodes.

At its core, the module is a **single-threaded, synchronous, stateful semantic event state machine** with:

### Authoritative state
- known blocks
- mempool
- operation mode

### Derived state
- active chain
- balance / UTXO truth
- vote / next-creator state

## Alternative Framings

### Alternative 1: Chain Knowledge Orchestrator
This framing emphasizes the module as the system component that owns known-block and branch knowledge, selects the active chain, and orchestrates correction of derived subsystems when chain knowledge changes.

### Alternative 2: Active-Chain-Centered Local Truth Service
This framing emphasizes the module’s local-facing role: it hides internal branch complexity and staged validation behind a usable, active-chain-centered answer surface for payment-facing and operational consumers.

## Proposed Solution

The proposed solution is to establish `moonblokz-blockchain` as a synchronous semantic core that ingests blockchain-relevant events and maintains both authoritative and derived blockchain state.

The solution is intentionally not framed as a transport processor, storage engine, or crypto implementation layer. Instead, it is the bounded stateful module that:

- accepts semantic blockchain-relevant events,
- applies staged validation logic,
- tracks known blocks and branch relationships,
- selects the current active chain,
- maintains mempool and vote-related operational state,
- derives usable economic truth from the selected active chain,
- and answers local blockchain-facing queries.

This framing allows MoonBlokz to keep the core blockchain logic explicit and internally coherent while preserving clean boundaries around transport, storage, serialization, and radio-observation concerns.

## Proposed Internal Logical Structure

The strongest internal logical split emerging from the brainstorming is:

### 1. Chain Knowledge Core
Owns:
- known blocks
- branch / connectivity knowledge
- active-chain selection
- operation mode
- chain-switch orchestration
- recovery, approval, and `snake_chain` preservation consequences

This is the main truth source and orchestrating core.

### 2. Derived Economic State Cache
Owns:
- balance truth
- UTXO truth
- incrementally maintained economic views for fast local use
- correction / recomputation when active chain changes

This is a derived subsystem, not the authoritative blockchain truth.

### 3. Mempool Registry
Owns:
- pending transaction registry
- candidate transaction set for block proposal
- chain-driven correction when transactions become confirmed or fall out of the active chain

The mempool is authoritative runtime state, but not an autonomous chain-truth source.

### 4. Vote Engine
Owns:
- vote accumulation
- reset logic
- creator-selection state
- chain-switch-driven correction logic
- consumption of radio-derived score input supplied from outside the module

The Vote Engine consumes creator-selection input; it does not compute the radio-derived score itself.

## Scope

### In scope
- decision logic
- staged validation logic
- state tracking
- chain knowledge
- active-chain selection
- mempool handling
- vote handling
- local query answers

### Out of scope
- communication transport
- fragment handling
- serialization / deserialization adapters
- storage implementation mechanics
- crypto backend implementation
- radio-derived score computation used as creator-selection input
- async multi-core orchestration

## Why These Design Choices Matter

### Why correct chain-switch handling is critical

Chain switch is rare in MoonBlokz, but it is legitimate and must be handled correctly. In a radio-native, eventually consistent environment, different local truths can temporarily emerge because a designated creator fails to produce, a produced block does not reach peers in time, fallback logic activates, or temporary separation causes different branches to be accepted.

Because of this, chain switch cannot be treated as an edge-case bug path. It is a real operating condition. If chain-switch handling is incorrect, the module can produce wrong balances, wrong UTXO truth, wrong vote state, inconsistent mempool contents, and misleading local answers. Correct chain-switch handling therefore protects the integrity of the entire local blockchain truth surface.

### Why authoritative and derived state must be separated

MoonBlokz needs a clean separation between what the module fundamentally knows and what it derives operationally from that knowledge.

The authoritative state should stay deliberately small and stable:
- known blocks,
- mempool,
- operation mode.

The derived state should remain explicitly derived and correctable:
- active chain,
- balance / UTXO truth,
- vote / next-creator state.

This split matters because MoonBlokz operates under staged validation, missing-parent conditions, bounded retention, and legitimate active-chain changes. The system may be able to persist or retain blockchain knowledge before it can safely treat all operational consequences as final. The separation therefore improves restart behavior, reconciliation clarity, and correction discipline.

### Why the local query philosophy should be active-chain-centered

The recommended local query philosophy is active-chain-centered rather than branch-observability-centered.

That matters because the local side is expected to support payment-facing and operational use. These consumers need the currently usable answer, not the full internal complexity of every known branch. By keeping the query surface centered on the active chain, the module can expose useful operational truth while containing branch ambiguity, staged validation states, and reconciliation mechanics inside the blockchain core.

This philosophy also aligns with the product role of the module: it should answer “what is currently usable locally?” rather than expose the full internal block-tree as its default public posture.

## Key Risks and Open Questions

The following questions are the main decision-driving unknowns emerging from the brainstorming and knowledge base.

### 1. Chain Knowledge Core representation
How should the core represent blocks, branches, missing parents, and active-chain selection so that it remains correct, bounded, and efficient under constrained conditions?

### 2. Verification horizon
How much history beyond the active chain must be retained so that rare but legitimate chain switches remain verifiable under bounded storage?

### 3. Derived-state reconciliation on chain switch
What is the correct structured workflow for reconciling active-chain-derived balances, UTXOs, vote state, and mempool state when the active branch changes?

### 4. Bounded UTXO retention
How should bounded UTXO preservation work so that needed UTXO continuity is maintained without consuming too much useful chain capacity?

### 5. Non-operational cycle definition
What exactly counts as a non-operational cycle, and what recovery expectations must the module satisfy when such a cycle occurs?

### 6. Memory and complexity budget
What memory budgets and computational complexity budgets are acceptable for normal block intake, reconstruction, recovery, derived-state maintenance, and chain-switch handling?

### 7. Chain-switch frequency and cost
How often should chain-switch events be expected in realistic operation, and what recomputation or reconciliation cost is acceptable when they happen?

## Decision Implications

This brief supports a near-term decision to treat `moonblokz-blockchain` as a distinct major module with a narrow, disciplined responsibility boundary and an explicitly state-machine-centered operating model.

It does **not** yet support API-level commitment. The current decision point is conceptual and architectural:

- confirm the module identity,
- confirm the authoritative-versus-derived model,
- confirm the internal logical split,
- confirm the scope boundary,
- and identify the unresolved design questions that must shape the next artifact.

## Recommended Next Step

**Recommended next step:** proceed to **[CA] Create Architecture**.

Reason: the highest-value unresolved questions are architectural rather than product-market questions. The next artifact should make the internal structure and rare-runtime handling more explicit, especially around:

- Chain Knowledge Core representation,
- verification horizon,
- chain-switch reconciliation workflow,
- bounded UTXO retention strategy,
- and non-operational-cycle handling.

A **[CP] Create PRD** can follow after that if a more execution-oriented build plan is needed, but the immediate bottleneck is architectural clarification, not feature elaboration.
