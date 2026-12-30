# Throwaway: a board program that times the key lookups (a COPY only).  keybench.py <copy> after|before
import sys
d,mode=sys.argv[1:]; assert '/scratchpad/' in d
f=d+'/crates/moonblokz-blockchain/src/api/calls.rs'; s=open(f).read()
a='    pub fn local_node_id(&self) -> u32 {'; assert s.count(a)==1
# the doc comment above local_node_id must stay with it: insert at the impl's first line instead
i=s.rindex('\n{\n',0,s.index(a))+3
new='''    /// Throwaway key bench: plants full balance blocks, then times the lookups.
    #[inline(never)]
    pub fn key_bench(&mut self, us: fn() -> u64) -> [u64; 8] {
        use moonblokz_chain_types::{BlockBuilder, BlockHeader, NodeInfo, NODE_INFO_SIZE};
        let per = (moonblokz_chain_types::MAX_PAYLOAD_SIZE - 5) / NODE_INFO_SIZE;
        let nodes = 1000usize.min(MAX_NODES);
        let key = |n: usize| { let mut k = [0x5Au8; PUBLIC_KEY_SIZE]; k[PUBLIC_KEY_SIZE - 2..].copy_from_slice(&(n as u16).to_le_bytes()); k };
        let mut n = 1usize; let mut seq = 100u32;
        while n < nodes {
            let header = BlockHeader { version: 1, sequence: seq, creator: 0, mined_amount: 0, payload_type: PAYLOAD_TYPE_BALANCE,
                consumed_votes: 0, first_voted_node: 0, consumed_votes_from_first_voted_node: 0, previous_hash: [0xEE; 32], signature: [0u8; SIGNATURE_SIZE] };
            let mut b = BlockBuilder::new().header(header);
            let end = (n + per).min(nodes);
            for m in n..end { if b.add_node_info(&NodeInfo::new(m as u32, 0, 0, &key(m))).is_err() { return [m as u64; 8]; } }
            let _ = b.set_max_node_id(nodes as u32 - 1);
            let Ok(block) = b.build_signed(&self.crypto) else { return [2; 8] };
            let v = block.view();
            let mut e = BlockEntry::new(v.hash(), NONE_REF, seq);
            e.set_payload_type(v.payload_type()); e.set_len(block.len() as u32);
            let Ok(idx) = self.blocks.insert(e) else { return [3; 8] };
            if self.storage.save_block(idx, &block, false).is_err() { return [4; 8]; }
            for m in n..end { self.node_info.seed_node(m as u32, SEED idx); }
            n = end; seq += 1;
        }
        let mut out = [0u64; 8];
        out[0] = u64::from(seq - 100); out[1] = per as u64;
        let mut good = 0u64;
        let t = us(); if KEYOF(1) == Some(key(1)) { good += 1; } out[2] = us() - t;
        let t = us(); if KEYOF(per as u32) == Some(key(per)) { good += 1; } out[3] = us() - t;
        let t = us(); for m in 1..=per { if KEYOF(m as u32) == Some(key(m)) { good += 1; } } out[4] = us() - t;
        let t = us(); if SEARCH(&key(60000)) == Some(false) { good += 1; } out[5] = us() - t;
        let t = us(); if SEARCH(&key(nodes - 1)) == Some(true) { good += 1; } out[6] = us() - t;
        out[7] = good; out
    }

'''
if mode=='after':
    new=new.replace('SEED idx','0, idx')
    import re
    new=re.sub(r'KEYOF\(((?:[^()]|\([^()]*\))*)\)',r'self.key_of(\1, None).ok().flatten()',new)
    new=re.sub(r'SEARCH\((&key\([^)]*\))\)',r'self.key_is_registered(\1, None).ok()',new)
else:
    new=new.replace('SEED idx','&key(m), 0, idx')
    import re
    new=re.sub(r'KEYOF\(((?:[^()]|\([^()]*\))*)\)',r'self.node_info.public_key_of(\1).copied()',new)
    new=re.sub(r'SEARCH\((&key\([^)]*\))\)',r'Some(self.node_info.key_is_registered(\1))',new)
s=s[:i]+new+s[i:]; open(f,'w').write(s)
f=d+'/firmware/moonblokz-node-rp2040/src/bin/bench.rs'; s=open(f).read()
i=s.index('    let mut whole = Digest::new();\n'); j=s.index('    line(format_args!("DIGEST')
s=s[:i]+'''    let (mut own_node_id, mut key, mut offset) = (own_node_id, key, offset);
    let _ = (&mut own_node_id, &mut key, &mut offset);
    if storage.init(key, own_node_id, [0u8; INIT_PARAMS_SIZE]).is_err() { fail(1, "init").await; }
    let mut slot: MaybeUninit<Chain<'_>> = MaybeUninit::uninit();
    let Ok(crypto) = Crypto::new(key) else { fail(1, "key").await };
    let bc = node(&mut slot, &mut storage, crypto, own_node_id, NODE_ZERO_PUBLIC_KEY);
    embassy_futures::yield_now().await;
    let o = bc.key_bench(micros);
    loop {
        line(format_args!("KEYS blocks={} per={} first={} last={} balance_block={} search_absent={} search_last={} good={}", o[0], o[1], o[2], o[3], o[4], o[5], o[6], o[7])).await;
        Timer::after_secs(1).await;
    }
}

#[allow(dead_code)]
async fn unused() {
    let whole = Digest::new();
'''+s[j:]
open(f,'w').write(s)
f=d+'/firmware/moonblokz-node-rp2040/src/profile.rs'; s=open(f).read()
for n in ('258','211'): s=s.replace(f'MAX_NODES: usize = {n};','MAX_NODES: usize = %s;'%('1000' if mode=='after' or n!='258' else '258'))
open(f,'w').write(s)
