# Throwaway: builds the radio's relay manager in place, in a static (a COPY only).
import sys
d=sys.argv[1]; assert '/scratchpad/' in d
b=d+'/crates/moonblokz-radio-lib/src/'
def e(f,ps):
    s=open(b+f).read()
    for a,c in ps:
        assert s.count(a)==1,(f,s.count(a),a); s=s.replace(a,c)
    open(b+f,'w').write(s)
e('relay_manager.rs',[('    pub(crate) fn with(\n        echo_request','''    #[inline(never)]
    #[allow(clippy::too_many_arguments)]
    pub(crate) unsafe fn init_at(p: *mut Self, a: u16, b: u8, c: u8, w: u8, m: ScoringMatrix, own: u32, seed: u64) {
        use core::ptr::addr_of_mut as at;
        let mut rng = WyRand::seed_from_u64(seed);
        at!((*p).connection_matrix).write_bytes(0, 1);
        at!((*p).connection_matrix_nodes).write_bytes(0, 1);
        at!((*p).connected_nodes_count).write(1);
        WaitPool::init_at(at!((*p).wait_pool), w as u64, m, rng.next_u64());
        at!((*p).echo_responses_wait_pool).write([None; ECHO_RESPONSES_WAIT_POOL_SIZE]);
        at!((*p).next_echo_request_time).write(Instant::now() + Duration::from_secs(rng.next_u64() % (a as u64 * 60)));
        at!((*p).echo_gathering_end_time).write(None);
        at!((*p).echo_request_minimal_interval).write(a);
        at!((*p).echo_messages_target_interval).write(b);
        at!((*p).echo_gathering_timeout).write(c);
        at!((*p).own_node_id).write(own);
        at!((*p).rng).write(rng);
        (*p).connection_matrix_nodes[0] = own;
        (*p).connection_matrix[0][0] = 63;
    }
    pub(crate) fn with(
        echo_request''')])
e('wait_pool.rs',[('    pub fn with(relay_position_delay','''    pub(crate) unsafe fn init_at(p: *mut Self, delay: u64, m: ScoringMatrix, seed: u64) {
        use core::ptr::addr_of_mut as at;
        for i in 0..WAIT_POOL_SIZE { at!((*p).items[i]).write(None); }
        at!((*p).relay_position_delay).write(delay);
        at!((*p).scoring_matrix).write(m);
        at!((*p).rng).write(WyRand::seed_from_u64(seed));
    }
    pub fn with(relay_position_delay''')])
s=open(b+'rx_handler.rs').read()
i=s.index('    let mut relay_manager = RelayManager::<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>::with(')
j=s.index(');',i)+2
args=s[i:j].split('::with(')[1]
s=s[:i]+'''    static mut RM: core::mem::MaybeUninit<RelayManager<CONNECTION_MATRIX_SIZE, WAIT_POOL_SIZE>> = core::mem::MaybeUninit::uninit();
    let relay_manager = unsafe {
        let p = (*core::ptr::addr_of_mut!(RM)).as_mut_ptr();
        RelayManager::init_at(p, '''+args+'''
        &mut *p
    };'''+s[j:].replace('&mut relay_manager','&mut *relay_manager')
open(b+'rx_handler.rs','w').write(s)
