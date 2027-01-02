---
stepsCompleted:
  - step-01-validate-prerequisites
  - step-02-design-epics
  - step-03-create-stories
  - step-04-final-validation
inputDocuments:
  - _bmad-output/planning-artifacts/prd.md
  - _bmad-output/planning-artifacts/architecture.md
backgroundReference:
  - moonblokz-info/  # MoonBlokz knowledge base (authoritative integrated KB) — background context only
---

# MoonBlokz Blockchain - Epic Breakdown

## Overview

This document provides the complete epic and story breakdown for MoonBlokz Blockchain, decomposing the requirements from the PRD, UX Design if it exists, and Architecture requirements into implementable stories.

## Requirements Inventory

### Functional Requirements

This file does not copy requirement text. The FR1–FR72 wording lives only in the authoritative PRD, [`moonblokz-info/moonblokz-blockchain-prd.md`](../../moonblokz-info/moonblokz-blockchain-prd.md) (also reachable as `planning-artifacts/prd.md`, a link to it). Each requirement is one line there: search `^- FR<n>:` and read that line. To find which FR covers a topic, use the [FR/NFR Navigation Index](../../moonblokz-info/moonblokz-blockchain-prd-fr-index.md). Stories and acceptance criteria cite requirements by number only.

### NonFunctional Requirements

NFR1–NFR26 likewise live only in the PRD (search `^- NFR<n>:`), catalogued by category in the [FR/NFR Navigation Index](../../moonblokz-info/moonblokz-blockchain-prd-fr-index.md).

### Additional Requirements

The following architecture-derived requirements (source: `architecture.md`) shape epic and story scope beyond the PRD FRs/NFRs. They are tagged `AR#` for traceability.

**Project setup & crate topology**
- AR1 (Greenfield scaffold): `moonblokz-blockchain/` is currently an empty directory; the blockchain crate is built greenfield. Architecture §13 defines a 10-task scaffold/refactor list to bring the multi-repo Rust workspace in line. *(Impacts Epic 1, Story 1.)*
- AR2 (Crate split): Introduce 4 new crates — `moonblokz-blockchain` (new greenfield crate), `moonblokz-mempool` (FR30), `moonblokz-vote` (accumulated-vote registry; **chain-types only**, no crypto/radio dependency), `moonblokz-node-runtime` (bridge) — plus a future-stub `moonblokz-configuration`. Extend `moonblokz-chain-types` (three-type model). The vote-target **scoring module** is upstream and OUT OF SCOPE per PRD FR55 (transactions reach the blockchain with `vote` pre-populated).
- AR3 (Consume existing deps): `moonblokz-crypto-lib`, `moonblokz-storage`, `moonblokz-chain-types`, `moonblokz-radio-lib` are already-shipping `no_std` crates consumed via traits — not reinvented.
- AR17 (Integration wiring): Wire all 4 new crates into `moonblokz-node-rp2040/Cargo.toml`. **Scope note:** scoring is out of scope per PRD FR55 — the blockchain receives transactions with the `vote` field already populated by the upstream transaction-builder, so no radio-lib→vote-crate score-getter dependency is introduced. The architecture.md §13 task-7 ↔ PRD FR55 contradiction (task-7 routes the radio getter to the vote crate, PRD FR55 routes it to the upstream builder) is a known issue deferred for resolution outside epic planning (user, 2026-06-20).

**Public API shape**
- AR4 (Single-outcome scheduling-pull API): every state-changing call returns at most ONE outcome plus a `NextCall` deadline (`At(abs_ms)` / `Idle`, where `At(now)` or any past instant = immediate callback); read-only queries carry no `NextCall`. Prevents radio outgoing-queue overflow and self-rate-limits FR-defined protocol delays.
- AR5 (20-method public API): `Blockchain<C, S, X, const generics…>` exposes 20 public methods — 3 init, 4 intake, 1 tick, 12 read-only queries. Outcome enums carry `BlockView<'_>` borrows (~16 B), not owned blocks.
- AR6 (Init surface): a single in-place constructor `init_in_place` for every node, plus role-specific bootstrap follow-ups on the constructed instance. Genesis (node #0) is the `process_genesis` method, which builds **both** Block #0 and Block #1 in one call and returns both for radio broadcast (no `on_tick`/`GenesisChainConfigCreated` split; new reject reason `GenesisRejectReason::StorageNotEmpty`). Its return is a plain `Result<GenesisBlocks, GenesisRejectReason>` — no `NextCall`/`now`, since genesis is one-per-chain with no immediately-scheduled follow-up (deliberately outside the AR4 scheduling-pull contract). `process_genesis` also mirrors both blocks into the in-memory block-tree as node #0's active chain (in sync with storage) and leaves the node directly in `Ready` (the author needs no collecting/reconstruction pass). Join/restart still describe the earlier three-constructor shape pending reconciliation to the single-constructor model.
- AR7 (Three-type model): `moonblokz-chain-types` exposes Owned / View / Builder for Block, Transaction, etc. (FR61); rename current `Block` → `BlockView` where applicable.

**Internal structure & memory budget**
- AR8 (15+1 internal modules): `lifecycle`, `scheduler`, `blocks`, `chain_heads`, `snake_chain`, `branch_value`, `intake`, `staged_validation`, `reconciliation`, `node_info`, `available_utxo`, `creator`, `approval`, `queries`, `emit_scratch`, plus the `api.rs` surface.
- AR9 (Const-generic configuration): compile-time params — `MAX_NODES` (1000), `SNAKE_CHAIN_LENGTH` (500), `MAX_BLOCKS`, `MAX_BRANCH_COUNT` (40), `MAX_AGGREGATED_SIGNATURES` (50), `MEMPOOL_COMPACT_BYTES` (20160), etc. No runtime allocation. *(Story 6.15, 2026-11-10:)* `MAX_BLOCK_SIZE` is a build tier selected by a `moonblokz-chain-types` size feature (`block-size-2016` default, `block-size-65536`), not a const generic (DEC-220); the build states its capacities to the configuration in `BuildLimits` (`block_size_max`, `node_count_max`, …). MB-class tiers are O-038.
- AR10 (264 KB SRAM budget): blockchain subtotal ~95 KB on Schnorr (fits, ~18% margin); ~159 KB on BLS (tight at default — mandatory `MAX_NODES` tuning per §12). Combined runtime must fit RP2040-LoRa SRAM (cf. NFR13).
- AR11 (Deterministic PRNG hierarchy): root Xoshiro256PlusPlus PRNG seeded from the bridge-supplied `prng_seed: u64`; derives one sub-seed, for mempool random eviction (FR33); FR50 replay ordering is fully deterministic and takes none (DEC-201, 2026-10-29). The vote crate is fully deterministic and takes no sub-seed — FR38 ordering needs no randomness (2026-07-04 revision, architecture §2.3). The implementation uses `rand_xoshiro` with `default-features = false` per architecture §2.3.

**Runtime integration & security**
- AR12 (Bridge layer / two-core split): `moonblokz-node-runtime` owns the embassy async runtime; a single `embassy::select` loop with one `Timer::at(NextCall)` arm; translates `RadioMessage` ↔ blockchain calls and outcomes ↔ `MessageProcessingResult` (FR66). Core 0 = radio + local-UI; Core 1 = blockchain + mempool + vote + config (all sync). Chain-lib task stack sized to 6 KB (others 4 KB).
- AR13 (Crypto trait handle, no raw key): blockchain holds a `CryptoTrait` handle and calls `bc.crypto.sign/verify`; it never holds raw signing-key bytes (FR68). `node_zero_public_key` (trust anchor) and `prng_seed` are supplied at init.

**Scope boundaries**
- AR14 (Chain-config delegation): 5 chain-config FRs (FR7, FR8, FR17, FR49, FR56) are delegated to a future `moonblokz-configuration` crate, accessed via `ChainConfigTrait` (generic param `X`). **MVP decision (user, 2026-06-20):** ship a *fixed-value* `ChainConfigTrait` implementation in the stub — all accessors return hard-coded config constants (inter-block interval, grace-period window, block-size limit, max UTXO outputs, max aggregated signatures, initial total network currency) and `is_durable_locked() == true`. This makes the stub usable for **testing and simulation**, not only compilation. Full programmable chain-config (mini-VM, tentative→durable transitions, replay) remains a separate BMAD.
- AR15 (FR52 MVP-skip): no explicit UTXO-saturation detection / backpressure in MVP; bounded retention (FR48) + available-UTXO bitfield (ADR-016) + `MAX_BLOCK_UTXO_OUTPUT = 256` already cap memory growth.
- AR16 (Simulator compatibility): the same crate build runs on a std host (no_std + no alloc + sync core, no `'static`/globals); supports multiple parallel `Blockchain` instances with mock crypto/storage and deterministic replay (FR62 / FR63). The simulator integration itself is post-MVP/out-of-scope.

**Open risks carried into planning** (architecture §15): BLS default margin tight (~7–17 KB); blockchain not yet wired onto `moonblokz-configuration` (Story 5.8); FR45 block-creation stack peak (~4 KB); `MAX_AGGREGATED_SIGNATURES`/`MULTI_SIGNATURE_SIZE` not ratified beyond ADR-015 default 50; simulator integration deferred.

### UX Design Requirements

_Not applicable._ `moonblokz-blockchain` is a `no_std` Rust library crate with no user interface. No UX Design document exists and none is required; observability is delivered through structured logs (FR64) and feature-gated introspection getters (FR65), not a UI.

### FR Coverage Map

Every functional requirement FR1–FR72 maps to exactly one epic, except **FR52** which is an explicit MVP non-implementation (AR15 — no UTXO-saturation detection/backpressure; bounded retention already caps growth). FRs marked `*` are **delegated to the fixed-value `ChainConfigTrait` stub** (AR14): their chain-config-parameter behavior is satisfied by hard-coded constants in `moonblokz-configuration`, with full programmable chain-config deferred to a separate BMAD.

| Epic | Functional Requirements |
|------|-------------------------|
| **E1 — Foundation & Walking Skeleton** | FR54, FR56\*, FR61, FR65, FR66, FR67, FR68, FR69 |
| **E2 — Mempool** | FR30, FR33 |
| **E3 — Vote Engine** | FR37, FR38 |
| **E4 — Block Intake, Classification & Block-Tree** | FR9, FR10, FR11, FR16, FR17\*, FR18, FR19, FR20, FR60 |
| **E5 — Lifecycle & Startup** | FR1, FR2, FR3, FR4, FR5, FR6, FR7\*, FR8\*, FR59 |
| **E6 — Active-Branch Selection, Chain-Switch & Deviance** | FR12, FR21, FR22, FR23, FR24, FR25, FR26, FR27, FR28, FR29, FR39, FR70, FR71, FR72 |
| **E7 — Transaction Processing & Balances** | FR13, FR14, FR15, FR31, FR32, FR34, FR35, FR36 |
| **E8 — Block Creation, Creator Selection & Timeout Recovery** | FR44, FR45, FR46, FR47, FR53 |
| **E9 — Bounded Retention: Snake_chain, Replay & Eviction** | FR48, FR49\*, FR50, FR51, FR57, FR58 |
| **E10 — Local Query Surface & External Transaction Creation** | FR40, FR41, FR42, FR43, FR55 |
| **E11 — Observability, Deterministic Replay & Simulator Parity** | FR62, FR63, FR64 |
| **(Not implemented — MVP)** | FR52 (AR15) |

**NFR distribution** (cross-cutting, verified within the listed epics): Performance NFR1–4 → E4/E6/E7/E9; Reliability NFR5–8 → E5/E6; Security & Integrity NFR9–12 → E4/E5; Capacity & Resource Bounds NFR13–19 → E9 + crate-wide budget in E1; Integration NFR20–23 → E1/E11; Observability & Testability NFR24–26 → E11.

**AR distribution:** AR1/AR2/AR3/AR7/AR17 (scaffold, crate split, three-type model, integration wiring) → E1; AR4/AR5/AR6 (public API shape) → E1 + the consuming epics; AR8/AR9/AR10/AR11 (internal modules, const-generics, SRAM budget, PRNG hierarchy) → E1 crate-wide, exercised per feature; AR13 (crypto handle) → E1 + E11; AR12 (bridge) → E12 (Project Lead, 2026-11-19, Story 6.9 D3: neither E1 nor E11 built it); AR14 (chain-config stub) → E1/E5/E9; AR15 (FR52 skip) → E9; AR16 (simulator parity) → E11.

## Epic List

The epics below (11, plus Epic 12 added 2026-11-19 and Epics 13–16 added 2026-12-24) are ordered by **dependency-driven build sequence**, not by FR number. Epic 1 is the DAG root (the `moonblokz-chain-types` three-type model blocks every downstream scaffold per architecture.md §13 task dependency note). Epics 2 and 3 are pulled forward because the **mempool** and **vote-engine** crates are standalone leaf crates with no chain-pipeline dependencies — they can be built and unit-tested in isolation before the intake/lifecycle pipeline exists. From Epic 4 onward the epics follow the authoritative block pipeline: intake → lifecycle → branch selection → transactions → creation → retention → queries → observability. Each epic is framed to deliver a coherent, independently demonstrable slice of value rather than a pure technical layer.

**1. Foundation: Chain-Types Three-Type Model, Integration Contract & Walking Skeleton**
Establish the workspace scaffolding and the minimal end-to-end path that proves the architecture is sound: extend `moonblokz-chain-types` with the Owned/View/Builder triplet (FR61), scaffold the new crates with their trait seams (`CryptoTrait`, storage, the fixed-value `ChainConfigTrait` stub per AR14, and the deterministic-replay seam), wire the `no_std`/no-alloc/no-`'static` public-API boundary (FR65, FR66, FR67, FR68, FR69), and stand up a walking skeleton that boots, runs `initiateGenesis` to produce genesis Block #0 (FR54), and answers a single read-only query. *FRs: FR54, FR56\*, FR61, FR65, FR66, FR67, FR68, FR69.*

**2. Mempool: Bounded Pending-Transaction Buffer & Compaction**
Deliver the standalone `moonblokz-mempool` crate as an independently testable leaf: a compacted byte-buffer + index that holds pending transactions within a fixed memory budget and performs uniform-random eviction under full-capacity pressure (FR33), exposing the add/remove/compaction storage contract (FR30) that the blockchain module will later drive. *FRs: FR30, FR33.*

**3. Vote Engine: Accumulated-Vote Registry & Next-Creator Selection**
Deliver the standalone `moonblokz-vote` crate (`VoteEngine`) as a chain-types-only leaf — a per-node accumulated-vote registry that applies/undoes on-chain vote credits and the anti-capture interest rule, and names the next-eligible block creator ordered by accumulated vote with deterministic tie-breaking (FR37, FR38). It has **no** crypto or radio dependency; the vote-target scoring module is upstream and out of scope (PRD FR55). *FRs: FR37, FR38.*

**4. Block Intake, Classification & the Bounded Block-Tree**
Make the module able to take in blocks and reason about them: deterministic single-outcome intake classification (FR10) with in-memory duplicate detection (FR11), out-of-window rejection (FR60), permissive durable storage with exact-evidence gating (FR16), the three-status block-lifecycle state machine (FR9), and the bounded block-tree with `chain_heads` tip tracking and ancestry metadata (FR18, FR19, FR20). *FRs: FR9, FR10, FR11, FR16, FR17\*, FR18, FR19, FR20, FR60.*

**5. Lifecycle & Startup (collecting → processing → ready)**
Bring the chain to life through its state machine: empty-chain collecting state, the dominant-chain acquisition stopping condition, the full-chain reconstruction pass, validation, and the transition to ready (FR1–FR6), the chain-config commitment phases backed by the stub (FR7\*, FR8\*), atomic recovery on validation failure (FR5), and durable-storage persistence/restart semantics (FR59). *FRs: FR1, FR2, FR3, FR4, FR5, FR6, FR7\*, FR8\*, FR59.*

**6. Active-Branch Selection, Chain-Switch & Deviance Reconciliation**
Let the module pick and switch the authoritative branch correctly: branch-value computation over Connected/Active heads (FR21, FR22), the reversible chain-switch reconciliation workflow that prevents partial-state leaks (FR23, FR24, FR25, FR39), and the full deviance-resolution path — endorsement eligibility, support-message dissemination and accumulation, and deviating-block acceptance (FR12, FR26, FR27, FR28, FR29). *FRs: FR12, FR21, FR22, FR23, FR24, FR25, FR26, FR27, FR28, FR29, FR39.*

**7. Transaction Processing & Balances (mempool integration)**
Turn accepted blocks and submitted transactions into authoritative value state: ready-state transaction intake (FR14), mempool drive/reconcile against the mempool crate (FR31, FR32), deferred-transaction re-evaluation (FR15), the derived per-node balance/UTXO projections (FR34, FR35), creator fee + mining-reward crediting (FR36), and the ordinary-transaction-bearing active-chain acceptance path (FR13). *FRs: FR13, FR14, FR15, FR31, FR32, FR34, FR35, FR36.*

**8. Block Creation, Creator Selection, Vote Finalization & Timeout Recovery**
Enable the local node to create blocks when it is its turn: local-is-current-creator determination from the creator-order projection (FR44), ordinary and essential-replay block creation (FR45), the internal time-driven scheduler contract with the external wake-me driver (FR46), grace-period fallback-cycle progression on timeout (FR47), and `sequence` monotonicity with the `u32::MAX` refusal rule (FR53). *FRs: FR44, FR45, FR46, FR47, FR53.*

**9. Bounded Retention: Snake_chain, Replay & Eviction**
Keep memory bounded forever: the `snake_chain` window of length `W` (FR48), the essential-state replay block obligations — chain-config replay (FR49\*), balance-seed replay (FR50), and unspent-UTXO carry-forward (FR51) — the verification horizon `H` (FR58), and deterministic side-branch eviction under capacity pressure (FR57). FR52 is deliberately not implemented (AR15). *FRs: FR48, FR49\*, FR50, FR51, FR57, FR58.*

**10. Local Query Surface & External Transaction Creation**
Expose the module's read and local-write surfaces to the local interface: transaction-state, node-balance/value, and block-retrieval queries with ready-state gating (FR40, FR41, FR42), the top-mempool-items exchange surface (FR43), and the dedicated local transaction-creation surface that assembles transactions for each supported type (FR55). *FRs: FR40, FR41, FR42, FR43, FR55.*

**11. Observability, Deterministic Replay & Simulator Parity**
Make the module reproducible and inspectable: structured log emission for every internally significant event (FR64), the replay-friendly event-sequence intake that reproduces authoritative state from retained inputs (FR63), and simulator parity — the same crate build runs on the std host with no simulator-specific fork or validation-bypassing conditional compilation (FR62). *FRs: FR62, FR63, FR64.*

**12. Node Runtime Bridge (AR12)**
Run the chain on the node: the `moonblokz-node-runtime` bridge crate (architecture §1.4) boots the blockchain on Core 1 from the storage control plane, hands the persisted signing key from storage to the crypto module (FR68; storage ST-FR54), and drives the `NextCall` loop. Added 2026-11-19 (Project Lead, Story 6.9 D3). Placement (Epic 6 retrospective, DEC-285): Story 12.1 runs ahead of Epic 7 once the `moonblokz-node-runtime` and `moonblokz-node-rp2040` repositories exist (DEC-288); Story 12.3 (RP2040 per-block timing bench) runs ahead of Epic 8 (Epic 7 retrospective, DEC-401); the rest of the epic runs after Story 8.4. *FRs: FR68 (runtime side), FR59 (boot). ARs: AR2, AR12, AR17.*

*(Extended 2026-12-24, DEC-612.)* Epic 12 also builds the blockchain simulator and the USB test network, and closes with them (Stories 12.9–12.15). Stories 12.16 and 12.17 (radio library, added 2026-12-26) run before 12.6. Story 12.18 (control of the running simulator, added 2027-01-01) runs before 12.17.

**13. First Installable Release**
A released binary that is set up for a network after the build, so that someone outside the project can form a real blockchain on RP2040 hardware: simulated testing, setup, joining, tools, documentation, tutorials, website; the promotional video goes out at the end (DEC-613).

**14. ESP32-S3 Port & Sleep**
The node on the ESP32-S3, and sleep handling on both the RP2040 and the ESP32-S3 (DEC-614).

**15. Bluetooth & Mobile Application**
A Bluetooth protocol and an iOS / Android application that connects to nodes and works as an information and payment tool; the mobile-node flag (DEC-614, DEC-615).

**16. Outdoor Test Preparation**
Nodes that run outdoors without a Probe: WiFi directly from the ESP32-S3, OTA update included, on battery and solar power (DEC-614).

## Epic 1: Foundation — Chain-Types Three-Type Model, Integration Contract & Walking Skeleton

Stand up the workspace scaffolding and the minimal end-to-end path that proves the architecture is sound: extend `moonblokz-chain-types` with the Owned/View/Builder triplet (FR61), scaffold the `moonblokz-blockchain` crate with its internal-module skeleton, const-generic configuration, external trait seams (`CryptoTrait`, storage, the fixed-value `ChainConfigTrait` stub per AR14, deterministic-replay seam), the `no_std`/no-alloc/public-API-only boundary (FR65, FR66, FR67, FR68, FR69), and a walking skeleton that boots, runs `initialize_genesis` to produce genesis Block #0 (FR54), and answers one read-only query. **Design constraint:** the blockchain crate has **no `embassy` dependency** and is fully functional and testable on a std host without embassy; the embassy runtime lives only in the separate `node-runtime` bridge.

*FRs covered: FR54, FR56\*, FR61, FR65, FR66, FR67, FR68, FR69. Relevant ARs: AR1, AR2, AR3, AR7, AR8, AR9, AR11, AR13, AR14, AR16. Relevant NFRs: NFR13–19, NFR15, NFR20–22.*

### Story 1.1: Chain-Types Three-Type Model (Owned / View / Builder)

As a blockchain-module developer,
I want `moonblokz-chain-types` to expose an Owned / `View<'_>` / `Builder` triplet for `Block` and `Transaction`,
So that the blockchain, mempool, and vote crates share one zero-copy-capable type model (FR61) instead of each reinventing block/transaction representations.

**Acceptance Criteria:**

**Given** the `moonblokz-chain-types` crate
**When** it is built for a `no_std` target
**Then** it compiles with no `alloc` dependency and exposes `Block` (Owned, ~2 KB), `BlockView<'_>` (borrowed, ~16 B), and `BlockBuilder` — plus the same Owned/View/Builder triplet for `Transaction` (FR61, AR7).

**Given** an owned `Block`
**When** a `BlockView<'_>` is created from it
**Then** the view borrows the underlying bytes without copying and exposes read accessors for header fields (sequence, block_hash, creator, payload_type, …).

**Given** a `BlockBuilder` with fields set
**When** `build()`/`finalize()` is called
**Then** it produces a serialized block whose `BlockView` round-trips to the same field values.

**Given** the prior `Block` type used elsewhere in the workspace
**When** the refactor renames `Block`→`BlockView` where the borrowed form is intended (architecture §13 task 6)
**And** all existing references are updated
**Then** the workspace compiles against the new names and existing chain-types tests pass.

**Given** a serialized block of the maximum configured size
**When** it is parsed into a `BlockView`
**Then** no heap allocation occurs and the working set is compile-time bounded (FR65 precondition).

### Story 1.2: Blockchain Crate Scaffold & Memory Model

As a blockchain-module developer,
I want the `moonblokz-blockchain` crate created with its internal-module skeleton, const-generic configuration, and a `no_std`/no-alloc/embassy-free build,
So that all later feature work has a correctly-shaped, allocation-free home that compiles on both the embedded target and a std host.

**Acceptance Criteria:**

**Given** the empty `moonblokz-blockchain` directory
**When** the crate is renamed/created as `moonblokz-blockchain`
**Then** it builds as a `no_std`, no-alloc library that does not link `alloc`, performs no dynamic heap allocation (FR65), and has **no `embassy` dependency in any form** (standalone/embassy-free requirement, AR16).

**Given** the AR8 module list
**When** the crate skeleton is laid down
**Then** the internal modules (`lifecycle`, `scheduler`, `blocks`, `chain_heads`, `snake_chain`, `branch_value`, `intake`, `staged_validation`, `reconciliation`, `node_info`, `spent_bits`, `creator`, `approval`, `queries`, `emit_scratch`) plus the `api.rs` surface exist as compiling stubs.

**Given** the const-generic configuration (AR9)
**When** `Blockchain<…>` is parameterized
**Then** `MAX_NODES`, `SNAKE_CHAIN_LENGTH`, `MAX_BLOCKS`, `MAX_BRANCH_COUNT`, `MAX_AGGREGATED_SIGNATURES`, `MEMPOOL_COMPACT_BYTES` (etc.) are compile-time params and every internal buffer is sized from them with no runtime allocation.

**Given** the workspace dependency graph (AR2, AR3)
**When** the crate declares its dependencies
**Then** it consumes the already-shipping `moonblokz-crypto-lib`, `moonblokz-storage`, and `moonblokz-chain-types` as `no_std` crates via traits (not reinvented), and the new crates are registered in the workspace.

**Given** the public-API boundary (FR66)
**When** the crate is built
**Then** blockchain-facing state is reachable only through the public `api.rs` surface — no internal module types are re-exported or leaked.

**Given** the same crate source
**When** compiled for the RP2040-LoRa target and for a std host
**Then** both compile from one source with no target-specific fork.

### Story 1.3: Trait Seams, Fixed-Value Config Stub, Init Params & Replay Seam

As a blockchain-module developer,
I want the external trait seams (crypto, storage, chain-config), the fixed-value `ChainConfigTrait` stub, the construction init parameters, and the deterministic-replay seam,
So that the module plugs into adjacent services through stable typed boundaries, holds no raw signing key, and can be driven deterministically — without embassy.

**Acceptance Criteria:**

**Given** the `CryptoTrait` seam
**When** the module needs to sign or verify
**Then** it calls through the trait handle and never holds raw signing-key bytes (FR68, AR13).

**Given** the storage seam
**When** the module persists or reads state
**Then** it does so through the storage trait (consuming `moonblokz-storage`), with the module — not the storage layer — as the consumer (FR66 boundary).

**Given** the fixed-value `ChainConfigTrait` stub (AR14, generic param `X`)
**When** any accessor is called (inter-block interval, grace-period window, block-size limit, max UTXO outputs, max aggregated signatures, initial total network currency)
**Then** it returns the hard-coded constant, and `is_durable_locked()` returns `true` (FR56\*) — making the stub usable for testing and simulation, not only compilation.

**Given** the module constructor `Blockchain<C, S, X, const…>`
**When** it is invoked
**Then** it accepts `local_node_id: u32` (FR67), `node_zero_public_key` (FR69), and `prng_seed: u64` (AR11), stored as immutable construction inputs — no mutable globals, no `'static`.

**Given** the supplied `prng_seed`
**When** the root PRNG is initialized
**Then** a Xoshiro256PlusPlus root is seeded via `rand_xoshiro` with `default-features = false`, and the sub-seed derivation hierarchy is established per AR11 (as revised: mempool only — the vote sub-seed was removed 2026-07-04, the replay sub-seed by DEC-201).

**Given** the deterministic-replay seam
**When** the crate is built
**Then** a seam exists to drive the module from a replay event sequence (fleshed out in Epic 11) with no conditional-compilation bypass of validation or scheduling (FR62 precondition).

### Story 1.4: Walking Skeleton — boot → genesis Block #0 → one query

As a blockchain-module developer,
I want a std-host test harness that constructs the module, runs `initialize_genesis`, produces genesis Block #0, and answers one read-only query,
So that the end-to-end seam (init → state → query) is proven on a std host **without embassy**, establishing the embassy-free test vehicle every later epic relies on.

**Acceptance Criteria:**

**Given** a std-host test target with mock `CryptoTrait`/storage and the fixed-value `ChainConfigTrait` stub
**When** the harness calls `initialize_genesis(initial_total_network_currency, chain_config)` with `local_node_id == 0` (FR54, FR67)
**Then** the module accepts the bootstrap and produces genesis Block #0.

**Given** a `local_node_id != 0`
**When** `initialize_genesis` is called
**Then** the command is refused per the FR54 caller-side precondition.

**Given** genesis Block #0 has been created
**When** the harness issues one read-only query
**Then** the query returns a result consistent with the freshly created genesis state, and the call carries no `NextCall` (read-only per AR4).

**Given** `initialize_genesis` returns
**When** its outcome is inspected
**Then** it yields Block #0 plus `NextCall::At(now)` (immediate callback) for the later Block #1 genesis-chain-config step (AR6 — Block #1 itself is later scope).

> **Update — superseded by the `process_genesis` redesign:** the genesis surface is now the single `init_in_place` constructor + a `process_genesis` method that builds **both** Block #0 and Block #1 in one call and returns both (no deferred `on_tick`/`GenesisChainConfigCreated` step; new `GenesisRejectReason::StorageNotEmpty`). The acceptance criteria above are retained as the original Story 1.4 record; see `moonblokz-blockchain-architecture.md` §3.6 and decision row 19.

**Given** the entire walking-skeleton harness
**When** it is compiled and run
**Then** it builds and passes with **no `embassy` dependency** anywhere in the blockchain crate or the harness, confirming the standalone-testability principle.

**Given** the same crate build
**When** run on the embedded target vs. the std host
**Then** there is no simulator-specific fork and no validation/scheduling-bypassing conditional compilation (FR62).

## Epic 2: Mempool — Bounded Pending-Transaction Buffer & Compaction

Deliver the standalone `moonblokz-mempool` crate as an independently testable leaf: a compacted contiguous byte buffer + fixed-size index that holds pending transactions within a fixed memory budget (FR30 storage contract), preserving the contiguous-storage invariant across every mutation, and performing ownership-differentiated uniform-random eviction under full-capacity pressure (FR33). The crate depends on `moonblokz-chain-types` only — no dependency on `moonblokz-blockchain` — so it builds and unit-tests in isolation before the intake/lifecycle pipeline exists. The blockchain-side *invocation* of these operations (when to add, reconcile, recheck, expose top-N) is owned by later epics (FR31/FR32 → Epic 7, FR15 → Epic 7, FR43 → Epic 10).

*FRs covered: FR30, FR33. Relevant ARs: AR2, AR3, AR9, AR11, AR16. Relevant NFRs: NFR1 (bounded memory), NFR16 (compact mempool storage), NFR18 (deterministic eviction).*

### Story 2.1: Mempool Crate & Compacted Storage Contract

As a blockchain-module developer,
I want the standalone `moonblokz-mempool` crate with its compacted byte-buffer + index storage contract and contiguous-storage-preserving mutation/accessor surface,
So that pending transactions live in a separate, independently testable module within a fixed memory budget (FR30), ready for the blockchain module to drive in later epics.

**Acceptance Criteria:**

**Given** the workspace
**When** `moonblokz-mempool` is scaffolded (architecture §13 task 2)
**Then** it builds as a `no_std`, no-alloc, **embassy-free** library exposing `Mempool<const COMPACT_BYTES, const MAX_ENTRIES>`, consuming `moonblokz-chain-types` (`TransactionView<'_>`) via the shared type model, with **no dependency on `moonblokz-blockchain`** (leaf crate).

**Given** `Mempool::new(sub_seed, own_node_id)`
**When** the mempool is constructed
**Then** it starts empty (`entry_count() == 0`) with a contiguous `compact_buffer: [u8; COMPACT_BYTES]`, a fixed-size `index: [Option<IndexEntry>; MAX_ENTRIES]` whose entries carry `start`, `length`, and `hash_crc32` (FR30 storage contract: IEEE CRC32 over the canonical transaction hash), and a sub-seed-seeded PRNG — nothing is recovered from durable storage (mempool is empty on restart per FR59).

**Given** a non-full mempool
**When** `try_add(tx, transaction_fee, is_deferred)` is called after blockchain validation has resolved the fee
**Then** the transaction bytes are appended to `compact_buffer`, `transaction_fee` is stored in the index entry, an index entry is written **atomically** (buffer and index updated together), `entry_count` increments, and `AddResult` reports admission.

**Given** a transaction present in the mempool
**When** `get_by_hash(hash)` or `contains(hash)` is called
**Then** it returns the matching `TransactionView<'_>` borrowing from `compact_buffer` (no copy) / `true`; for an absent hash it returns `None` / `false`.

**Given** an accepted `BlockView<'_>` for a transaction block
**When** `confirm_by_block_acceptance(accepted_block)` iterates that block's transactions
**Then** every mempool entry whose serialized transaction bytes appear in the accepted block is removed and `compact_buffer` is **compacted** so the contiguous-storage invariant holds (no gaps), with `byte_usage` and `entry_count` updated, without requiring the caller to materialize a hash list. *(Blockchain-driven invocation: Epic 7 / FR32.)*

**Given** mempool entries flagged deferred vs. eligible
**When** `recheck_eligibility(balance_check)` runs with a balance closure
**Then** entries' eligibility flags are recomputed and `eligible_iter()` yields exactly the currently-eligible transactions. *(Blockchain-driven invocation: Epic 7 / FR15.)*

**Given** a populated mempool
**When** `top_n_for_exchange(n)` or `eligible_iter()` is iterated
**Then** it yields borrowed mempool content with no allocation and without mutating state; `top_n_for_exchange` yields `(TransactionView<'_>, transaction_fee)` pairs ordered by FR45 priority (fee-per-byte descending using the stored admission-time `transaction_fee`, own before other only among equal fee-per-byte candidates, ascending `hash_crc32`, then lexicographic bytes). *(Exchange-surface gating: Epic 10 / FR43.)*

**Given** any sequence of add and remove operations
**When** each mutation completes
**Then** the contiguous-storage invariant is preserved — occupied entries form a gap-free region consistent with `byte_usage` — verified by an invariant check in tests.

### Story 2.2: Randomized Capacity-Pressure Eviction

As a blockchain-module developer,
I want full-capacity eviction implemented as ownership-differentiated uniform-random sampling,
So that the mempool stays within its configured bound while maximizing whole-network transaction survival (FR33, ADR-010).

**Acceptance Criteria:**

**Given** a mempool near or at capacity
**When** `capacity_pressure()` is queried
**Then** it returns a `CapacityPressure` classification reflecting remaining headroom relative to the configured capacity (FR55 bound, read via the stub in MVP).

**Given** the mempool is full and the incoming transaction is **non-own** (not initialized by `own_node_id`), with a non-empty non-own set
**When** `try_add` runs
**Then** exactly one eviction target is drawn **uniformly at random** from the non-own transactions, one slot is freed, and the new transaction is admitted (FR33 Case 1a; FR31 "free exactly one slot").

**Given** the mempool is full of **only own** transactions and a **non-own** transaction arrives
**When** `try_add` runs (Case 1b fallback)
**Then** the draw is taken uniformly from {own transactions ∪ the arriving transaction}; if the arriving transaction is selected it is **not admitted** and `AddResult` reports Rejected (FR31), otherwise the selected own transaction is evicted and the new one admitted.

**Given** the mempool is full and the incoming transaction **is own**
**When** `try_add` runs
**Then** Stage 1 drains **non-own** transactions one at a time by uniform-random draw until enough bytes are freed for the new transaction's serialized size, then admission proceeds (FR33 Case 2, Stage 1).

**Given** an own incoming transaction and the non-own set is exhausted while still short on space
**When** Stage 2 runs
**Then** it drains **own** transactions by uniform-random draw (excluding the arriving transaction) until enough space is freed, and the new transaction is **always admitted** — there is no rejection path in Case 2 (guaranteed by the invariant capacity ≥ max transaction size).

**Given** a fixed `sub_seed` and a fixed operation sequence
**When** eviction runs in a test/replay build
**Then** the eviction outcomes are **reproducible** (deterministic from the seeded PRNG per FR63); across differently-seeded nodes the outcomes legitimately diverge — the intended network-level preservation property, not a consistency defect.

**Given** any eviction
**When** it completes
**Then** the contiguous-storage invariant of FR30 is preserved (buffer compacted, index consistent).

## Epic 3: Vote Engine — Vote-Score Registry & Next-Creator Selection

Deliver the standalone `moonblokz-vote` crate (`VoteEngine`) as a **chain-types-only** leaf: a per-node accumulated-vote registry that applies on-chain vote credits and the anti-capture interest rule block-by-block (FR37), supports reversible rollback and balance-block reseeding for later reconciliation, and names the next-eligible block creator ordered by accumulated vote with deterministic tie-breaking (FR38). The crate has **no crypto and no radio dependency** — the vote-target *scoring module* is upstream and out of scope (ADR-007); the blockchain receives transactions with the `vote` field already populated. Vote-target *validity enforcement* (Deferred at FR14 intake / exact-evidence at FR6 validation) lives in the consuming epics (Epic 7 / Epic 5); the engine assumes valid targets. Reversibility (`undo_block`) and seeding (`seed_from_balance_block`) are built and unit-tested here but *driven* by Epic 6 (FR23) and Epic 9 (FR50).

*FRs covered: FR37, FR38. Relevant ARs: AR2, AR3, AR9, AR11, AR16. Relevant NFRs: NFR1 (bounded memory), NFR5 (deterministic reconstruction).*

### Story 3.1: Vote Engine Crate & Forward Vote Accumulation

As a blockchain-module developer,
I want the standalone `moonblokz-vote` crate with `VoteEngine` and its deterministic forward accumulation in `apply_block`,
So that the blockchain has a chain-types-only registry that accumulates on-chain votes with anti-capture interest and creator reset (FR37), independently testable before the pipeline exists.

**Acceptance Criteria:**

**Given** the workspace
**When** `moonblokz-vote` is scaffolded (architecture §13 task 3)
**Then** it builds as a `no_std`, no-alloc, **embassy-free** library exposing `VoteEngine<const MAX_NODES>`, depending on `moonblokz-chain-types` (`BlockView<'_>`) **only** — no crypto, no radio, no `moonblokz-blockchain` (leaf crate; the vote-target scoring module is upstream/out of scope per ADR-007).

**Given** `VoteEngine::new(sub_seed)`
**When** the engine is constructed
**Then** `accumulated_vote: [u32; MAX_NODES]` is zero-initialized, `cached_top_creator` is `None`, and the sub-seed PRNG is seeded (AR11).

**Given** a block accepted onto the active chain
**When** `apply_block(block)` runs
**Then** it applies the three FR37 steps in deterministic order: **(1)** anti-capture interest to every node's pre-block accumulated vote, including the creator before the later reset, as `raw_bump := floor(accumulated_vote × vote_interest / vote_scale)`, `interest_bump := min(raw_bump, vote_scale)`, `accumulated_vote := accumulated_vote + interest_bump` using checked `u32` arithmetic (unsigned integer division; `vote_scale`/`vote_interest` are the chain-config params from the FR56 stub; `vote_scale` also caps the per-block interest bump); **(2)** vote credits — each transaction's `vote` target node gains one `vote_scale` credit using checked `u32` arithmetic; **(3)** the creator's accumulated vote is reset to `0`. Any step that would overflow `u32` is not saturating and must be rejected by the consuming validation path because saturation would break FR23 reversibility.

**Given** a node whose accumulated vote is `0`
**When** step (1) anti-capture interest is applied
**Then** it remains `0` (floor(0 × …) = 0) — newly registered / just-reset nodes grow only after receiving a positive credit.

**Given** a transaction with `vote == 0` (node #0)
**When** step (2) accumulates credits
**Then** node #0 is always a valid target from block #0 onward regardless of roster visibility (permanent node-#0 exception); on block #0 those credits accumulate and are then immediately zeroed by the step-(3) creator reset, leaving node #0 at `0`.

**Given** a zero-input UTXO carry-forward complex transaction (FR51)
**When** step (2) processes it
**Then** it contributes **no** vote credit regardless of its `vote` field (replay-safety against double-counting under snake_chain carry-forward).

**Given** a deviation block carrying `first_voted_node` and `consumed_votes_from_first_voted_node` header fields (read from the `BlockView`)
**When** `apply_block` admits it
**Then** the originally-top node's accumulated vote is reset as part of this forward-extension step (grace-period penalty applied via the deviation block — once per fallback cycle, only to `first_voted_node`).

**Given** the step-(3) creator reset
**When** a block is applied
**Then** the block's `consumed_votes` header is consistent with the creator's accumulated vote immediately **before** the reset — after step-(1) interest and step-(2) vote credits have both been applied — and a creator voted-for in their own block does not retain that vote.

### Story 3.2: Reversible Vote State — Undo & Balance-Block Seeding

As a blockchain-module developer,
I want `undo_block` (the exact inverse of `apply_block`) and `seed_from_balance_block`,
So that vote state is fully reversible for chain-switch reconciliation and reseedable from balance-block snapshots — the operations later epics drive (FR23 / FR50).

**Acceptance Criteria:**

**Given** a vote state produced by `apply_block(block)`
**When** `undo_block(block)` is called
**Then** it applies the exact inverse of all three FR37 steps, returning the accumulated-vote state to its pre-`apply_block` values (enabling the FR23 step-wise backward walk). *(Driven by Epic 6 / FR23.)*

**Given** a sequence of applied blocks
**When** the same blocks are undone in reverse order
**Then** the accumulated-vote array returns to the state before the sequence (round-trip determinism), verified in tests.

**Given** the grace-period reset applied via a deviation block (Story 3.1)
**When** that deviation block is undone
**Then** the originally-top node's pre-penalty accumulated vote is restored (penalty rollback under chain switch). *(Driven by Epic 6 / FR23.)*

**Given** a balance block carrying per-node NodeInfo accumulated-vote snapshots (FR50)
**When** `seed_from_balance_block(block)` is called
**Then** the engine reseeds the accumulated vote of each named node from the snapshot, so forward replay re-applies subsequent credits and interest on top of the seeded baseline. *(Driven by Epic 9 / FR50.)*

**Given** the carry-forward and replay-block vote-neutrality rules
**When** `undo_block` / `seed_from_balance_block` operate
**Then** they preserve the same exceptions as `apply_block` (no double-count on carry-forward; replay blocks carry no independent vote contribution).

### Story 3.3: Next-Creator Selection & Creator-Order Projection

As a blockchain-module developer,
I want `top_creator` and the ordered next-eligible-creator projection derived from accumulated vote,
So that the blockchain can determine the currently expected block creator and the fallback progression (FR38, feeding FR44).

**Acceptance Criteria:**

**Given** the accumulated-vote array
**When** the creator-order projection is computed
**Then** it is ordered **descending by accumulated vote**, with ties broken deterministically by **ascending node identifier** (FR38).

**Given** `top_creator()` *(2026-07-04 revision: the `deadline_seq`/`now` parameters were removed — deadline and grace-period progression is the blockchain module's concern per Epic 8, which walks `creator_at_rank(rank)` for the fallback order)*
**When** it is called
**Then** it returns the top entry of the creator-order — the currently expected block creator. *(2026-07-04 revision: zero-vote nodes are ranked in the order's ascending-id tail, so the projection is total — at all-zero bootstrap node 0 is the expected creator and `None` is unreachable for `MAX_NODES > 0`.)*

**Given** a forward extension (a block accepted) or a chain-switch reconciliation walk
**When** vote state changes
**Then** the creator-order / `cached_top_creator` is refreshed under exactly those two triggers (consistent with FR35); grace-period reset and snake_chain replay blocks are **not** separate triggers (subsumed under forward extension).

**Given** the ordered list
**When** fallback progression is needed
**Then** the entries after the top identify the grace-period expansion order. *(Consumed by Epic 8 / FR44–FR47.)*

**Given** two nodes with equal accumulated vote
**When** the order is computed
**Then** the lower node identifier ranks higher (stable, deterministic tie-break), reproducible across nodes and replays.

## Epic 4: Block Intake, Classification & the Bounded Block-Tree

Deliver the first blockchain-internal pipeline layer inside `moonblokz-blockchain`: the bounded in-memory block-tree that retains every accepted block with its ancestry metadata (FR18, FR20), the single authoritative `(sequence, block_hash)` duplicate-detection index (FR11), the FR9 three-status / three-tier staged-validation framework with **Tier 1 intake gating fully implemented** (the FR16 "store unless exact evidence" admission gate), the deterministic single-outcome `ReceiveBlockOutcome` classification surface (FR10) — including the FR60 out-of-snake-chain-window discard and the FR17 chain-config silent-discard once durably locked — and the FR19 `chain_heads` tip-tracking table with parent-recovery scheduling and bounded eviction.

Scope discipline: every check that requires active-chain-derived projections or forward replay (FR9 **Tier 2** Connected promotion, **Tier 3** Active promotion) is *framed* here — the status enum and the transition map are built — but the *drivers* of those promotions live in later epics: the FR3 processing-pass forward traversal (Epic 5), FR23 chain-switch reconciliation (Epic 6), and transaction / balance / UTXO validation (Epic 7). In collecting state every admitted block is therefore **Stored** (FR9 collecting rule), and FR10 reduces to {Accepted-new, Already-known, Invalid-evidence}. The chain_heads `branch_value` field exists but is left unpopulated (FR21 = Epic 6); the FR5 / FR57 deletion paths that complement chain_heads-eviction are tagged to Epic 5 / Epic 9. Chain-config-derived Tier 1 checks consult the FR56 `ChainConfigTrait` stub (`is_durable_locked() == true` in MVP).

*FRs covered: FR9, FR10, FR11, FR16, FR17, FR18, FR19, FR20, FR60. Relevant ARs: AR3 (module decomposition — `blocks.rs` / `intake.rs` / `staged_validation.rs` / `chain_heads.rs`), AR4 (single-outcome scheduling-pull — `ReceiveBlockOutcome`, parent-recovery `NextCall` tick), AR9 (const-generics `MAX_BLOCKS=600`, `MAX_BRANCH_COUNT=40`), AR11 (PRNG — deterministic tie-breaks), AR16 (std-host test harness). Relevant NFRs: NFR1 (bounded memory — block-tree ~45.6 KB + chain_heads 1.28 KB), NFR5 (deterministic reconstruction), NFR18 (deterministic selection / eviction tie-breaks).*

### Story 4.1: Bounded Block-Tree, Block Metadata & Duplicate-Detection Index

As a blockchain-module developer,
I want the bounded in-memory block-tree with per-block ancestry metadata and the single authoritative `(sequence, block_hash)` duplicate-detection index,
So that every retained block (active chain plus side branches) is tracked within a fixed memory budget with deterministic ancestry recovery, before any classification or promotion logic is layered on (FR18, FR11, FR20).

**Acceptance Criteria:**

**Given** the `moonblokz-blockchain` crate (from Epic 1)
**When** the block-tree data layer is implemented (architecture §6.2 / §13, `blocks.rs`)
**Then** it exposes a fixed-capacity `blocks: [BlockEntry; MAX_BLOCKS]` (AR9, `MAX_BLOCKS=600`) where each `BlockEntry` carries the FR18 minimum metadata: `hash: [u8;32]` (canonical identity), `parent_ref: u32` (index into `blocks`; `u32::MAX` = unresolved / no parent), `sequence: u32` (`u32::MAX` = empty-slot sentinel), `head_ref_count: u8` (FR19), and packed `flags: u8` carrying the FR9 status (Stored / Connected / Active) plus the `is_on_active_chain` bit; the co-located `spent_bits` per ADR-016 are reserved storage only (populated by Epic 7).

**Given** a block admitted to the tree
**When** the duplicate-detection index is queried
**Then** an in-memory lookup keyed by `(sequence, block_hash)` resolves it (FR11), and this index is the single authoritative duplicate source — durable storage is never consulted as a separate check, because the in-memory tree is by construction a complete view of every durably retained block (rebuilt from durable storage at startup per FR59 and kept consistent on every admission / deletion / eviction).

**Given** a block whose `(sequence, block_hash)` matches an existing entry
**When** the duplicate check runs
**Then** it reports already-present (the FR11 `Already-known` signal consumed by Story 4.3) without re-storing the block or advancing it through staged validation.

**Given** a newly admitted block whose `parent_ref` resolves to an existing entry
**When** it is linked into the tree
**Then** ancestry is recoverable by walking `parent_ref` until `is_on_active_chain == true` or an unresolved parent (`u32::MAX`), bounded by the `snake_chain` window — making the "does this branch reach the active chain?" check `O(walk-back-until-flag)` per FR18 / FR19.

**Given** multiple branches present simultaneously
**When** blocks are admitted across forks
**Then** the tree retains every branch without silently preferring, discarding, or collapsing any side branch (FR20 retention / tracking discipline); the only authorized block removals are the externally-governed deletion paths (FR16 intake refusal and FR19 chain_heads-eviction realized in this epic; FR17 discard in Story 4.3; FR5 / FR57 tagged to Epic 5 / Epic 9).

**Given** the local wall-clock arrival timestamp of chain-head blocks
**When** a block is admitted as a head
**Then** its arrival timestamp is retained (at minimum for the active head and side-branch heads) so the FR9 Tier 3 block-creation pacing rule and FR46 timer scheduling can read the parent-to-current arrival-time difference deterministically. *(Consumed by Epic 5 / Epic 8.)* *(2026-07-04: implemented on `ChainHeadEntry` in Story 4.4, not on `BlockEntry` in Story 4.1 — `BlockEntry`'s 600-entry table makes a per-block `u64` timestamp cost ~7.2 KB, eating into the BLS backend's tight SRAM margin (architecture §7.3), while `ChainHeadEntry`'s 40-entry table costs ~320 B for the same field; FR18's requirement is head-scoped, not per-block, so this satisfies the AC without the budget risk.)*

**Given** any admission / removal sequence
**When** each mutation completes
**Then** an empty slot is identified by `sequence == u32::MAX`, the entry count never exceeds `MAX_BLOCKS`, and the block-tree footprint stays within its fixed budget (NFR1; ~45.6 KB) — verified by a std-host invariant test (AR16).

### Story 4.2: FR9 Staged-Validation Status Model & Tier-1 Intake Gating

As a blockchain-module developer,
I want the FR9 three-status / three-tier staged-validation framework with Tier 1 intake gating fully implemented,
So that incoming blocks are admitted to durable storage only when no exact evidence of invalidity exists (FR16), each landing at the Stored status, with the Connected / Active promotion seams defined for later epics (FR9).

**Acceptance Criteria:**

**Given** `staged_validation.rs` (architecture §13; stateless Tier 1/2/3 checks)
**When** the status model is defined
**Then** a block carries exactly one of `Stored`, `Connected`, `Active` (FR9), and `Invalid` is a **terminal classification, not a stored status** — a block entering Invalid is atomically removed from the block-tree (no `BlockEntry` ever holds Invalid).

**Given** a block presented at intake
**When** Tier 1 gating runs (evaluable from block bytes alone, plus durable-locked chain-config via the FR56 stub)
**Then** it checks at minimum: header `version` supported; declared `payload_type` matches a known schema; the `payload_type=1` registration / complex mutual-exclusivity invariant (FR6); intake-time `block.sequence > anchor_sequence` for every node-transfer and every complex-tx balance input; the no-self-vote rule (FR6, excluding block #0 per FR54 exception (i)); the structural `sum(declared inputs) ≥ sum(declared outputs)` for complex txs whose UTXO inputs are locally resolvable at intake; and `new_key_signature` validity on registration transactions.

**Given** the FR69 node-zero trust anchor supplied at construction (Epic 1)
**When** Tier 1 runs
**Then** it enforces the three trust-anchor checks against `node_zero_public_key`: (i) any registration with `new_node_id == 0` must carry `new_public_key == node_zero_public_key`; (ii) any balance block NodeInfo entry with `owner == 0` must carry `public_key == node_zero_public_key`; (iii) any chain-config block's FR7 content-signature must verify against `node_zero_public_key` — each failure is exact evidence (FR16 / FR69) and the block is not stored.

**Given** Tier 1 passes
**When** admission completes
**Then** the block enters durable storage and the block-tree at **Stored** status (FR16 "store unless exact evidence"); in collecting state every admitted block stays Stored — no Connected / Active is assigned because no active chain exists.

**Given** any Tier 1 gating check fails (other than the opportunistic side-effect signature steps of FR9)
**When** intake evaluates it
**Then** the block is **not stored**, enters the terminal Invalid classification, and the failing exact-evidence form is surfaced to the caller layer (Story 4.3 maps it to `Rejected(RejectReason)`).

**Given** a signature Tier 1 must verify (registration `new_key_signature`, or a block-creator / initializer signature)
**When** Tier 1 verifies it
**Then** verification is a direct cryptographic check against the relevant public key, deterministic in its `(message, signature, public-key)` inputs, so it preserves FR63 replay determinism. *(An earlier revision specified a signature-verification cache here; removed by design — see deferred-work.md.)*

**Given** the Tier 2 (Connected) and Tier 3 (Active) check tiers
**When** the framework is defined
**Then** their predicates and the status-transition map (`Stored→Connected`, `Connected→Active`, `Stored→Active`, `Active→Connected`, and the deletion edges) are declared, but their **drivers are tagged forward** — Tier 2 ancestry / lookup completion and Tier 3 derived-state replay are exercised by the FR3 processing pass *(Epic 5)*, FR23 chain-switch *(Epic 6)*, and transaction / balance / UTXO validation *(Epic 7)*; no Connected / Active promotion occurs within Epic 4.

**Given** a chain-config-derived Tier 1 check (e.g. `block size ≤ MAX_BLOCK_SIZE`)
**When** the FR56 stub reports `is_durable_locked() == true`
**Then** the check is evaluated against the stub's fixed-value configuration; the FR8 tentative-vs-locked gating (which defers such checks while the config is only tentatively loaded) is framed here but driven by Epic 5. *(Tagged Epic 5 / FR8.)*

### Story 4.3: Deterministic Block-Intake Classification Surface, Out-of-Window & Chain-Config Silent-Discard

As a blockchain-module developer,
I want the single-outcome `ReceiveBlockOutcome` intake API that deterministically classifies every submitted block, plus the FR60 out-of-snake-chain-window discard and the FR17 chain-config silent-discard,
So that callers (the radio layer per FR61) receive exactly one classification per block with no descriptive payload, independent of transport origin (FR10).

**Acceptance Criteria:**

**Given** `intake.rs` (architecture §3.2 / §13)
**When** a block is submitted through the intake surface
**Then** the module returns **exactly one** `ReceiveBlockOutcome` variant (single-outcome scheduling-pull, AR4): `AcceptedSilently` (FR16 storage-only), `DuplicateKnown` (FR11 `Already-known`), or `Rejected(RejectReason)` (FR16 exact evidence / FR60 out-of-window), with the `AcceptedAndSend*` addendum variants declared (Story 4.4 populates `AcceptedAndSendParentRecoveryRequest`).

**Given** identical block bytes against identical authoritative state
**When** the block is submitted twice
**Then** the classification is identical and **does not depend on transport origin** (radio layer vs. local interface); the response carries only the outcome — no parent-missing reason, no validation stage, no log reference, and no rejection detail beyond the `RejectReason` discriminant (FR10 minimal-response convention).

**Given** a block whose `(sequence, block_hash)` is already in the tree (Story 4.1 index)
**When** it is classified
**Then** the outcome is `DuplicateKnown`, and the block is neither re-stored nor advanced through FR9 (FR11).

**Given** Tier 1 passes (Story 4.2)
**When** the block is admitted
**Then** the outcome is `Accepted-new` → `AcceptedSilently` within Epic 4; the FR12 support, FR13 re-dissemination, and FR45 chained-creation addenda are produced by their owning epics (Epic 6 / Epic 7 / Epic 8), and the FR19 parent-recovery addendum by Story 4.4.

**Given** ready state with a local active chain
**When** an incoming block's sequence satisfies `S_new ≥ S_head + W` or `S_new < S_tail`
**Then** it is classified Out-of-Snake-Chain-Window → `Rejected(RejectReason::OutOfWindow)`, not stored and not added to the tree (FR60); the forward case (`S_new ≥ S_head + W`) additionally emits the structured `long-disconnect-detected` log (FR64) identifying `S_new`, the incoming block hash, and the local `(S_tail, S_head)`.

**Given** collecting state (no active chain; `S_head` / `S_tail` undefined)
**When** blocks are classified
**Then** the FR60 window check and the `long-disconnect-detected` log are **suppressed**, and the FR10 outcome set reduces to {Accepted-new, Already-known, Invalid-evidence} — every received block enters staged validation at Stored regardless of sequence.

**Given** the chain-config durably locked (FR56 stub `is_durable_locked() == true`)
**When** a chain-config block (`payload_type=3`) arrives whose content differs byte-for-byte from the locked configuration
**Then** it is silently discarded (FR17): not stored, not added to the tree, not advanced through FR9, classified as Invalid-evidence, and a structured `chain-config-mismatch-discarded` log (FR64) carrying the discarded block's hash, declared sequence, and creator id is emitted.

**Given** the std-host test harness (AR16)
**When** the same block submission sequence is replayed against the same authoritative state
**Then** the classifications are byte-for-byte reproducible (FR63), validating the determinism guarantee; transaction-submission classification (`ReceiveTransactionOutcome` / FR14) is out of scope here and owned by Epic 7.

### Story 4.4: chain_heads Tip-Tracking, Parent-Recovery Scheduling & Bounded Eviction

As a blockchain-module developer,
I want the FR19 `chain_heads` table that indexes every block-tree tip with parent-recovery scheduling and bounded eviction, wired into the Story 4.3 admission path,
So that missing-parent ancestry is recovered deterministically within bounded resources and branch tips are tracked for the FR20 / FR21 / FR23 consumers (FR19, FR20).

**Acceptance Criteria:**

**Given** `chain_heads.rs` (architecture §6.3 / §13)
**When** the table is implemented and wired into the Story 4.3 admission path (FR19 mutation event (i))
**Then** it is a fixed-capacity `[ChainHeadEntry; MAX_BRANCH_COUNT]` (AR9, `chain_heads_max_capacity = 40`) indexing every tip (a block whose hash is no other retained block's parent reference) regardless of FR9 status, each entry carrying `head_idx`, `tail_or_connection_idx` (Stored → tail-point / Connected/Active → connection-point), `last_request_timestamp`, `branch_value` (present but **unpopulated** — FR21 = Epic 6), and `flags` (status).

**Given** a Stored head whose tail-point's parent is missing
**When** the parent-recovery scheduler ticks (surfaced as an *exact* `NextCall::At` next-eligible deadline per AR4 / FR46 — the fixed `parent_recovery_global_tick_interval` was removed 2026-07-12 in Story 4.4, superseded by exact-deadline scheduling)
**Then** it selects the head whose `last_request_timestamp + parent_recovery_per_head_retry_interval ≤ now()` with the smallest `last_request_timestamp` (ties broken by smallest `head_sequence`, then smallest `head_block_id` as a big-endian unsigned integer — FR63), emits **at most one** parent-recovery request per tick via `AcceptedAndSendParentRecoveryRequest(ParentRecoveryRequest)` carrying the tail-point's missing-parent hash and claimed parent sequence (`tail_point.sequence − 1`), and updates that head's `last_request_timestamp = now()`.

**Given** no Stored head's per-head retry window has elapsed
**When** a scheduler tick fires
**Then** no request is emitted and the scheduler reports its next `NextCall` deadline (no spurious emission).

**Given** a new block admitted via FR9 Tier 1 (Story 4.2)
**When** chain_heads mutation event (i) runs
**Then** if it extends an existing head (parent resolves to a `head_block_id`) that head advances to the new block with `head_ref_count` set and caches recomputed; if it forks (parent resolves to a non-head block) a new entry is created with `head_ref_count = 1`; if its parent does not resolve a new **Stored** entry is created with this block as both head and tail-point and `last_request_timestamp = 0`.

**Given** an incoming block X that resolves a Stored head H's missing tail-point parent
**When** X is admitted (mutation event (ii))
**Then** the back-walk along X's parent chain increments each visited block's `head_ref_count`, terminating at H's new (deeper) tail-point or upon entering another head's ancestry — H transitions to **Connected** when the connection point lies on the current active chain (tail-point cache cleared, connection-point populated, `last_request_timestamp` removed) or stays Stored merged onto the shared tail-point; the walk length is bounded by the `snake_chain` window.

**Given** admitting a new entry would make `chain_heads.count > chain_heads_max_capacity`
**When** eviction runs
**Then** it evicts the **non-active** entry (`head_block_id ≠ active_chain_head_id`) with the smallest `head_sequence` (tie → smallest `head_block_id` big-endian, FR63), back-walking from the evicted head and decrementing `head_ref_count`; a block reaching count 0 is deleted from durable storage and the tree, a block with count > 0 is shared and terminates the walk (an authorized deletion path complementing FR16 / FR17; FR5 / FR57 tagged to Epic 5 / Epic 9).

**Given** bootstrap with an empty block-tree
**When** the first block is admitted
**Then** chain_heads stays empty until that admission (no parent-recovery requests emitted); a genesis block (sequence 0, no parent) creates a `connected = true` head and sets `active_chain_head_id`; a non-genesis first block creates a Stored head with `last_request_timestamp = 0` so the next tick schedules the initial parent-recovery request.

**Given** the FR23 chain-switch (mutation event (iii)) and FR5 deletion (event (iv)) updates
**When** the chain_heads contract is defined
**Then** those two mutation events — `is_on_active_chain` flips, `connected` / connection-point recomputation, Connected→Stored demotion, and `branch_value` maintenance — are **specified but driven by Epic 6 (FR23)** and **Epic 5 (FR5)** respectively, while `head_ref_count` is structural and explicitly unaffected by chain-switch (FR19 / FR20); a fixed-seed std-host replay test (AR16 / FR63) confirms the scheduling and eviction tie-breaks are reproducible.

## Epic 5: Lifecycle & Startup — Collecting, Dominant-Chain Acquisition, Reconstruction & Ready

Bring the chain to life. This epic implements the `lifecycle.rs` state machine and the startup spine: a node that joins an existing network enters **Collecting** as a pure receiver (FR1), accumulates blocks through the Epic 4 intake pipeline until the FR2 dominant-chain stopping condition is satisfied, then runs the FR3 **processing pass** — a single forward-traversal reconstruction that derives every piece of active-chain-derived state (roster, public-key mapping, balances, accumulated-vote, creator order, UTXO spent-bits, snake_chain bookkeeping) — validates the reconstructed candidate against the full FR6 invariant set, and on success transitions to **Ready** (FR4). On validation failure it performs the FR5 atomic recovery (working-set rollback, bounded deletion-and-reversion back to Collecting). The chain-config commitment phases (FR7 content-signature gate, FR8 tentative load and durable set-once lock) and the FR59 restart-from-durable-storage equivalence close the lifecycle.

Scope discipline: the FR3 processing pass **introduces** the `node_info.rs` SoA projection (public keys, balances, seed sources, `max_known_node_id`) and the transaction-application / crediting arithmetic *only to the extent needed to reconstruct and validate a candidate chain in a batch / bootstrap pass*. The **steady-state ready-mode incremental maintenance** of that projection (FR35), its **queryable surface and cache contract** (FR34), and the **canonical fee / reward crediting-rule definition** (FR36) are owned by Epic 7 and build *on* this projection — a deliberate, transparent ordering so Epic 5 is not blocked on Epic 7. Symmetrically, the forward-replay reconstruct loop built here (FR3) is the shared primitive reused by Epic 6 for FR23 chain-switch reconciliation (`reconciliation.rs`). FR7 / FR8 no longer lean on a stub: this epic also builds the configuration subsystem they commit to — the `moonblokz-vm` execution engine (Story 5.6), the `moonblokz-configuration` crate with the shared parameter registry and the chain-config payload envelope (Story 5.7), and the blockchain-side migration that retires the AR14 fixed-value stub (Story 5.8) — after which the commitment lifecycle (Story 5.9) drives real state, and the active-chain window length becomes chain configuration bounded by a compile-time capacity (Story 5.11). The Epic-4-deferred FR9 **Tier 3 Active-promotion driver** is delivered here (the Stored→Active atomic flip at the Ready transition); FR5 also realizes the chain_heads mutation event (iv) tagged forward by Story 4.4.

*FRs covered: FR1, FR2, FR3, FR4, FR5, FR6, FR7, FR8, FR56\*, FR59. Relevant ARs: AR3 (module decomposition — `lifecycle.rs`, `reconciliation.rs`, `node_info.rs`, `snake_chain.rs`, `branch_value.rs`), AR4 (single-outcome scheduling-pull — `InitOutcome`, `TickOutcome`, `NextCall`), AR6 (init constructors — `initialize_join`, `initialize_from_storage`), AR9 (const-generics — `MAX_NODES=1000`, `SNAKE_CHAIN_LENGTH_MAX=500` as a capacity per Story 5.11), AR11 (PRNG — deterministic selection / tie-breaks), AR13 (`CryptoTrait` — content-signature verification), AR14 (`ChainConfigTrait` — the real `moonblokz-configuration` implementation lands in Story 5.7 and the AR14 fixed-value stub is retired in Story 5.8), AR16 (std-host harness). Relevant NFRs: NFR1 (bounded memory — `NodeInfo` SoA projection ~ MAX_NODES-scaled), NFR5 (deterministic reconstruction), NFR18 (deterministic selection / recovery tie-breaks). (\* FR56: Stories 5.6–5.8 deliver it in full — the mini-VM in `moonblokz-vm`, and parameter resolution, code-baked defaults, accessors (argument-less since Story 5.12) and configuration-content acceptance in `moonblokz-configuration`, per `moonblokz-info/moonblokz-configuration-specification.md`. Only the governance change path stays out of scope, because configuration is locked for the lifetime of the chain and no runtime change mechanism exists.)*

### Story 5.1: Lifecycle State Machine, Init Paths & Collecting-State Not-Ready Gating

As a blockchain-module developer,
I want the three-phase lifecycle state machine with its init entry-points and the collecting-state "not ready" gating that suppresses every ready-only behavior,
So that a freshly joined node behaves as a disciplined pure receiver — accepting and tree-tracking blocks but emitting nothing that presupposes a validated chain — until the processing pass legitimately promotes it to Ready (FR1, FR4).

**Acceptance Criteria:**

**Given** the `moonblokz-blockchain` crate and the Epic 4 intake pipeline
**When** `lifecycle.rs` is implemented (architecture §13, `lifecycle_phase: LifecyclePhase` — a 1-byte `u8` enum)
**Then** it defines the three phases **Collecting**, **Processing**, **Ready** with the only legal transitions being Collecting→Processing (FR2 stopping condition met), Processing→Ready (FR6 validation passed, FR4), and Processing→Collecting (FR5 recovery); there is **no** direct Collecting→Ready edge.

**Given** a node joining an existing network via `initialize_join(...)` (AR6)
**When** the constructor runs
**Then** it sets `lifecycle_phase = Collecting`, returns `InitOutcome::StartedCollecting`, and the node holds no validated active-chain projection (the `node_info` SoA is empty / unseeded).

**Given** a node in Collecting state
**When** any ready-only behavior is requested
**Then** it is gated as **not ready** — block-retrieval queries (FR42), transaction-state queries (FR40), balance / UTXO queries (FR41), creator-role determination (FR44), the top-mempool-items exchange (FR43), transaction intake and the FR14 transaction-classification surface (FR10 for transactions), local transaction creation (FR55), and mempool replenishment (FR46) all return *(FR numbers corrected 2026-10-12 to match FR1)* a uniform not-ready indication rather than operating on absent state.

**Given** the same Collecting node
**When** block-level reception and recovery run
**Then** the FR9 / FR10 / FR16 **block** intake path and the FR19 `chain_heads` parent-recovery scheduler remain **fully active** (a collecting node must keep pulling parents to ever satisfy FR2); every admitted block is **Stored** per the Epic 4 collecting rule, and no Tier 2 / Tier 3 promotion is attempted.

**Given** the AR4 scheduling-pull contract
**When** the bridge polls `on_tick(...)` while Collecting
**Then** the lifecycle participates in the single-outcome / `NextCall` cadence (e.g. `NextCall::At(...)` for the next scheduled parent-recovery request, `NextCall::Idle` when nothing is pending), exactly as Epic 4 established, with no ready-only outcome variant ever produced in this phase.

### Story 5.2: Dominant-Chain Acquisition — FR2 Stopping Conditions & Candidate Selection

As a blockchain-module developer,
I want the deterministic FR2 stopping-condition evaluation that decides, after each collecting-phase admission, whether a sufficient dominant chain has been acquired and selects the single candidate tip to process,
So that the Collecting→Processing transition fires exactly when (and only when) the node holds enough of the network's history to attempt a reconstruction, with a fully reproducible candidate choice (FR2).

**Acceptance Criteria:**

**Given** the Epic 4 block-tree and `chain_heads` after a collecting-phase admission
**When** the FR2 stopping condition is evaluated (architecture Algorithm 2A)
**Then** a head qualifies as a processing candidate only if its branch forms a **continuous segment** (every parent link resolved from the tip back to either genesis or the start of the retained window) **and** that segment is either **genesis-anchored** (reaches sequence 0) **or** at least the active-chain length `W` (`SNAKE_CHAIN_LENGTH`) long — the two acquisition conditions of FR2.

**Given** one or more qualifying candidate heads
**When** the dominant candidate is selected
**Then** selection takes the candidate with the **highest tip sequence**; ties break deterministically by (a) larger serialized tip block size, then (b) lower creator node id, then (c) lowest tip hash compared big-endian (FR2 / NFR18) — and `branch_value` (FR21) is explicitly **not** a collecting-phase selection criterion (it governs ready-mode active-branch selection in Epic 6).

**Given** no head yet satisfies the continuous-segment + length/genesis condition
**When** the stopping condition is evaluated
**Then** the node remains in Collecting, emits no transition, and continues parent-recovery scheduling (FR1) — the evaluation is side-effect-free with respect to the tree.

**Given** a satisfied stopping condition with a selected candidate tip
**When** the transition is taken
**Then** `lifecycle_phase` moves Collecting→Processing carrying the selected candidate tip identity into the FR3 pass (Story 5.3), and this hand-off is the sole trigger for reconstruction.

**Given** a fixed input block-set replayed under AR16
**When** FR2 evaluation and candidate selection run
**Then** the same candidate tip is chosen on every run regardless of block arrival order or transport origin (FR63 / NFR5 / NFR18 determinism).

### Story 5.3: Processing-Pass Forward State Reconstruction (FR3)

As a blockchain-module developer,
I want the FR3 processing pass that walks the selected candidate chain forward from its anchor and derives the complete active-chain projection,
So that the node materializes every piece of state required to validate the chain and operate in Ready mode — roster, key mapping, balances, accumulated vote, creator order, UTXO spent-bits, and snake_chain bookkeeping — in one deterministic batch reconstruction (FR3).

**Acceptance Criteria:**

**Given** the Processing phase entered with a selected candidate tip (Story 5.2)
**When** the candidate chain is established (architecture Algorithm 2B)
**Then** a backward mark from the tip identifies the exact ordered set of candidate-chain blocks, the candidate's chain-config block is preloaded (feeding the FR8 tentative-config phase, Story 5.9), and the traversal then proceeds strictly **forward** from the anchor.

**Given** the forward traversal over the candidate blocks
**When** each block is applied
**Then** it incrementally derives, into the `node_info.rs` SoA projection and co-located block-tree state: the **node roster and public-key mapping**, per-node **balances** (applying each transaction's inputs/outputs), **accumulated vote** via the Epic 3 `VoteEngine.apply_block` (including FR37 interest), **creator order** (FR38), per-block **UTXO spent-bits** (ADR-016), and **snake_chain** window bookkeeping — establishing this projection as the shared substrate that Epic 7 later maintains incrementally in Ready mode (FR35).

**Given** node registration and the FR50 seed-source rule
**When** a node first appears during reconstruction
**Then** its `seed_source_idx` is set per the per-node seed rule (earliest balance-block entry, else its registration transaction), and `max_known_node_id` is initialized to the max node id of the earliest balance block, or **0** when no balance block is present (FR54(h) watermark rule).

**Given** the pre-seed zone of the candidate chain (blocks before the node's own join point)
**When** those blocks are traversed
**Then** they are auto-accepted as historical context for projection-building (the node trusts the dominant chain it acquired) without being re-subjected to creation-time gating, while still contributing to the derived projection.

**Given** the processing pass is interrupted or re-entered
**When** reconstruction is considered
**Then** the pass is **not resumable** — it is a single atomic batch over the candidate; a re-entry restarts the derivation from a clean working set (no partial-projection persistence), preserving determinism (NFR5).

**Given** the same candidate chain replayed under AR16
**When** the FR3 pass runs
**Then** the derived projection (balances, roster, vote totals, spent-bits, snake_chain state) is byte-for-byte identical across runs (FR63 / NFR5).

### Story 5.4: Full-Chain Validation Invariants & the Ready Transition (FR6, FR4)

As a blockchain-module developer,
I want the FR6 full-chain validation that checks the reconstructed candidate against every block-, transaction-, approval-, vote-, creator-, and chain-config-level invariant, and the FR4 promotion to Ready on success,
So that a node only ever serves and extends a chain it has independently proven valid in its entirety, and the Epic-4-deferred Tier 3 Active promotion is finally driven (FR6, FR4).

**Acceptance Criteria:**

**Given** the projection derived by the FR3 pass (Story 5.3)
**When** FR6 validation runs (architecture Algorithm 13)
**Then** it enforces the **block-level** invariants (sequence continuity, parent linkage, hash integrity, size bounds) and the **transaction-level** invariants (signature validity via the AR13 `CryptoTrait`, sum(inputs) ≥ sum(outputs), no double-spend against the derived UTXO spent-bits, valid key mapping) across the whole candidate.

**Given** approval-evidence blocks and vote / creator state on the candidate
**When** validation continues
**Then** it enforces the **approval-evidence-block** invariants, the **vote** invariants (sufficient accumulated support, no self-vote except the genesis exceptions), and the **creator-order** invariants (FR38) — with the documented genesis block #0 exceptions applied.

**Given** the candidate's chain-config commitment
**When** chain-config compliance is checked
**Then** the candidate is validated against the chain-config the configuration module reports as durable-locked, feeding the FR7 / FR8 commitment gate in Story 5.9; **snake_chain length preservation is not in scope here** because FR2 selects a candidate of exactly window length `W`.

**Given** all FR6 invariants pass
**When** the Ready transition is taken (FR4)
**Then** `lifecycle_phase` moves Processing→Ready, the candidate-chain blocks are atomically promoted **Stored→Active** (delivering the Epic-4-deferred FR9 **Tier 3 Active-promotion driver**, with `is_on_active_chain` set and `active_chain_head_id` established), and the FR40-series ready-only query / command surface becomes live.

**Given** any FR6 invariant fails
**When** validation aborts
**Then** no promotion occurs, the offending-block identity (earliest violated invariant) is captured, and control passes to the FR5 atomic-recovery path (Story 5.5) — Ready is never entered on a partially-valid or invalid candidate.

### Story 5.5: Atomic Recovery — Working-Set Rollback & Bounded Deletion-and-Reversion (FR5)

As a blockchain-module developer,
I want the FR5 atomic recovery that, when validation fails, discards the in-flight projection, deletes the offending block and its transitive descendants, and reverts the node to Collecting to re-acquire,
So that a failed reconstruction can never leave a node in a half-validated state and the node deterministically retries from a clean, smaller block-set (FR5).

**Acceptance Criteria:**

**Given** an FR6 validation failure with a captured offending-block identity (Story 5.4)
**When** recovery begins
**Then** the entire FR3 working-set projection (derived balances, roster, vote totals, spent-bits, snake_chain bookkeeping) is **rolled back / discarded** so no partial derived state survives the failed pass (atomicity).

**Given** the offending block
**When** the deletion target is chosen
**Then** it is the block carrying the **earliest violated invariant**; when no single offending block is identifiable, the fallback target is the **candidate head** itself — and the chosen block plus **all its transitive descendants** in the tree are deleted (a durable-deletion path that complements the Epic 4 eviction; FR5 durable deletion is forward progress, not a contradiction of FR16/FR17).

**Given** the deletions
**When** the tree and `chain_heads` are updated
**Then** the FR19 `chain_heads` mutation **event (iv)** tagged forward by Story 4.4 is realized — `head_ref_count` unwinding, head removal / recomputation, and `active_chain_head_id` clearing — and deletion is **bounded** (it cannot cascade beyond the retained window).

**Given** the post-deletion tree
**When** recovery completes
**Then** `lifecycle_phase` reverts Processing→Collecting and the FR2 stopping condition (Story 5.2) is **re-evaluated** against the now-smaller block-set, so the node either selects a new candidate or resumes pure-receiver collecting (FR1) until one qualifies.

**Given** the same failing candidate replayed under AR16
**When** recovery runs
**Then** the deleted set, the reverted phase, and the subsequent FR2 re-selection are identical across runs (FR63 / NFR5 / NFR18).

### Story 5.6: `moonblokz-vm` — Bytecode Execution Engine & Host-Side Toolchain (FR56 mini-VM)

As a blockchain-module developer,
I want a self-contained `moonblokz-vm` crate implementing the specified stack machine — instruction set, fuel accounting, trap model and host seam — together with its assembler and disassembler,
So that chain-configurable parameters can be *computed* rather than only stored, on an engine that depends on no MoonBlokz crate and interprets none of the identifiers it passes, and can therefore be verified in isolation and reused by the post-MVP smart-contract system (FR56).

**Acceptance Criteria:**

**Given** the instruction set of `moonblokz-info/moonblokz-configuration-specification.md` §7.2
**When** the crate decodes a program
**Then** the opcode map is implemented exactly as specified — aligned 16-byte groups, `0x00` permanently unallocated so a zero-filled buffer traps on its first instruction, and every reserved byte undefined — instructions are variable-length with little-endian immediates, there is no program header, and a program is at most 255 bytes because the TLV framing that carries it says so.

**Given** a program performing arithmetic
**When** any arithmetic instruction executes
**Then** it operates on unsigned `u64` with **saturating** overflow and underflow, division and modulo by zero yield `0`, and a shift of 64 or more yields `0` — so **every arithmetic instruction is total** and no operand combination can trap.

**Given** an execution that cannot complete
**When** the VM terminates
**Then** it returns a typed `VmOutcome::{Completed(u64), Trapped(TrapReason), OutOfFuel}` and applies **no policy of its own** — fuel exhaustion, stack overflow / underflow, nesting-depth excess, an undefined opcode, a truncated instruction, control flow leaving the program, an out-of-range operand index and an unresolved host call are all reported, and what to do about them belongs to the caller.

**Given** the consensus-critical nature of the budget
**When** fuel is charged
**Then** it is charged **per instruction from a cost table** (uniform at one unit today) rather than hard-coded at one per instruction, and one budget serves an entire invocation — a nested `GETCONFIG` evaluation draws from its caller's remaining fuel, so composing sub-evaluations cannot evade the bound.

**Given** a host-backed instruction
**When** `GETCONFIG` executes
**Then** it is dispatched through the single general entry point `VmHost::call(func_id, selector, args, fuel)` with `HOST_RESOLVE_CONFIG = 0`, so a later host capability is a new identifier rather than a new trait method — and the crate itself never learns what a parameter means. The selector travels beside the arguments rather than inside them (ratified 2026-08-16, specification §7.4), and the constant was renamed from `HOST_RESOLVE_PARAMETER` with the `GETCONFIG` rename on 2026-08-19.

**Given** the determinism requirement
**When** the machine is implemented
**Then** two capabilities are **absent by decision**: no instruction reads the remaining fuel (which would make every program's result a function of the cost table and freeze it forever), and nothing node-local or non-deterministic is reachable — no clock, no randomness, no local quantity; local slots are zero-initialized and no instruction may read state never written.

**Given** the textual form of `moonblokz-info/moonblokz-configuration-specification.md` §7.2.4
**When** `vm-asm` and `vm-dis` run
**Then** the canonical text is exactly as specified — uppercase mnemonics, decimal immediates, explicit `PUSH_*` widths, `L0`/`L1`… labels ordered by ascending target offset — the `PUSH n` alias selects the narrowest encoding deterministically, `GETCONFIG` takes a numeric identifier (the crate knows no registry), and the round trip holds in both directions: `assemble(disassemble(bytes)) == bytes` for every accepted program.

**Given** the dependency gate of architecture §2
**When** the crate builds
**Then** it is `no_std`, no-alloc and depends on **nothing beyond `core`**; the two tools live in separate `std` packages within the repository rather than behind a library feature, because Cargo unifies features per package and a `std` tool target sharing a package with the library would pull `std` into the library's own build; `cargo tree -e normal | grep -iE 'embassy|alloc'` is empty.

### Story 5.7: `moonblokz-configuration` Crate & the Chain-Config Payload Envelope (FR56, FR7 / FR8 groundwork)

As a blockchain-module developer,
I want the chain-config payload envelope in `moonblokz-chain-types` plus a real `moonblokz-configuration` crate that owns the shared parameter registry, the code-baked defaults, the three-tier resolution and the configuration-content acceptance checks,
So that the FR7 / FR8 commitment lifecycle of Story 5.9 has a genuine configuration module to commit *to*, with parameter semantics and the structural bound checks living where FR56 puts them rather than in the blockchain (FR56, FR7, FR8).

**Acceptance Criteria:**

**Given** a `payload_type=3` block payload
**When** `moonblokz-chain-types` frames and parses it
**Then** the layout is an override set — `config_value_count: u16` (little-endian, the crate's uniform convention) followed by `config_value_count × {key_byte: u8, value_length: u8, value}` and then node #0's content-signature — the **content region** (count field plus every entry) is exposed as `content()` with the signature as `content_signature()`, the boundary is *derived* from the entry walk rather than a fixed offset, and truncation, padding, an overrunning `value_length` and a duplicate parameter identifier are all detected as malformed.

**Given** the key byte of an override entry
**When** it is decoded
**Then** bit 7 selects the value form (clear = literal, set = bytecode) and bits 0–6 carry the parameter identifier, `0x00` and `0x80` are invalid, `0xFF` is the reserved multi-byte-key escape and identifier `127` is permanently unallocated because its bytecode form would collide with that escape — leaving the usable range 1–126 — and a literal's `value_length` must equal its parameter's declared width **exactly** while a bytecode value's length is unconstrained by it.

**Given** the `ChainConfigTrait` seam that currently lives in `moonblokz-blockchain/src/chain_config.rs`
**When** the configuration module is created
**Then** the trait moves to a new `moonblokz-configuration` crate alongside its real implementation — matching the placement of `StorageTrait` (`moonblokz-storage`) and `CryptoTrait` (`moonblokz-crypto-lib`) and the separate-crate designation of architecture §2 / §11 — and the crate depends on `moonblokz-vm` (Story 5.6) for computed parameters while remaining `no_std`, no-alloc and free of `embassy` / `alloc`.

**Given** the shared parameter registry of `moonblokz-info/moonblokz-configuration-specification.md` §4
**When** the configuration module resolves a parameter
**Then** the registry is one **flat key space across every consuming subsystem** — identifiers 1–10 and 20–28 for blockchain parameters, 11–19 for the radio runtime-tuning parameters, 29 for the VM execution budget, next free 30 — it is documented as permanent wire format with dense allocation and no renumbering, and an **unallocated identifier is rejected, never skipped**, because a node that substituted its own default for an unknown parameter would validate against different values than the rest of the network.

**Given** a parameter to resolve
**When** an accessor is invoked
**Then** resolution runs three tiers — chain-config override, code-baked default, code-baked fallback literal — each with a **fresh fuel budget** so that a tier failing on exhaustion does not starve the tier below it; the accessor surface is reached through an **optional active-configuration handle** that also reports the tentative-vs-durable commitment state and borrows the module (making FR56's no-caching rule structural); and because the last tier is a plain constant, **every accessor on an obtained handle returns a value**. An **empty** override set reproduces exactly the values the retired AR14 `FixedChainConfig` stub returned.

**Given** configuration content offered for loading
**When** the configuration module evaluates acceptance (FR56)
**Then** the structural bound checks run **against the raw declared values**, where an out-of-range value is still visible, and rejection is exact evidence of invalidity per FR16. The `UTXO_UNSPENT_BITS` bound is to be pinned against the blockchain's own spent-bit width by a monomorphization-time assertion; **this story cannot carry it** — the blockchain does not depend on the configuration crate until Story 5.8, which owns the pin. Until then nothing prevents the two constants from drifting. The parameter was also widened to **two bytes** (ratified 2026-08-19) so that the bound can fail at all: at one byte a declared literal could not exceed 255, and with a 256-bit capacity no legal content could ever be refused.

> **Refined by ratified rulings during implementation (Project Lead, 2026-08-18).** The delivered design differs from the text above in four ways, and the specification's §4.5 / §6 are authoritative for all of them. **(a) Acceptance evaluates no program.** The rule that every argument-less bytecode override is evaluated once at acceptance was withdrawn: the check can never cover an argument-taking parameter and the registry will gain more of those, so a partial check in front of the total runtime fallback was judged not worth its cost. A misbehaving program fails its tier and resolution falls through to the default and then the fallback literal, identically on every node. **(b) A bound is enforced at resolution too**, on a computed value, by the same predicate — which is what lets a bounded parameter admit a program at all. **(c) The bound set grew from six to thirteen** (both floors, the `HEADER_SIZE` floor under `block_size_limit`, the percentage ceiling, both ends of `vm_fuel_limit`, the relational fee range, and the `max_aggregated_signatures` ceiling), and `required_support ≤ MAX_AGGREGATED_SIGNATURES` **left** acceptance: a per-build limit may not be enforced by fallback, so the chain declares that ceiling itself and the accessor clamps to it. **(d) Value forms follow the bound, not taste** — a per-build limit forces literal-only, and all nine radio identifiers are literal-only by rule. Five compile-time assertions enforce the rules that can be enforced at compile time. *(Superseded in part on 2026-10-09 by Story 5.12: parameters take no arguments, so the argument-related reasoning in (a) and the arity assertion no longer apply.)*

**Given** the FR8 two-phase commitment model
**When** the configuration module exposes its state surface
**Then** it provides the tentative-load, tentative-content, set-once durable-promotion, tentative-discard, durable-content and durable-lock-status operations that Story 5.9 drives — the **state** lives here per architecture §11, while the lifecycle that *decides* when to load, promote and discard remains with the blockchain — a second durable promotion is refused rather than silently re-applied, and one `MAX_PAYLOAD_SIZE` buffer plus a flag backs all three states so the crate is RAM-neutral against today's retention.

**Given** consumers of chain configuration outside the blockchain
**When** the configuration state changes
**Then** the module itself calls a **mandatory generic `ConfigChangeSink`** on every transition (tentative load, replacement on the mismatch path, durable promotion), so change notification never touches the blockchain's single-outcome scheduling-pull contract and needs no generation counter or polling; the no-op implementation used by tests and by blockchain-only configurations optimizes away entirely, and the transport that carries a radio snapshot stays on the firmware side (Epic 8+) so `embassy-sync` never enters this crate's dependency graph.

**Given** the genesis configuration must be produced off-device
**When** `config-encoder` runs
**Then** it takes parameter overrides — literal values, and assembly source for computed parameters where a parameter may be referenced as `@name` — resolves names through the registry, calls the Story 5.6 assembler as a library for bytecode entries, frames the override set, appends the node #0 content-signature, and applies the same framing and acceptance checks as the runtime, so a configuration the tool accepts is one the network accepts.

### Story 5.8: Blockchain Configuration Integration — Retiring the AR14 Fixed-Value Stub (FR56, FR54, FR17)

As a blockchain-module developer,
I want `moonblokz-blockchain` to consume the real configuration module in place of the AR14 fixed-value stub, with genesis framing and signing Block #1's payload and the FR17 gate re-keyed onto content equality,
So that every chain-config-derived parameter comes from the module FR56 assigns it to, **without changing a single lifecycle decision** (FR56, FR54, FR17).

**Acceptance Criteria:**

**Given** the new `moonblokz-configuration` crate (Story 5.7)
**When** `moonblokz-blockchain` adopts it
**Then** it gains the path-dependency and forwards the single stack-wide crypto-backend feature exactly as it does for vote / chain-types / crypto / storage, `src/chain_config.rs` is deleted, `FixedChainConfig` is retired with its constants having become the module's code-baked defaults, and all of its construction sites migrate to the real implementation — the blockchain still generic-parameterizes over `X: ChainConfigTrait` and never depends on a concrete configuration implementation.

**Given** node #0 running `process_genesis`
**When** genesis emits Block #1
**Then** the payload is framed as configuration content plus a node-#0 content-signature produced with the module's own key (at genesis that key *is* node #0's key), the content is tentatively loaded, acceptance is applied and the result is promoted to the **durable lock** per FR54, the re-genesis guard moves onto the durable-lock status, and Block #1 is wired through `StorageTrait::set_chain_configuration`.

**Given** the FR17 content-mismatch discard gate
**When** a chain-config block arrives after the lock
**Then** the comparison is against `content()` rather than the whole payload — necessary now that the payload carries a signature trailer — and the gate reads the configuration module's real durable-content and durable-lock accessors instead of the retained genesis bytes and a hard-coded `true`; post-genesis the gate fires exactly as it does today and for a joining node with no configuration it stands down exactly as it does today.

**Given** the two acceptance checks the configuration module measures against a capacity of *this* build (specification §6 checks 1 and 6)
**When** the blockchain wires the module in
**Then** it constructs it with a `BuildLimits` carrying its **own** values — the spent-bit capacity `SPENT_BITS_BYTES * 8` and the active-chain capacity — so the module holds no copy of either and there is nothing to pin (Project Lead, 2026-09-03: `BuildLimits` supersedes the copy-plus-assertion shape). Before Story 5.11 the window length *is* the capacity, so `SNAKE_CHAIN_LENGTH` is what this story passes; 5.11 changes the value passed, not the seam. The one compile-time assertion that remains is the relation the module cannot check for itself: `const { assert!(moonblokz_configuration::limits_are_expressible(OUR_LIMITS)) }`, which fails the build if a capacity is raised to the top of its parameter's declared width, where a violation would stop being expressible. **No blockchain-side value comparison is re-added** that a narrowed accessor could never fail — the bound is checked upstream on the raw declared value.

**Given** that the capacity this story now *passes* is today a hand-written literal, and the `MAX_BLOCK_UTXO_OUTPUT` const generic is wired into nothing
**When** the seam is wired
**Then** the capacity is made to **follow the const generic**, so that passing it means something: the generic becomes the spent-bit **byte** width, `BlockEntry.spent_bits` is sized `[u8; SPENT_BITS_BYTES]` directly from it, and the bit capacity is `SPENT_BITS_BYTES * 8`. An array length taken *directly* from a const generic parameter is stable Rust — only an expression over one (`N / 8`) needs `generic_const_exprs` — so the deferral recorded in `blocks.rs` and `api.rs` ("Epic 7 resolves the generic sizing question") is resolved here instead, and those comments are updated. This is behaviour-neutral at the default instantiation (32 bytes, 256 bits). It is what makes *pinning* meaningful — the constant is pinned to a width the build actually chose rather than to a second hand-written literal — and it is what lets a build choose a narrower width at all, so that the two-byte `max_block_utxo_output` of §6 item 1 has something to be refused against beyond the default 256. Epic 7 Story 7.1 keeps ownership of *using* the configured value — the "first `max_block_utxo_output` bits per block" rule — and gains no sizing work.

**Given** this story is a seam migration and not a behaviour change
**When** the gates run
**Then** the existing suite passes with **no assertion weakened or deleted** to accommodate the move, `cargo build --release` and `cargo clippy --all-targets` are clean, and the dependency-graph grep stays empty for the blockchain and for both new crates — the single intended observable difference is that Block #1's chain-config payload now carries a node-#0 content-signature.

**Given** the scope boundary
**When** the story closes
**Then** the FR7 Tier-1 content-signature gate, the join-path tentative load, the FR8 final check and durable lock at the Ready transition (Story 5.9), the FR49 window-drop replay (Story 9.2) and the chain-configured active-chain window `W` (Story 5.11) are **not** built here — they are named seams whose owning stories act on the module this story wires in.

### Story 5.9: Chain-Config Commitment — Content-Signature Gate, Tentative Load & Durable Set-Once Lock (FR7, FR8)

As a blockchain-module developer,
I want the FR7 chain-config content-signature commitment gate and the FR8 tentative-load / durable set-once lock lifecycle, driving the real configuration module of Story 5.7,
So that a node adopts a chain-config only when it is authentically node-zero-signed and structurally legal, holds it tentatively while still collecting, and locks it irrevocably exactly once at Ready — with the machinery a real config module would need fully specified (FR7, FR8).

**Acceptance Criteria:**

**Given** a chain-config block on the candidate chain
**When** the FR7 commitment gate evaluates it
**Then** it verifies the chain-config **content signature** against `node_zero_public_key` via the AR13 `CryptoTrait`, over the content region the Story 5.7 payload view exposes (since DEC-321 after the tag `"MBCFG"`) — this is an FR9 Tier-1 trust-anchor check that runs on every chain-config block irrespective of configuration state, which is precisely why the content/signature split lives in chain-types and not behind the configuration module — rejecting any config whose signature does not validate.

**Given** a signature-valid chain-config in the Collecting / Processing phases
**When** it is loaded
**Then** it is held **tentatively** (FR8 tentative phase) — usable for reconstruction and validation but not yet durable — and the configuration module's acceptance checks (Story 5.7) decide admission: a config violating any structural bound is rejected, not tentatively loaded.

**Given** a candidate that passes FR6 validation including chain-config compliance (Story 5.4)
**When** the Ready transition is taken
**Then** the chain-config is **durably set-once locked** (FR8) — the module's real `is_durable_locked()` becomes `true` and a second promotion is refused — and any subsequent attempt to load a *different* config is silently discarded per FR17 (the Epic 4 chain-config silent-discard path).

**Given** a chain-config mismatch or commitment-gate failure during processing
**When** cleanup runs
**Then** the offending config block and its transitive descendants are removed via the FR5 transitive-deletion path (Story 5.5), and the node reverts to Collecting — a config can never be partially committed.

**Given** the real configuration module wired in by Story 5.8
**When** the commitment lifecycle executes
**Then** every decision reads real state rather than a short-circuit — `is_durable_locked()` reflects an actual set-once promotion, the tentative hold is a real load into the module, and the structural bounds are the module's acceptance checks — so the lifecycle is exercised against the machinery it will run against in production, not against a stub.

### Story 5.10: Restart Equivalence — Rebuild-from-Durable-Blocks (FR59)

As a blockchain-module developer,
I want the FR59 `initialize_from_storage` restart path that rebuilds the entire in-memory state from the minimal durable footprint and re-runs the acquisition / reconstruction / validation spine,
So that a restarted node converges to a state semantically equivalent to a fresh reconstruction from the same blocks, with no reliance on persisted derived state (FR59).

**Acceptance Criteria:**

**Given** the minimal durable footprint (node id, private key, the chain-config block plus its locked flag, and the retained block-set — no derived projection persisted)
**When** `initialize_from_storage(...)` runs (AR6)
**Then** it sets `lifecycle_phase = Collecting` **unconditionally**, returns `InitOutcome::ResumedCollecting` (renamed from `ResumedProcessing` by Story 5.10, ratified 2026-09-20 — the node is in Collecting, and the arm must not claim otherwise; the old name came from a superseded design in which the phase was persisted), and rebuilds the Epic 4 block-tree, the `(sequence, block_hash)` duplicate index, the `chain_heads` table, and branch bookkeeping purely from the retained durable blocks.

**Given** the rebuilt block-tree
**When** the restart spine proceeds
**Then** it re-evaluates the FR2 stopping condition (Story 5.2), runs the FR3 processing pass (Story 5.3) and FR6 validation (Story 5.4) over the selected candidate, and transitions to **Ready** — or remains **Collecting** if no candidate yet qualifies — reusing the identical acquisition / reconstruction / validation code paths as a fresh join (no separate restart-only logic).

**Given** the mempool (Epic 2) and intake on restart
**When** rebuild executes
**Then** the mempool is **empty** (it is non-durable and not reconstructed), and block / transaction intake is **suspended** during the synchronous single-threaded rebuild — the rebuild completes before any new reception is processed.

**Given** side branches present in the retained durable blocks
**When** the tree is rebuilt
**Then** side-branch state is preserved exactly as Epic 4 retention prescribes (no silent collapse), so the restarted node's multi-branch view matches the pre-restart view modulo the non-durable derived projection.

**Given** the same durable footprint loaded by `initialize_from_storage` versus the same blocks fed to a fresh `initialize_join` under AR16
**When** both reach Ready
**Then** the resulting active chain, projection, and chain_heads are **semantically equivalent** (FR59 equivalence), and the restart pass is **not resumable** — an interrupted restart re-runs cleanly from the durable footprint (FR63 / NFR5).

### Story 5.11: Active-Chain Window Capacity Split — `SNAKE_CHAIN_LENGTH_MAX` and the Chain-Configured `W` (FR56, FR8)

As a blockchain-module developer,
I want the active-chain window length to come from chain configuration, bounded by a compile-time capacity rather than *being* a compile-time constant,
So that every node on a chain retains the same window — which is what makes agreement about what has dropped out of it possible — while a node still allocates its structures at build time (FR56, FR8).

**Acceptance Criteria:**

**Given** the const generic that today *is* the window length
**When** the capacity split is applied
**Then** `SNAKE_CHAIN_LENGTH` is renamed `SNAKE_CHAIN_LENGTH_MAX` and re-documented as the local build's **capacity**, every window-length-sized structure remains sized by it so the RAM budget is unchanged, and the rename alone changes no behaviour.

**Given** that Story 5.8 already hands the configuration module a `BuildLimits`, passing `SNAKE_CHAIN_LENGTH` for the window because before this story the length *is* the capacity
**When** the capacity split lands
**Then** the value passed becomes the renamed `SNAKE_CHAIN_LENGTH_MAX`, and **nothing else about the seam changes**: no assertion is added and none is needed, because the module holds no copy of the capacity to pin (specification §6; Project Lead, 2026-09-03, superseding the copy-plus-assertion shape this story briefly owned). Story 5.8's `limits_are_expressible` assertion already covers both capacities, so raising this one to the top of identifier 21's two-byte width fails the build.

**Given** chain configuration carrying `active_chain_length` (registry identifier 21)
**When** a chain-config is accepted
**Then** `W ≤ SNAKE_CHAIN_LENGTH_MAX` is checked as a structural bound per FR8 — a chain whose window exceeds the local capacity is exact evidence of invalidity and the node cannot participate — while a `W` below the capacity is permitted and the node simply uses the first `W` entries of each such structure, exactly as `max_block_UTXO_output ≤ UTXO_UNSPENT_BITS` already works.

**Given** the sites that today read the const generic as "the window"
**When** `W` is threaded through
**Then** every one of them — the FR60 out-of-window intake classification, the `S_tail` derivation, and the snake_chain tail-advance bookkeeping — reads the chain-configured value from the configuration module at the moment it is needed, per FR56's no-caching rule, and the const generic is left meaning capacity only.

**Given** the FR58 verification horizon, whose default is `⌊W / 10⌋`
**When** `W` becomes chain-configured
**Then** the horizon is derived from the configured `W` rather than from the capacity, remains node-level and implementation-defined per FR56, and continues to satisfy `0 ≤ H ≤ W`.

**Given** that this story deliberately changes live arithmetic
**When** it is reviewed
**Then** it is **not** held to a behaviour-neutrality bar — unlike Story 5.8 — and its tests cover the boundary explicitly: `W == SNAKE_CHAIN_LENGTH_MAX` accepted, `W == SNAKE_CHAIN_LENGTH_MAX + 1` rejected at acceptance, and a `W` well below the capacity driving out-of-window classification and tail advance at the configured length rather than the allocated one.

*Reconciled against source at implementation (Project Lead, 2026-10-08).* The `S_tail` derivation and the tail advance named above do not exist yet — they are built by Story 9.1, over the configured `W` — so "tail advance at the configured length" has nothing to test here. The FR2 active-length stopping condition is a further site that read the capacity as the window, and moves to the configured `W`; with no configuration held only genesis-anchored segments qualify. An **absent** `active_chain_length` is bounded too: acceptance measures its code-baked default against the capacity. The FR58 horizon has no consumer before Story 9.7, so the unused `VERIFICATION_HORIZON` const generic is removed rather than re-derived, and Story 9.7 derives `H` from the configured `W` at its point of use.
### Story 5.12: The Chain-Info Space — `GETCHAININFO` and the Registered-Node Count (FR56; consumes FR34)

As a blockchain-module developer,
I want a configuration program to read quantities derived from the active chain through a second host capability, starting with the registered-node count,
So that any computable parameter of any chain can follow the size of the network without the build knowing which parameter will use it, while every node that accepts a given chain computes the same value from it (FR56, FR63).

*Rewritten 2026-10-09 (Project Lead). The 2026-08-31 version was blocked on a consumer and ruled that the first identifier must not be the node-id watermark. Both are superseded: programs pull chain-info, so allocation is a product decision (specification §4.6). The circulating currency moved to Story 7.6, because it needs the UTXO values Story 7.1 introduces.*

**Acceptance Criteria:**

**Given** the VM's general host seam
**When** the second capability is introduced
**Then** `GETCHAININFO key, argc` (opcode `0x71`) dispatches `HOST_READ_CHAIN_INFO = 1` with `GETCONFIG`'s operand form, adds no nesting depth, is priced in the existing cost table, and round-trips through `vm-asm` / `vm-dis`.

**Given** that no content region can declare a chain-info value
**When** the chain-info registry is defined
**Then** it is a separate, dense, permanent identifier space with an arity per entry and no width. Identifier 1 is `registered_node_count`, arity 0, and `config-encoder` checks a `GETCHAININFO`'s identifier and arity exactly as it does a `GETCONFIG`'s.

**Given** the active-configuration handle
**When** the source is threaded in
**Then** the handle holds it as a `&dyn ChainInfoSource`, which defaults to a source that declines everything and is bound by `with_chain_info`. No accessor signature changes for the binding (the separate `registration_price` change is the AC below), and the host answers only an allocated identifier at its arity. *(A trait object, not a type parameter (review, 2026-10-09). The handle is the VM's host, so a generic handle compiled the interpreter and every accessor once per source type.)*

**Given** the availability rule of specification §4.6 rule 5
**When** the blockchain supplies the source
**Then** values are served in Ready only, at the active head's post-state for the scheduler. They are declined while Collecting or Processing and at any call site without an anchor. The source is a thin read of the FR34 watermark, bound at the FR19/FR46 parent-recovery cadence.

**Given** that `registration_price` (identifier 24) was the one parameter taking an argument — the registered-node count, which chain-info 1 now serves
**When** chain-info exists
**Then** parameters take **no arguments** at all. Which inputs a value depends on is the bytecode's decision, not the accessor's (Project Lead, 2026-10-09). The registry loses its arity, the host declines a `GETCONFIG` declaring any argument, `registration_price()` takes none, and FR56 and specification §4.5 / §4.6 / §7 are amended. The VM's `ARG` instruction stays as a general VM capability. A parameter program that uses it simply traps.

**Given** that this story adds a capability
**When** it is reviewed
**Then** content that declares no chain-info-reading program resolves byte-identically to before. Tests cover: a bound read, an unbound decline, an argc mismatch, an unallocated identifier, `GETCONFIG` and `GETCHAININFO` mixed with nested binding, a bound violation falling to the next tier, the encoder diagnostics, and the scheduler in Ready and while Collecting.

### Story 5.13: Config-Bearing FR2 Candidates — No Head Loss for a Segment Naming No Configuration (FR2, FR8, FR5)

As a blockchain-module developer,
I want FR2 to select only segments that carry a chain-config block,
So that a joining node never deletes a valid block because the segment it is collecting does not yet contain its configuration (FR2, FR8).

*Appended 2026-10-08 (Project Lead) from the Story 5.11 code review; resolves two `deferred-work.md` entries — the Story 5.9 AC3 head-loss and the Story 5.11 smaller-stray `W`. Appended rather than inserted so that nothing is renumbered.*

**Acceptance Criteria:**

**Given** a segment that is genesis-anchored or active-length-satisfying but contains no chain-config block
**When** FR2 evaluates the block-tree
**Then** the segment is not a candidate, the node remains Collecting, and no block is deleted; a later admission re-evaluates.

**Given** the same segment once a chain-config block on it is admitted
**When** FR2 evaluates
**Then** it qualifies and proceeds through FR3/FR6/FR8 exactly as before.

**Given** the check runs on every admission
**When** it is evaluated
**Then** it reads no storage — the in-memory walk over cached `payload_type` bits — and runs only for a segment that would otherwise be selected.

**Given** the FR8 final check's `MissingChainConfigBlock` verdict
**When** the acquisition loop runs
**Then** it is no longer reachable from FR2-selected candidates, and it remains the pass's guard for direct callers.

**Given** the PRD
**When** the story closes
**Then** FR2 states the chain-config precondition in both mirrors, and the FR3 / FR8 missing-config rollback sentences note that FR2 now excludes the case.

## Epic 6: Active-Branch Selection, Chain-Switch & Deviance Reconciliation

Let the module pick and switch the authoritative branch correctly, and resolve the rare-but-time-critical deviance event. Two arcs: **branch selection / switching** — FR21 branch-value computation that finally populates the `branch_value` field Epic 4 reserved on every Connected/Active `chain_heads` entry, FR22 local re-evaluation that triggers a switch only when a non-active head's value can have risen, and the FR23 / FR24 / FR39 reversible chain-switch reconciliation (a block-by-block backward-rollback / forward-replay walk over every derived projection that can never leak a partial blend of pre-/post-switch state), all as the FR25 first-class observable paths; and **deviance resolution** — the FR12 ADR-015 deterministic subgroup-selection and endorsement-eligibility surface that emits support messages, the FR26 support-message intake / classification / relay dissemination usable in every lifecycle state, the FR27 proposer-side accumulation into a threshold-backed approval evidence block, the FR28 two-stage deviation scoring, and the FR29 replay-precedence pacing on the deviation-bearing branch.

Scope discipline: this epic **drives** the Epic-4-deferred FR9 `chain_heads` mutation **event (iii)** (chain-switch — `is_on_active_chain` flips, `connected` / connection-point recomputation; no Connected→Stored demotion arises, Story 5.5 ruling), completing the pair whose event (iv) Epic 5 delivered. Four cross-epic seams are framed-but-tagged here so nothing is built out of order: (a) the **mempool projection step** inside the FR23 walk is framed as one reversible-projection slot (backward-add / forward-remove ordering + previously-confirmed-transaction survival), but the actual mempool-drive operations (FR32) are owned by **Epic 7**, which wires into this seam; (b) there is no deep-zone full-reconstruction branch (DEC-159, 2026-10-22): every chain switch is the in-place walk, and FR58's switch bound with the chain-configured `H` is owned by **Epic 9** (Story 9.7) — Epic 6 implements the walk only (reconciled 2026-10-09, rescoped 2026-10-22); (c) the deviation-block / evidence-block / replay-block **creation and emission mechanics** (FR45 header construction, FR46 timer) are owned by **Epic 8**, and the essential-state **replay blocks themselves** (FR49 / FR50 / FR51) by **Epic 9** — Epic 6 supplies the *acceptance / scoring* (FR28), the *evidence-block assembly* (FR27), and the *precedence + pacing rule* (FR29); (d) the ready-state balance / vote **incremental maintenance** (FR35 / FR36) that a deviation block rides when accepted is owned by **Epic 7**, building on the Epic 5 reconstruction logic. FR21's per-block value for an evidence block reads the block's `supporter_vote_sum` payload field. **Reconciled 2026-10-09: that field is NOT present in chain-types** — only the `PAYLOAD_TYPE_APPROVAL = 4` code exists and `content_length` accepts only an all-zero approval payload (`moonblokz-chain-types/src/block.rs:72, 259-283`). The approval payload wire format is defined inside Epic 6 (open decision E6-1 below); its closed-form derivation is FR12 (6.4) and its authoritative validation FR9 Tier 3. **Corrected 2026-11-19 (Story 6.7 create-story):** the "NOT present" note is stale since Story 6.6 — chain-types frames the whole DEC-195 payload (`ApprovalView`, `approval_content_len`, `approval_fixed_size`), with `deviation_sequence()` as its only reader; Story 6.7 adds the `supporter_vote_sum` reader and the others, and FR21's value arm counts the claimed sum, clamped at `VALUE_CAP` (DEC-259, DEC-264).

*FRs covered: FR12, FR21, FR22, FR23, FR24, FR25, FR26, FR27, FR28, FR29, FR39; FR68 / FR59 signing-key boundary (Story 6.9); FR6 / FR9 approval-evidence validation (Story 6.7); FR58 horizon retention and the FR2 / FR3 `W + H` readiness (Story 6.14, DEC-204); FR54 received-genesis checks (Story 6.10); FR70 twin prevention, detection and hold (Story 6.12); FR71, FR72 twin fact block, approval-round validation and penalty (Story 6.13; DEC-276..282, superseding the twin vote and verdict). Relevant ARs: AR3 (module decomposition — `branch_value.rs`, `reconciliation.rs`, `approval.rs`, `creator.rs`), AR4 (single-outcome scheduling-pull — `ReceiveBlockOutcome::AcceptedAndSendSupport(SupportMessage)` (owned, DEC-215), `ReceiveSupportOutcome::{Accepted, Rejected}`), AR9 (const-generics — `MAX_BRANCH_COUNT=40`; `MAX_AGGREGATED_SIGNATURES=50` is **not** a `Blockchain` generic but a `moonblokz-crypto-lib` constant; chain-config `required_support` (ID 10, literal-only) is refused at acceptance above it — 2026-10-12 decision, Story 6.4), AR11 (PRNG — grind-resistant subgroup seed, deterministic tie-breaks), AR13 (`CryptoTrait` — supporter `multi_sign` / verification and **one-shot** `aggregate_signatures` at threshold; the crypto lib has no incremental aggregation and Schnorr cannot have one), AR14 (chain-config delegation through `moonblokz-configuration`'s `ChainConfigTrait` — the fixed stub was retired in Story 5.8; parameters `REQUIRED_SUPPORT` (ID 10) and `DEVIATION_REPLAY_INSERTION_DELAY_MS` (ID 27) via `active_configuration().with_chain_info(..)`), AR16 (std-host harness). Relevant NFRs: NFR1 (bounded memory — accumulator working set bounded by `required_support` retained signatures (≈3.4 KB for Schnorr at 50, open decision E6-4), fixed-size FIFO relay-dedupe cache, DEC-231), NFR5 (deterministic reconstruction; also the determinism of selection and tie-breaks, with FR63).*

#### Epic-start reconciliation (2026-10-09)

Run per Epic 5 retro Decision 3 before the first create-story of the epic (Story 9.1 moved ahead of the epic, retro Decision 1). Every story's ACs were checked against the PRD FRs and the source on `main` (blockchain `1496b76`). Per-story corrections are recorded in a **Reconciliation notes** block under each story; where a note and the original AC disagree, **the note wins**. Deferred-work owners are recorded in `deferred-work.md` → *Owner triage — Epic 6 reconciliation pass*.

**Ratified by the Project Lead (2026-10-09):**

- **R1 — The Ready-state forward-extension driver is a new Story 6.0 that opens the epic.** No code validates a new child of the active head, promotes it to Active and advances `active_chain_head_idx` (in Ready `receive_block` only admits at Stored; the chain_heads EXTEND step moves the head entry but not `active_chain_head_idx`, `chain_heads.rs:343-349`). 9.1's binding, 6.1's events (i)/(iii), 6.2's triggers and the Epic 7/8 "same acceptance path" all assume it. Order: **9.1 → 6.0 → 6.1 → …**.
- **R2 — Tail drop clears `is_on_active_chain` and releases the dropped block in Story 9.1** (below-tail retention `R` is a code constant, 0 until Story 9.7 derives it from `H`), including the surviving-child `parent_ref` unlink (deferred-work D41) and its `missing_parent_hash` (D39). This reopens the Story 5.5 premise that Connected→Stored demotion is unreachable: a side head whose fork point falls below `S_tail` loses its anchor (Story 9.1 owns that case; eviction FR57 / 9.6, reclamation 9.7).
- **R3 — Durable resurrection of lazily-deleted blocks after a restart is accepted (deferred-work D13, won't-do).** The release is the ordinary lazy `BlockTable::delete` (slot `i` ⟷ storage slot `i`, overwritten by the next `save_block`). A restart re-derives the window and releases again; invalid blocks are caught by re-validation.

**Open decisions — to be ratified at the owning story's create-story (recommendations from the reconciliation pass):**

| ID | Decision | Owner | Recommendation |
|---|---|---|---|
| E6-1 | Approval payload wire format + `content_length` approval arm (deferred-work: 5.10 padding bit-flip, `content_length` covers every type) | 6.6 (format, builder) / 6.7 (value accessor; DEC-143, Story 6.1 D2) | LE: `supporter_vote_sum u64 ‖ deviation_sequence u32 ‖ n u8 ‖ supporter_ids n×u32 (strictly ascending) ‖ AggregatedSignature::serialize`; `content_length` structural; aggregate in ascending-id order. Schnorr n=50 → 1969 B ≤ 2016. **Decided (O-001 → DEC-195; 6.6 D7, D8; DEC-241, DEC-242):** the id list is superseded by DEC-195's signer bitmap over subgroup ranks, LSB-first, and `late_count u16`; `content_length` frames it structurally (closes D52). |
| E6-2 | What a support message signs + its radio wire format (FR26 then said "signature over `deviation_block_sequence`", FR12 the `(proposer, seq, hash)` tuple; radio `Support` 0x09 has no hash / proposer) | 6.4 / 6.5 | Decided (DEC-187, encoding DEC-218): sign `"MBSUP" ‖ proposer u32 ‖ deviation_sequence u32 ‖ deviation_block_hash[32]`; radio `Support` = existing 13 B header + proposer + hash + `MultiSignature` = 113 B, one packet; amend FR26 + KB radio doc. **Amended at 6.5 (D1, D6; DEC-229, DEC-234):** the FR26 body is the radio message's hop-invariant bytes `[5..len)` (`deviation_sequence ‖ supporter ‖ proposer ‖ hash ‖ signature`, LE), parsed by the blockchain's `SupportView::from_bytes`; 97 B with BLS; the radio wait pool matches `Support` by full equality. |
| E6-3 | Chain-info binding for `required_support` / replay delay while chain-info is a per-node snapshot until 7.2 | 6.4 / 6.6 | Decided (DEC-197): `required_support` is literal-only and binds to no chain state; `A'`, `r_eff`, `m` and the seed are fixed at `p − 1`; the replay delay is local pacing read at the active head's post-state. |
| E6-4 | Accumulator memory: Schnorr has no incremental aggregation → retain ≤ `required_support` `MultiSignature`s (≈3.4 KB at 50) | 6.6 | Accept, correct architecture §6.5 and the KB size table (BLS aggregate 50 B, Schnorr 34+32·n). **Decided (O-004 → DEC-195; sized at 6.6 D2, DEC-236):** the subgroup computed once at open, exactly `r_eff` serialized supports, one per rank, aggregated at build time: about 3 686 B with Schnorr (2 886 / 5 286 B with `bls-min-sig` / `bls-min-pk`). |
| E6-5 | Non-conflict record bound (FR12) | 6.4 | Decided (DEC-198): non-durable ring of 16 × 13 B `(kind, proposer or c, seq, crc32(hash))`, shared with FR71 twin votes; resolved entries dropped first, abstain when all are live; after a restart no support at or below the ready-entry head; residual recorded under AR-002. **Amended at 6.4 (D8, DEC-219):** the key is the hash's first 4 bytes; "resolved" is `s ≤ F`, one monotone support floor that is also the restart floor; the ring is never cleared; a full ring reuses a live support entry with the same `p` and another proposer before abstaining. |
| E6-6 | LRU relay-dedupe capacity (FR26) | 6.5 | Decided (DEC-199): 128 × 12 B (≈ 1.5 KB); twin votes use the same key form. **Amended at 6.5 (D2, D3; DEC-230, DEC-231):** the key is the first 4 bytes of SHA-256 over supporter ‖ proposer ‖ hash ‖ signature (the twin key a digest of the same form); the cache is a FIFO with a 1 B cursor, not an LRU — insert on `Accepted` only, no refresh on a hit, never cleared. |
| E6-7 | Incoming approval-evidence validation (aggregate verify, subgroup membership, `n ≥ required_support`, `supporter_vote_sum` recompute, FR16 creator exclusivity) has **no owner** (`staged_validation.rs:256-260`, `api.rs:3209-3212`) | new story | Append **Story 6.7** (append, don't insert). **Corrected 2026-11-19 (Story 6.7 create-story):** the cites are stale; on blockchain `a16b37e` the type-4 arm of `tier1_gate` is `staged_validation.rs:322-325` and the unchecked evidence arm of `derive_block` is `api.rs:5292-5298`. The threshold is `n ≥ r_eff` (DEC-172). Story 6.7 owns it (DEC-077); its decisions are DEC-258..265. |
| E6-8 | FR28 "deviation `consumed_votes` strictly lower" is asserted but not enforced (`consumed_votes` is payload-dependent; FR38 can tie) | 6.2 | Enforce as a Tier-3 deviation invariant, decided together with E6-1. **Decided at 6.2 (D5, DEC-156):** `consumed_votes` and `consumed_votes_from_first_voted_node` are post-interest, pre-credit snapshots, verified at Tier 3 (I-09). "Strictly lower" then holds as "never higher" by construction (equal votes tie), with no separate rule and no dependence on E6-1. |
| E6-9 | FR21 tie-break: keep size → lowest creator → hash (creator costs one storage read on a tie) vs. hash-only like FR2 | 6.1 | Keep the PRD FR21 rule; size is RAM-only via `BlockEntry.len`. **Decided at 6.1 (D9, DEC-150):** the comparator is built in 6.1 for the continuation's sibling choice; 6.2 reuses it. **Re-decided at 6.2 (D4, DEC-155):** the creator criterion is dropped, so the rank is value → size → hash, for heads and siblings alike. |
| E6-10 | Per-block inverse set for chain-switch (only `VoteEngine::undo_block` exists; balances are saturating, keys/watermark/seeding/available-UTXO bits have no inverse) | 6.0 / 6.3 | **Ratified 2026-10-10 (Story 6.0 D1):** 6.0 builds the per-block step from invertible operations (checked arithmetic) and uses the inverses for in-step atomicity; 6.3 reuses the same inverses for the walk and closes the content-insufficient cases (`deferred-work.md` → create-story 6.0 D1); 7.2 extends. |
| E6-11 | Balance-block seeding inverse | 6.3 | Validate snapshot == derived pre-state in the forward step so the inverse is identity (pulls part of FR50 validation forward). |
| E6-12 | Forward-walk failure semantics (FR24) | 6.3 | In-place reverse to the original chain, then a Ready-safe FR5 deletion variant; no working copy (RAM). |
| E6-13 | Deep-zone candidate before 9.7 | 6.3 | Decided (DEC-159): there is no deep zone; a branch beyond FR58's switch bound never switches and is reclaimed (9.7). |
| E6-14 | FR12 trigger scope | 6.4 | Decided (DEC-200): evaluate a deviating candidate whose parent `p − 1` lies on the local active chain while the DEC-183 stop does not hold — a direct head extension, or a sibling of an approval-less deviation whose creator signature the supporter verifies itself; grace-period rank via an `expansion_rank()` seam that 8.5 implements (0 = top only until then). **Amended at 6.4 (D3, DEC-214):** the seam is the boolean `grace_admits(creator)`, false until 8.5; the sibling's signature at `p − 1` is checked at Tier 1. |

**Cross-epic consequences recorded here:** the Epic 7 header's "Epic 6's FR23 introduced per-block reversibility" and "already-built reconciliation walk" now mean Story 6.0 (apply step) + 6.3 (inverses); the 6.3 mempool slot is **not** pre-built (no mempool dependency in `moonblokz-blockchain`, system-constraints §0) — Story 7.4 adds the per-step mempool calls into the 6.3 walk.

### Story 6.0: Ready-State Active-Head Forward Extension (FR9 Tier 3, FR6 incremental, FR48 wiring)

> Appended 2026-10-09 by the epic-start reconciliation pass (Project Lead decision R1). Numbered 6.0 because it opens the epic; it runs after Story 9.1.
>
> **Reconciliation notes (2026-10-10, create-story):** the ACs below are superseded by the story file's ratified decisions D1–D9. In particular, a failing direct head extension is rejected without being stored, not deleted per FR5 (D2). Order: 9.1 → **6.8** → 6.0.
>
> - D1 — per-block atomicity by invertible operations (checked credits), shared with 6.3's undo; no journal.
> - D2 — a direct head extension is fully validated before storing and not stored on failure; a failing stored child of the head is deleted with its descendants; no FR5 rollback or phase reversion in Ready.
> - D3 — a Ready projection is always complete (FR50 coverage); no persisted pass flags; coverage validation is 9.3.
> - D4 — UTXO scope is the ADR-016 ancestor walk plus one read (built by 6.8).
> - D5 — interim sibling order: lowest block hash, until 6.1's FR22 tie-break (replaces "the first admitted" below).
> - D6 — `process_genesis` runs the same step over #0 / #1.
> - D7 — Stored → Active directly, no Connected interim.
> - D8 — outcomes `Rejected(InvalidEvidence)`, `Unstorable` (save failure), otherwise `AcceptedSilently`.
> - D9 — a balance block's entries must equal the derived pre-state (in FR3 too); its seed-source pointers move to it.

As a blockchain-module developer,
I want a Ready-state driver that validates a newly admitted child of the active head against the derived state, promotes it to Active and advances the active head and the `snake_chain` window,
So that a Ready node actually follows its chain — the prerequisite every other Epic 6–9 story assumes ("the same acceptance path").

**Acceptance Criteria:**

**Given** the node is Ready and a block is admitted (Tier 1, Stored) whose parent is the block at `active_chain_head_idx`
**When** the forward-extension driver runs
**Then** it runs the per-block FR6 state-dependent checks for exactly that block against the current derived state (the per-block step extracted from `validate_and_derive_block` into a reusable apply step — not a second implementation), applies its effects (vote engine `apply_block`, `node_info`, available-UTXO bits, FR36 creator credit as built today), flips it Stored → Active with `is_on_active_chain = true`, and sets `active_chain_head_idx` to it.

**Given** the extension would push the active chain past `W`
**When** the driver runs
**Then** it consults the Story 9.1 tail-drop classification and binding decision **before** applying anything: a binding violation is exact evidence of invalidity (FR16) and the block is deleted under the FR5 bounded-deletion rule; otherwise the Story 9.1 window-advance step runs in the same step as the promotion.

**Given** a per-block FR6 check fails
**When** the driver handles it
**Then** no derived state has been mutated (checks before effects), the block is deleted per FR5, and the active head is unchanged.

**Given** a Stored child of the active head whose descendants are already admitted
**When** it is promoted
**Then** the driver continues forward along the now-extendable descendants (bounded by `MAX_BLOCKS`), choosing among siblings by the FR21 rule once Story 6.1 lands (until then: the first admitted, documented).

**Given** replay under AR16
**When** a fixed admission sequence extends the active chain
**Then** the resulting derived state equals a from-scratch FR3 reconstruction of the same chain (FR63 / NFR5).

*Owns deferred-work D19 (`current_active_head()` never advances in Ready). Excludes: chain switch (6.3), branch value (6.1), mempool removal (7.4), FR35/FR36 completeness (7.2), creator-side emission (8.3).*

### Story 6.1: Branch-Value Computation & Incremental Maintenance

As a blockchain-module developer,
I want the FR21 branch-value computation that populates and incrementally maintains the `branch_value` of every Connected / Active `chain_heads` entry relative to the active-chain tail,
So that the module has a single deterministic scalar per branch with which to rank candidate branches for active-branch selection (FR21).

**Acceptance Criteria:**

**Given** the Epic 4 `chain_heads` table (with its reserved `branch_value: u64` field) plus the active chain and the Story 9.1 `S_tail` / `snake_chain_tail_idx`
**When** branch value is defined (`branch_value.rs`, architecture Algorithm 8)
**Then** `branch_value` is computed **only for Connected and Active heads** (Stored heads have none until they transition to Connected); it is a **relative** quantity — the cumulative sum of per-block values from `S_tail` (exclusive) up to the head — and because every Connected / Active head shares the same `S_tail` reference point, cross-head `branch_value` comparisons are well-defined.

**Given** a block whose per-block value is needed
**When** the value is determined by payload type
**Then** a **normal** block contributes its `consumed_votes` header field; an **approval evidence** block (`payload_type=4`) contributes its `supporter_vote_sum: u64` **payload field** (a value structurally present from the Epic 1 chain-types, written at creation per FR27 and validated at FR9 Tier 3 — its closed-form derivation is owned by Story 6.4 / FR12, so this AC only *reads* the field); a `snake_chain` essential-state **replay** block contributes **0** (FR27 header override `consumed_votes = 0`).

**Given** the FR19 `chain_heads` mutation events
**When** `branch_value` is maintained incrementally
**Then** it updates on exactly five events: (i) **head extension** — `head.branch_value += new_block.value`; (ii) **Stored → Connected transition** — recomputed by walking from the active head back to the connection-point per FR21's forward-from-`S_tail` formula; (iii) **active-chain tail eviction** (`S_tail` slide) — the dropped tail block's value is subtracted from **every** Connected / Active head's `branch_value` (common reference point); (iv) **FR23 chain-switch** — `branch_value` is **unchanged** (both `S_tail` and per-block values are invariant); (v) **FR5 atomic-recovery deletion** — affected heads' `branch_value` invalidated and recomputed, or the entry removed.

**Given** the set of Connected / Active heads
**When** the authoritative active branch is determined
**Then** it is the **operationally-admissible** candidate with the highest `branch_value`, where admissible means the candidate retains a continuous tip-ending segment covering the full `snake_chain` window (≥ `W` once mature; before first reaching `W`, the bootstrap admissible case is a genesis-anchored candidate spanning block #0 to its tip).

**Given** two or more candidates tied on `branch_value`
**When** the tie is resolved
**Then** the deterministic ordered FR21 tie-break applies: (a) larger serialized tip-block size (RAM-only via `BlockEntry.len`), then (b) lowest tip creator node id (one storage read, only on a tie), then (c) lowest tip block hash interpreted big-endian — FR63 replay determinism (NFR5). *(FR2's collecting rule is a hash-only simplification since Story 5.2; it is no longer "the same" rule.)*

**Given** a fixed block-set replayed under AR16
**When** branch-value maintenance and selection run
**Then** each head's `branch_value` and the selected active branch are identical across runs regardless of arrival order (FR63 / NFR5).

**Reconciliation notes (2026-10-09):**
- Per-block value: every non-approval block contributes its header `consumed_votes` (`block.rs:93`); the "replay block contributes 0" clause is not a payload-type rule — it is the FR27 `consumed_votes = 0` header override on blocks between a deviation and its evidence block. No payload-type special case besides approval.
- `supporter_vote_sum` is read through a minimal chain-types accessor (leading LE `u64` of the approval payload) added here; the rest of the format and the `content_length` arm follow open decision E6-1 (6.6).
- Missing AC added: **initialization** — at Ready (and at genesis) every Connected / Active head's `branch_value` is seeded (active head = Σ values over `(S_tail, S_head]`; others via the (ii) walk). `promote_candidate_active` does not touch chain_heads today. (Head *reclassification* against the final marking at Ready is Story 9.1.)
- Event (i) is driven by Story 6.0; event (iii) is called from the Story 9.1 window-advance step.
- `consumed_votes` is not cached in RAM: events (ii)/(iii) and the initialization read storage once per block walked; sums use checked `u64` arithmetic.
- Naming: `active_chain_head_id` → `active_chain_head_idx` (also 6.2).
- Deferred: D56 (a Ready node on a short chain must reach a higher retained segment) — a higher Stored segment has no `branch_value` until Connected; covered by 6.2 + 9.7.

**Create-story decisions (2026-10-19/20, D1–D9 in the story file; DEC-142..150):** where they and the ACs above disagree, the story file wins.
- D1 — the tail advance subtracts the value of the block that becomes the new `S_tail` (not the released block; `S_tail` exclusive).
- D2 — every block's value is its header `consumed_votes` until 6.7; the `supporter_vote_sum` accessor moves to 6.7 (supersedes the accessor note above).
- D3 — the active value is one `Blockchain` field, `active_branch_value`; side values live in their entries (valid iff the head is Connected).
- D4 — a ready-state block whose parent is Connected or Active (not the head) is judged at Tier 2 before storing; a Connected side head's extension is valued incrementally, other side valuations by the (ii) walk.
- D5 — the FR3 forward walk seeds the active value at Ready entry.
- D6 — Tier 2 here is the UTXO structural check; a reference below `S_tail` within `W` is trusted (DEC-129); key uniqueness is Tier 3 (6.3).
- D7 — the side-branch driver scans every pending side head after each Ready admission.
- D8 — FR21 (v) is the driver's re-valuation of an entry its Tier 2 deletion retargets onto a Connected block.
- D9 — the continuation chooses siblings by the FR21 rank at the child level (replaces D5 / DEC-021); the comparator is built here, admissibility in 6.2 (supersedes the selection and tie-break ACs above).

**Given** a Stored side block in Ready — a fork from an older active block, or a resolved orphan off the head — whose ancestry now reaches the active chain
**When** that connection is established (FR19 event (ii)) or the block arrives already connected
**Then** its Tier 2 checks run and, on success, it becomes Connected and its head gains a `branch_value`; on failure it is deleted with its transitive descendants (FR9: Stored → [deleted] on Tier 2 failure). Children of the active head stay with Story 6.0 (Tier 2 + 3 in one step). *(Added 2026-10-12, Project Lead decision: this story owns the ready-state Stored → Connected evaluation; closes deferred-work item 4.)*

### Story 6.2: Active-Branch Re-evaluation Trigger & the Two-Stage Deviation Scoring

As a blockchain-module developer,
I want the FR22 local active-branch re-evaluation that fires only on the two events able to raise a non-active head's value, and the FR28 two-stage scoring that keeps an approval-less deviation branch from overtaking the normal branch,
So that chain-switches are triggered precisely and cheaply and deviation blocks score correctly before their approval evidence arrives (FR22, FR28).

**Acceptance Criteria:**

**Given** a `chain_heads` mutation (Story 6.1)
**When** active-branch re-evaluation is considered
**Then** it triggers on **exactly two event classes**: (i) head extension on a **non-active** Connected / Active head (including the fork-creating admission whose new head's `branch_value` is initialized per FR21's Stored→Connected / head-extension rule) and (ii) a **Stored → Connected transition**; in both the comparison is **local** — only the affected head's `branch_value` (under the Story 6.1 tie-break) is compared against the current `active_chain_head_idx` head's `branch_value`, and an FR23 chain-switch toward the affected head is triggered iff the affected head wins.

**Given** the explicit non-triggering events
**When** any of them occurs
**Then** **no** re-evaluation is performed: (a) extension of the active head; (b) acceptance of a replay block (value 0); (c) `S_tail` eviction (every head decrements equally, ranking preserved); (d) the FR23 chain-switch itself (`branch_value` unchanged); (e) ordinary FR19 events that change no `branch_value` (scheduler ticks, request emissions, `head_ref_count` updates); (f) acceptance of an approval-less deviation block on a non-active branch (it increments that head but remains weaker than the normal branch per the two-stage rule); FR5 deletion is governed by FR5 itself and not re-triggered here.

**Given** a deviation block accepted on the current active-chain extension path
**When** it is scored (FR28)
**Then** it is part of the authoritative active chain immediately and rides the **same** balance / vote / mempool / tail-advance update path as an ordinary extension — the projection-mutation mechanics (FR35 / FR36) are owned by Epic 7 and the deviation-block creation path (FR45) by Epic 8; Epic 6 supplies the acceptance / scoring treatment only.

**Given** an approval-less deviation-bearing branch versus the corresponding normal branch
**When** branch comparison runs
**Then** the deviation block's `consumed_votes` is strictly lower than the would-have-won top-creator contribution at that sequence, so the deviation-bearing branch is **branch-value-weaker** and does **not** overtake the normal branch under FR21 / FR22; only the later approval evidence block (FR27–FR29) can raise it to competitiveness — the two-stage scoring that preserves the original top-creator's precedence whenever its block arrives before the deviation is approved.

**Given** a fixed scenario replayed under AR16
**When** the trigger logic runs
**Then** the same switch / no-switch decisions occur across runs and are independent of transport origin (FR63 / NFR5).

**Reconciliation notes (2026-10-09):**
- Non-trigger (f) needs no special case: the ordinary trigger-(i) comparison runs and leaves the active branch unchanged (PRD FR22).
- Non-trigger (a) is reachable only once Story 6.0 advances `active_chain_head_idx` on extension; without it every normal extension would look like a non-active head extension.
- The "rides the same … update path" AC means: no deviation-specific path; Story 6.0 is that path.
- The "strictly lower" claim is not enforced anywhere today — open decision E6-8.
- Hook point: `on_block_admitted` / `resolve_pending_tails` (`chain_heads.rs:330-367`) return `()`; this story makes them report the affected slot and whether it became Connected.
- Owns D56 together with 9.7.
- *(Story 6.1 create-story, 2026-10-20)* The FR21 comparator (value → size → creator → hash) is built by 6.1; this story reuses it for heads, reading the tip creator only on a value-and-size tie, and builds the operational-admissibility predicate (DEC-150). The active value is `active_branch_value`, not an entry (DEC-144).

**Create-story decisions (2026-10-20, D1–D7 in the story file; DEC-152..158):** where they and the ACs above disagree, the story file wins.
- D1 — The trigger sites hand the affected head to their caller. One comparison runs at the end of the admission, against the judged head or the side-branch driver's best, whichever is the highest-ranked admissible one. The `chain_heads` slot-report hook above is not followed.
- D2 — A no-op `reconciliation::switch_toward(head)` seam stands until 6.3. A win dropped before then resurfaces at the head's next trigger or at a restart.
- D3 — Admissibility is derived from the window: the chain has matured iff `S_head − S_tail + 1 ≥ W`, and a head is admissible iff `tip.sequence ≥ S_tail + W − 1`.
- D4 — The FR21 tie-break has no creator criterion: value → size → hash. This also applies to the 6.1 sibling choice and supersedes the creator part of DEC-150 / E6-9.
- D5 — I-09 is built here. `consumed_votes` and `cvffvn` are post-interest, pre-credit snapshots, and the FR37 order is unchanged, so E6-8 holds by construction (O-007; AR-005).
- D6 — Ready intake checks the header vote form, and the creator signature for branch-independent keys (node #0, or seeded at or below `S_tail`). A "signature verified" flag bit prevents re-verification (supersedes DEC-001; partly mitigates AR-009).
- D7 — D56 / O-013 cannot be reached through FR22 and is handed to 9.7.

### Story 6.3: Reversible Chain-Switch Reconciliation — Backward Rollback / Forward Replay & State Coherence

As a blockchain-module developer,
I want the FR23 reversible chain-switch reconciliation that walks block-by-block backward then forward over every derived projection, with the FR24 / FR39 coherence guarantees and the FR25 first-class-path discipline,
So that switching the active branch can never expose a partial blend of pre-/post-switch state and is realized as an ordinary observable path (FR23, FR24, FR39, FR25).

**Acceptance Criteria:**

**Given** a triggered chain-switch (Story 6.2), the Story 6.0 per-block apply step, and the exact per-block inverses this story adds (open decision E6-10)
**When** reconciliation runs (`reconciliation.rs`, architecture §4.2)
**Then** it executes as **one atomic unit**: identify the common ancestor; **backward** step-wise rollback from the previous active head to the common ancestor (each step undoes one block's effect on balances, available-UTXO bits, accumulated vote + anti-capture interest, creator-order, public-key mapping, max-node-id watermark, **and** the mempool); then **forward** step-wise replay from the common ancestor to the new active head (each step re-applies the analogous per-projection effects) — the mempool is **one projection mutated within the same walks**, never a separate reconciliation phase.

**Given** the mempool projection step inside the walk
**When** confirmed transactions are reconciled
**Then** the walk **structure** includes the mempool add-on-rollback / remove-on-replay slot and the previously-confirmed-transaction-survival ordering (FR23 / FR39 / FR32), but the actual mempool-drive operations are **owned by Epic 7 (FR32)**, which wires into this framed seam — Epic 6 fixes the reversible-projection slot and the ordering guarantee.

**Given** FR58's switch bound (DEC-159)
**When** a candidate is switched to
**Then** the **in-place step-wise walk** is the only switch path; the bound itself (`D ≥ S_head − H + 1` with the chain-configured `H`) and the reclamation of branches beyond it are **owned by Story 9.7**, which hands 6.3 the bound decision as an input — there is no deep-zone path.

**Given** the FR9 status and `chain_heads` updates
**When** the switch completes
**Then** it **drives the Epic-4-deferred `chain_heads` mutation event (iii)**: `active_chain_head_id` is updated; `is_on_active_chain` is flipped false on the backward walk and true on the forward walk; every Connected / Active head's `connected` flag and connection-point cache are recomputed (`O(walk-back-until-is_on_active_chain)`); connection points may move deeper or higher but **no head demotes** (Story 5.5 ruling: `locate_anchor` reaches the new chain through the common ancestor); `head_ref_count` is unaffected (structural); every still-Connected / Active head's `branch_value` is unchanged (FR21 (iv)).

**Given** the FR24 coherence requirement
**When** the new branch is exposed
**Then** the entire walk completes **before** any query or event surface observes the new branch — no caller ever sees a mixture of pre-switch and post-switch balance / UTXO / vote / mempool values (observe-before or observe-after, never a blend).

**Given** the FR39 rollback-sensitive consequences
**When** reconciliation runs
**Then**: there is no partial-state leak (FR24 boundary); available-UTXO bit recomputation is **incremental within the forward replay** (no zero-init full re-derivation in any ready-state switch); previously-confirmed transactions absent from the new branch are reintroduced into the mempool via the backward-walk add (Epic 7 seam); UTXO inputs `(block_sequence, output_index)` (ADR-016, after Story 6.8) resolve against the chain the walk has built up to that point — a reference whose transaction exists only on the abandoned branch, or whose output is spent or out of range, is invalid; and accumulated-vote honesty holds (post-switch votes reflect the new chain with no abandoned-branch residue).

**Given** the FR25 first-class-path discipline
**When** these paths are implemented
**Then** chain-switch reconciliation, deferred signature validation (once creator keys become known), approval-evidence-driven legitimacy changes, and mempool reintroduction of stale-looking transactions are **all ordinary first-class paths** observable through the same event / state surfaces as normal block intake — never exception handlers or special-case error flows.

**Given** a fixed divergence replayed under AR16
**When** reconciliation runs
**Then** the resulting projections and `chain_heads` are identical across runs and semantically equal to a from-scratch reconstruction of the new branch (FR63 / NFR5).

**Reconciliation notes (2026-10-09):**
- AC1 premise corrected: only `VoteEngine::undo_block` exists as an inverse (never called by the blockchain). Balances (`credit`/`debit` saturate — they wrap since 6.0), public key, `max_known_node_id`, registration, seeding and available-UTXO bits have no inverse; this story adds exact inverses for the projections that exist (E6-10, E6-11). The per-node seed-source projection (FR23 list) is Story 9.3's slot. **Corrected 2026-10-22 (DEC-169):** 6.3 builds the restore on `seed_source_idx`, and 9.3 converts it to `seed_source_sequence`.
- The mempool slot is **not** pre-built; Story 7.4 adds the per-step mempool calls (no mempool dependency today).
- The cheap/deep discriminator AC moves to Story 9.7 (FR58 formula `D ∈ [S_tail+(W−H), S_head]`); 6.3 takes the zone decision as an input. Interim before 9.7: a deep-zone candidate does not switch (E6-13). **Superseded 2026-10-22 (DEC-159):** there is no deep zone; 9.7 owns the switch bound `D ≥ S_head − H + 1`. Until 9.7 retains the horizon, a matured chain holds no `D − W` block below `S_tail`, so the `H = 0` ruling below still decides what 6.3 does before 9.7.
- New AC: name the status transition the forward walk uses (in Ready new-branch blocks are Stored; the legal map has Stored→Active only for the FR3 one-step, `staged_validation.rs:80-89`). **Corrected 2026-10-22:** new-branch blocks are Connected since 6.1, and the map is at `staged_validation.rs:85-94`.
- New AC: failure mid-forward-walk (Tier-3 failure or `UnreachableInterestState`) restores the pre-switch state and then deletes the offender (E6-12). The FR5 primitive is not reusable in Ready (`recover_from_failed_pass` asserts Processing and reverts to Collecting).
- FR25 AC narrowed: this story delivers chain-switch as a first-class path; deferred signature validation (Epic 7), approval legitimacy (6.6/6.7) and mempool reintroduction (7.4) are owned elsewhere.
- Corrects the stale demotion comment at `chain_heads.rs:754-761`. *(The PRD FR23 body was corrected in the KB on 2026-10-12, moonblokz-info PR #20.)* ~~FR39's `(block_sequence, output_index)` wording is corrected in both PRD mirrors (deferred-work D25).~~ **Superseded 2026-10-10:** the code follows ADR-016 instead (Story 6.8); FR39 stays as written.
- Field location: `head_ref_count` and `is_on_active_chain` live on `BlockEntry` (`blocks.rs`), not the chain_heads entry.
- *(Story 6.1 create-story, 2026-10-20)* The forward replay trusts a UTXO reference below `S_tail` and within `W` as pre-window history, as the FR3 pass does (DEC-129 / DEC-147, PRD FR39) — today's Ready resolver passes `trust_below_anchor = false`, which would fail a valid switch. Registration-key uniqueness on a side branch is checked here (Tier 3), not at Tier 2. On a switch, the new active value is the new head's entry value and the old active head's entry (if any) receives the old `active_branch_value` (DEC-144).
- *(Story 6.2 create-story, 2026-10-20)* 6.3 implements the `reconciliation::switch_toward(head)` seam that 6.2's comparison calls (DEC-153) and removes its `#[cfg(test)]` last-target field.
  - I-09 is verified on every active block from 6.2 on (DEC-156), so `undo_block` can rely on the header snapshots. They are pre-credit, so the creator and the first-voted node get no credit subtraction.
  - The forward replay and the E6-12 restore skip the creator-signature check for blocks carrying the "signature verified" bit (DEC-157).
  - A forged-value side head by a registered node can still force one failed switch attempt; bounding repeated attempts is open.
  - Rule on FR58 with `H = 0` (no cheap zone on a matured chain) before the seam acts.
- *(Story 6.3 create-story, ratified 2026-10-22)* D1–D6 → DEC-166..171: the gate is FR58's switch bound with `H` from a seam (50 until 9.7) and the completeness horizon `C`; below-tail references inside the bound are trusted until 9.7 (AR-018); a signature pre-pass for fork-independent creators (AR-019 residual); the replay's tail releases are deferred to the commit, and a failure restores in place and deletes the offender (no FR5; closes O-010); 6.3 builds the seed-source restore, 9.3 converts it; the walk lives in `api.rs` (the `switch_toward` seam is an `api.rs` method, not `reconciliation::switch_toward`). O-009 is decided by DEC-025.
- *(DEC-204, Project Lead, 2026-10-29)* DEC-166's interim trust is withdrawn: a switch runs only when every block its forward replay or a restore drops or references is retained (`max(A + 1 − W, 0)` at or above the lowest retained block), else no switch and no deletion; the replay evaluates the FR48 binding of every replayed block at `s ≥ W` against its retained dropped block, also below a full window, and a skipped replay is exact evidence. The resolver keeps refusing below-root references in Ready (no AC4 trust change). Until Story 6.14 retains the horizon, a chain at least `W` long does not switch.
- *(DEC-205, Project Lead, 2026-11-07)* A fault during the restore no longer leaves the node ready on a shorter chain, which would break every rule that assumes a matured window of `W` blocks with the horizon below it: the offender, if any, is still deleted, and the node re-enters collecting over its retained tree (derived state discarded, every block Stored, `chain_heads` rebuilt, no durable re-read) and runs the FR2 spine; a re-entry that reaches Ready runs one comparison. `Ready → Collecting` is the only runtime exit from Ready (OPS §2 T9).

### Story 6.4: ADR-015 Deterministic Subgroup Selection & Endorsement-Eligibility Support-Message Emission

As a blockchain-module developer,
I want the deterministic ADR-015 subgroup-selection primitive and the FR12 endorsement-eligibility checks that, on receiving a deviating block, decide whether the local node emits a signed support message,
So that deviance endorsement is grind-resistant, deterministic, and produces exactly the support messages the approval workflow needs (FR12).

**Acceptance Criteria:**

**Given** a received block whose creator is **not** the top of the current creator-order (a deviating candidate at `p`), whose parent `p − 1` lies on the local active chain (DEC-200), and that is structurally parseable, connected, and signature-verified
**When** endorsement eligibility is evaluated (`approval.rs`)
**Then** the module derives the ADR-015 deterministic subgroup over the active-node set `A` (every node that, within the window of `p − 1`, created a block or signed an approval evidence block or twin verdict, minus FR72- and late-node-excluded nodes — transaction initiation alone does not count (DEC-185); derived from active-chain state alone and bounded by `snake_chain_length`).

**Given** the subgroup mathematics
**When** the subgroup is derived
**Then**: `seed = H("MBSEED" ‖ proposed_sequence ‖ circulating_currency(p − 1) ‖ proposer_node_id)` (DEC-192: a creator changes the total only through burned registration prices, so the seed cannot be ground cheaply); per-node key `node_value(n) = (H(seed ‖ node_id(n)) mod 2³²) · 2³² + node_id(n)`; voting set `A'` = `A` without the proposer and the originally-top node, threshold `r_eff = min(required_support, ⌊|A'|/2⌋ + 1)` and subgroup size `m = min(2·r_eff − 1, |A'|)` (DEC-172; `A'` empty ⇒ no support; `|A'|` bit-exact per O-030; `required_support` via `ActiveConfig::required_support()`, parameter ID 10, literal-only, so it binds to no chain state — DEC-197); and membership is the `m` nodes of `A'` with the smallest `node_value` (growing `m` only adds members — monotonic).

**Given** the FR12 eligibility checks
**When** emission is decided
**Then** **all** must hold: grace-period eligibility (creator within the current Algorithm-5 expansion window), active-node membership (local node ∈ `A`), deterministic subgroup membership (local node among the `m` smallest `node_value`s), non-conflict (no prior support for a different candidate at the same `proposed_sequence` + proposer), and replay-completion (no current active-chain tail block awaiting an FR48 / FR50 / FR51 replay obligation); failure of any check yields **no support message and no reason code** (minimal-response), naturally re-evaluated as the active chain advances.

**Given** all eligibility checks hold
**When** the intake outcome is returned
**Then** it carries a support message — `ReceiveBlockOutcome::AcceptedAndSendSupport(SupportMessage)` (owned, DEC-215) — the local node's signature over the canonical support content (`proposer`, proposed sequence, deviating block hash) for radio transport; issuing it does **not** by itself alter active-chain selection or branch value.

**Given** the `supporter_vote_sum` closed-form formula (consumed by Story 6.1 branch-value and Story 6.6 evidence construction)
**When** it is defined here
**Then** `supporter_vote_sum = (m / 2 + 1) · deviance_creator_vote + original_creator_vote` (integer division for `m / 2`), where `deviance_creator_vote` and `original_creator_vote` are projected against the candidate chain at `proposed_sequence − 1`; the result depends only on `m` and the two votes (no proposer-controlled drift) and yields forward dominance over the corresponding normal branch.

**Given** that emission requires the active-chain-derived `A` and `circulating_currency(p − 1)` (DEC-192)
**When** the node is in collecting state (no active chain exists)
**Then** no support message is emitted — FR12 endorsement is implicitly ready-state — whereas inbound support-message **intake / relay** remains always-on per Story 6.5 / FR26.

**Given** a fixed scenario replayed under AR16
**When** subgroup selection and eligibility run
**Then** the subgroup and the emit / no-emit decision are identical across runs and independent of transport origin (FR63 / NFR5; PRNG seam per AR11).

**Given** the 2026-10-12 Project Lead decision on the support ceiling
**When** `moonblokz-configuration` accepts and resolves `required_support` (ID 10)
**Then** ID 10 is literal-only and refused at acceptance above the backend's `MAX_AGGREGATED_SIGNATURES` (specification §6 check 3 restored, `PER_BUILD_LIMITED_IDS`). The clamp to the chain-declared ceiling is removed, and that ceiling `max_aggregated_signatures` is retired from the crate: its table entry, accessor and check 8. Its ID 5 is left for `mining_reward` (Story 7.2). The subgroup formula reads the unclamped `required_support` (FR56, ADR-015).

**Reconciliation notes (2026-10-09):**
- Trigger restated (E6-14, DEC-200): a block whose `previous_hash` is block `p − 1` of the local active chain — the active head, or the base of the head's deviation branch when the head is another proposer's approval-less deviation at `p` with only its replay blocks above — whose creator is not the top of the creator order at `p − 1`, and whose creator signature verifies against the key at `p − 1`; this story performs that signature check in both cases (no owner before). For a sibling, the `p − 1` state (creator order, `A`, `circulating_currency`) is evaluated where the chain-switch walk passes it or by a temporary `undo_block` of the blocks above `p − 1`; the choice is this story's.
- Grace-period eligibility: the Algorithm-5 expansion window does not exist (Story 8.5); read the admitted rank through an `expansion_rank()` seam returning 0 until 8.5, so production emits nothing yet; tests inject the rank.
- Replay-completion check consumes the Story 9.1 tail-drop classifier (tail is replay-pending iff it classifies to an obligation).
- Byte-level spec to add: `H` = chain-types SHA-256; `seed = H("MBSEED" ‖ seq u32 LE ‖ circulating_currency u64 LE ‖ proposer u32 LE)` (DEC-192); `node_value` upper word = `u32::from_le_bytes(H(seed ‖ id LE)[0..4])`; membership by rank counting (no `m`-sized array); `A` via a window walk with a `MAX_NODES`-bit bitmap.
- Signed message and the outbound support type are defined here (E6-2; `SupportMessage`, DEC-215; `SupportView` is 6.5's inbound view, DEC-229); supporters sign with `multi_sign`, not `sign`.
- The new `AcceptedAndSendSupport` variant must be included in the FR2 gate (`api.rs:2017`, comment `:2012`); add the outcome-size pin test (deferred-work D8).
- Superseded 2026-10-12: there is no clamp any more and `max_aggregated_signatures` is retired; `m` depends only on the literal, acceptance-bounded `required_support` (see the AC above).

**Given** a node that holds an approval evidence block for a deviation at `p`, or the originally-top node's own block at `p`
**When** another deviating candidate at `p` arrives
**Then** it emits no support for it (resolution stop; operating-model I-49; DEC-183). *(Added 2026-10-28, Project Lead decision.)*

**Given** a node whose active head is an approval-less deviation `y@p` (with only `y`'s replay blocks above `p − 1`) and no resolution stop for `p`
**When** a sibling deviation `x@p` on the same `p − 1` arrives, lighter or heavier than `y@p`
**Then** it verifies `x`'s creator signature against the key at `p − 1` and evaluates FR12 eligibility at the state of `p − 1`, emitting support when eligible, whether or not `x@p` becomes its head; a block above `p − 1` other than such a deviation and its proposer's replay blocks is never displaced by support (DEC-200, closes O-012 / AR-006's open part). *(Added 2026-10-29, Project Lead decision.)*

**Given** a held deviating candidate whose creator's rank the local grace window had not yet admitted
**When** a grace expiry admits that rank
**Then** FR12 eligibility is re-evaluated for that candidate and support is emitted if it now holds (DEC-203). *(Added 2026-10-29, Project Lead decision.)*

**Given** the non-conflict record
**When** support or a twin vote is emitted
**Then** it is a non-durable ring of 16 entries of 13 B (`kind u8, proposer or c u32, sequence u32, crc32(hash) u32`), shared with Story 6.13's twin votes; entries of resolved sequences are dropped first, a ring of 16 live entries makes the node abstain rather than overwrite one, and after a restart the node supports no deviation at a sequence at or below its active head at ready entry (DEC-198, closes O-005). *(Added 2026-10-29, Project Lead decision.)*

**Given** a deviation at `p` (or a twin conflict at parent `P`)
**When** the active set `A` is derived for the subgroup
**Then** it is exactly the nodes that, within the window of block `p − 1` (or `P`), created a block of any type or are signers listed in an approval evidence block or twin verdict, minus FR72- and late-node-excluded nodes; transaction senders do not count; the seed's tail hash is taken at the same point, and subgroup membership ranks `node_value` within `A'` (operating-model I-51; DEC-185, closes O-030). *(Added 2026-10-28, Project Lead decision.)*

**Given** an eligible supporter
**When** it emits a support message
**Then** it signs `"MBSUP" ‖ proposer ‖ deviation_sequence ‖ deviation_block_hash` and the message carries `supporter_node_id`, `proposer_node_id`, `deviation_sequence`, `deviation_block_hash`, `support_signature` (113 B radio `Support`; DEC-187, O-002). *(Added 2026-10-28, Project Lead decision.)*

**Given** a deviation at `p` by proposer `x`
**When** the subgroup seed is computed
**Then** it is `H("MBSEED" ‖ p ‖ circulating_currency(p − 1) ‖ x)` instead of the tail-block hash (DEC-192; depends on Story 7.6). *(Added 2026-10-28, Project Lead decision.)*

*(Assigned by the Project Lead, 2026-11-09.)* This story also brings ID 10 `required_support` in `moonblokz-configuration` to the specification: default 40 (DEC-173; the crate has 3) and literal-only (DEC-197; the crate has it computable with a clamp).

*(Story 6.15 create-story, 2026-11-10.)* Story 6.15 runs before this story's dev-story: refresh its baselines and line numbers, and its AC1 (configuration types: IDs 3/21/30 become `u32`; `BuildLimits` gains `block_size_max` and `node_count_max`; ID 31 and ID 32 are registered). 6.15 drops the `SNAKE_CHAIN_LENGTH_MAX ≤ u16::MAX` assert in `BUILD_LIMITS`, so this story's `u16` active-set counter adds its own guard beside the counter.

*(Story 6.4 create-story, ratified 2026-11-09 to 2026-11-11; D1–D8 → DEC-212..219, O-037.)* The story file's ACs win over the ACs above. In particular:
- **D1 (DEC-212):** the seed's `circulating_currency(p − 1)` comes from a private stub returning one fixed value (`CIRCULATING_CURRENCY_STUB = 0`) until Story 7.6, which must land before 8.5 enables production emission.
- **D2 (DEC-213):** `A` is the per-node appearance counter (`u16` per node plus the cached tail creator), maintained at the window events and built at every ready entry, with `A` at `p − 1` corrected from the head; creators only. This supersedes the reconciliation note's window walk with a `MAX_NODES`-bit bitmap.
- **D3 (DEC-214):** support is evaluated once, at the end of `receive_block`; `u` is read from a validated header (no vote-engine undo); grace is the boolean `grace_admits(creator)` seam, false until 8.5 (replaces the `expansion_rank()` note); the sibling's creator signature at `p − 1` is checked at Tier 1, with DEC-157's bound at the parent's sequence when the parent is a flagged active-chain block.
- **D4 (DEC-215):** the outcome is `AcceptedAndSendSupport(SupportMessage)`, owned; `ReceiveBlockOutcome` gets no lifetime (the AC above said `SupportView`; corrected at 6.5).
- **D5 (DEC-216):** the `supporter_vote_sum` AC above is superseded: `supporter_vote_sum = B_k − cv(d)`, `B_k = h·Σ_{j=0..k} (s_j + vs)`, `h = ⌊m/2⌋ + 1`, `vs` = `vote_scale` (amended in the 6.4 code review, 2026-11-12: the earlier `h·(cvf + 1) + Σ (s_j + 1)` let an adjacent cartel divert the chain with a late earlier-round evidence). KB only here; 6.6 builds it, 6.7 checks it.
- **D6 (DEC-217):** ID 5 is registered as the `mining_reward` data row here (not left free for 7.2).
- **D7 (DEC-218):** integers LE, unterminated ASCII tags, `mod 2³²` = the digest's last 4 bytes big-endian (corrects the reconciliation note's `u32::from_le_bytes(H(…)[0..4])`); seed 22 B, node-value preimage 36 B, support content 45 B.
- **D8 (DEC-219):** the non-conflict AC above is amended: 4-byte hash-prefix key, resolved = `s ≤ F` (one monotone support floor, also the restart floor), the ring never cleared, same-`p` other-proposer reuse before abstaining.
- **Corrections to the ACs above:** the local node must be in `A'`, not `A`; replay-completion asks that no obligation is *due at the head* (the block the next head extension would drop), not that the tail classifies to an obligation, which would refuse all support on a chain shorter than `W`; the seed's "tail hash" is the currency (DEC-192).
- **D9, scope — not built here:** the evidence-holding half of the resolution stop → 6.6 (no payload format yet); evidence and verdict signers in `A` → 6.6 / 6.7 / 6.13 (O-037); FR72 and late-node exclusions from `A` → 6.13 / 6.7 / 7.2; `supporter_vote_sum` code → 6.6 / 6.7; the DEC-203 grace-expiry re-evaluation, the held-candidate selection and a `TickOutcome` support variant → 8.5 (architecture §3.2 has no tick variant yet); FR26 intake and the radio-lib `Support` layout → 6.5.

### Story 6.5: Support-Message Intake, Classification & Relay Dissemination

As a blockchain-module developer,
I want the FR26 support-message intake surface that classifies every inbound support message Accepted / Rejected and gates radio relay, in every lifecycle state,
So that the network converges on deviance resolution fast while keeping bounded memory and deterministic, transport-independent classification (FR26).

**Acceptance Criteria:**

**Given** a support message submitted to the intake surface (an FR63 external event type) in **any** lifecycle state — collecting, processing, or ready (the FR1 gating list is **not** extended by this FR)
**When** it is classified
**Then** exactly one of `ReceiveSupportOutcome::{Accepted, Rejected}` is returned, derived deterministically from the message bytes plus current authoritative state, independent of transport origin, carrying only the binary outcome (minimal-response); **Accepted** signals radio relay, **Rejected** drops the message and signals no relay.

**Given** a fully-resolvable message (its deviation block is locally resolved on the active chain)
**When** the validation checks run
**Then** it is **Accepted iff all applicable checks hold**: (i) format / length / parse as the canonical support format (block-header prefix + payload `supporter_node_id`, `proposer_node_id`, `deviation_sequence`, `deviation_block_hash`, `support_signature` — DEC-187); (ii) supporter signature verifies against the supporter's derivable public key; (iii) tuple coherence (`deviation_sequence` within the local `snake_chain` window, `proposer` known on the active chain / connected ancestry); (iv) the active-chain-on-deviation subgroup gate (supporter ∈ the Story 6.4 ADR-015 subgroup **and** no valid evidence block yet admitted for this proposal); (v) LRU dedupe against the fixed-size cache keyed by `(deviation_sequence, crc32(deviation_block_hash ‖ signature), supporter_node_id)`.

**Given** a message whose deviation block is **not** locally resolved on the active chain (collecting state, out-of-window, or held only on a retained side branch)
**When** classification runs
**Then** the active-chain-derived checks (ii) / (iii) / (iv) are **unconditionally deferred** and the message is Accepted on (i) format + (v) non-duplicate alone (the active-chain-coverage exception), preserving rapid propagation despite local knowledge gaps; however, a supporter key that **is** derivable but whose signature verifies invalid still yields **Rejected**.

**Given** the fixed-size LRU relay-dedupe cache
**When** it overflows
**Then** oldest entries are evicted and occasional duplicate relays after eviction are an accepted bounded-memory trade-off; the cache stores only relay-dedupe **keys**, never full message payloads — non-proposer nodes retain no support-message bytes beyond the relay decision (NFR1).

**Given** the local node is itself the proposer of the referenced deviation
**When** an Accepted message arrives
**Then** beyond the relay decision the message additionally satisfies the proposer-accumulation precondition (FR27) — its retention and signature aggregation are **owned by Story 6.6** — and because the proposer's deviation block is always on its own active chain, the intake-time subgroup gate (iv) always runs, making FR27's accumulator-time check a confirming re-check rather than a backup path.

**Given** a fixed inbound message stream replayed under AR16
**When** classification runs
**Then** the Accepted / Rejected sequence and the relay decisions are reproducible (FR63 / NFR5).

**Reconciliation notes (2026-10-09):**
- Check (i) "block-header prefix + payload" matches neither the radio `Support` message (0x09: type, relay sender, sequence, supporter, signature @13 — `moonblokz-radio-lib/src/messages/radio_message.rs:1141-1165`) nor FR12; a 122 B header prefix would make it multi-packet. Format per E6-2, including the proposer that check (iii) needs. The radio-lib layout change is part of this story; bridge wiring is AR12, out of scope.
- Check (ii): `node_info` keys follow the Ready head since Story 6.0 (full chain-info currency is 7.2).
- Check (iv) "no valid evidence block yet admitted" needs the approval payload view (E6-1).
- LRU capacity per E6-6: 128 × 12 B (DEC-199).

**Given** an inbound support message whose supporter key is derivable
**When** FR26 check (ii) runs
**Then** `support_signature` verifies over `"MBSUP" ‖ proposer_node_id ‖ deviation_sequence ‖ deviation_block_hash`, and the relay LRU keys on `crc32(deviation_block_hash || support_signature)` (DEC-187). *(Added 2026-10-28, Project Lead decision.)*

**Given** the relay-dedupe cache
**When** support messages or twin votes are classified
**Then** it holds 128 entries of 12 B (about 1.5 KB, at least `2·MAX_AGGREGATED_SIGNATURES − 1`), and a twin vote is keyed by (`s`, `crc32(hash(chosen twin) ‖ signature)`, `voter`) (DEC-199, closes O-006). *(Added 2026-10-29, Project Lead decision.)*

*(Story 6.5 create-story, 2026-11-13; DEC-229..234.)* The story file's ACs win over the ACs above. In particular:
- **D1 (DEC-229):** the intake type is the blockchain's public borrowed `SupportView<'a>` (`approval.rs`) over the radio `Support` message's hop-invariant bytes `[5..len)`: `deviation_sequence u32 ‖ supporter u32 ‖ proposer u32 ‖ deviation_block_hash[32] ‖ support_signature`, LE (108 B with Schnorr, 92 B with BLS). Its `from_bytes` is check (i), and the bridge drops a `None` like `Rejected`. This replaces the "block-header prefix + payload" of the AC above and settles the reconciliation note's format.
- **D2 (DEC-230):** the dedupe key is the first 4 bytes of SHA-256 over supporter ‖ proposer ‖ hash ‖ signature, not `crc32(deviation_block_hash ‖ signature)` (the AC above and the 2026-10-28 AC): the CRC key left the proposer uncovered, and any CRC is affine.
- **D3 (DEC-231):** the cache is a FIFO (128 × 12 B + 1 B cursor), not an LRU: insert on `Accepted` only, no refresh on a hit, lookup right after (i), never cleared after construction. The node also inserts the key of each support it emits.
- **D4 (DEC-232, AR-023):** "locally resolved on the active chain" becomes "on the active chain" (Ready, the hash held on it, `S_tail ≤ p ≤ S_head` by sequence). (iii) runs only there and is exact: supporter id ≤ `max_known_node_id`, proposer = creator, deviation form. (ii) runs whenever the key is derivable: node 0; on the active chain any registered key; otherwise a key branch-independent at `S_tail`. An off-chain support with a non-derivable key is relayed unverified (AR-023).
- **D5 (DEC-233):** (iv-a) a RAM flag walk for evidence above `d`, always when on the active chain; this is the reconciliation note's "no valid evidence block", without E6-1, and 6.7 makes it exact. (iv-b) the subgroup, only within `p + H > S_head` with a clean shape above `d`, a valid active-set counter and the configuration, else deferred. (iv-c) the originally-top stop at intake, on validated `u` blocks only, through 6.4's sibling scan (6.4's emission stop unchanged).
- **D6 (DEC-234):** the radio-lib `Support` layout lands here, and the wait pool matches `Support` by full equality (its missing checksum was a wildcard that merged a round's supports into one item). The AddBlock `(seq, CRC32C)` relay identity is forgeable the same way: AR-024, owner AR12 bridge / radio.
- **D7, scope — not built here:** the FR27 accumulation call (6.6), evidence validity (6.7), twin-vote intake and `0x0A` (6.13), the bridge mapping `Accepted` → `NewSupportAdded` (AR12).
- **Superseded by DEC-200:** the proposer AC above ("the proposer's deviation block is always on its own active chain, so gate (iv) always runs"). For a sibling of another proposer's approval-less deviation gate (iv) is deferred, and FR27's accumulator-time check is authoritative.

### Story 6.6: Proposer-Side Support Accumulation, Approval Evidence Block & Replay-Precedence Pacing

As a blockchain-module developer,
I want the FR27 proposer-side accumulation of Accepted support into a threshold-backed approval evidence block, and the FR29 replay-precedence pacing on the deviation-bearing branch,
So that a deviation proposer can assemble a valid approval evidence block within bounded memory and emit any intervening replay blocks in the correct paced order (FR27, FR29).

**Acceptance Criteria:**

**Given** the local node is the proposer of a deviation block on its own active chain, or of a sibling of another proposer's approval-less deviation at `p` (DEC-200)
**When** Accepted support messages (Story 6.5) for its `(deviation_sequence, deviation_block_hash)` tuple arrive
**Then** it accumulates only subgroup-eligible supporters (confirming ADR-015 re-check), retaining each admitted `MultiSignature` (at most `required_support`) with its supporter `node_id`, and calling `CryptoTrait::aggregate_signatures` **once** at threshold in subgroup rank order (ascending `node_value`, DEC-195) (the crypto lib has no incremental aggregation — reconciled 2026-10-09).

**Given** the accumulator's bounded working memory
**When** support is accumulated
**Then** it holds at most the subgroup-admitted contributions, capped by `required_support ≤ MAX_AGGREGATED_SIGNATURES` (crypto-lib constant 50; `required_support` is refused above it at acceptance — DEC-075, 2026-10-12); the working set is `required_support` × 64 B Schnorr `MultiSignature` + ids (≈3.4 KB at 50 — **not** ≤ `MAX_BLOCK_SIZE`; open decision E6-4) (NFR1); no further contribution is accepted for the same tuple once the evidence block has been emitted.

**Given** accumulated support reaches the threshold `r_eff` (the subgroup's strict majority, at most `required_support`; FR12)
**When** the evidence block is constructed
**Then** the module assembles an approval evidence block (`payload_type=4`) whose payload begins with `supporter_vote_sum: u64` (computed by the Story 6.4 / FR12 closed-form formula from the proposer's own chain projection) followed by `deviation_sequence`, `m`, the signer bitmap in subgroup rank order, the aggregated signature and the late-node list (DEC-195); construction is triggered by the completed support package **alone** — not gated by FR45's ordinary mempool-fill threshold, block-creation timer, or any ordinary mempool transaction.

**Given** the proposer's exclusive authority over the deviation-bearing branch
**When** blocks extend above the deviation block
**Then** only the deviation block's creator may extend it (a differing creator is exact evidence of invalidity per FR16), and the post-deviation header overrides apply uniformly: `consumed_votes = 0`, `first_voted_node = self`, `consumed_votes_from_first_voted_node = 0`, with sequence increment / `previous_hash` / `signature` per FR45's normal rule — so the proposer's accumulated vote (FR37) is not consumed by these blocks. *(The block-creation / emission mechanics of FR45 are owned by Epic 8; Epic 6 fixes the authority and header-override rule.)*

**Given** a proposer whose deviation `x@p` is a sibling of a heavier approval-less deviation `y@p` that is its active head
**When** supports for `x@p` arrive
**Then** it keeps accumulating (FR26 gate (iv) deferred, the accumulator-time subgroup check at `p − 1` authoritative), extends `x@p` with due replay blocks and the evidence block, and discards the accumulator only when it holds an evidence for another deviation at `p` or the originally-top node's block at `p`, or `p − 1` leaves its active chain (DEC-200). *(Added 2026-10-29, Project Lead decision.)*

**Given** the FR29 replay-precedence rule
**When** essential-state replay blocks must be inserted before the evidence block
**Then** the proposer emits them in **tail-fallout order** (the order in which tail blocks leave the active `snake_chain` window), one at a time until the next obligation that fits at the head is the evidence block itself — the replay-block **creation** (FR49 / FR50 / FR51) is owned by Epic 9 and the emission / timer mechanics (FR45 / FR46) by Epic 8; Epic 6 frames the precedence ordering.

**Given** the FR29 inter-replay pacing rule
**When** consecutive blocks are released on the deviation-bearing branch
**Then** a configurable insertion delay (`ActiveConfig::deviation_replay_insertion_delay_ms()`, parameter ID 27) applies **before the first** replay block (relative to the deviation block) and **between subsequent** replay blocks, so several replay obligations coming due in close succession do not flood the radio layer; the delay does **not** constrain the evidence block's timing relative to the last replay block (it emits as soon as the support package is complete and the head obligation fits).

**Given** the accumulator lifecycle
**When** the deviation-bearing branch changes state
**Then** the accumulator is created when the local node creates the deviation block (per FR45, Epic 8), **discarded** if an FR23 chain-switch (Story 6.3) demotes the deviation-bearing branch to non-active, **released** once the evidence block is emitted, and is **non-durable** (cleared on restart per FR59); a new accumulator is created only if the local node again becomes a deviation proposer.

**Given** a fixed support stream and replay schedule replayed under AR16
**When** accumulation, evidence construction, and pacing run
**Then** the evidence block content (`supporter_vote_sum`, the aggregated-signature set, the supporter list) and the replay-emission order are reproducible (FR63 / NFR5).

**Reconciliation notes (2026-10-09):**
- Scope: implementable as units only — the accumulator type (add, re-check, threshold, discard-on-switch hook into 6.3, cleared on restart), the evidence payload builder + `content_length` approval arm (E6-1; closes deferred-work D52), and the FR29 ordering/pacing **decision function** (given obligation, last emit time and delay → next action). Seams: creation trigger (8.3 / 8.5), emission and timers (8.4), replay content (9.2–9.5).
- FR29 precedence restated on Story 9.1's binding: an evidence block (type 4) cannot carry a replay, so it is emitted only when the head extension it would make drops no obligated tail; tail-fallout order is then forced by 9.1 rather than built here (PRD FR27's replay-block-ordering rule, which FR29 cites).
- Incoming evidence-block validation is **not** in this story — open decision E6-7 (Story 6.7).

**Given** the FR3 processing pass over a candidate
**When** the candidate holds the context this rule needs
**Then** the pass validates the FR29 replay ordering on deviation-bearing branches against the candidate's own forward-replayed projections, exactly as at a Ready head extension, and a violation is exact evidence (FR5); only an obligation whose dropping block precedes the candidate's earliest block is trusted (FR6, FR9). *(Added 2026-10-12, Project Lead decision.)*

**Given** the proposer `x` building the approval evidence block for its deviation at `p`
**When** the payload is assembled
**Then** after the evidence content it appends the late-node list: in creator order at `p − 1`, the nodes ranked above `x` except `u`, each `(node_id u32, accumulated_vote u32)` with the vote after the evidence block's interest step, as many as fit within `block_size_limit` (O-001 layout; DEC-184). *(Added 2026-10-28, Project Lead decision.)*

**Given** the proposer aggregating Schnorr support signatures
**When** it calls the crypto library
**Then** it uses the DEC-194 aggregation, whose weight seed binds every signer's `r` and public key in order and the message (`aggregate_signatures` takes the public keys), so `moonblokz-crypto-lib` must ship that change first; an external cryptographic review is recommended. *(Added 2026-10-28, Project Lead decision.)*

**Given** the proposer emitting an approval evidence block
**When** it writes the payload
**Then** it uses the DEC-195 layout — `supporter_vote_sum u64 ‖ deviation_sequence u32 ‖ m u8 ‖ signer bitmap ‖ aggregated signature (signers in subgroup rank order) ‖ late_count u8 ‖ late-node entries`, little-endian — and its accumulator keeps each accepted support's `r`, `s` and rank until emission (about 3.4 KB at 50 with Schnorr; O-004). *(Added 2026-10-28, Project Lead decision.)*

*(Story 6.15 create-story, 2026-11-10.)* DEC-195's `late_count u8` counts late nodes, which are bounded by the node count (`max_node_count`, ID 32, `u32`), not by 255. Size it here. `m u8` stays (≤ 99).

*(Story 6.4 create-story, 2026-11-11; DEC-212, DEC-213, DEC-216, DEC-219, O-037.)*
- **`supporter_vote_sum` (DEC-216)** replaces the formula in the AC above: `B_k − cv(d)` with `B_k = h·Σ_{j=0..k} (s_j + vs)`. Take the `s_j` from the creator order and votes at `p − 1` (the projection DEC-184's late-node prefix needs anyway), not from the payload's late-node list, which is truncated and taken after the evidence block's interest step. The sum is O(`k`) RAM; define its `u64` overflow as checked.
- **The resolution stop's evidence half** (a node holding an evidence block for a deviation at `p` supports nothing more at `p`) is built here, with the payload format and its `deviation_sequence` accessor; 6.4 built only the `u`-block half.
- **O-037:** decide how a signer in a DEC-195 rank bitmap is recovered for the active-set counter's decrement when its evidence block leaves the window (signer ids in the payload, or a decoded form retained at admission), and re-check the counter's `u16` width once signers count.
- **The subgroup runs on 6.4's fixed-currency stub** until Story 7.6 (DEC-212).
- **Flag (DEC-219):** the proposer's replay blocks above an approval-less `d` that reach `H` past `p − 1` close `p` by FR58 at intake.

*(Story 6.5 create-story, 2026-11-13; DEC-233.)*
- **The FR27 accumulation call** goes in `receive_support`, after `Accepted`; 6.5 adds no hook. The first AC above calls the accumulator's subgroup check a "confirming re-check"; for a sibling (DEC-200), and wherever FR26 defers (iv-b) (DEC-233), it is the authoritative check.
- **Flag, a possible liveness dead end:** an approval-less `d` at least `H` deep with only its proposer's replay blocks above it gets no new supports (the floor `F`), only its proposer may extend it (FR27), and 6.5 defers (iv-b) there (DEC-233). If the in-flight supports do not reach `r_eff`, nothing progresses. The way out is not decided (DEC-219's FR58 flag); decide it here.

> **From Story 6.16 (2026-11-16):** `aggregate_signatures(signatures, public_keys, message)` now takes the signers' 32 B wire keys in aggregation order (DEC-194); the aggregate is `count u16 BE ‖ s ‖ r_i`. Refresh this story's stack figures from 6.16's AC6 measurement (`receive_block` 18.2 KB, peak `process_genesis` 25.1 KB, Core 1 32 KB).

*(Story 6.6 create-story, 2026-11-14 to 2026-11-16; DEC-236..243; D1 superseded by Story 6.16.)* The story file reconciles the ACs above; where they differ it wins:
- **Accumulation (D2, DEC-236)** supersedes the first two ACs: the subgroup is computed once, when the deviation opens the accumulator; exactly `r_eff` supports are kept, one per rank (the first valid arrival wins), in their serialized form, and aggregated once when the evidence block is built, not at the threshold. About 3 686 B with Schnorr (2 886 / 5 286 B with `bls-min-sig` / `bls-min-pk`); "open decision E6-4" is decided (O-004 → DEC-195, sized by DEC-236).
- **Classification (D3, DEC-237):** for the proposer's own tuple a non-member or a failing signature is `Rejected`, a verified signature is not verified again, FR26 (iv-b) is skipped; a valid support for a held rank or past `r_eff` stays `Accepted`, not stored.
- **`supporter_vote_sum` and the late values (D4, DEC-238):** DEC-216's `B_k − cv(d)` (not "the Story 6.4 / FR12 formula"), read through a scoped in-place rewind of the vote engine to `p − 1`, restored on every path; a failed restore re-enters collecting.
- **Lifecycle (D5, DEC-239)** supersedes the lifecycle AC: there is no discard on an FR23 demotion; one lazy predicate (DEC-200's rule, validated blocks only) discards and releases; cleared also at re-entry to collecting and FR5 recovery. 6.4's emission `u`-block half becomes validated-only (DEC-233 amended); AR-025 is the residual until 6.7.
- **The liveness dead end (D6, DEC-240)** flagged by 6.4 / 6.5 is resolved: FR12's replay-completion is anchored at the candidate's own drop at `p`, and while `held < r_eff` the proposer holds a replay that would close `p`.
- **`A` and the bitmap (D7, DEC-241):** O-037 is closed; signers do not count in `A`. The DEC-195 AC's bitmap stays, LSB-first.
- **`late_count` (D8, DEC-242)** is `u16`, as the 6.15 note asked: fixed part 1 339 B at `required_support = 40` with Schnorr, 69 late entries.
- **Scope (D9, DEC-243):** the open seam, the builder (with `post_deviation_header`) and the FR29 step function `approval_step` have no production caller until Epic 8; the FR29 delay's last-emission time is FR46's fifth deadline (8.4); creator exclusivity and the override header on incoming blocks stay in 6.7.
- **The DEC-194 AC** is built by Story 6.16.

### Story 6.7: Incoming Approval-Evidence Validation (FR6, FR9 Tier 3, FR12, FR21, FR27, ADR-015)

> **Added 2026-11-17 (Project Lead, Story 6.6 dev-story): configuration §6 check 20 (DEC-257) is this story's:** chain acceptance refuses a content whose `block_size_limit` cannot hold `HEADER_SIZE + approval_fixed_size(2·required_support − 1, required_support)` (acceptance-only, across two literal-only parameters, like check 16; in `moonblokz-configuration`).

> Appended 2026-10-12 (Project Lead decision). Referenced as E6-7 without story text until now. It validates what 6.4 (subgroup selection) and 6.6 (evidence construction) define, so it runs after both. Today the FR3 pass skips `payload_type=4` blocks (`api.rs`, the `_` arm).
>
> *(Story 6.1 create-story, 2026-10-20, DEC-143)* This story also adds the chain-types `supporter_vote_sum` accessor and the approval arm of the FR21 per-block value, together with the validation; until then every block contributes its header `consumed_votes` (0 for an evidence block by FR27). **Corrected 2026-11-19 (Story 6.7 D2, D7; DEC-259, DEC-264):** the original "so the value is never read unvalidated" is false for side branches: a side evidence block counts its claimed `supporter_vote_sum`, clamped at `VALUE_CAP`, before a switch's Tier 3 judges it, and a junk claim costs one switch attempt (AR-026).

As a blockchain-module developer,
I want every incoming approval-evidence block validated in the FR3 pass and at Tier 3,
So that a deviation-bearing branch gains branch value only from evidence a real subgroup majority signed (FR6, FR9, FR21).

**Acceptance Criteria:**

**Given** an approval-evidence block (`payload_type=4`) on a candidate or on the active chain
**When** it is validated — in the FR3 pass, or at Tier 3 on a forward extension or the FR23 walk
**Then** every supporter belongs to the ADR-015 subgroup for its `proposed_sequence`, the aggregated support signature verifies over the canonical support-message content, the supporter count is at least the FR12 threshold `r_eff` (DEC-172) and at most `MAX_AGGREGATED_SIGNATURES`, and `supporter_vote_sum` equals the FR12 formula. Any failure is exact evidence of invalidity (FR6, FR9, FR12, ADR-015).

**Given** a block above a deviation block on its branch
**When** its creator is not the deviation block's creator
**Then** it is exact evidence of invalidity — at Tier 1 for a direct extension of the active head (FR9, FR16, FR27).

**Given** the approval threshold the evidence is measured against
**When** it is read
**Then** it is the locked literal `required_support`, already refused at acceptance above the backend limit (specification §6 check 3; operating-model I-36).

*Scope: `approval.rs`, `staged_validation.rs`, the shared per-block step (6.0). The signed support-message content is decided at 6.4 (E6-2); this story verifies whatever 6.4 fixes.*

**Given** an incoming approval evidence block
**When** it is validated at Tier 3 or in the FR3 pass
**Then** its late-node list must equal exactly the prefix that fits, in creator order at `p − 1`, of the nodes ranked above the proposer except `u`, with each listed vote equal to the derived value; otherwise it is exact evidence (operating-model I-50; DEC-184). *(Added 2026-10-28, Project Lead decision.)*

**Given** an incoming approval evidence block
**When** it is checked
**Then** Tier 1 verifies the DEC-195 structure from the bytes alone (lengths, `m ≤ 2 · MAX_AGGREGATED_SIGNATURES − 1`, zero bits beyond `m`, `late_count` matching the remaining length, no trailing bytes — the last built in Story 6.6 for every payload type as `content_length() == Some(len())`, DEC-256; `ApprovalView::from_payload` and the type-4 `content_length` arm stay padding-tolerant for FR59 restart recovery, D52) and Tier 3 verifies `m`, a bitmap population of at least `r_eff` equal to the aggregate count, the aggregated signature in rank order, `supporter_vote_sum` and the late-node list. *(Added 2026-10-28, Project Lead decision.)* *(Corrected 2026-11-19, Story 6.7 create-story: 6.6's framing builds the length, `m`, signer-count and trailing-byte checks; the zero-bits-beyond-`m` check is not built and is this story's, in `tier1_gate`'s type-4 arm.)*

*(Story 6.4 create-story, 2026-11-11; DEC-212, DEC-216, DEC-219.)* The `supporter_vote_sum` check uses DEC-216's value, `B_k − cv(d)` with `B_k = h·Σ_{j=0..k} (s_j + vs)`, recomputed from the creator order and votes at `p − 1` (the same projection the late-node prefix check needs), never from the late-node list. Until Story 7.6 the subgroup is validated on 6.4's fixed-currency stub (DEC-212). Flag (DEC-219): the proposer's replay blocks above an approval-less `d` that reach `H` past `p − 1` close `p` by FR58 at intake.

*(Story 6.5 create-story, 2026-11-13; DEC-233.)* FR26 intake's evidence half (iv-a) reads the active chain's payload-type flags: any type-4 block above `d` counts as its evidence. Once this story validates evidence blocks, that check is exact with no change to 6.5's code.

> **From Story 6.16 (2026-11-16):** `aggregate_signatures` and `verify_aggregated_signature` do not refuse a repeated key, so the Tier-3 evidence check must require distinct subgroup signers before calling them. Stack: `receive_block` measures 18.2 KB with k256 (single verify ~10 KB at the bottom); the sequential aggregate check is ~6.3 KB painted; the Core-1 budget is 32 KB (DEC-137).

*(Story 6.6 create-story, 2026-11-16; DEC-238, DEC-239, DEC-241, DEC-242, DEC-243.)*
- **No signer counting (D7):** evidence signers do not count in `A`; the active-set counter stays creators-only and `u16`.
- **Kept here (D9):** the FR16 / FR27 creator-exclusivity check and the I-11 override-header check on incoming blocks (the second AC above), and the `supporter_vote_sum` accessor; 6.6 adds `ApprovalView` with `deviation_sequence()` only.
- **Shared projection (D4):** Tier 3 reads the creator order and votes at `p − 1` and the tip values through 6.6's scoped rewind helper, reused, not rebuilt.
- **Format:** the bitmap is LSB-first and `late_count` is `u16`.
- **AR-025 (D5):** until this story makes the evidence content exact, a signature-verified junk type-4 block naming `p` stops support and discards the proposer's accumulator.

*(Story 6.7 create-story, 2026-11-17 / 2026-11-18.)* The story file reconciles the ACs above against the PRD, the register and the source; where they differ it wins. **All decisions D1–D8 ratified (Project Lead, 2026-11-18/19; proposed DEC-258..265):** D1 the generalized DEC-238 rewind and the run bound (`p + H − 1` / `p + H`; DEC-240's lift withdrawn); D2 the claimed value counts before Tier 3, and `BlockEntry` bit 6 "signatures accepted"; D3 only active-chain evidence stops support (AR-025 closed); D4 the run rules at intake, connect and every forward step, with an `active_open_run` field; D5 the pass's hybrid exact / trusted rule; D6 inline verification, a BLS Core 1 increase reported before any re-fit; D7 a per-block `VALUE_CAP` clamp. **D8:** `W`-aligned clean slots with `K = H` — every block at `s ≡ H − 1 (mod H)` must be clean, enforced here at Tier 2 with configuration check 21 (`H ≥ 3`, `W mod H == 0`); the creator side is Story 8.3's (with 9.4, grace handling 8.5). With slots, an evidence block always fits by `p + H` (D1's validity bound), so DEC-240's "> W" residual is moot.

### Story 6.8: ADR-016 Sequence-Indexed UTXO Input — Wire Format & Resolution (FR6, FR9 Tier 2, FR14, FR39)

> Appended 2026-10-10 at Story 6.0's create-story (Project Lead decision: the code follows the accepted ADR-016, not the reverse; resolves deferred-work D25). Number 6.7 stays reserved for E6-7. **Runs after 9.1 and before 6.0**, because 6.0 rewrites UTXO resolution on top of it.

As a blockchain-module developer,
I want the UTXO input to reference its output by `(block_sequence: u32, output_index: u8)` as ADR-016 and the PRD specify, instead of the superseded `(tr_hash: [u8;32], output_index)`,
So that a UTXO input resolves with a RAM-only ancestor walk plus one storage read instead of a hash scan over the segment, and every input is 28 bytes shorter on the radio.

**Acceptance Criteria:**

**Given** `moonblokz-chain-types`
**When** a UTXO input is built, viewed and hashed
**Then** its body is `block_sequence u32 LE ‖ output_index u8 ‖ signature [u8;64]` (69 B, ADR-016 / algorithm §6.1). `UtxoInputView`, the builder (`add_utxo_input`), the size constants, and the canonical transaction hash / signing preimage all follow it. `tr_hash` is removed, not kept alongside.

**Given** the blockchain FR6 / Tier 2 resolution
**When** a UTXO input is resolved for a consuming block
**Then** the referenced block is found by walking `parent_ref` from the consuming block's parent to the one whose `sequence == block_sequence`: RAM-only, at most `W` steps, active-chain / candidate ancestry only (FR39). `output_index` must be within that block's UTXO-output stream (FR9 Tier 2 structural completion), and its spent bit must be 0 (Tier 3).
- Exactly one storage read is allowed, for the referenced output's address and amount. A read failure is a local error, never `UtxoUnresolvable` (Epic 5 retro §3 item 5).
- `block_sequence ≥ consuming_seq`, or a sequence outside the ancestry, is unresolvable (causality, as today's `>=` rule).

**Given** the mempool
**When** it parses or deduplicates complex transactions
**Then** it uses the new layout. FR14's input-set equivalence compares `(block_sequence, output_index)`.

**Given** the existing tests
**When** the fixtures and builders are migrated
**Then** every UTXO test still discriminates. Add a test where a same-`(sequence, index)` reference resolves on the active branch but not via a side branch (ADR-016 trade-off).

*Scope: `moonblokz-chain-types`, `moonblokz-blockchain` (`spent_bits.rs`, `staged_validation.rs`, `api.rs`), `moonblokz-mempool`. Radio and node are unaffected (blocks are opaque there). KB: no PRD change needed (it already says `(block_sequence, output_index)`). Close D25 and the two `deferred-work.md` UTXO-divergence entries. Excludes: the O(1) block-navigation cache (7.1), FR51 carry-forward (9.5).*

### Story 6.9: Signing-Key Boundary — Storage Control-Plane Split (FR68, FR59; storage ST-FR11, ST-FR54)

> Appended 2026-10-12 (Project Lead decision). Today the blockchain module receives the private key: `initialize_from_storage` and the not-initialized check call `load_control_data()` (`api/restart.rs:101`, `api/genesis.rs:350` since the Story 6.18 split; formerly `api.rs:973`, `:1386`), whose `ControlPlaneData` carries `private_key`, contrary to FR68. Independent of the rest of Epic 6; it can run at any point.

As a blockchain-module developer,
I want the persisted private key reachable only through a dedicated storage call that the node runtime uses,
So that the blockchain module never holds or receives the signing key in any form (FR68), as storage ST-FR11 / ST-FR54 now require.

**Acceptance Criteria:**

**Given** `moonblokz-storage`
**When** control-plane data is loaded
**Then** `load_control_data()` returns own node id, init parameters and the optional chain-configuration block, and no private key (ST-FR11). A separate `load_private_key()` returns the key (ST-FR54). Both backends implement it; the persisted control-plane layout and `init(...)` are unchanged.

**Given** `moonblokz-blockchain`
**When** it reads the control plane (`initialize_from_storage`, the not-initialized check)
**Then** no private-key value reaches it, and its `StorageTrait` test doubles no longer construct one.

**Given** the node firmware boot path
**When** a provisioned node starts
**Then** provisioning (`/I_<node_id>_<key>_` → `storage.init`) and the node's not-initialized check are unchanged, and the node still builds. The runtime handoff — `load_private_key()` → the crypto module — moves to Story 12.1, because no node code instantiates the crypto module yet (Project Lead, 2026-11-19, Story 6.9 D3).

*Scope: `moonblokz-storage` (trait, `backend_memory.rs`, `backend_rp2040.rs`, std and embedded examples, README), `moonblokz-blockchain` (`api.rs` control-plane reads and test doubles), `moonblokz-node` (build check only; the boot handoff is Story 12.1). KB: drop the "not yet implemented" note in `moonblokz-storage-algorythm.md` §C2 and update its method list. On-device data is unaffected (same layout), so an OTA rollback needs no migration.*

### Story 6.10: Received Genesis Blocks — Shape and Content-Match Checks (FR54, FR69, FR9 Tier 1)

> Appended 2026-10-12 (Project Lead decision: owner of the remaining operating-model I-41 checks). Independent of the rest of Epic 6; it can run at any point. Node #0's own `process_genesis` blocks are valid by construction and stay outside it (FR54).

As a blockchain-module developer,
I want blocks #0 and #1 received from the network checked against the fixed genesis shape before the bootstrap exceptions apply,
So that a block cannot claim a genesis exemption by its sequence number alone (FR54).

**Acceptance Criteria:**

**Given** a received block with sequence 0
**When** it passes Tier 1
**Then** its `previous_hash` is the all-zeros sentinel, and it carries node #0's registration (`new_node_id == 0`, the trust-anchor key, FR69) and the node #0 self-transfer; otherwise it is exact evidence of invalidity (FR54, FR9 Tier 1).

**Given** a received block at sequence 0 or 1
**When** a bootstrap exception would apply (the FR54 exceptions list)
**Then** it applies only if both the sequence **and** the content match the fixed genesis description; a block matching on sequence alone gets the ordinary rules (FR54).

**Given** the existing intake and FR3 paths
**When** they key a genesis exception on sequence today
**Then** they use the same sequence-and-content predicate; tests cover a sequence-0 block with a non-zero `previous_hash` and a sequence-1 block whose content is not node #0's configuration.

*Scope: `staged_validation.rs` (Tier 1 genesis predicate), the FR3 pass genesis branches in `api.rs`. KB: update operating-model I-41.*

**Reconciliation notes (create-story 6.10, 2026-11-19; the story file wins where they differ):**
- `api.rs` is split since Story 6.18: the FR3 pass genesis branches are in `api/step.rs` (`derive_block`, `apply_transaction`, `apply_complex`, `commit_block`, the inverses) and `api/switch.rs`; intake in `api/admission.rs`.
- A joining node knows no `initial_total_network_currency` (DEC-079: not configuration, not an init parameter), so block #0's self-transfer amount defines the currency and is not compared; the content match of block #0 is its exact `process_genesis` shape (D2, ratified; the sequences are bound both ways: a node #0 registration at `sequence != 0` is Tier 1 exact evidence).
- Block #1's content half is already enforced for every chain-config block (Tier 1 check (iii), FR17, the pass's `ChainConfigMismatch`); the only seq-1 exception in code (FR36) keys on `seq == 1` and chain-config payload (D4, ratified).
- Also ratified: the received block #0's creator signature is verified at intake, before it can take the single anchor slot (D3), and block #0's transaction signatures are verified (D5).

### Story 6.11: Available-UTXO Bitfield & Tier-1 UTXO-Output Cap (FR9 Tier 1, FR34, FR48, FR51, ADR-016)

> Appended 2026-10-18 (Project Lead decision DEC-132). Runs right after Story 6.8 and before Story 6.0, so 6.0's Ready path is built on the new bit meaning. Pulls operating-model I-07 forward from Story 7.1.

As a blockchain-module developer,
I want the per-block bitfield to mark *available* UTXO outputs (1 = an unspent output exists at that position) instead of spent ones, and every block's UTXO-output count capped at Tier 1,
So that a reference to a missing or spent output is rejected from RAM, the tail-drop UTXO obligation is decided without a storage read, and no UTXO output can fall outside the bitfield.

**Acceptance Criteria:**

**Given** the per-block bitfield in `BlockEntry`
**When** it is renamed and its meaning inverted
**Then** bit *i* is 1 exactly when the block's *i*-th UTXO output (ADR-016 stream position) exists and is unspent on the current derived chain, and 0 otherwise (spent, or no such output); the size stays `SPENT_BITS_BYTES` (32 B), the module, field and accessors are renamed to the available-UTXO meaning, and a block outside the derived chain has all bits 0.

**Given** the FR3 forward pass (and, through the shared per-block step, Story 6.0's Ready path)
**When** a block's effects are applied
**Then** the bits of its UTXO outputs are set while its outputs are iterated, after its own inputs are resolved; the all-zero reset at pass entry and on abort is unchanged, and the spend clears the bit.

**Given** a UTXO input whose bit is 0
**When** the resolver checks it
**Then** it is rejected before any storage read; the read remains only for the declared-amount match (DEC-131) and the address (Story 7.1). Already-spent and out-of-range collapse into one reason; the ancestry and `W` outcomes are unchanged.

**Given** a tail block of a transaction block
**When** `classify_tail_drop` classifies it (FR48, FR51)
**Then** its UTXO obligation is "any bit set", with no storage read; the over-capacity branch of Story 9.1 (review P3) is removed because the cap below makes it unreachable.

**Given** a block whose UTXO outputs (across all its complex transactions) exceed the enforceable `max_block_utxo_output`
**When** it reaches Tier 1
**Then** it is exact evidence of invalidity and is not stored (FR9 Tier 1, FR16); before the durable lock the enforceable value is the bitfield width (`SPENT_BITS_BYTES * 8`), after it the locked parameter (DEC-015 pattern of `block_size_limit`).

**Given** the tests
**When** the story is done
**Then** they cover: bits set on derivation and cleared on spend; a spend of an out-of-range and of a spent output rejected without a read (a counting storage backend); tail classification with no read; the Tier-1 cap below and above the limit, tentative and locked; and a negative check.

*Scope: `blocks.rs`, `spent_bits.rs` (renamed), `api.rs` (pass, resolver), `snake_chain.rs`, `staged_validation.rs`. KB: ADR-016 bit meaning, PRD FR34 and FR9 Tier 1, architecture §6.2, algorithm (spent-bit wording), epics 7.1 AC (`utxo_unspent_bitfield`), operating model I-07 / I-27 / the spent-bit projection.*

### Story 6.12: Twin Blocks — Signature Preimage, Prevention, Detection & Fork-Choice Hold (FR70, FR40, FR57)

As a blockchain-module developer,
I want same-parent equivocation (twin blocks) defined, prevented on the honest side, detected at intake and held in fork choice,
So that a creator who signs two children of one parent can never steer a ready node onto its second twin, and a late-revealed private branch fails outright (FR70, DEC-162, DEC-163).

**Acceptance Criteria:**

**Given** the block-creator signature
**When** a block is signed or verified
**Then** the signature covers the header bytes before the signature field followed by `H(payload)` (90 B, DEC-272), so a header plus payload hash verifies it; the block hash still covers the whole block (chain-types, crypto call sites, FR9 Tier 1).

**Given** the local node about to sign a block
**When** its block tree already holds a child of the same parent that the node created
**Then** it does not sign (FR45, FR70), and FR57 never evicts the node's own blocks above `S_tail`.

**Given** a block admitted at intake
**When** a stored block with the same creator, `sequence` and `previous_hash` but a different hash exists (both signatures valid)
**Then** the twin conflict `(c, s, P)` is recorded for the FR22 comparison and the FR64 record is emitted; blocks of one creator at one sequence on different parents raise no conflict.

**Given** an FR22 comparison whose candidate's first divergent block is a twin of the node's own active block
**When** the candidate carries no verdict-bearing twin evidence for its twin (Story 6.13)
**Then** the node does not switch, whatever the FR21 value says; honest forks (different creators at the divergence point) are unaffected, and the chain keeps extending.

**Given** an FR40 transaction query
**When** a block at or below the confirming block has a known twin within the FR58 switch bound and the active chain carries no verdict for it
**Then** the `Confirmed` response carries the disputed flag.

**Given** replay under AR16
**When** a fixed sequence presents twins, legitimate different-parent blocks of one creator, and honest forks
**Then** detection, the hold and the disputed flag are reproducible (FR63).

*Scope: chain-types (signature preimage), `creator.rs`, `intake.rs`, the FR22 comparison site, `queries.rs`, FR57 eviction guard. KB: PRD FR70, FR40, FR45, FR57; operating model §7.9 steps 1–3, I-42.*

*(Story 6.12 create-story, 2026-11-20; DEC-272..275.)* **Reconciliation note — `implementation-artifacts/6-12-twin-blocks-signature-preimage-prevention-detection-hold.md` wins over the ACs above.** Built here: the 90-byte preimage (DEC-272) and the FR22 hold, derived at the comparison with no conflict state (DEC-273). Moved: intake detection and its FR64 record to 6.13; FR57's own-block exemption to 9.6; the FR40 disputed flag to 10.1 (DEC-274); prevention to 8.3 (DEC-275).

### Story 6.13: Twin Verdict, Twin Evidence Block & Equivocation Penalty (FR71, FR72)

As a blockchain-module developer,
I want the subgroup twin vote, the twin evidence block that records the proof and the verdict, and the `W`-block exclusion of the equivocating creator,
So that a twin conflict is resolved the same way on every node and the equivocator pays for it (FR71, FR72, DEC-164, DEC-165, DEC-175).

**Acceptance Criteria:**

**Given** a twin conflict `(c, s, P)` known to a subgroup member
**When** the subgroup is computed from the state at `P` (seed `H("twin" ‖ s ‖ circulating_currency(P) ‖ c)`, DEC-192; `A` without `c` and FR72-excluded nodes, `r_eff` and `m` as in FR12)
**Then** the member signs one twin vote for its first-adopted twin, at most once per `(c, s, P)`, and none after a restart for a sequence at or below its ready-entry head; votes are relayed under FR26 as radio message type `0x0A TwinVote` — 13 B header (type, sender, `s`, voter) ‖ `c` u32 ‖ `hash(P)` ‖ `hash(chosen twin)` ‖ signature, 145 B with Schnorr, one packet; this story allocates the type in the radio layer (DEC-202, closes O-028).

**Given** the creator entitled at the head of a branch carrying one of the twins
**When** no replay is due at that head extension
**Then** it emits a twin evidence block (`payload_type=5`) with `c`, `s`, `hash(P)`, the other twin's header and payload hash, `c`'s accumulated-vote snapshot, and — when it holds `r_eff` votes for its own twin — the verdict as a signer bitmap plus aggregated signature (reusing `ApprovalAccumulator`); without a quorum it carries the proof only. The block has ordinary `consumed_votes`.

**Given** a twin evidence block at Tier 3 or in the FR3 pass
**When** it is validated
**Then** the proof header has creator `c`, sequence `s`, parent `P` and a valid FR70 signature and differs from the branch's own block at `s`; `s ≥ S_tail`; one per `(c, s)` in the window; a verdict has no bit at a position `≥ m`, at least `r_eff` bits and a valid aggregate (I-43); otherwise the block is invalid (FR16).

**Given** an applied twin evidence block
**When** the FR35 update set runs
**Then** `c`'s accumulated vote is reset (inverse via the snapshot), and `c` is left out of the creator order and of `A` until the block leaves the window (I-44). In the excluded blocks `e + 1 ≤ s ≤ e + W` (the evidence block at `e`) the FR37 step-(2) credit to `c` is dropped, so `c` returns at head `e + W` with accumulated vote 0; a transaction voting for `c` stays valid, and the dropped credit needs no undo record because the exclusion is window-derived (DEC-175, amending DEC-165). *(Added 2026-10-27, Project Lead decision.)*

**Given** a node holding the other twin
**When** it admits a twin evidence block with a verdict for the competing branch
**Then** the Story 6.12 hold lifts for that branch and FR22 may switch; without a verdict the hold stays.

**Given** the block-entry payload-type cache
**When** type 5 is stored
**Then** the cache holds it (a third bit from the free bits 6–7 of `BlockEntry.flags`).

**Given** replay under AR16
**When** a fixed sequence presents a conflict with and without a quorum
**Then** votes, the evidence block, the verdict effect and the exclusion are reproducible (FR63).

*Scope: `approval.rs`, `staged_validation.rs`, `creator.rs`, the creator-order and active-set derivation, the FR37 credit step in `moonblokz-vote` (no credit to an excluded node, DEC-175), `blocks.rs` (flags), radio message type `0x0A TwinVote` (DEC-202). Depends on 6.4 (subgroup, O-030 active-set definition), 6.5 (relay) and 6.12. KB: PRD FR71, FR72; operating model §7.9 steps 4–7, I-43, I-44; O-029 encoding.*

**Given** a twin conflict `(c, s, P)`
**When** the verdict subgroup seed is computed
**Then** it is `H("twin" ‖ s ‖ circulating_currency(P) ‖ c)` (DEC-192). *(Added 2026-10-28, Project Lead decision.)*

**Given** a twin evidence block with a verdict
**When** its signers are encoded or checked
**Then** they use the DEC-195 bitmap encoding (`m: u8` followed by `⌈m/8⌉` bytes over the subgroup ranks), shared with the approval evidence. *(Added 2026-10-28, Project Lead decision.)*

*(Story 6.4 create-story, 2026-11-11; DEC-212, DEC-218, DEC-219.)* The twin seed's currency comes from 6.4's fixed-currency stub until Story 7.6 (DEC-212). Encode the twin seed by the DEC-218 rules (integers LE, unterminated ASCII tag, `mod 2³²` = the digest's last 4 bytes big-endian). Twin votes use the 6.4 non-conflict ring with `kind = 1` (6.4 documents the constant only) and its DEC-219 key form, a 4-byte hash prefix instead of `crc32(hash)`; the same-`p` reuse rule covers support entries (`kind = 0`) only. Flag: FR71's size example uses `required_support = 50`; the default is 40 (DEC-173).

*(Story 6.5 create-story, 2026-11-13; DEC-230, DEC-231.)* The twin-vote dedupe key takes DEC-230's digest form, the first 4 bytes of SHA-256 over the vote's signed fields and its signature, not `crc32(hash(chosen twin) ‖ signature)`; the entry stays `(s, key, voter)`. Reuse 6.5's `SupportDedupe` (FIFO, 128 × 12 B) unchanged. The twin vote's intake surface is open (the architecture has only `receive_support`); decide it here.

*(Story 6.6 create-story, 2026-11-16; DEC-236, DEC-241.)* Verdict signers do not count in `A` (D7), so there is no signer counting here. The verdict bitmap uses DEC-241's bit order (LSB-first). `ApprovalAccumulator` now holds one deviation's ranked subgroup and `r_eff` serialized supports (DEC-236); check the AC above that reuses it for the verdict against that shape.

*(Story 6.12 create-story, 2026-11-20; DEC-273, DEC-274.)* The 6.12 epic AC "the twin conflict is recorded for the FR22 comparison" is not built: no conflict state is kept, and the hold reads the creators of the two first divergent blocks at the comparison (DEC-273). Intake detection, with its FR64 record, moves here: call 6.12's `&self` twin predicate at intake against the stored children of `P`; your twin vote is its first consumer (DEC-274). Three points to decide here: a twin pair arriving before `P` (a `resolve_pending_tails` hook, or FR70's "needs `P` held"); whether to verify an unverified sibling at intake while Collecting (FR70 needs both signatures valid); detection from a twin vote naming a block the node does not hold (FR71). The verdict exception goes into 6.12's hold site in `compare_and_switch` and into 10.1's disputed computation. Correction to the AC above: only bit 7 of `BlockEntry.flags` is free (bit 6 is `FLAG_SIGNATURES_ACCEPTED`, DEC-259).

*(Story 6.13 create-story, 2026-11-20..22; DEC-276..282; `proposal-twin-resolution.md`.)* **`implementation-artifacts/6-13-twin-verdict-evidence-block-equivocation-penalty.md` wins over the ACs above.** The twin vote, the verdict, radio type `0x0A` and the planned Story 6.19 split are superseded: a twin conflict is recorded by a twin fact block (`payload_type=5`) and resolved by an approval round through the deviation machinery, with grace retries (DEC-276); a round opens only at `q ≤ s + H − 1`, its run holds replays until complete, and its subgroup of `(c, s, P, j)` is shared by both sides (DEC-277); the fact block carries the other twin's proof, a snapshot and the round's ranked subgroup (DEC-278); the FR72 penalty is the reset plus an `H`-block credit drop, with no exclusion (DEC-279), found through a 16-bit filter in `BlockEntry` (DEC-280); placement DEC-281; retries are ordinary deviations (DEC-282). 6.13 is the consumer side; the producer is 8.3 / 8.4 / 8.5.

### Story 6.14: Verification-Horizon Retention, `H` Configuration & `W + H` Readiness (FR58, FR48, FR2, FR3)

> Appended 2026-10-29 by Project Lead decision DEC-204 ("append, don't insert"); runs right after Story 6.3. Moved here from Story 9.7, because the horizon retention, the configuration of `H` and the `W + H` readiness work only together, and because without the horizon Story 6.3's evaluability gate admits no switch on a chain at least `W` long.

As a blockchain-module developer,
I want the node to keep the `H` blocks that most recently left the window, `H` read from the chain configuration, a window-anchored join only at length `W + H`, and the FR3 pass to evaluate every FR48 binding whose dropped block it holds,
So that every chain switch inside FR58's bound is validated in place against retained blocks only, a matured chain can switch again, and a skipped replay is exact evidence wherever it can be evaluated (FR58, DEC-159, DEC-160, DEC-177, DEC-204).

**Acceptance Criteria:**

**Given** the configuration module (DEC-160)
**When** a chain-config is accepted
**Then** parameter ID 30 `verification_horizon` (u16, literal-only, default 50) exists, `BuildLimits` gains the caller-supplied `max_blocks` capacity, and acceptance checks `H ≥ 1`, `H < W` (DEC-207) and `W + 2·H ≤ max_blocks` (configuration specification §4.1, §6 checks 14–16); the blockchain passes `MAX_BLOCKS` as that capacity, and the Story 6.3 `H` seam (DEC-166) reads the configured value.

**Given** the active configuration's `H`
**When** the tail advances
**Then** the dropping block stays retained in the verification horizon (below-tail retention `R = H`, replacing the `BELOW_TAIL_RETENTION = 0` constant), keeping its block entry, its available-UTXO bits and the seed-source pointers that name it; the FR19 (v) release step (`SEED_SOURCE_RELEASED`, unlink) applies to the block that leaves the horizon — forks are deleted earlier, when their fork point crosses `S_head − H` (DEC-208); horizon blocks are not part of the active chain (no derived-state contribution, FR60 window unchanged); and FR57 eviction (Story 9.6) never removes one.

**Given** Story 6.3's evaluability gate (`max(A + 1 − W, 0)` at or above the lowest retained block, DEC-204)
**When** the horizon is retained
**Then** the gate coincides with FR58's bound `A ≥ S_head − H`, a matured node switches again, and the replay and the restore resolve every reference below `S_tail` against its horizon block — the AR-018 interim is closed.

**Given** a node entering ready on a segment longer than `W`
**When** the window is established
**Then** only the part beyond `W + H` is released (the Story 9.1 AC3 release keeps the horizon), and a restart rebuilds the retained `W + H` blocks.

**Given** a collecting node whose best segment is not genesis-anchored
**When** the FR2 stopping condition is evaluated
**Then** the segment qualifies only at length `W + H` (the candidate's own configuration); in the FR3 pass over such a candidate with earliest block `a`, a node's accumulated vote is seeded from its first seed source at or after `a + H` (a balance entry, or its registration anywhere in the segment), every check that depends on its accumulated vote is auto-accepted before it, and balance and key seeding are unchanged (operating-model I-47; DEC-177, AR-022).

**Given** the FR3 pass
**When** a block's dropped block `s − W` lies in the segment — every block at `s ≥ W` of a genesis-anchored segment, every block at `s ≥ a + W` of a window-anchored one
**Then** its FR48 binding is evaluated exactly as at a ready-state head extension, and a violation is exact evidence (FR5); a window-anchored block at `s < a + W` keeps pre-window trust (DEC-204).

**Given** replay under AR16
**When** a fixed admission sequence crosses the horizon, a switch within the bound and a `W + H` join
**Then** retention, releases, switch verdicts and the pass's binding verdicts are reproducible (FR63, NFR5).

*Create-story items: revisit the Story 6.2 admissibility predicate with `R = H` (DEC-154); examine whether DEC-177's vote seeding can place the completeness horizon `C` inside the switch bound and what that costs a joiner (DEC-167 residual). Stays with Story 9.7: the switch-bound reclamation (DEC-159, DEC-161), the `chain_heads` eviction order (DEC-188), the switch retry (DEC-193), D56 / O-013. KB: PRD FR2, FR3, FR48, FR58; operating model I-30, I-37, I-47, "Active tail → dropped", §7.4 steps 7–8; configuration specification §4.1, §6.*

*(Ratified at create-story, 2026-11-09, Project Lead; DEC-206..211. The story file `6-14-…md` wins on detail.)* D1: horizon blocks keep `is_on_active_chain`, `Active` status and `parent_ref`; they lie outside the window, so "not part of the active chain" in the second AC means not part of the window, and the root is found by a walk down from the tail (DEC-206). D2: check 15 is `H < W`, not `H ≤ W`; a `W = 1` chain becomes unacceptable (DEC-207). D3: forks are deleted when their fork point crosses `S_head − H − 1` — at the head extension, switch commit or Ready entry — not at the horizon leave, whose release deletes no fork; Stored fragments are reclaimed at `q ≤ S_head − H` (DEC-161 tightened by one); Ready intake refuses a not-already-known block at `S_new ≤ S_head − H`; Story 9.7's switch-bound reclamation and DEC-161 move here (DEC-208). D4: FR21 admissibility is unchanged — the horizon is not counted (DEC-209; closes the DEC-154 create-story item). D5: DEC-177's vote seeding at `a + H` stays here; the DEC-178 credit and its skip at `s < a + H` are Story 7.2's (DEC-210). D6: the completeness horizon `C` is withdrawn and removed, so the DEC-167 joiner residual is gone (DEC-211).

### Story 6.15: Protocol Sizing — `u32` Window, Horizon and Block Size; Block Size as Chain Parameter + Build Capacity (FR56, FR48, FR58; AR9)

> Appended 2026-11-10 by Project Lead decision during create-story 6.4 ("append, don't insert"). It **runs next, before Story 6.4's dev-story**; 6.4's story file refreshes its baselines afterwards. Register rows are assigned at create-story (6.4 has proposed DEC-212..219).
>
> **Why.** The protocol must not carry fixed limits that only suit LoRa. On a higher-bandwidth link, for example directed laser with blocks of about 4 MB, today's protocol-level caps bind:
> - `W` and `H` are `u16` configuration parameters (≤ 65535 blocks);
> - `block_size_limit` is `u16` (≤ 64 KB);
> - `MAX_BLOCK_SIZE = 2016` is a protocol constant of the block format (`moonblokz-chain-types/src/block.rs:37`; configuration specification §6 "kind 1: a constant of the protocol, identical on every build").
>
> What a build can hold (RAM, flash, slot layout) is a **build** limit, so it belongs in `BuildLimits` and the acceptance checks, never in the wire format. No chain exists yet, so widths can still change (specification §4.5).

As a protocol designer and blockchain-module developer,
I want the window, the horizon and the block size declared by the chain as `u32` values, and each build to state the capacities it can actually hold,
So that the same protocol runs a LoRa network on an RP2040 with today's sizes and a high-bandwidth network with multi-megabyte blocks and long windows, with a build that cannot hold a chain refusing it at acceptance instead of the protocol forbidding it (FR56, FR48, FR58, AR9).

**Acceptance Criteria:**

**Given** the configuration registry
**When** IDs 3 `block_size_limit`, 21 `active_chain_length` (`W`) and 30 `verification_horizon` (`H`) are read
**Then**:
- each is `u32` (width 4), with its default unchanged: 2016, 500 and 50;
- the accessors return `u32`;
- checks 6, 14, 15 and 16 are computed without overflow (`W + 2·H` in `u64`);
- the reference build's behaviour on content that declares today's values is unchanged.

**Given** `BuildLimits`
**When** a build states its capacities
**Then**:
- `snake_chain_length_max` and `max_blocks` become `u32`;
- a new `block_size_max: u32` states the build's block buffer capacity;
- `block_size_limit ≤ block_size_max` becomes a caller-limited acceptance check: `check_build_limit`, ID 3 in `CALLER_LIMITED_IDS`, and an absent ID 3 measured by its default. It replaces §6 check 5's comparison with the protocol constant `MAX_BLOCK_SIZE`, and ID 3 moves from §6 kind 1 to kind 2.

**Given** `MAX_BLOCK_SIZE` as a build parameter
**When** a crate sizes a block buffer (chain-types `BlockBuilder` / `MAX_PAYLOAD_SIZE`, storage slots and control plane, blockchain read buffers, vote, mempool)
**Then**:
- it takes the size from the build, not from a protocol constant;
- the protocol keeps only the block format's own constants (`HEADER_SIZE`, the field layout);
- a received block larger than the build's capacity is refused as Unstorable or out of capacity, never as invalid evidence.
- *Create-story decides the mechanism: a const generic threaded through the crates, or a build-time constant (feature / build script). Note that `generic_const_exprs` is not stable, so derived array lengths such as `MAX_BLOCK_SIZE − HEADER_SIZE` cannot be written under a const generic.*

**Given** the block wire format at the build's maximum block size
**When** a payload counts its items
**Then**:
- every count, size or offset field that a block of `block_size_max` can overflow is widened to `u32`. Today those are the `u16` item counts of the transaction, balance and chain-config payloads (`moonblokz-chain-types/src/transaction.rs:842`, `balance.rs:33`, `chain_config.rs:153`);
- the header is unchanged (it has no length field);
- create-story audits every wire format, including DEC-195's evidence layout (`m u8`, `late_count u8`, Story 6.6) and the radio `Support` / `TwinVote` messages, and records each field as widened or bounded by a protocol-level reason.

**Given** the storage crate
**When** the slot and control-plane layouts are derived
**Then**:
- they follow the build's block capacity;
- the control plane's 2-byte `MAX_BLOCK_SIZE` field becomes `u32`, with a format version bump and a documented rollback (AGENTS.md: the flash format is safety-critical);
- the RP2040 backend's one-page constraint stays a property of that build.

**Given** the blockchain's RAM structures
**When** a block length or a window count is held
**Then**:
- `BlockEntry.len` holds the build's maximum block size, and the per-entry and total RAM change is measured on the reference build (`tools/footprint`);
- every `u16` holding `W`, `H` or a block size is widened or bounded by a build assertion;
- Story 6.4's `u16` active-set counter stays a build choice, guarded by `SNAKE_CHAIN_LENGTH_MAX ≤ u16::MAX`.

**Given** the change
**When** it is reviewed
**Then**:
- the existing suites stay green on the reference build;
- new host tests cover acceptance at the `u32` extremes, a configuration with a multi-megabyte build capacity, a payload with more than 65535 items at a large capacity, and the refusal of a block above the build's capacity;
- the KB is updated: configuration specification §4.1 (IDs 3, 21, 30), §4.5 rule 4, §6 checks 5 / 6 / 15 / 16 and kinds; PRD FR56, FR48 and FR58 widths; architecture AR9; the chain-types wire format and the storage format docs; system-constraints §1.

**Given** the network's node cap *(added 2026-11-10, Project Lead)*
**When** a chain is accepted and a registration or balance block is validated
**Then**:
- the cap is chain parameter ID 32 `max_node_count` (u32, literal-only, default 1000), and acceptance bounds it by the build's `MAX_NODES` (`BuildLimits::node_count_max`, a caller-limited check measured by default when absent);
- a registration with `new_node_id ≥ max_node_count`, or a balance block with `max_node_id ≥ max_node_count`, is exact evidence on every node;
- the silent `< MAX_NODES` guards (`api.rs:3920`, `:4088`) are removed;
- ID 31 `grace_period_step_ms` is registered as a data row first, so the registry stays dense (Story 8.5 adds its accessor).

*Out of scope: the LoRa radio-lib's fragmentation limits (transport-specific; a different radio technology brings its own transport), and changing any default value.*

*(Ratified at create-story, 2026-11-10, Project Lead; proposed DEC-220..228. The story file `6-15-…md` wins on detail.)*
- **D1:** the build capacity is selected by mutually exclusive size-tier features in chain-types (`block-size-2016` default, `block-size-65536`); `MAX_BLOCK_SIZE` stays a plain constant. Const generics are feasible, but rejected on cost.
- **D2:** two tiers. MB-class tiers and their buffer strategy are O-038, including the available-UTXO bitfield.
- **D3 (amends the wire AC above):**
  - only the balance-entry count becomes `u32`;
  - the transaction count stays `u16` as a protocol bound of 65 535 per block;
  - `output_index` goes `u8` → `u16`;
  - ID 4 and `utxo_unspent_bits` stay `u16`;
  - the counts are tested with hand-built bytes, because no shipped tier exceeds `u16`.
- **D4:** the mempool stays `≥ MAX_BLOCK_SIZE`, with a `u32` index. A transaction larger than `block_size_limit − HEADER_SIZE − 2` is invalid at intake (Story 7.3).
- **D5:** `BlockEntry.len` / `Rank.len` are plain `u32` (`BlockEntry` 80 B, +2.4 KB RAM).
- **D6:** a block above the build capacity is a local refusal, never evidence. The `BuildLimits` fields are named `block_size_max` and `node_count_max`.
- **D7:** the storage control-plane field becomes `u32` without a version bump (nothing deployed). A stale record loads as `Corrupted` and re-initializes.
- **D8:** IDs 3, 21 and 30 become `u32`. ID 3's ceiling becomes a build check, and its floor stays universal.
- **D9:** chain parameter ID 32 `max_node_count`, bounded by `BuildLimits::node_count_max = MAX_NODES`; ID 31 is registered as a data row first.

### Story 6.16: Crypto Backends for the Node — k256 Schnorr with DEC-194, zkcrypto BLS, Retire the Allocating Backends (AR13, NFR1; DEC-194)

> Appended 2026-11-14 by Project Lead decision during create-story 6.6 ("append, don't insert"). It **runs next, before Story 6.6's dev-story**; *(2026-11-16: create-story 6.16 ratified D1–D8 and split BLS on the chain off into Story 6.17; this story keeps the three crypto backends, the PoP API, the feature forwarding with chain-types refusing BLS, `sha2` 0.11 and the hardware timing.)* 6.6's story file refreshes its D1, AC1 and baselines afterwards. Register rows are assigned at this story's create-story (6.6 has proposed DEC-235..243; renumber as needed).
>
> **Why (measured 2026-11-14, thumbv6m-none-eabi firmware linked without a global allocator, instruction counts under QEMU `-icount`).** The Project Lead's rule: only libraries that compile and run on the devices as `no_std` **and without an allocator** qualify, for Schnorr and BLS alike.
> - `schnorr-crypto-bigint`, the only backend that links without an allocator, is about 650–1 000× slower than a dedicated secp256k1 library (sign 8.1 G, verify 15.9 G instructions: minutes per operation on an RP2040), and its scalar multiplication is not constant-time (double-and-add branching on secret bits).
> - `schnorr-malachite` (the crate's default feature) and `schnorr-num-bigint-dig` allocate on every operation and cannot be fixed by features. The KB's RP2040 timings (system constraints §2.1, DEC-180) were measured on the malachite build, so with an allocator.
> - `bls-bls12_381-bls` 0.5.1 is **forgeable**: `h0(m) = hash_to_scalar(m)·G1` (`src/hash.rs:16-19`) makes every message hash's discrete log public, so one signature yields a valid signature on any message. It also needs a fork to link without `alloc`.

As a protocol designer and blockchain-module developer,
I want the crypto library's node backends to be a constant-time `k256`-based Schnorr implementation carrying the DEC-194 aggregation and a zkcrypto `bls12_381`-based BLS implementation, with the allocating backends removed,
So that every node can sign and verify in a fraction of a second within bounded memory, and BLS stays available for stronger hardware and faster networks where its aggregation pays off (AR13, NFR1).

**Ratified decisions (Project Lead, 2026-11-14):**
- **Schnorr arithmetic:** `k256` 0.14 (RustCrypto), `default-features = false, features = ["arithmetic"]`, **without** `precomputed-tables` (31.7 KB of RAM and 64–97 KB of stack). No C code (the libsecp256k1 shim was faster but is rejected for that reason). Measured: sign about 12 M, verify about 15 M, 40-signer aggregate verify 460–630 M instructions; 34 KB flash; 0 B static RAM; constant-time; NCC-reviewed (2023).
- **Remove** the `schnorr-malachite` and `schnorr-num-bigint-dig` backends (and the crate default that points to malachite).
- **BLS stays**, rebuilt on zkcrypto `bls12_381` 0.9.2 (`default-features = false`, `groups`, `pairings`, `experimental` for hash-to-curve; `sqrt-table` off, it pulls `alloc`), replacing `bls12_381-bls` / `dusk-bls12_381`. Reason: on stronger hardware and fast (non-LoRa) networks its aggregation can pay off. Measured: about 100 KB flash, verify about 772 M instructions, 40-key aggregate verify about 3.6 G. Use the IETF suite `BLS_SIG_BLS12381G1_XMD:SHA-256_SSWU_RO_POP_` (min-sig: 48 B signature, 96 B key), so the wire format is interoperable with other conforming libraries.
- **DEC-194 lands here** (moved from Story 6.6 D1): `aggregate_signatures` takes the signers' public keys as 32 B wire bytes, and the weight seed is `H("aggregate", r₁ ‖ … ‖ rₙ ‖ P₁ ‖ … ‖ Pₙ ‖ message)`; no signer count in the seed. With only one Schnorr backend left, Story 6.6 D1's cross-backend interoperability requirement has no second backend to apply to.

**Scope to settle at create-story (open):**
- the aggregate check as a consensus rule (today's x-coordinate-only comparison also accepts the negated point; with `k256` the full identity check is natural);
- the multiscalar batch size versus the Core-1 stack (4 per batch: 50 KB; 1 per batch: 20.6 KB; a non-MSM path about 5–6 KB, about 1.5–2× slower); Story 6.7 verifies evidence under `receive_block` (12 KB);
- the Schnorr encodings carried over unchanged (x-only keys, `r` = x of R, tagged hashes, deterministic nonces) so that keys and signatures keep their sizes;
- whether `schnorr-crypto-bigint` is kept as a host reference or removed;
- the BLS proof-of-possession at registration and storing validated keys (a 40-key aggregate verify falls from about 41 s to about 9 s with pre-validated keys);
- re-measuring the RP2040 timings on hardware with the new backends, and correcting the KB (DEC-180, system constraints §2.1, crypto implementation doc, the derived network limits);
- an optional ARMv6-M `__aeabi_lmul` override (21–24 % fewer instructions, experimental; about 22 % on curve25519-dalek too);
- **Ristretto255 as the measured alternative to secp256k1** (curve25519-dalek 4.1.3 / 5.0, u32 backend, links without an allocator; same harness and workload, 2026-11-14). Against `k256` 0.14 without tables: sign 11.3 M vs 12.1 M, verify 12.4 M vs 15.0 M, 40-signer aggregate verify 327 M / 18 KB stack vs 460 M / 50 KB. Within a 12 KB stack (Story 6.7's evidence check under `receive_block`) about 1.7× faster (582 M at 8.2 KB vs about 980 M without MSM). Its precomputed tables live in flash (+38 KB, 0 B RAM) and cut sign to 3.5 M. Costs:
  - dalek's multiscalar API needs `alloc`, so the fast aggregate check is about 40 lines of our own Straus code over its public API (825 M with library calls only);
  - a curve change: Ristretto255 rather than raw Ed25519 (cofactor), 64 B wide reduction for nonce and challenge (a 32 B reduction biases the nonce), and the KB's secp256k1 specification rewritten;
  - the u32 / fiat backends were outside the 2019 Quarkslab audit; accept curve25519-dalek ≥ 4.1.3 only (Scalar-subtraction timing fix).
  
  The Project Lead kept `k256` (2026-11-14); revisit only if the 6.7 evidence check's stack or time budget turns out to be the binding constraint;
- **BLS min-sig versus min-pk.** The ratified IETF suite is min-sig (48 B signature in G1, 96 B key in G2): smaller wire artifacts, but `MAX_NODES` × 96 B of keys (about 96 KB at 1 000 nodes). Min-pk (48 B key in G1, 96 B signature and aggregate in G2) halves the node key array and doubles every signature on the wire. Min-sig fits LoRa; min-pk fits RAM-bound builds with many nodes. Decide which suite (or both, per build) BLS uses;
- **a post-quantum migration path (proposed O-039).** No standardized PQ signature fits the consensus path today: ML-DSA-44 (1 312 B key, 2 420 B signature), Falcon-512 (897 B key, FPU-heavy signing), SLH-DSA (signatures of 7.8–49 KB) and MAYO-1 (1 420 B key) break the block size or the `MAX_NODES` key array, SQIsign (65 B / 148 B) is immature and slow on an M0+, and none aggregates compactly. Stateful hash-based LMS / HSS (SP 800-208; 56 B key, about 0.9–1.5 KB signature, SHA-256 only, verification estimated at 0.1–0.5 s on an RP2040, unmeasured) fits the computation but not the block size, the per-key signature budget or a restart-safe state. Signatures, unlike encryption, face no "harvest now, decrypt later" threat, so the migration can wait, provided the protocol keeps a path: a key-type or version tag in registration and the key table, and a signed key rotation. Decide whether to reserve these now, and whether LMS / HSS is used for low-volume signatures (OTA firmware images, the trust anchor / node 0, chain-configuration blocks).

> **Built (dev-story 6.16, 2026-11-16).** Schnorr is BIP-340 through `k256::schnorr` with the DEC-194 aggregate (sequential, no MSM) and a proof of possession; BLS is zkcrypto `bls12_381` in both variants (`bls-min-sig`, `bls-min-pk`); features `schnorr` / `bls-min-sig` / `bls-min-pk` are forwarded through the stack and chain-types refuses BLS until 6.17. Measured: every scheme links on thumbv6m without an allocator; the k256 verify frame (~10 KB) raised the blockchain's peak stack to 25.1 KB (`process_genesis`), so Core 1 is 32 KB (DEC-137 amended, Project Lead). RP2040 timings: the `crypto_timing` UF2s await the Project Lead's run (D7).

### Story 6.17: BLS on the Chain — Backend-Derived Wire Layouts, Signature-Scheme Chain Parameter, BLS RP2040 Profiles, Three-Backend Test Matrix (AR13, NFR1; FR8, FR56)

> Appended 2026-11-16 by Project Lead decision during create-story 6.16 ("append, don't insert"): BLS on the chain was first brought into Story 6.16, then split off after its second validation. **Runs after Story 6.16 is merged; Story 6.6 does not need it.** The story file (`6-17-…md`) carries the ratified decisions under their 6.16 numbers D9–D13 (proposed DEC-251..255).

As a protocol designer and blockchain-module developer,
I want the whole chain stack to build, run and pass its tests under `schnorr`, `bls-min-sig` and `bls-min-pk`, with every wire layout derived from the scheme's sizes, the chain naming its scheme, and measured BLS profiles for the RP2040,
So that a deployment can choose BLS where its aggregation pays off without a second chain implementation (AR13, NFR1; FR8, FR56).

**Ratified decisions (Project Lead, 2026-11-16):** D9 wire layouts derived from the crypto constants (exact sizes per backend); D10 chain-config ID 33 `signature_scheme` checked against `BuildLimits::signature_scheme` in `accept_content`; D11 the UTXO address stays the raw key (hash addresses considered, not planned); D12 BLS RP2040 profiles built and measured (per-scheme `MAX_NODES` and Core-1 stack); D13 every crate's suite under all three schemes, crypto crates optimized in debug runs.

### Story 6.18: `api.rs` Module Split — Child Modules of `api`, No Behaviour Change (refactor; AR3)

> Added 2026-11-19 by Project Lead decision (proposal `implementation-artifacts/proposal-api-module-split.md`, D1–D4 accepted). **Runs right after the Story 6.7 PRs merge, before the next feature story**, with no other `moonblokz-blockchain` branch open.

As a blockchain-module developer and reviewer,
I want `src/api.rs` (26 707 lines; 65 % inline tests) split into child modules of `api` by responsibility,
So that each FR area is reviewable and readable on its own, without widening any field's visibility and without changing behaviour or footprint.

**Decisions (Project Lead, 2026-11-19):**
- **D1 — production boundaries:** 15 files as in the proposal, the largest about 1 060 lines. They are `api/mod.rs`, `outcomes.rs`, `genesis.rs`, `acquisition.rs`, `restart.rs`, `admission.rs`, `step.rs`, `forward.rs`, `switch.rs`, `window.rs`, `support.rs`, `proposer.rs`, `evidence.rs`, `chain_config.rs` and `calls.rs`.
- **D2 — tests:** the tests move to `api/tests/` and mirror the production modules. Shared fixtures go to `api/tests/fixtures/`. Story numbers stay in the doc comments.
- **D3 — placement:** this story, run right after the 6.7 merge.
- **D4 — scope:** `api.rs` only.

**Acceptance Criteria:**

**Given** `Blockchain`'s fields stay private in `api/mod.rs`, and child modules see them (Rust privacy is module-based)
**When** the logic moves into child modules
**Then**:
- the only added visibility is `pub(super)`, for items called across child files (89 of 188 measured);
- no new `pub` or `pub(crate)` is added;
- the public API is identical: the same `pub` items at the same paths, with the outcome types re-exported from `api/outcomes.rs`.

**Given** the pre-split suite
**When** the split is complete
**Then** the same test names pass under `schnorr`, `bls-min-sig` and `bls-min-pk`: the sorted `cargo test -- --list` output is identical modulo the module path.

**And**:
- the footprint is unchanged under all three schemes: `tools/footprint/footprint.py --base moonblokz-blockchain=<pre-split>` reports the same flash, static RAM, per-root stack and Core 1 gate. Any byte difference is explained before merge (`codegen-units = 1` + LTO);
- clippy `-D warnings` per scheme, `cargo fmt --check`, Miri `init_` and the dep-graph gate are green.

**And** the history is reviewable:
- The commits are, in order:
  1. a pure `git mv src/api.rs src/api/mod.rs`;
  2. the test move;
  3. the production split.
- Each commit builds and passes the suite.
- Each commit is verbatim apart from visibility tokens, `use` lines and `mod` lines. This is checked with `git diff -M -C --color-moved` and a script that compares the multiset of source lines.

**And** the records are updated:
- architecture §4.1, §4.2 and §9.2 name the `api/` child modules;
- DEC-171 gets an as-built note;
- a new decision row states that `Blockchain` logic lives in child modules of `api` with `pub(super)`, never through sibling-module field widening;
- a project-context rule says to cite code by file and function name, not by line number.

**Out of scope:**
- renames, signature changes, logic edits or deduplication (a duplicate found during the move goes to `deferred-work.md`);
- moves into the sibling modules;
- splitting `chain_heads.rs` or `staged_validation.rs`.

## Epic 7: Transaction Processing & Balances (mempool integration)

Turn accepted blocks and submitted transactions into authoritative value state. This epic **owns the steady-state ready-mode value layer** and pays off the seams the spine epics tagged forward: the FR34 derived-projection set as an authoritative queryable surface plus the block-navigation-and-UTXO cache (the existing `BlockEntry` table with its per-block available-UTXO bitfield, built and maintained by Stories 6.8 / 6.11 / 6.0 / 6.3 — reconciled 2026-11-25), the FR35 two-trigger incremental maintenance that keeps those projections current on forward extension and chain-switch, the FR36 canonical creator-crediting rule (mining reward + transaction fees + replay reward) with its balance-invariant validation, the FR14 ready-state transaction-intake classification, the FR31 / FR32 mempool drive against the Epic 2 `mempool` crate (add-on-accept and chain-change reconciliation), and the FR15 / FR13 consumer-surface reactions (deferred-transaction re-evaluation and the re-dissemination addendum).

Scope discipline — three layering facts make this epic consistent with what came before. (1) **Projection ownership:** Epic 5's FR3 processing pass *introduced* the per-block forward-application + crediting arithmetic to reconstruct and validate a candidate chain in a batch; Epic 6's FR23 introduced per-block *reversibility* (apply / undo) for the chain-switch walk. Epic 7 now *owns* the FR34 projection-as-queryable-surface + cache contract (Story 7.1) and the FR35 unified steady-state two-trigger incremental maintenance (Story 7.2), and defines the FR36 canonical crediting rule — the batch (FR3) and incremental (FR35) results must be identical (NFR5). (2) **The FR35 chain-switch trigger *is* the Epic 6 FR23 walk:** FR35 forbids diff-patching during chain-switch, so Story 7.2 **extends** the shared per-block step (`derive_block` / `commit_block`, `api/step.rs`) and its exact inverse (`undo_committed_block`, `api/switch.rs`), which Stories 6.0 / 6.3 already built and which the FR3 pass, the head extension and the switch walk all run — it plugs into the walk, it does not re-implement traversal (reconciled 2026-11-25). (3) **The FR32 mempool reconciliation wires into the reversible-projection seam Epic 6 framed** in the FR23 walk (backward reintroduce / forward remove), and into the FR35 forward-extension trigger; the Epic 2 `mempool` crate supplies the FR30 add / remove / compaction and FR33 randomized eviction this epic drives. One determinism caveat is explicit: **FR13 re-dissemination selection is intentionally non-deterministic** (a per-call, unseeded, non-replayable random choice that broadens network coverage) and is the one path in this epic deliberately *outside* the FR63 / AR11 deterministic-replay guarantee — chain-logic state transitions remain fully deterministic. *(Superseded 2026-11-25 by DEC-310 (E7-8): the selection draws from a per-node seeded stream — still divergent across nodes, whose seeds differ, but replayable from each node's own seed (FR63) and harness-controllable (NFR26); "unseeded, non-replayable" above no longer applies.)*

*FRs covered: FR13, FR14, FR15, FR31, FR32, FR34, FR35, FR36 (with the FR6 / FR9 `mined_amount` = `mining_reward` check, Story 7.2), FR56 (Story 7.6, the circulating-currency chain-info value). Relevant ARs: AR3 (module decomposition — `node_info.rs` for the SoA balance / public-key / seed-source / max-node-id projections, `available_utxo.rs` for the block-navigation-and-UTXO cache, `intake.rs` / `staged_validation.rs` for transaction classification), AR4 (single-outcome scheduling-pull — `ReceiveTransactionOutcome::{AcceptedToMempool, AlreadyConfirmed, DuplicateInMempool, Deferred, Rejected, NotReady}`, FR13 addendum on `ReceiveBlockOutcome`), AR9 (build capacity — the `Blockchain` const generic `AVAILABLE_UTXO_BYTES` (4 B = 32 outputs in the reference profiles, DEC-318; a fixed 32 B constant until Story 7.1), its bit count handed to configuration acceptance as `BuildLimits::utxo_unspent_bits`, `MAX_NODES` per RP2040 profile (1 000 / 258 / 211, DEC-300), cache slots = block-storage slots (`MAX_BLOCKS`), the mempool's `Mempool<COMPACT_BYTES, MAX_ENTRIES>` (DEC-088); `MAX_BLOCK_SIZE` is a chain-types feature tier, not a const generic, DEC-220), AR11 (PRNG — deterministic for chain logic; the mempool eviction stream is the seeded `derive_subseed(b"mempool")` (DEC-090, DEC-201); FR13 selection: its own per-node seeded stream, DEC-310), AR13 (`CryptoTrait` — signature verification at classification), AR14 (chain configuration through `moonblokz-configuration`'s `Config: ChainConfigTrait` — the fixed stub was retired in Story 5.8; values come from `active_configuration()` accessors: `W` = `active_chain_length()` (ID 21), `max_utxo_outputs()` (ID 4 `max_block_utxo_output`), `mining_reward()` (ID 5, accessor added by 7.2), `registration_price()` (ID 24), `tx_fee_per_byte_min/max` (IDs 25 / 26), `replay_block_reward()` (ID 28); chain-info reads are bound with `with_chain_info` (specification §4.6 rules 4–5); `S_tail` is derived state, mempool capacity is compile-time), AR16 (std-host harness). Relevant NFRs: NFR1 (bounded memory — fixed cache slots, fixed mempool capacity within the 24 883 B reservation of system-constraints §3.4, `MAX_NODES`-bounded SoA), NFR5 (batch FR3 ≡ incremental FR35 reconstruction equivalence), NFR18 (mempool capacity pressure: deterministic seeded eviction, Story 7.4), NFR25 (deterministic replay of FR14 / FR15 / FR32), NFR26 (the FR13 production non-determinism must be bounded and harness-controllable, DEC-310). (AR9 / AR14 / NFR cites reconciled 2026-11-25; FR63 / NFR5 / NFR25 replace the earlier NFR18 cite for classification.)*

#### Epic-start reconciliation (2026-11-25)

Run per DEC-119 and Epic 6 retro action 3, after Stories 12.1 / 12.2 (DEC-285). Every story's ACs were checked against the PRD FRs and the source on `main`: blockchain `53f25ec`, mempool `b121a73`, vote `d578a21`, configuration `e723f76`, chain-types `5a7d4d7`, info `4113cfd`. Pure stale citations (AR14 stub, NFR18, `UTXO_UNSPENT_BITS`, `api.rs`, ratified rules the ACs had drifted from) are corrected **inline**, marked "reconciled 2026-11-25". Everything else is in a **Reconciliation notes (2026-11-25)** block under each story; where a note and the original AC disagree, **the note wins**. Deferred-work owners are in `deferred-work.md` → *Owner triage — Epic 7 reconciliation pass*.

**What the source shows.** The value-layer substrate the epic describes as new already exists: the projections (`node_info.rs` balances / keys / `seed_source_idx` / watermark, the vote engine, `BlockEntry` as the navigation-and-UTXO cache with its available-UTXO bits), the shared per-block step and its inverse on all three paths (FR3, head extension, switch walk), the creator credit and its undo, and the build-limit check on ID 4. None of the 7.3 / 7.4 / 7.5 rules is built, and `moonblokz-blockchain` does not yet depend on `moonblokz-mempool`. The real new work is:
- **7.1:** complex-transaction input signatures (I-21, DEC-196).
- **7.2:** DEC-176 / 178 / 184, FR36(c), the `mining_reward` check, and a chain-info source inside the per-block step.
- **7.3:** the whole FR14 classification plus the fee / price / anchor / self-vote rules and the DEC-196(b) `< W` bound.
- **7.4:** the first mempool link and the FR32 hooks.
- **7.5:** FR15 and the FR13 addendum.
- **7.6:** the currency total.

**Decisions — recommended by the reconciliation pass, all ratified by the Project Lead on 2026-11-25** (decision register DEC-303..317: E7-1 → DEC-303, E7-2 → DEC-304, E7-3 → DEC-305, E7-4 → DEC-306, E7-5 → DEC-307, E7-6 → DEC-308, E7-7 → DEC-309, E7-8 → DEC-310, E7-9 → DEC-311, E7-10 → DEC-312, E7-11 → DEC-313, E7-12 → DEC-314, E7-13 → DEC-315, E7-14 → DEC-316, E7-15 → DEC-317, E7-16 inside DEC-303). The "Owner / when" column keeps where each is built; a "now" decision no longer waits. The DEC-304 definition: the circulating currency counts the available UTXO amounts **inside the active-chain window** (amends DEC-192).

| ID | Decision | Owner / when | Recommendation | Rejected |
|---|---|---|---|---|
| E7-1 | 7.1's scope: its ACs 1–6 describe building structures that exist | 7.1, **now** | Retitle 7.1 "Complex-Transaction Input Signatures & FR34 Projection Audit". ACs 1–6 become verification-only against the existing representations (`BlockEntry` / `NONE_REF` / `seed_source_idx`, permitted by PRD FR34's equivalence clause). The deliverables are the DEC-196 input signatures (UTXO and balance inputs), E7-6, and the continuation-path stack measurement (deferred-work, Epic 6 retro action 5). | Keeping the cache-construction framing: it would rebuild existing structures. |
| E7-2 | The "O(1) UTXO value cache" (retro obligation for 7.1; 7.6 AC1 presumes it) | 7.1 / 7.6, **now** | Won't-do. One block read per UTXO input stays; it also yields the address that I-21 verifies (`utxo_output_of`, `api/step.rs:1043`). 7.6 becomes a running total from block bytes, initialised by one in-window scan (E7-15). Amend DEC-212's rejected-alternative reasoning ("a window-anchored joiner cannot start it without 7.1's UTXO value cache"), which this removes. Closes deferred-work D28's remainder. | A per-output amount array (600 slots × 256 outputs × 8 B ≈ 1.2 MB, infeasible). A `u64` unspent sum in `BlockEntry` (80 → 88 B, +4.8 KB at 600 slots, eats the BLS margins, and only speeds up a one-time initialisation). |
| E7-3 | No chain-info source exists inside the per-block step; the only bound site is the head (`api/chain_config.rs:549`, `chain_info_at_head` :568). Deferred-work D58 | 7.2 builds it, 7.3 binds to it, **now** | 7.2 builds the pre-state source and the rule-5 skip. Its first consumers are ID 5 `mining_reward` and ID 28 `replay_block_reward`. 7.3 binds ID 24 `registration_price` and the fee policy (IDs 25 / 26) to it. 7.2 also binds the FR29 replay delay (ID 27), which `api/proposer.rs:655-667` reads unbound against DEC-197 (head post-state). | Everything in 7.3: 7.2's `mining_reward` check would ship with an unbound handle and fall back, breaking rule 5. Everything in 7.2: the price check itself is 7.3's AC. |
| E7-4 | FR36(c) replay reward: the epics give it to 7.2, the source comment says "FR36(c) is Epic 9" (`api/step.rs:368`) | 7.2, **now** | 7.2. Whether a block is replay-bearing is decidable from its bytes (non-genesis type 3, any type 2, a zero-input complex transaction). The credit belongs in `commit_block` and its exact inverse in `undo_committed_block`. Fix the source comment. | Epic 9: every replay story would then touch the credit and its inverse, and creator balances stay wrong until then. |
| E7-5 | Already-confirmed (FR14) and the FR6 window duplicate check (I-22, deferred-work D31) have no AC. 7.3's DEC-174 AC says "with it the FR6 duplicate check over the window is complete", but no duplicate check exists (no such `ValidationReason`, `api/mod.rs:235-311`) | 7.3 create-story (may split off a story) | 7.3 owns both. Use a fixed, deterministic filter over the window's balance-side uniqueness keys, with an exact rescan on a hit, RAM-budgeted and measured. Under DEC-139, create-story first checks whether existing state already settles it. | A full key set (infeasible RAM). A per-intake scan of `W` blocks (hundreds of reads per transaction). Leaving I-22 unbuilt: a transaction can be included twice once the mempool feeds blocks. |
| E7-6 | The 7-byte complex transaction with no inputs and no outputs is refused nowhere (deferred-work, 6.15) | 7.1 create-story | Refuse it structurally at Tier 1 (a complex transaction needs at least one output); 7.3's intake reuses the predicate; 9.5 adds carry-forward genuineness. 7.1 is the recommended owner because it builds the complex-transaction validity side. | Deferring to 9.5: the transaction stays admissible to the mempool in the meantime. |
| E7-7 | FR32 step (2) matching and step (1) re-add status | 7.4 | Step (2) removes by FR14 uniqueness key, not exact bytes. `confirm_by_block_acceptance` (mempool `lib.rs:587`) compares bytes, so a same-key variant survives and could be included again. Step (1) re-adds as Deferred and unverified; FR15 promotes at completion. | Byte equality (leaves includable duplicates). Re-adding as ordinary: it would be classified mid-walk against the leaving branch's keys. |
| E7-8 | FR13 random source. The header and 7.5 say "unseeded, non-replayable", following FR13 ("need not be seeded", explicitly outside FR63). But FR63 says "any randomized behavior within the module … shall be driven by a seeded pseudo-random generator", and NFR26 requires production non-determinism to be harness-controllable | 7.5; PRD wording at ratification | A separate seeded sub-seed (`derive_subseed(b"redissemination")`). The node seeds already differ (12.1 D8, `RoscRng`), so nodes still diverge, which is FR13's whole rationale, while a harness that fixes the seed replays it (FR63, NFR25 / NFR26). It leaves the eviction stream untouched. Then reword FR13's "need not be seeded" into "per-node seeded, not consistent across nodes", and amend the header sentence and 7.5's AC. | Unseeded entropy: the `no_std` core has no entropy source, and it breaks NFR26. Reusing the mempool's eviction PRNG: it couples two streams, so a re-dissemination draw changes later evictions. |
| E7-9 | Inverted fee range `min > max` (specification §4.5 rule 6, "resolved by this consumer"; deferred-work D47) | 7.3 | No fee is valid, so every non-exempt transaction fails. Deterministic, and it exposes the misconfiguration. | Swap or clamp: it invents a range the chain never declared. |
| E7-10 | `registration_price` comparison (the PRD is silent) and the genesis exemption | 7.3 | `price == configured price` at the pre-state, skipped where the value is not served (E7-3). Block #0 is exempt (FR54): its shape forces fee 0 and price 0 (`staged_validation.rs:647-656`), while ID 24 defaults to 100. | `≥`: it lets a wallet burn arbitrary amounts and blurs the evidence. |
| E7-11 | FR14 "parse failure → Rejected", but `receive_transaction` takes an already-parsed `TransactionView` | 7.3 / Epic 12 bridge | The bridge maps `TransactionView::from_bytes == None` to Rejected, as for supports (`api/outcomes.rs:272`). | Changing the API to `&[u8]`: churn, and inconsistent with `receive_block`. |
| E7-12 | Insufficient balance at intake (FR14 is silent) | 7.3 / 7.5 | Deferred, because a future credit can cure it. FR15's re-classification of Deferred entries replaces the crate's balance-only `recheck_eligibility` (mempool `lib.rs:625`), which recomputes every entry and can demote ordinary ones. | Accepted: the mempool fills with unincludable entries. Rejected: fails FR14's "cannot become valid" test. |
| E7-13 | The mempool at the DEC-205 Ready → Collecting re-entry (`reenter_collecting`, `api/switch.rs:271`) | 7.4 | Clear it, matching the FR59 restart equivalence DEC-205 cites. The crate gains `clear()`. | Keeping it: no FR32 trigger exists for FR3 → Ready, and the verified bits would be stale. |
| E7-14 | FR13 addendum shape. PRD FR10's outcome mapping names `AcceptedAndSendReDisseminatedTx(TransactionView)`, but today's `ReceiveBlockOutcome` (`api/outcomes.rs:252-266`) has no lifetime, and its support variant is owned (DEC-215). Precedence is already ruled: one component per call, the rest through the following `NextCall` calls (PRD FR10, 2026-10-12) | 7.5 | A variant carrying the transaction's 32 B hash, which the bridge resolves through a read-only mempool accessor in the same task. Amend the FR10 mapping. | A borrowed `TransactionView` (the PRD's name): it adds a lifetime to the public enum and holds `&mut self` borrowed across the bridge's send. An owned copy: up to a block's size per outcome (DEC-136). |
| E7-15 | 7.6 at a position below the head: the subgroup seeds read the currency at `p − 1` / `P` (`api/proposer.rs:150`, `api/support.rs:837`, `api/fact.rs:439`) | 7.6 | Head total minus the exact per-block deltas along at most `H` retained blocks (FR58 bounds every position judged in Ready). Compute it once per open approval or twin round and carry it; in the FR3 pass, read it in-step. | A `u64` per `BlockEntry` (+4.8 KB). Head-only values: wrong once the block at `p` is active, so a consensus split. |
| E7-16 | Mempool RAM | 7.4 | No new decision. The mempool's 24 883 B is already inside system-constraints §3.4's total, so the DEC-300 margins (3 649 / 4 499 / 2 857 B) remain after it. 7.4 measures the linked mempool against that reservation. `IndexEntry` stays 32 B with a verified flag (the bools fit the padding). | Re-fitting the profiles in advance: a node count is chain-compatibility-relevant (DEC-228). |

**Knowledge-base edits (done in moonblokz-info PR #94, branch `epic-7-reconciliation`; terminology normalised everywhere):**
- PRD FR34 and specification §4.1 row 4: `UTXO_UNSPENT_BITS` / `UTXO_UNSPENT_BYTES` → `AVAILABLE_UTXO_BYTES` / `BuildLimits::utxo_unspent_bits`; spell the parameter `max_block_utxo_output` (the PRD spells it `max_block_UTXO_output`).
- PRD FR14 Deferred ("enforced by the mempool-aging tick of FR46") and FR15 ("intake-time window-expiry") → FR32 step (3); FR46 has no such tick.
- PRD FR32 (3): add UTXO-reference expiry (`block_sequence ≤ S_tail`, DEC-196). This is the retro's "UTXO-input mempool expiry"; no FR or AC had it.
- PRD FR33 Case 1(a) ("drawn from the non-own set") → align with DEC-082 / DEC-089 and the crate (`lib.rs:380-421`: a non-own arrival joins each draw).
- Decision register DEC-196: unchanged — its "code:" note names where the `< W` bound is to change, not a built state (corrected reading, 2026-11-25); 7.3 builds it.
- DEC-212's rejected-alternative reasoning (E7-2 → DEC-304); DEC-192's definition; DEC-083 / DEC-009 cross-references; operating model I-22, I-36, new I-55, the projection table (circulating currency) and §7.7; the FR digest rows FR12 / FR13 / FR32 / FR33 / FR34 / FR63; specification §4.6 rule 5 (side-block Tier 2 declines; the stale "per-node snapshot until 7.2" paragraph) and the chain-info ID 2 note; ADR-015's currency definition.

**Cross-epic consequences recorded here:**
- The Epic 8 header's AR14 "stub" citation is corrected the same way (below).
- Story 8.5 gains the precondition "7.6 has landed" (DEC-212; note under 8.5).
- Story 9.3's first two ACs (incremental `seed_source` maintenance and its bounded backward-scan restore) are already built (6.0 D9, 9.1, 6.3 / DEC-169); flagged for the Epic 9 re-reconciliation (note under 9.3).
- The Epic 12 radio story gets the E7-11 parse mapping.
- The FR3 continuation-path stack peak (Epic 6 retro action 5) moves to 7.1, which adds input-signature work to exactly that path.

**Chores ratified 2026-11-26 (DEC-319..328, the pass's open items):**
- **Now, beside 7.1:**
  - the host-side full-store restart count (DEC-319, O-048);
  - `#![forbid(unsafe_code)]` in chain-types, configuration and storage (DEC-326);
  - the `footprint.py` VM-mnemonic gate (DEC-327).
- **Before Epic 8:** the 6.7 defensive-branch review (DEC-325).
- **Before the Epic 12 radio story:**
  - the `"MBCFG"` content-signature domain tag (DEC-321, AR-028; built 2026-12-30);
  - the rp2040 storage repair / unparseable-config fixes (DEC-324; built 2026-12-30);
  - the restart-latency mitigation ruling (DEC-319).
- **Epic 12 remainder:** watchdog + `HardFault` reset + boot-loop counter (DEC-322; built in Story 12.4, DEC-431); re-genesis over a partial genesis (DEC-323).
- **Epic 9 re-reconciliation:** O-026's release-and-re-fetch (DEC-320) gets its owner, 9.6 or 9.7.

**Proposed order:** 7.1 → 7.2 → 7.7 → 7.3 → 7.4 → 7.5 → 7.6, with 7.6 and 7.7 before 8.5 (7.7 split off 7.2 on 2026-11-26, DEC-336). 7.3's Accepted means "signatures verified" (note 2026-11-17), which needs 7.1's input signatures for complex transactions. 7.4 needs 7.3's classification. 7.6 needs 7.2's per-block deltas (FR36(c) included).

### Story 7.1: Complex-Transaction Input Signatures & FR34 Projection Audit (FR34, FR6, FR9; DEC-196, DEC-303)

> Retitled 2026-11-25 (DEC-303, E7-1); formerly "The Six Derived Projections & the Block-Navigation-and-UTXO Cache". The original ACs below stand as verification-only per the reconciliation notes.

> 2026-10-18 (DEC-132): the intake cap on a block's UTXO-output count and the bitfield's meaning (1 = available, not 1 = spent) are delivered by Story 6.11; read the bitfield ACs below with that meaning.

As a blockchain-module developer,
I want the FR34 derived-projection set established as the authoritative, recomputable queryable surface — including the block-navigation-and-UTXO cache that completes Epic 4's reserved per-block UTXO bitfield (`available_utxo`, Story 6.11),
So that every ready-state consumer (transaction classification, balance/value queries, signature verification, UTXO validity) reads from one coherent projection of the active chain within a fixed memory budget (FR34).

**Acceptance Criteria:**

**Given** the Epic 4 block-tree, the Epic 5 reconstruction primitive, and the Epic 3 vote registry
**When** the FR34 projection set is established (`node_info.rs`, `available_utxo.rs`)
**Then** it defines the six derived projections: (1) per-node **balance**; (2) per-node **accumulated vote** (owned internally by the Epic 3 vote module per FR37); (3) per-node **public-key mapping** (`node_id → public_key`); (4) the **block-navigation-and-UTXO cache**; (5) the **max-node-id watermark**; and (6) the per-node **`seed_source_sequence`** (FR50) — all six **fully recomputable from the active chain plus the `snake_chain`-preserved replay blocks**, none of them durable blockchain truth.

**Given** the block-navigation-and-UTXO cache
**When** its layout is implemented
**Then** it is a compile-time-fixed-size in-memory cache with **one slot per block-storage slot** (reusing the Epic 4 block-tree navigation metadata as this cache), each occupied slot holding `sequence: u32`, `hash`, `parent_slot_index: u32` (sentinel `slot_count + 1` = parent not present), and the available-UTXO bitfield `available_utxo: [u8; AVAILABLE_UTXO_BYTES]` (`1` = the output exists and is unspent, `0` = spent or no such output (DEC-132, Story 6.11), row-continuous layout — transaction-by-transaction in block order, output-by-output within each transaction); it is **not durable** and is rebuilt from the durable block-tree on restart (FR59).

**Given** the build's available-UTXO capacity (`AVAILABLE_UTXO_BYTES · 8`, handed over as `BuildLimits::utxo_unspent_bits`) versus the chain-config `max_block_utxo_output` (ID 4)
**When** a chain-config block is validated
**Then** `max_block_utxo_output` must not exceed the build's capacity (a config exceeding it is structurally rejected on chain-config intake per FR8 — built in Stories 5.7 / 5.8: `check_build_limit` inside `accept_content`, wired in `api/admission.rs` with `BUILD_LIMITS`; verification only, reconciled 2026-11-25); configs smaller than the cap use only the first `max_block_UTXO_output` bits per block; the per-block intake bound on the cumulative UTXO-output count is delivered by Story 6.11 (Tier 1, DEC-132/DEC-133).

**Given** the unspent-UTXO set
**When** UTXO-input validity is evaluated (ADR-016)
**Then** **no separate live UTXO set** is maintained — the unspent set is defined implicitly by all output positions whose bit is `1` across the cache's currently in-window slots — and the cache lets the module follow ancestry by `parent_slot_index` hops and check available-UTXO bits without re-reading block bytes.

**Given** the FR24 coherence boundary
**When** any projection is exposed to a caller
**Then** the module shall never expose an inconsistent combination of these projections across the boundary (no mix of pre-/post-update values) — establishing the queryable surface that Epic 5 deferred and that the Epic 10 query stories will read.

**Given** a fixed active chain replayed under AR16
**When** the projections are recomputed
**Then** the resulting six projections are byte-for-byte identical to the Epic 5 FR3 batch reconstruction of the same chain (NFR5 batch ≡ incremental equivalence).

**Given** a complex transaction with UTXO or balance inputs
**When** its input signatures are produced or verified
**Then** each input signs the transaction's full serialized bytes with every input's signature field zeroed, with its own key (UTXO input: the referenced output's address; balance input: the `initializer`'s key), so the `vote` field and all inputs and outputs are committed (DEC-196, closes OG-013). *(Added 2026-10-28, Project Lead decision.)*

*(Story 6.15 create-story, 2026-11-10.)* The UTXO input's `output_index` is `u16` (DEC-222); the input signature preimage (algorithm §6.1) covers it.

*(Story 6.7 create-story, 2026-11-18; D2, Project Lead.)* `BlockEntry` bit 6 is "signatures accepted": the block's Tier-3 signature checks are final for this node (set at commit, together with bit 5 by `mark_signatures_accepted`), and `derive_block` skips them when it is set (restores, repeated walks). The UTXO input signatures this epic verifies join the same bit: skip them when it is set; no new flag.

**Reconciliation notes (2026-11-25):**
- **Scope (E7-1 → DEC-303).** ACs 1–6 are verification-only against the existing representations:
  - **Projections:** balances, keys, `seed_source_idx` and the watermark are in `node_info.rs:34-39`; the accumulated vote is in `moonblokz-vote`. Projection (6) is realised as `seed_source_idx`, a block-table index whose sequence `BlockEntry.sequence()` gives in O(1); PRD FR34 permits this.
  - **The cache is the existing `BlockEntry`** (`blocks.rs:144-171`, 80 B asserted at :1006): `hash`, `parent_ref` (sentinel `NONE_REF = u32::MAX`, not `slot_count + 1`), `sequence`, `available_utxo`, `head_ref_count`, `flags`, `len`, `equivocator`.
    - **Flag bits:** 0 = on-active-chain, 1–2 = FR9 status, 3–4 and 7 = payload type (DEC-278), 5 = creator signature verified, 6 = signatures accepted. **No bit is free.**
    - Nothing is added to `BlockEntry`. Its module doc's "~45.6 KB" is stale: it is 48.0 KB at `MAX_BLOCKS = 600`.
    - It is rebuilt on restart by `api/restart.rs` (5.10) and the FR3 pass.
  - **No live UTXO set:** ancestry hops and bit checks are in `resolve_and_spend_utxo` / `locate_utxo_source` (`api/step.rs:976-1035`).
  - **NFR5 / FR24:** the equivalence tests already exist (`assert_same_state`, `api/tests/forward.rs:12`). The synchronous `&mut` API cannot expose a mixed state. Extend the tests to any new state.
- **The real deliverable is the input-signature AC** (DEC-196, I-21 "partial"):
  - Balance inputs are debited unsigned today (`api/step.rs:629-645`).
  - The UTXO-input address `resolve_and_spend_utxo` returns is discarded (`:629-650`).
  - `verify_tx_signature` (`:916`) handles only the trailing-signature layout up to `REGISTRATION_SIZE`.
  - chain-types has no DEC-196 preimage helper.
  - Add to the AC:
    - A trusted below-anchor UTXO input (`Ok(None)`, DEC-129) has no address, so its signature is trusted like its amount.
    - The preimage buffer gets its own `#[inline(never)]` frame (DEC-136).
    - A side block's input signatures are Tier 3: checked at the switch replay, never in `tier2_check`.
- **"Same-block chaining" needs no AC.** DEC-196(a) forbids it; it is enforced at Tier 1 (`staged_validation.rs:499`) and guarded in `locate_utxo_source`. Closes deferred-work D28's remainder together with E7-2.
- **The O(1) UTXO value cache is not built** (E7-2 → DEC-304, won't-do).
- **The empty complex transaction** (E7-6 → DEC-308) belongs to this story's complex-transaction validity work.
- **Measure the FR3 continuation-path stack peak before and after** the input-signature work (Epic 6 retro action 5; deferred-work lines 448 / 743). The node footprint tool measures the linked roots; `receive_block` is first linked by the Epic 12 radio story, so the hardware figure waits for it.
- **Ratified 2026-11-26 (DEC-318, the Project Lead's proposal): `AVAILABLE_UTXO_BYTES` becomes the const generic, default 4 B.** This story:
  - replaces the unread `MAX_BLOCK_UTXO_OUTPUT` generic of `Blockchain` (`api/mod.rs:574`, threaded through every impl, `intake.rs:117`, node-runtime) with `AVAILABLE_UTXO_BYTES`, sizing `available_utxo: [u8; AVAILABLE_UTXO_BYTES]` directly (`BlockEntry<const B>`, `BlockTable<MAX_BLOCKS, B>`);
  - computes the capacity `AVAILABLE_UTXO_BYTES · 8` as a value in an associated const for `BUILD_LIMITS.utxo_unspent_bits` and the pre-lock Tier 1 cap (`api/chain_config.rs:459`, `:470`), and for the bit bounds (`blocks.rs:370`, `:382`, `api/switch.rs:720`);
  - moves the `api/mod.rs:181` assert into the impl as `1 ≤ B` and `B · 8 ≤ u16::MAX`; the size test becomes `48 + B` (52 B at 4);
  - renames the parameter and the callers' constants (node-runtime, node-rp2040 `main.rs:66`, which passes 256 today — as bytes that would cost +134 KB), so every call site is reviewed;
  - sets the node-rp2040 profiles to 4 and changes the configuration registry default of ID 4 `max_block_utxo_output` from 255 to 32 with its default test (spec §4.1 already says 32);
  - re-checks the fixtures that rely on the old 256 / 255 caps (`TooManyUtxoOutputs` tests, 6.11) and re-measures the node footprint: `BlockTable` 48 000 → 31 200 B (−16 800 B), kept as headroom under DEC-300 unless the Project Lead re-fits a profile.
- **`IntegrityFailure` stays distinct.** A new block-read site added here keeps `StorageError::IntegrityFailure` separate from other errors, so O-026's eventual ruling can act on it.

### Story 7.2: Incremental Projection Maintenance & Creator Crediting (FR35, FR36)

As a blockchain-module developer,
I want the FR35 two-trigger incremental maintenance that keeps the FR34 projections current on forward extension and chain-switch, and the FR36 canonical creator-crediting rule with its balance-invariant validation,
So that the value layer stays authoritative and reversible as the active chain advances or switches, without ever diff-patching outside the FR23 walk (FR35, FR36).

**Acceptance Criteria:**

**Given** the FR34 projections (Story 7.1)
**When** the active chain changes
**Then** the projections are updated on **exactly two triggers**: **Trigger 1 — forward extension** (a new block accepted onto the current active chain) and **Trigger 2 — chain-switch reconciliation** (the active branch changes per FR22 / FR23, processed as the Epic 6 step-wise backward+forward walk); diff-patching the projections in place during a chain-switch is **forbidden** — the FR23 walk is the authoritative update shape, and Story 7.2 supplies the per-block update set the walk applies.

**Given** a per-block application step (under either trigger; under Trigger 2 the rollback half applies the inverse for each leaving block, the forward half the update for each joining block)
**When** the per-block update set runs
**Then** it incrementally updates: per-node **balances** (per FR36); per-node **accumulated vote** (per FR37, including anti-capture interest growth for every node before creator resets, deterministic intra-block ordering, and the creator accumulated-vote reset on acceptance); the **public-key mapping** and **max-node-id watermark** for any registrations; the per-node **`seed_source_sequence`** (FR50 — on forward extension write the applied block's sequence for each named/registered node; on rollback restore by bounded backward scan); and the **block-navigation-and-UTXO cache** (the applied block's slot gets `(sequence, hash, parent_slot_index, available_utxo)` with one bit set per UTXO output it produces, and every prior block's bit for an output consumed as an input cleared).

**Given** a block whose counted transactions (FR51 carry-forwards excluded) name some node in their `vote` field more than once
**When** the FR37 step-(2) credits are applied, or undone in the FR23 walk
**Then** each named node gains exactly one `vote_scale` credit from the block, however many transactions name it (per-target credit cap), and the undo removes exactly that one credit; the `vote_interest` registry default (configuration ID 7) is 50 and the `moonblokz-configuration` default test follows. The change lands in the `moonblokz-vote` credit step built by Epic 3 (DEC-176; AR-003, AR-020). *(Added 2026-10-27, Project Lead decision.)*

**Given** an accepted block `s ≥ H` with `vote_interest > 0`
**When** the FR37 steps are applied, or undone in the FR23 walk
**Then** after steps 1–3 and the twin reset, the creator of block `s − H` gains `⌈vote_scale / vote_interest⌉` unless it is the creator of `s`, is under an FR72 exclusion, or is the equivocator a twin evidence block `s` names; the undo subtracts it. The change lands in the `moonblokz-vote` step built by Epic 3 and reads block `s − H` from the window (liveness credit; operating-model I-46; DEC-178, AR-022). *(Added 2026-10-28, Project Lead decision.)*

**Given** a configuration description passed to `config-encoder`
**When** it is encoded
**Then** the tool prints `N* = ⌈5 · vote_scale / vote_interest⌉` from the declared literals (code-baked defaults for absent ones) and warns, without changing its verdict, when `vote_interest / vote_scale < 5 %`, when `vote_scale > 5100`, when `vote_interest = 0`, and, given an optional expected network size, when that size is below `N*`; program-valued entries are reported as not evaluated (DEC-179; CFG `config-encoder`). *(Added 2026-10-28, Project Lead decision.)*

**Given** a block accepted via the forward-extension path
**When** the creator is credited (FR36)
**Then** the creator's balance receives, as a single update, the sum of **(a)** the `mined_amount` header field (the in-scope mining reward), **(b)** total transaction fees (type=1 / type=2 explicit `fee`; the `registration_price` is network-absorbed and **not** credited; type=3 = non-negative input−output difference; a zero-input carry-forward complex transaction contributes zero fee), and **(c)** the `replay_block_reward` (ID 28, `ActiveConfig::replay_block_reward()`; reconciled 2026-11-25) when the block carries an essential-state replay obligation (non-genesis `payload_type=3` per FR49, `payload_type=2` balance replay per FR50, or a `type=1` block with a zero-input UTXO carry-forward per FR51) — paid once per replay-bearing accepted block.

**Given** the FR6 balance-invariant validation
**When** a block's value effects are checked
**Then** the creator's resulting balance must be consistent with (i) initializer debits (transfers, registration prices, fees), (ii) non-creator credits (transfer receivers, UTXO outputs), and (iii) the creator credit (a)+(b)+(c); a violation is a balance-invariant violation triggering the **FR5 deletion-and-reversion** path (Epic 5 Story 5.5).

**Given** a chain-switch and the approval-workflow / genesis cases
**When** crediting is reconciled
**Then** on chain-switch the creator credit is rolled back with the rest of the balance state and re-applied along the new chain per the FR35 forward-replay rule; the deviation proposer is credited one `replay_block_reward` for each intervening replay block they produce (FR27 approval workflow); a balance-replay NodeInfo entry for the credited creator carries the **pre-credit** balance and **pre-reset** vote (FR50 snapshot semantics); and genesis blocks #0 / #1 are **exempt** (no `mined_amount` / fee credit, per FR54 bootstrap).

**Given** a fixed extension-and-switch sequence replayed under AR16
**When** maintenance and crediting run
**Then** the resulting projections equal a from-scratch FR3 reconstruction of the same final chain (NFR5), and crediting is reproducible (FR63).

**Given** the chain-info source Story 5.12 binds in Ready (specification §4.6 rule 5), which until this story serves a per-node snapshot taken at the Ready transition, or, for node #0, taken at genesis with no pass
**When** forward-extension maintenance lands
**Then** the node-id watermark is current at the head on every Ready node, node #0 included, so chain-info 1 is the same on every node at the same head. Any consumer this story binds inside the FR3 or FR35 per-block step follows rule 5: it reads at the applied block's pre-state, and at a window-anchored pass's intermediate positions it **skips** a chain-info-dependent check rather than evaluating it against a fallback value. *(Added 2026-10-09 from the Story 5.12 review.)*

**Given** a non-genesis block applied by either path — the FR3 processing pass or FR35 forward extension
**When** its `mined_amount` header field is checked before the FR36 credit
**Then** it must equal the chain-config `mining_reward` value (configuration ID 5, `u32`, default 0, literal or bytecode; [Configuration Module Specification](../../moonblokz-info/moonblokz-configuration-specification.md) §4.1) resolved at the block's pre-state (FR6, FR9 Tier 2). A mismatch is exact evidence of invalidity: FR5 inside the FR3 pass (Story 5.5), deletion with descendants in Ready (FR9). A computed value that reads chain-info follows the rule-5 AC below. ID 5's registry row exists since Story 6.4 (`parameter::MINING_REWARD`, default 0, DEC-217); this story adds the `ActiveConfig::mining_reward() -> u32` accessor and the check, at all three sites: the shared per-block step (FR3 pass, head extension, switch replay) and the side-block FR9 Tier 2 `tier2_check` (`api/forward.rs:55`, whose doc already earmarks it) (reconciled 2026-11-25). Until it lands, every path credits the header value unchecked. *(Added 2026-10-12, Project Lead decision: the mining reward is the `mining_reward` parameter.)*

> *Moved to Story 7.7 (2026-11-26, 7.2 create-story D1 (b), DEC-336) and narrowed by 7.2 D2 (c′) (DEC-337, 2026-11-27): reset + hold at 0 for `min(H, 255)` blocks, no exclusion from the creator order or `A`. Kept here for the record:*

**Given** an approval evidence block with a late-node list, applied or undone
**When** the FR37 update set runs
**Then** every listed node is reset to 0 (undo restores the listed vote), and each listed node and the deviation's `u` is left out of the creator order and held at 0 — no credit, no liveness credit — for the blocks whose parent's window holds the evidence block (DEC-184). *(Added 2026-10-28, Project Lead decision.)*

*(Story 6.14 create-story, 2026-11-09; DEC-210, DEC-211.)* Story 6.14 builds DEC-177's vote seeding at `a + H`. When this story adds the DEC-178 liveness credit, the FR3 pass over a window-anchored candidate with earliest block `a` must skip the credit at `s < a + H`, where the creator of block `s − H` lies below the segment. A chain switch never reaches below `a + H`: FR58's bound keeps the common ancestor at `A ≥ a + W − 1 ≥ a + H` (`H < W`), so the walk never undoes a block whose credit is unknown.

*(Story 6.4 create-story, 2026-11-11; DEC-217.)* Story 6.4 registers ID 5 `mining_reward` as a configuration data row; this story adds only the `mining_reward()` accessor and the FR6 `mined_amount` check above.

*(Story 6.6 create-story, 2026-11-16.)* 6.6's `post_deviation_header` writes `mined_amount` for the evidence and post-deviation replay blocks per FR45 (it is not an FR27 override); until this story adds the `mining_reward()` accessor it is the code-baked default 0. Replace it in that helper.

*(Story 6.13 create-story, 2026-11-20..21; DEC-279.)* The DEC-178 liveness credit skips an equivocator in the `H` blocks after its twin fact block — the same credit-drop predicate 6.13 passes to the vote step (equivocator filter, DEC-280); the FR72 penalty no longer excludes anyone from the creator order or `A`. DEC-184's late-node reset and exclusion are still this story's and decide their own length and form; the FR72 change does not carry over automatically (the zero-tie argument weighs heavier for a silent top).

**Given** a consensus-relevant parameter consumed inside the shared per-block step — `mining_reward` (ID 5) and `replay_block_reward` (ID 28) in this story, `registration_price` (ID 24) and the fee policy (IDs 25 / 26) when Story 7.3 adds those checks (deferred-work D58; E7-3)
**When** the step resolves it
**Then** it binds a chain-info source at the applied block's pre-state (`active_configuration()` → `with_chain_info(&source)`, specification §4.6 rule 4). The source serves in Ready (head extension, FR23 forward replay) and at every position of a genesis-anchored FR3 pass; it declines at a window-anchored pass's intermediate positions and at side-block Tier 2 (whose pre-state is not the head's). A check whose resolution read a declined value is **skipped** — the block is trusted as in the pre-seed zone, and a side block is judged again at the switch replay — and is never evaluated against the fall-through value (rule 5); the source records whether it declined, because the resolved value cannot show it. A test with a size-dependent program (`registration_price = k · GETCHAININFO 1`) shows a window-anchored joiner and a genesis-anchored node accept the same chain and agree at the same head. The FR29 replay delay (ID 27), read unbound today (`api/proposer.rs:655-667`), binds the head's post-state source (DEC-197). *(Added 2026-11-25, Epic 7 reconciliation pass, E7-3 — ratified as DEC-305.)*

**Reconciliation notes (2026-11-25):**
- **The update set already exists; this story extends it.**
  - Two triggers, no diff-patching, and one shared per-block step with its exact inverse on all three paths:
    - `derive_block` / `commit_block`, `api/step.rs:110` / `:371`;
    - the FR3 pass and the head extension, `api/forward.rs:178` / `:571`;
    - the switch replay through `apply_stored_child`;
    - `undo_committed_block`, `api/switch.rs:706`.
  - FR37 apply / undo is wired (`step.rs:389`, `switch.rs:738`), and so are the balances, keys, watermark, UTXO bits and the creator credit with its undo (`switch.rs:755-758`).
  - The second AC's "per-block update set" therefore reads: extend the step and its inverse with DEC-176, DEC-178, DEC-184, FR36(c) and the `mining_reward` check.
  - Its `seed_source_sequence` clause reads `seed_source_idx` and is verification-only. Forward maintenance is built: `register_node`, `move_seed_source` (6.0 D9), and `release_seed_source` (9.1). So is the bounded backward-scan restore (`previous_seed_sources`, `switch.rs:644-700`; 6.3, DEC-169).
- **DEC-176 is not built.**
  - The vote crate credits once per transaction (`moonblokz-vote/src/lib.rs:374-426`).
  - The ID 7 `vote_interest` registry default is still **5** (configuration `lib.rs:499`, test `tests.rs:173`) against specification §4.1's 50. The value is live: every chain that omits ID 7 runs at 5 (`api/acquisition.rs:439`). Do the default first.
- **DEC-178 is not built** (I-46). The vote crate has no storage, so the blockchain hands it the creator of `s − H`; `creator_at` exists (`api/fact.rs`). The 6.14 `a + H` skip and the 6.13 equivocator skip apply (notes above).
- **DEC-179 is not built:** there are no `config-encoder` warnings.
- **DEC-184 is not built.** The evidence path verifies the late list (`api/evidence.rs:354-423`) but applies no reset or exclusion.
- **FR36(c) (E7-4 → DEC-306).** Today the credit is `mined_amount` + fees only (`step.rs:403-406`, inverse `switch.rs:755-758`). Add (c) to both, read through `ActiveConfig::replay_block_reward()`, not "the config stub". Fix the `step.rs:368` comment "FR36(c) is Epic 9".
- **The FR6 balance-invariant AC is satisfied by construction.** The credit is derived, not declared, so the only detectable violations are `mined_amount ≠ mining_reward` and overflow (`BalanceOverflow`, `step.rs:349-361`). The genesis exemption is `is_fr36_exempt` (`step.rs:1061`; DEC-269 narrows #1 to a chain-config payload). The pre-credit snapshots are verified by the D9 equality (`step.rs:252-266`).
- **The rule-5 AC's premise is stale.** "Until this story serves a per-node snapshot" no longer holds: `chain_info_at_head` reads the live watermark (`api/chain_config.rs:568-576`), kept at the head since 6.0 / 6.3, and node #0's genesis runs the same step. The watermark half is verification-only; the open half is the pre-state source in the new AC above.
- **6.6's `post_deviation_header` still writes `mined_amount: 0`** (`api/proposer.rs:428`). Replace it with `mining_reward()` (the 6.6 note above stands).
- **Bind the custodian fee too (from Story 7.1, DEC-330).** The FR51 tail-drop classification reads `custodian_fee` (ID 23, L/B) from the held configuration, unbound, in `api/window.rs` `tail_obligation`. It is a consensus-relevant consumer: add it to this story's pre-state source (DEC-305) with the rule-5 skip, beside IDs 5 and 28.
- **FR50 coverage stays with 9.3.** The end-of-pass coverage check (deferred-work, 6.14 dev-story: "No end-of-pass FR50 coverage check"; reconciled 2026-12-16 — the check is E9-9) is 9.3's. Note for it: the forward-derived vote is exact only while DEC-178 is unbuilt, so this story changes that premise.

### Story 7.3: Ready-State Transaction Intake Classification (FR14)

As a blockchain-module developer,
I want the FR14 transaction-intake classification that, only in ready state, assigns each submitted transaction exactly one deterministic outcome against the current authoritative projections,
So that the mempool admits exactly the transactions that are valid-and-acceptable now, defers those merely missing context, and rejects the permanently-invalid — transport-independently (FR14).

**Acceptance Criteria:**

**Given** a transaction-submission event
**When** the module is in collecting or processing state (per FR1 / FR3)
**Then** it returns a **not-ready** indication — no classification, no mempool admission, no entry created — consistent with the Epic 5 Story 5.1 gating; FR14 classification applies **only in ready state**.

**Given** a transaction submitted in ready state
**When** it is classified
**Then** it receives exactly one of: **Accepted-to-mempool** (passes all type-applicable structural/semantic checks and the acceptance-window rule), **Already-confirmed** (an identical/functionally-equivalent transaction is on the active chain), **Duplicate-in-mempool** (shares the per-type uniqueness key with an existing mempool entry), **Deferred** (parseable but not yet definitively classifiable), or **Rejected** (violates validity in a way no future chain information can cure) — derived deterministically from current authoritative state, independent of transport origin.

**Given** the one-sided acceptance window (lower bound = `S_tail`, no upper bound)
**When** the per-type window rule is applied
**Then**: **type=1** node transfer requires `anchor_sequence ≥ S_tail`; **type=2** registration carries no `anchor_sequence` (anti-replay is the structural `new_public_key` global-uniqueness invariant); **type=3** complex requires every balance input's `anchor_sequence ≥ S_tail` and every UTXO input's referenced `block_sequence > S_tail` (DEC-196, PRD FR14 (iii): the dropping tail block is excluded; reconciled 2026-11-25) (snake_chain window, with ADR-016 available-UTXO bits enforcing single-spend); the strictly-greater block-inclusion rule and the block-level lower bound below are enforced at validation time (FR6 / FR9), not at intake.

**Given** the per-type functional-equivalence uniqueness keys
**When** Already-confirmed / Duplicate-in-mempool are evaluated
**Then** equivalence is keyed by: node transfer = identical `(initializer, receiver, amount, anchor_sequence, comment)`; registration = identical `new_public_key`; complex = identical full input set (all UTXO inputs by `(block_sequence, output_index)` plus all balance inputs by full bytes) — any divergent input breaks equivalence; a transaction spending the same UTXO as a mempool entry is **still accepted** (competing variants are legitimate; single-spend is enforced at block inclusion / active-chain selection, not at intake).

**Given** the Deferred-vs-Rejected boundary
**When** missing-context vs permanent-invalidity is decided
**Then** **Deferred** covers unknown-initializer, UTXO-creator-not-yet-on-chain, incomplete-roster key-uniqueness, and a `vote` field referencing a `node_id` absent from the roster (**always Deferred, never Rejected**, since a future registration may establish it); **Rejected** covers parse failure, invalid signature against a known key, no-self-vote violation, genuine `new_public_key` collision, `new_key_signature` failure, total inputs < outputs, any `anchor_sequence < S_tail`, any UTXO `block_sequence ≤ S_tail` (DEC-196), and an encoded size above `block_size_limit − HEADER_SIZE − 2` (DEC-223) (there is **no** upper-bound rejection; reconciled 2026-11-25).

**Given** a fixed transaction and authoritative state replayed under AR16
**When** classification runs
**Then** two submissions of the same bytes against the same state return the same outcome regardless of transport origin (FR14, FR63 / NFR25; reconciled 2026-11-25 — NFR18 is mempool capacity pressure).

**Given** a transaction checked in the shared per-block step or at FR14 intake, once the configuration is durably locked
**When** its fee and, for a registration, its price are checked
**Then** they comply with the configuration in scope: the fee policy (IDs 25 / 26, `tx_fee_per_byte_min` / `tx_fee_per_byte_max`; an inverted range is resolved deterministically by this consumer, specification §4.5 rule 6) and `registration_price` (ID 24). A violation is exact evidence (FR6, FR9 Tier 2; operating-model I-36). *(Added 2026-10-12, Project Lead decision.)*

**Given** a transaction checked against the fee policy
**When** the FR56 predicate is evaluated
**Then** it holds when `tx_fee_per_byte_min · size ≤ fee ≤ tx_fee_per_byte_max · size` over the integers, both bounds inclusive, with `size` the transaction's serialized length in the block payload and `fee` the explicit field (transfer, registration; `registration_price` excluded) or `Σ in − Σ out` (complex); carry-forwards are exempt; the evaluation is exact — the recommended form is `u64::checked_mul`, where a lower-product overflow means the fee is too low and an upper-product overflow means the upper bound holds; no saturation, no panic. The `tx_fee_per_byte_min` registry default is 1 and the `moonblokz-configuration` default test follows (DEC-181; closes OG-016). *(Added 2026-10-28, Project Lead decision.)*

**Given** a block of sequence `s` carrying a node transfer or a complex transaction with balance inputs
**When** it is checked at FR9 Tier 1 (configuration durably locked) or in the shared FR6 per-block step (the held configuration, also before the lock)
**Then** every applicable `anchor_sequence` satisfies `anchor_sequence ≥ max(0, s − W)` — the window tail of the block's parent, the bound this intake applies on the current head — computed without `u32` underflow; a violation is exact evidence. With it the FR6 duplicate check over the window is complete, so a transaction cannot be included again after its original block leaves the window (operating-model I-45; DEC-174, AR-001). The Story 4.2 `block.sequence > anchor_sequence` Tier 1 check stays; this story adds the lower bound beside it. *(Added 2026-10-27, Project Lead decision.)*

**Given** a transaction initiated by node #0 with `vote == 0`
**When** it is validated at Tier 3 or in the FR3 pass
**Then** it is valid only if `max_known_node_id == 0` in its pre-state; otherwise it violates the no-self-vote rule (Tier 1 keeps the structural exception; operating-model I-13; DEC-190, AR-012). *(Added 2026-10-28, Project Lead decision.)*

**Given** a UTXO input at block sequence `s` (or a mempool candidate on head `h`)
**When** its reference is checked
**Then** `s − W + 1 ≤ block_sequence < s` for a block — the dropping tail block is excluded — and `block_sequence > S_tail` at mempool intake; the existing distance bound in `Blockchain::locate_utxo_source` (`api/step.rs:1016`, check at :1030, shared by Tier 2 `tier2_check` in `api/forward.rs` and by Tier 3 / the FR3 pass through `resolve_and_spend_utxo`) tightens from `≤ W` to `< W` — a distance `≥ W` is refused, and the DEC-129 trusted below-anchor distance follows — with the test `utxo_distance_bound_is_exactly_w` (`api/tests/utxo.rs`) and the doc comments at `api/step.rs` ~960 and `api/forward.rs:43` updated (DEC-196, closes OG-011 / OG-012; target reconciled 2026-11-25 — not built yet, although the DEC-196 register row names `api/step.rs`). *(Added 2026-10-28, Project Lead decision.)*

*(Assigned by the Project Lead, 2026-11-09.)* This story owns the `moonblokz-configuration` change of ID 25 `tx_fee_per_byte_min`'s registry default from 0 to 1 (DEC-181).

*(Story 6.15, 2026-11-10, Project Lead.)* **A transaction that cannot fit into a block is invalid:** ready-state intake classifies a transaction whose encoded size exceeds `block_size_limit − HEADER_SIZE − 2` (the chain's ID 3, minus the header and the transaction-count prefix) as `Rejected`, never `Deferred`, and it is never admitted to the mempool (DEC-223, story 6.15 AC11). The bound is the chain's, so every node judges it identically.

> **Note 2026-11-17 (Project Lead; Story 7.4):** an Accepted-to-mempool classification records that the transaction's signatures were verified against the active chain's keys; Story 7.4 lets block derivation skip the re-verification of such entries. Keep "Accepted" meaning "signatures verified".

**Reconciliation notes (2026-11-25):**
- **One rule set for the window bounds.** Intake on head `h` applies the block rule for `s = h + 1`:
  - **Anchor** (type 1 and type-3 balance inputs): `max(0, s − W) ≤ anchor < s` in a block (DEC-174 plus the Story 4.2 bound); `anchor ≥ S_tail` at intake, Rejected when `anchor < S_tail`.
  - **UTXO reference:** `max(0, s − W + 1) ≤ block_sequence < s` in a block; `block_sequence > S_tail` at intake, Rejected when `≤ S_tail` (DEC-196).
  - The ACs above are corrected inline to this.
- **The stub already exists.** `receive_transaction` is gated with a `todo!()` body (`api/calls.rs:82-91`). It takes a `TransactionView<'_>` and returns `CallResult<ReceiveTransactionOutcome>`, a plain enum with only `NotReady` (`api/outcomes.rs:157-161`). The not-ready AC is verification-only; the five Ready variants are new.
- **Missing AC: no `NextCall::Idle` while not Ready.** Today the not-Ready path returns `NextCall::Idle` (`api/calls.rs:88`), which drops a pending parent-recovery deadline. Every return carries `self.next_parent_recovery_call()`, as `receive_support` does (deferred-work line 587; the general rule is 8.4's).
- **Parse failure (E7-11 → DEC-313):** the bridge maps `TransactionView::from_bytes == None` to Rejected.
- **The transaction-size rule** (DEC-223, the 6.15 note above) is an AC of this story, not a note. No helper exists yet. Read the limit through `enforceable_block_size_limit()`; ID 3 is literal-only.
- **ID 25 default 0 → 1** (`configuration src/lib.rs:541`, test `src/tests.rs:182`; the specification already says 1). Blast radius: the blockchain fixtures use fee 0 or 1 (`api/tests/fixtures.rs:485-503, :868`). Under DEC-181 (`fee ≥ 1 · size`) they become invalid once the check is enforced.
- **The fee policy and the `registration_price` check are enforced nowhere.** `apply_transaction` (`api/step.rs:427-604`) reads only the price the transaction carries, and `tier2_check` says "fee and price rules join here". Bind them to 7.2's pre-state source (E7-3). For the comparison and the block #0 exemption see E7-10; for an inverted range see E7-9.
- **The DEC-174 anchor lower bound is not built** (I-45). Tier 1 has only `block.sequence > anchor` (`staged_validation.rs:420`, `:491`).
  - `tier1_gate` (`:279`) takes no `W`, so it needs an enforceable-`W` parameter: `Option`, `Some` only once the configuration is durably locked (caller `api/admission.rs:92`).
  - Pre-lock side blocks are never re-run through Tier 1, and `reevaluate_retained_blocks_against_lock` (`api/chain_config.rs:143`) re-checks only size. So the per-block-step check always runs with the held `W`, as the AC says.
- **DEC-190 is not enforced.** `check_vote_target` (`api/step.rs:819`) is a range check only.
  - Apply the rule only where the watermark is authoritative: the `RegistrationWatermark` gate at `api/step.rs:533` (`complete || saw_balance_block`). Otherwise a window-anchored pass false-rejects.
  - "Initiated by node #0" covers a transfer or registration initializer and any complex balance-input initializer.
  - At intake it is Rejected.
  - Reword the Tier 1 `check_no_self_vote` doc (`staged_validation.rs:660-667`, "permanent … not bootstrap-only"), which contradicts DEC-190.
- **Already-confirmed and the FR6 window duplicate check have no AC** (E7-5 → DEC-307). The DEC-174 AC's "with it the FR6 duplicate check over the window is complete" presumes a check that does not exist (I-22, deferred-work D31).
- **Duplicate-in-mempool needs a crate change.** It needs a uniqueness-key search that includes Deferred entries; the crate has none (`eligible_iter` / `top_n` skip Deferred entries, mempool `lib.rs:757`, `:801`). Add an AC on the `moonblokz-mempool` crate.
- **Insufficient balance at intake** (E7-12 → DEC-314): Deferred.
- **"Accepted ⇒ signatures verified" needs 7.1.** It holds for complex transactions only once 7.1's input signatures exist; `verify_tx_signature` covers transfers and registrations only (`api/step.rs:908-916`).

### Story 7.4: Mempool Drive — Add-on-Accept & Chain-Change Reconciliation (FR31, FR32)

> **Amended 2026-11-28 by Story 7.3's create-story (DEC-351, D3):** the first mempool link moves to Story 7.3 — the dependency, the in-place `Mempool` field with the `b"mempool"` sub-seed and two capacity const generics on `Blockchain`, AC1 below (add iff Accepted or Deferred, with the resolved fee), AC2 below (the FR33 refusal surfaced as Rejected), the placement / PRNG note and the E7-16 RAM measurement. This story keeps FR32 steps (1)–(3), the expiry encoding and removal function, removal by uniqueness key (E7-7; the key forms of DEC-354), the verified bit and its derivation skip, `clear()` (E7-13) and the `TopNIter` slot-bitmap fix (deferred-work). DEC-356 (D8) gives registrations an `anchor_sequence`, so step (3) expires them by it like transfers: every entry expires by its references, at most about `2W` blocks after admission under intake's `h + W` horizon (DEC-357; "at most `W`" reconciled 2026-11-28).
>
> **Ratified 2026-11-28 by Story 7.4's create-story (DEC-362..369):** step (2) removes by the Already-confirmed relation, a registration by its key alone (DEC-362), and marks a competing UTXO variant Deferred (DEC-366); step (3) is a blockchain predicate over the step's window rule, with no stored expiry (DEC-363); the verified bit is set at Accepted, cleared at every undo of the active head, consulted in every Ready Tier-3 derivation (DEC-364); hooks at `commit_block` / `undo_committed_block`, expiry once per completion including the restore, no journal (DEC-365); ordinary entries stay ordinary across a switch (DEC-367); `TopNIter` strict-successor iteration (DEC-368); FR14's third named exception (DEC-369). Story file: `7-4-mempool-drive-add-on-accept-chain-change-reconciliation.md`.

As a blockchain-module developer,
I want the FR31 add-on-accept drive and the FR32 chain-change reconciliation that issue the mutation calls to the Epic 2 `mempool` crate,
So that the mempool faithfully tracks confirmation state across forward extensions and chain-switches within bounded capacity, with no separate periodic aging timer (FR31, FR32).

**Acceptance Criteria:**

**Given** a transaction classified Accepted-to-mempool (Story 7.3)
**When** the module drives the mempool
**Then** it invokes the `mempool` crate's FR30 add operation **if and only if** the classification was Accepted-to-mempool (`is_deferred = false`) or Deferred (`is_deferred = true`, stored under its marker, PRD FR31), passing the resolved fee (`try_add(tx, transaction_fee, is_deferred)`, mempool `lib.rs:298`), and the crate updates its compacted byte buffer + index atomically with the add (reconciled 2026-11-25).

**Given** an add that would exceed the configured mempool capacity
**When** capacity pressure is handled
**Then** the `mempool` crate applies the FR33 randomized eviction with own-transaction prioritization per DEC-082 / DEC-089 — repeated draws until the transaction fits; a non-own arrival joins every draw and, if drawn, the add is rejected and the module surfaces it to the caller as **Rejected**; an own arrival is always admitted (built in Story 2.2, mempool `lib.rs:380-479`; verification only, reconciled 2026-11-25).

**Given** a forward extension (Trigger A — a new block accepted onto the active chain)
**When** the mempool is reconciled (FR32)
**Then** **step (2)** runs once for the newly accepted block (every transaction it confirms is removed from the mempool, the crate compacting per FR30), and **step (3)** runs once at completion (every remaining transaction whose `anchor_sequence` has fallen outside the acceptance window relative to the new head is removed).

**Given** a chain-switch (Trigger B — the active branch changes per FR22 / FR23)
**When** the mempool is reconciled as part of the Epic 6 FR23 walk
**Then** **step (1)** runs per block on the backward walk (every transaction confirmed by a leaving block is re-added via the FR31 add op, subject to capacity / FR33 eviction — previously-confirmed-transaction survival), **step (2)** runs per block on the forward walk (every transaction confirmed by a joining block is removed), and **step (3)** runs once at walk completion (window-expiry removal) — this is the mempool drive wired into the reversible-projection seam Epic 6 framed. The third hook point is the Story 6.3 restore of a failed switch (DEC-168): the new blocks applied so far are undone (step (1)) and the old branch is re-applied (step (2)).

**Given** the FR32 window-expiry removal
**When** it runs at each extension / switch completion
**Then** it **replaces the previously time-driven mempool aging mechanism** — it is event-triggered, so **no separate periodic mempool-aging timer is required** — and throughout all operations the `mempool` crate's contiguous-storage invariant (FR30) is preserved.

**Given** a fixed block/switch sequence replayed under AR16
**When** the mempool drive runs
**Then** the resulting mempool contents are reproducible for identical seed and inputs, FR33 eviction included — the eviction PRNG is seeded from the node's construction seed (FR63, DEC-090, NFR18, NFR25; reconciled 2026-11-25, the earlier "eviction order is not part of this guarantee" contradicted DEC-090).

*(Story 6.15, 2026-11-10.)* The mempool keeps `COMPACT_BYTES ≥ MAX_BLOCK_SIZE` and its index is `u32` (`Option<IndexEntry>` 32 B, +1 KB RAM at `MAX_ENTRIES = 128`, DEC-223). Record the figure in the integration footprint.

> **Added 2026-11-17 (Project Lead): reuse the mempool's signature verification when a block arrives.** A block's transactions are expected to come mostly from the mempools (FR45 assembles blocks from the mempool, FR13 disseminates the same transactions), and every Accepted-to-mempool transaction had its signatures verified at FR14 intake (Story 7.3). In the shared per-block step (`api/step.rs` `apply_transaction` → `verify_tx_signature` at its transfer and registration call sites, composed with the existing bit-6 `signatures_accepted` skip, Story 6.7 D2; cite reconciled 2026-11-25), a transaction found in the local mempool as a **verified** entry skips the signature check. Measured on the RP2040 (DEC-249): one Schnorr verification is 209 ms (a full 18-transfer block about 4 s), one BLS verification 11.7–12.7 s; the lookup is one SHA-256 over the transaction and an index scan.
>
> **Conditions (the check is consensus-relevant; skipping must never accept what verification would refuse):**
> - **Exact identity:** the lookup is by the canonical transaction hash (SHA-256 over the full bytes, signature included; the mempool's `find_by_hash` already confirms a CRC32 prefilter hit with the full hash). Never by CRC32 or a uniqueness key alone.
> - **Verified entries only:** Deferred entries (Story 7.5: unknown initializer, unknown key, …) were never signature-checked and do not count; an entry counts once its signatures were verified (FR14 Accepted, or FR15 Promoted).
> - **The same keys:** a signature is valid only against the key the block's projection resolves (the initializer's registered key; a UTXO input's referenced address). A node id can carry different keys on two branches, and FR32's chain-switch re-add (step 1) brings back transactions verified under the leaving branch's keys. So the skip applies only while the entry's verification still holds for the projection being derived: in the direct extension of the active head (Ready), and not for side branches, the FR3 pass or a switch's forward walk unless the entry was verified against the same keys. The simplest form: a per-entry "signature verified on the current active chain" bit, set at FR14 Accepted / FR15 Promoted, cleared for every entry on a chain switch (FR32), consulted only when deriving a block on the active head.
> - **Created-then-accepted is the same path** (FR45): the local creator's own blocks consist of verified mempool entries, so they skip too.
> - **Tests:** a block whose transactions are all verified mempool entries derives without any `verify_tx_signature` call (counted); a tampered transaction with the same uniqueness key but different bytes is verified and refused; a Deferred entry is verified; after a chain switch the re-added entries are verified again; derivation results are identical with and without the mempool (FR63).
> - **Ownership:** this story (the mempool drive is where the blockchain first holds the mempool); the mempool crate gains the verified bit and a `verified_by_hash` lookup (Epic 2 crate, extended here); KB: the PRD's per-block step (FR6 / FR9 Tier 3) and FR31 / FR32 notes, architecture §6.8.

**Reconciliation notes (2026-11-25):**
- ~~**This is the first link.**~~ Stale: Story 7.3 linked the mempool (DEC-351; reconciled 2026-11-28).
- **Missing AC: PRNG and placement.** `Mempool::init(slot, sub_seed, own_node_id)` (mempool `lib.rs:162`) receives `derive_subseed(b"mempool")`, which is dead code in `prng.rs:58` today (DEC-201). The mempool is initialised in place in the task future, never as a static.
- **The three FR32 hook points (exact targets).** Hook where a `BlockView` is already in scope, so there is no second block-sized read (DEC-136).
  - **Step (1), re-add:** in `undo_committed_block` (`api/switch.rs:706`, view at :713). It is reached through `undo_active_head` (:593) from the backward walk (:359) and from the DEC-168 restore (:834). Skip zero-input carry-forwards and non-transaction blocks. Re-add status: E7-7.
  - **Step (2), remove:** in `apply_stored_child`'s `Applied` arm (`api/forward.rs:562-584`). That one site covers the switch forward walk (`api/switch.rs:381`), the restore re-apply (:845) and the Trigger A stored children (`api/forward.rs:280`). The Trigger A direct extension at `api/admission.rs:393` needs it too. Matching: E7-7.
  - **Step (3), window expiry:** in `commit_switch` (`api/switch.rs:785`, after the tail advances), and for Trigger A in `promote_head_extension` (`api/forward.rs:224`, after `advance_snake_chain_tail`). The doc comments at `api/switch.rs:321-324, :356-367, :784` already mark these sites.
- **Step (3) covers UTXO references too.** The removal rule is `anchor < S_tail` **or** any UTXO `block_sequence ≤ S_tail` (DEC-196); this is the retro's "UTXO-input mempool expiry".
  - The crate computes `expiry_sequence` (`lib.rs:919-939`) but never uses it (`#[allow(dead_code)]`, :61), and there is no removal function.
  - It gives UTXO-only complex transactions `NO_EXPIRY_SEQUENCE`, on the false claim that UTXO block sequences are "known only to the blockchain". `UtxoInput` carries `block_sequence`.
  - Encode it as `expiry = min(anchor, utxo_block_sequence − 1)` and remove when `expiry < S_tail`.
- **Already built (verification only):**
  - There is no periodic aging timer anywhere.
  - Own-transaction prioritization exists: `is_own_transaction` :949, Case 2 :434, the `top_n` tie-break :891.
- **The crate API.**
  - **Exists:**
    - `init`
    - `try_add` (FR33)
    - `get_by_hash` / `contains` (public; `find_by_hash` is private, :559, with the CRC32 prefilter and full-hash confirm the note above describes)
    - `confirm_by_block_acceptance` (byte-equal)
    - `recheck_eligibility` (balance-only; E7-12)
    - `eligible_iter`
    - `top_n_for_exchange`
    - `entry_count` / `byte_usage`
  - **Missing for 7.3–7.5:**
    - window-expiry removal
    - removal by a caller predicate — the uniqueness-key rule stays the blockchain's (DEC-351 / DEC-362; reconciled 2026-11-28)
    - a Deferred iterator with per-entry promote
    - the verified bit, `verified_by_hash` and clear-all-verified
    - `clear()` (E7-13)
- **RAM (E7-16).** `IndexEntry` is 26 B of fields padded to 32 B; `Option` uses the bool niche, and a third bool keeps it at 32 B. *(Reconciled 2026-11-28: 7.3 measured the linked mempool (24 304 B); 7.4 drops the stored expiry, so `IndexEntry` is 24 B with the verified bool, DEC-363 / DEC-364.)* The mempool is inside system-constraints §3.4's 24 883 B reservation. Measure the linked mempool against it and record the figure (deferred-work line 621: the profile re-fit when real components are linked is this story's for the mempool part).
- **The DEC-205 re-entry** (`reenter_collecting`, `api/switch.rs:271`) has no mempool policy (E7-13).

### Story 7.5: Deferred-Transaction Re-evaluation & Re-dissemination Addendum (FR15, FR13)

As a blockchain-module developer,
I want the FR15 deferred-transaction re-evaluation on every chain change and the FR13 re-dissemination addendum on ordinary-transaction-bearing block acceptance,
So that mempool transactions become visible to consumer surfaces as soon as context allows, and under-disseminated transactions get re-broadcast — without ever discarding retained pending content (FR15, FR13).

**Acceptance Criteria:**

**Given** a new block accepted onto the active chain or a chain-switch reconciliation
**When** FR15 re-evaluation runs over every Deferred mempool transaction
**Then** each yields exactly one of: **Promoted** (now fully classifiable **and** meeting FR14 Accepted-to-mempool conditions against the current active chain — its not-yet-evaluable marker is cleared and it becomes an ordinary entry visible to FR45 block-creation, FR46 mempool replenishment / the FR43 exchange, and FR13 re-dissemination; cite reconciled 2026-11-25 — FR47 is grace-period expiry) or **Remains-Deferred** (every other case, including now-Already-confirmed, anchor-out-of-window, vote-target still absent, or referenced UTXO out of `snake_chain` scope).

**Given** the FR15 reclassification constraints
**When** a Deferred transaction is re-evaluated
**Then** it is **never** reclassified to Rejected and **never** removed from the mempool (a later chain-switch may carry a different roster / `S_tail` / UTXO scope / inclusion history that makes it acceptable again); the Deferred marker is a "currently-excluded-from-consumer-surfaces but retained" filter, while capacity-pressure eviction (FR31 / FR33) and the FR32 step (3) window-expiry removal (Story 7.4; reconciled 2026-11-25) remain **independent** removal paths unaffected by FR15.

**Given** a block accepted into the active chain (per FR10) **delivered from an external caller** and containing at least one ordinary transaction (type=1, type=2, or non-zero-input type=3)
**When** the FR13 re-dissemination heuristic runs
**Then** the module examines the mempool for any transaction satisfying both **(a)** fee-per-byte higher than the lowest fee-per-byte among the block's ordinary transactions **and** **(b)** size-fit (its serialized size plus the block's actually-included payload size would not exceed `block_size_limit`); replay-only blocks (`payload_type` 2 / 3 / 4 / 5 — the twin fact block included per PRD FR13, reconciled 2026-11-25 — or a `type=1` block carrying only zero-input carry-forward) do **not** trigger the heuristic.

**Given** at least one qualifying under-disseminated transaction
**When** one is selected for the addendum
**Then** the module selects via a per-node seeded random choice (the `redissemination` sub-seed of the node's construction seed, DEC-310 / DEC-377): it diverges across nodes, whose seeds differ, because broadening network coverage favors divergent local choices, yet each node replays from its own seed (FR63, NFR26). It prefers the local node's own qualifying transactions (own-first, DEC-376) and returns the selected transaction's hash as a **response addendum alongside the FR10 classification** (`AcceptedAndSendReDisseminatedTx`, DEC-316) for the radio layer to re-disseminate; when FR12 support is due in the same call, the addendum is dropped, not deferred (DEC-378). *(Reconciled 2026-11-29, Story 7.5 dev: the "non-deterministic, outside FR63" wording predated DEC-310.)*

**Given** callers and creation paths that do not re-disseminate
**When** the addendum is or is not produced
**Then** FR13 does **not** apply to the local node's own FR45 creation path (no external caller, no FR10 response, content already reflects local prioritization), and a non-re-disseminating caller that observes the addendum discards it as an expected no-op.

**Given** a fixed chain-change sequence replayed under AR16
**When** FR15 re-evaluation runs
**Then** the Promoted / Remains-Deferred outcomes are reproducible (FR63 / NFR5), and so is the FR13 selection for the same seed; different seeds may select differently (DEC-310, DEC-377). *(Reconciled 2026-11-29.)*

> **Note 2026-11-17 (Project Lead; Story 7.4):** a Deferred entry was never signature-checked, so block derivation verifies it normally; Promoted means its signatures are now verified (it may then set Story 7.4's verified bit).

**Reconciliation notes (2026-11-25):**
- **The Deferred marker exists; the re-evaluation does not.**
  - The crate has `is_deferred`, and `eligible_iter` / `top_n` filter on it.
  - But `recheck_eligibility` (mempool `lib.rs:625-654`) recomputes the marker for **every** entry by balance alone. It can demote ordinary entries, and it conflates "missing context" with "insufficient balance".
  - FR15 needs a full FR14 re-classification of Deferred entries only, never removing them. Replace or retire `recheck_eligibility` (E7-12).
- **Missing AC: trigger sites and order.**
  - ~~FR15 runs at the same sites as FR32 step (3)~~ — superseded by DEC-371 (Story 7.5 D1, 2026-11-29): FR15 runs **once per `receive_block` call, at its root**, whenever step (3) ran in the call (`expire_mempool`'s three sites set a flag: `promote_head_extension`, `commit_switch`, the success end of `restore_original`).
  - Fixed order, for replay: steps (1) / (2) per block, then (3), then FR15, then the FR13 selection on the post-state.
- **Decide the skip's intake guard (Story 7.4 follow-up, 2026-11-29):** `signatures_known_valid` skips a verified entry's signatures only for `idx != NONE_REF`; FR15's dry-run of pool entries at `NONE_REF` would be forced to re-verify them. Settle how DEC-364's "never at intake" is expressed before building FR15's dry-run (deferred-work, code review of 7.4). **Resolved 2026-11-29 by Story 7.5 D4 (DEC-374): the `idx != NONE_REF` guard is dropped — intake never finds its own bytes (Duplicate-in-mempool answers first), FR15 and FR45 find theirs.**
- **The FR13 random source** (E7-8 → DEC-310: a per-node seeded `redissemination` stream) and **the addendum's outcome shape** (E7-14 → DEC-316: the transaction's 32 B hash) are ratified. The non-determinism ACs above read accordingly: divergent across nodes, replayable from each node's own seed.

> **Story 7.5 decisions (2026-11-29, DEC-371..378; story file `7-5-deferred-transaction-re-evaluation-re-dissemination-addendum.md`):** D1 FR15 once per call at the root, flagged by step (3); D2 intake's chain half without the window scan (step (2) keeps the pool free of confirmed transactions); D3 a scan-pending bit for 7.3's scan-fault admissions, rescanned and removed when found on the chain; D4 the verified bit for every Deferred entry whose signatures all verified, the `NONE_REF` guard dropped; D5 no time budget; D6 FR13's greedy-turn qualification, references below the block, content class, own-first, replay never a comparison basis; D7 one 32-byte node seed with SHA-256 sub-seeds (key + `RoscRng` in production); D8 support wins, FR13 dropped in that call.

### Story 7.6: Circulating Currency as a Chain-Info Value (FR34, FR56)

As a blockchain-module developer,
I want the circulating currency — the sum of every node balance and every unspent UTXO on the active chain — exposed as chain-info identifier 2,
So that a chain's programs can tie rewards, fees or other parameters to the money actually in circulation.

*Appended 2026-10-09 (Project Lead), split from Story 5.12: the UTXO values the sum needs are not tracked before Story 7.1.*

**Acceptance Criteria:**

**Given** the Story 7.1 UTXO value cache and the Story 7.2 incremental maintenance
**When** the projection is added
**Then** it is a single `u64` running total updated by each block's net effect on balances and unspent UTXOs, with that same delta, negated, as its FR23 inverse.

**Given** the availability rule of specification §4.6 rule 5
**When** the value is served
**Then** it is served in Ready, where the head state is a function of the last `W` blocks (FR48–FR51), and declined at a window-anchored pass's intermediate positions. An equivalence test proves that a genesis-anchored node and a window-anchored joiner read the same value at the same head.

**Given** the circulating-currency projection
**When** it is consumed by the approval and twin-verdict subgroup seeds
**Then** it is consensus-relevant: maintained in the FR35 per-block update set with an exact FR23 inverse, bit-identical on every node holding the same block, as a `u64` sum of all balances and all unspent UTXO amounts (DEC-192). *(Added 2026-10-28, Project Lead decision.)*

*(Story 6.4 create-story, 2026-11-11; DEC-212.)* This story replaces 6.4's `circulating_currency_at` stub (one fixed value, `CIRCULATING_CURRENCY_STUB = 0`) with the real projection, and must land before Story 8.5 enables production support emission. It also decides how a position the projection cannot serve (a window-anchored pass's first `W`, DEC-107) is signalled to the subgroup.

**Reconciliation notes (2026-11-25):**
- **AC1's "Story 7.1 UTXO value cache" does not exist,** and no 7.1 AC builds one (E7-2 → DEC-304, won't-do). No UTXO amount is tracked anywhere: only the bits exist, and amounts are read from block bytes on demand (`available_utxo.rs:34-46`, `api/step.rs:1043`).
  - The running total needs no cache. The per-block delta comes from the block's bytes:
    - credits and mint: `mined_amount`, FR36(c), FR54(d);
    - burns: `registration_price`;
    - new UTXO outputs, minus spent inputs (their amounts are declared and checked equal, DEC-131);
    - minus the still-set outputs of the block dropping off the tail.
  - The one-time initialisation is Σ balances + Σ amounts of set bits over the in-window blocks, at most `W` reads; every live UTXO is in-window (specification §4.6 rule 5).
  - Wrapping `u64` makes the inverse exact, as in `node_info.rs:186-203`.
- **Missing AC: per-position value** (E7-15 → DEC-317).
  - Every caller passes a parent index that need not be the head: `api/proposer.rs:150` and `api/support.rs:837` (`p − 1`), `api/fact.rs:439` (twin `P`), and the 6.7 in-pass evidence check.
  - The stub is `CIRCULATING_CURRENCY_STUB` (`approval.rs:57`), read in `api/proposer.rs:693-699`.
- **Missing AC: allocate chain-info ID 2.**
  - In `moonblokz-configuration`: `chain_info::CIRCULATING_CURRENCY = 2` and the `CHAIN_INFO_ARITY` entry (`lib.rs:376-383`).
  - The specification §4.6 registry row; today the specification says only that it is "the next candidate … owned by Story 7.6".
  - The `ChainInfoAtHead` arm (`api/chain_config.rs:584-590`).
- **Missing AC: tail drop and carry-forward.** The delta includes outputs leaving the window at the tail and the FR51 carry-forward outputs entering (DEC-196(d)). Until 9.5, outputs dropped without a carry-forward leave the sum. State that interim explicitly, and have 9.5 re-verify the equivalence test.
  - *Corrected at 7.6 (create-story / dev, 2026-11-30; DEC-384):* an output dropped without a carry-forward leaves the sum by definition (DEC-304), not as an interim. The interim is that **carry-forward amounts are unbound until 9.5** (FR51 (iii)): a carry-forward's outputs enter the total whatever they are, an open mint the total reports. The "Story 7.1 UTXO value cache" in AC1 is won't-do (DEC-304); the total is computed from block bytes.
- **Must land before 8.5** (DEC-212). A precondition note is added under Story 8.5.


### Story 7.7: Late-Node Penalty — Reset and Hold at Zero (FR27, FR37; DEC-184, DEC-337, DEC-338, DEC-344, DEC-345)

> Split off Story 7.2 on 2026-11-26 (7.2 create-story D1 (b), Project Lead; DEC-336). Runs right after 7.2 and before 8.5 (8.5 enables the support emission that first produces evidence blocks on a live chain, DEC-212). Its form and state were ratified in 7.2's create-story: **D2 (c′), DEC-337** — a reset plus a hold at 0 for `L = min(H, 255)` blocks, with **no** exclusion from the creator order or `A` (a vote model showed the exclusion changes nothing outside zero-vote states; amends DEC-184 and DEC-185); **D3 (a), DEC-338** — an engine-owned per-node `u8` hold count (+`MAX_NODES` B).

> *Create-story 2026-11-27 (Project Lead; story file `7-7-…`, which wins where it and the ACs below disagree):* **DEC-344** (D1 (d)) — `u` is the late-node list's **first entry**: the evidence block resets it from its listed value with the other listed nodes and holds it for `e + 1 … e + L`; only evidence blocks open a hold, `u` is not held between `d` and `e` (a credit gained there is wiped at `e`), so the ACs' "`u` stays at the 0 its deviation block set", "`u` from `d`'s header" and the 7.2 D7 run-interval note no longer apply. **DEC-345** (D3) — configuration §6 check 20 reserves one late entry. **DEC-346** (D2 (a)) — the engine takes the exit block `s − L` as a second `BlockView`. **DEC-347** (D4 (c)) — Tier 3 accepts exactly `n = r_eff` signers, so padding cannot shorten the late list (closes O-049).

As a blockchain-module developer,
I want an approval evidence block's late-node list and its deviation's originally-top node reset and held at zero for `L = min(H, 255)` blocks, exactly and reversibly on every path,
So that a silent cluster ranked ahead of the first honest proposer is cleared by one approval and cannot climb straight back on its own votes (AR-021), while every node computes the same votes from the same chain.

**Acceptance Criteria:**

**Given** an approval evidence block `e` (`payload_type=4`) applied or undone by the shared per-block step (FR3 pass, head extension, switch walk) or by the DEC-238 / DEC-258 rewind
**When** the FR37 update set runs
**Then** every listed node is reset to 0 and the undo restores each from its listed post-interest value; the deviation's originally-top node `u` stays at the 0 its deviation block set.

> *Note from 7.2 D7 (DEC-342, 2026-11-27):* 7.2 skips `u`'s liveness credit at its own deviation block `d`, but `u` can still gain one in the run's blocks between `d` and `e` (when it created some `s′ − H`), so "stays at the 0" is not yet guaranteed. 7.7's create-story decides how `u` is held at 0 through the run (e.g. the hold count starting at `d`), including a run longer than `L` when `H > 255`, so that DEC-184's inverse of `u` from the deviation header stays exact.

**Given** a block `s` with `e + 1 ≤ s ≤ e + L`, `L = min(H, 255)`
**When** its FR37 credits are applied or undone
**Then** every listed node and `u` gets no step-(2) credit and no DEC-178 liveness credit (the vote engine's `credit_excluded` predicate, beside the FR72 credit drop); the creator order (FR38), `A` (DEC-185) and every check that reads them are unchanged.

**Given** the hold count (`late_held: [u8; MAX_NODES]` in `VoteEngine`, DEC-338)
**When** `e` is applied (increment every listed node and `u`), block `e + L + 1` is applied (decrement them), or either is undone
**Then** the count changes by exact inverse operations; the reads the exit needs (`e`'s list, `d`'s `u`) happen before the vote engine runs (DEC-280), in a transient read frame (DEC-136); a read failure is local, never evidence; the count is reset with the projection, written by the in-place `init` (Miri), and rebuilt by the FR3 pass from the segment; the count never exceeds `L ≤ 255` (one per evidence block in the `L`-block window), so the `u8` suffices on every build with no capacity assert; the increment is checked arithmetic as a guard; tests cover `H > 255` (the hold ends at `e + 255`) and `H < 255`.

**Given** a window-anchored joiner and a genesis-anchored node holding the same chain, with an evidence block near the joiner's segment start
**When** both reach Ready
**Then** their votes agree at the same head (NFR5, FR63), and `assert_same_state` covers the hold count on the head extension, the FR3 pass and a switch.

**Given** the accepted residual (AR-021)
**When** every node's vote is 0 (a period with no transactions, the chain's first `H` blocks, or `vote_interest = 0`)
**Then** a held silent node with a low id can still head the order and stall each block until a transaction's vote makes a node positive; this is documented, not prevented.

### Story 7.8: Deferred-First FR33 Capacity Eviction (FR33, FR31, FR30)

> Added 2026-11-29 by the Project Lead, after Story 7.5's code review (the question: does a full mempool evict non-own Deferred entries first? It does not — FR33 draws uniformly within the own / non-own classes and ignores the Deferred marker). **The rule is ratified (Project Lead, 2026-11-29); register it as DEC-383 at this story's Task 0.** Runs after the Story 7.5 PRs merge; independent of 7.6 and of Epic 8.

> **Built 2026-11-30 (Story 7.8 dev-story):** registered as DEC-383 with the create-story's D2 (a) (re-adds stay Deferred arrivals; the walk-order and network-wide consequences written into the row), plus DEC-394 (D1 (a): a Deferred arrival evicts as it goes, no feasibility pre-check). Crate: one staged `evict_for` over the four classes replaces the two Case functions and their four helpers; no RAM change. KB: info PR #102.

**The ratified rule:**
- **Victim order** under capacity pressure: non-own Deferred → non-own ordinary → own Deferred → own ordinary, a seeded uniform draw within the class (FR33's cross-node randomness stays, DEC-090).
- **A non-own Deferred arrival never displaces an ordinary entry:** it draws only among the non-own Deferred entries and itself; with none to evict it is refused (FR31 / FR33 capacity outcome, reported Rejected, DEC-351).
- **An own arrival keeps FR33's guarantee** (always admitted), draining in the order above.

**Why (the analysis given to the Project Lead):** entry to the Deferred class is free — a transaction from a not-yet-seeded initializer, or spending an output that does not exist, has no key to verify and is admitted Deferred unverified (DEC-350, DEC-353's junk class), never included, never paying a fee. Under today's uniform non-own draw such junk displaces verified, includable entries in proportion to its share, so a cheap flood can keep the 128-slot pool mostly junk. Deferred-first confines junk to displacing other Deferred entries. Ordinary entries are the ones the consumer surfaces read (FR45, FR13, FR43), so scarce room goes to them first. Accepted cost: honest Deferred entries (a future anchor, a balance short of its debit, a vote target not yet registered, a switch's re-added transactions, DEC-309) are the first to go under pressure, or are refused on arrival when only ordinary entries remain; during a switch, re-added transactions no longer displace surviving ordinary entries.

As a blockchain-module developer,
I want the mempool's FR33 capacity eviction to take non-own Deferred entries first and never let a Deferred arrival displace an ordinary entry,
So that free, unverifiable junk cannot crowd verified, includable transactions out of the bounded mempool, while the node's own transactions stay protected and eviction stays randomized across nodes.

**Acceptance Criteria:**

**Given** a full mempool and a non-own arriving transaction marked ordinary
**When** FR33 runs
**Then** victims are drawn uniformly (seeded) from the non-own Deferred entries while any remain, then from the non-own ordinary entries together with the arrival itself (today's draw), then from the own entries (Deferred first), until the arrival fits or is drawn.

**Given** a full mempool and a non-own arriving transaction marked Deferred
**When** FR33 runs
**Then** victims are drawn only from the non-own Deferred entries together with the arrival; if room cannot be made that way (no non-own Deferred entry left, or the arrival drawn), the arrival is refused and nothing ordinary or own is evicted.

**Given** a full mempool and an own arriving transaction (Deferred or not)
**When** FR33 runs
**Then** it is always admitted, draining non-own Deferred, then non-own ordinary, then own Deferred, then own ordinary entries.

**Given** FR32 step (1) re-adds a switch's undone transactions as Deferred (DEC-309) into a full pool
**When** each re-add runs FR33
**Then** it follows the Deferred-arrival rule above (no ordinary survivor is displaced), deterministically for the seed.

**Given** the same seed and the same call sequence
**When** eviction runs on two instances
**Then** the pools are identical (FR63, DEC-090); within each class the draw stays uniform.

**Notes:**
- Mempool crate only (`evict_for_non_own_arriving`, `evict_for_own_arriving` and their slot counters / `nth_*` helpers learn the Deferred class); `try_add` already receives `is_deferred`. No key or window logic enters the crate (FR30, DEC-351). No RAM change.
- KB: PRD FR33 (the victim order and the Deferred-arrival refusal), FR31 (the capacity refusal of a Deferred arrival), operating model §7.7 row 3 and §6, architecture §6.8, DEC-082 / DEC-090 cross-references; DEC-383.
- Tests: each class order; a Deferred arrival refused when only ordinary / own entries remain; an ordinary arrival evicting Deferred first; own arrivals always admitted; a junk flood (unseeded initializers) never reducing the count of ordinary entries; switch re-adds; determinism; mutation pass over the class predicates.

### Story 7.9: Exact Check of the Vote-Independent Evidence Content in a Window-Anchored FR3 Pass (FR3, FR27, FR71; DEC-177, DEC-259, DEC-262, DEC-396, DEC-397, DEC-398)

> Added 2026-11-30 by the Project Lead, from the Story 7.6 create-story discussion (the DEC-262 "always exact by `p − 1 ≥ a + H + W − 1`" divergence, 7.6 D5). ~~**The shape below is the create-story analysis, not yet ratified; its decisions are taken at this story's create-story.**~~ *(Settled: ratified 2026-12-01, see the note above; the shape below is superseded.)* Runs after Story 7.6 (it uses 7.6's currency walk and the D2 recount). Its position relative to Story 8.5 is the Project Lead's call: evidence blocks appear on a live chain only once 8.5 enables support emission.

> **Ratified shape (Project Lead, 2026-12-01; story file `7-9-exact-recheck-of-pass-trusted-evidence-before-ready.md`, DEC-396, DEC-397).** The create-story found that the end-of-pass rewind below cannot make the vote verdicts exact: an FR37 reset is undone from the block's own snapshot, so a rewind through the evidence block judges its late list against itself. It also found that the vote-independent half (`A'`, `m`, `r_eff`, members, keys, the seed's currency, the aggregate; a twin round's subgroup) is exact at the block's own step once `p − W ≥ a`. So DEC-262's condition is split there: the window condition and the roster gate the check, the vote condition only the vote projection (DEC-396); where the projection is trusted, the late values of known nodes and the watermark bound of the listed ids are still checked (DEC-397). No end-of-pass re-check, no pending mark, no `vote_projection` change. Runs now, before Epic 8 (independent of 8.5). Rejected at ratification: making a reset seed a vote (no guaranteed gain: on a minimal segment every vote is known only after its top block). The shape below is **superseded** and kept for the record.

> **Built 2026-12-01 (dev-story):** blockchain PR #54, KB PR #103; `judge_evidence` / `judge_twin_fact` split, DEC-397's per-node late check; 737 tests per scheme.
> **Code review 2026-12-01:** DEC-398 — where the vote projection is trusted, the late list's structure (room, no proposer, no id twice, `u` first) and the carried twin round's bounds (opener form, watermark) are still checked; 740 tests per scheme.

**The problem.** A window-anchored FR3 pass (segment `[a, top]`, at least `W + H` long, DEC-177) checks an evidence block exactly only when `p − W ≥ a` **and**, at `p − 1`, the roster is known, every node's vote is seeded and every marked signer's key is seeded (DEC-262). Otherwise it trusts the content, aggregate signature included, and sets `BlockEntry` bit 6 (DEC-259).
- The vote condition is pass-time knowledge. A vote is seeded only from a seed event at or after `a + H` (DEC-177), because three mechanisms depend on history below the segment for `H` blocks:
  - the DEC-178 liveness credit (creator of `s − H`);
  - the DEC-337 late-node hold (`min(H, 255)` blocks after an evidence block);
  - the DEC-279 FR72 credit drop (`H` blocks after a fact block).
- On a minimal segment (`top = a + W + H − 1`, every restart) the evidence blocks with `p − W ≥ a` all lie in the top `H`. There the vote condition is only opportunistic, and with many nodes practically always fails: one node whose FR50 source lies in `[a, a + H)` is enough.
- So the most recent, still-switchable (FR58) evidence blocks a joiner or a restarted node accepts are trusted, not checked.
- At the pass's end, however, the projection at `top` is complete: the top `W` blocks `[a + H, top]` give every node a seed at or after `a + H` (FR50). ~~A scoped rewind from `top` is then exact down to any `p − 1 ≥ a + H − 1`.~~ *(Disproved at create-story, F1: an FR37 reset is undone from the block's own snapshot, so a rewind through the evidence block restores its listed nodes from its own list.)*

**Superseded shape (create-story analysis, 2026-11-30; replaced by DEC-396):**
- **Where:** at the end of `run_processing_pass`, still in Processing, before `promote_candidate_active` / the Ready entry; window-anchored passes only.
- **Which blocks:** evidence blocks (and twin fact blocks for rule 6) that the pass trusted only for the vote / roster / key condition while `p − W ≥ a` (fact: `s − W ≥ anchor`). On a minimal segment exactly the top `H` blocks hold them.
  - The pass leaves bit 6 **unset** on exactly these (an evidence or fact block carries no transaction, so bit 6 means "the evidence check is final"). The candidates are found by a RAM scan of `BlockEntry` payload types from `top` down to `a + W + 1`. No new state, no use of the spare bit 7.
  - Blocks trusted for the window condition (`p − W < a`) keep bit 6 as today: a later Ready walk could not check them (their `A'` needs creators below `a`).
- **How, per candidate, ascending:**
  - force the exact mode;
  - the votes at `p − 1` through `vote_projection` generalized so the engine may stand above the tip (rewind `top → p − 1`, step, re-apply to the tip, the at-tip step, re-apply to `top`; today's direct case is `top == tip`), in place with a guaranteed restore (DEC-238 / DEC-258);
  - `A'` at `p − 1` by the pass's `build_active_set_over(p − 1, p − W)`;
  - the seed's currency by 7.6's recount at `top` (once) and walk (`circulating_currency_at(top, p − 1)`);
  - the aggregate verification.
- **Outcome:**
  - Ok → `mark_signatures_accepted`;
  - Invalid → the pass fails with `Invalid { block_idx }`, the existing FR5 recovery (durable deletion of the block and its descendants, back to Collecting), the same verdict an exact in-pass check would have given;
  - a local fault → the pass's local failure.
- **Cost per candidate:** about `4 · 2H` vote steps (one block read plus header reads each), at most `W` reads for `A'`, a `≤ 2H`-block currency walk, and one aggregate verification (seconds with BLS). The `W`-read currency recount runs once per pass with at least one candidate. Candidates need a deviation in the top `H`: expected-rare, but when present almost always trusted today.
- **Residual:** an evidence block whose run straddles `a + W` (`p < a + W ≤ e`) stays trusted: its `A'` needs creators below `a` (DEC-262's window-trusted zone, unchanged).
- **Rejected at the analysis:**
  - carrying the liveness-credit target (or the hold / FR72 state) in blocks: a wire and consensus change, and the target alone does not move the `a + H` boundary (the hold and FR72 also reach `H` below);
  - any stored state snapshot (excluded by the Project Lead).

**Relation to Story 7.6 D5** (the O(1) `vote_seeded_below` clause: every vote is seeded when `p − W ≥ a + H`): with this story D5 is an optimization for segments longer than `W + H`, and it makes DEC-262's "always" sentence true.

**KB at this story:**
- DEC-262: the pass's end re-checks exactly what became checkable.
- DEC-259: bit 6 left unset on a pending evidence block.
- PRD FR3, ADR-015's window-anchored paragraph, operating model §7 (FR3 pass).

**Tests:**
- a `W + H` fixture past genesis with a deviation run in the top `H` whose subgroup check the pass trusts:
  - a real evidence block re-checks Ok and gets bit 6;
  - a junk `supporter_vote_sum`, a junk late list and a junk aggregate each fail the pass with `Invalid` at that block (FR5 recovery);
- a run straddling `a + W` stays trusted;
- the vote engine byte-identical after the re-check;
- a read fault is local;
- a genesis-anchored pass runs nothing;
- mutation pass.

### Story 7.10: Knowledge-Base Terminology and Notation Unification (KB governance; DEC-399)

> Added 2026-12-01 by the Project Lead, from a terminology review of the knowledge base and the dev / review output (one word per concept; fixed letters only for the most important concepts, and then always used; no unexplained letter codes). Decisions D1–D7 ratified the same day, one at a time; story file `7-10-kb-terminology-and-notation-unification.md`. KB only: no Rust crate changes, no behavior change.

As the Project Lead, and as every agent that plans, implements or reviews from the knowledge base,
I want one canonical word per concept, a small set of fixed symbols defined once and used every time, the mechanism letters defined in one legend, and no undefined story-internal codes in KB prose,
So that a reader never has to guess whether two words name two things, or decode a letter or code from memory.

**Acceptance Criteria (summary; the story file is authoritative):**

**Given** the knowledge base after this story
**When** a fixed symbol (`W`, `H`, `S_head`, `S_tail`, `D`, `a`) or a mechanism-legend letter appears
**Then** it has exactly one meaning, defined once in a PRD "Notation" section (the glossary links it); `h` is gone (`r_eff` / `S_head`), the twin round-opening fact block is `f`, the expected creation time `t_exp`, and abbreviations (`Hv`, `vs`, `vi`, `g`, `M`, `L`) are spelled as their parameters.

**Given** KB prose outside the decision register's Recorded in column
**When** a decision is cited
**Then** it is cited by its DEC number, never by a story-internal label (`Story x.y Dn`, `RDn`, `E7-5`, `R2`, `ACn`), and `AR12` reads "node runtime".

**Given** the lifecycle and evidence vocabulary
**When** they are used
**Then** the phases are *Collecting* / *Processing* / *Ready* ("phase"), the approval block always carries "approval evidence", the invalidity term is "exact evidence of invalidity", and the word list of the story file holds (chain switch, common ancestor, side branch, active-chain window, late-node list, Tier 3, node runtime, …).

**Given** a later change
**When** dev-story completes
**Then** `terminology-check.py` (workspace root) reports zero banned forms, and new story files follow the `project-context.md` conventions (one `D` series per story, `(a)/(b)/(c)` options, "RATIFIED (x) — Project Lead, date → DEC-n", the three BMAD review tags).

## Epic 8: Block Creation, Creator Selection, Vote Finalization & Timeout Recovery

> **Placed by the Epic 8 epic-start reconciliation (from the Epic 7 pass, 2026-11-26):** DEC-329, the FR26 support-relay narrowing (verify supporters registered at or below `p − 1` when the deviation is held as a sibling of the active block at `p`), lands before 8.5; and the 6.7 defensive-branch review chore (DEC-325) runs before this epic's first story. *(Reconciled 2026-12-01: DEC-325 done (chore round merged 2026-12-01); DEC-329 placed as an 8.5 AC, E8-10 below.)*

Enable the local node to author blocks when it is its turn, and own the internal time-driven scheduler that paces creation and recovery. This epic owns the **active-mode emission spine**: the FR44 local-is-current-creator determination read from the Epic 3 creator-order projection, the FR45 ordinary transactional block-creation path (trigger conditions, deterministic mempool selection, content-class mutual-exclusivity, header construction, and post-creation effects routed through the Epic 7 forward-extension update set), the FR46 internal multi-deadline scheduler that realizes the AR4 `NextCall` contract against an external "wake-me" driver, the FR47 grace-period fallback-cycle progression, and the FR53 `sequence` monotonicity invariant with its `u32::MAX` refusal ceiling.

Scope discipline — three layering facts keep this epic consistent with what came before and what follows. (1) **Creation reuses the value layer, it does not re-implement it.** FR45 post-creation effects route through the exact Epic 7 Story 7.2 FR35 forward-extension update set plus the FR36 creator credit — locally authoring a block means assembling content and then running it through the same acceptance path an inbound block takes (NFR5: created-then-accepted ≡ inbound-accepted). The vote module (Epic 3, FR37 / FR38) owns accumulated-vote tracking, the creator-order projection, and the creator reset-on-acceptance; Epic 8 only *triggers* those by accepting the block it created, and **grace-period expiry applies no accumulated-vote reset** (FR44 / FR47) — the originally-top node's reset is the FR37 grace-period penalty applied only when a deviation block is accepted (Epic 6). (2) **The replay-obligation slot is framed here and filled in Epic 9.** FR45's content-assembly priority *reserves* replay obligations as top-priority head content and enforces the registration / complex mutual-exclusivity content-class rule and the size-bound guarantee, but the replay-obligation *detection* (impending tail drop) and the replay-*content* generators (FR49 chain-config replay, FR50 balance NodeInfo packing, FR51 zero-input UTXO carry-forward) are owned by Epic 9 (Bounded Retention). During the FR48 bootstrap-anchored growth phase the active-chain tail does not advance (chain length `< W`), so no replay obligation fires and Epic 8's ordinary transactional creation path is fully exercisable on its own; Epic 9 plugs its generators into the reserved slot. (3) **The scheduler owns the clock seam; the behaviors plug in.** FR46's scheduler (logic in an `api/` child, DEC-266; reconciled 2026-12-01) centralizes the time-driven deadlines — five named by FR46 (DEC-243 added the FR29 replay insertion) plus the FR9 pacing release (E8-8) — and computes the single AR4 `NextCall`. Two are Epic-8-owned (block-creation interval, grace-period expiry); two wire into already-built surfaces — the missing-parent re-query drives the Epic 4 `chain_heads` Stored-head parent-recovery request seam (with FR46's global-cooldown + per-head-retry + tie-break discipline), and the mempool-replenishment request carries the Epic 7 FR30 mempool CRC32 index (the responding side, FR43, is Epic 10). The module never consults a wall clock — it acts only on the monotonic time the external driver passes on each tick, which is exactly the **embassy-free seam**: embassy's timer lives in the node-runtime bridge, and the AR16 std-host harness drives ticks with a controlled monotonic clock for FR63 deterministic replay. Unlike Epic 7's FR13 re-dissemination, **every Epic 8 creation, selection, and scheduling decision is fully deterministic and replay-equivalent** (FR63 / NFR25; NFR cite reconciled 2026-11-25).

*FRs covered: FR44, FR45, FR46, FR47, FR53, FR70, FR71, FR72 (twin evidence and resolution, Stories 8.6 and 8.7). Relevant ARs: AR8 (module decomposition, reconciled 2026-12-01 — AR3 is "consume existing deps"; under DEC-266 the FR44 eligibility decision, the FR45 assembly path, the FR46 deadline registry and the FR47 progression read `Blockchain` fields and so live in `api/` children, with only pure state types in the top-level `creator.rs` / `scheduler.rs` / `emit_scratch.rs`, which are doc stubs today; `approval.rs` holds the FR27 pure types and `api/proposer.rs` the proposer methods shared with Epic 6 — E8-11), AR4 (single-outcome scheduling-pull — FR46 *is* the internal owner that computes the `NextCall` every outcome carries; creation surfaces as one outcome carrying a `BlockView` for dissemination, with trigger (a) provoking `NextCall::At(now)`), AR9 (build capacity, reconciled 2026-12-01 — `MAX_BLOCK_SIZE` is a chain-types size-tier feature (`block-size-2016` / `block-size-65536`, DEC-220), not a const generic; the fill threshold is chain configuration ID 20; `MAX_AGGREGATED_SIGNATURES` is a crypto-lib constant; the blockchain's const generics are `MAX_NODES`, `SNAKE_CHAIN_LENGTH_MAX`, `MAX_BLOCKS`, `MAX_BRANCH_COUNT`, `AVAILABLE_UTXO_BYTES`, `MEMPOOL_COMPACT_BYTES`, `MEMPOOL_MAX_ENTRIES`), AR11 (PRNG — deterministic; Epic 8 introduces **no** non-deterministic path), AR13 (`CryptoTrait` — the creator signs the 90 B FR70 preimage, the header bytes before the signature ‖ SHA-256(payload), built by chain-types `BlockBuilder::build_signed` (DEC-272; reconciled 2026-12-01)), AR14 (chain configuration through `moonblokz-configuration`'s `Config: ChainConfigTrait`, `active_configuration()` accessors — the fixed stub was retired in Story 5.8 (reconciled 2026-11-25): fill threshold (ID 20 `block_fill_threshold_percent`), inter-block interval (ID 1), `mining_reward` (ID 5, the `mined_amount` value; accessor added by Story 7.2), `replay_block_reward`, grace-period window length (ID 2), grace step (ID 31, registered by Story 6.15, accessor added by 8.5), mempool replenishment interval (ID 22 `mempool_replenishment_interval_ms`), `parent_recovery_min_emit_interval_ms`, `parent_recovery_per_head_retry_interval_ms` (already bound to the head's chain-info source, `api/chain_config.rs` `parent_recovery_intervals`; reconciled 2026-12-01)), AR16 (std-host harness drives the tick callback with a controlled monotonic clock). Relevant NFRs: NFR1 (bounded memory — fixed deadline set, `MAX_BLOCK_SIZE`-bounded assembly into a fixed emit scratch buffer), NFR5 (created-then-accepted ≡ inbound-accepted equivalence via the shared FR35 path), NFR25 (deterministic creation / selection / scheduling, FR63; reconciled 2026-11-25 — NFR18 is mempool capacity pressure).*

#### Epic-start reconciliation (2026-12-01)

Run per DEC-119 and Epic 7 retro action 1, after the chore round (DEC-325 / 326 / 327, merged 2026-12-01) and before Story 12.3 (DEC-401). Every story's ACs were checked against the PRD FRs, the decision register and the source on `main`: blockchain `abcf4e0`, mempool `4539e85`, vote `f03bf82`, configuration `f9a14f9`, chain-types `24eade6`, node-runtime `7d4ce4d`, info `3a98d82`. Pure stale citations (labels, names, counts, ratified rules the ACs had drifted from, DEC-399 notation) are corrected **inline**, marked "reconciled 2026-12-01". Everything else is in a **Reconciliation notes (2026-12-01)** block under each story; where a note and the original AC disagree, **the note wins**. Deferred-work owners are in `deferred-work.md` → *Owner triage — Epic 8 reconciliation pass*.

**What the source shows.** Much of what the ACs present as new already exists:
- **8.1:** genesis `sequence 0`, the `+1` parent linkage, the Tier 1 `u32::MAX` refusal (`Tier1Failure::SequenceCeiling`, `staged_validation.rs`, with its test) and the FR14 ceiling (`next_block`, `api/transaction_intake.rs`). One defect: `post_deviation_header` (`api/proposer.rs`) builds a `u32::MAX` header when the tip is at `u32::MAX − 1`.
- **8.2:** the vote crate's `top_creator`, `creator_at_rank`, `is_creator_within_rank` (documented as the FR44 admitted-set check; no blockchain caller yet). Missing: the I-10 creator-entitlement validity check (DEC-010 gave it to 8.2): `check_header` does not check that a normal-form block's creator is the FR38 top, so in Ready any node's normal-form block is valid today (deferred-work, 6.2 review and 6.7).
- **8.3:** the FR45 order (`Mempool::top_n_for_exchange` / `priority_precedes`: fee-per-byte, own, `hash_crc32`, bytes; no production caller), the DEC-174 / DEC-196 bound helpers, Tier 1 registration / complex exclusion, the step's `DuplicatePublicKey` (DEC-358), the clean-slot rule at intake, Tier 2 and Tier 3 (`slot_rule`), `tail_obligation` / `tail_drop_binding`, the signing preimage and `BlockBuilder::build_signed`, `post_deviation_header`, `build_evidence_block` / `open_approval` / `approval_step` (test callers only), `reevaluate_if_due` (DEC-371, called from `receive_block` and `initialize_from_storage`). Not built: assembly, header construction for ordinary and deviation blocks, the creation outcome, the fact-block builder (the chain-types writer is `BlockBuilder::twin_fact_payload_mut`), intake twin detection, the FR9 pacing rule.
- **8.4:** the whole FR46 parent-recovery discipline (global cooldown, per-head retry, never-requested `0`, most-overdue tie-break, one per tick: `on_tick`, `ChainHeadsTable::select_parent_recovery`, built by 4.4), `NextCall` / `CallResult` / `TickOutcome { Idle, SendParentRecoveryRequest }`, the node runtime's `Timer::at` loop. `SchedulerState` is a unit stub; the twin run in `approval_step` (DEC-277 (a)) is not built.
- **8.5:** ID 31 is registered (6.15, default 900 000, no accessor, not in the default test); `evaluate_support` takes the header fields 8.5 needs; the scoped rewind `vote_projection` covers the DEC-200 sibling header; `grace_admits` (`api/proposer.rs`) is a `false` seam. The configuration crate still bakes ID 1 = 60 000 and ID 2 = 30 000, against 900 000 / 240 000 in the specification and DEC-183 / DEC-186.

**Decisions — recommended by the reconciliation pass, all RATIFIED by the Project Lead on 2026-12-01** (decision register: E8-1 → DEC-403, E8-2 → DEC-404, E8-3 → DEC-405, E8-4 → DEC-406, E8-5 → DEC-407, E8-6 → DEC-408, E8-7 → DEC-409, E8-8 → DEC-410, E8-9 → DEC-411, E8-10 → DEC-412, E8-11 no new decision (DEC-266), E8-12 → DEC-413, E8-13 → O-050, open until 8.5 create-story). The two unowned deferred-work items went as recommended: the `grace_admits` no-read test to 8.5, the discarded `classify_tail_drop` call to 8.3. Each recommendation was checked against system-constraints §0.1 (DEC-139): the ratified principles it touches are named, specified incremental mechanisms are kept, and event-time information is preferred over new state.

| ID | Decision | Owner / when | Recommendation | Rejected |
|---|---|---|---|---|
| E8-1 | 8.1's scope: ACs 1, 3, 4 describe built behaviour; one creation path breaks FR53 | 8.1 | Retitle 8.1 "Sequence Ceiling on Every Creation Path (FR53)". ACs 1, 3, 4 become verification-only. The deliverable is one shared next-sequence rule (`checked_add(1)` refused at `u32::MAX`, as `next_block` already does) used by `next_block`, `post_deviation_header` and every Epic 8 builder, with a test at a tip of `u32::MAX − 1` on each; remove the stale "is Epic 8 / Story 8.1" forward tags (`intake.rs`, `snake_chain.rs`). Principle: FR53 (i) — the node never creates a block Tier 1 refuses. | (b) Fold into 8.3: a known FR53 defect stays in built code for two stories, and the rule is spread over builders. (c) Close 8.1 as done: the defect is real. |
| E8-2 | The I-10 creator-entitlement check is not built anywhere (operating model: "not built (Epic 8)"; DEC-010 → 8.2), and no 8.2 AC owns it; deferred-work also asks for the creator-id range check | 8.2 | 8.2 owns the validity half of FR44, at Tier 3 and in the FR3 pass: a normal-form block (`first_voted_node == creator`) is valid only if its creator is the FR38 top at `p − 1`, except where FR27's overrides give the normal form to a non-top creator (the proposer's approval evidence block and replay blocks on its own run, I-11 / `check_run_rules`); the creator id must be at most the `max_known_node_id` watermark (node ids are contiguous). The top identity is checked where the projection is authoritative, the same rule `check_header` already applies to a deviation's `first_voted_node` (a window-anchored pass before `a + H` trusts it, DEC-177). Grace admission stays local and never enters it (DEC-183). Mark deferred-work's 5.4 item (c) ("within the grace-period admitted rank") superseded by DEC-183. | (b) The 5.4 form — validity by grace rank: it depends on local time, so nodes would disagree (contradicts DEC-183 / I-10). (c) Leave it to 8.5: the check is independent of grace, and every Ready block stays unchecked until then. |
| E8-3 | 8.3's selection must be exactly the mechanism FR13 models (DEC-376 / 379 / 380 / 382), or FR13 raises false re-disseminations; PRD FR45 and the 8.3 ACs state neither the greedy semantics nor the UTXO-output cap, and FR13 ignores the clean slot | 8.3 (both sides) | FR45 fills greedily: due replay content first (Epic 9; carry-forwards fixed), then candidates in `top_n_for_exchange` order (Deferred entries skipped); each is included iff (1) its anchors / UTXO references are inside `[max(0, s − W), s)` (DEC-174 / DEC-196), (2) the content class holds (one kind per block; DEC-358 one registration per key), (3) at a clean slot `s ≡ H − 1 (mod H)` it is clean (DEC-265), (4) the whole serialized block still fits `enforceable_block_size_limit()`, (5) the block's UTXO outputs stay within `enforceable_max_utxo_outputs()` (ID 4, DEC-380), and (6) it passes the shared step **cumulatively** on the post-state of the content already chosen, reusing the verified bit (DEC-374); a candidate that fails is skipped and the next one tried (skip-and-continue, which FR13's `Σ len of ratio ≥ candidate` room already models); a candidate refused by (6) is marked Deferred as FR13 does (DEC-382). FR13 gains condition (3) so it models FR45 at slot blocks. PRD FR45 states (1)–(6). Add the missing intake test for DEC-360's per-transaction output cap. Principle: "model the mechanism" — FR13 and FR45 share one definition. | (b) Stop at the first candidate that does not fit: FR13 would then call a smaller later candidate "fitting" — false alarms. (c) Dry-run each candidate on its own: two transactions spending one balance would both pass and the node's own block would fail its own Tier 3. (d) Leave FR13 without the slot condition: one false re-dissemination per slot block whenever a better non-clean candidate is held. |
| E8-4 | Creation outcome: the PRD FR10 annotation maps FR45 creation to a receive-side `AcceptedAndSendNewBlock(BlockView)`, while the 8.3 AC (trigger (a) → `NextCall::At(now)`), FR13 ("own creation path … no FR10 response"), architecture §8 (`on_tick` creates) and DEC-371 (creation roots) make it a pull; names differ (`AcceptedAndSendNewBlock` / `CreatedBlock` / `AcceptedAndSendBlock`); architecture §6.6 borrows a `BlockView` from `EmitScratch`, while `build_evidence_block` returns an owned `Block` | 8.3; payload form at 8.3 create-story | Creation is surfaced **only** by `on_tick` (one `TickOutcome` variant for every created block: ordinary, approval evidence, replay, fact); a mempool or block event that satisfies trigger (a) returns `NextCall::At(now)`. Remove the receive-side creation variant from the PRD FR10 annotation and use one name. The payload form is settled at 8.3 create-story with a node footprint measurement, between an owned `Block` (the `build_evidence_block` precedent; the enum grows to `MAX_BLOCK_SIZE`) and a reference to the stored block that the node runtime reads through a read-only accessor (the DEC-316 precedent; the block is written before broadcast, DEC-019). `EmitScratch` leaves the architecture unless chosen. | Receive-side creation: contradicts FR13 and DEC-371, and nests block building inside intake (both stack peaks in one frame). A borrowed `BlockView` from `EmitScratch` in the outcome: holds `&mut self` across the runtime's send (rejected for the same reason in DEC-316). |
| E8-5 | Grace origin: architecture §6.7 (`SchedulerState`, "critical invariant") and decision row 14 make the creation and grace deadlines "network-wide-consistent", computed "from the previous block arrival timestamp" | KB now; fields at 8.4 / 8.5 | Rewrite §6.7, the field sketch and row 14 to DEC-186: both deadlines are local; the grace origin is `t_exp = min(t_fill, max(t_accept + inter_block_interval_ms, t_first))`, and `t_accept`, `t_first`, `t_fill` are recorded by the scheduler when the event happens (event-time, DEC-139 rule 3), with no per-block field. | (b) Keep §6.7 and amend DEC-186: nodes share no clock epoch (architecture §1.5), so no deadline is network-wide; it contradicts DEC-183 / I-10. |
| E8-6 | Algorithm 5 step 1 ("only the highest-voted node's block is accepted") reads as a validity rule; the section lacks `t_exp`, the window and the step; FR47 writes "the `k`-th expiry admits rank `k + 1`" while the PRD legend writes "rank `k`" (ranks from 0) | KB now | Reword Algorithm 5 as local admission (creation and support), with the DEC-186 / DEC-203 schedule, and no expiry while nothing is includable; write FR47 in the legend's notation (ranks from 0, top = rank 0, so the `k`-th expiry admits rank `k`). Same node either way; the vote crate's `is_creator_within_rank(n)` takes a count (the first `n` ranks), which 8.2 documents. | (b) A note pointing to I-10: leaves a validity reading in the algorithm document implementers read. |
| E8-7 | Who owns `TickOutcome`'s variant set and the one-per-call precedence (created block, support, parent recovery, replenishment, pacing release) | 8.4 | 8.4 owns the full set and the precedence rule (one outcome per call, the rest through `NextCall::At(now)`, PRD FR10 2026-10-12); 8.3 adds the creation variant, 8.5 the support variant inside that rule. Architecture §3.2 lists the enum. | Each story adds its variant with its own ordering: precedence would be decided three times. |
| E8-8 | Deadline set: the 8.4 ACs say "four" (DEC-243 made it five) and none counts the FR9 pacing release: a paced block is stored below Tier 3, so only the module can release it; `chain_heads`' `arrival_timestamp` is head-scoped, and the EXTEND event restamps it, so the parent's arrival time is gone once the child is stored | 8.3 (rule) + 8.4 (deadline); arrival source at 8.3 create-story | FR46 tracks: block-creation interval, grace expiry (twin retries anchored at the fact block's acceptance use the same machinery, DEC-282), missing parent (built, 4.4), FR29 replay insertion (DEC-243), mempool replenishment (ID 22), and the FR9 pacing release, which surfaces the released block as a relay outcome. The pacing verdict reads the parent's arrival at the child's intake, when the parent is a head (its `arrival_timestamp` is still the parent's), and the scheduler keeps the absolute release time (event-time, DEC-139 rule 3); a child of an interior block (a fork) has no stored parent arrival — 8.3 create-story rules that case, and adds a second per-head timestamp (8 B × `MAX_BRANCH_COUNT`) only if event-time information is not enough. 8.4 AC1 follows AR4: state-changing entries return `NextCall`, read-only queries none; `receive_support` that completes a package returns `NextCall::At(now)` for the approval evidence. | (b) The caller re-submits the block: the node runtime does not hold it (it is stored, DEC-019) and FR10 has no such contract. (c) A per-block arrival field: +7.2 KB at `MAX_BLOCKS = 600`, rejected 2026-07-30 (BLS margin). |
| E8-9 | Configuration: IDs 1 / 2 code defaults 60 000 / 30 000 vs 900 000 / 240 000 (specification, DEC-183, DEC-186); ID 31 has no accessor; IDs 1, 2, 31 accept 0 | 8.3 (IDs 1, 2); 8.5 (ID 31 accessor) | 8.3, the first reader of ID 1, moves both code defaults to the specification in one configuration change (the cycle tests that depend on them move once); 8.5 adds ID 31's accessor and default-test line. A zero is accepted as the founder's choice (grace and pacing are local and cannot split consensus, DEC-183; step 0 means "every rank after the window"); the consumers are total: saturating `u64` deadlines, `k` capped at the creator-order length, no division by the step. | (b) An acceptance floor: a new configuration rule for values that cannot split consensus, and test chains may want 0. (c) A consumer-side clamp: invents a value the chain never declared (the DEC-311 reasoning). |
| E8-10 | DEC-329 (the FR26 relay narrowing) has no owning story or AC | 8.5 | An 8.5 AC, built before `grace_admits` opens production support emission (the precondition is met inside the story); it changes `support_is_acceptable`'s off-chain branch and `support_signature_holds` (`api/support.rs`). | (b) A separate story: a story cycle for one relay branch. (c) An Epic 6 follow-up now: no consumer until 8.5 emits supports. |
| E8-11 | Module placement (AR8 vs DEC-266) | 8.2–8.5 | No new decision: DEC-266 applies — logic in `api/` children, pure types only in `creator.rs` / `scheduler.rs` / `emit_scratch.rs`, which are removed if they stay empty. Architecture §4 module counts are corrected in the KB. | — |
| E8-12 | Timing items Epic 8 will hit, not on Story 12.3's list: the support-evaluation cost at an expiry (deferred-work, 6.4), the blocking approval-evidence verification (DEC-375 left it for 8.4 "with the hardware"), and the unexplained +12 984 B `bls-min-sig` flash delta from 7.3 (retro action 5) | 12.3 | Add the three to 12.3's ACs: `evaluate_support` at an expiry with a full subgroup, the approval-evidence aggregate check, and the flash delta analysed on 12.3's footprint run. | Measure in 8.4 / 8.5 after building: the reasoning of DEC-401 (host estimates have missed on this hardware). |
| E8-13 | What ends or restarts the grace schedule for `p` is not defined (a normal block at `p`, an approval evidence block, `p − 1` leaving the active chain; an approval-less deviation at `p` does not end it, FR47) | 8.5 create-story | Record the question for 8.5 create-story with the direction: the schedule for `p` lives while the active head is `p − 1` or an approval-less deviation run at `p` (DEC-200); any other active-head change starts a new origin. | Deciding it now: it depends on the scheduler fields 8.4 defines. |

**Knowledge-base edits (done in moonblokz-info PR #107, branch `epic-8-reconciliation`; `terminology-check.py` 0 findings):**
- PRD FR45: the greedy semantics and conditions (1)–(6) of E8-3; FR13: the clean-slot condition; FR10: drop the receive-side creation variant (E8-4); FR46: the six tracked behaviours (E8-8); FR47: the legend's rank notation (E8-6).
- Architecture §6.7, the `SchedulerState` sketch and decision row 14 (E8-5); §3.2 `TickOutcome` (E8-7); §4 module counts and §6.6 `EmitScratch` (E8-4, E8-11).
- Algorithm 5 (E8-6). Operating model: I-10's owner and pass column (E8-2), the FR45 / FR46 rows. Configuration specification: the zero rule for IDs 1, 2, 31 (E8-9).
- System constraints §3: the stale "defaults to 30 s" cell. Decision register: one row per ratified E8 item, DEC-010 marked amended for its owner.

**Cross-epic consequences:**
- Story 12.3 gains the three E8-12 items.
- Deferred-work: DEC-360's two items marked resolved; the 5.4 item (c) superseded (E8-2); Epic 7 "Owner: none" items given an owner or won't-do (deferred-work triage section).
- Epic 9 re-reconciliation (carried, A4) is unchanged by this pass.

**Proposed order:** 12.3 → 8.1 → 8.2 → 8.3 → 8.4 → 8.5 *(amended 2026-12-02 by DEC-422: 12.3 → 12.4 → 8.1 → …; amended 2026-12-05 by DEC-445: … → 8.3 → 8.4 → 8.6 → 8.5)*. 8.3 builds the creation root and the creation-interval deadline it needs; 8.4 generalises them into the deadline registry with the replay insertion, replenishment and pacing release; 8.5 opens `grace_admits` after DEC-329.

### Story 8.1: Sequence Ceiling on Every Creation Path (FR53)

*Retitled 2026-12-03 per DEC-403 (outline title: "Sequence Monotonicity & the u32::MAX Refusal Ceiling"); the sprint-status key is unchanged.*

As a blockchain-module developer,
I want the `sequence` field established as a strictly `+1`-incrementing `u32` with `u32::MAX` reserved as an always-refused sentinel,
So that every creation and intake path shares one unambiguous, replay-deterministic sequence space without wrap-around in MVP (FR53).

**Acceptance Criteria:**

**Given** genesis and forward extension
**When** `sequence` is assigned
**Then** genesis block #0 has `sequence == 0`, and every forward extension on the active chain increments `sequence` by exactly `+1` (no gaps, no reuse); all MVP sequence comparisons (FR2 stopping conditions, FR14 `anchor_sequence ≥ S_tail`, FR48 head-advance / tail-drop, FR60 out-of-window detection, FR9 Tier 1 `block.sequence > tx.anchor_sequence` and `tx.anchor_sequence ≥ max(0, block.sequence − W)`, FR21 admissibility; reconciled 2026-12-01) are interpreted with simple unsigned-integer ordering of `u32` values.

**Given** block creation (FR45) when the active-chain head is at `sequence == u32::MAX − 1`
**When** any further head-advance is considered
**Then** the local node's head-advance is **structurally suspended at that ceiling** — no ordinary mempool content and no pending replay obligation may force creation of a `sequence == u32::MAX` block; creation produces no block past `u32::MAX − 1`.

**Given** an inbound block whose declared `sequence == u32::MAX`
**When** it reaches the Epic 4 intake gate
**Then** it is exact evidence of invalidity per FR16 and is rejected at intake regardless of its `previous_hash` linkage (the block is never stored). *(Reconciled 2026-12-01: already built — `tier1_gate` returns `Tier1Failure::SequenceCeiling` before linkage, `staged_validation.rs`, test `tier1_rejects_sequence_ceiling`; verification only.)*

**Given** the deliberate MVP scope decision
**When** sequence semantics are implemented
**Then** **no wrap-around handling exists** — no modular sequence-space semantics, no wrap-block / genesis discrimination rule, no ancestry-based comparison — and `u32::MAX` is a reserved always-rejected sentinel so that no legitimate `u32::MAX` block exists to which a wrap continuation could ever link; sequence wrap-around is an explicitly out-of-scope post-MVP feature.

**Given** identical input event sequences against identical initial state replayed under AR16
**When** sequence assignment runs
**Then** identical `sequence` values are produced up to the `u32::MAX − 1` ceiling and any block at or beyond `u32::MAX` is identically rejected (FR63 determinism preserved within the MVP sequence space).

**Reconciliation notes (2026-12-01; E8-1 → DEC-403):**
- ACs 1, 3, 4 are built (genesis `sequence 0` in `api/genesis.rs`; the `+1` parent linkage in `blocks.rs`; the Tier 1 `SequenceCeiling`; no wrap code exists) and become verification-only.
- AC2 is the deliverable: one next-sequence rule refusing `u32::MAX`, shared by `next_block` (`api/transaction_intake.rs`, already correct), `post_deviation_header` (`api/proposer.rs`, which today returns a `u32::MAX` header for a tip at `u32::MAX − 1`, a block its own Tier 1 refuses) and every builder Epic 8 adds; a test at a tip of `u32::MAX − 1` for each existing caller.
- The unchecked `head.sequence() + 1` in `api/forward.rs` is unreachable (no `u32::MAX` block is ever stored); keep it or route it through the rule — the story decides, with the reason.
- Remove the stale forward tags "FR53's `u32::MAX` refusal is Epic 8" (`intake.rs`) and "is Story 8.1" (`snake_chain.rs`).

**Create-story decisions (2026-12-03; DEC-433..436, Story 8.1 file supersedes the ACs above):**
- The rule is `snake_chain.rs` `next_sequence`, beside the ceiling constant Tier 1 also uses (DEC-433); `next_block` and `post_deviation_header` take it, and so does every builder Epic 8 and Epic 9 add.
- There are eleven unchecked `+ 1`s on stored entries, not one (`api/forward.rs` ×2, `api/switch.rs` ×2, `api/support.rs` ×2, `api/window.rs`, `api/evidence.rs`, `api/proposer.rs` ×2, `chain_heads.rs`; full list in DEC-434); all stay, the invariant stated once on `BlockTable::insert_at`, whose three callers exclude `u32::MAX` (DEC-434).
- The trigger side of the ceiling belongs to 8.3 / 8.4 (DEC-435, notes there); the ceiling chain (the W6 window-anchored join shifted to end at `u32::MAX − 6`, then extended to a head of `u32::MAX − 1`) is the shared test fixture (DEC-436).

### Story 8.2: Local-Is-Current-Creator Determination (FR44)

As a blockchain-module developer,
I want the binary FR44 determination that compares the local node identifier against the top entry of the Epic 3 creator-order projection, plus the Algorithm 5 expansion-window admitted-set concept,
So that the module knows exactly when it may author a block — as the expected creator or as an admitted fallback — without shifting the creator-order projection on grace-period expiry (FR44).

**Acceptance Criteria:**

**Given** the creator-order projection maintained under FR38 (owned by the Epic 3 vote module)
**When** the determination runs
**Then** it is binary: **local-is-current-creator** (local node id == the projection's top entry → initiate FR45 block assembly) or **local-is-not-current-creator** (local node id ≠ top → no creation action now; wait for the next grace-period-expiry event from the FR46 scheduler); Epic 8 *reads* this projection and neither owns nor mutates it.

**Given** the admitted set during a fallback cycle
**When** eligibility is evaluated
**Then** there is **no pre-computed fallback set**: the admitted set is simply the prefix of the creator-order admitted by the current Algorithm 5 expansion window (first-ranked, then first-and-second, then top-three, …), the originally-top node remains a member of every prefix, and the local node is eligible to create iff it falls within the current prefix.

**Given** a grace-period expiry within a fallback cycle
**When** FR44 re-evaluation runs (driven by FR47)
**Then** the module **only** advances the expansion window by one step and re-checks whether the local node now falls within the admitted set; the creator-order projection itself does **not** shift, and the originally-top node retains its full accumulated vote and top position.

**Given** the originally-top node's reset timing
**When** the determination is applied
**Then** a grace-period expiry applies **no accumulated-vote reset** to the originally-top node; the reset occurs only when (a) the originally-top node produces its own accepted block (the ordinary outcome — FR35 trigger (1) applies its FR37 step-(3) creator reset) or (b) a fallback creator's deviation block is accepted onto the active chain (the FR37 grace-period penalty applied as part of that block's forward-extension update, Epic 6).

**Given** the originally-top node is still free to produce its own block during the expansion window
**When** both an originally-top block and a deviation-bearing branch exist
**Then** branch-value selection (FR21 / FR22 with the FR28 two-stage scoring) prefers the originally-top node's branch over any deviation-bearing branch that lacks an approval evidence block (until that branch becomes competitive through its approval evidence block; reconciled 2026-12-01), so the chain's preference for the originally-top creator is preserved naturally through branch-value comparison rather than through an accumulated-vote reset — there is no per-expiry reset and no per-expiry creator-order recompute beyond expansion-window admission.

**Given** replay under AR16
**When** the determination runs against identical creator-order state and an identical grace-period-expiry sequence
**Then** the eligibility outcome and the admitted-set prefix are reproducible (FR63).

**Reconciliation notes (2026-12-01; E8-2 → DEC-404, E8-6 → DEC-408):**
- **Added AC — the validity half of FR44 (I-10, DEC-010):** at Tier 3 and in the FR3 pass, a normal-form block (`first_voted_node == creator`) is valid only if its creator is the FR38 top at `p − 1`; FR27's overrides are the exception (the proposer's approval evidence block and the replay blocks on its own run carry the normal form, I-11, `check_run_rules` in `api/evidence.rs`). The creator id must be at most the `max_known_node_id` watermark. The top identity is checked where the projection is authoritative, as `check_header` (vote crate) already does for a deviation's `first_voted_node`; a window-anchored pass before `a + H` trusts it (DEC-177). Grace admission never enters validity (DEC-183). Tests: a non-top normal-form block refused in Ready with exact evidence; the proposer's approval evidence block accepted; a creator id above the watermark refused; a window-anchored pass before `a + H` trusting it. Closes deferred-work's creator-range item (6.2 review) and the non-top normal-form item (6.7).
- The admitted-set check reuses the vote crate's `is_creator_within_rank(n)`, which takes a count (the first `n` ranks of the creator order over all `MAX_NODES` slots, zero-vote ids above the watermark included); 8.2 documents how the FR47 rank index (ranks from 0, E8-6) maps to that count, and states (with a test) whether an unregistered id above the watermark can enter an admitted prefix ahead of a registered node, and what that does.
- The FR44 determination itself is internal (never a public query; `api/calls.rs`, `lifecycle.rs`); its logic lives in an `api/` child (DEC-266, E8-11).

**Create-story decisions (2026-12-04; DEC-437..440, Story 8.2 file supersedes the ACs and reconciliation notes above):**
- I-10 is checked in the per-block step where the run state is known (`check_run_rules`), before the creator signature, with its own refusal reason; Tier 2 unchanged — a side block's I-10 is judged at its chain-switch replay, as its I-09 (DEC-437).
- A window-anchored pass judges a creator-order top (a normal-form block's creator, a deviation block's `first_voted_node`) once the watermark is authoritative and every registered node's vote is known at `p − 1`; not from `a + H` as the reconciliation note says (DEC-438, amends DEC-404). The vote crate's `check_header` takes this condition for its top test.
- The creator id is range-checked against the watermark wherever it is authoritative, before the signature; the `first_voted_node` range check takes the same gate (DEC-439, closes deferred-work 501).
- Admission is one pure function in `creator.rs` over the projection it is handed: grace step `k` admits ranks `0..=k` (`is_creator_within_rank(k + 1, ·)`); validity never calls it; callers 8.3 and 8.5 (DEC-440). An unregistered id ranks behind every registered node and enters a prefix only once the prefix holds them all.
- The check invalidates 262 of 758 existing tests (create-story probe); the fixtures are rebuilt (DEC-393), not the check relaxed.

### Story 8.3: Ordinary Transactional Block Creation (FR45)

As a blockchain-module developer,
I want the FR45 ordinary transactional block-creation path — trigger conditions, deterministic mempool selection, content-class mutual-exclusivity, header construction, and post-creation effects routed through the Epic 7 update set — with the replay-obligation slot framed as top-priority head content,
So that an eligible local node assembles and emits valid blocks from mempool content while the Epic 9 replay generators plug into the reserved slot (FR45).

**Acceptance Criteria:**

**Given** the local node is eligible per FR44 (Story 8.2)
**When** ordinary transactional creation is triggered
**Then** it initiates on either **(a)** the mempool holding enough eligible ordinary transactions to fill at least the configured transactional block-fill threshold of `block_size_limit`, or **(b)** a block-creation-interval timer event (FR46) when enough time has passed since the previous block per the chain configuration (ID 1; reconciled 2026-12-01) **and** at least one ordinary mempool transaction is includable; a non-eligible node creates nothing.

**Given** the AR4 single-outcome scheduling-pull discipline
**When** trigger (a) becomes satisfied on a mempool-changing event
**Then** the module sets `NextCall::At(now)` (immediate callback) to provoke the creation pull rather than emitting the block inline, while trigger (b) is the block-creation-interval deadline (a future `At`); the created block is surfaced as a **single creation outcome carrying a `BlockView`** for the radio layer to disseminate, with `NextCall` recomputed afterward.

**Given** content-assembly priority
**When** block content is assembled into the emit scratch buffer
**Then** content is assembled in descending priority — **first** any pending `snake_chain` essential-state replay obligations (the **reserved replay slot**; detection and content are generated by Epic 9 FR49 / FR50 / FR51 and are empty during the FR48 bootstrap-growth phase), **then** ordinary mempool transactions selected by the FR45 ordering — with the local node's own (locally-initialized) transactions prioritized over other-initialized transactions of equal fee-per-byte.

**Given** the deterministic mempool selection logic
**When** ordinary transactions are chosen
**Then** candidates are ordered by **fee-per-byte descending** (fee-per-byte = declared fee ÷ serialized byte length; `type=1` / `type=2` fee = the explicit `fee` field with `registration_price` **not** counted per FR6 / FR36; `type=3` fee = the non-negative input−output difference per Algorithm 13), with **ownership (own > other)** as a higher-precedence sort key only among equal fee-per-byte candidates, ties broken by **ascending hash_crc32** (IEEE CRC32 over the canonical transaction hash; the FR30 index), then by **lexicographic byte comparison** on hash-CRC32 collision — fully deterministic per FR63. Only a transaction whose every applicable `anchor_sequence` lies in `[max(0, s − W), s)` for the new block's sequence `s` is includable (FR6 / FR9, DEC-174); after the FR32 window-expiry removal only a future-dated anchor is skipped. *(Added 2026-10-27.)*

**Given** the registration / complex mutual-exclusivity content-class rule (FR6 Tier 1)
**When** a `payload_type=1` block is assembled and the mempool holds both registration (`type=2`) and complex (`type=3`) candidates and the block is not pre-committed by a pending UTXO carry-forward obligation
**Then** the block selects **within one kind only** (the kind whose highest-priority candidate ranks first under the selection order), the other kind waits for a later block with no carry-over priority adjustment; *(2026-11-28, Story 7.3 code review, DEC-358: the mempool keys a registration by `(new_public_key, initializer)`, so two registrations of one key under different sponsors can coexist — the selection includes at most one per `new_public_key`, the step refusing the second as `DuplicatePublicKey`; and it never includes an entry whose anchor or UTXO reference is at or above `s`, which DEC-357 now admits as Deferred up to `S_head + W`.)* a pending FR51 UTXO carry-forward forces content-class `type=1` + `type=3` (no registration even if candidates exist), while a pending FR50 balance-replay emits a separate `payload_type=2` block and does not constrain the same-sequence transaction block's content-class.

**Given** header construction
**When** the header is built
**Then** it carries `sequence` (per Story 8.1, `+1` and refused at the `u32::MAX` ceiling), `creator` = local node id, `mined_amount` = the chain-config `mining_reward` value (configuration ID 5, default 0; FR6 / FR45), `payload_type`, `consumed_votes` = the local node's accumulated vote after this block's own anti-capture interest and **before** its vote credits (DEC-156, superseding the 2026-10-12 post-credit form; reconciled 2026-12-01), `first_voted_node` / `consumed_votes_from_first_voted_node` = (local node, 0) when the expected creator or set per the grace-period deviation accounting when a fallback creator, `previous_hash` = hash of the current active-chain head, and `signature` over the 90 B FR70 preimage — the header bytes before the signature ‖ SHA-256(payload) (DEC-272), built by chain-types `BlockBuilder::build_signed` (AR13 `CryptoTrait`; reconciled 2026-12-01).

**Given** post-creation effects
**When** the created block is finalized
**Then** it updates derived state via the **same path as inbound active-chain extension** (Epic 7 Story 7.2 FR35 forward-extension update set): creator accumulated-vote reset (FR37), anti-capture interest growth for all other nodes, mempool removal of included transactions (Epic 7 FR32 step), `snake_chain` tail-advance accounting for any replayed essential state, and the FR36 creator credit (`mined_amount` + transaction fees + `replay_block_reward` when replay-bearing); the size-bound guarantee holds — replay obligations always fit, only additional optional content is size-gated, and the block is never discarded for failing to fit additional content.

**Given** the no-progress condition
**When** the mempool is empty, no replay obligation is pending, and no external replenishment yields admissible content
**Then** triggers (a) / (b) are simply unsatisfied and no block is created; the chain stalls until ordinary activity resumes (the module never synthesizes transactions or empty blocks), and this absence of progress is **not** an error, **not** long-disconnect (FR60), and **not** subject to recovery — FR46 tick processing continues normally throughout the stall.

**Given** an inbound Ready transaction block containing at least one ordinary transaction (the FR9 pacing scope; replay-only and pure carry-forward blocks are exempt)
**When** its payload is below the block-fill threshold (ID 20) **and** the parent-to-current arrival-time difference is below the inter-block interval (ID 1)
**Then** the FR10 outcome is `Deferred { remaining_wait_time_ms }`; the block is neither promoted nor deleted, stays at its status below Tier 3, and is re-evaluated when the caller's FR46 timer fires (FR9 pacing rule). The arrival timestamps come from Story 4.4's `chain_heads` field. This is the inbound mirror of this story's creator-side trigger, so both read the same parameters. *(Added 2026-10-12, Project Lead decision: this story owns the FR9 Tier 3 pacing rule.)* **Moved to Story 8.4 by the 8.3 create-story (DEC-443); the arrival source is the parent's local acceptance as active head, `t_accept` (DEC-444), not the `chain_heads` field.**

*(Story 6.2 create-story, 2026-10-20, DEC-156)* Header construction uses the new snapshots, superseding the header-construction AC above:
- `consumed_votes` is the local node's accumulated vote after this block's interest and **before** its credits;
- a fallback creator's `consumed_votes_from_first_voted_node` is the originally-top node's value at the same point.

*(Story 6.6 create-story, 2026-11-16; DEC-239, DEC-243.)* When the local node creates a deviation block it calls 6.6's `open_approval`. 6.6's `build_evidence_block` builds the approval evidence block (reachable from `on_tick`, never from `receive_block`); it is emitted and accepted through the shared path like any created block, and its admission releases the accumulator.

*(Story 6.7 create-story, 2026-11-19; D1, D3; DEC-258, DEC-260.)* The approval evidence block must land by `p + H`: 6.7's `build_evidence_block` refuses a tip with `tip_seq + 1 > p + H`, and a tip with a type-4 block on `d ..= tip`. The proposer's own evidence, admitted as a side block while a heavier approval-less sibling is its head, releases the accumulator, so no second approval evidence block is built above a closed run.

*(Story 6.7 create-story, 2026-11-18; D8, Project Lead.)* **Clean slots (creator side, owned here):** a block at `s ≡ H − 1 (mod H)` must be clean (approval evidence, or a transaction block with no registration and no UTXO output; 6.7 enforces it at intake, with configuration check 21: `H ≥ 3`, `W mod H == 0`). At a slot, FR45's triggers count only clean transactions; with none, the creator waits exactly as with an empty mempool (no empty block for the slot). A slot never has a due replay (its drop is itself a slot block). Recorded consequence, accepted by the Project Lead: a workload of only UTXO-creating transactions pauses at each slot until a clean transaction (e.g. a node transfer) arrives. Story 8.5 settles how the grace schedule treats a slot that waits for clean content, consistently with "as if the mempool were empty".

*(Story 6.12 create-story, 2026-11-20; DEC-275.)* FR70 prevention is owned here. Decide between an explicit check ("the tree holds a child of this parent that I created": a RAM scan for `parent_ref`, then a header read per child) and an invariant of the creator path, and build it once for every block kind. The analysis: block kinds never compete for one head extension (fixed rules from earlier blocks decide it); the node's own block is written before it is broadcast (DEC-019) and accepted on the ordinary path, so its head moves onto it; while that child is held its parent cannot become the head again. `build_evidence_block` already cannot sign a twin (`holds_own_evidence`, DEC-258 / DEC-260). The remaining paths to a self-twin are AR-002 residuals (DEC-274).

*(Story 6.13 create-story, 2026-11-21; DEC-276..278, DEC-281.)* Owned here: intake twin detection (the FR70 twin predicate of 6.12 against the stored children of `P`, or the admission of a fact block proving the other twin; it supersedes DEC-274's "6.13"), and the fact-block builder: the creator entitled at the head of a branch carrying a twin makes a type-5 block after any due replay and before ordinary content — the other twin's header and payload hash, `c`'s snapshot, the round index `k` (DEC-283), and at `f ≤ s + H − 1` the round's ranked subgroup of `(c, s, P, k)` (round-opening), above it `m = 0` (penalty-only). 6.13 builds the chain-types writer `BlockBuilder::twin_fact_payload_mut` and every validation (notation and name reconciled 2026-12-01); a fact block is clean at slots and never made inside another open run.

> **Note 2026-11-29 (Story 7.4 follow-up):** if FR45 assembly dry-runs mempool candidates with `idx = NONE_REF`, the verified-entry skip's `idx != NONE_REF` guard (`api/step.rs` `signatures_known_valid`) forces their signatures to be verified again; settle the guard's form with 7.5's decision (deferred-work, code review of 7.4). **Resolved 2026-11-29 by Story 7.5 D4 (DEC-374): the `idx != NONE_REF` guard is dropped — intake never finds its own bytes (Duplicate-in-mempool answers first), FR15 and FR45 find theirs.**

**Reconciliation notes (2026-12-01; DEC-405, DEC-406, DEC-410, DEC-411):**
- **Selection = FR13's model (E8-3).** The ordering is built (`Mempool::top_n_for_exchange`, `priority_precedes`; it skips Deferred entries) and is reused, not rebuilt. Added AC: the greedy fill with conditions (1)–(6) of E8-3 — inclusion bounds (DEC-174 anchors and DEC-196 UTXO references), content class with the DEC-358 per-key dedupe, the clean slot (DEC-265), the whole serialized block within `enforceable_block_size_limit()`, the block's UTXO outputs within `enforceable_max_utxo_outputs()` (ID 4, DEC-380), and a cumulative dry-run through the shared step on the post-state of the content already chosen (verified bit, DEC-374); skip-and-continue; a candidate refused by the dry-run is marked Deferred (DEC-382). Tests pin FR13 ≡ FR45: a block this story creates never makes FR13 re-disseminate a held candidate (full block, cap-bound block, slot block, equal fee-per-byte). FR13 (`api/redissemination.rs` `Bound::qualifies`) gains the clean-slot condition.
- **Added test:** DEC-360's per-transaction output cap at intake (a transaction whose own UTXO outputs exceed `enforceable_max_utxo_outputs()` is Rejected); the rule is built (`api/transaction_intake.rs`) but no intake test pins it.
- **Creation root (E8-4).** Every created block surfaces through `on_tick` as one `TickOutcome` variant; a receive-side event that satisfies trigger (a) returns `NextCall::At(now)`. The payload form (owned `Block` or a stored-block reference read through an accessor) is decided at create-story with a node footprint measurement. The creation root calls `reevaluate_if_due()` (DEC-371), like `receive_block`.
- **Replay slot.** `tail_obligation` returns `None` for a UTXO-class drop whose fee read the chain-info source declined (`api/window.rs`, DEC-330 / DEC-340): for the creator, `None` does not prove "nothing to carry forward". The creator side extends the head, where the chain-info source serves (DEC-305), so the case should not arise; the story confirms that and pins it with a test (deferred-work, 7.2). Carry-forward construction stays with 9.5; this story reserves its fixed space and outputs.
- **FR9 pacing (E8-8).** The rule (IDs 1 and 20) is this story's; its release deadline is 8.4's. The parent's arrival is read at the child's intake when the parent is a head; the fork case is ruled at create-story. The PRD clauses the AC omitted: the local mempool is not consulted, and a released block becomes Active and is relayed.
- **Configuration (E8-9).** This story moves the ID 1 and ID 2 code defaults to 900 000 / 240 000 (`moonblokz-configuration` registry and the default test; the cycle tests that depend on them follow).
- **Twin detection.** Deferred-work's three open points on intake twin detection (6.12 create-story) are settled at create-story. The fact block carries the round index `k` (DEC-283).
- **Header.** A fallback creator's header (`first_voted_node` = the top at `p − 1`, its post-interest, pre-credit value) uses 6.6's scoped rewind (`vote_projection`, DEC-238); creation, including deviation blocks, runs through the same acceptance path as an inbound block (PRD FR45). Replay content is emitted as soon as the node is eligible, except on a deviation branch, where FR29 paces it (8.4).
- **Deferred-work items owned here:** `BlockBuilder` signing a payload type and content that disagree (1.4 review; check whether it reaches production use), FR70 prevention (DEC-275), the fact-block builder and intake twin detection (DEC-276), the discarded `let _ = classify_tail_drop(...)` in `api/window.rs` (remove it or use it when the creator side reads the tail obligation), and whether DEC-349's window scan already stops a signed balance-input complex transaction from being included twice (check before building the selection).
- **FR53 ceiling (DEC-435, from Story 8.1).** Added AC: while `next_sequence` returns none for the active head (head at `u32::MAX − 1`), no creation trigger is due — trigger (a) does not return `NextCall::At(now)` and nothing is assembled; the header takes its sequence only from `next_sequence` (DEC-433). Tested on Story 8.1's ceiling chain (DEC-436).

**Note from Story 8.2 (DEC-440):** the local node creates only when DEC-440's admission function admits it at rank 0 (`k = 0`) on the active head's projection, in the *Ready* phase, and only while it is registered (an unregistered local node can be admitted at a high rank, but its block is invalid, DEC-439); the creation path never re-implements the rank mapping.

**Note from Story 8.3 create-story (2026-12-05; DEC-443..451; story file `8-3-ordinary-transactional-block-creation.md` wins over the ACs above).**
- **Pacing (DEC-443):** the whole FR9 pacing contract — the `Deferred` verdict, its switch / restore exemption, the release, the relay outcome — is Story 8.4's; the pacing AC above moved there. 8.3 builds the ID 1 / ID 20 readers and `t_accept`.
- **Arrival source (DEC-444):** the active head's local acceptance time `t_accept`, recorded at the roots when the head changes; `ChainHeadEntry::arrival_timestamp` is removed (−320 B).
- **Twins (DEC-445):** intake twin detection and the fact-block builder move to the new Story 8.6, with 8.4's twin run; until then a twin-carrying head gets ordinary content.
- **Admission (DEC-446):** the created block goes through `tier1_admit`'s shared core without FR11, its own signature check, `evaluate_support` and FR13; the creation root requires the registered key to equal the signing key.
- **Outcome (DEC-447):** `TickOutcome::SendCreatedBlock(CreatedBlock { idx, hash })` and the accessor `created_block`; `EmitScratch` is not built ("emit scratch buffer" in the ACs above is superseded).
- **Replay slot (DEC-448):** while an obligation is due for the next block the creator creates nothing (Epic 9's generators fill it); the carry-forward space, output reservation and FR45's size bound are Story 9.5's.
- **Content class (DEC-449):** dynamic — the first included registration or complex transaction fixes the kind (supersedes the static AC sentence above).
- **Trigger (DEC-450):** a RAM bound at intake, the exact fill at the pull; one `next_call(now)` at every state-changing return carries the creation instant (8.4 turns it into the registry).
- **FR70 prevention (DEC-451):** an explicit check — no creation while the active head holds a stored own child.

### Story 8.4: Internal Multi-Deadline Scheduler & the AR4 NextCall Contract (FR46)

As a blockchain-module developer,
I want the FR46 internal scheduler that tracks the time-driven deadlines and computes the single AR4 `NextCall` against an external wake-me driver,
So that the module owns all time-driven pacing — block creation, grace-period progression, parent recovery, the FR29 replay insertion, mempool replenishment and the FR9 pacing release — without ever consulting a wall clock (FR46; six behaviours, DEC-243 and E8-8, reconciled 2026-12-01).

**Acceptance Criteria:**

**Given** the two-part driver contract
**When** any state-changing module invocation (event intake or tick) completes — read-only queries carry no `NextCall` (AR4; reconciled 2026-12-01)
**Then** the module returns the **earliest** remaining deadline among all internally tracked time-driven behaviors as a delay relative to the caller-supplied monotonic time base (the AR4 `NextCall`: `At(deadline)` / `Idle` "no wakeup needed", where `At(now)` or any past instant = immediate callback); the driver is responsible for calling back no later than that deadline and need not know which behaviors exist.

**Given** the tick callback
**When** the driver wakes the module with the current monotonic time
**Then** the module evaluates every tracked deadline, **fires each behavior whose deadline has been reached or passed (possibly multiple in one tick)**, recomputes its next-wakeup, and returns; tick processing is single-threaded, and the module consults only the supplied monotonic value (never a local wall clock).

**Given** the block-creation-interval deadline
**When** it is scheduled
**Then** it is tracked only while `local-is-current-creator` holds (Story 8.2) and ordinary content is below the FR45 fill threshold; firing produces a time-driven transactional block (FR45 trigger (b)) when ≥ 1 ordinary mempool transaction is includable; it is **not** scheduled when the local node is not the current creator or when no ordinary transaction is includable and no replay obligation is pending (pending tail-drop replay obligations are emitted immediately per FR45 and do not wait on this deadline).

**Given** the grace-period-expiry deadline
**When** it is scheduled and fires
**Then** it marks the end of the current grace-period window for the expected creator and triggers the FR47 iteration that widens the admitted creator prefix by one and re-checks admission, with no accumulated-vote reset (Story 8.5) — this is the deadline slot Story 8.5 consumes.

**Given** the missing-parent re-query behavior
**When** the scheduler tick runs
**Then** it enforces FR46's emission discipline over the Epic 4 `chain_heads` Stored heads: a single module-scope `last_parent_request_emit_timestamp` gates a **global cooldown** (if `last_parent_request_emit_timestamp + parent_recovery_min_emit_interval > now()` → no work this tick); only when cleared does it enumerate Stored heads whose per-head retry window has elapsed (`last_request_timestamp + parent_recovery_per_head_retry_interval ≤ now()`, including the never-requested `last_request_timestamp == 0` case), select the most-overdue (smallest `last_request_timestamp`, ties by smallest `head_sequence` then smallest big-endian `head_block_id` per the FR19 / FR2 / FR21 tie-break), emit **exactly one** parent-recovery request to the radio for that head's missing parent, and update both that head's `last_request_timestamp` and the module-scope `last_parent_request_emit_timestamp` to `now()` — at most one request per tick and no more than one per `parent_recovery_min_emit_interval` across ticks; not scheduled when no Stored heads exist.

**Given** the mempool-replenishment behavior
**When** the module is in the Ready phase and the local mempool is below the FR45 fill threshold
**Then** a periodic outbound request (period: ID 22 `mempool_replenishment_interval_ms`; reconciled 2026-12-01; twice ID 22 since DEC-617, Story 10.4) for additional mempool items is emitted carrying the **hash CRC32 values of the local node's currently held top mempool transactions** in the FR45 selection ordering (the Epic 7 FR30 `hash_crc32` index values: IEEE CRC32 over canonical transaction hashes); it runs continuously on every Ready-phase node below threshold (not gated on being the current creator, so any node is pre-stocked if the creator role shifts to it), is **not** scheduled in the Collecting or Processing phase or while the mempool is at or above threshold, and resumes when the mempool drops below threshold again (the responding side, FR43, is Epic 10).

**Given** the embassy-free / AR16 seam
**When** ticks are driven on the std host
**Then** the harness supplies a controlled monotonic clock and the module's deadline computation and behavior firing are reproducible for a fixed event-and-tick sequence (FR63); embassy's timer lives only in the node runtime (`moonblokz-node-runtime`, already built by 12.1), which translates `NextCall` into an embassy `Timer::at` and calls the tick callback — the chain crate has **no** embassy dependency.

*(Story 6.6 create-story, 2026-11-16; DEC-240, DEC-243.)* FR46 gains a fifth tracked deadline, owned here: the FR29 deviation replay insertion, the last emission time on the proposer's deviation branch plus `deviation_replay_insertion_delay_ms` (so "four" above reads five, and pending replays on a deviation branch are paced, not immediate). 6.6 builds `approval_step(tip_seq, obligation, last_emit_ms, now) -> ApprovalStep { Evidence, Replay, WaitUntil(u64), Hold }`; this story keeps `last_emit_ms`, emits, and schedules `WaitUntil`.

*(Story 6.7 create-story, 2026-11-19; D1, D8; DEC-258, DEC-265.)* `approval_step` returns `Hold` for a due replay at `tip_seq + 1 ≥ p + H` whether the support package is complete or not: a run's replays end by `p + H − 1` and its evidence by `p + H`, so DEC-240's lift with a complete package is withdrawn. With the clean slots the hold never binds on a conforming chain: the first clean drop after `d` comes within `H` positions.

*(Story 6.13 create-story, 2026-11-21; DEC-276, DEC-277.)* `approval_step` gains the twin run: a round-opening fact block opens a run like a deviation block, and its creator **holds every replay until its support package is complete**, then emits the due replays (FR29 pacing) and the approval evidence at the first non-obligated position, by `f + H` (notation reconciled 2026-12-01) — so an unapproved side keeps its head at its fact block (DEC-277 (a)). The accumulator opens for the node's own round-opening fact block with the fact block's `members` list as the ranked subgroup; support intake for it is 6.13's.

**Reconciliation notes (2026-12-01; DEC-409, DEC-410):**
- **Built, verification only:** the missing-parent re-query discipline of AC5 (global cooldown on `last_parent_request_emit_timestamp`, per-head retry, never-requested `0`, most-overdue tie-break, one request per tick: `on_tick` in `api/calls.rs`, `ChainHeadsTable::select_parent_recovery`, built by 4.4); `NextCall` / `CallResult` / `on_tick` / `TickOutcome`; the node runtime's `Timer::at` loop; `approval_step` with its four variants (`api/proposer.rs`, test callers only). The work is folding parent recovery into the deadline registry, not rebuilding it.
- **The deadline set (E8-8):** block-creation interval, grace expiry (twin retries included, 8.5), missing parent, FR29 replay insertion (needs a `last_emit_ms` the story keeps), mempool replenishment (ID 22), FR9 pacing release (rule in 8.3). AC1 follows AR4. A `receive_support` that completes the support package returns `NextCall::At(now)` so the approval evidence is built on the next tick.
- **The outcome set (E8-7):** this story owns `TickOutcome`'s variants and the one-per-call precedence (created block, support, parent recovery, replenishment request, pacing release); architecture §3.2 lists them.
- **Not built, owned here:** the twin run in `approval_step` (DEC-277 (a): hold every replay until the package is complete); the proposer accumulator for its own fact block opened with the block's carried `members` (`open_approval` today needs the deviation form; deferred-work, 6.13 review).
- **Replenishment request:** the mempool's `hash_crc32` and `crc32_ieee` are private, and `top_n_for_exchange` yields `(tx, fee)` without the CRC; the story adds the narrowest accessor or recomputes it. Fix the `outcomes.rs` doc that labels the request FR43 (the request is FR46; FR43 is the responding side, Epic 10).
- **Deferred-work items owned here:** `StorageSaveFailed` → `Rejected(Unstorable)` as a retry signal (4.3); the never-requested `0` timestamp when `parent_recovery_min_emit_interval_ms == 0` (4.4 review; with E8-9's total consumers); `NextCall::Idle` while not Ready and the "every entry returns the pending deadline" rule (6.5); the 7.2 reward-attribution test for a replay inside an open run, using this story's run fixtures.
- **FR53 ceiling (DEC-435, from Story 8.1).** Added AC: while `next_sequence` returns none for the active head, neither the block-creation-interval deadline nor the grace-expiry deadline is armed, so the computed `NextCall` never asks for creation at the ceiling (no busy loop); the other deadlines (missing parent, replenishment, pacing release) are unaffected. Tested on Story 8.1's ceiling chain (DEC-436).

**Note from Story 8.3 create-story (2026-12-05; DEC-443, DEC-444, DEC-445, DEC-450).** Added AC (moved from 8.3, DEC-443): **Given** an inbound Ready transaction block containing at least one ordinary transaction whose parent is the active head, **When** its actually-included payload is below the block-fill threshold (ID 20) and its arrival is less than ID 1 after the parent's local acceptance as head (`t_accept`, DEC-444), **Then** the FR10 outcome is `Deferred { remaining_wait_time_ms }`, the block stays stored below Tier 3 (neither promoted nor deleted), the local mempool is not consulted, the switch replay and `restore_original` never pace, and at the release deadline the module re-evaluates it in the tick, makes it Active and relays it through the tick outcome. 8.3 leaves one `next_call(now)` function at every state-changing return (parent recovery and the creation hint / instant, DEC-450); this story turns it into the deadline registry. The twin run in `approval_step` and the accumulator for the node's own fact block move to Story 8.6 (DEC-445); the 6.13 note above and the "Not built, owned here" bullet's twin items are 8.6's.

**Note from Story 8.4 create-story (2026-12-06; DEC-454..463; story file `8-4-internal-multi-deadline-scheduler-nextcall-contract.md` wins over the ACs and notes above).** The registry is computed: one `next_call` over event-time state and configuration, no `SchedulerState`, `scheduler.rs` removed (DEC-454). The FR9 verdict runs the whole step first — an invalid block is refused unstored, a valid one is stored with bit 6 and the DEC-420 flag, a local failure under the pacing conditions is `Deferred` too (DEC-455); only `on_tick` releases, the best-ranked held child, relayed only if still the active head (DEC-456), as `TickOutcome::RelayReleasedBlock(StoredBlock)`, with `CreatedBlock` / `created_block` renamed `StoredBlock` / `stored_block` (DEC-457). One outcome per tick: release → created block → support (8.5) → parent recovery → replenishment; "multiple in one tick" holds only for non-emitting deadlines (DEC-458, superseding AC2's wording). 8.4 emits the approval evidence on the tick and `receive_support` returns `NextCall::At(now)` on completion; the FR29 replay-insertion deadline, `last_emit_ms` and the `Replay` arm move to Story 9.2 (DEC-459, superseding the 6.6 note above); the own approval evidence skips the aggregate verification (DEC-460). The replenishment request is payload-less with a `replenishment_snapshot` accessor: below FR45 trigger (a)'s bound, a seeded `[0, ID 22]` jitter after each drop then every ID 22, the includable set capped at `REPLENISHMENT_SNAPSHOT_MAX` (DEC-461). IDs 8, 9, 22 and 27 must be non-zero (DEC-462). `Rejected(Unstorable)` stays, and the radio mapping marks nothing seen (DEC-463). The twin run and the own fact-block accumulator listed above are Story 8.6's (DEC-445).

### Story 8.5: Grace-Period Fallback-Cycle Progression (FR47)

As a blockchain-module developer,
I want the FR47 fallback-cycle progression that fires on grace-period expiry — advancing the Algorithm 5 expansion window and re-evaluating local eligibility — as a first-class path with no accumulated-vote reset,
So that creator timeouts are recovered by deterministically widening the admitted creator set, possibly producing a deviation block, without treating expiry as an error (FR47).

> **Precondition (Epic 7 reconciliation, 2026-11-26; DEC-329):** the FR26 support-relay narrowing has landed — a node holding the deviation as a sibling of its active block at `p` verifies supporters registered at or below `p − 1` before relay. The Epic 8 epic-start reconciliation places it (its own story or an AC), before this story enables production support emission.

> **Precondition (Epic 7 reconciliation, 2026-11-25; DEC-212):** Story 7.6 has landed — the real circulating currency replaces `CIRCULATING_CURRENCY_STUB` before this story enables production support emission (`grace_admits`). *Met by Story 7.6 (2026-11-30, DEC-384..388): the stub is removed; every seed reads `circulating_currency_at`.*

**Acceptance Criteria:**

**Given** the grace-period-expiry deadline fires (Story 8.4)
**When** FR47 progression runs
**Then** it executes the FR44 fallback-cycle progression: advance the Algorithm 5 expansion window by exactly one step (admitting one additional next-eligible creator into the admitted set) and re-evaluate whether the local node is now admitted to initiate FR45 creation under the FR37 grace-period vote-state rules.

**Given** the local node becomes admitted by the widened window
**When** eligibility is re-checked
**Then** it initiates FR45 creation (Story 8.3), possibly producing a **deviation block** (header `first_voted_node` / `consumed_votes_from_first_voted_node` set per the grace-period deviation accounting); the deviation block's endorsement / support / approval workflow is owned by Epic 6 (FR12 / FR26 / FR27 / FR29) — Story 8.5 produces the deviation block as an admitted fallback creator, and under the FR27 approval-workflow exception the proposer is the **sole authorized creator** of every intervening `snake_chain` replay block between the deviation block and its approval evidence block (each earning one `replay_block_reward` per FR36 (c)).

**Given** the no-reset rule
**When** grace-period expiry fires
**Then** FR47 applies **no accumulated-vote reset** of any kind — it only widens the eligible-creator set; the originally-top node's accumulated-vote reset is the FR37 grace-period penalty applied only when the corresponding deviation block is accepted onto the active chain (the Epic 6 forward-extension update), not on expiry.

**Given** the creator-order projection
**When** the expansion window advances
**Then** the projection itself does not shift: the originally-top node remains the top entry with its full accumulated vote and may still produce its own block at any time during the expansion window (the Story 8.2 branch-value preference applies).

**Given** first-class-path discipline (FR25)
**When** a fallback activation occurs
**Then** it is observable through the same event and state surfaces as ordinary creator activation; grace-period expiry is **not** treated as an error condition, and fallback creation is not a special-cased side path.

**Given** replay under AR16
**When** a fixed grace-period-expiry sequence is replayed against identical creator-order and vote state
**Then** the expansion-window progression, the admission outcomes, and any resulting deviation-block creation are reproducible (FR63).

**Given** position `p` and the local acceptance time of block `p − 1`
**When** grace expiries are scheduled
**Then** the first fires `grace_period_window_ms` (default 240 000 ms) after the expected creation time `t_exp` defined below and each further one `grace_period_step_ms` (ID 31, default 900 000 ms) after the previous (DEC-203), the `k`-th admitting rank `k` (ranks from 0, top = rank 0 — the PRD legend's notation; the same node as the earlier "rank `k + 1`" counted from 1; DEC-408), without bound and also while deviations at `p` await approval; admission gates only local creation and support, never the validity of a received block (I-10; DEC-183, closes OG-015 / OG-019). *(Added 2026-10-28, Project Lead decision.)*

**Given** the local mempool after accepting block `p − 1`
**When** the grace origin for `p` is computed
**Then** it is `t_exp = min(t_fill, max(t_accept + inter_block_interval_ms, t_first))` — `t_first` the first moment an includable transaction is held, `t_fill` the first moment the FR45 fill threshold is reached — and no expiry is scheduled while nothing is includable; the `inter_block_interval_ms` registry default is 900 000 (15 min) and the `moonblokz-configuration` default test follows (DEC-186). *(Added 2026-10-28, Project Lead decision.)*

**Given** the DEC-203 grace schedule
**When** `moonblokz-configuration` is built
**Then** ID 31 `grace_period_step_ms` (u32, literal or bytecode, default 900 000; registered by Story 6.15) gains its accessor and a default-test line (reconciled 2026-12-01), and the scheduler fires the `k`-th expiry at `t_exp + grace_period_window_ms + (k − 1) · grace_period_step_ms`; each expiry hands the newly admitted rank to the Story 6.4 re-evaluation of held candidates. *(Added 2026-10-29, Project Lead decision.)*

**Given** the local node is admitted for `p` while its active head is another proposer's approval-less deviation at `p` (only that proposer's replay blocks above `p − 1`)
**When** it creates
**Then** it creates its deviation block on block `p − 1` as a sibling, not on its head (FR45, DEC-200). *(Added 2026-10-29, Project Lead decision.)*

*(Story 6.4 create-story, 2026-11-11; DEC-212, DEC-214.)* Story 6.4 leaves the grace check as a private seam, `grace_admits(creator) -> bool`, returning `false`, so production emits no support until this story: implement it with the Algorithm-5 expansion window over the creator order at `p − 1`. The DEC-203 re-evaluation at an expiry calls 6.4's `evaluate_support` for the held deviating candidates of the admitted rank (this story chooses them), and needs a `TickOutcome` support variant, which architecture §3.2 does not have yet. Story 7.6 (the real currency) must land first (DEC-212). Flags from the 6.4 create-story: architecture §6.7 computes grace deadlines from the previous block's arrival timestamp, whereas DEC-186 makes the origin `t_exp` local and mempool-based; Algorithm 5 step 1 ("only the highest-voted node's block is accepted") reads as a validity rule, whereas DEC-183 and I-10 make admission local. *(Reconciled 2026-12-01: both flags go to the KB as E8-5 and E8-6; the `TickOutcome` support variant is placed by E8-7.)*

*(Story 6.6 create-story, 2026-11-16; DEC-238.)* The sibling deviation's header (`cv`, `cvf` at `p − 1`) reads the creator order and votes at `p − 1` through 6.6's scoped rewind helper. A sibling proposer opens its accumulator like any proposer (8.3).

*(Story 6.7 create-story, 2026-11-18; D8, Project Lead.)* Owned here: how the grace schedule treats a clean slot (`s ≡ H − 1 (mod H)`) for which the expected creator waits because it holds no clean transaction (Story 8.3's note), exactly as FR47 treats an empty mempool (the Project Lead's rule: the creator waits as if it held no transactions); settle at create-story 8.5 whether that admits fallback creators.

*(Story 6.13 create-story, 2026-11-21; DEC-276, DEC-282.)* Twin retries are owned here: without an approval for a round-opening fact block `f`, grace expiries anchored at `f`'s local acceptance admit further ranks; the admitted rank makes a sibling fact block `f_k` at `f`'s position as an ordinary deviation (`first_voted_node` = `f`'s creator, FR47 reset; its approval's late-node list holds the ranks above `k`, that node first — DEC-344 amends DEC-282's "except that node"), with a new round whose subgroup comes from `(c, s, P, k)`. 6.13 validates such blocks; this story schedules and builds them. *(Notation and DEC-344 reconciled 2026-12-01.)*

**Reconciliation notes (2026-12-01; DEC-411, DEC-412, DEC-413, O-050):**
- **DEC-329 (E8-10), added AC, built before `grace_admits` opens:** a node holding the deviation as a sibling of its active block at `p` relays a support only after verifying the supporter is registered at or below `p − 1` (`support_is_acceptable`'s off-chain branch and `support_signature_holds`, `api/support.rs`). Today such a support is checked only by the off-chain stop and, when the key is not branch-independent at the tail, relayed unverified (DEC-157).
- **`grace_admits` (`api/proposer.rs`, not `api/support.rs`)** becomes the expansion-window check over the creator order at `p − 1`; its two callers are `evaluate_support` and `evaluate_twin_support` (`api/fact.rs`). The grace path calls `reevaluate_if_due()` at its root (DEC-371).
- **Configuration (E8-9):** ID 31's accessor; IDs 1, 2, 31 accept 0 and the consumers are total — saturating `u64` deadlines, `k` capped at the creator-order length, no division by the step, no loop that a zero step would never end.
- **Grace-cycle end (E8-13):** the story rules what ends or restarts the schedule for `p`, with the recommended direction: it lives while the active head is `p − 1` or an approval-less deviation run at `p` (DEC-200); any other active-head change starts a new origin.
- **Costs:** the support evaluation at an expiry and the approval-evidence check are measured by 12.3 (E8-12) before this story starts; the story records the figures it relies on.
- **Live chain:** the first evidence production on a live chain (deferred-work, 7.7: no real chain switch has carried an approval evidence block and its exit yet) is tested here end to end.
- **Deferred-work items owned here:** `post_deviation_header`'s post-state binding in the DEC-200 sibling case (7.2: the sibling's `mined_amount` reads the active head's post-state, not `p − 1`'s); the support-evaluation cost (6.4); twin retries (DEC-282); the `grace_admits` "no read" guarantee, today tested on the evaluation only (6.4), pinned on the real check that replaces the seam.

**Note from Story 8.2 (DEC-440):** `grace_admits` is DEC-440's admission function at the current grace step `k`, on the vote projection at `p − 1` (the active head when it is `p − 1`, otherwise `vote_projection`'s step closure); the local node's own fallback creation uses the same function and creates only while registered (DEC-439).

**Note from Story 8.6 (create-story 2026-12-12..13; DEC-484):** the creation gate refuses every ordinary and fact creation while a run is open at the active head, so `u`'s own block at `p` during another proposer's run is never built at the head: it is a sibling on `p − 1`, built by this story (DEC-200). *(Superseded for `u` by DEC-496, Story 8.5 D9: the top creates nothing at `p` once it holds another proposer's approval-less run there; the sibling on `p − 1` is the admitted fallbacks' path, DEC-493.)* The twin retries (DEC-282) also reuse 8.6's self-support for an opener in its own subgroup (DEC-479); and by DEC-484 a run position without a due obligation takes only the approval evidence.


*(Story 8.5 create-story, 2026-12-13; DEC-488..496, all ratified.)*
- D1 → DEC-488: the grace origin is one event-time instant and a flag (9 B), recorded at the end of each state-changing call and not withdrawn while the schedule lives; a node that never held an includable transaction for `p` supports no deviation there.
- D2 → DEC-489 (closes O-050): a position's schedule lives while the active block just below it stays the same; a deviation at `p`, a sibling switch and the run's replays keep it.
- D3 → DEC-490: a twin retry of rank `k` comes `k · grace_period_step_ms` after round 0 starts, without a mempool condition.
- D4 → DEC-491: a 4 B rank marker consumes each expiry; at most one support per tick (`TickOutcome::SendSupport`), never a second signature for a supported candidate.
- D5 → DEC-492: at a clean slot only clean transactions start the schedule.
- D6 → DEC-493: DEC-200's sibling re-proposes the active deviation under its own creator fields (`creator`, `consumed_votes`, signature), FR36 overflow checked before signing.
- D7 → DEC-494: an own sibling deviation or twin retry admitted as a side block is handed out (narrows DEC-446).
- D8 → DEC-495: one story.
- D9 → DEC-496: the top creates nothing at `p` once it holds another proposer's approval-less run there (supersedes the 8.6 note above for `u`).

### Story 8.6: Twin Fact-Block Creation and the Twin Run (FR70, FR71)

*(Added by the Story 8.3 create-story, 2026-12-05; DEC-445. Runs after 8.4 and before 8.5.)*

As a blockchain-module developer,
I want the producer side of twin resolution — intake twin detection, the fact-block builder in both forms, and the twin run with the accumulator for the node's own fact block,
So that a twin conflict is detected, proven on chain and approved end to end on the creation root Story 8.3 built (FR70, FR71; DEC-276, DEC-277).

**Acceptance Criteria:**

**Given** the creation root (Story 8.3) and a Ready node at the head of a branch that carries a twin of a stored block (`(c, s, P)`, the FR70 twin predicate of 6.12 against the stored children of `P`, or an admitted fact block proving the other twin)
**When** an intake call detects the conflict
**Then** it returns `NextCall::At(now)` (a creation pull) and keeps no conflict state (DEC-273): the builder re-finds the twin at build time.

**Given** the local node is the creator entitled at that head (Story 8.2 admission)
**When** it creates
**Then** it builds a type-5 fact block after any due replay and before ordinary content (FR45): the other twin's header and payload hash, `c`'s snapshot, the round index `k` (DEC-283), and at `f ≤ s + H − 1` the round's ranked subgroup of `(c, s, P, k)` (round-opening), above it `m = 0` (penalty-only); it is admitted through Story 8.3's creation admission (DEC-446) and surfaced as `TickOutcome::SendCreatedBlock` (DEC-447); a fact block is clean at slots and never made inside another open run.

**Given** a round-opening fact block the local node created
**When** the run is open
**Then** `approval_step` runs the twin run (DEC-277 (a)): the creator holds every replay until its support package is complete, then emits the due replays (FR29 pacing, Story 8.4) and the approval evidence by `f + H`; the accumulator opens with the fact block's carried `members` as the ranked subgroup (deferred-work 729, 737).

**Given** the three open points on intake detection (deferred-work 715)
**When** the story is built
**Then** (1) and (2) close by the build-time scan, (3) is moot (a fact block carries the other twin's proof); the end-to-end test runs detect → fact block → support → approval evidence.

Not here: twin retries under the grace schedule (Story 8.5, DEC-282, built on this story); the FR40 disputed flag (10.1).

*(Story 8.4 create-story, 2026-12-06; DEC-459.)* The approval evidence emission exists: `on_tick` emits the approval evidence (`approval_step` → `Evidence`) as `SendCreatedBlock`, and a `receive_support` that completes the package returns `NextCall::At(now)`; the twin run reuses both. The FR29 replay-insertion deadline is Story 9.2's, so a run whose next extension owes an obligation holds until Epic 9.

*(Story 8.6 create-story, 2026-12-12..13; DEC-477..484, all ratified.)*
- D1 → DEC-477: a due fact block is made at once — the creation term is `At(now)` while the gate holds and a conflict is due, whatever the mempool holds.
- D2 → DEC-478: detection is a computed creation term (a build-time scan within the FR58 bound, `f ≤ s + H`), no intake hook, no conflict state; the tick verifies an unverified sibling and deletes a forged one.
- D3 → DEC-479: a round opener in its own subgroup supports its own round after the send, stored at its rank, not emitted.
- D4 → DEC-480: I-43's proof-signature check is skipped by any node holding a verified block whose header and payload hash match the proof.
- D5 → DEC-481: with several conflicts due, the round-capable one with the lowest `s` first; the penalty-only one only when no round is due.
- D6 → DEC-482: configuration §6 check 20 also requires `block_size_limit ≥ HEADER_SIZE + twin_fact_size(2 · required_support − 1)`.
- D7 → DEC-483: a fact block may prove a fact block (Tier 1 proof type 1..=5; the scan takes type 5 too).
- D8 → DEC-484: inside a run, a block other than the approval evidence is valid only at a position with a due essential-state obligation (`RunContent`), deviation and twin runs alike.
- Not a decision: the creation gate refuses while a run is open at the active head (FR27, DEC-277 (a), DEC-281).

*(Added by DEC-474, 2026-12-12: three or more twins, from the formal model.)*

**Given** a twin conflict `(c, s, P)` with three or more twins and a candidate whose segment carries an approved fact block for it that proves a twin other than the node's
**When** FR22 compares that candidate
**Then** the FR70 hold is lifted (`approved_against` matches the proof's creator, sequence and parent against the node's twin, not its header and payload hash), so a node on a third twin follows the approved side; with two twins the behaviour is unchanged.

### Story 8.7: Twins Resolved by Branch Value — Remove the Twin Hold and Approval Rounds (FR70, FR71, FR72)

*(Added 2026-12-15 by the Story 8.5 session; DEC-503, Project Lead. Runs after the Story 8.5 PRs merge, before Epic 9: the twin run's replay hold (DEC-277 (a), DEC-484) would otherwise shape Stories 9.2–9.5.)*

As a blockchain-module developer,
I want twins treated as ordinary siblings decided by FR21 branch value, with the conflict kept only as on-chain evidence for the FR72 penalty,
So that a single equivocator can no longer freeze or split the chain for good (O-053, AR-016 (4), DEC-475, DEC-476), and the hold, round, retry and run machinery built for twins goes (DEC-503).

**Acceptance Criteria:**

**Given** a twin conflict `(c, s, P)` (two blocks of one creator, sequence and parent)
**When** FR22 compares the branches
**Then** no FR70 hold applies: the twins are siblings like any other and FR21 branch value decides; the lifecycle model's hold-free variant (`moonblokz-model` #6, `HOLD = false`) is the reference, and the tie and nested-twin cases converge in a std-host test.

**Given** a Ready node at the head of a chain where a twin of a stored block is provable
**When** it creates (any admitted rank)
**Then** it records the conflict as on-chain evidence — the carrier settled at create-story (DEC-503: a penalty-only fact block, no members, no round) — and the FR72 penalty applies once, invertibly under the FR23 undo; no round opens, no run holds replays, no grace twin schedule runs.

**Given** an honest node
**When** it creates
**Then** it still never signs two children of one parent (twin prevention unchanged), and FR40 still reports a transaction in a disputed position.

**Given** the removed machinery (FR71 rounds and retries, the twin run, the grace `Twin` state, the fact-block sibling, the type-5 run rules)
**When** the story is done
**Then** its code, tests and configuration terms are gone or reduced to the evidence path, the footprint is re-measured, and the KB (PRD FR22/FR45/FR47/FR70/FR71/FR72, the decision statuses DEC-503 lists, AR-016, AR-020's reversal-depth row, security and operating models, glossary) matches.

Decisions for create-story (DEC-503): the evidence carrier; the fate of DEC-502 (its reason, the round delay, goes); configuration check 20's fact-block term; payee confirmation guidance and what FR40 reports (the reversal depths in DEC-503); the exact superseded-decision list. Not here: a stronger twin penalty (O-052, open, post-MVP).

*(Story 8.7 create-story, 2026-12-15; DEC-504..508, all ratified.)*
- D1 → DEC-504: the carrier is a penalty-only fact block with a fixed payload, `proof_header ‖ proof_payload_hash ‖ snapshot` (158 / 142 / 190 B); `m`, `k` and the members leave the layout (no version bump, DEC-430).
- D2 → DEC-505: any admitted rank makes it — the top in normal form, a lower rank in deviation form as an ordinary deviation — and DEC-200's sibling re-proposes a silent proposer's type-5 deviation like any other. **This corrects the AC above:** "the fact-block sibling" is not removed; only its round-opener exclusion goes.
- D3 → DEC-506: DEC-502's `K = ⌊H/2⌋` stays, its reason restated (the carrier lands within `s + H` after one full run, O-052's check (3)).
- D4 → DEC-507: configuration check 20's fact-block term shrinks to the carrier's size.
- D5 → DEC-508: FR40's disputed flag loses its approval clause; the payee depth table lives in AR-020; no new API (Story 10.1 builds the flag).
- D6: the superseded list is settled in the register's status cells (DEC-503's range corrected: DEC-163, 273, 284, 445, 470, 487, 494, 495 added; DEC-477, 478, 480, 496 stay in force).


## Epic 9: Bounded Retention — Snake_chain Window, Essential-State Replay & Block-Tree Eviction

Keep the node's RAM and durable storage bounded forever by enforcing the `snake_chain` window and reproducing essential state before it falls out of that window. This epic owns the **steady-state retention spine**: the FR48 head-advance / tail-drop mechanism with its preservation-binding invariant, the three essential-state replay generators that plug into the content-assembly slot Epic 8 reserved (FR49 chain-config replay, FR50 balance-seed replay, FR51 zero-input UTXO carry-forward), the FR57 capacity-pressure side-branch eviction policy, and the FR58 verification horizon and its chain-switch depth bound. It is the requirement set that lets the chain run indefinitely on 264 KB of SRAM.

Scope discipline — five layering facts keep this epic consistent with what came before. (1) **Epic 9 fills the replay slot; it does not rebuild the assembly pipeline.** *(reconciled 2026-12-16:)* Epic 8 built the creation path and a gate, not a replay slot: Story 8.3 (FR45) creates **nothing** while an essential-state obligation is due for the next block (DEC-448; `api/creation.rs` `obligation_for_next_block`, `creation_gate_open`), enforces the content class (DEC-449) and the size bound, and builds no carry-forward reservation; Story 8.4 (FR46) built the deadline registry, where a due obligation only switches the creation and evidence terms off — the FR29 replay-insertion term is Story 9.2's (DEC-459). Detection (`snake_chain.rs` `classify_tail_drop`, `api/window.rs` `tail_obligation`) and the kind binding (`tail_drop_binding`) are already enforced at the Ready extension, on the switch replay and in the FR3 pass (9.1, 6.0, 6.3, 6.14). Epic 9 supplies the replay builders (9.2 chain-config, 9.3 balance, 9.5 carry-forward); each lifts DEC-448's gate for its kind and goes ahead of a due twin fact block (FR45). The content class and the size bound are not re-implemented here. (2) **Single-block conservation is why preservation always fits — and why the epic is dormant below `W`.** Under the FR6 / FR9 Tier-1 registration / complex mutual-exclusivity, every dropping tail block triggers replay across **at most one** payload-type category, and that one-category replay **always fits in a single head block** (the FR45 size-bound plus the FR50 per-NodeInfo-entry and FR51 per-output conservation arguments). So a single dropping tail block is always replayable in exactly one head block, useful chain length is bounded at `W` at every instant, and there is no operational regime in which useful length exceeds `W`. During the FR21 bootstrap-anchored growth phase (chain length `< W`) the tail never advances, so no FR49 / FR50 / FR51 obligation ever fires and the FR50 trigger-2 smoothing is explicitly disabled — the whole epic is exercisable in isolation by driving the AR16 std-host harness past the `W` threshold. (3) **FR49 is wholly blockchain-owned** *(reconciled 2026-12-19, DEC-512)*. The chain-config FRs FR7 / FR8 / FR17 / FR56 live in the external `moonblokz-configuration` crate; FR49 does not: the blockchain owns its *detection* (a chain-config block is one tail-advance from dropping), the single-block-ahead *scheduling*, the creation and the content check. The replay block's bytes — the whole chain-config payload, content plus node #0's FR7 signature — are read from the dropping block in storage and copied byte-equal, as the DEC-200 sibling copy does; `ChainConfigTrait` is unchanged (it exposes only `durable_content()`, the content region); the content identity against the lock is already checked in `api/step.rs` `derive_block` (Story 5.9). (4) **FR52 is implemented by writing no code (AR15).** "No explicit UTXO-saturation detection" is a deliberate MVP-skip: no saturation detection, no status reporting, no structured logging, no mempool admission backpressure, no replay-deferral mechanism. Under sustained high UTXO load the chain simply keeps creating ordinary blocks (FR45) against whatever replay obligations are pending; FR51's self-clearing custodian-fee mechanism restores ordinary content capacity over many tail-advance cycles. The `snake_chain` bound (FR48), the ADR-016 available-UTXO bitfield, and the `max_block_utxo_output ≤ AVAILABLE_UTXO_BYTES · 8` per-block cap (names reconciled 2026-11-25) already bound memory growth. Epic 9 therefore ships **no FR52 story** — only the validation note that no saturation-specific outcome, branch, or log path exists, so FR14 admission and FR63 replay are provably unaffected by the saturation condition. (5) **Every Epic 9 decision is deterministic.** The FR50 bonus-pack canonical ordering (ascending `seed_source_sequence`, then ascending `node_id`, with the `block_size_limit` cutoff) yields one canonical entry set that both creator and validator reconstruct; the FR57 eviction order is a total deterministic tie-break (lowest cumulative branch value → lowest tip sequence → lowest tip creator id → lowest tip hash as a big-endian integer); and FR58's per-node `H` is proven **not** to affect eventual active-chain selection — only the local efficiency class of a chain switch. Like Epic 8 and unlike Epic 7's FR13 / FR33, Epic 9 introduces **no** non-deterministic path (AR11 PRNG unused), so the whole epic is FR63 replay-equivalent (NFR25; reconciled 2026-12-16).

*FRs covered: FR48, FR49, FR50, FR51, FR57, FR58 (FR52 deliberately implemented as a no-op per AR15 — see scope fact 4). Relevant ARs: AR8 (module decomposition, reconciled 2026-12-16 under DEC-266 — 15 crate-private modules plus `api`, whose children hold the `Blockchain` logic: `snake_chain.rs` for the pure FR48 parts (`classify_tail_drop`, `tail_drop_binding`, `is_replay_bearing`, FR53's `next_sequence`), `api/window.rs` for the window state, the advance and `tail_obligation` / `tail_judgement`, `node_info.rs` SoA for the FR50 seed-source index (`seed_source_idx`, E9-7), `available_utxo.rs` for the FR51 bitfield, `api/creation.rs` (and `api/proposer.rs` inside a run) for the replay builders — no `emit_scratch.rs` exists (DEC-447) and `creator.rs` holds only the FR44 / FR47 admission —, the per-block step `api/step.rs` `derive_block` and `api/forward.rs` `tier2_check` for the acceptance-time checks (`staged_validation.rs` is stateless Tier 1 and cannot see the dropped block), `chain_heads.rs` / `branch_value.rs` / `blocks.rs` for the FR57 eviction, `reconciliation.rs` `switch_admitted` for the FR58 bound, with the in-place walk in `api/switch.rs` (DEC-171)), AR4 (replay blocks and balance-smoothing emissions surface as `TickOutcome::SendCreatedBlock(StoredBlock { idx, hash })`, read through `stored_block`, as ordinary creation does (DEC-447, DEC-457; reconciled 2026-12-16); eviction and horizon maintenance carry no caller-visible outcome), AR9 (const-generics — `W` = the `snake_chain` window size resolved per FR56 / AR14 and bounded by the compile-time `SNAKE_CHAIN_LENGTH_MAX` capacity (Story 5.11), `MAX_BLOCKS` block-tree capacity, `MAX_NODES`, `AVAILABLE_UTXO_BYTES` (`MAX_BLOCK_SIZE` is a chain-types size-tier feature, DEC-220; reconciled 2026-12-16) (named `UTXO_UNSPENT_BITS` before the 2026-11-25 reconciliation), and the chain-configured verification horizon `H` — `3 ≤ H < W` with the slot spacing `K` dividing `W` (configuration §6 checks 15 and 21; DEC-207, DEC-265, DEC-502; reconciled 2026-12-16), default 50, with `W + 2·H ≤ MAX_BLOCKS` at acceptance (DEC-160)), AR11 (PRNG — unused; Epic 9 is fully deterministic — *the AR11 replay sub-seed is dropped (DEC-201, 2026-10-29)*), AR13 (`CryptoTrait` — every replay / carry-forward head block is signed over the FR70 preimage by chain-types `BlockBuilder::build_signed_into` with the node's `CryptoTrait` handle, DEC-272; reconciled 2026-12-16), AR14 (`ChainConfigTrait` via `moonblokz-configuration` — supplies `W` (`active_chain_length()`), custodian fee, `replay_block_reward`, `max_block_utxo_output` (ID 4), `block_size_limit`, `verification_horizon` (ID 30), `deviation_replay_insertion_delay_ms` (ID 27, read by 9.2's FR29 term); no FR49 payload accessor — the bytes come from the dropping block, DEC-512; reconciled 2026-12-19), AR16 (std-host harness drives the chain past the `W` threshold to exercise tail-advance and replay under a controlled monotonic clock). Relevant NFRs: NFR1 (bounded memory — the defining purpose: `W`-bounded active chain, `H`-bounded horizon, `MAX_BLOCKS`-bounded block-tree, all compile-time fixed), NFR5 (replay / carry-forward blocks are created locally and accepted through the same path as inbound blocks), NFR18 (deterministic eviction and bounded retention — FR57, FR48), NFR25 (FR63 replay determinism of retention, replay generation and eviction; reconciled 2026-12-16).*

#### Epic-start reconciliation (2026-12-16)

Run per DEC-119 and Epic 8 retro action 1 (the carried Epic 6 / 7 "Epic 9 re-reconciliation"), before Story 12.5 (DEC-510) and 9.2's create-story. Every story's ACs were checked against the PRD FRs (FR29, FR45–FR51, FR57, FR58, with FR3 / FR5 / FR34–FR37 where cited), the decision register (through DEC-511 / O-053), the operating model, the formal model and the source on `main`: blockchain `d4c56be`, configuration `a0df7d2`, chain-types `2a12d40`, mempool `6eed51a`, vote `e843d0a`, storage `7270b6b`, node-runtime `80ffc3b`, model `48f1f66`, info `cdcf33d`. Pure stale citations (labels, names, line numbers, ratified rules the ACs had drifted from) are corrected **inline**, marked "reconciled 2026-12-16". Everything else is in a **Reconciliation notes (2026-12-16)** block under each story; where a note and the original AC disagree, **the note wins**. Deferred-work owners are in `deferred-work.md` → *Owner triage — Epic 9 reconciliation pass (2026-12-16)*, which also settles the file-wide "Owner: none" triage DEC-402 deferred here.

**What the source shows.** Much of the validator side is built; the creator side is not:
- **Detection and binding (9.1, 6.0, 6.3, 6.14):** `snake_chain.rs` `classify_tail_drop` / `tail_drop_binding` / `is_replay_bearing`; `api/window.rs` `tail_obligation` / `tail_judgement` (one read of the dropping block, DEC-330, DEC-384); enforced at the Ready extension (`api/forward.rs` `judge_head_extension`), on the switch replay and in the FR3 pass from `a + W` (`api/acquisition.rs` `run_processing_pass`, DEC-204). The creator side is DEC-448's gate only: `api/creation.rs` `obligation_for_next_block` / `creation_gate_open` create **nothing** while an obligation is due. 8.3 reserved no replay slot and 8.4 added no obligation deadline.
- **9.2 (FR49):** built — the kind binding, the content identity against the lock (`api/step.rs` `derive_block`, `ChainConfigMismatch`, Story 5.9), the FR3-pass binding (test `fr3_pass_evaluates_the_binding_inside_the_segment`), FR29's replay-before-evidence order in `api/proposer.rs` `approval_step`, the FR36 (c) reward, the FR9 pacing exemption, DEC-484's `RunContent`. Not built: the replay builder, the gate lift, the FR29 term (`approval_step` takes `last_emit_ms`, its only production caller passes `0`; no field, registry term or tick arm). `ChainConfigTrait` exposes `durable_content()` (the content region only); the whole payload (content ‖ node #0's FR7 signature) is the configuration module's private `retained_payload`.
- **9.3 / 9.4 (FR50):** built — 9.3 ACs 1–2 on `seed_source_idx` (`node_info.rs` `register_node` / `move_seed_source` / `release_seed_source`, `api/switch.rs` `previous_seed_sources`), trigger-1 detection (the `SeedSource` arm), the entry-equals-pre-state check (DEC-025), the `max_node_id` watermark check, the owner range, the DEC-228 node cap, node #0's key at Tier 1 (`tier1_balance_block`), the FR36 (c) reward (DEC-306); the `prng.rs` AC (DEC-377, 7.5). Not built: the generator, the canonical-set check (a balance block with duplicate owners or a non-canonical subset is accepted today wherever its entries equal the pre-state), the window-anchored coverage check, trigger 2.
- **9.5 (FR51):** built — the obligation with DEC-330's fee read, the kind binding, the vote-neutral rule (`moonblokz-vote` `VoteEngine::credited`), DEC-308's empty refusal, DEC-196 (b) (`locate_utxo_source`), DEC-360's intake refusal, the DEC-384 currency delta, FR13's fixed-content `Bound`, the clean-slot argument. Not built: content checks (iii)–(v), the generator, the carry-forward part of the creator's fill.
- **9.6 (FR57):** only FR19's `chain_heads.rs` `evict_one` (whole-branch walk stopping at shared and flagged blocks). A full `BlockTable` refuses the block as `Unstorable` (`api/admission.rs` `admit_resolved`); no value order, no DEC-274 exemption; `select_eviction_victim` is lowest `head_sequence` in every phase, so DEC-188 is unbuilt (the risk register's AR-009 says otherwise).
- **9.7 (FR58):** the switch bound is built (`reconciliation.rs` `switch_admitted`, `api/switch.rs` `in_place_switch_allowed`, intake `BelowBound`), and the reclamation in 6.14 (DEC-208). Not built: DEC-193 (`compare_and_switch` retries only after `RestoreFailed`; `connect_side_branches` hands over its best head only), the head marks (no mark write in `moonblokz-storage`), the conformance harness.
- **Formal model:** `lifecycle.qnt` is hold-free (#6), but `blocktree.qnt` — the model 9.8 extends and 9.7's conformance tests replay — still runs the FR70 hold and the FR71 round in every instance except the calibration `blocktreeMarkedNoHold`; its `safety` contains `twinHold` and `finalNeverDisputed` keeps the approval clause DEC-508 removed. It has no slot capacity (`MAX_BLOCKS` counts blocks ever created) and no local node. The 9.7 restart cases are done (model #4).

**Decisions — ratified by the Project Lead item by item, 2026-12-16 … 2026-12-19** (register: DEC-512..DEC-530, O-054, O-055; E9-19 and E9-20 change no behaviour and have no row). Each recommendation was checked against system-constraints §0.1 (DEC-139): the ratified principles it touches are named, built incremental mechanisms are kept, event-time information is preferred over new state, and every "unreachable" claim lists what it enumerated (DEC-511). Rows marked **model first** fall under DEC-509: the direction is recorded now and ratified at the owner's create-story after the named model increment.

| ID | Decision | Owner / when | Ruling | Rejected |
|---|---|---|---|---|
| E9-1 | Where the chain-config replay's bytes come from. The replay must carry the whole payload (content ‖ node #0's FR7 signature, which Tier 1 verifies); `ChainConfigTrait::durable_content()` returns the content only; the epics expected "a content-reproduction call", and the architecture coverage matrix still counts FR49 as delegated to the configuration crate | 9.2 (configuration + blockchain); KB now | **DEC-512 — (b), chosen by the Project Lead.** The builder reads the dropping chain-config block from storage (`view_retained`) and copies its whole payload byte-equal with `BlockBuilder::set_chain_config_payload`, the `build_sibling_into` pattern; no `ChainConfigTrait` change; FR49 is wholly blockchain-owned; a read failure follows DEC-320 (DEC-525); 9.2's footprint run measures the stack peak. The node depends on storage reads for the carry-forward and the sibling copy anyway, so a configuration accessor buys no real independence. | (a) A `durable_payload` trait method: a new method for no real independence (the first draft's "~2 KB on the deepest root" argument was wrong — the sibling path already holds a block buffer, and 9.5 will). (c) Replace `durable_content` by the payload: every content consumer would slice; churn, no saving. (d) A "reproduce content" call: nothing needs computing (FR7 makes the content invariant) |
| E9-2 | DEC-200's sibling of a run that carries replays above `d1` (deferred-work 1066). `api/sibling.rs` `sibling_due` builds only while the head **is** `d1`; once 9.2 puts replays in runs, a proposer that falls silent after one replay freezes its branch (gate shut inside the run, DEC-496, no sibling) — the freeze DEC-505 removed for fact blocks. `lifecycle.qnt`'s sibling rule is already the general one | 9.2 create-story — **model first** | **O-055 — direction recorded (model first).** Widen the precondition to "the head lies in the run open at `p`, `d1` its opener"; vote projection from the head down to `p − 1`. Argued, to verify at create-story: `d1`'s creator's replays do not change the sibling creator's FR36 pre-credit balance (a chain-config replay credits only its creator, a balance replay restates `s − 1`, a carry-forward touches no account), so no balance rewind. Model: add a flag for the as-built rule to `lifecycle.qnt` and compare `noFreeze` / `unapprovedBounded` on the replay instances both ways before ratification. | Keep "9.2–9.5" / defer: 9.2's own replays make the freeze reachable (a drop owing a replay falls in a run at about `H/W` per run; "rare" without a bound is no argument, DEC-139 rule 2). Keep runs replay-free: contradicts FR27 / FR29 |
| E9-3 | State-dependent replay classification and content on a non-active branch (deferred-work 634, 646, 650; the 9.2 top note). `api/proposer.rs` `evidence_run_tip` and `api/support.rs` `extension_preserves` classify with `tail_obligation` on the active branch's projections. Exact for ChainConfig (the cached payload flag); for SeedSource / Utxo live state differs from the off-chain branch's only after a balance replay (9.3) or a carry-forward (9.5) on the active side; a balance replay's entries and a carry-forward's bits are branch state | 9.3 (SeedSource), 9.5 (Utxo), each at its create-story — **model first** (FR12 / FR27) | **DEC-513.** 9.2 builds nothing for it beyond one test pinning ChainConfig exactness (a sibling owing a chain-config replay the active side already carried). 9.3 and 9.5 each decide the off-chain classification and content for their kind; until then neither builds a balance or carry-forward replay off the active branch. DEC-511 enumeration for "exact for ChainConfig": pending side heads and Stored-unjudged blocks do not change the payload flag; re-entry to Collecting reclassifies from scratch. **Project Lead constraint:** seed-source handling cannot work from the active branch alone — 9.3 builds a differential check of the off-chain branch against the active branch, or another exact mechanism; the "no off-chain balance replay" clause is interim only. | Build the exact tip-state classification in 9.2 (a `node_info` / bitfield rewind): no consumer before 9.3 / 9.5 (§0), and DEC-386 rejected undoing balances in place. Build from the active branch's state: wrong entries, refused at the run's own Tier 3 |
| E9-4 | Deferred-work 671 — a live consensus divergence: the approval-evidence builder reads `last_node` (`max_known_node_id`) at the active head (`api/proposer.rs`), the validator at the evidence's tip (`api/evidence.rs`). In the DEC-200 sibling case a registration inside `d` changes `k` for zero-vote ties, so an honest evidence block can be refused as exact evidence. Its written owner (7.2) is done | 9.2 (first story to change run content again); re-run the lifecycle instances (DEC-509) | **DEC-514.** Both read the watermark at `p − 1` through the existing `api/support.rs` `watermark_below(p)`; a test with a registration inside `d` on the sibling path. DEC-392: a live-chain residual is closed in its owning area before a live chain. Check `rank_members` (the support-subgroup side, also read at the active head) the same way. | Leave it (an honest block refused). A chore before 9.2: one more key for a change 9.2's run fixtures exercise anyway |
| E9-5 | A due replay with an empty mempool never arms the grace schedule (DEC-488 / DEC-492 arm on an includable transaction), so a silent top gets no fallback until a transaction arrives; with DEC-448's gate lifted, FR45's "as soon as eligible" applies to the top only | 9.2 create-story — **model first** (FR47) → O-054 | **O-054 — direction (a) chosen by the Project Lead (model first); extended by DEC-519 / DEC-521 to a trigger-2 balance block and a carry-forward's creation instant.** Record the question, with the direction: a due replay arms the schedule as an includable transaction does (it is creatable at once). Liveness note: nothing is lost meanwhile — the tail advances only with a head extension. | Deciding now: depends on 9.2's creation instant and the lifecycle model run |
| E9-6 | Side-block Tier 2 for FR49 (DEC-147 placed "the structural `snake_chain` checks (9.2 / 9.3 / 9.5)" in `tier2_check`; operating model I-31 / I-32 claim Tier 2). Today a side block's binding is judged only on the switch replay | 9.2 (ChainConfig); 9.3 / 9.5 (KB tier cells) | **DEC-515.** 9.2 adds the RAM-only ChainConfig kind check to `api/forward.rs` `tier2_check` (`api/mod.rs` `ancestor_at(parent, s − W)` plus `tail_drop_binding` on `BlockEntry.flags`). The dropped block `s − W` of a side block is always on the shared ancestry — a branch diverging further below would have been reclaimed by the switch bound (the Project Lead's correction) — so it lies in the window or the horizon, retained, its payload flag in RAM. SeedSource / Utxo need the branch's projections and stay Tier 3 / switch replay; DEC-147 is narrowed to the ChainConfig kind; I-31 / I-32 / I-34 and the Stored→Connected row are corrected. Reason: DEC-147's ratified plan at negligible cost. | All kinds at Tier 2: needs the branch projection (Tier 3). None: DEC-147's plan, and a side block that can never become valid stays stored until a switch tries it |
| E9-7 | `seed_source_sequence` conversion (9.3 ACs 1–2; DEC-169 "sequence form 9.3", PRD FR50 / FR35, operating model). PRD FR34 permits the block index; every consumer gets the sequence in O(1) (`BlockEntry::sequence`) | 9.3; KB now | **DEC-516.** No conversion: keep `seed_source_idx`; amend DEC-169, the PRD FR50 / FR35 parentheticals, the operating-model row and the `node_info.rs` comments ("Story 9.3 replaces the slot index … retiring this sentinel", "whether Story 9.3 converts it"). New rule: every path that frees the slot of a block on the active chain or the horizon calls `release_seed_source` — today the horizon release; 9.9's DEC-320 release too, with a test releasing an active-chain seed-source slot. History: the conversion's only material motive was the 9.1 review's slot-reuse hazard (the `SEED_SOURCE_RELEASED` sentinel seen as a stopgap); FR34's fields are logical (Project Lead, 2026-10-12). Revisit the sequence form if a third slot-freeing path appears. ACs 1–2 become verification-only. | Convert (~8 production + ~30 test sites, and every access to the source block an `ancestor_at` walk): it would retire the slot-reuse hazard class, but one mandatory call and a test cost less while there are two slot-freeing paths |
| E9-8 | The canonical balance block. PRD FR50 makes "reordering" invalid but leaves the mandatory entries' order open; nothing checks the set today. Every mandatory node's seed is `S_tail` and FR50 coverage puts every other seed at `≥ S_tail`, so in every coverage-valid state the canonical block is the first `min(N_active, K_max)` registered nodes in `(seed sequence, node_id)` order — triggers 1 and 2 are one function | 9.3 (shared with 9.4); KB now (PRD FR50) | **DEC-517.** Form: entries strictly ascending by `(seed sequence, node_id)`, the whole block that prefix. Check, stateless, O(`MAX_NODES` + k): count `== min(watermark + 1, K_max)`; strictly ascending keys; the number of registered nodes whose key is at or below the last entry's equals the count. Runs on every complete projection and in a window-anchored pass from `a + W` (DEC-204's zone), only under a locked `block_size_limit`. Creator: repeated minimum selection straight into the block buffer. | Mandatory entries in free order: two honest creators disagree (FR63, "reordering"). A sort buffer: `MAX_NODES` × 8 B of stack for nothing. Checking only the mandatory set: the PRD makes the bonus pack mandatory |
| E9-9 | FR50 coverage in the window-anchored FR3 pass. FR3 assumes coverage from `a + W`, but no rule detects a node whose last seed lies below `a`; the hole behind deferred-work 415, 546 (whose "exact while DEC-178 is unbuilt" premise is gone), 948, 958, 971 and D38 | 9.3 | **DEC-518.** At the step of `s = a + W`, every id `0..=max_known_node_id` must be seeded, else the candidate is invalid (FR5's fallback: the offender lies in `[a, a + W − 1]` and cannot be identified, so the candidate's head is deleted). A segment without a balance block in `[a, a + W − 1]` fails through node #0 (closes D38). With E9-8's exact trigger 1, every node is vote-seeded by the top of a `W + H` segment, which closes 546 (DEC-511 enumeration written in the story). O(`MAX_NODES`) once per pass. | End-of-pass only: unseeded nodes' transactions above `a + W` stay auto-accepted and FR5's earliest-violation order is lost. Blame block `a + W − 1`: not the offender. Unseeded nodes as minimal keys in E9-8's check: blames the first balance block at or above `a + W` |
| E9-10 | When a balance block may appear. PRD FR50 / Algorithm 15 let a creator emit one only on trigger 1 or 2 (trigger 2 "shall"); 9.4 calls trigger 2 "optional"; the PRD is silent on validity. DEC-306 pays `replay_block_reward` for every type-2 block, so a gratuitous canonical balance block farms the reward and displaces transactions | 9.3 (validity), 9.4 (trigger 2); KB now (PRD FR50) | **DEC-519 — amended by the Project Lead.** A balance block stands at `s` if and only if trigger 1 is due or trigger 2 holds at `s − 1`: the chain is `W` long; the spacing since the latest balance block (a RAM scan of `BlockEntry` payload types inside the window, no read, no field) exceeds `⌈W / ⌈N_active / K_max⌉⌉`; no mandatory replay is due; `s` is not a clean slot (DEC-265 / DEC-502); `s` is not a run position (DEC-484); no twin fact block is due (it goes first: its carrier must land by `s + H`, DEC-506). Trigger 2 is **mandatory** — any other block kind at such an `s` is invalid (unambiguity) — and a **creation trigger**: the top creates it at once, with an empty mempool too, so mandatory work is done while the chain is quiet, not when traffic arrives; its grace arming follows O-054, and PRD FR45's no-progress sentence counts it among pending obligations. 9.4 enters DEC-509's scope (FR47, FR71): model first on O-054's increment; 9.4 measures the predicate's cost on 12.5's bench binary. Exact from `a + W` in a window-anchored pass. 9.4 stays a separate story; 9.3's strictness between them is harmless before a live chain (DEC-392). | An optional trigger 2: two valid block kinds at one position. Trigger 2 that only chooses the next block's kind (no creation instant): mandatory work lands in busy time. Trigger 2 before a due fact block: the penalty evidence slips against the `s + H` bound. Accept any canonical balance block: reward farming under DEC-306. Merge 9.4 into 9.3: 9.3 is already the largest Epic 9 story. Pulling a due trigger-1 block one position earlier when the spacing is above average (raised by the Project Lead at this item, then dropped: trigger 2 covers the even distribution) |
| E9-11 | Carry-forward output order and the check site (9.5). PRD FR51 (iii) compares multisets; the carrying block's view and the dropping block's buffer already coexist in `tail_judgement`'s one read. ACs (i)–(v) never refuse a second carry-forward, so two partial ones can sum to the right multiset | 9.5; KB now (PRD FR51) | **DEC-520.** Outputs in the dropping block's UTXO-output stream order after the below-fee discard (a sequence, which implies the multiset; the creator's block becomes byte-unique, FR63); checked inside `tail_judgement`'s existing read as one lockstep pass at every site that judges the drop; add (vi): at most one zero-input complex transaction per block. Amend PRD FR51 (iii) "multiset" → "sequence in stream order". | Multiset as written: an `AVAILABLE_UTXO_BYTES`-bit matched map and O(n²) comparisons for a freedom no honest creator needs. A separate content check with its own read: a second read per drop (rule 2) and a second decision site against DEC-330 |
| E9-12 | The carry-forward-only over-hold (deferred-work 1043 and 1051, one item twice). FR9 exempts replay content from pacing; `api/pacing.rs` `is_held_child` / `release_tick` hold a small carry-forward-only child that reached the continuation (stored before its parent became the head) up to one ID 1; intake judges it exactly (`is_ordinary`) | 9.5 | **DEC-521 — reversed by the Project Lead.** The FR9 pacing exemption covers only replays that cannot carry transactions (chain-config, balance); a type-1 block carrying a carry-forward is paced like any type-1 block — a small mandatory carry-forward waits for transactions to fill the block. Intake drops `api/pacing.rs` `is_ordinary` (every small type-1 block is held, as `is_held_child` already does), so deferred-work 1043 / 1051's "over-hold" is the intended behaviour. Creator: a due carry-forward is created like ordinary content — at once when it reaches the fill threshold (ID 20) with the mempool's transactions, else at the creation interval (ID 1 from the parent's acceptance), with an empty mempool too; it arms the grace schedule at that instant (O-054). Inside a run FR29 / ID 27 is unchanged. 9.5 enters DEC-509's scope (its grace instant joins O-054's increment). | (c′) A zero-byte "replay only" mark in `BlockEntry.equivocator` to make the exemption exact: the exemption itself is unwanted. (b) Keep the exemption and accept the reordered-arrival delay: two behaviours on the intake and continuation paths. (a) Decide on a view the continuation already holds: it holds none before the hold decision (`best_stored_child` / `is_held_child` are RAM-only). Create a carry-forward always at once: small blocks the traffic then cannot use |
| E9-13 | One eviction victim order. FR57 ranks by branch value, tip sequence, creator, hash; Stored heads have no branch value (deferred-work 469); DEC-188 (owner 9.7, unbuilt) orders FR19's Ready eviction Stored-first, farthest from `S_head` | 9.6, after 9.8 models it — **model first** | **DEC-522.** One Ready victim function for both triggers (`chain_heads` full, `BlockTable` full): Stored heads first, farthest from `S_head` (AR-009's forged heads near `S_head + W` go first); then Connected by FR57's order on the kept `branch_value`; Collecting keeps lowest `head_sequence`. The walk keeps `evict_one`'s guards; the FR57 trigger adds DEC-274's own-block exemption; no evictable branch → the block stays `Unstorable`. Move DEC-188 and its AC from 9.7 to 9.6; amend DEC-188's Connected order to FR57's; correct AR-009's status to planned. | Two orders in two functions (two orders an attacker can play against each other). Stored heads valued 0 inside FR57's order (forged far-ahead heads go last among Stored). Recompute a Stored fragment's value (no Tier 3; rule 2) |
| E9-14 | 9.8 after DEC-503 / DEC-508: its question list names the FR70 hold and the FR71 round; `blocktree.qnt` still models both (the 9.8 note's "hold-free twin instances" holds only for `lifecycle.qnt`) and has no capacity or local node | 9.8 | **DEC-523.** Rewrite the ACs: **AC0** a hold-free `blocktree.qnt` baseline (`safety := localFinality ∧ restartKeepsWeight ∧ finalNeverDisputed`, the latter in DEC-508's form; `twinHold`, `unapprovedBounded`, `approvalLiftsHold` and the round instances retired; the restart instances re-run — they become the conformance base of E9-15's 9.9). **AC1** a slot `CAPACITY` below the ever-created bound, `evict` in E9-13's order (switchable against FR57 as written), a `LOCAL` creator for DEC-274, lazy deletion as built. **AC2** `safety`, `markedTopIsHead`, `evictKeepsActivePath`, `evictKeepsOwn`, `singleEvictionAdmits`; ≥ 2 seeds × 3000 runs per instance plus scenario tests for: a branch the restart re-admits from a freed slot (AR-030), a marked block, an exempt lowest-ranked branch, an incoming block extending the victim's branch, D17 (reverse arrival into a full table), one of two twin siblings evicted before a restart. **AC3** as written. The plain problem statement is in Story 9.8. | Evict on the hold-bearing instances: checks a protocol the code no longer runs. A multi-node lifecycle increment now: eviction is node-local |
| E9-15 | 9.7's scope. Its title names work done in 6.3 / 6.14; what remains is DEC-193, D56 / O-013, AR-027 (DEC-286), deferred-work 975 / D40 / D50, and the head marks (DEC-467 / 469 / 485 / 486: a mark write in `StorageTrait`, both backends, every head-move site, the restart) plus the conformance harness; 9.7's conformance AC cites `blocktreeMarked`'s twin scenarios, which assert the removed hold | Project Lead, now | **DEC-524.** Split. **9.7 "Chain-Switch Retry and FR58 Residuals (FR22, FR58)":** DEC-193, D56 (E9-18), AR-027 (E9-17), 975 (E9-19), D50. **New 9.9 "Durable Head Marks at Restart and Model Conformance (FR59, FR2; AR-030)":** DEC-467 / 469 / 485 / 486, DEC-320 (E9-16), D40's frame re-check on the new FR3-fail call site, the conformance tests against the hold-free restart instances (E9-14 AC0). Order 9.8 → 9.6 → 9.7 → 9.9. Story 9.9 is added below. | One story: three repos plus a trace harness plus unrelated FR22 work. Conformance tests as their own story: they are the head marks' acceptance test |
| E9-16 | O-026 / DEC-320 owner (release a slot that fails its integrity check and re-fetch; "9.6 or 9.7 at the Epic 9 pass"). Its read sites include active-chain blocks: a release in Ready leaves a hole and falls back to Collecting (FR59), and the re-fetched copy loses its head mark — DEC-486's lost-mark case | 9.9 | **DEC-525.** 9.9 owns DEC-320 at every read site, after the head marks, with a `blocktree.qnt` action "slot corrupt → released → re-fetched" checked against `safety` / `markedTopIsHead` before ratifying the mechanics; the active-chain release gets its DEC-511 enumeration there. Deferred-work 461, 462, 473, 541, 547, 676, 880, 896 follow it. DEC-516's rule applies: this release also calls `release_seed_source`, with a test. | 9.6: eviction never touches the active chain or the marks; DEC-320 does both. Split side sites (9.6) from active sites: DEC-320 asks for one uniform path. Unowned: a permanent stall (DEC-320's own rejection) |
| E9-17 | AR-027 (DEC-286 asked this pass to choose). From the code: the honest-#0 refusal is unreachable — in Ready `intake.rs` `snake_chain_window_verdict` discards `s_new = 0` as `BelowBound` before `tier1_admit_at`'s single-genesis guard (a window-anchored node enters Ready only at `W + H` blocks, DEC-177; a genesis-anchored young chain holds #0); in Collecting `active_chain_head_idx` is #0 or `NONE_REF`, so the guard already means "#0 held". Enumeration (DEC-511): pending side heads, Stored-unjudged blocks and same-call FR22 passes do not set the head; re-entry to Collecting resets it to #0 or `NONE_REF`. Remaining cost: in Collecting with no #0 held, a forged copy pays the proof of possession, then DEC-270's creator signature (~25 s on BLS) | 9.7 | **DEC-526 — amended: no code.** Close the honest-#0 refusal as unreachable (the enumeration above). The forged-#0 cost stays: the proof of possession plus the creator signature (~25 s per copy with BLS on the RP2040), exposed during every joiner's Collecting phase while it holds no block #0 (not only at chain start) — per-copy radio flooding, outside the threat model; AR-027 rated Low. 9.7 keeps only the closure note and the risk-register edit. | Verify block #0's creator signature before the PoP (the first draft): halves a constant for a new Tier-1 path and a skip flag — not worth the complexity (Project Lead). A refused-hash memory: new state, and an attacker varies each copy's bytes |
| E9-18 | D56 / O-013 (DEC-158: Ready on a short config-bearing chain while a higher window-anchored segment exists), open since 2026-10-20 | 9.7 | **DEC-527.** Close with no code: a higher segment within `S_head + W` connects by parent recovery and FR22 compares it (every head is admissible before maturity, DEC-154); across trees DEC-464 takes the higher tip when both qualify; a segment `W` or more ahead is FR60's long disconnect; the adversarial form is AR-014 (outside the threat model). No rule changes, so no model increment. | A two-tree model increment (no rule to check). A sequence-plausibility bound in Collecting (AR-014's mitigation, a new rule) |
| E9-19 | Deferred-work 975 (window-anchored run-state undo below the anchor) | 9.7 | **Ratified (no register row: no behaviour).** Close by proof: Ready entry needs `S_head ≥ a + W + H − 1` (DEC-177) and after maturity `S_head` never falls (DEC-468); a switch's common ancestor is `≥ S_head − H ≥ a + W − 1 ≥ a + H > E` (`H < W`, DEC-207), so no walk or restore undoes `E`. Enumeration: re-entry to Collecting discards the run state and re-runs the pass; pending side heads, Stored-unjudged blocks and same-call FR22 passes do not move the ancestor below `S_head − H`. A one-line comment at `run_before`; no code. A run opens at a deviation block at `p`, proposed by a lower-ranked node after the grace schedule (the deviation itself carries any due replay), and the approval evidence block `E` closes it, naming `p` (the Project Lead's correction of the first wording). | Make `run_before` exact below the anchor: code for a path the bound excludes |
| E9-20 | Deferred-work 400 (D55): `reestablish_tentative_chain_config` (`api/restart.rs`) does not re-run `accept_content` on the other retained config blocks | 9.2 create-story confirms | **Ratified (no register row: no behaviour).** Close: after the lock the step's content-identity check condemns any non-identical config block, and an identical one passes the same acceptance. 9.2's create-story verifies the side-config-block case (judged at the switch replay) before marking it. Stronger reason: every retained config block already passed `load_tentative` / `accept_content` at intake (`api/admission.rs`, the same build limits; the hash catches flash corruption), so a restart re-check gives the same result. The deleted-block resurrection remark in the same entry is DEC-056 / AR-002, untouched. | Keep it open in 9.2 without a consumer |
| E9-21 | Deferred-work 651 / 666 (ranks ≥ 8) / 667 N17: the approval bitmap builder for ranks ≥ 8 and the validator's room from the configured `block_size_limit` are untested (N17 survives) on a consensus encoding path | chore (DEC-400 key), due before the Epic 12 radio story | **DEC-528.** A test chore with a larger-roster fixture (≥ 11 registered creators; a limit that cuts the late list). DEC-511: a surviving mutant is a missing test. | Won't-do: chain-types pins only the framing of rank 8, not the builder or the validator |
| E9-22 | Deferred-work 909: the optional flash reduction for 7.3's `bls-min-sig` +12 984 B (12.3 AC8 explained it); owner "Project Lead, at the 12.3 review", no ruling recorded | Project Lead | **DEC-529 — amended.** Won't-do as flash (~220 KB of 800 KB; revisit if flash binds). The frame is also stack: `apply_transaction` 1 492 B under `bls-min-sig` against 812 / 404 B; Story 12.5's footprint run reports whether it lies on the deepest task-poll path; if it does, it reopens as a RAM item (the cheapest fix: `UtxoSpendError::Spent` carries the output position instead of the 96 B key), since it spends headroom DEC-300 reserves for the radio story's roots. | Build it now: no RAM gain known yet. An unconditional won't-do: leaves a ~680 B stack excess unchecked |
| E9-23 | The Epic 12 remainder has no `sprint-status.yaml` key: DEC-323 (partial genesis, 761), key hygiene (616, 759, 939), the radio / `NextCall` story and the FR66 mapping (1037, 1044, 1073) point at nothing | sprint-status, now | **DEC-530.** Add backlog keys `12-6-radio-and-nextcall-loop` (FR66 mapping, timing list, `SendSupport`; after the DEC-321 / DEC-324 chores) and `12-7-genesis-recovery-and-key-hygiene` (DEC-323, zeroisation); titles settled at their create-stories. Correct 759's "NFR6" (NFR6 is partial derived state; no NFR covers key zeroisation). Plus Story 12.8, vote-target selection from radio observations (Project Lead, 2026-12-19; O-015's owner). | One unkeyed "remainder": owners keep resolving to nothing |

**DEC-509 marking (model before build):**

| Story | In the model's scope | Increment before its decisions are ratified |
|---|---|---|
| 9.2 | Yes — FR27 runs (DEC-484, DEC-258), FR47 (a fallback's replay, the sibling), FR21 | `lifecycle.qnt`: the as-built sibling rule as a flag, `noFreeze` / `unapprovedBounded` both ways (O-055), the grace arming of a due obligation (O-054); DEC-514 re-runs the existing instances |
| 9.3 | Only for E9-3's off-chain content (FR12 / FR27) | Re-run the lifecycle replay instances (`OBLIG` positions) for E9-3; E9-7..E9-10 touch no listed FR (a block's value counts `consumed_votes` whatever its payload) |
| 9.4 | Yes — under DEC-519 trigger 2 is a creation trigger (FR47 grace) and yields to a due twin fact block (FR71) | O-054's increment with trigger 2 as an obligation; the lifecycle twin instances re-run for the fact-block precedence |
| 9.5 | Yes — the carry-forward's creation instant arms the grace schedule (DEC-521, FR47); carry-forwards inside a run (DEC-513) | O-054's increment with the carry-forward instant; `lifecycleRunReplays` / `lifecycleH5Replays` re-run for DEC-513 |
| 9.8 | Is the FR57 increment | E9-14 AC0 → AC1–AC2 |
| 9.6 | Yes (FR57, FR21) | 9.8's instances; every 9.6 decision re-runs them |
| 9.7 | Yes (FR22, FR58) | A DEC-193 retry increment in `blocktree.qnt` (Tier-3-invalid blocks, multi-head admission); E9-18 needs none |
| 9.9 (DEC-524) | Yes (FR59, FR2) | The hold-free restart instances (DEC-523 AC0); the DEC-320 release-and-re-fetch action (DEC-525) |

**Knowledge-base edits (applied 2026-12-19, moonblokz-info PR #126, branch `epic-9-reconciliation`, draft):**
- Decision register: DEC-512..DEC-530, O-054, O-055; DEC-032 (9.2's part built), DEC-147 (narrowed by DEC-515), DEC-158 / O-013 (closed by DEC-527), DEC-169 (sequence form dropped, DEC-516), DEC-188 (amended by DEC-522, owner 9.6), DEC-286 (resolved by DEC-526), DEC-320 / DEC-464 / DEC-467 / DEC-469 / DEC-485 / DEC-486 / DEC-205 (owner 9.9), O-015 (owner 12.8).
- PRD: Provenance entry; FR3, FR9 (Tier 2 keeps only the FR49 kind binding; pacing exemption for chain-config and balance only), FR10, FR13 / FR45 (ID 4 `max_block_utxo_output`), FR19, FR35, FR45, FR46, FR49, FR50 (index form, canonical set and check, coverage at `a + W`, presence rule, trigger 2 mandatory and a creation trigger, 8-byte header, 48 / 112 / 64 B entries, the DEC-178 credit and `replay_block_reward` outside the snapshot), FR51 (sequence, (vi), the horizon keeps the bits, `address`), FR57; FR-index digests.
- Architecture: FR49 blockchain-owned (crate list, §9.1, §11, §16); §6.4 seed-source release rule; §13 task 7 → O-015 / 12.8.
- Operating model: T0, §3, §4.2, §4.3, I-30..I-37, I-56, §6, §7.1, §7.2, §7.4, §7.5. Risk register: AR-009 planned (9.6), AR-027 Low (accepted), AR-029 / AR-030 owner 9.9. Configuration specification: row 30 (`3 ≤ H < W`, `K` divides `W`). Also the security model, the implementation, the algorithm and the algorithm-summary documents.
- `terminology-check.py` 0 findings, `operating-model-built-check.py` 0 findings.
- Also fixed (follow-up commit `0395411`): the PRD Notation legend (`3 ≤ H < W`, `K` divides `W`), the concept document's eviction sentence (DEC-522, DEC-274), operating-model I-34's Built cell (partial, crediting 7.1 / 7.2 / 7.3).

**Cross-epic consequences:**
- Story 12.5 (DEC-510) gains deferred-work 1046, 1053, 1062, 1068 (registry and scan costs), watches 1005 (the silent Core 0 stop) and reports whether `apply_transaction`'s `bls-min-sig` frame lies on the deepest task-poll path (DEC-529).
- Epic 11: Story 11.3 is stale against DEC-377 (it still specifies `prng_seed: u64` and a retained root PRNG) — for the Epic 11 pass; 11.2 keeps deferred-work 526 and 542.
- Epic 12: Stories 12.6 (radio and `NextCall` loop; 1037, 1044, 1073), 12.7 (genesis recovery and key hygiene; 761, 616, 759, 939) and 12.8 (vote-target selection from radio observations; O-015) are added (DEC-530); the DEC-528 test chore runs before 12.6.
- `sprint-status.yaml`: the `chore-dec-466` comment's "9.7 restart cases before its create-story" is done (model #4); the next increment is 9.8's.

**Proposed order:** 12.5 → 9.2 → 9.3 → 9.4 → 9.5 → 9.8 → 9.6 → 9.7 → 9.9. 12.5 runs before 9.2's dev-story (DEC-510), so 9.2's create-story may run in parallel with it.

### Story 9.1: Snake_chain Window Mechanics & the Tail-Drop Preservation Binding (FR48)

> Runs **ahead of Epic 6** (Epic 5 retro Decision 1: 6.1 and 6.4 need `S_tail`). ACs reconciled 2026-10-09 against PRD FR48/FR60 and source (blockchain `main` `1496b76`); Project Lead decisions R1–R3 in the Epic 6 header apply. The original ACs assumed a Ready-state head-extension path and an FR3-initialized tail — neither exists.

As a blockchain-module developer,
I want the FR48 bounded-window mechanism — the `S_tail` derivation at every point the active head is established, the window-advance / tail-release step, the live FR60 window, and the tail-drop classification and preservation-binding decision —
So that the active chain is bounded at length `W` at every instant and no tail block is ever dropped before its essential state has been preserved (FR48). `W` is the chain-configured window read through the configuration handle (Story 5.11), never the `SNAKE_CHAIN_LENGTH_MAX` capacity.

**Acceptance Criteria:**

**Given** the dead `_snake_chain_tail_idx` field (`api.rs:666`, written only at construction with `0`, which is a real slot index)
**When** the window state is established
**Then** it becomes a live `snake_chain_tail_idx` with `NONE_REF` meaning "no window"; every site that sets `active_chain_head_idx` while entering or staying in Ready (`process_genesis`, the Processing→Ready promotion) establishes the tail as the head's ancestor at depth `min(W − 1, distance to the anchor)` — i.e. `S_tail = max(anchor_seq, S_head − W + 1)` — and every site that clears or resets the active head (FR5 recovery, subtree-delete follow-up, restart rebuild) clears the tail.

**Given** the chain is in the FR21 bootstrap-anchored growth phase (genesis-anchored, length `< W`)
**When** the window is established or advanced
**Then** the tail stays at block #0, no tail block is released and no preservation check runs.

**Given** a Ready transition (or genesis) whose promoted segment is longer than `W` (FR2 accepts `≥ W`; a restart can hold more)
**When** the tail is established
**Then** the active-chain blocks below `S_tail` are released by the same release step as a steady-state advance (R2), so the node enters Ready holding exactly the `W`-long active chain (plus `R = 0` below-tail blocks). Blocks that classify as obligated are released too: the adopted segment passed FR3/FR6 as a whole, and FR48's binding governs head extensions, not adoption (Project Lead, 2026-10-10). *(PRD FR6's "the candidate is by construction exactly `snake_chain_length` long" is not true of the code — PRD note.)*

**Given** the node is Ready
**When** `active_snake_chain_window()` is called
**Then** it returns `Ok((S_tail, S_head))` from the two indices; the `SnakeChainWindowError::NotYetDerived` arm is removed and the FR60 `OutOfWindow` classification (`intake.rs:160-175`) is live in production, with `S_tail ≤ S_head` always holding.

**Given** the window-advance step (a `snake_chain.rs` primitive whose production caller is the Story 6.0 forward-extension driver; this story drives it from tests and from the Ready-entry release)
**When** the active head moves one block forward past length `W`
**Then** the tail advances by one block in the same step, and the dropped block is released (R2): `is_on_active_chain` is cleared, its slot is freed with the ordinary lazy `BlockTable::delete` (R3), and **every surviving child** of the dropped block gets `parent_ref = NONE_REF` — the new `S_tail` block stays on the active chain, while a side branch forked at the dropped block becomes a Stored root whose `missing_parent_hash` cache is the dropped block's hash (deferred-work D39 / D41). This is the first deletion whose delete-set is not closed under the child relation, so it is a dedicated step, not `delete_subtree_with_followup`. **Amended 2026-10-17 (Project Lead, DEC-125):** instead of becoming a Stored root, a side branch forked at the dropped block is deleted whole, through `delete_subtree_with_followup`, before the block is freed (FR58 stale reclamation pulled forward from Story 9.7); only the new tail is unlinked.

**Given** a side head whose connection point falls below the new `S_tail`
**When** the tail advances
**Then** its chain_heads classification is recomputed explicitly (Connected → Stored is now reachable — it reopens the Story 5.5 "unreachable" premise, deferred-work `[CLOSED]` demotion entry) and a test pins the outcome; its eventual eviction is FR57 / Story 9.6 and stale reclamation Story 9.7. **Amended 2026-10-17 (DEC-125):** such a branch is deleted at the tail advance instead (FR58), so no demotion arises; the test pins the deletion.

**Given** the dropping tail block identified by the advance
**When** its essential state is classified
**Then** the classification returns exactly one of {None, ChainConfig (FR49), SeedSource (FR50), Utxo (FR51)} from data that exists today — chain-config from the cached payload-type bits in `BlockEntry.flags`; seed source iff some registered node's `node_info.seed_source_idx` equals the tail slot; UTXO iff the block's `spent_bits` show an unspent output among its outputs (one storage read for the output count) — and by the single-block-conservation invariant at most one category applies; the classification order is fixed and documented, never a `debug_assert!`-only guard. Per-category content generation is Stories 9.2 / 9.3 / 9.5.

**Given** a classified obligation and a prospective head extension
**When** the binding decision is evaluated
**Then** it returns: **(a)** no obligation → advance; **(b)** obligation and the extension is of the matching replay kind (chain-config block for FR49, balance block for FR50, a block carrying a zero-input complex transaction for FR51) → advance, with the *content* equivalence check owned by 9.2 / 9.3 / 9.5; **(c)** obligation and the extension does not preserve it → **invalid (FR16)**. The decision is a pure, unit-tested function; Story 6.0 enforces (c) as a Tier-3 failure (block deleted under FR5) and Story 8.3 consults it on the creator side.

**Given** the bound invariant
**When** any sequence of head extensions is applied through the window-advance step
**Then** the tail never advances past a block whose classified obligation was not met, and the useful active-chain length is `W` at every moment.

**Given** the below-tail retention cache
**When** blocks leave the active chain
**Then** the retained count is a compile-time code constant `R` (0 now; not chain configuration, not exposed by the configuration module); Story 9.7 derives it from `H`.

**Given** replay under AR16
**When** a fixed event sequence drives the chain past the `W` threshold (via the window-advance primitive)
**Then** the tail positions, the released blocks, the per-tail-block classification and the binding outcomes are reproducible against identical initial state (FR63).

**Reconciliation notes (2026-10-09):**
- Not owned here: calling the advance from a real Ready extension (6.0); keeping the classification inputs current after Ready (7.2 — they are correct as of the FR3 snapshot); `seed_source_sequence` semantics (9.3); carry-forward content validation (9.5); creator emission (8.3 + 9.2/9.3/9.5); head reclassification and `branch_value` seeding at Ready are split — this story reclassifies heads against the final window, 6.1 seeds `branch_value`.
- Known interim effect (accepted): between 9.1 and 6.0, FR60 is live while a Ready node's `S_head` is frozen, so blocks more than `W` ahead are rejected `OutOfWindow` instead of stored. Ready is non-functional for followers until 6.0 regardless.
- Owns deferred-work D6 (FR60 production `Some` path), D39, D41; D19 is 6.0; D13 is won't-do (R3).

### Story 9.2: Chain-Config Replay on Window Drop (FR49)

> **Added 2026-11-17 (Story 6.6 code review, Project Lead): exact off-chain obligation classification is this story's.** Both `approval_step`'s caller (the proposer's off-chain branch) and 6.4's emission step (4) for a DEC-200 sibling `x` classify the dropped block `p − W` with `tail_obligation` (DEC-330, wrapping `classify_tail_drop`) on the active branch's projections — `api/proposer.rs` `evidence_run_tip` and `api/support.rs` `extension_preserves` (reconciled 2026-12-16; owner per E9-3), which the active sibling `y` may already have changed by carrying the replay. See deferred-work (6.6 code review).

As a blockchain-module developer,
I want the FR49 chain-config replay obligation — detected when a chain-config block is one tail-advance from dropping, scheduled single-block-ahead, and filled with identical configuration content copied from the dropping block (DEC-512),
So that the active chain always carries a valid chain-config block within its window and the configuration is never lost when its block drops (FR49).

**Acceptance Criteria:**

**Given** the Story 9.1 classification identifies a dropping tail block as a **chain-config block**
**When** the replay obligation is raised
**Then** before permitting the drop the module schedules the creation of a new chain-config block at the head carrying **identical configuration content**, copied byte-equal from the dropping chain-config block read from storage (its whole payload, content ‖ node #0's FR7 signature; `view_retained`, then `BlockBuilder::set_chain_config_payload`, as `build_sibling_into` does) (DEC-512; reconciled 2026-12-19) — the blockchain owns detection, scheduling, creation and the content check; a read failure follows DEC-320 (Story 9.9).

**Given** the single-block-ahead scheduling discipline
**When** the replay is scheduled
**Then** the obligation is emitted in **the next head block created after the drop becomes imminent** — i.e., the head block whose acceptance would otherwise advance the tail past the dropping chain-config block — with **no multi-block lookahead and no early scheduling**; this immediate-pre-drop discipline is the permanent rule for chain-config replay, not an MVP simplification, and no look-ahead or forward-shift variant exists for it in any project phase.

**Given** the content-assembly priority rule of FR45 (Epic 8 Story 8.3)
**When** a chain-config replay obligation is pending on the next head block
**Then** it is treated as **high-priority replay work** that takes precedence over ordinary mempool transactions and over FR27 approval evidence-block emission, slotting into the replay-obligation slot Epic 8 reserved (this story supplies the obligation; it does not re-implement the priority ordering).

**Given** the separation from FR50 balance-block smoothing
**When** both mechanisms could fire
**Then** chain-config replay runs under the single-block-ahead discipline **regardless of FR50 trigger-2 activity** — the FR50 spacing-driven smoothing applies only to balance blocks and never affects chain-config replay, and a pending chain-config replay is itself one of the mandatory obligations that gates FR50 trigger-2 (Story 9.4) off.

**Given** an inbound head extension that would drop a chain-config block
**When** it is validated at intake (the Story 9.1 binding rule)
**Then** an inbound head extension that does **not** carry the preserving chain-config replay is rejected as invalid (FR16), since accepting it would drop the configuration's only in-window block without replacement.

**Given** replay under AR16 with the real `moonblokz-configuration` module (the AR14 stub was retired in Story 5.8; reconciled 2026-12-16)
**When** a fixed event sequence drops a chain-config block
**Then** the detection point, the single-block-ahead scheduling, and the replayed content are reproducible against identical initial state (FR63).

**Given** the FR3 processing pass over a candidate
**When** the candidate holds the context this rule needs
**Then** the pass validates the FR49 chain-config replay presence against the candidate's own forward-replayed projections, exactly as at a Ready head extension, and a violation is exact evidence (FR5); only an obligation whose dropping block precedes the candidate's earliest block is trusted (FR6, FR9). *(Added 2026-10-12, Project Lead decision.)*

*(Story 6.6 create-story, 2026-11-16; DEC-240, DEC-243.)* Replay blocks on a deviation-bearing branch use 6.6's `post_deviation_header(tip_seq, tip_hash)` (the FR27 override header; `payload_type` is set by the payload). The proposer paces them by FR29 and, while its support package is incomplete, holds one that would close `p` (6.6's `approval_step`); *(corrected 2026-11-19, Story 6.7 D1, DEC-258)* it holds one at `tip_seq + 1 ≥ p + H` whether the package is complete or not. Flag: on a DEC-200 sibling's off-chain branch, the obligation the caller passes to `approval_step` is classified on the live (other branch's) projections; whether that is exact for the off-chain branch is to be settled in Epic 9.

*(Story 8.4 create-story, 2026-12-06; DEC-459.)* This story, the first to build a replay inside a run, gains the FR29 replay-insertion deadline: the run's `last_emit_ms` (the last emission time on the proposer's branch), its term in the FR46 registry (`approval_step` → `WaitUntil`) and the tick's `Replay` arm; Story 8.4 built only the approval evidence emission.

*(Story 8.5 create-story, 2026-12-13; DEC-489, DEC-491.)* The FR29 replay-insertion term and the grace term are independent: a proposer's replay blocks inside its run keep the grace schedule of `p` (the block just below `p` is unchanged), and the grace term neither waits for nor delays a replay; this story's replay term needs no grace input.

*(Story 8.6 create-story, 2026-12-12..13; DEC-277 (a), DEC-484.)* `approval_step`'s twin hold is built in 8.6: a twin run makes no block until its support package is complete, so this story's replay term applies to a twin run only once its package is complete. By DEC-484 a run position without a due essential-state obligation takes only the approval evidence (`RunContent`); a replay at an obligated run position passes, and if 8.6 could reach no fixture with a due obligation inside a run, the end-to-end replay test is this story's.

*(Story 8.7 create-story, 2026-12-15; DEC-503.)* The twin run and `approval_step`'s twin hold are removed by Story 8.7, so this story's replay term applies to deviation runs only. DEC-484's `RunContent` stays for deviation runs, with the end-to-end obligated-position test as above.

**Reconciliation notes (2026-12-16):**
- Built, verification-only: AC5 (the kind binding through `tail_drop_binding` in `judge_head_extension`, plus the content identity in `api/step.rs` `derive_block`, `ChainConfigMismatch`, Story 5.9 — add one Ready-intake test refusing a non-config extension and one refusing a config block of other content at the drop); AC7 (Story 6.14, DEC-204; test `fr3_pass_evaluates_the_binding_inside_the_segment`); AC3's precedence over approval evidence inside a run (`api/proposer.rs` `approval_step`; tests `approval_step_follows_fr29`, `an_evidence_over_an_obligated_drop_is_refused`).
- Built here: the replay builder (bytes copied from the dropping block, DEC-512; measure the stack peak in the footprint run); the DEC-448 gate lifted for ChainConfig — FR45's "as soon as eligible" (`At(now)` for the top; a fallback's replay is a deviation and opens the accumulator as `create_block` does for `rank > 0`); a due chain-config replay goes before a due twin fact block (FR45: the fact block is the next block after any due replay) — test both, and the FR53 ceiling on the new builder and on a fact block at the ceiling (deferred-work 1058; the W6 ceiling world `w6_extended_to` exists).
- The FR29 replay-insertion term (DEC-459, deferred-work 1038): the `last_emit_ms` field, its registry term and the tick's `Replay` arm, for the direct run (tip = head) and the off-chain sibling run (`evidence_run_tip`); today `approval_step`'s only production caller passes `0`.
- Retire DEC-484's test seam `crate::approval::test_seams::set_run_positions_obligated` (32 call sites, `twin_producer` 1 among them; deferred-work 1057) with real chain-config replay fixtures (consecutive identical config blocks each owe a replay); mutation-test the `run_obligated` assignments in `api/forward.rs` / `api/acquisition.rs`; add 635 (FR29 order in the FR3 pass), 675 (6.7 AC11: `H − 1` obligated drops and the evidence at the slot), 666's slot-block drop classifying `None` over `W`.
- RD-B (deferred-work 1050, 8.4 review): `evidence_run_tip` takes the highest own block whatever its status; a Stored one gives `None`, with a test on a Connected own tip.
- Decisions (ratified 2026-12-19): DEC-512; O-055 (model first; deferred-work 1066); DEC-513 (ChainConfig test only); DEC-514 (deferred-work 671; check `rank_members` too); O-054 (model first); DEC-515 (Tier 2 ChainConfig kind check via `ancestor_at(parent, s − W)`); E9-20 (D55: verify the side-config-block case judged at the switch replay, then close).
- For the builder: `post_deviation_header` binds `mined_amount` to chain-info at the head (the sibling case resolves at an off-chain tip); a replay whose creator's FR36 credit would overflow trips `create_block`'s `debug_assert!` — the builder needs DEC-493's pre-sign check or maps the refusal to `Refused`.
- Housekeeping in the dev-story (no behaviour change): `api/mod.rs`'s module doc ("18-method set … Story 1.4+", deferred-work 687), `chain_heads.rs` citing an assertion in `api/genesis.rs` (688), `api/tests/window.rs` `creation_waits_out_an_owed_replay`'s doc ("the replays are Story 9.5's"), `api/pacing.rs` `is_ordinary`'s doc ("carry-forward (FR48)" → FR51).
- DEC-509: in scope (FR27, FR47, FR21); the lifecycle increment before O-055 / O-054 are ratified.

*(Story 9.2 create-story, 2026-12-20.)* The `lifecycle.qnt` run for O-054 / O-055 (`moonblokz-model` branch `story-9-2-chain-config-replay`) found that O-054 needs the run case as well: inside an open run the grace schedule arms only on the run's own fill, and `sibling_due` needs `grace_rank > 0`, so on a quiet chain a node whose schedule is unarmed gets no DEC-200 sibling (`silentFallbackStallsTest`). Ratified 2026-12-20 (Project Lead): D1 (a) → DEC-534 (closes O-055: the sibling whenever the head lies in the open run; the as-built rule froze at H = 5, the widened one holds) and D2 (a) → DEC-535 (closes O-054: a due obligation arms the grace schedule directly and in a run whose opening position owed it, origin `t_accept(p − 1) + ID 1`; 9.3 / 9.4 / 9.5 add their kinds). KB PR moonblokz-info #128. E9-20 / D55 verified and closed (switch replay → `derive_block`).

**Given** the twin conflict scan repeated inside one root (DEC-532, Story 12.5 code review, 2026-12-20; this story adds registry work to the same roots)
**When** a root would run `due_twin_fact` more than once at an unchanged state
**Then** it runs once and its result is handed on: `settle_call` computes it once for `creation_instant` and `fact_due_direct`, and a tick that created nothing hands its scan to the root's closing `settle_call`; nothing caches it across roots, and a test shows one scan per such root.

### Story 9.3: Balance-Seed Replay — Seed-Source Projection, Tail-Imminent Trigger & Canonical Bonus-Pack (FR50)

> **Note (Story 7.6 code review, 2026-11-30; DEC-392, DEC-393):** FR50 content binding also closes the circulating currency's FR50-incomplete residuals: on a segment whose balance replays omit a node (node #0 included — FR50 covers every node), the node stays unseeded, its effects (a creator credit, a transfer, a balance output, the registration debit) move Σ balances without moving the DEC-384 delta, and the Ready-entry recount omits its true balance (deferred-work, 7.6 code review). Such a segment is invalid; this story makes it refused.

As a blockchain-module developer,
I want the mandatory FR50 balance-seed preservation path — the per-node `seed_source_sequence` projection, the tail-imminent trigger that emits a balance block when a node's latest seed source is about to drop, the canonical bonus-pack packing rule, and the NodeInfo snapshot semantics with their validation invariant,
So that every registered node always has at least one balance / registration seed source within the active-chain window of length `W` (FR50).

> **Flag for the Epic 9 re-reconciliation (Epic 7 reconciliation, 2026-11-25):** the first two ACs below (incremental maintenance on acceptance and the bounded backward-scan restore) are already built on `seed_source_idx` — `node_info.rs` `register_node` / `move_seed_source` (6.0 D9; called from `api/step.rs` `apply_transaction` / `commit_block`), `node_info.rs` `release_seed_source` (9.1; called from `api/window.rs` `release_beyond_horizon` since 6.14), `api/switch.rs` `previous_seed_sources` (called by `undo_active_head`; 6.3, DEC-169) (reconciled 2026-12-16). PRD FR34 permits the index representation (`BlockEntry.sequence()` gives the sequence in O(1)), so whether a `seed_source_sequence` conversion is needed at all is this story's create-story decision. Story 7.2's DEC-178 changes the premise of the end-of-pass FR50 coverage check this story owns (deferred-work, 6.14 dev-story: "No end-of-pass FR50 coverage check"; reconciled 2026-12-16). *Answered by the Epic 9 pass: no conversion (E9-7); the coverage check is E9-9.*

**Acceptance Criteria:**

**Given** the FR34 derived projections (Epic 7) extended with the per-node `seed_source_sequence: u32` field (the AR3 `node_info.rs` SoA `seed_source_idx` slot-index realization, initially assigned by the Epic 5 Story 5.3 per-node seed rule)
**When** the FR35 per-block update set runs on acceptance
**Then** the projection is maintained incrementally: on acceptance of a balance block carrying a NodeInfo entry for node `N`, `seed_source_sequence[N]` ← the accepted block's sequence; on acceptance of a registration transaction for new node `N`, `seed_source_sequence[N]` ← the containing block's sequence — enabling efficient dropping-imminent detection and the deterministic bonus-pack ordering (this extends the Epic 7 FR35 update set).

**Given** a chain-switch rollback (Epic 6 Story 6.3 / FR23) rolls back an accepted block
**When** the projection is restored
**Then** `seed_source_sequence[N]` is restored by a **bounded backward scan** along the rolled-back chain from the rolled-back block's predecessor until a balance block carrying a NodeInfo entry for `N` — or `N`'s registration transaction — is found; the scan is bounded by `W` blocks per the coverage invariant (Story 6.3 builds this restore on the per-block seed-source index and this story converts it to `seed_source_sequence` — DEC-169; the rollback driver is Epic 6).

**Given** Trigger 1 — tail-imminent replay
**When** any registered node has `seed_source_sequence[N] == S_tail` (the dropping tail block is its latest seed source)
**Then** the next head block created by the local node emits a **balance block** whose mandatory entry set is one NodeInfo entry per tail-imminent node; each entry carries that node's `(balance, vote_count, public_key)` — `vote_count` the node's FR37 accumulated vote, chain-types `NodeInfoView::vote_count` (reconciled 2026-12-16) — as of the **end of the previous block's acceptance** (sequence `this_block.sequence − 1`), and the mandatory set is always replayable in a single block by the single-block-conservation argument (a NodeInfo entry is never larger than the registration or prior NodeInfo entry that originally seeded the node).

**Given** the canonical bonus-pack rule (shared with Story 9.4, mandatory by strict determinism for FR63)
**When** the balance block is packed after its mandatory entry set is placed
**Then** additional NodeInfo entries for not-yet-included registered nodes are packed in deterministic order — **ascending `seed_source_sequence[N]`, then ascending `node_id`** — one at a time until the next entry would exceed `block_size_limit`, at which point packing stops; this yields a single canonical entry set per (trigger condition, chain state) pair and maximizes per-block utilization (few large balance blocks, not many small ones).

**Given** the NodeInfo snapshot semantics
**When** a balance block's own acceptance effects are computed
**Then** **no** NodeInfo entry reflects this block's own acceptance effects — not the creator's FR36 mining / fee credit, not the creator's FR37 step-(3) accumulated-vote reset, not a deviation block's first_voted_node grace-period reset (the entry, if present, carries the pre-reset value matching the header's `consumed_votes_from_first_voted_node`), not the FR37 anti-capture vote-interest growth, and not the DEC-178 liveness credit to the creator of block `s − H` (reconciled 2026-12-16); FR3 forward traversal seeds derived state from the entries and then applies this block's own acceptance effects on top, exactly as for any other block.

**Given** the acceptance-time validation invariant
**When** an inbound balance block is validated
**Then** every NodeInfo entry must be byte-consistent with the candidate-projected per-node state at sequence `block.sequence − 1`, and the entry set must equal the canonical reconstruction (mandatory set + deterministic bonus-pack); any entry whose `(balance, vote_count, public_key)` triple disagrees, or any reorder / omission of an eligible entry / inclusion of an ineligible entry versus the canonical set, is exact evidence of invalidity per FR5; the `max_node_id` watermark field is cross-checked against the forward-traversal-tracked watermark with any disagreement FR5 / FR6 invalid-evidence, and a NodeInfo entry for node #0 additionally cross-checks its `public_key` against the FR69 `node_zero_public_key` trust anchor (mismatch → FR16 / FR69 invalid).

**Given** the W-coverage invariant this trigger realizes
**When** the chain runs in steady state
**Then** across any active-chain window of length `W`, **every** registered node has at least one seed source (a balance entry or its registration transaction) within the window, so FR3 forward traversal can rely on a seed for every node in any candidate segment of length `≥ W`; regular `type=1` / `type=3` transactions do **not** trigger a balance block (they only move the derived balance projection forward) — the sole trigger is the impending loss of a seed source.

**Given** replay under AR16
**When** a fixed event sequence drops a seed-source block
**Then** the projection updates, the tail-imminent detection, the mandatory set, and the canonical bonus-pack are reproducible against identical initial state (FR63).

**Given** the FR3 processing pass over a candidate
**When** the candidate holds the context this rule needs
**Then** the pass validates the FR50 seed-source coverage and balance-block contents against the candidate's own forward-replayed projections, exactly as at a Ready head extension, and a violation is exact evidence (FR5); only an obligation whose dropping block precedes the candidate's earliest block is trusted (FR6, FR9). *(Added 2026-10-12, Project Lead decision.)*

**Given** the FR50 canonical ordering (ascending `seed_source_sequence`, then `node_id`)
**When** the replay content is selected
**Then** no PRNG sub-seed is drawn, and the `moonblokz-blockchain/src/prng.rs` doc comment that names a `replay` sub-seed for an "FR50 seed-source selector" is corrected (DEC-201, closes O-014). *(Added 2026-10-29, Project Lead decision.)* *(Satisfied by Story 7.5, DEC-377: the root PRNG and its `replay` sub-seed are gone; `prng.rs`'s module doc lists the FR50 replay order among the behaviours no seed reaches; reconciled 2026-12-16.)*

*(Story 6.6 create-story, 2026-11-16.)* The Story 9.2 note on deviation-branch replay blocks applies here too.

**Reconciliation notes (2026-12-16):**
- Built, verification-only: ACs 1–2 in index form (DEC-516 — keep `seed_source_idx`; fix the `node_info.rs` comments that announce a 9.3 conversion; tests `fr23_seed_sources_are_restored_by_the_backward_scan`, `balance_block_repeats_the_pre_state_in_ready`); trigger-1 detection (`classify_tail_drop`'s `SeedSource` arm — the dropped block `s − W` is the pre-extension `S_tail`); the validator's entry-equals-pre-state, watermark, owner-range, node-cap and node #0 key checks (`api/step.rs` `derive_block`, `staged_validation.rs` `tier1_balance_block`); the `prng.rs` AC (DEC-377).
- Built here: the generator (DEC-517's canonical prefix, written straight into the block buffer), the canonical-set check (DEC-517), the coverage check at `a + W` (DEC-518), the presence rule's trigger-1 half (DEC-519). The off-chain balance replay is DEC-513's (model first), with the Project Lead's constraint: seed-source handling cannot rest on the active branch's projections — decide a differential check of the off-chain branch against the active branch, or another exact mechanism. The checks need the branch's projection: Tier 3 / pass, not Tier 2 (operating model I-32 corrected with E9-6).
- The `W + H` window-anchored joiner fixture past genesis is this story's (its pass ACs need it); it carries deferred-work 870 (7.2 AC4 / AC6), 886 (7.7 AC8), 672 (a real window-anchored pass judging an evidence block), 666's window-anchored parts and 667 N20e (if an unseeded signer key on a valid segment becomes impossible, the fixture is FR50-invalid, DEC-393, and the trusted branch goes to a DEC-511 removal item); fix `drive_past_w`'s W4 fixture (463). Avoid unspent outputs above the fee (9.5's), and use 9.2's chain-config replay for block #1's drop.
- Fixture cost: 70 `balance_block(` call sites across 15 test files; inventory them before ratifying E9-8 / E9-10 — an invalid fixture is fixed, never the code (DEC-393).
- Closes deferred-work 383 (D38), 415, 546, 948, 958, 971 (E9-8, E9-9); 490 by re-check, no code (8.2's DEC-438 / 442 judge it once every vote is known, which E9-9 guarantees); the FR50 half of 518; 372's 9.3 half (built 7.2, DEC-306); 421 and 514 per E9-7.
- DEC-509: out of scope except DEC-513's off-chain content.

### Story 9.4: Spacing-Driven Balance-Block Smoothing Emission (FR50 Trigger 2)

As a blockchain-module developer,
I want the mandatory FR50 trigger-2 spacing-driven smoothing emission (DEC-519) — a "pure bonus-pack" balance block gated by a spacing condition and the absence of any mandatory obligation,
So that balance blocks are pushed toward an even distribution across the window instead of the roughly-random spacing left by registration drop-out timing (FR50, Algorithm 16).

**Acceptance Criteria:**

**Given** the Story 9.3 bonus-pack machinery and an empty mandatory baseline
**When** trigger 2 is evaluated
**Then** trigger 2 is applicable **only** when (i) the active chain has reached steady-state length (`chain length == W`; disabled during the FR21 bootstrap-anchored growth phase) **and** (ii) no mandatory state-preservation obligation is pending on the next head block — i.e., FR50 trigger 1 is not firing, no FR49 chain-config replay is due, and no FR51 UTXO carry-forward is due.

**Given** the spacing formula
**When** the spacing condition is computed
**Then** with `N_active` = current registered-node count (the FR34 `max_node_id` watermark + 1), `K_max` = the maximum NodeInfo entries fitting one balance block (`block_size_limit` minus header overhead, divided and rounded down by `NODE_INFO_SIZE` = 48 / 112 / 64 B per scheme — the overhead is the block header plus the 8-byte balance-payload header, DEC-222, DEC-251; reconciled 2026-12-16), and `W` the window size, `expected_balance_block_spacing = ⌈W / ⌈N_active / K_max⌉⌉`, and `blocks_since_latest_balance_block = S_head − sequence_of_latest_balance_block_on_active_chain` (or `S_head − S_tail + 1` when no balance block is on the active chain) — the latest balance block inside the window `[S_tail, S_head]`: horizon blocks below `S_tail` keep the active-path flag (DEC-206; reconciled 2026-12-16).

**Given** the spacing threshold is exceeded
**When** `blocks_since_latest_balance_block > expected_balance_block_spacing` and the other conditions hold
**Then** the module schedules a balance-block emission at the head whose mandatory portion is **empty** and whose entire content is produced by the Story 9.3 canonical bonus-pack iterating registered nodes in ascending `seed_source_sequence` (oldest seed first), then ascending `node_id`, up to `block_size_limit` — so the block first consumes the near-tail balance block's entries and continues with progressively newer seed sources.

**Given** the smoothing effect
**When** the trigger-2 balance block is accepted
**Then** all affected nodes' `seed_source_sequence` updates to the new head's sequence, the consumed near-tail balance block — now serving as no node's current seed source — generates **no** replay obligation when it eventually drops, and balance blocks are thereby continuously pushed toward an even distribution (Algorithm 16 smoothing) rather than retaining registration-timing-driven spacing.

**Given** trigger 2 is operationally a "pure bonus-pack emission"
**When** it fires
**Then** it shares the **identical** canonical ordering, `block_size_limit` cutoff, NodeInfo snapshot semantics, and acceptance-time validation invariant as Story 9.3 — a deviating entry set is exact evidence of invalidity per FR5, so creator and validator reconstruct the same canonical block; trigger 2 adds a gating condition, not a second packing rule.

**Given** replay under AR16
**When** a fixed event sequence reaches the spacing threshold with no mandatory obligation pending
**Then** the trigger-2 firing decision and the resulting canonical balance block are reproducible against identical initial state (FR63).

*(Story 6.6 create-story, 2026-11-16.)* The Story 9.2 note on deviation-branch replay blocks applies here too.

*(Story 6.7 create-story, 2026-11-18; D8, Project Lead.)* Clean slots: every block at `s ≡ K − 1 (mod K)` must be clean (approval evidence, a type-5 fact block, or a transaction block with no registration and no UTXO output), with `K = ⌊H/2⌋` from `H = 6` and `K = H` below (`clean_slot_spacing`; DEC-502, DEC-506), and `K | W` (configuration check 21), so a slot drops a slot and never has a due replay (reconciled 2026-12-16). This story's smoothing never schedules a balance seed at a slot; the rule is enforced at intake by 6.7.

**Reconciliation notes (2026-12-16):**
- DEC-519 (amended by the Project Lead; supersedes the first draft): a balance block stands at `s` if and only if trigger 1 is due or trigger 2 holds at `s − 1`; trigger 2 is **mandatory** (any other block kind at such an `s` is invalid — the ACs' "optional" is void) and a **creation trigger** (the top creates the block at once, with an empty mempool too); never at a clean slot (the 6.7 note below), inside an open run (DEC-484 `RunContent`), while a mandatory replay is due, or while a twin fact block is due (the fact block goes first, DEC-506). Its grace arming follows O-054; PRD FR45's no-progress sentence counts it among pending obligations.
- DEC-543 / DEC-544 (Story 9.4 create-story, 2026-12-21): trigger 2 goes before a due twin fact block (condition (v) dropped; a fact block is invalid where trigger 2 holds and follows at the next position); trigger 2 is trigger 1's balance obligation derived from the position (`TailObligation::SeedSource` renamed `Balance`).
- Trigger 2 uses E9-8's single function (the canonical prefix); this story adds the predicate on both sides.
- The spacing formula matches PRD FR50 and Algorithm 16 (`N_active = max_node_id + 1`, strict `>`); with `N_active ≤ K_max` the spacing is `W` and trigger 2 never fires.
- No deferred-work items. DEC-509: in scope (FR47 grace, FR71 precedence) — model first on O-054's increment; measure the predicate's cost on 12.5's bench binary.

### Story 9.5: Zero-Input UTXO Carry-Forward (FR51)

> **Note (Story 7.6 code review, 2026-11-30; DEC-392):** until this story binds carry-forward amounts — and refuses a carry-forward in a block whose drop owes none — a creator can set the circulating currency after its block freely, so the next subgroup seed is grindable (the AR-013 vector DEC-192 closed). The Project Lead placed no 8.5 precondition on it: no working chain exists before Epic 9 lands. This story closes it.
> **Note (Story 7.6, 2026-11-30; DEC-384):** the circulating currency adds every zero-input carry-forward's outputs and removes the dropping block's unspent outputs, so the binding this story builds (FR51 (iii)) is what turns the net into the true burn (`k · custodian_fee` plus the discarded ≤-fee outputs). Re-run Story 7.6's equivalence test (`a_window_anchored_joiner_reads_the_founders_total`) with a bound carry-forward in the chain.

As a blockchain-module developer,
I want the FR51 zero-input UTXO carry-forward — emit a zero-input complex transaction reproducing the still-unspent outputs of a dropping transaction block, each reduced by the custodian fee, with the acceptance-time validation that defends against money-creation-from-nothing,
So that unspent UTXOs survive their originating block's drop from the window while the carry-forward residue self-clears over time (FR51).

**Acceptance Criteria:**

**Given** the Story 9.1 classification identifies a dropping tail block as a **transaction block with still-unspent UTXO outputs**
**When** the carry-forward obligation is raised
**Then** the module reads the block's available-UTXO bitfield (`BlockEntry.available_utxo`, AR3 `available_utxo.rs`, ADR-016 / Algorithm 12, DEC-132): every output whose bit is `1` is an unspent UTXO; it is carried forward when its amount exceeds the custodian fee, and the obligation exists only when one does (DEC-330; reconciled 2026-12-22), and the module schedules a **zero-input complex transaction** (`type=3`) at the head whose outputs correspond **exactly and exhaustively** to those unspent UTXOs of the **single** dropping tail block (one carry-forward transaction per dropping block, no coalescing across blocks).

**Given** the custodian-fee reduction and self-clearing property
**When** each unspent UTXO is carried forward
**Then** its amount is reduced by the configured custodian fee (AR14), and any UTXO whose amount is **at most** the custodian fee is **discarded** rather than carried forward (DEC-196; reconciled 2026-12-22); repeated carry-forward is therefore self-clearing — every preservation step strictly reduces each surviving UTXO, so carry-forward-only residue eventually disappears instead of accumulating forever.

**Given** the acceptance-time validation invariant (the defense against "money creation from nothing")
**When** a head block carrying a zero-input carry-forward transaction is accepted
**Then** the module verifies all of: (i) the head block's acceptance advances the tail by exactly one block; (ii) the dropping tail block is a transaction block (`payload_type=1`) carrying UTXO outputs; (iii) the multiset of `(address, amount + custodian_fee)` pairs in the carry-forward outputs is **byte-identical** to the multiset of `(address, amount)` unspent-UTXO pairs (`address` the 32-byte owner public key of a UTXO output, chain-types `UtxoOutputView::address`; reconciled 2026-12-16; order per E9-11) of that dropping block (derived from its available-UTXO bitfield in the FR34 cache); (iv) any unspent UTXO at most the custodian fee is omitted; (v) no output exists beyond those derived from the dropping block's unspent UTXOs; and (vi) the block holds no other zero-input complex transaction (DEC-520) — failure of any of (i)–(vi) is exact evidence of invalidity per FR5, rejected at block intake. (iii) compares sequences, not multisets: the dropping block's output order (DEC-520; reconciled 2026-12-22). (vi), UTXO-only outputs and the vote of 0 are Tier 1 checks in every phase (DEC-546, DEC-547).

**Given** the content-composition rule
**When** the carry-forward head block is assembled
**Then** it may additionally be filled with ordinary mempool transactions up to `block_size_limit` per the FR45 content-assembly priority, but it **shall not contain any registration transaction** (`type=2`) — a carry-forward transaction is itself `type=3`, so the FR6 / FR9 Tier-1 registration / complex mutual-exclusivity forbids mixing `type=2` and `type=3` content in one block.

**Given** the vote-credit exception
**When** FR37 step-(2) vote accumulation is applied
**Then** zero-input UTXO carry-forward transactions are **vote-neutral** — their `vote` field contributes no `vote_scale` credit regardless of its value — preventing the same originating vote intent from being counted multiple times as a UTXO output is repeatedly carried forward across the window.

**Given** the available-UTXO bitfield release
**When** the carry-forward transaction has been included in a head block and the dropping block leaves the window
**Then** the dropping block enters the verification horizon with its available-UTXO bits frozen — no later block may spend them (DEC-196 (b)), unchanged until a switch undoes the carrying block (DEC-384) — and they are released with the block when it leaves the horizon (DEC-206; reconciled 2026-12-16); the carried-forward outputs become ordinary unspent UTXOs of the new carrying block (tracked by its own bitfield).

**Given** replay under AR16
**When** a fixed event sequence drops a transaction block with unspent UTXOs
**Then** the unspent-output identification, the custodian-fee reduction / discard, the carry-forward output set, and the acceptance-time (i)–(vi) validation are reproducible against identical initial state (FR63).

**Given** the FR3 processing pass over a candidate
**When** the candidate holds the context this rule needs
**Then** the pass validates the FR51 carry-forward validity (1:1 mapping, custodian-fee deduction, below-fee discard) against the candidate's own forward-replayed projections, exactly as at a Ready head extension, and a violation is exact evidence (FR5); only an obligation whose dropping block precedes the candidate's earliest block is trusted (FR6, FR9). *(Added 2026-10-12, Project Lead decision.)*

**Given** a carry-forward output
**When** its amount is checked
**Then** the deduction equals `custodian_fee` (ID 23, literal or chain-info-bound) resolved at the carrying block's pre-state (DEC-330); where its chain-info read declines, the content check is skipped as the binding is (operating-model I-36; reconciled 2026-12-16). *(Added 2026-10-12, Project Lead decision.)*

**Given** a dropping transaction block's unspent outputs
**When** the carry-forward is built or validated
**Then** an output is carried only when its amount exceeds `custodian_fee`, as `amount − custodian_fee`; one at most the fee is discarded, and no zero-amount output is carried (DEC-196, closes OG-018). *(Added 2026-10-28, Project Lead decision.)*

*(Story 6.6 create-story, 2026-11-16.)* The Story 9.2 note on deviation-branch replay blocks applies here too.

*(Story 8.3 create-story, 2026-12-05; DEC-448.)* Owned here: FR45's size bound for a carry-forward block — the carry-forwards occupy fixed space and outputs, and the greedy fill (Story 8.3) starts from them (FR13's `Bound` already models `fixed` / `fixed_outputs`); Story 8.3 creates nothing while an obligation is due, and this story lifts that gate for the `Utxo` kind.

**Reconciliation notes (2026-12-16):**
- Built, verification-only: the obligation with DEC-330's fee read (`api/window.rs` `tail_judgement`), the kind binding, AC (i) (a block at `s ≥ W` drops `s − W`, `api/forward.rs` `dropped_by_extension`; corrected 2026-12-22: a zero-input complex transaction at `s < W`, or where the drop owes nothing, is **not** refused today — the binding's `None` row admits it, Story 9.5 F1, built here), the vote-neutral rule (`moonblokz-vote` `VoteEngine::credited`, apply and undo), Tier 1's registration / complex exclusion, DEC-308's empty refusal, DEC-196 (b), DEC-360's intake refusal, the FR36 (c) recognition (DEC-306), FR13's fixed-content `Bound`, the clean-slot argument, the FR52 no-op (no saturation path exists).
- Built here: content checks (iii)–(v) plus (vi) "at most one carry-forward per block", in stream order inside `tail_judgement`'s one read (DEC-520); the generator; the carry-forward part of `api/creation.rs` `fill_bound`; DEC-521's pacing (a carry-forward-bearing type-1 block is paced; drop `is_ordinary`; the creator makes a due carry-forward at the fill threshold, else at the creation interval, with an empty mempool too). As the last of the three generators it removes DEC-448's create-nothing branch: `creation_gate_open` then refuses only an obligation it could not compute; the creator reads served (`tail_obligation(d, true)`), so `None` is exact (deferred-work 875).
- Owns deferred-work 435 (closed by (iii)–(vi)), 552 (a UTXO reference into the horizon and its bit restored by a failed switch, with its fixtures), 1043 + 1051 (moot under DEC-521: the hold is intended), the Utxo half of DEC-513, the Utxo kind of 1058; re-checks 1066 (E9-2) with carry-forwards. 559 and 372's 9.5 half are closed (built 7.1 / 7.3 / 7.2).
- DEC-509: in scope — the carry-forward's creation instant arms the grace schedule (DEC-521, O-054's increment), and carry-forwards inside a run (DEC-513).
- Also owns deferred-work 650's Utxo half and 1132 (DEC-536's read cost, moot under DEC-548), missing from the triage (added 2026-12-22).

**Create-story decisions (2026-12-22, `moonblokz-model` #10):** DEC-546 (the zero-input shape at Tier 1, every phase), DEC-547 (the carry-forward's vote is 0), DEC-548 (a run's carry-forward block holds the carry-forward only and is not paced), DEC-549 (the opener's carry-forward arms grace in the run case), DEC-550 (support's Utxo half by the active block at `p`), DEC-551 (clean slots every `K = ⌊H/4⌋` from `H = 12`, default `W` 504, capacity 504 / 604; O-057 for the residual).

### Story 9.6: Capacity-Pressure Side-Branch Eviction (FR57)

As a blockchain-module developer,
I want the FR57 capacity-pressure eviction policy — evict exactly one side branch in a total deterministic priority order when durable storage or the bounded block-tree is full and a newly admitted block has no slot,
So that capacity pressure is always resolved by a single deterministic eviction that never touches the active chain (FR57).

**Acceptance Criteria:**

**Given** durable storage or the bounded block-tree (the Epic 4 Story 4.1 `BlockTable`, capacity `MAX_BLOCKS`) is at configured capacity
**When** a newly admitted block would have no available slot
**Then** the module frees space by evicting **a single side branch**, and **never** removes a block whose `is_on_active_chain` flag is set — the window and the verification horizon (DEC-206; PRD FR57 names both; reconciled 2026-12-16).

**Given** the deterministic eviction priority
**When** the branch to evict is chosen
**Then** the branch whose tip has the **lowest cumulative branch value** (FR21, the Epic 6 Story 6.1 `branch_value`) is evicted first, with ties broken by **lowest tip sequence**, then **lowest tip creator node id**, then **lowest tip block hash interpreted as a big-endian unsigned integer** — a total order yielding one canonical eviction choice.

**Given** the chosen side-branch tip
**When** eviction proceeds
**Then** eviction walks **backward from the tip toward the nearest shared ancestor** that must remain because it is also part of another retained branch or the active chain; blocks below that ancestor are not removed.

**Given** the single-eviction-per-pressure-event guarantee
**When** an eviction event completes
**Then** since every branch eviction removes at least one block (the tip itself) and the pressure was caused by exactly one incoming block needing a slot, **exactly one** branch eviction always resolves the immediate pressure.

**Given** the branch-bookkeeping structures (tip list, ancestor mapping, capacity counters — the Epic 4 Story 4.4 `chain_heads` bookkeeping)
**When** an eviction event completes
**Then** the bookkeeping is **refreshed before the next intake event**, so the next capacity-pressure evaluation operates on consistent tip / ancestor / counter state.

**Given** replay under AR16
**When** a fixed admission sequence drives the block-tree to capacity
**Then** the eviction choice, the backward-walk extent, and the refreshed bookkeeping are reproducible against identical initial state (FR63).

*(Story 6.14 create-story, 2026-11-09; DEC-206.)* Eviction must never remove a flagged block — one in the window or in the verification horizon below it. From Story 6.14 horizon blocks keep `is_on_active_chain` but lie below the Story 9.1 window indices, so the active-chain guard above must test the flag, not the window.

*(Story 6.12 create-story, 2026-11-20; DEC-274.)* Add FR57's own-block exemption to the ACs above: eviction never removes the local node's own blocks above `S_tail` (FR70, `creator == local_node_id`, a header read per candidate). FR19 eviction and FR58 reclamation need no exemption: whole-branch eviction stops at a shared or active ancestor, so the parent of a deleted own block never remains a tip, and a reclaimed parent lies outside the switch bound.

*(Story 9.8, 2026-12-13.)* The formal-model story 9.8 runs before this one; its decisions on eviction against lazy deletion, the head marks and the own-block exemption amend the ACs above at create-story (the hold and the round are removed, DEC-503; reconciled 2026-12-16).

*(Story 8.7 create-story, 2026-12-15; DEC-503.)* The FR70 hold and the FR71 twin round are removed: twins are ordinary siblings decided by FR21, and a conflict leaves only a penalty-only fact block on chain. Eviction meets twins only as ordinary side branches; the hold and round interactions above are moot.

*(Moved from Story 9.7 by DEC-522, 2026-12-19; amends DEC-188's Connected order.)*

**Given** a full `chain_heads` table (FR19) or a full block table (FR57) in ready state
**When** a branch must be evicted
**Then** one victim order serves both: a Stored head goes before any Connected one — among Stored the head farthest from `S_head` (ties: lowest `head_block_id`), among Connected FR57's order on the kept branch value (lowest value, then lowest tip sequence, lowest tip creator, lowest tip hash); collecting keeps the lowest-`head_sequence` rule; `evict_one`'s guards stay, FR57 adds DEC-274's own-block exemption, and with nothing evictable the block stays `Unstorable` (DEC-522, AR-009).

**Reconciliation notes (2026-12-16):**
- Today a full `BlockTable` (`BlockTable::next_free_index` → `None`, one index for RAM and storage) refuses the block as `Rejected(Unstorable)` with no eviction (`api/admission.rs` `admit_resolved`); only FR19's `chain_heads.rs` `evict_one` exists (whole-branch walk stopping at shared and flagged blocks).
- DEC-522: one Ready victim order for both triggers; DEC-188's AC moves here from 9.7 (amended AC below) (Stored first, farthest from `S_head`; then Connected by FR57's order; Collecting lowest `head_sequence`); the DEC-274 own-block exemption; no evictable branch → `Unstorable`. 9.8's model decisions amend this at create-story (DEC-523).
- Owns deferred-work 359 (D14), 362 (D17, a 9.8 model question first), 469 (Stored heads have no branch value), 718 (DEC-274), 108 (its "`TableFull` effectively unreachable" is stale: side branches and fragments can fill `MAX_BLOCKS` without filling `chain_heads` — argued, to be pinned by a test).
- DEC-509: in scope (FR57, FR21); every decision re-runs 9.8's instances.
- *(Story 9.8 D2, 2026-12-22.)* **First task: the restart rebuild's reference counts.** `ChainHeadsTable::rebuild_from_blocks` evicts before `head_ref_count` is computed, so a restart with more than `MAX_BRANCH_COUNT` tips deletes shared ancestors (Story 9.8 F1). Compute the counts before the loop; regression test: more tips than head slots, every shared ancestor retained. The victim a restart picks (Story 9.8 F2) follows 9.8's Q6: the part that needs no head mark is built here, the rest in 9.9.

*(Story 9.8 dev-story, 2026-12-22: Q1–Q7 ratified on the model's results. Where an AC above differs, these hold.)*

*(Amended by the 9.8 code review, 2026-12-22: DEC-559, DEC-560 amended, DEC-562..DEC-565 new.)*

| Rule | Ready | Collecting | Restart |
|---|---|---|---|
| Order | Stored first, farthest from `S_head`; then Connected by FR57 (DEC-522); a stored child of the active head ranks as Connected (DEC-562) | lowest `head_sequence` | lowest `head_sequence` |
| Own block above `S_tail` | exempt (DEC-554, DEC-557), but for DEC-558 | last of all, for a slot only; for a head entry the arriving block is refused (DEC-563) | last; the bound is hard (DEC-563) |
| Parent's branch of the arriving block | never (DEC-555) | never (DEC-555) | – |
| How much goes | block table: a Stored branch's tip only (DEC-560), a Connected branch down to a shared or own block; `chain_heads`: the whole unshared branch | the whole unshared branch; foreign blocks above an own one before the own branch | the whole unshared branch |
| FR2's pick (9.6) and one marked top branch over a matured chain (9.9) | – | never (DEC-559) | never (DEC-559) |

**Given** a branch that holds an own block above `S_tail`, in Ready (Q1, Q4; amends DEC-274, DEC-522)
**When** a victim is chosen at **either** table
**Then** the own block stays. An own block is recognised by its header's creator (`BlockEntry` holds none): candidates are taken in victim order and read until the first valid one, and a failed read counts as own; measure the reads. At the block table the eviction trims the branch down to its topmost own block. At `chain_heads` a branch is a victim only when the blocks no other tip shares hold no own block, so with several forks on one own block all but the last can go.

**Given** an arriving block that needs a slot or a head entry (Q2)
**When** a victim is chosen
**Then** the branch that holds its parent is never the victim, and its resolved parent index stays valid (F8: `admit_resolved` gets the index before `next_free_index`); a branch that waits for it — a Stored entry whose missing-parent hash is the block's — is not an ordinary victim. The parent's branch is the one whose eviction would delete the parent; a branch that only shares ancestors with it may go.

**Given** an orphan and no other Stored branch that can go (Q3)
**When** a slot or a head entry is needed
**Then** a Connected side branch goes, as DEC-522 says; the erosion is AR-009's residual.

**Given** a full block table without an ordinary victim (Q5, Q7)
**When** a block arrives
**Then** in this order: the branch that waits for it gives up its **tip block** (never an own block); if the block extends the active head, the own branch that forks lowest goes (a Stored one counts from its lowest held block; ties: lowest tip sequence, then lowest tip hash; one that waits for the block last of all); otherwise the block is refused and nothing changes. None of this applies at `chain_heads` or outside Ready.

**Given** a rival chain requested backwards into a full block table (RD2)
**When** a new block of the rival arrives, an orphan because the tip above the fragment was given up
**Then** the fragment loses one block, not the whole fragment (the model's `growingRivalTest`).

**Given** a stored child of the active head that holds the head's `chain_heads` entry (FR9 pacing; DEC-562)
**When** a victim is chosen, or a second extension arrives
**Then** the child ranks as Connected with the active branch's value; if it goes and the active head is left childless, the entry returns to the active head; the second extension needs an entry of its own. Code tests: the model promotes such a child at once.

**Given** a block that needs a slot and a head entry (DEC-564)
**When** one of the two victims is missing
**Then** the block is refused before anything is deleted or saved. The eviction may come before the block's judgement: an invalid block costs at most one victim per filling of the table.

**Given** an eviction
**When** blocks go or a branch loses its tip
**Then** every index that names a freed slot is cleared as the other deletion paths do (`tentative_config_block_idx` with its configuration, `release_seed_source`, DEC-516), and a trimmed branch's entry moves to its new tip with the trimmed blocks' values subtracted from `branch_value`; a test each.

**Given** more tips than `MAX_BRANCH_COUNT` at a restart, or an eviction in Collecting (Q6; own branches per DEC-563)
**When** a victim is chosen
**Then** the branch FR2 would pick is never the victim; of the others the lowest `head_sequence` goes, branches with an own block last. FR2's pick is computed before `chain_heads` is bounded. The head marks' part, and the kept marked top branch, are Story 9.9's.

**Given** the reference profile (Q7; amends DEC-551)
**When** this story is built
**Then** `MAX_BLOCKS` is `W + 3·H` = 654 and the RP2040 storage region holds 654 slots (330 pages, 1 320 KB; code 728 KB); configuration check 16 stays `W + 2·H ≤ MAX_BLOCKS`; RAM, stack and image size are measured per scheme.

**Given** a reverse arrival into a full `chain_heads` (D17, F9)
**When** the arriving parent merges into the head that waited for it
**Then** tips are counted after the merge, so no head is evicted.

*Note (F8), decided (DEC-564):* the slot may be taken before the block's verdict; the model has only valid blocks.

*(Story 9.6 create-story, 2026-12-22 / 23: D1–D5 ratified. Where an AC above differs, these hold.)* A block that needs a slot and a head entry causes one eviction, not two (DEC-566); an evicted tentative configuration is replaced from another retained chain-config block (DEC-567); the active head's only child branch goes for a head entry only to another child of that head (DEC-568); FR2's pick is taken from the block tree (DEC-569); a branch that reaches the active chain ranks as Connected before its tip is judged (DEC-570). `release_seed_source` is not owed by an eviction: it never deletes an active-chain or horizon block.

### Story 9.7: Chain-Switch Retry and FR58 Residuals (FR22, FR58)

*(Retitled 2026-12-19, DEC-524: formerly "Verification Horizon & Bounded Chain-Switch Depth (FR58)"; the bound and the reclamation are built (6.3, 6.14), the head marks and the conformance tests moved to Story 9.9, DEC-188 to Story 9.6.)*

As a blockchain-module developer,
I want the FR58 switch bound verified as built, the DEC-193 switch retry inside one admission, and the remaining FR58 residuals closed,
So that every chain switch is validated in place against the node's own verified state, a failed switch tries the next admissible head, and no ready-state path reconstructs a chain from a window-anchored pass (FR58, DEC-159, DEC-160).

**Acceptance Criteria:**

*(Moved to Story 6.14 by DEC-204, 2026-10-29: the ID 30 configuration and acceptance checks, and the horizon retention `R = H`.)*

**Given** a candidate side branch with divergence point `D`
**When** FR22 decides to switch toward it
**Then** the switch runs only if `D ≥ S_head − H + 1` against the node's own active head, through the Story 6.3 in-place walk with FR9 Tier-3 forward replay (the `D − W` reference lies in the window or the horizon); a candidate beyond the bound is never switched to, and there is no ready → processing path.

**Given** a side branch whose divergence point leaves the bound (`D ≤ S_head − H`), or a Stored fragment whose missing parent lies at `q ≤ S_head − H − 1` (DEC-161) *(the Story 9.1 tail-advance deletion of branches forked at the dropped block stays as built — DEC-125; its `q ≤ S_tail` fragment criterion — DEC-126 — is replaced)*
**When** Ready entry, a head extension or a chain switch puts it out of range
**Then** the module deletes it whole in that step (FR58 stale reclamation), without waiting for FR57 capacity pressure, and emits the FR64 reclamation record.

**Given** replay under AR16
**When** a fixed sequence presents in-bound, out-of-bound and stale chain-switch candidates
**Then** the bound decision, the in-place switch, and the reclamation are reproducible against identical initial state (FR63).

*(Moved to Story 6.14 by DEC-204, 2026-10-29: the `W + H` window-anchored readiness and its FR3 vote seeding, DEC-177.)*

*(Story 6.2 create-story, 2026-10-20)* D56 / O-013 (Ready on a short config-bearing chain while a higher window-anchored segment exists) is not reachable through FR22 and is owned here (DEC-158); the ruling also weighs AR-014. Because blocks below `S_tail` are retained (`R = H`, Story 6.14 since DEC-204), the 6.2 admissibility predicate is revisited there (DEC-154).

*(Rescoped 2026-10-22, DEC-159 / DEC-160 / DEC-161)* The deep zone, its two-part trigger and its fallback passes are removed; Stored fragments follow the switch bound too; the configured `H` replaces the Story 6.3 seam (DEC-166) and retaining the horizon ends the AR-018 interim (both moved to Story 6.14 by DEC-204, which also withdrew the interim trust), and the DEC-167 residual — a joiner on the losing tip of a fork with `A < C` — is revisited here; `H` is chain configuration instead of a node-level value, and the configuration-module work for ID 30 belongs to this story.

*(DEC-188's eviction AC moved to Story 9.6 by DEC-522, 2026-12-19, with the Connected order amended to FR57's.)*

**Given** one admission that connects several heads, the best of which outranks the active head
**When** the FR23 switch toward it fails at Tier 3 and the original chain is restored
**Then** the best admissible valued side head in `chain_heads` that still outranks the active head is tried, and so on until a switch succeeds or none remains (DEC-574, amends DEC-193, which named only the admission's other heads). *(Added 2026-10-28, amended 2026-12-23, Project Lead decisions.)*

*(Story 6.14 create-story, 2026-11-09; DEC-208, DEC-209, DEC-211.)* The reclamation AC above — side branches out of the bound and Stored fragments, now at `q ≤ S_head − H` — and DEC-161 move to Story 6.14 (DEC-208), with the intake discard `S_new ≤ S_head − H`; DEC-125's window-drop deletion and DEC-126 are superseded. The DEC-154 revisit is closed: admissibility is unchanged (DEC-209). The DEC-167 residual is gone, because `C` is withdrawn (DEC-211). This story keeps DEC-188, DEC-193 and D56 / O-013.

*(The head-mark AC and the conformance AC moved to Story 9.9 by DEC-524, 2026-12-19.)*

**Reconciliation notes (2026-12-16):**
- Built, verification-only: the switch bound AC (`reconciliation.rs` `switch_admitted`, `api/switch.rs` `in_place_switch_allowed`, intake `BelowBound`; tests `the_admission_rule_follows_bound_and_retention`, `ready_intake_refuses_blocks_outside_the_switch_bound`). The reclamation AC moved to Story 6.14 (DEC-208, built; tests `ready_entry_reclaims_a_deep_fork`, `snake_extension_reclaims_fragments_that_can_never_connect`); its FR64 record is Story 11.2's (deferred-work 542). The "configured `H`", the DEC-167 residual and the DEC-154 revisit are done or gone (DEC-204, DEC-211, DEC-209).
- DEC-524 (ratified): retitle "Chain-Switch Retry and FR58 Residuals (FR22, FR58)" and move the head-mark AC and the conformance AC to a new Story 9.9 "Durable Head Marks at Restart and Model Conformance (FR59, FR2; AR-030)", which also owns DEC-320 (E9-16) and D40's frame re-check on the new FR3-fail call site; the conformance runs use the hold-free restart instances (E9-14 AC0), not `blocktreeMarked`'s twin scenarios, which assert the hold DEC-503 removed (`blocktreeFallbackKeep` / `blocktreeDecay` have no twins). DEC-188's AC moves to 9.6 (E9-13).
- Keeps: DEC-193 (not built: `compare_and_switch` retries only after `RestoreFailed`, `connect_side_branches` hands over its best head only) with deferred-work 527 (`SwitchOutcome`), 535 (an inconsistent table retried at every trigger), 674 (`reentry_due` on the continuation loop and the switch walk), 677, 667 N27 / N29b; AR-027 / DEC-286 — closed by DEC-526 with no code: record the unreachability enumeration and the risk-register rating (deferred-work 711, 712); D56 / O-013 — closed by DEC-527 with no code (401, 487); 975 — closed by proof (E9-19): a run opens at a deviation block at `p` and the approval evidence block `E` closes it; an `E` in `[a, a + H)` closing a run opened below the anchor is never undone, since a switch's common ancestor is `≥ S_head − H ≥ a + W − 1 ≥ a + H > E`; add a one-line comment at `api/evidence.rs` `run_before`; D50 (395).
- DEC-509: in scope (FR22, FR58); a DEC-193 retry increment in `blocktree.qnt` before its decisions.

### Story 9.8: Formal Model — Capacity-Pressure Eviction (FR57)

*(Added by the Project Lead, 2026-12-13. Runs after 9.5 and before 9.6: its findings shape 9.6's create-story, as the twin round's did 8.6's. ACs rewritten 2026-12-19 by DEC-523; the original ACs asked about the FR70 hold and the FR71 round, which DEC-503 removed.)*

As the Project Lead,
I want FR57's capacity-pressure eviction added to the formal model (`moonblokz-model`, DEC-466) and checked against every property the model holds,
So that any interaction between eviction, lazy deletion, the node's own blocks and the head marks is found and decided before Story 9.6 builds it.

**Why the model must change first (DEC-523).** Story 9.6 builds eviction: with the block table or the `chain_heads` table full, the node deletes a side branch to make room, in DEC-522's order. DEC-509 requires that rule to be tried in the model first. `blocktree.qnt` models one node's block tree — arrivals in any order, extensions and switches, the reclamation beyond the switch bound, crashes and restarts over head marks, `final` reports — but it cannot check eviction as it stands:
- it still runs the twin hold and the approval round DEC-503 removed: every instance but the calibration `blocktreeMarkedNoHold` imports `HOLD = true`, and `safety` contains `twinHold`, so a result would describe a protocol the code no longer runs;
- nothing ever fills: `MAX_BLOCKS` only bounds the blocks ever created, so the in-memory tree never needs an eviction;
- it has no notion of the node's own blocks, so DEC-274's exemption — evicting an own block lets the node sign a second child of the same parent, a self-twin — cannot be checked.

**Acceptance Criteria:**

**Given** `blocktree.qnt` (AC0, the hold-free baseline)
**When** the hold and the round are retired
**Then** `safety := localFinality ∧ restartKeepsWeight ∧ finalNeverDisputed`, the last in DEC-508's form; `twinHold`, `unapprovedBounded`, `approvalLiftsHold` and the round instances are removed; the restart instances (`blocktreeMarked`, `blocktreeFallbackKeep`, `blocktreeDecay`) re-run hold-free and become Story 9.9's conformance base.

**Given** the baseline (AC1, capacity and eviction)
**When** a slot `CAPACITY` below the ever-created bound, an `evict` action and a `LOCAL` creator are added
**Then** `evict` removes exactly one whole side branch in DEC-522's order (Ready: Stored heads first, farthest from `S_head`; then Connected by FR57's order on the branch value; Collecting: lowest `head_sequence`), switchable to FR57's order as written so the difference is visible; it walks back from the tip to the nearest ancestor another retained branch or the active chain still needs, never removes the active path, the window or the horizon (DEC-206), nor a `LOCAL` block above `S_tail` (DEC-274); an evicted slot keeps its bytes until reused, as the model's lazy deletion does.

**Given** the extended model (AC2, properties and scenarios)
**When** `safety`, `markedTopIsHead`, `evictKeepsActivePath`, `evictKeepsOwn` and `singleEvictionAdmits` (one eviction makes room whenever an evictable branch exists) are checked by random simulation, at least 2 seeds × 3000 runs per instance
**Then** a scenario test pins each of: a branch the restart re-admits from a freed slot (AR-030); a marked block; an exempt own branch that ranks lowest; an incoming block that extends the victim's branch; reverse arrival into a full table (D17); one of two twin siblings evicted before a restart.

**Given** a violated property
**When** the story closes
**Then** each violation is either fixed by a Project Lead decision (decision register, with the reasoning and the rejected alternatives) or accepted as a stated residual (security model §3), Story 9.6's ACs are amended to match, and the model PR (`moonblokz-model`) and the decision PR (`moonblokz-info`) are merged.

*Scope: `moonblokz-model` only; node-local (eviction is one node's decision), so the multi-node `lifecycle.qnt` is not extended here.*

### Story 9.9: Durable Head Marks at Restart and Model Conformance (FR59, FR2; AR-030)

*(Added 2026-12-19 by DEC-524, split from Story 9.7; owns DEC-320 by DEC-525. Runs after 9.7. Model first (DEC-509): the hold-free restart instances (DEC-523 AC0) and a release-and-re-fetch action.)*

As a blockchain-module developer,
I want every block that becomes the active head durably marked, the restart to resume from the marked top, a slot that fails its integrity check released and re-fetched, and the module checked step by step against the formal model's restart traces,
So that a restart never resumes on a lighter branch or rewinds a `final` block (AR-030), a corrupt slot never stalls the node, and the restart logic is proven against the model (FR59, FR2).

**Acceptance Criteria:**

*(Added by DEC-467 and DEC-469, 2026-12-12: the restart's head marks, AR-030; amended by DEC-485 and DEC-486, 2026-12-13.)*

**Given** a block that becomes the active head (a head extension, a switch, a fragment's promotion, a pacing release, a Ready entry)
**When** the call that moved the head returns
**Then** the block's head mark is durable: written by one program-only write at the end of the call (DEC-582), in the seven upper bits of the slot's flag byte (outside the slot hash, read as marked when at least four of the seven are zero, DEC-486, DEC-581); and at every FR2 evaluation in Collecting, the restart's first, whose marked top (the highest marked sequence) is at least `W − 1`, every block known to leave the marked chain below the block `H` below the marked top is no candidate (a rebuild drops it; a block whose fork a gap hides stays, DEC-588) for FR2, which takes the FR21-best head with a tip at least the marked top — so a restart never resumes on a branch Ready did not adopt or had reclaimed (AR-030); a failed switch restore (DEC-205) keeps the marks and its re-entry applies the same head-mark rule to the retained tree (DEC-485); and a failed FR3 pass whose deletion takes a marked block rewrites every marked slot it can without its mark before the next Ready entry (DEC-589), any other failed pass none (DEC-469, DEC-583).

*(Added by the Project Lead, 2026-12-13: conformance tests against the formal model.)*

**Given** the formal model's restart traces (`moonblokz-model`: the scenario tests of `blocktreeMarked`, `blocktreeFallbackKeep` and `blocktreeDecay` — AR-029, a heavier but shorter branch, a branch re-admitted from a freed slot, a failed switch restore, a failed FR3 pass with a crash between two mark rewrites, a lost mark — and a fixed corpus of random ITF traces from `quint run --out-itf`)
**When** each trace is replayed against the module — abstract blocks mapped to signed test blocks, a crash as dropping all in-memory state and restarting over the same storage, a failed restore and a failed FR3 pass as injected storage faults, a lost mark as a corrupted mark byte
**Then** after every step the module's active head, its marked blocks and its retained blocks match the model's state, and so do the blocks the model counts as `final` (blocks `H` deep on a matured chain, before Story 10.1 reports them) — for the named scenarios through the whole module with real blocks at `W = 6`, `H = 3`; the random traces, which have no valid blocks, drive the restart's choice only, the retained tree and the pick (DEC-585); the mapping from model terms to test fixtures is written down once; the traces run under `cargo test` as a gate; and a mismatch is a module defect or a model defect, decided before the story closes. Story 11.4's replay harness may generalize this harness later.

*(DEC-523, 2026-12-19: the conformance traces are the hold-free restart instances of Story 9.8's AC0; `blocktreeMarked`'s twin scenarios asserted the hold DEC-503 removed and are not used.)*

**Given** a chain whose marked top is at least `W − 1`, and more tips than `MAX_BRANCH_COUNT` at a restart, or an eviction in Collecting (DEC-559, amended by the Story 9.8 code review, 2026-12-22)
**When** a victim is chosen
**Then** besides FR2's pick (built in 9.6) one branch with a block marked at the marked top is never the victim — the best of them by the FR21 order (DEC-586, amends DEC-559) — so the marked top cannot fall and no `final` block is lost; at a restart the branches the marks exclude go before the bound is applied. Conformance traces: the model's `markLostTest` (`evictHeads`, `evictHeadsH3`, `evictHeadsCollect`) and `passFailsTest`. Without the maturity condition the kept entry can cost an own branch.

**Given** a slot whose read fails its integrity check (`StorageError::IntegrityFailure`) at any read site — the FR3 pass, the continuation, a side walk, the UTXO resolver, the tail pre-read
**When** the read fails
**Then** at the end of the call — for a query or the genesis call, of the next state-changing one (DEC-588) — the slot is released (lazy delete), its children stay as fragments, and the block is fetched again through parent recovery and the mesh (DEC-320); a block of the active chain sends the node to Collecting in the same call, where the remaining marks bind FR2, the next tick re-enters if FR2 has a pick (DEC-587), and the node's earlier `final` confirmations carry no guarantee; any other block leaves it Ready (DEC-584, checked in `blocktree.qnt` first, DEC-525); tests release an active-chain seed-source slot and one with unspent outputs.

**Given** the FR5 delete-set buffer and the new FR3-fail call site of the mark rewrite (DEC-469)
**When** the frames are measured
**Then** the delete-set buffer does not share a frame with `marked` (deferred-work D40), and the node ELF's deepest task poll is reported per scheme.

*(Story 9.7 create-story, 2026-12-23; for this story's create-story.)* DEC-469 must not rewrite the marks when the FR3 pass fails on an invalid block of a branch that was never active. A heavier branch that failed its chain switch is deleted, but its bytes stay in the store; a restart re-admits it, the head-mark rule can pick it, and the pass fails. The old chain is intact, so FR2 has to pick again with the marks kept; rewriting them loses a `final` block (`moonblokz-model` `retryRestartClear` against `retryAll`, `invalidRivalTest`).

*Scope: `moonblokz-storage` (the mark write in `StorageTrait`, both backends), `moonblokz-blockchain`, `moonblokz-node-runtime` / `moonblokz-node-rp2040` if the boot path needs it, the conformance harness. Closes deferred-work 461, 462, 473, 541, 547, 676, 880, 896 (DEC-525).*

## Epic 10: Local Query Surface & External Transaction Creation

Expose the blockchain module's read and local-write surfaces to the application that runs on the node, turning the internally-correct chain engine into something a caller can actually inspect and write to. This epic owns the **caller-facing boundary**: the FR40 transaction-state query, the FR41 node-balance and address-UTXO value queries, the FR42 ready-state-gated block-retrieval query, the FR43 top-mempool-items replenishment exchange that the radio layer drives, and the FR55 dedicated local transaction-creation surface that accepts a fully-assembled, caller-signed transaction. It is the requirement set that lets a node application ask "what happened to my transaction, what is this node's balance, give me that block" and submit its own signed transactions — without the module ever mutating or signing anything on the caller's behalf.

Scope discipline — five layering facts keep this epic consistent with what came before. (1) **Queries are read-only and carry no `NextCall`.** Per the AR4 single-outcome scheduling-pull pattern, the four read queries (FR40 / FR41 / FR42 / FR43) return either a borrowed view into existing storage or a small fixed-size value outcome and produce **no** scheduling side-effect — they never mutate chain, mempool, or scheduler state, never advance a deadline, and never emit a `NextCall`. This is the architectural distinction from the FR10 / FR14 intake path and the FR45 / FR46 creation/tick path, both of which carry outcomes *and* a `NextCall`. The `queries.rs` module (AR8) is stateless and reads the FR18 block table, the FR34 `node_info` SoA projections, and the ADR-016 available-UTXO bitfield without taking any write path. (2) **No new projections — queries read what Epics 4–9 already maintain.** FR40 reads the active chain (Epic 4 block-tree / Epic 5 active-chain head) plus the mempool index (Epic 2); FR41 reads the FR34 balance / accumulated-vote projections and the available-UTXO bitfield (Epic 7); FR42 reads the FR18 `BlockTable` and returns the chain-types `Block` struct (Epic 1 FR61); FR43 delegates to the `moonblokz-mempool` `top_n_for_exchange(n)` priority iterator over stored admission-time fees (Epic 2). This epic introduces **no** derived state of its own — it is a thin, stateless projection surface over state owned upstream. (3) **FR55 is a thin local wrapper over FR14 intake — it constructs and signs nothing.** The local transaction-creation surface accepts the already-assembled, already-signed chain-types transaction struct and runs it through the **same** FR14 / FR10 readiness / structural / semantic validation (Epic 7 Story 7.3) — same vote-target validity, no-self-vote, uniqueness, anchor-window, UTXO-window, and signature checks. The module does **not** construct the transaction, fill any field, mutate the `vote` field, or consult the external `scoring_module`; every such resolution happens in the caller before the signed transaction arrives. FR55 only re-shapes FR14's outcomes into the three top-level Created / Held(reason) / Rejected(reason) results and inserts on accept. (4) **Ready-state gating is uniform but expressed per-FR.** FR42 and FR43 are available **only** in ready state and return a not-ready outcome in collecting / processing (per FR1); FR40 and FR41 resolve against the current authoritative active chain, which exists only once the module has reached ready. The gating reuses the Epic 5 lifecycle-phase state (FR1) — this epic adds no new lifecycle concept, only the not-ready outcome shaping at each surface. (5) **Determinism splits cleanly: chain-derived reads are reproducible, FR43 is deliberately not.** FR40's `Confirmed` outcome (and its FR53-modular depth), FR41's balance / UTXO projections, and FR42's block retrieval are **deterministic** functions of the active chain — reproducible across nodes and replays (FR63 / NFR25; NFR cite reconciled 2026-11-25). FR40's `In-mempool` vs `Unknown` distinction is **best-effort** (mempool content legitimately diverges under FR33), and FR43's final transaction pick is **deliberately different on every node** (it spreads propagation across the network, analogous to FR33), drawn from the node's own seeded `exchange` stream (DEC-377), so each node replays from its own seed *(reconciled 2026-12-23)* — only FR43's CRC32 exclusion-set computation is deterministic. Like Epic 7's FR13 / FR33 and unlike the fully-deterministic Epics 8 and 9, this epic reintroduces a controlled non-deterministic path (FR43); a test passes a known node seed (NFR26); divergence between nodes is the intended behavior.

*FRs covered: FR40, FR41, FR42, FR43, FR55. Relevant ARs: AR3 (module decomposition — `queries.rs` for the FR40–FR43 read surface reading `blocks.rs` / `node_info.rs` / `available_utxo.rs` and the mempool crate, `api.rs` for the FR55 local transaction-creation entry delegating to `intake.rs` for the shared FR14 validation), AR4 (read-only queries carry no `NextCall`; FR55 routes through the FR14 intake outcome path), AR8 (the 15+1 internal modules — `queries.rs` is stateless), AR9 (const-generics — `W` bounds the FR40 / FR41 depth and, with the horizon `H` (DEC-611), the FR42 range, `AVAILABLE_UTXO_BYTES · 8` per block over the window bounds the FR41 address-UTXO list *(reconciled 2026-12-23)*, `block_size_limit` frames the FR43 no-size-fit rule), AR11 (PRNG — FR43 draws from the seeded `exchange` stream, DEC-377 *(reconciled 2026-12-23)*), AR13 (`CryptoTrait` — FR55 verifies the caller-supplied signature through the same path as FR14; it never signs, and the read queries never touch crypto), AR14 (`ChainConfigTrait` — FR41 address-UTXO amounts reflect the FR51 custodian-fee reduction sourced via config), AR16 (std-host harness drives every query and the FR55 surface; a known node seed makes FR43 reproducible). Relevant NFRs: NFR1 (bounded memory — queries return borrowed views / fixed-size value outcomes, no allocation), NFR5 (FR55-created transactions enter the mempool through the same path as FR14 radio intake), NFR25 (FR40 `Confirmed` / FR41 / FR42 reads are deterministic — NFR cite reconciled 2026-11-25, NFR18 is mempool capacity pressure; FR43's final pick is the single deliberate non-deterministic surface — FR63).*

#### Epic-start reconciliation (2026-12-23)

Run per DEC-119 and the Epic 9 retrospective §6, before 10.1's create-story. The five stories were checked against FR1, FR40–FR43 and FR55, the decision register (through DEC-595 / O-057), the operating model, the architecture (§3.1, §6) and the source on `main`: blockchain `8c98b37`, mempool `6eed51a`, chain-types `04d4e08`, storage `a41b204`, node-runtime `80ffc3b`, vote `e843d0a`, info `64d7f0b`. Stale citations are corrected inline ("reconciled 2026-12-23"). Where a note below a story and an AC disagree, the note wins once its decision is ratified.

**What the source shows.**
- **Built:** the not-ready gates of `query_balance`, `query_block_by_hash`, `query_block_by_sequence`, `query_transaction_state` and `submit_local_transaction` (`api/calls.rs`; the bodies are `todo!()`). FR55's validation and admission exist as `classify_and_admit` (`api/transaction_intake.rs`). The twin predicate is `twin_of` (`api/switch.rs`). FR43's request side is built (`replenishment_snapshot`, DEC-461).
- **Not built:** every Ready answer, the address-UTXO query, the FR43 responder, its `exchange` stream and its rate limit. `queries.rs` holds only a doc comment.
- **No block is held in RAM.** `StorageTrait::read_block_into` fills a caller's 2015 B buffer, so the ACs' "borrowed view into existing storage" cannot be built for FR42; the stubs' `BlockView<'_>` return type cannot either.
- **Measured (Story 12.3, DEC-421):** one block read costs 1.7 / 2.3 / 1.8 ms (Schnorr / `bls-min-sig` / `bls-min-pk`), a scan of about 500 blocks 0.86 / 1.12 / 0.90 s; one signature check about 0.24 / 13.4 / 14.2 s.
- **`top_n_for_exchange` has no production caller**, and FR43's uniform pick needs no ranking.
- **Architecture §3.1 lists `is_block_known`, `is_transaction_known` and `snake_chain_tail_sequence`,** which do not exist. Their only possible consumer is the radio mapping: Story 12.6 builds them or removes them from the list.

**Model scope (DEC-509):** none of the five stories changes a rule of the formal model; 10.1 only reads the results of FR58 and FR70. Story 10.1 still carries a model increment: the two simplifications left by Story 9.4 (E10-10), about rules already built.

**Order:** unchanged, 10.1 → 10.2 → 10.3 → 10.4 → 10.5.

**Decisions — all ten RATIFIED by the Project Lead, 2026-12-23**, registered as DEC-596 (E10-1) to DEC-605 (E10-10) in the same order. Each was checked against system-constraints §0.1 (DEC-139).

| ID | Question | Owner | Recommendation and reasoning | Rejected |
|---|---|---|---|---|
| E10-1 | How FR40 finds a transaction on the chain: there is no index by hash | 10.1; PRD FR40 | **RATIFIED (d) — Project Lead, 2026-12-23.** The query takes the whole transaction (`TransactionView`), not its hash. Mempool first: a hit answers without a scan, except for an entry admitted through a scan fault (DEC-373). Then a scan from the head down to the transaction's inclusion floor (`inclusion_floor`, `api/duplicate.rs`), never below `S_tail`, one read per transaction block, matching the exact bytes. The floor comes from the transaction itself, so a caller cannot give a wrong one; `Unknown` for a recent transaction costs only the blocks since its reference, and nothing is hashed. A payee also sees the amount and the receiver. No state. The worst case, a reference about `W` deep, is 0.9–1.1 s of reads and joins Story 12.6's timing run. A variant with another fee is another transaction. PRD FR40 and the stub's signature change | (a) By hash, scanning the whole window (the first proposal): every `Unknown` reads the full window, and a hash tells a payee neither amount nor receiver; it can be added later if a consumer holds only the hash. (b) A per-block filter or an index: RAM and upkeep at every undo and tail drop, rejected for the same scan by DEC-349 and DEC-421. (c) A caller-supplied lower bound: a wrong bound gives a false `Unknown` |
| E10-2 | What FR40, FR41 (UTXOs) and FR42 answer when a slot cannot be read. A query notes a corrupt slot but does not release it (DEC-588) | 10.1, 10.2, 10.3; PRD FR40–FR42 | **RATIFIED (a) — Project Lead, 2026-12-23.** An error of its own, `Unreadable`, beside `NotReady`. FR40 returns it only when the transaction was not found in the readable blocks. "Unknown" or "not available" would be a false statement about the chain, and the caller can ask again after the next state-changing call has released the slot | (b) Report `Unknown` / not-available: a payee could read a confirmed payment as lost. (c) Release the slot in the query: a query changes nothing (DEC-588) |
| E10-3 | `disputed` and a sibling whose creator signature was never verified. Intake verifies a sibling of an active block only when its creator's current seed source lies at or below the parent (`key_is_branch_independent`, `api/step.rs`), so a twin revealed after a balance block re-seeded its creator stays unverified in Ready too (corrected 2026-12-23: the first text named only blocks from Collecting, a restart, or ahead of their parent). A query cannot store a verification | 10.1; PRD FR9; amends DEC-274's note | **RATIFIED (d) — Project Lead, 2026-12-23.** Intake also verifies a sibling that has the same creator as the active block at its sequence: that block is committed, so the creator's key is the one of the shared prefix (`twin_of`'s argument). One header read, one signature check, kept in bit 5; a forgery is refused before the write. The query counts verified siblings only, at two header reads each; an unreadable one gives `Unreadable` (E10-2). Residual: a twin stored in Collecting, before a restart or ahead of its parent is not reported until the node settles it for a fact block or a switch walk verifies it; the flag is advisory and `final` does not depend on it. Amended 2026-12-24 by DEC-608 (story 10.1 RD1): a twin intake could not judge is verified at the end of a call. | (a) Verify in the query, as the 6.12 note says: 13–14 s per sibling and query under BLS, repeated each time. (b) Count verified siblings only, with intake unchanged (the first proposal): misses the late-revealed twin, the case the flag is for. (c) Count unverified siblings: a free forgery marks honest payments as disputed |
| E10-4 | Shape of the node-balance answer; today `Result<u64, _>`, without the vote | 10.2 | **RATIFIED (a) — Project Lead, 2026-12-23.** `{ balance, accumulated_vote }`, plus the error `UnknownNode` for an id above `max_known_node_id`. No depth, and the optional depth leaves PRD FR41: no field records the last block that changed a balance, and it would mislead, since any small credit resets it. The documentation says that the balance is the one at the head, which a switch can still change, and points to FR40 for the safety of one payment | (b) Build the depth by a scan: up to a full window of reads for a value no consumer asks for. (c) A sequence per node: 4 B × `MAX_NODES`, to be undone at every switch |
| E10-5 | How the address-UTXO list is returned without allocation: up to 32 outputs per block over the window | 10.2 | **RATIFIED (a) — Project Lead, 2026-12-23.** The query calls a caller's function once per entry `(block_sequence, output_index, amount)`, in one pass over the blocks with a set bit, one read each. No list buffer, no truncation, and one consistent state because the call holds `&self`. An unreadable block is skipped and the call ends with `Unreadable`: the entries delivered are valid, the list is incomplete | (b) Fill a caller's slice: it truncates, and then needs a cursor. (c) A cursor call per entry: a read per entry, and the chain can change between calls |
| E10-6 | The block queries cannot return a view without a buffer | 10.3; ARCH §3.1 | **RATIFIED (a) — Project Lead, 2026-12-23.** Both keys stay. Both take the caller's `buf: &mut [u8; MAX_BLOCK_SIZE]` and return `BlockView` into it, as `stored_block` does (DEC-447). A new error `NotAvailable` covers side branch, unknown and outside the window. "On the active chain" is tested by the window's sequences, since blocks of the horizon below the tail keep their flag (DEC-206). *Amended by DEC-611 (2026-12-24): the horizon is served too, so the active flag is the test* | (b) A block buffer inside `Blockchain`: 2 KB of static RAM, and a query would need `&mut self`. (c) Return an owned `Block`: 2 KB moved through the stack |
| E10-7 | The FR43 responder draws from a stream and records whom it answered, so it cannot be the `&self` query of the PRD annotation | 10.4; PRD FR43, ARCH §3.1, AR-011 | **RATIFIED (a) — Project Lead, 2026-12-23.** A state-changing `receive_replenishment_request(&mut self, requester, snapshot, now)` that returns an outcome with `NextCall` (AR4): `NotReady`, `Nothing` (nothing to offer, or the requester was answered within ID 22) or `SendTransaction(hash)`. The node runtime reads the bytes with `mempool_transaction` (DEC-316, DEC-378). Only an answer counts against the limit. The list of requesters is 32 entries of about 12 B, as budgeted in ARCH §7; the oldest goes when it is full. Requester ids are not signed, so invented ids get past the limit: a residual to state in AR-011 | (b) A `&self` query with interior mutability: hides a state change in a query. (c) Draw and limit in the node runtime: a second random stream and protocol state outside the module |
| E10-8 | Which transactions the responder offers. The requester lists only its includable ones (DEC-461), so the responder could send one the requester holds but did not list. FR43 says "mempool transactions" without excluding Deferred ones | 10.4; PRD FR43; mempool | **RATIFIED (c) — Project Lead, 2026-12-23.** The candidates are the transactions includable in the next block (`includable`, `api/creation.rs`), never Deferred ones: the set the snapshot describes. FR43's preference and the uniform draw follow, own entries without preference. The drawn one is dry-run as FR13 does (DEC-379, DEC-382): one FR14 would not accept now is marked Deferred and the draw repeats, through one loop shared with FR13. The cost is amortised, at most one dry-run per entry a block invalidated, usually without a signature check (the verified bit, DEC-374). FR15 promotes a marked entry again at the next change of the active chain that cures it. The unused `top_n_for_exchange` goes | (a) Includable without a dry-run (the first proposal; its cost argument against the dry-run was wrong): an entry a block made invalid is sent to every requester, using airtime, the requester's signature check and its one answer per ID 22. (b) Every entry: also resends known transactions and spreads unverified ones |
| E10-9 | FR55's outcome. `classify_and_admit` returns one `Rejected` for an invalid transaction and for a full mempool | 10.5 | **RATIFIED (a) — Project Lead, 2026-12-23.** `Created`, `Held`, `Rejected(reason)` with the reasons `NotReady`, `AlreadyConfirmed`, `DuplicateInMempool`, `Invalid` and `MempoolFull`. `Held` needs no payload, as `deferred` is its only reason. The caller must know whether to correct the transaction or send it again later; the admission already knows which case it is. FR14's radio outcome stays as it is | (b) Reuse the radio outcome: hides the full mempool. (c) Expose every validation reason: makes 50 internal names a public contract; the detail belongs in the log (Epic 11) |
| E10-10 | Owners for the open items of Epic 9 (retrospective §6 points 2 and 3) | see right | **RATIFIED (a), amended — Project Lead, 2026-12-23.** *Work:* the debug assertion on a read fault (9.7) → 10.1; the missing check that the storage holds `MAX_BLOCKS` slots (9.6) → 12.6; `moonblokz-radio-lib` does not build from a fresh clone → a chore due before 12.6; the two model simplifications of 9.4 → 10.1 (the Project Lead's amendment: the proposal left them to the next increment that touches the rule). *Accept:* a run held after a refused projection (9.3, local fault), a Stored child that hides its parent (9.7, the class of DEC-575), a second signature after losing the own newest block (9.9, the class of DEC-563), a slot with a permanent I/O error read again at each admission (9.9), and creation without the credit check (9.5: `admit_own_head` refuses the block before it is sent). *Won't do:* the FR3 pass's block-size check (9.3, works as ratified); the `reentry_due` test until a build has more than 65 536 node ids (9.7) | (b) Leave them open: the next pass meets them again without new information |

**Knowledge-base work:** register rows DEC-596..605; PRD FR9, FR40–FR43 and FR55 with their digests; architecture §3.1 and §3.3; operating model §2, §7 and the FR70 flow; AR-011. The depth's "mod 2^32" in PRD FR40 becomes plain subtraction (DEC-533).

### Story 10.1: Read-Only Query Contract & Transaction-State Query (FR40)

As a blockchain-module developer,
I want the stateless read-only query contract (no `NextCall`, borrowed-view outcomes, ready-anchored active-chain resolution) together with the FR40 transaction-state query that classifies a canonical transaction hash as Unknown / In-mempool / Confirmed-with-depth,
So that the local interface can ask "what happened to this transaction?" and receive a deterministic confirmation with active-chain depth plus a best-effort mempool hint, without perturbing chain or scheduler state (FR40).

*(Added 2026-12-23, DEC-594.)* The story's dev-story also widens the shared consistency check of the blockchain tests (`consistent`, today in the eviction tests) to every field in architecture §6.4's list of stored block-table indices.

**Acceptance Criteria:**

**Given** the `queries.rs` read-only contract (the AR8 stateless module, the AR4 no-`NextCall` discipline)
**When** any FR40–FR43 query method is invoked
**Then** the call reads chain / mempool / projection state **without mutating it**, returns either a borrowed view into existing storage or a small fixed-size value outcome (NFR1, no allocation), and produces **no** scheduling side-effect — no deadline change, no `NextCall` — distinct from the FR10 / FR14 intake path and the FR45 / FR46 creation / tick path that both carry a `NextCall`.

**Given** a query for a specific canonical transaction hash
**When** the module is in ready state
**Then** the module resolves the result from the current authoritative interpretation (the current active chain **plus** the current mempool) and returns exactly one of `Unknown`, `In-mempool`, or `Confirmed`; the query resolves **only** against the active chain and current mempool and never exposes a transaction that exists only on a retained side branch.

**Given** the transaction hash is present in a block on the current active chain
**When** the outcome is `Confirmed`
**Then** the response carries the active-chain depth of the confirming block `active_chain_head_sequence − confirming_block_sequence` (plain subtraction: the sequence never wraps, DEC-533 *(reconciled 2026-12-23)*), and the depth is bounded by the configured `snake_chain` window size `W` (Epic 9 FR48) because confirming blocks outside the active window are not exposed through this surface.

**Given** the transaction hash is present in the mempool and not yet confirmed on the active chain
**When** the outcome is `In-mempool`
**Then** transactions that are structurally parseable but not yet fully evaluable (the FR14 Deferred state, awaiting missing context) are held under this **same** `In-mempool` state — the caller is **not** exposed to the internal deferred sub-distinction (consistent with the same physical state the FR55 Held(deferred) outcome represents, Story 10.5).

**Given** the determinism scope of the classification
**When** the outcome is produced
**Then** the `Confirmed` outcome (with its `(sequence, hash)`-grounded depth) is **deterministic** — reproducible across every node and every replay for the same hash against the same active chain — while the `In-mempool` vs `Unknown` distinction is **best-effort and not deterministic across nodes**, because mempool content legitimately diverges under FR33 uniform-random eviction (a network-level preservation property, not a consistency defect); callers needing authoritative status rely on `Confirmed`, and `In-mempool` is a local-knowledge hint only.

**Given** replay under AR16
**When** a fixed event sequence builds an active chain and a mempool and a transaction-state query is issued
**Then** the `Confirmed` classification and its depth are reproducible against identical active-chain state (FR63); the `In-mempool` / `Unknown` split is explicitly **outside** the FR63 cross-node reproducibility guarantee.

**Given** a `Confirmed` transaction
**When** its state is returned
**Then** it carries two derived flags, with no stored state *(one text since 2026-12-23; it replaces the AC of 2026-10-28 and the notes of Stories 6.12, 6.13 and 8.7; sources DEC-182, DEC-274, DEC-468, DEC-508, I-48)*:
- `disputed` — set while a block in `[S_head − H + 1, confirming sequence]` on the active chain has a known FR70 twin. It clears only at depth `≥ H` or when the twin leaves the switch bound; no approval clears it.
- `final` — set exactly when the confirming sequence is `≤ S_head − H`, the confirmation is not disputed (at that depth it never is) and the active chain is at least `W` long. It does not cover a fault of the node's own store (DEC-584).

**Given** the query's API documentation
**When** a caller reads it
**Then** it states that `disputed` reports a revealed twin, not a pending reversal, that `final` is the only irreversible confirmation, and it points to AR-020's payee depth table (5 / 8 / 16 / 31 for an assumed 10 / 20 / 30 / 40 % coalition).

**Reconciliation notes (2026-12-23, ratified):** E10-1 (the query takes the transaction, so every "transaction hash" in the ACs above reads "transaction"), E10-2 (`Unreadable`), E10-3 (intake verifies a same-creator sibling of an active block, the query counts verified ones; the story therefore changes FR9 intake as well). Also due here: the wider `consistent` check (DEC-594), the debug assertion on a read fault (E10-10) and the two model simplifications (E10-10, below). Test a confirmation at depth `H − 1` and `H`, a chain one block short of `W`, a transaction only in the horizon (`Unknown`), and one only on a side branch.

**Model increment (E10-10, `moonblokz-model` `lifecycle.qnt`), done before the story's code:**
- **W1:** a balance replay owed by FR50 trigger 1 is a balance block, so it resets the spacing of trigger 2. Today every `OBLIG` replay is another kind and resets nothing. The model must say which `OBLIG` positions are balance replays; chain-config and carry-forward replays still reset nothing.
- **W2:** the sibling of a run's opener copies the opener's balance mark (DEC-493: the same payload) instead of deriving it from trigger 2 again. The two differ only once W1 is fixed: at a position that owes a balance replay *(corrected at 10.1's create-story, 2026-12-23)*.
- Each has a control instance with the old behavior, a scenario test in which the two differ, and at least 3 000 samples (DEC-593); the earlier trigger-2 instances are run again. A violation is a finding about built behavior and goes to the Project Lead before the story goes on.

### Story 10.2: Value-State Queries — Node-Balance & Address-UTXO (FR41)

As a blockchain-module developer,
I want the FR41 value-state query surface in its two shapes — a node-balance query returning balance plus accumulated vote (with optional depth) and an address-UTXO query returning the unspent outputs owned by a public key — both projected from the current active chain,
So that the local interface can read authoritative value state under the hybrid balance / UTXO model without any side-branch value leaking through (FR41).

**Acceptance Criteria:**

**Given** a node-balance query for a node identifier
**When** the module resolves it against the current active chain
**Then** it returns the node's current balance and current accumulated vote as projected from the FR34 `node_info` SoA projection (Epic 7 Story 7.1); the response **optionally** includes the active-chain depth of the most recent block that affected the returned balance, `active_chain_head_sequence − affecting_block_sequence` — the depth-carrying variant is optional at the API level and may be omitted by callers running in the most constrained memory profile.

**Given** an address-UTXO query for an address (public key)
**When** the module resolves it against the current active chain
**Then** it returns the list of currently-unspent UTXO outputs owned by that address, each entry `(block_sequence, output_index, amount)`, projected from the ADR-016 available-UTXO bitfield state of FR34 (Epic 7); the returned list length is bounded by `AVAILABLE_UTXO_BYTES · 8` outputs per block over the active window (DEC-318, NFR1 *(reconciled 2026-12-23)*).

**Given** `snake_chain` carry-forward has reduced an unspent output by the custodian fee
**When** the address-UTXO amounts are returned
**Then** the returned amounts reflect any custodian-fee reductions already applied through `snake_chain` carry-forward (Epic 9 FR51).

**Given** the `(block_sequence, output_index)` pairs are active-chain-relative
**When** the result is returned
**Then** the response documents that each pair is valid **only** against the current active chain and that callers must re-resolve after observing a chain-switch or carry-forward event through FR64 (per FR39 / FR66); the query itself performs **no** caching and reads live projection state.

**Given** both query shapes
**When** either resolves
**Then** both resolve **only** against the current active chain; side-branch UTXO or balance visibility shall **not** leak through the local interface (consistent with the FR40 active-chain-only resolution of Story 10.1).

**Given** replay under AR16
**When** a fixed event sequence builds the active chain and a value query is issued
**Then** the returned balance, accumulated vote, optional depth, and unspent-UTXO list are reproducible against identical active-chain state (FR63) — value reads are **fully** deterministic, with no mempool-divergence caveat.

**Reconciliation notes (2026-12-23, ratified):** E10-2, E10-4 (vote included, `UnknownNode`, no depth: the optional depth in the ACs above is void), E10-5 (entries delivered one by one). A carried-forward output shows its reduced amount without extra work, because the amount is read from the block that now holds it.

### Story 10.3: Block-Retrieval Query — Ready-State-Gated, Active-Chain-Only (FR42)

As a blockchain-module developer,
I want the FR42 block-retrieval query that serves blocks by sequence or by hash **only** in ready state, resolving strictly against the current active chain and returning the canonical chain-types `Block` struct,
So that the local interface and the radio layer can fetch verifiable active-chain blocks for re-dissemination or field reads, with no side-branch block or branch structure ever leaking (FR42).

**Acceptance Criteria:**

**Given** the module is **not** in ready state
**When** a block-retrieval query arrives
**Then** in collecting state it returns a not-ready outcome per FR1, and in processing state it returns a not-ready outcome because the active chain is not yet finalized (Epic 5 lifecycle, FR1) — no block is returned in either non-ready state.

**Given** the module is in ready state and the lookup key is **by sequence**
**When** the query resolves
**Then** it returns the block currently occupying that sequence on the active chain if any, else a **not-available** outcome.

**Given** the module is in ready state and the lookup key is **by block hash**
**When** the query resolves
**Then** it returns the block with that hash **if and only if** it is part of the current active chain; when the requested block exists only on a retained side branch, is not present locally at all, or falls outside the current `snake_chain` window (Epic 9 FR48), the module returns a **not-available** outcome rather than returning a side-branch block or leaking branch structure.

**Given** a successful retrieval
**When** the response is constructed
**Then** it carries the canonical `Block` struct defined in the shared `moonblokz-chain-types` crate (Epic 1 FR61), exposing **both** the exact serialized block bytes (byte-identical to local storage, so hashes and signatures remain verifiable by the caller after transport) **and** typed accessor methods over the parsed content (header fields, payload type, transaction iterator, payload-specific accessors).

**Given** the constrained embedded caller
**When** it consumes a retrieved block
**Then** it may use whichever surface it needs — the serialized bytes for cryptographic verification or onward radio re-dissemination, or the typed accessors for direct field reads — **without parsing the bytes itself**; the `Block` struct is the canonical inter-component interface for retrieved blocks across the MoonBlokz codebase, returned as a borrowed view (NFR1, no allocation).

**Given** replay under AR16
**When** a fixed event sequence reaches ready state and a by-sequence and a by-hash retrieval are issued
**Then** the retrieved blocks (or `not-available` outcomes) and their serialized bytes are reproducible against identical active-chain state (FR63).

**Reconciliation notes (2026-12-23, ratified):** E10-2, E10-6 (caller's buffer, `NotAvailable`). Wherever an AC says "`Block` struct" or "borrowed view", read `BlockView` over the caller's buffer.

*(Create-story, 2026-12-24.)* **D1 of the story file, RATIFIED (a) — Project Lead, 2026-12-24 → DEC-611:** the queries serve the verification horizon too, since a joiner needs `W + H` blocks (DEC-177). It amends DEC-601 and replaces "falls outside the current `snake_chain` window" in the by-hash AC with "is no longer held".

### Story 10.4: Top-Mempool-Items Replenishment Exchange (FR43)

As a blockchain-module developer,
I want the FR43 top-mempool-items exchange surface — available only in ready state — that takes the requester's hash-CRC32 snapshot of its top mempool transactions, excludes already-known entries, and returns at most one not-already-known transaction chosen with an improvement preference and a final pick that differs between nodes,
So that nodes spread mempool content evenly across the network without a cross-node reproducibility constraint, keeping every node prepared with block-fill content if the creator role shifts to it through vote progression (FR43).

**Acceptance Criteria:**

**Given** the module is **not** in ready state
**When** a replenishment request arrives
**Then** in collecting state and in processing state the event receives a not-ready indication and **no** transaction is returned (FR1).

**Given** the module is in ready state and a replenishment snapshot of hash CRC32 values arrives from another node
**When** the responder evaluates it
**Then** it treats any mempool transaction whose `hash_crc32` matches a snapshot entry as already-known-to-the-requester and **excludes** it from selection; `hash_crc32` is the IEEE CRC32 of the canonical transaction hash carried in the FR30 mempool index entry (Epic 2), and CRC32 collisions across different canonical hashes are accepted as benign over-exclusion (the over-excluded transaction is simply skipped this round and may be supplied on a later exchange) — **no** full byte comparison occurs at this surface.

**Given** the not-already-known candidate set
**When** the responder applies the selection rule
**Then** **(a)** when one or more candidates have a fee-per-byte value (per FR45, Epic 8) **higher than the lowest fee-per-byte** among the responder's own mempool transactions whose `hash_crc32` **is** present in the snapshot, the responder picks one of those "improvement" candidates uniformly at random; **(b)** when no improvement candidate exists (every not-already-known candidate is at or below the snapshot fee-per-byte floor, or the snapshot intersection is empty), it picks one of the not-already-known candidates uniformly at random.

**Given** the no-size-fit-check rule
**When** a candidate is selected
**Then** **no** size-fit check is performed at this surface — the returned transaction need not fit alongside the snapshot transactions within `block_size_limit`, because the requester can either extend its candidate set or replace a lower-priority transaction during its own FR45 block-content selection — and the module returns **at most one** transaction.

**Given** the read-only delegation discipline
**When** the surface is implemented
**Then** it is exposed as the sync read-only `query_top_mempool_items(snapshot_hash_crc32s: &[u32]) -> Option<TransactionView<'_>>` in `queries.rs`, returning a borrowed `TransactionView` into the mempool compact buffer (no allocation, no `NextCall` side-effect per AR4), delegating the eligibility / selection logic to the `moonblokz-mempool` sub-crate's `top_n_for_exchange(n)` priority iterator over stored admission-time transaction fees (Epic 2).

**Given** the final pick
**When** the transaction is chosen
**Then** it is drawn from the node's own seeded `exchange` stream (FR43, FR63, DEC-377 *(reconciled 2026-12-23)*) — different nodes pick different transactions for the same snapshot, spreading propagation evenly (analogous to the FR33 network-level preservation property); the surface offers **no** cross-node reproducibility guarantee, and this is the one path of the epic that differs between nodes by design (contrast the deterministic FR40 `Confirmed` / FR41 / FR42 reads).

**Given** replay under AR16
**When** a test build issues a replenishment request
**Then** the hash-CRC32 exclusion-set computation and the improvement / fallback candidate-set partition are **deterministic** and reproducible, while the final uniform-random pick is reproducible from the node's own seed (NFR26); divergence between nodes is intended.

**Given** replenishment requests from one requester
**When** the responder decides whether to answer
**Then** it answers that requester at most once per `mempool_replenishment_interval_ms`, using a bounded local LRU of requester identifiers (DEC-189, AR-011). *(Added 2026-10-28, Project Lead decision.)*

**Reconciliation notes (2026-12-23, ratified):** E10-7 replaces the AC that names `query_top_mempool_items(&self, …)` and `top_n_for_exchange(n)`; E10-8 fixes the candidate set and adds the dry-run before sending, so the choice can take more than one draw. The radio layout of the request stays with Story 12.6. DEC-617 (2026-12-24): requests come every 2 × ID 22, the limit stays one answer per ID 22. DEC-618 (2026-12-25, code review): the limit belongs to the request, requester and snapshot together, kept in a ring of salted 4-byte keys, not to the requester's identifier alone (AC above).

### Story 10.5: Local Transaction-Creation Surface — Created / Held / Rejected (FR55)

As a blockchain-module developer,
I want the FR55 dedicated local transaction-creation surface that accepts a fully-assembled, caller-signed chain-types transaction, validates it through the same FR14 / FR10 rules without constructing or mutating anything, and returns exactly one of Created / Held(reason) / Rejected(reason),
So that the local application can submit its own transactions with a caller-resolved vote target and learn whether each entered the mempool, was held pending context, or was rejected — all without the module ever signing or filling a field on its behalf (FR55).

**Acceptance Criteria:**

**Given** the dedicated local transaction-creation surface, distinct from the FR14 / FR10 radio-submission surface
**When** the caller invokes it for any supported type (`type=1` node transfer, `type=2` registration, `type=3` complex transaction)
**Then** the caller supplies the **complete**, already-assembled, already-signed transaction as the **same** `moonblokz-chain-types` transaction struct used by the radio surface (Epic 1 FR61) — there is no separate local-interface transaction format; the module does **not** construct the object, fill any field, mutate any field (including `vote`), or produce the signature.

**Given** the caller-driven vote-target rule
**When** the transaction is supplied
**Then** the caller has already resolved the `vote` target (typically by consulting the external `scoring_module`) and committed it into the `vote` field before invoking this surface; the module **does not modify `vote` and does not consult the `scoring_module`**, but it subjects the supplied `vote` to the **same** vote-target validity (FR37 — a node currently on the active chain, or the permanent node #0 exception) and no-self-vote (FR6) checks as ordinary intake — a failing vote yields the same Held / Rejected outcome as the radio path, and the signature scope therefore always covers the actually-included `vote` value.

**Given** the shared validation contract
**When** the supplied transaction is evaluated
**Then** it runs through the **same** readiness, structural, and semantic rules as ordinary FR14 / FR10 intake (Epic 7 Story 7.3) — vote-target validity, no-self-vote, uniqueness, anchor-window bounds, UTXO-window bounds, and signature validity — reusing that path rather than re-implementing it; the module exposes **no** sentinel marker, makes **no** synchronous `scoring_module` invocation, and runs **no** two-phase assemble-then-sign workflow on this surface.

**Given** a transaction that passes validation
**When** the surface returns `Created`
**Then** the transaction is accepted locally and inserted into the mempool **as part of the same call** in the evaluable FR14 Accepted-to-mempool sub-state — no separate submit step — and is immediately eligible for inclusion in the next block creation per FR45 (Epic 8).

**Given** a transaction inserted but not yet fully evaluable
**When** the surface returns `Held(deferred)`
**Then** the transaction has been inserted into the mempool under the FR14 Deferred not-yet-evaluable marker (some classification context is still missing), will be re-evaluated automatically per FR15 when the missing context arrives (Epic 7 Story 7.5), and may be promoted to ordinary mempool status without further caller action — visible to FR40 (Story 10.1) as `In-mempool` throughout, with no sub-state distinction; `deferred` is the **sole** Held reason in this PRD.

**Given** a transaction that did not enter the mempool
**When** the surface returns `Rejected(reason)`
**Then** the reason distinguishes at minimum **(a)** `not-ready` (the module is not in ready state) and **(b)** `validation-failed(kind)`, where `kind` deterministically classifies the non-insertion cause and covers the same semantic categories ordinary FR14 / FR10 intake would otherwise expose as non-mempool-insertion outcomes (including duplicate / already-confirmed and ordinary invalidity causes); the FR14 Deferred case is **intentionally not** a `validation-failed(kind)` — because it **does** insert into the mempool — and is reported as `Held(deferred)` instead, preserving consistency with FR40's `In-mempool` representation of the same physical state.

**Given** replay under AR16
**When** a fixed event sequence reaches ready state and a fixed caller-signed transaction is submitted
**Then** the Created / Held(deferred) / Rejected(reason) classification is reproducible against identical active-chain state (FR63) — except the FR33 capacity refusal, which follows the node's own mempool and seed *(reconciled 2026-12-23)*.

**Reconciliation notes (2026-12-23, ratified):** E10-9 (five rejection reasons; `AlreadyConfirmed` and `DuplicateInMempool` follow FR14's uniqueness key, while the FR40 query matches exact bytes). Validation and admission are `classify_and_admit`; it has to tell a full mempool from an invalid transaction. Sending a `Created` or `Held` transaction on the radio belongs to Story 12.6, choosing its vote target to Story 12.8. DEC-619 (2026-12-25): when the node leaves Ready during the call, because a corrupt block is released at its end, the answer is not-ready, at the radio entrance too. DEC-620 (2026-12-25, code review): a transaction naming a spent, missing or differing output is `Rejected(OutputUnavailable)` here, a sixth reason, while the radio holds it; `Held` carries `Waiting` or `NotChecked`; the vote counts as used after `Created` and `Held(Waiting)`. This replaces `Held(deferred)` and `validation-failed(kind)` above.

## Epic 11: Observability, Deterministic Replay & Simulator Parity

This is the capstone epic: it makes the internally-correct chain engine of Epics 1–10 **reproducible and inspectable** without changing a single chain behavior. It owns three cross-cutting guarantees. FR64 gives the module its **sole detailed-behavior observability surface** — a structured log record for every internally-significant event, gated to zero cost on the constrained production target. FR63 turns the determinism that was threaded through every prior epic into a **verified replay guarantee** — the same event sequence against the same initial state and seed reproduces identical module state and identical outbound outcomes. FR62 ties it together as **simulator parity** — the exact same `moonblokz-blockchain` crate build runs on both the RP2040-LoRa device and the std-host simulator, with no fork and no validation-bypassing conditional compilation. Together they are what let a developer trust that what the simulator and the test harness exercise is the same logic that ships on the device, and that any run can be replayed and inspected after the fact.

Scope discipline — six facts keep this epic an *instrumentation-and-verification* layer rather than a new behavior layer. (1) **No new chain behavior — Epic 11 instruments, formalizes, and verifies what Epics 1–10 already built.** Every event FR64 logs and every outcome FR63 reproduces already exists; this epic adds the emission calls at existing call sites, the seeded-PRNG-as-construction-input contract, the replay harness, and the single-crate parity guard — it introduces **no** new validation, scheduling, projection, or chain-switch logic. (2) **Logging is observation-only and semantically inert.** The FR64 emission path is compile-time gateable to zero runtime + code-size cost, and module behavior (state, the AR4 single-outcome returns, every `NextCall`) is byte-identical whether logging is enabled or disabled. This invariant is load-bearing: it is precisely what allows the logging-off production build and the logging-on simulator build to be the *same* crate under FR62. (3) **The FR64 record stream is the sole detailed-behavior surface — distinct from the FR65 introspection getters.** FR64 is the event *stream* (through `log`, DEC-625); the FR65 feature-gated state *getters* (`current_capacity_bytes` etc., Epic 1 §3.5) are a separate, complementary state-snapshot surface. No other introspection API, event stream, or chain-switch ring buffer exists beyond these two. (4) *(Superseded by DEC-628: there is no such record, the commit decision follows from the outcome of record 26.)* **The `scoring_module` commit decision is logged from the module's own outcome, never from consulting the `scoring_module`.** FR64 requires logging "the post-acceptance `scoring_module` commit decision per FR55," while FR55 is explicit that the module **never** consults the `scoring_module` and that the commit-back protocol is entirely caller-side; the reconciliation is that the module logs the commit / no-commit signal **implied by its own FR55 outcome** (Created and Held(waiting) ⇒ commit, Held(not-checked) ⇒ open, Rejected ⇒ no commit; DEC-620) — it observes only the outcome it itself produced, consistent with FR55's modify-nothing, consult-nothing posture. (5) **Determinism was built in upstream; FR63 here is the contract + the harness, not a retrofit.** The one construction seed with a derived stream per consumer (§2.3, DEC-377), the synchronous `now: u64` time model, and the no-wall-clock discipline were built into Epics 2–10; Epic 11 treats the 32-byte `node_seed` as a replayable *construction input* (not a runtime event) and stands up the AR16 std-host replay vehicle that asserts byte-identical reproduction. (6) **The one deliberate non-determinism is out of the cross-node guarantee but reproducible under a fixed seed.** FR63 guarantees *same sequence + same initial state + same seed → identical state + outcomes*; the FR33 eviction, FR43 final pick, and FR13 re-dissemination randomized paths are deterministic functions of the seeded PRNG, so a fixed test seed reproduces them exactly, while their cross-node divergence under different production seeds is intended behavior, not a replay violation.

*FRs covered: FR62, FR63, FR64. Relevant ARs: AR3 (module decomposition — FR64 emission is cross-cutting via `log` calls at existing call sites, mostly in the `api/` child modules *(reconciled 2026-12-25)*; the FR63 replay harness lives in the AR16 std-host test crate, not inside blockchain), AR4 (the outbound outcomes FR63 reproduces are the single-outcome `CallResult` returns; log emission carries no `NextCall`), AR6 (the 32-byte `node_seed` is a parameter of the one constructor `init`), AR11 (six labelled streams derived from the seed, DEC-377; deterministic for the module-instance lifetime) *(reconciled 2026-12-25)*, AR16 (std-host harness — the primary test vehicle and the FR62 simulator target; drives the replay event sequence with a controlled monotonic clock and a fixed seed), AR17 (feature-gating — the FR64 logging gate and the FR65 introspection gate are the permitted, semantically-inert compile-time variations). Implementation annotation (PRD FR64): the `log` crate with the five-level severity taxonomy (`error!` / `warn!` / `info!` / `debug!` / `trace!`) and a feature per crate that removes the calls (DEC-625). Relevant NFRs: NFR5 (deterministic authoritative-state reconstruction — FR63 is its verification), NFR14 (RP2040 deployment without removing replay or observability mechanisms), NFR15 (deployable on any `no_std` platform ≥ RP2040 — the std host is such a platform, FR62), NFR18 (deterministic eviction / bounded retention — the seeded-PRNG basis), NFR20 / NFR21 / NFR22 (typed boundaries; the simulator is an adjacent boundary; FR62 / FR66).*

> **Logger settled 2026-12-25 (DEC-625); applied to the texts below.** FR64's records go through the `log` crate, not `defmt`: a feature per crate (blockchain, mempool, vote) removes the calls; a record is a node-identifier prefix, a constant event name and `key=value` fields; gap-free only in tests and the simulator; the construction seed appears as a fingerprint only (FR63, DEC-377). Story 11.1 settles the exact form and the levels and measures flash and stack with logging on. The ACs were rewritten accordingly by the epic-start pass (2026-12-25).

#### Epic-start reconciliation (2026-12-25)

Run per DEC-119 and the Epic 10 retrospective §6, before 11.1's create-story. The five stories were checked against FR62–FR65, the decision register (through DEC-625 / O-064), the architecture (§2.3, §3.5, §10) and the source on `main`: blockchain `265b822`, mempool `1b615f1`, vote `e843d0a`, storage `a41b204`, node-runtime `80ffc3b`, node-rp2040 `886108c`, info `387cbed`. Stale facts are corrected inline ("reconciled 2026-12-25"). The acceptance criteria were brought in line with the decisions on ratification.

**What the source shows.**
- **No log call exists** in the blockchain, mempool, vote, configuration or storage crate, and none of the first three depends on `log`. The blockchain has about 17 comments that mark the place of a record. The configuration crate's comment (`lib.rs`) leaves the emission to its caller.
- **Only the radio library prints the node's identifier today** (111 calls); the simulator's logger and the analyzer read it from the line.
- **The vote engine and the per-block step also run on trial**: the creation dry-run, the evaluation of a side branch and a switch that is rolled back apply blocks and undo them. A record inside them would report events that did not happen.
- **There is no stored creator order and no stored creator role.** `top_creator()` is an uncached scan (ARCH §3.4), so FR38's "refresh" and FR44's "transition" are not events in the code.
- **A restart is one synchronous call** (`initialize_from_storage`); no intake can arrive during it.
- **The seed contract of 11.3 is built** (DEC-377, Stories 7.5, 8.4, 10.4): one 32-byte seed, six labelled streams, golden vectors, the production seed in the node runtime. Missing: the seed's fingerprint, and a test of the whole module with equal and different seeds.
- **Replay is tested in pieces.** More than a dozen tests run a short sequence twice; three helpers compare a part of the state each (`assert_same_state`, `same_state`, `assert_same_projection`), on purpose: they compare nodes that came to the same chain by different ways. One test compares every field but the mempool's content, and only of a fresh node (`init_is_equivalent_to_new`, `api/tests/genesis.rs`).
- **The RP2040 bench (Stories 12.3, 12.5) already replays a recorded sequence** on the board and compares each outcome with the host's.
- **No conditional path to guard against exists today.** Outside tests, the blockchain's source uses `cfg` only to derive test traits and to allow dead code; no repository of the node has a build server.
- **The USB console** holds 10 messages of at most 255 B, module path included. Three full hashes in hex (192 characters) do not fit beside the other fields of a chain-switch record.

**Left to 11.1's create-story:** the record's form, including how much of a hash it shows; whether the node firmware is built with logging on, decided on the measured flash and stack; and DEC-621's table. A sender can cause records (every refused block writes one), so the table covers the console queue and the formatting time. No received text, such as a transaction's comment, goes into a record.

**Model scope (DEC-509):** no story changes a rule of the formal model.

**Order (with E11-4 and E11-5):** 11.1 → 11.2 → 11.6 → 11.4 → 11.5 → `chore-radio-lib-fresh-clone-build` → 11.7 *(these two added 2026-12-25, Project Lead)* → 11.8 *(added 2026-12-29, Project Lead)*.

**Decisions — taken one by one with the Project Lead, all ratified 2026-12-25.** Each was checked against system-constraints §0.1 (DEC-139); none adds state to the node. E11-1..E11-9 are DEC-626..634 in this order. Next free number DEC-635, O-065.

| ID | Question | Owner | Recommendation and reasoning | Rejected |
|---|---|---|---|---|
| E11-1 | Which crates write records, and who writes the node's identifier? DEC-625 names the blockchain, the mempool and the vote crate, and puts the identifier into the record | 11.1, 12.11; amends DEC-625, PRD FR64 | **RATIFIED, amended — Project Lead, 2026-12-25.** (1) All three crates write records, as DEC-625 says, each behind its own feature; the blockchain's feature turns the other two on. The mempool alone knows an eviction, the vote engine alone the steps of a vote change. The first proposal left the vote crate out; the Project Lead put it back, because with (2) nothing has to be passed to it. The engine also steps on trial, on its live state, and is stepped back: how those records are told apart is E11-2. (2) No record contains the node's own identifier: the receiving logger puts `[<id>]` in front of every line, without exception. On the device `rp-usb-console` gets the identifier from the firmware once it is known; lines before that have no prefix. On the host a wrapper around each node's future sets the current node before every poll and restores it after; it works because all simulated nodes share one executor thread and change only at an `.await`. (3) All of it is part of 11.1: the console, and the 111 log calls of `moonblokz-radio-lib` that print the identifier themselves today. The simulator takes the identifier from that text (`log_capture.rs`), so its logger changes in the same story; the radio library's own tasks are spawned inside the library, so the wrapper sits there, in its `std` build only. The line the probe and the analyzer read keeps its form, `[LEVEL] module: [id] text`. Story 12.11 wraps the node runtime the same way | (b) The blockchain and the mempool only (the first proposal): vote changes would show as before and after values in the block's record, without the steps between. (c) The blockchain only: `try_add` would have to return its victims, up to a whole pool of them. (d) The identifier as an argument of every call (DEC-625's form): more code for the same line. (e) A console that adds the prefix only where the text has none: a hidden rule, needed only while the radio library prints its own |
| E11-2 | When is a record written, given that much of the work is a trial? | 11.1 (rule), 11.2, 11.6; amends PRD FR64's severity list | **RATIFIED, amended — Project Lead, 2026-12-25.** The level separates the two. From `error!` to `debug!` a record states only what has taken effect, or a verdict that is acted on (block refused, switch abandoned, transaction evicted). At `trace!` the steps of the computation appear too, trials included: the vote engine's steps, and the entries a chain switch returns to the mempool and takes out again. They are true when written, because a trial steps the live state and is stepped back exactly (the mempool changes only on a real chain switch, also one that is abandoned later). The blockchain writes a start and an end record around each trial at `trace!`, so no flag is passed into the vote engine. A chain switch has a start record and an end record (done or abandoned, with the cause). The FR3 pass and a restart write their start, their end with the number of blocks and the failing block, and one progress record every 64 blocks: from the measured signature times a pass over 600 blocks takes about 2.5 minutes under Schnorr and over 2 hours under BLS. The committed block's record carries the creator's vote before the block, so votes can be followed without `trace!`. FR37's vote updates move from `debug!` to `trace!`. An eviction during a switch that is abandoned later is final and keeps its own level | (b) Every step, each record marked as trial or final: the mark has to be passed through the per-block step and into the vote engine, for the log alone. (c) A record per block of the FR3 pass: over 600 records that a failure at the end makes void. (d) Trials silent at every level (the first proposal): the vote engine cannot tell a trial |
| E11-3 | What does the node log? PRD FR64's list names events the code does not have, and lacks events it does have | 11.1, 11.2, 11.6; PRD FR64 | **RATIFIED (a) — Project Lead, 2026-12-25.** The catalogue of `implementation-artifacts/proposal-log-catalogue.md`: 33 records derived from the code and only then compared with FR64, at the Project Lead's request (2026-12-25). It replaces the first proposal, which corrected FR64's list and missed most of what explains a silent or stuck node: why it creates no block, why a better branch is not taken, why the head stalls, why it is still Collecting. Two rules come with it: the cause is carried to the outcome in a type that has no size when logging is off; and what a stranger can cause is `debug!` at most, so a refused block and an eviction leave `warn!` | (b) FR64's list as written: it needs a stored creator role and order that only the log would read, and leaves the paths above silent. (c) The first proposal: FR64's list corrected and extended by a dozen events |
| E11-4 | The catalogue has 33 records in three crates, each with a test and a mutant (DEC-592), and the causes have to be carried to them | 11.1, 11.2, new 11.6 | **RATIFIED (a) — Project Lead, 2026-12-25.** Split 11.2. 11.1 builds the means: the features, the logger's prefix, the cause type, the capture logger for tests, and records 2 (phase change) and 7 (new head) as the first two, on which flash and stack are measured. 11.2: the rest of 1–16, 31 and 32 (node, blocks, branches, faults). New Story 11.6: 17–30 and 33 (own blocks, support, twins, transactions, messages, trials), with the mempool and the vote crate. 11.6 runs right after 11.2 | (b) One story for all: the largest review of the project, over nearly every file of the module. (c) One story per crate: the mempool and the vote crate have a handful of calls, the blockchain the rest |
| E11-5 | Is 11.3 still a story? | 11.3 → 11.2, 11.4; PRD unchanged | **RATIFIED (a) — Project Lead, 2026-12-25.** Close it without a dev-story. The fingerprint goes to 11.2 (DEC-377 fixes its form), as a short record of its own written in `init`: the seed is not kept, so the boot record cannot carry it. The tests that an equal seed repeats a run and another seed may change only the randomized choices go to 11.4. The FR55 criterion is an event of 11.4's sequence | (b) Keep it: a full create, build and review cycle for one small function and two tests. (c) Reuse the number for the second half of 11.2: older references to 11.3 would then point to something else |
| E11-6 | FR63 lists "exactly" the external events, but more than those change the state: a restart, the result of a storage access (a corrupt slot is released), and a query, which notes a corrupt slot for the next call (DEC-588) | 11.4; PRD FR63 | **RATIFIED (a) — Project Lead, 2026-12-25.** Complete the contract. The event list gains the restart (`init` and `initialize_from_storage` over the same storage) and the read calls. The storage is part of the initial state, together with the accesses that fail; the harness replays with an in-memory storage and a fixed list of faults. The time `now` is an input of every call that takes it, not of the tick alone | (b) Record every storage result as an event: a trace of whole blocks, although the storage follows from the same sequence. (c) Leave faults out: FR63 would be silent on the paths of DEC-584 and DEC-616 |
| E11-7 | Where the replay harness stands and what "identical state" compares | 11.4 | **RATIFIED (a) — Project Lead, 2026-12-25.** A test module of the blockchain crate that compares every field. The comparison exists in `init_is_equivalent_to_new`: it takes the structure apart without `..`, so a new field does not compile until it is compared. It becomes a shared helper, names the field that differs, and adds what that test leaves out: the storage's slots, head marks and configuration block, the loaded configuration, and the mempool's entries and random stream (the mempool crate gets a test-only equality, as the vote crate has with `test-oracle`). The three partial helpers stay: they compare nodes whose slots or streams may differ (corrected 2026-12-25; the first text wanted to replace them) | (b) A separate host crate, as this epic's introduction says: it sees only the public calls, and accessors come with Story 12.10. (c) Compare the raw memory: padding bytes differ, and it needs `unsafe` |
| E11-8 | How 11.5 shows that device and host agree. DEC-612 asks for byte-identical results on both | 11.5; node-rp2040 | **RATIFIED (a) — Project Lead, 2026-12-25.** On the board, with the existing bench. The bench adds to its line a digest of each complete outcome with its `NextCall`, and at the end one of the answers to the queries; `bench.py` compares them with the host's. Today only an outcome code and, in the creation variant, the `NextCall` are compared. Runs: Schnorr on all variants (minutes); each BLS scheme once, on the creation variant (about 2 h each, unattended). New Schnorr sessions cover the five cases no bench record reaches today: genesis, a mempool eviction, a replenishment request, a local transaction, a chain switch. The bench sees the public API only, so the digest compares outcomes and query answers; every field is compared on the host (E11-7). On the host the same sequence runs with logging on and off. The real risk is the 32-bit `usize`, which only a 32-bit run shows | (b) Host runs and a device build only: compiles, but proves nothing about 32 bits. (c) The host tests on an emulated 32-bit target: shows `usize` faults but not the node's own build; a fallback if the board is not available |
| E11-9 | 11.5's guard "fails the build", but there is no build server | 11.5 | **RATIFIED (a) — Project Lead, 2026-12-25.** A test in the blockchain crate that reads the source of the blockchain, the mempool, the vote, the configuration and the VM crate (the last two added 2026-12-25: they decide on validity too) and fails on any `cfg` outside a short list. Production code: the introspection feature, and the logging feature in the logging module only; no target, no scheme, no block size (none today outside tests). Tests: whole items (the vote crate's `test-oracle` feature included), and inside a production function only a call of a test counter; the two places where a test can change a decision (`grace_admits` in `api/grace.rs`, `payload_room` in `api/proposer.rs`) are listed by name. Runs with every `cargo test`, so in every story's gates. Outside the guard, because they may differ between device and simulator behind an unchanged interface: the storage backend, the radio with its device, the time driver, the entropy source and the log sink (Project Lead, 2026-12-25). The signature scheme and the block size are no such difference: both sides use the same choice. Limit: it checks where a condition stands, not what the code under it does | (b) A build server: the crates are linked by path across repositories, so it needs a checkout of all of them; worth it for the release (Epic 13), not for this check. (c) A script at the workspace root: it is in no repository and nobody is reminded to run it |

**Knowledge base:** register rows DEC-626..634; PRD FR62, FR63 and FR64 (the catalogue stands there from now on) with their digests; architecture §3.5 and §10. **`project-context.md`** gets the logging rules and the `cfg` rule from the stories that build them (11.1, 11.5).

### Story 11.1: Structured-Log Sink, Severity Taxonomy & the Zero-Cost Feature Gate (FR64)

> **Epic-start pass 2026-12-25, ratified; applied to the text below.** all three crates get a feature, and the logger writes the node identifier; the console, the radio library and the simulator's logger change in this story (E11-1, ratified); up to `debug!` a record states only what has taken effect, at `trace!` the steps of trials appear too, framed by a start and an end record (E11-2, ratified).

As a blockchain-module developer,
I want the FR64 structured-log emission infrastructure — records through the `log` crate, received by the logger the deployment installs, the five-level severity taxonomy, a compile-time feature gate that yields zero runtime and code-size cost when disabled, and the guarantee that module behavior is byte-identical whether logging is on or off,
So that the module has a single, swappable, zero-overhead observability channel that the simulator analyzer, the production logger, and an in-memory test capture buffer can each install without altering chain semantics (FR64).

**Acceptance Criteria:**

**Given** the FR64 emission path
**When** the crate is built with the logging feature disabled (the default)
**Then** it produces **zero** runtime cost and **zero** code-size impact, and the module's externally observable behavior — state transitions, the AR4 single-outcome returns, and every `NextCall` — is **byte-identical** to a build with logging enabled; the semantic behavior of the module shall not depend on whether logging is enabled (the load-bearing invariance invariant).

**Given** the levels of FR64
**When** a record is written
**Then** it follows FR64's catalogue and level rules (DEC-627, DEC-628): up to `debug!` only what has taken effect or a verdict that is acted on; steps and trials at `trace!`; what a sender can cause any number of times at most `debug!`; a state that must not occur at `error!`.

**Given** the three crates (DEC-626)
**When** the blockchain's logging feature is on
**Then** those of the mempool and the vote crate are on too; no record contains the node's own identifier; the USB console puts `[<id>]` in front of every line once the firmware has given it the identifier; the radio library's log calls no longer print it, and the simulator's logger takes it from a wrapper around each node's tasks. The line the probe and the analyzer read keeps its form, `[LEVEL] module: [id] text`.

**Given** a cause that the code reduces on the way to the outcome (DEC-628)
**When** logging is on
**Then** a cause type carries it to the place of the record; with logging off the type has size zero, and same-path builds show no difference in flash, static RAM or stack.

**Given** records 2 (phase change) and 7 (new head)
**When** they are built as the first two of the catalogue
**Then** each has a test on the capture logger with a mutant (DEC-592), and they are the ones on which flash and stack with logging on are measured (DEC-629).

**Given** the compile-time feature gate
**When** a build turns the crate's logging feature on or off
**Then** the feature removes all log calls of the crate or keeps them all; the level is chosen at run time by the deployment's logger (`log::set_max_level`), and a record above it is not formatted. `log`'s own level features are not used: they hold for the whole binary and would silence the radio's measurement lines (DEC-625). The flash and stack of the node with logging on are measured in this story (NFR13 / NFR14). *(reconciled 2026-12-25)*

**Given** the trait-based sink contract
**When** a deployment installs its logger
**Then** the record destination is the `log::Log` implementation the deployment binary installs: the USB console in the firmware, the analyzer's input in the simulator, a capture buffer in tests; the module names no concrete sink. A gap-free sequence holds for tests and the simulator only (DEC-625). *(reconciled 2026-12-25)*

**Given** any emitted record
**When** it is captured
**Then** it carries deterministic identifying parameters sufficient to reconstruct the event **without inspecting any other module state** (for example: block hash + sequence, transaction hash, branch-tip identity, outgoing/incoming tip + common ancestor for chain switches, pre-reset accumulated vote for penalties).

**Given** the relationship to the FR65 introspection getters
**When** the observability surface is considered as a whole
**Then** the FR64 record stream is the **sole** surface for inspecting detailed internal *behavior*, complementary to the separate FR65 feature-gated state *getters* (Epic 1 §3.5) and the queries; no other event stream or chain-switch ring buffer exists.

### Story 11.2: Log Records of the Node, the Blocks and the Branches (FR64)

> **Create-story, ratified 2026-12-26 (DEC-644..649):** the typed error is part of the verdict in every build; a repeating fault is written when it differs from the last one written; a node without a readable control plane is not initialized, whatever its slots contain; a block whose later read fails at a restart is left out; record 32 stands only at guards that neither an input nor a storage fault can reach; record 4 has no start line, because the `phase` line of DEC-641 is its start.
>
> **Epic-start pass 2026-12-25, ratified; applied to the text below.** The event list is the catalogue of PRD FR64 (E11-3, DEC-628); this story builds its records 1, 3–6, 8–16, 31 and 32, Story 11.6 the others (E11-4, DEC-629); the seed fingerprint of 11.3 comes here (E11-5, DEC-630).

As a blockchain-module developer,
I want the records of the node's phases, its blocks, its branches and its faults written at the place where each takes effect, with the exact cause,
So that the log explains why two nodes hold different chains and why a node is stuck (FR64).

**Acceptance Criteria:**

**Given** records 1, 3–6, 8–16, 31 and 32 of FR64's catalogue
**When** the event of a record occurs
**Then** the record is written once, at its level, with the fields the catalogue names; each has a test on the capture logger with a mutant (DEC-592).

**Given** a refusal, a deletion, a switch that is not taken or an exit from Ready
**When** its record is written
**Then** it names the exact cause: the Tier 1, Tier 2 or Tier 3 rule, the configuration mismatch (`chain-config-mismatch-discarded`, FR17), the window (`long-disconnect-detected`, FR60, with its fields), the storage error, or the reason the node left Ready.

**Given** a storage scan that meets the same faulty slot again and again
**When** record 31 is written
**Then** it is written again only when the fault differs from the last one written, and success at the same place forgets it (DEC-645), without state in a build without logging.

**Given** the construction of the module
**When** `init` runs
**Then** it writes the seed's fingerprint, the leading bytes of `SHA-256("MoonBlokz/seed-fingerprint/v1" ‖ node_seed)`, in a record of its own, and never the seed (DEC-377, DEC-630).

**Given** a store whose control plane cannot be read
**When** the node starts
**Then** the restart refuses it, whatever its slots contain (DEC-646).

**Given** the radio-originated intake outcomes — `ReceiveBlockOutcome`, `ReceiveTransactionOutcome`, `ReceiveSupportOutcome`
**When** an outcome is produced
**Then** it carries no cause. `Rejected` only distinguishes `InvalidEvidence`, `OutOfWindow` and `Unstorable`; `Deferred` keeps only the FR9 pacing `remaining_wait_time_ms`; a transaction's `Deferred` / `Rejected` carry nothing. Every granular cause that intake code knows today (the `Tier1Failure` kind, the chain-config mismatch, the trust-anchor violation, the storage failure) is emitted as an FR64 record at the same point instead. Local-interface outcomes (FR55) keep their reasons. A valid block that storage fails to persist stays `Rejected(Unstorable)` (DEC-463, which replaced DEC-034). *(Added 2026-10-12, Project Lead decision: causes are logged, not returned over the radio; reconciled 2026-12-25.)*

### Story 11.3: Seeded-PRNG Construction Input & the Replayable-Randomization Contract (FR63) — closed without a dev-story

> **Epic-start pass 2026-12-25, ratified; applied to the text below.** closed without a dev-story; its contract is built (E11-5, ratified).

As a blockchain-module developer,
I want the 32-byte `node_seed` construction parameter to be a replayable construction input from which every random stream of the module is derived, with a fixed seed in test/sim and a per-node entropy seed in production,
So that all randomized behavior is reproducible under replay while preserving the intended cross-node divergence in real deployments (FR63).

**Acceptance Criteria:**

**Given** the 32-byte `node_seed` parameter
**When** the module is constructed (`init`)
**Then** the seed is accepted as part of the **replayable construction inputs** — not a runtime event — and every derived stream evolves deterministically from it for the entire module-instance lifetime; no external input outside the FR63 event set and the construction inputs shall influence module state during replay.

**Given** the §2.3 sub-seed derivation hierarchy
**When** the module and its sub-crates initialize
**Then** the blockchain keeps no root: it derives one stream or salt per consumer (`mempool`, `support-dedupe`, `redissemination`, `replenishment`, `exchange`, `exchange-limit`; DEC-377), so a draw on one never moves another. The vote crate and the FR50 replay take none. *(reconciled 2026-12-25)*

**Given** every randomized behavior in the module (notably FR31 / FR33 mempool eviction)
**When** it makes a random choice
**Then** the choice is drawn from the seeded PRNG — never from a wall clock, a hardware read, or any un-seeded source — so that an identical seed + identical sequence + identical initial state yields byte-identical randomization outcomes.

**Given** the test/simulation vs real-world seed-source split
**When** the module is constructed in each environment
**Then** test and simulation environments initialize the seed to a fixed, known value (AR16) so replays are byte-identical, while a real-world node derives it in the node runtime from its private key and per-boot hardware entropy (DEC-377), preserving the cross-node randomization divergence that downstream FR33 / FR43 tie-breaks rely on.

**Given** the FR55 local transaction-creation event in a replay
**When** it is replayed
**Then** the vote target is represented **solely** by the transaction payload's `vote` field (the module never resolves the vote target itself), so this surface introduces no non-deterministic external read and the replayed payload is the full caller-supplied signed transaction — keeping the FR55 event a deterministic replay input.

### Story 11.4: Deterministic Replay Harness & Byte-Identical Reproduction Guarantee (FR63)

> **Epic-start pass 2026-12-25, ratified; applied to the text below.** the event list gains the restart and the read calls, and storage faults belong to the initial state (E11-6, ratified); the harness is a test module of the crate and compares every field (E11-7, ratified); it takes over the seed tests of 11.3 (E11-5, ratified).
>
> **Create-story 2026-12-27, ratified:** `stored_block` joins the events (DEC-656); what two seeds may differ in (DEC-657); one fixed digest for each signature scheme (DEC-658); no second read before a corrupt slot is released (DEC-659). **Code review, ratified:** a fault can be listed for every operation of the storage (DEC-660).

As a blockchain-module developer,
I want an AR16 std-host replay harness that re-executes a recorded event sequence (the externally supplied event types) against an identical initial state and a fixed seed and asserts identical module state, identical outbound outcomes, and an identical FR64 captured-log sequence,
So that FR63 deterministic replay is a verified, testable guarantee rather than an aspiration (FR63 / NFR5).

**Acceptance Criteria:**

**Given** the replay-friendly event sequence
**When** it is assembled
**Then** it consists of FR63's events: block intake, transaction submission, the top-mempool exchange, support intake, local transaction creation (the full signed transaction of FR55), genesis (FR54), time-driver ticks (FR46), restarts over the same storage, the read calls of FR40–FR42, and the read of a block given out to be sent (`stored_block`, DEC-656), each with its `now` where it takes one; plus the construction inputs with the fixed seed. The initial state includes an in-memory storage with a fixed list of accesses that fail (DEC-631).

**Given** the comparison of two runs (DEC-632)
**When** it is written
**Then** it is a shared helper in the crate's tests that takes `Blockchain` apart without a rest pattern, compares every field, names the one that differs, and also compares the storage's slots, head marks and configuration block, the loaded configuration, and the mempool's entries and random stream; `init_is_equivalent_to_new` uses it.

**Given** one sequence and two different seeds (from Story 11.3)
**When** both are run
**Then** while the node only receives they differ only in the randomized choices of FR13, FR26, FR33, FR43 and FR46: chain, projections, votes and storage are equal; a block the node creates from another mempool may differ, and a peer accepts either (DEC-657).

**Given** the identical sequence re-executed against an identical initial state and identical seed
**When** replay completes
**Then** it produces identical module state **and** identical outbound outcomes, including FR10 block-intake outcomes, FR10 / FR16 transaction-submission outcomes, FR55 local transaction-creation outcomes, FR34 derived-state projections **including the per-block available-UTXO bitfields**, and the output of every available-UTXO bit recomputation triggered by FR35 / FR39 chain-switch reconciliation.

**Given** the FR64 in-memory capture sink (Story 11.1)
**When** two replays of the same sequence are compared
**Then** the captured structured-log sequences are identical record-for-record, providing a second, fine-grained reproduction-assertion surface alongside the state + outcome comparison.

**Given** the controlled monotonic clock of the AR16 harness
**When** time-driver ticks are replayed
**Then** the module acts only on the caller-supplied monotonic `now: u64` (never a wall clock), so the harness fully controls the timeline and the embassy timer of the production bridge plays no role in replay — the embassy-free seam that makes the module replay-testable in isolation.

**Given** the deliberate non-deterministic paths (FR33 eviction, FR43 final pick, FR13 re-dissemination)
**When** they are replayed under a fixed seed
**Then** they reproduce **exactly** (because they are deterministic functions of the seeded PRNG), and the cross-node divergence they produce under different production seeds is explicitly **outside** the FR63 same-seed guarantee — divergence is intended network-level behavior, not a replay failure.

### Story 11.5: Single-Crate Simulator Parity & the Validation-Bypass Prohibition (FR62)

> **Epic-start pass 2026-12-25, ratified; applied to the text below.** the device side is a run of the existing bench (E11-8, ratified); the guard is a test in the blockchain crate (E11-9, ratified).
>
> **Taken over from Story 11.1 (2026-12-26):** with a board attached, the bench run also measures the time of one head record, with room in the queue and with a full one (11.1 AC8.4), and shows the console's count of lost lines (11.1 AC5.3, AC5.4).
>
> **From Story 11.4 (2026-12-27):** the fixed list of `cfg` conditions includes the mempool's `test-oracle` feature, as it does the vote crate's (DEC-634). That logging changes no answer and no stored byte is shown by the digest of `src/api/tests/rerun.rs`: the same constant holds with logging off and on (DEC-658). The sessions there reach genesis, an eviction, a replenishment request, a local transaction and a chain switch, and can be the source of the five new bench sessions.

> **Narrowed 2026-12-24 (DEC-612); this note wins over the ACs below.** The story proves parity at the level of the crate: the same build on the std host and on the device, byte-identical results, the no-bypass guard, and many `Blockchain` instances in one host process. Embedding the node runtime in `moonblokz-radio-simulator`, wrapping `run` there with the simulator's time driver (the `embassy-time` duplicate-driver item of `deferred-work.md`), and confirming the support-message airtime of AR-007 / AR-023 (DEC-328) move to Story 12.11. "The simulator" in the ACs below means a std-host harness.

As a blockchain-module developer,
I want the same `moonblokz-blockchain` crate build to run on both the RP2040-LoRa target and the std-host simulator with no fork and no validation-bypassing conditional compilation, with feature-flag variation confined to the external-crate backend layer,
So that what the simulator exercises is provably the same chain logic that ships on the device (FR62).

**Acceptance Criteria:**

**Given** the simulator embedding
**When** the crate is built for the std host
**Then** it is the **same** `moonblokz-blockchain` crate build used on the RP2040-LoRa runtime — **no** simulator-specific fork and **no** conditional-compilation path inside `moonblokz-blockchain` that bypasses validation, scheduling, or chain-switch reconciliation logic (confirming the §10 compatibility matrix: `no_std` runs on a std host, no `'static` requirement, no `alloc` dependency, and an owned const-generic `Blockchain` instance permits multiple parallel simulated nodes).

**Given** what may differ between device and simulator: the storage backend, the radio with its device, the time driver, the entropy source and the log sink (DEC-634)
**When** the simulator and embedded builds differ
**Then** the difference is confined to feature-flag selections **on those external crates** covering platform-specific functionality, and the trait contracts, function signatures, type shapes, and semantic behaviors those crates expose to `moonblokz-blockchain` are **identical** across both builds — the signature scheme and the block size are the same on both sides.

**Given** the determinism constraint
**When** the simulator selects backends and feature flags
**Then** it is **not** permitted to enable any flag or back-end implementation that relaxes deterministic behavior, reorders events, or weakens validation; the only permitted compile-time variations are the semantically-inert FR64 logging gate (Story 11.1) and the FR65 introspection gate (Epic 1).

**Given** the validation-bypass prohibition
**When** `cargo test` runs in the blockchain crate
**Then** a test reads the source of the blockchain, mempool, vote, configuration, VM, chain-types and crypto crates and fails on any `cfg` outside the fixed list of DEC-634 and DEC-663; a mutant for each class of forbidden condition shows that it can fail.

**Given** the FR63 determinism guarantee (Story 11.4)
**When** the bench replays its records on the RP2040 and on the host (DEC-633)
**Then** the digest of every complete outcome with its `NextCall`, and of the query answers at the end, is equal; Schnorr runs on all variants, with five new sessions (genesis, a mempool eviction, a replenishment request, a local transaction, a chain switch), each BLS scheme once on the creation variant. On the host the same sequence gives equal state and outcomes with logging on and off.

**Given** the multi-node simulator
**When** many `Blockchain::<...>` instances run on the std host
**Then** the blockchain requires **no** `'static` queues and **no** `Box::leak()` on blockchain state (each simulated node owns its instance), confirming the §10 "Critical" property that distinguishes blockchain from the radio-lib's `Box::leak()` requirement for radio queues.

### Story 11.6: Log Records of Block Creation, Support and Transactions (FR64)

> **From Story 11.2 (2026-12-26):** the bound of repeating faults (`Told`, DEC-645), the words of the typed errors (`src/why.rs`) and record 32's rule (DEC-648) are built and apply here too. Record 28 also covers a tail whose hash cannot be read outside a restart (`deferred-work.md`, "Story 11.2 dev-story").
>
> **Added 2026-12-25 by the epic-start pass (E11-4, DEC-629):** the second half of the original Story 11.2. It runs right after 11.2, before 11.4.

As a blockchain-module developer,
I want the records of the node's own blocks, of support, twins, transactions, the messages between nodes and the steps of trials, including those of the mempool and the vote crate,
So that the log explains why a node creates no block and where a transaction went (FR64).

**Acceptance Criteria:**

**Given** records 17–30 and 33 of FR64's catalogue
**When** the event of a record occurs
**Then** the record is written once, at its level, with the fields the catalogue names; each has a test on the capture logger with a mutant (DEC-592).

**Given** a block that is due but not made, or refused by the node itself
**When** record 18 is written
**Then** it names the kind, the step and the exact cause, for each cause that `Creation::Refused` hides today.

**Given** a transaction that enters, changes state in or leaves the mempool
**When** records 26 and 27 are written
**Then** they can be followed by its hash from arrival to confirmation, eviction, expiry or refusal; an eviction names its victim (written by the mempool crate).

**Given** a trial: a creation dry-run, the evaluation of a side branch, a chain switch
**When** `trace!` is on
**Then** its start and end records frame the vote steps and mempool moves inside it (DEC-627), and a trial that is undone leaves no record above `trace!`, except an eviction, which is final, and the switch's own end record.

**Given** the whole catalogue
**When** 11.6 closes
**Then** one test runs a scenario under the capture logger and shows that no record contains the seed, received text or the node's own identifier, and the records of the scenario tests together cover all 33 entries.

### Story 11.7: One Repository for the Linked Crates and the Public Front Page

> **Added 2026-12-25 (Project Lead), after the epic-start pass.** It runs after 11.5, whose parity run and 11.4's replay show that the move changed no behavior, and before 11.8 *(added 2026-12-29)*, the retrospective and the chores of Epic 12, which touches nearly every crate. `chore-radio-lib-fresh-clone-build` runs before it: without that fix the firmware does not build from a fresh clone. Scope and outline only; the ACs are settled at its create-story, which also registers the decision in the knowledge base.
>
> **Create-story 2026-12-29:** the acceptance criteria and the decisions D1 to D6 are in `implementation-artifacts/11-7-one-repository-for-the-linked-crates.md`.
>
> **Extended 2026-12-29 (Project Lead):** `moonblokz-info` and `moonblokz-model` join the repository as well (DEC-665), and the local clone stands in `moonblokz-project/` beside the private repositories (DEC-671).

As a developer who meets MoonBlokz for the first time, and as its maintainer,
I want the crates that link each other by path in one repository,
So that everything builds from one clone, a change across crates is one commit and one pull request, and one commit names the whole source of a build (O-047).

**Scope.** Fourteen repositories move with their history into `moonblokz/moonblokz` (GitHub organisation and repository created by the Project Lead on 2026-12-25), which is also the project's public front page:

- `crates/`: chain-types, crypto-lib, vm, configuration, vote, mempool, storage, blockchain, radio-lib, node-runtime;
- `firmware/`: node-rp2040;
- `tools/`: radio-simulator;
- `moonblokz-info/` and `moonblokz-model/`: the knowledge base and the formal models *(added 2026-12-29)*.

The crates keep their names and their path dependencies. The telemetry tools stay in their own repositories until Story 16.8 (DEC-673), and `rp-usb-console` stays in its own; the firmware reaches it by git (DEC-668).

**The public front page** *(added 2026-12-25, Project Lead)*, in English, written for a reader who does not know the project:

- `README.md`: what it is and why (local resilience first), a picture of the simulator, the status with what works and what is planned kept apart, how to try the simulator without hardware, the map of the repository, where to follow the project; it says that the project is not ready for real value and that there is no token sale;
- `ROADMAP.md`: the milestones in plain words, without dates and epic numbers;
- `CONTRIBUTING.md` and `SECURITY.md`: where to ask, what helps now, how to report a vulnerability;
- `SUPPORT.md` *(added 2026-12-26, Project Lead)*: how to learn more and get questions answered: first by asking one's own AI assistant with `moonblokz-info` added to it, then by writing to him, and everyone is welcome to write. The README and `CONTRIBUTING.md` link to it. The full text is in [support-draft.md](./support-draft.md): edit it in from there after trying its steps;
- `docs/how-it-works.md`: one or two pages with a figure, linking to `moonblokz-info` for the details instead of copying them;
- `docs/verification.md`: that the development is heavily AI-assisted, and how the code is checked (formal models, tests in every signature scheme, mutation runs, Miri, footprint and board measurements), and what these checks do not cover;
- `AI.md` *(added 2026-12-26, Project Lead)*: his personal declaration on how and why he uses AI, linked from the README in one sentence. The full text is in [ai-declaration-draft.md](./ai-declaration-draft.md): edit it in from there, refresh its numbers and check its links. It covers the why and his own part in the review; the checks themselves stay in `docs/verification.md`, so neither repeats the other;
- the picture GitHub shows when the repository is shared.

**Done when**

1. the simulator, the firmware and the tests of every crate build from one fresh clone, in an empty folder;
2. every crate passes the same tests as before the move, with the same counts, in every signature scheme;
3. the replay of 11.4 and the host and board digests of 11.5 are the same as before the move;
4. a new footprint baseline is recorded and every difference from the old one is explained (the build path alone shifts the figures);
5. the scripts, the `cfg` guard of 11.5 (it reads the sources, the manifest and the `.cargo/config.toml` of seven crates, found beside the blockchain crate; a manifest or a `.cargo/config.toml` at the root of the new repository applies to all of them and has to be read too, DEC-664), the comparison of every answer (`bench.py --emulated`, DEC-662: run it before and after the move, also with both BLS schemes), the `AGENTS.md` files, the `repository` fields and the paths in the knowledge base point to the new place;
6. the old repositories point to the new one in their READMEs and are archived. Archiving is the last step and needs the Project Lead's separate approval;
7. the front page is in place: the commands in the README were run as written in an empty folder, every number and claim was checked against the knowledge base, and the Project Lead approved the texts.

**Not in scope:** changes to the code's behavior, publishing on crates.io, committing `Cargo.lock` (DEC-295, Epic 13); the user documentation, the tutorials, the "build your network" path and the website (Stories 13.7–13.9), and downloadable releases (13.6).

**Notes for the create-story**

- At the start no repository of the twelve has an open pull request or an unmerged branch.
- `cargo test --workspace` would switch on the signature schemes and block sizes together, although they exclude each other; crates are tested by separate calls. Whether there is one Cargo workspace, several or none is settled there.
- Four repositories have their own `.cargo/config.toml`, which cargo reads by the folder it is started from.
- The simulator's README names `scenes/example.json`; on 2026-12-25 `scenes/` held only the folders `analyzer` and `simulation`. Its screenshot is from September 2025.
- Rejected alternatives, for the register: git dependencies between the repositories (a change across crates needs a chain of pull requests, and a path dependency does not work inside a crate fetched by git); publishing every crate on crates.io (it refuses a crate with a git-only dependency such as `lora-phy`, and its versions are permanent while the interfaces still change); leaving it as it is (nothing that links a sibling builds from one clone).

### Story 11.8: Capacity Profile, and Public Keys Read from Flash Instead of a RAM Array

> **Added 2026-12-29 (Project Lead).** It runs after 11.7, in the new repository, and before the retrospective. It is separate from 11.7 because that story must not change the code. Scope and outline only; the ACs are settled at its create-story, which also registers the decision in the knowledge base.

As a node operator on a small device,
I want the node to read a public key from the stored block that holds it, when it needs the key,
So that the RAM of the key array is free, a build with either BLS scheme has room for the default 1 000 nodes, and the numbers of supported nodes and stored blocks are chosen on purpose.

> **Order changed 2026-12-30 (Project Lead, DEC-676).** Part 2 comes first, with today's capacities. Then Part 1 is done from measured values: the flash kept free above the code as a reserve and for the user's code, the RAM that is left, and from the two the best `MAX_NODES` and `MAX_BLOCKS`. The proposal is discussed, and the result is the new default. Where the text below says otherwise, this note holds.

**Part 1: which capacities make sense** *(added 2026-12-29, Project Lead)*. Think through, from what is known today about RAM and code flash, the most sensible number of stored blocks (`MAX_BLOCKS`) and of supported nodes (`MAX_NODES`) for each signature scheme on the RP2040. The two are decided together, because they share the same RAM:

- **RAM.** A node costs 18–19 B without its key (about 51 / 114 / 66 B today); a block slot costs 52 B in the block table, as much as almost three nodes. The rest is fixed per scheme, mostly the stack.
- **Flash.** A block slot takes 2 KB. 728 KB are left for code, and the image is 239 216 / 312 780 / 308 444 B (`schnorr` / `bls-min-sig` / `bls-min-pk`, with logging). Today about 494 / 423 / 427 KB is therefore unused, room for at most about 247 / 211 / 213 more slots, which would cost about 11–13 KB of RAM.
- **What is still to come.** The radio, the local interface and the rest of Epic 12 need RAM, stack and code flash. The reserve kept for them is stated, not assumed.
- **What the protocol needs.** `MAX_BLOCKS` is 654 = `W + 3·H` at the defaults `W = 504`, `H = 50` (DEC-560), and a chain is accepted only with `W + 2·H ≤ MAX_BLOCKS`. More slots are useful only with a longer window or horizon, or as room for rival branches. More nodes take more of the window for balance blocks: 1 000 nodes need at least 26 / 63 / 36 blocks of it (39 / 16 / 28 entries a block), 2 400 nodes with `bls-min-sig` 150.
- **What it costs in time.** A longer window makes a join and the scans over the window longer.

The result is a table of the sensible combinations for each scheme, with one recommended profile and its reserves, and an answer to two questions: do all schemes get the same `MAX_BLOCKS`, and do the chain defaults (`max_node_count` 1 000, `W`, `H`) stay. The Project Lead decides on it after Part 2, whose measurements it uses (DEC-676).

*(Added 2026-12-29, Project Lead.)* Most users are expected to run their own code beside the node (Story 13.11). The reserve therefore also names a share for that code, and the table shows what it costs in nodes and blocks.

**Part 2: public keys from flash.**

**Why it is possible.** `NodeInfoState` holds every registered node's public key in RAM (32 / 96 / 48 B a node with `schnorr` / `bls-min-sig` / `bls-min-pk`). It also holds `seed_source_idx`, the slot of the block that last seeded the node: a balance block that lists it, or the block with its registration. That block contains the key, so the array is a copy. One block read takes 1.7 / 2.3 / 1.8 ms on the RP2040 (DEC-421); one signature check takes 209 ms with Schnorr and about 12 s with BLS.

**Expected gain** (estimates from the footprint of Story 11.6, with an unchanged stack peak; to be measured):

| Scheme | RAM freed at today's `MAX_NODES` | Largest `MAX_NODES` that fits today | Without the array |
|---|---:|---:|---:|
| `schnorr` | 32 000 B (1 000 nodes) | ~1 300 | ~3 500 |
| `bls-min-sig` | 24 768 B (258 nodes) | ~380 | ~2 400 |
| `bls-min-pk` | 10 128 B (211 nodes) | ~450 | ~1 650 |

The schemes still differ because their stack needs differ. These are RAM limits, not recommended network sizes: every node has to be listed again in a balance block within the window.

**Scope.** Part 1 is an analysis and a decision. In Part 2 the `public_keys` array is removed. Every reader gets the key from the seed-source block. No key cache is built: this replaces the "LRU public key cache" idea of architecture §12.3.

**Done when**

1. the Project Lead has decided the capacity profile of each scheme from the analysis of Part 1, and the build uses it, confirmed by the measurements of point 8;
2. no per-node public key is held in RAM;
3. a failed read is a local fault, distinct from "this node has no known key". It never makes a block or a transaction trusted unchecked, and never counts as evidence that one is invalid. Today `None` from `verify_block_creator_signature` means one or the other, depending on the phase;
4. a key registered in the block being applied is found in that block's own bytes, because the block is saved only after the step has judged it;
5. a node whose seed source was released (`SEED_SOURCE_RELEASED`) has a defined answer. Today its key survives in RAM; on a valid chain the case does not occur;
6. a registration of an already registered key is still refused, with the cost of the search measured or bounded;
7. for the same inputs the node gives the same answers as before: the tests pass in every signature scheme, and the recorded digests are unchanged (DEC-658, DEC-662);
8. the footprint is measured in every scheme, with the stack peak, and the time of a block's validation is measured on the board;
9. the knowledge base is updated: the decision with its rejected alternatives, the wording of FR34 (the public-key mapping is a derived projection there), architecture §7 and §12, system constraints §3.

**Not in scope:** the block and message formats, which do not change; keeping parsed and validated keys to save the repeated decompression (deferred-work).

**Notes for the create-story**

- **Open: the uniqueness check of a registration** (`key_is_registered`) is the one operation that becomes clearly more expensive: it has to read every seed-source block, at least 26 blocks at 1 000 nodes with Schnorr (about 45 ms), and about 1 s when the sources are spread over a window of 500. At transaction intake it runs before the signature check, so junk registrations could keep a node busy: settle the order there. Start with the plain search; a 2-byte fingerprint per node is the fallback.
- **For Part 1:** 1 000 nodes for both BLS schemes is a natural candidate, because a build joins only chains with `max_node_count` at or below its `MAX_NODES` (DEC-228) and the default is 1 000.
- A changed `MAX_BLOCKS` moves the start of the storage region, so a board flashed earlier has to be initialised again (as in Story 9.6).
- The read buffer (one block) should live in its own frame that ends before the signature check, so that the two do not add up on the stack. `aggregate_supports` holds references to up to 50 keys today and would need copies (1.6 / 4.8 / 2.4 KB).
- The balance snapshot check and the creation of a balance block read one key per entry. Entries follow the order of their seed sources, so neighbours often share a block.
- Check the tests that count block reads or inject a storage fault at a given read: their read numbers shift.
- Rejected alternatives, for the register: keeping the array (it repeats what storage holds, and limits the BLS builds to a few hundred nodes); a RAM cache of recently used keys (extra state and code to save a read that costs under 1 % of the signature check that follows it).

## Epic 12: Node Runtime, Simulator & Test Network (AR12)

> **Extended 2026-12-24 (Project Lead, DEC-612).** The epic closes when one scenario runs both in the simulator and on four real nodes attached over USB, and ends with the same chain on every node: genesis, registrations, transactions, blocks by several creators, the window moving past its first blocks, a node restarted and caught up, a node lost and its slot filled by an approved fallback creator. In the simulator every node can be opened and inspected.
>
> **Order, after Epic 11 is closed:** the three open chores (the fourth, `chore-radio-lib-fresh-clone-build`, runs before Story 11.7) → 12.16 → 12.18 → 12.17 → 12.6 → 12.19 (DEC-717) → 12.9 → 12.10 → 12.11 → 12.7 → 12.12 → 12.13 → 12.14 → 12.8 → 12.15. The simulator base (12.11) comes before the hardware network (12.12) because logic errors are cheaper to find there and the same scenario serves both.

> **Radio library, placed 2026-12-26 (Project Lead, DEC-643).** Two stories come before 12.6: the full code review of `moonblokz-radio-lib` (12.16), then its external interface together with its buffer sizes (12.17). 12.6 connects the blockchain to that interface and measures the node's RAM with the radio linked, so both are settled first. Rejected: everything inside 12.6 (already large, and the review's faults would mix with those of the wiring); three separate stories (the buffer sizes follow from the interface and would be calculated twice); the review at the end of the epic (12.6, the simulator and the USB network would be built on unreviewed code). Accepted cost: 12.6 starts two stories later, and the review also covers code that 12.17 may rewrite.

> Added 2026-11-19 (Project Lead, Story 6.9 D3). The AR distribution assigned AR12 to E1 + E11, but neither built it: `moonblokz-node-runtime` does not exist, architecture §13 tasks 4 and 10 are open, and the node's `core1_task` is an idle loop. This epic owns the bridge. Placement (Epic 6 retrospective, 2026-11-23, DEC-285): Story 12.1 runs ahead of Epic 7, as 9.1 ran ahead of Epic 6, once the Project Lead has created the `moonblokz-node-runtime` and `moonblokz-node-rp2040` repositories (DEC-288); the radio mapping and the `NextCall` loop stories run after Story 8.4. Story 12.1 also puts `tools/footprint` under version control in `moonblokz-node-rp2040` (DEC-287). Only Story 12.1 is defined now; the radio ↔ blockchain mapping (FR66) and the full `NextCall` scheduling loop (after Story 8.4) become stories when the epic is planned.

*FRs covered: FR68 (runtime side of the key boundary), FR59 (boot). Relevant ARs: AR2 / AR17 (the `moonblokz-node-runtime` crate and its wiring into `moonblokz-node-rp2040`), AR12 (bridge, two-core split), AR11 (the bridge supplies an unpredictable `prng_seed`, Story 6.5).*

> **Epic 7 retrospective, 2026-12-01 (DEC-401):** Story 12.3, the RP2040 per-block timing bench, runs after the Epic 8 epic-start pass and before Story 8.1's create-story. It takes over the per-block timing list that Epic 7 parked on the radio story and the DEC-319 restart count and ruling; the radio mapping and the `NextCall` loop stay after Story 8.4.

> **Epic 7 reconciliation, 2026-11-26:** the Epic 12 remainder owns the watchdog, the resetting `HardFault` handler and a boot-loop counter (DEC-322; built in Story 12.4 at the Project Lead's request, DEC-431), and re-genesis over a partial genesis (DEC-323). Before the radio story: the `"MBCFG"` content-signature tag (DEC-321; built 2026-12-30), the rp2040 storage repair fixes (DEC-324; built 2026-12-30) and the full-store restart-latency ruling (DEC-319, O-048). The radio story also takes the E7-11 parse mapping (DEC-313) and AR-024's rating.

### Story 12.1: Node Boot Path — Control Plane, Signing-Key Handoff, Blockchain Task on Core 0 (AR12; FR68, FR59, FR54)

*Sprint key keeps its original slug (`…-blockchain-on-core-1`); the title follows DEC-289.*

> **Reconciled at create-story (2026-11-23), story file wins:** D1 — on the RP2040 flash erase/program works only from Core 0 (`embassy-rp` 0.8 `InvalidCore`), so the blockchain task runs on **Core 0** and the USB console (later the radio) on Core 1 (amends DEC-137 / DEC-254); D2 — the runtime is a generic `async fn` holding the `Blockchain` slot in its task future, and the **board** (not the runtime) loads the key and builds the crypto instance; D3/D4 — anchor and genesis chain-config baked at build, genesis by `/G_<currency>_`; D5 — `process_genesis` checks the FR68 key pairing; D6 — `/I` validates the key; D7 — no `Cargo.lock`/pins during development; D8 — seed from `RoscRng`. See `implementation-artifacts/12-1-node-boot-path-control-plane-signing-key-handoff-blockchain-on-core-1.md`.

As a node-firmware developer,
I want the node to boot the blockchain from the storage control plane, with the signing key handed from storage directly to the crypto module,
So that a provisioned node runs the chain, and the blockchain module never receives the key (FR68).

**Acceptance Criteria:**

**Given** a provisioned node (control plane initialized through `/I_<node_id>_<key>_` → `storage.init`)
**When** it boots
**Then** the board binary, on Core 0 (DEC-289), reads `own_node_id` with `load_control_data()`, obtains the key with `load_private_key()` (Story 6.9, a backend method outside `StorageTrait`), constructs the scheme's crypto instance from it, and awaits the runtime's `run` in its blockchain task, which constructs the blockchain in its task future (DEC-290) with that crypto instance, the lent storage and `local_node_id = own_node_id`. No key value is passed to the blockchain, and the board keeps no copy of the key beyond the crypto constructor call.

**Given** the constructed blockchain
**When** boot continues
**Then** the runtime calls `initialize_from_storage` and arms its timer from the returned `NextCall`.

**Given** an unprovisioned node
**When** it boots
**Then** it waits for provisioning as today, and `load_private_key()` is not called before `storage.init` succeeds.

*Scope: new `moonblokz-node-runtime` crate (architecture §1.4), `moonblokz-node-rp2040` (`main.rs`, `Cargo.toml`: a direct crypto dependency with the scheme features). Precondition: the `moonblokz-node-runtime` and `moonblokz-node-rp2040` GitHub repositories exist (the user creates them). Split (DEC-288): the runtime is hardware-independent (embassy tasks generic over radio device, storage backend and crypto; shared with the simulator), the board binary owns the executor, the cores, the peripherals and the per-scheme profile, and spawns the runtime's tasks. To refine at create-story: the source of `node_zero_public_key` (firmware-baked, architecture §3.6 init rationale #1), the `prng_seed` source, and the genesis (`process_genesis`) trigger for node #0.*

### Story 12.2: Node Stack Diet — Genesis Path, Storage Chain-Config RMW, BLS Hash-to-G2 (NFR1; DEC-297)

As a node-firmware developer,
I want the deepest stack paths that Story 12.1 measured on the node to shrink,
So that the RP2040 profiles return to the probe-model node counts (`MAX_NODES` 1 000 / 258 / 211) that Story 12.1 had to re-fit to 800 / 240 / 95.

> Added 2026-11-23 (Project Lead, Story 12.1 footprint stop signal, DEC-297). Measured on the node ELF (Story 12.1, `story-12-1-review.footprint.json`): blockchain stack peaks 39 872 / 50 400 / 66 096 B. The deepest paths are node #0's genesis (`process_genesis` inlined into the runtime's `found_chain`, an 18.6 KB frame), the storage's chain-config read-modify-write on rp2040 (about 17 KB, also reached at every node's FR8 lock), and for `bls-min-pk` the hash-to-G2 signing (`bls12_381` `map_to_curve_simple_swu`, a 26.3 KB frame); the blockchain task's pool carries about 4.5 KB of by-value arguments and its poll frame about 4 KB.

**Acceptance Criteria:**

**Given** the Story 12.1 measurement
**When** the story lands
**Then** each targeted path is re-measured on the node ELF with `footprint.py --scheme S`, every change keeps the stored bytes and the behavior identical (tests and the 6.9 control-plane goldens unchanged), and the profiles are re-fitted to the largest counts that then fit, the Project Lead confirming any count below 1 000 / 258 / 211.

*Scope: `moonblokz-blockchain` (`process_genesis` temporaries), `moonblokz-storage` (rp2040 `set_chain_configuration` read-modify-write), `moonblokz-crypto-lib` (the hash-to-G2 frame, if reducible without changing signatures), `moonblokz-node-runtime` / `moonblokz-node-rp2040` (argument copies, the poll frame). Order relative to Epic 7: decided by the Project Lead (it does not block Epic 7, but Story 7.4 links the mempool into the same budget).*

### Story 12.3: RP2040 Per-Block Timing Bench — Epic 7 Timing List, Restart Count, DEC-319 / DEC-349 Rulings (NFR1, FR59; DEC-401)

As the Project Lead,
I want the per-block paths the node will run measured on the RP2040 itself before Epic 8 builds block creation on them,
So that the restart-latency mitigation (DEC-319, O-048) and the window-scan fallback (DEC-349) are ruled on hardware numbers, not host extrapolations.

> Added 2026-12-01 (Epic 7 retrospective, DEC-401). Epic 7 parked about twelve RP2040 timing items on the Epic 12 radio story's timing list (`deferred-work.md`, Epic 7 sections: 7.2, 7.3 ×3, 7.4, 7.5, 7.6 ×2, 7.7, 7.9), only host figures exist, and `receive_block` / `receive_transaction` are not linked into the node. Runs after the Epic 8 epic-start pass, before Story 8.1's create-story.

**Acceptance Criteria:**

> **Amended 2026-12-01 by Story 12.3's create-story (DEC-414..418):** the bench measures unit times on the production profile over small stores the existing fixtures build (genesis-anchored, W8 and W16 window-anchored, an approval run, a full mempool) and gives the `W = 500`, `H = 50` figures as count models × unit times with a W8 / W16 linearity check (DEC-414); internal steps by difference between public calls (DEC-415); DEC-319's count by model (DEC-416); `evaluate_support` through its parts, the grace-expiry call itself in 8.5 (DEC-417); a second, feature-gated binary in `moonblokz-node-rp2040` (DEC-418). The story file's ACs supersede the ones below where they differ.

**Given** a pre-built store at the default `W = 500`, `H = 50` (and a small-store control), written by the existing test-chain builders *(superseded by DEC-414, see the note above)*
**When** a feature-gated bench binary in `moonblokz-node-rp2040` runs it on hardware through the unattended `hwsmoke.py` / `rp-usb-console` flow, under each of `schnorr`, `bls-min-sig`, `bls-min-pk`
**Then** it reports, per item, the measured time on the RP2040: one `receive_block` head extension (the DEC-349 window duplicate scan per transaction block, FR32 step (3), the verified-entry lookup, the FR15 pass over a full pool, the FR13 selection), one `receive_transaction` intake, the below-head walk at depth `H` (DEC-386), the Ready-entry recount, the boot-time node-seed derivation, and a full-store restart to Ready (the DEC-319 count, including DEC-396's per-evidence aggregate re-verification), with the bench's own overhead stated.

**Given** the bench build
**When** `footprint.py --scheme S` runs on it
**Then** the node peaks of `receive_block`'s continuation path (the 6.0 measurement, Epic 6 retro action 5) and of `receive_transaction` are reported, and the production firmware's footprint is unchanged (the bench is feature-gated and not linked into it).

**Given** the measurements
**When** the story closes
**Then** the Project Lead rules DEC-319's mitigation (a durable signature-accepted watermark, re-verifying only the last `H` blocks, or an accepted BLS limitation) and whether DEC-349's named fallback comes back; the timing items in `deferred-work.md` are marked with their figure, and any item an order of magnitude above its estimate is raised as a decision.

> **Epic 8 reconciliation, 2026-12-01 (E8-12 → DEC-413, ratified):** the timing list also takes `evaluate_support` at a grace expiry with a full subgroup (deferred-work, 6.4), the approval-evidence aggregate check that blocks the task (DEC-375), and, on this story's footprint run, the analysis of 7.3's unexplained +12 984 B `bls-min-sig` flash delta (Epic 7 retro action 5).

*Scope: `moonblokz-node-rp2040` (bench binary, feature-gated), `moonblokz-node-runtime` (only if the bench needs a seam), `hw-run-12-1/` tooling; no protocol or wire change. The `MBCFG` tag (DEC-321) and the storage repair fixes (DEC-324) stay chores before the radio story.*

### Story 12.4: 2015 B Block Tier and the Persisted Signatures-Accepted Flag (FR59, FR56, NFR1; DEC-419, DEC-420)

As the Project Lead,
I want a restarting node to skip the signature checks it already passed in Ready, without any extra flash write,
So that a BLS node is back in Ready within minutes instead of 2–41 hours after a power cut (Story 12.3's figures), while the restart still walks the same Collecting → Ready path as a join.

> Added 2026-12-02 (Story 12.3 closure, DEC-419 / DEC-420). Runs after 12.3 and before 8.1 (DEC-422).

> **Refined by Story 12.4's create-story (2026-12-03, DEC-425..430):** the feature is renamed `block-size-2015` (DEC-425); the flag travels on `save_block` / `read_block_into` (DEC-426), sits under the rp2040 slot hash (DEC-427), and every FR3 pass reads it at its per-block read (DEC-428); radio-lib tests the 2028 B maximum now, the cross-crate assertion comes with the radio story (DEC-429); the storage format version stays 1 — no version is raised before a live chain exists (DEC-430, replacing the outline's "storage format version raised"). The story file's ACs supersede the outline below where they differ.

> **Extended 2026-12-03 (Project Lead, during dev-story):** the story also builds DEC-322's watchdog, resetting `HardFault` and boot-loop counter on the RP2040 node, as DEC-431 refines it (story D7–D10, AC10): the scope gains `moonblokz-node-runtime` (`run`'s `booted` hook) and `moonblokz-node-rp2040`.

**Acceptance Criteria (outline, refined at create-story):**

**Given** DEC-419
**When** the tier changes
**Then** `MAX_BLOCK_SIZE` is 2015 (chain-types tier), `block_size_limit`'s default and configuration check 5 follow, the rp2040 slot is 2015 + 32 B SHA-256 + 1 B flag = 2048 B (storage format version raised; re-initialization is the documented rollback), the radio's `RADIO_MAX_MESSAGE_SIZE` is 2028 and a 2015 B block crosses the radio, and every derived figure and size-pinned test follows under all three schemes.

**Given** DEC-420
**When** a block is written whose signature verdict is already known (the Ready direct extension after `derive_block`; the node's own genesis blocks)
**Then** its slot flag is written in the same write; no other path writes or later amends a flag (no NOR 1→0 program, no extra erase), and a trusted acceptance never writes one.

**Given** a restart (or any FR3 pass) over flagged blocks
**When** the pass reaches a flagged block
**Then** it skips that block's signature checks exactly as a walk skips them for bit 6, runs every other check, and re-verifies every unflagged block; a joiner's blocks carry no flag and are verified in full. Story 12.3's bench measures the restart before and after on all three schemes.

*Scope: `moonblokz-chain-types` (tier), `moonblokz-storage` (slot layout, flag), `moonblokz-blockchain` (write-time flag, FR3 pass), `moonblokz-radio-lib` (message size), `moonblokz-configuration` (default and check), KB (FR59, DEC-259, storage PRD, ADR-003).*

### Story 12.5: RP2040 Creation and Deadline-Registry Timing Bench (NFR1; DEC-510)

As the Project Lead,
I want the creation path and the deadline registry that Epic 8 built measured on the RP2040 before Epic 9 adds more terms to the same roots,
So that the roots' repeated per-call work is ruled on hardware numbers, not host extrapolations.

> Added 2026-12-15 (Epic 8 retrospective, DEC-510). Epic 8 made `on_tick` the deepest root (probe 1 KB → 24 / 43 / 50 KB) and added the computed deadline registry, pacing, the grace arms and the twin conflict scan, all re-evaluated at every state-changing root; three deferred-work entries park that cost on the radio story's timing list, and BLS signing has never been timed on the board. Runs before Story 9.2's dev-story. O-040 (ID 31's grace default) is **not** ruled here: it is re-derived from the radio-dominated approval-round time.

**Acceptance Criteria:**

**Given** Story 12.3's bench binary (DEC-418) and its fixture stores (DEC-414 / DEC-415)
**When** the bench runs on hardware through the unattended `hwsmoke.py` / `rp-usb-console` flow, under each of `schnorr`, `bls-min-sig`, `bls-min-pk`
**Then** it reports the measured time of: one `on_tick` block creation (the FR45 fill at a full mempool, signing, admission of the own block); `next_call` and `settle_call` with every registry term armed (creation, pacing release, replenishment, evidence emission, grace); the grace arm (`settle_grace` with the support evaluation at an expiry) and the twin conflict scan (`due_twin_fact` over a full `H` window).

**Given** the bench build
**When** `footprint.py --scheme S` runs on it
**Then** the production firmware's footprint is unchanged (the bench stays feature-gated).

**Given** the measurements
**When** the story closes
**Then** the timing items in `deferred-work.md` that the bench covers are marked with their measured figures, and the Project Lead rules whether the registry's repeated work is shared inside one root.

*Scope: `moonblokz-node-rp2040` (bench binary, feature-gated), `moonblokz-node-runtime` only if a seam is needed, `hw-run-12-1/` tooling; no protocol or wire change.*

*(Epic 9 reconciliation, 2026-12-19.)* The footprint run also reports whether `apply_transaction`'s `bls-min-sig` frame (1 492 B against 812 / 404 B) lies on the node ELF's deepest task-poll path; if it does, deferred-work 909 reopens as a RAM item (DEC-529). It also gains deferred-work 1046, 1053, 1062, 1068 and watches 1005.

*(Create-story, 2026-12-19.)* The registry AC is measured as term increments over one cheap root in the two maximal states (direct case, open-run case), because no state arms every term at once (DEC-531, amending DEC-510's wording); the bench gains a session clock, an `on_tick` record and a per-session identity. The story file's ACs supersede where they differ.

### Story 12.6: Radio and `NextCall` Loop (FR66)

*(Added 2026-12-19 by DEC-530 as a backlog key; the title and the ACs are settled at its create-story. After the DEC-321 and DEC-324 chores and the DEC-528 test chore.)*

Scope: the FR66 mapping of every blockchain outcome to radio messages (deferred-work 1037: the replenishment request carries the KB's 4 B `hash_crc32` item; 1044: an own block released by `RelayReleasedBlock`), the runtime sending `SendSupport` instead of logging it (1073), the `NextCall` wake loop on the returned deadlines, and the radio story's timing list, which since DEC-591 includes the timing run owed for Epic 9 (under all three schemes, on Story 12.5's bench): the call with an open run (9.2), the balance replay off the active chain and the canonical check at `K_max` entries (9.3), one `settle_call` with the spacing rule and the FR3 pass's cost per step (9.4), an eviction (9.6), the release of a corrupt slot and a restart's choice under head marks at 654 slots (9.9). *(Epic 10 reconciliation, 2026-12-23:)* the timing list also takes the FR40 scan at a reference about `W` deep (E10-1) and the address-UTXO query over a full window (E10-5); the story also checks that the storage holds `MAX_BLOCKS` slots (E10-10), and `chore-radio-lib-fresh-clone-build` is done before it.

*(Epic 10 reconciliation E10-6, 2026-12-23; the decision moved to Story 12.17 on 2026-12-26, 12.6 builds on it.)* Decide what the radio's block request carries. `RequestFullBlock` names only a sequence, while the blockchain's `ParentRecoveryRequest` names the parent's hash and sequence: a peer on another branch then answers with its own block at that sequence. With the hash in the request, `query_block_by_hash` serves it. **Decided in Story 12.17 (DEC-706):** it carries both.

*(Added 2027-01-02 from Story 12.17.)* What the radio library expects from this story: the answer "already have" only for a block whose signatures are accepted, which needs a getter of the blockchain, and the flag `signatures_accepted` in `NewBlockAdded` (DEC-707); `send_message` and `report_message_processing_status` give the message back when a queue is full (DEC-701); the node drops and counts it and never waits (DEC-720); the feature `radio-footprint` goes when the node links the radio.

*(Added 2026-12-24, DEC-612.)* The story also hands the radio parameters of the chain configuration (IDs 11–19) to the radio, which today receives nothing (`NoopConfigChangeSink`), and measures the node's RAM with the radio linked: until now the radio is an estimated row of the footprint budget.

*(Create-story, 2027-01-02.)* The story file holds the mapping, the acceptance criteria and the decisions D1 to D13; it wins where it differs from this scope. The timing list named above is Story 12.19 (D1, DEC-717).

### Story 12.19: Timing Run on the Board (DEC-717)

*(Added 2027-01-02 from Story 12.6, D1; the ACs are settled at its create-story.)* Directly after 12.6, before 12.9.

Scope: measure on the RP2040, under all three schemes, on Story 12.5's bench:
- the call with an open run: the sibling case, a direct run that owes a chain-config replay, `own_branch_credit` (deferred-work 1133);
- the balance replay off the active chain and the canonical check at `K_max` entries (1137);
- one `settle_call` with the spacing rule, and the FR3 pass's cost per step (1147; the figures go into DEC-519's status cell);
- an eviction, the release of a corrupt slot, and a restart's choice under head marks at 654 slots (1181);
- the FR40 scan at a reference about `W` deep (E10-1) and the address-UTXO query over a full window (E10-5);
- the per-block path with blocks in RAM instead of flash (1010).

The run takes place at night, unattended: one command measures the three schemes one after the other, a fault in one does not stop the next, and the results are on disk in the morning. What is too slow goes to the Project Lead as a decision. Not in this story: RAM, stack and the run of the connected node (12.6).

### Story 12.7: Genesis Recovery and Key Hygiene (DEC-323)

*(Added 2026-12-19 by DEC-530 as a backlog key; the title and the ACs are settled at its create-story.)*

Scope: a partial genesis (block #0 saved, no durable lock) recognised at restart so `/G_` can re-found node #0's chain without a flash erase (DEC-323, deferred-work 761); private-key zeroisation — the BLS secret scalar on drop (616), the control page in the rp2040 `page_buffer` (759; no NFR covers key zeroisation, NFR6 is partial derived state), the `node_seed` preimage buffer (939).

### Story 12.8: Vote-Target Selection from Radio Observations (FR55 `scoring_module`, FR37; O-015)

*(Added 2026-12-19 by the Project Lead, DEC-530. After 12.6 (the radio is wired) and Story 10.5 (FR55's surface). Criteria rewritten 2027-01-02, DEC-710 (Story 12.17, D9): the target follows from delivered messages, no longer from the connection matrix.)*

As a node-runtime developer,
I want the node to choose the vote target of every transaction it creates from which neighbours delivered correct messages to it,
So that accumulated vote — and through it FR38 creator selection — follows the work done for the mesh, while the blockchain, vote and mempool crates stay radio-free (FR55, AR2, AR17).

**Acceptance Criteria:**

**Given** the `scoring_module` boundary of FR55 and O-015 (the architecture's "radio-lib getter to the vote crate" against FR55's pre-populated `vote`)
**When** the selection is placed
**Then** counting and choosing live in a crate of their own, `no_std`, used by the node runtime on Core 0; it knows neither the radio nor the blockchain. The radio's interface stays as it is: each message carries the node it was heard from (`sender_node_id`; with packets from several nodes, the sender of the last one). The connection matrix is not read, and the vote crate is untouched; O-015 is closed in the register.

**Given** a message the radio delivered
**When** the blockchain has answered it
**Then** it counts once for the node that delivered it, and only if the blockchain accepted it as new; copies, rejected messages and the radio's own echo messages do not count. Which message types count, and whether they weigh the same, is decided at create-story.

**Given** the two phases of the choice
**When** the node asks for a target and later reports the outcome
**Then** the first phase names the first valid node of the list and reserves it, so that a second transaction meanwhile gets another one; the second phase removes the node from the list when the vote counts as used, and lifts the reservation with the count kept when the transaction is refused. A reservation without an outcome does not last forever.

**Given** a transaction the node creates
**When** its vote target is chosen
**Then** only a valid FR37 target is chosen (a node on the active chain, or node #0) and never the node itself (FR6), read through the Epic 10 query surface; the result fills `vote` before the transaction is signed and handed to FR55's local creation surface (Story 10.5, which never consults scoring); the fallback with no usable observation is decided at create-story. The node counts the vote as used by FR55's outcome: after `Created` and `Held(Waiting)`, after `Held(NotChecked)` once the state query finds the transaction in a block, never after `Rejected` (DEC-620).

**Given** the selection rule
**When** the create-story proposes it
**Then** the rule is a Project Lead decision (reasoning and rejected alternatives, DEC-139), checked before ratification on the vote-model sweep (DEC-343's precedent) and the radio simulator for vote concentration and capture against FR37's anti-capture interest, poorly connected nodes and churn; forged senders (the sender in a packet is not signed); its RAM is a fixed table of the order of the neighbours (30 entries, about 240 B), with no `MAX_NODES` table unless the decision justifies one; what happens when the table is full is part of the rule.

**Given** replay
**When** a fixed radio input sequence and seed are replayed
**Then** the choice is reproducible (FR63, Epic 11's harness) — it is local policy, not consensus — and the simulator runs the same code (FR62).

**Given** the story's tests
**When** it closes
**Then** unit tests pin the rule, a simulator scenario shows votes following delivered messages, and a hardware smoke run creates one transaction with a radio-derived vote.

### Story 12.9: Two-Way Local Interface (FR40, FR41, FR42, FR55)

*(Added 2026-12-24, DEC-612; the ACs are settled at its create-story.)*

Scope: commands with answers between the board or the simulator and the node runtime, whose only command today is `Genesis` and which answers nothing. Create a node transfer or a registration, assembled and signed on the node (the key does not leave the device; a finished registration in hex does not fit the 384 B console line either); accept a transaction signed elsewhere as well, which Epic 15 needs; query balance, transaction state, blocks, head and phase. A joining node gives out its public key and proof of possession for the registration. One interface serves the USB console and the simulator. Until Story 12.8 the vote target follows a fixed rule.

### Story 12.10: Introspection of the Node State (FR65)

*(Added 2026-12-24, DEC-612; the ACs are settled at its create-story.)*

Scope: feature-gated read access to what the queries do not show: the mempool entries, the side branches and heads, the accumulated votes, the next creator and the next deadline. Not in production builds. Read fresh on each request, with no mirror outside the module (FR66). FR42 keeps hiding side branches; only the gated accessors show them.

### Story 12.11: Simulator Base — the Node Runtime in the Radio Simulator (FR62)

*(Added 2026-12-24, DEC-612; the ACs are settled at its create-story.)*

Scope: every simulated node of `moonblokz-radio-simulator` runs `moonblokz-node-runtime` in place of the simplified message handling of `node_task.rs`; automatic genesis and registration from the scene; a test chain configuration with a short window and a short block interval (at the defaults, 504 blocks of 15 minutes, the window first moves after more than five days); the scenario also runs without the user interface. Takes over from Story 11.5 the time-driver item and the AR-007 / AR-023 airtime confirmation (DEC-328). An adjustable processing delay is part of the scope, because a host verifies far faster than an RP2040 (about 0.24 s per Schnorr signature): without it the simulator proves function, not timing.

*(From Story 12.6, DEC-729.)* Measures with the default ID 22 how long a transaction missed by a node takes to reach it through the mempool requests, and how long a new node in a busy network takes to fill its mempool. If the second is too slow, the first candidate is that a node asks again sooner after an answer that helped.

### Story 12.12: USB Test Network of Four Nodes

*(Added 2026-12-24, DEC-612; the ACs are settled at its create-story.)*

Scope: a distinct USB serial number per board (`rp-usb-console` reports the same one on every board); a tool that flashes, provisions, commands and logs several boards and compares their chains; the first full unattended run of the epic's scenario on four nodes. Four rather than three, because then an approval needs two supporters instead of one. On one desk every node hears every other, so multi-hop relay stays with the simulator.

*(From Story 12.16, DEC-688.)* Shows on two boards that a packet sent while the other node waits for a clear channel is received.

*(From Story 12.16, DEC-691.)* Builds: when the pause after a busy channel ends while a packet is arriving, the device waits for the end of that one packet. Needs the chip's signal for the start of a packet. Shown on two boards with a full packet of 215 B. Measured before the change (12.6, 2027-01-02): of 24 blocks that two boards sent at once, 5 arrived with 2 to 7 of 11 packets and were complete only after 66 to 81 s; the test is `_bmad-output/reviews/story-12-6-create/board/two_boards.py`.

### Story 12.13: Node View in the Simulator

*(Added 2026-12-24, DEC-612; the ACs are settled at its create-story.)*

Scope: clicking a node shows its chain and the content of each block, side branches, mempool, balances and votes, phase, next creator and next deadline; a network view shows which node stands on which head. Uses 12.9 and 12.10.

### Story 12.14: Transaction Generator in the Simulator

*(Added 2026-12-24, DEC-612; the ACs are settled at its create-story.)*

Scope: manual transactions on one chosen node, and random ones on every node with adjustable rate, amounts and types from a repeatable seed.

### Story 12.15: Complex Transactions and the Closing Run (FR39, FR51)

*(Added 2026-12-24, DEC-612; the ACs are settled at its create-story.)*

Scope: complex (UTXO) transactions in the local interface, the generator and the hardware scenario, so that the carry-forward of unspent outputs is exercised too; then the epic's closing scenario in the simulator and on the four nodes.

### Story 12.16: Full Code Review of the Radio Library

*(Added 2026-12-26, Project Lead; the ACs are settled at its create-story. After Story 11.7 and the three chores, before 12.17.)*

Scope: a review of the whole `moonblokz-radio-lib` crate and the fixing of the faults it finds. It comes after 11.7 because the move into one repository must not change behavior. It takes over from 12.6 the clippy errors (deferred-work 593, 625, 1018) and the panic of `RadioMessage::add_block_with` on a payload above 2015 B, which becomes a refusal (deferred-work 1024; the build-time check of the message size against the block tier stays in 12.6, where the node links both crates). A finding that concerns the external interface or a buffer size is recorded here and decided in 12.17.

### Story 12.17: External Interface and Buffer Sizes of the Radio Library

*(Added 2026-12-26, Project Lead; the ACs are settled at its create-story. After 12.16, before 12.6.)*

Scope: is the present external interface (`send_message`, `receive_message`, `report_message_processing_status`) the best for connecting the blockchain, and how large does each buffer have to be? One story, because the interface decides where a whole message is stored: a `RadioMessage` is about 2 KB and every queue carries it by value.

The starting point, calculated from the code for `memory-config-medium` (not measured): outgoing queue 3 messages, about 6 KB; incoming queue 3, about 6 KB; processing results 5, about 10 KB; wait pool 10, about 20 KB; packet queues and reassembly buffer 65 packets, about 14 KB. Together about 57 KB, against the estimated 60 KB row of the footprint budget.

To decide at the create-story:

- does a processing result have to hand the whole message back;
- what happens when a queue is full;
- does the block request carry the hash (E10-6, moved from 12.6);
- how the forgeable `AddBlock` relay identity is handled (AR-024, deferred-work 587, moved from 12.6);
- whether the recent-message cache and `CheckIfAlreadyHaveMessage` also serve transactions of several packets (DEC-686, from 12.16; together with AR-024);
- what Story 12.8 needs from the radio (nothing new: the sender travels with each message, DEC-710);
- whether a node asks for missing packets sooner than after 60 to 120 s (added 2027-01-01, Project Lead, from 12.18; deferred-work, measured in `_bmad-output/reviews/story-12-18-after/`).

*(Added 2026-12-30, Project Lead, DEC-678; measured in a throwaway build, `_bmad-output/reviews/story-11-8-radio/`.)* The story also has to make room:

- The receive task builds its relay manager on the stack and copies it: 64 352 B of stack, where Core 1 has 8 192 B. Built in place it is 26 504 B. Without this the radio does not run on the node.
- The goal at the end of Epic 16 is 50 KB of RAM for the user's own code with `schnorr` (1 000 nodes, 654 blocks) and about 25 KB with the BLS schemes. That needs about 28 KB less for the buffers, which is what `memory-config-small` saves; whether such small buffers work is to be shown in the simulator.
- Afterwards `MAX_NODES` of `bls-min-pk` (500) is looked at again.

The sizes rest on calculation until 12.6 measures the RAM with the radio linked; they are checked under load in the simulator (12.11) and on the four nodes (12.12).

### Story 12.18: Control of the Running Simulator from Outside

*(Added 2027-01-01, Project Lead, DEC-692; the ACs are settled at its create-story. After 12.16, before 12.17.)*

Placed before 12.17 because that story has to show in the simulator whether smaller radio buffers are enough. Accepted cost: 12.17 and 12.6 start one story later.

Scope: a program outside the simulator, such as a test script or an AI assistant in a terminal, controls a running simulator and reads its results, while the window stays usable.

- **Control port in the simulator.** Off by default, switched on by a start option; reachable from the same computer only. One JSON command per line, one JSON answer. Commands go into the queue that the buttons of the window use (`UICommand`).
- **Collector of events.** Today only the window receives the events (`UIRefreshState`). A collector receives them too and answers from them: nodes reached and times of a measurement, counters, traffic and links of a node, log lines.
- **Command-line client.** At least: load a scene, set the speed, start a measurement on a node, wait until every node is reached or a time has passed, read the results, one node, its connection matrix.
- **Start without a window.** The same port and commands. Replaces the throwaway start of Story 12.16 (`reviews/story-12-16-after/headless.py`).
- **Seed for the random numbers** of the radio channel and the nodes, so that runs can be compared (AC6 of Story 12.16 could not be met without it). To find out: how far two runs with one seed agree, because the timing also depends on the load of the computer.

The analyzer modes are not controlled from outside in this story; taken up again in Epic 16 (DEC-693).

Not in this story: an MCP server. It can be put on the same port later. Stories 12.11, 12.13 and 12.14 add their own commands (chain, node state, transactions).

First use: the one run of Story 12.16 in which the first block needed 92 s to reach half of the nodes.

## Epic 13: First Installable Release

> Added 2026-12-24 (Project Lead). Goal and story outline only; the epic-start pass settles the story list and each create-story its ACs.

A first public version (DEC-613): a released binary that is set up for a network after the build and forms a blockchain on real hardware. Anyone can build their own network; the Project Lead operates none. Scope of the release: Raspberry Pi Pico with the Waveshare SX1262 board, Schnorr signatures, an experimental 0.x version. The promotional video of `moonblokz-marketing` goes out last.

**Done when** someone outside the project, starting from the website and without help, builds a working network.

### Story 13.1: Simulated Testing

Scope: network partitions, message loss, load, and tuning of the timing defaults (including O-040's grace step), before others found chains on them.

### Story 13.2: Firmware Set Up after the Build

Scope: the trust anchor, the genesis chain configuration and the LoRa parameters are given to the released binary; reset to the factory state (a running node can today change networks only by an external flash erase). How the settings reach the node is open: O-058.

### Story 13.3: Radio Compliance

Scope: region settings for frequency, power and airtime, with an airtime limit the node keeps (OG-001); neighbouring networks on the same settings, for which no network identifier was found in the radio library.

### Story 13.4: Joining a Network

Scope: key → request → registration by a member → node id back to the joiner. Today provisioning asks for the node id first, while the id is only known at registration.

### Story 13.5: Setup Tool for the PC

Scope: keys, network settings, installation, status, transfers; built on Story 12.12's tool and `config-encoder`.

*(Extended 2026-12-27, Project Lead.)* The tool needs the node's USB commands that query information (balance, transaction state, blocks, head and phase) and that create transactions (node transfer, registration, complex transaction). They are planned in Stories 12.9 and 12.15; any of them not finished by then is made here. The epic-start pass checks which are missing.

### Story 13.6: Release Process

Scope: pinned dependencies and recorded sibling commits (O-017, O-047), automatic builds of the released files (the tests of every crate run on GitHub since Story 11.7), version tags; downloadable firmware, tools and simulator.

### Story 13.7: Documentation

Scope: tools, commands, settings, troubleshooting, known limits; that the chains of this release are not guaranteed to survive a later format change (Epic 15 changes the registration format).

### Story 13.8: Tutorials

Scope: the simulator without hardware; a first network of 3–4 nodes; joining an existing network. At the top, the hardware note: for a local-resilience network the ESP32-S3 is the much better hardware, so waiting for Epics 14–15 is worthwhile; now, try it for a network of robots or similar.

### Story 13.9: Website Reorganisation

Scope: "build your network" as the main path: hardware list, download, first steps. *(Extended 2026-12-25, Project Lead.)* The home page of moonblokz.com is reorganised too, with a place for the promotional video on the home page itself; the video goes live there at the launch (Story 13.10).

### Story 13.10: External Trial and Launch

Scope: a tester outside the project, fixes, the release, the video (published, and live on the home page of moonblokz.com).

### Story 13.11: The Node as a Library in One's Own Firmware

*(Added 2026-12-29, Project Lead; runs before 13.7.)* The Project Lead expects most real users to build MoonBlokz into their own project, next to their own code on the same microcontroller.

Scope: what a user would have to copy from the firmware's `main.rs` today becomes usable from outside: start, keys and provisioning, watchdog, division of the cores, flash layout. How own code talks to the node (balance, transactions, events). What is left for it on each chip, measured: RAM, flash, and processor time while the blockchain computes for seconds. An example project that the release checks. To be settled there: how the parts are cut into crates, which interfaces are promised to stay, and whether some crates go to crates.io.

**Notes for the epic start**

- O-058 (how the settings reach the node) and O-059 (the long soak run) are decided first.
- Story 13.11 runs before the documentation (13.7) and the tutorials (13.8), which describe its result.
- Mobile nodes are Epic 15's, and moving nodes are untested: the "network of robots" of the hardware note means nodes that stay in place or move rarely.
- Access restriction (O-062) is not planned, but Story 13.3 should not close the way to it.

## Epic 14: ESP32-S3 Port & Sleep

> Added 2026-12-24 (Project Lead). Goal and story outline only; the epic-start pass settles the story list and each create-story its ACs.

The node on the ESP32-S3, and sleep on both chips (DEC-614, O-045).

**Done when** a network of RP2040 and ESP32-S3 nodes runs on one chain, with measured power consumption.

### Story 14.1: Board Choice and Bring-Up

Scope: radio, flash, external RAM, both cores. The website's estimate of more than 100 000 nodes needs a board with 8 MB of external RAM.

### Story 14.2: Radio Driver

Scope: the SX1262 device of `moonblokz-radio-lib` is bound to `embassy-rp` and Cortex-M; separate the board from the driver.

### Story 14.3: Storage Backend

Scope: a backend for the ESP32-S3 flash, checked by the existing conformance suite; the flash layout leaves room for two firmware images and a log (Epic 16).

*(Added 2026-12-25, DEC-623.)* The story checks whether the driver can report a read error that passes. If it can, the acceptance of DEC-623 (such an error marks a valid transaction Deferred until the next block) is decided again; the prepared repair sets FR15's `reevaluation_due`.

### Story 14.4: Node Firmware

Scope: external RAM, capacity profile, watchdog.

### Story 14.5: Sleep on Both Chips

Scope: woken by the radio or a timer; the local clock keeps its rate through sleep.

### Story 14.6: Power Measurement

Scope: figures from which battery and solar panel can be sized.

### Story 14.7: Mixed Network and Release

Scope: both boards on one chain; a chain above the RP2040's node capacity excludes RP2040 nodes.

**Notes for the epic start**

- The depth of sleep is weighed in this epic: only the processor, or the radio in intervals as well. The latter needs a longer preamble on every transmission of the network.
- The RP2040 is the harder case: in its deepest sleep its internal clocks stop.

## Epic 15: Bluetooth & Mobile Application

> Added 2026-12-24 (Project Lead). Goal and story outline only; the epic-start pass settles the story list and each create-story its ACs.

A Bluetooth protocol on the ESP32-S3 node and an iOS / Android application that is a real information and payment tool (DEC-614).

**Done when** a payment made on a phone is confirmed on the chain, both with a node key and by a UTXO-only user.

### Story 15.1: Usage Model and Design

Scope: the key model of DEC-615, screens, payment states (sent, in a block, safe). At the default interval a payment can wait up to 15 minutes for a block.

### Story 15.2: Mobile-Node Flag

Scope: O-043: a flag at registration; such a node creates no blocks and gathers no votes. Changes the registration format, so earlier chains are founded again.

### Story 15.3: Bluetooth Protocol

Scope: the messages of Story 12.9's local interface over Bluetooth; pairing and permissions; how the phone gets a vote target.

### Story 15.4: Bluetooth in the Firmware

Scope: together with sleep and the LoRa radio.

### Story 15.5: Shared Mobile Core

Scope: key handling, signing, transactions.

### Story 15.6: The Application

Scope: balance, payment by QR code, history, node status.

### Story 15.7: App Stores and Trial with Users

Scope: store submission, and a trial with real users.

**Notes for the epic start**

- The app stores' current rules for wallet applications are checked first.
- The Rust Bluetooth support of the ESP32 is still marked unstable and needs a heap; that stays in the board firmware, the blockchain crates remain allocation-free.
- Node #0's key does not belong on a phone: it is the trust anchor and signs the chain configuration.
- Many UTXO-only users raise the saturation question (O-042).

## Epic 16: Outdoor Test Preparation

> Added 2026-12-24 (Project Lead). Goal and story outline only; the epic-start pass settles the story list and each create-story its ACs.

Prepares the Project Lead's next outdoor test: nodes without a Probe, connected over WiFi directly from the ESP32-S3, with OTA update, on battery and solar power (DEC-614).

**Done when** a rehearsal of several days needs no manual intervention on any unit, and a node recovers by itself from a deliberately broken update.

### Story 16.1: WiFi Connection

Scope: setup and reconnection; a test build, not part of the normal release.

### Story 16.2: Telemetry Directly from the Node

Scope: log upload and remote commands against the existing HUB.

### Story 16.3: Local Log Store

Scope: logs are kept in flash without WiFi and uploaded later.

### Story 16.4: OTA Update

Scope: signed firmware (the present update path checks a CRC32 only, which does not stop a forgery), two images, automatic fallback after a failed start; the chain is kept.

### Story 16.5: Battery and Solar Panel

Scope: voltage measurement, saving mode, safe stop and return; no flash write or update at low charge.

### Story 16.6: Outdoor Unit

Scope: enclosure, antenna, panel and battery size from Story 14.6's figures.

### Story 16.7: Rehearsal

Scope: 2–3 units outdoors for several days, with a remote update.

### Story 16.8: One Repository for the Telemetry Tools

> Added 2026-12-29 (Project Lead, DEC-673). **Runs first in the epic**, before 16.2 and 16.4 change these tools.

Scope: `moonblokz-probe`, `moonblokz-telemetry-hub`, `moonblokz-telemetry-update-server`, `moonblokz-telemetry-cli` and `moonblokz-log-collector` move with their history into `moonblokz-telemetry`, with the import script of Story 11.7; one copy of the test infrastructure's specification remains (four copies in three versions today). To settle at its create-story: what remains of the Probe, and whether released binaries stay in git. The uncommitted release files in the Probe and the Update Server need the Project Lead's decision first.

**Notes for the epic start**

- Upload rarely and in batches, or the test does not show the real energy balance.
- The battery type is a decision: common lithium cells must not be charged below freezing.
- The outdoor test itself and its analysis are not scheduled yet.
- **Analyzer modes of the simulator controlled from outside (DEC-693, left out of Story 12.18).** To decide at the epic start, together with the analysis: whether a script may read nodes, traffic and matrices of a live or recorded log through the control port, and whether it may send commands. Commands reach real nodes with the key of the Telemetry Hub, and the port has no password. Needs an owner story.
