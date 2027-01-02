import sys,re
d,modes=sys.argv[1],sys.argv[2]; assert '/scratchpad/' in d
b=d+'/crates/moonblokz-radio-lib/src/'
p=b+'rx_handler.rs'; s=open(p).read()
def sub(t,a,c,n=1):
    assert t.count(a)==n,(t.count(a),a); return t.replace(a,c)
if 'A' in modes:
    i1=s.index("            Either4::First(mut received_packet) => {\n"); i2=s.index("            //Handle processing results from embedding",i1)
    i3=s.index("            Either4::Third(_) => {\n",i2); i4=s.index("            Either4::Fourth(_) => {\n",i3)
    end="        }\n    }\n}\n\n/// Processes a fully assembled message"; i5=s.index(end,i4)
    def body(t): t=t[t.index("=> {\n")+5:]; return t[:t.rindex("}")].replace("&mut relay_manager","relay_manager").replace("continue;","return;")
    A,Bb,C,D=body(s[i1:i2]),body(s[i2:i3]),body(s[i3:i4]),body(s[i4:i5])
    D=D.replace("                next_missing_packet_check = Instant::now() + retry_interval;\n","")
    RM="relay_manager: &mut RelayManager<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>"
    out="outgoing_message_queue_sender: OutgoingMessageQueueSender"
    # `continue` inside the inner for loops does not occur in these bodies
    fns=f'''
#[inline(never)]
fn on_packet(mut received_packet: crate::ReceivedPacket, packet_buffer: &mut PacketBuffer, last_received_messages: &LastReceivedMessages, {RM}, {out}, incoming_message_queue_sender: IncomingMessageQueueSender, rx_state_queue_sender: RxStateQueueSender) {{
{A}}}
#[inline(never)]
fn on_result(process_result: MessageProcessingResult, packet_buffer: &mut PacketBuffer, last_received_messages: &mut LastReceivedMessages, {RM}) {{
{Bb}}}
#[inline(never)]
fn on_timer({RM}, {out}) {{
{C}}}
#[inline(never)]
fn on_missing(packet_buffer: &mut PacketBuffer, retry_interval: Duration, own_node_id: u32, {out}) {{
{D}}}
'''
    s=s[:i1]+'''            Either4::First(p) => on_packet(p, &mut packet_buffer, &last_received_messages, &mut relay_manager, outgoing_message_queue_sender, incoming_message_queue_sender, rx_state_queue_sender),
            Either4::Second(r) => on_result(r, &mut packet_buffer, &mut last_received_messages, &mut relay_manager),
            Either4::Third(_) => on_timer(&mut relay_manager, outgoing_message_queue_sender),
            Either4::Fourth(_) => { next_missing_packet_check = Instant::now() + retry_interval; on_missing(&mut packet_buffer, retry_interval, own_node_id, outgoing_message_queue_sender) }
        }
    }
}
'''+fns+s[i5+len("        }\n    }\n}\n"):]
if 'B' in modes:
    s=sub(s,"    let mut relay_manager = RelayManager::<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>::with(","    let mut relay_manager = const { RelayManager::<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>::empty() };\n    relay_manager.start(")
    s=s.replace("    let mut packet_buffer = PacketBuffer::new();\n    let mut last_received_messages = LastReceivedMessages::new();\n\n    let mut rng","    let mut packet_buffer = PacketBuffer::new();\n    let mut last_received_messages = LastReceivedMessages::new();\n\n    let mut rng",1)
    q=b+'relay_manager.rs'; r=open(q).read()
    r=sub(r,"    pub(crate) fn with(\n        echo_request",'''    pub(crate) const fn empty() -> Self {
        RelayManager {
            connection_matrix: [[0; crate::CONNECTION_MATRIX_SIZE]; crate::CONNECTION_MATRIX_SIZE],
            connection_matrix_nodes: [0; CONNECTION_MATRIX_SIZE],
            connected_nodes_count: 1,
            wait_pool: WaitPool::empty(),
            echo_responses_wait_pool: [None; ECHO_RESPONSES_WAIT_POOL_SIZE],
            next_echo_request_time: Instant::from_ticks(0),
            echo_gathering_end_time: None,
            echo_request_minimal_interval: 1, echo_messages_target_interval: 0, echo_gathering_timeout: 0,
            own_node_id: 0,
            rng: crate::EMPTY_RNG,
        }
    }
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn start(&mut self, a: u16, b: u8, c: u8, w: u8, m: ScoringMatrix, own: u32, seed: u64) {
        let mut rng = WyRand::seed_from_u64(seed);
        let a = a.max(1);
        self.wait_pool.start(w as u64, m, rng.next_u64());
        self.next_echo_request_time = Instant::now() + Duration::from_secs(random_below(&mut rng, a as u64 * 60));
        self.echo_request_minimal_interval = a; self.echo_messages_target_interval = b; self.echo_gathering_timeout = c;
        self.own_node_id = own; self.rng = rng;
        self.connection_matrix_nodes[0] = own; self.connection_matrix[0][0] = 63;
    }
    pub(crate) fn with(
        echo_request''')
    open(q,'w').write(r)
    q=b+'wait_pool.rs'; r=open(q).read()
    r=sub(r,"    pub fn with(relay_position_delay",'''    pub(crate) const fn empty() -> Self {
        Self { items: [const { None }; WAIT_POOL_SIZE], relay_position_delay: 0, scoring_matrix: ScoringMatrix { matrix: [[0; 4]; 4], poor_limit: 0, excellent_limit: 0, relay_score_limit: 0 }, rng: crate::EMPTY_RNG }
    }
    pub(crate) fn start(&mut self, d: u64, m: ScoringMatrix, seed: u64) {
        self.relay_position_delay = d; self.scoring_matrix = m; self.rng = WyRand::seed_from_u64(seed);
    }
    pub fn with(relay_position_delay''')
    open(q,'w').write(r)
    for f in ('relay_manager.rs','wait_pool.rs'):
        q=b+f; r=open(q).read()
        r=r.replace('crate::EMPTY_RNG','None').replace('    rng: WyRand,','    rng: Option<WyRand>,').replace('&mut self.rng','self.rng.as_mut().unwrap()').replace('self.rng = rng;','self.rng = Some(rng);').replace('self.rng = WyRand::seed_from_u64(seed);','self.rng = Some(WyRand::seed_from_u64(seed));')
        r=r.replace('            rng: WyRand::seed_from_u64(rng_seed),','            rng: Some(WyRand::seed_from_u64(rng_seed)),').replace('            own_node_id,\n            rng,\n','            own_node_id,\n            rng: Some(rng),\n')
        open(q,'w').write(r)
open(p,'w').write(s)
