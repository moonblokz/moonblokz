"""Change a throwaway copy of the simulator and the radio library for parts.py (Story 12.6, D7).

  python3 -I parts_probe.py <folder with crates/moonblokz-radio-lib and tools/moonblokz-radio-simulator>
Then build there: cargo build --release --no-default-features --features memory-config-medium
  PROBE_ANSWER  percent of the nodes that give parts of a block they received (default 100, as the simulator does);
                the creator always does
  PROBE_SIDE    1: no node accepts the signatures of a block (a side block, or nodes that are Collecting)
  PROBE_NOASK   1: packets of a block handed over without accepted signatures are collected, but not asked for
"""
import sys


def change(path, *pairs):
    text = open(path).read()
    for old, new in pairs:
        assert text.count(old) == 1, (path, old, text.count(old))
        text = text.replace(old, new)
    open(path, "w").write(text)


change(sys.argv[1] + "/tools/moonblokz-radio-simulator/src/simulation/node_task.rs",
       ("/// Context for managing node state", '''fn answers(node: u32) -> bool {
    static P: std::sync::OnceLock<u32> = std::sync::OnceLock::new();
    let p = *P.get_or_init(|| std::env::var("PROBE_ANSWER").ok().map_or(100, |v| v.parse().unwrap()));
    node.wrapping_mul(2654435761) % 1009 % 100 < p
}
fn side() -> bool {
    static P: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *P.get_or_init(|| std::env::var("PROBE_SIDE").is_ok_and(|v| v == "1"))
}

/// Context for managing node state'''),
       ("signatures_accepted: true,", "signatures_accepted: !side(),"),
       ("        let Some(request_blockpart_iterator)", '''        if stored_message.sender_node_id() != self.node_id && !answers(self.node_id) {
            return;
        }

        let Some(request_blockpart_iterator)'''),
       ("if self.arrived_messages.contains_key(&sequence) {\n            let _ = self.manager.report",
        "if !side() && self.arrived_messages.contains_key(&sequence) {\n            let _ = self.manager.report"))
change(sys.argv[1] + "/crates/moonblokz-radio-lib/src/rx_handler.rs",
       ("    fn store(&mut self, packet: RadioPacket, link_quality: u8", "    fn store(&mut self, packet: RadioPacket, asked: u8, link_quality: u8"),
       ("                link_quality,\n                requests: 0,", "                link_quality,\n                requests: asked,"),
       ("packet_buffer.store(rx_packet, received_packet.link_quality);",
        "let asked = if handed_over.contains_message(&rx_packet) { MAX_REQUESTS_FOR_MISSING_PACKETS } else { 0 };\n"
        "                    packet_buffer.store(rx_packet, asked, received_packet.link_quality);"),
       ("    loop {\n        // ", "    let no_ask = std::env::var(\"PROBE_NOASK\").is_ok_and(|v| v == \"1\");\n"
        "    let mut handed_over = LastReceivedMessages::new();\n    loop {\n        // "),
       ("                // Further packets of this message are not needed. Not so with a block whose\n",
        "                if let MessageProcessingResult::NewBlockAdded { message: ref msg, signatures_accepted: false } = process_result {\n"
        "                    if no_ask { handed_over.add_message(msg); }\n                }\n"
        "                // Further packets of this message are not needed. Not so with a block whose\n"))
