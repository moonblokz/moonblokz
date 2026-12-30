# Story 6.15: Protocol Sizing — `u32` Window, Horizon and Block Size; Block Size as Chain Parameter + Build Capacity (FR56, FR48, FR58; AR9)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1–D9 are all RATIFIED (Project Lead, 2026-11-10).** Several were ratified differently from the original recommendation; the ACs have been updated to match:
> - D3: balance count `u32`, `output_index` `u16`, the transaction count `u16` as a protocol bound;
> - D4: the mempool stays block-size based with a `u32` index, plus the AC11 transaction-size rule for 7.3;
> - D5: plain `u32` block lengths;
> - D7: no control-plane version bump.
>
> Task 1, the KB change, records them.
>
> **This story runs before Story 6.4's dev-story** (Project Lead, 2026-11-10). 6.4 (`ready-for-dev`) also edits the configuration registry (IDs 5 and 10), so 6.4 refreshes its baselines after this story merges. Do not touch IDs 5 or 10 here.
>
> **Read "Decisions" and "What does not exist" before starting.** This file reconciles `epics.md` Story 6.15 (`:1739-1807`) against the code and the KB. Where they differ, this file wins.
>
> **Baselines (2026-11-10, all `main`):**
> - `moonblokz-chain-types` = `a70d4f1`
> - `moonblokz-configuration` = `d3f3d79` (65 tests + 1 doctest; `config-encoder` 24)
> - `moonblokz-blockchain` = `ddcb1ef` (351 tests, debug)
> - `moonblokz-storage` = `4040f62`
> - `moonblokz-mempool` = `976ddf1`
> - `moonblokz-vote` = `921502e` (58 tests)
> - `moonblokz-info` = `ed6b36c`
>
> Line numbers below are for these commits.

## Story

As a protocol designer and blockchain-module developer,
I want the window, the horizon, the block size, the network's node cap and every wire count that a large block can overflow declared by the chain as `u32`, and each build to state the block and node capacity it can actually hold,
so that the same protocol runs a LoRa network on an RP2040 with today's sizes and footprint, and a high-bandwidth network with large blocks and long windows. A build that cannot hold a chain refuses it at acceptance; the protocol does not forbid it (FR56, FR48, FR58, AR9).

## Acceptance Criteria

**AC1 — The block capacity is a build parameter: mutually exclusive size-tier features in `moonblokz-chain-types` (D1, D2).**
- **The features.** `moonblokz-chain-types/Cargo.toml` gains two features:
  - `block-size-2016`, the reference LoRa tier, in `default`;
  - `block-size-65536`, the first tier above `u16`, which proves the widening (D2).
- **Exactly one tier.** `chain-types/src/lib.rs` adds the `compile_error!` guard for "none" and "more than one", in the same form as the Schnorr guard at `lib.rs:9-26`.
- **`MAX_BLOCK_SIZE` stays a `pub const`** (`block.rs:37`), with its value selected by `#[cfg(feature = …)]`. `HEADER_SIZE`, the header offsets and their const asserts (`block.rs:40-60`) do not change. `MAX_PAYLOAD_SIZE` (`:63`) stays derived. These are plain constants, so no `generic_const_exprs` is needed.
- **No block-length type alias** (D5, ratified as plain `u32`). Add `const _: () = assert!(MAX_BLOCK_SIZE <= u32::MAX as usize);` next to the tier constants.
- **Forwarding.** Every dependent that names `chain-types` with `default-features = false` forwards the tier exactly as it forwards `schnorr-*`: vote, configuration, storage, blockchain (`blockchain/Cargo.toml:41-61`) and mempool.
  - Mempool **pins** `features = ["schnorr-crypto-bigint"]` instead of forwarding. Convert it to forwarding with a default.
  - Each crate's `default` includes `block-size-2016`, so plain `cargo build` / `cargo test` are unchanged.
  - **`config-encoder` pins, it does not forward.** `tools/config-encoder/Cargo.toml:23-24` names `moonblokz-configuration` and `moonblokz-chain-types` with `default-features = false, features = ["schnorr-crypto-bigint"]`. Add `block-size-2016` to both pins, or the "none" guard fires even on the reference build. It is a host leaf; pin, do not forward.
  - **Other chain-types-default users** (storage `examples/`, `moonblokz-lib`) work on the reference tier only. Leave them.
- **The tier is the binary's choice,** like the crypto backend and the storage backend. The node firmware and `tools/footprint/probe` select the default tier. The probe needs no change if defaults flow through.

**AC2 — Wire format: the balance-entry count becomes `u32`, `output_index` becomes `u16`, and every other count keeps its width as a documented protocol bound (D3, ratified).**
- **Balance payload `nodeinfo_count` → `u32`** (`balance.rs:33`, `count() -> u16` `:55`, `BalanceIterator.remaining: u16` `:78`).
  - The balance prefix is `count ‖ max_node_id u32`: `BALANCE_HEADER_SIZE = 6` (`balance.rs:14`) becomes 8, and `max_node_id` moves from `[2..6]` to `[4..8]`.
  - The sites: `balance.rs:60` (`read_u32_le(self.data, 2)`) and the builder's balance path, `block.rs:698`, `:709`, `:721-722`.
  - `payload_content_len` becomes `8 + count·48`.
  - The builder's `item_count: u16` (`block.rs:538`) is shared by both payload kinds. It becomes `u32` with a checked add (`:693`, `:747`). The transaction path writes it back as a `u16` after checking it against the transaction cap below.
- **Transaction payload `transaction_count` stays `u16`**, as a **protocol bound: at most 65 535 transactions per block.**
  - The prefix and its offsets do not change (`transaction.rs:71`, `:78`, `:86`, `:96`, `:842-843`).
  - The builder refuses the 65 536th transaction with its capacity error (`block.rs:747-748`) instead of wrapping.
  - The bound limits the count, not the block. A signed transaction is at least 101 B (NodeTransfer), so 65 535 of them fill about 6.6 MB, and carry-forwards can merge up to 255 outputs per transaction.
- **UTXO input `output_index`: `u8` → `u16`** (`transaction.rs:38-39`, `:456`, `:703`; ADR-016). `UTXO_INPUT_SIZE` (`:45`) goes 78 → 79 B.
  - The index is block-wide, over the block's UTXO output stream. `u16` covers ID 4's full range (`u16`) and the largest bitfield a build can state (`utxo_unspent_bits: u16`, D3).
  - No input signature is built yet ("The input's signature is Story 7.1 (I-21)", `api.rs:3988-3989`; tests pass `&[0u8; 64]`, `:12725`). Algorithm §6.1's preimage covers the field; record that in Story 7.1's notes. There are no vectors to regenerate.
- **Unchanged, with a protocol bound stated in the doc next to each field and in the KB:**
  - transaction count `u16` (above);
  - chain-config `config_value_count` `u16`: duplicate identifiers are refused (`chain_config.rs:156-171`, `seen: u128`), so there are at most 126 entries whatever the block size;
  - chain-config `value_length` `u8` (TLV value ≤ 255 B, configuration specification `:429`);
  - complex transaction `input_count` / `output_count` `u8`: a per-transaction cap of 255;
  - header fields (no length field);
  - DEC-195's `m u8` (Story 6.6, not built): `m ≤ 2·MAX_AGGREGATED_SIGNATURES − 1 = 99`;
  - the radio `Support` (0x09, 113 B) and `TwinVote` (0x0A, 145 B) messages: fixed sizes, no counts.
- **The latent builder overflow is fixed.** `self.data[5] += 1` / `data[6] += 1` (`transaction.rs:729`, `:762`, `:785`, `:808`) have no 255 check. Return the existing capacity error at 255 instead of wrapping. Add a test that the 256th input is refused.
- **`MAX_TRANSACTION_SIZE` (D4)**, a new `pub const` in `transaction.rs`: `min(7 + 255·BALANCE_INPUT_SIZE + 255·UTXO_OUTPUT_SIZE, MAX_PAYLOAD_SIZE − 2)`, where 2 is the unchanged transaction count.
  - It is a `const fn min` over plain constants. Assert that `BALANCE_INPUT_SIZE ≥ UTXO_INPUT_SIZE` (89 versus 79) and `UTXO_OUTPUT_SIZE ≥ BALANCE_OUTPUT_SIZE`, so the formula really is the maximum.
  - `ComplexTransaction { data: [u8; MAX_PAYLOAD_SIZE] }` (`:679`) becomes `[u8; MAX_TRANSACTION_SIZE]`, and its bounds checks (`:713`, `:748`, `:773`, `:796`) follow. On the reference tier that is 1892 B instead of 1894.
- **Tests** (counts above 65 535 cannot be built on any shipped tier: a 65 536 B block holds about 1362 balance entries, and `output_index` stays ≤ 255 under the 256-bit bitfield, `blocks.rs:75`):
  - on both tiers, hand-built balance payload bytes with the count's high bytes set: `count()` returns the full `u32`, and `content_length` returns `None` when the count exceeds the bytes;
  - an `output_index` above 255 parses and round-trips through the input view (it is refused later by the bitfield, `blocks.rs:305`, `:317`);
  - `content_length` exact on padded read-back (FR59) for the balance payload;
  - the 256th complex input and the 65 536th transaction are refused by the builders;
  - the reference tier still fits 39 balance entries per block (`(1894 − 8) / 48`).
- **Docs:** `chain-types/docs/block-data-structure.md` (`:13`, `:15`, `:27-29`, `:60` as a protocol bound, `:124`, `:159`) and `README.md:41-43`.

**AC3 — Configuration: IDs 3, 21 and 30 become `u32`; `BuildLimits` gains `u32` capacities and a new `block_size_max`; ID 3's ceiling becomes a build check (D8).**
- **The registry** (`lib.rs:443`): rows `:446` (ID 3, default 2016), `:483` (ID 21, 500) and `:502` (ID 30, 50) get width `4`. Forms and defaults are unchanged; all three stay literal-only.
  - **ID 4 `max_block_utxo_output` stays `u16`** (D3): it matches `output_index` `u16` and `utxo_unspent_bits` `u16`.
- **The accessors return `u32`:**
  - `block_size_limit()` (`:1037`), `active_chain_length()` (`:1121`) and `verification_horizon()` (`:1131`);
  - all three go through `narrow_u32` (`:1422`); `max_utxo_outputs()` (`:1058`) stays `u16`;
  - update their docs.
- **`BuildLimits`** (`:78-104`):
  - `snake_chain_length_max` and `max_blocks` become `u32`; `utxo_unspent_bits` stays `u16` (D3);
  - a new field `pub block_size_max: u32` holds the build's block buffer capacity;
  - the struct doc "Three of §6's bound checks … All three are const generics" (`:56-77`) is rewritten.
- **`limits_are_expressible`** (`:135-143`) gains `ceiling_fits(BLOCK_SIZE_LIMIT, block_size_max as u64)`. Reword its doc (`:118-120`): with 4-byte `W` and `H`, the largest frameable `W + 2·H` is `3·(2³²−1) > u32::MAX`, so `max_blocks` still needs no conjunct. Update the doctest literal (`:128-133`).
- **ID 3's ceiling moves to the build** (D6, D8):
  - `check_bound`'s ID 3 arm (`:1660-1667`) keeps only check 10, `declared > HEADER_SIZE`, which is universal (kind 1).
  - Check 5 becomes `declared <= limits.block_size_max` in `check_build_limit` (`:1705-1723`), kind 2.
  - Add ID 3 to `CALLER_LIMITED_IDS` (`:574`) **and** `PER_BUILD_LIMITED_IDS` (`:535`); the assert at `:592` requires both.
  - The absent-default loop (`:1553-1557`) then measures an undeclared ID 3 by its default, 2016, automatically.
  - The `bounded` doc (`:1615`) loses `MAX_BLOCK_SIZE` from the "universal" list.
- **Checks 14–16** (`check_window_horizon` `:1737-1745`) already compute in `u64`: confirm it, and change nothing.
- **Keep `const _: () = assert!(MAX_PAYLOAD_SIZE <= u16::MAX as usize)` (`:678`) unchanged.** `payload_len = payload.len() as u16` (`:895`) is bounded by `MAX_PAYLOAD_SIZE` (`accept_content` `:1467`), not by the chain-config maximum. On the 65536 tier `MAX_PAYLOAD_SIZE = 65414`, so the assert holds. A future larger tier widens it (O-038).
- **Stale comments to fix:**
  - `:859` "Four bytes";
  - `:1506-1512` "block_size_limit … admit a program" (ID 3 is literal-only, DEC-099);
  - `:514` `ceiling_is_expressible` → `ceiling_fits`.
- **Tests (`src/tests.rs`):**
  - `TEST_LIMITS` (`:41-45`) gains `block_size_max: MAX_BLOCK_SIZE as u32`.
  - Every `BuildLimits` literal gets the new field: `:842-875`, `:892`, `:908`, `:928`, `:939`, `:946`, `:964`, `:1001`.
  - `window_and_horizon` (`:94-108`) frames 4-byte values.
  - Every `u16` literal for IDs 3, 21 or 30 becomes `u32` (`:738-822`, `:922-1024`); a 2-byte literal is now a width mismatch. ID 4's literals (`:832`, `:888-905`, `:1031-1085`) are unchanged.
  - `block_size_limit_is_bounded_by_the_block_buffer` becomes a build-limit test: equal OK, `+1` → `BoundViolation(3)`, absent measured by default against a `block_size_max` below 2016.
  - Add a test that a value above `u16::MAX` is accepted for 21 and 3 when the limits allow it.
- **`config-encoder`:** `REFERENCE_BUILD_LIMITS` (`:58-62`) gains `block_size_max: 2016`. `parse_integer` is width-generic (`:437-455`), so it needs no change.
  - Add one test encoding `active_chain_length = 70000` against limits that allow it.

**AC4 — Blockchain: `BUILD_LIMITS` states the block capacity, the `u16` holdings follow, and an oversized block is a local refusal (D5, D6).**
- **`BUILD_LIMITS`** (`api.rs:971-1001`):
  - `utxo_unspent_bits: UTXO_BITFIELD_WIDTH` (unchanged, `u16`, `:463-464`);
  - `snake_chain_length_max: SNAKE_CHAIN_LENGTH_MAX` (drop the `<= u16::MAX` assert `:974-977`);
  - `max_blocks: MAX_BLOCKS as u32` (replace `MAX_BLOCKS <= u16::MAX` `:995` with `<= u32::MAX`);
  - `block_size_max: MAX_BLOCK_SIZE as u32`.
  - Update the doc (`:952-970`) and the comment at `:901-902`.
- **The block length type.**
  - `BlockEntry.len` (`blocks.rs:138`, accessors `:178`, `:185`) and `branch_value::Rank.len` (`branch_value.rs:42`) become `u32` on every tier (D5).
  - `size_of::<BlockEntry>()` becomes **80 B on every tier**: 74 B of fields plus 4 for `len`, at align 4. Update the pin test (`blocks.rs:897-908`) and the doc that says `len` "fits the struct's existing 2-byte tail padding" (`:129-137`).
  - Writers `set_len(x.len() as u16)` (`api.rs:1411`, `:1442`, `:1962`, `:2302`) become `as u32`: lossless, because `MAX_BLOCK_SIZE ≤ u32::MAX` is asserted (AC1).
  - The `MAX_BLOCK_SIZE <= u16::MAX` assert (`api.rs:454-458`) is removed with its comment.
- **`block_size_limit()` / `enforceable_block_size_limit()`** (`api.rs:6630-6634`, `:6659-6664`) and `tier1_gate`'s `block_size_limit: u16` parameter (`staged_validation.rs:247-253`) becomes `u32`; its `max_utxo_outputs: u16` stays.
  - The fallback stays `MAX_BLOCK_SIZE`. Rewrite its DEC-105 doc (`:6619-6624`) per D6: the build's own capacity, not "the structural ceiling every node shares".
  - Fix the `Tier1Failure::BlockTooLarge` doc (`staged_validation.rs:115`): it means "larger than the **locked chain's** `block_size_limit`", which is evidence. Larger than the build capacity never reaches the blockchain (D6).
- **D6 refusal path, unchanged in code.** A block above the build capacity fails `BlockView::from_bytes` (`InputTooLarge`, `block.rs:153-157`) in the bridge, before `receive_block`, and a build never locks a chain whose `block_size_limit` exceeds its capacity (AC3). State both in `receive_block`'s doc.
- **Test fixtures.** The hand-encoded configuration contents carry width byte `2` for IDs 21 and 30; it becomes `4` with 4-byte values:
  - `api.rs`: `BASE_CONFIG_CONTENT` `:6790-6801`, `OTHER_CONFIG_CONTENT` `:6806-6820`, the genesis test content `:7732-7747`, which also declares **ID 3** (width 2, `0x2C, 0x01`);
  - `intake.rs`: `:263-275`, `:278-293`, `W8_CONFIG_CONTENT` `:660-671`;
  - their `[u8; N]` lengths grow;
  - **`CFG_PAYLOAD_BUF = 16 + SIGNATURE_SIZE` (`intake.rs:391`) overflows.** After widening, `OTHER_CONFIG_CONTENT` is 2 + 6 + 6 + 3 = 17 B, and 23 B with AC10's `max_node_count` entry. `framed_config_payload` (`:297`, used at `:499`, `:729`, `:772`) panics in `copy_from_slice`. Raise it to `32 + SIGNATURE_SIZE`.
  - Keep them **byte-identical** to `window_config_builder(…)`'s output (the 6.14 rule).
  - `TEST_W` / `TEST_H` / `W4` / `test_horizon` / `window_horizon_config_builder` / `new_w4_chain_h` / `w4_config_anchor_block_h` / `valued_w4_h` take `u32`, where they feed the encoder.
  - `SMALL_BLOCK_SIZE_LIMIT: u16` (`:8933`) and `bc.block_size_limit() == MAX_BLOCK_SIZE as u16` (`:7324`) follow.
  - `staged_validation.rs:565` `NORMAL_LIMIT: u16` follows.
- **Other sites that follow** (most surface as compile errors):
  - `output_index: u8` → `u16` at `available_utxo.rs:34`, `api.rs:4303`, `:4368`;
  - the stale comment `api.rs:1573` ("u16 capacity").
  - `u32::from(config.active_chain_length())` / `verification_horizon()` (`api.rs:6579`, `:6589`) become identity conversions, which clippy's `useless_conversion` fails under `-D warnings`. Drop the `u32::from`.
  - **Silent truncations** are not compile errors: grep `as u16` in every touched crate. For example `api.rs:7324` (`MAX_BLOCK_SIZE as u16` is 0 at 65536).
- **6.4's counter guard.** Dropping the `SNAKE_CHAIN_LENGTH_MAX <= u16::MAX` assert (`:974-977`) removes the only guard of Story 6.4's planned `u16` active-set counter. 6.4's AC4 adds its own (`SNAKE_CHAIN_LENGTH_MAX ≤ u16::MAX` beside the counter); Task 1.7 records the hand-over.
- **The emit placeholders** (`emit_scratch.rs`, `approval.rs`, `creator.rs`) are docs only, so check their wording.

**AC5 — Mempool: the capacity stays block-size based, and the index becomes `u32` (D4, ratified).**
- **The invariant is unchanged:** `COMPACT_BYTES_FITS_MAX_TRANSACTION` (`moonblokz-mempool/src/lib.rs:117`) keeps `assert!(COMPACT_BYTES >= MAX_BLOCK_SIZE)`. A node that cannot hold a block's worth of transactions cannot take part in the network properly (Project Lead, 2026-11-10; PRD FR56).
  - Rename the constant to `COMPACT_BYTES_FITS_A_BLOCK`, or fix its doc. With the AC11 rule a valid transaction never exceeds a block, so the old name's guarantee (FR33 Case 2 Stage 2 termination) still holds.
- **The index becomes `u32`:**
  - `IndexEntry { start: u16, length: u16 }` (`:51-52`) → `u32`;
  - `byte_usage: u16` (`:111`) → `u32`;
  - the `COMPACT_BYTES <= u16::MAX` check (`:158-160`) → `<= u32::MAX`;
  - every `as u16` offset cast in the add, compaction and eviction paths follows. Grep `as u16` in the crate.
  - `entry_count: u8` (`:112`) stays: it is bounded by `MAX_ENTRIES` (128), not by bytes.
- **RAM** (verified, `size_of` on the host and on thumbv6m, `u64` alignment 8): `Option<IndexEntry>` 24 → 32 B, so +8 B × `MAX_ENTRIES` (128) = **+1024 B**. `byte_usage` +2 B, which padding may absorb.
  - The mempool is not yet held by the blockchain (Epic 7 integrates it), so the footprint probe shows no change. Record the figure for Story 7.4.
- **Tests:** the existing suite on both tiers.
  - On the 65536 tier `TEST_COMPACT_BYTES = 2048` (`:1007`) is below `MAX_BLOCK_SIZE`, so the assert fires. Make the test constants tier-aware (`max(2048, MAX_BLOCK_SIZE)`).
  - Add a test that admits a transaction at an offset above 65 535 (65536 tier only), which proves the `u32` index.
  - The transaction-payload fixtures (`transaction_block_view` `:1110-1121`, `HEADER_SIZE + 2 + …` `:1371`, `:1428`, `:1500`, `:1540`) are unchanged: the transaction count stays `u16` (D3).
- **Docs** at `:283`, `:422`, `:452`. Cargo forwarding per AC1.

**AC11 — Recorded, not built: a transaction that cannot fit into a block is invalid (Project Lead, 2026-11-10).**
- **The rule.** A transaction whose encoded size exceeds `block_size_limit − HEADER_SIZE − 2` (the chain's limit, ID 3, minus the header and the transaction-count prefix) can never be included in a block, so ready-state intake rejects it.
  - It is FR14's `Rejected`, not `Deferred`, and is never admitted to the mempool.
  - The bound is the chain's, not the build's, so every node judges it identically.
  - A transaction inside a block can never exceed it: the block itself is bounded by ID 3.
- **Owner: Story 7.3** (ready-state transaction intake). This story only records it:
  - the 7.3 note in `epics.md` (Task 1.7);
  - a `deferred-work.md` entry;
  - the PRD FR14 / FR56 wording in Task 1.3.

**AC6 — Storage: the persisted capacity is `u32`, the control-plane version stays 1, and the documented rollback is the destructive re-init (D7, ratified as option (d)).**
- **The field.** In both backends, the control-plane `max_block_size` field (139..141) becomes `u32` LE (139..143).
  - Every later offset moves by 2: `CP_CHAIN_CONFIG_OFFSET`, `CP_CRC32_OFFSET` (`backend_rp2040.rs:35-37`; `backend_memory.rs:10-19`), and `CONTROL_PLANE_ENTRY_SIZE` goes 2161 → 2163.
  - The "intentional truncation … ≤ 65535" (`backend_rp2040.rs:504-506`, `backend_memory.rs:169-171`) becomes `MAX_BLOCK_SIZE as u32` with a const assert. The load compares (`:545-551`, `:214-216`) read `u32`.
- **`CONTROL_PLANE_VERSION`** (`lib.rs:68`) **stays 1** (D7). No system is deployed, so nothing can be stranded; the layout of "version 1" is redefined in place, and the storage docs describe the new layout as version 1.
- **Rollback (D7), documented in the PR and in the storage docs.** An old-layout replica under the new firmware, or the reverse, fails to load.
  - Because the CRC offset moved by 2 and the CRC check runs before the version check (`backend_memory.rs:193-201`, `backend_rp2040.rs:529-538`), the error is `ControlPlaneCorrupted`, not `Incompatible`.
  - That is still a load error. The node then waits for `/I_…` and re-initializes (`moonblokz-node/src/main.rs:216`, the only path that exists). No migration code is written: no device holds a chain, and the node repo has no commits.
- **The RP2040 page guard** (`backend_rp2040.rs:47-54`; storage `init` `backend_rp2040.rs:672-699`) stays. With the 2-byte growth, the control-plane ceiling becomes `MAX_BLOCK_SIZE ≤ 3949`, and the 65536 tier on the rp2040 backend fails to compile. That is the intended, documented result (AC1: the tier is the binary's choice). Reword its panic message to name the tier.
- **Tests.**
  - `conformance.rs:17-18` restates the entry size by hand; use `+4`, or better, the exported constant.
  - The version-bump test (`backend_memory.rs:474`) is unchanged; it still covers a version-byte mismatch as `Incompatible`.
  - Add one test: a record in the old layout (2-byte field, its own CRC at the old offset) loads as `ControlPlaneCorrupted`, which is the documented rollback signal.
  - The memory backend tests on the 65536 tier: storage sizes follow `MAX_BLOCK_SIZE`, so they compile. Run `backend_memory` and `conformance` at that tier.
- **Do not touch** the foreign worktree branch `deep-code-and-prd-review` (`/Users/slp/intent/workspaces/free-ptarmigan/moonblokz-storage`).
- **Note, not fixed:** `scripts/run_backend_matrix.sh` and `scripts/check_backend_features.sh` pass a non-existent `schnorr` feature. Record it in deferred-work, or fix it only if it blocks the AC9 gate.

**AC7 — Vote: test fixtures only.** The 51 `MAX_BLOCK_SIZE` references are all inside `#[cfg(test)]` (`lib.rs:705` onward), and production reads the payload through iterators. The `u32` count changes nothing there. Forward the tier (AC1) and run the suite on both tiers.

**AC8 — The radio stays out of scope; record the mismatch.** `moonblokz-radio-lib`'s `add_block_with` (`radio_message.rs:833-854`) carries at most 2000 B (`RADIO_MAX_MESSAGE_SIZE = 2013`, a 13 B header), less than the 2016 B `MAX_BLOCK_SIZE`. A block of 2001–2016 B would panic on the slice.
- It is LoRa-transport-specific and pre-existing, so it is **not fixed here**.
- Add it to `deferred-work.md` with owner "radio / bridge (AR12)" and a note in the radio KB doc (`moonblokz-radio-algorythm.md:110`).

**AC10 — The network's node cap is a chain parameter, `max_node_count` (ID 32), bounded by the build's `MAX_NODES` (D9).**
- **Today it is not enforced.**
  - `MAX_NODES` is only the `Blockchain` const generic that sizes `NodeInfoState` and `VoteEngine` (system-constraints §1 `:56` calls it the "network-wide registered-node cap").
  - A registration with `new_node_id ≥ MAX_NODES` passes validation. The watermark silently does not advance (`api.rs:3920`), the key is silently dropped (`node_info.rs:113`, `seed_node`), and the undo mirrors it (`api.rs:4088`).
  - The window-anchored pass sets the watermark straight from a balance block's `max_node_id` (`api.rs:3343`), unbounded.
  - Two builds with different `MAX_NODES` therefore derive different projections from the same chain.
- **Configuration:**
  - **The registry.** Register ID 31 `grace_period_step_ms` as a data row: `spec_of(GRACE_PERIOD_STEP_MS, 4, true, 900_000)`, u32, L/B, spec §4.1 `:152`. It gets no accessor; Story 8.5 adds it. The registry is dense, and ID 32 cannot skip 31 (D9).
  - **The new parameter.** Then `parameter::MAX_NODE_COUNT: u8 = 32` with `spec_of(MAX_NODE_COUNT, 4, false, 1000)`: u32, literal-only, default 1000, the reference build's `MAX_NODES`.
  - **The registry grows** to `[ParameterSpec; 32]`; "Next free identifier" becomes 33. The encoder's `NAMES` gains `grace_period_step_ms` and `max_node_count`.
  - **Check 17 (`max_node_count ≥ 1`, node 0 exists):** universal, a `check_bound` arm.
  - **Check 18 (`max_node_count ≤ BuildLimits::node_count_max`):** a build capacity, a `check_build_limit` arm.
    - ID 32 goes into `CALLER_LIMITED_IDS` and `PER_BUILD_LIMITED_IDS`. An absent ID 32 is measured by its default 1000, so a build with fewer than 1000 node slots refuses a chain that leaves it undeclared, as with ID 21.
    - `limits_are_expressible` gains `ceiling_fits(MAX_NODE_COUNT, node_count_max)`.
  - **`BuildLimits` gains `pub node_count_max: u32`.**
  - **Accessor:** `ActiveConfig::max_node_count(&self) -> u32` (`narrow_u32`).
- **Blockchain:**
  - **`BUILD_LIMITS.node_count_max`** is `MAX_NODES as u32`, with a const assert that `MAX_NODES <= u32::MAX as usize`.
  - **A new FR6 / Tier-3 rule:** a registration whose `new_node_id ≥ max_node_count` of the held configuration is exact evidence, `ValidationReason::NodeCountExceeded`.
    - It is checked in every projection, complete or not: it needs no roster state, only the transaction and the configuration.
    - Genesis #0 registers node 0, which is always `< 1`.
  - **The same bound on balance blocks:** a balance block whose `max_node_id ≥ max_node_count` is exact evidence, at the same place the pass reads it (`api.rs:3343`, `:3574-3598`).
  - **Remove the two silent guards** (`api.rs:3920`, `:4088`). Under an accepted configuration every id that reaches the projection is `< max_node_count ≤ MAX_NODES`. The `slot()` check in `node_info` stays as the memory-safety guard.
  - **A configuration-less pass is never reached.** The FR3 pass is gated on a loaded configuration (`receive_block`, Story 5.8), so `max_node_count` is always readable there. State it in the rule's doc.
- **Test fixtures.** The test chains have `MAX_NODES = 16`, so the absent default 1000 makes every test configuration fail check 18. As in Story 6.14:
  - `window_config_builder` (`api.rs:6825`) and `window_horizon_config_builder` (`:6830`), and every builder through them, declare `max_node_count = 16` (`TEST_MAX_NODES`);
  - the hand-encoded contents (AC4 list) gain the 6-byte entry `0x20, 0x04, …` and stay byte-identical to the builder;
  - `CFG_PAYLOAD_BUF` must hold the longer content: `OTHER_CONFIG_CONTENT` becomes 23 B, so raise the budget to `32 + SIGNATURE_SIZE`, not 24;
  - the configuration crate's `TEST_LIMITS` gains `node_count_max: 1000`.
- **Tests:**
  - configuration: check 17 (0 refused), check 18 (equal OK, `+1` and absent-against-a-smaller-build refused), ID 31 accepts a literal and bytecode;
  - blockchain:
    - a registration at `new_node_id = max_node_count` is `InvalidEvidence` at a Ready head extension, and the same in the FR3 pass;
    - a balance block with `max_node_id = max_node_count` is evidence;
    - a registration at `max_node_count − 1` is accepted and seeds the key;
  - negative check N6: restore the `< MAX_NODES` guard instead of the evidence rule, and a test must fail.

**AC9 — Gates on both tiers.**
- **Reference tier (defaults):**
  - `cargo test --lib` and clippy `-D warnings` in chain-types, configuration (+ encoder), storage, mempool, vote and blockchain;
  - `cargo fmt --check`;
  - `cargo +nightly miri test init_` in blockchain, mempool and vote;
  - the blockchain count stays 351 plus the new tests.
- **65536 tier.** Pass `--no-default-features --features schnorr-crypto-bigint,block-size-65536` (plus the storage backend where needed).
  - `cargo test --lib` in chain-types, configuration, storage (memory backend), mempool and vote.
  - `cargo build --lib --tests` in blockchain. It must compile; a `u16` used where a `u32` is now required fails here. Silent `as u16` truncations do not; grep for them (AC4).
  - The blockchain suite is **not run** at this tier. Its test backends `MemoryBackend<{8*MAX_BLOCK_SIZE+8000}>` (`intake.rs:243`, `api.rs`) are smaller than the control plane alone (about 197 KB at 65536), so every test fails at `init`. Recording that is enough; O-038 owns large-tier blockchain tests.
  - **Never use `--workspace` for the 65536 gate in `moonblokz-configuration`.** The encoder pins the 2016 tier, which would unify with 65536 and trip the "more than one" guard. Pass `-p moonblokz-configuration`.
  - **Build-capacity refusal:** a configuration test (AC3) refuses `block_size_limit` above `block_size_max`, and a chain-types test shows `BlockView::from_bytes` returning `InputTooLarge` above the tier's `MAX_BLOCK_SIZE`.
- **Footprint** (`tools/footprint/footprint.py --base … --json`), on the reference tier against `main`:
  - expected: static RAM **+2400 B** (`BlockEntry` 76 → 80 B × 600, D5) plus about 14–16 B (`BuildLimits`, D8);
  - flash: a small delta (the `u32` counts);
  - stack peaks unchanged within a few bytes;
  - the wire size of a UTXO input +1 B (79 B), and of a balance block +2 B.
  - Save `story-6-15-review.footprint.json`.
- **Negative checks.** Mutate each of these and confirm a test fails:
  - N1: balance count read as `u16`;
  - N2: `output_index` truncated to `u8`;
  - N3: ID 3 ceiling left in `check_bound`;
  - N4: `block_size_max` missing from `limits_are_expressible`;
  - N5: the control-plane `max_block_size` written or compared as `u16`;
  - N6 (AC10).

## Decisions

Status: D1–D9 **RATIFIED** (Project Lead, 2026-11-10) (create-story, 2026-11-10; D9 added at the Project Lead's request the same day). Proposed register rows: DEC-220..228 for D1–D9 in order. Story 6.4 holds DEC-212..219 (D1 = DEC-212 ratified) and O-037. The next free numbers for this story are DEC-220, O-038 and AR-023.

Each decision was checked against system-constraints §0 and §0.1 (DEC-139):
- rule 1, ratified principles before local simplicity;
- rule 2, keep a specified incremental mechanism;
- rule 3, event-time information before new state.

- **D1 — RATIFIED (Project Lead, 2026-11-10, option (a)). The block capacity is selected by mutually exclusive size-tier cargo features in `moonblokz-chain-types`. `MAX_BLOCK_SIZE` stays a plain `pub const` whose value the build picks. (Proposed DEC-220; amends DEC-108's "`MAX_BLOCK_SIZE` is the compile-time buffer width".)**
  - **The problem.** "Block size as a build parameter" needs every crate that sizes a buffer by it to read one build-wide value:
    - chain-types `Block` / `BlockBuilder` / `ComplexTransaction`;
    - storage slots, the control plane and the `read_block_into(&mut [u8; MAX_BLOCK_SIZE])` trait signature;
    - 19 blockchain stack buffers;
    - mempool;
    - vote tests.
  - **Options:**
    - **(a) Size-tier features** (`block-size-2016`, `block-size-65536`, …), exactly one enforced by `compile_error!`, forwarded like `schnorr-*`.
      - Precedents: the crypto backends (`moonblokz-crypto-lib/src/lib.rs:93-136`, mirrored at `chain-types/src/lib.rs:9-26`) and radio-lib's `memory-config-small|medium|large` (`radio-lib/src/lib.rs:87-214`).
      - Zero churn at the roughly 270 use sites. Derived constants (`MAX_PAYLOAD_SIZE`, `MAX_TRANSACTION_SIZE`) stay plain consts. The storage trait signature is unchanged.
      - A new tier is one feature plus one `cfg` line.
    - **(b) A const generic `MAX_BLOCK_SIZE` threaded through every crate.** It is **feasible on stable Rust, but costly** (verified with rustc 1.91.1, 2026-11-10).
      - **What stable Rust allows:** `[u8; N]` with a bare parameter; a derived *value* (`const P: usize = N − 122` in an `impl`); `const { assert!(…) }` over `N`; a trait with a const parameter (`StorageTrait<const N: usize>`).
      - **What it refuses** ("generic parameters may not be used in const operations"): a derived *array length* (`[u8; N − HEADER_SIZE]`, `[u32; (N − 122) / 48]`), and a trait's associated constant as an array length (`[u8; Self::MAX]`). Lifting either needs `generic_const_exprs`, the unstable feature that also defers the crypto generics refactor.
      - **The derived lengths today** need a workaround at each site:
        - `BlockBuilder.payload` (`block.rs:536`), `ChainConfigPayloadBuilder.payload` (`chain_config.rs:258`), `ComplexTransaction.data` (`transaction.rs:679`) and the configuration's retained payload (`lib.rs:851`): size them `[u8; N]` and slice from `HEADER_SIZE`, at +122 B each, transient.
        - `MAX_BALANCE_ENTRIES = MAX_PAYLOAD_SIZE / NODE_INFO_SIZE` (`api.rs:702`) is an array length (`:5045-5046`, `:5070`), so it needs a second const generic tied to `N` by an assert, or a different representation.
        - D4's `MAX_TRANSACTION_SIZE = min(33 157, N − prefix)` could not size `ComplexTransaction`. A fixed 33 157 B buffer would put about 33 KB on the RP2040 stack, so the buffer stays `[u8; N]`.
      - **Signatures:** `Block<N>`, `BlockBuilder<N>`, `ChainConfigPayloadBuilder<N>`, `BlockView::from_bytes` (a `max` argument, or `BlockView<'a, N>`), `StorageTrait<N>` and every `S: StorageTrait<N>` bound, `MemoryBackend` / `Rp2040Backend<…, N>`, `ChainConfiguration<…, N>`, `Blockchain` with one or two more parameters (9 to 10) and every alias, the vote and mempool test fixtures, the node and the probe. That is about 270 references across six crates, plus every `impl` header.
      - **Gains:** several block sizes in one binary, which no node needs (one node runs one chain, §0); both sizes tested in one `cargo test` run; and no feature-unification pitfalls (the encoder pin, tier collisions).
      - **Binary size:** the same as (a). One instantiation per binary.
    - **(c) A `build.rs` environment variable.** It allows arbitrary values, but there is no precedent in the workspace (only `tools/footprint/probe/build.rs` emits a cfg), and it is invisible in `Cargo.toml`.
  - **Recommendation (a).** (b) is possible, but costs the churn and the workarounds above for gains with no production consumer. (c) has no precedent.
  - **Checks:**
    - **§0:** no code on the reference tier beyond the guard; the binary is identical.
    - **§0.1 rule 1:** DEC-108 already says the chain's maximum is ID 3 and `MAX_BLOCK_SIZE` is only the build's buffer. (a) makes that true across builds.
  - **KB:**
    - DEC-108 note;
    - the architecture const-generic catalog (§5 `:574-590`) gains a `MAX_BLOCK_SIZE` row, "build tier feature";
    - system-constraints §4 `:173` ("Canonical max serialized block (chain-types)" → "the reference tier's block capacity");
    - AR9 (`epics.md:48`).

- **D2 — RATIFIED (Project Lead, 2026-11-10). This story ships two tiers: 2016 (reference) and 65536 (the first above `u16`, which proves the widening). A megabyte-class tier is not added. Its buffer strategy is a new open item, O-038. (Proposed DEC-221.)**
  - **The problem.** A 4 MiB tier compiles under D1, but it cannot run.
    - `Block` owns `[u8; MAX_BLOCK_SIZE]` (`block.rs:326-329`), and `build_signed` holds about 3× the block on the stack (`:795-808`).
    - The blockchain has 19 functions with a `[0u8; MAX_BLOCK_SIZE]` stack buffer (DEC-136). `read_block` adds a second copy (`storage/lib.rs:272`).
    - Each storage control-plane replica embeds a full chain-config block. That is about 12 MiB on the memory backend at 4 MiB, plus a 4 MiB stack copy at `backend_rp2040.rs:570` and `backend_memory.rs:235`.
    - Mempool indexes are `u16`.
    - Making MB blocks work means views over storage instead of copies, static or caller-owned scratch, and a control plane that stores the chain-config block separately. That is a redesign of the DEC-136 buffer discipline, not sizing.
  - **What 6.15 guarantees:**
    - the **protocol** (wire format and configuration) no longer caps a block, a window or a horizon below `u32`;
    - the **build** states its capacity, and acceptance refuses a chain that exceeds it;
    - the 65536 tier compiles everywhere and runs the unit suites that fit. It proves the widening of the block length, ID 3, `W` and `H` on a real build. The wire counts and `output_index` cannot exceed their old widths on any shipped tier, so they are proven by hand-built bytes (AC2). That deviates from the `epics.md` AC "more than 65535 items at a large capacity"; Task 1.7 records it.
  - **O-038 (new):** "Buffer and storage strategy for MB-class block tiers (DEC-136 stack buffers, `Block` ownership, control-plane chain-config embedding, the available-UTXO bitfield representation, D3; the mempool index is resolved by D4)". Owner: a future story when a high-bandwidth build is targeted.
  - **Alternative:** add a 4 MiB tier now as compile-only. Not recommended: a tier that compiles but cannot run is a speculative surface (§0).
  - **Checks:**
    - **§0:** no speculative tier.
    - **§0.1 rule 1:** DEC-136's stack discipline is untouched on the reference tier.

- **D3 — RATIFIED (Project Lead, 2026-11-10, a variant of option (e)): the balance-entry count becomes `u32`, `output_index` becomes `u16`, and the transaction count stays `u16` as a protocol bound of 65 535 transactions per block. ID 4 `max_block_utxo_output` and `BuildLimits::utxo_unspent_bits` stay `u16`. Every other count stays as it is and is documented. (Proposed DEC-222; amends ADR-016's `output_index: u8`.)**
  - **The audit, re-done after the Project Lead's question ("how can a transaction be 7 B when it must be signed?").** 7 B is only the structural minimum, a complex transaction with no inputs and no outputs.
    - Signatures live in the inputs (balance input 89 B, UTXO input 78 B, each with 64 B of signature) and in the fixed bodies (NodeTransfer 101 B, Registration 189 B).
    - A zero-input complex transaction is the FR51 carry-forward, which is unsigned; the smallest useful one is 48 B (one UTXO output).
    - At 4 MiB:
      - **signed transactions:** about 41.5k (101 B), within `u16` up to about 6.6 MB;
      - **balance entries:** about 87k (48 B, unsigned snapshots), so `u16` overflows above about 3.1 MB;
      - **UTXO outputs:** about 102k (41 B).
  - **The ruling:**
    - **balance count `u32`.** A balance replay must not be split by a count limit.
    - **The transaction count stays `u16`, as a protocol bound.** It limits the count, not the block: transactions can be up to 33 KB, and carry-forwards merge up to 255 outputs.
    - **`output_index` `u8` → `u16`.** 256 UTXO outputs per block (about 10.5 KB) would be a real throughput limit for a large block, and `u16` matches ID 4 and `utxo_unspent_bits`.
  - **What else stays, and why:**
    - chain-config count (at most 126 distinct identifiers);
    - TLV value length (255 B by design);
    - complex `input_count` / `output_count` (a per-transaction cap of 255);
    - DEC-195 `m` (≤ 99);
    - the radio `Support` / `TwinVote` (fixed sizes).
  - **The available-UTXO bitfield (the Project Lead's question).**
    - `AVAILABLE_UTXO_BYTES = 32` (`blocks.rs:75`) is a plain build constant, 256 bits per `BlockEntry`. It is the build's per-block UTXO-output capacity, linked to the chain by check 1 (`max_block_utxo_output ≤ utxo_unspent_bits`) and the Story 6.11 Tier-1 cap, so a valid block never indexes past it. An index above it reads unavailable and is ignored on write (`blocks.rs:303-320`).
    - It costs 19.2 KB on the reference build (32 B × 600), the largest part of `BlockEntry`'s 45.6 KB. 512 outputs would be 38.4 KB, and the `u16` maximum (65 535 bits, 8 KB per entry) would be 4.8 MB.
    - Under D1 it can become a tier constant for moderate tiers. MB-class tiers need a different representation, so **O-038's scope includes the bitfield.**
  - **Memory, numerically (reference tier, with D5 / D8 / D9):**

    | | Change |
    |---|---|
    | static RAM | about +14–16 B (`BuildLimits` in `ChainConfiguration`, 6 → 20 B); plus D5's +2400 B (`BlockEntry` 76 → 80 B) |
    | stack | `ComplexTransaction` −2 B (1894 → 1892); `BlockBuilder.item_count` +2 B; peaks unchanged |
    | flash | slots and the control plane 0; code an estimated +0.3–0.8 KB (Task 9 measures) |
    | wire | +2 B per balance block (still 39 entries per block); +1 B per UTXO input (at most 23 UTXO inputs per complex transaction instead of 24); transaction blocks 0 |

  - **Compared with "everything `u32`":** UTXO input +1 B instead of +3; transaction blocks 0 instead of +2; static RAM about +15 B instead of +20 (both before D5's `BlockEntry` +2400 B); the transaction payload and the mempool fixtures do not change.
  - **Alternatives considered:**
    - every count `u32` (the original proposal);
    - LEB128, rejected for its canonical-form hazard;
    - no widening, and a block-format version 2 later.
  - **Story 6.6 note:** DEC-195's `late_count u8` (not built) counts late nodes, which are bounded by the node count, not by 255. 6.6 sizes it (Task 1.6).
  - **Checks:**
    - **§0:** each widening has a stated consumer, the MB tiers, with the "permanent once a chain exists" argument (§4.5 rule 2); the cost is measured above.
    - **§0.1 rule 1:** ADR-016's model is unchanged.
  - **KB:**
    - ADR-016 `:14` (`output_index: u16`);
    - `moonblokz-blockchain-algorythm.md` `:250` (a 65 535-transaction bound), `:381-392`, `:402`;
    - algorithm-summary `:39`;
    - chain-types docs;
    - O-038 (adds the bitfield).

- **D4 — RATIFIED (Project Lead, 2026-11-10, against the recommendation): the mempool capacity stays block-size based (`COMPACT_BYTES ≥ MAX_BLOCK_SIZE`), and its index becomes `u32`. A transaction that cannot fit into a block is invalid at intake (Story 7.3, AC11). `MAX_TRANSACTION_SIZE` remains only as the `ComplexTransaction` builder's buffer size. (Proposed DEC-223.)**
  - **The Project Lead's reasoning:** a node that cannot assemble a block's worth of transactions cannot take part in the network properly. FR45's fill trigger (a) needs a mempool at least as large as the fill threshold of `block_size_limit`.
  - **What this resolves.** At 64 KiB and above, the mempool's two asserts (`≥ MAX_BLOCK_SIZE`, `≤ u16::MAX`) contradicted each other. The `u32` index removes the second one.
  - **Cost:** `Option<IndexEntry>` 24 → 32 B (measured), +1 KB at `MAX_ENTRIES = 128`, plus 2 B. The reference build's mempool is 20 160 + 128 × 32 ≈ 24.3 KB instead of 23.3 KB.
  - **The rejected alternative (the original proposal):** `COMPACT_BYTES ≥ MAX_TRANSACTION_SIZE` with the `u16` index (0 B). It would let a large-tier node hold less than a block, and fill trigger (a) would never fire there.
  - **The transaction-size rule (AC11)** keeps FR33's termination argument exact: a valid transaction fits a block, a block fits the mempool, so draining the mempool always makes room. The bound is the chain's `block_size_limit` (consensus-consistent), not the build's buffer.
  - **`MAX_TRANSACTION_SIZE`** (`min(33 157, MAX_PAYLOAD_SIZE − 2)`) stays only to size `ComplexTransaction` (AC2): −2 B on the reference tier, about 32 KB less on the 65536 tier. It is not a validity rule.
  - **Checks:**
    - **§0:** +1 KB RAM, with a stated consumer (large tiers; the PL's participation argument).
    - **§0.1 rule 1:** FR56's mempool ≥ block rule is kept as ratified.
  - **KB:**
    - PRD FR56 and FR33 keep "≥ `MAX_BLOCK_SIZE`" (the wording is now exact);
    - FR14 gains the AC11 rule (owner 7.3);
    - architecture `:584`, `:736` (the index entry size);
    - system constraints §3 (the mempool RAM row).

- **D5 — RATIFIED (Project Lead, 2026-11-10, option (b), for simplicity): the RAM-side block length (`BlockEntry.len`, `Rank.len`) is a plain `u32` on every tier, with no tier-selected alias. (Proposed DEC-224.)**
  - **The cost, accepted:** `BlockEntry` 76 → 80 B. The 2-byte `len` used the tail padding of 74 B of fields at align 4 (`blocks.rs:129-137`). That is +4 B × 600 entries = **+2.4 KB static RAM on the RP2040**, for a length that never exceeds 2016 there.
  - **What it buys:** no alias in chain-types, one `BlockEntry` layout and one pin value on every tier, and lossless `as u32` casts instead of checked conversions.
  - **The rejected recommendation (a):** a tier-selected `BlockLength` (`u16` on 2016, `u32` on 65536), at 0 B on the reference tier.
  - **Checks:**
    - **§0:** +2.4 KB RAM accepted by the Project Lead for code simplicity (§0 weighs RAM and code; recorded).
    - **§0.1:** none touched.
  - **KB:** architecture §7.1 (the `BlockEntry` size); system constraints §3 (the block-table RAM row).

- **D6 — RATIFIED (Project Lead, 2026-11-10). A block above the build's capacity is a local refusal, and a build never locks a chain whose `block_size_limit` exceeds its capacity. DEC-105's pre-lock fallback stays `MAX_BLOCK_SIZE`, but its rationale changes from "the structural ceiling every node shares" to "this build's capacity". (Proposed DEC-225; amends DEC-105.)**
  - **Why.** Once the capacity is per-build, two builds disagree on the largest block they can hold. That disagreement must never become evidence; FR10 forbids reporting invalidity a block does not have.
    - The bridge's `BlockView::from_bytes` already refuses above the build's capacity (`InputTooLarge`) before `receive_block`, so it never becomes evidence.
    - Acceptance (AC3) refuses a chain declaring more than the build holds, so a locked node only ever judges sizes it can hold.
    - `Tier1Failure::BlockTooLarge` keeps its meaning: larger than the locked chain's limit, which is exact evidence.
  - **Residual:** a pre-lock collecting node of a small build cannot see a large chain's large blocks. It cannot join that chain anyway, because acceptance refuses it. That is the intended outcome.
  - **Checks:**
    - **§0:** no code.
    - **§0.1 rule 1:** FR10's minimal response and DEC-105's "no block is judged without a limit" are kept.
  - **KB:** DEC-105, DEC-108; PRD FR56's accessor sentence; spec §6 kinds.

- **D7 — RATIFIED (Project Lead, 2026-11-10, option (d)): the storage control plane stores `max_block_size` as `u32` **without** a version bump (`CONTROL_PLANE_VERSION` stays 1). No system is deployed that could be stranded. The documented rollback is the existing destructive re-init. No migration code. (Proposed DEC-226.)**
  - **Why the field changes:** the `u16` field silently truncates above 65535 (`backend_rp2040.rs:504-506`), and every later boot would then be `Incompatible`. It must hold the 65536 tier (D2).
  - **Why no version bump (the Project Lead's ruling):** no device holds a chain or a release image (the node repo has no commits, and the firmware does not instantiate the blockchain), so there is no older reader to protect. Storage PRD `:255-258` says no migration guide is required for the MVP.
  - **What a stale record does anyway:** the CRC moves by 2 bytes, and the CRC check runs before the version check (`backend_memory.rs:193-201`, `backend_rp2040.rs:529-538`). So an old-layout record under the new firmware, or the reverse, loads as `ControlPlaneCorrupted`.
    - The node treats any load error as uninitialized, waits for `/I_…`, and `init` wipes identity, chain configuration and blocks (`moonblokz-node/src/main.rs:216`, storage `init` `backend_rp2040.rs:672-699`).
    - The behaviour equals a version bump's, without the bump.
    - **Operationally:** any initialized development board needs re-provisioning with `/I_…` after flashing.
  - **Residual:** the version byte no longer distinguishes the two layouts. That is acceptable only while nothing is deployed; the first release fixes the layout at version 1 (storage architecture `:718`'s rule applies from then on).
  - **Rejected alternatives:**
    - (a) a version bump to 2, the original recommendation;
    - (b) in-place migration code;
    - (c) keep `u16` and assert `MAX_BLOCK_SIZE ≤ 65535`, which would exclude the 65536 tier.
  - **KB:**
    - storage PRD `:194-195` (`max_block_size:u32`), FR13 / FR14;
    - storage algorithm §D1 `:220-221` and §D2 `:233` (version 1, the new layout);
    - storage architecture `:651`, `:670-677`;
    - storage concept `:177-180`;
    - storage implementation `:104`, `:118`, `:162`.

- **D8 — RATIFIED (Project Lead, 2026-11-10). Configuration IDs 3, 21 and 30 become width 4 (ID 4 stays `u16`, D3). `BuildLimits` gains `u32` capacities and `block_size_max` (`utxo_unspent_bits` stays `u16`). ID 3's ceiling moves from §6 kind 1 (universal) to kind 2 (build capacity); its floor (`> HEADER_SIZE`) stays universal. (Proposed DEC-227; amends DEC-099, DEC-104 and DEC-160's "u16".)**
  - **Why now.** The spec permits width changes before a chain exists, with three ratified precedents: the durations 8 → 4 B (`spec:178`), ID 4 1 → 2 B (check 1, `:363`), and ID 5 reassigned (DEC-109). After the first chain, widths are permanent (§4.5 rule 2).
  - **The cost:** 2 B more per declared parameter in the configuration content. `BuildLimits` grows from 6 to about 20 B, and it is held once in `ChainConfiguration` (about +14 B static RAM). The accessors narrow on read.
  - **Checks:**
    - **§0:** no RAM.
    - **§0.1 rule 1:** §4.5 is respected (before any chain).
  - **KB:**
    - spec §4.1 rows `:134` (ID 3), `:135` (ID 4), `:143` (ID 21), `:151` (ID 30);
    - §4.5 rule 4's table (`:220-224`; the "universal" row drops `MAX_BLOCK_SIZE`, the "capacity" row adds ID 3 and `block_size_max`);
    - §6 `:353`, `:357`, `:361`, `:367` (check 5 → `check_build_limit`), `:388`, `:390`, `:394`;
    - §12 (`block_size_max` 2016 on the reference build);
    - glossary `:35`;
    - DEC-160's "u16".

- **D9 — RATIFIED (Project Lead, 2026-11-10; clarified that `MAX_NODES` stays the build's sizing const generic, `BUILD_LIMITS.node_count_max = MAX_NODES` only reports it to the configuration, and validity reads the chain's `max_node_count`). The network's node cap becomes chain parameter ID 32 `max_node_count` (u32, literal-only, default 1000). Acceptance bounds it by the build's `MAX_NODES` (`BuildLimits::node_count_max`). A registration or balance block beyond it is exact evidence. ID 31 `grace_period_step_ms` is registered now as a data row, so the registry stays dense. (Proposed DEC-228; requested by the Project Lead, 2026-11-10.)**
  - **The problem.** The same class as D6, but worse.
    - `MAX_NODES` is a build constant, described as network-wide (system-constraints §1), and no rule enforces it.
    - A registration past it is accepted, and the node is silently not recorded (`api.rs:3920`, `node_info.rs:113`). One build is left in an inconsistent state: the watermark stops, the next registration expects the same id, and that node's blocks carry an unknown key.
    - Two builds with different `MAX_NODES` diverge on the same chain. That is a consensus split, not a refusal.
  - **The ruling follows the block-size pattern** (D6, D8):
    - the chain declares the cap;
    - every node judges a registration against the chain's value, identically;
    - a build that cannot hold the declared cap refuses the chain at acceptance (kind 2).
    - The silent guards disappear, because under an accepted chain no id can exceed the build.
  - **Width:** `u32`, because node ids are `u32` on the wire (registration, header creator, balance `max_node_id`).
  - **Default 1000** is the reference build's `MAX_NODES` (architecture §5, the footprint probe). A smaller build must be given a chain that declares less.
  - **ID 31 first.**
    - The registry is dense: `REGISTRY[i].id == i + 1` is const-asserted, and lookup is positional (Story 6.4 D6).
    - The spec already allocates ID 31 to `grace_period_step_ms` (8.5, DEC-203), so it is registered as a data row, as 6.4 D6 does for `mining_reward`. 8.5 adds the accessor.
    - **Alternative:** give ID 31 to `max_node_count` and move `grace_period_step_ms` to 32. That is allowed before any chain exists, but it renumbers a spec row and DEC-203's reference for no gain.
  - **Checks:**
    - **§0:** RAM 0; one parameter row, two checks, one validation rule; two guards removed.
    - **§0.1 rule 1:** FR6's "a block is valid or exact evidence identically on every node" is restored. DEC-108 / DEC-104's "build limits are caller-supplied" is kept.
    - **Rule 3:** the check reads the transaction and the configuration only.
  - **KB:**
    - spec §4.1 (rows 31 status, 32 new; next free 33), §4.5 rule 4 table (ID 32 a caller capacity), §6 checks 17 and 18 with kinds, §12 (`node_count_max` 1000);
    - PRD FR6 (the registration and balance-block bound), FR56 (accessor list), FR38's `MAX_NODES` mentions;
    - system-constraints §1 `:56`: `MAX_NODES` becomes "the build's node capacity; the network cap is chain parameter ID 32";
    - architecture §5 catalog;
    - operating model (a new invariant: registered ids `< max_node_count`).

## Tasks / Subtasks

- [x] **Task 1: KB ratification change (after D1–D9)** — `moonblokz-info`, own branch and PR (`kb/story-6-15-ratification`). A general-purpose subagent may do it; review the diff.
  - [x] 1.1 Decision register: DEC-220..228; O-038; amendment notes on DEC-099, DEC-104, DEC-105, DEC-108, DEC-160 and ADR-016's `output_index`.
  - [x] 1.2 Configuration specification: §4.1 rows for IDs 3, 21, 30 (`:134`, `:143`, `:151`; ID 4 `:135` unchanged), ID 31's built status and the new ID 32 row, "Next free ID: 33" (`:124`) (D9); §4.5 rule 4; §6 (check 5 → build limit, kinds, `:353`, `:357`, `:361`, `:388-394`); §12; `:737` (the control-plane field) and `:859`.
  - [x] 1.3 PRD: FR6 (the `max_node_count` bound on registrations and balance blocks, D9); FR14 (the AC11 transaction-size rule, owner 7.3); FR56 (mempool ≥ `MAX_BLOCK_SIZE` kept, its index `u32`; the accessor sentences; `max_node_count`); FR48 and FR58 (any width statements, `u32`); the `:62` decision note; a Provenance bullet; the FR-index digests.
  - [x] 1.4 ADR-016 `:14`; `moonblokz-blockchain-algorythm.md` `:219`, `:250`, `:381-392`, `:402`, `:470`; `moonblokz-blockchain-algorithm-summary.md` `:27`, `:39`, `:197`; architecture `:569`, `:574-590` (catalog row), `:584`, `:685-709`, `:781`, `:799`, `:803`, `:1040-1041`; the architecture §3.1 sketch's `SNAKE_CHAIN_LENGTH_MAX: usize` → `u32` (pre-existing drift).
  - [x] 1.5 System constraints: §1 (a `MAX_BLOCK_SIZE` tier row; `MAX_NODES` `:56` as the build capacity, D9), §3 `:123`, `:125`, §4 `:173-180`, `:194`, `:234`; glossary `:35`.
  - [x] 1.6 Storage docs per D7. Open-gaps register `:25`, `:44` if they cite the old widths. The radio doc note (AC8).
  - [x] 1.7 `epics.md`:
    - the 6.15 notes (D1–D8);
    - 6.6 (`late_count` width, D3);
    - 6.4 (refresh after 6.15; its AC1 table and line numbers; the `u16` counter keeps its own `SNAKE_CHAIN_LENGTH_MAX ≤ u16::MAX` guard, because 6.15 drops the `BUILD_LIMITS` one);
    - 7.1 (the UTXO input signature preimage covers the `u16` `output_index`);
    - 7.3 (AC11: reject a transaction larger than `block_size_limit − HEADER_SIZE − 2`);
    - 7.4 (the mempool's `u32` index, +1 KB RAM at 128 entries);
    - the deviation from the 6.15 epics AC (counts are tested with hand-built bytes, D2);
    - AR9 (`:48`);
    - a future-tier note referencing O-038.
- [x] **Task 2: Baseline.**
  - Run `cargo test --lib` and clippy in chain-types, configuration (+ encoder), storage, mempool, vote and blockchain, and record the counts.
  - Branch `story-6-15-protocol-sizing` off `main` in each touched repo. No worktree. Six code repos: land chain-types first, or stack the PRs; path-deps propagate immediately.
- [x] **Task 3: Tier features and forwarding (AC1).** The suites stay green on defaults.
- [x] **Task 4: Wire format (AC2).** Counts, `output_index`, the builder overflow, `MAX_TRANSACTION_SIZE`, the docs, the tests on both tiers. Then the downstream fixtures that build UTXO inputs (mempool tests, blockchain 6.8 tests).
- [x] **Task 5: Configuration (AC3).** Widths, `BuildLimits`, check 5's move, the lists, the encoder, the tests.
- [x] **Task 6: Blockchain (AC4).** `BUILD_LIMITS`, `BlockEntry.len` / `Rank.len` as `u32`, the accessors and `tier1_gate` types, the docs, the fixture contents (byte-identical rule).
- [x] **Task 7: Mempool (AC5) and vote (AC7).** The AC11 rule is only recorded (Task 1.3, 1.7, deferred-work).
- [x] **Task 8: Storage (AC6).** The field, the version, the tests, the rollback doc.
- [x] **Task 8b: The node cap (AC10, D9).**
  - Configuration: IDs 31 and 32, checks 17 and 18, `BuildLimits::node_count_max`, the encoder names.
  - Blockchain: `BUILD_LIMITS.node_count_max`, the evidence rule for registrations and balance blocks, the guard removal, the fixture rebase (`TEST_MAX_NODES` in every test configuration, in its own commit, before the rule).
  - The AC10 tests and N6.
- [x] **Task 9: Gates (AC9), footprint, negative checks N1–N5; deferred-work (AC8, the storage scripts); KB built status; `sprint-status.yaml`; draft PRs per repo.**

### Review Findings

Code review 2026-11-10 (Fable: Blind Hunter, Edge Case Hunter, Acceptance Auditor): 1 decision-needed, 15 patch, 1 defer, 13 dismissed. All resolved: the decision as (a), every patch applied (batch, Project Lead).

- [x] [Review][Decision] Mempool `entry_count: u8` caps a large tier at 255 transactions — `MAX_ENTRIES ≤ u8::MAX` (`moonblokz-mempool/src/lib.rs:114`, `:168`, `:736`). A 65536-tier block holds about 647 node transfers, so the mempool "holds a block" by bytes only; FR33 eviction starts on slot count while the buffer is under 40 % full. Options: (a) widen `entry_count` to `u16` and the assert to `u16::MAX` now (≈ +1 B, keeps D4's "a block's worth of transactions"); (b) defer to O-038 with the other large-tier limits. **Resolved (Project Lead, 2026-11-10): (a)** — `entry_count: u16`, `MAX_ENTRIES <= u16::MAX` as a compile-time assertion, a 300-entry test.
- [x] [Review][Patch] The FR3 floor pre-seed sets the watermark from an uncapped `max_node_id` before the cap rule sees the block [moonblokz-blockchain/src/api.rs:3360]
- [x] [Review][Patch] The node-cap rule fails open with no configuration held, and the removed `< MAX_NODES` guards then let the watermark pass the arrays: fall back to `MAX_NODES` [moonblokz-blockchain/src/api.rs:6630, :3952, :4120]
- [x] [Review][Patch] `a_transaction_is_stored_past_a_u16_offset` never stores an entry whose start exceeds 65 535 (34 × 1890 = 64 260); comment says 36, loop stops at 35 [moonblokz-mempool/src/lib.rs]
- [x] [Review][Patch] AC11's `deferred-work.md` entry is missing [_bmad-output/implementation-artifacts/deferred-work.md]
- [x] [Review][Patch] No const assert beside the storage `MAX_BLOCK_SIZE as u32` casts (AC6) [moonblokz-storage/src/backend_memory.rs, backend_rp2040.rs]
- [x] [Review][Patch] Mempool still pins `schnorr-crypto-bigint` instead of forwarding it with a default (AC1) [moonblokz-mempool/Cargo.toml]
- [x] [Review][Patch] KB vs code: architecture sketch `block_size_limit(&self) -> u16`, storage PRD "Implementation is pending", operating model I-37 lists the built checks 5 / 17–18 as exceptions [moonblokz-info, branch kb/story-6-15-ratification]
- [x] [Review][Patch] The `Blockchain` struct doc block (misplaced before a `const _` on `main`) now documents `UTXO_BITFIELD_WIDTH`; move it onto the struct [moonblokz-blockchain/src/api.rs:430-455]
- [x] [Review][Patch] Stale docs: `BuildLimits` / encoder "Four of §6's checks" (five, with `node_count_max`); `bounded` doc omits ID 32; the `W + H` sum and `snake_chain_tail_idx` comments still say `u16` capacity; `expect("a four-byte literal")` on the two-byte ID 4 literal; `SMALL_BLOCK_SIZE_LIMIT` doc ("far below the framing ceiling") and comment placement; `max_node_count` asserted under "// VM parameters."; storage architecture "if `MAX_BLOCK_SIZE` does not divide page size" [configuration/src/lib.rs:57, encoder lib.rs:48, blockchain api.rs:900, :1582, :13430, storage docs/architecture.md:667]
- [x] [Review][Patch] "Two builds never disagree on a verdict" overstates: a block above a smaller build's capacity is evidence on a larger build locked to a smaller chain limit and a local refusal on the smaller build — both refuse it, but the classification differs [moonblokz-blockchain/src/api.rs block_size_limit / receive_block docs]
- [x] [Review][Patch] Tighten weak tests: node-cap negative half (`!matches!`) and the Ready case's reason; configuration `is_err()` cases → specific `BoundViolation` / `BytecodeNotPermitted`; builder refusals leave payload and length unchanged [blockchain, configuration, chain-types tests]
- [x] [Review][Patch] No blockchain test spends an `output_index` ≥ 256: assert index 256 resolves unavailable, never output 0 [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] Encoder has no over-capacity / at-capacity test for IDs 3 and 32 [moonblokz-configuration/tools/config-encoder/src/lib.rs]
- [x] [Review][Patch] Node-cap equality case missing: a registration at `cap − 1` with `max_node_count == MAX_NODES` (the case that makes the guard removal safe) [moonblokz-blockchain/src/api.rs tests]
- [x] [Review][Patch] Acceptance "at the `u32` extremes" (epics AC) has no content test near `u32::MAX`; README `--no-default-features` commands now need a tier [moonblokz-configuration/src/tests.rs, moonblokz-storage/README.md:63-76]
- [x] [Review][Defer] ID 31 `grace_period_step_ms` accepts 0 in both forms (no `check_bound` floor) [moonblokz-configuration/src/lib.rs] — deferred: the bound belongs to its consumer, Story 8.5

## What does not exist (do not assume it)

- **No block-size feature or tier.** `chain-types` has only the three `schnorr-*` features (`Cargo.toml:16-19`).
- **No `block_size_max` or `node_count_max` in `BuildLimits`, and no `MAX_TRANSACTION_SIZE`.**
- **No chain-level node cap.** `MAX_NODES` is only a const generic, and the registry has no IDs 31 or 32 (`PARAMETER_COUNT` = 30).
- **No migration code** anywhere (storage, node, blockchain); the only version byte is `CONTROL_PLANE_VERSION = 1`, and it stays 1 (D7).
- **No blockchain in the firmware.** `moonblokz-node`'s `core1_task` is a placeholder, and the repo has no commits (do not commit there).
- **No emit path** (`emit_scratch.rs`, `creator.rs` and `approval.rs` are placeholders): nothing reads `block_size_limit` for creation yet.
- **No radio dependency** on chain-types: radio-lib and the simulator are independent of the block size.
- **ID 5 / ID 10 are not this story's.** The code still has ID 5 = `max_aggregated_signatures`; Story 6.4 changes it.

## Dev Notes

### Existing code to reuse

- **The exclusive-feature guard:** `chain-types/src/lib.rs:9-26`, `moonblokz-crypto-lib/src/lib.rs:93-136`, `radio-lib/src/lib.rs:87-107`.
- **Configuration:**
  - `check_build_limit` `:1705` and the absent-default loop `:1553-1557` (ID 3 then needs no new code);
  - `ceiling_fits` `:146`;
  - `narrow_u32` `:1422`.
- **Storage:** the version-bump test template `backend_memory.rs:474`.
- **chain-types:** `content_length` `block.rs:266-290`, `payload_content_len` (`transaction.rs:837-851`, `balance.rs:29-39`).

### Pitfalls

- **Every hand-encoded configuration byte string** (AC4 list) has a width byte. Missing one gives `WidthMismatch` far from the cause. Grep for `0x02, ` next to the identifiers 21 and 30 (`0x15`, `0x1E`) and 3.
- **Only the balance prefix grows** (6 → 8 B: the count, then `max_node_id` at `[4..8]`). The transaction prefix stays 2 B. Grep for `[2..6]`, `6 +`, `BALANCE_HEADER_SIZE`, `read_u32_le(…, 2)` in chain-types, blockchain and vote balance fixtures, and do not touch the transaction offsets.
- **The feature must reach every crate in one build.** A crate that names chain-types with default features while another disables them yields two tiers, and the guard fires. Check `cargo tree -e features` for the 65536 build.
- **Doc overclaims:** "the structural ceiling every node shares" (DEC-105), "compile-time block buffer width" as a protocol constant, "≤ 65535 guaranteed by the schema".

### Memory and binary size (system-constraints §0)

- **Reference tier:**
  - static RAM **about +2.4 KB**: `BlockEntry` 76 → 80 B × 600 (D5), plus about 14–16 B (`BuildLimits` held in `ChainConfiguration`, 6 → 20 B);
  - mempool (once Epic 7 holds it): +1 KB for the `u32` index (D4);
  - flash: an estimated +0.3–0.8 KB of code (measured in Task 9);
  - stack: `ComplexTransaction` −2 B, `BlockBuilder` +2 B; peaks unchanged;
  - wire: +2 B per balance block, +1 B per UTXO input, +2 B per declared ID 3 / 21 / 30 and +6 B for a declared ID 32 in configuration content.
  - The full table is in D3.
- **65536 tier:** `BlockEntry` 80 B (as on every tier); every block buffer is 64 KiB (compile and unit tests only; D2).

### Divergences found (report, do not resolve silently)

- **DEC-105's "structural ceiling every node shares"** stops holding (D6).
- **Radio `AddBlock` carries ≤ 2000 B, against `MAX_BLOCK_SIZE` 2016** (AC8, pre-existing).
- **The ComplexTransaction builder overflows `u8` counts silently** (AC2, fixed here).
- **The mempool asserts contradict each other at block sizes of 64 KiB or more** (D4: resolved by the `u32` index).
- **The storage scripts and CI pass a non-existent `schnorr` feature** (AC6, recorded).
- **The architecture §3.1 sketch says `SNAKE_CHAIN_LENGTH_MAX: usize`**; the code has `u32` (Task 1.4).
- **The configuration spec §4.5 rule 4 names ID 10 for `MAX_AGGREGATED_SIGNATURES`**; the code still has ID 5 (Story 6.4 resolves it).
- **Stale comments:** configuration `:859`, `:1506-1512`, `:513`; `staged_validation.rs:115`; `storage/docs/architecture.md:659`, `:664` (slot formula), `docs/prd.md:212`.

### Out of scope

- **MB-class tiers and their buffer and storage strategy** (O-038, D2).
- **Radio-lib fragmentation and the `AddBlock` limit** (AC8).
- **Changing any default value.**
- **IDs 5 and 10** (Story 6.4).
- **The DEC-195 evidence layout** (Story 6.6; `late_count` noted).

### Project Structure Notes

- **`moonblokz-chain-types`:** `Cargo.toml`, `src/lib.rs`, `src/block.rs`, `src/transaction.rs`, `src/balance.rs`, `docs/block-data-structure.md`, `README.md`.
- **`moonblokz-configuration`:** `src/lib.rs`, `src/tests.rs`, `tools/config-encoder/src/lib.rs`, `README.md` if it states widths.
- **`moonblokz-blockchain`:** `Cargo.toml`, `src/api.rs`, `src/blocks.rs`, `src/branch_value.rs`, `src/staged_validation.rs`, `src/intake.rs`, the placeholder docs.
- **`moonblokz-mempool`:** `Cargo.toml`, `src/lib.rs`. **`moonblokz-vote`:** `Cargo.toml`.
- **`moonblokz-storage`:** `src/lib.rs`, `src/backend_memory.rs`, `src/backend_rp2040.rs`, `src/conformance.rs`, `docs/`.
- **KB in `moonblokz-info`**, own PR.
- **Commits:** `feat(chain-types)!: …` (a breaking wire change), `feat(configuration)!: …`, `feat(storage)!: u32 control-plane block capacity`. One behaviour per commit, with the "Story 6.15 (ACn)." trailer and the Co-Authored-By line.

### References

- `_bmad-output/planning-artifacts/epics.md` Story 6.15 `:1739-1807`; AR9 `:48`; Story 6.4; Story 6.6.
- `moonblokz-info/moonblokz-configuration-specification.md`: §4.1 `:128-158`, §4.5 `:206-238`, §6 `:349-400`, §12 `:827-851`.
- `moonblokz-info/moonblokz-decision-register.md`: DEC-099 `:215`, DEC-104 `:220`, DEC-105 `:221`, DEC-108 `:224`, DEC-109 `:225`, DEC-136 `:189`, DEC-160 `:226`, DEC-195 `:160`, DEC-207 `:227`.
- `moonblokz-info/blockchain-adrs/ADR-016-sequence-indexed-utxo-input-model.md` `:14-20`.
- `moonblokz-info/moonblokz-system-constraints.md` §0, §0.1, §1, §4.
- `moonblokz-info/moonblokz-storage-prd.md` `:84-85`, `:194-199`, `:255-258`, FR13 / FR14.
- `moonblokz-info/moonblokz-storage-algorythm.md` §D1–§D5, §F1–§F2.
- `_bmad-output/implementation-artifacts/6-14-…md` (the fixture byte-identity rule, the footprint method); `6-8-…md` (the UTXO input vectors); `6-4-…md`.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`); a general-purpose subagent made the KB ratification change (Task 1, PR #69, reviewed).

### Debug Log References

- **Baseline (Task 2), `main`:** chain-types 83, configuration 65 + 1 doctest, config-encoder 24, storage 22 (memory backend), mempool 33, vote 58, blockchain 351 (436 s).
  - `cargo clippy --all-targets -D warnings` already failed on `main` in mempool (3 lib + 2 test) and storage (2 lib + 4 test), from rust 1.91 lints; recorded in deferred-work. The same set remains after 6.15; nothing new.
- **The fixture rebase broke as predicted, in three places:**
  - the test configuration block under `SMALL_BLOCK_SIZE_LIMIT = 200` grew past it (206 B with 4-byte widths, 212 B with the node cap) → 220;
  - `fr8_lock_is_arrival_order_independent` fingerprints the content's entry count (2 → 3);
  - `CFG_PAYLOAD_BUF` 16 → 32.
- **The 65536 tier on the storage memory backend overflows the 2 MB test-thread stack** (64 KiB block copies). The gate runs with `RUST_MIN_STACK=67108864`; O-038 owns the buffer strategy.
- **`config-encoder` encodes for the reference build only**, so a 70 000 window cannot be accepted there. The test proves instead that it frames in four bytes and is refused on capacity, not on width.

### Completion Notes List

- **AC1:**
  - `block-size-2016` (default) and `block-size-65536` in chain-types, exactly one enforced by `compile_error!`;
  - forwarded by configuration, storage, vote, mempool and blockchain, and pinned by config-encoder;
  - `MAX_BLOCK_SIZE ≤ u32::MAX` asserted.
- **AC2:**
  - balance prefix `count u32 ‖ max_node_id u32` (8 B), still 39 entries per reference block;
  - transaction count `u16` as a protocol bound (the builder refuses the 65 536th);
  - `output_index` `u16` (UTXO input 79 B);
  - the builders refuse the 256th input or output;
  - `MAX_TRANSACTION_SIZE` sizes `ComplexTransaction` (1892 B on the reference tier, 33 157 B on 65536);
  - two reference-sized tests are tier-aware or gated.
- **AC3:**
  - IDs 3, 21 and 30 are four bytes, with `u32` accessors;
  - `BuildLimits` gains `block_size_max`, with `u32` window and storage capacities (`utxo_unspent_bits` stays `u16`);
  - check 5 moved to `check_build_limit`, ID 3 is in both lists, and an absent ID 3 is measured by its default;
  - the `MAX_PAYLOAD_SIZE ≤ u16::MAX` assert kept;
  - stale comments fixed.
- **AC4:**
  - `BUILD_LIMITS` gains `block_size_max` and `node_count_max`, as `u32`;
  - `BlockEntry.len` and `Rank.len` are `u32` (`BlockEntry` 80 B, pin updated);
  - the block-size accessors and `tier1_gate` take `u32`;
  - DEC-105's fallback doc and the `BlockTooLarge` and `receive_block` docs state the local refusal;
  - fixtures declare four-byte `W` / `H` (byte-identical to the builder).
- **AC5:** the mempool keeps `COMPACT_BYTES ≥ MAX_BLOCK_SIZE` (renamed `COMPACT_BYTES_FITS_A_BLOCK`), with a `u32` index and `byte_usage`. A new test stores a transaction past offset 65 535; the eviction test sized for 2016 B is gated to that tier.
- **AC6:** the control-plane field is `u32` (139..143, entry 2163 B) and `CONTROL_PLANE_VERSION` stays 1. A two-byte-layout record loads as `ControlPlaneCorrupted` (new test). The rp2040 guard names the tier, and the 65536 + rp2040 build fails to compile, as intended. Storage docs record the rollback.
- **AC7:** vote needed only the Cargo forwarding; 58 tests on both tiers.
- **AC8 and AC11:** recorded — the radio `AddBlock` ≤ 2000 B in deferred-work and the radio KB doc; the transaction-size rule in the epics 7.3 note and PRD FR14.
- **AC10:**
  - IDs 31 (data row) and 32 `max_node_count` (u32, L, default 1000), with checks 17 / 18 and `node_count_max`;
  - in the blockchain, `NodeCountExceeded` on a registration or balance block at or above the cap, in every projection; the two silent `< MAX_NODES` guards are removed;
  - fixtures declare `max_node_count = 16`, in their own commit before the rule.
- **Tests (final):**
  - chain-types 87 (85 on 65536);
  - configuration 68 + 1 doctest (68 on 65536);
  - config-encoder 24;
  - storage 23 memory, 31 rp2040, 23 on 65536 (`RUST_MIN_STACK`);
  - mempool 33 (32 on 65536; after the review the u8 entry-count panic test was replaced by a 300-entry test);
  - vote 58 (58 on 65536);
  - blockchain 354, then 355 after the code review;
  - blockchain at 65536: `cargo build --lib --tests` and clippy clean.
- **Gates:** clippy `-D warnings` clean in chain-types, configuration, encoder, blockchain and vote (mempool and storage: only the pre-existing set); `cargo fmt --check` everywhere; Miri `init_` blockchain 6, mempool 3, vote 2.
- **Negative checks:** each made a test fail.
  - N1: balance count read as `u16`;
  - N2: `output_index` truncated to `u8`;
  - N3: the ID 3 ceiling in `check_bound`;
  - N4: `block_size_max` missing from `limits_are_expressible` (a new test pins it);
  - N5: the control-plane field written as `u16` — caught on the 65536 tier only, because 2016 reads back identically on the reference tier (recorded);
  - N6: the node-cap rule disabled, for registration and balance block separately.
- **Footprint** (`tools/footprint`, reference tier, against `main`; `story-6-15-review.footprint.json`):
  - flash +0.1 KiB;
  - static RAM +2.4 KiB (`BlockEntry` 76 → 80 B);
  - stack peaks unchanged: `receive_block` 11.7, `initialize_from_storage` 15.5, `process_genesis` 18.8, `on_tick` 1.0 KiB.

### File List

- `moonblokz-chain-types`: `Cargo.toml`, `README.md`, `docs/block-data-structure.md`, `src/lib.rs`, `src/block.rs`, `src/balance.rs`, `src/transaction.rs`, `src/chain_config.rs`
- `moonblokz-configuration`: `Cargo.toml`, `src/lib.rs`, `src/tests.rs`, `tools/config-encoder/Cargo.toml`, `tools/config-encoder/src/lib.rs`
- `moonblokz-blockchain`: `Cargo.toml`, `src/api.rs`, `src/available_utxo.rs`, `src/blocks.rs`, `src/branch_value.rs`, `src/intake.rs`, `src/staged_validation.rs`
- `moonblokz-storage`: `Cargo.toml`, `docs/architecture.md`, `docs/prd.md`, `src/backend_memory.rs`, `src/backend_rp2040.rs`, `src/conformance.rs`
- `moonblokz-mempool`: `Cargo.toml`, `src/lib.rs`
- `moonblokz-vote`: `Cargo.toml`
- `moonblokz-info` (PR #69): decision register, configuration specification, blockchain PRD and FR index, ADR-016, algorithm and algorithm summary, architecture, implementation, index, system constraints, glossary, operating model, storage PRD / algorithm / architecture / concept / implementation, radio algorithm
- `story-6-15-review.footprint.json`
- `_bmad-output/planning-artifacts/epics.md`; `_bmad-output/implementation-artifacts/deferred-work.md`, `sprint-status.yaml`, this story file

## Change Log

- 2026-11-10: Code review (Fable: Blind Hunter, Edge Case Hunter, Acceptance Auditor).
  - **Findings:** 1 decision-needed, 15 patch, 1 defer, 13 dismissed.
  - **Decision (a):** the mempool `entry_count` becomes `u16`.
  - **Patches** (all applied, Project Lead batch):
    - an over-cap FR3 floor balance block is evidence before it seeds the watermark;
    - the node cap falls back to `MAX_NODES` with no configuration held;
    - the mempool test stores an entry past offset 65 535, and the crypto backend is forwarded;
    - the storage `u32` cast is asserted, and the README commands name the tier;
    - the `Blockchain` doc block is moved back onto the struct, and stale docs and the verdict wording are fixed;
    - the tests are tightened (exact reasons, a wider-cap contrast, the `cap − 1` case, `output_index` 256, builder state, encoder IDs 3 / 32, the `u32` extremes);
    - three KB mismatches are fixed;
    - the AC11 deferred-work entry is added.
  - **Deferred:** the ID 31 zero floor → 8.5.
  - **Commits:** moonblokz-blockchain `a92c63d`, configuration `544c28e`, chain-types `24fe7a4`, storage `ddd276b`, mempool `c7789f8`, KB `7848ee7`.
  - **Final tests:** blockchain 355, configuration 68 + 1, encoder 24, chain-types 87, storage 23 / 31, mempool 33, vote 58; clippy, fmt and Miri `init_` clean.
  - Status → done.

- 2026-11-10: Implemented (dev-story).
  - **Changes:** block-size tier features; the balance count `u32` and `output_index` `u16`; configuration IDs 3, 21 and 30 at `u32`, with the `block_size_max` and `node_count_max` build limits; ID 31 data row and ID 32 `max_node_count`; the node-cap evidence rule; `BlockEntry` 80 B; the mempool `u32` index; the storage `u32` control-plane field without a version bump.
  - **Tests:** blockchain 354, configuration 68 + 1, chain-types 87, storage 23 / 31 (rp2040), mempool 33, vote 58, encoder 24; the 65536 tier as recorded; N1–N6 each caught.
  - **Footprint:** flash +0.1 KiB, static RAM +2.4 KiB, stacks unchanged.
  - **Draft PRs, merge in this order:** chain-types #5 → configuration #6 → storage #5 → mempool #3 → vote #7 → blockchain #32; KB moonblokz-info #69 (ratification + built status).
  - Status → review.

- 2026-11-10: D9 ratified by the Project Lead. All decisions are closed; the story is ready for dev-story (Task 1, the KB ratification change, first).
- 2026-11-10: D8 ratified by the Project Lead as proposed.
- 2026-11-10: D7 ratified by the Project Lead as option (d): the control-plane field becomes `u32` without a version bump (nothing is deployed). A stale-layout record loads as `Corrupted`, and the node re-initializes. AC6 and N5 follow.
- 2026-11-10: D6 accepted together with the naming (Project Lead): the build-side `BuildLimits` fields are `block_size_max` (was `max_block_size`) and `node_count_max` (was `max_nodes`), pairing with the chain parameters `block_size_limit` (ID 3) and `max_node_count` (ID 32) in the `snake_chain_length_max` pattern. The storage control plane's persisted `max_block_size` field keeps its name.
- 2026-11-10: D5 ratified by the Project Lead as option (b), for simplicity: `BlockEntry.len` and `Rank.len` are plain `u32` on every tier (`BlockEntry` 80 B, +2.4 KB static RAM on the reference build); no `BlockLength` alias. AC1, AC4, AC9 and the memory section follow.
- 2026-11-10: D4 ratified by the Project Lead, against the recommendation:
  - the mempool stays `≥ MAX_BLOCK_SIZE` ("a node that cannot hold a block's worth of transactions cannot take part properly"), with a `u32` index (+1 KB RAM at 128 entries, measured);
  - new AC11: a transaction that cannot fit into a block is invalid at intake (chain `block_size_limit`), recorded for Story 7.3;
  - AC5 rewritten; `MAX_TRANSACTION_SIZE` kept only for the `ComplexTransaction` buffer.
- 2026-11-10: D3 ratified by the Project Lead after a re-done audit and memory analysis:
  - balance-entry count `u32`;
  - transaction count `u16` as a protocol bound (65 535 per block);
  - `output_index` `u8` → `u16`;
  - ID 4 and `utxo_unspent_bits` stay `u16`;
  - the bitfield's role recorded, and O-038 now covers it.
  - AC2 rewritten; AC3–AC5, D4, D8, the memory section and the pitfalls follow.
  - The transaction payload, its offsets and the mempool fixtures no longer change. Reference-tier cost: about +15 B static RAM, +2 B per balance block, +1 B per UTXO input.
- 2026-11-10: D2 ratified by the Project Lead as recommended: tiers 2016 and 65536; MB-class tiers and their buffer strategy are O-038.
- 2026-11-10: D1 ratified by the Project Lead as option (a), size-tier features in `moonblokz-chain-types`.
- 2026-11-10: D1 option (b) corrected after a rustc 1.91.1 check: const generics are feasible on stable with workarounds (full `[u8; N]` buffers, an extra parameter for `MAX_BALANCE_ENTRIES`, `StorageTrait<N>`). Only derived array lengths need `generic_const_exprs`. The recommendation (a) stands, on cost and consumer grounds, not feasibility.
- 2026-11-10: D9 added at the Project Lead's request: the network's node cap becomes chain parameter ID 32 `max_node_count` (u32, literal-only, default 1000). Acceptance bounds it by `BuildLimits::max_nodes = MAX_NODES` (check 18). A registration or balance block beyond it is exact evidence, replacing the silent `< MAX_NODES` guards. ID 31 `grace_period_step_ms` is registered as a data row to keep the registry dense. Added AC10, Task 8b, N6 and the KB items; `CFG_PAYLOAD_BUF` → 32.
- 2026-11-10: Checklist validation by a fresh-context validator (1 blocker, 7 major, 6 minor; D1's feature unification verified across every crate). Applied:
  - the `config-encoder` tier pin (blocker), and the AC9 rule against `--workspace` at 65536;
  - the corrected payload prefixes: transaction 2 → 4 B; balance 6 → 8 B with `max_node_id` at `[4..8]`;
  - the counts tested with hand-built bytes, because no shipped tier exceeds `u16` (D2, and the epics deviation);
  - no UTXO input signing exists (Story 7.1);
  - `CFG_PAYLOAD_BUF` 16 → 24;
  - the `MAX_PAYLOAD_SIZE ≤ u16::MAX` assert kept;
  - the mempool tier-aware test constants and fixtures;
  - a v1-layout record loads as `Corrupted` (the CRC runs first);
  - the missed blockchain, configuration and encoder sites;
  - the 6.4 counter-guard hand-over;
  - D3's §0 tension and its "permanent once a chain exists" argument, stated plainly;
  - AC9's blockchain run at 65536 dropped (the test backends are too small);
  - the DEC-195 `m` and radio messages recorded as bounded;
  - corrected line references.
- 2026-11-10: Story created (create-story). D1–D8 proposed for Project Lead ratification (proposed DEC-220..227, O-038); status → ready-for-dev. Research covered the chain-types wire format and the vote / mempool use, the storage crate and the node firmware, and the configuration and blockchain sizing with the KB rows. Ultimate context engine analysis completed - comprehensive developer guide created.
