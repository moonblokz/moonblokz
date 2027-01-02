# MoonBlokz System Constraints & Limits Reference

## Role of This Document

This file is a **consolidation/navigation layer** for the numeric constraints, capacity caps, memory budgets, and physical limits that are spread across the MoonBlokz knowledge base. It exists so that cross-cutting questions — hardware sizing, RAM/flash budgeting, capacity planning, deployment tuning — can be answered from one place instead of stitching values together from concept, architecture, algorithm, and implementation documents.

**This document is NOT authoritative for the values it lists.** Each value's authoritative home is the linked source document. If a value here diverges from its cited source, the **source wins**, and the divergence must be flagged and resolved per [`AGENTS.md`](./AGENTS.md). Every row therefore carries an explicit source link; this file restates the value and a one-line implication only, never the full derivation.

When a new numeric cap, budget, or limit is introduced anywhere in the knowledge base, it must also be registered here (per the Cross-Cutting Fact Placement rule in [`AGENTS.md`](./AGENTS.md)).

## How to Use

- **Hardware sizing question** → start with §3 (RAM budget) + §1 (capacity caps) + §6 (radio profiles), then read the cited architecture sections for rationale.
- **Capacity planning** → §1 (const-generics) + §2 (crypto bounds).
- **CPU time and latency** → §2.1 (measured crypto timings and what they cost per block).
- **Flash / persistence sizing** → §4.
- **Radio / airtime** → §5 + §6.
- **Before trusting a margin figure** → read §7 (Known Discrepancies & Gaps) first.

---

## 0. Embedded Implementation Discipline (Project-Wide)

MoonBlokz targets constrained embedded environments first, and it does so as a complex system that deliberately pushes the hardware limits of the target MCU. Minimalism is therefore a primary design goal, not a cleanup item: both the size of in-RAM data structures and the size of the compiled binary are load-bearing constraints, alongside API surface and transient stack use. Only code that is genuinely required by the work at hand may be added. This restraint is not only a resource concern — less code means less noise, which keeps an already complex system easier to understand and review.

Project-wide rules:

- **Keep code and memory at the absolute minimum needed for the current story and explicitly planned follow-up stories.** Do not add fields, counters, helper functions, accessors, buffers, or public APIs just because they might be useful someday. If the current task does not require a piece of code, it does not belong in the change.
- **Minimize compiled code size, not only RAM.** Binary/flash size is as constrained as RAM. Prefer a single code path over parallel variants; avoid redundant helpers, gratuitous generics, and dead branches. Every function and match arm that survives compilation costs flash and adds reading noise.
- **Do not introduce unnecessary divergence for host/simulator execution.** Share one implementation between embedded and simulator/test builds; add a platform-specific path only when the target genuinely requires it, and keep that divergence as small as possible. A simulator-only convenience variant that the embedded target does not need is exactly the redundancy to avoid.
- **Every new field/function must have a visible consumer.** The consumer can be current code or a concrete upcoming story/FR/ADR. If no consumer is identifiable, leave it out and reintroduce it later with a precise name and rationale.
- **Avoid convenience getters for internal structs.** If a struct is private module storage metadata, prefer direct field access inside the owning module and tests. Add accessors only when they are part of an intentional public API boundary.
- **Avoid convenience derives.** Do not add `Debug`, broad `Clone`, or similar derives to production/public types unless a real consumer requires them. If a derive is needed for fixed-array initialization or another concrete embedded reason, keep it narrow and document why.
- **Prefer private implementation details over public surface.** Public APIs are long-lived contracts; keep them minimal and story-driven.
- **Document memory impact for new persistent fields/buffers.** Any new bounded array, per-entry field, cache, or scratch buffer should identify what it costs and which requirement/story needs it.
- **Future-possible is not enough.** A vague future use does not justify embedded RAM/code cost. Reintroduce the element when the future story makes the use concrete.

This rule is intentionally stricter than desktop/server Rust style. It applies across blockchain, mempool, vote, storage, radio, telemetry, and future runtime work unless a subsystem-specific PRD/architecture explicitly overrides it.

### 0.1 Design-Decision Discipline

An implementation design choice — a story decision, a review option, a refactor — is checked against three rules before it is recommended, and the proposal names what it checked:

- **Ratified principles win over local simplicity.** Find the decision-register principles the option touches and follow them. Example: validate where the verdict is final, then write; a block that fails is never stored (DEC-019). "The outcome is the same" or "the code is simpler" does not override a ratified principle.
- **Keep a specified incremental mechanism.** When the PRD or the architecture specifies incremental maintenance (for example FR21 (i), `branch_value += value` in `chain_heads`), do not replace it with a recomputation to save code. The minimalism of §0 also counts runtime cost: a storage read per event is not free. An option argued as simpler needs a bounded or measured cost on the other side, and "rare" is no argument without a bounded worst case.
- **Event-time information before new state.** If an option seems to need a persisted flag or field to tell cases apart, first check whether the mutating function already knows the case when the event happens and can hand it to its caller in the same call. Prefer that to new stored state, and do not reduce the choice to "new state or drop the mechanism".

Recorded as DEC-139 (Story 6.1 create-story).

## 1. Blockchain Capacity Caps (Const-Generics)

Authoritative source: [`moonblokz-blockchain-architecture.md`](./moonblokz-blockchain-architecture.md) §5 (Const generic catalog). Tuning levers: §12.

| Const generic | Default | Meaning / deployment implication |
|---|---:|---|
| `MAX_NODES` | 1000 (RP2040 profiles since Story 12.17: 1000 with every scheme, DEC-712, §3.4) | **The build's node capacity.** Sizes all node-id-indexed arrays (`NodeInfo`, `VoteEngine.accumulated_vote`); every node holds an entry for every registered node. The network cap is chain parameter ID 32 `max_node_count`, which acceptance bounds by `MAX_NODES` (DEC-228). Dominant RAM driver — see §3. |
| `SNAKE_CHAIN_LENGTH_MAX` | 504 | **Capacity** of the active-chain window, not its length. The length in force, `W`, is chain configuration ([BC-FR56](./moonblokz-blockchain-prd.md)) and acceptance requires `W ≤ SNAKE_CHAIN_LENGTH_MAX`; a build whose capacity is below the chain's `W` cannot join. See D2 in §7. |
| `MAX_BLOCK_SIZE` | 2015 | **Build tier feature**, not a const generic: the block capacity a `moonblokz-chain-types` size-tier feature selects (`block-size-2015` default, `block-size-65536`; DEC-220). Acceptance requires the chain's `block_size_limit` to fit it; a larger block is a local refusal, never exact evidence of invalidity (DEC-225). See §4. |
| `MAX_BLOCKS` | 654 | In-RAM block-table slots, `W + 3·H` at the defaults, so a rival branch of `2·H` blocks fits beside the active chain (DEC-560); exactly the RP2040 durable flash capacity (654 slots, see §4). Chain-config acceptance also requires `W + 2·H ≤ MAX_BLOCKS` ([BC-FR8](./moonblokz-blockchain-prd.md), DEC-160). With `MAX_NODES` it is bounded by the branch-value proof `MAX_BLOCKS · VALUE_CAP ≤ u64::MAX`: a build profile keeps `MAX_BLOCKS · MAX_NODES` below about 8.6 · 10⁷ (architecture §6.4, DEC-264). |
| `MAX_BRANCH_COUNT` | 40 | Chain-heads table capacity; Collecting-phase branch headroom. |
| `MEMPOOL_COMPACT_BYTES` | 20160 | Mempool compact buffer (~10 × `MAX_BLOCK_SIZE`; at least `MAX_BLOCK_SIZE`, [BC-FR56](./moonblokz-blockchain-prd.md), DEC-223). |
| `MEMPOOL_MAX_ENTRIES` | 128 | Mempool index capacity. |
| `MAX_TX_PER_BLOCK` | ~64 | Derived; [BC-FR45](./moonblokz-blockchain-prd.md) included-keys gathering. |
| `AVAILABLE_UTXO_BYTES` | 4 | Per-block available-UTXO bitfield size in bytes (ADR-016); `AVAILABLE_UTXO_BYTES · 8` (32) is the build's UTXO-output capacity and the Tier 1 UTXO-output cap before the durable lock ([BC-FR9](./moonblokz-blockchain-prd.md)); a chain declaring more `max_block_utxo_output` is refused (DEC-318; `MAX_BLOCK_UTXO_OUTPUT` = 256 with a fixed 32 B field until Story 7.1). |
| `MAX_AGGREGATED_SIGNATURES` | 50 | Approval subgroup cap (ADR-015). Matches Schnorr per-block supporter capacity (§2). |
| `PUBLIC_KEY_SIZE` | 32 / 96 / 48 | Schnorr / `bls-min-sig` / `bls-min-pk`; crypto-feature-dependent, see §2. |

**Using one of these to bound a chain-config parameter has a rule.** A capacity above is a compile-time constant of *one build*, so it may bound a chain-config parameter **only at acceptance**, where the answer is refusing the chain — never as a resolution-time fallback, which would leave a node participating with a different value than a differently-built node resolves. That is why the parameters bounded this way are literal-only, and why a parameter that needs a per-build ceiling but must stay computable has the *chain* declare the ceiling instead. The rule and the full checklist for allocating a parameter live in [Configuration Module Specification](./moonblokz-configuration-specification.md) §4.5, which wins on any divergence.

---

## 2. Crypto Constants & Bounded Aggregation

Authoritative source: [`moonblokz-crypto-algorythm.md`](./moonblokz-crypto-algorythm.md) §Family-Specific Constants + §Global bounded-aggregation constants.

| Constant | Schnorr | `bls-min-sig` | `bls-min-pk` | Note |
|---|---:|---:|---:|---|
| `SIGNATURE_SIZE` | 64 | 48 | 96 | Standalone signature. |
| `MULTI_SIGNATURE_SIZE` | 64 | 48 | 96 | |
| `PUBLIC_KEY_SIZE` | 32 | 96 | 48 | Min-sig keys are 3× larger; they are in the blocks only, not in RAM since Story 11.8 (DEC-676). |
| `PRIVATE_KEY_SIZE` | 32 | 32 | 32 | |
| `AGGREGATED_SIGNATURE_CONSTANT_SIZE` | 34 | 50 | 98 | Fixed part of an aggregated signature. |
| `AGGREGATED_SIGNATURE_VARIABLE_SIZE` | 32 | 0 | 0 | **Per-supporter incremental cost.** BLS aggregates into the constant slot (0 growth). |

Every wire layout follows these sizes (DEC-251; built in Story 6.17); the derived block sizes are in §4. A chain names its scheme (configuration ID 33 `signature_scheme`), and a build of another scheme refuses it at acceptance (DEC-252).

Global, all families:
- `MAX_AGGREGATED_SIGNATURES = 50` (count cap).
- Practical supporter capacity of an approval evidence block (DEC-195 / DEC-241 / DEC-242: a `⌈m/8⌉ B` signer bitmap, no per-signer id) in a 2 015 B block: with Schnorr the aggregate grows by 32 B per signer, so the fixed part is 1 339 B at `required_support = 40` (69 late entries fit) and 1 662 B at 50 (28 fit), and about 57 signers would fit with no late entry; with BLS the aggregate is constant (50 / 98 B), and the `m u8` field bounds the subgroup instead (`m = 2r − 1 ≤ 255`, so `r ≤ 128`). The global cap of 50 is just below the Schnorr ceiling; a BLS-centered deployment could carry more if the cap were raised. Chain acceptance guarantees that the fixed part fits (configuration §6 check 20, DEC-257).
- An approval evidence block always fits its run: every block at `s ≡ K − 1 (mod K)`, with the slot spacing `K = ⌊H/4⌋` from `H = 12` (`⌊H/2⌋` for `6 ≤ H < 12`, else `H`), must be clean (no UTXO output, no registration; [BC-FR48](./moonblokz-blockchain-prd.md), DEC-265, DEC-502, DEC-551), which costs about 8.3 % of block positions at the defaults (`W = 504`, `H = 50`, `K = 12`) and keeps a proposer's replays within `K` positions of its deviation, so the approval evidence lands by `p + K ≤ p + H` and a twin fact block delayed behind two back-to-back runs, with carry-forwards due everywhere else, still lands while the other twin is held ([BC-FR27](./moonblokz-blockchain-prd.md), [BC-FR71](./moonblokz-blockchain-prd.md), DEC-258, DEC-506).

`MAX_AGGREGATED_SIGNATURES` is also the per-build bound `required_support` is checked against at chain acceptance: the parameter is literal-only and refused above it, never clamped — the chain-declared ceiling `max_aggregated_signatures` was retired on 2026-10-12 (DEC-075). See [Configuration Module Specification](./moonblokz-configuration-specification.md) §6 for why a per-build bound must be literal-only.

Cross-check: the `ApprovalAccumulator` keeps the ranked subgroup and every held support's serialized multi-signature with its rank until the approval evidence block is built, because the DEC-194 weights need the complete signer set: ~3 686 B with Schnorr, ~2 886 / 5 286 B with `bls-min-sig` / `bls-min-pk` (DEC-236); see [`moonblokz-blockchain-architecture.md`](./moonblokz-blockchain-architecture.md) §6.5.

### 2.1 Measured crypto timings (RP2040) and what they cost

Authoritative source: [`moonblokz-crypto-implementation.md`](./moonblokz-crypto-implementation.md) §Measured costs of the built backends (DEC-249). Measured on the reference board (Waveshare RP2040-LoRa, 125 MHz) with the built `schnorr` backend (`k256`, DEC-235): **163 ms to sign, 209 ms to verify one signature, 13.3 s for a 40-signer aggregate check** (332 ms per signer; on Schnorr aggregation saves space, not time). These replace DEC-180's `schnorr-malachite` figures (0.9 s / 1.9 s / 2.9 s per signer, measured with an allocator), from which the earlier version of this table was derived. The BLS schemes verify one signature in 11.7 s (`bls-min-sig`) and 12.7 s (`bls-min-pk`) on the same board; Story 6.17's RP2040 BLS profiles carry those numbers. They sign in 2.02 s and 4.07 s. Story 12.5 re-timed signing inside the node firmware's chain profile on the same board: 162 ms / 2.02 s / 4.20 s (DEC-510). Creating a block from a full mempool there takes 581 ms / 2.41 s / 4.55 s: the fill, the signature and the own block's admission.

A node relays a block or support message only after accepting it, so each relay hop adds the verification time. The exception is a support whose deviation is not on the receiver's active chain and whose supporter key the receiver cannot derive: it is accepted and relayed unverified ([BC-FR26](./moonblokz-blockchain-prd.md), DEC-232, AR-023). The costs below are derived, not measured: they assume about 3 hops to the median node, on top of the measured unsigned-block `t₅₀` of 33 s at 100 nodes (re-derived 2026-11-17 with the measured Schnorr numbers; the model is unchanged).

| Work | Verification per node | Remark |
|---|---:|---|
| Full transaction block (18 transfers + block signature) | about 4.0 s | median propagation about 45 s |
| Low-traffic block (3 transfers + block signature) | about 0.84 s | median propagation about 36 s |
| Approval evidence block, `r = 40` | about 13.5 s | median propagation about 1.2 min |
| Support message | 0.21 s | the proposer needs 40 (about 8.4 s); a node that relays all 79 spends about 17 s |
| One approval round, `r = 40` | — | about 2.5–3.5 min from a node's receipt of the deviation to its receipt of the approval evidence (about 4–5.5 min at the 90th percentile, scaled as before): block to the subgroup 0.6–0.75 min, 40 supports to the proposer about 0.7–1.4 min, approval evidence about 1.2 min. The radio, not verification, now dominates. DEC-203's 15-minute later grace step was set on the earlier 9–11-minute figure; whether to shorten it is open (O-040) |
| FR3 pass over `W + H = 550` blocks | about 8 min (low traffic) to 36 min (full blocks) | plus about 14 s per approval evidence block |
| Chain switch over `H = 50` full blocks | about 3.3 min | replay only |

An incoming approval evidence block's aggregate is verified inline, once per approval evidence block per node, after the cheap checks, and blocks the call: about 13.3 s with Schnorr, 51.6 s with `bls-min-sig` and 42.6 s with `bls-min-pk` at 40 signers (DEC-263). The "signatures accepted" mark keeps a chain-switch restore or a later walk from repeating it, or any transaction signature (DEC-259); a junk aggregate behind correct cheap fields still costs each judging node one verification (AR-026). Its frame makes the FR3 pass the `bls-min-sig` stack peak, so that Core 1 is 57 KiB (§3.3).

At about 4 s per full block, a node verifies about 15 full blocks per minute (about 270 transfers per minute, before support traffic), so the radio's airtime limits (§5), not verification, are expected to bind first. Under BLS on the RP2040 a full block takes about 3–4.5 minutes to verify (13 transfers at 12.7 s under `bls-min-pk`, 22 at 11.7 s under `bls-min-sig`), which is a BLS-profile limit (Story 6.17).

---

## 3. RAM / SRAM Budget (RP2040, 264 KB)

Authoritative source: [`moonblokz-blockchain-architecture.md`](./moonblokz-blockchain-architecture.md) §7 (RAM budget verification) + §8 (stack frames). Total SRAM target: **264 KB (RP2040)**.

### 3.1 Chain-lib data-structure costs (at default const-generics)

| Structure | Schnorr | `bls-min-sig` | `bls-min-pk` | Driver |
|---|---:|---:|---:|---|
| `NodeInfo` (SoA) | ~12 KB | ~12 KB | ~12 KB | `MAX_NODES` × (8 + 4); no public key (DEC-676) |
| `BlockTable` | 34.0 KB | 34.0 KB | 34.0 KB | `MAX_BLOCKS` × 52 B (654 slots since Story 9.6, +2 600 B, DEC-560; 604 before, DEC-551): the 4-byte available-UTXO bitfield (`AVAILABLE_UTXO_BYTES` = 4, DEC-318; 80 B with the former fixed 32 B, `u32` block length DEC-224); measured by Story 7.1 at −16 800 B static RAM |
| `ChainHeadsTable` | 2.56 KB | 2.56 KB | 2.56 KB | `MAX_BRANCH_COUNT` × 64 B (architecture §7.1; 72 B before DEC-444) |
| `ApprovalAccumulator` | ~3.7 KB | ~2.9 KB | ~5.3 KB | the ranked subgroup and every held support's serialized multi-signature until the approval evidence block is built (DEC-236) |
| Active-set counter, circulating currency, replenishment answers, non-conflict ring, support-relay FIFO | ~4.2 KB | ~4.2 KB | ~4.2 KB | DEC-185 / DEC-213 (`MAX_NODES` × 2 B + 4 B tail creator), no exclusion markers (the late-node hold is in `VoteEngine`, DEC-338; FR72 needs none, DEC-279, DEC-280), DEC-192 / DEC-387 (`u128`, 16 B), DEC-189 / DEC-618 (400 B, Story 10.4), DEC-198 / DEC-219 (16 × 12 B + 4 B support floor; the ring's kind byte dropped with the twin rounds, Story 8.7, DEC-503), DEC-199 / DEC-231 (128 × 12 B + 1 B cursor) |
| scheduler + lifecycle + PRNG | ~0.1 KB | ~0.1 KB | ~0.1 KB | small fields; no `EmitScratch` buffer (DEC-447) |
| **`moonblokz-blockchain` subtotal** | **~54 KB** | **~53 KB** | **~55 KB** | matches architecture §7.1 / §7.2 (2026-12-30: no key array, DEC-676; refreshed 2026-11-26: Story 7.1's 4-byte bitfield, −16.8 KB; 2026-12-05: no `EmitScratch` and the 64 B chain-heads entry, −2.3 KB, DEC-444, DEC-447); min-pk derived from the rows (estimate) |
| `Mempool` (sibling `moonblokz-mempool`) | 23.3 KB | 23.3 KB | 23.3 KB | measured 23 280 B (Story 7.4; 24 304 B in Story 7.3, before the stored expiry was removed, DEC-363), a `Blockchain` field counted in the blockchain task pool (DEC-351): `MEMPOOL_COMPACT_BYTES` + compact index (128 × 24 B, `u32` offsets, DEC-223) including stored `transaction_fee` + small fields; authoritative layout in blockchain architecture §6.8 |
| `VoteEngine.accumulated_vote` + late-node hold count (sibling `moonblokz-vote`) | ~5 KB | ~5 KB | ~5 KB | `MAX_NODES` × (4 + 1) B; the 1 B hold count is DEC-338, built (7.7) |
| **blockchain + mempool + vote** | **~82 KB** | **~81 KB** | **~83 KB** | estimates at 1 000 nodes; §3.2 counts the measured profiles |

Measured (Story 6.17, footprint probe; since Story 11.8 a node costs 19 B with every scheme, without its key): the blockchain's static RAM, its `VoteEngine` included, is about 54 800 B (about 58 500 / 57 800 / 60 000 B with Story 6.6's accumulator) plus 50 B (Schnorr), 114 B (`bls-min-sig`) or 66 B (`bls-min-pk`) per node of `MAX_NODES` (`SNAKE_CHAIN_LENGTH_MAX` 500, `MAX_BLOCKS` 600, `MAX_BRANCH_COUNT` 40, `MAX_BLOCK_UTXO_OUTPUT` 256); the per-node cost is the node-id-indexed arrays (`NodeInfo`, the active-set counter and `accumulated_vote`). The rest of the RP2040 budget is mostly taken by the stacks and the radio (§3.2), so caps an order of magnitude larger (for example a city-scale payment network) exceed RP2040 SRAM and require an MCU with substantially more RAM.

### 3.2 Full-system allocation

The table is Story 12.6's measurement (2027-01-02) of the node build with `logging`, which now links the radio. The steps below are older: Story 11.8 measured the profile of DEC-678 (2026-12-30, without the key array, DEC-676). Without `logging`: flash 189 676 / 253 052 / 249 508 B, static RAM 176 B less, peak 29 592 / 47 912 / 57 848 B. With the former counts (1 000 / 258 / 211) the array's removal alone changed static RAM by −32 000 / −24 768 / −10 128 B, flash by +2 464 / 2 032 / 2 232 B and the peak by +40 / 96 / 0 B. It is measured on the node's own build since Story 12.1 (DEC-289, DEC-297). Earlier steps: Story 7.5's node seed (DEC-377: the 32-byte seed in the boot path and among the task's by-value arguments, task pool +24 / +16 / +16 B, `Blockchain` −8 / 0 / 0 B, node peaks +56 / +104 / +80 B; before it the margins were 21 032 / 22 228 / 21 014 B), Story 7.4's mempool drive (DEC-363: the stored expiry removed, the mempool 23 280 B, −1 024 B static RAM, the peaks unchanged; before it the margins were 20 008 / 21 204 / 19 990 B), Story 7.3's mempool link (DEC-351: the measured 24 304 B mempool, a `Blockchain` field, joins the blockchain task pool and replaces the 24 883 B reservation line, +24 304 B static RAM; before it the margins were 19 479 / 20 995 / 19 461 B), Story 7.7's late-node hold count (DEC-338: +1 000 / 264 / 216 B static RAM; before it the margins were 20 469 / 21 299 / 19 677 B) and Story 7.1's 4-byte available-UTXO bitfield (DEC-318: −16 800 B static RAM on every scheme; before, after Story 12.2's stack diet, DEC-299..302, the margins were 3 649 / 4 499 / 2 857 B): the blockchain task runs on Core 0's main stack, the blockchain lives in its task's `TaskStorage` with the real rp2040 storage, at each scheme's RP2040 profile (§3.4), in bytes; 264 KB = 270 336 B. (Stories 6.17–6.7 measured the probe model, with an opaque storage and the blockchain on Core 1: margins 4 373 / 101 / 21 B at 1 000 / 258 / 211 nodes.) The table includes the tag of the configuration signature (DEC-321, 2026-12-30): +80 to +88 B of flash in every build, −8 B of peak in `bls-min-pk`. The figures without `logging` are from before it. It also includes the storage repair (DEC-324, 2026-12-31): +544 to +576 B of flash, +8 B of static RAM.

| Consumer | Schnorr (1 000 nodes) | `bls-min-sig` (1 000) | `bls-min-pk` (1 000) | Basis |
|---|---:|---:|---:|---|
| blockchain task pool (`Blockchain` incl. vote and mempool + by-value arguments) | 91 808 | 91 104 | 93 264 | measured (node ELF) |
| other statics (radio library in `memory-config-medium`, USB console, executor pools, channels) | 51 920 | 51 920 | 51 920 | measured (node ELF) |
| Core 1 stack (`CORE1_STACK`) | 16 384 | 16 384 | 16 384 | reservation; the radio's receive task needs 13 048 B, × 1.25 = 16 310 B |
| Core 0 main stack (blockchain task), required | 35 925 | 59 390 | 70 340 | node-ELF peak × 1.25, §3.3 |
| **Total** | **196 037** | **218 798** | **231 908** | |
| **Margin (270 336 − total)** | **74 299** ✅ | **51 538** ✅ | **38 428** ✅ | |

**Log records (Stories 11.1, 11.2 and 11.6, DEC-635, DEC-637, DEC-644).** Measured on 2026-12-27 against `main`, both builds of the node (Schnorr / `bls-min-sig` / `bls-min-pk`). With `logging`: flash 239 216 / 312 780 / 308 444 B, static RAM 141 288 / 119 272 / 105 896 B, stack peak 29 816 / 48 912 / 58 120 B, margin 16 002 / 14 148 / 16 014 B. Without: flash 190 116 / 264 112 / 259 596 B, static RAM 141 112 / 119 096 / 105 720 B, stack peak 29 600 / 47 504 / 57 912 B. So all 33 records cost about 48 KB of flash, 176 B of static RAM and 208 to 1 408 B of the peak. The typed errors in the verdicts (DEC-644) stay in the build without logging: about 1.5 KB of flash from Story 11.2, with the restart's corrections, and about 2 KB from Story 11.6; its static RAM is unchanged, and Story 11.6 changes its peak by 0 / +48 / 0 B. The console's longer lines cost 1 424 B of static RAM in both builds (Story 11.1). With Rust 1.101 (2026-12-30, the same code, Story 11.7) flash is 7 824 / 18 188 / 17 724 B smaller, static RAM is equal, and the peak is 30 172 / 49 008 / 58 008 B; without `logging` flash is 187 172 / 250 964 / 246 884 B and the peak 29 592 / 47 840 / 57 848 B. Under a record the console's `log` takes about 2.5 KB of stack, below the peak.

Since Story 12.6 the node links the radio on Core 1, and `footprint.py` measures it there and fails if `CORE1_STACK` is below 1.25 × the deepest task of that core. The values hold with the sizes of DEC-700 and with `opt-level = 2` for the radio library (DEC-711); at `z` its receive task needed 66 440 B of stack. Flash of the whole node: 353 212 / 416 336 / 412 960 B, without `logging` 305 460 / 368 696 / 365 320 B. Two measures keep the stacks low: a message of 2 KB is taken out of its queue only in the function that handles it, in the runtime and in the radio's receive task (16 680 B before), and the loop of `run` has a single `await` (with two the compiler copied the whole future, 181 KB of stack). Story 12.17 measured the radio in a build of its own: 42 288 B static, 12 658 B of stack beyond the former 8 KiB, margins of 68 329 / 45 382 / 32 122 B. Before Story 12.17 the rows were 66 624 and 24 938 B, with margins of 31 713 / 8 766 / 5 000 B. They replace the ~60 KB row (`memory-config-medium`, radio module `README.md`), the 4 096 B crypto scratch (the crypto works on the stack, which is measured) and the 10 240 B for the radio tasks. The node statics replace the earlier ~4 KB "Embassy executor + statics" estimate. `bls-min-pk` does not fit 1 000 nodes, so it fixed a smaller `MAX_NODES` until Story 12.17 (§3.4). The largest fits are 4 908 / 3 713 / 3 023 nodes (4 610 / 3 405 / 2 706 after Story 12.17, 2 668 / 1 461 / 763 before it). For the user's own code the goal is 50 KB with Schnorr and about 25 KB with BLS (DEC-678). Before Story 11.8: Story 12.1 re-fitted the profiles to 800 / 240 / 95 (margins 779 / 827 / 203 B), with the blockchain task on Core 0's main stack (DEC-289, DEC-297); Story 12.2's stack diet restored exactly 1 000 / 258 / 211 (DEC-300; margins then 3 649 / 4 499 / 2 857 B, largest fits 1 072 / 297 / 254), and the current margins (table above) stay as headroom for the radio roots; the largest fits were last computed after Story 7.5, 1 410 / 452 / 527 nodes with margins of 20 938 / 22 082 / 20 898 B; the linked mempool (Story 7.3, DEC-351) measured 24 304 B, 579 B inside its former 24 883 B reservation line, and 23 280 B since Story 7.4 (DEC-363). Authoritative: architecture §7.3/§7.4/§12.

### 3.3 Stack frames

- Chain-lib hosting task: runs on Core 1 until Story 12.1 and on Core 0's main stack since (DEC-289), measured on the node ELF from the task poll: 28 740 / 47 512 / 56 272 B since Story 12.6, which links every call the radio needs; 30 212 / 49 120 / 58 016 B since Story 11.8; 29 656 / 46 360 / 58 008 B since Story 7.5 (the node seed's boot-path frame; Story 7.5's FR15 pass and FR13 run under `receive_block`, which the node does not link yet — on the probe `receive_block` grew +160 / +48 / +40 B; 7.4 and 7.3: 29 600 / 46 256 / 57 928 B; 7.7: 29 560 / 45 960 / 57 888 B; 7.2: 29 568 / 45 928 / 57 888 B; 7.1: 29 568 / 45 920 / 57 888 B; 12.2: 29 584 / 45 928 / 57 904 B; 12.1: 39 880 / 50 504 / 66 152 B) — Story 7.1's input-signature frame sits beside the deepest paths, not under them, and so does Story 7.7's second block buffer around the vote engine (DEC-346). `receive_transaction` is not linked by the node yet (the Epic 12 radio story links it), so Story 7.3's intake path is not in these peaks. The deepest path is genesis for Schnorr (the storage probe under `process_genesis`) and `bls-min-pk` (its signing), and the FR3 restore pass for `bls-min-sig` (the approval evidence aggregate check); §3.2. On hardware (Story 12.2 run, painted) genesis reached 27 596 / 36 464 / 57 952 B and the restart 25 856 / 37 552 / 48 168 B. Before Story 12.1 its stack was sized per scheme at ≥ 1.25 × the deepest root's measured peak, rounded up to a KiB (architecture §8, DEC-137 amended 2026-11-17, DEC-254). The deepest root is `process_genesis` with Schnorr (25 692 B) and `bls-min-pk` (56 552 B), because it signs, and with `bls-min-sig` the FR3 pass (`initialize_from_storage` 46 584 B), which verifies an approval evidence block's aggregate inline (Story 6.7, DEC-263), so Core 1 is **32 KiB / 57 KiB / 70 KiB**, selected by `#[cfg]` in the node's `CORE1_STACK`.
- `bls-min-pk`'s hash-to-G2 signing is what makes its blockchain stack the largest (a 26.3 KB frame); `bls-min-sig` signs in G1.
- Other Embassy tasks: since Story 12.1 the USB console and since Story 12.6 the radio run on Core 1, with a `CORE1_STACK` of 16 KiB (8 KiB without the radio); the Story 12.1 hardware run painted a 2 424 B high-water mark; before, they shared a 4 KB allowance.

### 3.4 Deployment tuning (BLS profiles)

Per-lever savings: [`moonblokz-blockchain-architecture.md`](./moonblokz-blockchain-architecture.md) §12.1. Each BLS variant's RP2040 profile (DEC-254; re-fitted after Story 6.6's accumulator, and `bls-min-sig` again after Story 6.7's approval evidence check) fixed `MAX_NODES` until Story 11.8 at the largest count whose static RAM, its blockchain stack (its own Core 1 until Story 12.1, Core 0's main stack since) and the rest of §3.2 fit 264 KB; `SNAKE_CHAIN_LENGTH_MAX` is 504 and `MAX_BLOCKS` 654 with every scheme. Measured with the footprint probe (`footprint.py --scheme S`); architecture §12.2 carries the same figures. The table is the node build with `logging` after Story 12.6 (2027-01-02), the radio included.

| Profile | `MAX_NODES` | Blockchain stack (Core 0, required) | Blockchain task pool | Node flash (measured) | Margin |
|---|---:|---:|---:|---:|---:|
| Schnorr (default) | 1 000 | 35 925 B | 91 808 B | 353 212 B | 74 299 B ✅ |
| `bls-min-sig` | 1 000 | 59 390 B | 91 104 B | 416 336 B | 51 538 B ✅ |
| `bls-min-pk` | 1 000 | 70 340 B | 93 264 B | 412 960 B | 38 428 B ✅ |

Since Story 11.8 the counts are chosen, not the largest that fit (DEC-678); `bls-min-pk` had 500 until Story 12.17 made room for 1 000 (DEC-712). Before: re-fitted by Story 12.1 (DEC-297) to 800 / 240 / 95 once the node measured its own build, and restored to exactly 1 000 / 258 / 211, the probe-model profiles, by Story 12.2's stack diet (DEC-300): the rp2040 chain-config write works on bytes (DEC-299), genesis builds its blocks in place (DEC-301), and the approval evidence check builds its key array in place (DEC-302). The profiles live in the board binary (`moonblokz-node-rp2040` `MAX_NODES`) and the footprint probe follows them.

A BLS build joins only chains with `max_node_count` at or below its `MAX_NODES` (DEC-228). Node flash stays far inside the 728 KB left for code beside the block slots at `MAX_BLOCKS = 654` (DEC-560). Since Story 12.1 the profiles live in the board binary, where the node instantiates the blockchain.

**Min-pk fits fewer nodes than min-sig on the RP2040**, 3 023 against 3 713, because of its deeper stack alone. With the key array it was 211 against 258: the earlier estimates (about 450–500 nodes min-sig, 700–800 min-pk, and min-pk at about 263 KB with 1 000 nodes) assumed a 24 KB Core 1 for both. With the measured stacks, min-pk's hash-to-G2 signing forces the deeper blockchain stack (a 70 KiB Core 1 against min-sig's 57 KiB in the probe model; 72 380 against 57 410 B required on Core 0 since Story 12.2), which outweighs its halved key array (66 against 114 B per node): 211 nodes against 258. The earlier expectation that min-pk is the better RP2040 BLS variant is reversed. Since Story 11.8 no key is held in RAM (DEC-676), so the key size no longer counts per node.

---

## 4. Flash / Storage Geometry

Authoritative sources: [`moonblokz-storage-algorythm.md`](./moonblokz-storage-algorythm.md) (Appendix A + §E) and [`moonblokz-storage-architecture.md`](./moonblokz-storage-architecture.md) (RP2040 placement contract). Canonical block constants originate in `moonblokz-chain-types`.

| Constant | Value | Note |
|---|---:|---|
| `MAX_BLOCK_SIZE` | 2015 B | The reference tier's block capacity (chain-types `block-size-2015`; 2016 until Story 12.4, DEC-419); the values below that derive from it are the reference tier's. |
| `HEADER_SIZE` | 122 / 106 / 154 B | `58 + SIGNATURE_SIZE`, Schnorr / `bls-min-sig` / `bls-min-pk` (DEC-251; built in Story 6.17). |
| `MAX_PAYLOAD_SIZE` | 1893 / 1909 / 1861 B | `MAX_BLOCK_SIZE − HEADER_SIZE`; per scheme, 18 / 22 / 13 node transfers or 39 / 16 / 28 balance entries per block. |
| `HASH_SIZE` | 32 B | SHA-256 per-slot integrity hash. |
| `FLASH_PAGE_SIZE` | 4096 B | RP2040 erase/write unit. |
| `SLOT_SIZE_BYTES` | 2048 B | `MAX_BLOCK_SIZE + 1 + HASH_SIZE`: the zero-padded block area, one byte with the signatures-accepted flag in bit 0 and the head mark in the other seven, and the SHA-256 over the block area and the flag's value (DEC-427, DEC-581; built in Stories 12.4 and 9.9). |
| `BLOCKS_PER_PAGE` | 2 | `floor(FLASH_PAGE_SIZE / SLOT_SIZE_BYTES)`; must be ≥ 1. |
| RP2040 flash | 2 MB | The storage region (1 320 KB: `2 MB − 728 KB code`, less 3 control-plane pages) holds 654 block slots at 2 slots per 4 KB page, all used by `MAX_BLOCKS = 654` (DEC-560, Story 9.6). Before, 800 KB were left for code and the region held 618 slots; its start moved, so a board flashed earlier must be initialised again. |
| Empty-slot marker | `version == 0` | Reserved by chain-types for storage empty-slot detection. |

A block plus its flag and trailing hash never crosses a page boundary. Flash wear-lifetime is **not** quantified (gap — §7).

---

## 5. LoRa / Airtime Physical Constraints

Authoritative sources: [`moonblokz-simulator-algorythm.md`](./moonblokz-simulator-algorythm.md) §D4 (airtime) and [`moonblokz-radio-concept.md`](./moonblokz-radio-concept.md).

| Parameter | Value / rule | Note |
|---|---|---|
| Radio type | Direct LoRa (not LoRaWAN) | radio-concept. |
| LoRa packet payload | ~255 B | Radio fragmentation unit; blocks (up to `MAX_BLOCK_SIZE = 2015 B` on the reference tier) are fragmented across packets, at most `RADIO_MAX_PACKET_COUNT = 11` per message ([radio algorithm](./moonblokz-radio-algorythm.md), DEC-419). |
| Airtime model | f(bandwidth, spreading factor, payload) | LoRa-style estimation. |
| Spreading factor | `5..=12` | Validated range. |
| Airtime payload clamp | payloads > 255 B clamped to 255 for estimation | Simulator airtime rule. |
| Regional duty-cycle limit | **NOT DOCUMENTED** | No regional duty-cycle number stated anywhere — see §7. |

---

## 6. Radio Memory Profiles

Authoritative source: [`moonblokz-radio-implementation.md`](./moonblokz-radio-implementation.md) §Deterministic Memory Profiles. Compile-time selected (`memory-config-small` / `-medium` / `-large`). Tuning is intentionally coupled across queue depths, matrix size, and buffer capacities.

| Capacity | Small | Medium | Large |
|---|---:|---:|---:|
| Static RAM, measured on the RP2040 (Story 12.17) | 36 KB | 41 KB | 144 KB |
| Connection matrix (neighbors) | 10 | 30 | 100 |
| Incoming packet buffer | 20 | 30 | 50 |
| Wait pool | 5 | 5 | 20 |
| Echo response wait pool | 3 | 5 | 10 |
| Duplicate cache | 10 | 20 | 30 |
| Outgoing message queue | 2 | 3 | 8 |
| Incoming message queue | 2 | 3 | 10 |
| TX packet queue | 16 | 2 | 64 |
| RX packet queue | 2 | 3 | 5 |
| Process result queue | 2 | 2 | 10 |

The stack comes on top: the deepest task of the library needs 16 680 B (§3.2). `medium` is the profile of the node, with the sizes of DEC-700; `small` and `large` are unchanged. RX state queue is fixed at **20** across all profiles. The connection matrix is a **bounded local neighbor view**, not a global network map — total network size is not capped by matrix capacity (multi-hop relaying extends reach).

---

## 7. Known Discrepancies & Gaps

Per [`AGENTS.md`](./AGENTS.md), divergences must be flagged, not silently resolved. Resolution is left to the maintainers.

| # | Type | Detail | Impact |
|---|---|---|---|
| D1 | **Resolved (source-confirmed)** | Radio `memory-config-medium` RAM is **~60 KB**, confirmed in the radio module source (`moonblokz-radio-lib/README.md` states `~60KB RAM`; `lib.rs` sets `CONNECTION_MATRIX_SIZE=30` and the medium-profile queue/buffer consts). [`moonblokz-radio-implementation.md`](./moonblokz-radio-implementation.md) §Medium was correct; [`moonblokz-blockchain-architecture.md`](./moonblokz-blockchain-architecture.md) §7.3's ~30-40 KB is an under-count. | **Material — propagated.** §3.2 and §3.4 here are corrected to 60 KB: BLS at the 1000-node default **exceeds 264 KB by ~17 KB** (tuning mandatory); Schnorr keeps ~47 KB (~18%). Architecture §7.3/§7.4/§12 and index line 101 have been updated to match (radio = 60 KB; BLS requires mandatory `MAX_NODES` tuning at the default profile). **Superseded by Story 12.17:** about 41 KB static (DEC-700), and every scheme fits with 1 000 nodes (§3.2, DEC-712). |
| D2 | **Resolved (Story 5.11, 2026-10-08)** | The active-chain window split ([`moonblokz-blockchain-architecture.md`](./moonblokz-blockchain-architecture.md) §5, decision #23) is in source: the const generic is `SNAKE_CHAIN_LENGTH_MAX`, and the FR60 window check and the FR2 stopping condition read the chain-configured `W`. | A chain that leaves `W` at its default 500 is refused by a smaller build such as the BLS-small profile (capacity 300, §3) ([configuration specification](./moonblokz-configuration-specification.md) §6 check 6). |
| G1 | Gap | No regional LoRa **duty-cycle** limit documented anywhere. | Capacity/airtime planning for real deployments cannot be grounded in KB values. |
| G2 | Gap | Flash **wear-lifetime** not quantified ([`moonblokz-storage-algorythm.md`](./moonblokz-storage-algorythm.md) explicitly defers it). | Long-term durability budgeting is undefined. |
| G3 | **Resolved (source-confirmed, Story 12.4)** | Each backend divides by its own slot size: the memory backend by `MAX_BLOCK_SIZE + 1` (block area and flag, no hash; [storage algorithm](./moonblokz-storage-algorythm.md) §E1), the RP2040 backend page-granularly by `SLOT_SIZE_BYTES` (2048: block area, flag, hash; §F4). Read with `BLOCK_SIZE` = `SLOT_SIZE_BYTES`, the [storage PRD](./moonblokz-storage-prd.md)'s capacity formula gives the RP2040 count exactly, since the block region is whole pages. | No formula applies the memory backend's divisor to the hardware geometry, so no capacity estimate over-counts RP2040 slots. |
| G4 | **Resolved (DEC-183, DEC-203)** — first step 240 000 ms (4 min), later steps `grace_period_step_ms` 900 000 ms (15 min, ID 31). | `grace_period_window_ms` defaulted to 30 s ([Configuration Module Specification](./moonblokz-configuration-specification.md) §4.1 ID 2). That is below the measured unsigned-block propagation median of 33 s, and well below the verification-inclusive estimate of §2.1 (about 1–2.3 min per block). | A grace this short expires before most nodes hold the top creator's block and starts needless deviations; it is to be sized with the deviation-approval reform (OG-015, AR-021). |

---

## Related Documents

- [`moonblokz-open-gaps-register.md`](./moonblokz-open-gaps-register.md) — consolidates unresolved gaps and verification items, including the duty-cycle and flash wear-lifetime items listed here.
- [`moonblokz-blockchain-architecture.md`](./moonblokz-blockchain-architecture.md) — authoritative for const-generics, RAM budget, stack frames, tuning.
- [`moonblokz-crypto-algorythm.md`](./moonblokz-crypto-algorythm.md) — authoritative for crypto constants and bounded aggregation.
- [`moonblokz-storage-algorythm.md`](./moonblokz-storage-algorythm.md) / [`moonblokz-storage-architecture.md`](./moonblokz-storage-architecture.md) — authoritative for block size and flash geometry.
- [`moonblokz-radio-implementation.md`](./moonblokz-radio-implementation.md) — authoritative for radio memory profiles.
- [`moonblokz-simulator-algorythm.md`](./moonblokz-simulator-algorythm.md) — authoritative for the airtime model.
