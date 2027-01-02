//! The radio's side of the runtime (Story 12.6): the three mapping tables, the
//! order and the full queues of the loop, the parameters, and two nodes that
//! found and follow a chain over a test radio. The radio is a pair of queues
//! with the sizes of a board (`without_radio`); nothing is sent.

use super::*;
use core::future::Future;
use core::pin::Pin;
use std::sync::{Mutex, MutexGuard};

use moonblokz_blockchain::{
    ReceiveBlockOutcome, ReceiveTransactionOutcome, RejectReason, SupportMessage, SupportView,
    TickOutcome,
};
use moonblokz_chain_types::{BlockView, ComplexTransaction, NodeTransfer, Registration};
use moonblokz_configuration::{ActiveConfig, BuildLimits, ChainConfigTrait};
use moonblokz_crypto::{MULTI_SIGNATURE_SIZE, SIGNATURE_SIZE, SignatureTrait};
use moonblokz_radio_lib::{
    IncomingMessageItem, MessageProcessingResult as Reported, MessageType, QueueEnds,
    RADIO_PACKET_SIZE, RadioMessage, RadioPacket, checksum,
};

const CURRENCY: u64 = 1_000_000_000;
const ADD_BLOCK: u8 = MessageType::AddBlock as u8;

/// The mock clock is one for all tests: those that depend on it take turns.
static CLOCK: Mutex<()> = Mutex::new(());

fn clock() -> MutexGuard<'static, ()> {
    CLOCK.lock().unwrap_or_else(|broken| broken.into_inner())
}

fn pass(seconds: u64) {
    MockDriver::get().advance(Duration::from_secs(seconds));
}

// --- Messages -----------------------------------------------------------------------

/// A neighbour that is no node of the chain.
const NEIGHBOUR: u32 = 77;

fn message(result: core::result::Result<RadioMessage, moonblokz_radio_lib::MessageError>) -> Item {
    Item::NewMessage(result.expect("fits"))
}

type Item = IncomingMessageItem;

fn block_item(bytes: &[u8]) -> Item {
    let sequence = BlockView::from_bytes(bytes)
        .ok()
        .expect("a block")
        .sequence();
    message(RadioMessage::add_block_with(NEIGHBOUR, sequence, bytes))
}

fn transaction_item(anchor: u32, bytes: &[u8]) -> Item {
    message(RadioMessage::add_transaction_with(NEIGHBOUR, anchor, bytes))
}

/// A message of one packet, as it came from the radio.
fn packet_item(bytes: &[u8]) -> Item {
    let mut data = [0; RADIO_PACKET_SIZE];
    data[..bytes.len()].copy_from_slice(bytes);
    let length = bytes.len();
    Item::NewMessage(RadioMessage::from_single_packet(RadioPacket {
        data,
        length,
    }))
}

fn part_request(sequence: u32, crc: u32, packets: &[u8]) -> Item {
    let mut bytes = std::vec![MessageType::RequestBlockPart as u8];
    for word in [NEIGHBOUR, sequence, crc] {
        bytes.extend(word.to_le_bytes());
    }
    bytes.push(packets.len() as u8);
    bytes.extend(packets);
    packet_item(&bytes)
}

fn mempool_request(items: &[u32]) -> Item {
    let mut request = RadioMessage::get_mempool_state_with(NEIGHBOUR);
    for item in items {
        request.add_mempool_item(*item).expect("room");
    }
    Item::NewMessage(request)
}

/// Node #0 registers node #1.
fn registration() -> Registration {
    let new = crypto([2; PRIVATE_KEY_SIZE]);
    let proof = *new.prove_possession().serialize();
    let signed = |signature: &[u8; SIGNATURE_SIZE]| {
        let key = new.public_key().serialize();
        Registration::new(0, 1, 0, 1, 100, 2_000, key, &proof, signature)
    };
    let unsigned = signed(&[0; SIGNATURE_SIZE]);
    let signature = crypto(NODE_ZERO_KEY).sign(unsigned.as_bytes());
    signed(signature.serialize())
}

/// Node #0 pays node #1 and votes for it: a vote for itself does not count.
fn transfer(anchor: u32, comment: u64) -> NodeTransfer {
    let signer = crypto(NODE_ZERO_KEY);
    NodeTransfer::new_signed(1, anchor, 0, 1, 100, 2_000, comment, &signer)
}

// --- One node, called directly ------------------------------------------------------

type TestBridge<'a> = Bridge<
    'a,
    Crypto,
    &'a mut Backend,
    MAX_NODES,
    W,
    MAX_BLOCKS,
    MAX_BRANCH_COUNT,
    AVAILABLE_UTXO_BYTES,
    MEMPOOL_COMPACT_BYTES,
    MEMPOOL_MAX_ENTRIES,
>;

/// The capacities of the test build.
fn limits() -> BuildLimits {
    Blockchain::<
        Crypto,
        &mut Backend,
        ChainConfiguration<RadioParameters>,
        MAX_NODES,
        W,
        MAX_BLOCKS,
        MAX_BRANCH_COUNT,
        AVAILABLE_UTXO_BYTES,
        MEMPOOL_COMPACT_BYTES,
        MEMPOOL_MAX_ENTRIES,
    >::BUILD_LIMITS
}

/// A started node with the radio's ends, for `test`.
fn with_node(node_id: u32, test: impl FnOnce(&mut TestBridge<'_>, &QueueEnds)) {
    let key = if node_id == 0 {
        NODE_ZERO_KEY
    } else {
        [2; PRIVATE_KEY_SIZE]
    };
    let (radio, ends) = RadioCommunicationManager::without_radio();
    let mut slot = Box::new(MaybeUninit::uninit());
    let chain_config = ChainConfiguration::new(RadioParameters::new(parameters()), limits());
    let mut storage = provisioned(node_id, key);
    let bc = Blockchain::init(
        &mut slot,
        crypto(key),
        &mut *storage,
        chain_config,
        node_id,
        anchor(),
        [7; 32],
    );
    let mut node = TestBridge::new(bc, &radio);
    node.restore();
    test(&mut node, &ends);
}

/// Everything the node sent.
fn sent(ends: &QueueEnds) -> Vec<RadioMessage> {
    core::iter::from_fn(|| ends.sent()).collect()
}

/// Everything the node reported.
fn reported(ends: &QueueEnds) -> Vec<Reported> {
    core::iter::from_fn(|| ends.reported()).collect()
}

/// The blocks #0 and #1 of the test chain.
fn genesis() -> [Vec<u8>; 2] {
    let mut blocks = None;
    with_node(0, |node, ends| {
        assert!(node.found_chain(CURRENCY, &CONTENT));
        let bytes =
            |message: &RadioMessage| message.get_add_block_data().expect("a block").to_vec();
        let all: Vec<_> = sent(ends).iter().map(bytes).collect();
        blocks = all.try_into().ok();
    });
    blocks.expect("two blocks")
}

/// Blocks #0 and #1, and a #2 in which node #0 registers node #1.
fn chain() -> [Vec<u8>; 3] {
    let [zero, one] = genesis();
    let mut two = Vec::new();
    with_founder(|node, ends| {
        node.serve(&transaction_item(1, registration().as_bytes()));
        two = created(node, ends);
    });
    [zero, one, two]
}

/// Ticks until the node sends a block, and gives its bytes.
fn created(node: &mut TestBridge<'_>, ends: &QueueEnds) -> Vec<u8> {
    for _ in 0..120 {
        pass(60);
        node.tick();
        let block = |message: &RadioMessage| Some(message.get_add_block_data()?.to_vec());
        if let Some(block) = sent(ends).iter().find_map(block) {
            return block;
        }
    }
    panic!("no block created");
}

fn hash_of(bytes: &[u8]) -> [u8; 32] {
    BlockView::from_bytes(bytes).ok().expect("a block").hash()
}

/// The one report, a new block: its bytes, its sender, `signatures_accepted`
/// and `relay`.
#[track_caller]
fn new_block(ends: &QueueEnds) -> (Vec<u8>, u32, bool, bool) {
    let all = reported(ends);
    let [
        Reported::NewBlockAdded {
            message,
            signatures_accepted,
            relay,
        },
    ] = &all[..]
    else {
        panic!("{all:?}");
    };
    let bytes = message.get_add_block_data().expect("a block").to_vec();
    (
        bytes,
        message.sender_node_id(),
        *signatures_accepted,
        *relay,
    )
}

/// Node #0 with a founded chain, Ready.
fn with_founder(test: impl FnOnce(&mut TestBridge<'_>, &QueueEnds)) {
    with_node(0, |node, ends| {
        assert!(node.found_chain(CURRENCY, &CONTENT));
        let _ = sent(ends);
        test(node, ends);
    });
}

fn silent(ends: &QueueEnds) -> bool {
    sent(ends).is_empty() && reported(ends).is_empty()
}

// --- AC1, AC3: from the radio -------------------------------------------------------

/// The radio is answered for a block whose signatures are accepted, by sequence
/// and checksum, and for nothing else.
#[test]
fn a_check_is_answered_for_an_accepted_block_only() {
    let _clock = clock();
    let [zero, one] = genesis();
    let check = |kind, sequence, crc| Item::CheckIfAlreadyHaveMessage(kind, sequence, crc);
    let crc = checksum(&one);
    with_founder(|node, ends| {
        for (kind, sequence, crc) in [
            (ADD_BLOCK, 1, crc ^ 1),
            (ADD_BLOCK, 0, crc),
            (ADD_BLOCK, 5, crc),
            (MessageType::AddTransaction as u8, 1, crc),
        ] {
            assert!(node.serve(&check(kind, sequence, crc)).is_none());
            assert!(silent(ends));
        }
        assert!(
            node.serve(&check(ADD_BLOCK, 1, crc)).is_none(),
            "no state changed"
        );
        let all = reported(ends);
        assert!(
            matches!(all[..], [Reported::AlreadyHaveMessage(ADD_BLOCK, 1, c)] if c == crc),
            "{all:?}"
        );
    });
    with_node(1, |node, ends| {
        node.serve(&block_item(&zero));
        let _ = reported(ends);
        node.serve(&check(ADD_BLOCK, 0, checksum(&zero)));
        assert!(silent(ends), "held, but not accepted");
    });
}

/// A node that collects its chain stores a block without relaying it; the block
/// that makes it Ready is relayed. A block heard again is answered once its
/// signatures are accepted.
#[test]
fn a_block_is_relayed_once_the_node_is_ready() {
    let _clock = clock();
    let [zero, one] = genesis();
    with_node(1, |node, ends| {
        assert!(node.serve(&block_item(&zero)).is_some());
        assert_eq!(new_block(ends), (zero.clone(), NEIGHBOUR, false, false));
        node.serve(&block_item(&zero));
        assert!(silent(ends), "a duplicate that is not accepted");
        node.serve(&block_item(&one));
        assert_eq!(new_block(ends), (one.clone(), NEIGHBOUR, true, true));
        node.serve(&block_item(&zero));
        let all = reported(ends);
        assert!(
            matches!(all[..], [Reported::AlreadyHaveMessage(ADD_BLOCK, 0, c)] if c == checksum(&zero)),
            "{all:?}"
        );
        assert!(silent(ends));
    });
}

/// Nothing is said about a refused block (DEC-463): the radio would call the
/// same bytes known when they come again.
#[test]
fn a_refused_block_is_reported_to_nobody() {
    let _clock = clock();
    let [zero, one] = genesis();
    with_node(1, |node, ends| {
        for outcome in [
            ReceiveBlockOutcome::Rejected(RejectReason::Unstorable),
            ReceiveBlockOutcome::Rejected(RejectReason::OutOfWindow),
            ReceiveBlockOutcome::Rejected(RejectReason::InvalidEvidence),
            // Stored, then found invalid and deleted in the same call
            ReceiveBlockOutcome::AcceptedSilently,
        ] {
            let Item::NewMessage(message) = block_item(&zero) else {
                unreachable!()
            };
            node.after_block(outcome, &message, 0, &hash_of(&zero));
            assert!(silent(ends));
        }
        node.serve(&block_item(&zero));
        assert_eq!(new_block(ends).0, zero, "stored when it comes again");
        let mut forged = one.clone();
        *forged.last_mut().expect("bytes") ^= 1;
        assert!(node.serve(&block_item(&forged)).is_some());
        assert!(silent(ends));
    });
}

/// A block that came early is held back: it is checked, so the radio collects
/// it no more, and it is relayed when its time has come, as one of the node
/// itself, and not sent.
#[test]
fn a_released_block_is_reported_and_not_sent() {
    let _clock = clock();
    let [_, _, two] = chain();
    with_founder(|node, ends| {
        node.serve(&block_item(&two));
        let all = reported(ends);
        assert!(
            matches!(all[..], [Reported::AlreadyHaveMessage(ADD_BLOCK, 2, c)] if c == checksum(&two)),
            "{all:?}"
        );
        pass(2_000);
        node.tick();
        assert_eq!(new_block(ends), (two.clone(), 0, true, true));
        assert!(sent(ends).is_empty());
    });
}

fn a_support() -> SupportMessage {
    SupportMessage {
        supporter_node_id: 3,
        proposer_node_id: 4,
        deviation_sequence: 5,
        deviation_block_hash: [6; 32],
        support_signature: [7; MULTI_SIGNATURE_SIZE],
    }
}

/// The one message sent: the support of `a_support`, from `sender`.
#[track_caller]
fn is_the_support(ends: &QueueEnds, sender: u32) {
    let all = sent(ends);
    assert_eq!(all.len(), 1);
    assert_eq!(
        (all[0].sender_node_id(), all[0].sequence()),
        (sender, Some(5))
    );
    let body = SupportView::from_bytes(all[0].support_body().expect("a support"));
    let SupportMessage {
        supporter_node_id,
        proposer_node_id,
        deviation_sequence,
        deviation_block_hash,
        support_signature,
    } = a_support();
    let expected = [deviation_sequence, supporter_node_id, proposer_node_id]
        .map(u32::to_le_bytes)
        .concat();
    let expected = [&expected[..], &deviation_block_hash, &support_signature].concat();
    assert!(body.is_some());
    assert_eq!(all[0].support_body(), Some(&expected[..]));
}

/// The two outcomes with a second message: the block is reported, and the
/// support or the transaction sent. A transaction that is gone is left out.
#[test]
fn an_accepted_block_can_bring_a_second_message() {
    let _clock = clock();
    let [_, one] = genesis();
    let hash = hash_of(&one);
    let again = || {
        let Item::NewMessage(message) = block_item(&one) else {
            unreachable!()
        };
        message
    };
    with_founder(|node, ends| {
        let outcome = ReceiveBlockOutcome::AcceptedAndSendSupport(a_support());
        node.after_block(outcome, &again(), 1, &hash);
        assert_eq!(new_block(ends), (one.clone(), NEIGHBOUR, true, true));
        is_the_support(ends, 0);

        let transaction = registration();
        node.serve(&transaction_item(1, transaction.as_bytes()));
        let _ = reported(ends);
        let outcome = ReceiveBlockOutcome::AcceptedAndSendReDisseminatedTx(transaction.hash());
        node.after_block(outcome, &again(), 1, &hash);
        assert_eq!(new_block(ends).0, one);
        let all = sent(ends);
        assert_eq!(all.len(), 1);
        let (anchor, _, bytes) = all[0].get_add_transaction_data().expect("a transaction");
        assert_eq!((anchor, bytes), (1, transaction.as_bytes()));
        assert_eq!(all[0].sender_node_id(), 0);

        let outcome = ReceiveBlockOutcome::AcceptedAndSendReDisseminatedTx([9; 32]);
        node.after_block(outcome, &again(), 1, &hash);
        assert_eq!(new_block(ends).0, one);
        assert!(silent(ends));
    });
}

/// Only an accepted transaction travels on (DEC-725).
#[test]
fn only_an_accepted_transaction_is_relayed() {
    let _clock = clock();
    let transaction = registration();
    let item = || transaction_item(1, transaction.as_bytes());
    with_node(1, |node, ends| {
        assert!(node.serve(&item()).is_some());
        assert!(silent(ends), "not Ready");
    });
    with_founder(|node, ends| {
        node.serve(&item());
        let all = reported(ends);
        let [Reported::NewTransactionAdded(message)] = &all[..] else {
            panic!("{all:?}");
        };
        assert_eq!(message.sender_node_id(), NEIGHBOUR);
        let (_, _, bytes) = message.get_add_transaction_data().expect("a transaction");
        assert_eq!(bytes, transaction.as_bytes());
        node.serve(&item());
        assert!(silent(ends), "a duplicate");
        for outcome in [
            ReceiveTransactionOutcome::NotReady,
            ReceiveTransactionOutcome::AlreadyConfirmed,
            ReceiveTransactionOutcome::DuplicateInMempool,
            ReceiveTransactionOutcome::Deferred,
            ReceiveTransactionOutcome::Rejected,
        ] {
            let Item::NewMessage(message) = item() else {
                unreachable!()
            };
            node.after_transaction(outcome, &message);
            assert!(silent(ends));
        }
    });
}

/// DEC-731, DEC-732: a header that names another sequence or anchor than the
/// content gives is dropped before any call. `serve` gives a deadline only after
/// a call.
#[test]
fn a_header_has_to_match_its_content() {
    let _clock = clock();
    let [zero, one] = genesis();
    with_node(1, |node, ends| {
        for block in [&zero, &one] {
            let header = BlockView::from_bytes(block)
                .ok()
                .expect("a block")
                .sequence()
                ^ 1;
            let item = message(RadioMessage::add_block_with(NEIGHBOUR, header, block));
            assert!(node.serve(&item).is_none());
        }
        assert!(silent(ends));
        assert_eq!(node.bc.has_accepted_signatures(0, &hash_of(&zero)), None);
        assert!(
            node.serve(&message(RadioMessage::add_block_with(
                NEIGHBOUR, 0, &[1; 20]
            )))
            .is_none(),
            "no block"
        );
    });
}

/// The same for each kind of transaction.
#[test]
fn a_transaction_header_names_the_lowest_reference() {
    let _clock = clock();
    let signature = [0; SIGNATURE_SIZE];
    let complex = |utxo: u32, balance: u32| {
        let mut complex = ComplexTransaction::new(0);
        complex
            .add_balance_input(9, 0, 5, 0, &signature)
            .ok()
            .expect("input");
        complex
            .add_utxo_input(utxo, 0, 5, &[0; _])
            .ok()
            .expect("input");
        complex
            .add_balance_input(balance, 0, 5, 0, &signature)
            .ok()
            .expect("input");
        complex.as_bytes().to_vec()
    };
    with_founder(|node, ends| {
        for (anchor, bytes) in [
            (1, registration().as_bytes().to_vec()),
            (1, transfer(1, 0).as_bytes().to_vec()),
            (3, complex(3, 4)),
            (4, complex(7, 4)),
        ] {
            for other in [0, anchor - 1, anchor + 1, 9] {
                assert!(node.serve(&transaction_item(other, &bytes)).is_none());
            }
            assert!(silent(ends));
            assert!(node.serve(&transaction_item(anchor, &bytes)).is_some());
            let _ = reported(ends);
        }
        let mut empty = ComplexTransaction::new(0);
        empty.add_balance_output(1, 1).ok().expect("output");
        for header in [0, 1, 2] {
            assert!(
                node.serve(&transaction_item(header, empty.as_bytes()))
                    .is_none()
            );
        }
        assert!(silent(ends));
    });
}

#[test]
fn a_support_is_relayed_once() {
    let _clock = clock();
    let item = || {
        let support = a_support();
        RadioMessage::support_with(
            NEIGHBOUR,
            support.deviation_sequence,
            support.supporter_node_id,
            support.proposer_node_id,
            &support.deviation_block_hash,
            &support.support_signature,
        )
        .expect("fits")
    };
    with_founder(|node, ends| {
        // It cannot be checked, and is passed on once (FR26).
        assert!(node.serve(&Item::NewMessage(item())).is_some());
        let all = reported(ends);
        let [Reported::NewSupportAdded(message)] = &all[..] else {
            panic!("{all:?}");
        };
        assert_eq!(message.payload(), item().payload());
        assert!(node.serve(&Item::NewMessage(item())).is_some());
        assert!(silent(ends), "refused");
        let short = [MessageType::Support as u8, 0, 0, 0, 0, 1, 2, 3, 4];
        assert!(node.serve(&packet_item(&short)).is_none());
        assert!(silent(ends));
    });
}

/// Found, not found, and no word while the node collects its chain (DEC-726).
#[test]
fn a_block_request_is_answered_or_passed_on() {
    let _clock = clock();
    let [zero, one] = genesis();
    let ask = |sequence, hash: &[u8; 32]| {
        Item::NewMessage(RadioMessage::request_full_block_with(
            NEIGHBOUR, sequence, hash,
        ))
    };
    with_founder(|node, ends| {
        assert!(node.serve(&ask(1, &hash_of(&one))).is_none());
        let all = reported(ends);
        let [Reported::RequestedBlockFound(answer)] = &all[..] else {
            panic!("{all:?}");
        };
        assert_eq!(answer.get_add_block_data(), Some(&one[..]));
        assert_eq!((answer.sender_node_id(), answer.sequence()), (0, Some(1)));
        node.serve(&ask(6, &[5; 32]));
        let all = reported(ends);
        assert!(
            matches!(all[..], [Reported::RequestedBlockNotFound(6, [5, ..])]),
            "{all:?}"
        );
        assert!(silent(ends));
    });
    with_node(1, |node, ends| {
        node.serve(&block_item(&zero));
        let _ = reported(ends);
        for hash in [hash_of(&zero), [5; 32]] {
            node.serve(&ask(0, &hash));
            assert!(silent(ends));
        }
    });
}

/// DEC-723: the parts asked for, of any held block, also while collecting.
#[test]
fn parts_are_given_of_each_held_block() {
    let _clock = clock();
    let [zero, _] = genesis();
    let crc = checksum(&zero);
    with_node(1, |node, ends| {
        node.serve(&part_request(0, crc, &[0]));
        assert!(silent(ends), "not held");
        node.serve(&block_item(&zero));
        let _ = reported(ends);
        for (sequence, crc, packets) in [
            (0, crc ^ 1, &[0][..]),
            (1, crc, &[0]),
            (0, crc, &[]),
            (0, crc, &[200]),
        ] {
            node.serve(&part_request(sequence, crc, packets));
            assert!(silent(ends));
        }
        assert!(node.serve(&part_request(0, crc, &[1, 3, 200])).is_none());
        let all = reported(ends);
        let [Reported::RequestedBlockPartsFound(answer, NEIGHBOUR)] = &all[..] else {
            panic!("{all:?}");
        };
        assert_eq!(answer.get_add_block_data(), Some(&zero[..]));
        assert_eq!(answer.sender_node_id(), 1);
        let text = std::format!("{answer:?}");
        assert!(
            text.contains("packets_to_send: Some([false, true, false, true, false, "),
            "{text}"
        );
    });
}

/// A mempool request gets one transaction the asker does not hold, as an answer.
#[test]
fn a_mempool_request_gets_a_transaction_it_did_not_name() {
    let _clock = clock();
    with_node(1, |node, ends| {
        assert!(node.serve(&mempool_request(&[])).is_some());
        assert!(silent(ends), "not Ready");
    });
    with_founder(|node, ends| {
        node.serve(&mempool_request(&[]));
        assert!(silent(ends), "nothing held");
        let transaction = registration();
        node.serve(&transaction_item(1, transaction.as_bytes()));
        let _ = reported(ends);
        let mut held = [0; 1];
        assert_eq!(node.bc.replenishment_snapshot(&mut held), 1);
        node.serve(&mempool_request(&[5, held[0]]));
        assert!(silent(ends), "the asker holds it");
        node.serve(&mempool_request(&[5, held[0] ^ 1]));
        let all = reported(ends);
        let [Reported::SendReplyTransaction(answer)] = &all[..] else {
            panic!("{all:?}");
        };
        let (anchor, _, bytes) = answer.get_add_transaction_data().expect("a transaction");
        assert_eq!((anchor, bytes), (1, transaction.as_bytes()));
        assert_eq!(answer.sender_node_id(), 0);
        assert!(silent(ends));
    });
}

/// The largest request fits the array of the runtime.
#[test]
fn the_largest_mempool_request_is_read_whole() {
    let mut request = RadioMessage::get_mempool_state_with(NEIGHBOUR);
    while request.add_mempool_item(1).is_ok() {}
    let items = request.mempool_items().expect("a request").count();
    assert!(items <= crate::bridge::REQUEST_ITEMS, "{items}");
}

// --- AC1: on_tick and genesis -------------------------------------------------------

/// Both genesis blocks are sent, #0 first, and none is reported.
#[test]
fn the_founder_sends_its_two_blocks() {
    let _clock = clock();
    with_node(0, |node, ends| {
        assert!(node.found_chain(CURRENCY, &CONTENT));
        let all = sent(ends);
        let of = |message: &RadioMessage| (message.sender_node_id(), message.sequence());
        assert_eq!(
            all.iter().map(of).collect::<Vec<_>>(),
            [(0, Some(0)), (0, Some(1))]
        );
        assert!(silent(ends));
    });
}

#[test]
fn a_created_block_is_sent_and_not_reported() {
    let _clock = clock();
    let [_, one, two] = chain();
    let view = BlockView::from_bytes(&two).ok().expect("a block");
    assert_eq!((view.sequence(), view.creator()), (2, 0));
    assert_eq!(view.previous_hash(), hash_of(&one));
    with_founder(|node, ends| {
        node.serve(&transaction_item(1, registration().as_bytes()));
        let _ = reported(ends);
        assert_eq!(created(node, ends), two);
        assert!(silent(ends));
    });
}

/// The requests of `on_tick`, and its support.
#[test]
fn what_on_tick_asks_for_is_sent() {
    let _clock = clock();
    let [zero, one] = genesis();
    with_node(1, |node, ends| {
        node.serve(&block_item(&one));
        let _ = reported(ends);
        pass(3_600);
        node.tick();
        let all = sent(ends);
        assert_eq!(all.len(), 1, "{all:?}");
        assert_eq!((all[0].sender_node_id(), all[0].sequence()), (1, Some(0)));
        assert_eq!(all[0].requested_block_hash(), Some(&hash_of(&zero)));

        node.after_tick(TickOutcome::SendSupport(a_support()));
        is_the_support(ends, 1);
        node.after_tick(TickOutcome::Idle);
        assert!(silent(ends));
    });
    with_founder(|node, ends| {
        node.serve(&transaction_item(1, registration().as_bytes()));
        let _ = reported(ends);
        let mut held = [0; 1];
        node.bc.replenishment_snapshot(&mut held);
        node.after_tick(TickOutcome::SendMempoolReplenishmentRequest);
        let all = sent(ends);
        assert_eq!(all.len(), 1);
        let items: Vec<u32> = all[0].mempool_items().expect("a request").collect();
        assert_eq!((all[0].sender_node_id(), items), (0, held.to_vec()));
        assert!(silent(ends));
    });
}

// --- AC2: the loop ------------------------------------------------------------------

/// A node that runs, polled by the test.
struct Station<'a> {
    run: Pin<Box<dyn Future<Output = ()> + 'a>>,
    ends: QueueEnds,
    commands: &'static Channel<NoopRawMutex, LocalCommand, 4>,
    parameters: &'static RadioConfigurationWatch,
}

fn station(storage: &mut Backend, node_id: u32) -> Station<'_> {
    let (radio, ends) = RadioCommunicationManager::without_radio();
    station_with(storage, node_id, radio, ends, &CONTENT)
}

fn station_with<'a>(
    storage: &'a mut Backend,
    node_id: u32,
    radio: RadioCommunicationManager,
    ends: QueueEnds,
    content: &'static [u8],
) -> Station<'a> {
    let key = if node_id == 0 {
        NODE_ZERO_KEY
    } else {
        [2; PRIVATE_KEY_SIZE]
    };
    let commands = &*Box::leak(Box::new(Channel::new()));
    let parameters = parameters();
    let sink = RadioParameters::new(parameters);
    let run = Box::pin(async move {
        run::<
            Crypto,
            &mut Backend,
            NoopRawMutex,
            4,
            MAX_NODES,
            W,
            MAX_BLOCKS,
            MAX_BRANCH_COUNT,
            AVAILABLE_UTXO_BYTES,
            MEMPOOL_COMPACT_BYTES,
            MEMPOOL_MAX_ENTRIES,
        >(
            crypto(key),
            storage,
            node_id,
            anchor(),
            [7; 32],
            content,
            commands.receiver(),
            &radio,
            sink,
            after_call,
        )
        .await;
    });
    Station {
        run,
        ends,
        commands,
        parameters,
    }
}

impl Station<'_> {
    /// One round of the loop for each poll.
    fn poll(&mut self, rounds: usize) {
        for _ in 0..rounds {
            assert!(poll_once(self.run.as_mut()).is_pending());
        }
    }

    fn found(&mut self) {
        let command = LocalCommand::Genesis { currency: CURRENCY };
        assert!(self.commands.try_send(command).is_ok());
    }
}

/// DEC-721: of three that are ready the deadline comes first, then the command,
/// then the radio. `after_call` follows the two that are state-changing calls.
#[test]
fn the_deadline_comes_first_and_the_radio_last() {
    let _clock = clock();
    let [zero, one] = genesis();
    let mut storage = provisioned(1, [2; PRIVATE_KEY_SIZE]);
    let mut node = station(&mut storage, 1);
    node.poll(4);
    assert!(node.ends.deliver(block_item(&one)));
    node.poll(4);
    let _ = sent(&node.ends);
    // Node #1 asks for block #0 again when this has passed.
    pass(3_600);
    node.found();
    assert!(node.ends.deliver(block_item(&zero)));
    let _ = take_lines();
    node.poll(1);
    assert_eq!(sent(&node.ends).len(), 1, "the request");
    node.poll(5);
    let lines = take_lines();
    let lines: Vec<_> = lines
        .iter()
        .filter(|line| line.contains("after_call") || line.contains("genesis"))
        .collect();
    assert_eq!(
        lines,
        [
            "after_call ready=false",
            "genesis refused: not node #0 booted on empty storage",
            "after_call ready=true"
        ]
    );
}

/// A radio that always has a message does not keep a deadline waiting, and the
/// selection loses no message.
#[test]
fn constant_traffic_delays_no_deadline() {
    let _clock = clock();
    let [_, one] = genesis();
    let mut storage = provisioned(1, [2; PRIVATE_KEY_SIZE]);
    let mut node = station(&mut storage, 1);
    node.poll(4);
    assert!(node.ends.deliver(block_item(&one)));
    node.poll(4);
    let _ = (reported(&node.ends), sent(&node.ends));
    let (mut asked, mut answered) = (0, 0);
    for round in 0..20 {
        while node.ends.deliver(part_request(1, checksum(&one), &[0])) {
            asked += 1;
        }
        node.poll(1);
        answered += reported(&node.ends).len();
        match round {
            // The deadline passes while a message is served, not during a wait.
            5 => pass(3_600),
            6..=8 => {}
            9 => assert_eq!(sent(&node.ends).len(), 1, "the request for block #0"),
            _ => assert!(sent(&node.ends).is_empty()),
        }
    }
    node.poll(4);
    answered += reported(&node.ends).len();
    assert_eq!(asked, answered);
    assert!(asked > 15, "{asked}");
}

/// DEC-720: what finds a full queue is dropped and counted by kind; deadlines,
/// commands and messages are served as before.
#[test]
fn a_full_queue_holds_nothing_up() {
    let _clock = clock();
    let [_, one] = genesis();
    let mut storage = provisioned(0, NODE_ZERO_KEY);
    let mut node = station(&mut storage, 0);
    node.found();
    node.poll(6);
    let _ = take_lines();
    // The two genesis blocks fill the outgoing queue; nobody takes them.
    for _ in 0..4 {
        assert!(node.ends.deliver(part_request(1, checksum(&one), &[0])));
        node.poll(2);
    }
    let dropped = |lines: &[String]| -> Vec<String> {
        let all = lines.iter().filter(|line| line.contains("queue full"));
        all.cloned().collect()
    };
    let lines = take_lines();
    assert_eq!(
        dropped(&lines),
        [
            "radio: queue full, BlockParts dropped, 1 so far",
            "radio: queue full, BlockParts dropped, 2 so far"
        ]
    );
    // The mempool request of the first deadline is dropped too, and the command
    // after it is still taken.
    pass(3_600);
    node.found();
    node.poll(6);
    let lines = take_lines();
    assert_eq!(
        dropped(&lines)[0],
        "radio: queue full, MempoolRequest dropped, 1 so far"
    );
    assert!(has(&lines, "genesis refused"), "{lines:?}");
    // With room again the same message goes through.
    assert_eq!(reported(&node.ends).len(), 2);
    assert!(node.ends.deliver(part_request(1, checksum(&one), &[0])));
    node.poll(2);
    assert_eq!(reported(&node.ends).len(), 1);
}

/// AC2.4: one error, and the node founds its chain without a radio.
#[test]
fn a_node_without_a_radio_goes_on() {
    let _clock = clock();
    let _ = take_lines();
    let (_, ends) = RadioCommunicationManager::without_radio();
    let mut storage = provisioned(0, NODE_ZERO_KEY);
    let mut node = station_with(
        &mut storage,
        0,
        RadioCommunicationManager::new(),
        ends,
        &CONTENT,
    );
    node.poll(6);
    node.found();
    node.poll(6);
    pass(3_600);
    node.poll(6);
    let lines = take_lines();
    let errors = lines
        .iter()
        .filter(|line| line.contains("radio: not started"));
    assert_eq!(errors.count(), 1, "{lines:?}");
    assert!(has(&lines, "after_call ready=true"), "{lines:?}");
    assert!(!has(&lines, "dropped"), "{lines:?}");
}

// --- AC5: the parameters ------------------------------------------------------------

/// `CONTENT` with other values for the last delays of the radio.
fn content(relay_position_delay: u8) -> Vec<u8> {
    let mut content = CONTENT.to_vec();
    content[0] += 1;
    content.extend([parameter::RELAY_POSITION_DELAY, 1, relay_position_delay]);
    content
}

/// The defaults of the registry are there before the radio starts. Only a set
/// that differs is published, and a discarded configuration leaves the defaults.
#[test]
fn only_a_new_set_of_parameters_is_published() {
    let _ = take_lines();
    let watch = parameters();
    let published = || {
        let lines = take_lines();
        lines
            .iter()
            .filter(|line| line.contains("new parameters"))
            .count()
    };
    let mut config = ChainConfiguration::new(RadioParameters::new(watch), limits());
    let defaults = watch.try_get().expect("a set from the start");
    assert_eq!(published(), 1);
    let registry = ActiveConfig::defaults();
    assert_eq!(
        defaults.relay_position_delay,
        registry.relay_position_delay()
    );
    assert_eq!(
        defaults.delay_between_tx_packets,
        registry.delay_between_tx_packets()
    );

    let payload = |delay| [content(delay), [0; SIGNATURE_SIZE].to_vec()].concat();
    let (other, third) = (
        registry.relay_position_delay() + 1,
        registry.relay_position_delay() + 2,
    );
    config
        .load_tentative(&payload(other))
        .ok()
        .expect("accepted");
    assert_eq!(published(), 1);
    let new = watch.try_get().expect("a set");
    assert_eq!(new.relay_position_delay, other);
    config
        .load_tentative(&payload(other))
        .ok()
        .expect("accepted");
    assert_eq!(published(), 0, "the same values");
    config.discard_tentative();
    assert_eq!(published(), 1);
    assert!(watch.try_get() == Some(defaults));
    config
        .load_tentative(&payload(third))
        .ok()
        .expect("accepted");
    config.promote_durable().ok().expect("promoted");
    assert_eq!(published(), 1, "a promotion changes no value");
}

/// Each of the nine values reaches its own field.
#[test]
fn each_parameter_reaches_its_field() {
    let mut content = CONTENT.to_vec();
    content[0] += 9;
    for (id, value) in [
        (parameter::ECHO_REQUEST_MINIMAL_INTERVAL, &[11, 1][..]),
        (parameter::ECHO_MESSAGES_TARGET_INTERVAL, &[12]),
        (parameter::ECHO_GATHERING_TIMEOUT, &[13]),
        (parameter::DELAY_BETWEEN_TX_PACKETS, &[14, 1]),
        (parameter::DELAY_BETWEEN_TX_MESSAGES, &[15]),
        (parameter::RELAY_POSITION_DELAY, &[16]),
        (parameter::SCORING_MATRIX, &[255, 243, 65, 82, 142]),
        (parameter::RETRY_INTERVAL_FOR_MISSING_PACKETS, &[18]),
        (parameter::TX_MAXIMUM_RANDOM_DELAY, &[19, 1]),
    ] {
        content.extend([id, value.len() as u8]);
        content.extend(value);
    }
    content.extend([0; SIGNATURE_SIZE]);
    let watch = parameters();
    let mut config = ChainConfiguration::new(RadioParameters::new(watch), limits());
    config.load_tentative(&content).ok().expect("accepted");
    let set = watch.try_get().expect("a set");
    assert_eq!(set.echo_request_minimal_interval, 256 + 11);
    assert_eq!(set.echo_messages_target_interval, 12);
    assert_eq!(set.echo_gathering_timeout, 13);
    assert_eq!(set.delay_between_tx_packets, 256 + 14);
    assert_eq!(set.delay_between_tx_messages, 15);
    assert_eq!(set.relay_position_delay, 16);
    let matrix = moonblokz_radio_lib::ScoringMatrix::new_from_encoded(&[255, 243, 65, 82, 142]);
    assert!(set.scoring_matrix == matrix);
    assert_eq!(set.retry_interval_for_missing_packets, 18);
    assert_eq!(set.tx_maximum_random_delay, 256 + 19);
}

/// After a restart the radio has the values of the stored chain.
#[test]
fn a_restart_publishes_the_stored_parameters() {
    let _clock = clock();
    let mut storage = provisioned(0, NODE_ZERO_KEY);
    let delay = ActiveConfig::defaults().relay_position_delay() + 3;
    {
        let (radio, ends) = RadioCommunicationManager::without_radio();
        let mut node = station_with(&mut storage, 0, radio, ends, content(delay).leak());
        node.found();
        node.poll(6);
        let set = node.parameters.try_get().expect("a set");
        assert_eq!(set.relay_position_delay, delay);
    }
    let mut node = station(&mut storage, 0);
    let set = node.parameters.try_get().expect("a set");
    assert_ne!(
        set.relay_position_delay, delay,
        "the defaults before the start"
    );
    node.poll(4);
    let set = node.parameters.try_get().expect("a set");
    assert_eq!(set.relay_position_delay, delay);
}

/// DEC-732: the radio's seed is pinned, and follows the node seed.
#[test]
fn the_radio_seed_is_pinned() {
    assert_eq!(radio_seed(&[7; 32]), 13_673_109_868_112_697_890);
    assert_ne!(radio_seed(&[7; 32]), radio_seed(&[8; 32]));
}

// --- AC8: two nodes -----------------------------------------------------------------

/// Carries what each of the two nodes sends and reports to the other one, until
/// both are quiet. `lost` names the messages that do not arrive.
fn exchange(nodes: &mut [Station<'_>; 2], lost: &mut dyn FnMut(&RadioMessage) -> bool) {
    loop {
        let mut quiet = true;
        for from in 0..2 {
            nodes[from].poll(6);
            let mut air = sent(&nodes[from].ends);
            for result in reported(&nodes[from].ends) {
                air.extend(match result {
                    Reported::NewBlockAdded {
                        message,
                        relay: true,
                        ..
                    }
                    | Reported::NewTransactionAdded(message)
                    | Reported::NewSupportAdded(message)
                    | Reported::SendReplyTransaction(message)
                    | Reported::RequestedBlockFound(message) => Some(message),
                    _ => None,
                });
            }
            for message in air {
                if lost(&message) {
                    continue;
                }
                quiet = false;
                while !nodes[1 - from]
                    .ends
                    .deliver(Item::NewMessage(message.clone()))
                {
                    nodes[1 - from].poll(6);
                }
            }
        }
        if quiet {
            return;
        }
    }
}

/// Node #0 founds the chain and node #1 follows it: both blocks arrive, a
/// transaction reaches the other node and then a block, and a lost block is
/// fetched by request.
#[test]
fn two_nodes_found_and_follow_a_chain() {
    let _clock = clock();
    let mut storages = [
        provisioned(0, NODE_ZERO_KEY),
        provisioned(1, [2; PRIVATE_KEY_SIZE]),
    ];
    let (mut lost, mut asked) = (0, false);
    {
        let [zero, one] = &mut storages;
        let mut nodes = [station(zero, 0), station(one, 1)];
        nodes[0].found();
        let _ = take_lines();
        exchange(&mut nodes, &mut |_| false);
        let ready = take_lines();
        assert!(has(&ready, "after_call ready=true"));
        // The registration is heard by node #1 alone.
        let item = transaction_item(1, registration().as_bytes());
        assert!(nodes[1].ends.deliver(item));
        for round in 0..400 {
            // A transfer for each block after the registration is confirmed.
            if round % 60 == 59 {
                let sequence = round / 60 + 1;
                let transfer = transfer(sequence, u64::from(round));
                let item = transaction_item(sequence, transfer.as_bytes());
                assert!(nodes[1].ends.deliver(item));
            }
            pass(20);
            exchange(&mut nodes, &mut |message| {
                asked |= message.requested_block_hash().is_some() && message.sequence() == Some(3);
                let drop =
                    message.message_type() == ADD_BLOCK && message.sequence() == Some(3) && !asked;
                lost += u32::from(drop);
                drop
            });
        }
    }
    assert!(lost > 0 && asked, "{lost} {asked}");
    // Node #1 also holds the lost block, beside the one that took its place.
    let held = |storage: &Backend| -> Vec<(u32, [u8; 32])> {
        let blocks = (0..8).filter_map(|idx| storage.read_block(idx).ok());
        blocks
            .map(|block| (block.sequence(), block.hash()))
            .collect()
    };
    let [zero, one] = storages.each_ref().map(|storage| held(storage));
    assert!(zero.iter().any(|(sequence, _)| *sequence == 4), "{zero:?}");
    assert!(
        zero.iter().all(|block| one.contains(block)),
        "{zero:?} {one:?}"
    );
}
