import subprocess,os,shutil,sys
from concurrent.futures import ThreadPoolExecutor
R='/path/to/moonblokz/crates'; SC='/path/to/scratchpad'
B='moonblokz-blockchain/src/api/'
M=[ # name, file, old, new
('first entry','keys.rs','let of_node = |id: u32, _: &[u8]| id == node;','let of_node = |_: u32, _: &[u8]| true;'),
('released = no key','keys.rs','            return Err(ProcessingError::MissingSeedKey);','            return Ok(None);'),
('unread = no key (lookup)','keys.rs','key.map(Some).ok_or(ProcessingError::StorageRead)','Ok(key)'),
('key from the slot','keys.rs','Some((idx, view)) if idx == source =>','Some((idx, view)) if idx == source && idx == NONE_REF =>'),
('own registrations not searched','keys.rs','            .is_some()\n        {\n            return Ok(true);','            .is_some() && slot == NONE_REF\n        {\n            return Ok(true);'),
('own searches the one judged','keys.rs','held == key && self.node_info.seed_source_of(id) == Some(slot)','held == key && id < u32::MAX'),
('only registrations searched','keys.rs','PAYLOAD_TYPE_BALANCE | PAYLOAD_TYPE_TRANSACTION','PAYLOAD_TYPE_TRANSACTION'),
('failed read skipped','keys.rs','None => fault = Some(ProcessingError::StorageRead),','None => {}'),
('released skipped in search','keys.rs','            .then_some(ProcessingError::MissingSeedKey);','            .then_some(ProcessingError::MissingSeedKey).filter(|_| false);'),
('creator fault trusted','step.rs','Ok(self.key_of(view.creator(), None)?.map(','Ok(self.key_of(view.creator(), None).ok().flatten().map('),
('tx fault = no key','step.rs','let Some(key) = self.key_of(signer_node_id, applying)? else','let Some(key) = self.key_of(signer_node_id, applying).ok().flatten() else'),
('input fault = no key','step.rs','            .key_of(initializer, applying)?\n','            .key_of(initializer, applying).ok().flatten()\n'),
('entry fault = mismatch','step.rs','.key_of(owner, Some((idx, view)))?','.key_of(owner, Some((idx, view))).ok().flatten()'),
('search fault = fresh','step.rs','if self.key_is_registered(reg.new_public_key(), applying)? {','if self.key_is_registered(reg.new_public_key(), applying).unwrap_or(false) {'),
('fact fault trusted','fact.rs','let key = self.key_of(c, None)?;','let key = self.key_of(c, None).ok().flatten();'),
('prepass fault skipped','switch.rs','Err(err) => return PrePass::Local(err),','Err(_) => {}'),
('replay cause','balance.rs','.map_err(|_| build(CreationFault::Unreadable))?','.map_err(|_| build(CreationFault::MissingKey))?'),
('gate open on fault','creation.rs','            && matches!(self.key_of(self.local_node_id, None),\n                Ok(Some(key)) if &key == self.crypto.public_key().serialize())','            && self.key_of(self.local_node_id, None).ok().flatten().is_none_or(|key| &key == self.crypto.public_key().serialize())'),
('gate: unseeded node 0','creation.rs','        self.node_info.is_seeded(self.local_node_id)\n            && matches!','        self.local_node_id < u32::MAX\n            && matches!'),
('search before signature','transaction_intake.rs','            && derivation.signatures_verified\n            && let Some(reg)','            && let Some(reg)'),
('step fault not pending','transaction_intake.rs','Err(_) => Err(ProcessingError::StorageRead),','Err(_) => Ok(false),'),
('taken id not hidden','transaction_intake.rs','if scan_fault && id_taken =>','if scan_fault && id_taken && s == 0 =>'),
('named node unread = no','transaction_intake.rs','                Err(_) => Err(()),\n            };','                Err(_) => Ok(false),\n            };'),
('searched twice','transaction_intake.rs','                Ok(()) => Ok(false),\n','                Ok(()) => self.key_is_registered(reg.new_public_key(), None),\n'),
('support stored unchecked','support.rs','                return Ok(SupportTaken::MissingKey);','                self.approval.store(j, support.signature()); return Ok(SupportTaken::MissingKey);'),
('evidence fault = evidence','evidence.rs','self.key_of(*signer, None).ok()??','match self.key_of(*signer, None) { Ok(Some(key)) => key, _ => return Some(false) }'),
('sibling fault = evidence','support.rs','        let key = self.key_of(supporter, None).ok()??;\n        Some(if','        let Ok(Some(key)) = self.key_of(supporter, None) else { return Some(Err(SupportRefusal::SignatureInvalid)) };\n        Some(if'),
('builder fault = aggregate','proposer.rs','.map_err(|_| CreationFault::Unreadable)?\n                .ok_or_else(fault)?','.map_err(|_| fault())?\n                .ok_or_else(fault)?'),
('absent source skipped','keys.rs','            fault = Some(ProcessingError::StorageRead);\n        }\n        let mut buf','        }\n        let mut buf'),
]
N=5; filt=sys.argv[1:] 
ms=[m for m in M if not filt or m[0] in filt]
def work(w):
    d=f'{SC}/mut{w}'; res=[]
    subprocess.run(['rsync','-a','--delete','--exclude','target',R+'/',d+'/crates/'],check=True)
    env=dict(os.environ,RUST_MIN_STACK='4194304',CARGO_TARGET_DIR=f'{SC}/mt{w}')
    for name,f,a,b in ms[w::N]:
        p=f'{d}/crates/{B}{f}'; s=open(p).read()
        if s.count(a)!=1: res.append((name,f'PATTERN x{s.count(a)}')); continue
        open(p,'w').write(s.replace(a,b))
        o=subprocess.run(['cargo','test','--lib','--no-default-features','--features','schnorr,block-size-2015,logging'],cwd=d+'/crates/moonblokz-blockchain',env=env,capture_output=True,text=True)
        open(p,'w').write(s)
        fails=[l.split()[1].replace('api::tests::','') for l in o.stdout.splitlines() if l.startswith('test ') and l.endswith('FAILED')]
        res.append((name,('KILLED '+', '.join(fails[:4])+f' ({len(fails)})') if fails else ('SURVIVED' if o.returncode==0 else 'BUILD '+[l for l in o.stderr.splitlines() if l.startswith('error')][0])))
    return res
with ThreadPoolExecutor(N) as ex:
    for r in ex.map(work,range(N)):
        for n,v in r: print(f'{n:34} {v}')
