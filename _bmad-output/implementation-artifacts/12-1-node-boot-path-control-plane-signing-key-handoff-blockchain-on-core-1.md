# Story 12.1: Node Boot Path — Control Plane, Signing-Key Handoff, Blockchain Task on Core 0 (AR12; FR68, FR59, FR54)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **All decisions are RATIFIED (Project Lead, 2026-11-23).** D1, D2 and D7 differ from the first proposal. Read "Decisions" before anything else.
> - **D1 — core swap.** On the RP2040, flash erase and program work only from Core 0 (`embassy-rp` 0.8). So the **blockchain task runs on Core 0**, where it owns the storage directly. The USB console (and, later, the radio) runs on **Core 1**. The epic title said "Blockchain on Core 1"; this file supersedes it.
> - **D2 — slot in the task future** (the Project Lead's in-place initialization design, Medium part X/2): no `static`, no `StaticCell`, no `unsafe`.
> - **D7 — no `Cargo.lock` commit and no pins** while in development.
>
> Dev-story starts with the KB PR that records D1–D8 (Task 0).
>
> **Baselines (2026-11-23):**
> - `moonblokz-blockchain` `main` = `d2d397c`.
> - `moonblokz-storage` `main` = `53ce574`. The foreign worktree branch `deep-code-and-prd-review` stays untouched.
> - `moonblokz-crypto-lib` `main` = `9f6a3d3`.
> - `moonblokz-info` `main` = `11a2bca`.
> - `moonblokz-node-rp2040`: local only, no commits. Its GitHub repo (`main`, LICENSE-only initial commit) exists. Every local file is uncommitted work, to be kept: the 2026-10-09 build fix, the per-scheme `CORE1_STACK`, `memory.x`, and the DEC-288 rename.
> - `moonblokz-node-runtime`: the GitHub repo exists (`main`, LICENSE-only); there is no local directory.
> - Next free register numbers: **DEC-289**, **O-047**.
> - Footprint before (`story-6-13-review.footprint.json` "after_review"):
>
>   | Scheme | `SLOT` | Stack peak | Core 1 | Margin |
>   |---|---:|---:|---:|---:|
>   | schnorr | 108 528 B | 22 060 B | 32 KiB | 4 373 B |
>   | bls-min-sig | 87 200 B | 46 568 B | 57 KiB | 101 B |
>   | bls-min-pk | 73 968 B | 54 280 B | 70 KiB | 21 B |
>
>   These are probe figures: the blockchain task stack is still Core 1 there.

## Story

As a node-firmware developer,
I want the node to boot the blockchain from the storage control plane, with the signing key handed from storage directly to the crypto module,
so that a provisioned node runs the chain, and the blockchain module never receives the key (FR68).

## Acceptance Criteria

**AC1 — The `moonblokz-node-runtime` crate (DEC-288, D2).** A new `no_std`, no-alloc, `unsafe`-free library crate in its own repository.

- **Dependencies:**
  - It depends on `moonblokz-blockchain`, `moonblokz-crypto` (`CryptoTrait`), `moonblokz-storage` (`StorageTrait` only, no backend), `moonblokz-configuration`, `embassy-time`, `embassy-sync`, `embassy-futures` and `log` 0.4 (the logger `rp-usb-console` installs).
  - It does **not** depend on `embassy-executor`, `embassy-rp`, or any backend or board crate.
  - It forwards the scheme features (`schnorr` / `bls-min-sig` / `bls-min-pk`, DEC-246) and the block-size tier features (DEC-220) like its sibling crates.
- **Public surface:** exactly one generic `pub async fn run(...) -> !` plus the `LocalCommand` enum (only `Genesis { currency: u64 }` in 12.1; the architecture §1.4 `local_api` arm). It is not a `#[task]`: task functions cannot be generic. The signature:
  ```rust
  pub async fn run<C: CryptoTrait, S: StorageTrait, M: RawMutex, const Q: usize,
      const MAX_NODES: usize, const SNAKE_CHAIN_LENGTH_MAX: u32, const MAX_BLOCKS: usize,
      const MAX_BRANCH_COUNT: usize, const MAX_BLOCK_UTXO_OUTPUT: usize>(
      crypto: C, storage: S, local_node_id: u32,
      node_zero_public_key: [u8; PUBLIC_KEY_SIZE], prng_seed: u64,
      genesis_chain_config: &'static [u8],
      commands: Receiver<'_, M, LocalCommand, Q>) -> !
  ```
  - The board chooses the profile through the const generics.
  - `run` builds `ChainConfiguration::new(NoopConfigChangeSink, Chain::BUILD_LIMITS)` itself.
- **Slot placement (D2):**
  - The `MaybeUninit<Chain>` slot is a **local of `run`**: `let mut slot = MaybeUninit::uninit(); let bc = Chain::init(&mut slot, …);`.
  - `init` is followed by a commented, **load-bearing** `embassy_futures::yield_now().await`. The slot stays alive across suspend points, so it is a field of `run`'s future, and through the caller's task it lands in static `TaskStorage`, not on a stack.
  - The comment states this and forbids "cleaning up" the line.
- **Sequence:**
  1. `init`.
  2. `yield_now().await`.
  3. `initialize_from_storage(now)`, then log the `InitOutcome`. Outcome and reason enums have no `Debug` in production (`InitOutcome`, `RestartRejectReason` and `TickOutcome` derive it only under `cfg(test)`; `GenesisRejectReason` has none). Log them through a hand-written `match` to a `&'static str`, and do not add derives (§0).
  4. Loop on `select(timer, local_command)`:
     - `NextCall::At(t)` arms `Timer::at(Instant::from_millis(t))`. `NextCall::Idle` arms nothing (a pending future).
     - The timer arm calls `on_tick(now)`.
     - The command arm handles `Genesis` (AC5).
  - `now` is always `Instant::now().as_millis()`, local monotonic ms since boot (architecture §1.5).
- **Not yet:** the FR66 radio mapping is a later Epic 12 story, after 8.4. `TickOutcome::SendParentRecoveryRequest` and the genesis blocks are logged and dropped.

**AC2 — Core assignment and boot on the board (`moonblokz-node-rp2040`, D1).**

- **Core 1** (`spawn_core1`, `CORE1_STACK`, its own executor) runs the USB console: `rp_usb_console::start` with Core 1's spawner and the command channel's sender. It starts first, so provisioning and boot logs reach the terminal. The radio moves here in the later radio story.
- **Core 0** (the `#[embassy_executor::main]` executor) runs the boot sequence, then the blockchain task:
  0. `embassy_rp::install_core0_stack_guard()` as `main`'s first statement. It costs no RAM. A Core 0 overflow becomes a HardFault and a reset instead of silently running into `.bss`, where the blockchain's `TaskStorage` lives. Core 1 gets its MPU guard automatically (`multicore.rs` `core1_setup` → `install_stack_guard`).
  1. `NodeStorage::new(FLASH, offset)`.
  2. `load_control_data()`:
     - `ControlPlaneUninitialized` → wait for `/I` (AC6).
     - Any other error (`ControlPlaneCorrupted` / `Incompatible`, `BackendIo`) is logged by name; the node also waits for `/I`.
  3. `own_node_id` from that read.
  4. `load_private_key()`, then `Crypto::new(key)`. The key array goes out of scope right after; the board keeps no copy beyond the constructor call.
     - A `Crypto::new` error is logged, and the node waits for `/I` like any other load error. Under D6 this is unreachable for a node provisioned after this story. Waiting rather than halting lets a node provisioned before 12.1 with an invalid key be re-provisioned without a re-flash.
  5. `prng_seed = RoscRng.next_u64()` (D8).
  6. Spawn the board's concrete `#[embassy_executor::task]` on Core 0, which awaits `moonblokz_node_runtime::run(crypto, storage, own_node_id, NODE_ZERO_PUBLIC_KEY, seed, receiver)`.
- **Unprovisioned node:** `load_private_key()` is never called before `storage.init` succeeds.
- **Fewer argument copies (C1, measured):** by-value arguments are kept once per async layer. Prefer creating the storage and `Crypto` *inside* the board's blockchain task rather than in `main`, so no value stays alive in `main`'s future across the `/I` await. In that case the task takes the `FLASH` peripheral and the command receiver, and runs provisioning itself. Choose whichever form measures smaller (AC7).
- **`Cargo.toml`:** add `moonblokz-crypto` (the epics scope requires a direct crypto dependency) and `moonblokz-node-runtime` as path dependencies. Extend the `schnorr` / `bls-min-sig` / `bls-min-pk` features so they forward to both.
- **Storage stays on Core 0.** The storage is moved into the task. Every erase and program (`save_block`, `set_chain_configuration`, replica repair) runs on Core 0, where `embassy-rp` allows it and pauses Core 1 automatically. No adapter or proxy exists.
- **Command routing:** the USB task on Core 1 pushes raw commands into the existing cross-core `COMMAND_CHANNEL` (`CriticalSectionRawMutex`).
  - During provisioning, Core 0's `main` reads `/I`.
  - After boot, a small Core 0 task parses `/G_<currency>_` and forwards `LocalCommand::Genesis` to the runtime.

**AC3 — Stack budget after the swap (D1; amends DEC-137 / DEC-254).**
- **Core 0's main stack** is the blockchain task stack. Under cortex-m-rt it is the RAM left above `.data` + `.bss` + `.uninit`.
- **Gate** (in `footprint.py`, computed unconditionally, including when the node links the blockchain):
  `270 336 − (.data + .bss + .uninit) − Σ estimates(mempool 24 883, radio-lib 61 440, crypto scratch 4 096, Core 1 radio-task stack estimate) ≥ ceil(1.25 × node-ELF peak)`.
  - `.bss` already holds `CORE1_STACK` and the blockchain's `TaskStorage` (`POOL`). The storage page buffer is measured inside `POOL`, so its 4 096 estimate row is dropped.
  - "Other task stacks" is replaced by a Core 1 radio-task stack estimate, because the radio tasks will share `CORE1_STACK`.
  - The **peak is measured on the node ELF**: `stack_depth.py` from the board blockchain task's poll function, which includes the memcpy temporaries of by-value arguments (C1). The probe's root peaks are not enough on their own.
  - `max_nodes_fit` uses the same terms, minus `POOL`, plus the probe's `SLOT` at the candidate size.
- **`CORE1_STACK`** is resized to the USB console's measured need plus 25 %. The start value is 8 KiB, corrected after AC8's painted measurement. The per-scheme 32 / 57 / 70 KiB `cfg`s go.
- **`MAX_NODES`:** the per-scheme profiles (1000 / 258 / 211) are re-checked with `budget`.
  - A profile that still fits stays.
  - A profile that grows or shrinks is reported to the Project Lead before it changes; DEC-254 re-fit is on the Project Lead's word.

**AC4 — FR68 key pairing at genesis (D5).**
- `process_genesis` refuses with a new `GenesisRejectReason::KeyMismatch` when `self.crypto.public_key()` ≠ `self.node_zero_public_key`. It refuses before it signs or saves anything.
- A test covers the refusal: nothing is stored, and the phase is unchanged.

**AC5 — Genesis trigger for node #0 (D4).**
- **The command:** the USB console accepts `/G_<initial_total_network_currency>_`.
- **The guards:** the runtime calls `process_genesis(currency, GENESIS_CHAIN_CONFIG)` only when **both** hold:
  - `local_node_id == 0`;
  - the boot outcome was `StartedCollecting`, which already implies no admitted or unusable blocks.
  
  Otherwise it logs a refusal and ignores the command.
- **Why the order matters:** `process_genesis`'s `StorageNotEmpty` check sees only in-memory blocks and the lock. It must therefore never run before `initialize_from_storage`, or it would overwrite the durable chain.
- **The config:** `GENESIS_CHAIN_CONFIG` is chain-config *content*, baked into the board build (D4). The USB read buffer is 255 B, too small for it.
- **After success:** the runtime logs both block hashes, then calls `on_tick(now)` for the first `NextCall`, because `process_genesis` returns none.

**AC6 — Provisioning hardening (D6).**
- `/I_<node_id>_<key>_` validates the key with `Crypto::new` before `storage.init`. An invalid key is refused with a log line. Without this check, after this story an invalid key would be stored and fail only at boot, at `Crypto::new`. That covers a BLS key ≥ r (about half of random 32-byte values) and a zero or ≥ n Schnorr key.
- The key length check stays 64 hex characters (`PRIVATE_KEY_SIZE = 32` for every scheme).

**AC7 — Repositories, build and gates.**
- **`moonblokz-node-runtime`:**
  - Bootstrap per the new-repo flow: `git init` and remote add, rebase over the LICENSE-only initial commit, story branch, draft PR against `main`.
  - Library `Cargo.toml` metadata as in `moonblokz-vote` (`license = "MIT"`, `repository`, `keywords`, `categories`). Edition 2024. A short README in the sibling style.
  - Gates, per scheme `S`:
    - `cargo test --no-default-features --features S,block-size-2016`;
    - `cargo clippy --all-targets … -- -D warnings`;
    - `cargo fmt --check`.
  - No `unsafe`, so no Miri gate.
- **`moonblokz-node-rp2040`:**
  - Bootstrap the same way. The first commit on the story branch is the local work unchanged, so the PR shows the 12.1 diff on top. `tools/footprint` moves in as a separate commit (DEC-287).
  - `Cargo.lock` stays ignored and `lora-phy` stays unpinned (D7).
  - Release builds pass under all three schemes, and `cargo clippy` is clean.
  - The executor arch features the board uses (`arch-cortex-m`, `executor-thread`) are named on the binary's own `embassy-executor`. Today they arrive only through radio-lib's feature unification.
  - Every board build, clippy run and gate needs both env vars (D3, D4), set to absolute paths.
- **`moonblokz-blockchain`:** the per-scheme test, clippy and fmt gates, and Miri `init_` (AGENTS.md).
- **Footprint:**
  - `footprint.py --scheme S` for the three schemes, from its new path.
  - The tool reads the node ELF: the blockchain task's pool, `moonblokz_node_rp2040::<task_fn>::POOL` (TaskStorage header plus future; `embassy-executor-macros` 0.7 emits `static POOL` inside the task fn), matched by a regex that names the task fn. A bare `\bPOOL\b` also hits `__embassy_main::POOL` and the USB pools. The tool also reads `CORE1_STACK`, flash and `.uninit` (today `ram_static` omits it), under AC3's gate.
  - `LIVE` becomes three directory levels up after the move.
  - The per-root stack peaks still come from the probe.
  - Compare in the same workspace path (memory: `--base` shifts by build path).
  - Report per scheme the `POOL` − `size_of::<Chain>()` delta and the argument copies on the node-ELF peak (C1). The validator measured about 2 × (`Crypto` + `NodeStorage`) per async layer on host and thumbv6m; the storage carries a 4 KB page buffer. The Project Lead's article measured a 1 : 1 transfer for the `Chain` itself.
  - A BLS profile that no longer fits is a stop signal: report it. No redesign inside the story.
  - Figures hold for the dependency state at measurement time (D7).

**AC8 — Hardware run (Project Lead).** Instructions go in Dev Notes; results are recorded in the Dev Agent Record.
1. Provision a node (≠ 0). After reboot it logs `StartedCollecting`. With no radio and no Stored head, `NextCall` is `Idle` (`api/calls.rs` `next_parent_recovery_call`), so no tick is expected in 12.1.
2. Provision node #0 and send `/G_<currency>_`. It logs `Ready` and both genesis hashes. This is the first real flash write by the blockchain.
3. Reboot node #0. It logs `ResumedReady` with no `BackendIo`. An anchor failure at restart would surface as `Rejected(ChainConfigUnusable)`; `KeyMismatch` cannot occur, because genesis is not called.
4. Read the painted-stack high-water marks for Core 0's main stack and for `CORE1_STACK`, for each scheme the run covers.
   - Painting sits behind a `stack-report` cargo feature, so it is absent from release. A periodic board task logs both marks every 5 s; there are no ticks to hook.
   - Record the marks against the footprint figures.
   - The USB console must stay responsive while Core 0 computes: a Core 1 heartbeat log line (under `stack-report`) keeps arriving during `process_genesis`.

**AC9 — Documentation and knowledge base** (Task 0 and Task 7).
- **Decision register:**
  - DEC-289..296 for D1–D8.
  - DEC-137 and DEC-254 amended (the blockchain task stack is Core 0's main stack).
  - DEC-117, DEC-268 and O-020 → "done (12.1)".
  - O-017 note: deferred during development (D7).
  - O-047: release reproducibility; the sibling path-crate commits are not captured by any lock.
- **Architecture:**
  - §1.4: the core assignment (D1) and the hardware reason.
  - §3.6 rationale #1 and #2: the anchor and seed sources (D3, D8).
  - §8 and §13 task 8: the new stack model.
  - §13 tasks 4 and 10: built.
  - Also fix the §2.3 diagram's "seeded from initial node_id + restart timestamp", which contradicts DEC-230.
- **System constraints:** the RAM budget sections that name "Core 1 = blockchain".
- **PRD:**
  - FR54: the local-interface trigger is `/G_<currency>_`, with build-baked config (D4).
  - FR68: the genesis key-pairing check (D5), with a PRD Provenance entry for the behavior change.
- **Operating model:**
  - §7.8's closing sentence → built (12.1).
  - T1 names the trigger, and its refusal column gains `KeyMismatch`.
- **Storage implementation:**
  - The "integration flow" names the Core 0 boot order.
  - Correct its stale "Git dependency is still the primary integration model".
- **Workspace `AGENTS.md`:**
  - the footprint command's new path;
  - the runtime crate in the repo list;
  - the runtime's gates;
  - the Miri exemption, which still lists only the board binary.

## Decisions

**§0.1 (DEC-139) checks:**
- **Ratified principles touched:**
  - §1.4 / AR12: the radio is isolated from the multi-second blocking verification (13 s Schnorr, 42–52 s BLS evidence).
  - DEC-137 / DEC-254: the blockchain task stack is sized to the measured peak.
  - DEC-288: the runtime is hardware-independent.
  - DEC-117 / DEC-267: the key goes to the runtime only, through a backend-inherent method.
  - FR69 / §3.6 #1: an out-of-band anchor.
  - DEC-230: an unpredictable seed.
  - The in-place initialization design: a task-future slot, no statics in the library, and the simulator runs the same task with `pool_size`.
- **Incremental mechanism:** none.
- **New state:** none persisted. No new statics: D2 removes the probe-style static altogether.

**D1 — Core assignment (RATIFIED: swap; USB on Core 1; Project Lead, 2026-11-23).**
- **Hardware fact:** `embassy-rp` 0.8 `flash.rs` `in_ram` returns `Error::InvalidCore` off Core 0, and pauses Core 1 during an erase or program.
- **Ratified:** the blockchain task runs on **Core 0** and owns the storage directly. The USB console (and later the radio) runs on **Core 1**.
  - The isolation of §1.4 holds structurally, mirrored.
  - The only flash writer sits on the only core allowed to write. No cross-core write proxy, no shared static backend, no deadlock risk.
  - The pause during an erase (≈ 45 ms per 4 KB page) is the same under any assignment, because XIP is off.
  - IRQs bound at `embassy_rp::init` (timer, GPIO, DMA) stay on Core 0. Thread-mode computation does not block them.
  - Stack guards: `embassy-rp` installs an MPU guard on Core 1's stack automatically, and Core 0 gets one with `install_core0_stack_guard()` (AC2 step 0). The blockchain stack therefore stays guarded after the swap.
- **USB on Core 1** keeps logs and commands flowing during long verifications.
- **Amends:** DEC-137 / DEC-254 (stack model, AC3) and §1.4's "Core 1 hosts the blockchain task".
- **Rejected:**
  - (a) Blockchain on Core 1 with a Core 0 flash-service proxy: about 100 lines of safety-critical cross-core RPC, plus a shared backend behind a mutex, to preserve a layout that a mirror-image layout serves equally well.
  - (c) A custom flash routine that pauses Core 0: it re-implements the in-RAM flash and inter-core lockout outside `embassy-rp`.
  - "Swap with USB on Core 0": the console would stall during verifications.
- *The first proposal recommended (a). It counted re-specifying the stack documents as a cost and claimed the isolation would hold only by convention, which was wrong.*

**D2 — Runtime / board split and the `Blockchain` slot (RATIFIED: slot in the task future; Project Lead, 2026-11-23).**
- **Ratified:**
  - The runtime is one generic `async fn run`. It holds the `MaybeUninit` slot as a local across a load-bearing `yield_now().await` (AC1).
  - The board wraps `run` in its own concrete `#[task]`.
  - The simulator (Story 11.5) wraps the same `run` in its `pool_size = N` task, with the same code path.
  - The board loads the key: `load_private_key` is a backend-inherent method that a generic runtime cannot name. The board also constructs `Crypto` and passes both by value.
- **Rejected:**
  - A `static mut SLOT` or `StaticCell` in the board: a static is one-per-program, and it adds a host / simulator divergence. The footprint probe's `static mut SLOT` is a measurement artifact, not a pattern.
  - radio-lib-style feature-selected types and tasks inside the runtime: they move the profile and the backend choice into the runtime, against DEC-288.
- **Cost:** `footprint.py` measures the task pool symbol instead of `SLOT`, and the load-bearing `.await` is protected in review (AC7).

**D3 — The source of `node_zero_public_key` (RATIFIED (a)).**
- **Ratified:** the anchor is baked into the board build: `include_bytes!(env!("MOONBLOKZ_NODE_ZERO_PUBLIC_KEY"))`, a raw-key file typed `[u8; PUBLIC_KEY_SIZE]`.
  - A wrong size for the scheme is a compile error.
  - There is no default: a wrong anchor never converges (FR69).
  - `footprint.py` sets the variable to a dummy file.
- **Rejected:**
  - The anchor in `init_params` via `/I`: §3.6 #1 requires an out-of-band source.
  - A source constant: chain identity would sit in commits.

**D4 — The genesis trigger and its inputs (RATIFIED (a)).**
- **Ratified:** `/G_<currency>_` under AC5's guards. The chain-config content is baked at build (`MOONBLOKZ_GENESIS_CHAIN_CONFIG`).
- **Rejected:**
  - An automatic genesis on node #0's first boot: a wiped node #0 would found a second chain.
  - Deferring the trigger to Epic 10: no chain could start on hardware, and `process_genesis`, the peak root, could not be measured there.

**D5 — FR68 key pairing at genesis (RATIFIED (a)).**
- **Ratified:** the comparison sits in `process_genesis` (AC4).
- **Rejected:**
  - A runtime-side check: it duplicates a module invariant outside the module.
  - Deferring to 8.x: genesis is the first signature, and it happens in 12.1.
- **Unchanged:** the non-zero nodes' check against the registered key stays with 8.x.

**D6 — Provisioning hardening (RATIFIED (a)).** `Crypto::new` validates the key at `/I`, and non-`Uninitialized` load errors are logged by name.
- **Cost:** 0.16 / 2.05 / 1.32 s (schnorr / min-sig / min-pk) on the provisioning path.
- **Rejected:**
  - Leaving provisioning unchanged: an invalid key would be found only at the next boot.
  - Detecting it only at boot and re-provisioning then: the operator learns of the error after disconnecting.

**D7 — `Cargo.lock` and pins (RATIFIED: neither, during development).**
- The Project Lead tracks current versions of embassy and every other dependency during development, so there is no `Cargo.lock` commit and no `lora-phy` `rev` pin.
- O-017 stays open for binary repositories and is revisited before a release or field deployment.
- Consequence: footprint and stack figures hold for the dependency state at measurement time. After a dependency moves, re-measure; do not pin.
- **Rejected:**
  - Commit `Cargo.lock` and pin `lora-phy` now (O-017's recommendation): it would freeze upstream tracking during development.
  - Pin only `lora-phy`'s `rev`: the same reason.

**D8 — The source of `prng_seed` (RATIFIED (a)).**
- **Ratified:** `embassy_rp::clocks::RoscRng.next_u64()` on Core 0 at boot, passed as a plain `u64`.
- **Rejected:**
  - The SX1262 `GetRandom`: the radio is not initialized in 12.1.
  - A counter or node-id hash: predictable, against DEC-230.

## Tasks / Subtasks

- [x] **Task 0 — KB ratification PR** (`moonblokz-info`, branch `story-12-1-node-boot`), merged before code. It covers AC9's decision, architecture, system-constraints and PRD parts.
- [x] **Task 1 — Bootstrap both repositories** (AC7).
  - [x] 1.1 `moonblokz-node-rp2040`:
    - Add the remote, rebase over the initial commit, and create the story branch.
    - The first commit is the local work, unchanged.
    - Then move `tools/footprint` in from the workspace root, as a separate commit.
  - [x] 1.2 `moonblokz-node-runtime`: `cargo new --lib`, edition 2024, metadata, README, scheme and tier features.
- [x] **Task 2 — Blockchain: FR68 genesis check** (AC4, D5).
  - [x] 2.1 Add `GenesisRejectReason::KeyMismatch`, checked after `LocalNodeIdNotZero` and before any signature or save.
  - [x] 2.2 Add the refusal test, plus a negative check: removing the comparison must fail it.
- [x] **Task 3 — Runtime** (AC1, AC5).
  - [x] 3.1 `run`: the slot local, the load-bearing `.await` with its comment, the boot sequence, and the `select` loop.
  - [x] 3.2 `LocalCommand::Genesis { currency }` and its guards.
  - [x] 3.3 Host tests (see Testing).
- [x] **Task 4 — Board** (AC2, AC3, AC5, AC6).
  - [x] 4.1 Core assignment:
    - `spawn_core1` first, with the USB console on Core 1;
    - the Core 0 boot order;
    - key → `Crypto::new`;
    - the seed;
    - the anchor and genesis config via `include_bytes!(env!(..))`.
  - [x] 4.2 The Core 0 blockchain task wrapping `run`, plus the `/G_` parsing task feeding `LocalCommand`.
  - [x] 4.3 Key validation at `/I`, and load errors logged by name.
  - [x] 4.4 `CORE1_STACK` resized; the per-scheme `cfg`s removed; the executor arch features named.
  - [x] 4.5 The `stack-report` feature: paint Core 0's free main stack and `CORE1_STACK` at boot, log both high-water marks from a periodic board task every 5 s, and add a Core 1 heartbeat log line.
- [x] **Task 5 — Footprint** (AC3, AC7).
  - [x] Move the tool; `LIVE` moves three levels up.
  - [x] Rework the gate as AC3 states: unconditional `budget`, the estimate rows, and `.uninit`.
  - [x] Read the named task pool symbol.
  - [x] Take the peak from the node ELF.
  - [x] Set the env dummy files, sized per scheme: anchor 32 / 96 / 48 B.
  - [x] Run the three schemes and save `story-12-1-review.footprint.json`.
- [x] **Task 6 — Hardware run** (AC8, Project Lead): prepare the step list and the flashing commands.
  - [x] Document how to produce the baked files:
    - `MOONBLOKZ_GENESIS_CHAIN_CONFIG` = `config-encoder` output minus its trailing `SIGNATURE_SIZE` bytes. The encoder emits content followed by node #0's content signature, and `process_genesis` frames and signs the content itself. BLS content must declare ID 33 (DEC-252); the encoder adds it.
    - `MOONBLOKZ_NODE_ZERO_PUBLIC_KEY` = node #0's `Crypto::new(key).public_key()` serialized, 32 / 96 / 48 B. Add a tiny host helper if no tool emits it.
- [x] **Task 7 — KB built-status and docs** (the rest of AC9, `AGENTS.md`).
  - [x] Close `deferred-work.md` triage D11 and the 12.1 boot notes.
  - [x] Run `operating-model-built-check.py`.

### Review Findings

Code review 2026-11-24: three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor) over the five code repositories and the KB PR. Two findings were checked by hand against the source:
- `rp-usb-console` resets `buf_position` on overflow without clearing `buf`;
- the cortex-m-rt default `HardFault_` is `loop {}`.

- [x] [Review][Decision] DN1 Recovery after a boot that cannot serve a chain — after `BOOTED` the console accepts only `/G_`, so the node is stranded until a re-flash (blind+edge). Three cases reach this:
  - a `Rejected` outcome (`ControlPlaneUnreadable` / `ChainConfigUnusable` / `NoUsableTree`) logs once and idles on `NextCall::Idle` for ever;
  - a partial genesis (block #0 saved, the configuration not) reboots to a state where `/G_` is refused;
  - provisioning is offered on `BackendIo` / `ControlPlaneIncompatible` too, and `/I_` then erases the whole storage region, the retained chain included (pre-existing behaviour, kept by D6).
- [x] [Review][Decision] DN2 PRD left unchanged against AC9 — FR68 already requires the genesis key-pairing check, and FR54 names no transport, so `/G_` and the baked config are recorded in architecture §3.6 / DEC-292 instead. AC9 listed PRD FR54 / FR68 edits; confirm or ask for them (auditor).
- [x] [Review][Patch] P1 footprint.py fails open [moonblokz-node-rp2040/tools/footprint/footprint.py] (blind+edge+auditor). Fixes:
  - exit when the node links the blockchain but `blockchain_task::POOL` is not found, or when `stack_depth` prints no result;
  - sanity-check the pool overhead (0 ≤ overhead ≤ 16 KiB, else the probe and node `MAX_NODES` differ);
  - report the task-poll frame (argument copies on the peak) per scheme (AC7);
  - label the node-peak and Core 1 rows so a `--base` table does not compare different quantities.
- [x] [Review][Patch] P2 The Core 0 guard comment promises "a reset" [moonblokz-node-rp2040/src/main.rs `main`]. The default `HardFault_` loops, so state the actual effect: a HardFault halt instead of silent `.bss` corruption. The guard-failure warning is logged before any logger exists; keep the result and log it after the console starts (blind+edge+auditor).
- [x] [Review][Patch] P3 `command_text` keeps stale bytes after the first NUL [moonblokz-node-rp2040/src/main.rs `command_text`]. `rp-usb-console` reuses its buffer on overflow; split at the first NUL before UTF-8 decoding (edge).
- [x] [Review][Patch] P4 Provisioning feedback and key hygiene [moonblokz-node-rp2040/src/main.rs `provision`] (edge):
  - the error paths log `trimmed` / `node_id_str`, which can echo the key hex;
  - a non-`/I_` line while unprovisioned is dropped without a word.
- [x] [Review][Patch] P5 `/G_0_` founds a chain with zero currency [moonblokz-node-rp2040/src/main.rs `main`]. Refuse 0 with the usage line (edge).
- [x] [Review][Patch] P6 A `load_private_key` I/O error is not logged by name [moonblokz-node-rp2040/src/main.rs `load_identity`] (auditor, D6).
- [x] [Review][Patch] P7 KeyMismatch ordering is not tested [moonblokz-blockchain/src/api/tests/genesis.rs]. Add a wrong-key case on uninitialized storage that must still return `KeyMismatch`, not `StorageNotInitialized` (blind).
- [x] [Review][Patch] P8 Runtime test harness [moonblokz-node-runtime/src/tests.rs] (blind+auditor):
  - the `is_pending` assert is vacuous (`run` returns `!`);
  - the poll budget is magic; poll until the command channel is drained;
  - drop the dead `_assert_future`;
  - lend `&mut Backend` (the production `S = &mut NodeStorage` path) instead of the `Shared` wrapper.
- [x] [Review][Patch] P9 Runtime hygiene [moonblokz-node-runtime/src/lib.rs]. `tick` gets an exhaustive `match` on `TickOutcome` (an added variant becomes a compile error, like the other names). The `run` doc still says storage is moved in by value (blind+auditor).
- [x] [Review][Patch] P10 KB prose still in the old model [moonblokz-info] (auditor):
  - system constraints §3.2 trailing paragraph, §3.3 "Core 1 the largest" / "4 KB", §3.4 intro and the "until the node instantiates" sentences;
  - architecture §8 "4 KB", §12 / §12.2 intros, the min-pk rationale, decision row 16, risk rows;
  - index line on the Core 1 stack;
  - storage implementation heading "Git dependency is still the primary…";
  - workspace `AGENTS.md`: the footprint gate wording, the board env vars, the runtime's fmt / thumbv6m gates.
- [x] [Review][Patch] P11 `epics.md` Story 12.1 still says "Blockchain on Core 1" and "the runtime reads … the key" [_bmad-output/planning-artifacts/epics.md] (auditor, divergence 9).
- [x] [Review][Patch] P12 AC8 step list with expected log lines is missing [moonblokz-node-rp2040/README.md + story Dev Notes] (auditor).
  - DN1 resolved (Project Lead): an explanatory boot log plus an erase guard. A Rejected boot logs its reason and "flash the matching build". `/I_` erases at once only on an uninitialized control plane; otherwise `/E_` must arm the erase first. The README gains a recovery section. Partial-genesis repair is deferred.
  - DN2 resolved (Project Lead): add to the PRD. FR54 names the `/G_` trigger and the build-baked configuration; FR68 names `KeyMismatch`; a Provenance entry and the FR digests follow (KB PR #92).
  - Patches applied, and the measurements redone afterwards:
    - New runtime test: a non-matching firmware logs `Rejected(ChainConfigUnusable)` with the recovery hint.
    - New blockchain test: `KeyMismatch` comes before the storage probe. A mutant that moves the check after the probe fails it; the source was restored byte-identical.
    - The bls-min-sig peak first grew by 2 KB, because the new boot log widened `restore`'s frame. Moving the log into an out-of-line `log_boot` fixed it.
    - Final margins 779 / 827 / 203 B; largest fits 815 / 247 / 98.
- [x] [Review][Defer] Core 1 stack gate not computed by the tool [footprint.py] — deferred. `TaskStorage::poll` roots cannot be told apart by core; the 8 KiB reservation is checked by AC8's painted run; the radio story re-sizes it.
- [x] [Review][Defer] The private key's residue in `page_buffer` [moonblokz-storage/src/backend_rp2040.rs] — deferred. Since DEC-297(a) the control page, key included, stays in the backend's buffer, which lives in static `TaskStorage`. It is unreachable by type (FR68 holds); zeroization is NFR6, out of scope as in 6.9.
- [x] [Review][Defer] Partial genesis (block #0 saved, block #1 or the configuration not) cannot be re-founded [moonblokz-blockchain `process_genesis` / restart] — deferred, DN1. The node logs the restart outcome; recovery is a flash erase and a new provisioning (the console takes no `/E_` after a boot). A blockchain-side repair belongs to the restart/repair path (Story 5.10 note).
- [x] [Review][Defer] A HardFault halts and does not reset [moonblokz-node-rp2040] — deferred. A reset needs a watchdog or a lockup-safe fault handler; a fault during exception stacking on an overflowed MSP locks the M0+ up. Owner: none, raise with OTA / watchdog work.

## What does not exist (do not assume it)

- No node code calls `Blockchain::init`, `load_private_key` or `Crypto::new`. Today Core 1 runs an idle `core1_task`, and the USB console runs on Core 0.
- No `node_zero_public_key`, genesis-config or `prng_seed` source exists outside tests. The footprint probe passes `[0; N]`, `5` and `7`.
- No API returns the control data and the key in one pass. Both calls run on Core 0 at boot with nothing else writing in between, so they see the same snapshot. Any repair also happens there, before the blockchain's own `load_control_data`.
- `initialize_from_storage` ignores `ControlPlaneData.own_node_id`. `local_node_id` comes only from `init`, which is why the board reads it.
- `process_genesis` returns no `NextCall`, and `NextCall` has no derives.
- The binary's executor arch features come only from radio-lib today (feature unification).

## Dev Notes

### Code map

**Blockchain:**
- `api/genesis.rs` `init(slot: &mut MaybeUninit<Self>, crypto, storage, chain_config, local_node_id, node_zero_public_key, prng_seed) -> &mut Self`: infallible, lands in Collecting, derives the dedupe salt. Its doc already describes the task-future placement; correct its stale "~45.6 KB / ~66.6 KB" sizes.
- `api/genesis.rs` `process_genesis(currency, content_bytes)`.
- `api/restart.rs` `initialize_from_storage(now) -> CallResult<InitOutcome>`.
- `api/calls.rs` `on_tick(now)`.
- `api/outcomes.rs` `NextCall { At(u64), Idle }`.
- `api/mod.rs` `Blockchain<Crypto: CryptoTrait, Storage: StorageTrait, Config: ChainConfigTrait, MAX_NODES, SNAKE_CHAIN_LENGTH_MAX, MAX_BLOCKS, MAX_BRANCH_COUNT, MAX_BLOCK_UTXO_OUTPUT>`.

**Configuration:** `ChainConfiguration::new(NoopConfigChangeSink, Chain::BUILD_LIMITS)`, as in the probe.

**Storage:**
- `backend_rp2040.rs`: `new(FLASH, offset)`, `load_control_data`, `load_private_key` (inherent), and the repair in `load_primary_control_record_and_repair`.
- `BackendIo` codes: 210 read, 211 erase, 212 write.

**Crypto:** `CryptoTrait::new([u8; 32])`, `public_key()`. `PUBLIC_KEY_SIZE` is 32 / 96 / 48.

**Profile:** the probe's constants are `MAX_NODES` 1000 / 258 / 211 and `500, 600, 40, 256`. The board's `Chain` alias takes them over (DEC-254: "until the node instantiates the blockchain").

**embassy:**
- `embassy-rp` 0.8: `flash.rs` `in_ram`, `multicore::spawn_core1`, `clocks::RoscRng`.
- `embassy-time` 0.5: `Instant::{now, as_millis, from_millis}`, `Timer::at`.
- `embassy-futures`: `yield_now`, `select`.

**Reference:** the Project Lead's Medium part X/2, "Fencing the Backyard Demons", for the task-future slot, the load-bearing `.await`, and the simulator's `pool_size`.

### Memory and binary size (system-constraints §0)
- **The `Chain` lives once,** in the blockchain task's `TaskStorage`. There is no `static` slot, and no `Chain` is ever passed by value; never use `StaticCell::init(value)`.
- **Arguments are not free.** By-value arguments (`Crypto`, `NodeStorage` with its 4 KB page buffer) are kept once per async layer (the board task and `run`), and the task's poll frame holds memcpy temporaries of them (the validator measured this on thumbv6m). Measure it (AC7), and prefer constructing them inside the task (AC2).
- **Who pays for `Crypto::new`:** it runs on Core 0's main stack before the task starts (6.3 / 17.4 / 12.2 KB, QEMU). That is below the blockchain peak on the same stack, so it does not raise the gate.
- **BLS margins:** 21 B (min-pk) and 101 B (min-sig) under the old model. They change with the swap (AC3). Measure before judging, and stop and report if a profile no longer fits.

### Pitfalls
- **Never call `process_genesis` before `initialize_from_storage`.** That is the overwrite hazard.
- **Call `load_private_key` before the storage moves into the task** (6.9 boot note).
- **Keep no key copy beyond `Crypto::new`.** Not in a `static`, not in a variable that outlives the call.
- **The load-bearing `.await` must stay.** Without it the slot silently moves to the stack: a ~100 KB transient and a guaranteed overflow, with no compiler warning.
- **USB interrupt binding.** `Driver::new` must run on Core 1, inside Core 1's executor setup, so the USB IRQ is enabled on Core 1's NVIC. Verify on hardware (AC8).
- **Shell loops.** zsh does not split words in flag variables; run scheme loops under `bash -c`.
- **Mutation runs.** Back up and byte-compare the mutated sources, and restore with a fresh mtime.

### Divergences found (report, do not resolve silently)
1. **Flash erase and program work only from Core 0** (`embassy-rp` 0.8), but §1.4, DEC-137 and DEC-288 placed the blockchain, and with it the storage, on Core 1 → D1.
2. **FR68 requires the genesis key pairing, and the code lacks it** → D5.
3. **The seed description contradicts DEC-230.** Architecture §2.3's diagram says "initial node_id + restart timestamp", and §3.6 #2's examples suggest a node-id or restart-count hash.
4. **AR11 is out of date.** It names one sub-seed (mempool); the code also derives `support-dedupe`. `prng.rs`'s doc still lists `"replay"` (DEC-201).
5. **Core 1 stack figures are stale.** AR12 says "6 KB" (superseded by DEC-137). §13 task 8 says 32 / **49** / 70 KiB, against 57 in §8 and DEC-137. §3.3 still names `process_genesis` (25 692 B) as the Schnorr peak, while 6.13 measured the FR3 pass at 22 060 B. The D1 swap re-specifies all of them.
6. **AR17 and §13 task 10 list too many crates.** They wire "all 4 crates" into the node; mempool is not needed until Epic 7.
7. **The `init` doc's sizes are stale.** It says "~45.6 KB" / "~66.6 KB"; `SLOT` measures 108 528 / 87 200 / 73 968 B.
8. **The storage implementation doc** still calls the Git dependency the primary integration model.
9. **The epics AC is out of date.** It says "the runtime reads `own_node_id` … obtains the key" and "blockchain on Core 1"; under D2 and D1 the board does the first, and the blockchain runs on Core 0. Update `epics.md` 12.1 in Task 0.

### Testing
- **Runtime host tests.** Use `embassy-time`'s `mock-driver` (`MockDriver::advance`; it cannot be combined with `std`) and `embassy-futures` `block_on` / `select`, with `MemoryBackend` from storage via a `backend-memory` dev-dependency.
  - **Storage:** `run` never returns and consumes its storage. Use a test-only `StorageTrait` wrapper over a shared `RefCell<MemoryBackend>`.
  - **Restart:** "reboot" means dropping the selected `run` future and calling `run` again on the same backend.
  - **Observation:** through the storage contents and a test `log` capture.
  - **Profile:** copy the DEC-255 `[profile.dev.package.*] opt-level = 3` block from `moonblokz-blockchain/Cargo.toml`, or BLS genesis tests crawl.
  - Empty storage → `StartedCollecting`.
  - A non-zero node refuses `Genesis`.
  - Node #0 accepts `Genesis` → Ready.
  - A fresh `init` on node #0's stored chain → `ResumedReady`, and a later `Genesis` is refused.
  - A key mismatch shows up as a logged refusal.
  - The `NextCall` → timer mapping: without a radio every boot returns `Idle`. Test the mapping helper on its own, or pre-load the backend with an orphan block so a restart has a Stored head and returns `At(t)`.
- **Blockchain:** the D5 test and its negative check.
- **Board:** there is no host target. Its gates are the release builds per scheme, the footprint run and AC8.

### Out of scope
- The FR66 radio mapping and broadcasting the genesis blocks: a later Epic 12 story, after 8.4.
- Key zeroization (NFR6).
- The non-zero nodes' FR68 check (8.x).
- The 6.9 repair-write `BackendIo` while a valid replica was read.
- A stored config block that no longer parses.
- O-023 boot sweeps; record AC8's first boot latency.
- Simulator integration (11.5).
- `flip-link`, an alternative to the MPU guard (not needed).

### Project Structure Notes
- New repository `moonblokz-node-runtime/`: `src/lib.rs`, README, `Cargo.toml`.
- `moonblokz-node-rp2040/src/main.rs` may split into `main.rs` + `provisioning.rs` if that keeps each file focused.
- `tools/footprint/` moves to `moonblokz-node-rp2040/tools/footprint/`.
- The root `AGENTS.md` is edited in place; the root is not a repository.

### KB scope (operating model)
- T1 ("boot → Ready | `process_genesis` on node #0") gets the trigger.
- §7.8's closing sentence → built (12.1).
- No other row mentions AR12, the bridge or `prng_seed`.

### References
- epics.md Epic 12 / Story 12.1.
- Architecture §1.4, §1.5, §2.3, §3.6 (#1–#5 and the boot-mode table), §8, §13.
- PRD FR46, FR54, FR59, FR68, FR69.
- Decision register: DEC-112, DEC-117, DEC-137, DEC-230, DEC-254, DEC-267, DEC-268, DEC-285..288, O-017, O-020, O-023.
- `deferred-work.md`: the 12.1 boot notes, triage D11, and the seed / salt note.
- Story 6.9 (Review Findings, Out of scope).
- 6.16 / 6.17 hardware timings.
- `embassy-rp` 0.8 `src/flash.rs` `in_ram`, `src/multicore.rs`, `src/clocks.rs` `RoscRng`.
- Medium "MoonBlokz part X/2 — Fencing the Backyard Demons".

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (claude-opus-5-5)

### Debug Log References

### Completion Notes List
- **Code (2026-11-23), all on branch `story-12-1-node-boot` in each repository:**
  - **blockchain:** `GenesisRejectReason::KeyMismatch`, checked right after `LocalNodeIdNotZero` (D5). Its test failed before the check existed (negative check done).
    - Gates per scheme: 579 / 579 / 579 tests; clippy 0; fmt clean.
    - Miri `init_`: 6 passed.
  - **node-runtime (new):**
    - `run` as specified (D2):
      - the slot local with the load-bearing `yield_now`;
      - `restore`, `tick` and `found_chain` out of line;
      - logging by hand-written names, no `Debug`;
      - `#![forbid(unsafe_code)]`.
    - 6 host tests on the memory backend and the `embassy-time` mock driver, plus a `generic-queue-8` timer queue for the executor-free test: fresh boot; genesis on node #0; refusal off node #0; `KeyMismatch`; restart → `ResumedReady` with the second genesis refused by the boot guard; the timer mapping.
    - Gates per scheme: tests, clippy 0, `thumbv6m` build, fmt.
    - Mutants:
      - M1 (guard always true): caught, 2 tests failed.
      - M2 (`Idle` resolves at once): caught as a hang, not a failure; noted in deferred-work. Source restored byte-identical.
  - **node-rp2040:**
    - First commit = the local work unchanged; `tools/footprint` moved in (DEC-287).
    - Core swap (D1): blockchain task on Core 0, USB console on Core 1; `install_core0_stack_guard()` first in `main`.
    - Boot work runs inside the blockchain task: storage, provisioning, identity, `Crypto::new`, `RoscRng` seed (D8).
    - Build-baked anchor and genesis config (D3, D4); a wrong anchor size fails with E0308.
    - `/I` validates the key (D6); `/G_` is forwarded after boot.
    - `stack-report` feature.
    - Release, `stack-report` and clippy are clean under all three schemes. `Cargo.lock` is not committed (D7).
  - **configuration:** `config-encoder --content / --public-key` produce the two baked files; verified end to end. Encoder 25 tests ×3 schemes, clippy 0.
  - **storage (scope added by the Project Lead, DEC-297):**
    - The rp2040 control-record read and write go through `page_buffer`, out of line, with no by-value 2 KB arrays. Bytes are unchanged; the 6.9 goldens still pass.
    - `impl StorageTrait for &mut T`, with a conformance test.
    - `run_tests.sh`: memory 28 ×3, rp2040 37 ×3, doc 8.
    - Clippy: memory 0; rp2040 10 = the `main` baseline.
- **Code review (2026-11-24):** 2 decisions, 12 patches, 4 deferred, 13 dismissed, all resolved (see Review Findings). Final node-ELF figures: peaks 39 880 / 50 504 / 66 152 B; margins 779 / 827 / 203 B; poll frame 4.0–4.1 KB. KB PR #92 carries the numbers, the old-model prose and the PRD FR54 / FR68 wording.
- **Footprint stop signal and its resolution (AC7, DEC-297):**
  - **First node-ELF measurement:** margins −34.7 / −13.5 / −19.1 KB. Neither the rp2040 control-plane repair path (27.5 KB, never seen by the probe's opaque storage) nor about 12.7 KB of argument copies had been counted before.
  - **After the storage diet, `&mut` storage and frame hygiene:** peaks 39 872 / 50 400 / 66 096 B; pool overhead about 4.5 KB; task poll frame 4.0 KB (it was 20.8 KB).
  - **Project Lead decision:** re-fit to `MAX_NODES` 800 / 240 / 95 (largest fits 816 / 248 / 99). Margins are 805 / 973 / 289 B, and the Core 0 stack gate is met.
  - **Follow-up:** Story 12.2 targets the restore.
  - **Saved:** `story-12-1-review.footprint.json`, before = the probe model at `main`, after = the node at the new profiles.
- **Validator and design changes during the story:**
  - The board builds the storage and crypto inside the blockchain task, not in `main` (validator C1).
  - Gate formula with the estimate rows (validator C2).
  - Node-ELF roots are every task poll, deepest counted, because the blockchain poll is usually inlined into `TaskStorage::poll`.
- **Task 7:** KB PR `story-12-1-built` (decision register DEC-297 and built statuses, architecture §7.3 / §7.4 / §8 / §12.2 / §13, system constraints §3.2–§3.4, operating model, storage docs, index); workspace `AGENTS.md`; `deferred-work.md` (D11 and the boot notes closed, new 12.1 items); `epics.md` Story 12.2; `operating-model-built-check.py` reports only two pre-existing 6.13 findings, none for 12.1.
- **AC8, hardware run (Project Lead, 2026-11-25): passed on all three schemes, on one RP2040 board.** Files are in `hw-run-12-1/` (workspace root, not in git): development keys, per-scheme `chain.cfg` with `max_node_count` 800 / 240 / 95, `genesis-config.bin`, `node-zero.pk`, `build.sh`, `results.md`.
  - **Schnorr, node 3:** `/I_3_` → `Node 3 initialized`, `booting the blockchain`, `boot: StartedCollecting`. During the full-region erase of `storage.init` the Core 0 report paused and the Core 1 heartbeat kept arriving.
  - **Node 0, every scheme:**
    - after a flash nuke and `/I_0_` → `boot: StartedCollecting`;
    - `/G_1000000_` → `genesis: block #0 …, block #1 …`;
    - power-cycle → `boot: ResumedReady`, no `BackendIo`;
    - a second `/G_` → `genesis refused: not node #0 booted on empty storage`.
  - **Painted high-water marks:**

    | | Core 0 at genesis | Core 0 at restart | static estimate | Core 0 required | Core 1 |
    |---|---:|---:|---:|---:|---:|
    | Schnorr | 37 868 B | 25 888 B | 39 880 B | 49 850 B | at most 2 424 B of 8 192 |
    | bls-min-sig | 46 768 B | 37 552 B | 50 504 B | 63 130 B | at most 2 424 B of 8 192 |
    | bls-min-pk | 66 200 B | 48 168 B | 66 152 B | 82 690 B | at most 2 424 B of 8 192 |

  - **bls-min-pk exceeded its static estimate by 48 B.** The static walk does not follow interrupt and executor frames, which DEC-137's 1.25 allowance covers. About 16.7 KB of real headroom remains.
  - **Timing:**
    - BLS genesis: about 60 s (min-sig) and 85 s (min-pk).
    - BLS restart to `ResumedReady`: 66 s and 72 s (O-023, recorded in the register).
    - The Core 1 heartbeat stayed on its 5 s cadence throughout.
  - **Display limit:** the console's 255-byte line limit truncates the block #1 hash in the genesis log line.
  - **Recorded in KB PR #92:** system constraints §3.2, architecture §8, O-023.
- **Task 0 (2026-11-23).** moonblokz-info PR #91 (branch `story-12-1-node-boot`), draft. Code waits for its merge.
  - **Decision register:** DEC-289..294 and DEC-296 in §6, DEC-295 in §7. DEC-137 and DEC-254 are marked "amended by DEC-289". O-017 is deferred during development; O-047 is new.
  - **Architecture:**
    - §1.4: the core assignment and the runtime shape.
    - §2.3 diagram, §3.6 #2 and §14 #21: the seed text no longer contradicts DEC-230.
    - §3.6: the genesis row and #1.
    - §8: the DEC-137 amendment.
    - §13 task 8.
  - **System constraints:** a §3.2 note (the table is re-measured in Task 5) and §3.3.
  - **Operating model:** T1 gets the trigger and `KeyMismatch`, owner 12.1.
  - **PRD unchanged (deviation from AC9).** FR68 already requires the genesis key-pairing check (DEC-293 makes the code catch up), and the `/G_` trigger is a runtime detail recorded in architecture §3.6, not a module requirement under FR54.
  - **Moved to Task 7:** the storage implementation doc's integration flow.

### File List
- moonblokz-blockchain: `src/api/genesis.rs`, `src/api/outcomes.rs`, `src/api/tests/genesis.rs`
- moonblokz-node-runtime (new): `Cargo.toml`, `README.md`, `.gitignore`, `src/lib.rs`, `src/tests.rs`
- moonblokz-node-rp2040: `src/main.rs`, `Cargo.toml`, `README.md`, `tools/footprint/footprint.py`, `tools/footprint/probe/src/main.rs` (+ the initial commit of the pre-story files and `tools/footprint/**`)
- moonblokz-storage: `src/backend_rp2040.rs`, `src/lib.rs`, `src/conformance.rs`, `README.md`
- moonblokz-configuration: `tools/config-encoder/src/main.rs`
- moonblokz-info (PR `story-12-1-built`): `moonblokz-decision-register.md`, `moonblokz-blockchain-architecture.md`, `moonblokz-system-constraints.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-storage-implementation.md`, `moonblokz-storage-architecture.md`, `moonblokz-index.md`
- workspace: `AGENTS.md`, `story-12-1-review.footprint.json`, `_bmad-output/planning-artifacts/epics.md`, `_bmad-output/implementation-artifacts/{sprint-status.yaml, deferred-work.md}`
- moonblokz-info: `moonblokz-decision-register.md`, `moonblokz-blockchain-architecture.md`, `moonblokz-system-constraints.md`, `moonblokz-blockchain-operating-model.md` (PR #91)

## Change Log
- 2026-11-23: Created (create-story) with D1–D8 proposed.
- 2026-11-23: All decisions ratified. D1 changed to the core swap (blockchain on Core 0, USB on Core 1). D2 changed to the task-future slot. D7 changed to no lock or pins during development.
- 2026-11-23: Fresh-context validation applied:
  - C1: argument copies are measured, and the board builds its values inside the task.
  - C2: the full AC3 gate with the estimate rows.
  - C3: no ticks without a radio.
  - C4: `install_core0_stack_guard`.
  - C5: `run`'s full signature.
  - E1–E7: baked-file recipe, test seams, logging without `Debug`, board deps, the pool symbol, D6 / D7 rejected alternatives, AC9 additions, and the Core 1 heartbeat.
  - AC2: a boot-time `Crypto::new` failure now waits for `/I` instead of halting.
- 2026-11-23: Dev-story: code complete across 5 repositories plus the new runtime. Footprint stop signal resolved by the Project Lead (DEC-297): storage stack diet, re-fit to 800 / 240 / 95, Story 12.2 added. Status review; AC8 hardware run pending.
- 2026-11-24: Code review: DN1 (explanatory boot log, `/E_` erase guard) and DN2 (PRD FR54 / FR68) resolved, 12 patches applied, 4 deferred. Footprint re-measured: margins 779 / 827 / 203 B. Status stays review until the AC8 hardware run.
- 2026-11-25: AC8 hardware run passed on all three schemes (painted stack marks, Core 1 2 424 B, BLS boot latency). Status done.
