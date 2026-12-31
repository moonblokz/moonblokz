//! Story 11.8 — a public key is read from its node's seed source. Each reader
//! is given a source that cannot be read: a local fault, never evidence and
//! never trust (AC3); the search of a registered key; the reads of FR14.

use super::fixtures::*;
use super::intake::transfer_by;
use super::*;
use crate::api::creation::{CreationError, CreationFault, unbuilt_block};
use crate::api::switch::Twin;
use crate::api::{LocalRejectReason, LocalTransactionOutcome as Outcome};

const CONFIRMED: Outcome = Outcome::Rejected(LocalRejectReason::AlreadyConfirmed);
const LOST: ProcessingError = ProcessingError::StorageRead;

fn key(byte: u8) -> [u8; PUBLIC_KEY_SIZE] {
    let crypto = Crypto::new([byte; PRIVATE_KEY_SIZE]).ok().expect("key");
    *crypto.public_key().serialize()
}

/// The key of `node` cannot be read from now on: its source is an unwritten slot.
fn lose<S: StorageTrait>(bc: &mut Chain16<S>, node: u32) {
    plant_keys(bc, 4, &[(node, key_of(node))], false);
}

/// The source of `node` was released by the horizon (`SEED_SOURCE_RELEASED`).
fn release<S: StorageTrait>(bc: &mut Chain16<S>, node: u32) {
    let idx = plant_keys(bc, 3, &[(node, key_of(node))], true);
    bc.node_info.release_seed_source(idx);
}

fn registration(init: u32, node: u32, byte: u8, signer: u8) -> Registration {
    let vote = u32::from(init == 0);
    registration_tx_keyed(5, init, node, byte, TEST_REGISTRATION_PRICE, vote, signer)
}

/// `add`'s transactions in a block at #6 by the top.
fn at_six(g: &SupportChain, a5: &Block, add: impl FnOnce(&mut BlockBuilder)) -> Block {
    by_top(g, &tx_block(6, a5.view().hash(), 0, add))
}

/// AC2.3: the key is the node's own entry of its source, a registration or a
/// balance block, also after the source moved.
#[test]
fn a_key_is_read_from_the_seed_source() {
    let (_, mut l, _) = support_chain(2);
    for node in 0..=5 {
        assert_eq!(l.key_of(node, None), Ok(Some(key(key_of(node)))));
    }
    assert_eq!(l.key_of(6, None), Ok(None), "not registered");
    // Other bytes than the registrations': the balance block is what is read.
    plant_keys(&mut l, 5, &[(1, 0x51), (3, 0x53), (4, 0x54)], true);
    for (node, byte) in [(1, 0x51), (3, 0x53), (4, 0x54), (5, key_of(5))] {
        assert_eq!(l.key_of(node, None), Ok(Some(key(byte))), "node {node}");
    }
    // A source that does not name the node is a fault, not "no key".
    let source = l.node_info.seed_source_of(3).expect("seeded");
    l.node_info.move_seed_source(5, source);
    assert_eq!(l.key_of(5, None), Err(LOST));
    release(&mut l, 2);
    assert_eq!(l.key_of(2, None), Err(ProcessingError::MissingSeedKey));
}

/// AC3 in the per-block step: the creator, both kinds of initializer, the
/// registration's, a balance entry. Each block is valid while the key is read.
#[test]
fn the_step_takes_an_unreadable_key_as_a_local_fault() {
    let (g, _, blocks) = support_chain(2);
    let a5 = &blocks[5];
    let transfer = at_six(&g, a5, |b| {
        let tx = transfer_by(3, key_of(3), 0, 5, 5, TEST_TRANSFER_FEE, 1, 7);
        b.add_node_transfer(&tx).ok().expect("transfer");
    });
    let complex = at_six(&g, a5, |b| {
        let tx = utxo_tx_vote(1, 6, &[], Some((3, 5 + CX_FEE)), &[Err((1, 5))]);
        b.add_complex_transaction(&tx).ok().expect("complex");
    });
    let registering = at_six(&g, a5, |b| {
        let tx = registration(3, 6, 0x40, key_of(3));
        b.add_registration(&tx).ok().expect("registration");
    });
    let listed = by_top(
        &g,
        &listed_balance_block(&g, 6, a5.view().hash(), &[0, 3], 5),
    );
    let by_one = normal_after(&g, a5, 1, 1);
    for (case, node, block) in [
        ("creator", 1, &by_one),
        ("transfer", 3, &transfer),
        ("balance input", 3, &complex),
        ("registration", 3, &registering),
        ("balance entry", 3, &listed),
    ] {
        for complete in [true, false] {
            let projection = || Projection {
                complete,
                ..Projection::COMPLETE
            };
            let mut l = peer_on(2, local_storage(2), &blocks);
            assert_ne!(
                step_error(&mut l, block, projection()),
                Some(LOST),
                "{case}: readable"
            );
            lose(&mut l, node);
            let told = step_error(&mut l, block, projection());
            assert_eq!(told, Some(LOST), "{case}, complete {complete}");
            release(&mut l, node);
            assert_eq!(
                step_error(&mut l, block, projection()),
                Some(ProcessingError::MissingSeedKey),
                "{case}, released"
            );
        }
    }
    // Control: the creator's block is valid when its key is read.
    let mut l = peer_on(2, local_storage(2), &blocks);
    assert_eq!(step_error(&mut l, &by_one, Projection::COMPLETE), None);
}

/// AC3.2: a received block whose creator's key cannot be read is kept, neither
/// applied nor marked, whether well or badly signed.
#[test]
fn intake_judges_nothing_without_the_key() {
    let (g, _, blocks) = support_chain(2);
    let good = normal_after(&g, &blocks[5], 1, 1);
    let v = good.view();
    let bad = resign(&good, 1, v.consumed_votes(), 0x66);
    for block in [&good, &bad] {
        for released in [false, true] {
            let mut l = peer_on(2, local_storage(2), &blocks);
            if released {
                release(&mut l, 1);
            } else {
                lose(&mut l, 1);
            }
            assert_eq!(
                receive(&mut l, block),
                ReceiveBlockOutcome::AcceptedSilently
            );
            assert_eq!(head_of(&l), (5, blocks[5].view().hash()));
            let idx = slot(&l, block);
            let entry = l.blocks.get(idx).expect("kept");
            assert!(!entry.is_signature_verified() && !entry.is_on_active_chain());
        }
    }
}

/// AC4.1: a node registered in a block pays in the same block, where the slot
/// the block goes to still holds other bytes: a registration of the same node
/// with another key. As a head extension, in a switch and in the FR3 pass.
#[test]
fn a_key_registered_in_the_same_block_is_the_blocks_own() {
    let (g, mut l, blocks) = support_chain(2);
    let a5 = &blocks[5];
    let registering = |byte: u8, amount: u64| {
        at_six(&g, a5, |b| {
            let reg = registration(0, 6, byte, key_of(0));
            b.add_registration(&reg).ok().expect("registration");
            let funds = transfer_by(0, key_of(0), 6, 10_000 + amount, 5, TEST_TRANSFER_FEE, 1, 8);
            b.add_node_transfer(&funds).ok().expect("funds");
            let pays = transfer_by(6, byte, 0, 5, 5, TEST_TRANSFER_FEE, 1, 9);
            b.add_node_transfer(&pays).ok().expect("pays");
        })
    };
    let block = registering(0x40, 1);
    let stale = registering(0x41, 2);
    let next = l.blocks.next_free_index().expect("a free slot");
    l.storage
        .save_block(next, &stale, false)
        .ok()
        .expect("save");
    assert_eq!(step_error(&mut l, &block, Projection::COMPLETE), None);
    assert_eq!(
        receive(&mut l, &block),
        ReceiveBlockOutcome::AcceptedSilently
    );
    assert_eq!(slot(&l, &block), next, "precondition: the stale slot");
    assert_eq!(head_of(&l), (6, block.view().hash()));
    assert_eq!(l.key_of(6, None), Ok(Some(key(0x40))));
    // The twin with another key: one of the two orders is a switch.
    let mut other = peer_on(2, local_storage(2), &blocks);
    for b in [&stale, &block] {
        receive(&mut other, b);
    }
    receive(&mut l, &stale);
    assert_eq!(head_of(&l), head_of(&other), "one winner in both orders");
    let won = if head_of(&l).1 == block.view().hash() {
        0x40
    } else {
        0x41
    };
    for node in [&l, &other] {
        assert_eq!(node.key_of(6, None), Ok(Some(key(won))));
    }
    let mut joiner = local_node(2, local_storage(2));
    for b in blocks[1..].iter().chain([&block, &blocks[0]]) {
        receive(&mut joiner, b);
    }
    assert_eq!(head_of(&joiner), (6, block.view().hash()), "the pass");
}

/// AC4.2, AC5: a registered key is refused, whatever holds it: a registration
/// of the same block, an earlier one, a balance block. A source that cannot be
/// read hides nothing that is found, and is never "not registered".
#[test]
fn a_registered_key_is_found_wherever_it_is() {
    let (g, mut l, blocks) = support_chain(2);
    let a5 = &blocks[5];
    let regs = |keys: &[u8]| {
        at_six(&g, a5, |b| {
            for (node, &byte) in (6..).zip(keys) {
                let reg = registration(0, node, byte, key_of(0));
                b.add_registration(&reg).ok().expect("registration");
            }
        })
    };
    let duplicate = Some(ValidationReason::DuplicatePublicKey);
    assert_eq!(step_reason(&mut l, &regs(&[0x40, 0x41])), None);
    assert_eq!(step_reason(&mut l, &regs(&[0x40, 0x40])), duplicate);
    assert_eq!(step_reason(&mut l, &regs(&[key_of(4)])), duplicate);
    plant_keys(&mut l, 5, &[(3, 0x53), (4, 0x54)], true);
    assert_eq!(
        step_reason(&mut l, &regs(&[0x54])),
        duplicate,
        "balance block"
    );
    lose(&mut l, 5);
    assert_eq!(
        step_reason(&mut l, &regs(&[0x54])),
        duplicate,
        "found anyway"
    );
    assert_eq!(
        step_error(&mut l, &regs(&[0x40]), Projection::COMPLETE),
        Some(LOST)
    );
    release(&mut l, 5);
    assert_eq!(
        step_error(&mut l, &regs(&[0x40]), Projection::COMPLETE),
        Some(ProcessingError::MissingSeedKey)
    );
}

/// FR14 on `l`: the outcome, whether the scan stays pending, and the reads.
fn judged(l: &mut Chain16<FailingSupportStorage>, bytes: &[u8]) -> (Outcome, bool, u32) {
    let next = l.next_block().ok().expect("a next block");
    let reads = l.storage.reads.get();
    let tx = TransactionView::from_bytes(bytes).expect("a transaction");
    let judgment = l.judge_on_chain(&tx, next, true);
    let reads = l.storage.reads.get() - reads;
    (judgment.outcome, judgment.scan_fault, reads)
}

/// AC5.2 (DEC-677): only a registered initializer's signature causes the
/// search, and it runs once. Two slots are seed sources here: #0 and `a2`.
#[test]
fn a_stranger_causes_no_search_of_the_keys() {
    let (_, mut l, _) = support_chain_on(2, failing_storage(2), 16, |_| {});
    let sources = (0..TEST_MAX_BLOCKS as u32)
        .filter(|&idx| l.node_info.is_seed_source(idx))
        .count() as u32;
    assert_eq!(sources, 2);
    let four = key_of(4);
    let zero = key_of(0);
    // The honest repetition: one read.
    let told = judged(&mut l, registration(0, 4, four, zero).as_bytes());
    assert_eq!(told, (CONFIRMED, false, 1));
    // An unknown initializer: none; a bad signature of a known one: its key's.
    let told = judged(&mut l, registration(9, 6, four, 0x66).as_bytes());
    assert_ne!(told.0, CONFIRMED);
    assert_eq!(told.2, 0, "unknown initializer");
    let told = judged(&mut l, registration(3, 6, four, 0x66).as_bytes());
    assert_ne!(told.0, CONFIRMED);
    assert_eq!(told.2, 1, "bad signature");
    // Node #0's signature holds: one search, by the step or after it.
    let told = judged(&mut l, registration(0, 6, 0x40, zero).as_bytes());
    assert_eq!(told, (Outcome::Created, false, sources), "a new key");
    let told = judged(&mut l, registration(0, 6, four, zero).as_bytes());
    assert_eq!(told.0, CONFIRMED, "the step's search");
    assert!(told.2 <= sources);
    let told = judged(&mut l, registration(0, 8, four, zero).as_bytes());
    assert_eq!(told.0, CONFIRMED, "past the watermark");
    assert!(told.2 <= sources);
    let told = judged(&mut l, registration(0, 8, 0x40, zero).as_bytes());
    assert_eq!((told.1, told.2), (false, sources), "waits, searched once");
}

/// AC3: the creator's key could not be read before a switch: it stops before a
/// block is undone.
#[test]
fn a_switch_does_not_start_without_the_key() {
    let (g, mut l, blocks) = support_chain(3);
    let d = deviation_after(&g, &blocks[5], 2, 1);
    assert_eq!(receive(&mut l, &d), ReceiveBlockOutcome::AcceptedSilently);
    assert_eq!(head_of(&l), (6, d.view().hash()), "precondition");
    release(&mut l, 1);
    let n = normal_after(&g, &blocks[5], 1, 1);
    super::logging::listen();
    assert_eq!(receive(&mut l, &n), ReceiveBlockOutcome::AcceptedSilently);
    assert_eq!(head_of(&l), (6, d.view().hash()), "the head stays");
    assert_eq!(status_of(&l, &n), Some(BlockStatus::Connected), "kept");
    assert!(super::logging::heard_of("result=local:missing-seed-key"));
}

/// AC3: a twin fact whose proof's key cannot be read is a local fault, also
/// where an unknown key is trusted.
#[test]
fn a_twin_fact_without_the_key_is_a_local_fault() {
    let (mut l, _, a3, y) = super::fact::twin_chain();
    let block = super::fact::fact_with(4, a3.view().hash(), 0, key_of(0), 0, &y, 0);
    let view = block.view();
    lose(&mut l, 1);
    let idx = l.blocks.next_free_index().expect("a free slot");
    let mut entry = BlockEntry::new(view.hash(), slot(&l, &a3), 4);
    entry.set_payload(&view);
    l.blocks.insert_at(idx, entry);
    for complete in [true, false] {
        let projection = Projection {
            complete,
            ..Projection::COMPLETE
        };
        assert_eq!(projection.counter_tail, u32::MAX, "the trusted zone");
        assert_eq!(l.judge_twin_fact(&view, idx, &projection), Err(LOST));
    }
}

/// AC5.3: a search or a look at the named node that could not read is held as
/// scan-pending (DEC-373), wherever it ran.
#[test]
fn a_search_that_could_not_read_stays_pending() {
    let (_, mut l, _) = support_chain_on(2, failing_storage(2), 16, |_| {});
    lose(&mut l, 5);
    let zero = key_of(0);
    for (case, node) in [("the step's", 6), ("after it", 8), ("the named node", 5)] {
        let told = judged(&mut l, registration(0, node, 0x40, zero).as_bytes());
        assert!(matches!(told.0, Outcome::Held(_)), "{case}: {:?}", told.0);
        assert!(told.1, "{case}: pending");
    }
    // By an unknown initializer there is no search: the look alone tells.
    let told = judged(&mut l, registration(9, 5, 0x40, 0x66).as_bytes());
    assert!(told.1, "pending");
}

/// AC3: a twin whose key cannot be read is not told from a forged one.
#[test]
fn a_twin_without_a_key_is_unknown() {
    let (g, _, blocks) = support_chain(2);
    let x = normal_after(&g, &blocks[5], 1, 1);
    let y = normal_after(&g, &blocks[5], 1, 2);
    let mut l = peer_on(2, local_storage(2), &blocks);
    assert_eq!(receive(&mut l, &x), ReceiveBlockOutcome::AcceptedSilently);
    plant(&mut l, &y, false, true);
    let (xi, yi) = (slot(&l, &x), slot(&l, &y));
    assert_eq!(l.twin_of(yi, xi), Twin::Yes { verified_now: true });
    lose(&mut l, 1);
    assert_eq!(l.twin_of(yi, xi), Twin::Unknown);
}

/// AC3: an own deviation's support is not stored, another's is relayed
/// unchecked; neither is refused for its signature.
#[test]
fn a_support_without_a_key_is_no_evidence() {
    let (g, mut l, blocks) = support_chain(2);
    let d = deviation_after(&g, &blocks[5], 2, 1);
    assert_eq!(receive(&mut l, &d), ReceiveBlockOutcome::AcceptedSilently);
    let d_idx = l.active_chain_head_idx;
    assert!(l.open_approval(d_idx).is_ok());
    let member = *l.approval.members().iter().find(|&&m| m != 0).expect("one");
    let hash = d.view().hash();
    lose(&mut l, member);
    for message in [
        support_by(member, 2, 6, hash),
        forged(support_by(member, 2, 6, hash)),
    ] {
        assert_eq!(intake(&mut l, &message), ReceiveSupportOutcome::Accepted);
        assert_eq!(held(&l), 0, "not stored");
    }
    // Off the active chain, at the tail: checked while readable, else relayed.
    let (_, mut r, _) = support_chain(2);
    let tail = r
        .blocks
        .get(r.snake_chain_tail_idx)
        .expect("tail")
        .sequence();
    plant_keys(&mut r, tail, &[(3, key_of(3))], false);
    assert_eq!(
        intake(&mut r, &forged(support_by(3, 4, 6, [7; 32]))),
        ReceiveSupportOutcome::Accepted
    );
}

/// AC3: nothing is created with an own key that cannot be read, and the next
/// call looks again; a balance replay names the read as its cause.
#[test]
fn creation_waits_for_an_unreadable_key() {
    let (_, mut l, _) = support_chain(1);
    assert!(l.creation_gate_open().is_ok(), "precondition: open");
    let source = l.node_info.seed_source_of(1).expect("seeded");
    lose(&mut l, 1);
    assert_eq!(l.creation_gate_open(), Err(GateClosed::KeyNotRegistered));
    l.node_info.move_seed_source(1, source);
    assert!(l.creation_gate_open().is_ok(), "read again");
    // Node #0 has its key without a read, but creates only once it is seeded.
    let (_, mut zero, _) = support_chain(0);
    assert!(zero.signs_with_registered_key());
    zero.node_info.clear_node(0);
    assert!(!zero.signs_with_registered_key());

    let head = l.active_chain_head_idx;
    let mut out = unbuilt_block();
    let header = l.creation_header(head, 6, false).expect("a header");
    assert!(l.build_balance_replay_into(header, &mut out).is_ok());
    lose(&mut l, 3);
    let header = l.creation_header(head, 6, false).expect("a header");
    assert_eq!(
        l.build_balance_replay_into(header, &mut out),
        Err(CreationError::Build(CreationFault::Unreadable))
    );
}

/// AC3: a support for a held sibling, whose supporter's key cannot be read, is
/// relayed unchecked.
#[test]
fn a_sibling_support_without_a_key_is_no_evidence() {
    let (_, mut l, _, d, _, _) = sibling_proposer();
    let forgery = forged(support_by(3, 2, 6, d.view().hash()));
    assert_eq!(intake(&mut l, &forgery), ReceiveSupportOutcome::Rejected);
    lose(&mut l, 3);
    assert_eq!(intake(&mut l, &forgery), ReceiveSupportOutcome::Accepted);
}

/// AC3: an evidence cannot be built without a signer's key; the cause names the
/// read, not the aggregate.
#[test]
fn an_own_evidence_names_the_unreadable_key() {
    let (_, mut l, _, d, d_idx) = proposer_chain(4);
    accumulate(&mut l, &d, d_idx, 2);
    lose(&mut l, 3);
    let mut out = unbuilt_block();
    assert!(matches!(
        l.build_evidence_into(d_idx, &mut out),
        Err(CreationError::Build(CreationFault::Unreadable))
    ));
}

/// AC5.3: a seed source outside the block table is a fault, not a key that
/// nobody holds.
#[test]
fn a_source_outside_the_table_is_no_answer() {
    let (_, mut l, _) = support_chain(2);
    assert_eq!(l.key_is_registered(&key(0x66), None), Ok(false));
    let idx = plant_keys(&mut l, 4, &[(3, key_of(3))], true);
    l.blocks.delete(idx);
    assert_eq!(l.key_is_registered(&key(0x66), None), Err(LOST));
}
