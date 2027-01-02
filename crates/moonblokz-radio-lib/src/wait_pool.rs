//! Wait Pool - Timed Message Relay Queue with Position-Based Scheduling
//!
//! The wait pool manages messages awaiting relay transmission, using network topology
//! information to intelligently schedule when each node should relay a message. This
//! prevents network flooding while ensuring good coverage.
//!
//! # Overview
//!
//! When a node receives a message that should be relayed, it's added to the wait pool
//! with a calculated activation time. The activation time depends on:
//! - The node's coverage in the known part of the network relative to other potential relays
//!
//! # Relay Position Algorithm
//!
//! 1. Calculate a relay score based on network topology and connection quality
//! 2. Compare score against other nodes that have likely received the message
//! 3. Assign a position (0 = best relay candidate, higher = less optimal)
//! 4. Schedule activation time = position × delay + random jitter
//! 5. If own score is below threshold, do not add to pool
//!
//! This approach naturally prioritizes well-connected nodes to relay first, while
//! allowing less-connected nodes to relay if better candidates don't respond.
//!
//! # Message Updates
//!
//! If additional packets for the same message arrive, the wait pool updates its
//! network knowledge and recalculates the relay position, potentially changing
//! the activation time.
//! If own score drops below threshold, the message is removed from the pool.
//!
//! # Capacity Management
//!
//! When the pool is full, new messages replace existing ones only if they have
//! a higher relay score, ensuring the best relay candidates are prioritized.

use core::cmp::max;
use embassy_time::{Duration, Instant};
use log::log;
use rand_core::SeedableRng;
use rand_wyrand::WyRand;

use crate::relay_manager::{ConnectionMatrix, ConnectionMatrixRow};
use crate::{random_below, RadioMessage, ScoringMatrix};

use crate::relay_manager::QUALITY_MASK;

/// Categorizes a link quality value into one of four categories
///
/// Used by the scoring algorithm to map continuous quality values to discrete
/// categories for lookup in the scoring matrix.
///
/// # Arguments
///
/// * `value` - The connection matrix cell value (quality + flags)
/// * `poor_limit` - Threshold between Poor and Fair (for example 16)
/// * `excellent_limit` - Threshold between Fair and Excellent (for example 48)
///
/// # Returns
///
/// * `0` - Zero (no connection)
/// * `1` - Poor (0 < quality < poor_limit)
/// * `2` - Fair (poor_limit ≤ quality < excellent_limit)
/// * `3` - Excellent (quality ≥ excellent_limit)
fn calc_category(value: u8, poor_limit: u8, excellent_limit: u8) -> u8 {
    let quality = value & QUALITY_MASK;
    if quality == 0 {
        0
    } else if quality < poor_limit {
        1
    } else if quality < excellent_limit {
        2
    } else {
        3
    }
}

/// A message awaiting relay with its network topology information
///
/// Stores a message that should be relayed along with:
/// - When it should be transmitted (activation time)
/// - Aggregated connection qualities from the known relay events from the same message until now
/// - Optional requestor node (for targeted relay decisions)
///
/// The activation time is recalculated when new network information arrives,
/// allowing the node to adjust its relay priority dynamically.
pub(crate) struct WaitPoolItem<const CONNECTION_MATRIX_SIZE: usize> {
    /// The message to be relayed
    message: RadioMessage,

    /// When this message should be transmitted
    activation_time: Instant,

    /// Aggregated connection qualities from the known relay events from the same message until now
    message_connections: ConnectionMatrixRow,

    /// Whether it is for every node, and not only for the requestors
    for_everyone: bool,

    /// The nodes that asked for it, one bit for each place in the connection matrix
    requestors: u128,
}

const _: () = assert!(
    crate::CONNECTION_MATRIX_SIZE <= u128::BITS as usize,
    "a requestor needs a bit for its place"
);

const _: () = assert!(
    crate::CONNECTION_MATRIX_SIZE * 15 <= u32::MAX as usize,
    "CONNECTION_MATRIX_SIZE * max_score (15) must fit in u32"
);

impl<const CONNECTION_MATRIX_SIZE: usize> WaitPoolItem<CONNECTION_MATRIX_SIZE> {
    /// Calculates the relay score for this message
    ///
    /// The score represents how suitable this node is to relay the message,
    /// based on connection quality and network topology. Higher scores indicate
    /// better relay candidates.
    ///
    /// # Scoring Logic
    ///
    /// A message for everyone sums the scores of all known connections, any other one only
    /// those of its requestors.
    ///
    /// For each connection:
    /// 1. Categorize the aggregated previous relayers quality to that node
    /// 2. Categorize this node's connection quality to that node
    /// 3. Look up the score in the scoring matrix [sender_category][own_category]
    ///
    /// # Arguments
    ///
    /// * `own_connections` - This node's connection quality to all nodes
    /// * `scoring_matrix` - Configuration defining category thresholds and scores
    ///
    /// # Returns
    ///
    /// Total relay score (higher = better relay candidate)
    pub(crate) fn calculate_score(
        &self,
        own_connections: &ConnectionMatrixRow,
        scoring_matrix: &ScoringMatrix,
    ) -> u32 {
        let mut score: u32 = 0;
        for (i, (network_quality, own_quality)) in self
            .message_connections
            .iter()
            .zip(own_connections.iter())
            .enumerate()
            .take(CONNECTION_MATRIX_SIZE)
        {
            if !self.for_everyone && self.requestors >> i & 1 == 0 {
                continue;
            }
            let network_category = calc_category(
                *network_quality,
                scoring_matrix.poor_limit,
                scoring_matrix.excellent_limit,
            );
            let own_category = calc_category(
                *own_quality,
                scoring_matrix.poor_limit,
                scoring_matrix.excellent_limit,
            );
            //because of the limited number of nodes, the score won't overflow u32
            score += scoring_matrix.matrix[network_category as usize][own_category as usize] as u32;
        }
        score
    }

    /// Whether this node still has to send the message
    ///
    /// A message for everyone needs the relay limit. Below it, the message stays for those who
    /// asked for it, and a reply needs only one requestor that this node can still serve.
    fn is_needed(
        &mut self,
        own_connections: &ConnectionMatrixRow,
        scoring_matrix: &ScoringMatrix,
    ) -> bool {
        let mut score = self.calculate_score(own_connections, scoring_matrix);
        if self.for_everyone && score < scoring_matrix.relay_score_limit as u32 {
            self.for_everyone = false;
            score = self.calculate_score(own_connections, scoring_matrix);
        }
        score > 0
    }

    /// Calculates this node's position among potential relays
    ///
    /// Determines how many other nodes in the network are better relay candidates
    /// for this message. This position is used to calculate the relay delay:
    /// nodes with better positions relay sooner.
    ///
    /// # Algorithm
    ///
    /// For each node in the network (except ourselves):
    /// 1. Check if that node likely received the message (connection quality ≥ poor_limit)
    /// 2. Calculate that node's relay score for this message
    /// 3. If their score is higher than ours, increment our position
    ///
    /// Nodes that already relayed the message get zero score, because their connections are
    /// already added to the message_connections
    ///
    /// # Arguments
    ///
    /// * `item_connections` - Message sender's connection quality to all nodes
    /// * `own_connections` - This node's connection quality to all nodes
    /// * `connection_matrix` - Full network topology (all nodes' connections)
    /// * `scoring_matrix` - Configuration for relay scoring
    ///
    /// # Returns
    ///
    /// Position in relay queue (0 = best candidate, higher = worse candidate)
    fn calculate_own_position(
        &self,
        item_connections: &ConnectionMatrixRow,
        own_connections: &ConnectionMatrixRow,
        connection_matrix: &ConnectionMatrix,
        scoring_matrix: &ScoringMatrix,
    ) -> u64 {
        let own_score = self.calculate_score(own_connections, scoring_matrix);
        let mut own_position = 0;
        for i in 1..CONNECTION_MATRIX_SIZE {
            // Received it: at least a fair connection to a node that sent it
            let quality = item_connections[i] & QUALITY_MASK;
            if quality != 0 && quality >= scoring_matrix.poor_limit {
                let score = self.calculate_score(&connection_matrix[i], scoring_matrix);
                if score > own_score {
                    own_position += 1;
                }
            }
        }

        own_position
    }
}

/// Timed queue for messages awaiting relay transmission
///
/// Manages a fixed-size pool of messages that should be relayed to the network.
/// Each message has an activation time calculated based on network topology,
/// ensuring well-connected nodes relay first while preventing network floods.
///
/// # Type Parameters
///
/// * `WAIT_POOL_SIZE` - Maximum number of messages that can be queued
/// * `CONNECTION_MATRIX_SIZE` - Size of the tracked nodes
///
/// # Relay Scheduling
///
/// Messages are scheduled based on:
/// 1. Network topology analysis (who else likely received the message)
/// 2. Relay score calculation (how well-connected this node is)
/// 3. Position-based delay (better candidates relay sooner)
/// 4. Random jitter (prevents simultaneous transmissions)
///
/// # Dynamic Updates
///
/// When additional packets arrive for messages already in the pool, the network
/// topology information is updated and activation times are recalculated.
pub(crate) struct WaitPool<const WAIT_POOL_SIZE: usize, const CONNECTION_MATRIX_SIZE: usize> {
    /// Array of optional messages awaiting relay
    items: [Option<WaitPoolItem<CONNECTION_MATRIX_SIZE>>; WAIT_POOL_SIZE],

    /// Base delay per position in relay queue (seconds)
    relay_position_delay: u64,

    /// Configuration for relay score calculation
    scoring_matrix: ScoringMatrix,

    /// Random number generator for jitter
    rng: WyRand,
}

impl<const WAIT_POOL_SIZE: usize, const CONNECTION_MATRIX_SIZE: usize>
    WaitPool<WAIT_POOL_SIZE, CONNECTION_MATRIX_SIZE>
{
    /// Creates a new empty wait pool
    ///
    /// # Arguments
    ///
    /// * `relay_position_delay` - Seconds of delay per position in relay queue
    /// * `scoring_matrix` - Configuration for relay scoring algorithm
    /// * `rng_seed` - Seed for random number generation (for jitter)
    ///
    /// # Returns
    ///
    /// A new wait pool with no messages
    pub fn with(relay_position_delay: u64, scoring_matrix: ScoringMatrix, rng_seed: u64) -> Self {
        Self {
            items: [const { None }; WAIT_POOL_SIZE],
            relay_position_delay,
            scoring_matrix,
            rng: WyRand::seed_from_u64(rng_seed),
        }
    }

    /// Takes over new values; what waits already keeps its time until it is decided anew
    pub(crate) fn configure(&mut self, relay_position_delay: u8, scoring_matrix: &ScoringMatrix) {
        self.relay_position_delay = relay_position_delay as u64;
        self.scoring_matrix = scoring_matrix.clone();
    }

    /// Checks if the pool contains a message or its reply
    ///
    /// Used to detect if a message is already queued for relay, preventing
    /// duplicate entries. Also checks for reply messages (e.g., if we're
    /// waiting to relay a RequestFullBlock, an AddBlock reply counts as a match).
    ///
    /// # Arguments
    ///
    /// * `message` - The message to search for
    ///
    /// # Returns
    ///
    /// `true` if the message or its reply is in the pool, `false` otherwise
    pub(crate) fn contains_message_or_reply(&self, message: &RadioMessage) -> bool {
        self.items.iter().any(|item| {
            item.as_ref()
                .is_some_and(|i| &i.message == message || i.message.is_reply_to(message))
        })
    }

    /// Updates an existing message's network scores and recalculates activation time
    ///
    /// When additional packets arrive for a message already in the pool, this method
    /// updates the network knowledge and recalculates the relay position and timing.
    ///
    /// # Network Knowledge Update
    ///
    /// For each node, takes the maximum connection quality seen so far (from either
    /// the original packet or this new packet). This builds a progressively more
    /// complete picture of where the message is already received.
    ///
    /// # Score-Based Removal
    ///
    /// If the updated score falls below the relay threshold, the message is removed
    /// from the pool (another nodes with better position already relayed the message).
    ///
    /// # Arguments
    ///
    /// * `is_same` - Whether a waiting message is the one that was heard: `==` with a whole
    ///   message (the relay sender is ignored), `RadioPacket::same_message` with one packet
    /// * `connection_matrix` - Full network topology
    /// * `own_connections` - This node's connection quality to all nodes
    /// * `sender_connections` - New sender's connection quality to all nodes
    ///
    /// # Returns
    ///
    /// `true` if the message was found and updated, `false` if not found
    pub(crate) fn update_message(
        &mut self,
        is_same: impl Fn(&RadioMessage) -> bool,
        connection_matrix: &ConnectionMatrix,
        own_connections: &ConnectionMatrixRow,
        sender_connections: &ConnectionMatrixRow,
    ) -> bool {
        let index = self
            .items
            .iter()
            .position(|item| item.as_ref().is_some_and(|item| is_same(&item.message)));
        if let Some(index) = index {
            self.update_item(
                index,
                connection_matrix,
                own_connections,
                sender_connections,
            );
        }
        index.is_some()
    }

    /// Takes new network knowledge into one item: a new activation time, or its removal
    fn update_item(
        &mut self,
        index: usize,
        connection_matrix: &ConnectionMatrix,
        own_connections: &ConnectionMatrixRow,
        sender_connections: &ConnectionMatrixRow,
    ) {
        let item_opt = &mut self.items[index];
        let Some(item) = item_opt else {
            return;
        };
        let sequence = item.message.sequence().unwrap_or(0);
        for (message_conn, sender_conn) in item
            .message_connections
            .iter_mut()
            .zip(sender_connections.iter())
            .take(CONNECTION_MATRIX_SIZE)
        {
            *message_conn = max(*message_conn, sender_conn & QUALITY_MASK);
        }

        if !item.is_needed(own_connections, &self.scoring_matrix) {
            log!(
                log::Level::Trace,
                "Message removed from wait pool: sequence: {}",
                sequence
            );
            *item_opt = None;
            return;
        }
        let position = item.calculate_own_position(
            &item.message_connections,
            own_connections,
            connection_matrix,
            &self.scoring_matrix,
        );

        // Recalculate activation time with new position and jitter as half the range
        item.activation_time = Instant::now()
            + Duration::from_secs(position * self.relay_position_delay)
            + Duration::from_millis(random_below(
                &mut self.rng,
                self.relay_position_delay * 1000 / 2,
            ));

        log!(
            log::Level::Trace,
            "updating waitpool item: sequence: {}, position: {}, activation_time: {} s",
            sequence,
            position,
            item.activation_time
                .saturating_duration_since(Instant::now())
                .as_secs()
        );
    }

    /// Adds a new message to the pool or updates it if already present
    ///
    /// This is the primary method for adding messages to the wait pool. It handles:
    /// 1. Updating existing messages (if already in pool)
    /// 2. Creating new entries with calculated activation times
    /// 3. Capacity management (replacing low-score messages when full)
    /// 4. If own score is below a given limit, the message is discarded
    ///
    /// # Relay Score Filtering
    ///
    /// Messages with scores below `relay_score_limit` are not added, as they
    /// indicate other nodes are much better positioned to relay.
    ///
    /// # Activation Time Calculation
    ///
    /// ```text
    /// activation_time = now + (position × relay_position_delay) + random_jitter
    /// ```
    ///
    /// Where:
    /// - `position` = number of nodes better positioned to relay
    /// - `relay_position_delay` = seconds per position (default 5 seconds)
    /// - `random_jitter` = 0 to half of relay_position_delay
    ///
    /// # Capacity Management
    ///
    /// When the pool is full:
    /// 1. Find the message with the lowest relay score
    /// 2. If the new message has a higher score, replace the lowest
    /// 3. Otherwise, discard the new message
    ///
    /// # Arguments
    ///
    /// * `message` - The message to add or update
    /// * `connection_matrix` - Full network topology
    /// * `own_connections` - This node's connection quality to all nodes
    /// * `sender_connections` - Message sender's connection quality to all nodes
    /// * `requestor_index` - Optional index of the requesting node (for targeted relays)
    pub(crate) fn add_or_update_message(
        &mut self,
        message: RadioMessage,
        connection_matrix: &ConnectionMatrix,
        own_connections: &ConnectionMatrixRow,
        sender_connections: &ConnectionMatrixRow,
        requestor_index: Option<usize>,
    ) {
        //first update existing item if present
        for index in 0..WAIT_POOL_SIZE {
            if let Some(item) = self.items[index]
                .as_mut()
                .filter(|item| item.message == message)
            {
                // The waiting copy also serves the new request: it sends the packets of both
                item.message.extend_packets_to_send(&message);
                match requestor_index {
                    Some(requestor) => {
                        item.requestors |= 1 << requestor;
                        item.message_connections[requestor] = 0; // it asks, so it lacks it
                    }
                    None => item.for_everyone = true,
                }
                self.update_item(
                    index,
                    connection_matrix,
                    own_connections,
                    sender_connections,
                );
                return;
            }
        }
        //create a new item
        let mut new_item = WaitPoolItem {
            message,
            activation_time: Instant::now(),
            message_connections: [0; crate::CONNECTION_MATRIX_SIZE],
            for_everyone: requestor_index.is_none(),
            requestors: requestor_index.map_or(0, |requestor| 1 << requestor),
        };

        for (message_conn, sender_conn) in new_item
            .message_connections
            .iter_mut()
            .zip(sender_connections.iter())
            .take(CONNECTION_MATRIX_SIZE)
        {
            *message_conn = sender_conn & QUALITY_MASK;
        }
        new_item.message_connections[0] = 63; //own connection is always 63, because we already received the message

        if !new_item.is_needed(own_connections, &self.scoring_matrix) {
            //do not add low score items
            log!(
                log::Level::Trace,
                "Message not added to wait pool due to low score: sequence: {}",
                new_item.message.sequence().unwrap_or(0)
            );

            return;
        }

        let position = new_item.calculate_own_position(
            &new_item.message_connections,
            own_connections,
            connection_matrix,
            &self.scoring_matrix,
        );

        new_item.activation_time = Instant::now()
            + Duration::from_secs(position * self.relay_position_delay)
            + Duration::from_millis(random_below(
                &mut self.rng,
                self.relay_position_delay * 1000 / 2,
            ));

        //find an empty spot in the waitpool

        for item_opt in self.items.iter_mut() {
            if item_opt.is_none() {
                *item_opt = Some(new_item);
                return;
            }
        }

        //no empty spot, find the item with the lowest score and replace if the new item has a higher score
        let new_score = new_item.calculate_score(own_connections, &self.scoring_matrix);
        let mut min_score = new_score;
        let mut min_index: usize = WAIT_POOL_SIZE; // Invalid index
        for (i, item_opt) in self.items.iter().enumerate() {
            if let Some(item) = item_opt {
                let score = item.calculate_score(own_connections, &self.scoring_matrix);
                if score < min_score {
                    min_score = score;
                    min_index = i;
                }
            }
        }

        if min_index < WAIT_POOL_SIZE {
            log!(
                log::Level::Trace,
                "adding item to waitpool: sequence: {}, position: {}, activation_time: {} s",
                new_item.message.sequence().unwrap_or(0),
                position,
                new_item
                    .activation_time
                    .saturating_duration_since(Instant::now())
                    .as_secs()
            );

            self.items[min_index] = Some(new_item);
        }
    }

    /// Returns the earliest activation time among all pooled messages
    ///
    /// Used to determine when to wake up and check for messages ready to relay.
    ///
    /// # Returns
    ///
    /// - `Some(Instant)` - Time of the next message to activate
    /// - `None` - Pool is empty
    pub(crate) fn next_activation_time(&self) -> Option<Instant> {
        self.items
            .iter()
            .filter_map(|item| item.as_ref())
            .map(|item| item.activation_time)
            .min()
    }

    /// Retrieves and removes the next message that's ready for relay
    ///
    /// Checks if any message's activation time has been reached. If so, removes
    /// the first ready message from the pool and returns it for transmission.
    ///
    /// # Behavior
    ///
    /// - Only returns a message if its activation time ≤ current time
    /// - Returns the message that has been ready for longest
    /// - Removes the returned message from the pool
    /// - Other ready messages will be returned on subsequent calls
    ///
    /// # Returns
    ///
    /// - `Some(RadioMessage)` - A message ready for relay transmission
    /// - `None` - No messages are ready yet, or pool is empty
    pub(crate) fn get_next_activated_message(&mut self) -> Option<RadioMessage> {
        let due = |item: &Option<WaitPoolItem<CONNECTION_MATRIX_SIZE>>| {
            item.as_ref().map(|item| item.activation_time)
        };
        // With a full outgoing queue several wait here; by slot, new ones could overtake for ever
        let first = self
            .items
            .iter_mut()
            .filter(|item| due(item).is_some_and(|due| due <= Instant::now()))
            .min_by_key(|item| due(item))?;
        first.take().map(|item| item.message)
    }

    /// Updates the pool when a connection matrix entry changes
    ///
    /// When a node replaced in the connection matrix by other node,
    /// this method updates all affected wait pool items by clearing the connection
    /// quality for that node index.
    ///
    /// # Special Handling for Requestor-Targeted Messages
    ///
    /// If a wait pool item has only requestors (targeted relay), and the last requestor's
    /// connection is the one that changed, the entire item is removed. This is because
    /// targeted relays are only meaningful if we can reach the requestor.
    ///
    /// # Arguments
    ///
    /// * `index` - Index of the node whose connection changed
    pub(crate) fn connection_matrix_item_changed(&mut self, index: usize) {
        for item_opt in self.items.iter_mut() {
            if let Some(item) = item_opt {
                item.requestors &= !(1 << index);
                if !item.for_everyone && item.requestors == 0 {
                    // Nobody is left who asked for it
                    *item_opt = None;
                    continue;
                }
                item.message_connections[index] = 0;
            }
        }
    }
}

#[cfg(all(test, feature = "std"))]
mod tests {
    use super::*;

    type Pool = WaitPool<4, { crate::CONNECTION_MATRIX_SIZE }>;

    fn pool() -> Pool {
        // Uniform weights and a zero relay limit: every item scores above zero and is kept.
        WaitPool::with(1, ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0), 42)
    }

    fn support(sender: u32, supporter: u32) -> RadioMessage {
        RadioMessage::support_with(sender, 110, supporter, 9, &[0x11; 32], &[0x22; 64]).unwrap()
    }

    #[test]
    fn the_message_that_is_due_first_goes_first() {
        let mut pool = pool();
        for supporter in 0..4 {
            add(
                &mut pool,
                support(2, supporter),
                &[0; crate::CONNECTION_MATRIX_SIZE],
            );
        }
        let past = Instant::now();
        std::thread::sleep(std::time::Duration::from_millis(5));
        for (i, age) in [2, 0, 3, 1].into_iter().enumerate() {
            pool.items[i].as_mut().unwrap().activation_time =
                past + embassy_time::Duration::from_micros(10 - age);
        }
        let mut order = Vec::new();
        while let Some(message) = pool.get_next_activated_message() {
            order.push(message);
        }
        let expected = [2, 0, 3, 1].map(|supporter| support(2, supporter));
        assert!(order == expected);
    }

    fn add(pool: &mut Pool, message: RadioMessage, sender_connections: &ConnectionMatrixRow) {
        let matrix: ConnectionMatrix =
            [[0; crate::CONNECTION_MATRIX_SIZE]; crate::CONNECTION_MATRIX_SIZE];
        pool.add_or_update_message(
            message,
            &matrix,
            &[0; crate::CONNECTION_MATRIX_SIZE],
            sender_connections,
            None,
        );
    }

    fn pooled(pool: &Pool) -> usize {
        pool.items.iter().flatten().count()
    }

    fn item_of<'a>(
        pool: &'a Pool,
        message: &RadioMessage,
    ) -> &'a WaitPoolItem<{ crate::CONNECTION_MATRIX_SIZE }> {
        pool.items
            .iter()
            .flatten()
            .find(|i| i.message == *message)
            .unwrap()
    }

    #[test]
    fn supports_from_different_supporters_for_one_sequence_are_pooled_apart() {
        let mut pool = pool();
        let none = [0; crate::CONNECTION_MATRIX_SIZE];
        add(&mut pool, support(5, 3), &none);
        add(&mut pool, support(5, 4), &none);
        assert_eq!(pooled(&pool), 2);
    }

    #[test]
    fn an_identical_support_from_another_relay_updates_its_item() {
        let mut pool = pool();
        let none = [0; crate::CONNECTION_MATRIX_SIZE];
        add(&mut pool, support(5, 3), &none);
        let mut heard = [0; crate::CONNECTION_MATRIX_SIZE];
        heard[1] = 30;
        add(&mut pool, support(6, 3), &heard);
        assert_eq!(pooled(&pool), 1);
        assert_eq!(
            item_of(&pool, &support(5, 3)).message_connections[1],
            30,
            "the second copy updated the item"
        );
    }

    #[test]
    fn a_support_update_credits_the_matching_item() {
        let mut pool = pool();
        let none = [0; crate::CONNECTION_MATRIX_SIZE];
        let first = support(5, 3);
        let second = support(5, 4);
        add(&mut pool, support(5, 3), &none);
        add(&mut pool, support(5, 4), &none);
        let mut heard = [0; crate::CONNECTION_MATRIX_SIZE];
        heard[1] = 30;
        let matrix: ConnectionMatrix =
            [[0; crate::CONNECTION_MATRIX_SIZE]; crate::CONNECTION_MATRIX_SIZE];
        assert!(pool.update_message(
            |waiting| waiting == &second,
            &matrix,
            &[0; crate::CONNECTION_MATRIX_SIZE],
            &heard,
        ));
        assert_eq!(item_of(&pool, &second).message_connections[1], 30);
        assert_eq!(item_of(&pool, &first).message_connections[1], 0);
    }

    const SIZE: usize = crate::CONNECTION_MATRIX_SIZE;
    const NONE: ConnectionMatrixRow = [0; SIZE];
    const NO_LINKS: ConnectionMatrix = [[0; SIZE]; SIZE];

    /// A pool that scores only links which the own node has and the message does not yet
    fn selective_pool(relay_score_limit: u8) -> Pool {
        let weights = [[0, 1, 2, 3], [0; 4], [0; 4], [0; 4]];
        WaitPool::with(
            1,
            ScoringMatrix::new(weights, 16, 48, relay_score_limit),
            42,
        )
    }

    fn transaction(sender: u32, content: u8) -> RadioMessage {
        RadioMessage::add_transaction_with(sender, 5, &[content; 300]).unwrap()
    }

    fn links(places: &[usize]) -> ConnectionMatrixRow {
        let mut row = NONE;
        for &place in places {
            row[place] = 50;
        }
        row
    }

    #[test]
    fn a_heard_transaction_updates_the_waiting_one() {
        let mut pool = pool();
        add(&mut pool, transaction(3, 1), &NONE);
        add(&mut pool, transaction(3, 2), &NONE);
        assert_eq!(pooled(&pool), 2, "one anchor, two transactions");

        add(&mut pool, transaction(4, 1), &links(&[1]));
        assert_eq!(pooled(&pool), 2);
        let packet = transaction(6, 1).get_packet(1).unwrap();
        assert!(pool.update_message(
            |waiting| packet.same_message(waiting.payload()),
            &NO_LINKS,
            &NONE,
            &links(&[2]),
        ));
        let connections = item_of(&pool, &transaction(3, 1)).message_connections;
        assert_eq!((connections[1], connections[2]), (50, 50));
        let other = item_of(&pool, &transaction(3, 2)).message_connections;
        assert_eq!((other[1], other[2]), (0, 0));
    }

    #[test]
    fn a_heard_transaction_that_reached_every_neighbour_ends_the_waiting_one() {
        let mut pool = selective_pool(1);
        let own = links(&[1, 2]);
        pool.add_or_update_message(transaction(3, 1), &NO_LINKS, &own, &NONE, None);
        assert_eq!(pooled(&pool), 1);
        pool.add_or_update_message(transaction(4, 1), &NO_LINKS, &own, &links(&[1, 2]), None);
        assert_eq!(pooled(&pool), 0);
    }

    fn parts(indices: &[usize]) -> RadioMessage {
        let mut list = [false; crate::RADIO_MAX_PACKET_COUNT];
        for &index in indices {
            list[index] = true;
        }
        RadioMessage::add_block_with_packet_list(1, 5, &[7; 1000], list).unwrap()
    }

    fn whole() -> RadioMessage {
        RadioMessage::add_block_with(1, 5, &[7; 1000]).unwrap()
    }

    fn waiting_packets(pool: &Pool) -> usize {
        item_of(pool, &whole()).message.get_packet_count()
    }

    #[test]
    fn a_waiting_partial_reply_takes_up_later_requests() {
        let mut pool = selective_pool(1);
        let own = links(&[1, 2]);
        pool.add_or_update_message(parts(&[1]), &NO_LINKS, &own, &NONE, Some(1));
        pool.add_or_update_message(parts(&[1, 3]), &NO_LINKS, &own, &NONE, Some(2));
        assert_eq!((pooled(&pool), waiting_packets(&pool)), (1, 2));

        // One of the two requestors has it now: the other still waits
        let heard = whole();
        pool.update_message(|w| w == &heard, &NO_LINKS, &own, &links(&[1]));
        assert_eq!(pooled(&pool), 1);

        pool.add_or_update_message(whole(), &NO_LINKS, &own, &NONE, None);
        assert_eq!((pooled(&pool), waiting_packets(&pool)), (1, 5));
        pool.add_or_update_message(parts(&[0]), &NO_LINKS, &own, &NONE, Some(1));
        assert_eq!(waiting_packets(&pool), 5, "a whole block stays whole");
        pool.update_message(|w| w == &heard, &NO_LINKS, &own, &links(&[1, 2]));
        assert_eq!(pooled(&pool), 0, "nobody is left");
    }

    #[test]
    fn a_reply_waits_until_every_requestor_has_it() {
        // No general relay reaches the limit here
        let mut pool = selective_pool(200);
        let own = links(&[1, 2, 3]);
        let heard = whole();
        pool.add_or_update_message(parts(&[1]), &NO_LINKS, &own, &NONE, Some(1));
        pool.add_or_update_message(parts(&[3]), &NO_LINKS, &own, &NONE, Some(2));
        pool.update_message(|w| w == &heard, &NO_LINKS, &own, &links(&[1, 3]));
        assert_eq!(pooled(&pool), 1, "node 2 still waits");
        pool.update_message(|w| w == &heard, &NO_LINKS, &own, &links(&[2]));
        assert_eq!(pooled(&pool), 0);

        // A requestor that loses its place takes only its own request along
        pool.add_or_update_message(parts(&[1]), &NO_LINKS, &own, &NONE, Some(1));
        pool.add_or_update_message(parts(&[3]), &NO_LINKS, &own, &NONE, Some(2));
        pool.connection_matrix_item_changed(1);
        assert_eq!(pooled(&pool), 1);
        pool.connection_matrix_item_changed(2);
        assert_eq!(pooled(&pool), 0);
    }

    #[test]
    fn a_reply_to_requestors_survives_the_end_of_the_general_relay() {
        let mut pool = selective_pool(7);
        let own = links(&[1, 2, 3, 4]);
        pool.add_or_update_message(whole(), &NO_LINKS, &own, &NONE, None);
        pool.add_or_update_message(parts(&[1]), &NO_LINKS, &own, &NONE, Some(1));
        let heard = whole();
        pool.update_message(|w| w == &heard, &NO_LINKS, &own, &links(&[3, 4]));
        assert_eq!(pooled(&pool), 1, "below the limit, but node 1 asked");
        pool.update_message(|w| w == &heard, &NO_LINKS, &own, &links(&[1]));
        assert_eq!(pooled(&pool), 0);
    }

    #[test]
    fn a_targeted_reply_becomes_one_for_everyone_when_the_block_is_relayed() {
        let mut pool = selective_pool(1);
        let own = links(&[1, 2]);
        pool.add_or_update_message(parts(&[1]), &NO_LINKS, &own, &NONE, Some(1));
        pool.add_or_update_message(whole(), &NO_LINKS, &own, &NONE, None);
        let heard = whole();
        pool.update_message(|w| w == &heard, &NO_LINKS, &own, &links(&[1]));
        assert_eq!(pooled(&pool), 1, "node 2 never asked, but lacks it");
    }

    #[test]
    fn some_parts_of_a_block_do_not_answer_a_request_for_all_of_it() {
        let request = RadioMessage::request_full_block_with(9, 5, &[7; 32]);
        for (reply, answers) in [(parts(&[1]), false), (whole(), true)] {
            let mut pool = selective_pool(0);
            pool.add_or_update_message(reply, &NO_LINKS, &links(&[1]), &NONE, Some(1));
            assert_eq!(pool.contains_message_or_reply(&request), answers);
        }
    }

    #[test]
    fn a_later_general_request_does_not_drop_a_targeted_reply() {
        // Too few nodes for a general relay: only the targeted reply may go out
        let mut pool = selective_pool(200);
        let own = links(&[1]);
        pool.add_or_update_message(parts(&[1]), &NO_LINKS, &own, &NONE, Some(1));
        pool.add_or_update_message(whole(), &NO_LINKS, &own, &NONE, None);
        assert_eq!((pooled(&pool), waiting_packets(&pool)), (1, 5));
    }

    #[test]
    fn a_node_exactly_at_the_poor_limit_counts_for_the_position() {
        let position = |quality| {
            let mut pool = selective_pool(0);
            let (mut matrix, mut own, mut heard) = (NO_LINKS, NONE, NONE);
            matrix[1] = [60; SIZE];
            own[2] = 20;
            heard[1] = quality;
            let before = Instant::now();
            pool.add_or_update_message(support(5, 3), &matrix, &own, &heard, None);
            let wait = item_of(&pool, &support(5, 3)).activation_time - before;
            wait >= Duration::from_secs(1)
        };
        assert!(position(16));
        assert!(!position(15));
    }

    #[test]
    fn a_position_delay_of_zero_relays_at_once() {
        crate::test_support::log_everything();
        let mut pool: Pool =
            WaitPool::with(0, ScoringMatrix::new([[1, 1, 1, 1]; 4], 16, 48, 0), 42);
        add(&mut pool, transaction(3, 1), &NONE);
        // The log line meets a time that has just passed
        for _ in 0..5000 {
            add(&mut pool, support(5, 3), &NONE);
        }
        assert!(pool.get_next_activated_message().is_some());
    }
}
