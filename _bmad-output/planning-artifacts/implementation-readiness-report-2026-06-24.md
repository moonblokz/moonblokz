---
project: moonblokz
date: 2026-06-24
stepsCompleted:
  - step-01-document-discovery
  - step-02-prd-analysis
  - step-03-epic-coverage-validation
  - step-04-ux-alignment
  - step-05-epic-quality-review
  - step-06-final-assessment
documents:
  prd: _bmad-output/planning-artifacts/prd.md
  architecture: _bmad-output/planning-artifacts/architecture.md
  architecture_note: _bmad-output/planning-artifacts/architecture-mempool-replenishment-note.md
  epics: _bmad-output/planning-artifacts/epics.md
  ux: null # Not applicable — no UX layer in this module (user-confirmed)
prd_requirements:
  functional_count: 69
  nonfunctional_count: 26
---

# Implementation Readiness Assessment Report

**Date:** 2026-06-24
**Project:** moonblokz

## Step 1 — Document Inventory

| Type | File | Size | Modified | Status |
|------|------|------|----------|--------|
| PRD | `prd.md` | 298 KB | 2026-06-20 | ✅ Selected |
| Architecture | `architecture.md` | 54 KB | 2026-06-24 | ✅ Selected |
| Architecture (note) | `architecture-mempool-replenishment-note.md` | 1 KB | 2026-05-19 | ✅ Supplementary |
| Epics & Stories | `epics.md` | 257 KB | 2026-06-24 | ✅ Selected |
| UX Design | — | — | — | ⚠️ N/A (no UX layer; user-confirmed) |

**Duplicates:** None (no whole-vs-sharded format conflicts).
**Missing:** UX Design — confirmed out of scope for this module; Step 4 (UX Alignment) will be marked Not Applicable.

## PRD Analysis

**Source:** `prd.md` (read in full; FRs are large composite normative paragraphs — full verbatim text remains in the PRD). **Totals: 69 Functional Requirements (FR1–FR69), 26 Non-Functional Requirements (NFR1–NFR26).** Each requirement below is captured by its normative statement, grouped by the PRD's own subsections to support coverage traceability in Step 3.

### Functional Requirements

#### Chain Lifecycle & State Progression (FR1–FR9)
- **FR1:** Initialize empty chain in `collecting` state; remain there until the block-tree satisfies the FR2 dominant-chain acquisition stopping condition; all ready-state-dependent outward behaviors return a not-ready indication while collecting.
- **FR2:** While collecting, continuously evaluate the block-tree against the dominant-chain acquisition stopping conditions (Algorithm 2A); transition out when a continuous segment is genesis-anchored or ≥ active-chain length; deterministic tie-break by highest tip sequence, then size, creator-id, hash.
- **FR3:** On the FR2 condition, transition `collecting→processing` and run a non-resumable full-chain reconstruction pass (Algorithm 2B): backward marking, candidate chain-config preload, forward traversal rebuilding all derived state, rollback (FR5) on any failure.
- **FR4:** Transition to `ready` only after chain validation succeeds.
- **FR5:** On FR6 validation failure, perform atomic recovery = working-set rollback + durable deletion of the offending block (or candidate head) and all transitive descendants; revert to collecting and re-evaluate remaining tree.
- **FR6:** Before `processing→ready`, re-execute the candidate active chain forward and verify all block-level, transaction-level (Algorithm 13), vote/creator, and chain-config invariants; any failure triggers FR5.
- **FR7:** Validate every chain-config block against node #0's content-signature over canonical config bytes, verified against `node_zero_public_key` (FR69), in addition to the FR6 creator signature.
- **FR8:** Manage chain-config commitment in two phases — tentative load (collecting) into `configuration_module`, then final-check + set-once durable-lock at `processing→ready` (locked for chain lifetime, with mismatch cleanup).
- **FR9:** Maintain a three-status block lifecycle (Stored/Connected/Active) with a three-tier check categorization (Tier 1 intake gating, Tier 2 connected promotion, Tier 3 active promotion) governing transitions and durable retention; `Invalid` is terminal (deletion + transitive descendants).

#### Block & Transaction Intake (FR10–FR17)
- **FR10:** For every submitted block assign exactly one classification — Accepted-new, Already-known, Invalid-evidence, Out-of-Snake-Chain-Window, or Deferred — deterministically and origin-independently; response carries only the outcome (plus optional support / re-dissemination / new-block on Accepted-new).
- **FR11:** Treat a block as already-known when its `(sequence, block_hash)` matches a block in the in-memory retained block-tree (single authoritative duplicate index); one in-memory lookup.
- **FR12:** When accepting a deviating block (creator not top of creator-order) that is parseable/connected/signature-verified, evaluate local endorsement eligibility and emit a support message for the ADR-015 subgroup.
- **FR13:** When an accepted active-chain block arrived from an external (radio) caller and contains ≥1 ordinary transaction, re-disseminate one selected mempool transaction.
- **FR14:** Serve transaction intake only in ready state; classify each submission as Accepted-to-mempool, Already-confirmed, Duplicate-in-mempool, Deferred, or Rejected; not-ready in collecting/processing.
- **FR15:** On a new active-chain block or chain-switch, re-evaluate every `Deferred` mempool transaction against the new context (two outcomes: becomes evaluable, or stays Deferred).
- **FR16:** Store each incoming block unless there is exact evidence of incorrectness (canonical list = FR9 Tier 1 gating set) — permissive intake model.
- **FR17:** After durable-lock (FR8/FR54), silently discard any later chain-config block whose content differs byte-by-byte from the locked configuration.

#### Chain Knowledge, Branching & Reconciliation (FR18–FR29)
- **FR18:** Maintain a bounded block-tree of every retained block with the metadata needed to reconstruct ancestry (sequence, block hash, previous_hash, payload type, …).
- **FR19:** Track the tip set via `chain_heads` entries (Stored heads carry tail-point/parent-recovery; Connected/Active carry branch value); manage parent-recovery requests and chain_heads mutation rules.
- **FR20:** Represent and retain multiple candidate branches simultaneously within the bounded block-tree, each tracked via `chain_heads`.
- **FR21:** Determine the authoritative (active) branch by computing branch value (Algorithm 8) for Connected/Active heads only.
- **FR22:** Re-evaluate the active branch locally only when an event raises the branch_value of a non-active Connected/Active head or creates a new such head (two trigger classes).
- **FR23:** Perform chain-switch reconciliation as a reversible in-place workflow leveraging derived-state projections, with forward replay from the common ancestor.
- **FR24:** Present derived state consistent with exactly one active branch at a time; no caller observes mixed pre/post-switch balance, UTXO, vote, or mempool values.
- **FR25:** Implement chain-switch reconciliation, deferred signature validation, approval-evidence legitimacy changes, and stale-transaction reintroduction as ordinary first-class, observable paths.
- **FR26:** Participate directly in support-message dissemination/relay as a first-class part of fast deviance resolution.
- **FR27:** As proposer of a deviating block, accumulate Accepted support messages from the ADR-015 subgroup, evaluate against `required_support`, and produce approval evidence.
- **FR28:** A deviating block on the active-chain extension path is authoritative immediately and updates balance/vote/mempool/tail via FR35/36/45; approval-evidence handling defined.
- **FR29:** Preserve the `snake_chain` replay-precedence rule (replay blocks may be inserted before an approval-evidence block while keeping the approval workflow correct).

#### Mempool, Balances & Vote State (FR30–FR39)
- **FR30:** Implement the mempool as a separate `mempool_module` (analogous to `configuration_module`); the blockchain module does not own mempool storage internally.
- **FR31:** Invoke `mempool_module` add iff a transaction is classified Accepted-to-mempool (FR14); atomic buffer+index update.
- **FR32:** On any authoritative chain change, reconcile the mempool via `mempool_module` mutations (forward-extension and chain-switch cases share the operation set).
- **FR33:** On full-capacity eviction, `mempool_module` selects targets by uniform-random sampling; algorithm differs by ownership of the incoming transaction (local vs non-local).
- **FR34:** Maintain derived operational state projected from the active chain: per-node balance, accumulated vote, public-key mapping, max-node-id watermark, creator-order projection, per-block UTXO spent-bit vectors, etc.
- **FR35:** Update FR34 projections on exactly two triggers — forward extension and chain-switch reconciliation.
- **FR36:** On forward-extension acceptance, credit the block creator with mining reward + transaction-fee credit as a single balance update.
- **FR37:** Maintain vote state for creator determination (vote-target validity, accumulation, anti-capture interest growth, creator reset, node-#0 exceptions).
- **FR38:** Maintain the ordered next-eligible creator list (descending accumulated vote, ascending node-id tie-break) as a derived projection of FR37.
- **FR39:** On active-branch change, preserve correctness of all rollback-sensitive consequences via FR23 (no partial-state leak).

#### Queries & Retrieval (FR40–FR43)
- **FR40:** Local interface can query a transaction's state by canonical hash; return exactly one defined state (Unknown / …) from the authoritative interpretation.
- **FR41:** Local interface can query value state — node-balance query (balance + accumulated vote) and UTXO query — projected from the active chain.
- **FR42:** Serve block-retrieval queries only in ready state (not-ready in collecting/processing).
- **FR43:** Top-mempool-items exchange surface available only in ready state; supports replenishment request/response.

#### Block Creation & Timeout Recovery (FR44–FR47)
- **FR44:** Determine whether the local node is the currently expected block creator by comparing `local_node_id` to the top of the creator-order projection (binary), plus fallback eligibility.
- **FR45:** When local node is the expected creator (or fallback-eligible), initiate ordinary transactional block creation and essential replay-block creation under defined trigger conditions/rules.
- **FR46:** Expose a minimal time-driver contract (next-wakeup query + tick); the module owns all time-driven scheduling internally.
- **FR47:** On grace-period expiry firing, advance the Algorithm 5 fallback expansion window by one and re-evaluate local creator eligibility (FR44).

#### Snake_chain & Tail Preservation (FR48–FR53)
- **FR48:** Maintain the active chain at bounded length ≤ configured `snake_chain` window `W` in steady state (with a bootstrap growth phase before maturity).
- **FR49:** Before a chain-config block drops out of the window, schedule creation of a new head chain-config block with byte-identical content (replay obligation scheduling).
- **FR50:** Before the latest seed source for any node drops out of the window, schedule balance-block replay so every registered node retains in-window seed-source coverage.
- **FR51:** When a UTXO-output block is about to drop out, carry forward still-unspent outputs (spent-bit vector, custodian-fee deduction, below-fee discard) per ADR-016 / Algorithm 12.
- **FR52:** Perform no explicit UTXO-saturation detection / backpressure / replay-deferral; high UTXO load degrades through bounded mechanisms only.
- **FR53:** `sequence:u32` is monotonic from 0 at genesis, +1 per extension; MVP explicitly refuses to create/accept any block beyond `u32::MAX`.

#### Genesis & Bootstrap (FR54)
- **FR54:** `initiateGenesis(initial_total_network_currency, chain_config)` is a local bootstrap operation accepted only when `local_node_id == 0`; establishes genesis with defined bootstrap-only exceptions.

#### External Input Contracts (FR55–FR56)
- **FR55:** Expose a dedicated local transaction-creation surface (distinct from FR14/FR10 intake) for type=1/2/3 with a defined input contract.
- **FR56:** Do not own parsing/computation of chain-configurable parameters; obtain all via the external `configuration_module` (per-parameter accessor model).

#### Storage & Retention Policy (FR57–FR58)
- **FR57:** At durable-storage/block-tree capacity, free space by evicting a single side branch in deterministic priority (lowest cumulative branch-value tip).
- **FR58:** Retain a verification horizon of `H` prior active-chain blocks beyond window `W` (implementation-defined, sized to storage); enables deep-zone full reconstruction.

#### Lifecycle & Recovery (FR59–FR60)
- **FR59:** Durable storage persists only: own `node_id`, own private key, saved `chain_config` (with locked flag), and retained block-tree blocks.
- **FR60:** Classify blocks Out-of-Snake-Chain-Window when sequence can't coexist with a retained active-chain block in one window (`S_new ≥ S_head+W` or `S_new < S_tail`); forward case logs `long-disconnect-detected`.

#### Module Boundary (FR61)
- **FR61:** Operate exclusively on whole serialized blocks; fragment reassembly is the radio layer's responsibility and does not cross into the module.

#### Simulation, Observability & Public API (FR62–FR66)
- **FR62:** The simulator embeds the same `moonblokz-blockchain` crate build as the RP2040-LoRa runtime — no fork, no validation-bypassing conditional compilation.
- **FR63:** Accept a replay-friendly event sequence of exactly the module's external event types (block intake, tx submission, top-mempool exchange, support intake, local tx creation, timer ticks).
- **FR64:** Emit a structured log record for every internally significant event (intake, status progression, Invalid+deletion, out-of-window discard, …).
- **FR65:** Public Rust API is `no_std`-compatible — no heap allocator, no `alloc`, no dynamic allocation; all memory compile-time bounded.
- **FR66:** Adjacent components (radio, local interface) consume blockchain-facing state exclusively through the public API; storage is a service consumed by the module.

#### Initialization Parameters (FR67–FR69)
- **FR67:** Accept code-level init parameter `local_node_id: u32` at construction (canonical local node identity).
- **FR68:** Do not hold/receive the local signing key; all signing is performed by the `moonblokz-crypto` crate (sole key owner).
- **FR69:** Accept code-level init parameter `node_zero_public_key` at construction (immutable trust anchor for node #0 for the module lifetime).

### Non-Functional Requirements

#### Performance (NFR1–NFR4)
- **NFR1:** Bounded memory across all steady-state intake/query/scheduling paths; no unbounded queues/scans growing with total chain length.
- **NFR2:** Intake/query paths operate against retained state only; no full-chain reconstruction during ordinary ready-state operation.
- **NFR3:** Replenishment, parent-recovery, and block-creation scheduling are lightweight for embedded; no wall-clock polling beyond the external tick model.
- **NFR4:** Branch-value, chain-head selection, and reconciliation prechecks remain efficient over retained tree + horizon; full reconstruction reserved for deep-zone cases.

#### Reliability (NFR5–NFR8)
- **NFR5:** Deterministic authoritative-state reconstruction — identical retained + replay inputs yield identical interpretation and projections.
- **NFR6:** No partially applied derived state is visible to callers on processing/reconciliation failure.
- **NFR7:** Restart during processing does not corrupt durable truth; partial in-memory state is safely discarded and recomputed.
- **NFR8:** Tolerate partial/delayed/conflicting knowledge without immediate global consistency, converging once sufficient info is available.

#### Security and Integrity (NFR9–NFR12)
- **NFR9:** Crypto validations for authoritative acceptance are performed against the canonical candidate-side/active projection, not transport-time observations.
- **NFR10:** Durable storage follows permissive intake (FR16); authoritative invalidation requires the defined later validation paths.
- **NFR11:** Protect correctness against malformed/contradictory/replay-inconsistent/invariant-violating inputs, preferring rejection/deletion-and-reversion over partial acceptance.
- **NFR12:** Preserve chain-config integrity for the chain lifetime via durable lock, content-signature validation, and mismatch rejection.

#### Capacity and Resource Bounds (NFR13–NFR19)
- **NFR13:** The module + required coexisting MoonBlokz runtime modules fit and operate on RP2040-LoRa within RAM/flash/execution budget (combined footprint).
- **NFR14:** Meet the RP2040-LoRa deployment requirement without removing correctness-critical behaviors, validation, replay, or observability required by the MVP.
- **NFR15:** Deployable on any `no_std` platform ≥ RP2040-LoRa capability without semantic changes.
- **NFR16:** Operable within constrained storage/memory via bounded active-chain retention, bounded horizon, bounded block-tree, and compact mempool storage.
- **NFR17:** Optional retained history beyond the window is an efficiency optimization, not a correctness prerequisite.
- **NFR18:** Handle capacity pressure via deterministic eviction + bounded retention, not uncontrolled growth.
- **NFR19:** Large-network behavior degrades through documented bounded mechanisms, not undefined failure modes.

#### Integration (NFR20–NFR23)
- **NFR20:** Expose clear typed boundaries to adjacent components (radio, storage, scoring, configuration, mempool, local interface, simulator).
- **NFR21:** Integration contracts are stable enough that adjacent components consume authoritative truth without competing interpretations.
- **NFR22:** External dependencies remain semantically narrow — adjacent modules provide data/timing/config/scoring/storage; truth selection/validation stays inside the module.
- **NFR23:** The simulator/replay environment exercises the same semantic contracts as runtime (no simulator-specific semantic fork).

#### Observability and Testability (NFR24–NFR26)
- **NFR24:** Emit sufficient structured logs to reconstruct correctness-critical decisions, transitions, reconciliation, replay obligations, and deletion paths without hidden inspection APIs.
- **NFR25:** Support deterministic replay in test/simulation so failures reproduce from retained event sequences + construction inputs.
- **NFR26:** Intentionally node-varying non-deterministic behaviors remain explicitly bounded and test-harness-controllable.

### Additional Requirements & Constraints

- **In Scope:** authoritative interpretation from partial/delayed knowledge; active-chain selection & chain-switch reconciliation; transaction intake, mempool, derived-state projection; bounded retention via snake_chain replay; creator selection / grace-period fallback / deviating-block approval; one semantically identical crate for runtime + simulator; public API for adjacent components.
- **Out of Scope (constraints):** no automatic recovery from long-disconnect (MVP); no simulator-specific semantic shortcuts; no alternative authoritative reasoning in adjacent components; no resumable partial reconstruction after restart in processing; no reconciliation across chain-config content boundaries (foreign-chain merging).
- **Domain constraints:** blockchain truth = the module's authoritative active-chain interpretation; constrained/intermittent/resource-bounded environment; snake_chain bounded retention is mandatory; rare paths (chain-switch, delayed key discovery, fallback creation, approval-evidence legitimacy changes) are first-class behaviors.
- **Main conceptual limitation:** balance-state preservation capacity is bounded by balance-block packing — chains with many nodes rely on FR50 collective active-window coverage rather than full enumeration in one balance block.
- **Post-MVP extensions (explicitly deferred):** `u32` sequence wrap-around handling (MVP refuses extension beyond `u32::MAX`, FR53); operational recovery for long-disconnect; extra developer ergonomics beyond the required API/log surfaces.
- **Referenced algorithms / ADRs:** Algorithms 2A, 2B, 3, 5, 8, 12, 13; ADR-015 (deterministic supporter-subgroup selection); ADR-016 (per-block UTXO spent-bit vectors). These must exist and remain consistent for the FRs to be implementable.

### PRD Completeness Assessment

**Strengths**
- Exceptionally thorough and normative: 69 FRs + 26 NFRs, each written with explicit `shall` obligations and dense cross-references (e.g. FR9↔FR16, FR5↔FR6, FR49/50/51↔FR29).
- Closed-set, deterministic contracts: block/transaction classification outcomes are exhaustive closed sets with deterministic tie-breaks and origin-independence — highly testable.
- Clear MVP scoping and explicit out-of-scope / post-MVP boundaries; clear module boundaries (mempool, configuration, scoring, crypto, storage, radio, simulator).
- NFRs cover all standard categories: performance, reliability, security/integrity, capacity/resource bounds, integration, observability/testability — appropriate for an embedded `no_std` correctness-critical crate.

**Observations / risks to watch during coverage validation**
- **Composite FRs:** many FRs bundle several distinct obligations into one paragraph (FR3, FR6, FR8, FR9, FR10, FR45 especially). Epic/story coverage must address the *sub-clauses*, not just the FR headline — partial coverage of a large FR can masquerade as full coverage.
- **External-artifact dependency:** correctness hinges on Algorithms 2A/2B/3/5/8/12/13 and ADR-015/ADR-016. If those are not present/aligned in the architecture, several FRs are not fully specified.
- **Implementation annotations embedded in the PRD** (e.g., FR10's mapping to the blockchain `ReceiveBlockOutcome` enum, dated 2026-06-17) indicate PRD↔architecture co-evolution — Step 3/Step 4 must confirm these stay consistent.
- **No UX requirements** — expected and confirmed out of scope (library/embedded crate).

## Epic Coverage Validation

**Source:** `epics.md` (read in full). The epics document contains a dedicated **Requirements Inventory** (FR1–FR69, NFR1–NFR26 — matching the PRD exactly, no drift) and an explicit **FR Coverage Map** that assigns every functional requirement to exactly one of 11 epics. It additionally defines 17 architecture-derived requirements (AR1–AR17) and an NFR/AR distribution across epics.

### Epic FR Coverage Extracted

| Epic | Functional Requirements | Count |
|------|-------------------------|-------|
| **E1 — Foundation & Walking Skeleton** | FR54, FR56\*, FR61, FR65, FR66, FR67, FR68, FR69 | 8 |
| **E2 — Mempool** | FR30, FR33 | 2 |
| **E3 — Vote Engine** | FR37, FR38 | 2 |
| **E4 — Block Intake, Classification & Block-Tree** | FR9, FR10, FR11, FR16, FR17\*, FR18, FR19, FR20, FR60 | 9 |
| **E5 — Lifecycle & Startup** | FR1, FR2, FR3, FR4, FR5, FR6, FR7\*, FR8\*, FR59 | 9 |
| **E6 — Active-Branch Selection, Chain-Switch & Deviance** | FR12, FR21, FR22, FR23, FR24, FR25, FR26, FR27, FR28, FR29, FR39 | 11 |
| **E7 — Transaction Processing & Balances** | FR13, FR14, FR15, FR31, FR32, FR34, FR35, FR36 | 8 |
| **E8 — Block Creation, Creator Selection & Timeout Recovery** | FR44, FR45, FR46, FR47, FR53 | 5 |
| **E9 — Bounded Retention (Snake_chain, Replay, Eviction)** | FR48, FR49\*, FR50, FR51, FR57, FR58 | 6 |
| **E10 — Local Query Surface & External Tx Creation** | FR40, FR41, FR42, FR43, FR55 | 5 |
| **E11 — Observability, Deterministic Replay & Simulator Parity** | FR62, FR63, FR64 | 3 |
| **(Not implemented — MVP)** | FR52 (AR15) | 1 |

`*` = chain-config FR delegated to the fixed-value `ChainConfigTrait` stub (AR14): FR7, FR8, FR17, FR49, FR56. Behavior is satisfied by hard-coded constants; full programmable chain-config is deferred to a separate BMAD.

**Total FRs mapped in epics: 68 of 69** (all except FR52). **Total FRs in epics that are not in the PRD: 0.** The epics' Requirements Inventory FR/NFR set is identical to the PRD's.

### Coverage Matrix (FR1–FR69)

| FR | Requirement (brief) | Epic | Status |
|----|---------------------|------|--------|
| FR1 | Empty chain → collecting; stopping-condition gate | E5 | ✓ Covered |
| FR2 | Dominant-chain acquisition stopping conditions | E5 | ✓ Covered |
| FR3 | processing full-chain reconstruction pass | E5 | ✓ Covered |
| FR4 | Transition to ready only after validation | E5 | ✓ Covered |
| FR5 | Atomic recovery (rollback + delete) on failure | E5 | ✓ Covered |
| FR6 | Full candidate-chain re-validation invariants | E5 | ✓ Covered |
| FR7\* | Chain-config node-#0 content-signature | E5 (stub AR14) | ✓ Covered |
| FR8\* | Chain-config tentative→durable-lock phases | E5 (stub AR14) | ✓ Covered |
| FR9 | Three-status / three-tier block lifecycle | E4 | ✓ Covered |
| FR10 | Single-outcome block-intake classification | E4 | ✓ Covered |
| FR11 | In-memory `(seq,hash)` duplicate detection | E4 | ✓ Covered |
| FR12 | Deviating-block endorsement eligibility | E6 | ✓ Covered |
| FR13 | Re-dissemination of one mempool tx | E7 | ✓ Covered |
| FR14 | Ready-state transaction intake classification | E7 | ✓ Covered |
| FR15 | Deferred-tx re-evaluation on chain change | E7 | ✓ Covered |
| FR16 | Permissive intake / exact-evidence gating | E4 | ✓ Covered |
| FR17\* | Silent-discard of mismatched chain-config | E4 (stub AR14) | ✓ Covered |
| FR18 | Bounded block-tree ancestry metadata | E4 | ✓ Covered |
| FR19 | `chain_heads` tip tracking / parent-recovery | E4 | ✓ Covered |
| FR20 | Multi-branch simultaneous retention | E4 | ✓ Covered |
| FR21 | Branch-value computation (Algorithm 8) | E6 | ✓ Covered |
| FR22 | Active-branch re-evaluation triggers | E6 | ✓ Covered |
| FR23 | Reversible chain-switch reconciliation | E6 | ✓ Covered |
| FR24 | Single-branch observable state (no mix) | E6 | ✓ Covered |
| FR25 | Rare paths as first-class observable | E6 | ✓ Covered |
| FR26 | Support-message dissemination/relay | E6 | ✓ Covered |
| FR27 | Proposer support accumulation → approval | E6 | ✓ Covered |
| FR28 | Deviating block authoritative immediately | E6 | ✓ Covered |
| FR29 | snake_chain replay-precedence rule | E6 | ✓ Covered |
| FR30 | Separate `mempool_module` storage | E2 | ✓ Covered |
| FR31 | mempool add iff Accepted-to-mempool | E7 | ✓ Covered |
| FR32 | Mempool reconciliation on chain change | E7 | ✓ Covered |
| FR33 | Uniform-random eviction (ownership-aware) | E2 | ✓ Covered |
| FR34 | Derived projections (balance/vote/UTXO/…) | E7 | ✓ Covered |
| FR35 | Two-trigger projection updates | E7 | ✓ Covered |
| FR36 | Creator mining-reward + fee credit | E7 | ✓ Covered |
| FR37 | Vote state / anti-capture interest | E3 | ✓ Covered |
| FR38 | Ordered next-creator projection | E3 | ✓ Covered |
| FR39 | Rollback-sensitive correctness on switch | E6 | ✓ Covered |
| FR40 | Transaction-state query | E10 | ✓ Covered |
| FR41 | Node-balance / UTXO value query | E10 | ✓ Covered |
| FR42 | Block-retrieval query (ready-gated) | E10 | ✓ Covered |
| FR43 | Top-mempool-items exchange surface | E10 | ✓ Covered |
| FR44 | local-is-current-creator determination | E8 | ✓ Covered |
| FR45 | Ordinary + replay block creation | E8 | ✓ Covered |
| FR46 | Internal scheduler / wake-me driver | E8 | ✓ Covered |
| FR47 | Grace-period fallback-cycle progression | E8 | ✓ Covered |
| FR48 | snake_chain window length `W` | E9 | ✓ Covered |
| FR49\* | Chain-config replay before drop | E9 (stub AR14) | ✓ Covered |
| FR50 | Balance-seed replay coverage | E9 | ✓ Covered |
| FR51 | Unspent-UTXO carry-forward | E9 | ✓ Covered |
| FR52 | No UTXO-saturation detection/backpressure | — (AR15) | ⊘ Deliberately not implemented (justified) |
| FR53 | `sequence:u32` monotonic; `u32::MAX` refusal | E8 | ✓ Covered |
| FR54 | `initiateGenesis` bootstrap (node 0) | E1 | ✓ Covered |
| FR55 | Local transaction-creation surface | E10 | ✓ Covered |
| FR56\* | External `configuration_module` accessors | E1 (stub AR14) | ✓ Covered |
| FR57 | Deterministic single side-branch eviction | E9 | ✓ Covered |
| FR58 | Verification horizon `H` | E9 | ✓ Covered |
| FR59 | Durable-storage persistence/restart set | E5 | ✓ Covered |
| FR60 | Out-of-Snake-Chain-Window classification | E4 | ✓ Covered |
| FR61 | Whole-serialized-block boundary | E1 | ✓ Covered |
| FR62 | Simulator embeds same crate build | E11 | ✓ Covered |
| FR63 | Replay-friendly event-sequence intake | E11 | ✓ Covered |
| FR64 | Structured log for every significant event | E11 | ✓ Covered |
| FR65 | `no_std` / no-alloc / compile-time bounded | E1 | ✓ Covered |
| FR66 | Adjacent components consume via public API | E1 | ✓ Covered |
| FR67 | Init param `local_node_id` | E1 | ✓ Covered |
| FR68 | No local signing key held | E1 | ✓ Covered |
| FR69 | Init param `node_zero_public_key` | E1 | ✓ Covered |

### Missing Requirements

**No functional requirement is unaccounted for.** There is exactly one non-implemented FR, and it is a deliberate, documented MVP decision rather than a coverage gap:

- **FR52 — "no explicit UTXO-saturation detection/backpressure/replay-deferral."** This is an explicit *negative* requirement (the module must NOT do something). It is satisfied by writing no code (AR15): bounded retention (FR48), the ADR-016 spent-bit vector, and `MAX_BLOCK_UTXO_OUTPUT = 256` already cap memory growth. Epic 9 carries a validation note (no saturation-specific outcome/branch/log path exists) confirming FR14 admission and FR63 replay are provably unaffected.
  - **Impact:** None for MVP correctness — the requirement is to *not* implement a mechanism. Risk is only of a future reviewer mistaking the intentional absence for an omission.
  - **Recommendation:** Keep Epic 9's explicit "FR52 = no-op (AR15)" validation note so the deliberate non-implementation remains auditable.

### NFR Coverage (cross-cutting — bonus check)

All 26 NFRs are distributed across epics in the epics document: Performance NFR1–4 → E4/E6/E7/E9; Reliability NFR5–8 → E5/E6; Security & Integrity NFR9–12 → E4/E5; Capacity & Resource Bounds NFR13–19 → E9 + crate-wide budget in E1; Integration NFR20–23 → E1/E11; Observability & Testability NFR24–26 → E11. No NFR is unassigned.

### Coverage Statistics

- **Total PRD FRs:** 69
- **FRs mapped to an implementing epic:** 68 (98.6%)
- **FRs deliberately not implemented (documented, AR15):** 1 (FR52)
- **FRs missing / unaccounted for:** 0
- **Effective FR accountability:** 69 / 69 (100%) — every FR is either mapped to an epic or explicitly deferred with written justification.
- **FRs in epics but absent from PRD:** 0
- **NFRs distributed:** 26 / 26 (100%)
- **Chain-config FRs satisfied via fixed-value stub (AR14):** FR7, FR8, FR17, FR49, FR56 — functional for test/sim; full programmable chain-config deferred to a separate BMAD.

**Watch-item for Step 5 (epic quality review):** several FRs are large *composite* requirements bundling many sub-obligations (notably FR3, FR6, FR9, FR10, FR45). Each is mapped to a single epic, which is correct at the coverage level — but story-level decomposition within those epics must address the sub-clauses, not just the FR headline. This is a quality question, not a coverage gap.

## UX Alignment Assessment

### UX Document Status

**Not Found — and correctly Not Applicable.** No `*ux*.md` whole document and no `*ux*/index.md` sharded UX folder exist in `_bmad-output/planning-artifacts/`. This absence was confirmed with the user as expected for this module.

### Is UX/UI implied? (missing-document assessment)

Checked whether a UI is implied despite the missing document:

- **Does the PRD mention a user interface?** No. The product is `moonblokz-blockchain`, a `no_std` Rust *library crate* — "the authoritative blockchain interpretation boundary." Its consumers are other code modules (radio layer, local interface), not human users.
- **Web/mobile components implied?** No. The deployment target is an RP2040-LoRa microcontroller (NFR13) plus a `no_std` std-host simulator (FR62). There is no rendering, navigation, or presentation layer anywhere in scope.
- **User-facing application?** No. The PRD's "Developer Tool Specific Requirements" call for a *typed public Rust API* and *structured logs sufficient for observability* — explicitly not an introspection UI. Observability is delivered through structured logs (FR64) and feature-gated getters (FR65), not a graphical surface.
- **Epics corroboration:** `epics.md` states under "UX Design Requirements": *"Not applicable. `moonblokz-blockchain` is a `no_std` Rust library crate with no user interface."* The PRD, architecture, and epics are mutually consistent on this point.

### Alignment Issues

None. With no UX layer in scope, there are no UX↔PRD or UX↔Architecture alignment gaps to evaluate. The PRD's only "interface" surfaces (public Rust API, local-interface query/creation contracts) are functional requirements (FR40–FR43, FR55, FR65, FR66) already validated for epic coverage in Step 3, and are architecturally accounted for (AR4–AR7 public-API shape).

### Warnings

**No warning issued.** The missing UX document is a correctly-scoped absence, not an omission. Step 4 (UX Alignment) is therefore marked **Not Applicable** and contributes no blocker to readiness.

## Epic Quality Review

**Source:** `epics.md` (read in full). Reviewed against the create-epics-and-stories standards: user value over technical milestones, epic independence, no forward dependencies, story sizing, acceptance-criteria quality, entity-creation timing, and greenfield indicators. The review was run as an enforcer — actively looking for technical epics, forward references, and vague ACs. **Findings: 0 Critical, 0 Major, 3 Minor/watch-items.** The epics document is implementation-ready.

### Evidence Base

- **11 epics / 53 stories** mapped; every story title carries its FR trace (e.g. "Story 5.4 … (FR6, FR4)").
- **Balanced BDD:** 333 `Given` / 333 `When` / 333 `Then` clauses across the document — every acceptance criterion is a complete Given/When/Then triple.
- **109 user-story framings** ("As a … / I want … / So that …") — every story is framed by consumer value, not as a task list.
- Stories read in full for spot verification: **1.1–1.4** (scaffold-heaviest epic), **2.1–2.2** (leaf crate), **5.4–5.5** (deep validation + recovery pipeline), **9.1** (retention spine). All conform.
- Dependency direction verified by grep: every "later epic" / "Epic N+x" reference is a **backward-dependency clarification** (a leaf builds a capability here; the driver lives downstream), never a forward blocker.

### 1. User Value (not technical milestones) — ✅ PASS

Each epic goal states a capability/outcome, not a build step:

- **E2 Mempool:** "Deliver the standalone `moonblokz-mempool` crate as an independently testable leaf … within a fixed memory budget."
- **E9 Bounded Retention:** "Keep the node's RAM and durable storage bounded **forever** … the requirement set that lets the chain run indefinitely on 264 KB of SRAM."
- **E5 Lifecycle:** outcome-framed around "a node only ever serves and extends a chain it has independently proven valid in its entirety" (Story 5.4 *So that*).

The "user" for a `no_std` library crate is the **consuming developer / adjacent module**, so the consistent "As a blockchain-module developer, I want …, So that …" framing is the correct and only sensible value lens. No epic reads as a bare technical milestone ("set up database", "build API"). Even the scaffold epic (E1) frames Story 1.2 ("Crate Scaffold & Memory Model") around *So that* downstream epics have a bounded-memory crate to build in — value, not chore.

### 2. Epic Independence — ✅ PASS

Independence is explicitly engineered, not incidental:

- Leaf crates (E2 `moonblokz-mempool`, E3 `moonblokz-vote`) declare **"no dependency on `moonblokz-blockchain`"** and "builds and unit-tests in isolation before the intake/lifecycle pipeline exists."
- The dependency graph is a clean DAG: E1 (types/scaffold) → E2/E3 (leaves) → E4 (intake/tree) → E5 (lifecycle) → E6 (branch/switch) → E7 (tx/balances) → E8 (creation) → E9 (retention) → E10 (queries) → E11 (observability/sim).
- No epic requires a higher-numbered epic to function. E9's "Scope discipline" section is exemplary: it states precisely that E9 *fills* the replay slot E8 reserved and **does not re-implement** the assembly pipeline — i.e. E9 consumes E8, never the reverse.

### 3. Forward Dependencies — ✅ PASS (none found)

The enforced "no forward dependency" rule holds. The apparent risk — leaf-crate stories that mention later epics — was inspected directly and is the *correct* leaf-then-driver pattern:

- Story 2.1 AC: *"`confirm_by_block_acceptance(accepted_block)` … (Blockchain-driven invocation: Epic 7 / FR32.)"* — the capability is built and unit-tested **here**; only its *invocation* is downstream. The story is completable alone (its ACs are all self-contained buffer/index/invariant checks).
- Story 5.4 explicitly **discharges** an earlier deferral ("the Epic-4-deferred Tier 3 Active promotion is finally driven") — a backward dependency being satisfied, the healthy direction.

No story requires a not-yet-implemented feature to pass its own ACs.

### 4. Acceptance-Criteria Quality — ✅ PASS

ACs are specific, testable, and cover error paths — not just happy paths:

- **Error/failure paths present:** Story 5.4 "Given any FR6 invariant fails → no promotion, offending block captured, control to FR5"; Story 2.2 explicit Rejected paths (Case 1b own-only fallback); Story 9.1 "an inbound head extension that does not preserve the at-risk essential state is **rejected as invalid (FR16)**."
- **Determinism/replay ACs:** most stories carry a closing "Given the same … replayed under AR16 → identical outcome (FR63/NFR5/NFR18)" criterion — directly testable reproduction guarantees.
- **No vague criteria** of the "user can login" type. Outcomes are concrete (`entry_count() == 0`, "compacted so no gaps", "Processing→Ready", "earliest violated invariant").

### 5. Entity / "Table" Creation Timing — ✅ N/A (correctly)

The anti-pattern this check targets (Epic 1 creating all DB tables upfront) **cannot occur**: `moonblokz-blockchain` is a `no_std`, no-alloc crate with **no database**. The analogue — compile-time-bounded data structures — is correctly introduced per-need: the block-tree in E4 (Story 4.1), the six derived projections in E7 (Story 7.1), the snake_chain indices in E9 (Story 9.1). State structures are defined by the epic that first needs them, not front-loaded into E1.

### 6. Greenfield Indicators — ✅ PASS

This is a greenfield from-scratch Rust workspace crate, and Epic 1 contains the expected setup spine:

- **Story 1.1** Chain-Types Three-Type Model (shared type foundation)
- **Story 1.2** Crate Scaffold & Memory Model (project setup, bounded-memory model)
- **Story 1.3** Trait Seams, Config Stub, Init Params & Replay Seam (integration seams)
- **Story 1.4** Walking Skeleton — boot → genesis Block #0 → one query (end-to-end thread)

No external starter template is specified by the architecture, so the "clone a starter template" story form is not required; Story 1.2's "scaffolded (architecture §13 task 2)" is the appropriate greenfield setup. The walking skeleton (1.4) is a strong readiness signal — the team can prove an end-to-end path before vertical features land.

### 7. Best-Practices Compliance Checklist (per epic)

| Epic | User value | Independent | Story sizing | No fwd dep | Entity timing | Clear ACs | FR traceability |
|------|:--:|:--:|:--:|:--:|:--:|:--:|:--:|
| E1 Foundation | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| E2 Mempool | ✅ | ✅ (leaf) | ✅ | ✅ | ✅ | ✅ | ✅ |
| E3 Vote Engine | ✅ | ✅ (leaf) | ✅ | ✅ | ✅ | ✅ | ✅ |
| E4 Block Intake & Tree | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| E5 Lifecycle & Startup | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| E6 Branch/Switch/Deviance | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| E7 Tx Processing & Balances | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| E8 Block Creation & Timeout | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| E9 Bounded Retention | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| E10 Query & Tx Creation | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| E11 Observability & Sim | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

### 8. Findings by Severity

#### 🔴 Critical Violations
**None.** No technical-milestone epics, no forward dependencies breaking independence, no epic-sized stories.

#### 🟠 Major Issues
**None.** No vague ACs, no stories requiring future stories, no entity-creation-timing violations.

#### 🟡 Minor Concerns / Watch-Items

1. **Composite-FR sub-clause coverage (carried from Step 3) — verified resolved, keep watching at story sign-off.** The large composite FRs (FR3, FR6, FR9, FR10, FR45) each map to a single epic, which is correct at coverage level. Story-level decomposition was spot-checked and *does* address sub-clauses: FR6's block/tx/approval/vote/creator/chain-config invariants are individually enumerated in Story 5.4's separate ACs; FR9's three tiers are split across E4 (Tier 1 = Story 4.2, classification = 4.3) with **Tier 3 driven in Story 5.4**; FR45 is split between E8 Story 8.3 (assembly) and E9 (replay content). *Recommendation:* during story acceptance, check each composite-FR story against the FR's sub-clauses, not just the headline — the structure supports this, but the burden is on the reviewer.

2. **Epic intros are long and load-bearing.** Several epics (notably E9) carry dense multi-paragraph "Scope discipline" sections that define what the epic does and — critically — does **not** own (e.g. "Epic 9 fills the replay slot; it does not rebuild the assembly pipeline"). These are valuable but mean a developer who reads only a story's ACs without its epic intro could re-implement reserved pipeline or mis-place a deterministic-ordering rule. *Recommendation:* treat the epic intro as required reading for every story in that epic; consider a one-line "see epic scope fact (N)" pointer in the affected stories.

3. **"As a blockchain-module developer" framing may trip naive product-heuristic review.** For this `no_std` library the consuming developer is the legitimate user, so the framing is correct. Flagged only so a future reviewer applying SaaS/end-user heuristics does not mistake it for a missing-end-user-value defect. *No action required.*

### Epic Quality Verdict

The epics and stories **meet the create-epics-and-stories standards without compromise.** Epics are capability/outcome-framed, independently sequenced as a clean DAG, free of forward dependencies, and decomposed into appropriately sized stories with complete, testable, error-path-inclusive BDD acceptance criteria and full FR traceability. The only open items are watch-items for the story-acceptance phase (composite-FR sub-clause checking, epic-intro reading discipline), none of which block implementation.

## Summary and Recommendations

### Overall Readiness Status

**✅ READY**

The planning artifacts for `moonblokz-blockchain` are complete, internally consistent, and aligned. The PRD, architecture, and epics/stories form a coherent, fully traceable chain from requirement to story. Implementation (Phase 4) can begin.

### Assessment Scorecard

| Dimension | Result |
|-----------|--------|
| Documents present | PRD ✅, Architecture ✅ (+ note), Epics ✅, UX N/A (confirmed) |
| Document duplicates / conflicts | None |
| PRD completeness | 69 FRs + 26 NFRs, all normative & testable |
| FR → Epic accountability | 69 / 69 (100%) — 68 mapped + FR52 justified no-op (AR15) |
| FR drift (in epics, absent from PRD) | 0 |
| NFR distribution | 26 / 26 (100%) |
| UX alignment | N/A — no UI in a `no_std` library crate (no blocker) |
| Epic quality (Critical / Major / Minor) | 0 / 0 / 3 |
| **Blocking issues** | **0** |

### Critical Issues Requiring Immediate Action

**None.** No Critical or Major issues were found in any category. There are no coverage gaps, no FR drift, no technical-milestone epics, no forward dependencies, and no vague/untestable acceptance criteria.

### Non-Blocking Items to Carry Into Implementation

Direct, not softened — these are real, but none gate the start of implementation:

1. **Composite-FR sub-clause sign-off (🟡).** FR3, FR6, FR9, FR10, FR45 each bundle many obligations under one FR. Story decomposition was spot-checked and *does* split them correctly (e.g. FR6 invariants enumerated in Story 5.4; FR9 tiers across E4 + Story 5.4; FR45 across E8 8.3 + E9). At story acceptance, verify each against the FR's **sub-clauses**, not the headline.
2. **Epic intros are load-bearing (🟡).** Dense "Scope discipline" sections (esp. E9) define what an epic does *not* own. A developer reading only a story's ACs could re-implement reserved pipeline. Treat the epic intro as required reading for every story in that epic.
3. **External-artifact dependency — confirm before coding (watch-item).** PRD/epics correctness rests on Algorithms 2A, 2B, 3, 5, 8, 12, 13 and ADR-015 / ADR-016, referenced by number throughout. Cross-references are internally consistent, but this readiness pass did not exhaustively re-verify each algorithm's full specification in `architecture.md`. Do a quick confirm that each referenced algorithm/ADR is fully specified before the epic that consumes it.
4. **Known, already-adjudicated deferral — `architecture.md` §13 task-7 ↔ PRD FR55 scoring-getter routing.** Previously deferred (2026-06-20) and consistent with the project decision that vote-target scoring is out of scope for the blockchain / vote / mempool crates (vote targets arrive pre-populated in the transaction). Recorded here for completeness; **accepted, not a new blocker.**

### Recommended Next Steps

1. **Proceed to Phase 4 implementation**, starting with Epic 1 (Stories 1.1–1.4: chain-types → crate scaffold → trait seams → walking skeleton boot→genesis→query). The walking skeleton is the right first vertical slice.
2. **Build the leaf crates next** (E2 `moonblokz-mempool`, E3 `moonblokz-vote`) — both are independently unit-testable against `moonblokz-chain-types` only, so they validate the type model before the intake/lifecycle pipeline exists.
3. **At each story's acceptance**, apply the two 🟡 disciplines above: check composite-FR sub-clauses, and read the parent epic's scope-discipline intro.
4. **Before each algorithm-consuming epic** (notably E5 Algorithm 2A/2B/13, E6 Algorithm 8, E8 Algorithm 5, E9 Algorithm 12 / ADR-016), confirm the referenced algorithm/ADR is fully specified in the architecture.
5. **Keep FR52's "no-op (AR15)" validation note** in Epic 9 so the deliberate non-implementation stays auditable and is never mistaken for a gap.

### Final Note

This assessment reviewed 4 planning artifacts across 5 analytical dimensions and identified **0 blocking issues** — no Critical or Major findings in any category — alongside **3 minor watch-items** and **1 previously-accepted deferral**, all carried into the implementation phase rather than gating it. The artifacts are unusually rigorous for an embedded `no_std` correctness-critical crate: closed-set deterministic contracts, 100% requirement traceability, and a clean leaf-to-driver epic DAG with complete BDD acceptance criteria. **The project is ready to proceed to implementation.** These findings can be used to tighten story sign-off, or you may proceed as-is.

---

**Date:** 2026-06-24
**Project:** moonblokz (`moonblokz-blockchain`)
**Assessor:** BMAD Implementation Readiness workflow (Product Manager / Scrum Master role)
**Artifacts assessed:** `prd.md`, `architecture.md` (+ mempool-replenishment note), `epics.md`
**Workflow steps completed:** 1 Document Discovery · 2 PRD Analysis · 3 Epic Coverage Validation · 4 UX Alignment · 5 Epic Quality Review · 6 Final Assessment
