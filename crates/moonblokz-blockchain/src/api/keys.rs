//! The registered public keys, read from the stored chain (FR34, Story 11.8,
//! DEC-676). No key is held in RAM: a node's seed source, the block whose slot
//! `NodeInfoState` keeps, is the balance block that last listed the node or the
//! block with its registration, and either one contains the key.
//!
//! A read can fail, so every answer tells "no known key" from "could not be
//! read". The second is the node's own fault: it never makes a block or a
//! transaction trusted, and never counts as evidence against one.

use super::*;

pub(super) type Key = [u8; PUBLIC_KEY_SIZE];

/// The block the per-block step is applying, with its slot: judged before it is
/// saved, so the slot may still hold another block's bytes.
pub(super) type Applying<'a> = Option<(u32, &'a BlockView<'a>)>;

/// The first entry or registration of `view` that `wanted` accepts, by node and
/// key.
fn find_key<'b>(view: &BlockView<'b>, mut wanted: impl FnMut(u32, &[u8]) -> bool) -> Option<Key> {
    let mut found = None;
    let mut look = |node: u32, key: &[u8]| {
        let hit = wanted(node, key);
        if hit {
            found = key.try_into().ok();
        }
        hit
    };
    if let Some(payload) = view.balances() {
        payload
            .iter()
            .any(|info| look(info.owner(), info.public_key()));
    } else if let Some(txs) = view.transactions() {
        txs.iter().any(|tx| {
            tx.as_registration()
                .is_some_and(|reg| look(reg.new_node_id(), reg.new_public_key()))
        });
    }
    found
}

impl<
    Crypto: CryptoTrait,
    Storage: StorageTrait,
    Config: ChainConfigTrait,
    const MAX_NODES: usize,
    const SNAKE_CHAIN_LENGTH_MAX: u32,
    const MAX_BLOCKS: usize,
    const MAX_BRANCH_COUNT: usize,
    const AVAILABLE_UTXO_BYTES: usize,
    const MEMPOOL_COMPACT_BYTES: usize,
    const MEMPOOL_MAX_ENTRIES: usize,
>
    Blockchain<
        Crypto,
        Storage,
        Config,
        MAX_NODES,
        SNAKE_CHAIN_LENGTH_MAX,
        MAX_BLOCKS,
        MAX_BRANCH_COUNT,
        AVAILABLE_UTXO_BYTES,
        MEMPOOL_COMPACT_BYTES,
        MEMPOOL_MAX_ENTRIES,
    >
{
    /// The registered key of `node`: node #0's is the FR69 trust anchor, a
    /// construction input; any other is read from the node's seed source.
    /// `Ok(None)` for a node that is not seeded. `Err` when the source cannot
    /// be read or does not name the node, and when the horizon has released it
    /// (on a valid chain no current source is, DEC-517): a local fault.
    // Its own frame (DEC-136): the read buffer is gone before the caller
    // checks a signature with the key.
    #[inline(never)]
    pub(super) fn key_of(
        &self,
        node: u32,
        applying: Applying<'_>,
    ) -> Result<Option<Key>, ProcessingError> {
        if node == 0 {
            return Ok(Some(self.node_zero_public_key));
        }
        let Some(source) = self.node_info.seed_source_of(node) else {
            return Ok(None);
        };
        if source == SEED_SOURCE_RELEASED {
            return Err(ProcessingError::MissingSeedKey);
        }
        let of_node = |id: u32, _: &[u8]| id == node;
        let key = match applying {
            Some((idx, view)) if idx == source => find_key(view, of_node),
            _ => {
                let mut buf = [0u8; MAX_BLOCK_SIZE];
                self.view_retained(source, &mut buf)
                    .and_then(|view| find_key(&view, of_node))
            }
        };
        key.map(Some).ok_or(ProcessingError::StorageRead)
    }

    /// Whether a registered node holds `key` (FR6, I-24): every seed source is
    /// searched, one read each. Of the block being applied only the
    /// registrations already applied count, not the one under judgement. `Err`
    /// when a source could not be read, or was released, and no other one holds
    /// the key: never "not registered".
    // Its own frame (DEC-136), as `key_of`.
    #[inline(never)]
    pub(super) fn key_is_registered(
        &self,
        key: &[u8],
        applying: Applying<'_>,
    ) -> Result<bool, ProcessingError> {
        let own = applying.map_or(NONE_REF, |(slot, _)| slot);
        if let Some((slot, view)) = applying
            && find_key(view, |id, held| {
                held == key && self.node_info.seed_source_of(id) == Some(slot)
            })
            .is_some()
        {
            return Ok(true);
        }
        let mut fault = self
            .node_info
            .has_released_source()
            .then_some(ProcessingError::MissingSeedKey);
        // A guard (DEC-511): a source outside the table is not searched below.
        let lost =
            |idx| idx != SEED_SOURCE_RELEASED && idx != own && self.blocks.get(idx).is_none();
        if (0..MAX_NODES as u32).any(|node| self.node_info.seed_source_of(node).is_some_and(lost)) {
            fault = Some(ProcessingError::StorageRead);
        }
        let mut buf = [0u8; MAX_BLOCK_SIZE];
        for idx in (0..MAX_BLOCKS as u32).filter(|&idx| idx != own) {
            let holds_keys = self.blocks.get(idx).is_some_and(|entry| {
                matches!(
                    entry.payload_type(),
                    PAYLOAD_TYPE_BALANCE | PAYLOAD_TYPE_TRANSACTION
                )
            });
            if !holds_keys || !self.node_info.is_seed_source(idx) {
                continue;
            }
            match self.view_retained(idx, &mut buf) {
                Some(view) if find_key(&view, |_, held| held == key).is_some() => {
                    return Ok(true);
                }
                Some(_) => {}
                None => fault = Some(ProcessingError::StorageRead),
            }
        }
        fault.map_or(Ok(false), Err)
    }
}
