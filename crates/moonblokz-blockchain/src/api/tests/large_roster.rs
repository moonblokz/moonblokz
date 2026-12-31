//! DEC-528 — approval evidence on a chain with many creators and a tight
//! `block_size_limit`: subgroup ranks 8 and above (a second bitmap byte) and a
//! late list cut by the room the configured limit leaves (DEC-195). The
//! 16-node worlds reach neither.

use super::evidence::{evidence_with, judge_on, ready_projection, window_anchored};
use super::proposer::expected_members_at;
use super::*;
use crate::api::evidence::{is_clean_slot, late_room};

/// The node cap: more nodes than the late list has room for on every scheme.
const NODES: usize = 48;
/// The window: longer than the chain, so no block drops and nothing is owed.
const W: u32 = 64;
/// The block table: `W + 2H` (configuration §6 check 16).
const BLOCKS: usize = (W + 2 * TEST_H) as usize;
/// The storage: the chain, the deviation and its evidence.
type Storage = MemoryBackend<{ W as usize * MAX_BLOCK_SIZE + 8000 }>;
type Chain48 = ChainCap<Storage, W, BLOCKS, NODES>;

/// The chain registers nodes #1..=#43, one in each block from #2 up that is
/// not a clean slot; the last one is in the head.
const LAST_NODE: u32 = 43;
const HEAD: u32 = 58;
/// The deviation's position and its creator, the node registered last: it
/// holds no vote and has the highest id, so every other node ranks above it.
const P: u32 = HEAD + 1;
const PROPOSER: u32 = LAST_NODE;

/// `required_support`: the subgroup has `m = 2·6 − 1 = 11` members, ranks 0
/// to 10, and the evidence 6 signers.
const SUPPORT: u8 = 6;
const M: usize = 2 * SUPPORT as usize - 1;
/// The ranks that sign: on both sides of the byte boundary.
const SIGNERS: [usize; SUPPORT as usize] = [0, 3, 7, 8, 9, 10];

/// The configured `block_size_limit`: room for genesis block #0 (a
/// registration and a transfer) and for an evidence with at least five late
/// nodes, far below the build's `MAX_BLOCK_SIZE`.
const LIMIT: usize = {
    let genesis = HEADER_SIZE + 2 + REGISTRATION_SIZE + NODE_TRANSFER_SIZE;
    let evidence = HEADER_SIZE
        + moonblokz_chain_types::approval_fixed_size(M, SUPPORT as usize)
        + 5 * APPROVAL_LATE_ENTRY_SIZE;
    if genesis > evidence {
        genesis
    } else {
        evidence
    }
};

/// The late entries that fit under [`LIMIT`].
fn room() -> usize {
    late_room(LIMIT - HEADER_SIZE, M, SIGNERS.len()).expect("the fixed part fits")
}

fn node(local: u32) -> Chain48 {
    let mut storage = Storage::new();
    storage
        .init(
            [key_of(local); PRIVATE_KEY_SIZE],
            0,
            [0u8; INIT_PARAMS_SIZE],
        )
        .ok()
        .expect("the test backend initializes");
    local_node_cap(local, storage)
}

fn config() -> ChainConfigPayloadBuilder {
    let mut builder = ChainConfigPayloadBuilder::new();
    for (id, value) in [
        (parameter::ACTIVE_CHAIN_LENGTH, W),
        (parameter::VERIFICATION_HORIZON, TEST_H),
        (parameter::MAX_NODE_COUNT, NODES as u32),
        (parameter::BLOCK_SIZE_LIMIT, LIMIT as u32),
    ] {
        builder
            .add_literal(id, &value.to_le_bytes())
            .ok()
            .expect("a four-byte literal is well-formed");
    }
    builder
        .add_literal(parameter::REQUIRED_SUPPORT, &[SUPPORT])
        .ok()
        .expect("a one-byte literal is well-formed");
    declare_build_scheme(&mut builder);
    builder
}

/// The chain #0..=[`HEAD`] on two nodes: `g` (node #0) and the proposer `l`.
/// Each block is by its parent's top and votes for the lowest registered node
/// that has created none, up to #35, which makes it the next creator; with
/// none left, for node #1. The last four blocks vote for nodes #36 to #40, two
/// of them in the slot, so at the head #39 leads #40, and all others hold 0.
fn chain() -> (Chain48, Chain48) {
    let mut g = node(0);
    let genesis = g
        .process_genesis(CURRENCY, config().content())
        .ok()
        .expect("genesis");
    let mut l = node(PROPOSER);
    for block in [&genesis.block_one, &genesis.block_zero] {
        assert_eq!(
            receive(&mut l, block),
            ReceiveBlockOutcome::AcceptedSilently
        );
    }
    let mut prev = genesis.block_one.view().hash();
    let mut registered = 0;
    let mut next_creator = 1;
    for seq in 2..=HEAD {
        let slot = is_clean_slot(seq, Some(TEST_H));
        let targets = match HEAD - seq {
            3 => std::vec![36, 37],
            left @ 0..3 => std::vec![40 - left],
            _ if next_creator <= registered.min(35) => {
                next_creator += 1;
                std::vec![next_creator - 1]
            }
            _ => std::vec![registered.min(1)],
        };
        let template = tx_block(seq, prev, 0, |b| {
            if slot {
                for (salt, &target) in (0u64..).zip(&targets) {
                    votes_by(seq, 0, target, 1, 100 * u64::from(seq) + salt)(b);
                }
            } else {
                registered += 1;
                b.add_registration(&registration_tx_priced(
                    seq - 1,
                    0,
                    registered,
                    key_of(registered),
                    TEST_REGISTRATION_PRICE,
                    targets[0],
                ))
                .ok()
                .expect("add registration");
            }
        });
        let block = by_top(&g, &template);
        for bc in [&mut g, &mut l] {
            assert_eq!(
                receive(bc, &block),
                ReceiveBlockOutcome::AcceptedSilently,
                "#{seq}"
            );
        }
        prev = block.view().hash();
    }
    assert_eq!(registered, LAST_NODE);
    assert_eq!(head_of(&g), (HEAD, prev));
    (g, l)
}

/// What the tests judge.
struct World {
    /// Node #0 with the deviation as its head.
    g: Chain48,
    /// The evidence the proposer built.
    e: Block,
    /// Every node above the proposer in creator order at `p − 1`, with its
    /// vote after the evidence's interest step: the whole late list.
    above: std::vec::Vec<(u32, u32)>,
}

fn world() -> World {
    let (mut g, mut l) = chain();
    let mut above: std::vec::Vec<u32> = (0..PROPOSER).collect();
    // The creator order: the higher vote, then the lower id.
    above.sort_by_key(|&n| (core::cmp::Reverse(g.vote_engine.accumulated_vote_of(n)), n));
    let creators: std::vec::Vec<u32> = {
        let mut buf = [0u8; MAX_BLOCK_SIZE];
        let mut seen: std::vec::Vec<u32> = (0..BLOCKS as u32)
            .filter(|&idx| g.blocks.get(idx).is_some())
            .map(|idx| {
                assert!(g.storage.read_block_into(idx, &mut buf).is_ok());
                BlockView::from_bytes(&buf).ok().expect("a block").creator()
            })
            .collect();
        seen.sort_unstable();
        seen.dedup();
        seen
    };
    assert!(creators.len() >= 11, "DEC-528: {} creators", creators.len());

    let template = tx_block(P, head_of(&g).1, 0, votes_by(P, 0, PROPOSER, 1, 1));
    let d = deviation_on(&g, &template, PROPOSER);
    for bc in [&mut g, &mut l] {
        assert_eq!(receive(bc, &d), ReceiveBlockOutcome::AcceptedSilently);
    }
    let h = d.view().hash();
    let d_idx = l.active_chain_head_idx;
    assert_eq!(head_of(&l), (P, h));
    assert!(l.open_approval(d_idx).is_ok(), "open");
    l.record_run_obligation(d_idx);
    let members = l.approval.members().to_vec();
    let u = d.view().first_voted_node();
    assert_eq!(u, above[0]);
    let a_prime: std::vec::Vec<u32> = creators
        .into_iter()
        .filter(|&n| n != u && n != PROPOSER)
        .collect();
    assert_eq!(members.len(), M);
    assert_eq!(
        members,
        expected_members_at(P, PROPOSER, &a_prime, seed_currency(&l, d_idx))[..M]
    );
    // The supports arrive from the highest rank down.
    for &rank in SIGNERS.iter().rev() {
        assert_eq!(
            intake(&mut l, &support_by(members[rank], PROPOSER, P, h)),
            ReceiveSupportOutcome::Accepted
        );
    }
    let e = l.build_evidence_block(d_idx).expect("evidence");
    let above = above
        .into_iter()
        .map(|n| {
            let engine = &g.vote_engine;
            let vote = engine.grown(engine.accumulated_vote_of(n)).expect("grows");
            (n, vote)
        })
        .collect();
    World { g, e, above }
}

/// The proposer writes rank `j` as bit `j % 8` of byte `j / 8` (DEC-241) and
/// lists the first late nodes in creator order that the configured limit has
/// room for; another node accepts the block.
#[test]
fn an_evidence_with_high_ranks_and_a_cut_late_list_is_built_and_accepted() {
    roomy(|| {
        let World {
            mut g, e, above, ..
        } = world();
        let ev = evidence_of(&e, SIGNERS.len());
        assert_eq!(ev.m, M);
        assert_eq!(ev.bitmap, [0b1000_1001, 0b0000_0111]);

        assert!(room() >= 5 && room() < above.len(), "the limit cuts");
        assert_eq!(ev.late, above[..room()]);
        let ids: std::vec::Vec<u32> = ev.late.iter().map(|&(id, _)| id).collect();
        assert_eq!(ids[..2], [39, 40], "the votes decide, not the ids");
        assert!(e.len() <= LIMIT && LIMIT < e.len() + APPROVAL_LATE_ENTRY_SIZE);

        assert_eq!(receive(&mut g, &e), ReceiveBlockOutcome::AcceptedSilently);
        assert_eq!(head_of(&g), (P + 1, e.view().hash()));
    });
}

/// A bit moved to another rank names another signer, whichever bitmap byte
/// it leaves or enters: the aggregate no longer verifies. So the validator
/// reads both bytes at their own ranks.
#[test]
fn a_high_rank_named_wrongly_is_refused() {
    roomy(|| {
        let World { mut g, e, .. } = world();
        let ready = ready_projection(&g);
        for bitmap in [
            [0b1000_1011u8, 0b0000_0011], // rank 10 → 1
            [0b1100_1001, 0b0000_0110],   // rank 8 → 6
            [0b0000_1011, 0b0000_0111],   // rank 7 → 1
        ] {
            let wrong = evidence_with(&e, SIGNERS.len(), |ev| ev.bitmap = bitmap.to_vec());
            assert_eq!(
                judge_on(&mut g, &wrong, &ready),
                Err(Some(ValidationReason::EvidenceAggregate))
            );
        }
        assert_eq!(judge_on(&mut g, &e, &ready), Ok(()), "the control");
    });
}

/// DEC-195: the validator asks for exactly the entries the configured limit
/// has room for. One fewer or one more — a block below the build's
/// `MAX_BLOCK_SIZE` — is refused, with the votes known and without them
/// (DEC-398). So is a list of the right length that leaves a node out: its
/// last entry is the first one there was no room for.
#[test]
fn a_late_list_other_than_the_prefix_that_fits_is_refused() {
    roomy(|| {
        let World {
            mut g, e, above, ..
        } = world();
        let late = Err(Some(ValidationReason::EvidenceLateList));
        let short = evidence_with(&e, SIGNERS.len(), |ev| ev.late.truncate(room() - 1));
        let long = evidence_with(&e, SIGNERS.len(), |ev| ev.late.push(above[room()]));
        let gap = evidence_with(&e, SIGNERS.len(), |ev| ev.late[room() - 1] = above[room()]);
        assert!(long.len() > LIMIT && long.len() < MAX_BLOCK_SIZE);

        let ready = ready_projection(&g);
        assert_eq!(judge_on(&mut g, &short, &ready), late);
        assert_eq!(judge_on(&mut g, &long, &ready), late);
        assert_eq!(judge_on(&mut g, &gap, &ready), late);
        assert_eq!(judge_on(&mut g, &e, &ready), Ok(()), "the control");

        // No vote known: the shape alone, so a shorter list passes. A synthetic
        // projection with the live counter tail: a pass judges only above its
        // anchor's window, which this chain does not reach.
        let blind = Projection {
            first_segment_registration: u32::MAX,
            vote_seed_from: 100,
            counter_tail: g.physical_counter_tail(),
            ..window_anchored(0)
        };
        assert_eq!(judge_on(&mut g, &long, &blind), late);
        assert_eq!(judge_on(&mut g, &short, &blind), Ok(()));
        assert_eq!(judge_on(&mut g, &e, &blind), Ok(()), "the control");
    });
}
