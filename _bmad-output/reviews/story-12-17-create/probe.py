"""Turn a throwaway copy of the simulator and the radio library into a measuring program (Story 12.17).

  python3 -I probe.py <folder with tools/moonblokz-radio-simulator and crates/moonblokz-radio-lib>
Changes the copy only. Then `cargo build --release` in its simulator. Settings by environment:
  PROBE_LIMITS  places of: outgoing, incoming, results, wait pool, fragments, packets to send, matrix
                (default: those of memory-config-large, 8,10,10,20,50,64,100)
  PROBE_VERIFY_MS  time the application needs for a new block or support; it answers nothing meanwhile
  PROBE_TICK_S  check for missing packets this often, by the age of each message (0: as today)
  PROBE_REDRAW  1: a heard copy moves a waiting relay only if it reached a further node
  PROBE_HOLD  1: a relay that is due stays in the wait pool while the outgoing queue is full
              2: also while only one place is free; that one is left to the application
  PROBE_TXWAIT  1: the scheduler waits for a place among the packets to send instead of dropping one
  PROBE_ASK  1: a question is asked only if a place for a message stays free
  PROBE_KEEP  1: while the incoming queue is full, the last packet of a complete message waits beside the fragments
  PROBE_CAD_MIN, PROBE_CAD_ADD  pause after a busy channel, ms: at least, and random part (300, 200)
  PROBE_FIRST_S  the first echo request comes within this time after the start, at random (0: as today)
  PROBE_BOOT  so many requests belong to the start; the pause before each further one doubles, from PROBE_FIRST_S on
  PROBE_JOIN_S  every node starts at its own time within this many seconds, in mixed order; before that it hears nothing
  PROBE_OUT  file for the occupancy and the losses, written at `quit`
A block with a number from 500000 on is supported by 40 of 100 nodes (identifier mod 100 below 40).
"""
import sys

ROOT = sys.argv[1]
LIB, SIM = ROOT + "/crates/moonblokz-radio-lib/src/", ROOT + "/tools/moonblokz-radio-simulator/src/"


def change(path, *pairs):
    text = open(path).read()
    for old, new, count in pairs:
        assert text.count(old) == count, (path, old, text.count(old))
        text = text.replace(old, new)
    open(path, "w").write(text)


open(LIB + "probe.rs", "w").write('''
use embassy_sync::{blocking_mutex::raw::CriticalSectionRawMutex as M, channel::{Sender, TrySendError}};
use std::sync::{atomic::{AtomicU64, Ordering::Relaxed}, OnceLock};
pub const OUT: usize = 0; pub const IN: usize = 1; pub const RES: usize = 2; pub const POOL: usize = 3;
pub const BUF: usize = 4; pub const TXQ: usize = 5; pub const MATRIX: usize = 6;
const NAMES: [&str; 7] = ["out", "in", "results", "pool", "fragments", "tx", "matrix"];
static SEEN: [[AtomicU64; 128]; 7] = [const { [const { AtomicU64::new(0) }; 128] }; 7];
static LOST: [[AtomicU64; 16]; 7] = [const { [const { AtomicU64::new(0) }; 16] }; 7];
pub static SUPPORTS: AtomicU64 = AtomicU64::new(0);
pub fn env(name: &str) -> u64 { std::env::var(name).ok().and_then(|v| v.parse().ok()).unwrap_or(0) }
pub fn limit(i: usize) -> usize {
    static L: OnceLock<Vec<usize>> = OnceLock::new();
    L.get_or_init(|| std::env::var("PROBE_LIMITS").unwrap_or("8,10,10,20,50,64,100".into()).split(',').map(|v| v.parse().unwrap()).collect())[i]
}
pub fn tick() -> u64 { static T: OnceLock<u64> = OnceLock::new(); *T.get_or_init(|| env("PROBE_TICK_S")) }
pub fn redraw() -> bool { static T: OnceLock<bool> = OnceLock::new(); *T.get_or_init(|| env("PROBE_REDRAW") == 1) }
pub fn hold() -> usize { static T: OnceLock<usize> = OnceLock::new(); *T.get_or_init(|| env("PROBE_HOLD") as usize) }
pub fn txwait() -> bool { static T: OnceLock<bool> = OnceLock::new(); *T.get_or_init(|| env("PROBE_TXWAIT") == 1) }
pub fn ask() -> bool { static T: OnceLock<bool> = OnceLock::new(); *T.get_or_init(|| env("PROBE_ASK") == 1) }
pub fn keep() -> bool { static T: OnceLock<bool> = OnceLock::new(); *T.get_or_init(|| env("PROBE_KEEP") == 1) }
pub fn cad_min() -> u64 { static T: OnceLock<u64> = OnceLock::new(); *T.get_or_init(|| match env("PROBE_CAD_MIN") { 0 => 300, v => v }) }
pub fn cad_add() -> u64 { static T: OnceLock<u64> = OnceLock::new(); *T.get_or_init(|| match env("PROBE_CAD_ADD") { 0 => 200, v => v }) }
pub fn first_s() -> u64 { static T: OnceLock<u64> = OnceLock::new(); *T.get_or_init(|| env("PROBE_FIRST_S")) }
pub fn boot() -> u64 { static T: OnceLock<u64> = OnceLock::new(); *T.get_or_init(|| env("PROBE_BOOT")) }
pub fn join_s(node: u32) -> u64 { static T: OnceLock<u64> = OnceLock::new(); let all = *T.get_or_init(|| env("PROBE_JOIN_S")); all * (node as u64 * 7919 % 1009) / 1009 }
pub fn verify_ms() -> u64 { static T: OnceLock<u64> = OnceLock::new(); *T.get_or_init(|| env("PROBE_VERIFY_MS")) }
/// Places taken, the new one included
pub fn seen(i: usize, n: usize) { SEEN[i][n.min(127)].fetch_add(1, Relaxed); }
/// By message type; 15: a question, 0: not known
pub fn lost(i: usize, kind: u8) { LOST[i][kind as usize & 15].fetch_add(1, Relaxed); }
pub trait Kind { fn kind(&self) -> u8; }
impl Kind for crate::RadioMessage { fn kind(&self) -> u8 { self.message_type() } }
impl Kind for crate::RadioPacket { fn kind(&self) -> u8 { self.message_type() } }
impl Kind for crate::IncomingMessageItem { fn kind(&self) -> u8 { match self { Self::NewMessage(m) => m.message_type(), _ => 15 } } }
impl Kind for crate::MessageProcessingResult { fn kind(&self) -> u8 { use crate::MessageProcessingResult::*; match self {
    RequestedBlockFound(m) | RequestedBlockPartsFound(m, _) | NewBlockAdded(m) | NewTransactionAdded(m) | SendReplyTransaction(m) | NewSupportAdded(m) => m.message_type(), _ => 15 } } }
pub fn try_send<T: Kind, const N: usize>(s: &Sender<'static, M, T, N>, i: usize, item: T) -> Result<(), TrySendError<T>> {
    if s.len() >= limit(i) { lost(i, item.kind()); return Err(TrySendError::Full(item)); }
    seen(i, s.len() + 1);
    let kind = item.kind();
    s.try_send(item).inspect_err(|_| lost(i, kind))
}
pub fn dump() {
    let Ok(path) = std::env::var("PROBE_OUT") else { return };
    let list = |a: &[AtomicU64]| a.iter().enumerate().filter(|(_, v)| v.load(Relaxed) > 0).map(|(k, v)| format!("\\"{k}\\":{}", v.load(Relaxed))).collect::<Vec<_>>().join(",");
    let parts: Vec<_> = (0..7).map(|i| format!("\\"{}\\":{{\\"seen\\":{{{}}},\\"lost\\":{{{}}}}}", NAMES[i], list(&SEEN[i]), list(&LOST[i]))).collect();
    std::fs::write(path, format!("{{{},\\"supports\\":{}}}", parts.join(","), SUPPORTS.load(Relaxed))).unwrap();
}
''')
change(LIB + "lib.rs",
       ("mod relay_manager;\n", "pub mod probe;\nmod relay_manager;\n", 1),
       ("outgoing_message_queue_sender.try_send(message)?;", "crate::probe::try_send(outgoing_message_queue_sender, crate::probe::OUT, message)?;", 1),
       ("process_result_queue_sender.try_send(message_processing_result)?;", "crate::probe::try_send(process_result_queue_sender, crate::probe::RES, message_processing_result)?;", 1))
change(LIB + "rx_handler.rs",
       ("    loop {\n        match select4(\n            rx_packet_queue_receiver.receive(),", """    let mut stash: Vec<crate::ReceivedPacket> = Vec::new();
    loop {
        match select4(
            async {
                loop {
                    if !stash.is_empty() && incoming_message_queue_sender.len() < crate::probe::limit(crate::probe::IN) { return stash.remove(0); }
                    if stash.is_empty() { return rx_packet_queue_receiver.receive().await; }
                    if let embassy_futures::select::Either::First(p) = embassy_futures::select::select(rx_packet_queue_receiver.receive(), Timer::after(Duration::from_millis(50))).await { return p; }
                }
            },""", 1),
       ("                    packet_buffer.store(rx_packet.clone());\n", """                    if crate::probe::keep() && incoming_message_queue_sender.len() >= crate::probe::limit(crate::probe::IN)
                        && packet_buffer.slots_of(&rx_packet)[..total_packet_count].iter().filter(|s| s.is_none()).count() == 1 {
                        if !stash.iter().any(|p| p.packet.same_fragments(&rx_packet)) { stash.push(crate::ReceivedPacket { packet: rx_packet, link_quality: received_packet.link_quality }); }
                        continue;
                    }
                    packet_buffer.store(rx_packet.clone());\n""", 1),
       ("                            if let (Some(sequence), Some(payload_checksum)) =\n                                (rx_packet.sequence(), rx_packet.payload_checksum())\n", "                            if let (Some(sequence), Some(payload_checksum), true) =\n                                (rx_packet.sequence(), rx_packet.payload_checksum(), !crate::probe::ask() || incoming_message_queue_sender.len() + 1 < crate::probe::limit(crate::probe::IN))\n", 1),
       ("Timer::at(relay_manager.calculate_next_timeout()),", "Timer::at(if crate::probe::hold() > 0 && outgoing_message_queue_sender.len() + crate::probe::hold() > crate::probe::limit(crate::probe::OUT) { relay_manager.calculate_next_timeout().max(Instant::now() + Duration::from_millis(200)) } else { relay_manager.calculate_next_timeout() }),", 1),
       ("            Either4::Third(_) => {\n", "            Either4::Third(_) => {\n                if crate::probe::hold() > 0 && outgoing_message_queue_sender.len() + crate::probe::hold() > crate::probe::limit(crate::probe::OUT) { continue; }\n", 1),
       ("outgoing_message_queue_sender.try_send(response_message)", "crate::probe::try_send(&outgoing_message_queue_sender, crate::probe::OUT, response_message)", 1),
       ("match outgoing_message_queue_sender.try_send(request)", "match crate::probe::try_send(&outgoing_message_queue_sender, crate::probe::OUT, request)", 1),
       ("outgoing_message_queue_sender.try_send(message)", "crate::probe::try_send(&outgoing_message_queue_sender, crate::probe::OUT, message)", 1),
       ("incoming_message_queue_sender.try_send(IncomingMessageItem::NewMessage(message))", "crate::probe::try_send(&incoming_message_queue_sender, crate::probe::IN, IncomingMessageItem::NewMessage(message))", 1),
       ("""if incoming_message_queue_sender
                                    .try_send(IncomingMessageItem""", """if crate::probe::try_send(&incoming_message_queue_sender, crate::probe::IN, IncomingMessageItem""", 1),
       ("if self.items.iter().all(Option::is_some) {", "crate::probe::seen(crate::probe::BUF, self.items.iter().flatten().count() + 1);\n        if self.items.iter().take(crate::probe::limit(crate::probe::BUF)).all(Option::is_some) {\n            crate::probe::lost(crate::probe::BUF, packet.message_type());", 1),
       ("self.items.iter_mut().find(|slot| slot.is_none())", "self.items.iter_mut().take(crate::probe::limit(crate::probe::BUF)).find(|slot| slot.is_none())", 1),
       ("                    item.requests = requests + 1;\n", "                    item.requests = requests + 1;\n                    if crate::probe::tick() > 0 { item.arrival_time = Instant::now(); }\n", 1),
       ("next_missing_packet_check = Instant::now() + retry_interval;", "next_missing_packet_check = Instant::now() + if crate::probe::tick() > 0 { Duration::from_secs(crate::probe::tick()) } else { retry_interval };", 2))
change(LIB + "tx_scheduler.rs",
       ("            // Attempt to send the packet to the radio device\n", "            while crate::probe::txwait() && radio_device_sender.len() >= crate::probe::limit(crate::probe::TXQ) { Timer::after(Duration::from_millis(5)).await; }\n", 1),
       ("match radio_device_sender.try_send(packet)", "match crate::probe::try_send(radio_device_sender, crate::probe::TXQ, packet)", 1))
change(LIB + "relay_manager.rs",
       ("if self.connected_nodes_count < CONNECTION_MATRIX_SIZE {", "if self.connected_nodes_count < crate::probe::limit(crate::probe::MATRIX) {", 2),
       ("in self.connection_matrix[0].iter().enumerate().skip(1) {", "in self.connection_matrix[0].iter().enumerate().take(crate::probe::limit(crate::probe::MATRIX)).skip(1) {", 1))
change(LIB + "wait_pool.rs",
       ("        for item_opt in self.items.iter_mut() {\n            if item_opt.is_none() {\n", "        crate::probe::seen(crate::probe::POOL, self.items.iter().flatten().count() + 1);\n        for item_opt in self.items.iter_mut().take(crate::probe::limit(crate::probe::POOL)) {\n            if item_opt.is_none() {\n", 1),
       ("for (i, item_opt) in self.items.iter().enumerate() {\n            if let Some(item) = item_opt {\n                let score", "for (i, item_opt) in self.items.iter().take(crate::probe::limit(crate::probe::POOL)).enumerate() {\n            if let Some(item) = item_opt {\n                let score", 1),
       ("            self.items[min_index] = Some(new_item);\n        }", "            crate::probe::lost(crate::probe::POOL, self.items[min_index].as_ref().map_or(0, |i| i.message.message_type()));\n            self.items[min_index] = Some(new_item);\n        } else {\n            crate::probe::lost(crate::probe::POOL, new_item.message.message_type());\n        }", 1),
       ("            *message_conn = max(*message_conn, sender_conn & QUALITY_MASK);\n", "            if *message_conn < self.scoring_matrix.poor_limit && sender_conn & QUALITY_MASK >= self.scoring_matrix.poor_limit { reached = true; }\n            *message_conn = max(*message_conn, sender_conn & QUALITY_MASK);\n", 1),
       ("        let sequence = item.message.sequence().unwrap_or(0);\n        for (message_conn", "        let sequence = item.message.sequence().unwrap_or(0);\n        let mut reached = !crate::probe::redraw();\n        for (message_conn", 1),
       ("        // Recalculate activation time with new position and jitter as half the range\n", "        if !reached { return; }\n", 1))

change(SIM + "runner.rs", ("            Command::Quit {} => Ok(json!({})),", "            Command::Quit {} => { moonblokz_radio_lib::probe::dump(); Ok(json!({})) }", 1))
change(SIM + "simulation/node_task.rs",
       ("    arrived_messages: HashMap<u32, moonblokz_radio_lib::RadioMessage>,\n", "    arrived_messages: HashMap<u32, moonblokz_radio_lib::RadioMessage>,\n    supports: std::collections::HashSet<Vec<u8>>,\n", 1),
       ("            arrived_messages: HashMap::new(),\n", "            arrived_messages: HashMap::new(),\n            supports: Default::default(),\n", 1),
       ("            moonblokz_radio_lib::MessageProcessingResult::NewBlockAdded(msg.clone()),\n        );\n", """            moonblokz_radio_lib::MessageProcessingResult::NewBlockAdded(msg.clone()),
        );
        if sequence >= 500000 && self.node_id % 100 < 40 {
            if let Ok(support) = moonblokz_radio_lib::RadioMessage::support_with(self.node_id, sequence, self.node_id, 0, &[7; 32], &[9; 64]) {
                self.supports.insert(support.support_body().unwrap().to_vec());
                let _ = self.manager.send_message(support);
            }
        }
""", 1),
       ("        if message_type == MessageType::RequestBlockPart as u8 {\n", """        if message_type == MessageType::Support as u8 && self.supports.insert(msg.support_body().unwrap().to_vec()) {
            moonblokz_radio_lib::probe::SUPPORTS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            let _ = self.manager.report_message_processing_status(moonblokz_radio_lib::MessageProcessingResult::NewSupportAdded(msg.clone()));
        }
        if message_type == MessageType::RequestBlockPart as u8 {
""", 1),
       ("    loop {\n        match select3(\n            context.manager.receive_message(),\n", """    // The application handles one message at a time and is busy until `until`.
    let mut busy: Option<(IncomingMessageItem, Instant)> = None;
    loop {
        match select3(
            async {
                if let Some((_, until)) = &busy { embassy_time::Timer::at(*until).await; return Ok(busy.take().unwrap().0); }
                let item = context.manager.receive_message().await;
                let ms = moonblokz_radio_lib::probe::verify_ms();
                if let (Ok(IncomingMessageItem::NewMessage(m)), true) = (&item, ms > 0) {
                    let new = (m.message_type() == MessageType::AddBlock as u8 && !context.arrived_messages.contains_key(&m.sequence().unwrap()))
                        || (m.message_type() == MessageType::Support as u8 && !context.supports.contains(m.support_body().unwrap()));
                    if new {
                        busy = Some((item.ok().unwrap(), Instant::now() + embassy_time::Duration::from_millis(ms)));
                        embassy_time::Timer::at(busy.as_ref().unwrap().1).await;
                        return Ok(busy.take().unwrap().0);
                    }
                }
                item
            },
""", 1))

path = LIB + "radio_devices/simulator.rs"
text = open(path).read()
head, tail = text.split("const CAD_MAX_ADDITIONAL_WAIT_TIME: u64 = 200;")
head = head.replace("const CAD_MINIMAL_WAIT_TIME: u64 = 300;", "")
assert tail.count("CAD_MINIMAL_WAIT_TIME") == 1 and tail.count("CAD_MAX_ADDITIONAL_WAIT_TIME") == 1
open(path, "w").write(head.rstrip("\n") + "\n" + tail.replace("CAD_MINIMAL_WAIT_TIME", "crate::probe::cad_min()").replace("CAD_MAX_ADDITIONAL_WAIT_TIME", "crate::probe::cad_add()"))

change(LIB + "rx_handler.rs", ("    let mut rng = WyRand::seed_from_u64(rng_seed);\n    let mut relay_manager", "    if crate::probe::join_s(own_node_id) > 0 { let start = Timer::after(Duration::from_secs(crate::probe::join_s(own_node_id))); let deaf = async { loop { let _ = rx_packet_queue_receiver.receive().await; } }; embassy_futures::select::select(start, deaf).await; }\n    let mut rng = WyRand::seed_from_u64(rng_seed);\n    let mut relay_manager", 1))
change(LIB + "relay_manager.rs",
       ("    connected_nodes_count: usize,\n", "    connected_nodes_count: usize,\n    requests_sent: u32,\n", 1),
       ("            connected_nodes_count: 1, // Start", "            requests_sent: 0,\n            connected_nodes_count: 1, // Start", 1),
       ("                    echo_request_minimal_interval as u64 * 60,\n", "                    if crate::probe::first_s() > 0 { crate::probe::first_s() } else { echo_request_minimal_interval as u64 * 60 },\n", 1),
       ("            self.next_echo_request_time =\n                Instant::now() + Duration::from_secs(echo_request_interval);\n", """            self.requests_sent += 1;
            let echo_request_interval = if (self.requests_sent as u64) < crate::probe::boot() {
                let pause = crate::probe::first_s() << self.requests_sent;
                echo_request_interval.min(pause + random_below(&mut self.rng, pause / 2))
            } else { echo_request_interval };
            self.next_echo_request_time =
                Instant::now() + Duration::from_secs(echo_request_interval);
""", 1))
