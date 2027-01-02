//! MoonBlokz node runtime: boots the blockchain and drives it on embassy.
//!
//! Hardware-independent (DEC-288): the board binary chooses the crypto and
//! storage backends, the capacity profile, the cores and the stacks, loads the
//! signing key from storage (a backend-inherent call no generic code can name,
//! DEC-267), and wraps [`run`] in its own `#[embassy_executor::task]`. The radio
//! simulator wraps the same function in its own task pool (Story 11.5).

#![no_std]
#![forbid(unsafe_code)]

use core::mem::MaybeUninit;

use embassy_futures::select::{Either3, select3};
use embassy_sync::blocking_mutex::raw::RawMutex;
use embassy_sync::channel::Receiver;
use embassy_time::{Instant, Timer};
use moonblokz_blockchain::api::RestartRejectReason;
use moonblokz_blockchain::{Blockchain, GenesisRejectReason, InitOutcome, NextCall};
use moonblokz_configuration::ChainConfiguration;
use moonblokz_crypto::{CryptoTrait, PRIVATE_KEY_SIZE, PUBLIC_KEY_SIZE};
use moonblokz_radio_lib::{RadioCommunicationManager, ReceiveMessageError};
use moonblokz_storage::StorageTrait;

mod bridge;
mod parameters;

use bridge::{Bridge, now_ms};
pub use parameters::RadioParameters;

/// The node-seed domain, see [`node_seed`].
const NODE_SEED_DOMAIN: &[u8] = b"MoonBlokz/node-seed/v1";

/// A production node's construction seed from its private key and 32 bytes of
/// the board's entropy (DEC-377): `SHA-256("MoonBlokz/node-seed/v1" ‖ key ‖
/// entropy)`. The key keeps the seed secret and per-node even where the
/// hardware source is weak; the entropy makes it fresh at each boot.
///
/// The seed is the board's to supply, through this runtime; the blockchain
/// only takes the 32 bytes and derives every sub-seed from them. Which entropy
/// is good is the hardware's question: the RP2040 board mixes its
/// ring-oscillator bits with the key through this function; a board with a
/// cryptographic TRNG may pass its output through it as well, or directly. The
/// board computes it where it loads the key, before the key goes into its
/// crypto backend (FR68). A simulator or a test passes a known seed to [`run`]
/// instead, which is what replays a run.
pub fn node_seed(private_key: &[u8; PRIVATE_KEY_SIZE], entropy: &[u8; 32]) -> [u8; 32] {
    let mut preimage = [0u8; NODE_SEED_DOMAIN.len() + PRIVATE_KEY_SIZE + 32];
    let (domain, rest) = preimage.split_at_mut(NODE_SEED_DOMAIN.len());
    domain.copy_from_slice(NODE_SEED_DOMAIN);
    rest[..PRIVATE_KEY_SIZE].copy_from_slice(private_key);
    rest[PRIVATE_KEY_SIZE..].copy_from_slice(entropy);
    moonblokz_chain_types::calculate_hash(&preimage)
}

/// The domain of a sub-seed, as the blockchain's (DEC-377).
const SUBSEED_DOMAIN: &[u8] = b"MoonBlokz/subseed/v1";
const RADIO_LABEL: &[u8] = b"radio";

/// The seed of the radio's random delays from the node seed: the first 8 bytes,
/// little-endian, of `SHA-256("MoonBlokz/subseed/v1" ‖ node seed ‖ "radio")`
/// (DEC-732). The node seed itself stays on the blockchain's core.
pub fn radio_seed(node_seed: &[u8; 32]) -> u64 {
    let mut preimage = [0u8; SUBSEED_DOMAIN.len() + 32 + RADIO_LABEL.len()];
    let (domain, rest) = preimage.split_at_mut(SUBSEED_DOMAIN.len());
    domain.copy_from_slice(SUBSEED_DOMAIN);
    rest[..32].copy_from_slice(node_seed);
    rest[32..].copy_from_slice(RADIO_LABEL);
    let [a, b, c, d, e, f, g, h, ..] = moonblokz_chain_types::calculate_hash(&preimage);
    u64::from_le_bytes([a, b, c, d, e, f, g, h])
}

/// A command from the node's local interface (architecture §1.4 `local_api`).
pub enum LocalCommand {
    /// Found the chain on node #0 (FR54, DEC-292). Honored only when this node
    /// is node #0 and booted on empty storage.
    Genesis {
        /// `initial_total_network_currency`.
        currency: u64,
    },
}

/// Boots the blockchain and serves it forever.
///
/// Constructs the `Blockchain` in place, restores it with
/// `initialize_from_storage`, then serves the blockchain's `NextCall` deadline
/// (`on_tick`), a local command and the radio, in this order when several are
/// ready (DEC-721): deadlines are few, so they cannot keep the others waiting.
/// Each round gives the other tasks of the core a turn.
///
/// `radio` may be a manager that was not started, because no radio answered: that
/// is logged once as an error and the node goes on without it. `parameters`
/// carries the chain's radio parameters to the radio.
///
/// After every blockchain call that can change its state (the boot outcome logged
/// first) it calls `after_call` with whether the node is Ready: the board's watchdog settles its boot-loop
/// counter on the first call and bounds a stalled call by the phase (DEC-322,
/// DEC-431, DEC-432).
///
/// **Placement (DEC-290).** The `Blockchain` is a local of this function and
/// stays alive across its suspend points, so it is a field of this future, and
/// through the caller's `#[embassy_executor::task]` it lives in that task's
/// static `TaskStorage`, not on a stack. `crypto` and `storage` are taken by
/// value; the board lends its storage as `&mut`, so the backend itself stays in
/// the board's task once (DEC-297), and measures what the copies cost (Story
/// 12.1 AC7).
#[allow(clippy::too_many_arguments)]
pub async fn run<
    C: CryptoTrait,
    S: StorageTrait,
    M: RawMutex,
    const Q: usize,
    const MAX_NODES: usize,
    const SNAKE_CHAIN_LENGTH_MAX: u32,
    const MAX_BLOCKS: usize,
    const MAX_BRANCH_COUNT: usize,
    const AVAILABLE_UTXO_BYTES: usize,
    const MEMPOOL_COMPACT_BYTES: usize,
    const MEMPOOL_MAX_ENTRIES: usize,
>(
    crypto: C,
    storage: S,
    local_node_id: u32,
    node_zero_public_key: [u8; PUBLIC_KEY_SIZE],
    seed: [u8; 32],
    genesis_chain_config: &'static [u8],
    commands: Receiver<'_, M, LocalCommand, Q>,
    radio: &RadioCommunicationManager,
    parameters: RadioParameters,
    after_call: fn(bool),
) -> ! {
    type Chain<
        C,
        S,
        const N: usize,
        const W: u32,
        const B: usize,
        const R: usize,
        const U: usize,
        const MB: usize,
        const ME: usize,
    > = Blockchain<C, S, ChainConfiguration<RadioParameters>, N, W, B, R, U, MB, ME>;

    let mut slot: MaybeUninit<
        Chain<
            C,
            S,
            MAX_NODES,
            SNAKE_CHAIN_LENGTH_MAX,
            MAX_BLOCKS,
            MAX_BRANCH_COUNT,
            AVAILABLE_UTXO_BYTES,
            MEMPOOL_COMPACT_BYTES,
            MEMPOOL_MAX_ENTRIES,
        >,
    > = MaybeUninit::uninit();
    let chain_config = ChainConfiguration::new(
        parameters,
        Chain::<
            C,
            S,
            MAX_NODES,
            SNAKE_CHAIN_LENGTH_MAX,
            MAX_BLOCKS,
            MAX_BRANCH_COUNT,
            AVAILABLE_UTXO_BYTES,
            MEMPOOL_COMPACT_BYTES,
            MEMPOOL_MAX_ENTRIES,
        >::BUILD_LIMITS,
    );
    let bc = Blockchain::init(
        &mut slot,
        crypto,
        storage,
        chain_config,
        local_node_id,
        node_zero_public_key,
        seed,
    );

    // LOAD-BEARING AWAIT — do not "clean up" this line. Keeping `slot` alive
    // across a suspend point is what makes it a field of this future, i.e. of
    // the caller's static `TaskStorage`, instead of a ~100 KB transient on the
    // poll stack. No compiler warning catches its removal (DEC-290; the
    // in-place initialization design, MoonBlokz part X/2).
    embassy_futures::yield_now().await;

    let mut node = Bridge::new(bc, radio);
    let (started_collecting, mut next) = node.restore();
    after_call(node.is_ready());
    // `StartedCollecting` is the only proof that durable storage is empty;
    // `process_genesis` itself checks only in-memory state (DEC-292).
    let may_found_chain = local_node_id == 0 && started_collecting;
    let mut radio_runs = true;

    loop {
        match next_event(&next, &commands, radio, radio_runs).await {
            Either3::First(()) => next = node.tick(),
            Either3::Second(LocalCommand::Genesis { currency }) => {
                if !may_found_chain {
                    log::warn!("genesis refused: not node #0 booted on empty storage");
                    continue;
                }
                // Genesis returns no `NextCall`; ask for the first one once
                // `found_chain`'s frame (the genesis blocks) is popped.
                if node.found_chain(currency, genesis_chain_config) {
                    next = node.tick();
                }
            }
            Either3::Third(Ok(())) => match node.serve_next() {
                Some(new) => next = new,
                None => continue,
            },
            Either3::Third(Err(ReceiveMessageError::NotInited)) => {
                log::error!("radio: not started; the node goes on without it");
                radio_runs = false;
                continue;
            }
        }
        after_call(node.is_ready());
    }
}

/// Gives the other tasks a turn and then waits for the deadline, a command or the
/// radio. One `await` in the loop: with a second one the compiler built `run`'s
/// future, the `Blockchain` in it, on the stack and copied it (Story 12.6);
/// `footprint.py` catches this.
///
/// An item of the radio is only announced here and stays in the queue, so none is
/// lost when something else is ready first, and none is held in `run`'s future.
async fn next_event<M: RawMutex, const Q: usize>(
    next: &NextCall,
    commands: &Receiver<'_, M, LocalCommand, Q>,
    radio: &RadioCommunicationManager,
    radio_runs: bool,
) -> Either3<(), LocalCommand, Result<(), ReceiveMessageError>> {
    embassy_futures::yield_now().await;
    let item_waits = async {
        if !radio_runs {
            core::future::pending::<()>().await;
        }
        radio.ready_to_receive().await
    };
    select3(wait_until(next), commands.receive(), item_waits).await
}

/// Logs the boot outcome. Out of line, so its formatting temporaries do not
/// widen `restore`'s frame, which stays under the whole FR3 pass.
#[inline(never)]
fn log_boot(outcome: &InitOutcome) {
    let InitOutcome::Rejected(reason) = outcome else {
        log::info!("boot: {}", init_outcome_name(outcome));
        return;
    };
    // The node cannot serve a chain. Usually the firmware does not match the
    // stored chain (anchor, signature scheme, block-size tier, or a `MAX_NODES`
    // below the chain's node cap), and flashing the matching build recovers it
    // without erasing anything (Story 12.1 DN1).
    let hint = match reason {
        RestartRejectReason::ControlPlaneUnreadable => {
            "the storage failed while reading; check the flash, or erase the flash and re-provision"
        }
        RestartRejectReason::ChainConfigUnusable | RestartRejectReason::NoUsableTree => {
            "the stored chain does not match this firmware: flash the matching build (erasing the flash loses the chain)"
        }
        RestartRejectReason::AlreadyInitialized => {
            "internal: the blockchain was already initialized"
        }
    };
    log::error!("boot: {}; {}", init_outcome_name(outcome), hint);
}

/// Resolves at the `NextCall` deadline; never resolves on `Idle`.
async fn wait_until(next: &NextCall) {
    match next {
        // A `Timer` is not ready at its first poll, so a deadline that has passed
        // would lose to a radio that always has a message.
        NextCall::At(at) if *at <= now_ms() => {}
        NextCall::At(at) => Timer::at(Instant::from_millis(*at)).await,
        NextCall::Idle => core::future::pending().await,
    }
}

// The outcome enums carry no `Debug` in production (§0), so they are named by
// hand; an added variant is a compile error here.
fn init_outcome_name(outcome: &InitOutcome) -> &'static str {
    match outcome {
        InitOutcome::StartedCollecting => "StartedCollecting",
        InitOutcome::ResumedReady => "ResumedReady",
        InitOutcome::ResumedCollecting => "ResumedCollecting",
        InitOutcome::Rejected(RestartRejectReason::ControlPlaneUnreadable) => {
            "Rejected(ControlPlaneUnreadable)"
        }
        InitOutcome::Rejected(RestartRejectReason::ChainConfigUnusable) => {
            "Rejected(ChainConfigUnusable)"
        }
        InitOutcome::Rejected(RestartRejectReason::NoUsableTree) => "Rejected(NoUsableTree)",
        InitOutcome::Rejected(RestartRejectReason::AlreadyInitialized) => {
            "Rejected(AlreadyInitialized)"
        }
    }
}

fn genesis_reject_name(reason: &GenesisRejectReason) -> &'static str {
    match reason {
        GenesisRejectReason::LocalNodeIdNotZero => "LocalNodeIdNotZero",
        GenesisRejectReason::StorageNotEmpty => "StorageNotEmpty",
        GenesisRejectReason::InitialChainConfigTooLarge => "InitialChainConfigTooLarge",
        GenesisRejectReason::InitialChainConfigRejected => "InitialChainConfigRejected",
        GenesisRejectReason::StorageSaveFailed => "StorageSaveFailed",
        GenesisRejectReason::StorageNotInitialized => "StorageNotInitialized",
        GenesisRejectReason::StorageRepairFailed => "StorageRepairFailed",
        GenesisRejectReason::GenesisBlockExceedsBlockSizeLimit => {
            "GenesisBlockExceedsBlockSizeLimit"
        }
        GenesisRejectReason::KeyMismatch => "KeyMismatch",
    }
}

#[cfg(test)]
mod tests;
