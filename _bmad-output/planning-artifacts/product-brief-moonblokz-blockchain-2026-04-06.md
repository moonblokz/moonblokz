---
title: "Product Brief: MoonBlokz Blockchain Module"
status: "superseded"
created: "2026-04-06T21:13:00+02:00"
updated: "2026-04-06T21:13:00+02:00"
superseded_by: "/Users/slp/moonblokz/_bmad-output/planning-artifacts/product-brief-moonblokz-blockchain.md"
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

MoonBlokz needs a dedicated blockchain module that serves as the single internal source of blockchain truth for the system. In the current architecture direction, blockchain handling cannot be allowed to emerge as fragmented logic spread across radio, storage, local interfaces, and other subsystems. The module must exist as a coherent architectural core that turns partial, delayed, and sometimes conflicting blockchain-relevant knowledge into a usable and queryable chain truth.

This need is driven by the realities of the MoonBlokz environment. The system operates under unreliable low-bandwidth radio conditions, bounded memory and storage, no global time assumptions, and legitimate periods of partial connectivity or temporary divergence. In that setting, the blockchain problem is not simply block persistence or transaction relay. It is the disciplined management of known blocks, active-chain selection, staged validation, chain-switch recovery, mempool governance, and derived economic truth under severe constraints.

The MoonBlokz Blockchain Module is therefore positioned first as an internal architectural core module and second as an algorithmic execution unit. Its purpose is to establish clear boundaries, centralize responsibility, and provide an implementation-ready foundation for the next phase of design and development. The MVP must be minimally complete rather than narrowly reduced: the key architectural parts need to exist together, otherwise the algorithm cannot be meaningfully validated.

## The Problem

Without a dedicated blockchain module, MoonBlokz risks distributing blockchain responsibility across multiple parts of the system. That would weaken the single-source-of-truth model, blur ownership of chain decisions, and make correctness-sensitive behaviors harder to reason about, test, and evolve. In a constrained radio-first system, such fragmentation would be especially harmful because local knowledge is incomplete, branch changes are rare but legitimate, and bounded retention means the system cannot rely on unlimited replay or historical reconstruction.

The development team therefore needs more than a conceptual blockchain idea. It needs a clearly bounded module that owns chain truth and defines what belongs inside versus outside blockchain responsibility. This is necessary to prepare implementation, stabilize architecture discussions, and keep follow-on work aligned around one coherent model.

## The Solution

Build `moonblokz-blockchain` as a single-threaded, synchronous, stateful semantic event state machine that owns blockchain-facing truth inside the MoonBlokz system.

The module should accept blockchain-relevant semantic events from three directions: network-facing blockchain events, local commands and submissions, and timer-driven lifecycle or recovery triggers. From those inputs it should maintain a deliberately small authoritative state base — known blocks, mempool, and operation mode — and use that base to derive the active chain, balance and UTXO truth, and vote or next-creator state.

At the center of the module is the Chain Knowledge Core, which acts as the primary orchestration source for chain truth. It owns known-block world knowledge, branch and connectivity understanding, active-chain selection, operating mode meaning, and chain-facing reconciliation consequences. Dependent subsystems such as the mempool, vote engine, and derived economic cache remain operationally distinct, but they are governed by chain truth rather than becoming competing truth centers. In practical terms, this core should enable deterministic active-chain decisions, structured chain-switch correction, and a stable integration point for neighboring workstreams.

The module explicitly excludes transport, fragment handling, serialization adapters, storage mechanics, crypto backend implementation, and radio-derived score computation. Those boundaries are part of the product value: they prevent scope drift, preserve architectural clarity, and give adjacent subsystems a stable place to integrate without redefining blockchain ownership.

## What Makes This Different

This module is not being positioned as a generic blockchain engine or a thin persistence layer. It is specifically designed for MoonBlokz’s hyper-local, low-bandwidth, intermittently connected environment.

What distinguishes this effort is the combination of:

- **Single-source-of-truth architecture** — blockchain truth is centralized in one module rather than scattered across the system.
- **Constraint-native design** — bounded memory, bounded storage, no global time, and radio unreliability are treated as first-class conditions rather than later optimizations.
- **Staged validation model** — the architecture accepts that a block may become persistable before it is fully semantically validated or active-chain selected.
- **Chain-switch correctness as a core requirement** — branch change is treated as a structured reconciliation workflow, not an edge-case patch.
- **Algorithm-testability over superficial MVP reduction** — the first version must be sufficiently complete to allow meaningful validation of the intended algorithmic behavior.

## Who This Serves

### Primary users

- **MoonBlokz developers and architects** who need a stable module boundary, a shared conceptual model, and a concrete basis for implementation planning.
- **Future implementers of blockchain-adjacent subsystems** who need to know what the blockchain module owns and what it does not.

### Secondary beneficiaries

- **Testing and simulation workstreams** that need a coherent target for validating chain behavior, reconciliation behavior, and bounded-retention consequences.
- **Documentation and design workflows** that depend on one authoritative architectural story instead of scattered assumptions.

For this audience, success means being able to move from broad blockchain concept discussions to implementation-focused design work without reopening module identity and responsibility questions on every step.

## Success Criteria

The brief should enable the team to judge the blockchain module initiative successful when it delivers:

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

### Explicitly not required as part of the MVP deliverable

The major architectural and functional elements above are not considered optional. The team’s current position is that removing them would undermine algorithm validation.

What can remain outside the MVP deliverable is a **fully detailed test-case catalog**. That work is strongly recommended as an immediate follow-on or parallel artifact, but it does not need to be completed before the module’s first architectural definition is established.

## Vision

If this work succeeds, MoonBlokz will gain a disciplined blockchain core that anchors the rest of the system. Future radio, storage, query, and simulation work will be able to integrate against a known truth model instead of reconstructing blockchain meaning indirectly.

Over the next two to three years, this module can become the durable center of blockchain behavior for the MoonBlokz platform: a well-bounded core that supports implementation, testing, replay, simulation, and future optimization without giving up the project’s fundamental constraints. Its long-term value is not only correctness but architectural coherence — the ability to evolve the broader system while preserving one authoritative interpretation of blockchain state.

## Immediate Priorities

The most important next design priorities are:

1. finalize Chain Knowledge Core representation
2. define verification horizon policy under bounded retention
3. specify chain-switch reconciliation invariants and workflow
4. define bounded UTXO preservation strategy
5. clarify lifecycle mode-transition representation
6. refine local query semantics, mempool policy details, and vote-input contracts

These priorities should drive the next architecture and PRD artifacts.
