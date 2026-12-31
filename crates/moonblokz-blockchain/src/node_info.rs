//! `node_info.rs` — FR6, FR50, FR67, FR69.
//!
//! Struct-of-arrays per-node derived projection, indexed by `node_id`
//! (12 B a node with every signature scheme). A node's public key is not held:
//! its seed source, a stored block, contains it (`api/keys.rs`, DEC-676).
//! - `balances: [u64; MAX_NODES]` — per-node money balance (FR36)
//! - `seed_source_idx: [u32; MAX_NODES]` — FR50 per-node seed-source block-table
//!   index (`NONE_REF` = node not yet seeded in the current pass;
//!   `SEED_SOURCE_RELEASED` = seeded, source block released by the FR58
//!   horizon release)
//! - `max_known_node_id: u32` — FR34 registration-sequence watermark
//!
//! **Scope.** Story 5.3 (FR3) introduced this substrate; Stories 6.0 and 6.3
//! keep it at the head on every path. With the vote engine and the block table
//! (`BlockEntry`, the block-navigation-and-UTXO cache) it is the whole FR34
//! projection set — audited by Story 7.1 (DEC-303). FR34's sixth projection,
//! the per-node `seed_source_sequence`, is realised as `seed_source_idx`, a
//! block-table index whose sequence `BlockEntry::sequence` gives in O(1), as
//! FR34 permits; Story 9.3 keeps the index form (DEC-516): the FR50 seed key
//! `(seed sequence, node_id)` reads the sequence through it. The FR37
//! accumulated-vote registry is **owned by the `moonblokz-vote` crate**
//! (`VoteEngine`, held separately on `Blockchain`), indexed by the same
//! `node_id` — it is deliberately *not* duplicated here.

use crate::blocks::NONE_REF;

/// `seed_source_idx` value of a node that **is** seeded but whose seed-source
/// block the FR58 horizon release freed (Stories 9.1, 6.14). Distinct from
/// `NONE_REF` (unseeded), so `is_seeded` still counts the node, whose key can no
/// longer be read; never a table slot (`MAX_BLOCKS` is far below it), so it never
/// matches a reused slot. Story 9.3 keeps the index form (DEC-516): on a
/// valid chain a node's source is re-seeded before it drops (FR50 trigger
/// 1 lists every node a dropping source names, DEC-517), so a horizon
/// release of a node's current source is a local inconsistency only, which
/// the FR50 generator refuses.
pub(crate) const SEED_SOURCE_RELEASED: u32 = NONE_REF - 1;

/// Per-node derived projection (SoA). See the module doc for the field roles
/// and the scope split (Stories 5.3, 7.1 and 9.3).
#[cfg_attr(test, derive(PartialEq, Eq))]
pub(crate) struct NodeInfoState<const MAX_NODES: usize> {
    balances: [u64; MAX_NODES],
    seed_source_idx: [u32; MAX_NODES],
    max_known_node_id: u32,
}

impl<const MAX_NODES: usize> NodeInfoState<MAX_NODES> {
    /// Constructs the empty baseline in place, inside caller-provided
    /// storage, mirroring `Blockchain::init` / `VoteEngine::init`: the arrays
    /// are filled with `write_bytes` (memset) straight at their final address,
    /// so a `MAX_NODES`-scaled value is **never materialized on the stack**
    /// (the Epic-4-retro §8 RAM watch-item for this SoA).
    ///
    /// Safe to call: the `&mut MaybeUninit<Self>` guarantees a valid,
    /// exclusive destination, and the `&mut Self` is only handed out once
    /// every field has been written.
    pub(crate) fn init(slot: &mut core::mem::MaybeUninit<Self>) -> &mut Self {
        let p = slot.as_mut_ptr();
        // SAFETY: `p` is derived from a live `&mut MaybeUninit<Self>`, so it
        // is non-null, aligned, valid for writes of `Self` and not aliased.
        // Every field is written below; none is read before its write.
        unsafe {
            let balances_ptr = (&raw mut (*p).balances).cast::<u64>();
            balances_ptr.write_bytes(0u8, MAX_NODES);

            // `seed_source_idx` sentinel is `NONE_REF == u32::MAX == 0xFFFF_FFFF`
            // → a `0xFF` byte-fill yields `u32::MAX` in every element.
            let seed_ptr = (&raw mut (*p).seed_source_idx).cast::<u32>();
            seed_ptr.write_bytes(0xFFu8, MAX_NODES);

            (&raw mut (*p).max_known_node_id).write(0);
        }
        // SAFETY: every field of `Self` was written above.
        unsafe { slot.assume_init_mut() }
    }

    /// The by-value constructor, kept as the **executable specification** of
    /// [`Self::init`]: a struct literal the language forces to be exhaustive.
    /// Test-only — never a production code path.
    #[cfg(test)]
    pub(crate) fn new() -> Self {
        Self {
            balances: [0u64; MAX_NODES],
            seed_source_idx: [NONE_REF; MAX_NODES],
            max_known_node_id: 0,
        }
    }

    /// Resets to the empty baseline in place (no stack temporary), for the
    /// FR3 "not resumable — clean working set on re-entry" guarantee (AC5).
    pub(crate) fn reset(&mut self) {
        for balance in self.balances.iter_mut() {
            *balance = 0;
        }
        for seed in self.seed_source_idx.iter_mut() {
            *seed = NONE_REF;
        }
        self.max_known_node_id = 0;
    }

    /// Seeds a node's derived state from a balance-block `NodeInfo` entry (FR50):
    /// balance, and the block-table index of the seeding block, which holds the
    /// public key.
    pub(crate) fn seed_node(&mut self, node_id: u32, balance: u64, seed_idx: u32) {
        let Some(slot) = self.slot(node_id) else {
            return;
        };
        self.balances[slot] = balance;
        self.seed_source_idx[slot] = seed_idx;
    }

    /// Seeds a newly-registered node (FR50 registration-as-seed: balance 0).
    pub(crate) fn register_node(&mut self, node_id: u32, seed_idx: u32) {
        self.seed_node(node_id, 0, seed_idx);
    }

    /// `node_id`'s FR50 seed-source block-table index, or
    /// [`SEED_SOURCE_RELEASED`] once the horizon released it; `None` while the
    /// node is unseeded. Read by the ready-state intake's branch-independent-key
    /// test (Story 6.2 D6).
    pub(crate) fn seed_source_of(&self, node_id: u32) -> Option<u32> {
        self.slot(node_id)
            .map(|slot| self.seed_source_idx[slot])
            .filter(|&idx| idx != NONE_REF)
    }

    /// Whether `node_id` has been seeded in the current pass (FR3 pre-seed-zone
    /// discrimination, AC4).
    pub(crate) fn is_seeded(&self, node_id: u32) -> bool {
        self.slot(node_id)
            .is_some_and(|slot| self.seed_source_idx[slot] != NONE_REF)
    }

    /// Whether some node's FR50 seed source is the block at table slot
    /// `block_idx` — FR50 trigger 1's test, which classifies the tail drop
    /// `Balance` (Story 9.1; trigger 2 is [`crate::api`]'s spacing).
    /// O(`MAX_NODES`), bounded. Neither sentinel (`NONE_REF`,
    /// [`SEED_SOURCE_RELEASED`]) ever matches.
    pub(crate) fn is_seed_source(&self, block_idx: u32) -> bool {
        block_idx < SEED_SOURCE_RELEASED && self.seed_source_idx.contains(&block_idx)
    }

    /// Whether the seed source of some node was released: its key cannot be read.
    pub(crate) fn has_released_source(&self) -> bool {
        self.seed_source_idx.contains(&SEED_SOURCE_RELEASED)
    }

    /// The snake-chain tail release freed table slot `block_idx` (Story 9.1):
    /// every node seeded from it keeps being seeded, but no longer names the
    /// slot, which the next admission reuses — otherwise the unrelated block
    /// landing there would classify as a seed source. O(`MAX_NODES`).
    pub(crate) fn release_seed_source(&mut self, block_idx: u32) {
        for seed in self.seed_source_idx.iter_mut() {
            if *seed == block_idx {
                *seed = SEED_SOURCE_RELEASED;
            }
        }
    }

    /// Clears a node's slot back to the unseeded baseline — the exact inverse
    /// of [`Self::register_node`] on a bounded roster, where the registered
    /// slot `watermark + 1` was empty by construction (Story 6.0 D1).
    pub(crate) fn clear_node(&mut self, node_id: u32) {
        if let Some(slot) = self.slot(node_id) {
            self.balances[slot] = 0;
            self.seed_source_idx[slot] = NONE_REF;
        }
    }

    /// Points a seeded node's FR50 seed source at the block at `seed_idx` (a
    /// balance block listing it, Story 6.0 D9). No-op for an unseeded node.
    pub(crate) fn move_seed_source(&mut self, node_id: u32, seed_idx: u32) {
        if let Some(slot) = self.slot(node_id)
            && self.seed_source_idx[slot] != NONE_REF
        {
            self.seed_source_idx[slot] = seed_idx;
        }
    }

    /// Adds `amount` to a node's balance. The per-block step checks the sum
    /// first (`checked_add`, Story 6.0 D1), so the forward credit is exact;
    /// the arithmetic wraps so that the same primitive serves as the exact
    /// inverse of [`Self::debit`] in any order.
    pub(crate) fn credit(&mut self, node_id: u32, amount: u64) {
        if let Some(slot) = self.slot(node_id) {
            self.balances[slot] = self.balances[slot].wrapping_add(amount);
        }
    }

    /// Subtracts `amount` from a node's balance. The forward debit is preceded
    /// by a sufficiency check; wrapping makes it the exact inverse of
    /// [`Self::credit`] in any order (Story 6.0 D1).
    pub(crate) fn debit(&mut self, node_id: u32, amount: u64) {
        if let Some(slot) = self.slot(node_id) {
            self.balances[slot] = self.balances[slot].wrapping_sub(amount);
        }
    }

    /// Story 7.6 (DEC-385): the sum of every balance, the balance half of the
    /// circulating currency. Every slot no node holds is 0 (`init`, `reset`,
    /// `clear_node`), so the whole array sums. A `u128`, so it cannot overflow
    /// (DEC-387).
    pub(crate) fn balance_total(&self) -> u128 {
        self.balances
            .iter()
            .map(|&balance| u128::from(balance))
            .sum()
    }

    /// Current derived balance of a node (`0` for an out-of-range / unseeded id).
    /// Read by the FR6 validation and the FR41 balance query.
    pub(crate) fn balance_of(&self, node_id: u32) -> u64 {
        self.slot(node_id).map_or(0, |slot| self.balances[slot])
    }

    /// FR34 registration-sequence watermark.
    /// Read surface for the FR6 registration-monotonicity validation (Story 5.4);
    /// exercised by the Story-5.3 watermark tests today.
    #[cfg_attr(not(test), allow(dead_code))]
    pub(crate) fn max_known_node_id(&self) -> u32 {
        self.max_known_node_id
    }

    /// Sets the FR34 watermark (FR3 initialization from the earliest balance
    /// block's `max_node_id`, or per-registration increment).
    pub(crate) fn set_max_known_node_id(&mut self, value: u32) {
        self.max_known_node_id = value;
    }

    /// Bounds-checks `node_id` against `MAX_NODES`, returning the array slot.
    fn slot(&self, node_id: u32) -> Option<usize> {
        let slot = node_id as usize;
        (slot < MAX_NODES).then_some(slot)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Constructs a `NodeInfoState<16>` through the in-place path (the
    /// raw-pointer / `write_bytes` writes inside `init`). Crypto-free, so this
    /// is the tractable Miri target for that `unsafe` (schnorr-bigint under
    /// the Miri interpreter is impractically slow — the full FR3 tests are
    /// covered by the ordinary `cargo test` run instead).
    fn make() -> NodeInfoState<16> {
        let mut slot = core::mem::MaybeUninit::<NodeInfoState<16>>::uninit();
        NodeInfoState::init(&mut slot);
        // SAFETY: `init` returned, so every field of `slot` is initialized.
        unsafe { slot.assume_init() }
    }

    /// Exhaustive destructuring (no `..`): a new field is a compile error
    /// here until it is initialized and asserted. Never compare two values
    /// byte-for-byte for this — padding is uninitialized and Miri rejects it.
    #[test]
    fn init_sets_empty_baseline() {
        let mut slot = core::mem::MaybeUninit::<NodeInfoState<16>>::uninit();
        let ni = NodeInfoState::init(&mut slot);
        let NodeInfoState {
            balances,
            seed_source_idx,
            max_known_node_id,
        } = &*ni;
        assert!(balances.iter().all(|&b| b == 0));
        assert!(seed_source_idx.iter().all(|&s| s == NONE_REF));
        assert_eq!(*max_known_node_id, 0);

        let ni = make();
        assert_eq!(ni.max_known_node_id(), 0);
        assert!(
            !ni.is_seeded(0),
            "seed_source sentinel is NONE_REF (unseeded)"
        );
        assert!(!ni.is_seeded(15));
        assert_eq!(ni.balance_of(7), 0);
    }

    /// `init` must produce exactly what the by-value specification `new()`
    /// produces; both sides destructured exhaustively (no `..`).
    #[test]
    fn init_is_equivalent_to_new() {
        let mut slot = core::mem::MaybeUninit::<NodeInfoState<16>>::uninit();
        let built = NodeInfoState::init(&mut slot);
        let spec = NodeInfoState::<16>::new();
        let NodeInfoState {
            balances,
            seed_source_idx,
            max_known_node_id,
        } = &*built;
        let NodeInfoState {
            balances: spec_balances,
            seed_source_idx: spec_seed_source_idx,
            max_known_node_id: spec_max_known_node_id,
        } = &spec;
        assert!(balances[..] == spec_balances[..]);
        assert!(seed_source_idx[..] == spec_seed_source_idx[..]);
        assert_eq!(max_known_node_id, spec_max_known_node_id);
    }

    #[test]
    fn seed_credit_debit_watermark_and_reset() {
        let mut ni = make();
        ni.seed_node(2, 100, 4);
        assert!(ni.is_seeded(2));
        assert_eq!(ni.balance_of(2), 100);
        ni.credit(2, 50);
        ni.debit(2, 30);
        assert_eq!(ni.balance_of(2), 120);
        // Credit and debit are each other's exact inverse, in either order.
        ni.credit(2, u64::MAX);
        ni.debit(2, u64::MAX);
        assert_eq!(ni.balance_of(2), 120);
        // Registration inverse and the D9 seed-source move.
        ni.move_seed_source(2, 9);
        assert!(ni.is_seed_source(9));
        ni.move_seed_source(3, 9); // unseeded: no-op
        assert!(!ni.is_seeded(3));
        ni.clear_node(2);
        assert!(!ni.is_seeded(2));
        assert_eq!(ni.balance_of(2), 0);
        ni.seed_node(2, 120, 4);
        ni.set_max_known_node_id(9);
        assert_eq!(ni.max_known_node_id(), 9);

        // AC5 clean-baseline reset.
        ni.reset();
        assert_eq!(ni.max_known_node_id(), 0);
        assert!(!ni.is_seeded(2));
        assert_eq!(ni.balance_of(2), 0);
    }

    #[test]
    fn out_of_range_node_id_is_ignored() {
        let mut ni = make();
        // node_id >= MAX_NODES (16) — every accessor is a bounds-checked no-op.
        ni.seed_node(999, 5, 0);
        ni.credit(999, 10);
        assert!(!ni.is_seeded(999));
        assert_eq!(ni.balance_of(999), 0);
    }
}
