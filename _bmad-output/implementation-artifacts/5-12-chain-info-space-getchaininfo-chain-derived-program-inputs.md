# Story 5.12: The Chain-Info Space — `GETCHAININFO` and the Registered-Node Count (FR56; consumes FR34)

Status: done

> **Read "Ratified Decisions" first.** The story was blocked on a consumer by the Project Lead on 2026-08-31. On 2026-10-08/09 the Project Lead lifted the block, narrowed the scope to the mechanism plus one value, and **superseded** the 2026-08-31 ruling that the first chain-info identifier must not be the node-id watermark.
>
> **Baseline:** `main` in every repo after the 5.11 + 5.13 merges. Blockchain `cargo test --lib` = 223 passed.

## Story

As a blockchain-module developer,
I want a configuration program to read quantities derived from the active chain through a second host capability, starting with the registered-node count,
so that any computable (`L/B`) parameter of any chain can follow the size of the network without the build having to know which parameter will use it, while every node that accepts a given chain computes the same value from it.

## Acceptance Criteria

**AC1 — `GETCHAININFO` in the VM.**
`GETCHAININFO key, argc` (opcode `0x71`, `Imm::U8Pair`) dispatches `HOST_READ_CHAIN_INFO = 1` through the unchanged `VmHost::call`. Operand consumption and stack effect are `GETCONFIG`'s exactly (spec §7.2.3). It does **not** increment the nesting depth, because a chain-info read cannot re-enter the VM. It is priced in the existing `COST` table, and an unresolved call traps `HostCallUnresolved`. `vm-asm` / `vm-dis` round-trip it. The VM learns nothing about what the identifier means.

**AC2 — The chain-info registry: a second, separate space.**
The registry lives in `moonblokz-configuration` and holds dense, permanent identifiers from 1, each with an arity and **no width**. A chain-info identifier has no key-byte path, so no content region can declare one. Identifier **1 = `REGISTERED_NODE_COUNT`**, arity 0. Its value is the number of nodes registered on the active chain, `max_known_node_id + 1`, since node ids are contiguous.

**AC3 — The source is bound at the handle.**
A `ChainInfoSource` trait lives on the configuration side, which keeps the VM free of MoonBlokz types. `ActiveConfig` holds the source as a **`&dyn ChainInfoSource`**, defaulting to a `NoChainInfo` that answers nothing. *(Changed in review from a generic parameter: the handle is the VM's host, so a generic handle duplicated the interpreter per source type.)* Binding is an explicit `with_chain_info(source)` on an obtained handle, so **no accessor signature changes** for the binding, and every existing call site compiles unchanged. *(`registration_price` lost its argument separately — AC8.)* The host answers `HOST_READ_CHAIN_INFO` only for an allocated identifier whose declared `argc` equals its arity. Otherwise it declines, and the tier falls through.

**AC4 — Availability rule (ratified 2026-10-09; spec §4.6 amended).**
A chain-info value is served only where the projection is complete and is a function of the chain:
- **Ready:** available. The head state is a function of the last `W` blocks alone (FR48–FR51), so every Ready node on a chain sees the same value. The anchor for a consumer that runs outside a block application step, such as the scheduler, is the **active head's post-state**.
- **Collecting / Processing:** declined. There is no active chain.
- **Inside the FR3 reconstruction pass:** a genesis-anchored pass is complete from block 0. A window-anchored pass is **not** complete at intermediate positions. A consumer judging a historical block there must **skip** its chain-info-dependent check (trust it, like the pre-seed zone), never evaluate it with a fallback value. No consumer exists in the pass today, so this story records the rule for the first one (Epic 7, FR35/FR36) and builds nothing for it.
- **A call site with no anchor** (e.g. `vote_scale` / `vote_interest`, read once at pass start) binds nothing. Its programs decline deterministically on every node.

**AC5 — The blockchain's source is a thin read.**
The blockchain implements the source over existing FR34 state: the watermark, read at bind time, with no new field, cache or maintenance. It binds the source at `parent_recovery_intervals()` (FR19/FR46 scheduler cadence), the one existing read with a head anchor. The mempool is never exposed.

**AC6 — Behaviour neutrality and tests.**
A content region that declares no chain-info-reading program resolves byte-identically to before. No shipped default changes form. Tests:
- VM: execution, no depth increment, declined → trap, arity slice, asm/dis round-trip.
- Configuration: a program reading identifier 1 through a source; `NoChainInfo` → fallback; argc mismatch declined; unallocated identifier declined; `GETCONFIG` and `GETCHAININFO` mixed in one program; a chain-info-driven value violating its bound falls to the next tier.
- Blockchain: the scheduler interval follows the node count in Ready and falls back while Collecting.

**AC8 — Parameters take no arguments (Ratified Decision 5, 2026-10-09).**
The registry carries no arity, and the host declines a `GETCONFIG` declaring any argument. `registration_price()` takes no argument; a size-dependent price reads chain-info 1. `config-encoder` refuses `ARG` and any non-zero `GETCONFIG` count. FR56 and the specification are amended.

**AC7 — Knowledge base and artifacts.**
- Spec §4.6: gate reworded, supersession recorded, chain-info registry table, availability/anchor rules.
- Spec §7.2.2 / §7.2.3 / §7.4: "not yet implemented" text removed.
- `epics.md` 5.12 updated.
- The circulating-currency value moves to a new **Story 7.6** (after 7.1, which supplies UTXO values).
- `deferred-work.md` updated.

### Review Findings

Code review 2026-10-09 (Blind Hunter + Edge Case Hunter + Acceptance Auditor): 2 judgment calls taken (listed first, for the Project Lead's confirmation), 15 patches applied, 2 deferred, 9 dismissed.

- [x] [Review][Decision → applied, **confirmed 2026-10-09 (Epic 5 retro)**] **`&dyn` source instead of a generic handle parameter.** `Vm::execute<H: VmHost>` is generic, so `ActiveConfig<C>` compiled the interpreter and every accessor once for `NoChainInfo` and again for `ChainInfoAtHead`. The binary-size minimalism rule (system-constraints §0) outweighs the epics' "generic parameter" wording, which is now amended.
- [x] [Review][Decision → kept, **confirmed 2026-10-09 (Epic 5 retro)**] **Serve chain-info in Ready now, as a per-node snapshot until Story 7.2,** rather than decline in Ready until 7.2. Only the parent-recovery cadence binds a source, and it is not consensus-relevant. Story 7.2 gained the AC that makes the value uniform (node #0 included).
- [x] [Review][Patch] Spec §4.6 rule 4 contradicted rule 5 on the scheduler binding; carve-out added.
- [x] [Review][Patch] "Every Ready node sees the same value" → "at the same head"; per-node snapshot until 7.2 stated (spec, `chain_info_at_head` doc).
- [x] [Review][Patch] Snapshot gap and window-anchored skip rule tracked: Story 7.2 AC, `deferred-work.md`.
- [x] [Review][Patch] `config-encoder` refuses `@name` on a `GETCHAININFO` line; otherwise a parameter id becomes a chain-info id silently.
- [x] [Review][Patch] Const assertion ties `CHAIN_INFO_ARITY` to the highest identifier.
- [x] [Review][Patch] `ChainInfoAtHead::read` matches `(id, [])` strictly.
- [x] [Review][Patch] Blockchain test proving the value is the derived watermark (3 after a registration), not a constant.
- [x] [Review][Patch] Spec: per-call-site binding and the identifier-24 argument path documented (rule 5).
- [x] [Review][Patch] Spec §5.2 handle sketch, §7.3 failure list, §11 encoder text, and the "one host function" line are updated.
- [x] [Review][Patch] `moonblokz-index.md` §4.6 summary, glossary chain-info entry and VM README no longer describe the unimplemented state.
- [x] [Review][Patch] VM docs: dangling `///` line removed; the host-validation section names both host calls.
- [x] [Review][Patch] Stale `deferred-work.md` bullets ("four rules", the per-node balance rationale, FR56 already amended).
- [x] [Review][Patch] Epic 7 header lists FR56 (Story 7.6).
- [x] [Review][Patch] `vote_scale` comment no longer calls the parameter literal-only.
- [x] [Review][Defer] Per-node snapshot until Story 7.2 — owned by 7.2 (AC added).
- [x] [Review][Defer] A chain-info program in a parameter read only at unbound call sites never takes effect; config-encoder cannot know call sites. Documented (§4.6); the consuming story binds.

### Review Findings — argument removal (second pass, 2026-10-09)

Three layers over the seven argument-removal commits: 13 patches applied, 1 deferred, 6 dismissed. The code was confirmed clean, and the spec examples' byte counts, offsets and 118 fuel were re-verified.

- [x] [Review][Patch] FR56's parameter list still gave registration price an input (both PRD mirrors).
- [x] [Review][Patch] Planning `architecture.md` still had `registration_price(&self, registered_nodes)` and "arity per the registry".
- [x] [Review][Patch] Spec §4.6 argued from the argument path in the present tense → now past tense.
- [x] [Review][Patch] The fuel-check ordering claim (spec §4.3, §6 and the README) was false: acceptance runs no program and checks in entry order.
- [x] [Review][Patch] `config-encoder` now refuses `ARG`, which always traps in a parameter program.
- [x] [Review][Patch] The encoder's `GETCONFIG` diagnostic cited a registry arity that no longer exists.
- [x] [Review][Patch] Stale wording fixed in spec §1, §7.1, §7.5, §10.2 and §11, the radio implementation, the algorithm and the custodian-fee concept / open-gaps item 5.
- [x] [Review][Patch] Row 24 and the §7.2.4 example now say that a chain-info read needs a bound call site.
- [x] [Review][Patch] README: the binding example used the unbound handle; the assertion-count wording is corrected.
- [x] [Review][Patch] Stale code comments, a test name and the tautological crate doc are fixed.
- [x] [Review][Patch] Epics: the "argument-taking accessors" note and the 5.7/5.8 refinement note are updated; AC3 is qualified.
- [x] [Review][Patch] Story file: AC8 added, Completion Notes corrected.
- [x] [Review][Patch] Architecture sketches (KB and planning) show `with_chain_info`.
- [x] [Review][Defer] A size-dependent `registration_price` takes effect only where its consumer binds a source. Owned by the first story that validates a registration's price against the configuration (`deferred-work.md`).

## Ratified Decisions (Project Lead, 2026-10-08/09)

1. **The consumer gate is a product decision, not a technical one.** Programs pull chain-info. A chain's founder can therefore read an allocated identifier from any `L/B` parameter, and the build never needs to know which. "A parameter needs it" was the wrong test.
2. **The first identifier is the registered-node count. This supersedes the 2026-08-31 ruling** ("not the node-id watermark, because `registration_price` already takes it as an argument"). That ruling assumed the argument path was the only consumer. Under decision 1, every argument-less `L/B` parameter is a potential consumer, and none of them can take an argument.
3. **The circulating currency (balances + UTXOs) is a separate story after 7.1.** The UTXO values it needs are not tracked until 7.1. The Ready-state completeness argument (FR48–FR51) holds for it too; the window-anchored-pass rule of AC4 applies to it unchanged.
4. **Ready-state chain-info is a function of the chain.** The window invariants guarantee this; the Project Lead corrected a review concern that conflated the reconstruction pass with Ready state.
5. **Parameters take no arguments (2026-10-09, after the review).** `registration_price` was the only argument-taking parameter, and its argument was the registered-node count that chain-info 1 now serves. Which inputs a value depends on is the bytecode's decision, not the accessor's. The whole argument machinery was removed from the configuration module:
   - the `ParameterSpec.args` field, the `Args` column and the argument slice of `resolve`;
   - the arity assertions (spec §4.5 rule 5 is withdrawn);
   - the host now declines a `GETCONFIG` that declares any argument.

   FR56 is amended in both PRD mirrors. The VM's `ARG` stays.

## Tasks / Subtasks

- [x] T1 VM (`moonblokz-vm`): opcode, `HOST_READ_CHAIN_INFO`, execution, cost, docs; tests; asm/dis tests (AC1)
- [x] T2 Configuration: chain-info registry, `ChainInfoSource`, `NoChainInfo`, generic handle + `with_chain_info`, host dispatch; tests (AC2, AC3, AC6)
- [x] T3 Blockchain: source over the watermark, availability per AC4, binding at `parent_recovery_intervals`; tests (AC4, AC5, AC6)
- [x] T4 Spec / epics / sprint-status / deferred-work / new Story 7.6 (AC7)
- [x] T5 Gates in all three crates: test, clippy, fmt, release, dep-grep. No new `unsafe`; Miri `lifecycle::` / `init_` as confirmation.

## Dev Notes

- `GETCONFIG` execution: `moonblokz-vm/src/lib.rs:758-790`. Opcode table `:191`, instruction table `:293`, `COST` `:321`, host seam `:378-423`, test opcode census `tests.rs:153` (host-call group becomes 2).
- `ActiveConfig`: `moonblokz-configuration/src/lib.rs:971`. Host impl `:1294`. `resolve_with` passes `self` as the host, so nested `GETCONFIG` evaluations keep the bound source automatically.
- Blockchain read: `parent_recovery_intervals` `api.rs:4155`. Watermark: `node_info.max_known_node_id()`.
- Minimalism (system-constraints §0): no per-node balance, no block fill, no helper with no caller. The source is a small `Copy` struct computed at bind time.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`)

### Completion Notes List

- **VM:** `GETCHAININFO` (`0x71`) shares `GETCONFIG`'s operand handling but has no depth counter or nesting check. `HOST_READ_CHAIN_INFO = 1` is exported. The opcode census in the tests now counts 2 host calls. 4 VM tests plus 1 asm and 1 dis test were added.
- **Configuration:**
  - A new `chain_info` module (`REGISTERED_NODE_COUNT = 1`) with a private arity table and `pub fn chain_info_arity`.
  - The `ChainInfoSource` trait and `NoChainInfo`.
  - `ActiveConfig<'a, C = NoChainInfo>` with `with_chain_info`. The existing `ActiveConfig<'_>` uses compile unchanged through the default type parameter.
  - The host serves `HOST_READ_CHAIN_INFO` before the parameter path. Nested `GETCONFIG` evaluations inherit the bound source, because `resolve_with` passes `self` as the host.
  - **Not asked for, but needed:** `config-encoder` now checks a `GETCHAININFO`'s identifier and arity, through a shared `check_host_call_arity`. Without it, a mistyped identifier would fall back silently on the device.
  - 6 runtime tests and 2 encoder tests were added.
- **Blockchain:**
  - `ChainInfoAtHead`, a `Copy` struct computed at bind time, and `chain_info_at_head()`: Ready gives watermark + 1; anything else gives `None`.
  - The source is bound in `parent_recovery_intervals()`.
  - 2 tests: Ready after genesis gives 1 node → 1000 ms; Collecting is declined → 10 000 ms.
- **Flagged: the Ready-state snapshot.** Until Story 7.2 adds FR35 forward-extension maintenance, a Ready node's `node_info` is the state at its Ready transition. Two Ready nodes that became Ready at different heights would therefore read different counts. Today this is harmless: the only bound consumer is the parent-recovery cadence, which is not consensus-relevant. It is recorded in the `chain_info_at_head` doc and in spec §4.6 rule 5. **Story 7.2 must keep the watermark current before any consensus-relevant consumer binds a source.**
- **Not built, by design:** the window-anchored-pass skip rule (AC4) has no consumer in the pass yet. It is recorded in spec §4.6 rule 5 for Epic 7.
- **Gates:**
  - vm: tests green, clippy 0, fmt clean.
  - configuration: 65 + 22 + 1 tests, clippy 0, fmt clean, dep-grep clean.
  - blockchain: 225/225 (223 → 225), clippy 0, release build, fmt, dep-grep, Miri `init_` 6/6 and `lifecycle::` 2/2.
- **Artifacts:**
  - Spec §4.6: the gate is replaced and the supersession recorded, rule 5 and the chain-info registry table are added.
  - Spec §7.2.2 / §7.2.3 / §7.4 are updated.
  - PRD FR56 already named the chain-info input class; it was amended for Decision 5 (accessors take no arguments).
  - `epics.md`: 5.12 rewritten, Story 7.6 added.
  - `sprint-status.yaml` and `deferred-work.md` are updated.

### File List

- `moonblokz-vm/src/lib.rs`, `src/tests.rs`, `tools/vm-asm/src/lib.rs`, `tools/vm-dis/src/lib.rs`
- `moonblokz-configuration/src/lib.rs`, `src/tests.rs`, `tools/config-encoder/src/lib.rs`
- `moonblokz-blockchain/src/api.rs`
- `moonblokz-info/moonblokz-configuration-specification.md`
- `_bmad-output/planning-artifacts/epics.md`; `_bmad-output/implementation-artifacts/sprint-status.yaml`, `deferred-work.md`, this file

## Change Log

- 2026-10-09 — Story rewritten from the blocked 2026-08-31 version: scope narrowed and unblocked by the Project Lead; implementation started.
- 2026-10-09 — Implemented; all gates green; draft PRs opened; status → review.
- 2026-10-09 — Second review pass over Decision 5: 13 patches, 1 deferred. Gates: configuration 64 + 24 + 1, clippy 0; blockchain `cargo check` clean.
- 2026-10-09 — Ratified decision 5: parameters take no arguments. Configuration: `ParameterSpec.args`, the registry arity, the resolve argument slice and the arity asserts are removed; `registration_price()` takes no argument; the host declines a `GETCONFIG` with `argc != 0`. Tests were rewritten: argument tests became trap tests, and a new test has `registration_price` follow the node count through chain-info. VM: examples and spec-example tests now use `GETCHAININFO 1, 0`. Spec §4.1 / §4.3 / §4.5 / §4.6 / §5.2 / §6 / §7, FR56 (both mirrors), the architecture sketch, the index and the configuration README are updated.
- 2026-10-09 — Code review: 15 patches, 2 judgment calls flagged for confirmation, 2 deferred. Gates: blockchain 226/226, configuration 65+23+1, vm green, clippy 0 everywhere, Miri `init_` 6/6 and `lifecycle::` 2/2. Status → done.
