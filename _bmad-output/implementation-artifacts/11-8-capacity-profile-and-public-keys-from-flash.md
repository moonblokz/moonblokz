# Story 11.8: Capacity Profile, and Public Keys Read from Flash Instead of a RAM Array

Status: done

> **Gate:** D1 is taken inside the story (DEC-676): the key array goes first, then the dev agent measures, writes a proposal and **stops**. The profile changes only after the discussion with the Project Lead. Done: DEC-678. The next free number is DEC-679.

## Story

As a node operator on a small device,
I want the node to read a public key from the stored block that holds it, when it needs the key,
so that the RAM of the key array is free, a build with either BLS scheme has room for the default 1 000 nodes, and the numbers of supported nodes and stored blocks are chosen on purpose.

Baseline: `main` a91993f. The findings below come from reading the code and from calculation on Story 11.7's measured footprint. No trial build was made; Part 2 measures.

## Part 1: Which capacities make sense

This part is the starting point of the analysis that follows the removal of the key array (DEC-676). Its figures without the array are calculated; T7 replaces them by measurements.

### What is known

Measured with `logging`, Story 11.7 (`_bmad-output/reviews/story-11-7-after/review/footprint-*.json`). The three estimated rows (radio 61 440 B, crypto scratch 4 096 B, Core 1 radio tasks 10 240 B) are already inside the total, and so is the 25 % on top of the stack peak.

| | `schnorr` | `bls-min-sig` | `bls-min-pk` |
|---|---:|---:|---:|
| `MAX_NODES` today | 1 000 | 258 | 211 |
| Margin of 270 336 B today | 15 557 | 14 028 | 16 154 |
| RAM of the key array today | 32 000 | 24 768 | 10 128 |
| Margin at the same `MAX_NODES` without the array (calculated) | 47 557 | 38 796 | 26 282 |
| Image in flash | 231 392 | 294 592 | 290 720 |
| Largest `MAX_NODES` without the array, margin 0 (calculated) | ~3 500 | ~2 300 | ~1 590 |

Without its key a node costs about 19 B, a block slot 52 B of RAM and 2 048 B of flash. `epics.md` names ~2 400 and ~1 650 for the BLS schemes; these are the values with Rust 1.101 and the present margins.

### Measured after the change (2026-12-30, T7)

Unchanged capacities, with `logging` (`_bmad-output/reviews/story-11-8-{before,after}/`), before → after:

| | `schnorr` | `bls-min-sig` | `bls-min-pk` |
|---|---:|---:|---:|
| Image in flash | 231 392 → 233 856 | 294 592 → 296 624 | 290 720 → 292 952 |
| Static RAM | 141 288 → 109 288 | 119 272 → 94 504 | 105 896 → 95 768 |
| Stack peak | 30 172 → 30 212 | 49 008 → 49 104 | 58 008 → 58 008 |
| Margin | 15 557 → 47 507 | 14 028 → 38 676 | 16 154 → 26 282 |
| Largest `MAX_NODES` (`schnorr` too high, review P4) | 1 327 → 3 683 | 380 → 2 293 | 452 → 1 594 |

These margins still rest on the three estimated radio rows. With the radio linked they are smaller: see [proposal-capacity-profile.md](./proposal-capacity-profile.md), which replaces the calculated tables below.

### Board times (2026-12-30, AC7.2, `schnorr`)

Before: Story 11.7's runs (`tools/bench/results/schnorr*-s117`, the same product code as `main`). After: `schnorr*-s118`. All four variants: 1 960 answers on the board, 0 differ from the computer's.

| | Before | After |
|---|---:|---:|
| Full transaction block, 18 transfers (4 measurements) | 4.335–4.366 s | 4.339–4.365 s |
| Small balance block, fully checked (6) | 296–305 ms | 311–319 ms |
| Restart, the longest | 8.98 s | 9.03 s |
| Block creation, 18 transactions | 523 ms | 533 ms |
| Approval evidence, 3 signers | 1.544 s | 1.552 s |
| Painted stack, the largest rise (creation variant) | 22 988 B | 24 900 B |

Full blocks (2026-12-30, code review RD3; the old and the new code on the same input, 39 nodes; medians, 50 answers each, 0 differ; `story-11-8-after/board/schnorr-full-*`):

| `schnorr` | Before | After | Difference |
|---|---:|---:|---:|
| Full balance block, 39 entries (3) | 304 ms | 400 ms | +97 ms |
| Full transaction block, 18 transfers by 18 other nodes (10) | 4.326 s | 4.381 s | +58 ms |
| The same, all by node #0, whose key is not read (10) | 4.324 s | 4.326 s | +5 ms |
| 9 registrations in one block (3) | 4.284–4.303 s | 4.343–4.388 s | +58 to +103 ms |

The bench's own transfers in the table above mostly come from node #0, so it shows no difference. In a registration block every new key is searched among all registered ones. With 1 000 nodes in full balance blocks that is 9 × 69.5 ms, so such a block takes about 4.9 s (calculated) and is the slowest one.

Key lookups at 1 000 nodes, all in full balance blocks (throwaway program on the board, calling the real `keys.rs`; ms):

| | `schnorr` before | `schnorr` | `bls-min-sig` | `bls-min-pk` |
|---|---:|---:|---:|---:|
| Full balance blocks (entries each) | 26 (39) | 26 (39) | 63 (16) | 36 (28) |
| One key, first / last entry | 0.0 / 0.0 | 3.5 / 2.4 | 3.6 / 2.7 | 3.5 / 2.5 |
| All keys of one full balance block | 0.3 | 80.9 | 40.1 | 66.6 |
| Search for a key nobody holds | 2.7 | 69.5 | 175.9 | 97.8 |

The search takes longer than the 45 / 145 / 65 ms calculated for D3, but stays a fraction of one signature check (209 ms / 11.7 s / 12.7 s). No fingerprint in RAM is needed (D3 (c)).

### What the combinations leave free

Margin in bytes, calculated, with an unchanged stack peak:

| `MAX_NODES` | `MAX_BLOCKS` | `schnorr` | `bls-min-sig` | `bls-min-pk` |
|---:|---:|---:|---:|---:|
| 500 | 654 | 57 057 | 34 198 | 20 791 |
| **1 000** | **654** | **47 557** | **24 698** | **11 291** |
| 1 000 | 754 | 42 357 | 19 498 | 6 091 |
| 1 500 | 654 | 38 057 | 15 198 | 1 791 |
| 2 000 | 654 | 28 557 | 5 698 | does not fit |

Flash left beside the image: about 514 / 451 / 455 KB at 654 slots, 309 / 246 / 250 KB at 754, 104 / 41 / 45 KB at 854 (1 KB = 1 000 B).

Balance blocks needed in the window of 504 (39 / 16 / 28 entries a block): 26 / 63 / 36 at 1 000 nodes, 52 / 125 / 72 at 2 000.

### Reserves

- **Rest of Epic 12: 8 KB of RAM** (an assumption, not a measurement). It covers what the estimated rows do not: the message exchange between the cores (12.6), the local interface (12.9). Story 12.6 replaces the estimated rows by measurements.
- **The user's own code (DEC-672):** what remains. In the recommended profile about 39 / 16 / 3 KB of RAM. 100 nodes less give 1.9 KB more.
- **Flash:** Story 16.4 plans two firmware images. The 728 KiB for code then hold two images of 364 KiB, and the largest image is already 288 KiB before the radio is linked. More block slots would take exactly this room.

### Decisions

**D1 — the capacity profile of the RP2040.** **RATIFIED (e)** — Project Lead, 2026-12-30 → DEC-676. The profile is chosen after the change, from measured values: first how much flash stays free above the code, as a reserve and for the user's code; then how much RAM is left; from the two the best `MAX_NODES` and `MAX_BLOCKS`. The dev agent writes a proposal, it is discussed, and the result is the new default. Until then the build keeps 1 000 / 258 / 211 nodes and 654 blocks, so the measurement before and after differs by the key array alone.

Not chosen now, but candidates for the proposal:
- (a) 1 000 nodes and 654 blocks with every scheme. Every build can join a chain with the default `max_node_count`; the storage region does not move. `bls-min-pk` keeps only about 3 KB of RAM for the user's code (calculated).
- (b) As (a), but `bls-min-pk` with 500 nodes: about 12.8 KB for the user's code, but it refuses chains that keep the default of 1 000.
- (c) As (a), but `schnorr` with 2 000 nodes: only useful on chains that raise `max_node_count`; balance blocks take 52 of 504 positions.
- (d) Another number of block slots. More need 2 KB of flash and 52 B of RAM each and help only with a longer window, horizon or rival branch. Fewer than 604 cannot hold the default chain (`W + 2·H`).

**Result: RATIFIED** — Project Lead, 2026-12-30 → DEC-678: 1 000 / 1 000 / 500 nodes, 654 blocks.

**D2 — the chain defaults** (`max_node_count` 1 000, `W` = 504, `H` = 50). They stay (DEC-678).

**D3 — where a registration's key is searched at transaction intake.** **RATIFIED (a)** — Project Lead, 2026-12-30 → DEC-677. The search reads every block that is a seed source: at least 26 / 63 / 36 reads at 1 000 nodes (about 45 / 145 / 65 ms), at most the window's 504 (about 0.9 / 1.2 / 0.9 s; calculated from 1.7 / 2.3 / 1.8 ms a read, DEC-421). Today `already_confirmed` runs it before the initializer's signature is checked. Before it, Tier 1 has already verified the new key's proof of possession (209 ms with Schnorr), which anyone can make for a fresh key.
- **(a) Recommended: the signature first, then the search.** First one read: if `new_node_id` is already registered and holds this very key, the answer is Already-confirmed, as today; that is the honest repetition. Otherwise the dry-run goes first, and the search runs only if the initializer's signature has been verified. Only a message signed by a registered node causes a search; a captured one can be sent again, but costs its signature check each time too. **These answers change** (completed at the code review, RD1; the full list is in DEC-677)**:** a registration of a registered key under another id whose initializer is unknown or whose signature is bad gets the dry-run's own answer (waiting or Invalid) instead of Already-confirmed. This is a deliberate exception to "the same answers as before".
- (b) The order of today. No answer changes, but a stranger makes the node spend up to about a second per message on top of the proof check.
- (c) A 2-byte fingerprint of each key in RAM: almost no reads, but 2 KB of RAM and a new projection to keep right through undo and switch. The fallback if AC7 shows the search to be too slow.

## Part 2: Findings in the code

All in `crates/moonblokz-blockchain/src`.

- **F1: A missing key is evidence in several places today.** With a RAM array that is right; with a read that can fail it would condemn a valid block. The readers, and what a failed read has to give:

| Reader | No key today | Failed read, from now on |
|---|---|---|
| `api/step.rs` `verify_block_creator_signature`, in `validate_and_derive_block` | complete: `UnseededActor` (evidence); else trusted | local fault; never trusted, also in the trusted zone |
| `api/step.rs` `verify_tx_signature` | `false` → `TransactionSignatureInvalid` (evidence) | local fault |
| `api/step.rs` `verify_balance_input` | `false` → `InputSignatureInvalid` (evidence) | local fault |
| `api/step.rs` balance entry check | `BalanceSnapshotMismatch` (evidence) | local fault |
| `api/step.rs` uniqueness of a registration | — | local fault |
| `api/fact.rs` `judge_twin_fact` | trusted in the trusted zone, else `StorageRead` | `StorageRead`, also in the trusted zone |
| `api/evidence.rs` `verify_evidence_aggregate` | `None`, local | local |
| `api/admission.rs` intake in Ready | nothing judged or marked | the same |
| `api/switch.rs` `compare_twins` | `Twin::Unknown` | the same |
| `api/switch.rs` `switch_signature_prepass` | skipped | `PrePass::Local(StorageRead)`, as its other reads |
| `api/support.rs` `receive_support` path | `SupportTaken::MissingKey` | the same: not stored, no evidence |
| `api/support.rs` `held_sibling_support`, `support_signature_holds` | deferred | the same |
| `api/proposer.rs` `aggregate_supports` | nothing built | the same |
| `api/balance.rs` `build_balance_replay_into` | `CreationFault::MissingKey` | nothing built, the cause names the read |
| `api/creation.rs` `signs_with_registered_key` | gate closed | gate closed, the next call looks again (as `holds_own_child`) |
| `api/transaction_intake.rs` `already_confirmed` | — | `Err`, as its other reads: held as scan-pending (DEC-373) |

- **F2: The block being applied is not in storage yet.** On a head extension the step judges first and saves afterwards. `register_node` already names the block's slot as seed source, so a read of that slot would return the slot's old content. A later transaction of the same block may be initiated by the new node, and a second registration may repeat the key. Both have to look into the block's own bytes. The step has the `BlockView`; `apply_transaction` does not get it today.
- **F3: The dry-runs pass `NONE_REF` as slot** (`dry_run`, `assemble`). A node registered in one stays unseeded and cannot initiate. Two registrations of one key in one new block are kept apart by `fits_class`, not by the roster. Nothing changes here.
- **F4: `SEED_SOURCE_RELEASED`.** On a valid chain it does not occur for a current source (DEC-517). `key_is_branch_independent` answers `true` for it. Its key can no longer be read: a local fault. The uniqueness search cannot answer "not registered" while a node has it: also a local fault.
- **F5: Node #0's key is the trust anchor** (`node_zero_public_key`) and needs no read. An unseeded node #0 still counts as "no key" where the code asks the roster today.
- **F6: `is_seed_source` already tells which slots to search.** The search is: every slot that is a seed source, its balance entries and registrations compared with the key. A block that is neither a balance nor a transaction block needs no look at the roster (`payload_type` is in RAM).
- **F7: `signs_with_registered_key` runs at the end of nearly every call** (`api/schedule.rs`, `api/proposer.rs`), so each costs one more read (about 2 ms). Accepted; a stored flag would be new state (system constraints §0.1).
- **F8: A corrupt slot is noted by `read_slot` and released at the end of the call (DEC-584).** Reading keys through the same way keeps this. No new recovery path.
- **F9: Tests.** `NodeInfoState` compares keys in its test equality, and about 30 places in `api/tests` read `public_key_of`. Tests that count reads or fail the n-th read shift.
- **F10: Divergence in the knowledge base.** Architecture §5 still names 800 / 240 / 95 nodes for the RP2040 profiles; the build has 1 000 / 258 / 211. It is corrected with this story.

**Model scope (DEC-509):** no rule of the formal model changes; no increment.

### Outside inputs (DEC-621)

No new input and no format change. What changes is the work an input causes:

| Input | Who can cause it | Work added |
|---|---|---|
| Registration from the radio | anyone, with a fresh key and a valid proof of possession | D3: (a) at most one read, the search only with a registered initializer's signature, also when a captured message is sent again (209 ms or 12 s for the signature each time); (b) the whole search |
| Transfer, complex transaction | anyone who names a registered initializer | one read per key, before a signature check of 209 ms (Schnorr) or about 12 s (BLS) |
| Block, support message | anyone | one read per key; up to 50 for an approval evidence block, after its cheap checks |
| Balance block | a creator, on the active chain | one read per entry, at most 39 / 16 / 28 |
| Block with registrations | a creator, on the active chain | one search per registration, up to 9 with Schnorr: at 1 000 nodes 69.5 ms each, beside two signature checks |

## Acceptance Criteria

**AC1: The profile (D1, D2; after AC2 to AC6).**
1. A proposal, `_bmad-output/implementation-artifacts/proposal-capacity-profile.md`, answers in this order, for each scheme and from measured values:
   - **Flash:** the image with logging; what the radio library adds, measured in a throwaway build that links it; the share for the rest of Epic 12, for the user's code and as a reserve; whether two firmware images (Story 16.4) have to fit. The result is the size of the code region, and from it the largest `MAX_BLOCKS`.
   - **RAM:** what is left, the reserve for the rest of Epic 12, the share for the user's code.
   - **The best `MAX_NODES` and `MAX_BLOCKS`,** with the alternatives and what each costs: the window, the join time, the balance blocks, which chains the build can join.
   - Whether all schemes get the same numbers, and whether the chain defaults stay (D2).
   Each number is marked as measured, calculated or assumed.
2. The dev agent stops there. The Project Lead and the agent discuss the proposal; the result is registered.
3. The ratified profile is the new default: `firmware/moonblokz-node-rp2040/src/profile.rs` and the footprint probe have the same numbers, and the chain defaults are as ratified.
4. If the code region or `MAX_BLOCKS` changes, `memory.x`, the probe's storage capacity and the note about initialising a board again change with it.
5. The gates of AC6 and the footprint run once more with the new profile.

**AC2: No key per node in RAM.**
1. `NodeInfoState` has no `public_keys` field, and nothing replaces it: no cache, no fingerprint (unless D3 (c)).
2. One function gives a node's key. Its answer tells three cases apart: the key, no known key, could not be read.
3. It finds the key in the seed source: the balance entry of the node, or its registration. A source that does not hold the node is a local fault, not "no key".
4. Node #0's key is the trust anchor, without a read (F5).
5. The block buffer lives in a frame of its own that ends before a signature check begins.

**AC3: A failed read is a local fault.**
1. Every reader of F1's table behaves as its last column says.
2. No block and no transaction is trusted, marked verified, refused as invalid or deleted because a key could not be read.
3. A released source is a local fault (F4).

**AC4: The block being applied.**
1. A key registered earlier in the same block verifies a later transaction of that block, on a head extension, a chain switch and in the FR3 pass.
2. A block that registers one key twice is refused with `DuplicatePublicKey`, also before it is stored.

**AC5: Uniqueness of a registration.**
1. A key of any registered node is found, whether its source is a registration or a balance block.
2. At intake the order is D3's. The number of block reads is pinned by tests: an honest repetition, a stranger's registration, a valid new one. No path searches twice for one transaction.
3. A failed read never answers "not registered".

**AC6: The same answers.**
1. All tests pass with each scheme, logging off and on. The digests of DEC-658 are unchanged; if D3 (a) changes one, the Completion Notes show that it is the case D3 names and no other.
2. `bench.py schnorr --emulated` differs nowhere, and `bench.py bls-min-sig` / `bls-min-pk --emulated --variant creation` neither.
3. `records_change_nothing` covers a path that reads a key.

**AC7: Measured.**
1. `footprint.py` per scheme with the unchanged profile, before and after the removal of the array: static RAM, flash, stack peak, margin, with and without logging.
2. On the board (needs the Project Lead to attach one): the validation time of a full transaction block and of a full balance block, and the search of a registration at 1 000 nodes, before and after.
3. The tables of Part 1 get the measured values; they are the basis of AC1's proposal.

**AC8: Knowledge base.** The decisions with their rejected alternatives (keeping the array: it repeats what the storage holds; a RAM cache: state and code to save under 1 % of the signature check that follows); PRD FR34 with its digest; operating model; architecture §5, §6.1, §7, §8, §12; system constraints §1, §3; the LRU entries.

### Tests and mutants (DEC-592)

| AC | Test | Mutant it has to kill |
|---|---|---|
| 2.3 | key from a registration, from a balance block, after the source moved | the first entry of the block instead of the node's |
| 3.1 | one test for each reader, failing exactly the key's read | the failed read mapped to "no key" at that reader |
| 3.2 | window-anchored pass, trusted zone, failed read | trusted as "no key" |
| 3.3 | a released source: signature check and search | released counted as "not registered" |
| 4.1 | registration, transfer to the new node, transfer from it, in one block; the slot held another block before | the key read from the slot |
| 4.2 | one key twice in a block that is not stored | the block's own registrations left out of the search |
| 5.1 | the key of a node seeded by a balance block | only registrations searched |
| 5.2 | block reads counted for the three cases | the search moved before the signature check |
| 5.3 | failed read during the search | the failed read skipped |

## Tasks / Subtasks

- [x] **T0** D3 ratified and registered (AC5)
- [x] **T1** Baseline: `check.sh`, the emulated bench and `footprint.py` on `main`; board times before the change, if a board is attached (AC6, AC7)
- [x] **T2** The key lookup in its own frame, with the block being applied as an optional source (AC2, AC4)
  - [x] Pass the `BlockView` of the step into `apply_transaction`
- [x] **T3** Move the readers of F1 to it one after the other, each with its fault test and mutant (AC3)
  - [x] `aggregate_supports` and `verify_evidence_aggregate`: copies instead of references (1.6 / 4.8 / 2.4 KB at 50 keys); measure the stack
- [x] **T4** The search for a registered key, and its place at intake (AC4.2, AC5)
- [x] **T5** Remove `public_keys`, `public_key_of` and `key_is_registered` from `node_info.rs`; run the `init_` tests under Miri (AC2)
- [x] **T6** Gates in the three schemes, digests, emulated bench, with the unchanged profile (AC6)
- [x] **T7** Footprint and board run; the tables of Part 1 with measured values (AC7)
- [x] **T8** Capacity profile (AC1)
  - [x] Throwaway build with the radio library linked: its flash and static RAM
  - [x] Write the proposal, then **stop** for the discussion with the Project Lead
  - [x] Register the result, set the new default, run the gates and the footprint again
- [x] **T9** Knowledge base; search for old wording (DEC-624): `public_keys`, `public_key_of`, `key_is_registered`, "LRU", "258", "211", "44 / 108 / 60" (AC8)
- [x] **T10** Test ledger and gates log `story-11-8-review.gates.log` done; pull request #11 merged by the Project Lead, 2026-12-31

### Review Findings

Code review 2026-12-30, three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor). Every finding was checked in the code. No layer found a path where a failed key read makes something trusted or counts as evidence.

- [x] [Review][Decision] RD1 → (a), Project Lead 2026-12-30: the code stays, DEC-677, DEC-372, FR14 and FR15 are corrected. DEC-677 changes more answers than it names, and FR15's reason is no longer true — (a) A registration of a registered key under another id is also no longer Already-confirmed when the step stops before the signature (fee, anchor, id at or above `max_node_count`, price overflow). (b) With an unknown initializer, or when the initializer's key cannot be read, it is held Deferred without a search and without the scan-pending mark, until its anchor expires; FR15 and DEC-372 say no held entry is confirmed. It can never be promoted: the step refuses the key last. A stranger gains nothing, since a fresh key gives the same entry. [`api/transaction_intake.rs:370`]
- [x] [Review][Decision] RD2 → (c), Project Lead 2026-12-30: accepted as a known residual. A corrupt block is released anyway (DEC-584); only an I/O error is concerned, which is not expected on the RP2040. To be looked at again for the storage of the ESP32-S3. A transient failure of a key read costs work that is not repeated — (a) the proposer's own approval: the support is not counted but enters the dedupe cache, so its repetition is refused as Duplicate [`api/support.rs:180`]; (b) a sibling of an active block stays unverified and gets no support from this node [`api/admission.rs:204`]; (c) the local node's own key: no creation or approval step is scheduled until the next call [`api/creation.rs:431`], as DEC-451 already accepts for an own child that cannot be read.
- [x] [Review][Decision] RD3 → measured, Project Lead 2026-12-30: see "Board times". AC7.2 asks for the time of a full balance block before and after; only a small one was measured (+15 ms), and for a full one the key reads alone (80.9 / 40.1 / 66.6 ms). The full transaction block shows no change because the bench's transfers mostly come from node #0, whose key is not read; other initiators add about 18 × 2.4–3.5 ms (43–63 ms of 4.35 s, calculated).
- [x] [Review][Patch] P1: No test fails the key read of `verify_evidence_aggregate` (as `Some(false)` it would be evidence) and of `held_sibling_support`; `aggregate_supports` has a test only through a sweep, and no mutant. AC3.1 [`api/evidence.rs:624`, `api/support.rs:682`, `api/proposer.rs:757`]
- [x] [Review][Patch] P2: `key_is_registered` passes over a seed source without a table entry instead of reporting a fault; no way to reach that state was found [`api/keys.rs:127`]
- [x] [Review][Patch] P3: Comments that are not true: "never overlap a read buffer" [`api/evidence.rs:605`, `api/proposer.rs:742`]; "whatever else stops it" [`api/transaction_intake.rs:370`]; the fit in `profile.rs` needs Story 12.17; the comment of `a_twin_without_a_key_is_unknown`
- [x] [Review][Patch] P4: The largest `schnorr` node count is too high: the per-node cost is rounded down to 18 B between 200 and 300 nodes, it is 19 B. 2 668, not 2 806 [`tools/footprint/footprint.py:302`]
- [x] [Review][Patch] P5: DEC-678 says "with the radio linked 31.7 / 8.8 / 5.0 KB"; these are the gate's values. The linked build leaves 30.7 / 7.7 / 5.0 KB, because linking raises Core 0's peak by 784 / 896 / 0 B
- [x] [Review][Patch] P6: The output of the key timer is not stored, and `keyrun.py` runs only the BLS schemes
- [x] [Review][Patch] P7: D3 and the table of outside inputs: a captured signed registration can be sent again and searched again (it costs its signature check too); a registration inside a block costs a search as well
- [x] [Review][Patch] P8: The proposal lacks points of AC1.1: the largest `MAX_BLOCKS` from the flash, the join time, the balance blocks of the BLS profiles, the flash shares
- [x] [Review][Patch] P9: Knowledge base: FR14 step (3); architecture §7.2, §8; system constraints §3.3, §3.4; crypto-algorythm line 334; crypto-concept line 270 and O-039 (key array)

Dismissed (4): the state after a fault in the middle of a block (the same exit as the former `Invalid`); the controls of the step's fault test (the fault itself is asserted); the name `KeyNotRegistered` for an unreadable key (documented at the enum); one error kind for every failure in `key_of` (a corrupt slot is noted by the read itself).

## Dev Notes

**Order of work.** Keep the array until T5: with both in place, a debug comparison in the tests shows at once where the lookup differs. The comparison leaves with the array.

**Rules that apply here**
- No new state (system constraints §0.1); no helper without a consumer (§0).
- Any `cfg` outside the short list fails `api/tests/conditions.rs`.
- Log arguments never read the storage. If the creation gate gets a cause of its own for an unread key, it is a `GateClosed` variant with its word in `why.rs`.
- Shared child-module methods are `pub(super)`; do not widen fields.
- Two block buffers never stand on one path to a signature check (DEC-136). `compare_twins` and the pre-pass hold one while they call the creator check; the lookup's own must be gone before the crypto call.

**Simple first.** One read per balance entry (at most about 70 ms) is accepted, although neighbours often share a source. Reuse a loaded block only if AC7 shows a need.

**Files expected to change:** `node_info.rs`, `why.rs`, `api/{step,admission,switch,support,evidence,proposer,balance,creation,sibling,fact,transaction_intake}.rs`, their tests, `firmware/moonblokz-node-rp2040/src/profile.rs`, `tools/footprint/probe/src/main.rs`, `moonblokz-info/`. No dependency changes.

**Knowledge-base scope (operating model):** rows "Public-key map", "Seed source", I-21, I-24, I-53.

**From Story 11.7:** one repository, one pull request for code, knowledge base and planning. Cargo starts in the crate's folder. Building the firmware needs Rust 1.101. The blockchain's unoptimised tests need `RUST_MIN_STACK=4194304` (`check.sh` sets it). Only merge commits on `main`.

**Not in scope:** block and message formats; keeping parsed keys to save the repeated decompression (`deferred-work.md`); narrowing `seed_source_idx`.

### References

- `_bmad-output/planning-artifacts/epics.md`, Story 11.8; Stories 12.6, 12.9, 13.11, 16.4
- `moonblokz-info/moonblokz-system-constraints.md` §0, §1, §2.1, §3, §4
- `moonblokz-info/moonblokz-blockchain-architecture.md` §5, §6.1, §7, §8, §12
- Decisions DEC-136, 228, 254, 289, 300, 352, 373, 421, 517, 518, 560, 584, 658, 662, 672

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6 (claude-opus-5-6)

### Debug Log References

`story-11-8-review.gates.log`; `story-11-8-mutants.py`; `story-11-8-before/`, `-after/`, `-radio/`, `-profile/` (footprints; `after/board/` the key timer); board runs `tools/bench/results/schnorr*-s118`

### Completion Notes List

- Story context created 2026-12-30 (create-story).
- **The keys (AC2–AC5).** `api/keys.rs` reads a key from the node's seed source, in its own frame. Nothing per node is held for it in RAM. A failed read is a local fault at every reader. While the array still existed, every successful read was compared with it over the whole Schnorr suite: no difference.
- **Two faults found on the way and corrected:** a registration already confirmed got Rejected when the read of the key failed (now held); the evidence builder named a failed key read "aggregate" (now "unreadable").
- **Footprint, unchanged counts (AC7.1):** static RAM −32 000 / −24 768 / −10 128 B, flash +2 464 / +2 032 / +2 232 B, peak +40 / +96 / 0 B with `logging`.
- **Board (AC7.2):** tables in Part 1. Only `schnorr` ran the whole bench on the board. The BLS schemes ran the key timer there and the creation variant on the emulator. "Before" is Story 11.7's run of the same product code, not a new one.
- **Profile (AC1): DEC-678.** The new build has margins of 31 721 / 8 774 / 4 998 B, with the measured radio rows in the gate.
- **For the review:** the radio's receive task needs 64 352 B of stack as it is today (Story 12.17). The gate counts it as corrected, so its margins hold only after that story.
- **For the review:** the board and the mutants ran before the profile changed. For `schnorr` the profile is the same; the BLS schemes ran again on the emulator with the new counts.

- **Code review (2026-12-30).** 28 findings of three layers: 3 decisions (RD1 to RD3), 9 patches applied, 4 dismissed. Final footprint with the new profile: flash 233 904 / 296 952 / 293 512 B with `logging`, static RAM, peak and margins unchanged. Final gates in `story-11-8-review.gates.log`; four new mutants, all killed. `check.sh library` runs after the commit.
- **Known residual (RD2):** after an I/O error on a key read, a support for the node's own approval is lost, a sibling block gets no support from this node, and creation waits for the next call.

**Test ledger (DEC-402, DEC-592).** Tests are in `api/tests/keys.rs` unless a file is named.

| AC | Tests | Mutants |
|---|---|---|
| AC2.3 | `a_key_is_read_from_the_seed_source` | `first entry`, `unread = no key (lookup)` |
| AC3.1 | `the_step_takes_an_unreadable_key_as_a_local_fault`, `intake_judges_nothing_without_the_key`, `a_twin_fact_without_the_key_is_a_local_fault`, `a_twin_without_a_key_is_unknown`, `a_support_without_a_key_is_no_evidence`, `creation_waits_for_an_unreadable_key`, `a_sibling_support_without_a_key_is_no_evidence`, `an_own_evidence_names_the_unreadable_key`; `an_unreadable_signers_key_is_no_evidence` (`evidence.rs`) | `evidence fault = evidence`, `sibling fault = evidence`, `builder fault = aggregate`, `tx fault = no key`, `input fault = no key`, `entry fault = mismatch`, `fact fault trusted`, `replay cause`, `gate open on fault`, `gate: unseeded node 0`, `support stored unchecked` |
| AC3.2 | `the_step_takes_an_unreadable_key_as_a_local_fault`, `a_switch_does_not_start_without_the_key` | `creator fault trusted`, `prepass fault skipped` |
| AC3.3 | `a_key_is_read_from_the_seed_source`, `a_registered_key_is_found_wherever_it_is`; `snake_released_seed_source_does_not_follow_the_slot` (`window.rs`) | `released = no key`, `released skipped in search` |
| AC4.1 | `a_key_registered_in_the_same_block_is_the_blocks_own` | `key from the slot` |
| AC4.2 | `a_registered_key_is_found_wherever_it_is`; `invalid_direct_extension_is_not_stored_and_leaves_no_trace` (`forward.rs`); many registrations in `acquisition.rs` | `own registrations not searched`, `own searches the one judged` |
| AC5.1 | `a_registered_key_is_found_wherever_it_is` | `only registrations searched` |
| AC5.2 | `a_stranger_causes_no_search_of_the_keys`; `a_confirmed_key_matches_its_initializers_resignings_only` (`intake.rs`) | `search before signature`, `searched twice` |
| AC5.3 | `a_search_that_could_not_read_stays_pending`, `a_source_outside_the_table_is_no_answer` | `absent source skipped`, `failed read skipped`, `search fault = fresh`, `step fault not pending`, `taken id not hidden`, `named node unread = no` |

### File List

- `_bmad-output/implementation-artifacts/deferred-work.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `_bmad-output/planning-artifacts/epics.md`
- `crates/moonblokz-blockchain/src/api/admission.rs`
- `crates/moonblokz-blockchain/src/api/balance.rs`
- `crates/moonblokz-blockchain/src/api/creation.rs`
- `crates/moonblokz-blockchain/src/api/duplicate.rs`
- `crates/moonblokz-blockchain/src/api/evidence.rs`
- `crates/moonblokz-blockchain/src/api/fact.rs`
- `crates/moonblokz-blockchain/src/api/mod.rs`
- `crates/moonblokz-blockchain/src/api/proposer.rs`
- `crates/moonblokz-blockchain/src/api/step.rs`
- `crates/moonblokz-blockchain/src/api/support.rs`
- `crates/moonblokz-blockchain/src/api/switch.rs`
- `crates/moonblokz-blockchain/src/api/tests/acquisition.rs`
- `crates/moonblokz-blockchain/src/api/tests/balance.rs`
- `crates/moonblokz-blockchain/src/api/tests/creation.rs`
- `crates/moonblokz-blockchain/src/api/tests/crediting.rs`
- `crates/moonblokz-blockchain/src/api/tests/fixtures.rs`
- `crates/moonblokz-blockchain/src/api/tests/forward.rs`
- `crates/moonblokz-blockchain/src/api/tests/intake.rs`
- `crates/moonblokz-blockchain/src/api/tests/logging.rs`
- `crates/moonblokz-blockchain/src/api/tests/mempool_drive.rs`
- `crates/moonblokz-blockchain/src/api/tests/mod.rs`
- `crates/moonblokz-blockchain/src/api/tests/record_faults.rs`
- `crates/moonblokz-blockchain/src/api/tests/spacing.rs`
- `crates/moonblokz-blockchain/src/api/tests/support.rs`
- `crates/moonblokz-blockchain/src/api/tests/switch.rs`
- `crates/moonblokz-blockchain/src/api/tests/twin.rs`
- `crates/moonblokz-blockchain/src/api/tests/window.rs`
- `crates/moonblokz-blockchain/src/api/transaction_intake.rs`
- `crates/moonblokz-blockchain/src/node_info.rs`
- `crates/moonblokz-blockchain/src/snake_chain.rs`
- `firmware/moonblokz-node-rp2040/src/profile.rs`
- `firmware/moonblokz-node-rp2040/tools/footprint/footprint.py`
- `firmware/moonblokz-node-rp2040/tools/footprint/probe/src/main.rs`
- `moonblokz-info/moonblokz-blockchain-architecture.md`
- `moonblokz-info/moonblokz-blockchain-operating-model.md`
- `moonblokz-info/moonblokz-blockchain-prd.md`
- `moonblokz-info/moonblokz-crypto-implementation.md`
- `moonblokz-info/moonblokz-decision-register.md`
- `moonblokz-info/moonblokz-index.md`
- `moonblokz-info/moonblokz-system-constraints.md`
- `_bmad-output/implementation-artifacts/11-8-capacity-profile-and-public-keys-from-flash.md` (new)
- `_bmad-output/implementation-artifacts/proposal-capacity-profile.md` (new)
- `crates/moonblokz-blockchain/src/api/keys.rs` (new)
- `crates/moonblokz-blockchain/src/api/tests/keys.rs` (new)
- `_bmad-output/reviews/story-11-8-*` (new)
- `firmware/moonblokz-node-rp2040/tools/bench/results/schnorr*-s118.*` (new)
- `crates/moonblokz-blockchain/src/api/tests/evidence.rs`
- `moonblokz-info/moonblokz-crypto-algorythm.md`
- `moonblokz-info/moonblokz-crypto-concept.md`
