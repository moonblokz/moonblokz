//! # Relay Manager - Network Topology and Forwarding Decisions
//!
//! This module implements the relay management system that maintains network topology
//! knowledge and makes intelligent forwarding decisions for messages in the mesh network.
//! It tracks connection quality between nodes and determines optimal relay paths.
//!
//! All nodes only maintain a local view of the network, without global knowledge.
//!
//! ## Architecture
//!
//! The RelayManager maintains:
//! - **Connection Matrix**: NxN grid tracking link quality between all known node pairs
//! - **Wait Pool**: Pending messages awaiting to be relayed based on timing and scoring
//! - **Echo System**: Active probing mechanism to discover and measure connections
//! - **Scoring Algorithm**: Multi-factor evaluation for relay decisions
//!
//! ## Key Components
//!
//! - **Connection Matrix**: Stores link quality (0-63) and dirty flags for each node pair
//!   - Lower 6 bits: link quality value (0 = no connection, 63 = excellent)
//!   - Upper 2 bits: dirty counter for aging and cleanup. Incremented when this node sends
//!     an echo request to detect stale connections that haven't updated recently.
//!
//! - **Echo Protocol**: Periodic broadcast-response mechanism for topology discovery
//!   - Nodes broadcast echo requests at configurable intervals
//!   - When sending an echo request, the dirty counter is incremented for all nodes in the matrix
//!   - Neighbors respond with echo replies containing connection quality data
//!   - Gathering phase collects responses within a timeout window
//!   - After gathering, nodes broadcast echo results with the received echo responses data
//!   - Echo responses and results reset the dirty counter when updating connection quality
//!
//! - **Relay Decision Logic**:
//!   - Relay decisions are made of based on connection quality to all known nodes and the list of nodes that have already relayed the message (to avoid loops)
//!   - Result can be: None (don't relay) or relay with a given delay based on score calculation (better coverage nodes relay earlier)
//!   - To be relayed messages are queued in the wait pool.
//!
//! ## Design Considerations
//!
//! - Connection matrix size is compile-time configurable (CONNECTION_MATRIX_SIZE) - hw memory limits
//! - Echo intervals and timeouts are runtime configurable - based on blockchain configuration
//! - Wait pool enables request-response pattern tracking

use core::cmp::{max, min};
use embassy_time::{Duration, Instant};
use log::log;

use rand_core::RngCore;
use rand_core::SeedableRng;
use rand_wyrand::WyRand;

use crate::random_below;
use crate::wait_pool::WaitPool;
use crate::MessageProcessingResult;
use crate::RadioConfiguration;
use crate::RadioPacket;
use crate::ECHO_RESPONSES_WAIT_POOL_SIZE;
use crate::{MessageType, RadioMessage};

/// Type alias for the connection quality matrix
///
/// A 2D array tracking link quality between all node pairs in the neighborhood.
/// However we use this data structure also in wait_pool.rs it belongs here logically
/// The matrix is indexed by a position from a separate data structures(node_connections) that maps node id's to an index.
///
/// In scoring matrix each element stores:
/// - Lower 6 bits: quality value (0-63)
/// - Upper 2 bits: dirty counter for aging stale connections (0 - fresh, 3 - aged)
///
/// # Size
/// The matrix size is fixed at compile-time by `CONNECTION_MATRIX_SIZE`,
/// limiting the maximum number of nodes that can be tracked simultaneously.
///
/// # Usage
/// Used throughout the relay manager and wait pool for network topology tracking.
pub(crate) type ConnectionMatrix =
    [[u8; crate::CONNECTION_MATRIX_SIZE]; crate::CONNECTION_MATRIX_SIZE];

/// Type alias for a single row in the connection quality matrix
///
/// Represents the connection quality values from one node to all other nodes.
/// However we use this data structure also in wait_pool.rs it belongs here logically
/// Each element stores:
/// - Lower 6 bits: quality value (0-63)
/// - Upper 2 bits: dirty counter for aging stale connections
///
/// # Size
/// The row size is fixed at compile-time by `CONNECTION_MATRIX_SIZE`,
/// matching the number of nodes tracked in the connection matrix.
///
/// # Usage
/// Used when passing individual node connection data, particularly in relay
/// scoring calculations where a sender's connections are evaluated.
pub(crate) type ConnectionMatrixRow = [u8; crate::CONNECTION_MATRIX_SIZE];

// Bitmask helpers for connection matrix cells

/// Bitmask for dirty counter bits in connection matrix cells
///
/// Upper 2 bits of each connection quality byte are used as a counter
/// to track how long a connection has been inactive, enabling cleanup.
const DIRTY_MASK: u8 = 0b1100_0000;

/// Bitmask for quality value in connection matrix cells
///
/// Lower 6 bits store the actual link quality (0-63 scale).
pub(crate) const QUALITY_MASK: u8 = 0b0011_1111;

/// Bit shift amount to access dirty counter
const DIRTY_SHIFT: u8 = 6;

///check to ensure MAX_DIRTY_COUNT fits within the dirty bits
const _: () = assert!(
    MAX_DIRTY_COUNT <= (DIRTY_MASK >> DIRTY_SHIFT),
    "MAX_DIRTY_COUNT exceeds dirty bits capacity"
);

/// The first echo request comes at a random time within these seconds after the start
///
/// A node relays only over links it has measured, so it must not wait for the echo interval of
/// a static network, which is a day. Random, because nodes start together after a power cut.
const FIRST_ECHO_REQUEST_WITHIN_SECS: u64 = 60;

/// Maximum dirty count before connection is reset to zero
///
/// Value of 3 allows for 3 missed echo cycles before connection removal,
/// providing tolerance for temporary network issues while preventing stale
/// connection accumulation.
const MAX_DIRTY_COUNT: u8 = 3;

const _: () = assert!(
    crate::CONNECTION_MATRIX_SIZE * crate::CONNECTION_MATRIX_SIZE <= u32::MAX as usize,
    "CONNECTION_MATRIX_SIZE^2 must fit in u32"
);

/// Result of evaluating whether to relay a message
///
/// Returned by the relay manager to indicate the decision on forwarding
/// a received message.
/// the default use-case for this item is to report back relayed messages, so the smaller variants are not a real problem here.
#[allow(clippy::large_enum_variant)]
pub(crate) enum RelayResult {
    /// No action needed
    None,

    /// Send a new message to the network
    SendMessage(RadioMessage),

    /// Message was already processed (duplicate)
    AlreadyHaveMessage,
}

/// Creates an empty connection quality array
///
/// Helper function to initialize connection arrays with zeros.
const fn empty_connections() -> ConnectionMatrixRow {
    [0; crate::CONNECTION_MATRIX_SIZE]
}

/// A queued echo response awaiting transmission
///
/// Echo responses are not sent immediately when an echo request is received.
/// Instead, they are queued with a random delay to avoid network congestion
/// when many nodes simultaneously respond to the same echo request.
///
/// # Fields
///
/// * `send_time` - Scheduled time to send this echo response
/// * `target_node_id` - Node ID to send the echo response to
/// * `link_quality` - Measured link quality value to report (0-63)
///
/// # Timing Strategy
///
/// Each echo response is given a random delay up to half of `echo_gathering_timeout`.
/// This staggers responses across time, preventing burst traffic that could overwhelm
/// the network when many nodes receive the same echo request broadcast.
#[derive(Copy, Clone)]
struct EchoResponseWaitPoolItem {
    /// Scheduled time when this echo response should be sent
    send_time: Instant,

    /// Target node ID to send the echo response to
    target_node_id: u32,

    /// Link quality value to report in the echo response (0-63)
    link_quality: u8,
}

impl EchoResponseWaitPoolItem {
    /// Creates a new echo response wait pool item
    ///
    /// # Arguments
    ///
    /// * `send_time` - When to send this echo response
    /// * `target_node_id` - Node to send the response to
    /// * `link_quality` - Link quality value to report
    fn with(send_time: Instant, target_node_id: u32, link_quality: u8) -> Self {
        Self {
            send_time,
            target_node_id,
            link_quality,
        }
    }
}

/// Relayed block requests that are remembered; about 200 B
const RELAYED_REQUESTS_SIZE: usize = 12;

/// How long a relayed block request is not relayed again. Shorter than the 120 s after which a
/// blockchain repeats its request (ID 8 of the chain configuration): the repetition has to pass.
const RELAYED_REQUEST_SECS: u32 = 90;

/// A block request that was relayed lately
#[derive(Copy, Clone)]
struct RelayedRequest {
    sequence: u32,
    /// The first bytes of the hash
    hash: [u8; 8],
    /// Second since the start at which it is forgotten; 0: a free place
    until: u32,
}

/// Relay Manager - Network Topology Tracking and Forwarding Coordinator
///
/// Manages the connection quality matrix, echo protocol, and makes intelligent
/// relay decisions for message forwarding in the mesh network.
///
/// # Structure
///
/// - **Connection Matrix**: NxN grid tracking link quality between all known nodes
/// - **Wait Pool**: Pending messages awaiting relaying based on timing and scoring
/// - **Echo System**: Active network probing to discover and measure connections
///
/// # Generic Parameters
///
/// * `CONNECTION_MATRIX_SIZE` - Maximum number of nodes to track in the matrix
/// * `WAIT_POOL_SIZE` - Maximum number of messages waiting for relaying
pub(crate) struct RelayManager<const CONNECTION_MATRIX_SIZE: usize, const WAIT_POOL_SIZE: usize> {
    /// Connection quality matrix (NxN)
    ///
    /// Lower 6 bits: quality (0-63), upper 2 bits: dirty counter.
    connection_matrix: ConnectionMatrix,

    /// Node IDs corresponding to matrix indices
    ///
    /// Maps matrix index to actual node ID in the network.
    connection_matrix_nodes: [u32; CONNECTION_MATRIX_SIZE],

    /// Number of known nodes in the network
    connected_nodes_count: usize,

    /// Wait pool for messages waiting for relaying
    wait_pool: WaitPool<WAIT_POOL_SIZE, CONNECTION_MATRIX_SIZE>,

    /// Buffered echo responses waiting to be sent
    ///
    /// Each slot holds an optional echo response scheduled for future transmission.
    /// Echo responses are delayed randomly to prevent network congestion.
    echo_responses_wait_pool: [Option<EchoResponseWaitPoolItem>; ECHO_RESPONSES_WAIT_POOL_SIZE],

    /// Block requests relayed lately, so that one that nobody can answer does not go round for ever
    relayed_requests: [RelayedRequest; RELAYED_REQUESTS_SIZE],

    /// Next scheduled time to send an echo request
    next_echo_request_time: Instant,

    /// End time for current echo gathering phase (if active)
    echo_gathering_end_time: Option<Instant>,

    /// Minimum minutes between echo broadcasts
    echo_request_minimal_interval: u16,

    /// Target number of timeouts between echoes for the visible parts of the network (adaptive)
    echo_messages_target_interval: u8,

    /// Seconds to wait for echo responses after broadcasting request
    echo_gathering_timeout: u8,

    /// This node's unique network identifier
    own_node_id: u32,

    /// Random number generator for timing jitter
    rng: WyRand,
}

impl<const CONNECTION_MATRIX_SIZE: usize, const WAIT_POOL_SIZE: usize>
    RelayManager<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>
{
    /// Creates a new RelayManager
    ///
    /// Initializes the connection matrix with this node as the first entry
    /// and schedules the first echo request.
    ///
    /// # Arguments
    ///
    /// * `configuration` - Intervals of the echo messages and the values for relaying
    /// * `own_node_id` - This node's unique identifier
    /// * `rng_seed` - Seed for random number generation
    pub(crate) fn with(
        configuration: &RadioConfiguration,
        own_node_id: u32,
        rng_seed: u64,
    ) -> Self {
        let mut rng = WyRand::seed_from_u64(rng_seed);
        let mut result = RelayManager {
            connection_matrix: [[0; crate::CONNECTION_MATRIX_SIZE]; crate::CONNECTION_MATRIX_SIZE],
            connection_matrix_nodes: [0; CONNECTION_MATRIX_SIZE],
            connected_nodes_count: 1, // Start with one node (own node)

            wait_pool: WaitPool::with(
                configuration.relay_position_delay as u64,
                configuration.scoring_matrix.clone(),
                rng.next_u64(),
            ),
            echo_responses_wait_pool: [None; ECHO_RESPONSES_WAIT_POOL_SIZE],
            relayed_requests: [RelayedRequest {
                sequence: 0,
                hash: [0; 8],
                until: 0,
            }; RELAYED_REQUESTS_SIZE],
            next_echo_request_time: Instant::now()
                + Duration::from_secs(random_below(&mut rng, FIRST_ECHO_REQUEST_WITHIN_SECS)),
            echo_gathering_end_time: None,
            echo_request_minimal_interval: 1,
            echo_messages_target_interval: 0,
            echo_gathering_timeout: 0,
            own_node_id,
            rng,
        };
        result.configure(configuration);
        result.connection_matrix_nodes[0] = own_node_id; // Initialize the first node as own_node_id
        result.connection_matrix[0][0] = 63; // Self-connection with max quality
        result
    }

    /// Takes over new values for what is decided from now on; deadlines that run already stay
    pub(crate) fn configure(&mut self, configuration: &RadioConfiguration) {
        // Without a minimum the node would send echo requests without a pause
        self.echo_request_minimal_interval = configuration.echo_request_minimal_interval.max(1);
        self.echo_messages_target_interval = configuration.echo_messages_target_interval;
        self.echo_gathering_timeout = configuration.echo_gathering_timeout;
        self.wait_pool.configure(
            configuration.relay_position_delay,
            &configuration.scoring_matrix,
        );
    }

    /// Calculates the next timeout instant for timed tasks
    ///
    /// Determines the earliest time when a timed event needs to be processed,
    /// considering all pending activities: echo requests, echo gathering, wait
    /// pool activations, and queued echo responses.
    ///
    /// # Returns
    /// The earliest `Instant` when a timeout-based action is required
    ///
    /// # Used By
    /// The main loop uses this to set Embassy timer durations for efficient
    /// async waiting without busy polling.
    pub(crate) fn calculate_next_timeout(&self) -> Instant {
        let mut min_timeout = self.next_echo_request_time;
        if let Some(timeout) = self.echo_gathering_end_time {
            min_timeout = min(min_timeout, timeout);
        }
        if let Some(timeout) = self.wait_pool.next_activation_time() {
            min_timeout = min(min_timeout, timeout);
        }

        for item in self.echo_responses_wait_pool.iter().flatten() {
            min_timeout = min(min_timeout, item.send_time);
        }
        min_timeout
    }

    /// Adds an echo response to the wait pool with random delay
    ///
    /// Queues an echo response to be sent after a random delay. This staggers
    /// echo replies to avoid network congestion when many nodes respond to
    /// the same echo request simultaneously.
    ///
    /// # Arguments
    /// * `node_id` - Target node ID to send the echo response to
    /// * `quality` - Link quality value to report in the echo
    ///
    /// # Returns
    /// * `None` - Echo was queued successfully
    /// * `Some(RadioMessage)` - Pool was full, returns displaced echo to send immediately
    ///
    /// # Behavior
    /// - Adds random delay up to half of echo_gathering_timeout(that is measured in minutes).
    /// - If pool is full, displaces the echo with the earliest send time (because we send the oldest one immediately)
    /// - Displaced echo is returned for immediate transmission
    fn add_echo_response(&mut self, node_id: u32, quality: u8) -> Option<RadioMessage> {
        let send_time = Instant::now()
            + Duration::from_secs(random_below(
                &mut self.rng,
                self.echo_gathering_timeout as u64 * 60 / 2,
            )); // Random delay up to half of echo_gathering_timeout in seconds
        for slot in self.echo_responses_wait_pool.iter_mut() {
            if slot.is_none() {
                *slot = Some(EchoResponseWaitPoolItem::with(send_time, node_id, quality));
                return None;
            }
        }

        // Pool full, replace the item with the earliest send time
        // Because the code runs on single-threaded executor we can assume every slot is filled
        let mut next_index = 0;
        let mut next_end_time = Instant::now();
        for (i, slot) in self.echo_responses_wait_pool.iter().enumerate() {
            if let Some(item) = slot {
                if i == 0 || item.send_time < next_end_time {
                    next_end_time = item.send_time;
                    next_index = i;
                }
            }
        }
        let mut result = None;
        log!(
            log::Level::Debug,
            "Echo responses wait pool full, replacing oldest entry."
        );
        if let Some(old_item) = &self.echo_responses_wait_pool[next_index] {
            result = Some(RadioMessage::echo_with(
                self.own_node_id,
                old_item.target_node_id,
                old_item.link_quality,
            ));
        }
        self.echo_responses_wait_pool[next_index] =
            Some(EchoResponseWaitPoolItem::with(send_time, node_id, quality));

        result
    }

    /// Processes time-based tasks and returns messages to send
    ///
    /// Checks all time-based activities and generates messages when timeouts
    /// expire. This includes echo requests, echo results, wait pool activations,
    /// and queued echo responses.
    ///
    /// # Returns
    /// * `RelayResult::SendMessage` - A message is ready to be transmitted
    /// * `RelayResult::None` - No time-based action is due yet
    ///
    /// # Tasks Processed
    /// 1. **Echo Request**: Broadcasts topology discovery at configured intervals
    /// 2. **Echo Result**: Broadcasts aggregated connection results after gathering phase
    /// 3. **Wait Pool**: Activates messages whose relay delay has expired
    /// 4. **Echo Responses**: Sends queued echo replies when their delay expires
    ///
    /// # Timing
    /// - Echo requests: Adaptive interval based on network size
    /// - Echo results: After echo_gathering_timeout window
    /// - Wait pool: Per-message calculated delay based on relay position
    /// - Echo responses: Random delay up to the half of echo_gathering_timeout
    pub(crate) fn process_timed_tasks(&mut self) -> RelayResult {
        //send a request_echo periodically
        if Instant::now() >= self.next_echo_request_time {
            log::debug!("Sending echo request");
            // Calculate adaptive echo request interval based on network size. This calculation will never overflow as CONNECTION_MATRIX_SIZE is limited to small numbers (hardware limitation, because of memory size). We don't use checks for optimal performance.
            // Echo request + Echo responses + Echo results
            let message_count = if self.connected_nodes_count == 0 {
                1 // minimum
            } else {
                max(
                    2 * self.connected_nodes_count
                        + self.connected_nodes_count * (self.connected_nodes_count - 1),
                    1,
                )
            };
            let echo_request_interval =
                random_below(
                    &mut self.rng,
                    2 * max(
                        self.echo_messages_target_interval as u64 * message_count as u64,
                        self.echo_request_minimal_interval as u64 * 60,
                    ),
                ) + random_below(&mut self.rng, self.echo_gathering_timeout as u64 * 60);

            self.echo_gathering_end_time =
                Some(Instant::now() + Duration::from_secs(self.echo_gathering_timeout as u64 * 60)); //multiply by 60 to convert minutes to seconds

            // Send an echo request to all connected nodes
            let echo_request = RadioMessage::request_echo_with(self.own_node_id);

            // Increment dirty counter for all nodes in connection matrix
            log::trace!("Sending echo request, updating dirty counters for all nodes");
            for sender_index in 0..self.connected_nodes_count {
                for receiver_index in 0..self.connected_nodes_count {
                    // Skip the diagonal (sender to itself)
                    if sender_index == receiver_index {
                        continue;
                    }
                    let value = self.connection_matrix[sender_index][receiver_index];

                    // Skip if connection is already zero (no point in aging non-existent connections)
                    if value == 0 {
                        continue;
                    }

                    // get the upper 2 bits of the value as a small counter
                    let mut counter = (value & DIRTY_MASK) >> DIRTY_SHIFT;
                    counter = counter.saturating_add(1);
                    // If counter exceeds MAX_DIRTY_COUNT, zero the connection matrix cell
                    if counter > MAX_DIRTY_COUNT {
                        self.connection_matrix[sender_index][receiver_index] = 0;
                    } else {
                        // preserve existing link quality bits, update only the dirty counter
                        // The qualities will be updated when we receive echo responses and echo results
                        self.connection_matrix[sender_index][receiver_index] =
                            (counter << DIRTY_SHIFT) | (value & QUALITY_MASK);
                    }
                }
            }

            self.next_echo_request_time =
                Instant::now() + Duration::from_secs(echo_request_interval);
            return RelayResult::SendMessage(echo_request);
        }

        //if we are in echo gathering phase, check if timeout passed and send echo results
        if Instant::now() >= self.echo_gathering_end_time.unwrap_or(Instant::MAX) {
            log::debug!("Echo gathering timeout passed, sending echo results");
            // If echo gathering timeout has passed, reset the echo gathering end time
            self.echo_gathering_end_time = None;
            // Send an echo result message with the current connection matrix
            let mut echo_result = RadioMessage::echo_result_with(self.own_node_id);
            for i in 1..self.connected_nodes_count {
                let neighbor_node = self.connection_matrix_nodes[i];
                let send_link_matrix_item = self.connection_matrix[0][i];
                let receive_link_matrix_item = self.connection_matrix[i][0];
                let send_link_quality = send_link_matrix_item & QUALITY_MASK;
                let receive_link_quality = receive_link_matrix_item & QUALITY_MASK;
                if (send_link_matrix_item & DIRTY_MASK == 0
                    || receive_link_matrix_item & DIRTY_MASK == 0)
                    && (send_link_quality != 0 || receive_link_quality != 0)
                    && echo_result
                        .add_echo_result_item(
                            neighbor_node,
                            send_link_quality,
                            receive_link_quality,
                        )
                        .is_err()
                {
                    log::warn!("Echo result message full, cannot add more items");
                    break;
                }
            }
            return RelayResult::SendMessage(echo_result);
        }

        // Of relays and echo responses the one that is due for longest goes first
        let echo_response = (0..self.echo_responses_wait_pool.len())
            .filter_map(|i| Some((self.echo_responses_wait_pool[i].as_ref()?.send_time, i)))
            .min()
            .filter(|&(due, _)| due <= Instant::now());
        let relay_due = self.wait_pool.next_activation_time();
        if let Some((_, i)) = echo_response.filter(|&(due, _)| relay_due.is_none_or(|r| due < r)) {
            if let Some(item) = self.echo_responses_wait_pool[i].take() {
                return RelayResult::SendMessage(RadioMessage::echo_with(
                    self.own_node_id,
                    item.target_node_id,
                    item.link_quality,
                ));
            }
        }

        // Process wait pool items
        if let Some(mut message) = self.wait_pool.get_next_activated_message() {
            message.set_sender_node_id(self.own_node_id);
            if let Some(sequence) = message.sequence() {
                log::debug!("Sending relayed message: sequence: {}", sequence);
            }
            return RelayResult::SendMessage(message);
        }

        RelayResult::None
    }

    /// Updates connection matrix based on received radio packet
    ///
    /// Records the link quality from the sender to this node and updates the
    /// wait pool with the sender's connection information. This is called for
    /// every received packet to maintain fresh connection data.
    ///
    /// # Arguments
    /// * `packet` - The received radio packet
    /// * `link_quality` - Measured link quality of the received packet (0-63)
    ///
    /// # Updates
    /// - Connection matrix: sender -> own node link quality
    /// - Wait pool: Provides sender's connection vector for relay scoring
    pub(crate) fn process_received_packet(&mut self, packet: &RadioPacket, link_quality: u8) {
        log::trace!(
            "Processing received packet from node {}, link quality {}",
            packet.sender_node_id(),
            link_quality
        );
        //Linear search is fine here, as CONNECTION_MATRIX_SIZE is limited to small numbers (hardware limitation, because of memory size). We don't use more complex data structures for optimal performance.
        let sender_index = self.index_of(packet.sender_node_id()).unwrap_or(0);
        let sender_connections = if sender_index > 0 {
            self.connection_matrix[sender_index][0] = link_quality; //also reset dirty counter to 0
            self.connection_matrix[sender_index]
        } else {
            empty_connections()
        };

        // Update the wait pool too
        self.wait_pool.update_message(
            |waiting| packet.same_message(waiting.payload()),
            &self.connection_matrix,
            &self.connection_matrix[0],
            &sender_connections,
        );
    }

    /// Processes a received message and updates network state
    ///
    /// Main entry point for handling received messages. Updates the connection
    /// matrix, processes protocol messages (echo, echo result), and checks for
    /// duplicates in the wait pool.
    ///
    /// # Arguments
    /// * `message` - The received radio message
    /// * `last_link_quality` - Link quality of the last received packet (0-63)
    ///
    /// # Returns
    /// * `RelayResult::SendMessage` - Generated response (e.g., echo reply)
    /// * `RelayResult::AlreadyHaveMessage` - Message is duplicate, already in wait pool
    /// * `RelayResult::None` - Message processed, no immediate action
    ///
    /// # Processing Steps
    /// 1. Add sender to connection matrix if unknown
    /// 2. Handle echo protocol messages (request, response, result)
    /// 3. Update connection matrix with link quality data
    /// 4. Check for duplicates in wait pool
    /// 5. Return appropriate result
    ///
    /// # Connection Matrix Management
    /// - New nodes are added when space available
    /// - When full, replaces lowest quality connection
    /// - Notifies wait pool when nodes are replaced
    pub(crate) fn process_received_message(
        &mut self,
        message: &RadioMessage,
        last_link_quality: u8,
    ) -> RelayResult {
        // find the connection matrix index for the sender node
        // Linear search is fine here, as CONNECTION_MATRIX_SIZE is limited to small numbers (hardware limitation, because of memory size). We don't use more complex data structures for optimal performance.
        let mut sender_index_opt = self.index_of(message.sender_node_id());
        if sender_index_opt.is_none() {
            log::trace!(
                "Adding new sender node to connection matrix: {}",
                message.sender_node_id()
            );
            // If the sender node is not in the connection matrix, add it
            if self.connected_nodes_count < CONNECTION_MATRIX_SIZE {
                sender_index_opt = Some(self.connected_nodes_count);
                // Initialize self-connection only; defer link qualities to echo traffic
                self.connection_matrix[self.connected_nodes_count][self.connected_nodes_count] = 63;
                self.connection_matrix_nodes[self.connected_nodes_count] = message.sender_node_id();
                self.connected_nodes_count += 1;
            } else {
                log::trace!("Connection matrix full, finding lowest quality node to replace");
                //find the node with the lowest link quality and replace it
                let mut lowest_quality_index = CONNECTION_MATRIX_SIZE;
                let mut lowest_quality = 255;
                for (i, cell) in self.connection_matrix[0].iter().enumerate().skip(1) {
                    // The sending link quality; for a node that has not reported it yet, what
                    // was measured here
                    let value = match cell & QUALITY_MASK {
                        0 => self.connection_matrix[i][0] & QUALITY_MASK,
                        quality => quality,
                    };
                    if value < lowest_quality || lowest_quality_index == CONNECTION_MATRIX_SIZE {
                        lowest_quality = value;
                        lowest_quality_index = i;
                    }
                }

                // If we found a node with lower link quality, replace it
                if lowest_quality < last_link_quality {
                    log::trace!(
                        "Replacing node {} with new node {} in connection matrix",
                        self.connection_matrix_nodes[lowest_quality_index],
                        message.sender_node_id()
                    );
                    sender_index_opt = Some(lowest_quality_index);
                    // Notify wait pool that a connection matrix item has changed
                    self.wait_pool
                        .connection_matrix_item_changed(lowest_quality_index);
                    self.connection_matrix_nodes[lowest_quality_index] = message.sender_node_id();
                    // Neither direction of the old node's links belongs to the new one
                    self.connection_matrix[lowest_quality_index] = empty_connections();
                    for row in self.connection_matrix.iter_mut() {
                        row[lowest_quality_index] = 0;
                    }
                    self.connection_matrix[lowest_quality_index][lowest_quality_index] = 63;
                    self.connection_matrix[lowest_quality_index][0] = last_link_quality;
                }
            }
        }

        let sender_index = if let Some(index) = sender_index_opt {
            index
        } else {
            // No place for the sender: nothing to learn about links, but a copy is still a copy
            return self.check_wait_pool(message, &empty_connections());
        };

        // If message is an echo_request, send a reply echo message
        if message.message_type() == MessageType::RequestEcho as u8 {
            log::trace!(
                "Received echo request from node {}, preparing reply",
                message.sender_node_id()
            );

            //send a reply echo message
            let result_opt = self.add_echo_response(message.sender_node_id(), last_link_quality);

            if let Some(result) = result_opt {
                return RelayResult::SendMessage(result);
            }

            return RelayResult::None;
        }

        // If message is an echo_response
        if message.message_type() == MessageType::Echo as u8 {
            log::trace!(
                "Received echo response from node {}, updating connection matrix",
                message.sender_node_id()
            );
            if let Some((target_node, link_quality)) = message.get_echo_data() {
                // A node has no link to itself
                let target_index_opt = self.index_of(target_node).filter(|&i| i != sender_index);
                if let Some(target_index) = target_index_opt {
                    // Update the connection matrix with the link quality
                    // Record last link quality from sender to self (column 0)
                    // also reset dirty counter to 0
                    self.connection_matrix[sender_index][0] = last_link_quality;
                    // Record echo-reported link from target -> sender (row: target, col: sender)
                    // also reset dirty counter to 0
                    // a value out of range would set the dirty counter
                    self.connection_matrix[target_index][sender_index] =
                        link_quality.min(QUALITY_MASK);
                }
            }
        }

        //If message is an echo_result
        if message.message_type() == MessageType::EchoResult as u8 {
            log::trace!(
                "Received echo result from node {}, updating connection matrix",
                message.sender_node_id()
            );
            if let Some(iterator) = message.get_echo_result_data_iterator() {
                for echo_result_item in iterator {
                    let mut target_index_opt = self.index_of(echo_result_item.neighbor_node);
                    if target_index_opt.is_none() {
                        //add to connection matrix if there is space
                        if self.connected_nodes_count < CONNECTION_MATRIX_SIZE {
                            target_index_opt = Some(self.connected_nodes_count);
                            // Initialize self-connection only; defer link qualities to echo traffic
                            self.connection_matrix[self.connected_nodes_count]
                                [self.connected_nodes_count] = 63;
                            self.connection_matrix_nodes[self.connected_nodes_count] =
                                echo_result_item.neighbor_node;
                            self.connected_nodes_count += 1;
                        }
                    }
                    // a value out of range would set the dirty counter
                    let send_link_quality = echo_result_item.send_link_quality.min(QUALITY_MASK);
                    let receive_link_quality =
                        echo_result_item.receive_link_quality.min(QUALITY_MASK);
                    // A node has no link to itself
                    if let Some(target_index) = target_index_opt.filter(|&i| i != sender_index) {
                        // Update the connection matrix with the link quality and reset dirty counter to 0
                        self.connection_matrix[sender_index][target_index] = send_link_quality;
                        self.connection_matrix[target_index][sender_index] = receive_link_quality;
                    }
                }
            }
        }

        // At this point we do not record any new messages, we only will handle them if we get them
        // from the application layer after checking
        let sender_connections = self.connection_matrix[sender_index];
        self.check_wait_pool(message, &sender_connections)
    }

    /// Recognises a message that waits for relaying, or that a waiting one answers
    fn check_wait_pool(
        &mut self,
        message: &RadioMessage,
        sender_connections: &ConnectionMatrixRow,
    ) -> RelayResult {
        if !self.wait_pool.contains_message_or_reply(message) {
            return RelayResult::None;
        }
        log::trace!(
            "Received already received message from node {}, updating wait pool",
            message.sender_node_id()
        );
        self.wait_pool.update_message(
            |waiting| waiting == message,
            &self.connection_matrix,
            &self.connection_matrix[0],
            sender_connections,
        );
        RelayResult::AlreadyHaveMessage
    }

    /// The place of a node in the connection matrix
    ///
    /// Only the places in use count: an unused one holds 0, the identifier of node #0.
    /// A linear search is enough for the small matrix.
    fn index_of(&self, node_id: u32) -> Option<usize> {
        self.connection_matrix_nodes[..self.connected_nodes_count]
            .iter()
            .position(|&id| id == node_id)
    }

    /// Adds a new message to the wait pool, with what its sender reaches as already covered
    fn relay(&mut self, message: RadioMessage) {
        let sender_index = self.index_of(message.sender_node_id()).unwrap_or(0);
        let sender_connections = if sender_index > 0 {
            self.connection_matrix[sender_index]
        } else {
            empty_connections()
        };
        self.wait_pool.add_or_update_message(
            message,
            &self.connection_matrix,
            &self.connection_matrix[0],
            &sender_connections,
            None,
        );
    }

    /// Processes message handling results from application layer
    ///
    /// Handles the outcome of message processing by the application, adding
    /// appropriate messages to the wait pool for relay or response. This is
    /// the bridge between application logic and relay decisions.
    ///
    /// # Arguments
    /// * `result` - The processing result from the application layer
    ///
    /// # Handled Results
    /// - **RequestedBlockNotFound**: Add request for missing block to wait pool
    /// - **RequestedBlockFound**: Add found block to wait pool for relay
    /// - **RequestedBlockPartsFound**: Add block parts response for specific requestor
    /// - **NewBlockAdded**: Relay the new block to the network, if the application wants it
    /// - **NewTransactionAdded**: Relay new transaction to network
    /// - **SendReplyTransaction**: Send transaction as reply to mempool request
    /// - **NewSupportAdded**: Relay support signature to network
    ///
    pub(crate) fn process_processing_result(&mut self, result: MessageProcessingResult) {
        match result {
            MessageProcessingResult::RequestedBlockNotFound(sequence, block_hash) => {
                if !self.remember_request(sequence, &block_hash) {
                    log::debug!("Block request not relayed again: sequence {}", sequence);
                    return;
                }
                log::trace!(
                    "Requested block not found, adding a request for it to wait pool: sequence {}",
                    sequence
                );
                self.wait_pool.add_or_update_message(
                    RadioMessage::request_full_block_with(self.own_node_id, sequence, &block_hash),
                    &self.connection_matrix,
                    &self.connection_matrix[0],
                    &empty_connections(),
                    None,
                );
            }
            MessageProcessingResult::RequestedBlockFound(message) => {
                log::trace!(
                    "Requested block found, adding relaying to wait pool for relay: sequence {}",
                    message.sequence().unwrap_or(0)
                );
                self.wait_pool.add_or_update_message(
                    message,
                    &self.connection_matrix,
                    &self.connection_matrix[0],
                    &empty_connections(),
                    None,
                );
            }
            MessageProcessingResult::RequestedBlockPartsFound(message, requestor_node) => {
                log::trace!(
                    "Requested block parts found, adding relaying to wait pool for relay: sequence {}, requestor {}",
                    message.sequence().unwrap_or(0),
                    requestor_node
                );
                let requestor_index = self.index_of(requestor_node).unwrap_or(0);
                if requestor_index > 0 {
                    self.wait_pool.add_or_update_message(
                        message,
                        &self.connection_matrix,
                        &self.connection_matrix[0],
                        &empty_connections(),
                        Some(requestor_index),
                    );
                }
            }
            MessageProcessingResult::NewBlockAdded { relay: false, .. } => {}
            MessageProcessingResult::NewBlockAdded { message, .. } => {
                log::trace!(
                    "New block added, adding relaying to wait pool for relay: sequence {}",
                    message.sequence().unwrap_or(0)
                );
                self.relay(message);
            }
            MessageProcessingResult::NewTransactionAdded(message) => {
                log::trace!(
                    "New transaction added, adding relaying to wait pool for relay: sequence {}",
                    message.sequence().unwrap_or(0)
                );
                self.relay(message);
            }
            MessageProcessingResult::SendReplyTransaction(message) => {
                log::trace!(
                    "Sending reply transaction, adding relaying to wait pool for relay: sequence {}",
                    message.sequence().unwrap_or(0)
                );
                self.wait_pool.add_or_update_message(
                    message,
                    &self.connection_matrix,
                    &self.connection_matrix[0],
                    &empty_connections(),
                    None,
                );
            }
            MessageProcessingResult::NewSupportAdded(message) => {
                log::trace!("New support added, adding relaying to wait pool for relay.");
                self.relay(message);
            }
            MessageProcessingResult::AlreadyHaveMessage(_, _, _) => { /*We don't have tasks for already processed messages here. */
            }
            #[cfg(feature = "connection-matrix-logging")]
            MessageProcessingResult::RequestConnectionMatrixIntoLog => {
                self.log_connection_matrix();
            }
        }
    }

    /// Remembers a block request that is to be relayed; `false` if it must not be relayed, because
    /// it was lately, or because every place is taken. Overwriting one would let that one go
    /// round again.
    fn remember_request(&mut self, sequence: u32, block_hash: &[u8; 32]) -> bool {
        let now = Instant::now().as_secs() as u32;
        let hash = *block_hash.first_chunk().unwrap_or(&[0; 8]);
        let mut remembered = self.relayed_requests.iter().filter(|r| r.until > now);
        if remembered.any(|r| r.sequence == sequence && r.hash == hash) {
            return false;
        }
        let free = self.relayed_requests.iter_mut().find(|r| r.until <= now);
        free.map(|place| {
            *place = RelayedRequest {
                sequence,
                hash,
                until: now + RELAYED_REQUEST_SECS,
            }
        })
        .is_some()
    }

    #[cfg(feature = "connection-matrix-logging")]
    /// Logs the current connection matrix in an encoded format. This method is for debug purposes only and can be enabled via the "connection-matrix-logging" feature.
    fn log_connection_matrix(&self) {
        /// Maximum number of encoded values per log line before breaking to a new line
        const MAX_VALUES_PER_LINE: usize = 100;

        /// Encoder table: maps 0-63 to safe characters (A-Z, a-z, 0-9, -, _)
        const ENCODER_TABLE: [u8; 64] =
            *b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";

        log::info!(
            "*TM9* Logging Connection Matrix, node_count: {}",
            self.connected_nodes_count
        );

        for row in 0..self.connected_nodes_count {
            let node_id = self.connection_matrix_nodes[row];

            // Encode all values for this row in chunks
            let mut col = 0;
            while col < self.connected_nodes_count {
                // Build encoded string for this chunk
                let mut buffer: [u8; MAX_VALUES_PER_LINE] = [0; MAX_VALUES_PER_LINE];
                let chunk_end = min(col + MAX_VALUES_PER_LINE, self.connected_nodes_count);
                let chunk_len = chunk_end - col;

                for (i, c) in (col..chunk_end).enumerate() {
                    let value = self.connection_matrix[row][c] & QUALITY_MASK; // Get lower 6 bits
                    buffer[i] = ENCODER_TABLE[value as usize];
                }

                // Safety: buffer contains only ASCII characters from ENCODER_TABLE
                let encoded_str = core::str::from_utf8(&buffer[..chunk_len]).unwrap_or("");

                log::info!(
                    "*TM9* connection_matrix_row: {}, values:{}",
                    node_id,
                    encoded_str
                );

                col = chunk_end;
            }
        }
        log::info!("*TM9* Logging Connection Matrix ended");
    }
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
    use crate::test_support::configuration;
    use crate::{MessageProcessingResult, RadioMessage, ScoringMatrix};

    const OWN_ID: u32 = 1;

    fn test_scoring_matrix() -> ScoringMatrix {
        // Simple matrix with uniform weights so scores are > 0
        ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0)
    }

    fn new_manager<const N: usize, const W: usize>() -> RelayManager<N, W> {
        RelayManager::with(&configuration([1; 4], test_scoring_matrix()), OWN_ID, 42)
    }

    #[test]
    fn echo_request_receives_and_queues_reply() {
        const N: usize = 8;
        const W: usize = 4;
        let mut rm = new_manager::<N, W>();
        let sender_id = 2u32;
        let last_lq = 10u8;

        let req = RadioMessage::request_echo_with(sender_id);
        let res = rm.process_received_message(&req, last_lq);

        // With echo pooling, no immediate echo is sent
        match res {
            RelayResult::None => {}
            other => panic!(
                "Expected None (pooled echo), got: {:?}",
                core::mem::discriminant(&other)
            ),
        }

        // Sender should be inserted at index 1 (index 0 is own node)
        let sender_index = 1usize;
        // Dirty counter should NOT be incremented when receiving echo request
        assert_eq!(rm.connection_matrix[sender_index][0] & DIRTY_MASK, 0);
        assert_eq!(rm.connection_matrix[sender_index][0] & QUALITY_MASK, 0);

        // An echo response should be queued in the wait pool
        let has_pooled_echo = rm
            .echo_responses_wait_pool
            .iter()
            .flatten()
            .any(|item| item.target_node_id == sender_id && item.link_quality == last_lq);
        assert!(has_pooled_echo, "expected an echo response to be queued");
    }

    #[test]
    fn sending_echo_request_increments_dirty_counters() {
        const N: usize = 8;
        const W: usize = 4;
        let mut rm = new_manager::<N, W>();

        // Manually register some nodes with quality values
        let node2_id = 2u32;
        let node3_id = 3u32;
        rm.connection_matrix_nodes[1] = node2_id;
        rm.connection_matrix_nodes[2] = node3_id;
        rm.connected_nodes_count = 3;

        // Set some quality values without dirty counters, including from own_node (index 0)
        rm.connection_matrix[0][1] = 10; // own_node -> node2
        rm.connection_matrix[0][2] = 15; // own_node -> node3
        rm.connection_matrix[1][0] = 20; // node2 -> own_node
        rm.connection_matrix[1][2] = 30; // node2 -> node3
        rm.connection_matrix[2][0] = 40; // node3 -> own_node
        rm.connection_matrix[2][1] = 50; // node3 -> node2

        // Verify initial state - no dirty counters
        assert_eq!(rm.connection_matrix[0][1] & DIRTY_MASK, 0);
        assert_eq!(rm.connection_matrix[0][2] & DIRTY_MASK, 0);
        assert_eq!(rm.connection_matrix[1][0] & DIRTY_MASK, 0);
        assert_eq!(rm.connection_matrix[1][2] & DIRTY_MASK, 0);
        assert_eq!(rm.connection_matrix[2][0] & DIRTY_MASK, 0);
        assert_eq!(rm.connection_matrix[2][1] & DIRTY_MASK, 0);

        // Force the next echo request time to trigger immediately
        rm.next_echo_request_time = Instant::now();

        // Call process_timed_tasks which should send echo request and increment dirty counters
        let result = rm.process_timed_tasks();

        // Should return SendMessage with RequestEcho
        match result {
            RelayResult::SendMessage(msg) => {
                assert_eq!(msg.message_type(), MessageType::RequestEcho as u8);
            }
            other => panic!(
                "Expected SendMessage, got: {:?}",
                core::mem::discriminant(&other)
            ),
        }

        // Now verify dirty counters are incremented and quality values preserved for ALL connections
        // Including connections from own_node (index 0)
        assert_eq!(rm.connection_matrix[0][1] & DIRTY_MASK, 1 << DIRTY_SHIFT);
        assert_eq!(rm.connection_matrix[0][1] & QUALITY_MASK, 10);

        assert_eq!(rm.connection_matrix[0][2] & DIRTY_MASK, 1 << DIRTY_SHIFT);
        assert_eq!(rm.connection_matrix[0][2] & QUALITY_MASK, 15);

        assert_eq!(rm.connection_matrix[1][0] & DIRTY_MASK, 1 << DIRTY_SHIFT);
        assert_eq!(rm.connection_matrix[1][0] & QUALITY_MASK, 20);

        assert_eq!(rm.connection_matrix[1][2] & DIRTY_MASK, 1 << DIRTY_SHIFT);
        assert_eq!(rm.connection_matrix[1][2] & QUALITY_MASK, 30);

        assert_eq!(rm.connection_matrix[2][0] & DIRTY_MASK, 1 << DIRTY_SHIFT);
        assert_eq!(rm.connection_matrix[2][0] & QUALITY_MASK, 40);

        assert_eq!(rm.connection_matrix[2][1] & DIRTY_MASK, 1 << DIRTY_SHIFT);
        assert_eq!(rm.connection_matrix[2][1] & QUALITY_MASK, 50);
    }

    #[test]
    fn echo_updates_matrix_for_known_target() {
        const N: usize = 8;
        const W: usize = 4;
        let mut rm = new_manager::<N, W>();
        // Manually register sender and target nodes
        let sender_id = 2u32;
        let target_id = 42u32;
        rm.connection_matrix_nodes[1] = sender_id;
        rm.connection_matrix_nodes[2] = target_id;
        rm.connection_matrix[1][1] = 63;
        rm.connection_matrix[2][2] = 63;
        rm.connected_nodes_count = 3;

        // Echo from sender reporting link quality to target
        // Matrix semantics: connection_matrix[target][sender] = target -> sender link quality
        let link_q = 15u8;
        let echo = RadioMessage::echo_with(sender_id, target_id, link_q);
        let _ = rm.process_received_message(&echo, link_q);

        // Check target -> sender direction (row: target=2, col: sender=1)
        assert_eq!(rm.connection_matrix[2][1] & QUALITY_MASK, link_q);
    }

    #[test]
    fn echo_result_updates_both_directions() {
        const N: usize = 8;
        const W: usize = 4;
        let mut rm = new_manager::<N, W>();

        // Add sender at index 1
        let sender_id = 2u32;
        let _ = rm.process_received_message(&RadioMessage::request_echo_with(sender_id), 10);

        // Add neighbor at index 2
        let neighbor_id = 77u32;
        rm.connection_matrix_nodes[2] = neighbor_id;
        rm.connected_nodes_count = 3;

        // Build echo result with one item
        let mut er = RadioMessage::echo_result_with(sender_id);
        er.add_echo_result_item(neighbor_id, 20, 21).unwrap();
        let _ = rm.process_received_message(&er, 0);

        assert_eq!(rm.connection_matrix[1][2] & QUALITY_MASK, 20);
        assert_eq!(rm.connection_matrix[2][1] & QUALITY_MASK, 21);
    }

    #[test]
    fn duplicate_in_wait_pool_returns_already_have_message() {
        const N: usize = 8;
        const W: usize = 4;
        let mut rm = new_manager::<N, W>();

        let msg1 = RadioMessage::add_block_with(3, 5, &[9, 9, 9]).unwrap();
        rm.process_processing_result(added(msg1));

        // Receiving the same (logically equal) message should return AlreadyHaveMessage
        let msg2 = RadioMessage::add_block_with(3, 5, &[9, 9, 9]).unwrap();
        let res = rm.process_received_message(&msg2, 0);
        match res {
            RelayResult::AlreadyHaveMessage => {}
            other => panic!(
                "Expected AlreadyHaveMessage, got: {:?}",
                core::mem::discriminant(&other)
            ),
        }
    }

    // ============================================================================
    // Connection Matrix Type Alias Tests
    // ============================================================================

    #[test]
    fn test_connection_matrix_initialization() {
        let matrix: ConnectionMatrix =
            [[0; crate::CONNECTION_MATRIX_SIZE]; crate::CONNECTION_MATRIX_SIZE];

        assert_eq!(matrix.len(), crate::CONNECTION_MATRIX_SIZE);
        assert_eq!(matrix[0].len(), crate::CONNECTION_MATRIX_SIZE);

        for row in matrix.iter() {
            for &cell in row.iter() {
                assert_eq!(cell, 0);
            }
        }
    }

    #[test]
    fn test_connection_matrix_row_type() {
        let matrix: ConnectionMatrix =
            [[42; crate::CONNECTION_MATRIX_SIZE]; crate::CONNECTION_MATRIX_SIZE];
        let row: &ConnectionMatrixRow = &matrix[0];

        assert_eq!(row.len(), crate::CONNECTION_MATRIX_SIZE);
        assert_eq!(row[0], 42);
        assert_eq!(row[crate::CONNECTION_MATRIX_SIZE - 1], 42);
    }

    #[test]
    fn test_connection_matrix_quality_and_dirty_bits() {
        let mut matrix: ConnectionMatrix =
            [[0; crate::CONNECTION_MATRIX_SIZE]; crate::CONNECTION_MATRIX_SIZE];

        const QUALITY_MASK: u8 = 0b0011_1111;
        const DIRTY_MASK: u8 = 0b1100_0000;
        const DIRTY_SHIFT: u8 = 6;

        let quality = 45u8;
        let dirty = 2u8;
        matrix[0][1] = (dirty << DIRTY_SHIFT) | quality;

        assert_eq!(matrix[0][1] & QUALITY_MASK, quality);
        assert_eq!((matrix[0][1] & DIRTY_MASK) >> DIRTY_SHIFT, dirty);
    }

    #[test]
    fn test_connection_matrix_full_size() {
        let matrix: ConnectionMatrix =
            [[255; crate::CONNECTION_MATRIX_SIZE]; crate::CONNECTION_MATRIX_SIZE];

        assert!(matrix.iter().flatten().all(|&cell| cell == 255));
    }

    type FullManager = RelayManager<{ crate::CONNECTION_MATRIX_SIZE }, { crate::WAIT_POOL_SIZE }>;

    fn full_manager() -> FullManager {
        RelayManager::with(&configuration([1; 4], test_scoring_matrix()), OWN_ID, 42)
    }

    fn echo_result(sender: u32, items: &[(u32, u8, u8)]) -> RadioMessage {
        let mut message = RadioMessage::echo_result_with(sender);
        for &(node, send, receive) in items {
            message.add_echo_result_item(node, send, receive).unwrap();
        }
        message
    }

    #[test]
    fn node_zero_is_a_neighbour_like_any_other() {
        let mut rm = full_manager();
        rm.process_received_message(&RadioMessage::echo_with(0, OWN_ID, 50), 40);
        assert_eq!(rm.index_of(0), Some(1));
        assert_eq!(
            (rm.connection_matrix[0][1], rm.connection_matrix[1][0]),
            (50, 40)
        );
        rm.process_received_message(&RadioMessage::request_echo_with(7), 1);
        assert_eq!(rm.index_of(7), Some(2));
        assert_eq!(
            (rm.connection_matrix[0][2], rm.connection_matrix[2][0]),
            (0, 0)
        );
    }

    #[test]
    fn node_zero_is_registered_from_an_echo_result() {
        let mut rm = full_manager();
        rm.process_received_message(&echo_result(7, &[(0, 30, 20)]), 40);
        assert_eq!((rm.index_of(7), rm.index_of(0)), (Some(1), Some(2)));
        assert_eq!(
            (rm.connection_matrix[1][2], rm.connection_matrix[2][1]),
            (30, 20)
        );
    }

    /// Scores only the links which the own node has and the message does not yet
    fn selective_manager() -> FullManager {
        let weights = [[0, 1, 2, 3], [0; 4], [0; 4], [0; 4]];
        RelayManager::with(
            &configuration([1, 1, 1, 1], ScoringMatrix::new(weights, 16, 48, 1)),
            OWN_ID,
            42,
        )
    }

    #[test]
    fn an_unknown_node_zero_has_no_links_as_relay_or_packet_sender() {
        let mut rm = selective_manager();
        rm.process_received_message(&RadioMessage::echo_with(2, OWN_ID, 50), 50);
        let block = RadioMessage::add_block_with(0, 5, &[9]).unwrap();
        // The first unused place must not stand for node #0
        rm.process_received_packet(&block.get_packet(0).unwrap(), 33);
        assert_eq!(rm.connection_matrix[2][0], 0);
        rm.connection_matrix[2][1] = 55;
        rm.process_processing_result(added(block));
        // Taken for a neighbour of node #2, the sender would have left nobody to reach
        let block = RadioMessage::add_block_with(0, 5, &[9]).unwrap();
        assert!(rm.wait_pool.contains_message_or_reply(&block));
    }

    #[test]
    fn a_new_node_in_a_full_matrix_is_not_displaced_by_a_weaker_one() {
        let mut rm = full_manager();
        for id in 2..=(crate::CONNECTION_MATRIX_SIZE as u32) {
            rm.process_received_message(&RadioMessage::echo_with(id, OWN_ID, 20), 20);
        }
        rm.process_received_message(&RadioMessage::request_echo_with(9999), 60);
        rm.process_received_message(&RadioMessage::request_echo_with(8888), 10);
        assert!(rm.index_of(9999).is_some() && rm.index_of(8888).is_none());
        rm.process_received_message(&RadioMessage::request_echo_with(7777), 30);
        assert!(rm.index_of(9999).is_some() && rm.index_of(7777).is_some());
    }

    #[test]
    fn a_heard_packet_ends_only_the_transaction_it_belongs_to() {
        let mut rm = selective_manager();
        for id in [2, 3] {
            rm.process_received_message(&RadioMessage::echo_with(id, OWN_ID, 50), 50);
        }
        // Node #2 reaches itself and node #3, so nobody is left once it has sent the message
        rm.process_received_message(&echo_result(2, &[(3, 50, 50)]), 50);
        let transaction =
            |content| RadioMessage::add_transaction_with(77, 5, &[content; 300]).unwrap();
        for checksum in [1, 2] {
            rm.process_processing_result(MessageProcessingResult::NewTransactionAdded(
                transaction(checksum),
            ));
        }
        let waits = |rm: &FullManager, checksum| {
            rm.wait_pool
                .contains_message_or_reply(&transaction(checksum))
        };
        assert!(waits(&rm, 1) && waits(&rm, 2));
        let mut heard = transaction(2);
        heard.set_sender_node_id(2);
        rm.process_received_packet(&heard.get_packet(0).unwrap(), 50);
        assert!(waits(&rm, 1) && !waits(&rm, 2));
    }

    #[test]
    fn a_replaced_node_leaves_neither_row_nor_column() {
        let mut rm = full_manager();
        let size = crate::CONNECTION_MATRIX_SIZE;
        for id in 2..=(size as u32) {
            rm.process_received_message(&RadioMessage::echo_with(id, OWN_ID, 20), 20);
        }
        for row in rm.connection_matrix.iter_mut() {
            row.fill(20);
        }
        rm.process_received_message(&RadioMessage::request_echo_with(9999), 60);
        let new = rm.index_of(9999).unwrap();
        for i in 0..size {
            let expected = if i == new { 63 } else { 0 };
            assert_eq!(rm.connection_matrix[i][new], expected, "column {i}");
            // Only what was just measured is known of the new node
            let expected = if i == 0 { 60 } else { expected };
            assert_eq!(rm.connection_matrix[new][i], expected, "row {i}");
        }
    }

    #[test]
    fn a_foreign_quality_out_of_range_counts_as_the_best_and_sets_no_age() {
        let mut rm = full_manager();
        rm.process_received_message(&RadioMessage::echo_with(2, OWN_ID, 255), 20);
        assert_eq!(rm.connection_matrix[0][1], QUALITY_MASK);
        rm.process_received_message(&echo_result(2, &[(3, 255, 254)]), 20);
        assert_eq!(
            (rm.connection_matrix[1][2], rm.connection_matrix[2][1]),
            (QUALITY_MASK, QUALITY_MASK)
        );
    }

    #[test]
    fn a_node_reports_no_link_to_itself() {
        let mut rm = full_manager();
        rm.process_received_message(&echo_result(2, &[(2, 1, 1)]), 20);
        rm.process_received_message(&RadioMessage::echo_with(2, 2, 1), 20);
        assert_eq!(rm.connection_matrix[1][1], 63);
    }

    #[test]
    fn a_copy_from_a_sender_without_a_place_is_still_a_copy() {
        let uniform = ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0);
        let mut rm: FullManager =
            RelayManager::with(&configuration([1, 1, 1, 1], uniform), OWN_ID, 42);
        for id in 2..=(crate::CONNECTION_MATRIX_SIZE as u32) {
            rm.process_received_message(&RadioMessage::echo_with(id, OWN_ID, 50), 50);
        }
        let block = |sender| RadioMessage::add_block_with(sender, 5, &[9]).unwrap();
        rm.process_processing_result(added(block(3)));
        let result = rm.process_received_message(&block(9999), 10);
        assert_eq!(rm.index_of(9999), None);
        assert!(matches!(result, RelayResult::AlreadyHaveMessage));
    }

    #[test]
    fn requests_for_two_blocks_of_one_sequence_both_wait() {
        let uniform = ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0);
        let mut rm: FullManager =
            RelayManager::with(&configuration([1, 1, 1, 0], uniform), OWN_ID, 42);
        rm.process_received_message(&RadioMessage::echo_with(2, OWN_ID, 50), 50);
        for hash in [7, 8, 7] {
            rm.process_processing_result(MessageProcessingResult::RequestedBlockNotFound(
                5, [hash; 32],
            ));
        }
        let mut hashes = Vec::new();
        while let Some(message) = rm.wait_pool.get_next_activated_message() {
            hashes.push(message.requested_block_hash().unwrap()[0]);
        }
        hashes.sort(); // both are due at once
        assert_eq!(hashes, [7, 8]);
    }

    #[test]
    fn a_block_request_that_nobody_can_answer_does_not_go_round() {
        let uniform = || ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0);
        let mut nodes: [FullManager; 2] = [1, 2].map(|id| {
            RelayManager::with(&configuration([1440, 100, 10, 0], uniform()), id, id as u64)
        });
        for (node, other) in [(0, 2), (1, 1)] {
            let own = nodes[node].own_node_id;
            nodes[node].process_received_message(&RadioMessage::echo_with(other, own, 50), 50);
            nodes[node].next_echo_request_time = Instant::MAX;
        }
        // Each node relays it once, the next round only after the time is over
        for _ in 0..2 {
            let mut on_air = Some(RadioMessage::request_full_block_with(77, 5, &[9; 32]));
            let mut relayed = 0;
            for turn in 0..20 {
                let Some(request) = on_air.take() else { break };
                let node = &mut nodes[turn % 2];
                node.process_received_message(&request, 50);
                node.process_processing_result(MessageProcessingResult::RequestedBlockNotFound(
                    5, [9; 32],
                ));
                if let RelayResult::SendMessage(message) = node.process_timed_tasks() {
                    relayed += 1;
                    on_air = Some(message);
                }
            }
            assert_eq!(relayed, 2);
            for node in &mut nodes {
                let left = node.relayed_requests[0].until - Instant::now().as_secs() as u32;
                assert!((89..=90).contains(&left));
                node.relayed_requests[0].until = 1;
            }
            // That time is over once the clock shows one second
            while Instant::now().as_secs() < 1 {
                std::thread::sleep(std::time::Duration::from_millis(20));
            }
        }
    }

    #[test]
    fn many_block_requests_do_not_push_out_the_remembered_ones() {
        let mut rm: FullManager = RelayManager::with(
            &configuration(
                [1, 1, 1, 0],
                ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0),
            ),
            OWN_ID,
            42,
        );
        for hash in 0..RELAYED_REQUESTS_SIZE as u8 {
            assert!(rm.remember_request(5, &[hash; 32]));
        }
        assert!(!rm.remember_request(5, &[99; 32]));
        assert!(!rm.remember_request(5, &[0; 32]));
        rm.relayed_requests[3].until = 0;
        assert!(rm.remember_request(6, &[0; 32])); // another sequence is another request
    }

    #[test]
    fn of_relays_and_echo_responses_the_one_due_first_goes_first() {
        for echo_first in [true, false] {
            let uniform = ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0);
            let mut rm: FullManager =
                RelayManager::with(&configuration([60, 60, 0, 0], uniform), OWN_ID, 42);
            rm.next_echo_request_time = Instant::MAX;
            rm.process_received_message(&RadioMessage::echo_with(2, OWN_ID, 50), 50);
            let pause = || std::thread::sleep(std::time::Duration::from_millis(2));
            let block = |sequence| added(RadioMessage::add_block_with(3, sequence, &[9]).unwrap());
            if !echo_first {
                rm.process_processing_result(block(5));
                pause();
            }
            for node in [7, 8] {
                rm.process_received_message(&RadioMessage::request_echo_with(node), 30);
                pause();
            }
            rm.process_processing_result(block(6));
            pause();
            let mut types = Vec::new();
            while let RelayResult::SendMessage(message) = rm.process_timed_tasks() {
                types.push(message.message_type());
            }
            let (echo, block) = (MessageType::Echo as u8, MessageType::AddBlock as u8);
            let expected: &[u8] = match echo_first {
                true => &[echo, echo, block],
                false => &[block, echo, echo, block],
            };
            assert_eq!(types, expected);
        }
    }

    #[test]
    fn only_the_first_echo_request_is_early() {
        let day = 1440;
        let (mut first, mut second) = (Vec::new(), Vec::new());
        for seed in 0..100 {
            let start = Instant::now();
            let mut rm: FullManager = RelayManager::with(
                &configuration([day, 100, 10, 5], test_scoring_matrix()),
                OWN_ID,
                seed,
            );
            first.push((rm.next_echo_request_time - start).as_secs());
            rm.next_echo_request_time = Instant::now();
            assert!(matches!(
                rm.process_timed_tasks(),
                RelayResult::SendMessage(_)
            ));
            second.push((rm.next_echo_request_time - start).as_secs());
        }
        first.sort();
        second.sort();
        // Spread over the minute: nodes may start together
        assert!(first[10] < 15 && first[90] > 45 && first[99] <= 60);
        assert!(second[10] > 3600 && second[50] > 12 * 3600);
    }

    #[test]
    fn zero_timing_values_neither_panic_nor_repeat_without_a_pause() {
        crate::test_support::log_everything();
        for seed in 0..20 {
            let uniform = ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0);
            let mut rm: FullManager =
                RelayManager::with(&configuration([0, 0, 0, 0], uniform), OWN_ID, seed);
            assert_eq!(rm.echo_request_minimal_interval, 1);
            for id in 2..8 {
                rm.process_received_message(&RadioMessage::request_echo_with(id), 40);
            }
            let block = RadioMessage::add_block_with(3, 5, &[9]).unwrap();
            rm.process_processing_result(added(block));
            rm.next_echo_request_time = Instant::now();
            for _ in 0..20 {
                rm.process_timed_tasks();
            }
        }
    }

    #[test]
    fn a_new_configuration_leaves_running_deadlines_alone() {
        let uniform = || ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0);
        let mut rm: FullManager =
            RelayManager::with(&configuration([1, 1, 1, 0], uniform()), OWN_ID, 42);
        rm.process_received_message(&RadioMessage::echo_with(2, OWN_ID, 50), 50);
        let block = |sequence| added(RadioMessage::add_block_with(3, sequence, &[9]).unwrap());
        rm.process_processing_result(block(5));
        let echo = rm.next_echo_request_time;
        let relay = rm.wait_pool.next_activation_time().unwrap();
        assert!(relay <= Instant::now());

        rm.configure(&configuration([1440, 255, 200, 200], uniform()));
        assert_eq!(rm.next_echo_request_time, echo);
        assert_eq!(rm.wait_pool.next_activation_time(), Some(relay));

        // What is decided now uses the new values
        assert!(rm.wait_pool.get_next_activated_message().is_some());
        rm.process_processing_result(block(6));
        let relay = rm.wait_pool.next_activation_time().unwrap();
        assert!(relay > Instant::now() + Duration::from_secs(1));
        rm.next_echo_request_time = Instant::now();
        rm.process_timed_tasks();
        let gathering = rm.echo_gathering_end_time.unwrap();
        assert!(gathering > Instant::now() + Duration::from_secs(199 * 60));
    }

    #[test]
    fn a_block_that_is_not_to_be_relayed_does_not_wait() {
        for relay in [false, true] {
            let uniform = ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0);
            let mut rm: FullManager =
                RelayManager::with(&configuration([1; 4], uniform), OWN_ID, 42);
            rm.process_received_message(&RadioMessage::echo_with(2, OWN_ID, 50), 50);
            rm.process_processing_result(MessageProcessingResult::NewBlockAdded {
                message: RadioMessage::add_block_with(3, 5, &[9]).unwrap(),
                signatures_accepted: true,
                relay,
            });
            assert_eq!(rm.wait_pool.next_activation_time().is_some(), relay);
        }
    }
}
