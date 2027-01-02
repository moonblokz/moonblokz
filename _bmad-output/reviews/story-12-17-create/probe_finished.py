"""As probe.py, for the finished code of Story 12.17: the rules are in the code, so this only adds the load
(supports, a busy application, nodes that join one after the other) and counts what is lost.

  python3 -I probe_finished.py <copy with tools/moonblokz-radio-simulator and crates/moonblokz-radio-lib>
Settings by environment: PROBE_VERIFY_MS, PROBE_JOIN_S, PROBE_OUT, as in probe.py. In the losses of the
incoming queue, 15 is a question that was not asked because only one place was free.
"""
import os
source = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe.py")).read()
head, rest = source.split('change(LIB + "lib.rs",', 1)
exec(head.replace("| NewBlockAdded(m) |", "| NewBlockAdded { message: m, .. } |"))
node_task = rest[rest.index('change(SIM + "runner.rs"'):rest.index('path = LIB + "radio_devices')]
for end in ("\\n", "\n"):  # escaped in the text to find, real in the text to put there
    new = end.join(["NewBlockAdded {", "                message: msg.clone(),", "                signatures_accepted: true,", "            },", "        );"])
    node_task = node_task.replace("NewBlockAdded(msg.clone())," + end + "        );", new)
exec(node_task)
change(LIB + "lib.rs",
       ("mod relay_manager;\n", "pub mod probe;\nmod relay_manager;\n", 1),
       ("outgoing_message_queue_sender.try_send(message)?;", "crate::probe::try_send(outgoing_message_queue_sender, crate::probe::OUT, message)?;", 1),
       ("process_result_queue_sender.try_send(message_processing_result)?;", "crate::probe::try_send(process_result_queue_sender, crate::probe::RES, message_processing_result)?;", 1))
change(LIB + "rx_handler.rs",
       ("    if let Err(TrySendError::Full(failed_message)) = result {\n", "    if let Err(TrySendError::Full(failed_message)) = result {\n        crate::probe::lost(crate::probe::OUT, failed_message.message_type());\n", 1),
       ("incoming_message_queue_sender.try_send(IncomingMessageItem::NewMessage(message))", "crate::probe::try_send(&incoming_message_queue_sender, crate::probe::IN, IncomingMessageItem::NewMessage(message))", 1),
       ("if incoming_message_queue_sender.free_capacity() < 2\n", "if { let full = incoming_message_queue_sender.free_capacity() < 2; if full { crate::probe::lost(crate::probe::IN, 15); } full }\n", 1),
       ("        if self.items.iter().all(Option::is_some) {\n", "        crate::probe::seen(crate::probe::BUF, self.items.iter().flatten().count() + 1);\n        if self.items.iter().all(Option::is_some) {\n            crate::probe::lost(crate::probe::BUF, packet.message_type());\n", 1),
       ("    let mut rng = WyRand::seed_from_u64(rng_seed);\n    let mut relay_manager", "    if crate::probe::join_s(own_node_id) > 0 { let start = Timer::after(Duration::from_secs(crate::probe::join_s(own_node_id))); let deaf = async { loop { let _ = rx_packet_queue_receiver.receive().await; } }; embassy_futures::select::select(start, deaf).await; }\n    let mut rng = WyRand::seed_from_u64(rng_seed);\n    let mut relay_manager", 1))
change(LIB + "wait_pool.rs",
       ("        for item_opt in self.items.iter_mut() {\n            if item_opt.is_none() {\n", "        crate::probe::seen(crate::probe::POOL, self.items.iter().flatten().count() + 1);\n        for item_opt in self.items.iter_mut() {\n            if item_opt.is_none() {\n", 1),
       ("            self.items[min_index] = Some(new_item);\n        }", "            crate::probe::lost(crate::probe::POOL, self.items[min_index].as_ref().map_or(0, |i| i.message.message_type()));\n            self.items[min_index] = Some(new_item);\n        } else {\n            crate::probe::lost(crate::probe::POOL, new_item.message.message_type());\n        }", 1))
