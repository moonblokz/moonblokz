# Repository Guidelines

## Project Structure & Module Organization
One repository, no Cargo workspace at its root (DEC-667): each crate is built and tested from its own folder.
- `crates/`: `moonblokz-chain-types`, `moonblokz-crypto-lib`, `moonblokz-vm` (with the `vm-asm` / `vm-dis` tools), `moonblokz-configuration` (chain configuration, with the `config-encoder` tool), `moonblokz-vote`, `moonblokz-mempool`, `moonblokz-storage`, `moonblokz-blockchain`, `moonblokz-radio-lib`, and `moonblokz-node-runtime` (the hardware-independent node, shared by the firmware and the simulator, DEC-288).
- `firmware/moonblokz-node-rp2040/`: RP2040 firmware (board binary: executor, cores, peripherals, per-scheme profile), with the bench, footprint and parity tools.
- `tools/moonblokz-radio-simulator/`: desktop simulator and analyzer.
- `moonblokz-info/`: the knowledge base. `moonblokz-model/`: formal models of the consensus in Quint (DEC-466), checked against the KB security model; not Rust.
- `_bmad-output/`: planning material (epics, stories, status); `_bmad-output/reviews/`: review pages and their scripts. BMAD itself is installed locally and not committed.
- `check.sh`: every check, one group at a time; GitHub runs the same groups (`.github/workflows/check.yml`).

Outside this repository: the test infrastructure (Probe, Telemetry HUB, Update Server, CLI, Log Collector; DEC-673) and `rp-usb-console`, which the firmware takes by git (DEC-668). The twelve former crate repositories, `petersallai/moonblokz-info` and `petersallai/moonblokz-model` are history: commit hashes in finished stories mean them.

Rules of the repository:
- No `Cargo.toml` and no `.cargo/config.toml` in the root or in `crates/`: cargo would apply them to every crate. A test looks for them (DEC-664, DEC-667).
- Never run `git clean -x` in the root: it deletes the BMAD installation, the lockfiles and local settings.
- A status change that belongs to a story is part of its pull request; an entry after the merge goes directly to `main`.
- Code, knowledge base, models and planning material of one change go into one pull request.

## MoonBlokz Knowledge Base
The MoonBlokz knowledge base is available at [`moonblokz-info/moonblokz-index.md`](./moonblokz-info/moonblokz-index.md).

Use this knowledge base for all relevant MoonBlokz-related tasks handled in this repository. It must be consulted before making project-specific decisions. If the knowledge base and the current source materials diverge, the discrepancy must be called out explicitly and must not be ignored silently. Every change made within MoonBlokz must also be examined to determine whether it affects the knowledge base. If it does, the corresponding knowledge-base updates must be carried out in accordance with the rules defined in [`moonblokz-info/AGENTS.md`](./moonblokz-info/AGENTS.md).

## MoonBlokz Series Constraints (Must Preserve)
Derived from the MoonBlokz Medium series (Part I to VII/6):
- Hyper-local DePIN blockchain for constrained devices on unreliable low-bandwidth radio (LoRa-class), without global internet/time assumptions.
- Best-effort, eventually consistent protocol model (no strict global ordering).
- Connection-matrix relaying (`0..63` quality), bounded memory, weakest-link eviction, and stale-link aging.
- Congestion-aware forwarding: randomized backoff/jitter, CAD checks, and rebroadcast suppression.
- Fragment only large blockchain payloads; use explicit missing-part recovery (`request_*_part` flow).
- Keep radio runtime deterministic and bounded: non-blocking paths, bounded queues, and defined overload behavior.
- Preserve TX scheduler invariants: pacing, multi-packet coordination, and duty-cycle compliance.
- Simulator is intentionally approximate (path-loss/shadowing/SINR/collision); document model assumptions when changed.
- Keep telemetry/control out-of-band from LoRa mesh (Probe/Hub/Collector/Analyzer, TM-tagged logs).
- Probe and Node OTA flows are intentionally different and safety-critical; include rollback strategy for any change.

## Build, Test, and Development Commands
Start cargo in the folder of the crate: the firmware's target, the radio library's test aliases, the simulator's settings and Miri's settings depend on it.
- `./check.sh` lists the groups; `./check.sh crates schnorr`, `./check.sh blockchain schnorr`, `./check.sh device schnorr` and so on run what GitHub runs.
- `cd tools/moonblokz-radio-simulator && cargo run`: launch simulator UI. With `-- --port 0 --headless` it runs without a window and is controlled through a local port; see its README.
- `cd crates/moonblokz-crypto-lib && ./run_tests.sh`: multi-feature coverage/nextest flow.
- `cd moonblokz-model && quint test blocktree.qnt --main <instance>` and `quint run … --invariant safety`: model scenario tests and random simulation; `quint verify` (Apalache, Java 21+) checks every state up to `--max-steps`.
- Signature-scheme matrix (DEC-255): every crate that carries a scheme passes its suite under `schnorr`, `bls-min-sig` and `bls-min-pk`. `moonblokz-crypto-lib` (`./run_tests.sh`) and `moonblokz-storage` (`./run_tests.sh`, both backends) loop the schemes themselves; in `moonblokz-chain-types`, `moonblokz-configuration`, `moonblokz-vote`, `moonblokz-mempool`, `moonblokz-blockchain` and `moonblokz-node-runtime` run, per scheme `S`, `cargo test --no-default-features --features S,block-size-2015` (`moonblokz-blockchain`: `cargo test --lib`; since Rust 1.101 its unoptimised tests need `RUST_MIN_STACK=4194304`, which `check.sh` sets; `moonblokz-configuration` also `cargo test -p moonblokz-config-encoder --no-default-features --features S`), plus `cargo clippy --all-targets` with the same features and `-- -D warnings`.
- `python3 firmware/moonblokz-node-rp2040/tools/footprint/footprint.py --scheme S`: the node footprint per scheme, measured on the node's own build — the blockchain task's pool, flash, static RAM, the 264 KB inequality with the stack gates of Core 0 and Core 1 (≥ 1.25 × the node-ELF peak, DEC-289), and the largest `MAX_NODES` that fits (`budget`); it fails closed if it cannot find the blockchain task, and fails when the node ELF links the VM's mnemonic table (DEC-327). Board builds and clippy need `MOONBLOKZ_NODE_ZERO_PUBLIC_KEY` and `MOONBLOKZ_GENESIS_CHAIN_CONFIG` set to absolute file paths (the tool writes its own dummies); `config-encoder --content / --public-key` produces the real ones. `moonblokz-node-runtime` also builds per scheme for `thumbv6m-none-eabi` (`cargo build --release --target thumbv6m-none-eabi --no-default-features --features S,block-size-2015,moonblokz-radio-lib/radio-device-rp-lora-sx1262,moonblokz-radio-lib/memory-config-medium`) and passes `cargo fmt --check`.
- `python3 firmware/moonblokz-node-rp2040/tools/bench/bench.py schnorr --emulated`: the same answers on this computer and on an emulated 32-bit processor (DEC-662), under a minute once built; needs `qemu-system-arm` (Homebrew `qemu`). A gate of every story that changes a crate the blockchain links. Before a release and where a story asks for it, also `bench.py bls-min-sig --emulated --variant creation` and the same with `bls-min-pk` (about 12 minutes, side by side), and the runs on the board (without `--emulated`). `--logging` instead of `--emulated` compares with a build that writes the log records. The tests of the tool: `python3 firmware/moonblokz-node-rp2040/tools/bench/test_bench.py`.
- `cd crates/moonblokz-blockchain && cargo +nightly miri test init_`, same command in `moonblokz-mempool` and `moonblokz-vote`: Miri check for the raw-pointer writes inside each crate's in-place constructor (`init`, safe API over `&mut MaybeUninit<Self>`). The `init_` filter is load-bearing: it selects exactly the construction tests, which are deliberately crypto-free (`moonblokz-blockchain`'s use a `NoCrypto` seam stand-in), so the whole gate runs in seconds instead of the ~77 minutes a real signature backend costs under the interpreter. Widening the filter drags real crypto back in. Since Story 7.5 the blockchain constructor derives its sub-seeds with SHA-256 (DEC-377); Miri cannot execute `sha2`'s hardware SHA intrinsics, so `crates/moonblokz-blockchain/.cargo/config.toml` selects its portable backend under `cfg(miri)` only — run the gate from inside the crate (cargo finds that config from the working directory), and do not set `RUSTFLAGS` in the environment, which would override it.

## Coding Style & Naming Conventions
- Use `rustfmt` defaults (4 spaces); run `cargo fmt` before PRs.
- Naming: `snake_case` for files/functions/variables, `PascalCase` for types, `SCREAMING_SNAKE_CASE` for constants.
- Keep modules focused and avoid unbounded queues/allocations in hot paths (important for embedded/simulation code).
- Embedded minimalism is a hard constraint: add only code the current task requires, and minimize both RAM data-structure size and compiled binary size. Follow the project-wide discipline in [`moonblokz-info/moonblokz-system-constraints.md`](./moonblokz-info/moonblokz-system-constraints.md) §0 (authoritative) — no speculative fields/APIs, no convenience derives/getters, and no needless host/simulator divergence.
- Favor explicit state machines and typed message accessors for wire-format safety.

## Testing Guidelines
- Primary framework is Rust’s built-in test harness (`cargo test`, `#[test]`).
- Add unit tests near changed modules; use deterministic inputs (avoid timing-fragile tests).
- For protocol/simulation changes, validate with representative scene or telemetry scenarios in addition to unit tests.
- For radio/relay changes, verify collision/backoff behavior and fragmentation/reassembly edge cases.
- Any crate containing `unsafe` code must pass Miri (`cargo +nightly miri test`) before merging — a green `cargo test` does not rule out UB in raw-pointer/`MaybeUninit` code. Currently applies to `moonblokz-blockchain`, `moonblokz-mempool` and `moonblokz-vote`; `moonblokz-chain-types`, `moonblokz-configuration`, `moonblokz-storage`, `moonblokz-vm`, `moonblokz-crypto-lib`, `moonblokz-node-runtime` and `moonblokz-radio-lib` forbid `unsafe` (`#![forbid(unsafe_code)]`, DEC-326), so they have no Miri gate; a later need for `unsafe` in one of them is a deliberate relaxation that brings the Miri gate with it. `moonblokz-node-rp2040` and `rp-usb-console` are exempt: both are `no_std`/hardware-bound (real MMIO, linker-script-resolved externs) with no host build target and no test harness configured (`autotests = false` / `test = false`), so there is nothing for Miri to run. `tools/moonblokz-radio-simulator` is exempt too: its two `unsafe` places (`src/runner.rs`: the call of the executor's `poll` and the symbol `__pender`) touch no memory of their own, and the program needs threads, sockets and a window system.

## Commit & Pull Request Guidelines
- History shows concise imperative commits; Conventional Commit prefixes are also used (for example `feat(ui): ...`, `fix(simulation): ...`).
- Keep commits scoped to one behavior change.
- PRs should include: touched crates, behavioral impact, config/API changes, verification commands run, and screenshots/GIFs for UI work.
- If changing protocol, simulator model, or OTA flow, include explicit compatibility/risk notes.

## Security & Configuration Tips
- Never commit secrets, API keys, or private endpoints; keep only example configs (for example `config.toml.example`, `.env.example`).
- Treat OTA/update and reboot paths as safety-critical; document rollback and failure handling in PRs.
