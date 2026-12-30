# Story 5.6: `moonblokz-vm` — Bytecode Execution Engine & Host-Side Toolchain (FR56 mini-VM)

Status: done

> **Design authority: `moonblokz-info/moonblokz-configuration-specification.md` §7 and §11**. This story implements that specification; where this file is terser, the spec wins. Read §7.1–§7.6 and §11 before starting.

## Story

As a blockchain-module developer,
I want a self-contained `moonblokz-vm` crate implementing the specified stack machine — instruction set, fuel accounting, trap model and host seam — together with its assembler and disassembler,
so that chain-configurable parameters can be *computed* rather than only stored, on an engine that carries no MoonBlokz domain concepts and can therefore be verified in isolation and reused by the post-MVP smart-contract system.

**This story has no MoonBlokz dependencies.** It does not touch `moonblokz-blockchain`, `moonblokz-chain-types`, or any existing crate, and nothing in the workspace depends on it until Story 5.7. It can be developed and merged independently of everything else in Epic 5.

## Acceptance Criteria

**AC1 — Program encoding (spec §7.2.1).**
A program is a bare byte string: no header, no magic, no internal length. Instructions are one opcode byte plus that opcode's immediate; immediates are little-endian; decoding is strictly sequential from offset 0 with no alignment or padding. Execution ends at `RET`; nothing requires `RET` to be the final byte and nothing scans ahead for it. Jump displacements are `i16` two's-complement relative to the address of the **following** instruction. A destination inside the program is always meaningful — including mid-instruction, where decoding simply resumes at that offset; there is no instruction-boundary concept at runtime.

**AC2 — Opcode map (spec §7.2.2).**
The opcode space is partitioned in aligned 16-byte groups exactly as specified: `0x01`–`0x0F` control/return, `0x10`–`0x1F` constants, `0x20`–`0x2F` stack, `0x30`–`0x3F` locals/arguments, `0x40`–`0x4F` arithmetic, `0x50`–`0x5F` bitwise, `0x60`–`0x6F` comparison, `0x70`–`0x7F` host calls; `0x80`–`0xBF` reserved for future groups and `0xC0`–`0xFF` unassigned. `0x00` is permanently unallocated so that a zero-filled buffer traps on its first instruction. Every reserved opcode is undefined.

**AC3 — Instruction semantics (spec §7.2.3).**
All 34 instructions behave exactly as the reference table states, including the three totality rules: division and modulo by zero yield `0`, a shift of 64 or more yields `0`, and subtraction saturates at `0`. With saturating addition and multiplication this makes **every arithmetic instruction total** — no operand combination traps. `GETPARAM key_id, argc` consumes exactly `argc` operands from the stack, argument 0 deepest; the host validates the declared count against the registry.

**AC4 — Failure model and outcome (spec §7.3).**
Execution returns `VmOutcome::{Completed(u64), Trapped(TrapReason), OutOfFuel}` and applies **no policy**. All eight failure conditions are implemented and reported: fuel exhaustion, stack overflow/underflow, nesting-depth excess, undefined opcode, truncated instruction, control flow leaving the program, out-of-range operand index (`ARG` at or above arity; `LOAD`/`STORE` outside the slot array), and an unresolved host call. **There is no load-time verification pass** — this is deliberate (spec §7.3, "Why there is no verifier") and a verifier must not be added.

**AC5 — Fuel accounting (spec §7.3).**
Fuel is charged **per instruction from a cost table**, not hard-coded at one unit per instruction; every instruction costs one unit today, so the table is uniform at present. One budget serves an entire invocation and a nested `GETPARAM` evaluation draws from the caller's remaining fuel. The fuel limit is a caller-supplied parameter: the crate never reads it from anywhere.

**AC6 — Host seam (spec §7.4).**
`VmHost::call(func_id: u16, args: &[u64], fuel: &mut Fuel) -> Option<u64>` is the single entry point, with `HOST_RESOLVE_PARAMETER = 0` the one defined function (`args[0]` is the parameter identifier, `args[1..]` its arguments). Remaining fuel is threaded through so nested evaluation shares the budget; `None` propagates as a failed evaluation. The crate learns nothing about what a parameter is.

**AC7 — Deliberate non-features (spec §7.5).**
No instruction reads the remaining fuel, and nothing node-local or non-deterministic is reachable — no clock, no randomness, no local quantity. Local slots are zero-initialized and no instruction may read state never written. These are prohibitions to be tested for, not features to be omitted quietly.

**AC8 — Textual form and toolchain (spec §7.2.4, §11).**
`vm-asm` and `vm-dis` implement the specified syntax: one instruction per line, `;` comments, case-insensitive mnemonics, decimal or `0x` operands, `name:` labels, and the `PUSH n` alias selecting the narrowest encoding. `vm-dis` emits the canonical text — uppercase mnemonics, decimal immediates, explicit `PUSH_*` widths, `L0`/`L1`… labels ordered by ascending target offset, LF endings. `GETPARAM` takes a numeric identifier and an argument count, comma-separated; the assembler knows no registry. The round trip holds: `assemble(disassemble(bytes)) == bytes` for every program the decoder accepts.

**AC9 — Crate hygiene and the dependency gate (spec §2, §11).**
`no_std`, no-alloc, **nothing beyond `core`**. The two tools are **separate `std` packages** inside the repository, not library features — Cargo unifies features per package, so a `std` tool target sharing a package with the library would pull `std` into the library's build. `cargo tree -e normal | grep -iE 'embassy|alloc'` is empty for the library package. Repo hygiene matches the sibling crates (LICENSE, README, `.gitignore`), and the crate is registered in the root `AGENTS.md` "Shared libs" line.

## Tasks / Subtasks

- [x] **Task 1 — crate scaffold (AC9)** — new repo; `Cargo.toml` modelled on `moonblokz-mempool` (`no_std`, `default = []`); no dependencies. Tool packages under `tools/` with their own manifests.
- [x] **Task 2 — decoder and machine (AC1, AC2)** — sequential decoder, opcode dispatch, operand stack, local slots, argument vector, program counter. Reserved and unassigned opcodes trap.
- [x] **Task 3 — instruction semantics (AC3)** — the full table; the three totality rules get their own tests at the boundary (`b == 0`, `shift == 63/64/65`, `0 - 1`).
- [x] **Task 4 — outcome, traps and fuel (AC4, AC5)** — `VmOutcome`, `TrapReason`, the cost table, the shared-budget rule for nested calls.
- [x] **Task 5 — host seam (AC6)** — `VmHost`, `HOST_RESOLVE_PARAMETER`, fuel threading, `None` propagation. Test with a mock host that resolves a small parameter table and one that always declines.
- [x] **Task 6 — `vm-asm` (AC8)** — parser, label resolution, narrowest-`PUSH` selection, the 255-byte program limit, diagnostics naming the offending line and instruction.
- [x] **Task 7 — `vm-dis` (AC8)** — canonical emission, deterministic label naming.
- [x] **Task 8 — conformance tests** — round-trip both directions over a corpus that covers every opcode at least once; the three spec examples (§7.2.4) assemble to the byte sequences the spec states, including the hexdump given for the registration-price program.
- [x] **Task 9 — gates** — `cargo test`, `cargo clippy --all-targets`, `cargo build --release`, dep-graph grep empty, plus the tool packages' own test/clippy runs. No `unsafe`, so no Miri obligation.
- [x] **Task 10 — register the crate** — root `AGENTS.md` "Shared libs" line.

## Dev Notes

### Why this is its own story

Two reasons, both about verification rather than size. The crate has **no MoonBlokz dependencies**, so it needs no merge choreography and can be reviewed on its own terms — an unusual luxury in this workspace. And a VM is exactly the kind of component where a table-driven test suite can be close to exhaustive: 34 instructions, eight trap conditions, three totality rules and a round-trip property. Folded into the configuration story, that coverage would compete for attention with wire-format and lifecycle concerns.

### The cost table is not premature generality

One unit per instruction is the whole table today, and it would be tempting to hard-code the constant. Do not. The table is consensus-critical: a cost change changes which programs exhaust their budget and therefore changes returned values. It exists in table form from the start so that the first instruction whose real cost is not one unit — a hash, a signature check, a state write, all §14 territory — does not require a retroactive change to every chain's results. This is the one place in the crate where a level of indirection is bought on purpose.

### Do not add a verifier

The spec removes load-time verification deliberately (§7.3). A reviewer or implementer who notices that undefined opcodes and out-of-range jumps *could* be caught statically is noticing something true and irrelevant: fuel, stack depth and nesting depth are not decidable ahead of a run with backward jumps, so the runtime must be total regardless. A verifier would duplicate a subset of the runtime checks in a second code path, on a device where code size is budgeted. Structural diagnostics belong in `vm-asm`, where they cost no device code size and can produce a message.

### Determinism is the correctness property

Every value this engine computes feeds a consensus decision. The two prohibitions of AC7 are therefore not style: a program that can observe its fuel makes its result a function of the cost table and freezes it forever, and a program that can observe anything node-local produces different values on different nodes, which is precisely what chain configuration exists to prevent. Both deserve explicit negative tests.

### Testing standards

Rust built-in harness, tests co-located in each module's `mod tests`. Deterministic inputs only. `#[cfg_attr(test, derive(Debug))]` for types needing test comparison — test-only derives, embedded minimalism. Worth naming as cases: every opcode executed at least once; each trap condition triggered in isolation; fuel exhausted mid-program and at the exact boundary; a nested `GETPARAM` chain that exhausts the shared budget; a cycle caught by the nesting limit; a zero-filled buffer trapping at offset 0; a jump into the middle of an instruction decoding deterministically; and the round-trip corpus.

## Project Structure Notes

- `moonblokz-vm/src/lib.rs` — machine, decoder, instruction semantics, fuel, outcome, host trait. Keep it a single module until it earns a split.
- `moonblokz-vm/tools/vm-asm/`, `moonblokz-vm/tools/vm-dis/` — separate `std` packages.
- Root `AGENTS.md` — add `moonblokz-vm/` to "Shared libs".

## References

- [Source: `moonblokz-info/moonblokz-configuration-specification.md` §7.1–§7.6] — machine model, program encoding, opcode map, instruction reference, textual form, failure model, fuel, host seam, non-features, versioning.
- [Source: `moonblokz-info/moonblokz-configuration-specification.md` §11] — the three tools, their repository split, and why the tool packages are separate.
- [Source: `moonblokz-info/moonblokz-configuration-specification.md` §2] — crate layout and the dependency gate.
- [Source: `moonblokz-info/moonblokz-configuration-specification.md` §14.5] — which of these decisions are shape decisions taken for the future smart-contract system, and why they cannot be deferred.
- [Source: `_bmad-output/planning-artifacts/prd.md` FR56] — the mini-VM requirement this crate satisfies.

## Ratified Decisions (Project Lead, 2026-08-13/14)

1. **Full VM with loops, in a separate crate** — not a constrained expression evaluator, because the same engine is intended to carry the post-MVP smart-contract capability.
2. **Fuel limit is a caller-supplied parameter** — the crate stays an independent unit and never learns that the limit is itself chain configuration.
3. **Three-tier fallback is the caller's policy, not the VM's** — hence the typed outcome.
4. **No load-time verifier** — the runtime must be total anyway; a verifier would duplicate a subset of the same checks in a second code path.
5. **No signed arithmetic** — every parameter is a non-negative quantity, and saturating subtraction covers the "difference, but not below zero" case.

## Dev Agent Record

### Agent Model Used

Claude Opus 5 (1M context) — 2026-08-15.

### Debug Log References

Gates, all green on the final tree:

- `cargo test --workspace` — 67 tests (41 engine, 13 `vm-asm`, 12 `vm-dis`, 1 doctest).
- `cargo clippy --workspace --all-targets` — no warnings.
- `cargo build --release -p moonblokz-vm` and `cargo build -p moonblokz-vm --target thumbv6m-none-eabi --release` — both clean.
- `cargo tree -p moonblokz-vm -e normal | grep -iE 'embassy|alloc'` — empty; the library has no dependencies at all.
- No `unsafe` (`#![forbid(unsafe_code)]`), so no Miri obligation.

### Completion Notes List

**Specification gaps found while implementing, each resolved minimally and flagged for ratification.**

1. **`GETPARAM` arity was unobtainable through the specified host seam — resolved, specification amended.** §7.2.3 required the instruction to consume exactly the parameter's declared arity, but arity is registry knowledge owned by `moonblokz-configuration`, and the §7.4 `VmHost` trait offers only `call(func_id, args, fuel)`. The arguments cannot be assembled until their number is known, so the question could not be folded into `call`, and the machine was left needing an answer the seam could not carry.

   Ratified by the project lead on 2026-08-16: **`GETPARAM` became self-describing**, carrying `key_id: u8, argc: u8` and consuming exactly `argc` operands. This leaves the §7.4 trait exactly as specified — one callback, one identifier the VM does not interpret — and it is the form that generalizes, since a future call instruction in the reserved `0xB0` group addresses a callee with no registry behind it. The cost is that `argc` and the registry's `Args` column can disagree, so the host validates the count and declines a mismatch like any unresolved parameter; it is the only party that can, since it holds the registry, and `config-encoder` resolves keys through the registry as it assembles content, so the authoring path cannot emit a mismatch. Specification §4, §7.2.3, §7.2.4, §7.3 and §7.4 were amended in the same change (`moonblokz-info` PR #8, commit `2eaacca`); the derived-parameter example is now seven bytes.

   An earlier iteration of this crate resolved the gap with an `arity()` query on the trait. That approach also worked, but it made the coupling a two-way conversation and would not have carried to registry-less callees, so it was replaced.

2. **The instruction count was stated as 30; the specification's own tables define 34.** The §7.2.2 group counts (4 + 4 + 3 + 3 + 7 + 6 + 6 + 1) and the §7.2.3 reference tables both give 34. Implemented as 34, and AC3 and the Dev Notes in this file are corrected to match; `opcode_groups_match_the_specified_partition` pins the per-group counts so the discrepancy cannot recur silently. The specification itself needed no change — only this story file was wrong.

3. **Two adjacent trap conditions overlapped in §7.3 — resolved, specification amended.** "The opcode itself extends past the end" (truncated instruction) and "the program counter falls outside the byte range" (control flow out of range) both describe running off the end. Resolved by a fixed split, documented on `execute`: sequential fall-off-the-end is `TruncatedInstruction`, and a *jump* computing an out-of-range destination is `ControlFlowOutOfRange`. Since the program counter only moves by sequential advance or by a jump, every way of leaving the program is covered by exactly one of the two. Not consensus-visible — both outcomes map to the same resolution tier — but it had to be fixed to be reproducible. Ratified 2026-08-16 and written into §7.3 (`moonblokz-info` commit `364d825`).

4. **The canonical text did not cover a jump into the middle of an instruction — resolved, specification amended.** §7.2.4 says jump operands are labels, but a destination that does not start a linearly decoded instruction has no line to label. `vm-dis` emits the explicit signed displacement in that case, which is what keeps `assemble(disassemble(bytes)) == bytes` exact for such programs. Ratified 2026-08-16 and written into §7.2.4 (`moonblokz-info` commit `364d825`).

   The same amendment narrowed a claim that measurement showed to be too broad. §7.2.4 asserted the round trip "for every program the decoder accepts", but a program whose jump destination leaves the byte range decodes and disassembles while `vm-asm` refuses to reassemble it — because §11 requires precisely that diagnostic. Verified with `02 64 00 01`. The claim is now scoped to programs `vm-asm` accepts, with the excluded case named.

**Implementation decisions worth recording.**

- **`STACK_DEPTH`, `LOCAL_SLOTS` and `MAX_NESTING` are const generics, not crate constants.** §12 marks all three *ratify after measurement*, so baking provisional numbers into this crate would put unsourced values into the tree and make them a property of the engine rather than of the deployment. As const generics the caller picks them, which also matches the rule that the fuel limit never enters this crate.
- **The operand stack doubles as the host-argument buffer.** The host wants `[key, arg0, …]` contiguously and the arguments are already contiguous on the stack, so `GETPARAM` shifts them up one slot and writes the key beneath them. This avoids a second array whose size would have needed either a fourth const generic or `generic_const_exprs` (unstable, and already deferred elsewhere in the workspace), and the depth check guarding the shift is the stack bound the machine already owes.
- **Nesting depth travels inside `Fuel`.** It is the other quantity that must be shared across a nested evaluation, and the specified host signature threads exactly one value through the call. `Fuel` is documented as the per-invocation execution budget rather than a pure fuel counter.
- **The cost table is derived from `INSTRUCTIONS`, and a cost of `0` marks an unallocated opcode.** One source of truth for the instruction set, and the table doubles as the runtime's definition of which bytes are instructions at all.
- **`Fuel` exposes only `new`.** No `remaining()` accessor: no caller in this story needs one, and tests read the field directly from inside the crate.

**Superseded implementation decision.** The operand stack still doubles as the host-argument buffer, but the count now comes from the instruction rather than from a host query, so `GETPARAM` no longer makes two calls into the host per execution.

**Deferred to Story 5.7.** `config-encoder` calls `vm-asm` as a library, which §11 describes as "enabling that dependency's tooling feature". AC9 requires the tools to be separate *packages* precisely because feature unification would break the dependency gate, so `vm-asm` is a separate package exposing a `lib` target; `moonblokz-configuration` should depend on the `moonblokz-vm-asm` package directly rather than on a feature of `moonblokz-vm`.

### File List

New repository `moonblokz-vm/`:

- `Cargo.toml`, `README.md`, `LICENSE`, `.gitignore`
- `src/lib.rs` — opcode space, instruction table, cost table, `Fuel`, `VmHost`, `TrapReason`, `VmOutcome`, `Vm::execute`
- `src/tests.rs` — 40 conformance tests
- `tools/vm-asm/{Cargo.toml, src/lib.rs, src/main.rs}` — assembler, 12 tests
- `tools/vm-dis/{Cargo.toml, src/lib.rs, src/main.rs}` — disassembler, 12 tests

Modified:

- `AGENTS.md` — "Shared libs" line now records the crate as scaffolded, with its tool packages.

### Review Round 1 (self-review, 2026-08-16) — closed by the project lead 2026-08-17

The interpreter core came through clean: pop/push guards, immediate-truncation
bounds, jump-target range, `pc` advance per opcode, operand order, arithmetic
totality, the fuel-charge ordering, and depth restoration on both host-call exit
paths. All eight `TrapReason` variants and all 34 opcodes are covered by
assertions.

One correctness defect and four tool defects, all reproduced before fixing:

1. **`GETPARAM` was stricter than §7.3 on a full stack.** Consuming one operand
   and pushing one result is a net effect of zero, but the implementation
   trapped `StackOverflow`, because building `[key, args…]` on the operand stack
   borrowed a free slot. Resolved at the cause rather than the symptom, on the
   project lead's call: the host call takes the selector as its own parameter,
   so the argument slice goes across as it stands — no copy, no borrowed slot.
   Specification §7.4 amended; regression test `getparam_with_arguments_fits_on_a_full_stack`.
2. `parse_hex` panicked on a multi-byte character (byte-length parity check, then
   byte slicing).
3. The README's `vm-dis` example carried the pre-`argc` encoding and decoded to
   nonsense while exiting zero.
4. `vm-dis`'s rustdoc claimed the round trip holds for a destination outside the
   program, contradicting the ratified §7.2.4.
5. `ADD 1 2` reported that `ADD` takes one operand; it takes none.

Not fixed, by decision: the assembler does not diagnose an out-of-range operand
index. It has no bound to check against — `ARG` is bounded by registry arity and
`LOAD` / `STORE` by a deployment constant — so it stays a runtime condition, and
§11's list of assembler diagnostics was corrected to say so.

## Change Log

| Date | Change |
|---|---|
| 2026-08-15 | Story 5.6 implemented: `moonblokz-vm` engine, `vm-asm`, `vm-dis`, conformance suite. Four specification gaps flagged for ratification. |
| 2026-08-16 | Gap 1 ratified as a self-describing `GETPARAM key_id, argc`; engine, both tools, the conformance suite, AC3, AC8 and specification §4 / §7.2.3 / §7.2.4 / §7.3 / §7.4 updated. Gap 2 corrected in this file. |
| 2026-08-17 | Project lead reviewed the story against the HTML companion (`story-5-6-review.html`) and closed it. Two items recorded in `deferred-work.md`: the CI size gate that would make the mnemonic table's zero device cost an enforced invariant rather than a consequence, and the residual bounds checks. |
| 2026-08-16 | Review round 1: host call takes the selector separately, fixing a full-stack `GETPARAM` deviation from §7.3; four tool defects fixed; §7.4 and §11 amended. 68 tests. Awaiting the project lead's review pass. |
| 2026-08-16 | Gaps 3 and 4 ratified and written into specification §7.3 and §7.2.4; the round-trip claim scoped to programs `vm-asm` accepts. All four gaps closed; no code change was needed for either. Repository published at `github.com/petersallai/moonblokz-vm`. |
| 2026-08-19 | Terminology rename ratified by the Project Lead: the mnemonic is now **`GETCONFIG`** and the host constant **`HOST_RESOLVE_CONFIG`** (opcode `0x70` unchanged, so no compiled bytecode and no wire format is affected). The self-documenting pair `GETCONFIG` / `GETCHAININFO` replaces `GETPARAM` / `GETENV`; the VM's stated invariant was corrected with it — it depends on no MoonBlokz crate and interprets no identifier, rather than avoiding domain vocabulary. Narrative text above is left as written at the time. |
