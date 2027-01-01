//! What a simulation has done so far.
//!
//! The network task reports every event to the [`Collector`] first and then to
//! the window, if there is one. The window takes events only when it is drawn and
//! its queue is bounded, so it may miss some; the collector misses none. It
//! answers the questions of the window and of the control port without asking a
//! task of the simulation: looking at a run does not change it.

use embassy_time::Instant;
use std::collections::{BTreeMap, VecDeque};
use std::sync::{Arc, Mutex, MutexGuard};

use super::log_capture::CapturedLogEntry;
use super::types::{
    FullMessage, LogLine, NODE_FULL_MESSAGES_CAPACITY, NODE_LOG_LINES_CAPACITY,
    NODE_MESSAGES_CAPACITY, NodeMessage, Point,
};
use crate::UIRefreshQueueSender;
use crate::common::connection_matrix::{ConnectionMatrix, ConnectionMatrixParser};
use crate::ui::UIRefreshState;

/// The shares of the nodes (%) for which a measurement keeps the time.
pub const MILESTONES: [u8; 3] = [50, 90, 100];

/// A bounded history that counts what it has dropped.
#[derive(Debug)]
pub struct History<T> {
    entries: VecDeque<T>,
    capacity: usize,
    dropped: u64,
}

impl<T> History<T> {
    fn new(capacity: usize) -> Self {
        Self {
            entries: VecDeque::new(),
            capacity,
            dropped: 0,
        }
    }

    fn push(&mut self, entry: T) {
        if self.entries.len() >= self.capacity {
            self.entries.pop_front();
            self.dropped += 1;
        }
        self.entries.push_back(entry);
    }

    pub fn iter(&self) -> impl ExactSizeIterator<Item = &T> {
        self.entries.iter()
    }

    /// The newest `count` entries, oldest first, and how many older ones are not among them.
    pub fn last(&self, count: usize) -> (impl Iterator<Item = &T>, u64) {
        let skipped = self.entries.len().saturating_sub(count);
        (
            self.entries.iter().skip(skipped),
            self.dropped + skipped as u64,
        )
    }
}

/// What a node has received from one neighbour.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct Link {
    pub quality: u8,
    pub received: u64,
    pub collided: u64,
}

#[derive(Debug)]
pub struct NodeRecord {
    pub position: Point,
    pub packets: History<NodeMessage>,
    pub messages: History<FullMessage>,
    pub log_lines: History<LogLine>,
    pub links: BTreeMap<u32, Link>,
}

/// The spreading of one block. The node that sends it counts as reached.
#[derive(Debug, Clone)]
pub struct Measurement {
    pub node: u32,
    pub started: Instant,
    /// Nodes in the order in which they were reached.
    pub reached: Vec<(u32, Instant)>,
    /// Packets of the block sent by anybody.
    pub packets: u32,
    pub last_packet: Instant,
    /// For each of [`MILESTONES`]: when, and the packets sent until then.
    pub milestones: [Option<(Instant, u32)>; 3],
}

#[derive(Debug, Default)]
pub struct Collector {
    pub nodes: BTreeMap<u32, NodeRecord>,
    pub measurements: BTreeMap<u32, Measurement>,
    pub sent: u64,
    pub received: u64,
    pub collided: u64,
    /// Packets sent, by message type.
    pub sent_by_type: BTreeMap<u8, u64>,
    pub matrices: BTreeMap<u32, ConnectionMatrix>,
    matrix_parser: ConnectionMatrixParser,
    trace: Trace,
}

/// A checksum (FNV-1a) over every packet sent, received or lost, with its time:
/// two runs with the same checksum were the same run.
#[derive(Debug)]
struct Trace(u64);

impl Default for Trace {
    fn default() -> Self {
        Self(checksum(&[]))
    }
}

impl Trace {
    fn add(&mut self, value: u64) {
        self.0 = continue_checksum(self.0, &value.to_le_bytes());
    }
}

/// FNV-1a with 64 bits.
pub fn checksum(bytes: &[u8]) -> u64 {
    continue_checksum(0xcbf2_9ce4_8422_2325, bytes)
}

fn continue_checksum(start: u64, bytes: &[u8]) -> u64 {
    bytes.iter().fold(start, |sum, byte| {
        (sum ^ u64::from(*byte)).wrapping_mul(0x0000_0100_0000_01b3)
    })
}

impl Collector {
    pub fn trace(&self) -> u64 {
        self.trace.0
    }

    /// Begins a measurement. The caller has checked that the identifier is new.
    pub fn start_measurement(&mut self, id: u32, node: u32) {
        let now = Instant::now();
        self.measurements.insert(
            id,
            Measurement {
                node,
                started: now,
                reached: Vec::new(),
                packets: 0,
                last_packet: now,
                milestones: [None; 3],
            },
        );
        self.reached(id, node);
    }

    fn reached(&mut self, id: u32, node: u32) {
        let all = self.nodes.len();
        let Some(measurement) = self.measurements.get_mut(&id) else {
            return;
        };
        if measurement.reached.iter().any(|(known, _)| *known == node) {
            return;
        }
        let now = Instant::now();
        measurement.reached.push((node, now));
        for (share, milestone) in MILESTONES.iter().zip(&mut measurement.milestones) {
            if milestone.is_none() && has_reached(measurement.reached.len(), all, *share) {
                *milestone = Some((now, measurement.packets));
            }
        }
    }

    /// Whether a measurement has reached this share of the nodes (%).
    pub fn is_reached(&self, id: u32, share: u8) -> bool {
        self.measurements
            .get(&id)
            .is_some_and(|m| has_reached(m.reached.len(), self.nodes.len(), share))
    }

    fn observe(&mut self, event: &UIRefreshState) {
        match event {
            UIRefreshState::NodesUpdated(nodes) => {
                self.nodes = nodes
                    .iter()
                    .map(|node| {
                        let record = NodeRecord {
                            position: node.position.clone(),
                            packets: History::new(NODE_MESSAGES_CAPACITY),
                            messages: History::new(NODE_FULL_MESSAGES_CAPACITY),
                            log_lines: History::new(NODE_LOG_LINES_CAPACITY),
                            links: BTreeMap::new(),
                        };
                        (node.node_id, record)
                    })
                    .collect();
            }
            UIRefreshState::NodeReachedInMeasurement(node, id) => self.reached(*id, *node),
            UIRefreshState::SendMessageInMeasurement(id) => {
                if let Some(measurement) = self.measurements.get_mut(id) {
                    measurement.packets += 1;
                    measurement.last_packet = Instant::now();
                }
            }
            _ => {}
        }
    }

    fn packet(&mut self, node_id: u32, packet: NodeMessage) {
        for value in [
            packet.timestamp.as_ticks(),
            u64::from(node_id) << 32 | u64::from(packet.sender_node),
            u64::from(packet.message_type) << 32
                | u64::from(packet.packet_index) << 24
                | u64::from(packet.link_quality) << 8
                | u64::from(packet.collision),
        ] {
            self.trace.add(value);
        }
        let is_own = packet.sender_node == node_id;
        if is_own {
            self.sent += 1;
            *self.sent_by_type.entry(packet.message_type).or_default() += 1;
        } else if packet.collision {
            self.collided += 1;
        } else {
            self.received += 1;
        }
        let Some(node) = self.nodes.get_mut(&node_id) else {
            return;
        };
        if !is_own {
            let link = node.links.entry(packet.sender_node).or_default();
            if packet.collision {
                link.collided += 1;
            } else {
                link.received += 1;
                link.quality = packet.link_quality;
            }
        }
        node.packets.push(packet);
    }

    /// Files one captured line; returns the matrix it completes.
    fn log_line(&mut self, entry: CapturedLogEntry) -> Option<ConnectionMatrix> {
        let matrix = self
            .matrix_parser
            .handle_line(entry.node_id, entry.timestamp, &entry.content);
        if let Some(matrix) = &matrix {
            self.matrices.insert(entry.node_id, matrix.clone());
        }
        if entry.shown
            && let Some(node) = self.nodes.get_mut(&entry.node_id)
        {
            node.log_lines.push(LogLine {
                timestamp: entry.timestamp,
                content: entry.content,
                level: entry.level,
            });
        }
        matrix
    }
}

fn has_reached(reached: usize, all: usize, share: u8) -> bool {
    reached * 100 >= all * usize::from(share)
}

/// Where the events of a simulation go: to the collector, then to the window.
#[derive(Clone)]
pub struct Events {
    collector: Arc<Mutex<Collector>>,
    window: Option<UIRefreshQueueSender>,
}

impl std::fmt::Debug for Events {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("Events")
    }
}

impl Events {
    pub fn new(window: Option<UIRefreshQueueSender>) -> Self {
        Self {
            collector: Arc::default(),
            window,
        }
    }

    pub fn collector(&self) -> MutexGuard<'_, Collector> {
        self.collector.lock().unwrap()
    }

    pub fn emit(&self, event: UIRefreshState) {
        self.collector().observe(&event);
        self.show(event);
    }

    /// Tells the window only. It may miss the event if it is not being drawn.
    pub fn show(&self, event: UIRefreshState) {
        if let Some(window) = &self.window {
            let _ = window.try_send(event);
        }
    }

    pub fn packet(&self, node_id: u32, packet: NodeMessage) {
        self.collector().packet(node_id, packet);
    }

    pub fn message(&self, node_id: u32, message: FullMessage) {
        if let Some(node) = self.collector().nodes.get_mut(&node_id) {
            node.messages.push(message);
        }
    }

    pub fn log_lines(&self, entries: Vec<CapturedLogEntry>) {
        for entry in entries {
            let matrix = self.collector().log_line(entry);
            if let Some(matrix) = matrix {
                self.show(UIRefreshState::ConnectionMatrixUpdated(matrix));
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::UIRefreshQueue;
    use crate::simulation::types::LogLevel;
    use crate::ui::NodeUIState;

    fn with_nodes(count: u32, window: Option<UIRefreshQueueSender>) -> Events {
        let events = Events::new(window);
        events.emit(UIRefreshState::NodesUpdated(
            (1..=count)
                .map(|node_id| NodeUIState {
                    node_id,
                    position: Point { x: 0.0, y: 0.0 },
                    radio_strength: 1,
                })
                .collect(),
        ));
        events
    }

    /// Nobody empties the window's queue of 500: the collector knows all 2000.
    #[test]
    fn nothing_is_missed_when_the_window_is_not_drawn() {
        let queue: &'static UIRefreshQueue = Box::leak(Box::new(UIRefreshQueue::new()));
        let events = with_nodes(2001, Some(queue.sender()));
        events.collector().start_measurement(7, 1);
        for node in 2..=2001 {
            events.emit(UIRefreshState::NodeReachedInMeasurement(node, 7));
        }
        assert!(queue.is_full());
        let collector = events.collector();
        assert_eq!(collector.measurements[&7].reached.len(), 2001);
        assert!(collector.is_reached(7, 100));
    }

    #[test]
    fn measurements_at_the_same_time_are_kept_apart() {
        let events = with_nodes(4, None);
        events.collector().start_measurement(1, 1);
        events.collector().start_measurement(2, 4);
        events.emit(UIRefreshState::SendMessageInMeasurement(1));
        events.emit(UIRefreshState::NodeReachedInMeasurement(2, 1));
        events.emit(UIRefreshState::NodeReachedInMeasurement(2, 1));
        events.emit(UIRefreshState::NodeReachedInMeasurement(3, 2));
        events.emit(UIRefreshState::NodeReachedInMeasurement(2, 2));
        events.emit(UIRefreshState::NodeReachedInMeasurement(1, 2));
        let collector = events.collector();
        let nodes = |id| {
            let m: &Measurement = &collector.measurements[&id];
            m.reached.iter().map(|(node, _)| *node).collect::<Vec<_>>()
        };
        assert_eq!(nodes(1), [1, 2]);
        assert_eq!(nodes(2), [4, 3, 2, 1]);
        assert_eq!(collector.measurements[&1].packets, 1);
        assert_eq!(collector.measurements[&2].packets, 0);
        assert!(collector.is_reached(1, 50) && !collector.is_reached(1, 51));
        assert!(collector.measurements[&1].milestones[0].is_some());
        assert!(collector.measurements[&1].milestones[1].is_none());
        assert!(collector.measurements[&2].milestones[2].is_some());
    }

    #[test]
    fn a_history_counts_what_it_does_not_show() {
        let mut history = History::new(3);
        (1..=5).for_each(|entry| history.push(entry));
        let (last, missing) = history.last(2);
        assert_eq!(last.copied().collect::<Vec<_>>(), [4, 5]);
        assert_eq!(missing, 3);
        assert_eq!(history.last(9).1, 2);
    }

    /// The matrix arrives although the lines that carry it are not shown.
    #[test]
    fn a_matrix_does_not_depend_on_the_level_shown() {
        let events = with_nodes(2, None);
        let line = |content: &str| CapturedLogEntry {
            node_id: 1,
            timestamp: Instant::MIN,
            content: content.to_string(),
            level: LogLevel::Info,
            shown: false,
        };
        events.log_lines(vec![
            line("*TM9* Logging Connection Matrix, node_count: 1"),
            line("*TM9* connection_matrix_row: 1, values: _"),
            line("*TM9* Logging Connection Matrix ended"),
        ]);
        let collector = events.collector();
        assert_eq!(collector.matrices[&1].values, [[63]]);
        assert_eq!(collector.nodes[&1].log_lines.iter().len(), 0);
    }
}
