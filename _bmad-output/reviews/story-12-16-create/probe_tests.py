import re,sys
p=sys.argv[1]
def app(f,body):
    s=open(p+'/src/'+f).read().rstrip()
    assert s.endswith('}')
    open(p+'/src/'+f,'w').write(s[:-1]+body+'\n}\n')
app('relay_manager.rs','''
    fn full() -> RelayManager<{ crate::CONNECTION_MATRIX_SIZE }, { crate::WAIT_POOL_SIZE }> {
        RelayManager::with(1, 1, 1, 1, test_scoring_matrix(), OWN_ID, 42)
    }
    #[test]
    fn probe_node_zero_is_registered() {
        let mut rm = full();
        rm.process_received_message(&RadioMessage::request_echo_with(0), 40);
        assert_eq!(rm.connected_nodes_count, 2);
    }
    #[test]
    fn probe_node_zero_values_do_not_leak() {
        let mut rm = full();
        rm.process_received_message(&RadioMessage::echo_with(0, OWN_ID, 50), 40);
        rm.process_received_message(&RadioMessage::request_echo_with(7), 1);
        assert_eq!(rm.connection_matrix_nodes[1], 7);
        assert_eq!((rm.connection_matrix[0][1], rm.connection_matrix[1][0]), (0, 0));
    }
    #[test]
    fn probe_replacement_clears_column() {
        let mut rm = full();
        let n = crate::CONNECTION_MATRIX_SIZE;
        for id in 2..=(n as u32) { rm.process_received_message(&RadioMessage::echo_with(id, OWN_ID, 20), 20); }
        assert_eq!(rm.connected_nodes_count, n);
        rm.process_received_message(&RadioMessage::request_echo_with(9999), 60);
        let i = rm.connection_matrix_nodes.iter().position(|&x| x == 9999).unwrap();
        assert_eq!(rm.connection_matrix[0][i], 0);
    }
    #[test]
    fn probe_foreign_quality_is_masked() {
        let mut rm = full();
        rm.process_received_message(&RadioMessage::echo_with(2, OWN_ID, 255), 20);
        assert_eq!(rm.connection_matrix[0][1] & DIRTY_MASK, 0);
    }
    #[test]
    fn probe_transaction_copy_updates_item() {
        let mut rm = RelayManager::<{ crate::CONNECTION_MATRIX_SIZE }, { crate::WAIT_POOL_SIZE }>::with(1,1,1,1,
            ScoringMatrix::new([[1,1,1,1];4],16,48,0), OWN_ID, 42);
        let tx = |s| RadioMessage::add_transaction_with(s, 5, super::super::messages_checksum(&[9]), &[9]);
        rm.process_processing_result(MessageProcessingResult::NewTransactionAdded(tx(3)));
        rm.process_processing_result(MessageProcessingResult::NewTransactionAdded(tx(4)));
        assert_eq!(rm.wait_pool.probe_len(), 1);
    }
    #[test]
    fn probe_block_copy_updates_item() {
        let mut rm = full();
        rm.process_processing_result(MessageProcessingResult::NewBlockAdded(RadioMessage::add_block_with(3,5,&[9])));
        rm.process_processing_result(MessageProcessingResult::NewBlockAdded(RadioMessage::add_block_with(4,5,&[9])));
        assert_eq!(rm.wait_pool.probe_len(), 1);
    }
    #[test]
    fn probe_junk_type_makes_no_node() {
        let mut rm = full();
        let mut data = [0u8; crate::RADIO_PACKET_SIZE]; data[0] = 0xEE; data[1] = 77;
        rm.process_received_message(&RadioMessage::from_single_packet(RadioPacket { data, length: 1 }), 40);
        assert_eq!(rm.connected_nodes_count, 1);
    }
    #[test]
    fn probe_zero_echo_interval() { let _ = RelayManager::<{ crate::CONNECTION_MATRIX_SIZE }, 4>::with(0, 1, 1, 1, test_scoring_matrix(), OWN_ID, 42); }
    #[test]
    fn probe_zero_position_delay() {
        let mut rm = RelayManager::<{ crate::CONNECTION_MATRIX_SIZE }, 4>::with(1, 1, 1, 0, test_scoring_matrix(), OWN_ID, 42);
        rm.process_processing_result(MessageProcessingResult::NewBlockAdded(RadioMessage::add_block_with(3,5,&[9])));
    }
    #[test]
    fn probe_full_block_survives_pending_parts() {
        let mut rm = full();
        rm.process_received_message(&RadioMessage::echo_with(2, OWN_ID, 50), 50);
        let mut parts = [false; crate::RADIO_MAX_PACKET_COUNT]; parts[1] = true;
        let body = [7u8; 1000];
        rm.process_processing_result(MessageProcessingResult::RequestedBlockPartsFound(RadioMessage::add_block_with_packet_list(OWN_ID, 5, &body, parts), 2));
        rm.process_processing_result(MessageProcessingResult::RequestedBlockFound(RadioMessage::add_block_with(OWN_ID, 5, &body)));
        assert_eq!(rm.wait_pool.probe_packets(), 5);
    }
''')
app('messages/radio_message.rs','''
    #[test]
    fn probe_oversized_block() { let _ = RadioMessage::add_block_with(1, 1, &[0; 2016]); }
    #[test]
    fn probe_oversized_transaction() { let _ = RadioMessage::add_transaction_with(1, 1, 0, &[0; 2016]); }
    #[test]
    fn probe_part_iterator_stops_at_length() {
        let mut m = RadioMessage::request_block_part_with(1, 5, 6);
        m.add_packet_index_to_request_block_part(3).unwrap();
        m.payload[13] = 200;
        assert_eq!(m.get_request_block_part_iterator().unwrap().count(), 1);
    }
''')
s=open(p+'/src/wait_pool.rs').read()
s=s.replace("    pub(crate) fn next_activation_time","    #[cfg(test)] pub(crate) fn probe_len(&self)->usize{self.items.iter().flatten().count()}\n    #[cfg(test)] pub(crate) fn probe_packets(&self)->usize{self.items.iter().flatten().map(|i|i.message.get_packet_count()).max().unwrap()}\n    pub(crate) fn next_activation_time",1)
open(p+'/src/wait_pool.rs','w').write(s)
s=open(p+'/src/messages/mod.rs').read()
print([l for l in s.splitlines() if 'mod ' in l or 'use' in l])
r=open(p+'/src/relay_manager.rs').read().replace("super::super::messages_checksum(&[9])","0")
open(p+'/src/relay_manager.rs','w').write(r)
# end-to-end in the receive task
app('rx_handler.rs','''
    struct Rig { rx: &'static crate::RxPacketQueue, inc: &'static crate::IncomingMessageQueue, out: &'static crate::OutgoingMessageQueue, st: &'static crate::RxStateQueue }
    async fn rig<F: core::future::Future<Output=()>>(retry: u8, f: impl FnOnce(Rig) -> F) {
        let out: &'static crate::OutgoingMessageQueue = Box::leak(Box::new(Channel::new()));
        let inc: &'static crate::IncomingMessageQueue = Box::leak(Box::new(Channel::new()));
        let rx: &'static crate::RxPacketQueue = Box::leak(Box::new(Channel::new()));
        let st: &'static crate::RxStateQueue = Box::leak(Box::new(Channel::new()));
        let pr: &'static crate::ProcessResultQueue = Box::leak(Box::new(Channel::new()));
        let task = rx_handler(inc.sender(), out.sender(), rx.receiver(), st.sender(), pr.receiver(), 60, 60, 60, 1, scoring(), retry, 1, 5);
        embassy_futures::select::select(task, f(Rig { rx, inc, out, st })).await;
    }
    fn pkt(sender: u32, seq: u32, total: u8, index: u8) -> RadioPacket {
        let mut data = [0u8; crate::RADIO_PACKET_SIZE];
        data[0] = 6; data[1..5].copy_from_slice(&sender.to_le_bytes()); data[5..9].copy_from_slice(&seq.to_le_bytes());
        data[13] = total; data[14] = index;
        RadioPacket { data, length: crate::RADIO_PACKET_SIZE }
    }
    fn of(m: &RadioMessage, i: usize) -> RadioPacket { m.get_packet(i).unwrap() }
    async fn feed(r: &Rig, p: RadioPacket) { r.rx.send(crate::ReceivedPacket { packet: p, link_quality: 40 }).await; Timer::after_millis(2).await; while r.st.try_receive().is_ok() {} }
    fn blocks(r: &Rig) -> usize { let mut n = 0; while let Ok(i) = r.inc.try_receive() { if matches!(i, IncomingMessageItem::NewMessage(_)) { n += 1 } } n }
    #[test]
    fn probe_one_forged_total_does_not_drop_the_block() {
        embassy_futures::block_on(rig(200, |r| async move {
            let m = RadioMessage::add_block_with(3, 5, &[7; 500]);
            feed(&r, of(&m, 0)).await;
            let mut f = of(&m, 1); f.data[13] = 12; f.data[14] = 1; f.data[1] = 9;
            feed(&r, f).await;
            feed(&r, of(&m, 1)).await; feed(&r, of(&m, 2)).await;
            assert_eq!(blocks(&r), 1);
        }));
    }
    #[test]
    fn probe_full_buffer_keeps_the_message_being_received() {
        embassy_futures::block_on(rig(200, |r| async move {
            let m = RadioMessage::add_block_with(3, 5, &[7; 500]);
            feed(&r, of(&m, 0)).await;
            for s in 0..(INCOMING_PACKET_BUFFER_SIZE as u32 - 1) { feed(&r, pkt(4, 100 + s, 3, 0)).await; }
            feed(&r, of(&m, 1)).await; feed(&r, of(&m, 2)).await;
            assert_eq!(blocks(&r), 1);
        }));
    }
    #[test]
    fn probe_missing_parts_request_ends_and_rotates() {
        embassy_futures::block_on(rig(1, |r| async move {
            feed(&r, pkt(4, 100, 3, 0)).await; feed(&r, pkt(4, 101, 3, 0)).await;
            let mut seen = [0u32; 2];
            Timer::after_millis(6500).await;
            while let Ok(m) = r.out.try_receive() { if m.message_type() == 5 { seen[(m.sequence().unwrap() - 100) as usize] += 1; } }
            assert!(seen[0] > 0 && seen[1] > 0, "requests per message {seen:?}");
        }));
    }
''')
app('wait_pool.rs','''
    #[test]
    fn probe_quality_at_poor_limit_counts_for_position() {
        let mut p = WaitPool::<4, { crate::CONNECTION_MATRIX_SIZE }>::with(1, ScoringMatrix::new([[0,1,2,3];4],16,48,0), 42);
        let mut m: ConnectionMatrix = [[0; crate::CONNECTION_MATRIX_SIZE]; crate::CONNECTION_MATRIX_SIZE];
        m[1] = [60; crate::CONNECTION_MATRIX_SIZE];
        let mut own = [0; crate::CONNECTION_MATRIX_SIZE]; own[2] = 20;
        let mut heard = [0; crate::CONNECTION_MATRIX_SIZE]; heard[1] = 16;
        p.add_or_update_message(support(5, 3), &m, &own, &heard, None);
        assert!(p.items[0].as_ref().unwrap().activation_time >= Instant::now() + Duration::from_millis(900));
    }
''')
