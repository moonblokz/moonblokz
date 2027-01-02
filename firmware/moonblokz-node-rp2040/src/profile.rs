//! The board's flash size and the chain's capacity profile, shared by the
//! node binary and the Story 12.3 timing bench (DEC-418), so the bench runs
//! exactly the production profile.

use moonblokz_chain_types::MAX_BLOCK_SIZE;
use moonblokz_radio_lib::RADIO_MAX_MESSAGE_SIZE;
use moonblokz_storage::MoonblokzStorage;

/// The RP2040 flash size, `__flash_size` in `memory.x`. The backend lays out its
/// slots from this and the start address of the storage region.
pub const FLASH_SIZE: usize = 2048 * 1024;
pub type NodeStorage = MoonblokzStorage<FLASH_SIZE>;

// The capacity profile per scheme (DEC-254, DEC-678), chosen from measured
// values: 264 KB hold the blockchain, both stacks and the linked radio, which
// is built with an optimisation level of its own (DEC-711). With
// 1 000 nodes a build of every scheme joins a chain with the default
// `max_node_count` (DEC-712). Keep in step with the footprint probe's
// `PROFILE_MAX_NODES`.
pub const MAX_NODES: usize = 1000;
/// The window capacity (DEC-551) and the block table (DEC-560): the default
/// window `W = 504`, and `W + 3·H` at the default `H = 50`, so a rival branch
/// of `2·H` blocks fits beside the active chain and its horizon. The storage
/// region holds exactly these 654 slots.
pub const SNAKE_CHAIN_LENGTH_MAX: u32 = 504;
pub const MAX_BLOCKS: usize = 654;
// `memory.x` compares it with the region: only the linker knows both.
core::arch::global_asm!(
    ".global __storage_size_needed",
    ".equ __storage_size_needed, {}",
    const NodeStorage::region_size(MAX_BLOCKS),
);
// A block travels in one message, behind 13 bytes: type, sender, sequence, checksum.
const _: () = assert!(MAX_BLOCK_SIZE <= RADIO_MAX_MESSAGE_SIZE - 13);
pub const MAX_BRANCH_COUNT: usize = 40;
/// The available-UTXO bitfield in bytes (DEC-318): 32 UTXO outputs per block,
/// the chain default `max_block_utxo_output`. A chain declaring more is refused.
pub const AVAILABLE_UTXO_BYTES: usize = 4;
/// The mempool (Story 7.3, DEC-351): a 20 160 B compacted buffer and 128
/// index entries — system-constraints §1's `MEMPOOL_COMPACT_BYTES` /
/// `MEMPOOL_MAX_ENTRIES`, inside its 24 883 B reservation.
pub const MEMPOOL_COMPACT_BYTES: usize = 20_160;
pub const MEMPOOL_MAX_ENTRIES: usize = 128;
