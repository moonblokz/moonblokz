//! What the blockchain and the radio say to each other (FR66): each message of
//! the radio becomes at most one blockchain call, and each outcome becomes what
//! the radio is told and what is sent. All of the mapping is here. The matches
//! over the outcomes have no catch-all, so an added outcome does not compile.
//!
//! The runtime never waits for the radio (DEC-720): what finds a full queue is
//! dropped, counted and logged. The network gets over a lost message.
//!
//! The blockchain calls run out of line: what they keep on the stack, often a
//! block or a message, is popped when they return, instead of widening `run`'s
//! poll frame, which stays under every later call (Story 12.1 AC7).

use embassy_time::Instant;
use moonblokz_blockchain::{
    BlockQueryError, Blockchain, InitOutcome, LifecyclePhase, NextCall, REPLENISHMENT_SNAPSHOT_MAX,
    ReceiveBlockOutcome, ReceiveSupportOutcome, ReceiveTransactionOutcome,
    ReplenishmentRequestOutcome, StoredBlock, SupportMessage, SupportView, TickOutcome,
};
use moonblokz_chain_types::{BlockView, MAX_BLOCK_SIZE, TransactionView};
use moonblokz_configuration::ChainConfiguration;
use moonblokz_crypto::CryptoTrait;
use moonblokz_radio_lib::{
    IncomingMessageItem, MessageError, MessageProcessingResult, MessageType,
    RADIO_MAX_PACKET_COUNT, RADIO_PACKET_SIZE, RadioCommunicationManager, RadioMessage,
    SendMessageError, checksum,
};
use moonblokz_storage::StorageTrait;

use crate::{RadioParameters, genesis_reject_name, log_boot};

const ADD_BLOCK: u8 = MessageType::AddBlock as u8;
const ADD_TRANSACTION: u8 = MessageType::AddTransaction as u8;
const SUPPORT: u8 = MessageType::Support as u8;
const REQUEST_FULL_BLOCK: u8 = MessageType::RequestFullBlock as u8;
const REQUEST_BLOCK_PART: u8 = MessageType::RequestBlockPart as u8;
const REQUEST_NEW_MEMPOOL_ITEM: u8 = MessageType::RequestNewMempoolItem as u8;

/// More items than a mempool request, one packet, can hold.
pub(crate) const REQUEST_ITEMS: usize = RADIO_PACKET_SIZE / 4;

/// What a full queue made the node drop, for the count and the log.
#[derive(Clone, Copy, Debug)]
pub(crate) enum Kind {
    // Sent
    Block,
    Transaction,
    Support,
    BlockRequest,
    MempoolRequest,
    // Reported
    NewBlock,
    NewTransaction,
    NewSupport,
    BlockFound,
    BlockNotFound,
    BlockParts,
    ReplyTransaction,
    AlreadyHave,
}

const KINDS: usize = Kind::AlreadyHave as usize + 1;

/// The blockchain and the radio, and what was dropped between them.
pub(crate) struct Bridge<
    'a,
    C: CryptoTrait,
    S: StorageTrait,
    const MAX_NODES: usize,
    const SNAKE_CHAIN_LENGTH_MAX: u32,
    const MAX_BLOCKS: usize,
    const MAX_BRANCH_COUNT: usize,
    const AVAILABLE_UTXO_BYTES: usize,
    const MEMPOOL_COMPACT_BYTES: usize,
    const MEMPOOL_MAX_ENTRIES: usize,
> {
    pub(crate) bc: &'a mut Blockchain<
        C,
        S,
        ChainConfiguration<RadioParameters>,
        MAX_NODES,
        SNAKE_CHAIN_LENGTH_MAX,
        MAX_BLOCKS,
        MAX_BRANCH_COUNT,
        AVAILABLE_UTXO_BYTES,
        MEMPOOL_COMPACT_BYTES,
        MEMPOOL_MAX_ENTRIES,
    >,
    pub(crate) radio: &'a RadioCommunicationManager,
    dropped: [u32; KINDS],
}

impl<
    'a,
    C: CryptoTrait,
    S: StorageTrait,
    const MAX_NODES: usize,
    const SNAKE_CHAIN_LENGTH_MAX: u32,
    const MAX_BLOCKS: usize,
    const MAX_BRANCH_COUNT: usize,
    const AVAILABLE_UTXO_BYTES: usize,
    const MEMPOOL_COMPACT_BYTES: usize,
    const MEMPOOL_MAX_ENTRIES: usize,
>
    Bridge<
        'a,
        C,
        S,
        MAX_NODES,
        SNAKE_CHAIN_LENGTH_MAX,
        MAX_BLOCKS,
        MAX_BRANCH_COUNT,
        AVAILABLE_UTXO_BYTES,
        MEMPOOL_COMPACT_BYTES,
        MEMPOOL_MAX_ENTRIES,
    >
{
    pub(crate) fn new(
        bc: &'a mut Blockchain<
            C,
            S,
            ChainConfiguration<RadioParameters>,
            MAX_NODES,
            SNAKE_CHAIN_LENGTH_MAX,
            MAX_BLOCKS,
            MAX_BRANCH_COUNT,
            AVAILABLE_UTXO_BYTES,
            MEMPOOL_COMPACT_BYTES,
            MEMPOOL_MAX_ENTRIES,
        >,
        radio: &'a RadioCommunicationManager,
    ) -> Self {
        Self {
            bc,
            radio,
            dropped: [0; KINDS],
        }
    }

    pub(crate) fn is_ready(&self) -> bool {
        self.bc.current_phase() == LifecyclePhase::Ready
    }

    // --- To the radio ----------------------------------------------------------

    /// Sends `message`, if it could be built.
    fn send(&mut self, kind: Kind, message: Result<RadioMessage, MessageError>) {
        let Some(message) = self.built(kind, message) else {
            return;
        };
        if let Err(SendMessageError::ChannelFull(_)) = self.radio.send_message(message) {
            self.count_dropped(kind);
        }
    }

    /// Tells the radio what became of a message it handed over.
    fn report(&mut self, kind: Kind, result: MessageProcessingResult) {
        let told = self.radio.report_message_processing_status(result);
        if let Err(SendMessageError::ChannelFull(_)) = told {
            self.count_dropped(kind);
        }
    }

    /// The message, or an error in the log: this build's blocks or transactions
    /// do not fit into a message of the radio.
    fn built(
        &self,
        kind: Kind,
        message: Result<RadioMessage, MessageError>,
    ) -> Option<RadioMessage> {
        if message.is_err() {
            log::error!("radio: {kind:?} does not fit into a message; dropped");
        }
        message.ok()
    }

    fn count_dropped(&mut self, kind: Kind) {
        let count = &mut self.dropped[kind as usize];
        *count = count.saturating_add(1);
        log::warn!("radio: queue full, {kind:?} dropped, {count} so far");
    }

    fn send_block(&mut self, block: &BlockView<'_>) {
        let own = self.bc.local_node_id();
        let message = RadioMessage::add_block_with(own, block.sequence(), block.serialized_bytes());
        self.send(Kind::Block, message);
    }

    fn send_support(&mut self, support: &SupportMessage) {
        let message = RadioMessage::support_with(
            self.bc.local_node_id(),
            support.deviation_sequence,
            support.supporter_node_id,
            support.proposer_node_id,
            &support.deviation_block_hash,
            &support.support_signature,
        );
        self.send(Kind::Support, message);
    }

    /// The message with the mempool transaction `hash`, if it is still held.
    fn mempool_message(&self, kind: Kind, hash: &[u8; 32]) -> Option<RadioMessage> {
        let transaction = self.bc.mempool_transaction(hash)?;
        // No transaction without inputs is in the mempool (DEC-360).
        let anchor = transaction.anchor_sequence()?;
        let own = self.bc.local_node_id();
        let message = RadioMessage::add_transaction_with(own, anchor, transaction.as_bytes());
        self.built(kind, message)
    }

    // --- The blockchain's own calls --------------------------------------------

    /// `initialize_from_storage`, logged; `true` when the node started collecting
    /// on empty storage.
    #[inline(never)]
    pub(crate) fn restore(&mut self) -> (bool, NextCall) {
        let (outcome, next) = self.bc.initialize_from_storage(now_ms());
        log_boot(&outcome);
        (matches!(outcome, InitOutcome::StartedCollecting), next)
    }

    /// `on_tick` at the deadline; returns the next one.
    #[inline(never)]
    pub(crate) fn tick(&mut self) -> NextCall {
        let (outcome, next) = self.bc.on_tick(now_ms());
        self.after_tick(outcome);
        next
    }

    #[inline(never)]
    pub(crate) fn after_tick(&mut self, outcome: TickOutcome) {
        match outcome {
            TickOutcome::Idle => {}
            TickOutcome::SendCreatedBlock(created) => self.send_created(&created),
            TickOutcome::RelayReleasedBlock(released) => self.relay_released(&released),
            TickOutcome::SendSupport(support) => self.send_support(&support),
            TickOutcome::SendParentRecoveryRequest(request) => {
                let message = RadioMessage::request_full_block_with(
                    self.bc.local_node_id(),
                    request.claimed_parent_sequence(),
                    request.missing_parent_hash(),
                );
                self.send(Kind::BlockRequest, Ok(message));
            }
            TickOutcome::SendMempoolReplenishmentRequest => self.request_replenishment(),
        }
    }

    /// Sends the block `on_tick` created (DEC-447). Out of line on purpose: the
    /// buffers then live in this frame, after `on_tick` has returned, never under
    /// the creation path's depth (Story 8.3).
    #[inline(never)]
    fn send_created(&mut self, created: &StoredBlock) {
        let mut buf = [0u8; MAX_BLOCK_SIZE];
        let Some(block) = self.bc.stored_block(created, &mut buf) else {
            log::warn!("tick: created block no longer held; dropped");
            return;
        };
        log::info!("tick: created block {}", block.sequence());
        self.send_block(&block);
    }

    /// Hands the radio a block that FR9 pacing held back (DEC-457). It carries
    /// the node's own identifier, which is no neighbour's, so the radio weighs it
    /// as a block from an unknown sender.
    #[inline(never)]
    fn relay_released(&mut self, released: &StoredBlock) {
        let mut buf = [0u8; MAX_BLOCK_SIZE];
        let Some(block) = self.bc.stored_block(released, &mut buf) else {
            log::warn!("tick: released block no longer held; dropped");
            return;
        };
        log::info!("tick: released block {}", block.sequence());
        let (sequence, hash) = (block.sequence(), block.hash());
        let own = self.bc.local_node_id();
        let message = RadioMessage::add_block_with(own, sequence, block.serialized_bytes());
        if let Some(message) = self.built(Kind::NewBlock, message) {
            self.report_new_block(&message, sequence, &hash);
        }
    }

    /// Sends the FR46 replenishment request (DEC-461): the `hash_crc32` values of
    /// the transactions the next block could include, at most one block's worth.
    #[inline(never)]
    fn request_replenishment(&mut self) {
        let mut snapshot = [0u32; REPLENISHMENT_SNAPSHOT_MAX];
        let count = self.bc.replenishment_snapshot(&mut snapshot);
        let mut message = RadioMessage::get_mempool_state_with(self.bc.local_node_id());
        let added = snapshot
            .iter()
            .take(count)
            .try_for_each(|item| message.add_mempool_item(*item));
        self.send(Kind::MempoolRequest, added.map(|()| message));
    }

    /// Runs node #0's genesis and sends its two blocks; `true` when it succeeded
    /// (the caller then ticks for the first `NextCall`). It does not tick itself:
    /// the tick would run under the genesis blocks, about 2 KB each (Story 8.3).
    #[inline(never)]
    pub(crate) fn found_chain(&mut self, currency: u64, chain_config: &[u8]) -> bool {
        match self.bc.process_genesis(currency, chain_config) {
            Ok(blocks) => {
                log::info!(
                    "genesis: block #0 {}, block #1 {}",
                    Hex(blocks.block_zero.hash()),
                    Hex(blocks.block_one.hash())
                );
                self.send_block(&blocks.block_zero.view());
                self.send_block(&blocks.block_one.view());
                true
            }
            Err(reason) => {
                log::warn!("genesis refused: {}", genesis_reject_name(&reason));
                false
            }
        }
    }

    // --- From the radio --------------------------------------------------------

    /// Serves what waits in the radio's queue. The one copy of the message is here,
    /// under the blockchain call; the handlers borrow it.
    #[inline(never)]
    pub(crate) fn serve_next(&mut self) -> Option<NextCall> {
        let item = self.radio.try_receive_message()?;
        self.serve(&item)
    }

    /// Serves one item of the radio. The next deadline, if the blockchain got a
    /// call that can change its state.
    pub(crate) fn serve(&mut self, item: &IncomingMessageItem) -> Option<NextCall> {
        match item {
            IncomingMessageItem::CheckIfAlreadyHaveMessage(kind, sequence, crc) => {
                self.answer_check(*kind, *sequence, *crc);
                None
            }
            IncomingMessageItem::NewMessage(message) => match message.message_type() {
                ADD_BLOCK => self.receive_block(message),
                ADD_TRANSACTION => self.receive_transaction(message),
                SUPPORT => self.receive_support(message),
                REQUEST_NEW_MEMPOOL_ITEM => self.receive_mempool_request(message),
                REQUEST_FULL_BLOCK => {
                    self.answer_block_request(message);
                    None
                }
                REQUEST_BLOCK_PART => {
                    self.answer_part_request(message);
                    None
                }
                // The radio keeps the echo messages to itself.
                _ => None,
            },
        }
    }

    /// Whether the node holds the block with this sequence and CRC32C and has
    /// accepted its signatures. One it has not accepted may be forged and would
    /// hide the real one (DEC-707), so it gets no answer.
    #[inline(never)]
    fn answer_check(&mut self, kind: u8, sequence: u32, crc: u32) {
        if kind != ADD_BLOCK {
            return;
        }
        let mut buf = [0u8; MAX_BLOCK_SIZE];
        let is_asked =
            |block: &BlockView<'_>, accepted| accepted && checksum(block.serialized_bytes()) == crc;
        if self.bc.held_block(sequence, is_asked, &mut buf).is_some() {
            self.report_held(sequence, crc);
        }
    }

    fn report_held(&mut self, sequence: u32, crc: u32) {
        let result = MessageProcessingResult::AlreadyHaveMessage(ADD_BLOCK, sequence, crc);
        self.report(Kind::AlreadyHave, result);
    }

    /// A block whose header names another sequence than its content gives is
    /// dropped (DEC-732): with changed headers one block would travel as several.
    #[inline(never)]
    fn receive_block(&mut self, message: &RadioMessage) -> Option<NextCall> {
        let sequence = message.sequence()?;
        let block = BlockView::from_bytes(message.get_add_block_data()?).ok()?;
        if block.sequence() != sequence {
            return None;
        }
        let hash = block.hash();
        let (outcome, next) = self.bc.receive_block(block, now_ms());
        self.after_block(outcome, message, sequence, &hash);
        Some(next)
    }

    // Out of line, as the two below: its messages are not under the blockchain call.
    #[inline(never)]
    pub(crate) fn after_block(
        &mut self,
        outcome: ReceiveBlockOutcome,
        message: &RadioMessage,
        sequence: u32,
        hash: &[u8; 32],
    ) {
        match outcome {
            ReceiveBlockOutcome::AcceptedSilently => {
                self.report_new_block(message, sequence, hash);
            }
            ReceiveBlockOutcome::AcceptedAndSendSupport(support) => {
                self.report_new_block(message, sequence, hash);
                self.send_support(&support);
            }
            ReceiveBlockOutcome::AcceptedAndSendReDisseminatedTx(transaction) => {
                self.report_new_block(message, sequence, hash);
                if let Some(message) = self.mempool_message(Kind::Transaction, &transaction) {
                    self.send(Kind::Transaction, Ok(message));
                }
            }
            ReceiveBlockOutcome::DuplicateKnown | ReceiveBlockOutcome::Deferred { .. } => {
                if self.bc.has_accepted_signatures(sequence, hash) == Some(true)
                    && let Some(crc) = message.payload_checksum()
                {
                    self.report_held(sequence, crc);
                }
            }
            // Every reason (DEC-463): the same bytes may be stored later.
            ReceiveBlockOutcome::Rejected(_) => {}
        }
    }

    /// A node that still collects its chain relays no block (DEC-726): the
    /// network it joins works without it. Of a block it no longer holds nothing is
    /// reported, as of a refused one: the call can store a block and then find it
    /// invalid when it compares the branches.
    fn report_new_block(&mut self, message: &RadioMessage, sequence: u32, hash: &[u8; 32]) {
        let Some(signatures_accepted) = self.bc.has_accepted_signatures(sequence, hash) else {
            return;
        };
        let result = MessageProcessingResult::NewBlockAdded {
            message: message.clone(),
            signatures_accepted,
            relay: self.is_ready(),
        };
        self.report(Kind::NewBlock, result);
    }

    /// As for a block, a header that names another anchor than the content gives
    /// is not served, nor is a transaction without an anchor (DEC-360).
    #[inline(never)]
    fn receive_transaction(&mut self, message: &RadioMessage) -> Option<NextCall> {
        let (anchor, _, bytes) = message.get_add_transaction_data()?;
        let transaction = TransactionView::from_bytes(bytes)?;
        if transaction.anchor_sequence() != Some(anchor) {
            return None;
        }
        let (outcome, next) = self.bc.receive_transaction(transaction, now_ms());
        self.after_transaction(outcome, message);
        Some(next)
    }

    #[inline(never)]
    pub(crate) fn after_transaction(
        &mut self,
        outcome: ReceiveTransactionOutcome,
        message: &RadioMessage,
    ) {
        match outcome {
            ReceiveTransactionOutcome::AcceptedToMempool => self.report(
                Kind::NewTransaction,
                MessageProcessingResult::NewTransactionAdded(message.clone()),
            ),
            // Only what the node could check travels on (DEC-725).
            ReceiveTransactionOutcome::NotReady
            | ReceiveTransactionOutcome::AlreadyConfirmed
            | ReceiveTransactionOutcome::DuplicateInMempool
            | ReceiveTransactionOutcome::Deferred
            | ReceiveTransactionOutcome::Rejected => {}
        }
    }

    #[inline(never)]
    fn receive_support(&mut self, message: &RadioMessage) -> Option<NextCall> {
        let support = SupportView::from_bytes(message.support_body()?)?;
        let (outcome, next) = self.bc.receive_support(support, now_ms());
        self.after_support(outcome, message);
        Some(next)
    }

    #[inline(never)]
    pub(crate) fn after_support(&mut self, outcome: ReceiveSupportOutcome, message: &RadioMessage) {
        match outcome {
            ReceiveSupportOutcome::Accepted => self.report(
                Kind::NewSupport,
                MessageProcessingResult::NewSupportAdded(message.clone()),
            ),
            ReceiveSupportOutcome::Rejected => {}
        }
    }

    #[inline(never)]
    fn receive_mempool_request(&mut self, message: &RadioMessage) -> Option<NextCall> {
        let mut items = [0u32; REQUEST_ITEMS];
        let mut count = 0;
        for (item, sent) in items.iter_mut().zip(message.mempool_items()?) {
            *item = sent;
            count += 1;
        }
        let requester = message.sender_node_id();
        let (outcome, next) =
            self.bc
                .receive_replenishment_request(requester, &items[..count], now_ms());
        match outcome {
            ReplenishmentRequestOutcome::SendTransaction(hash) => {
                if let Some(reply) = self.mempool_message(Kind::ReplyTransaction, &hash) {
                    let result = MessageProcessingResult::SendReplyTransaction(reply);
                    self.report(Kind::ReplyTransaction, result);
                }
            }
            ReplenishmentRequestOutcome::NotReady | ReplenishmentRequestOutcome::Nothing => {}
        }
        Some(next)
    }

    /// A node that still collects its chain passes no request on (DEC-726).
    #[inline(never)]
    fn answer_block_request(&mut self, message: &RadioMessage) {
        let (Some(sequence), Some(hash)) = (message.sequence(), message.requested_block_hash())
        else {
            return;
        };
        let mut buf = [0u8; MAX_BLOCK_SIZE];
        match self.bc.query_block_by_hash(hash, &mut buf) {
            Ok(block) => {
                let own = self.bc.local_node_id();
                let answer =
                    RadioMessage::add_block_with(own, block.sequence(), block.serialized_bytes());
                if let Some(answer) = self.built(Kind::BlockFound, answer) {
                    let result = MessageProcessingResult::RequestedBlockFound(answer);
                    self.report(Kind::BlockFound, result);
                }
            }
            Err(BlockQueryError::NotAvailable | BlockQueryError::Unreadable) => {
                let result = MessageProcessingResult::RequestedBlockNotFound(sequence, *hash);
                self.report(Kind::BlockNotFound, result);
            }
            Err(BlockQueryError::NotReady) => {}
        }
    }

    /// Parts are given of each held block and in each phase (DEC-723): the asker
    /// has a part of it already and checks the whole itself.
    #[inline(never)]
    fn answer_part_request(&mut self, message: &RadioMessage) {
        let (Some(sequence), Some(crc), Some(asked)) = (
            message.sequence(),
            message.payload_checksum(),
            message.get_request_block_part_iterator(),
        ) else {
            return;
        };
        let mut packets = [false; RADIO_MAX_PACKET_COUNT];
        for part in asked {
            if let Some(packet) = packets.get_mut(usize::from(part.packet_index)) {
                *packet = true;
            }
        }
        if !packets.contains(&true) {
            return;
        }
        let mut buf = [0u8; MAX_BLOCK_SIZE];
        let is_asked = |block: &BlockView<'_>, _| checksum(block.serialized_bytes()) == crc;
        let Some(block) = self.bc.held_block(sequence, is_asked, &mut buf) else {
            return;
        };
        let answer = RadioMessage::add_block_with_packet_list(
            self.bc.local_node_id(),
            sequence,
            block.serialized_bytes(),
            packets,
        );
        if let Some(answer) = self.built(Kind::BlockParts, answer) {
            let asker = message.sender_node_id();
            let result = MessageProcessingResult::RequestedBlockPartsFound(answer, asker);
            self.report(Kind::BlockParts, result);
        }
    }
}

/// A whole hash in plain hexadecimal, as in the FR64 records (DEC-635).
struct Hex([u8; 32]);

impl core::fmt::Display for Hex {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        self.0.iter().try_for_each(|byte| write!(f, "{byte:02x}"))
    }
}

/// Local monotonic milliseconds since boot (architecture §1.5).
pub(crate) fn now_ms() -> u64 {
    Instant::now().as_millis()
}
