---
title: "Product Brief: MoonBlokz Blockchain Module"
status: "complete"
created: "2026-04-06T21:40:00+02:00"
updated: "2026-04-06T21:40:00+02:00"
merged_from:
  - "/Users/slp/moonblokz/_bmad-output/planning-artifacts/product-brief-moonblokz-blockchain-2026-04-05.md"
  - "/Users/slp/moonblokz/_bmad-output/planning-artifacts/product-brief-moonblokz-blockchain-2026-04-06.md"
inputs:
  - "/Users/slp/moonblokz/_bmad-output/brainstorming/brainstorming-session-2026-04-04-21-55-distilled.md"
  - "/Users/slp/moonblokz/_bmad-output/adr-drafts/separate/ADR-INDEX.md"
  - "/Users/slp/moonblokz/_bmad-output/architecture/chain-knowledge-core-architecture-note.md"
  - "/Users/slp/moonblokz/moonblokz-info/moonblokz-blockchain-concept.md"
  - "/Users/slp/moonblokz/moonblokz-info/moonblokz-blockchain-algorythm.md"
  - "/Users/slp/moonblokz/moonblokz-info/moonblokz-blockchain-implementation.md"
---

# Product Brief: MoonBlokz Blockchain Module

## Executive Summary

MoonBlokz needs a dedicated blockchain module that serves as the single internal source of blockchain truth for the system. Blockchain handling cannot be allowed to emerge as fragmented logic spread across radio, storage, local interfaces, and surrounding subsystems. The module must exist as a coherent architectural core that turns partial, delayed, and sometimes conflicting blockchain-relevant knowledge into a usable and queryable local chain truth.

This need is driven by the realities of the MoonBlokz environment. The system operates under unreliable low-bandwidth radio conditions, bounded memory and storage, no global time assumptions, and legitimate periods of partial connectivity or temporary divergence. In that setting, the blockchain problem is not simply block persistence or transaction relay. It is the disciplined management of known blocks, staged validation, active-chain selection, chain-switch recovery, mempool governance, vote-related consequences, and derived economic truth under severe constraints.

The MoonBlokz Blockchain Module should therefore be positioned first as an internal architectural core module and second as an algorithmic execution unit. Its value is to establish clear boundaries, centralize responsibility, and provide an implementation-ready foundation for the next phase of design and development. The MVP must be minimally complete rather than narrowly reduced: the key architectural parts need to exist together, otherwise the intended algorithm cannot be meaningfully validated.

## The Problem

MoonBlokz needs a module that can answer a hard but central question: **given incomplete, delayed, and partially conflicting blockchain knowledge, what is the locally usable chain truth right now?**

That problem exists because MoonBlokz operates under conditions that differ materially from a conventional always-connected blockchain-node model:

- communication is radio-based and low-bandwidth,
- information can arrive late, partially, or out of order,
- temporary divergence is normal,
- the system is best-effort and eventually consistent,
- storage and memory are bounded,
- and nodes cannot assume global time or unlimited historical replay.

In this environment, blockchain handling cannot be reduced to “receive a block, validate it once, append it to the chain.” A node may know blocks whose parents are missing, may persist blocks before full semantic validation is possible, may maintain multiple candidate branches, and may need to change the active chain when delayed information makes a different branch locally preferable.

Without a dedicated module boundary, blockchain truth, derived balances, vote state, mempool handling, and local query behavior risk being spread across surrounding components. That would weaken the single-source-of-truth model, blur ownership of chain decisions, and make correctness-sensitive behavior harder to reason about, harder to test, and more fragile under rare but legitimate chain-switch events.

## The Solution

Build `moonblokz-blockchain` as a **single-threaded, synchronous, stateful semantic event state machine** that owns blockchain-facing truth inside the MoonBlokz system.

The module should accept blockchain-relevant semantic events from three directions:

- network-facing blockchain events,
- local commands and submissions,
- timer-driven lifecycle, approval, or recovery triggers.

From those inputs it should maintain a deliberately small authoritative state base:

- **known blocks**
- **mempool**
- **operation mode**

From that authoritative base it should derive operationally useful views:

- **active chain**
- **balance / UTXO truth**
- **vote / next-creator state**

At the center of the module is the **Chain Knowledge Core**, which acts as the primary orchestration source for chain truth. It owns known-block world knowledge, branch and connectivity understanding, active-chain selection, operating mode meaning, and chain-facing reconciliation consequences. Dependent subsystems such as the mempool, vote engine, and derived economic cache remain operationally distinct, but they are governed by chain truth rather than becoming competing truth centers.

In practical terms, this core should enable deterministic active-chain decisions, structured chain-switch correction, and a stable integration point for neighboring workstreams.

## Proposed Internal Logical Structure

The strongest internal logical split emerging from the brainstorming and ADR work is:

### 1. Chain Knowledge Core
Owns:
- known blocks
- branch / connectivity knowledge
- active-chain selection
- operation mode
- chain-switch orchestration
- recovery, approval, and `snake_chain` preservation consequences

This is the main truth source and the primary orchestration core.

### 2. Derived Economic State Cache
Owns:
- balance truth
- UTXO truth
- incrementally maintained economic views for fast local use
- correction or recomputation when the active chain changes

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

## What Makes This Different

This module is not being positioned as a generic blockchain engine or a thin persistence layer. It is specifically designed for MoonBlokz’s hyper-local, low-bandwidth, intermittently connected environment.

What distinguishes this effort is the combination of:

- **Single-source-of-truth architecture** — blockchain truth is centralized in one module rather than scattered across the system.
- **Constraint-native design** — bounded memory, bounded storage, no global time, and radio unreliability are treated as first-class conditions rather than later optimizations.
- **Staged validation model** — a block may become persistable before it is fully semantically validated or active-chain selected.
- **Chain-switch correctness as a core requirement** — branch change is treated as a structured reconciliation workflow, not an edge-case patch.
- **Algorithm-testability over superficial MVP reduction** — the first version must be sufficiently complete to allow meaningful validation of intended behavior.
- **Stable architectural integration point** — adjacent subsystems gain a durable place to integrate without redefining blockchain ownership.

## Why These Design Choices Matter

### Why chain-switch handling is critical

Chain switch is rare in MoonBlokz, but it is legitimate and must be handled correctly. Different local truths can temporarily emerge because a designated creator fails to produce in time, a produced block does not reach peers in time, fallback logic activates, or temporary radio separation causes different branches to be accepted.

If chain-switch handling is wrong, the module can produce wrong balances, wrong UTXO truth, wrong vote state, inconsistent mempool contents, and misleading local answers. Correct chain-switch handling therefore protects the integrity of the entire local blockchain truth surface.

### Why authoritative and derived state must be separated

MoonBlokz needs a clean separation between what the module fundamentally knows and what it derives operationally from that knowledge.

The authoritative state should stay deliberately small and stable:
- known blocks
- mempool
- operation mode

The derived state should remain explicitly derived and correctable:
- active chain
- balance / UTXO truth
- vote / next-creator state

This split matters because MoonBlokz operates under staged validation, missing-parent conditions, bounded retention, and legitimate active-chain changes. It improves restart behavior, reconciliation clarity, and correction discipline.

### Why the local query philosophy should be active-chain-centered

The recommended local query philosophy is active-chain-centered rather than branch-observability-centered.

That matters because the local side is expected to support payment-facing and operational use. These consumers need the currently usable answer, not the full internal complexity of every known branch. By keeping the query surface centered on the active chain, the module can expose useful operational truth while containing branch ambiguity and reconciliation mechanics inside the blockchain core.

## Who This Serves

### Primary users

- **MoonBlokz developers and architects** who need a stable module boundary, a shared conceptual model, and a concrete basis for implementation planning.
- **Future implementers of blockchain-adjacent subsystems** who need to know what the blockchain module owns and what it does not.

### Secondary beneficiaries

- **Testing and simulation workstreams** that need a coherent target for validating chain behavior, reconciliation behavior, and bounded-retention consequences.
- **Documentation and design workflows** that depend on one authoritative architectural story instead of scattered assumptions.

For this audience, success means being able to move from broad blockchain concept discussions to implementation-focused design work without reopening module identity and responsibility questions on every step.

## Success Criteria

The blockchain module initiative should be considered successful when it delivers:

- **Clear module boundaries** that specify what belongs inside `moonblokz-blockchain` and what remains outside.
- **A stable architectural core model** centered on semantic events, authoritative versus derived state, and Chain Knowledge Core orchestration.
- **A prioritized implementation-preparation worklist** covering the main decisions that must be settled before coding hardens.
- **An explicit list of unresolved design questions** such as verification horizon, bounded UTXO preservation, chain-switch reconciliation depth, and mode-transition representation.
- **A strong base for follow-on PRD and architecture artifacts** without needing to rediscover foundational assumptions.

Secondary success signals include improved testability of the intended algorithm, cleaner ownership across subsystems, and reduced risk of architectural drift during implementation.

## Scope

### In scope for the first version

The first version should define and prepare the complete minimum architectural unit needed to make the blockchain algorithm meaningfully testable. That includes:

- Chain Knowledge Core representation and responsibilities
- known-block and branch/connectivity handling
- active-chain selection
- staged validation model
- chain-switch reconciliation workflow
- mempool governance under chain truth
- vote-engine integration boundary
- bounded UTXO preservation strategy
- mode-transition handling across collection, processing, and ready states
- active-chain-centered local query philosophy

### Explicitly outside the module boundary

The module should not absorb:

- communication transport
- fragment handling
- serialization / deserialization adapters
- storage implementation mechanics
- crypto backend implementation
- radio-derived score computation used as creator-selection input
- async multi-core orchestration

### Explicitly not required as part of the MVP deliverable

The major architectural and functional elements above are not considered optional. The current position is that removing them would undermine algorithm validation.

What can remain outside the MVP deliverable is a **fully detailed test-case catalog**. That work is strongly recommended as an immediate follow-on or parallel artifact, but it does not need to be completed before the module’s first architectural definition is established.

## Key Risks and Open Questions

The main unresolved questions driving the next phase are:

1. **Chain Knowledge Core representation** — how should blocks, branches, missing parents, and active-chain selection be represented so the design stays correct, bounded, and efficient?
2. **Verification horizon** — how much history or equivalent retained support is needed so rare but legitimate chain switches remain verifiable under bounded storage?
3. **Derived-state reconciliation on chain switch** — what exact structured workflow should reconcile balances, UTXOs, vote state, and mempool state when the active branch changes?
4. **Bounded UTXO preservation** — how should continuity be preserved without consuming too much useful chain capacity?
5. **Mode-transition representation** — what representation differences, triggers, and invariants are needed across collection, processing, and ready states?
6. **Memory and complexity budget** — what resource budgets are acceptable for normal block intake, reconstruction, derived-state maintenance, and chain-switch handling?
7. **Chain-switch frequency and cost** — how often should switches be expected in realistic operation, and what recomputation cost is acceptable?

## Vision

If this work succeeds, MoonBlokz will gain a disciplined blockchain core that anchors the rest of the system. Future radio, storage, query, simulation, replay, and testing work will be able to integrate against a known truth model instead of reconstructing blockchain meaning indirectly.

Over the next two to three years, this module can become the durable center of blockchain behavior for the MoonBlokz platform: a well-bounded core that supports implementation, testing, replay, simulation, and future optimization without giving up the project’s fundamental constraints. Its long-term value is not only correctness but architectural coherence — the ability to evolve the broader system while preserving one authoritative interpretation of blockchain state.

## Immediate Priorities

The most important next design priorities are:

1. finalize Chain Knowledge Core representation
2. define verification horizon policy under bounded retention
3. specify chain-switch reconciliation invariants and workflow
4. define bounded UTXO preservation strategy
5. clarify lifecycle mode-transition representation
6. refine local query semantics, mempool policy details, and vote-input contracts
7. prepare a detailed test-case catalog as a follow-on artifact for algorithm validation

## Recommended Next Step

**Recommended next step:** proceed to architecture refinement using this merged brief as the product-level reference.

The highest-value unresolved questions are architectural rather than market-facing. The next artifact should therefore make the internal structure and rare-runtime handling more explicit, especially around Chain Knowledge Core representation, verification horizon, chain-switch reconciliation workflow, bounded UTXO retention, and lifecycle mode transitions.
