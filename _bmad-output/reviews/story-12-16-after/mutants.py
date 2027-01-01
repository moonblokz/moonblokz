import sys,os,shutil,subprocess,queue,threading,re,time
R,T=sys.argv[1:3]; C=R+'/crates/moonblokz-radio-lib'
M=[
('F1 limit one byte too high','messages/radio_message.rs','if length > RADIO_MAX_MESSAGE_SIZE {\n            return Err(MessageError::MessageSizeOverflow);\n        }\n        let mut full_payload','if length > RADIO_MAX_MESSAGE_SIZE + 1 {\n            return Err(MessageError::MessageSizeOverflow);\n        }\n        let mut full_payload'),
('2.2 index check removed','rx_handler.rs','if packet_index >= total_packet_count {','if false && packet_index >= total_packet_count {'),
('2.2 log index not widened','rx_handler.rs','rx_packet.packet_index() as u16 + 1,','rx_packet.packet_index() + 1,'),
('F2 search over the whole list','relay_manager.rs','self.connection_matrix_nodes[..self.connected_nodes_count]','self.connection_matrix_nodes'),
('F3 column not cleared','relay_manager.rs','                        row[lowest_quality_index] = 0;','                        let _ = &row;'),
('F4 echo not limited','relay_manager.rs','link_quality.min(QUALITY_MASK);\n                }\n            }\n        }\n\n        //If message is an echo_result','link_quality;\n                }\n            }\n        }\n\n        //If message is an echo_result'),
('F4 echo result send not limited','relay_manager.rs','echo_result_item.send_link_quality.min(QUALITY_MASK)','echo_result_item.send_link_quality'),
('F4 echo result receive not limited','relay_manager.rs','echo_result_item.receive_link_quality.min(QUALITY_MASK)','echo_result_item.receive_link_quality'),
('F6 count not compared','messages/radio_packet.rs','self.same_message(&other.data) && self.total_packet_count() == other.total_packet_count()','self.same_message(&other.data)'),
('F6 maximum not checked','rx_handler.rs','if total_packet_count > RADIO_MAX_PACKET_COUNT {','if false {'),
('F6 complete message takes all fragments','rx_handler.rs','packet_buffer.remove(|packet| packet.same_fragments(&rx_packet));','packet_buffer.remove(|packet| packet.same_message(&rx_packet.data));'),
('F6 fragments of a known block stay','rx_handler.rs','                    packet_buffer.remove(|packet| packet.same_message(msg.payload()));\n',''),
('F7 own message may be evicted','rx_handler.rs','                .filter(|(_, item)| !item.packet.same_fragments(&packet))\n',''),
('F7 eviction before the cache','rx_handler.rs','                    if first_of_message {\n','                    if first_of_message {\n                        let index = packet_buffer.items.iter().position(Option::is_none).unwrap_or(0);\n                        packet_buffer.remove_message_at(index);\n'),
('F9 packet lists not merged','wait_pool.rs','                item.message.extend_packets_to_send(&message);\n',''),
('F9 first requestor only','wait_pool.rs','item.requestors |= 1 << requestor;','if item.requestors == 0 { item.requestors = 1 << requestor; }'),
('F9 whole block not for everyone','wait_pool.rs','None => item.for_everyone = true,','None => {}'),
('F9 reply dropped with the general relay','wait_pool.rs','            self.for_everyone = false;\n','            return false;\n'),
('F9 parts answer a full request','messages/radio_message.rs','self.packets_to_send.is_none() && message.sequence()','message.sequence()'),
('F9 lost place ends the reply','wait_pool.rs','if !item.for_everyone && item.requestors == 0 {','if !item.for_everyone {'),
('F10 limit from the count','messages/radio_message.rs','let end = (start + count).min(self.length);','let end = (start + count).min(RADIO_PACKET_SIZE);'),
('F10 index not limited','messages/radio_message.rs','if (packet_index as usize) < RADIO_MAX_PACKET_COUNT {','if true {'),
('F11 zero limit not handled','lib.rs','    if limit == 0 {\n        0\n','    if false {\n        0\n'),
('F11 echo interval not at least 1','relay_manager.rs','echo_request_minimal_interval.max(1)','echo_request_minimal_interval'),
('F11 retry interval not at least 1','rx_handler.rs','retry_interval_for_missing_packets.max(1)','retry_interval_for_missing_packets'),
('F11 log of a past time','wait_pool.rs','.saturating_duration_since(Instant::now())\n                .as_secs()','.duration_since(Instant::now())\n                .as_secs()'),
('F12 above the limit only','wait_pool.rs','quality >= scoring_matrix.poor_limit','quality > scoring_matrix.poor_limit'),
('D1 search by sequence()','wait_pool.rs','.filter(|item| item.message == message)','.filter(|item| item.message.sequence().is_some() && item.message == message)'),
('D1 packet does not compare the checksum','messages/radio_packet.rs','self.data[5..RADIO_MULTI_PACKET_MESSAGE_HEADER_SIZE]\n                == other_header[5..RADIO_MULTI_PACKET_MESSAGE_HEADER_SIZE]','self.data[5..9] == other_header[5..9]'),
('D1 packet path by sequence()','relay_manager.rs','|waiting| packet.same_message(waiting.payload())','|waiting| packet.sequence().is_some() && packet.same_message(waiting.payload())'),
('D2 delay only while waiting','tx_scheduler.rs','.wait(max(earliest, rx_hold.until) + random_delay)','.wait(if max(earliest, rx_hold.until) > Instant::now() { max(earliest, rx_hold.until) + random_delay } else { Instant::now() })'),
('S5 states read after sending','tx_scheduler.rs','            while !rx_hold.wait(next_packet).await {}','            let _ = &rx_hold;\n            Timer::at(next_packet).await;'),
('D2 end of a reception restarts the delay','tx_scheduler.rs','min(rx_state_delay_timeout, Instant::now())','Instant::now()'),
('empty message costs a pause','tx_scheduler.rs','if message.get_packet_count() == 0 => {}','if false => {}'),
('D4 highest counter counts','rx_handler.rs','requests = requests.min(other.requests);','requests = requests.max(other.requests);'),
('D4 no turns','rx_handler.rs','.min_by_key(|&(_, requests, newest)| (requests, newest))','.min_by_key(|&(_, _, newest)| newest)'),
('D4 transaction uses up the turn','rx_handler.rs','        self.give_up_exhausted(MessageType::AddBlock, interval);\n','        self.give_up_exhausted(MessageType::AddBlock, interval);\n        if self.items.iter().flatten().any(|i| i.packet.message_type() == MessageType::AddTransaction as u8) { return None; }\n'),
('D4 exhausted blocks stay','rx_handler.rs','        self.give_up_exhausted(MessageType::AddBlock, interval);\n','        let _ = Self::give_up_exhausted;\n'),
('D4 four requests','rx_handler.rs','MAX_REQUESTS_FOR_MISSING_PACKETS: u8 = 3','MAX_REQUESTS_FOR_MISSING_PACKETS: u8 = 4'),
('D4 transaction never ages','rx_handler.rs','                packet_buffer.age_transactions(retry_interval);\n',''),
('D4 request counted when the queue is full','rx_handler.rs','                    Err(TrySendError::Full(failed_message)) => log!(\n                        Level::Warn,\n                        "Failed to send message to outgoing_message_queue. The queue is full. Dropping message: messagetype: {}, sender_node_id: {}",\n                        failed_message.message_type(),\n                        failed_message.sender_node_id()\n                    ),','                    Err(_) => packet_buffer.count_request(index, requests),'),
('S7 no check without a place','relay_manager.rs','return self.check_wait_pool(message, &empty_connections());','return RelayResult::None;'),
('S8 noise accepted','rx_handler.rs','if !rx_packet.is_well_formed() {','if false {'),
('S8 self link stored','relay_manager.rs','target_index_opt.filter(|&i| i != sender_index)','target_index_opt'),
('S10 eviction only of one fragment','rx_handler.rs','            if let Some(index) = oldest {\n                self.remove_message_at(index);','            if let Some(index) = oldest {\n                self.items[index] = None;'),
('F2 relay searches the whole list','relay_manager.rs','let sender_index = self.index_of(message.sender_node_id()).unwrap_or(0);\n        let sender_connections = if sender_index > 0 {\n            self.connection_matrix[sender_index]\n        } else {\n            empty_connections()\n        };\n        self.wait_pool.add','let sender_index = self.connection_matrix_nodes.iter().position(|&i| i == message.sender_node_id()).unwrap_or(0);\n        let sender_connections = if sender_index > 0 {\n            self.connection_matrix[sender_index]\n        } else {\n            empty_connections()\n        };\n        self.wait_pool.add'),
('new node keeps no quality','relay_manager.rs','                    self.connection_matrix[lowest_quality_index][0] = last_link_quality;\n',''),
('unreported link counts as 0','relay_manager.rs','0 => self.connection_matrix[i][0] & QUALITY_MASK,','0 => 0,'),
]
only=sys.argv[3:] 
q=queue.Queue(); res={}
for m in M:
    if not only or any(m[0].startswith(o) for o in only): q.put(m)
env=dict(os.environ,CARGO_INCREMENTAL='0',CARGO_PROFILE_DEV_DEBUG='0',CARGO_PROFILE_TEST_DEBUG='0',CARGO_NET_OFFLINE='true')
def work(k):
    d=f'{T}/mut{k}'; shutil.rmtree(d,ignore_errors=True); shutil.copytree(C,d,ignore=shutil.ignore_patterns('target','examples'))
    e=dict(env,CARGO_TARGET_DIR=f'{T}/tg-mut{k}')
    while True:
        try: n,f,a,b=q.get_nowait()
        except queue.Empty: return
        p=f'{d}/src/{f}'; s=open(f'{C}/src/{f}').read()
        if s.count(a)!=1: res[n]=f'NOT APPLIED ({s.count(a)})'; continue
        open(p,'w').write(s.replace(a,b))
        r=subprocess.run(['cargo','test','--lib','--no-default-features','--features','radio-device-echo,memory-config-medium'],cwd=d,env=e,capture_output=True,text=True)
        o=r.stdout+r.stderr; open(p,'w').write(s)
        bad=sorted(set(re.findall(r'^test (\S+) \.\.\. FAILED',o,re.M)))
        res[n]=('killed by '+', '.join(x.split('::')[-1] for x in bad)) if bad else ('COMPILE ERROR '+'\n'.join(re.findall(r'^error.*',o,re.M)[:3]) if r.returncode else 'SURVIVED')
t=time.time(); th=[threading.Thread(target=work,args=(k,)) for k in range(5)]
[x.start() for x in th]; [x.join() for x in th]
for m in M:
    if m[0] in res: print(f'{m[0]} | {res[m[0]]}')
print(round(time.time()-t),'s')
