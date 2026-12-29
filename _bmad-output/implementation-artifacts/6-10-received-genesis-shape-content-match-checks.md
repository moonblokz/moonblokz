# Story 6.10: Received Genesis Blocks — Shape and Content-Match Checks (FR54, FR69, FR9 Tier 1)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **All decisions are RATIFIED (Project Lead, 2026-11-19): D1–D5 (a); D2 with the sequence binding in both directions.** Dev-story starts with the KB ratification PR (Task 2). Read "Decisions" before anything else. Each one changes what a line in the epic text means.
>
> This file reconciles `epics.md` Story 6.10 (`:1627-1649`) with the PRD and with the source after Story 6.18 and 6.9. Where they differ, this file wins.
>
> **Baselines (2026-11-19):**
> - `moonblokz-blockchain` `main` = `b47f7fd` (merge of PR #40, Story 6.9). Only `main` exists locally and on `origin`.
> - `moonblokz-chain-types` `main` = `92d6fab`. This story does not change it: every accessor it needs exists.
> - `moonblokz-info` `main` = `94b9622`, clean.
> - Next free register numbers: **DEC-269**, **O-043** (DEC-267 / DEC-268 were used by 6.9).
> - Footprint before: `story-6-9-review.footprint.json` at the workspace root (the 6.9 "after"). Re-measure at Task 1 in the same path anyway (memory: `--base` shifts by build path).

## Story

As a blockchain-module developer,
I want blocks #0 and #1 received from the network checked against the fixed genesis shape before the bootstrap exceptions apply,
so that a block cannot claim a genesis exemption by its sequence number alone (FR54, DEC-040).

## Acceptance Criteria

**AC1 — Block #0's shape and its sequence binding are Tier 1 facts (FR54 (b), (h); FR69 (i); FR6 monotonicity; D1, D2).**
- `tier1_gate` rejects every `sequence == 0` block that is not exactly the fixed genesis-#0 shape (D2) with one new exact-evidence variant, `Tier1Failure::GenesisShape`, before anything is written.
- The shape needs only the block bytes and `node_zero_public_key`, so it is evaluable in every lifecycle phase (FR69: the anchor exists from construction).
- A seq-0 block with a non-zero `previous_hash` is rejected as `GenesisShape` (FR54 (b)).
- **The converse (D2 sequence binding):** a registration with `new_node_id == 0` in a block at `sequence != 0` is rejected as `GenesisShape`, in every phase. Node #0 is registered exactly once, by block #0. FR54 (h) together with FR6's `new_node_id == watermark + 1` gives every later registration an id of at least 1. Today the pass enforces that only where the watermark is established (`step.rs:510`, `complete || saw_balance_block`). A window-anchored candidate could still re-register node #0 before its first balance block.
- Block #1's content (a chain-config block) is bound to `sequence == 1` only for the genesis exception (AC5). A chain-config block at any other sequence is an ordinary FR49 replay and stays valid.
- `process_genesis`'s own blocks still skip Tier 1 (FR54, DEC-029). They satisfy the shape by construction, and a test pins it: the `process_genesis` block #0 passes the new predicate.

**AC2 — One predicate for every block #0 exception (FR54 conjunction; D1).**
- Every admitted seq-0 block has the shape (AC1). The durable slots are filled only through `tier1_admit`, so restart sees only such blocks too. The downstream `seq == 0` keys therefore already mean "sequence **and** content" (`staged_validation.rs:316`, `api/step.rs:16`, `:121`, `:415`, `:587`, `:701`, `api/switch.rs` inverses, `api/admission.rs:241`). They are not re-checked in the pass. This follows the Tier-1-owned intrinsic invariant pattern (memory, 2026-07-29).
- The stale "Still deferred after Story 5.9" comment (`staged_validation.rs:303-315`) and the "authenticity … not yet enforced … until FR69" notes (`staged_validation.rs:195-201`, `api/admission.rs:84-97`) are rewritten to state the invariant.
- `derive_block`'s creator-signature arm `None if projection.complete && !is_genesis_zero` (`step.rs:164`) loses `&& !is_genesis_zero`. The shape forces `creator == 0`, which always resolves to the anchor, so the seq-0 `None` case is unreachable. Today it lets an unsigned seq-0 block with `creator != 0` through.

**AC3 — A received block #0 is signature-checked before it takes the anchor (FR54 (a), FR69; D3).**
- In `tier1_admit`, after the single-genesis guard (`admission.rs:98`), a seq-0 block is verified with `verify_block_creator_signature` against the anchor while no anchor exists, in every phase. A failure is `Tier1Failure::CreatorSignatureInvalid` before the write. A pass marks the entry `signature_verified`, so the pass does not verify it again (DEC-157).
- A forged shape-valid block #0 can then no longer take the anchor slot and lock out the real genesis with `DuplicateGenesis`.

**AC4 — Block #0's transaction signatures are verified (FR54 exhaustive list; D5).**
- `verify_tx_signature` resolves signer `0` to `node_zero_public_key`, as `verify_block_creator_signature` already does.
- The `!is_genesis_zero` gate on the transaction-signature checks is removed (`step.rs:440`, and the registration branch `:505-522`). The registration and the self-transfer of block #0 are then verified like any other transaction. The FR54 (d) balance and debit waivers and the (h) watermark waiver stay.

**AC5 — Block #1's exception keys on sequence and content (FR54 (ii), (e); D4).**
- The only seq-1 exception in code is FR36's: no creator credit and no credit-overflow check (`step.rs:122` → `:347`, `step.rs:382`, `switch.rs:605`). It now keys on `seq == 1 && payload_type == PAYLOAD_TYPE_CHAIN_CONFIG`. `step.rs:382` and `switch.rs:605` keep the same predicate, so the forward step and the inverse stay exact inverses.
- The content half ("matches the durable-locked configuration, content signature against the anchor") is already enforced for every chain-config block:
  - Tier 1 check (iii) (`staged_validation.rs:564-578`);
  - FR17 (`intake.rs:190-201`);
  - the config arm of `derive_block` (`step.rs:296-299`, `ChainConfigMismatch` against the held content).
  It is not repeated.
- A seq-1 block that is not a chain-config block gets the ordinary FR36 treatment (PRD FR54: "validated under standard FR9 Tier 1/2/3 rules").

**AC6 — Tests (epic AC3).**
- **Tier 1 unit tests (`staged_validation.rs`):**
  - the real `process_genesis` block #0 passes;
  - a seq-5 transaction block holding a registration with `new_node_id == 0` and the anchor key fails with `GenesisShape` (the converse binding); the same block with `new_node_id == 1` passes Tier 1;
  - a chain-config block at seq 7 is unaffected by the binding (the existing `tier1_…regardless_of_sequence` test `:964` stays green);
  - each shape field mutated alone fails with `GenesisShape`: `previous_hash` non-zero, `creator`, `mined_amount`, a header vote field, payload type, tx count 1 and 3, tx order swapped, registration `initializer` / `new_node_id` / `vote` / price / fee, transfer `initializer` / `receiver` / `vote` / `anchor_sequence` / fee / comment;
  - the self-transfer amount is not constrained (0, 1, `u64::MAX` pass the shape).
  - Re-sign after each mutation, so the failure is the shape and not the signature.
- **Intake:**
  - a received seq-0 block with a non-zero `previous_hash` is rejected and nothing is stored;
  - a shape-valid seq-0 block signed by another key is rejected (`CreatorSignatureInvalid`) and the real genesis is admitted after it;
  - a duplicate seq-0 block after the anchor still gets `DuplicateGenesis`, and its signature is not verified (count with `test_seams` if available).
- **FR3 pass:**
  - a seq-1 transaction block (not a config block) at seq 1 gets the ordinary FR36 creator credit;
  - a seq-1 chain-config block whose content is not the held configuration is condemned (`ChainConfigMismatch`, already enforced: pin it);
  - block #0's tampered transaction signature is condemned (`TransactionSignatureInvalid`).
- **Regression:** `genesis_node_and_mesh_node_derive_the_same_state` (`api/tests/forward.rs:417`) and the `process_genesis` suite stay green unchanged.

**AC7 — KB (operating-model I-41, I-26).**
- **Operating model** (`moonblokz-blockchain-operating-model.md`):
  - I-41 (`:191`) → `built (1.4, 5.1, 6.10)`;
  - I-26 (`:151`) loses "explicit #0 check missing" → `built (5.4, 6.10)`.
- **PRD FR54** (`moonblokz-blockchain-prd.md:250`):
  - the self-transfer "carrying the chain's `initial_total_network_currency`" becomes "whose amount defines the chain's `initial_total_network_currency`" (D2);
  - one sentence names the exact shape and that it is a Tier 1 check.
- **PRD FR9 Tier 1** (`:166`):
  - add the genesis-shape check;
  - add its converse: a registration of `new_node_id == 0` at `sequence != 0` is exact evidence;
  - add the seq-0 creator signature, judged at intake (D3).
  - Cross-reference the converse from FR69 check (i) (`:285`) and from FR6's registration monotonicity, without duplicating it.
- **PRD FR54 exceptions:** D5 changes no text, because the transaction signatures were never in the exceptions list.
- **Same change:** the FR index digest (`moonblokz-blockchain-prd-fr-index.md:93`) and the architecture §3.6 boot-modes line (`:436` join row). Provenance notes in the PRD.
- **Decision register:** DEC-269 (D1 + D2), DEC-270 (D3), DEC-271 (D5); D4 story-only. DEC-040 → `in force · done (6.10)`.
- Follow `moonblokz-info/AGENTS.md` (one authoritative home per fact, register row format, post-change validation reported in the PR, not in the KB).

**AC8 — Gates.**
- Per scheme `S` ∈ {`schnorr`, `bls-min-sig`, `bls-min-pk`}, in `moonblokz-blockchain`, run under `bash -c` (zsh does not word-split):
  - `cargo test --lib --no-default-features --features S,block-size-2016`;
  - `cargo clippy --all-targets --no-default-features --features S,block-size-2016 -- -D warnings`.
- `cargo fmt --check`.
- `cargo +nightly miri test init_` in `moonblokz-blockchain`.
- **Footprint**, `python3 tools/footprint/footprint.py --scheme S` for the three schemes, in the same path as Task 1:
  - static RAM equal;
  - flash grows by the predicate only (expected a few hundred bytes);
  - no stack root grows by more than the shape predicate's frame. `process_genesis` (the Core 1 peak) must not grow. Its path is unchanged.
  - Save as `story-6-10-review.footprint.json` at the workspace root.

## Decisions

**§0.1 (DEC-139) checks for all five:**
- **Ratified principles touched:**
  - DEC-040 (exceptions only on sequence + content);
  - DEC-029 (own genesis skips Tier 1);
  - DEC-019 (a block that fails is never stored: validate before the write);
  - DEC-079 (the currency is a genesis input, not configuration);
  - DEC-157 (a verified signature is marked, never re-verified);
  - the Tier-1-owned intrinsic-invariant pattern (memory 2026-07-29).
- **Incremental mechanism:** none replaced.
- **New state:** none. No option adds a field, a flag or an init parameter. D3 uses the existing `signature_verified` mark.

**D1 — Where the content half of the conjunction lives (RATIFIED (a), Project Lead, 2026-11-19; DEC-269 with D2).**

Story 5.9 left the check out of Tier 1 because "the content half is candidate-relative" (`staged_validation.rs:303-315`, `deferred-work.md:23`). That holds for block #1, whose content is compared with the configuration the candidate commits to. It does not hold for block #0: every fact of its fixed description is in its own bytes plus the anchor (D2 removes the only external value, the amount).
- **(a) Recommended: Tier 1 owns block #0's shape;** the downstream `seq == 0` keys stay and become exact by invariant.
  - DEC-019: the forged block is refused before the write, so it never takes the anchor slot, is never persisted, and is never resurrected at restart (`restart.rs:354` "first by index wins").
  - One predicate, evaluated once per received seq-0 block, which is a join-time-only event.
  - Matches the pattern where the intrinsic invariants are Tier-1-owned and the pass does not re-check them.
  - Epic AC3 ("the same predicate") holds: the downstream keys read the same fact through the invariant.
- **(b)** A shared `is_genesis_zero(view, anchor)` evaluated at every one of the ~20 sites in the pass and the inverses.
  - Duplicate logic and a per-block cost in the pass.
  - A forged seq-0 block still anchors in Collecting until the pass condemns it (FR5). Until then the real genesis is locked out by `DuplicateGenesis`.
  - Rejected.
- Block #1 stays a pass-side fact (D4).

**D2 — What "the fixed genesis-#0 shape" is (RATIFIED (a) + sequence binding, Project Lead, 2026-11-19; DEC-269 with D1).**

FR54 says the block #0 description is "a node #0 registration … plus a node #0 self-transfer carrying the chain's `initial_total_network_currency`".
- **A joining node knows no such value.** It is not chain configuration (configuration spec §4.4 `:206`, DEC-079). It is not an init parameter (`init` takes `local_node_id`, `node_zero_public_key`, `prng_seed`; `genesis.rs:104-111`). It exists only as `process_genesis`'s argument and inside block #0.
- So the amount *defines* the currency and cannot be *compared*.
- **(a) Recommended: the exact shape `process_genesis` writes** (`genesis.rs:386-430`), with the amount free:
  - header: `previous_hash` = 32 zero bytes, `creator == 0`, `mined_amount == 0`, `first_voted_node == 0`, `consumed_votes == 0`, `consumed_votes_from_first_voted_node == 0`, `payload_type == PAYLOAD_TYPE_TRANSACTION`;
  - payload: exactly 2 transactions, in this order:
    1. a registration with `vote == 0`, `initializer == 0`, `new_node_id == 0`, `registration_price == 0`, `fee == 0` (the `new_public_key == anchor` and the proof of possession are already Tier 1, FR69 (i));
    2. a node transfer with `vote == 0`, `anchor_sequence == 0`, `initializer == 0`, `receiver == 0`, `fee == 0`, `comment == 0`, and any `amount`.
  - **Why the order and the zero fees:**
    - The mint is order-fragile today (`deferred-work.md:182`, `:216`): the self-transfer credits only if node #0 is already seeded, which is true only if the registration comes first.
    - Pinning the order makes the existing generic step mint exactly `amount`, so no new "explicit mint" code is needed. This closes both deferred items.
    - Zero fees: FR54 (e) credits no fee at genesis, so a non-zero fee would vanish.
    - `mined_amount == 0`: FR36 ignores it at seq 0, so a non-zero value would be unvalidated header content.
  - PRD edit: "whose amount defines the chain's `initial_total_network_currency`".
  - **Sequence binding, both directions (Project Lead addition, 2026-11-19).** The fixed description names the sequences: block #0 is the genesis only at `sequence == 0`, block #1 only at `sequence == 1`. The binding also holds in reverse, wherever the content is genesis-only:
    - At sequence 0 only the #0 shape is valid (above).
    - The #0 content outside sequence 0, that is, a registration of `new_node_id == 0` at `sequence != 0`, is exact evidence at Tier 1 (`GenesisShape`). DEC-086 says self-registration exists only at genesis, and FR6's monotone watermark makes id 0 unreachable after genesis. The check costs one compare per registration and needs no state.
    - #1's content (a node #0 chain-config block) is not genesis-only: FR49 replays it at later sequences. So its binding is one-way: the FR36 exception keys on `seq == 1` and chain-config (D4).
- **(b) PRD-minimal:** require only that a node #0 registration and a node #0 self-transfer are present, in any order, and allow other transactions and fees.
  - Every other transaction in a seq-0 block would then need its own rule: "ordinary rules" do not exist for it, because seq 0 has no parent.
  - The order-fragile mint stays.
  - Rejected.
- **(c)** Make the currency an init parameter or chain configuration so the amount can be compared.
  - New state, and it contradicts DEC-079.
  - Rejected.

**D3 — The creator signature of a received block #0 (RATIFIED (a), Project Lead, 2026-11-19; DEC-270).**

Today Tier 1 does not verify a creator signature outside Ready (`admission.rs:122`). The pass verifies block #0 later, against the anchor. Without D3, anyone can build a shape-valid block #0, because the anchor key is public. In Collecting it takes the anchor slot (`admission.rs:241-250`, `:344`) and the real genesis gets `DuplicateGenesis` (`:98`) until the FR3 pass condemns the forgery.
- **(a) Recommended: verify it in `tier1_admit`, after the single-genesis guard,** for a seq-0 block while `active_chain_head_idx == NONE_REF`, in every phase, and mark the entry `signature_verified` (DEC-157).
  - On the honest path this costs nothing: the verification moves from the pass to intake, and the mark stops the pass from repeating it.
  - After the guard, so a seq-0 block arriving once an anchor exists is refused by the guard before any crypto. This matters because one BLS verification takes 11.7–12.7 s on the RP2040 (system-constraints §2.1).
  - Not in `tier1_gate`: that runs before the guard (`admission.rs:75` vs `:98`).
- **(b)** Leave it to the pass (status quo). The lock-out above stays until FR5 deletes the forgery, and repeats for every forged copy.

**D4 — Block #1's predicate (RATIFIED (a), Project Lead, 2026-11-19; story-only).**
- **(a) Recommended: `seq == 1 && payload_type == PAYLOAD_TYPE_CHAIN_CONFIG` keys the FR36 exemption** (the only seq-1 exception in code). The content match is already exact for every config block (AC5). This is the PRD's literal rule: a non-matching seq-1 block gets the ordinary rules.
- **(b)** Tier 1 refuses every seq-1 block that is not a chain-config block.
  - Stricter than FR54 ("validated under standard rules"), with no attack it closes: only node #0 can be the creator at seq 1, since it is the only registered node.
  - It would also break about 64 test uses of the seq-1 fixtures (`fixtures.rs:257-304`), and those fixtures are config blocks anyway.
  - Rejected.

**D5 — Transaction signatures inside block #0 (RATIFIED (a), Project Lead, 2026-11-19; DEC-271).**

Today the pass skips both block #0 transaction signatures (`step.rs:440`, `:505-522`). FR54's exceptions list is exhaustive and does not waive them.
- **(a) Recommended: verify them** (AC4).
  - `verify_tx_signature` resolves signer 0 to the anchor, the FR69 rule `verify_block_creator_signature` already follows. The code gets simpler: two `is_genesis_zero` conditions go.
  - Cost: two verifications per join, once per node, inside a pass that takes 8–36 minutes. That is 0.42 s with Schnorr, about 24 s with BLS (system-constraints §2.1).
- **(b)** Add exception (j) to FR54: "block #0's transaction signatures are covered by its creator signature against the anchor" (same key, same bytes). This would be a PRD change justified by local simplicity, which §0.1 rule 1 argues against.

## Tasks / Subtasks

- [x] **Task 1 — Baseline (AC8).** Work on branch `story-6-10-genesis-shape` off `main` in `moonblokz-blockchain` and `moonblokz-info`. Record the three-scheme footprint at `b47f7fd` in the workspace path. Run the full test count per scheme (no `-q`).
- [x] **Task 2 — KB ratification PR first (AC7).** `moonblokz-info`: DEC-269..271 rows, the FR54 / FR9 Tier 1 text, the FR index digest, architecture §3.6, operating model I-41 / I-26 with status "6.10" (flipped to "built" by the code PR's KB commit). Same practice as 6.7: the KB PR opens first.
- [x] **Task 3 — Canonical received-genesis builder (AC1, AC6).**
  - Extract the block #0 and block #1 assembly of `process_genesis` (`genesis.rs:386-457`) into `pub(super)` free functions in `api/genesis.rs`, used by `process_genesis` (its production consumer, §0) and by `api/tests/fixtures.rs`.
  - No public API and no behaviour change. `process_genesis`'s stack must not grow, so keep the buffers in its frame.
  - Add a fixture that returns the canonical #0 / #1 signed with the test anchor key (`[1u8; PRIVATE_KEY_SIZE]`, the one `node_transfer_block` uses).
- [x] **Task 4 — Shape predicate at Tier 1 (AC1, AC2).**
  - In `staged_validation.rs`: `fn genesis_zero_shape(block, anchor) -> bool`, `#[inline(never)]` only if the footprint run shows a stack-root growth, and the new variant `Tier1Failure::GenesisShape`.
  - Call it from `tier1_gate` when `block.sequence() == 0`, before the payload match.
  - Converse binding: in `tier1_transaction_block`'s registration arm, `reg.new_node_id() == NODE_ZERO_ID && !is_genesis_block_zero` → `GenesisShape`. Place it before the FR69 (i) key check. At seq 0 the shape predicate has already pinned the registration.
  - With the shape in place, the `is_genesis_block_zero` waivers in `tier1_transaction_block` and `check_no_self_vote` stay as they are.
  - Rewrite the stale comments (AC2).
- [x] **Task 5 — Intake signature for block #0 (AC3).** In `tier1_admit`, after the guard at `admission.rs:98`, verify and set `signature_verified`. Keep the existing Ready-path verdict unchanged for every other block.
- [x] **Task 6 — Pass changes (AC2, AC4, AC5).**
  - `step.rs:164`: drop `&& !is_genesis_zero`.
  - `verify_tx_signature`: signer 0 → anchor.
  - Remove the `!is_genesis_zero` gates on the two signature checks only. Keep the vote-target check gated as today: `vote == 0` is always valid anyway.
  - `step.rs:122`: `is_genesis` becomes `is_genesis_zero || (seq == 1 && payload_type == CHAIN_CONFIG)`.
  - `step.rs:382` and `switch.rs:605`: the same predicate replaces `seq > 1`. Use one small helper shared by the three sites, so forward and inverse cannot drift.
- [x] **Task 7 — Migrate the fake-genesis fixtures (AC6).**
  - 45 call sites use `node_transfer_block(0, …)` as block #0: acquisition 17, restart 11, chain_config 8, admission 5, window 2, forward 1, staged_validation 1. Every one now fails `GenesisShape`.
  - Replace each with the canonical #0 from Task 3, or, where a test exercises a non-genesis rule at seq 0, rewrite the test to expect `GenesisShape`.
  - Preserve each test's intent. Never weaken an assertion to make it pass. List every rewritten test in the Completion Notes.
- [x] **Task 8 — New tests (AC6).**
- [x] **Task 9 — Gates and footprint (AC8);** KB status flip (I-41 / I-26 built, DEC rows done); draft PRs against `main` (never stacked), bodies with gates, footprint table and touched repos.

### Review Findings

Code review 2026-11-20: three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor). 0 decision-needed, 12 patch, 2 defer, 10 dismissed.

- [x] [Review][Patch] **The single-genesis guard runs after `tier1_gate`, so a block #0 refused by the guard still pays the proof-of-possession check (blind + edge + auditor).**
  - The guard needs no Tier 1 result. Move it ahead of `tier1_gate`. Then a block #0 arriving once an anchor is held costs no verification at all, which is what DEC-270, the PRD FR9 text and the test claim.
  - Test: a sequence-0 block that would also fail Tier 1 gets `DuplicateGenesis`.
  - [`moonblokz-blockchain/src/api/admission.rs` `tier1_admit`]
- [x] [Review][Patch] **The shape test does not isolate `consumed_votes`, and two compares in the predicate are dead (blind + edge + auditor).**
  - The `ConsumedVotes` mutation also sets `first_voted_node`, so deleting the `consumed_votes() == 0` clause fails no test.
  - `consumed_votes_from_first_voted_node() == 0` is already forced by `VoteHeaderForm`, which runs first.
  - `payload.count() == 2` is redundant: a mismatching count is `MalformedPayload` in the same gate.
  - Mutate `consumed_votes` alone. Drop the two dead compares and the `ConsumedVotesFromFirst` mutation.
  - [`moonblokz-blockchain/src/staged_validation.rs` `is_genesis_zero_shape`, tests]
- [x] [Review][Patch] **The chain-switch inverse for a sequence-1 transaction block is untested (edge).** Reverting `switch.rs` to `sequence() > 1` passes the suite. Pin it in the undo test. [`moonblokz-blockchain/src/api/switch.rs` `undo_committed_block`; `api/tests/switch.rs`]
- [x] [Review][Patch] **The registration arm now holds two copies of the transaction-signature check (auditor; no-duplicate-logic rule).** Merge them into one check guarded by `is_genesis_zero || debits`, keeping the order watermark → vote target → signature → balance. [`moonblokz-blockchain/src/api/step.rs` `apply_transaction`]
- [x] [Review][Patch] **The counter assertions can pass vacuously (blind).**
  - Assert that admitting the first block #0 bumps `BLOCK_SIGNATURE_VERIFICATIONS` by one.
  - In the forged-then-real test, assert that the FR3 pass does not verify block #0 again.
  - [`moonblokz-blockchain/src/api/tests/admission.rs`]
- [x] [Review][Patch] **The `process_genesis` shape test claims "a joining node admits it" but calls only `tier1_gate` (blind).** Admit both blocks through `tier1_admit` on a fresh joiner. [`moonblokz-blockchain/src/api/tests/genesis.rs`]
- [x] [Review][Patch] **Naming (blind).**
  - `genesis_signature_verified` is true before the verification. Rename it `is_block_zero`.
  - The `staged_validation` test helper shares the `genesis_zero_block` name with the api fixture. Rename it `mutated_genesis_zero_block`.
  - [`admission.rs`, `staged_validation.rs` tests]
- [x] [Review][Patch] **PRD gaps (auditor + blind).**
  - AC7's cross-reference from FR6's registration monotonicity is missing.
  - The FR9 parenthetical "evaluable from block bytes alone" also covers the intake signature, which depends on node state.
  - FR54 says "the block #1 exceptions need … the chain-config content", while DEC-269 and the code key FR36 on a chain-config payload and judge the content in the per-block step.
  - [`moonblokz-info/moonblokz-blockchain-prd.md` FR6, FR9, FR54]
- [x] [Review][Patch] **The operating model misses the D3, D4 and D5 behaviour changes (auditor + blind).**
  - I-05 (intake creator signature of block #0 in every phase).
  - I-16 (block #1 is FR36-exempt only as a chain-config block).
  - I-21 (block #0 transaction signatures).
  - §3 Tier 1 check list.
  - I-41 should point to FR54 rather than restate the shape, and should name the pass-side transaction signatures.
  - [`moonblokz-info/moonblokz-blockchain-operating-model.md`]
- [x] [Review][Patch] **The architecture §3.6 paragraph restates the shape imprecisely ("zero header fields") (blind + auditor).** Point to PRD FR54 instead. [`moonblokz-info/moonblokz-blockchain-architecture.md` §3.6]
- [x] [Review][Patch] **DEC-040 status vocabulary (auditor).** It is a standing rule: `in force · done (6.10; DEC-269..271)`, as AC7 asked. [`moonblokz-info/moonblokz-decision-register.md`]
- [x] [Review][Patch] **The Dev Agent Record omits two facts (auditor).**
  - The FR54 "every other invariant" list gained block #0's transaction signatures, a clarification that AC7 said D5 would not need.
  - `process_genesis` now verifies block #0's two transaction signatures on node #0 too: one-off, about 0.42 s Schnorr, about 24 s BLS.
  - Report both, and add them to the PR #41 body.
- [x] [Review][Defer] **A forged block #0 is refused and never stored, so its replays are not deduplicated (edge + blind).** While no anchor is held, each copy costs the proof-of-possession check plus the creator signature (about 25 s with BLS), with no limit. This is the accepted price of DEC-270, which refuses before storing and so avoids the lock-out, and it belongs to the same class as AR-026: junk behind correct cheap fields costs a verification. Deferred: radio-side rate limiting or a refused-hash memory is a cross-cutting question, not 6.10's.
- [x] [Review][Defer] **"No anchor is held" is really "no active head" (blind).** A node that joined mid-chain, window-anchored and never holding block #0, refuses an honest block #0 as `DuplicateGenesis` (exact evidence). Deferred, pre-existing: the guard's semantics are from Story 5.1, and 6.10 only reused them.

## What does not exist (do not assume it)

- **No `api.rs`.** The epic scope's "FR3 pass genesis branches in `api.rs`" means `api/step.rs` (`derive_block`, `apply_transaction`, `apply_complex`, `commit_block`, `invert_*`) and `api/switch.rs` (Story 6.18).
- **No initial-currency value outside block #0:** not in `init`, not in `ChainConfigTrait` / `ActiveConfig`, not in storage (D2).
- **No builder function for genesis blocks.** `process_genesis` assembles them inline (Task 3 extracts one).
- **No Tier 1 creator-signature check outside Ready** (`admission.rs:122`). D3 adds exactly one, for seq 0.
- **No seq-1 rule in Tier 1,** and none is added (D4).
- **No `mined_amount` validation against FR36 anywhere** (FR36(c) is Epic 9). D2 pins it to 0 for block #0 only; do not add it for other blocks.

## Dev Notes

### Why the conjunction reduces to one Tier 1 predicate

- FR54's conjunction is "sequence 0 **and** the fixed content". With D2, every content fact is in the block bytes plus the anchor.
- `tier1_gate` already receives both. Every block in the tree came through `tier1_admit`; restart re-reads only slots `tier1_admit` wrote (`restart.rs:286-290`, "No Tier-1 re-run").
- Together these guarantee: block in tree ∧ `seq == 0` ⇒ shape. So the existing sequence keys are the conjunction.
- `process_genesis` skips Tier 1 (DEC-029), but its block #0 has the shape by construction. Task 3's shared builder makes that a single source of truth, and the AC1 test pins it.
- **Pre-6.10 durable slots** could in principle hold a shape-less seq-0 block. No deployed device runs the blockchain: the node firmware does not instantiate it until Story 12.1. So no migration is needed. Say so in the PR risk notes (AGENTS.md: protocol change → compatibility note).

### Code map (at `b47f7fd`)

- **Tier 1:**
  - `staged_validation.rs`: `tier1_gate` `:275-345`, the stale deferral comment `:303-315`;
  - `tier1_transaction_block` `:367-430`, FR69 (i) `:396`, PoP `:404`;
  - `check_no_self_vote` `:588-603`;
  - `Tier1Failure` `:104`;
  - tests: `tier1_block_zero_waives_self_vote_and_anchor` `:1081`, `tier1_rejects_node_zero_registration_key_mismatch` `:1184`, chain-config content-signature tests `:892-964`.
- **Admission:** `api/admission.rs`:
  - `tier1_admit` `:67`, gate call `:75`, single-genesis guard `:98` (stale authenticity note `:84-97`);
  - Ready signature verdict `:122-148`;
  - genesis anchoring `:241`, `:250`, `:344`.
- **Pass:** `api/step.rs`:
  - fees `:16`;
  - `derive_block` `:115`, `is_genesis` `:121-122`, creator signature `:153-167`, config arm `:296-299`, FR36 overflow `:347`;
  - `commit_block` credit `:382`;
  - `apply_transaction` `:410-560` (transfer `:422-476`, registration `:477-560`);
  - `apply_complex` `:587`;
  - inverses `:701-760`;
  - `verify_block_creator_signature` `:826`, `verify_tx_signature` `:891`.
- **Inverse:** `api/switch.rs:605` (FR36 credit undo).
- **Genesis:** `api/genesis.rs`: `init` `:104`, `process_genesis` `:328` (block #0 `:386-430`, block #1 `:433-457`, own-block validation `:490-503`).
- **Restart:** `api/restart.rs:286-290` (no Tier 1 re-run), `:354` (first seq-0 by slot).
- **Fixtures:** `api/tests/fixtures.rs`: `node_transfer_block` `:29`; seq-1 config blocks `:257-304`; `ready_genesis` `:704`.
- **Joiner test:** `api/tests/forward.rs:417` (the joiner receives the real #0 / #1).

### Memory and binary size (system-constraints §0)

- **RAM:** no static change. No new field.
- **Flash:** one predicate of about 20 field compares, one enum variant, one call in `tier1_admit`. Two conditions are removed in the pass.
- **Stack:** the predicate reads views in place and needs no buffer. D3's verification runs in `verify_block_creator_signature`'s own `#[inline(never)]` frame (the 2 KB preimage), the same frame the Ready path uses.
- **Runtime:** see D3 / D5. Nothing changes per block after genesis.

### Pitfalls

- Re-sign every mutated test block (`build_signed`), or the test proves the signature check, not the shape.
- `tier1_gate` runs before the single-genesis guard. Do not move the crypto of D3 into it.
- `step.rs:382` / `switch.rs:605` must use the same predicate as `:347`. A forward/inverse mismatch breaks the chain-switch walk silently (the 6.3 inverse tests catch it; run them all).
- `check_vote_target(0)` is always valid (FR37), so the vote-target check at seq 0 may stay gated. Change only the signature conditions.
- Run three-scheme loops under `bash -c`. Parse test counts without `-q`.
- Do not touch `check_no_self_vote`'s permanent node #0 self-vote exception. DEC-190 limits it to "while node #0 is the only node", and that is Story 7.3's (register: "in force · 7.3"). Report it, do not fix it.

### Divergences found (report, do not resolve silently)

- `epics.md:1649` scope cites `api.rs` (stale since 6.18). Corrected in `epics.md` at create-story (Reconciliation note).
- **PRD FR54's amount wording** ("carrying the chain's `initial_total_network_currency`") cannot be checked by a joiner (D2). The PRD edit is in AC7.
- **FR54 says #1 matches "the durable-locked configuration".** A Collecting joiner has only a tentative one. In code the config arm compares with the held content (durable or tentative), and the lock-time cleanup re-judges (`chain_config.rs:320`). D4 keeps that; no PRD change.
- `step.rs:440`, `:505-522` skip block #0's transaction signatures against FR54's exhaustive list (D5).
- `step.rs:502` skips the node-count cap at seq 0. Harmless (`new_node_id == 0 < max_node_count`), so it stays.
- `check_no_self_vote` (`staged_validation.rs:596`) vs DEC-190: owner 7.3, out of scope.
- `deferred-work.md:182`, `:216` (order-fragile mint) are closed by D2 (a). Mark them in `deferred-work.md` with "closed by 6.10 (D2)".

### Out of scope

- FR53 sequence wrap-around (post-MVP; FR54's conjunction is forward-compatible).
- The DEC-190 self-vote scope (7.3).
- FR36(c) `mined_amount` validation for ordinary blocks (Epic 9).
- Any restart-time Tier 1 re-run.

### Project Structure Notes

- **Commits:** `feat(blockchain): …` / `test(blockchain): …` / `refactor(blockchain): …` (Task 3) / `docs(…): …`. Each carries a "Story 6.10 (ACn)." trailer and the Co-Authored-By line.
- **Branch:** `story-6-10-genesis-shape` in `moonblokz-blockchain` and `moonblokz-info`. Every PR goes against `main`, not stacked.

### References

- `_bmad-output/planning-artifacts/epics.md` Story 6.10 `:1627-1649`; Epic 6 header `:1038`.
- `moonblokz-info/moonblokz-blockchain-prd.md`: FR54 `:250`, FR69 `:285`, FR9 Tier 1 `:166`, FR36 `:222`, FR3 `:160`.
- `moonblokz-info/moonblokz-blockchain-operating-model.md` §5.8 `:185-191` (I-39..I-41), I-26 `:151`, I-20 `:138`.
- `moonblokz-info/moonblokz-decision-register.md`: DEC-040 `:52`, DEC-017 `:29` (superseded), DEC-029 `:41`, DEC-079 `:205`, DEC-190 `:231`.
- `moonblokz-info/moonblokz-configuration-specification.md` §4.4 `:206-207`.
- `moonblokz-info/moonblokz-system-constraints.md` §0, §0.1, §2.1.
- `_bmad-output/implementation-artifacts/deferred-work.md` `:23`, `:182`, `:216`, `:347` (D4 → 6.10).

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), dev-story 2026-11-19.

### Debug Log References

- The baseline test run was stopped after the footprint: its compile would have raced the source edits. The baseline count, 523 per scheme, is the one recorded by Stories 6.9 and 6.18. The footprint baseline, at `b47f7fd`, is the "before" side of `story-6-10-review.footprint.json`.
- The first gate run failed `fmt --check` and clippy (`borrow_deref_ref`, 2× in the new test). Both were fixed, and clippy and tests were re-run under the three schemes.

### Implementation Plan

- **Tier 1** (`staged_validation.rs`): `is_genesis_zero_shape`, called from `tier1_gate` for every sequence-0 block. The converse check sits in `tier1_transaction_block`'s registration arm.
- **Intake** (`api/admission.rs` `tier1_admit`): after the single-genesis guard, verify block #0's creator signature, and fold the result into `signature_verified`.
- **Pass** (`api/step.rs`):
  - `is_fr36_exempt` is shared with `api/switch.rs`;
  - `verify_tx_signature` resolves signer 0 to the anchor;
  - the transfer-signature check runs for any seeded initializer;
  - a block #0 registration-signature check is added;
  - the `!is_genesis_zero` guard on the `UnseededActor` arm is dropped.
- **Builder:** `api/genesis.rs` `genesis_block_zero`, a free `pub(super)` function shared by `process_genesis` and the test fixtures.

### Completion Notes List

- **AC1–AC5:** implemented as specified; D1–D5 (a) as ratified, with D2's sequence binding in both directions.
- **AC6 tests** (533 per scheme, was 523):
  - Tier 1 (`staged_validation.rs`): any amount passes; 20 single-field deviations each fail with `GenesisShape`; a sequence-0 chain-config block fails; the converse at sequence 5 (id 0 fails, id 1 passes); the FR69 (i) key mismatch is reached inside a shape-valid block #0.
  - Intake (`api/tests/admission.rs`): a non-zero `previous_hash` is refused and nothing is stored; a forged block #0 is refused with `CreatorSignatureInvalid`, and the real one is admitted and marked; a guard-refused block #0 costs zero verifications (new `cfg(test)` seam `BLOCK_SIGNATURE_VERIFICATIONS`).
  - Pass (`api/tests/acquisition.rs`): a sequence-1 transaction block gets the FR36 credit (balance 1 005); a sequence-1 config of other content gets `ChainConfigMismatch`; a bad transfer signature and a bad registration signature in block #0 each get `TransactionSignatureInvalid`.
  - Genesis (`api/tests/genesis.rs`): `process_genesis`'s blocks #0 and #1 pass `tier1_gate`.
- **Mutation check:** with backup and byte-compared restore, reverting each of D4, D3, D5 (registration) and the converse binding fails exactly its new test.
- **Rewritten tests (Task 7):**
  - 44 `node_transfer_block(0, …)` call sites in `api/tests/` now use `genesis_zero_block(amount)`. Distinct amounts keep the hashes distinct where a test needs two blocks #0: admission `single_genesis_guard_rejects_second_seq0` and `lifecycle_surface_is_now_independent`, restart `fr59_restart_admits_at_most_one_genesis`. All pass with their assertions unchanged.
  - `staged_validation` `tier1_block_zero_waives_self_vote_and_anchor` now uses the canonical block #0, and also asserts that the old bare-transfer form is `GenesisShape`.
  - `tier1_accepts_valid_registration` registers id 6 instead of 0: id 0 outside block #0 is now evidence.
  - `tier1_rejects_node_zero_registration_key_mismatch` is built on a shape-valid block #0.
  - `acquisition` `fr6_rejects_wrong_block_creator_signature` keeps its intent (the pass condemns a bad creator signature) on block #2. Block #0 is judged at intake now.
- **Deviations from the story text (report):**
  - Task 3 extracted the block #0 builder only. Block #1 has no shape predicate, so a shared #1 builder would have had no consumer besides `process_genesis` (§0). The tests keep `chain_config_anchor_block`.
  - D5's "the code gets simpler" was half true: the transfer path lost a condition, but block #0's registration needs one added check, because node #0 is not seeded before its own registration.
  - `step.rs:164`'s `!is_genesis_zero` was removed as specified. The `is_genesis_zero` local in `derive_block` went with it; `apply_transaction` and the other helpers keep theirs.
- **Footprint** (`story-6-10-review.footprint.json`):
  - flash +584 / +480 / +576 B (schnorr / bls-min-sig / bls-min-pk);
  - static RAM equal;
  - every stack root equal, except `process_genesis`, which fell by 2 240 / 2 224 / 2 264 B: the builder now has its own frame;
  - budget margins equal (4 373 / 101 / 21 B).
- **Gates:** tests 533 × 3, clippy `-D warnings` × 3, `fmt --check`, Miri `init_` 6/6.
- **KB** (`moonblokz-info` PR #86):
  - ratification commit: DEC-269..271, PRD FR54 / FR9 / FR69 + Provenance, FR index, ARCH §3.6, operating model;
  - built flip: I-26 → `built (5.4, 6.10)`, I-41 → `built (1.4, 5.1, 6.10)`, DEC-040 and DEC-269..271 → `done (6.10)`.
- **`deferred-work.md`:** `:23`, `:182`, `:216` marked "Resolved by 6.10".
- **PRs (draft, against `main`):** `moonblokz-blockchain` #41, `moonblokz-info` #86.
- **Not reported at dev-story (added at code review):**
  - The PRD FR54 "every other invariant … shall be enforced" list gained block #0's two transaction signatures (DEC-271). AC7 said D5 would change no text; this is a clarification.
  - `process_genesis` also verifies block #0's two transaction signatures on node #0. `signatures_accepted` is unset on the empty tree, so this is a one-off cost at genesis: about 0.42 s with Schnorr, about 24 s with BLS.
- **Code review 2026-11-20, 12 patches applied:**
  - **Guard order.** The single-genesis guard now runs before `tier1_gate`, so a block #0 refused as a duplicate costs no verification, the proof of possession included. Test: a bare sequence-0 transfer gets `DuplicateGenesis`, not `GenesisShape`.
  - **Shape predicate.**
    - Dropped the dead `consumed_votes_from_first_voted_node` compare and the redundant `count() == 2`.
    - `consumed_votes` is now mutated alone (19 mutations).
    - The test helper is renamed `mutated_genesis_zero_block`.
  - **Registration arm.** One signature check, guarded by `debits || is_genesis_zero`; the order is unchanged.
  - **FR36 test.** It now goes Ready through `receive_block` and undoes #2 and then #1, which pins the chain-switch inverse.
  - **Counter assertions.**
    - The first block #0 costs exactly one verification.
    - The forged-then-real test shows that the pass verifies only block #1.
  - **`process_genesis` test.** It also admits both blocks through `tier1_admit` on a fresh joiner.
  - **Renames.** `genesis_signature_verified` → `is_block_zero`.
  - **KB.**
    - PRD: the FR6 cross-reference, the FR9 genesis-check wording, and FR54 block #1's one exception.
    - Operating model: I-05, I-16, I-21 and I-41, and the §4.2 Tier 1 list.
    - Architecture §3.6 now points to FR54.
    - DEC-040 → `in force · done (6.10; DEC-269..271)`; the DEC-270 ordering text is updated.
  - **Mutation checks.** The switch-inverse revert and the `consumed_votes` clause deletion now each fail their test.

### File List

- `moonblokz-blockchain/src/staged_validation.rs`
- `moonblokz-blockchain/src/approval.rs`
- `moonblokz-blockchain/src/api/admission.rs`
- `moonblokz-blockchain/src/api/genesis.rs`
- `moonblokz-blockchain/src/api/mod.rs`
- `moonblokz-blockchain/src/api/step.rs`
- `moonblokz-blockchain/src/api/switch.rs`
- `moonblokz-blockchain/src/api/tests/acquisition.rs`
- `moonblokz-blockchain/src/api/tests/admission.rs`
- `moonblokz-blockchain/src/api/tests/chain_config.rs`
- `moonblokz-blockchain/src/api/tests/fixtures.rs`
- `moonblokz-blockchain/src/api/tests/forward.rs`
- `moonblokz-blockchain/src/api/tests/genesis.rs`
- `moonblokz-blockchain/src/api/tests/mod.rs`
- `moonblokz-blockchain/src/api/tests/restart.rs`
- `moonblokz-blockchain/src/api/tests/window.rs`
- `moonblokz-info/moonblokz-blockchain-prd.md`
- `moonblokz-info/moonblokz-blockchain-prd-fr-index.md`
- `moonblokz-info/moonblokz-blockchain-architecture.md`
- `moonblokz-info/moonblokz-blockchain-operating-model.md`
- `moonblokz-info/moonblokz-decision-register.md`
- `_bmad-output/implementation-artifacts/deferred-work.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `story-6-10-review.footprint.json` (workspace root)

## Change Log

- 2026-11-19: Story created (create-story); D1–D5 proposed.
- 2026-11-19: D1 (a) ratified by the Project Lead. D2 (a) ratified with a Project Lead addition: the sequences 0 and 1 are bound to the two blocks in both directions. A node #0 registration at `sequence != 0` is Tier 1 exact evidence; block #1's binding is one-way, since FR49 replays configuration. AC1, AC6, AC7 and Task 4 updated.
- 2026-11-19: D3 (a), D4 (a), D5 (a) ratified by the Project Lead. All decisions ratified; ready for dev-story.
- 2026-11-19: dev-story: Tier 1 genesis shape + converse binding, intake signature for block #0, block #0 transaction signatures, FR36 sequence-1 predicate, shared block #0 builder; 44 fixtures migrated, 10 tests added; gates green under three schemes; KB PR #86, blockchain PR #41 (draft). Status → review.
- 2026-11-20: code review: 12 patches applied, 2 deferred (`deferred-work.md`), 10 dismissed.
