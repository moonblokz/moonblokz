//! What has to hold for a build of the board, checked while it is built. Apart
//! from the profile, which a program on the computer uses too (`tools/bench/parity`).

use moonblokz_chain_types::MAX_BLOCK_SIZE;
use moonblokz_radio_lib::RADIO_MAX_MESSAGE_SIZE;

use crate::profile::{MAX_BLOCKS, NodeStorage};

// `memory.x` compares it with the region: only the linker knows both.
core::arch::global_asm!(
    ".global __storage_size_needed",
    ".equ __storage_size_needed, {}",
    const NodeStorage::region_size(MAX_BLOCKS),
);
// A block travels in one message, behind 13 bytes: type, sender, sequence, checksum.
const _: () = assert!(MAX_BLOCK_SIZE <= RADIO_MAX_MESSAGE_SIZE - 13);
