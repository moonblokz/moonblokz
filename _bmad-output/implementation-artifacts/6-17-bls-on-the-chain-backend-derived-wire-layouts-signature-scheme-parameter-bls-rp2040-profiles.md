# Story 6.17: BLS on the Chain — Backend-Derived Wire Layouts, Signature-Scheme Chain Parameter, BLS RP2040 Profiles, Three-Backend Test Matrix (AR13, NFR1; FR8, FR56)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **Split from Story 6.16 by the Project Lead (2026-11-16).** Story 6.16 builds the crypto library's three backends (`schnorr`, `bls-min-sig`, `bls-min-pk`), the PoP API and the end-to-end feature forwarding, but chain-types still refuses the BLS variants with a clear `compile_error!` and keeps its Schnorr size asserts. This story makes the chain accept them. **It runs after Story 6.16 (merged 2026-11-17) and before Story 6.6** (Project Lead, 2026-11-17): 6.6 then builds the approval evidence block on the derived layouts, its BLS accumulation included. The D7 hardware timing run of the 6.16 `crypto_timing` firmwares comes first; its BLS numbers feed D12.
>
> **All decisions are ratified** (Project Lead, 2026-11-16, during create-story 6.16): they keep their 6.16 numbers **D9–D13** (proposed DEC-251..255). Two fresh-context validations of the 6.16 file covered this content; its findings are applied below.
>
> **Baselines:** the 6.16 merge commits — crypto-lib `1218a09`, chain-types `49bb7d3`, configuration `8c07b64`, storage `d958eb8`, vote `e76ac63`, mempool `66f7ef2`, blockchain `f6bb489`, moonblokz-info `83b4f07`. Line numbers below are for the pre-6.16 baselines (`moonblokz-blockchain` `79ba625`, `moonblokz-chain-types` `50d52d0`, `moonblokz-configuration` `774d928`, crypto-lib `367c5e1`); re-locate them (6.16 moved few of the cited lines; chain-types `lib.rs` and the blockchain Tier 1 registration arm moved most).
>
> **Refreshed after Story 6.16 (2026-11-17).** What 6.16 delivered or changed for this story:
> - **Already done there:** the scheme feature names and their forwarding in every crate (`schnorr` / `bls-min-sig` / `bls-min-pk`); vote's dev-dependency carries no scheme (D13's first bullet); the PoP API and its consumers; `sha2` 0.11; the vendored BLS vectors; `stack_depth.py` follows `blx`, `b` / `b.w` tail calls and memoizes only complete depths (AC3's tool item); the footprint probe template pins `schnorr`, so `--base` against a 6.16-or-later ref needs no patching.
> - **Left here on purpose:** chain-types' `compile_error!` refusing `bls-min-sig` / `bls-min-pk` (`lib.rs`, "BLS on the chain is Story 6.17") is removed by this story together with the Schnorr size asserts; the encoder still pins `schnorr` (AC2); the scheme-generic footprint probe was moved here by the 6.16 code review (AC3).
> - **New baselines:** Schnorr Core 1 is **32 KiB** (DEC-137 amended: measured peak `process_genesis` 25 692 B with k256, ×1.25 = 32 115 B); roots `receive_block` 18 612, `initialize_from_storage` 22 364, `receive_support` 10 724 B; blockchain tests 430; footprint `story-6-16-review.footprint.json`. The KB's Schnorr RAM margin is about 11 KB with the 32 KiB Core 1.
> - **Measured BLS costs on the built trait** (QEMU, `6-16-crypto-eval/final/`; instructions / painted stack): min-sig sign 79 M / 14.5 KB, verify 772 M / 22.5 KB, 40-signer aggregate verify 3.56 G / 26.0 KB; min-pk sign 299 M / **41.3 KB**, verify 895 M / 33.6 KB, aggregate verify 1.93 G / 35.6 KB. These replace the evaluation's estimates in AC1 and D12; the hardware run adds RP2040 times.

## Story

As a protocol designer and blockchain-module developer,
I want the whole chain stack to build, run and pass its tests under the `schnorr`, `bls-min-sig` and `bls-min-pk` signature schemes, with every wire layout derived from the scheme's sizes, the chain naming its scheme, and measured BLS profiles for the RP2040,
so that a deployment can choose BLS where its aggregation pays off without a second chain implementation (AR13, NFR1; FR8, FR56).

## Acceptance Criteria

**AC0 — First: BLS aggregation without the repeated subgroup check (Project Lead, 2026-11-17; O-040).** The D7 hardware run measured the 40-signer BLS aggregation at 31.4 s (`bls-min-sig`) and 39.6 s (`bls-min-pk`) on the RP2040, most of it re-validating every contribution that `MultiSignature::new` already validated (decompression with the subgroup check).
- `aggregate_signatures` decompresses the contributions **without** the subgroup check (`from_compressed_unchecked`), relying on the type invariant that a `MultiSignature` is a validated point (every constructor validates; the field is private); the identity-sum refusal stays. The trait doc names the invariant.
- Tests: the existing aggregation, Ethereum and identity-sum tests stay green under both BLS variants; a test pins that a `MultiSignature` cannot be built from an off-subgroup point (the invariant the shortcut relies on).
- Re-measure: QEMU counts and the `crypto_timing` hardware run for the two BLS firmwares (the Project Lead flashes them); the KB's crypto implementation table and O-040 are updated.
- Schnorr is unaffected (its aggregation parses no points).

**AC1 — BLS on the chain (D9–D13).** The whole chain stack builds, runs and passes its tests under `schnorr`, `bls-min-sig` and `bls-min-pk`.
- **Sizes per backend** (2016 B tier; Schnorr / min-sig / min-pk), all derived from the crypto constants (D9):

  | Item | Formula | Schnorr | min-sig | min-pk |
  |---|---|---|---|---|
  | `HEADER_SIZE` | 58 + `SIGNATURE_SIZE` | 122 | 106 | 154 |
  | `MAX_PAYLOAD_SIZE` | 2016 − header | 1 894 | 1 910 | 1 862 |
  | `NODE_INFO_SIZE` | 16 + `PUBLIC_KEY_SIZE` | 48 | 112 | 64 |
  | balance entries per block | (payload − 8) / entry | 39 | 16 | 28 |
  | node transfer | 37 + SIG | 101 | 85 | 133 |
  | registration (PoP is SIG-sized) | 29 + PK + 2·SIG | 189 | 221 | 269 |
  | UTXO input / balance input | 15 + SIG / 25 + SIG | 79 / 89 | 63 / 73 | 111 / 121 |
  | UTXO output (address = key, D11) | 9 + PK | 41 | 105 | 57 |
  | support body / radio `Support` | 44 + MS / 49 + MS | 108 / 113 | 92 / 97 | 140 / 145 |
  | DEC-195 evidence fixed part (`r = 40`) | 8 + 4 + 1 + 10 + agg + 2 | 1 339 | 75 | 123 |

- **chain-types** (D9):
  - the signature-sized and key-sized fields use the crypto constants: `block.rs:75`, `:118`, `:248`, `:863`, `:871`; `transaction.rs:43`, `:543`, `:574`, `:616-618`, `:649`, `:769`, `:799`; `balance.rs:137`;
  - the derived layouts are computed from them, not written as literals: `block.rs:57` (`HEADER_SIZE`), `:80`; `transaction.rs:22-27`, `:48`, `:51`, `:232`, `:254-261`, `:490-492`, `:501-506`, `:627`, `:790`, `:813-814`; `balance.rs:11`, `:122`, `:142` (`SIGNATURE_OFFSET` and the previous hash do not move: the signature is the header's last field). `chain_config.rs` already uses `SIGNATURE_SIZE`;
  - the Schnorr-only asserts (`lib.rs:46-51`) become per-backend layout asserts (e.g. `SIGNATURE_OFFSET + SIGNATURE_SIZE == HEADER_SIZE`);
  - 32 B values that are hashes stay 32 B.
- **blockchain:** `api.rs:1402`, `:1433` (header literals), `:4965` (`SIG_LEN`), `:5020`, `:5025`, `:5031` (the transaction preimage's trailing signature), `:5072`, `:5135` and `available_utxo.rs:34` (the UTXO address is a key) use the constants; `MAX_BALANCE_ENTRIES` (`api.rs:732`) follows the layout. Everything else already uses `PUBLIC_KEY_SIZE` / `MULTI_SIGNATURE_SIZE`. Hash-sized `[u8; 32]` (about 70 sites, `blocks.rs`, `chain_heads.rs`, `branch_value.rs`) stays.
- **configuration:** the ID 3 floor `block_size_limit > HEADER_SIZE` (`lib.rs:1709`, specification "universal") is the build's `HEADER_SIZE`; the chain's backend is a chain parameter checked at acceptance (D10).
  - **ID 33 `signature_scheme` (D10):** registry entry `spec_of(33, 1, false, 0)` (literal, `u8`, default 0); added to `PER_BUILD_LIMITED_IDS` and `CALLER_LIMITED_IDS` (`lib.rs:612-617`; the `u8` bitmask has room) so that an **absent** entry is checked through its default too (a BLS build refuses a chain without ID 33, which means Schnorr);
  - the arm is **equality** (`declared == limits.signature_scheme as u64`), unlike the `≤` arms (`lib.rs:1750-1774`);
  - the code comes from the crypto crate: `moonblokz_crypto::SIGNATURE_SCHEME: u8` (0 `schnorr`, 1 `bls-min-sig`, 2 `bls-min-pk`), gated per feature, used by the blockchain's `BUILD_LIMITS` (`api.rs:1045`) and the encoder's `REFERENCE_BUILD_LIMITS`;
  - every `BuildLimits` literal gains the field (configuration `lib.rs` and `tests.rs`, `tools/config-encoder/src/lib.rs:58`, blockchain `api.rs`); the registry round-trip test covers ID 33;
  - specification: a new §6 check (19) and §4.5 rule 4 kind 2 for ID 33.
- **radio-lib:** no code change; `support_with` sizes the signature at runtime and every variant fits one packet (`RADIO_PACKET_SIZE = 215`). Docs `src/messages/radio_message.rs:1135`, `:1155-1157`; the round-trip test (`:2350`) adds 96 B.
- **Not changed by design:** the UTXO address stays the raw key (D11); a registration takes two radio packets under BLS, node-transfer fee floors and balance-replay capacity follow the sizes (D13).
- **Tests (D13):** about 60 fixture sites become size-generic (chain-types 30 tests with 64-literals, blockchain about 20 helpers, mempool 3, vote 4, the storage examples); the tests whose expectations pin Schnorr numbers are rewritten size-generically. Find them by grep, not from a list (`; ?64\]|\.\.64\]|; ?32\]|\b(101|122|189|1894|79|89|41)\b` in tests, minus the hash-sized sites; blockchain has about 40 sites with 64 and about 19 key-like sites with 32). Known ones: chain-types `block.rs:1059-1062`, `:1126`, `:1490-1491`, `transaction.rs:999-1009` (`[u8; 101]`), `:1069`, `:1124` (`125..189`), `:1198-1199`, `:1216`, `:1333-1337`, `:1343`, `:1348`, `block.rs:1644-1645`; blockchain `SMALL_BLOCK_SIZE_LIMIT = 220`, `api.rs:9913-9923`, and its 13 users; mempool `lib.rs:1346-1353`, `:1896-1897`). Every crate's suite runs under all three backends.
- **RAM / stack (D12):** at `MAX_NODES = 1000` BLS adds 63.2 KB (min-sig) or 17.6 KB (min-pk) of static RAM. Stack, refreshed from the 6.16 measurements: the Schnorr verify chain at the bottom of every root is about 10.1–10.2 KB (peak 25.7 KB, Core 1 32 KiB); a min-sig verify is 22.5 KB (aggregate 26.0 KB), so roughly +12–16 KB over Schnorr; min-pk verify is 33.6 KB and min-pk **signing 41.3 KB** (hash-to-G2), which matters on the paths that sign (`process_genesis`, block creation), so roughly +23–31 KB. Estimates until the probe measures each profile (AC3); the per-scheme Core 1 follows DEC-137's 1.25 margin. The KB's §3 gains the min-pk column and BLS profiles.


**AC2 — The config-encoder founds a chain of each scheme (D10).**
- **config-encoder** (`tools/config-encoder/Cargo.toml:18-25`, signing node #0's content at `src/lib.rs:224-225`) forwards `schnorr` (default), `bls-min-sig` and `bls-min-pk`, so it can found a chain of each scheme; its `REFERENCE_BUILD_LIMITS.signature_scheme` comes from the build. The configuration workspace's BLS legs select the encoder's scheme the same way, never unifying a pinned `schnorr` with a BLS leg.

**AC3 — Footprint and stack per scheme (D12).**
- **Footprint per scheme (`tools/footprint`, D12; moved here from 6.16 AC6 by its code review).** Today the probe hard-codes one profile (`probe/src/main.rs:62-71`: 1000 / 500 / 600 / 40 / 256), its template pins `schnorr` (`Cargo.toml.in:14-15`, since 6.16), and `footprint.py` builds node and probe with defaults only (`:66`, `:79-84`). Make it executable:
  - the probe declares the three scheme features; blockchain and storage are `default-features = false` with the scheme plus `block-size-2016`; `MAX_NODES` and the other caps are `#[cfg(feature = …)]` constants per profile;
  - the probe's key is `[0u8; PUBLIC_KEY_SIZE]` (today `[0u8; 32]`, `:83`, which does not compile under BLS) and its support body is `44 + MULTI_SIGNATURE_SIZE` with `RX` sized from it (today `[u8; 128]` and `108`, `:136`, `:139`; under BLS the parse would fail and the root be optimized out);
  - `footprint.py --scheme S` passes `--no-default-features --features S,…` to both builds; `--base` applies to `schnorr` only (the old code has no BLS);
  - ~~it uses the extended `stack_depth2.py`~~ done in 6.16: `tools/footprint/stack_depth.py` is the extended tool (`blx` through literals, `b` / `b.w` tail calls, complete-depth memo); painted marks from a QEMU build of the probe remain an option for a cross-check;
  - the 264 KB inequality, per scheme: probe `SLOT` + the node's static RAM without `CORE1_STACK` + the scheme's `CORE1_STACK` + the mempool (about 24.3 KB, not linked yet) + the remaining KB §3.2 rows ≤ 264 KB;
  - check the flash headroom against `MAX_BLOCKS = 600` (system constraints §4); the link proofs measured 43 280 / 101 276 / 103 348 B of text per scheme (6.16).
- **Stack gate per BLS scheme:** the Core-1 stack (`moonblokz-node/src/main.rs`, `Stack<{ 32 * 1024 }>` for `schnorr` since 6.16) is at least 1.25 × the deepest measured root (DEC-137's margin), and each BLS profile fits 264 KB; the sizes go into the node (`#[cfg]` per scheme) and DEC-137's KB row.

**AC4 — Tests (D13).** Every crate's suite is a gate under all three schemes, with the dev-profile optimization of D13; the per-crate command is `--no-default-features --features <scheme>,block-size-2016[,backend-memory]`.

## Decisions (ratified during create-story 6.16; numbers kept)

- **D9 — RATIFIED (Project Lead, 2026-11-16, option (a)): the chain's wire layouts are derived from the crypto constants; each backend gets its own exact sizes. (Proposed DEC-251.)**
  - **Options:** (a) every signature- and key-sized field and every offset after it is computed from `SIGNATURE_SIZE` / `MULTI_SIGNATURE_SIZE` / `PUBLIC_KEY_SIZE` (AC1's table): no padding, one layout code path, sizes per build. Recommended. (b) fixed maximal fields (96 B signature, 96 B key) on every backend: one wire format, but Schnorr blocks and transactions grow by 32–64 B per signature on LoRa. Rejected: it taxes the LoRa profile for the others.
  - **Consequence:** capacities differ per backend (`MAX_PAYLOAD_SIZE`, transfers per block 18 / 22 / 13, balance entries per block 39 / 16 / 28); the KB states them per backend.

- **D10 — RATIFIED (Project Lead, 2026-11-16, option (a)): a chain names its signature scheme in its chain configuration (`signature_scheme`, ID 33, literal `u8`, default 0 = `schnorr`), and a build refuses a chain of another scheme at acceptance through `BuildLimits::signature_scheme`. (Proposed DEC-252.)**
  - **The gap:** nothing in block #0 or the chain configuration names the backend, so a node built for another scheme fails only when it first parses a signature.
  - **Options:** (a) a literal chain parameter `signature_scheme` (next free configuration ID, 33; `u8`: 0 `schnorr`, 1 `bls-min-sig`, 2 `bls-min-pk`; default 0), compared at acceptance with a new `BuildLimits::signature_scheme`; a mismatch is the FR8 build refusal, like the other build limits. Recommended: a chain-wide, immutable choice belongs in the configuration, and the refusal is explicit. (b) the block `version` byte: mixes format versioning with the scheme. (c) nothing: a mismatched node fails at the first signature.
  - **Where the check is reachable (corrected at the second validation, 2026-11-16; option (a) unchanged; Project Lead to confirm the wording):** ID 33 is checked in `accept_content` with the other build limits (`check_build_limit`, configuration `lib.rs:1750-1774`). A block of another scheme cannot even frame under this build (the header and the configuration envelope's `SIGNATURE_SIZE` differ; `ChainConfigBlockPayloadView::from_payload` needs `content_end + SIGNATURE_SIZE == payload.len()`, chain-types `chain_config.rs:101`), so on the network it is refused earlier, as malformed or as a bad signature, by the unchanged Tier 1 (`tier1_chain_config_block` runs before `load_tentative` / `accept_content`, blockchain `api.rs:2214-2217`, `:1835`). The explicit scheme refusal is reachable at genesis (`process_genesis` → `load_tentative`, `api.rs:1364`) and in `config-encoder`'s acceptance pass; test it there. Tier 1 is not reordered.

- **D11 — RATIFIED (Project Lead, 2026-11-16, option (a)): the UTXO address stays the raw public key. (Proposed DEC-253.)** (a) keep it (min-sig outputs grow to 105 B; no protocol change): taken. (b) a 32 B hash address with the key carried in the spending input: a protocol change on every backend, also for Schnorr.
  - **Security of (b), as discussed (2026-11-16):** it hides an unspent output's key until the spend, which protects funds held by non-node keys against a future break of the curve (quantum or a new discrete-log attack); it gives nothing against classical attacks, nothing for keys that are public anyway (registered node keys, reused addresses), and it moves BLS key validation from output creation to the spend (a cost, not a security, gain). The Project Lead leaves the further handling for later, without committing to (b) as the path; record it as considered, not planned.

- **D12 — RATIFIED (Project Lead, 2026-11-16, option (b)): the chain stack supports BLS, and the RP2040 node gets BLS build profiles too, built and measured in this story. (Proposed DEC-254.)**
  - **The numbers** (AC1): at 1 000 nodes min-sig needs about 308 KB of RAM (about −44 KB against 264 KB, as the KB already says) and min-pk about 263 KB (+1.4 KB margin, before the larger stack); a BLS verify needs about +12–20 KB of Core-1 stack. On an RP2040, min-sig fits about 440–505 nodes and min-pk about 720–840. **Refreshed 2026-11-17:** those figures assumed the 24 KiB Core 1; the Schnorr baseline is now 32 KiB, and the measured min-pk stacks (sign 41.3 KB) push a min-pk Core 1 well beyond the earlier estimate, so the min-pk node counts above shrink. Re-fit both profiles from the probe's measurements.
  - **Options considered:** (a) BLS on host builds and stronger hardware only, the RP2040 firmware staying Schnorr; (b) also BLS RP2040 profiles: **taken**.
  - **Scope of (b) (the node has no `Blockchain` instance yet; the bridge is AR12 / Epic 8):**
    - `moonblokz-node` forwards the scheme (`schnorr` default, `bls-min-sig`, `bls-min-pk`) to blockchain and storage (`Cargo.toml:40-42`);
    - the Core-1 stack (`src/main.rs`, `Stack<{ 32 * 1024 }>` for `schnorr` since 6.16, DEC-137 amended) is sized per scheme: the measured peak of the deepest root plus DEC-137's 25 % margin;
    - a profile per BLS variant fixes `MAX_NODES` (and, if needed, `SNAKE_CHAIN_LENGTH_MAX` / `MAX_BLOCKS`) at the largest value whose static RAM, Core-1 stack and the rest of the KB §3.2 allocation fit 264 KB; expected about 450–500 nodes (min-sig) and 700–800 (min-pk). Where the profile's constants live (the footprint probe's `Blockchain<…>` instantiation today; the node's own instantiation when the bridge lands) is stated in the node and the probe;
    - the footprint probe builds and reports each profile (static RAM, flash, every root's measured stack), and `moonblokz-node` links for `thumbv6m-none-eabi` under each scheme;
    - on hardware, the D7 measurement build also runs the BLS variants on the reference board (crypto timings; the three `test_crypto/crypto_timing-*.uf2` built in 6.16, run before this story's dev-story); a running BLS chain node waits for the bridge.
  - **KB:** system constraints §3.2 / §3.4 (the measured BLS profiles replace the estimated BLS-large / medium / small rows, with a min-pk column), architecture §7.2 / §12, DEC-137 (the Core-1 stack per scheme).

- **D13 — RATIFIED (Project Lead, 2026-11-16, option (a)): every crate's suite runs under all three backends; fixtures become size-generic; debug test runs build the crypto crates optimized. (Proposed DEC-255.)**
  - **Cost:** about 60 fixture sites and about 15 rewritten expectations (AC1). A BLS pairing in an unoptimized debug build is very slow, so a three-backend debug matrix of the blockchain suite (429 tests, about 20 min debug on Schnorr today) could take hours.
  - **Options:** (a) optimized crypto in debug runs, all three legs as gates: **taken**. Every repo is its own Cargo root (configuration is a `[workspace]` root that includes the encoder), so each test-running root gets `[profile.dev.package.<p>] opt-level = 3` for `moonblokz-crypto` (the generic curve code, `ProjectivePoint * Scalar` and `HashToCurve<ExpandMsgXmd<Sha256>>`, is monomorphized there), `k256`, `primeorder`, `elliptic-curve`, `crypto-bigint`, `bls12_381`, `ff`, `group`, `pairing`, `sha2`, `subtle`; the roots are crypto-lib, chain-types, storage, configuration, vote, mempool and blockchain. k256's debug-assertion re-verify still runs on every sign (`signing.rs:133-134`). (b) BLS legs only in `--release` (loses `debug_assert!` and the debug-only `should_panic` test, as 6.5 noted). (c) BLS legs for chain-types, mempool and vote only.
  - **Dev-dependencies must not pin a backend:** vote's dev-dependency is already `default-features = false` with no scheme (done in 6.16); mempool, which has no crypto dependency but 64- and 32-sized fixtures, takes the size constants through a chain-types re-export. The per-crate matrix command is `--no-default-features --features <scheme>,block-size-2016[,backend-memory]`.
  - **Consequences accepted, no protocol change:** a registration needs two radio packets under BLS; the node-transfer fee floor (DEC-181) is the transfer size per backend (101 / 85 / 133); a full 1 000-node balance replay is 26 / 63 / 36 blocks.


## Tasks / Subtasks

- [x] **Task 1: KB ratification change** — `moonblokz-info`, own branch and PR (`kb/story-6-17-ratification`): DEC-251..255 (D9–D13, including D11's "hash addresses considered, not planned"); configuration specification ID 33 (§4.1 row, §4.5 rule 4 kind 2, §6 check 19);
  - every size becomes per backend: algorithm doc `:202`, `:205`, `:253`, `:319`, `:355`, `:358`, `:361`, `:403`, `:408`, `:425`, `:433`, `:489`; ADR-016 `:16`; DEC-141, DEC-181, DEC-187, DEC-195, DEC-202, DEC-215, DEC-222, DEC-229, DEC-234, O-002; PRD `:204`, `:205`; architecture `:140`, `:323`, `:364`, `:573-614`, `:699-715`, `:801-835`, `:975-1002`, `:1052-1065`; system constraints `:66`, `:76-91`, `:119-164` (a min-pk column and BLS profiles, D12), `:175-176`; radio algorythm `:298`; storage algorythm `:100-101`, architecture `:662-663`; configuration specification `:134`, `:147`, `:225`, `:375`, `:393` (ID 3 floor), `:742`, `:838`, and the new ID 33 (D10); crypto algorythm `:205-240` (both BLS variants); algorithm summary `:16`, `:18`; risk register `:125`, `:127`, `:136`; operating model `:200`; glossary `:37`..
- [x] **Task 1b: BLS aggregation without the repeated subgroup check (AC0), first, in `moonblokz-crypto-lib`; then the BLS hardware re-run.**
  - [x] the shortcut, the invariant test, QEMU re-measure (`6-17-ac0/`);
  - [x] the RP2040 re-run (`test_crypto/crypto_timing-<scheme>-ac0.uf2`, flashed by the Project Lead): `bls-min-sig` 31.4 → 5.85 s, `bls-min-pk` 39.6 → 20.0 s.
- [x] **Task 2: Baselines and branches** from the 6.16 merge commits (Baselines above); branch `story-6-17-bls-on-chain` in every touched repo; no worktree. Blockchain baseline 430 tests.
- [x] **Task 3: BLS on the chain (AC1, AC2, D9–D11, D13).** Layout derivation in chain-types; the blockchain sites; ID 33 and `BuildLimits::signature_scheme` (D10) in configuration; size-generic fixtures and the rewritten expectations; the dev-profile optimization for the crypto crates; every crate's suite under `schnorr`, `bls-min-sig`, `bls-min-pk`.
- [x] **Task 4: BLS RP2040 profiles (D12).** Node scheme features; the per-scheme Core-1 stack; the `MAX_NODES` profile per BLS variant fitted to 264 KB; the footprint probe per profile; `moonblokz-node` links under each scheme.
- [x] **Task 5: Footprint and stack per scheme (AC3), tests (AC4), KB built status.** The Change Log, `deferred-work.md`, `sprint-status.yaml`, draft PRs (stacked, in the 6.16 phase order: chain-types → configuration + encoder → storage / vote / mempool → blockchain → local node / probe work → KB).

### Review Findings

Code review 2026-11-17 (Blind Hunter, Edge Case Hunter, Acceptance Auditor; one pass over the whole multi-repo diff).

- [x] [Review][Decision] AC3 "make it executable": the 264 KB inequality and the Core 1 ≥ 1.25 × peak gate are computed by hand — `footprint.py --scheme` reports `SLOT`, the node statics, Core 1 and the peaks, but not the §3.2 sum or the gate; 6.6 has to re-fit the profiles. Options: (a) `footprint.py` computes both (the §3.2 estimate rows as named constants) and prints the largest fitting `MAX_NODES`; (b) keep it manual, the KB holds the rows. **Resolved (Project Lead): (a)** — `footprint.py --scheme` reports `budget` (total, margin, per-node static RAM from two probe builds at 200 / 300 nodes via `FOOTPRINT_MAX_NODES`, `max_nodes_fit`, `core1_required`, `core1_ok`); it reproduces 262 267 / 270 323 / 270 299 B and 356 / 291 nodes.
- [x] [Review][Decision] AC4 "every crate's suite is a gate under all three schemes": only crypto-lib (`run_tests.sh`) and storage (`run_backend_matrix.sh`) script the matrix; chain-types, configuration + encoder, vote, mempool and blockchain have no script or documented command. Options: (a) document the per-crate matrix command in the workspace `AGENTS.md` gates list; (b) add a `run_tests.sh` per crate; (c) leave it to the story records. **Resolved (Project Lead): (a)** — workspace `AGENTS.md` lists the per-scheme commands (the encoder through `-p moonblokz-config-encoder`) and the footprint command.
- [x] [Review][Patch] crypto-lib lacks D13's dev-profile `opt-level = 3` block (the Completion Notes say "every repo") [moonblokz-crypto-lib/Cargo.toml]
- [x] [Review][Patch] AC0: the public trait docs do not name the invariant the shortcut relies on (a `MultiSignature` is always a validated subgroup point, never the identity) [moonblokz-crypto-lib/src/lib.rs `MultiSignatureTrait::new`, `CryptoTrait::aggregate_signatures`]
- [x] [Review][Patch] The AC1 size table is pinned nowhere per scheme: the rewritten wire tests compare the code with its own constants; add a per-scheme pin of `HEADER_SIZE`, node transfer, registration, UTXO / balance input, UTXO output and `NODE_INFO_SIZE`, and const asserts tying the builder offsets to the sizes [moonblokz-chain-types/src/transaction.rs, block.rs]
- [x] [Review][Patch] D10: no blockchain test of the scheme refusal at genesis — content naming another scheme is refused, content without ID 33 is accepted only on `schnorr` (also restores a production-shaped Schnorr content, which the fixtures no longer use) [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] The open-ended fixture searches (`(100..)`, `(0..)`) hang instead of failing when no candidate exists; bound them and keep the `expect` [moonblokz-blockchain/src/api.rs:16816, :16852, :17092, `u_block`]
- [x] [Review][Patch] `key_of`'s "below `0x74`" rule is not enforced [moonblokz-blockchain/src/api.rs `key_of`]
- [x] [Review][Patch] Stale Schnorr-sized docs: "64 bytes" / "64-byte" / "(48 bytes)" [moonblokz-chain-types/src/block.rs:247, :515, :787; transaction.rs:572; balance.rs:108; moonblokz-blockchain/src/api.rs:4954, :5011, :19268-19269; the `BUILD_LIMITS` doc list lacks `signature_scheme`]
- [x] [Review][Patch] The wide-buffer test's comment is imprecise per scheme (138 is a cap; the 35th entry passes 65 535 on schnorr / min-sig, the 36th on min-pk) [moonblokz-mempool/src/lib.rs:1225-1228]
- [x] [Review][Patch] Double blank line before the dev-profile block [moonblokz-storage/Cargo.toml:34, moonblokz-vote/Cargo.toml:42, moonblokz-mempool/Cargo.toml:25]

## Dev Notes

- **Read Story 6.16's file first** (`6-16-crypto-backends-for-the-node-k256-schnorr-dec-194-zkcrypto-bls.md`): its AC1–AC3 (the three backends, the PoP API), D4 (the feature forwarding this story completes) and D5 (the two BLS variants) are this story's foundation.
- **Evaluation evidence:** `_bmad-output/implementation-artifacts/6-16-crypto-eval/final/` (QEMU counts and painted stacks of the built trait, all three schemes, with the harness), the 6.16 review page `story-6-16-review.html` (stack gate, sizes, costs), and the hardware timings of the D7 run once taken.
- **Pitfalls:** hash-sized `[u8; 32]` values are not keys (about 70 sites in blockchain stay 32); find size-pinned tests by grep, not from lists; back up and byte-compare files in mutation runs.
- **Out of scope:** a running BLS node on hardware (AR12 bridge, Epic 8); the LRU key cache (deferred-work); hash-based UTXO addresses (D11: considered, not planned).

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`)

### Debug Log References

- AC0 QEMU: `6-17-ac0/measure-aggregate40.log` (before: `6-16-crypto-eval/final/measure-bls-*.log`).
- Footprint per scheme: `story-6-17-review.footprint.json` (workspace root; `tools/footprint/footprint.py --scheme S`).

### Completion Notes List

- **AC0 (O-040).** `aggregate_signatures` parses each contribution with `from_compressed_unchecked` through the `Variant` trait's `parse_valid_sig`, relying on the `MultiSignature` invariant (every constructor validates, the field is private); the identity sum is still refused (`sum_is_identity`). New test: a `MultiSignature` cannot hold an off-subgroup point or the identity (Ethereum deserialization vectors). QEMU, 40 signers: `bls-min-sig` 1 063.6 M → 275.7 M instructions (3.86×), stack 9 768 → 7 176 B; `bls-min-pk` 2 858.3 M → 1 461.0 M (1.96×), 22 656 → 17 952 B. Schnorr unaffected. **RP2040:** `bls-min-sig` 31.4 s → **5.85 s** (5.37×; the other operations within +0.7 %, code layout; `6-17-ac0/hardware-rp2040-bls-min-sig.log`); `bls-min-pk` 39.6 s → **20.0 s** (1.98×; the other operations within +0.07 %; `6-17-ac0/hardware-rp2040-bls-min-pk.log`).
- **AC1 (D9, D11).** chain-types derives every layout from `SIGNATURE_SIZE` / `PUBLIC_KEY_SIZE` (the BLS `compile_error!` and the Schnorr asserts are gone; `MULTI_SIGNATURE_SIZE == SIGNATURE_SIZE` is asserted) and re-exports the two sizes. **Latent bug fixed:** `UtxoOutputView::amount` read at the fixed offset 32, wrong for any key other than 32 B. Blockchain: the genesis header literals, the creator-signature offset, `verify_tx_signature`'s trailing signature and the UTXO resolver's address (`[u8; PUBLIC_KEY_SIZE]`) use the constants; `MAX_BALANCE_ENTRIES` and the configuration's ID 3 floor already followed the layout.
- **AC1 (D10).** `moonblokz_crypto::SIGNATURE_SCHEME` (0 / 1 / 2); configuration ID 33 (`spec_of(33, 1, false, 0)`, per-build and caller limited, equality arm of check 19); blockchain `BUILD_LIMITS.signature_scheme`.
- **AC2 (encoder) — confirmed by the Project Lead (2026-11-17; O-041 → DEC-252):** the encoder forwards the three schemes and, **built for a BLS scheme, writes the ID 33 literal itself when the input omits it**, so it founds a chain of its own scheme (otherwise check 19 refuses its own output). A Schnorr build writes nothing (the default is Schnorr).
- **AC4 (D13).** Every suite passes under `schnorr`, `bls-min-sig`, `bls-min-pk` (2016 tier): crypto-lib 39 / 37 / 40; chain-types 87 + 9 doc (both tiers); configuration 68 + 1 and encoder 25; vote 58; mempool 33 (32 on the 65536 tier); storage `run_tests.sh` (3 schemes × 2 backends); blockchain 430 each (431 after the review's genesis test), clippy `-D warnings` clean, `cargo fmt --check` clean, Miri `init_` 6 / 6 per scheme; radio-lib 65 + 16. Dev-profile `opt-level = 3` for the crypto crates in every repo (DEC-255; crypto-lib's added by the code review).
- **Blockchain test fixtures, beyond size-generic literals:** every test configuration declares ID 33 with the build's scheme (also on Schnorr, so one fixture set serves all three; the `fr8_lock_is_arrival_order_independent` entry count moved 3 → 4); fixture key bytes stay below `0x74` (a BLS private key is a big-endian scalar below `r = 0x73ed…`: `key_of` `0xB0+n` → `0x30+n`, the `0xBn` / `0xCn` selectors → `0x3n` / `0x4n`, the forger `0x77` → `0x66`); `SMALL_BLOCK_SIZE_LIMIT` is derived (220 / 231 / 284 B); the hash-order fixtures search their salt (`u_block` above its siblings, the FR22 sibling scans open-ended) instead of fixing one, since the hashes follow the scheme's keys.
- **AC3 / D12 (DEC-254), measured** (probe at `SNAKE_CHAIN_LENGTH_MAX` 500, `MAX_BLOCKS` 600, 40, 256): deepest root `process_genesis` on every scheme, 25 692 / 39 840 / 56 544 B; Core 1 (≥ 1.25×, whole KiB) **32 / 49 / 70 KiB** in `moonblokz-node/src/main.rs` per `#[cfg]`; blockchain static RAM about 54.8 KB + 50 / 114 / 66 B a node; profiles **`MAX_NODES` 1000 / 356 / 291**, totals 262 267 / 270 323 / 270 299 B against 264 KB (accounting: probe `SLOT` + node static without Core 1, 11 720 B + Core 1 + mempool 24.3 KB + radio 60 KB + crypto 4 KB + storage page 4 KB + other stacks 18 KB). Estimated node flash 96.1 / 132.7 / 138.4 KB, far inside the 800 KB code region (`MAX_BLOCKS = 600` keeps its headroom). Schnorr is unchanged against 6.16 except +44 B of blockchain flash.
- **Finding:** min-pk fits fewer RP2040 nodes than min-sig (291 against 356): its hash-to-G2 signing frame forces a 70 KiB Core 1. The earlier estimates (450–500 / 700–800) assumed a 24 KB Core 1. Recorded in `deferred-work.md` and the KB.
- **`moonblokz-node` and `tools/footprint` are local, not version-controlled:** the node repo still has no commits (awaiting the Project Lead's GitHub repo); its scheme features and per-scheme Core 1 are uncommitted local work, like its earlier build fix. `tools/footprint` lives at the workspace root outside any repo.
- **PRs (draft, merge order):** info #76 (ratification) → crypto-lib #3 → chain-types #7 → configuration #9 → storage #7, vote #9, mempool #5 → blockchain #36, radio-lib #5 → info #77 (built, based on #76: retarget to `main` after #76 merges).
- **KB pass flagged (pre-existing, not resolved):** the §3.2 "other tasks" 18 KB against §3.3's 4 KB; system constraints §7 D1 quotes old margins; the index's stale 6.16 / decisions-log lines. The Schnorr margin is now about 7.9 KB (was recorded as ~11 KB): the measured node statics replace the ~4 KB executor estimate.
- **Flagged, not changed:** the KB's `late_count u8` (6.6's D8 makes it `u16`; 6.6's KB change); the radio-lib clippy gate's pre-existing lints; the blockchain 65536 tier's incomplete test run (pre-existing). See `deferred-work.md`.

### File List

- `moonblokz-crypto-lib`: `src/bls_zkcrypto_signer.rs`, `src/lib.rs`.
- `moonblokz-chain-types`: `Cargo.toml`, `src/lib.rs`, `src/block.rs`, `src/transaction.rs`, `src/balance.rs`, `src/chain_config.rs`.
- `moonblokz-configuration`: `Cargo.toml`, `src/lib.rs`, `src/tests.rs`, `tools/config-encoder/Cargo.toml`, `tools/config-encoder/src/lib.rs`.
- `moonblokz-storage`: `Cargo.toml`, `scripts/run_backend_matrix.sh`, `examples/moonblokz-storage-std-example/src/main.rs`, `examples/moonblokz-storage-embedded-example/src/main.rs`.
- `moonblokz-vote`: `Cargo.toml`, `src/lib.rs`.
- `moonblokz-mempool`: `Cargo.toml`, `src/lib.rs`.
- `moonblokz-blockchain`: `Cargo.toml`, `src/api.rs`, `src/available_utxo.rs`, `src/intake.rs`, `src/snake_chain.rs`, `src/staged_validation.rs`.
- `moonblokz-radio-lib`: `README.md`, `src/messages/radio_message.rs`.
- `moonblokz-node` (local, no commits yet): `Cargo.toml`, `src/main.rs`.
- `tools/footprint` (workspace root, not version-controlled): `footprint.py`, `probe/Cargo.toml.in`, `probe/build.rs`, `probe/src/main.rs`.
- Workspace root `AGENTS.md` (not version-controlled): the scheme-matrix and footprint commands (review).
- `test_crypto` (local): `crypto_timing-bls-min-sig-ac0.uf2`, `crypto_timing-bls-min-pk-ac0.uf2`.
- `moonblokz-info` (ratification, `kb/story-6-17-ratification`): `blockchain-adrs/ADR-016-sequence-indexed-utxo-input-model.md`, `moonblokz-algorithmic-risk-register.md`, `moonblokz-blockchain-algorithm-summary.md`, `moonblokz-blockchain-algorythm.md`, `moonblokz-blockchain-architecture.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-blockchain-prd.md`, `moonblokz-configuration-specification.md`, `moonblokz-crypto-algorythm.md`, `moonblokz-crypto-implementation.md`, `moonblokz-decision-register.md`, `moonblokz-glossary.md`, `moonblokz-index.md`, `moonblokz-radio-algorythm.md`, `moonblokz-storage-algorythm.md`, `moonblokz-storage-architecture.md`, `moonblokz-system-constraints.md`.
- `moonblokz-info` (built status, `kb/story-6-17-built`, stacked on the ratification PR): `moonblokz-blockchain-algorithm-summary.md`, `moonblokz-blockchain-algorythm.md`, `moonblokz-blockchain-architecture.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-blockchain-prd.md`, `moonblokz-configuration-specification.md`, `moonblokz-crypto-algorythm.md`, `moonblokz-crypto-concept.md`, `moonblokz-crypto-implementation.md`, `moonblokz-decision-register.md` (DEC-251..255 done, DEC-137 per scheme, O-040 status, new O-041 for the encoder's ID 33), `moonblokz-index.md`, `moonblokz-radio-algorythm.md`, `moonblokz-storage-algorythm.md`, `moonblokz-system-constraints.md`.
- `_bmad-output`: this file, `6-6-…md` (AC10: re-fit the BLS profiles for the accumulator), `6-17-ac0/`, `deferred-work.md`, `sprint-status.yaml`; workspace root `story-6-17-review.footprint.json`.

## Change Log

- 2026-11-17: Code review (Blind Hunter, Edge Case Hunter, Acceptance Auditor): 2 decisions (Project Lead: `footprint.py` computes the 264 KB fit and the Core 1 gate; the scheme matrix is documented in the workspace `AGENTS.md`), 9 patches applied (crypto-lib dev profile and invariant docs; the AC1 size table pinned per scheme with offset asserts; the D10 genesis test; bounded fixture searches; `key_of` bound; stale size docs; mempool comment; Cargo.toml blank lines), 0 deferred, 22 dismissed → done.
- 2026-11-17: RP2040 re-run of AC0, `bls-min-pk`: 39.6 s → 20.0 s; KB updated. Task 1b complete.
- 2026-11-17: RP2040 re-run of AC0, `bls-min-sig`: 40-signer aggregation 31.4 s → 5.85 s; KB updated. `bls-min-pk` pending.
- 2026-11-17: Project Lead confirmed AC2's encoder behaviour (a BLS build writes ID 33 when the input omits it); O-041 → DEC-252.
- 2026-11-17: Dev-story: AC0 (QEMU 3.86× / 1.96×; hardware re-run pending), the chain on all three schemes (430 blockchain tests each), ID 33 and the encoder's schemes, BLS RP2040 profiles measured (Core 1 32 / 49 / 70 KiB, `MAX_NODES` 1000 / 356 / 291), KB built status. Status → review.

- 2026-11-17: AC0 added (Project Lead): the story starts by dropping BLS aggregation's repeated subgroup check, measured on the RP2040 as most of the 31–40 s for 40 (O-040); then the BLS hardware re-run.
- 2026-11-17: Refreshed after Story 6.16 merged (Project Lead: 6.17 runs before 6.6, after the D7 hardware run): baselines, what 6.16 already delivered, the 32 KiB Schnorr Core 1, the measured BLS stacks (min-pk signing 41.3 KB), the footprint probe moved here by the 6.16 review, the stack tool already extended.
- 2026-11-16: Created by splitting Story 6.16 (Project Lead's choice (b) after the second validation): AC8 and D9–D13 move here with their ratified text; the encoder's scheme forwarding, the per-scheme footprint and stack gate, and the three-backend matrix come with them.
