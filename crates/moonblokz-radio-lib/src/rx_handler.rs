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
//!
//! ## Design Considerations
//!
//! - Duplicate detection uses sequence numbers and payload checksums
//! - Multi-packet assembly has configurable buffer size and timeout
//! - RX state signaling prevents transmit/receive collisions
//! - Integration with WaitPool enables request-response pattern matching

// The task macro copies the parameter list, so an `allow` on the item does not reach it.
#![allow(clippy::too_many_arguments)]

use crate::node_scope::in_node;
use crate::relay_manager::RelayResult;
use crate::{
    CurrentConfiguration, IncomingMessageItem, MessageProcessingResult, MessageType, RxState,
    CONNECTION_MATRIX_SIZE, INCOMING_PACKET_BUFFER_SIZE, LAST_RECEIVED_MESSAGE_BUFFER_SIZE,
    MAX_NODE_COUNT, RADIO_MAX_PACKET_COUNT, WAIT_POOL_SIZE,
};
use core::cmp::{min, Reverse};
use core::future::{pending, poll_fn, Future};
use core::task::Poll;
use embassy_futures::select::{select, select4, Either4};
use embassy_sync::channel::TrySendError;
use embassy_time::{Duration, Instant, Timer};
use log::{log, Level};
use rand_core::RngCore;
use rand_core::SeedableRng;
use rand_wyrand::WyRand;

use crate::{
    relay_manager::RelayManager, IncomingMessageQueueSender, OutgoingMessageQueueSender,
    OutgoingRoom, ProcessResultQueueReceiver, RadioMessage, RadioPacket, RxPacketQueueReceiver,
    RxStateQueueSender,
};

/// A fragment of a message that is not complete yet, or waits for the application
struct PacketBufferItem {
    /// The fragment as received
    packet: RadioPacket,

    /// The retry interval after it arrived, or after its message was last asked for
    ///
    /// A new interval does not move it.
    due: Instant,

    /// Link quality it arrived with
    link_quality: u8,

    /// How often the missing parts of its message were asked for since it arrived
    requests: u8,
}

/// Requests for the missing parts of a message before its fragments are given up
const MAX_REQUESTS_FOR_MISSING_PACKETS: u8 = 3;

/// The fragments of messages that are not handed over yet, in no order
struct PacketBuffer {
    items: [Option<PacketBufferItem>; INCOMING_PACKET_BUFFER_SIZE],

    /// How long a message waits for a further fragment before the missing ones are asked for
    retry_interval: Duration,
}

impl PacketBuffer {
    const fn new() -> Self {
        Self {
            items: [const { None }; INCOMING_PACKET_BUFFER_SIZE],
            retry_interval: Duration::from_secs(1),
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

    /// Stores a fragment that is not held yet
    ///
    /// With a full buffer another message makes room (DEC-714): an incomplete one before a
    /// complete one that waits for the application, then the one asked for in vain most often,
    /// then the one with the oldest fragment. There is always another one: a message has fewer
    /// packets than the buffer has slots.
    fn store(&mut self, packet: RadioPacket, link_quality: u8) {
        if self.items.iter().all(Option::is_some) {
            log::trace!("No empty slot found, removing another message.");
            let dropped = self
                .items
                .iter()
                .enumerate()
                .filter_map(|(i, item)| item.as_ref().map(|item| (i, item)))
                .filter(|(_, item)| !item.packet.same_fragments(&packet))
                .min_by_key(|(_, item)| {
                    let packet = &item.packet;
                    let requests = Reverse(self.requests(packet));
                    (self.is_complete(packet), requests, item.due)
                })
                .map(|(i, _)| i);
            if let Some(index) = dropped {
                self.remove_message_at(index);
            }
        }
        if let Some(slot) = self.items.iter_mut().find(|slot| slot.is_none()) {
            *slot = Some(PacketBufferItem {
                packet,
                due: Instant::now() + self.retry_interval,
                link_quality,
                requests: 0,
            });
        }
    }

    /// How often the message that `packet` belongs to was asked for since its newest fragment
    fn requests(&self, packet: &RadioPacket) -> u8 {
        let requests = self.fragments(packet).map(|(_, item)| item.requests);
        requests.min().unwrap_or(0)
    }

    /// Whether all fragments of the message that `packet` belongs to are held
    ///
    /// None is held twice, and none has an index beyond the packet count.
    fn is_complete(&self, packet: &RadioPacket) -> bool {
        self.fragments(packet).count() == packet.total_packet_count() as usize
    }

    /// When the message of `packet` is due: by its newest fragment, or the last request
    fn due(&self, packet: &RadioPacket) -> Option<Instant> {
        self.fragments(packet).map(|(_, item)| item.due).max()
    }

    /// The message that has been complete for longest, by the slot of one of its fragments
    fn complete_message(&self) -> Option<usize> {
        let items = self.items.iter().enumerate();
        items
            .filter_map(|(index, item)| Some((index, &item.as_ref()?.packet)))
            .filter(|(_, packet)| self.is_complete(packet))
            .min_by_key(|(_, packet)| self.due(packet))
            .map(|(index, _)| index)
    }

    /// Removes the complete message of the fragment at `index` and assembles it
    ///
    /// Returns it with the link quality of the packet that came last, whose sender becomes
    /// that of the message; `None` if the fragments do not fit together.
    fn take_message(&mut self, index: usize) -> Option<(RadioMessage, u8)> {
        let packet = self.items[index].as_ref()?.packet.clone();
        let mut message = RadioMessage::new();
        let mut fits = true;
        for index in self.slots_of(&packet).into_iter().flatten() {
            if let Some(item) = &self.items[index as usize] {
                fits &= message.add_packet(&item.packet).is_ok();
            }
        }
        let (sender, link_quality) = self
            .fragments(&packet)
            .max_by_key(|(_, item)| item.due)
            .map(|(_, item)| (item.packet.sender_node_id(), item.link_quality))?;
        // Only this group: a checksum can be forged, so a complete message is no reason yet to
        // drop other fragments with its identity
        self.remove(|p| p.same_fragments(&packet));
        if !fits {
            log!(
                Level::Warn,
                "The packets of a message do not fit together. Dropping message."
            );
            return None;
        }
        message.set_sender_node_id(sender);
        Some((message, link_quality))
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

    /// The incomplete message that is due first, by one of its fragments, and when
    ///
    /// It is due once neither a fragment came nor was asked for during the retry interval. A
    /// complete message only waits for the application.
    fn next_incomplete(&self) -> Option<(Instant, usize)> {
        self.items
            .iter()
            .enumerate()
            .filter_map(|(index, item)| {
                let packet = &item.as_ref()?.packet;
                let due = self.due(packet)?;
                (!self.is_complete(packet)).then_some((due, index))
            })
            .min_by_key(|&(due, _)| due)
    }

    /// The next round for the incomplete message of the fragment at `index`: a request for the
    /// missing parts of a block, or nothing and its end after the last one
    ///
    /// A new fragment starts at no requests, so it restarts the count of its message. There is
    /// no request for the parts of a transaction, but it ages in the same way; without that its
    /// fragments would stay until the buffer is full. The same holds for a block that the
    /// application got already (DEC-724): the packets heard may be those of the real one behind
    /// a forged one, but each relay of a block the node holds would start new requests.
    fn next_round(
        &mut self,
        index: usize,
        own_node_id: u32,
        handed_over: &LastReceivedMessages,
    ) -> Option<RadioMessage> {
        let packet = self.items[index].as_ref()?.packet.clone();
        let requests = self.requests(&packet);
        if requests >= MAX_REQUESTS_FOR_MISSING_PACKETS {
            log!(Level::Debug, "Giving up an incomplete message");
            self.remove(|p| p.same_fragments(&packet));
            return None;
        }
        for item in self.items.iter_mut().flatten() {
            if item.packet.same_fragments(&packet) {
                item.due = Instant::now() + self.retry_interval;
                item.requests = requests + 1;
            }
        }

        if handed_over.find(&packet).is_some() {
            return None;
        }

        // A transaction has no sequence: nothing to ask for
        let (sequence, payload_checksum) = (packet.sequence()?, packet.payload_checksum()?);
        let mut request =
            RadioMessage::request_block_part_with(own_node_id, sequence, payload_checksum);
        let slots = self.slots_of(&packet);
        let missing = slots
            .iter()
            .take(packet.total_packet_count() as usize)
            .enumerate()
            .filter(|(_, slot)| slot.is_none());
        for (i, _) in missing {
            log!(
                Level::Debug,
                "Requesting missing packet index {} for sequence {}, payload_checksum {}",
                i,
                sequence,
                payload_checksum
            );
            // RADIO_MAX_PACKET_COUNT indices always fit into the packet
            let _ = request.add_packet_index_to_request_block_part(i as u8);
        }
        Some(request)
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

    /// Whether the application has accepted the signatures of the block
    ///
    /// Only then its packets are dropped. Until then the block was only handed over: its packets
    /// are collected, but not asked for.
    signatures_accepted: bool,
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

    /// Remembers a block, or that its signatures are accepted now
    ///
    /// A new entry takes the place of the oldest one.
    fn remember(
        &mut self,
        message_type: u8,
        sequence: u32,
        payload_checksum: u32,
        signatures_accepted: bool,
    ) {
        let known = self.messages.iter_mut().flatten().find(|entry| {
            entry.message_type == message_type
                && entry.sequence == sequence
                && entry.payload_checksum == payload_checksum
        });
        if let Some(entry) = known {
            entry.signatures_accepted |= signatures_accepted;
            return;
        }
        self.messages[self.circular_index] = Some(LastReceivedMessage {
            message_type,
            sequence,
            payload_checksum,
            signatures_accepted,
        });
        self.circular_index = (self.circular_index + 1) % LAST_RECEIVED_MESSAGE_BUFFER_SIZE;
    }

    /// The entry of the message that `packet` belongs to
    fn find(&self, packet: &RadioPacket) -> Option<&LastReceivedMessage> {
        let (sequence, payload_checksum) = (packet.sequence()?, packet.payload_checksum()?);
        // The buffer is small, so a linear search is enough
        self.messages.iter().flatten().find(|entry| {
            entry.message_type == packet.message_type()
                && entry.sequence == sequence
                && entry.payload_checksum == payload_checksum
        })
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
/// * `outgoing_room` - Signalled when a message left that queue
/// * `rx_packet_queue_receiver` - Receives packets from radio device
/// * `rx_state_queue_sender` - Signals RX state to TX scheduler
/// * `process_result_queue_receiver` - Receives processing results from application
/// * `configuration` - Echo intervals, relay values and the retry interval
/// * `own_node_id` - This node's unique network identifier
/// * `rng_seed` - Seed for random number generation
#[embassy_executor::task(pool_size = MAX_NODE_COUNT)]
pub(crate) fn rx_handler_task(
    incoming_message_queue_sender: IncomingMessageQueueSender,
    outgoing_message_queue_sender: OutgoingMessageQueueSender,
    outgoing_room: &'static OutgoingRoom,
    rx_packet_queue_receiver: RxPacketQueueReceiver,
    rx_state_queue_sender: RxStateQueueSender,
    process_result_queue_receiver: ProcessResultQueueReceiver,
    configuration: CurrentConfiguration,
    own_node_id: u32,
    rng_seed: u64,
) -> impl Future<Output = ()> {
    in_node(
        own_node_id,
        rx_handler(
            incoming_message_queue_sender,
            outgoing_message_queue_sender,
            outgoing_room,
            rx_packet_queue_receiver,
            rx_state_queue_sender,
            process_result_queue_receiver,
            configuration,
            own_node_id,
            rng_seed,
        ),
    )
}

/// Takes over the newest set of parameters: it may have changed during the wait, and counts for
/// what is decided now
fn renew(
    configuration: &mut CurrentConfiguration,
    relay_manager: &mut RelayManager<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>,
    packet_buffer: &mut PacketBuffer,
) {
    let newest = configuration.newest();
    relay_manager.configure(newest);
    // Without a minimum the task would never rest
    packet_buffer.retry_interval =
        Duration::from_secs(newest.retry_interval_for_missing_packets.max(1) as u64);
}

async fn rx_handler(
    incoming_message_queue_sender: IncomingMessageQueueSender,
    outgoing_message_queue_sender: OutgoingMessageQueueSender,
    outgoing_room: &'static OutgoingRoom,
    rx_packet_queue_receiver: RxPacketQueueReceiver,
    rx_state_queue_sender: RxStateQueueSender,
    process_result_queue_receiver: ProcessResultQueueReceiver,
    configuration: CurrentConfiguration,
    own_node_id: u32,
    rng_seed: u64,
) {
    let mut configuration = configuration;
    let mut packet_buffer = PacketBuffer::new();
    let mut last_received_messages = LastReceivedMessages::new();

    let mut rng = WyRand::seed_from_u64(rng_seed);
    let mut relay_manager = RelayManager::<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>::with(
        configuration.newest(),
        own_node_id,
        rng.next_u64(),
    );
    log!(log::Level::Info, "RX handler task started");
    loop {
        // While the application has no room for it, a complete message stays in the buffer
        let complete = packet_buffer.complete_message();
        if let Some(index) = complete.filter(|_| !incoming_message_queue_sender.is_full()) {
            hand_over(
                index,
                &mut packet_buffer,
                &mut last_received_messages,
                outgoing_message_queue_sender,
                incoming_message_queue_sender,
                &mut relay_manager,
            );
            continue;
        }
        let room_for_application = poll_fn(|cx| match complete {
            Some(_) => incoming_message_queue_sender.poll_ready_to_send(cx),
            None => Poll::Pending,
        });

        // What is due while the outgoing queue has no room for it waits for the room instead
        let next_task = has_room(&outgoing_message_queue_sender).then(|| {
            let relay = relay_manager.calculate_next_timeout();
            let request = packet_buffer.next_incomplete();
            request.map_or(relay, |(due, _)| min(relay, due))
        });
        let next_task = async {
            match next_task {
                Some(due) => Timer::at(due).await,
                None => pending().await,
            }
        };

        // An item of 2 KB stays in its queue until its function takes it: a copy of it here would
        // lie under every function that the task calls
        match select4(
            rx_packet_queue_receiver.receive(),
            process_result_queue_receiver.ready_to_receive(),
            next_task,
            select(room_for_application, outgoing_room.wait()),
        )
        .await
        {
            Either4::First(mut received_packet) => {
                renew(&mut configuration, &mut relay_manager, &mut packet_buffer);
                let rx_packet = received_packet.packet;
                if !rx_packet.is_well_formed() {
                    log!(
                        Level::Debug,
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
                    process_single_packet(
                        rx_packet,
                        received_packet.link_quality,
                        outgoing_message_queue_sender,
                        incoming_message_queue_sender,
                        &mut relay_manager,
                    );
                } else if rx_packet.total_packet_count() == 0 {
                    log!(Level::Debug, "Received empty packet, skipping");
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
                            Level::Debug,
                            "Total packet count {} exceeds the maximum {}. Dropping packet.",
                            total_packet_count,
                            RADIO_MAX_PACKET_COUNT
                        );
                        continue;
                    }

                    if packet_index >= total_packet_count {
                        if let Some(sequence) = rx_packet.sequence() {
                            log!(
                                Level::Debug,
                                "Packet index out of bounds: sender: {}, sequence: {}, index: {}/{}",
                                rx_packet.sender_node_id(),
                                sequence,
                                packet_index + 1,
                                total_packet_count
                            );
                        } else {
                            log!(
                                Level::Debug,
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

                    let mut first_of_message = true;
                    let mut held = false;
                    for (_, item) in packet_buffer.fragments(&rx_packet) {
                        first_of_message = false;
                        held |= item.packet.packet_index() == rx_packet.packet_index();
                    }
                    if held {
                        log::trace!("Packet already received, skipping.");
                        continue;
                    }

                    if first_of_message {
                        log::trace!("First packet from new message received.");
                        if last_received_messages
                            .find(&rx_packet)
                            .is_some_and(|entry| entry.signatures_accepted)
                        {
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
                                // A question must not take the last place for a message
                                if incoming_message_queue_sender.free_capacity() < 2
                                    || incoming_message_queue_sender
                                        .try_send(IncomingMessageItem::CheckIfAlreadyHaveMessage(
                                            rx_packet.message_type(),
                                            sequence,
                                            payload_checksum,
                                        ))
                                        .is_err()
                                {
                                    log!(
                                        Level::Debug,
                                        "No room in incoming_message_queue for CheckIfAlreadyHaveMessage: messagetype: {}, sequence: {}, payload_checksum: {}",
                                        rx_packet.message_type(),
                                        sequence,
                                        payload_checksum);
                                }
                            }
                        }
                    }

                    // A message that is complete now is handed over at the start of the loop
                    packet_buffer.store(rx_packet, received_packet.link_quality);
                }
            }
            //Handle processing results from embedding application
            Either4::Second(()) => {
                renew(&mut configuration, &mut relay_manager, &mut packet_buffer);
                take_over_result(
                    &process_result_queue_receiver,
                    &mut packet_buffer,
                    &mut last_received_messages,
                    &mut relay_manager,
                );
            }
            // There is room again: what waited for it is looked at anew
            Either4::Fourth(_) => {
                renew(&mut configuration, &mut relay_manager, &mut packet_buffer);
            }
            Either4::Third(_) => {
                renew(&mut configuration, &mut relay_manager, &mut packet_buffer);
                // Checked first: what is taken out of its place here has to go out
                if !has_room(&outgoing_message_queue_sender) {
                    continue;
                }
                send_due(
                    &mut packet_buffer,
                    &last_received_messages,
                    &mut relay_manager,
                    &outgoing_message_queue_sender,
                    own_node_id,
                );
            }
        }
    }
}

/// Processes the complete message that the fragment at `index` belongs to
#[inline(never)]
fn hand_over(
    index: usize,
    packet_buffer: &mut PacketBuffer,
    last_received_messages: &mut LastReceivedMessages,
    outgoing_message_queue_sender: OutgoingMessageQueueSender,
    incoming_message_queue_sender: IncomingMessageQueueSender,
    relay_manager: &mut RelayManager<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>,
) {
    if let Some((message, link_quality)) = packet_buffer.take_message(index) {
        log!(Level::Trace, "All packets received for message");
        let message_type = message.message_type();
        let identity = message.sequence().zip(message.payload_checksum());
        let handed_over = process_message(
            message,
            link_quality,
            outgoing_message_queue_sender,
            incoming_message_queue_sender,
            relay_manager,
        );
        // Keeps blocks only: a transaction has no sequence of its own
        if let Some((sequence, checksum)) = identity.filter(|_| handed_over) {
            last_received_messages.remember(message_type, sequence, checksum, false);
        }
    }
}

/// Sends what is due: a request for missing packets, a relay or an echo message
#[inline(never)]
fn send_due(
    packet_buffer: &mut PacketBuffer,
    last_received_messages: &LastReceivedMessages,
    relay_manager: &mut RelayManager<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>,
    outgoing_message_queue_sender: &OutgoingMessageQueueSender,
    own_node_id: u32,
) {
    // What is due for longest goes first, so that neither keeps the other waiting
    let request = packet_buffer
        .next_incomplete()
        .filter(|&(due, _)| due < relay_manager.calculate_next_timeout());
    let message = match request {
        Some((due, index)) if due <= Instant::now() => {
            packet_buffer.next_round(index, own_node_id, last_received_messages)
        }
        Some(_) => None,
        None => match relay_manager.process_timed_tasks() {
            RelayResult::SendMessage(message) => Some(message),
            _ => None,
        },
    };
    if let Some(message) = message {
        send_own(outgoing_message_queue_sender, message);
    }
}

/// Processes a message of one packet
#[inline(never)]
fn process_single_packet(
    packet: RadioPacket,
    link_quality: u8,
    outgoing_message_queue_sender: OutgoingMessageQueueSender,
    incoming_message_queue_sender: IncomingMessageQueueSender,
    relay_manager: &mut RelayManager<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>,
) {
    process_message(
        RadioMessage::from_single_packet(packet),
        link_quality,
        outgoing_message_queue_sender,
        incoming_message_queue_sender,
        relay_manager,
    );
}

/// Takes over what the application says about a message it got
#[inline(never)]
fn take_over_result(
    process_result_queue_receiver: &ProcessResultQueueReceiver,
    packet_buffer: &mut PacketBuffer,
    last_received_messages: &mut LastReceivedMessages,
    relay_manager: &mut RelayManager<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>,
) {
    let Ok(process_result) = process_result_queue_receiver.try_receive() else {
        return;
    };
    // Further packets of this message are not needed. Not so with a block whose
    // signatures are not accepted: the real one may have the same identity.
    if let MessageProcessingResult::NewBlockAdded {
        message: ref msg,
        signatures_accepted: true,
        ..
    }
    | MessageProcessingResult::NewTransactionAdded(ref msg) = process_result
    {
        // Fragments heard again meanwhile, or with a forged packet count
        packet_buffer.remove(|packet| packet.same_message(msg.payload()));
        if let (Some(sequence), Some(checksum)) = (msg.sequence(), msg.payload_checksum()) {
            last_received_messages.remember(msg.message_type(), sequence, checksum, true);
        }
    }

    if let MessageProcessingResult::AlreadyHaveMessage(message_type, sequence, payload_checksum) =
        process_result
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
        last_received_messages.remember(message_type, sequence, payload_checksum, true);
    } else {
        relay_manager.process_processing_result(process_result);
    }
}

/// Whether the outgoing queue takes a message of the radio itself
///
/// One place stays free for the application (DEC-702): with many relays waiting a new block of
/// this node would find none.
fn has_room(outgoing_message_queue_sender: &OutgoingMessageQueueSender) -> bool {
    outgoing_message_queue_sender.free_capacity() > 1
}

/// Queues a message of the radio itself: a relay, an echo message or a request
///
/// What waits in a place of its own is taken out only with [`has_room`]. An echo that is pushed
/// out of its pool has no place any more, so it may take the last one.
fn send_own(outgoing_message_queue_sender: &OutgoingMessageQueueSender, message: RadioMessage) {
    let result = outgoing_message_queue_sender.try_send(message);
    if let Err(TrySendError::Full(failed_message)) = result {
        log!(
            Level::Warn,
            "No room in outgoing_message_queue. Dropping message: messagetype: {}, sender_node_id: {}",
            failed_message.message_type(),
            failed_message.sender_node_id()
        );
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
///
/// Returns whether the application gets the message
fn process_message(
    message: RadioMessage,
    last_link_quality: u8,
    outgoing_message_queue_sender: OutgoingMessageQueueSender,
    incoming_message_queue_sender: IncomingMessageQueueSender,
    relay_manager: &mut RelayManager<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>,
) -> bool {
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
        return false;
    }

    let mut should_process = true;
    let relay_result = relay_manager.process_received_message(&message, last_link_quality);

    match relay_result {
        RelayResult::None => {
            // No action needed
        }
        RelayResult::SendMessage(message) => send_own(&outgoing_message_queue_sender, message),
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

        let Err(result_error) = result else {
            return true;
        };
        if let TrySendError::Full(IncomingMessageItem::NewMessage(failed_message)) = result_error {
            log!(
                Level::Warn,
                "Failed to send message to incoming_message_queue. The queue is full. Dropping message: messagetype: {}, sender_node_id: {}",
                failed_message.message_type(),
                failed_message.sender_node_id());
        }
    }
    false
}

#[cfg(all(test, feature = "std"))]
mod tests {
    use super::*;

    fn added(message: RadioMessage) -> MessageProcessingResult {
        MessageProcessingResult::NewBlockAdded {
            message,
            signatures_accepted: true,
            relay: true,
        }
    }
    use crate::relay_manager::RelayManager;
    use crate::MessageProcessingResult;
    use embassy_sync::blocking_mutex::raw::CriticalSectionRawMutex;
    use embassy_sync::channel::Channel;

    fn scoring() -> ScoringMatrix {
        ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0)
    }

    fn new_rm() -> RelayManager<{ crate::CONNECTION_MATRIX_SIZE }, { crate::WAIT_POOL_SIZE }> {
        RelayManager::with(&configuration([1; 4], scoring()), 1, 123)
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
        rm.process_processing_result(added(orig));

        // Process an equal message: should be treated as duplicate
        let dup = RadioMessage::add_block_with(4, 5, &[9]).unwrap(); // different sender ignored in equality
        process_message(dup, 0, out_tx, in_tx, &mut rm);

        assert!(in_rx.try_receive().is_err());
        assert!(out_rx.try_receive().is_err());
    }

    use crate::test_support::{configuration, leak, run};
    use crate::ReceivedPacket;
    use crate::ScoringMatrix;

    struct Rig {
        blocks: core::cell::Cell<usize>,
        transactions: core::cell::Cell<usize>,
        rx: &'static crate::RxPacketQueue,
        incoming: &'static crate::IncomingMessageQueue,
        out: &'static crate::OutgoingMessageQueue,
        state: &'static crate::RxStateQueue,
        results: &'static crate::ProcessResultQueue,
        room: &'static OutgoingRoom,
        configuration: &'static crate::RadioConfigurationWatch,
        /// How often the task has run
        polls: std::rc::Rc<core::cell::Cell<usize>>,
    }

    impl Rig {
        /// The same, waiting for a message
        async fn next_out(&self) -> RadioMessage {
            let message = self.out.receive().await;
            self.room.signal(());
            message
        }

        /// Fills the outgoing queue, as the application does
        fn fill_out(&self) {
            while self.out.try_send(RadioMessage::echo_with(1, 2, 3)).is_ok() {}
        }

        /// Fills the incoming queue until `free` places are left
        fn fill_incoming(&self, free: usize) {
            while self.incoming.free_capacity() > free {
                let item = IncomingMessageItem::CheckIfAlreadyHaveMessage(0, 0, 0);
                assert!(self.incoming.try_send(item).is_ok());
            }
        }

        /// Makes node 9 a neighbour, so that there is somebody to relay to
        async fn meet_neighbour(&self) {
            self.feed(packet(&RadioMessage::echo_with(9, 1, 40), 0))
                .await;
        }

        /// Takes a message out of the outgoing queue, as the TX scheduler does
        fn take_out(&self) -> Option<RadioMessage> {
            let message = self.out.try_receive().ok();
            self.room.signal(());
            message
        }

        async fn feed(&self, packet: RadioPacket) {
            self.feed_busy(packet).await;
            self.take_incoming();
        }

        /// The same with an application that takes nothing
        async fn feed_busy(&self, packet: RadioPacket) {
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
        with_seed(5, times, test)
    }

    fn with_seed<T: Send + 'static, F: Future<Output = T>>(
        seed: u64,
        times: [u8; 5],
        test: impl FnOnce(Rig) -> F + Send + 'static,
    ) -> T {
        run(move || async move {
            let [minimal, target, gathering, position, retry] = times;
            let echo_and_relay = [minimal as u16, target as _, gathering as _, position as _];
            let watch = leak(crate::RadioConfigurationWatch::new_with(
                crate::RadioConfiguration {
                    retry_interval_for_missing_packets: retry,
                    ..configuration(echo_and_relay, scoring())
                },
            ));
            let rig = Rig {
                blocks: Default::default(),
                transactions: Default::default(),
                rx: leak(Channel::new()),
                incoming: leak(Channel::new()),
                out: leak(Channel::new()),
                state: leak(Channel::new()),
                results: leak(Channel::new()),
                room: leak(OutgoingRoom::new()),
                configuration: watch,
                polls: Default::default(),
            };
            let task = rx_handler(
                rig.incoming.sender(),
                rig.out.sender(),
                rig.room,
                rig.rx.receiver(),
                rig.state.sender(),
                rig.results.receiver(),
                CurrentConfiguration::of(watch).unwrap(),
                1,
                seed,
            );
            let polls = rig.polls.clone();
            let mut task = core::pin::pin!(task);
            let task = poll_fn(move |cx| {
                polls.set(polls.get() + 1);
                task.as_mut().poll(cx)
            });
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
        RadioMessage::add_transaction_with(3, anchor, &[7; 500]).unwrap()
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
            (RadioMessage::request_full_block_with(1, 2, &[3; 32]), 41),
            (RadioMessage::request_block_part_with(1, 2, 3), 14),
            (RadioMessage::add_block_with(1, 2, &[9]).unwrap(), 15),
            (RadioMessage::add_transaction_with(1, 2, &[9]).unwrap(), 15),
        ] {
            let packet = packet(&message, 0);
            assert!(packet.is_well_formed(), "type {}", packet.message_type());
            assert!(!well_formed(packet.message_type(), length - 1));
        }
        for (length, accepted) in [(9, false), (40, false), (41, true), (42, false)] {
            let request_type = MessageType::RequestFullBlock as u8;
            assert_eq!(well_formed(request_type, length), accepted, "{length}");
        }
        let support = RadioMessage::support_with(1, 2, 3, 4, &[1; 32], &[2; 64]).unwrap();
        assert!(packet(&support, 0).is_well_formed());
    }

    #[test]
    fn zero_timing_values_keep_the_receive_task_alive_and_at_rest() {
        let (blocks, first_request) = with_task([0; 5], |rig| async move {
            let start = Instant::now();
            rig.feed(packet(&block(6), 0)).await;
            for index in 0..3 {
                rig.feed(packet(&block(5), index)).await;
            }
            rig.results.send(added(block(5))).await;
            while rig.next_out().await.message_type() != MessageType::RequestBlockPart as u8 {}
            (rig.blocks(), start.elapsed())
        });
        assert_eq!(blocks, 1);
        assert!(first_request >= Duration::from_secs(1), "{first_request}");
    }

    /// The requests for missing parts that wait in the queue
    fn take_requests(rig: &Rig) -> usize {
        let mut requests = 0;
        while let Some(message) = rig.take_out() {
            requests += (message.message_type() == MessageType::RequestBlockPart as u8) as usize;
        }
        requests
    }

    #[test]
    fn nothing_is_requested_for_a_block_the_node_has() {
        let (blocks, requests) = with_task([60, 60, 60, 1, 1], |rig| async move {
            let real = block(5);
            rig.feed(forged_count(packet(&real, 0), 2, 0)).await;
            rig.feed(forged_count(packet(&block(6), 0), 3, 3)).await; // an index that cannot be
            for index in 0..3 {
                rig.feed(packet(&real, index)).await;
            }
            // Heard once more from another relay, before the application has answered
            rig.feed(packet(&real, 0)).await;
            rig.results.send(added(block(5))).await;
            Timer::after_millis(2500).await;
            (rig.blocks(), take_requests(&rig))
        });
        assert_eq!((blocks, requests), (1, 0));
    }

    /// A set published during the wait holds for the result that ends it
    #[test]
    fn a_result_is_judged_by_the_newest_parameters() {
        let relayed = with_task([60, 60, 60, 200, 60], |rig| async move {
            rig.meet_neighbour().await;
            rig.configuration
                .sender()
                .send_modify(|set| set.as_mut().unwrap().relay_position_delay = 0);
            rig.results.send(added(block(5))).await;
            let block = (MessageType::AddBlock as u8, Some(5));
            sent_within(&rig, 500).await.contains(&block)
        });
        assert!(relayed);
    }

    #[test]
    fn only_a_request_that_went_out_counts() {
        let requests = with_task([60, 60, 60, 1, 1], |rig| async move {
            rig.feed(packet(&block(5), 0)).await;
            rig.fill_out();
            // At least one request finds the queue full, whenever the fragment got old enough
            Timer::after_millis(2500).await;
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
                let message = rig.next_out().await;
                let parts = message.get_request_block_part_iterator().unwrap();
                let parts: Vec<u8> = parts.map(|part| part.packet_index).collect();
                requested.push((message.sequence().unwrap(), parts));
            }
            // The transaction is given up by then: the rest of it completes nothing
            for _ in 0..25 {
                Timer::after_millis(100).await;
                take_requests(&rig); // as the TX scheduler does; rounds need room there
            }
            rig.feed(packet(&transaction, 1)).await;
            rig.feed(packet(&transaction, 2)).await;
            (requested, rig.transactions.get())
        });
        assert_eq!(transactions, 0);
        let sequences: Vec<u32> = requested.iter().map(|r| r.0).collect();
        assert_eq!(sequences, [100, 101, 100, 101]);
        assert!(requested.iter().all(|r| r.1 == [1, 2]));
    }

    fn held(buffer: &PacketBuffer) -> usize {
        buffer.items.iter().flatten().count()
    }

    /// One round for the message that is due first; whether a request goes out
    fn round(buffer: &mut PacketBuffer) -> bool {
        let Some((_, index)) = buffer.next_incomplete() else {
            return false;
        };
        buffer
            .next_round(index, 1, &LastReceivedMessages::new())
            .is_some()
    }

    #[test]
    fn a_block_is_given_up_after_three_requests_without_a_new_fragment() {
        let mut buffer = PacketBuffer::new();
        buffer.store(packet(&block(5), 0), 40);
        assert!(round(&mut buffer) && round(&mut buffer));
        // A new fragment restarts the count of its block
        buffer.store(packet(&block(5), 1), 40);
        assert!(round(&mut buffer) && round(&mut buffer) && round(&mut buffer));
        assert_eq!(held(&buffer), 2);
        assert!(!round(&mut buffer));
        assert_eq!(held(&buffer), 0);
    }

    #[test]
    fn a_message_is_due_an_interval_after_its_newest_fragment_or_request() {
        let pause = || std::thread::sleep(std::time::Duration::from_millis(2));
        let interval = Duration::from_secs(45);
        let mut buffer = PacketBuffer::new();
        buffer.retry_interval = interval;
        buffer.store(packet(&block(5), 0), 40);
        pause();
        buffer.store(packet(&block(6), 0), 40);
        pause();
        let before = Instant::now();
        buffer.store(packet(&block(5), 1), 40);
        let (due, index) = buffer.next_incomplete().unwrap();
        let first = buffer.items[index].as_ref().unwrap();
        assert_eq!(first.packet.sequence(), Some(6));
        assert!(due < before + interval);
        // The request puts block 6 behind block 5
        pause();
        buffer
            .next_round(index, 1, &LastReceivedMessages::new())
            .unwrap();
        let (due, index) = buffer.next_incomplete().unwrap();
        let first = buffer.items[index].as_ref().unwrap();
        assert_eq!(first.packet.sequence(), Some(5));
        assert!(due >= before + interval && due <= Instant::now() + interval);
    }

    #[test]
    fn the_task_asks_at_the_interval_and_no_more_than_three_times() {
        let times = with_task([60, 60, 60, 1, 1], |rig| async move {
            // Between two seconds of the task's start, where a fixed grid would be seen
            Timer::after_millis(400).await;
            rig.feed(packet(&block(5), 0)).await;
            Timer::after_millis(600).await;
            let start = Instant::now();
            rig.feed(packet(&block(5), 1)).await;
            let mut times = Vec::new();
            while start.elapsed() < Duration::from_millis(4500) {
                Timer::after_millis(10).await;
                if take_requests(&rig) > 0 {
                    times.push(start.elapsed().as_millis());
                }
            }
            times
        });
        assert_eq!(times.len(), 3, "{times:?}");
        for (i, time) in times.iter().enumerate() {
            let due = 1000 * (i as u64 + 1);
            assert!((due..due + 400).contains(time), "{times:?}");
        }
    }

    #[test]
    fn an_incomplete_transaction_is_given_up_after_as_many_rounds() {
        let transaction = transaction(5);
        let mut buffer = PacketBuffer::new();
        buffer.store(packet(&transaction, 0), 40);
        buffer.store(packet(&transaction, 1), 40);
        for _ in 0..3 {
            assert!(!round(&mut buffer));
            assert_eq!(held(&buffer), 2);
        }
        assert!(!round(&mut buffer));
        assert_eq!(held(&buffer), 0);
    }

    #[test]
    fn a_full_buffer_drops_the_oldest_other_message_whole() {
        let mut buffer = PacketBuffer::new();
        buffer.store(packet(&block(1), 0), 40);
        buffer.store(packet(&block(2), 0), 40);
        let mut relayed = packet(&block(2), 1);
        relayed.data[1] = 99; // heard from another relay
        buffer.store(relayed, 40);
        for sequence in 3..(INCOMING_PACKET_BUFFER_SIZE as u32) {
            buffer.store(packet(&block(sequence), 0), 40);
        }
        assert_eq!(held(&buffer), INCOMING_PACKET_BUFFER_SIZE);
        buffer.store(packet(&block(1), 1), 40);
        assert_eq!(held(&buffer), INCOMING_PACKET_BUFFER_SIZE - 1);
        assert_eq!(buffer.fragments(&packet(&block(1), 0)).count(), 2);
        assert_eq!(buffer.fragments(&packet(&block(2), 0)).count(), 0);
    }

    #[test]
    fn a_full_buffer_drops_first_what_was_asked_for_in_vain_and_last_what_is_complete() {
        let mut buffer = PacketBuffer::new();
        let holds = |buffer: &PacketBuffer, sequence| {
            buffer.fragments(&packet(&block(sequence), 0)).count() > 0
        };
        for index in 0..3 {
            buffer.store(packet(&block(1), index), 40);
        }
        for sequence in 2..(INCOMING_PACKET_BUFFER_SIZE as u32 - 1) {
            buffer.store(packet(&block(sequence), 0), 40);
        }
        assert_eq!(held(&buffer), INCOMING_PACKET_BUFFER_SIZE);
        for sequence in [6, 5, 5, 4, 4] {
            let asked = |item: &Option<PacketBufferItem>| {
                item.as_ref().unwrap().packet.sequence() == Some(sequence)
            };
            let index = buffer.items.iter().position(asked).unwrap();
            buffer
                .next_round(index, 1, &LastReceivedMessages::new())
                .unwrap();
            std::thread::sleep(std::time::Duration::from_millis(2));
        }
        // A new fragment of a block asked for starts its count again
        buffer.store(packet(&block(4), 1), 40);
        assert!(!holds(&buffer, 5));
        for (new, dropped) in [(101, 6), (102, 2), (103, 3)] {
            assert!(holds(&buffer, dropped));
            buffer.store(packet(&block(new), 0), 40);
            assert!(!holds(&buffer, dropped), "block {dropped}");
        }
        assert!(holds(&buffer, 1) && holds(&buffer, 4));
    }

    #[test]
    fn a_buffer_full_of_complete_messages_drops_the_oldest() {
        let mut buffer = PacketBuffer::new();
        let packets = INCOMING_PACKET_BUFFER_SIZE as u32;
        for i in 0..packets {
            buffer.store(packet(&block(i / 2), (i % 2) as usize), 40);
        }
        // The blocks have three packets; these are two of each, so make them complete
        for item in buffer.items.iter_mut().flatten() {
            item.packet.data[13] = 2;
        }
        buffer.store(packet(&block(500), 0), 40);
        assert_eq!(held(&buffer), INCOMING_PACKET_BUFFER_SIZE - 1);
        assert!(buffer
            .items
            .iter()
            .flatten()
            .all(|item| item.packet.sequence() != Some(0)));
    }

    #[test]
    fn a_transaction_does_not_use_up_the_turn_of_a_block() {
        let transactions = with_task([60, 60, 60, 1, 1], |rig| async move {
            let transaction = transaction(102);
            rig.feed(packet(&transaction, 0)).await;
            rig.feed(packet(&block(100), 0)).await;
            rig.next_out().await;
            // The first request came while the transaction was still held
            rig.feed(packet(&transaction, 1)).await;
            rig.feed(packet(&transaction, 2)).await;
            rig.transactions.get()
        });
        assert_eq!(transactions, 1);
    }

    #[test]
    fn a_late_packet_of_a_known_block_evicts_nothing() {
        let blocks = with_task(CALM, |rig| async move {
            rig.results.send(added(block(999))).await;
            Timer::after_millis(20).await;
            rig.feed(packet(&block(5), 0)).await;
            rig.feed(packet(&block(5), 1)).await;
            for sequence in 0..(INCOMING_PACKET_BUFFER_SIZE as u32 - 2) {
                rig.feed(packet(&block(100 + sequence), 0)).await;
            }
            rig.feed(packet(&block(999), 1)).await;
            rig.feed(packet(&block(5), 2)).await;
            rig.blocks()
        });
        assert_eq!(blocks, 1);
    }

    /// A payload that ends with the four bytes which give it the wanted CRC32C
    fn payload_with_checksum(start: &[u8], wanted: u32) -> Vec<u8> {
        let checksum = |tail: u32| {
            let payload = [start, &tail.to_le_bytes()].concat();
            let message = RadioMessage::add_block_with(1, 1, &payload).unwrap();
            message.payload_checksum().unwrap()
        };
        // The checksum is affine in the tail: solve it bit by bit
        let base = checksum(0);
        let mut rows: Vec<(u32, u32)> = (0..32)
            .map(|bit| (checksum(1 << bit) ^ base, 1 << bit))
            .collect();
        let (mut rest, mut tail) = (wanted ^ base, 0);
        for bit in 0..32 {
            let Some(i) = rows.iter().position(|row| row.0 >> bit & 1 == 1) else {
                continue;
            };
            let pivot = rows.swap_remove(i);
            for row in rows.iter_mut().filter(|row| row.0 >> bit & 1 == 1) {
                *row = (row.0 ^ pivot.0, row.1 ^ pivot.1);
            }
            if rest >> bit & 1 == 1 {
                rest ^= pivot.0;
                tail ^= pivot.1;
            }
        }
        [start, &tail.to_le_bytes()].concat()
    }

    #[test]
    fn a_short_forgery_with_the_right_checksum_leaves_the_real_fragments() {
        let blocks = with_task(CALM, |rig| async move {
            let real = block(5);
            let checksum = real.payload_checksum().unwrap();
            let forged = payload_with_checksum(&[1; 300], checksum);
            let forged = RadioMessage::add_block_with(9, 5, &forged).unwrap();
            assert_eq!(forged.payload_checksum(), Some(checksum));
            rig.feed(packet(&real, 0)).await;
            rig.feed(packet(&real, 1)).await;
            rig.feed(packet(&forged, 0)).await;
            rig.feed(packet(&forged, 1)).await;
            let before = rig.blocks();
            rig.feed(packet(&real, 2)).await;
            rig.blocks() - before
        });
        assert_eq!(blocks, 1);
    }

    #[test]
    fn only_a_block_with_accepted_signatures_hides_another_one_of_its_identity() {
        for (signatures_accepted, under_way) in [(false, 0), (false, 1), (true, 0), (true, 1)] {
            let (relayed, blocks) = with_task([60, 60, 60, 0, 200], move |rig| async move {
                let real = block(5);
                let payload = payload_with_checksum(&[1; 400], real.payload_checksum().unwrap());
                let forged = RadioMessage::add_block_with(9, 5, &payload).unwrap();
                // Packets of the real block that came before the application answers
                for index in 0..under_way {
                    rig.feed(packet(&real, index)).await;
                }
                rig.results
                    .send(MessageProcessingResult::NewBlockAdded {
                        message: forged,
                        signatures_accepted,
                        relay: true,
                    })
                    .await;
                // While the forged one waits for its relay it stands for the real one
                let relayed = rig.next_out().await;
                for index in under_way..3 {
                    rig.feed(packet(&real, index)).await;
                }
                (relayed, rig.blocks())
            });
            // It is relayed in any case
            assert_eq!(relayed.message_type(), MessageType::AddBlock as u8);
            assert_eq!(relayed.sequence(), Some(5));
            assert_eq!(blocks, !signatures_accepted as usize);
        }
    }

    #[test]
    fn a_due_relay_waits_for_the_second_free_place() {
        let (blocks, with_one_place, relayed, polls) =
            with_task([60, 60, 60, 0, 200], |rig| async move {
                rig.meet_neighbour().await;
                rig.fill_out();
                rig.results.send(added(block(5))).await;
                Timer::after_millis(50).await;
                let polls = rig.polls.get();
                Timer::after_millis(300).await;
                let polls = rig.polls.get() - polls;
                // Reception goes on meanwhile
                for index in 0..3 {
                    rig.feed(packet(&block(6), index)).await;
                }
                // The place left now belongs to the application
                rig.take_out();
                Timer::after_millis(50).await;
                let with_one_place = rig.out.len();
                rig.take_out();
                Timer::after_millis(50).await;
                let mut relayed = 0;
                while let Some(message) = rig.take_out() {
                    relayed += (message.sequence() == Some(5)) as usize;
                }
                (rig.blocks(), with_one_place, relayed, polls)
            });
        assert_eq!(blocks, 1);
        assert_eq!(with_one_place, crate::OUTGOING_MESSAGE_QUEUE_SIZE - 1);
        assert_eq!(relayed, 1);
        assert!(polls < 5, "{polls} runs while waiting");
    }

    #[test]
    fn a_due_echo_request_waits_for_room() {
        // A seed with the first echo request after one second
        let due = |seed: &u64| {
            let seed = WyRand::seed_from_u64(*seed).next_u64();
            let manager = RelayManager::<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>::with(
                &configuration([1, 60, 60, 1], scoring()),
                1,
                seed,
            );
            let wait = manager
                .calculate_next_timeout()
                .saturating_duration_since(Instant::now());
            (500..=1000).contains(&wait.as_millis())
        };
        let seed = (0..10_000).find(due).unwrap();
        let (early, late, relayed) = with_seed(seed, [1, 60, 60, 0, 200], |rig| async move {
            rig.meet_neighbour().await;
            rig.fill_out();
            Timer::after_millis(1500).await;
            // The task runs more often than a link may age
            for sequence in 0..8 {
                rig.feed(packet(&block(sequence), 0)).await;
            }
            let requests = || {
                let mut requests = 0;
                while let Some(message) = rig.take_out() {
                    requests += (message.message_type() == MessageType::RequestEcho as u8) as usize;
                }
                requests
            };
            let early = requests();
            Timer::after_millis(100).await;
            let late = requests();
            // Only over a link that is still known
            rig.results.send(added(block(50))).await;
            Timer::after_millis(100).await;
            (early, late, rig.take_out().is_some())
        });
        assert_eq!((early, late, relayed), (0, 1, true));
    }

    #[test]
    fn an_echo_pushed_out_of_its_pool_may_take_the_last_place() {
        let (before, after) = with_task(CALM, |rig| async move {
            rig.fill_out();
            rig.take_out();
            let mut before = 0;
            for node in 0..=crate::ECHO_RESPONSES_WAIT_POOL_SIZE as u32 {
                before = rig.out.len();
                rig.feed(packet(&RadioMessage::request_echo_with(10 + node), 0))
                    .await;
            }
            (before, rig.out.len())
        });
        assert_eq!(before, crate::OUTGOING_MESSAGE_QUEUE_SIZE - 1);
        assert_eq!(after, crate::OUTGOING_MESSAGE_QUEUE_SIZE);
    }

    #[test]
    fn a_question_leaves_the_last_place_to_a_message() {
        let (questions, blocks) = with_task(CALM, |rig| async move {
            rig.fill_incoming(1);
            rig.feed_busy(packet(&block(5), 0)).await;
            let free = rig.incoming.free_capacity();
            rig.feed_busy(packet(&block(5), 1)).await;
            rig.feed_busy(packet(&block(5), 2)).await;
            Timer::after_millis(20).await;
            (1 - free, rig.blocks())
        });
        assert_eq!((questions, blocks), (0, 1));
    }

    #[test]
    fn a_complete_block_waits_for_the_application_and_is_handed_over_once() {
        let (while_full, requests, blocks, polls) =
            with_task([60, 60, 60, 1, 1], |rig| async move {
                rig.fill_incoming(0);
                for index in [0, 1, 2, 2, 0] {
                    rig.feed_busy(packet(&block(5), index)).await;
                }
                let polls = rig.polls.get();
                Timer::after_millis(2500).await;
                let polls = rig.polls.get() - polls;
                let requests = rig.out.len(); // taking them out would wake the task too
                let while_full = rig.blocks();
                Timer::after_millis(50).await;
                (while_full, requests, rig.blocks(), polls)
            });
        assert_eq!((while_full, requests, blocks), (0, 0, 1));
        assert!(polls < 10, "{polls} runs while waiting");
    }

    #[test]
    fn of_several_complete_messages_the_first_one_is_handed_over_first() {
        let mut buffer = PacketBuffer::new();
        for (sequence, index) in [(6, 0), (5, 0), (5, 1), (5, 2), (6, 1), (6, 2)] {
            buffer.store(packet(&block(sequence), index), 40);
            std::thread::sleep(std::time::Duration::from_millis(1));
        }
        let mut order = Vec::new();
        while let Some(index) = buffer.complete_message() {
            order.push(buffer.take_message(index).unwrap().0.sequence().unwrap());
        }
        assert_eq!(order, [5, 6]);
    }

    #[test]
    fn a_fragment_with_a_wrong_length_does_not_spoil_a_block() {
        let blocks = with_task(CALM, |rig| async move {
            let largest = RadioMessage::add_block_with(3, 6, &[7; 2015]).unwrap();
            for (message, index, length) in [(&block(5), 1, 15), (&largest, 10, 60)] {
                let mut forged = packet(message, index);
                forged.length = length;
                rig.feed(forged).await;
                for index in 0..message.get_packet_count() {
                    rig.feed(packet(message, index)).await;
                }
            }
            rig.blocks()
        });
        assert_eq!(blocks, 2);
    }

    #[test]
    fn a_request_for_missing_packets_is_not_kept_waiting_by_relays() {
        let requests = with_task([60, 60, 60, 0, 1], |rig| async move {
            rig.meet_neighbour().await;
            rig.feed(packet(&block(5), 0)).await;
            rig.fill_out();
            let mut requests = 0;
            // Always more relays due than there is room for
            for sequence in 100..150 {
                let _ = rig.results.try_send(added(block(sequence)));
                Timer::after_millis(40).await;
                let message = rig.take_out().unwrap();
                requests +=
                    (message.message_type() == MessageType::RequestBlockPart as u8) as usize;
            }
            requests
        });
        assert!(requests > 0);
    }

    #[test]
    fn a_message_has_the_sender_and_link_quality_of_its_last_packet() {
        let mut buffer = PacketBuffer::new();
        for (index, quality) in [(2, 10), (0, 20), (1, 30)] {
            let mut packet = packet(&block(5), index);
            packet.data[1] = quality; // heard from another relay each time
            buffer.store(packet, quality);
            std::thread::sleep(std::time::Duration::from_millis(1));
        }
        let index = buffer.complete_message().unwrap();
        let (message, quality) = buffer.take_message(index).unwrap();
        assert_eq!((message.sender_node_id() as u8, quality), (30, 30));
        assert_eq!(held(&buffer), 0);
    }

    /// Everything that goes out within `millis`, by type and sequence
    async fn sent_within(rig: &Rig, millis: u64) -> Vec<(u8, Option<u32>)> {
        let end = Instant::now() + Duration::from_millis(millis);
        let mut sent = Vec::new();
        while Instant::now() < end {
            while let Some(message) = rig.take_out() {
                sent.push((message.message_type(), message.sequence()));
            }
            Timer::after_millis(10).await;
        }
        sent
    }

    #[test]
    fn a_block_handed_over_without_accepted_signatures_is_collected_but_not_asked_for() {
        // Reported as stored, with and without a relay, or not reported at all
        for relay in [Some(false), Some(true), None] {
            let (sent, blocks) = with_task([60, 60, 60, 0, 1], move |rig| async move {
                rig.meet_neighbour().await;
                for index in 0..3 {
                    rig.feed(packet(&block(5), index)).await;
                }
                if let Some(relay) = relay {
                    rig.results
                        .send(MessageProcessingResult::NewBlockAdded {
                            message: block(5),
                            signatures_accepted: false,
                            relay,
                        })
                        .await;
                }
                let mut sent = sent_within(&rig, 100).await;
                let before = rig.blocks();
                // Heard again with a gap, beside a block nobody has handed over
                rig.feed(packet(&block(5), 0)).await;
                rig.feed(packet(&block(6), 0)).await;
                sent.extend(sent_within(&rig, 1500).await);
                rig.feed(packet(&block(5), 1)).await;
                rig.feed(packet(&block(5), 2)).await;
                (sent, (before, rig.blocks()))
            });
            assert_eq!(blocks, (1, 2), "{relay:?}");
            let count = |wanted: MessageType, sequence| {
                let wanted = (wanted as u8, Some(sequence));
                sent.iter().filter(|message| **message == wanted).count()
            };
            assert_eq!(count(MessageType::RequestBlockPart, 5), 0, "{relay:?}");
            assert_eq!(count(MessageType::RequestBlockPart, 6), 1, "{relay:?}");
            let relays = (relay == Some(true)) as usize;
            assert_eq!(count(MessageType::AddBlock, 5), relays, "{relay:?}");
        }
    }

    #[test]
    fn a_new_retry_interval_counts_for_the_next_packet_only() {
        let (running, later) = with_task([60, 60, 60, 1, 1], |rig| async move {
            rig.feed(packet(&block(5), 0)).await;
            rig.configuration
                .sender()
                .send_modify(|set| set.as_mut().unwrap().retry_interval_for_missing_packets = 200);
            rig.feed(packet(&block(6), 0)).await;
            let sent = sent_within(&rig, 2500).await;
            let asked = |sequence| {
                let request = (MessageType::RequestBlockPart as u8, Some(sequence));
                sent.iter().filter(|message| **message == request).count()
            };
            (asked(5), asked(6))
        });
        assert_eq!((running, later), (1, 0));
    }

    #[test]
    fn a_block_accepted_after_it_was_handed_over_is_not_collected_again() {
        for later_answer in [false, true] {
            let blocks = with_task(CALM, move |rig| async move {
                for index in 0..3 {
                    rig.feed(packet(&block(5), index)).await;
                }
                let checksum = block(5).payload_checksum().unwrap();
                let result = if later_answer {
                    let block_type = MessageType::AddBlock as u8;
                    MessageProcessingResult::AlreadyHaveMessage(block_type, 5, checksum)
                } else {
                    added(block(5))
                };
                rig.results.send(result).await;
                sent_within(&rig, 50).await;
                for index in 0..3 {
                    rig.feed(packet(&block(5), index)).await;
                }
                rig.blocks()
            });
            assert_eq!(blocks, 1, "{later_answer}");
        }
    }
}
