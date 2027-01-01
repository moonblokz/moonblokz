//! # RX Handler - Reception and Packet Assembly
//!
//! This module implements the receive-side message processing pipeline for the radio
//! communication system. It handles incoming packets, assembles multi-packet messages,
//! deduplicates received messages, and coordinates message processing with relay decisions.
//!
//! ## Architecture
//!
//! The RX handler operates as an async task that:
//! - Receives raw packets from the radio device through a channel
//! - Buffers and assembles multi-packet messages
//! - Maintains a duplicate detection cache
//! - Processes complete messages for local handling or relay
//! - Integrates with the RelayManager for forwarding decisions
//! - Coordinates with WaitPool for request-response matching
//!
//! ## Key Components
//!
//! - **PacketBuffer**: Stores incoming packets with timestamps for multi-packet message assembly
//! - **LastReceivedMessages**: Circular buffer cache to prevent duplicate message processing
//! - **RelayManager Integration**: Coordinates topology-aware message forwarding
//! - **Message Assembly**: Reconstructs RadioMessages from fragmented RadioPackets
//!
//! ## Processing Flow
//!
//! 1. Receive packet from radio device
//! 2. Update RX state to prevent transmission conflicts
//! 3. Check for duplicate packets/messages
//! 4. Buffer single-packet messages or assemble multi-packet messages
//! 5. Process complete messages (local handling or relay decision)
//! 6. Forward to appropriate queues based on message type and relay decision

// Embassy executor task macro generates code that needs many parameters for flexibility
#![allow(clippy::too_many_arguments)]
//!
//! ## Design Considerations
//!
//! - Duplicate detection uses sequence numbers and payload checksums
//! - Multi-packet assembly has configurable buffer size and timeout
//! - RX state signaling prevents transmit/receive collisions
//! - Integration with WaitPool enables request-response pattern matching

use crate::node_scope::in_node;
use crate::relay_manager::RelayResult;
use crate::{
    IncomingMessageItem, MessageProcessingResult, MessageType, RxState, ScoringMatrix,
    CONNECTION_MATRIX_SIZE, INCOMING_PACKET_BUFFER_SIZE, LAST_RECEIVED_MESSAGE_BUFFER_SIZE,
    MAX_NODE_COUNT, RADIO_MAX_PACKET_COUNT, WAIT_POOL_SIZE,
};
use core::future::Future;
use embassy_futures::select::{select4, Either4};
use embassy_sync::channel::TrySendError;
use embassy_time::{Duration, Instant, Timer};
use log::{log, Level};
use rand_core::RngCore;
use rand_core::SeedableRng;
use rand_wyrand::WyRand;

use crate::{
    relay_manager::RelayManager, IncomingMessageQueueSender, OutgoingMessageQueueSender,
    ProcessResultQueueReceiver, RadioMessage, RadioPacket, RxPacketQueueReceiver,
    RxStateQueueSender,
};

/// A fragment of a message that is not complete yet
struct PacketBufferItem {
    /// The fragment as received
    packet: RadioPacket,

    /// When it arrived
    arrival_time: Instant,

    /// How often the missing parts of its message were requested since it arrived
    requests: u8,
}

/// Requests for the missing parts of a message before its fragments are given up
const MAX_REQUESTS_FOR_MISSING_PACKETS: u8 = 3;

/// Where a received fragment goes
enum Place {
    /// It is held already
    Held,

    /// To this free slot
    Slot {
        index: usize,
        first_of_message: bool,
    },
}

/// The fragments of incomplete messages, in no order
struct PacketBuffer {
    items: [Option<PacketBufferItem>; INCOMING_PACKET_BUFFER_SIZE],
}

impl PacketBuffer {
    const fn new() -> Self {
        Self {
            items: [const { None }; INCOMING_PACKET_BUFFER_SIZE],
        }
    }

    /// The fragments of the message that `packet` belongs to
    fn fragments<'a>(
        &'a self,
        packet: &'a RadioPacket,
    ) -> impl Iterator<Item = (usize, &'a PacketBufferItem)> {
        self.items.iter().enumerate().filter_map(|(i, item)| {
            item.as_ref()
                .filter(|item| item.packet.same_fragments(packet))
                .map(|item| (i, item))
        })
    }

    fn remove(&mut self, is_removed: impl Fn(&RadioPacket) -> bool) {
        for item in self.items.iter_mut() {
            if item.as_ref().is_some_and(|item| is_removed(&item.packet)) {
                *item = None;
            }
        }
    }

    /// Removes the message of the fragment at `index`
    fn remove_message_at(&mut self, index: usize) {
        if let Some(item) = &self.items[index] {
            let packet = item.packet.clone();
            self.remove(|p| p.same_fragments(&packet));
        }
    }

    /// Finds a slot for a fragment
    ///
    /// With a full buffer the message with the oldest fragment makes room, but never the one
    /// the new fragment belongs to. There is always another one: a message has fewer packets
    /// than the buffer has slots.
    fn place(&mut self, packet: &RadioPacket) -> Option<Place> {
        let mut first_of_message = true;
        for (_, item) in self.fragments(packet) {
            if item.packet.packet_index() == packet.packet_index() {
                return Some(Place::Held);
            }
            first_of_message = false;
        }
        if let Some(index) = self.items.iter().position(Option::is_none) {
            return Some(Place::Slot {
                index,
                first_of_message,
            });
        }
        log::trace!("No empty slot found, removing oldest message.");
        let (index, _) = self
            .items
            .iter()
            .enumerate()
            .filter_map(|(i, item)| item.as_ref().map(|item| (i, item)))
            .filter(|(_, item)| !item.packet.same_fragments(packet))
            .min_by_key(|(_, item)| item.arrival_time)?;
        self.remove_message_at(index);
        Some(Place::Slot {
            index,
            first_of_message,
        })
    }

    fn store(&mut self, index: usize, packet: RadioPacket) {
        self.items[index] = Some(PacketBufferItem {
            packet,
            arrival_time: Instant::now(),
            requests: 0,
        });
    }

    /// The slots of a message's fragments by packet index; `None` where one is missing
    fn slots_of(&self, packet: &RadioPacket) -> [Option<u8>; RADIO_MAX_PACKET_COUNT] {
        let mut slots = [None; RADIO_MAX_PACKET_COUNT];
        for (i, item) in self.fragments(packet) {
            if let Some(slot) = slots.get_mut(item.packet.packet_index() as usize) {
                *slot = Some(i as u8);
            }
        }
        slots
    }

    /// The incomplete block whose missing parts are to be requested next, by one of its
    /// fragments, with its number of requests
    ///
    /// Its newest fragment is at least `interval` old. The block requested least often comes
    /// first. A new fragment starts at 0 requests, so it restarts the count of its block.
    fn next_overdue_block(&self, interval: Duration) -> Option<(usize, u8)> {
        let now = Instant::now();
        self.items
            .iter()
            .enumerate()
            .filter_map(|(i, item)| item.as_ref().map(|item| (i, item)))
            .filter(|(_, item)| item.packet.message_type() == MessageType::AddBlock as u8)
            .filter_map(|(i, item)| {
                let (mut newest, mut requests) = (item.arrival_time, item.requests);
                for (_, other) in self.fragments(&item.packet) {
                    newest = newest.max(other.arrival_time);
                    requests = requests.min(other.requests);
                }
                (now.saturating_duration_since(newest) >= interval).then_some((i, requests, newest))
            })
            .min_by_key(|&(_, requests, newest)| (requests, newest))
            .map(|(i, requests, _)| (i, requests))
    }

    /// Counts one more request for the message of the fragment at `index`
    fn count_request(&mut self, index: usize, requests: u8) {
        if let Some(item) = &self.items[index] {
            let packet = item.packet.clone();
            for item in self.items.iter_mut().flatten() {
                if item.packet.same_fragments(&packet) {
                    item.requests = requests + 1;
                }
            }
        }
    }

    /// Counts a round for each overdue incomplete transaction, and gives up after the last one
    ///
    /// There is no request for the parts of a transaction; without this its fragments would
    /// stay until the buffer is full.
    fn age_transactions(&mut self, interval: Duration) {
        let now = Instant::now();
        for index in 0..INCOMING_PACKET_BUFFER_SIZE {
            let Some(item) = &self.items[index] else {
                continue;
            };
            if item.packet.message_type() != MessageType::AddTransaction as u8 {
                continue;
            }
            let (mut first, mut newest, mut requests) = (index, item.arrival_time, item.requests);
            for (i, other) in self.fragments(&item.packet) {
                first = first.min(i);
                newest = newest.max(other.arrival_time);
                requests = requests.min(other.requests);
            }
            // Once per message, at its first fragment
            if first != index || now.saturating_duration_since(newest) < interval {
                continue;
            }
            if requests >= MAX_REQUESTS_FOR_MISSING_PACKETS {
                self.remove_message_at(index);
            } else {
                self.count_request(index, requests);
            }
        }
    }

    /// Gives up what was requested often enough and returns the block to request now
    fn next_block_to_request(&mut self, interval: Duration) -> Option<(usize, u8)> {
        while let Some((index, requests)) = self.next_overdue_block(interval) {
            if requests < MAX_REQUESTS_FOR_MISSING_PACKETS {
                return Some((index, requests));
            }
            log!(
                Level::Debug,
                "Giving up an incomplete block after {} requests",
                requests
            );
            self.remove_message_at(index);
        }
        None
    }
}

/// Record of a received message for duplicate detection
///
/// Stores minimal identifying information about a processed message to
/// enable fast duplicate checking without storing entire payloads.
struct LastReceivedMessage {
    /// Message type byte
    message_type: u8,

    /// Message sequence number
    sequence: u32,

    /// CRC32C checksum of the payload
    payload_checksum: u32,
}

/// Circular buffer cache of recently received messages for duplicate detection
///
/// Maintains a fixed-size history of processed messages to quickly identify
/// and reject duplicates. Uses a circular buffer to automatically age out
/// old entries.
struct LastReceivedMessages {
    /// Fixed-size array of optional message records
    messages: [Option<LastReceivedMessage>; LAST_RECEIVED_MESSAGE_BUFFER_SIZE],

    /// Current insertion position in the circular buffer
    circular_index: usize,
}

impl LastReceivedMessages {
    /// Creates a new empty duplicate detection cache
    const fn new() -> Self {
        Self {
            messages: [const { None }; LAST_RECEIVED_MESSAGE_BUFFER_SIZE],
            circular_index: 0,
        }
    }

    /// Adds a received message to the duplicate detection cache
    ///
    /// Extracts identifying information from the message and stores it.
    /// Only messages with sequence numbers and checksums are tracked.
    ///
    /// # Arguments
    /// * `message` - The received message to record
    fn add_message(&mut self, message: &RadioMessage) {
        if let (Some(sequence), Some(payload_checksum)) =
            (message.sequence(), message.payload_checksum())
        {
            self.add_message_with_parameters(message.message_type(), sequence, payload_checksum);
        }
    }

    /// Adds a message record with explicit parameters
    ///
    /// Inserts a new entry into the circular buffer, overwriting the oldest
    /// entry when the buffer is full.
    ///
    /// # Arguments
    /// * `message_type` - Type of the message
    /// * `sequence` - Sequence number
    /// * `payload_checksum` - CRC32C checksum of payload
    fn add_message_with_parameters(
        &mut self,
        message_type: u8,
        sequence: u32,
        payload_checksum: u32,
    ) {
        self.messages[self.circular_index] = Some(LastReceivedMessage {
            message_type,
            sequence,
            payload_checksum,
        });
        self.circular_index = (self.circular_index + 1) % LAST_RECEIVED_MESSAGE_BUFFER_SIZE;
    }

    /// Checks if a packet matches any recently received message
    ///
    /// Used for duplicate detection. Compares the packet's identifying
    /// information against the cache of recently processed messages.
    ///
    /// # Arguments
    /// * `packet` - The packet to check
    ///
    /// # Returns
    /// true if this packet/message was already received, false otherwise
    fn contains_message(&self, packet: &RadioPacket) -> bool {
        if let (Some(sequence), Some(payload_checksum)) =
            (packet.sequence(), packet.payload_checksum())
        {
            //perform linear search - the buffer is small so this is efficient enough
            for entry in self.messages.iter().flatten() {
                if entry.message_type == packet.message_type()
                    && entry.sequence == sequence
                    && entry.payload_checksum == payload_checksum
                {
                    return true;
                }
            }
        }
        false
    }
}

/// RX Handler Task - Packet Reception and Message Assembly
///
/// This async task processes received packets, assembles multi-packet messages,
/// detects duplicates, and coordinates with the relay manager for forwarding decisions.
///
/// # Responsibilities
///
/// 1. **Packet Reception**: Receives packets from the radio device queue
/// 2. **Duplicate Detection**: Checks packets against recently received cache
/// 3. **Message Assembly**: Reconstructs multi-packet messages from individual packets
/// 4. **Processing Coordination**: Sends messages to application for processing
/// 5. **Relay Management**: Works with RelayManager for network topology and forwarding
/// 6. **Echo Protocol**: Handles echo requests, responses, and result aggregation
///
/// # Parameters
///
/// * `incoming_message_queue_sender` - Sends assembled messages to application
/// * `outgoing_message_queue_sender` - Queues messages for relay/transmission
/// * `rx_packet_queue_receiver` - Receives packets from radio device
/// * `rx_state_queue_sender` - Signals RX state to TX scheduler
/// * `process_result_queue_receiver` - Receives processing results from application
/// * `echo_request_minimal_interval` - Minimum time between echo requests (minutes)
/// * `echo_messages_target_interval` - Target number of messages between echoes
/// * `echo_gathering_timeout` - Time to collect echo responses (minutes)
/// * `relay_position_delay` - Base delay for relay position calculation (seconds)
/// * `scoring_matrix` - Configuration for relay scoring decisions
/// * `retry_interval_for_missing_packets` - Retry interval for incomplete messages (seconds)
/// * `own_node_id` - This node's unique network identifier
/// * `rng_seed` - Seed for random number generation
#[embassy_executor::task(pool_size = MAX_NODE_COUNT)]
pub(crate) fn rx_handler_task(
    incoming_message_queue_sender: IncomingMessageQueueSender,
    outgoing_message_queue_sender: OutgoingMessageQueueSender,
    rx_packet_queue_receiver: RxPacketQueueReceiver,
    rx_state_queue_sender: RxStateQueueSender,
    process_result_queue_receiver: ProcessResultQueueReceiver,
    echo_request_minimal_interval: u16,
    echo_messages_target_interval: u8,
    echo_gathering_timeout: u8,
    relay_position_delay: u8,
    scoring_matrix: ScoringMatrix,
    retry_interval_for_missing_packets: u8,
    own_node_id: u32,
    rng_seed: u64,
) -> impl Future<Output = ()> {
    in_node(
        own_node_id,
        rx_handler(
            incoming_message_queue_sender,
            outgoing_message_queue_sender,
            rx_packet_queue_receiver,
            rx_state_queue_sender,
            process_result_queue_receiver,
            echo_request_minimal_interval,
            echo_messages_target_interval,
            echo_gathering_timeout,
            relay_position_delay,
            scoring_matrix,
            retry_interval_for_missing_packets,
            own_node_id,
            rng_seed,
        ),
    )
}

async fn rx_handler(
    incoming_message_queue_sender: IncomingMessageQueueSender,
    outgoing_message_queue_sender: OutgoingMessageQueueSender,
    rx_packet_queue_receiver: RxPacketQueueReceiver,
    rx_state_queue_sender: RxStateQueueSender,
    process_result_queue_receiver: ProcessResultQueueReceiver,
    echo_request_minimal_interval: u16,
    echo_messages_target_interval: u8,
    echo_gathering_timeout: u8,
    relay_position_delay: u8,
    scoring_matrix: ScoringMatrix,
    retry_interval_for_missing_packets: u8,
    own_node_id: u32,
    rng_seed: u64,
) {
    let mut packet_buffer = PacketBuffer::new();
    let mut last_received_messages = LastReceivedMessages::new();

    let mut rng = WyRand::seed_from_u64(rng_seed);
    let mut relay_manager = RelayManager::<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>::with(
        echo_request_minimal_interval,
        echo_messages_target_interval,
        echo_gathering_timeout,
        relay_position_delay,
        scoring_matrix,
        own_node_id,
        rng.next_u64(),
    );

    // Without a minimum this task would never rest
    let retry_interval = Duration::from_secs(retry_interval_for_missing_packets.max(1) as u64);
    let mut next_missing_packet_check = Instant::now() + retry_interval;
    log!(log::Level::Info, "RX handler task started");
    loop {
        match select4(
            rx_packet_queue_receiver.receive(),
            process_result_queue_receiver.receive(),
            Timer::at(relay_manager.calculate_next_timeout()),
            Timer::at(next_missing_packet_check),
        )
        .await
        {
            Either4::First(mut received_packet) => {
                let rx_packet = received_packet.packet;
                if !rx_packet.is_well_formed() {
                    log!(
                        Level::Warn,
                        "Received malformed packet, skipping: type: {}, length: {}",
                        rx_packet.message_type(),
                        rx_packet.length
                    );
                    continue;
                }
                if received_packet.link_quality == 0 {
                    received_packet.link_quality = 1; //we received the packet, so at least 1
                }
                if rx_packet.total_packet_count() == 1 {
                    log::trace!(
                        "Received single-packet message: type: {}, sender: {}, length: {}",
                        rx_packet.message_type(),
                        rx_packet.sender_node_id(),
                        rx_packet.length
                    );
                    let radio_message = RadioMessage::from_single_packet(rx_packet);
                    process_message(
                        radio_message,
                        received_packet.link_quality,
                        outgoing_message_queue_sender,
                        incoming_message_queue_sender,
                        &mut relay_manager,
                    );
                } else if rx_packet.total_packet_count() == 0 {
                    log!(Level::Warn, "Received empty packet, skipping");
                    continue;
                } else {
                    // Handle multi-packet message
                    log::trace!(
                        "Received multi-packet message: type: {}, sender: {}, length: {}, packet {}/{}",
                        rx_packet.message_type(),
                        rx_packet.sender_node_id(),
                        rx_packet.length,
                        rx_packet.packet_index() as u16 + 1, // the sender may claim 255
                        rx_packet.total_packet_count()
                    );
                    let packet_index = rx_packet.packet_index() as usize;
                    let total_packet_count = rx_packet.total_packet_count() as usize;

                    if total_packet_count > RADIO_MAX_PACKET_COUNT {
                        log!(
                            Level::Warn,
                            "Total packet count {} exceeds the maximum {}. Dropping packet.",
                            total_packet_count,
                            RADIO_MAX_PACKET_COUNT
                        );
                        continue;
                    }

                    if packet_index >= total_packet_count {
                        if let Some(sequence) = rx_packet.sequence() {
                            log!(
                                Level::Warn,
                                "Packet index out of bounds: sender: {}, sequence: {}, index: {}/{}",
                                rx_packet.sender_node_id(),
                                sequence,
                                packet_index + 1,
                                total_packet_count
                            );
                        } else {
                            log!(
                                Level::Warn,
                                "Packet index out of bounds: sender: {}, index: {}/{}",
                                rx_packet.sender_node_id(),
                                packet_index + 1,
                                total_packet_count
                            );
                        }
                        continue;
                    }

                    if packet_index == total_packet_count - 1 {
                        if rx_state_queue_sender
                            .try_send(RxState::PacketedRxEnded)
                            .is_err()
                        {
                            log::warn!("Failed to send PacketedRxEnded to rx_state_queue. The queue is full.");
                        }
                    } else if rx_state_queue_sender
                        .try_send(RxState::PacketedRxInProgress(
                            packet_index as u8,
                            total_packet_count as u8,
                        ))
                        .is_err()
                    {
                        log::warn!("Failed to send PacketedRxInProgress to rx_state_queue. The queue is full.");
                    }

                    relay_manager.process_received_packet(&rx_packet, received_packet.link_quality);

                    let (slot, first_of_message) = match packet_buffer.place(&rx_packet) {
                        Some(Place::Slot {
                            index,
                            first_of_message,
                        }) => (index, first_of_message),
                        Some(Place::Held) | None => {
                            log::trace!("Packet already received, skipping.");
                            continue;
                        }
                    };

                    if first_of_message {
                        log::trace!("First packet from new message received.");
                        if last_received_messages.contains_message(&rx_packet) {
                            log!(
                                Level::Trace,
                                "Already have full message in last received messages cache, skipping.");
                            //if we already have the full message (in the last received messages list), we can skip it.
                            continue;
                        } else {
                            //we inititate a check to find if we have the content of this message
                            if let (Some(sequence), Some(payload_checksum)) =
                                (rx_packet.sequence(), rx_packet.payload_checksum())
                            {
                                if incoming_message_queue_sender
                                    .try_send(IncomingMessageItem::CheckIfAlreadyHaveMessage(
                                        rx_packet.message_type(),
                                        sequence,
                                        payload_checksum,
                                    ))
                                    .is_err()
                                {
                                    log!(
                                        Level::Warn,
                                        "Failed to send CheckIfAlreadyHaveMessage to incoming_message_queue. The queue is full. Dropping check for message: messagetype: {}, sequence: {}, payload_checksum: {}",
                                        rx_packet.message_type(),
                                        sequence,
                                        payload_checksum);
                                }
                            }
                        }
                    }

                    let last_sender = rx_packet.sender_node_id();
                    packet_buffer.store(slot, rx_packet.clone());

                    // Check if all packets for this message have been received
                    let slots = packet_buffer.slots_of(&rx_packet);
                    if slots[..total_packet_count].iter().all(Option::is_some) {
                        log!(Level::Trace, "All packets received for message");
                        let mut radio_message = RadioMessage::new();
                        let mut assembly_failed = false;
                        for index in slots.iter().flatten() {
                            if let Some(item) = &packet_buffer.items[*index as usize] {
                                if radio_message.add_packet(&item.packet).is_err() {
                                    log!(
                                        Level::Warn,
                                        "Failed to add packet index {} to message. Dropping message.",
                                        item.packet.packet_index()
                                    );
                                    assembly_failed = true;
                                    break;
                                }
                            }
                        }
                        // An intact message also ends fragments with a forged packet count; a
                        // damaged one must not take the real fragments with it
                        let intact = !assembly_failed && radio_message.check_payload_checksum();
                        packet_buffer.remove(|packet| {
                            packet.same_fragments(&rx_packet)
                                || (intact && packet.same_message(&rx_packet.data))
                        });
                        if assembly_failed {
                            continue; // Skip processing this malformed message
                        }

                        radio_message.set_sender_node_id(last_sender);

                        process_message(
                            radio_message,
                            received_packet.link_quality,
                            outgoing_message_queue_sender,
                            incoming_message_queue_sender,
                            &mut relay_manager,
                        );
                    }
                }
            }
            //Handle processing results from embedding application
            Either4::Second(process_result) => {
                //check if process result is a block added and added it to last processing messages
                if let MessageProcessingResult::NewBlockAdded(ref msg) = process_result {
                    last_received_messages.add_message(msg);
                    log!(
                        Level::Trace,
                        "New block added to last received messages: {}",
                        msg.sequence().unwrap_or(0)
                    );
                }
                if let MessageProcessingResult::NewTransactionAdded(ref msg) = process_result {
                    last_received_messages.add_message(msg);
                    log!(
                        Level::Trace,
                        "New transaction added to last received messages: {}",
                        msg.sequence().unwrap_or(0)
                    );
                }

                if let MessageProcessingResult::AlreadyHaveMessage(
                    message_type,
                    sequence,
                    payload_checksum,
                ) = process_result
                {
                    log!(
                        Level::Trace,
                        "Already have message: type={}, sequence={}, checksum={}. Clearing from packet_buffer",
                        message_type,
                        sequence,
                        payload_checksum
                    );
                    //remove all packets of the message from packet buffer
                    packet_buffer.remove(|packet| {
                        packet.message_type() == message_type
                            && packet.sequence() == Some(sequence)
                            && packet.payload_checksum() == Some(payload_checksum)
                    });
                    //add it to the last received message list, to handle next packets in shorter loop
                    last_received_messages.add_message_with_parameters(
                        message_type,
                        sequence,
                        payload_checksum,
                    );
                } else {
                    relay_manager.process_processing_result(process_result);
                }
            }
            Either4::Third(_) => {
                if let RelayResult::SendMessage(response_message) =
                    relay_manager.process_timed_tasks()
                {
                    let result = outgoing_message_queue_sender.try_send(response_message);
                    if let Err(result_error) = result {
                        let TrySendError::Full(failed_message) = result_error;
                        log!(
                            Level::Warn,
                            "Failed to send message to outgoing_message_queue. The queue is full. Dropping message: messagetype: {}, sender_node_id: {}",
                            failed_message.message_type(),
                            failed_message.sender_node_id());
                    };
                }
            }
            Either4::Fourth(_) => {
                // Time to check for missing packets
                log!(Level::Trace, "Checking for missing packets");
                next_missing_packet_check = Instant::now() + retry_interval;

                packet_buffer.age_transactions(retry_interval);
                let Some((index, requests)) = packet_buffer.next_block_to_request(retry_interval)
                else {
                    continue;
                };
                let Some(item) = &packet_buffer.items[index] else {
                    continue;
                };
                let (Some(sequence), Some(payload_checksum)) =
                    (item.packet.sequence(), item.packet.payload_checksum())
                else {
                    continue;
                };
                let mut request =
                    RadioMessage::request_block_part_with(own_node_id, sequence, payload_checksum);
                let slots = packet_buffer.slots_of(&item.packet);
                let missing = slots
                    .iter()
                    .take(item.packet.total_packet_count() as usize)
                    .enumerate()
                    .filter(|(_, slot)| slot.is_none());
                for (i, _) in missing {
                    log!(
                        Level::Debug,
                        "Requesting missing packet index {} for message type {}, sequence {}, payload_checksum {}",
                        i,
                        item.packet.message_type(),
                        sequence,
                        payload_checksum
                    );
                    // RADIO_MAX_PACKET_COUNT indices always fit into the packet
                    let _ = request.add_packet_index_to_request_block_part(i as u8);
                }

                log!(Level::Debug, "Sending missing packet request: {}", sequence);
                match outgoing_message_queue_sender.try_send(request) {
                    // Only a request that goes out counts
                    Ok(()) => packet_buffer.count_request(index, requests),
                    Err(TrySendError::Full(failed_message)) => log!(
                        Level::Warn,
                        "Failed to send message to outgoing_message_queue. The queue is full. Dropping message: messagetype: {}, sender_node_id: {}",
                        failed_message.message_type(),
                        failed_message.sender_node_id()
                    ),
                }
            }
        }
    }
}

/// Processes a fully assembled message for relay and application delivery
///
/// This function performs validation, relay coordination, and routing for received messages.
/// It handles CRC checking for critical message types, coordinates with the relay manager
/// for network forwarding decisions, and routes messages to the appropriate queue based on type.
///
/// # Processing Steps
///
/// 1. **CRC Validation**: For AddBlock and AddTransaction messages, verifies payload integrity
/// 2. **Relay Coordination**: Consults RelayManager for forwarding/duplicate detection
/// 3. **Queue Routing**: Routes eligible messages to outgoing (relay) or incoming (app) queues
///
/// # Arguments
///
/// * `message` - The fully assembled message to process
/// * `last_link_quality` - Link quality from the last received packet (0-255)
/// * `outgoing_message_queue_sender` - Queue sender for messages to relay/forward
/// * `incoming_message_queue_sender` - Queue sender for messages to deliver to application
/// * `relay_manager` - RelayManager instance for network topology and forwarding decisions
///
/// # Message Type Handling
///
/// Messages are categorized into:
/// - **Echo Protocol**: RequestEcho, EchoResult - handled by RelayManager only
/// - **Application Messages**: AddBlock, AddTransaction, Support, etc. - routed to application
/// - **Relay-only Messages**: Already-processed duplicates are not forwarded to application
///
/// # Error Handling
///
/// - Invalid CRC: Message is logged and dropped
/// - Full queues: Message is logged and dropped with warning
/// - Duplicates: Detected by RelayManager, not routed to application
fn process_message(
    message: RadioMessage,
    last_link_quality: u8,
    outgoing_message_queue_sender: OutgoingMessageQueueSender,
    incoming_message_queue_sender: IncomingMessageQueueSender,
    relay_manager: &mut RelayManager<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>,
) {
    log::trace!(
        "Processing incomming message: type: {}, sender: {}, length: {}",
        message.message_type(),
        message.sender_node_id(),
        message.length()
    );
    //crc check, dropping message if it fails
    if (message.message_type() == MessageType::AddBlock as u8
        || message.message_type() == MessageType::AddTransaction as u8)
        && !message.check_payload_checksum()
    {
        if let Some(sequence) = message.sequence() {
            log!(
                Level::Warn,
                "CRC check failed for message: type: {}, sequence: {}, sender: {}. Dropping message.",
                message.message_type(),
                sequence,
                message.sender_node_id()
            );
        } else {
            log!(
                Level::Warn,
                "CRC check failed for message without sequence: type: {}, sender: {}. Dropping message.",
                message.message_type(),
                message.sender_node_id()
            );
        }
        return;
    }

    let mut should_process = true;
    let relay_result = relay_manager.process_received_message(&message, last_link_quality);

    match relay_result {
        RelayResult::None => {
            // No action needed
        }
        RelayResult::SendMessage(message) => {
            let result = outgoing_message_queue_sender.try_send(message);
            if let Err(result_error) = result {
                let TrySendError::Full(failed_message) = result_error;
                log!(
                    Level::Warn,
                    "Failed to send message to outgoing_message_queue. The queue is full. Dropping message: messagetype: {}, sender_node_id: {}",
                    failed_message.message_type(),
                    failed_message.sender_node_id());
            };
        }
        RelayResult::AlreadyHaveMessage => {
            should_process = false;
        }
    }

    if (message.message_type() == MessageType::AddBlock as u8
        || message.message_type() == MessageType::RequestFullBlock as u8
        || message.message_type() == MessageType::RequestBlockPart as u8
        || message.message_type() == MessageType::AddTransaction as u8
        || message.message_type() == MessageType::RequestNewMempoolItem as u8
        || message.message_type() == MessageType::Support as u8)
        && should_process
    {
        log::debug!(
            "*TM4* Routing message to incoming queue: sender: {}, type: {}, length: {}, sequence: {}",
            message.sender_node_id(),
            message.message_type(),
            message.length(),
            message.sequence().unwrap_or(0)
        );

        let result =
            incoming_message_queue_sender.try_send(IncomingMessageItem::NewMessage(message));

        if let Err(result_error) = result {
            let failed_message = match result_error {
                TrySendError::Full(IncomingMessageItem::NewMessage(msg)) => msg,
                _ => return,
            };
            log!(
                Level::Warn,
                "Failed to send message to incoming_message_queue. The queue is full. Dropping message: messagetype: {}, sender_node_id: {}",
                failed_message.message_type(),
                failed_message.sender_node_id());
        };
    }
}

#[cfg(all(test, feature = "std"))]
mod tests {
    use super::*;
    use crate::relay_manager::RelayManager;
    use crate::MessageProcessingResult;
    use embassy_sync::blocking_mutex::raw::CriticalSectionRawMutex;
    use embassy_sync::channel::Channel;

    fn scoring() -> ScoringMatrix {
        ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0)
    }

    fn new_rm() -> RelayManager<{ crate::CONNECTION_MATRIX_SIZE }, { crate::WAIT_POOL_SIZE }> {
        RelayManager::with(1, 1, 1, 1, scoring(), 1, 123)
    }

    #[test]
    fn request_echo_routes_only_to_outgoing() {
        type OutCh =
            Channel<CriticalSectionRawMutex, RadioMessage, { crate::OUTGOING_MESSAGE_QUEUE_SIZE }>;
        type InCh = Channel<
            CriticalSectionRawMutex,
            crate::IncomingMessageItem,
            { crate::INCOMING_MESSAGE_QUEUE_SIZE },
        >;

        let outgoing: &'static OutCh = Box::leak(Box::new(Channel::new()));
        let incoming: &'static InCh = Box::leak(Box::new(Channel::new()));

        let out_tx = outgoing.sender();
        let out_rx = outgoing.receiver();
        let in_tx = incoming.sender();
        let in_rx = incoming.receiver();

        let mut rm = new_rm();
        let msg = RadioMessage::request_echo_with(2);
        process_message(msg, 10, out_tx, in_tx, &mut rm);

        // With echo pooling, there is no immediate outgoing echo
        assert!(out_rx.try_receive().is_err(), "no immediate echo expected");
        // Incoming should be empty as well
        assert!(in_rx.try_receive().is_err());
    }

    #[test]
    fn add_block_routes_to_incoming_when_not_duplicate() {
        type OutCh =
            Channel<CriticalSectionRawMutex, RadioMessage, { crate::OUTGOING_MESSAGE_QUEUE_SIZE }>;
        type InCh = Channel<
            CriticalSectionRawMutex,
            crate::IncomingMessageItem,
            { crate::INCOMING_MESSAGE_QUEUE_SIZE },
        >;

        let outgoing: &'static OutCh = Box::leak(Box::new(Channel::new()));
        let incoming: &'static InCh = Box::leak(Box::new(Channel::new()));

        let out_tx = outgoing.sender();
        let out_rx = outgoing.receiver();
        let in_tx = incoming.sender();
        let in_rx = incoming.receiver();

        let mut rm = new_rm();
        let msg = RadioMessage::add_block_with(3, 100, &[1, 2, 3]).unwrap();
        process_message(msg, 5, out_tx, in_tx, &mut rm);

        // Incoming should have the AddBlock
        let item = in_rx.try_receive().expect("expected an incoming message");
        let in_msg = match item {
            crate::IncomingMessageItem::NewMessage(m) => m,
            other => panic!(
                "expected NewMessage, got {:?}",
                core::mem::discriminant(&other)
            ),
        };
        assert_eq!(in_msg.message_type(), MessageType::AddBlock as u8);

        // Outgoing should be empty
        assert!(out_rx.try_receive().is_err());
    }

    #[test]
    fn duplicate_message_is_not_routed_to_incoming() {
        type OutCh =
            Channel<CriticalSectionRawMutex, RadioMessage, { crate::OUTGOING_MESSAGE_QUEUE_SIZE }>;
        type InCh = Channel<
            CriticalSectionRawMutex,
            crate::IncomingMessageItem,
            { crate::INCOMING_MESSAGE_QUEUE_SIZE },
        >;

        let outgoing: &'static OutCh = Box::leak(Box::new(Channel::new()));
        let incoming: &'static InCh = Box::leak(Box::new(Channel::new()));

        let out_tx = outgoing.sender();
        let out_rx = outgoing.receiver();
        let in_tx = incoming.sender();
        let in_rx = incoming.receiver();

        let mut rm = new_rm();

        // Pre-populate wait pool with a message
        let orig = RadioMessage::add_block_with(3, 5, &[9]).unwrap();
        rm.process_processing_result(MessageProcessingResult::NewBlockAdded(orig));

        // Process an equal message: should be treated as duplicate
        let dup = RadioMessage::add_block_with(4, 5, &[9]).unwrap(); // different sender ignored in equality
        process_message(dup, 0, out_tx, in_tx, &mut rm);

        assert!(in_rx.try_receive().is_err());
        assert!(out_rx.try_receive().is_err());
    }

    use crate::test_support::{leak, run};
    use crate::ReceivedPacket;

    struct Rig {
        blocks: core::cell::Cell<usize>,
        transactions: core::cell::Cell<usize>,
        rx: &'static crate::RxPacketQueue,
        incoming: &'static crate::IncomingMessageQueue,
        out: &'static crate::OutgoingMessageQueue,
        state: &'static crate::RxStateQueue,
        results: &'static crate::ProcessResultQueue,
    }

    impl Rig {
        async fn feed(&self, packet: RadioPacket) {
            self.rx
                .send(ReceivedPacket {
                    packet,
                    link_quality: 40,
                })
                .await;
            // The task takes it before this future runs again with an empty queue
            while !self.rx.is_empty() {
                embassy_futures::yield_now().await;
            }
            embassy_futures::yield_now().await;
            while self.state.try_receive().is_ok() {}
            self.take_incoming();
        }

        /// Empties the queue to the application, so that it is never full
        fn take_incoming(&self) {
            while let Ok(item) = self.incoming.try_receive() {
                if let IncomingMessageItem::NewMessage(message) = item {
                    if let Some(mut parts) = message.get_request_block_part_iterator() {
                        assert!(parts.all(|p| (p.packet_index as usize) < RADIO_MAX_PACKET_COUNT));
                    }
                    let is_block = message.message_type() == MessageType::AddBlock as u8;
                    self.blocks.set(self.blocks.get() + is_block as usize);
                    let is_transaction =
                        message.message_type() == MessageType::AddTransaction as u8;
                    self.transactions
                        .set(self.transactions.get() + is_transaction as usize);
                }
            }
        }

        /// The blocks handed to the application so far
        fn blocks(&self) -> usize {
            self.take_incoming();
            self.blocks.get()
        }
    }

    /// Runs `test` beside a receive task
    fn with_task<T: Send + 'static, F: Future<Output = T>>(
        times: [u8; 5],
        test: impl FnOnce(Rig) -> F + Send + 'static,
    ) -> T {
        run(move || async move {
            let rig = Rig {
                blocks: Default::default(),
                transactions: Default::default(),
                rx: leak(Channel::new()),
                incoming: leak(Channel::new()),
                out: leak(Channel::new()),
                state: leak(Channel::new()),
                results: leak(Channel::new()),
            };
            let [minimal, target, gathering, position, retry] = times;
            let task = rx_handler(
                rig.incoming.sender(),
                rig.out.sender(),
                rig.rx.receiver(),
                rig.state.sender(),
                rig.results.receiver(),
                minimal as _,
                target as _,
                gathering,
                position,
                scoring(),
                retry,
                1,
                5,
            );
            match embassy_futures::select::select(task, test(rig)).await {
                embassy_futures::select::Either::First(_) => panic!("the task ended"),
                embassy_futures::select::Either::Second(result) => result,
            }
        })
    }

    const CALM: [u8; 5] = [60, 60, 60, 1, 200];

    fn block(sequence: u32) -> RadioMessage {
        RadioMessage::add_block_with(3, sequence, &[7; 500]).unwrap()
    }

    fn transaction(anchor: u32) -> RadioMessage {
        let checksum = block(1).payload_checksum().unwrap(); // the same payload
        RadioMessage::add_transaction_with(3, anchor, checksum, &[7; 500]).unwrap()
    }

    fn packet(message: &RadioMessage, index: usize) -> RadioPacket {
        message.get_packet(index).unwrap()
    }

    fn forged_count(mut packet: RadioPacket, count: u8, index: u8) -> RadioPacket {
        packet.data[13] = count;
        packet.data[14] = index;
        packet
    }

    #[test]
    fn a_forged_packet_count_does_not_stop_the_real_block() {
        for count in [1, 2, 11, 12, 200] {
            let blocks = with_task(CALM, move |rig| async move {
                let real = block(5);
                rig.feed(packet(&real, 0)).await;
                rig.feed(forged_count(packet(&real, 1), count, 0)).await;
                rig.feed(forged_count(packet(&real, 1), count, 1)).await;
                rig.feed(packet(&real, 1)).await;
                rig.feed(packet(&real, 2)).await;
                rig.blocks()
            });
            assert_eq!(blocks, 1, "forged count {count}");
        }
    }

    #[test]
    fn a_full_buffer_never_drops_the_block_being_received() {
        let blocks = with_task(CALM, |rig| async move {
            rig.feed(packet(&block(5), 0)).await;
            for sequence in 0..(INCOMING_PACKET_BUFFER_SIZE as u32 - 1) {
                rig.feed(packet(&block(100 + sequence), 0)).await;
            }
            rig.feed(packet(&block(5), 1)).await;
            rig.feed(packet(&block(5), 2)).await;
            rig.blocks()
        });
        assert_eq!(blocks, 1);
    }

    #[test]
    fn no_packet_stops_the_receive_task() {
        // Every length of every type; for fragments also every pair of these counts and indices
        const EXTREMES: [u8; 6] = [0, 1, 10, 11, 12, 255];
        let blocks = with_task(CALM, |rig| async move {
            for message_type in 0..=12u8 {
                let multi_packet = message_type == MessageType::AddBlock as u8
                    || message_type == MessageType::AddTransaction as u8;
                for length in 0..=crate::RADIO_PACKET_SIZE {
                    for (count, index) in EXTREMES
                        .iter()
                        .flat_map(|count| EXTREMES.iter().map(move |index| (*count, *index)))
                        .take(if multi_packet { 36 } else { 1 })
                    {
                        let mut data = [0xFF; crate::RADIO_PACKET_SIZE];
                        data[0] = message_type;
                        data[1] = length as u8;
                        if multi_packet {
                            data[5] = length as u8;
                            data[13] = count;
                            data[14] = index;
                        }
                        rig.feed(RadioPacket { data, length }).await;
                        while rig.out.try_receive().is_ok() {}
                    }
                }
            }
            let before = rig.blocks();
            for index in 0..3 {
                rig.feed(packet(&block(5), index)).await;
            }
            rig.blocks() - before
        });
        assert_eq!(blocks, 1);
    }

    #[test]
    fn noise_makes_no_neighbour() {
        let well_formed = |message_type: u8, length: usize| {
            let mut data = [0u8; crate::RADIO_PACKET_SIZE];
            data[0] = message_type;
            RadioPacket { data, length }.is_well_formed()
        };
        assert!(!well_formed(0xEE, 100));
        for (message, length) in [
            (RadioMessage::request_echo_with(1), 5),
            (RadioMessage::echo_with(1, 2, 3), 10),
            (RadioMessage::echo_result_with(1), 5),
            (RadioMessage::request_full_block_with(1, 2), 9),
            (RadioMessage::request_block_part_with(1, 2, 3), 14),
            (RadioMessage::add_block_with(1, 2, &[9]).unwrap(), 15),
            (
                RadioMessage::add_transaction_with(1, 2, 0, &[9]).unwrap(),
                15,
            ),
        ] {
            let packet = packet(&message, 0);
            assert!(packet.is_well_formed(), "type {}", packet.message_type());
            assert!(!well_formed(packet.message_type(), length - 1));
        }
        let support = RadioMessage::support_with(1, 2, 3, 4, &[1; 32], &[2; 64]).unwrap();
        assert!(packet(&support, 0).is_well_formed());
    }

    #[test]
    fn zero_timing_values_keep_the_receive_task_alive_and_at_rest() {
        let (blocks, requests) = with_task([0; 5], |rig| async move {
            rig.feed(packet(&block(6), 0)).await;
            for index in 0..3 {
                rig.feed(packet(&block(5), index)).await;
            }
            rig.results
                .send(MessageProcessingResult::NewBlockAdded(block(5)))
                .await;
            Timer::after_millis(1500).await;
            let mut requests = 0;
            while let Ok(message) = rig.out.try_receive() {
                requests += (message.message_type() == MessageType::RequestBlockPart as u8) as u32;
            }
            (rig.blocks(), requests)
        });
        assert_eq!(blocks, 1);
        // One per second, not one per pass of the loop
        assert!((1..=2).contains(&requests), "{requests} requests");
    }

    /// The requests for missing parts that wait in the queue
    fn take_requests(rig: &Rig) -> usize {
        let mut requests = 0;
        while let Ok(message) = rig.out.try_receive() {
            requests += (message.message_type() == MessageType::RequestBlockPart as u8) as usize;
        }
        requests
    }

    #[test]
    fn nothing_is_requested_for_forged_fragments_of_a_complete_block() {
        let (blocks, requests) = with_task([60, 60, 60, 1, 1], |rig| async move {
            let real = block(5);
            rig.feed(forged_count(packet(&real, 0), 2, 0)).await;
            rig.feed(forged_count(packet(&block(6), 0), 3, 3)).await; // an index that cannot be
            for index in 0..3 {
                rig.feed(packet(&real, index)).await;
            }
            Timer::after_millis(2500).await;
            (rig.blocks(), take_requests(&rig))
        });
        assert_eq!((blocks, requests), (1, 0));
    }

    #[test]
    fn only_a_request_that_went_out_counts() {
        let requests = with_task([60, 60, 60, 1, 1], |rig| async move {
            rig.feed(packet(&block(5), 0)).await;
            while rig.out.try_send(RadioMessage::echo_with(1, 2, 3)).is_ok() {}
            Timer::after_millis(1500).await; // the first request finds the queue full
            let mut requests = take_requests(&rig);
            for _ in 0..6 {
                Timer::after_millis(1000).await;
                requests += take_requests(&rig);
            }
            requests
        });
        assert_eq!(requests, 3);
    }

    #[test]
    fn a_truncated_echo_request_gets_no_answer() {
        let (to_noise, to_request) = with_task([60, 60, 0, 1, 200], |rig| async move {
            let request = packet(&RadioMessage::request_echo_with(9), 0);
            let mut noise = request.clone();
            noise.length = 4;
            rig.feed(noise).await;
            Timer::after_millis(50).await;
            let to_noise = rig.out.try_receive().is_ok();
            rig.feed(request).await;
            Timer::after_millis(50).await;
            (to_noise, rig.out.try_receive().is_ok())
        });
        assert!(!to_noise && to_request);
    }

    #[test]
    fn missing_parts_are_requested_in_turn_by_the_task() {
        let (requested, transactions) = with_task([60, 60, 60, 1, 1], |rig| async move {
            rig.feed(packet(&block(100), 0)).await;
            rig.feed(packet(&block(101), 0)).await;
            let transaction = transaction(102);
            rig.feed(packet(&transaction, 0)).await;
            let mut requested = Vec::new();
            for _ in 0..4 {
                let message = rig.out.receive().await;
                let parts = message.get_request_block_part_iterator().unwrap();
                let parts: Vec<u8> = parts.map(|part| part.packet_index).collect();
                requested.push((message.sequence().unwrap(), parts));
            }
            // By now the transaction is given up: the rest of it completes nothing
            rig.feed(packet(&transaction, 1)).await;
            rig.feed(packet(&transaction, 2)).await;
            (requested, rig.transactions.get())
        });
        assert_eq!(transactions, 0);
        let sequences: Vec<u32> = requested.iter().map(|r| r.0).collect();
        assert_eq!(sequences, [100, 101, 100, 101]);
        assert!(requested.iter().all(|r| r.1 == [1, 2]));
    }

    const AT_ONCE: Duration = Duration::from_ticks(0);

    fn store(buffer: &mut PacketBuffer, packet: RadioPacket) {
        let Some(Place::Slot { index, .. }) = buffer.place(&packet) else {
            panic!("no slot");
        };
        buffer.store(index, packet);
    }

    fn held(buffer: &PacketBuffer) -> usize {
        buffer.items.iter().flatten().count()
    }

    #[test]
    fn a_block_is_given_up_after_three_requests_without_a_new_fragment() {
        let mut buffer = PacketBuffer::new();
        store(&mut buffer, packet(&block(5), 0));
        let request = |buffer: &mut PacketBuffer| match buffer.next_block_to_request(AT_ONCE) {
            Some((index, requests)) => {
                buffer.count_request(index, requests);
                true
            }
            None => false,
        };
        assert!(request(&mut buffer) && request(&mut buffer));
        // A new fragment restarts the count of its block
        store(&mut buffer, packet(&block(5), 1));
        assert!(request(&mut buffer) && request(&mut buffer) && request(&mut buffer));
        assert_eq!(held(&buffer), 2);
        assert!(!request(&mut buffer));
        assert_eq!(held(&buffer), 0);
    }

    #[test]
    fn a_block_with_a_recent_fragment_is_not_requested() {
        let mut buffer = PacketBuffer::new();
        store(&mut buffer, packet(&block(5), 0));
        let day = Duration::from_secs(86_400);
        assert!(buffer.next_block_to_request(day).is_none());
        assert_eq!(held(&buffer), 1);
    }

    #[test]
    fn an_incomplete_transaction_is_given_up_after_as_many_rounds() {
        let transaction = RadioMessage::add_transaction_with(3, 5, 0, &[7; 500]).unwrap();
        let mut buffer = PacketBuffer::new();
        store(&mut buffer, packet(&transaction, 0));
        store(&mut buffer, packet(&transaction, 1));
        for _ in 0..3 {
            buffer.age_transactions(AT_ONCE);
            assert_eq!(held(&buffer), 2);
            assert!(buffer.next_block_to_request(AT_ONCE).is_none());
        }
        buffer.age_transactions(AT_ONCE);
        assert_eq!(held(&buffer), 0);
    }

    #[test]
    fn a_full_buffer_drops_the_oldest_other_message_whole() {
        let mut buffer = PacketBuffer::new();
        store(&mut buffer, packet(&block(1), 0));
        store(&mut buffer, packet(&block(2), 0));
        let mut relayed = packet(&block(2), 1);
        relayed.data[1] = 99; // heard from another relay
        store(&mut buffer, relayed);
        for sequence in 3..(INCOMING_PACKET_BUFFER_SIZE as u32) {
            store(&mut buffer, packet(&block(sequence), 0));
        }
        assert_eq!(held(&buffer), INCOMING_PACKET_BUFFER_SIZE);
        store(&mut buffer, packet(&block(1), 1));
        assert_eq!(held(&buffer), INCOMING_PACKET_BUFFER_SIZE - 1);
        assert_eq!(buffer.fragments(&packet(&block(1), 0)).count(), 2);
        assert_eq!(buffer.fragments(&packet(&block(2), 0)).count(), 0);
    }
}
