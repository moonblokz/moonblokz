# Story 7.8: Deferred-First FR33 Capacity Eviction (FR33, FR31, FR30; DEC-383)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **The rule is RATIFIED (Project Lead, 2026-11-29; registered as DEC-383 at Task 0). D1 RATIFIED (a) → DEC-394; D2 RATIFIED (a) → folded into DEC-383 with its two consequences (Project Lead, 2026-11-30). All decisions settled.** Dev-story starts with Task 0, the KB PR. Register numbers: the rule is **DEC-383** (reserved since the 7.5 merge), D1 is **DEC-394**; the next free number is **DEC-395**, the next open item **O-050**. Verified 2026-11-30: the register's highest numbers are DEC-393 and O-049, and DEC-383 is not yet in it.
>
> **Baselines (2026-11-30, `main`, all 7.6 PRs merged, branches deleted):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-mempool` | `b69f8fd` | the change |
> | `moonblokz-blockchain` | `96399b9` | tests only (two updated, one new) |
> | `moonblokz-info` | `40f6b7e` | Task 0 KB PR |
> | `moonblokz-node-runtime` | `7d4ce4d` | build gate only |
> | `moonblokz-node-rp2040` | `d9128ba` | footprint run only |
>
> Footprint: the 7.6 code review moved the `bls-min-sig` peak (+408 B, the re-entry path), so the 7.6 margins in sprint-status are stale. Re-measure `main` first, from the same checkout path (memory: footprint same-path compare).

## Story

As a blockchain-module developer,
I want the mempool's FR33 capacity eviction to take non-own Deferred entries first and never let a Deferred arrival displace an ordinary entry,
so that free, unverifiable junk cannot crowd verified, includable transactions out of the bounded mempool, while the node's own transactions stay protected and eviction stays randomized across nodes.

## Context

**Why (the analysis the Project Lead ratified, epics.md Story 7.8).**
- Entry to the Deferred class is free. A transaction from a not-yet-seeded initializer, or one spending an output that does not exist, has no key to verify. It is admitted Deferred and unverified (DEC-350; DEC-353's junk class), is never included and never pays a fee.
- Under today's uniform non-own draw such junk displaces verified, includable entries in proportion to its share. A cheap flood can keep the 128-slot pool mostly junk.
- Deferred-first confines junk to displacing other Deferred entries. Ordinary entries are the ones the consumer surfaces read (FR45, FR13, FR43), so scarce room goes to them first.
- Accepted cost: honest Deferred entries go first under pressure:
  - a future anchor;
  - a balance short of its debit;
  - a vote target not yet registered;
  - a switch's re-added transactions (DEC-309).

  They are also refused on arrival when only ordinary entries remain. During a switch, re-added transactions no longer displace surviving ordinary entries.

**What the source has today (`main` above).**
- `moonblokz-mempool/src/lib.rs`:
  - `try_add(tx, transaction_fee, is_deferred, is_verified, is_scan_pending)` already receives the Deferred marker. It carries it into the new entry through `Flags`, but eviction never reads it.
  - `evict_for_non_own_arriving` (Case 1) draws `prng % (non_own_count + 1)` while any non-own entry exists, then `prng % (own_count + 1)`. A draw equal to the count is the arrival, so `Rejected`.
  - `evict_for_own_arriving` (Case 2) draws `prng % non_own_count`, then `prng % own_count`, and always admits.
  - Each eviction is `evict_slot` + `compact_after_removal`.
  - Helpers: `count_own_slots`, `count_non_own_slots`, `nth_own_slot`, `nth_non_own_slot`. Each is a linear scan over `index`, and each filters on `is_own` only.
  - `IndexEntry.is_deferred` is the live marker:
    - set at admission;
    - set by `defer_where` (FR32 step (2), DEC-366);
    - cleared by `settle_deferred` on FR15 promotion (DEC-371).
- Blockchain callers (no code change in this story):
  - `api/transaction_intake.rs` `classify_and_admit` maps `AddResult::Rejected` to `ReceiveTransactionOutcome::Rejected` for Accepted and Deferred alike (DEC-351).
  - `api/mempool_drive.rs` `readd_to_mempool` (FR32 step (1)) calls `try_add(tx, fee, true, false, false)` and ignores the result.

  Both callers already pass the marker the new rule reads.
- **Own classification** (`is_own_transaction`, FR33 text):
  - a transfer or registration is own when its initializer is the local node;
  - a complex transaction is own when it has at least one input and a local balance-input initializer or balance-output receiver;
  - UTXO-only and zero-input complex transactions are never own.

## Acceptance Criteria

Notation: four victim classes, in order:
- **ND**: non-own Deferred;
- **NO**: non-own ordinary;
- **OD**: own Deferred;
- **OO**: own ordinary.

"Deferred" is the entry's live `is_deferred` at the moment of the draw.

**AC1 — The class order (crate; DEC-383).** Eviction walks the classes in the order ND → NO → OD → OO. At each stage, while the arrival does not fit (`has_room_for`):
- `c` is the class's entry count. With `c == 0` the stage ends **without a draw**.
- When the arrival joins the stage's draw, `pick = prng.next_u64() % (c + 1)`, and `pick == c` means the arrival was drawn: `Rejected`, and earlier evictions stand, as today (D1).
- Otherwise `pick = prng.next_u64() % c`. The `pick`-th entry of the class in slot order is evicted, then compacted.

Which stages each arrival walks, and where it joins the draw:

| Arrival | Stages walked | Arrival joins the draw | After the last stage |
|---|---|---|---|
| own (Deferred or ordinary) | ND, NO, OD, OO | never | admitted (draining all leaves room: `COMPACT_BYTES ≥ MAX_BLOCK_SIZE`, DEC-223) |
| non-own ordinary | ND, NO, OD, OO | from NO on (**not** in ND) | admitted when it fits; otherwise unreachable, `Rejected` |
| non-own Deferred | ND only | yes | `Rejected` if it still does not fit (no ND entry left) |

- An empty stage draws nothing. So in a pool with no Deferred entry, every draw and every victim equals today's Case 1 / Case 2 for the same seed, and every existing ordinary-arrival test stays green unchanged.
- Implementation shape (§0: one code path, not parallel variants):
  - one staged routine replaces `evict_for_non_own_arriving` / `evict_for_own_arriving`;
  - two class helpers, `count_in(own, deferred)` and `nth_in(own, deferred, n)`, replace the four `*_own_slot*` helpers;
  - the stage order is a fixed table, and the arrival's kind gives the stage it stops at and the first stage it joins.

  The dev may choose names. A different shape needs a reason in the Completion Notes.
- No new field, no RAM change. `try_add`'s signature is unchanged. Docs follow the rule: the crate header ("Story 7.8 …"), `try_add`, `AddResult::Rejected` (the Case-1b wording goes; it gains "or a Deferred arrival FR33 finds no room for"), and the routine's doc with the table above.

**AC2 — Ordinary non-own arrival (epics AC 1).** In a full pool, victims come from ND while any remains, with no chance of refusal there. Then come NO together with the arrival (today's draw), then OD with the arrival, then OO with the arrival, until it fits or is drawn.

**AC3 — Deferred non-own arrival (epics AC 2).** Victims come only from ND together with the arrival. With no ND entry (left) it is refused, and no NO, OD or OO entry is ever evicted for it. FR31 / FR14 report the refusal as `Rejected`, a capacity outcome (DEC-351; FR14's exception list gains the case, Task 0).

**AC4 — Own arrival (epics AC 3).** Deferred or not, it is always admitted. It drains ND, then NO, then OD, then OO. The arrival is never in the draw.

**AC5 — FR32 step (1) re-adds (epics AC 4; D2).** A re-add (`readd_to_mempool`, Deferred and unverified, DEC-309) is a Deferred arrival:
- a non-own re-add follows AC3, so it never displaces an ordinary entry;
- an own re-add follows AC4, so it is always admitted.

This is deterministic for the seed. No blockchain code changes.

**AC6 — Determinism and spread (epics AC 5; FR63, DEC-090).** The same seed and call sequence on two instances give identical pools: slot order, bytes, fee, the four flags, `byte_usage`, `entry_count`. Within a class the draw is uniform over the class in slot order. Across seeds, the victims differ: FR33's network-level preservation property holds within each class.

**AC7 — Tests.**
- **Crate** (`moonblokz-mempool/src/lib.rs` tests; the 7.5 helpers `add_flagged` / `flags_of` / `slot_of` exist):
  1. ordinary non-own arrival into a full pool holding ND entries: for every seed in `0..64` it is admitted, only ND entries are evicted, and the NO / OD / OO counts are unchanged;
  2. ordinary non-own arrival into a pool of OD + OO only: OD is drawn before any OO, and the arrival is refused for some seed (it joins the draw);
  3. Deferred non-own arrival into a full pool of NO + own entries: refused for every seed; the pool is entry-for-entry identical before and after, and the PRNG is not advanced (the next draw equals a fresh instance's);
  4. Deferred non-own arrival into a full pool with ND entries: only ND entries are ever evicted; refused for some seed, admitted for another;
  5. own arrival, Deferred and ordinary: a byte-full pool and an arrival that needs several evictions. Every ND entry is gone before the first NO, every NO before the first OD, every OD before the first OO; always admitted;
  6. junk flood: a pool half NO, then 200 non-own Deferred arrivals. The NO count never drops, and a following ordinary arrival is admitted;
  7. determinism: two instances, a mixed sequence of all four arrival kinds → identical snapshots (extend `eviction_deterministic_from_seed`'s snapshot pattern);
  8. update `the_scan_flag_survives_eviction`: its Case 1 adds a **Deferred** non-own arrival into a pool full of NO, which DEC-383 always refuses. Give the pool ND entries, so the flags are carried through an admission that wins its draw.
- **Blockchain** (`api/tests/intake.rs`, `api/tests/mempool_drive.rs`):
  1. junk flood end to end. Transfers from an initializer above `max_known_node_id` (below `max_node_count`, so `NodeIdOutOfRange` → `Deferred`, DEC-350) arrive at a pool already holding ordinary entries. Each answers `Deferred` or `Rejected`, the ordinary entries all stay, and a following valid transfer answers `AcceptedToMempool`. If the fixture's config makes that initializer `Rejected` (`NodeCountExceeded`), pick the id from the fixture's `max_node_count`;
  2. update `a_restore_runs_through_the_step_pair_without_a_journal`. Its `x3` transfer is node #1's, non-own for the test node (#0). Its restore re-add is a Deferred arrival into a pool of non-own ordinary fillers plus `z3`'s own entry, so under DEC-383 it is **refused**, and today's assertions (`!readded.is_empty()`, the count) fail. Keep the test's intent by making some fillers non-own Deferred (`put(.., true, false)`), so the re-add draws among them. Add the all-ordinary variant as its own assertion: the re-add is refused, every ordinary filler that survived the walk stays, and one slot is left free after `z3`'s re-apply (D2's consequence, pinned);
  3. `the_drive_is_deterministic` stays as is; it must still pass.
- **Mutation pass** over:
  - the class predicates (`own` / `deferred` in `count_in` / `nth_in`);
  - the stage table order;
  - the stop stage of a Deferred arrival;
  - the join-from stage of an ordinary arrival (ND must not include it);
  - `pick == c`;
  - the empty-stage skip.

  Memory: back up, byte-compare, restore with a fresh mtime; parse `cargo test` without `-q`; never trust a killed run.

**AC8 — Measurements** (`footprint.py --scheme S --json`, `main` vs branch, same checkout path):
- static RAM unchanged per scheme (no field);
- flash delta per scheme: the unified routine should be ≤ 0 or a few dozen bytes; record it;
- node peaks: `try_add`'s frames; expected unchanged, record it.

If a scheme fails the gate: stop and report to the Project Lead. Record the results in the Completion Notes and `story-7-8-review.footprint.json`.

**AC9 — Gates.** Per scheme S ∈ {`schnorr`, `bls-min-sig`, `bls-min-pk`}, under `bash -c` (memory: zsh word splitting):
- `moonblokz-mempool`: `cargo test --no-default-features --features S,block-size-2016`; clippy `--all-targets` with the same features and `-- -D warnings`; `cargo +nightly miri test init_`;
- `moonblokz-blockchain`: `cargo test --lib --no-default-features --features S,block-size-2016`; clippy (same) `-D warnings`; `cargo +nightly miri test init_`;
- `moonblokz-node-runtime`: tests and the `thumbv6m-none-eabi` release build;
- `moonblokz-node-rp2040`: release build, clippy, and `footprint.py --scheme S` exit 0;
- `cargo fmt --check` in every touched repository.

**AC10 — Knowledge base.**
- The Task 0 PR holds:
  - DEC-383 (with D2's outcome) and D1 → DEC-394;
  - every divergence in *KB divergences* below;
  - the operating-model rows in *Knowledge-base scope*, marked `built (7.8)` at completion.
- Run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` after setting the story `done`. No finding may name 7.8.

## Decisions

**§0.1 (DEC-139) checks:**
- **Ratified principles touched:**
  - DEC-082: the arrival joins the draw. Narrowed by the ratified rule: an ordinary arrival does not join the ND draws.
  - DEC-089: free as much as needed, repeated draws.
  - DEC-090: seeded and uniform; the network-level spread holds within each class.
  - DEC-223: draining all always makes room for an own arrival.
  - DEC-309: re-adds are Deferred and unverified.
  - DEC-350 / DEC-353: the free junk class.
  - DEC-351: an FR33 refusal is Rejected, a capacity outcome.
  - DEC-364 / DEC-374: the verified bit; see D2 (b) and DEC-383's rejected list.
- **Incremental mechanism kept:** no new state. The marker each entry already carries decides the class, and every class count stays a RAM scan of at most `MAX_ENTRIES` per draw, as today.
- **Event-time information before new state:** the caller already hands `is_deferred` to `try_add`. The live `is_deferred` of each entry is maintained by FR32 / FR15. Nothing new is stored.

**D1 — A Deferred arrival that cannot finish: evict as it goes, or check first? (RATIFIED: (a) → DEC-394, Project Lead, 2026-11-30).** A non-own Deferred arrival needs room by bytes as well as by slot. It may have evicted some ND entries and then be refused, either because it was drawn or because the ND class ran out. Today's Case 1 has the same property (DEC-082: the arrival drawn after earlier evictions), but here the "ran out" end is deterministic.
- **(a, recommended)** Evict as it goes, as today: no pre-check.
  - The refused arrival's earlier victims are ND entries only (AC3), which the rule already gives up first under pressure.
  - A pre-check protects nothing an attacker cannot already churn: a flood of small junk displaces ND entries uniformly anyway (AC3 confines it to ND).
  - The corner (a byte-full pool, a large Deferred arrival, too few ND bytes) needs a large complex Deferred transaction. A transfer is 85–133 B, a block-sized one at most `block_size_limit − HEADER_SIZE − 2`.
  - No extra code.
- **(b, rejected)** Pre-check: refuse at once when the free bytes plus every ND entry's length are less than the arrival's, or when no ND entry exists and no slot is free. It spares honest ND entries in that corner only. The cost is a second scan and a second refusal path in the routine. The `c == 0` stop already covers the slot case without a pre-check.

**D2 — FR32 step (1) re-adds under the rule: confirm the ratified handling (RATIFIED: (a), the ratified rule, its two consequences written into DEC-383; Project Lead, 2026-11-30).** The ratified analysis accepts that "during a switch, re-added transactions no longer displace surviving ordinary entries". Two consequences surfaced at this create-story, stated here so the ratification covers them:
- **The walk order.**
  - The backward walk's re-adds (step (1)) run before the forward walk's removals (step (2)). In a full pool a non-own re-add can be refused although the joining blocks then free slots.
  - After the switch the pool can hold free room while a leaving-only transaction (in the leaving branch, not in the joining one) was dropped. The blockchain test in AC7 pins this.
  - Before DEC-383 the re-add displaced a random non-own entry instead (possibly one the joining branch was about to confirm).
- **Who still holds a dropped transaction.**
  - A re-add refused on a node whose pool has no ND entry is refused deterministically, not by a draw. Under load that is most nodes at once, unlike FR33's spread.
  - The transaction's initializer keeps it: a re-add is own there, and an own arrival is always admitted (AC4). FR15 promotes it at completion, and FR13 re-disseminates it own-first (DEC-376).
  - A UTXO-only complex transaction has no own node (FR33). Unless a node holds ND entries to draw against, it is lost network-wide. Its sender sees FR40 `Unknown` and resubmits.

Options:
- **(a, recommended)** The ratified rule as written: a re-add is a Deferred arrival (AC5).
  - One rule: the stored marker is the eviction class.
  - Switches are bounded: at most `H` blocks leave, about 20 transactions each; in practice one block.
  - The initializer safety net covers every transaction that has an initializer.
  - The consequences above go into DEC-383's text.
- **(b)** A re-add evicts like an ordinary arrival (joins from NO on) while stored Deferred → DEC-395, amending DEC-383.
  - The junk rationale does not apply to re-adds: they come only from a block the chain accepted, never from free intake.
  - (b) restores today's switch behaviour: random displacement, FR33's spread.
  - Cost: an eviction-class argument separate from `is_deferred` (a `try_add` parameter or a fourth `Flags` field), and a second path through which a Deferred-stored entry can displace ordinary ones.
  - It reopens the trade-off the Project Lead closed. So it is not recommended without a new reason beyond the two consequences above.

## Tasks / Subtasks

- [x] **Task 0 — KB PR** (AC10). Branch `story-7-8-deferred-first-eviction` in `moonblokz-info`, draft PR against `main`.
  - Register DEC-383 (the draft row below; D2's outcome folded in) and D1 as DEC-394. Mark DEC-082 "in force; narrowed by DEC-383".
  - Fix every *KB divergence* below.
  - Add a PRD Provenance bullet: "2026-11-29 / 2026-11-30 decisions (Story 7.8, DEC-383, DEC-394)".
- [x] **Task 1 — Crate** (AC1–AC4, AC6). Branch `story-7-8-deferred-first-eviction` in `moonblokz-mempool`, off `main`.
  - [x] 1.1 The class helpers replace the four `*_own_slot*` helpers.
  - [x] 1.2 The staged routine replaces both eviction functions, with the table as its doc. `try_add` dispatches with the arrival's kind.
  - [x] 1.3 Docs: the crate header, `try_add`, `AddResult`.
- [x] **Task 2 — Crate tests** (AC7 crate 1–8). The existing eviction tests stay green unchanged (AC1's empty-stage property); say so if one had to change, and why.
- [x] **Task 3 — Blockchain tests** (AC7 blockchain 1–3). Branch of the same name in `moonblokz-blockchain`; no `src/` change outside `api/tests/`.
- [x] **Task 4 — Mutation pass** (AC7). Keep the log (`story-7-8-review.mutation.log`).
- [x] **Task 5 — Measurements** (AC8): `main` first, then the branch, same path → `story-7-8-review.footprint.json`.
- [x] **Task 6 — Gates** (AC9); draft PRs against `main`, never stacked (memory): mempool, blockchain, KB.
  - Built statuses in the Task 0 PR.
  - `epics.md`: a "built" note on 7.8, with an archive copy first (`_bmad-output/archive/epics-pre-7-8-dev-<date>.md`).
  - Review page `story-7-8-review.html` (memory: overview diagram first):
    - an at-a-glance diagram of the four classes and the three arrival kinds' paths through them;
    - the "algorithmic changes nobody decided" panel;
    - the routine's procedure;
    - worked examples: an ordinary arrival into ND + NO; a junk arrival into a pool with no ND; an own arrival draining across all four classes; the restore re-add of AC7 blockchain 2.
  - Status → review.

### Review Findings

Code review 2026-11-30: three layers (Blind Hunter, diff only; Edge Case Hunter, diff + read access; Acceptance Auditor, diff + story + KB), all completed. 1 decision-needed (resolved), 23 patch, 0 defer, 8 dismissed. All 23 patches and RD1 (c) applied 2026-11-30 ("egyben"): crate 56 tests per scheme (52 → 56: DEC-394's two paths, the byte-limited own Deferred arrival, DEC-395's classification and promotion), blockchain 730; mutation 21/21 killed (the `u64` draw arithmetic is equivalent on the 64-bit host and was not mutated); KB in info PR #102 (DEC-395 registered, DEC-081 / DEC-090 statuses). P9 note: the slot-limited half of `an_own_arrival_drains_the_classes_in_order` keeps its counts but now says why OO is never reached there; `a_large_own_deferred_arrival_evicts_across_classes_in_order` crosses into OO by bytes.

- [x] [Review][Decision] RD1 — RESOLVED (c) → DEC-395 (Project Lead, 2026-11-30): for a Deferred arrival only a signer relation makes it own — its initializer or a balance input's initializer is the local node; a balance output to the local node does not (narrows DEC-081 for Deferred arrivals). A signer relation cannot be forged by junk: with the local key known a forged signature is Rejected (DEC-350). An own re-add stays own (its initializer), so D2's safety net holds. On FR15 promotion `settle_deferred` recomputes the full DEC-081 class, so a promoted incoming payment regains its own protection. Residual: junk naming a not-yet-registered local node's id as initializer is own on that one node. Rejected: (b) own Deferred arrivals walk only the Deferred classes (breaks "own always admitted" and D2's safety net — an own re-add refused in an all-ordinary pool); (a) keep + an O- item (DEC-383 bypassable on ~130 nodes per transaction); the verified bit as discriminator (re-adds are unverified too). Was: An own Deferred arrival displaces ordinary entries, and "own" is attacker-choosable for a free Deferred transaction. FR33 / DEC-081 make a complex transaction own when any balance output names the local node; a complex with a UTXO input to a nonexistent output (Deferred, unverified, free — DEC-353) and balance outputs to up to ~130 node ids is own on all of them, so on each it is always admitted and drains non-own Deferred → non-own ordinary → own Deferred → own ordinary (`evict_for` `(true, _)`). A flood wipes every ordinary entry on every named node — the attack DEC-383 closes for non-own junk. Pre-existing in kind (own arrivals were always admitted before 7.8), but it voids 7.8's rationale; the story's own "I want" says "never let a Deferred arrival displace an ordinary entry" while the ratified bullet says "an own arrival keeps FR33's guarantee (always admitted)". [moonblokz-mempool/src/lib.rs `evict_for`]
- [x] [Review][Patch] P1 — Draw arithmetic truncates on 32-bit targets: `(self.prng.next_u64() as usize) % draws` uses the low 32 bits on thumbv6m, all 64 on the host, so victims differ between node and simulator for one seed (FR63); use `(next_u64() % draws as u64) as usize` (as `choose_eligible` does) [moonblokz-mempool/src/lib.rs `evict_for`]
- [x] [Review][Patch] P2 — `evict_for(tx_len, deferred, own)` takes the two bools in the opposite order to its `match`, `STAGES`, `count_in` and `nth_in` (`own, deferred`); one order everywhere [moonblokz-mempool/src/lib.rs `evict_for`, `try_add`]
- [x] [Review][Patch] P3 — `evict_for` doc: "a pool without Deferred entries draws exactly as before Story 7.8" holds for ordinary and own arrivals only; a non-own Deferred arrival is now refused there without a draw [moonblokz-mempool/src/lib.rs `evict_for`]
- [x] [Review][Patch] P4 — The `let ... else { return false }` after `nth_in` conflates "the arrival was drawn" with a count/nth inconsistency; compare `pick == count` explicitly (also a mutation target AC7 names) [moonblokz-mempool/src/lib.rs `evict_for`]
- [x] [Review][Patch] P5 — `count_in` rescans the index on every draw although each eviction removes exactly one class member; count once per class and decrement [moonblokz-mempool/src/lib.rs `evict_for`]
- [x] [Review][Patch] P6 — `try_add` doc ("`is_deferred` decides, with ownership, how a non-own arrival takes part") is muddled, and its "Story 2.1" heading style now differs from `AddResult`'s [moonblokz-mempool/src/lib.rs `try_add`]
- [x] [Review][Patch] P7 — `an_ordinary_arrival_meets_own_deferred_before_own_ordinary` asserts only that some seed refuses; require `admitted && refused` [moonblokz-mempool tests]
- [x] [Review][Patch] P8 — DEC-394's path is never run: no test where a non-own Deferred arrival evicts some non-own Deferred entries by bytes and is then refused with those evictions standing, nor an ordinary arrival that evicts non-own Deferred entries and is then drawn in a later class [moonblokz-mempool tests]
- [x] [Review][Patch] P9 — Own Deferred arrival by bytes untested (AC7 crate 5), and the slot-limited "own ordinary entries outlast them all" half is true by construction (each arrival refills own Deferred) — rework with RD1's outcome [moonblokz-mempool tests `an_own_arrival_drains_the_classes_in_order`, `a_large_own_arrival_evicts_across_classes_in_order`]
- [x] [Review][Patch] P10 — `a_deferred_arrival_into_a_byte_full_pool_is_refused` does not check the PRNG is untouched (AC3 "without a draw") [moonblokz-mempool tests]
- [x] [Review][Patch] P11 — `the_scan_flag_survives_eviction` flips private `is_deferred` fields after `fill` (relies on slot order and ownership) and its comment is garbled / names "Case 1" for what PRD FR33 now calls Case 2; add the non-own Deferred fillers through `add_flagged` [moonblokz-mempool tests]
- [x] [Review][Patch] P12 — Stale "Case 1a / 1b / 2", "Stage 1 / 2" wording in pre-existing eviction test names' comments and messages [moonblokz-mempool tests]
- [x] [Review][Patch] P13 — Blockchain junk-flood test: state that the ordinary entries are non-own for node 3 (initializer 0), and the `deferred > half && rejected > 0` message ("junk displaces only junk") claims what it does not show [moonblokz-blockchain api/tests/intake.rs]
- [x] [Review][Patch] P14 — Restore test docs: `z3`'s own re-add now takes a non-own Deferred filler first; `kept == before - 1` relies on equal transfer sizes — say so [moonblokz-blockchain api/tests/mempool_drive.rs]
- [x] [Review][Patch] P15 — `the_drive_is_deterministic`'s restore leg lost its non-own re-add draw (`fill_pool(.., 0)` refuses it without a draw); give it Deferred fillers [moonblokz-blockchain api/tests/mempool_drive.rs]
- [x] [Review][Patch] P16 — KB: "a Deferred arrival" where only a non-own one is meant (PRD FR31, FR14; digest FR31, FR14, FR33 "displaces only other Deferred entries"; operating model §6) — wording follows RD1 [moonblokz-info]
- [x] [Review][Patch] P17 — KB: PRD FR33 Case 1 lost "otherwise the drawn entry is evicted and draws repeat until it fits"; "narrowed DEC-383" missing "by"; the digest's ordinary clause omits that evictions stand when the arrival is drawn [moonblokz-info PRD FR33, digest FR33]
- [x] [Review][Patch] P18 — KB: PRD FR56 still says "FR33's Case 2 Stage 2 termination" (now Case 3, no stages); missed by the create-story sweep [moonblokz-info PRD FR56]
- [x] [Review][Patch] P19 — KB: PRD FR33's network-preservation paragraph claims spread "class by class" but a non-own Deferred arrival into a pool without non-own Deferred entries is refused alike on every such node (DEC-383's consequence); qualify it [moonblokz-info PRD FR33]
- [x] [Review][Patch] P20 — KB: glossary "Deferred" still says "never rejected … None of them is a rejection" and omits FR33 from its sites; operating model §6 row's FR column lacks FR33 [moonblokz-info glossary, operating model]
- [x] [Review][Patch] P21 — KB: DEC-090 row carries no pointer to DEC-383's within-class narrowing (epics 7.8 notes ask for it) [moonblokz-info decision register]
- [x] [Review][Patch] P22 — Mutation pass misses AC7 targets: the `is_own` predicate in `count_in` / `nth_in`, and the `pick == count` refusal; re-run after the patches and log them [mutation]
- [x] [Review][Patch] P23 — Evidence: the gates log lacks the per-scheme blockchain test / clippy runs the Completion Notes cite, and AC8's `try_add` / `evict_for` frame is not recorded; re-run into the log and record the frame [story-7-8-review.gates.log, footprint]

Dismissed (8): `MAX_ENTRIES == 0` (no such build; pre-existing); "oversized tx not rejected before eviction" (`try_add` refuses `tx_len > COMPACT_BYTES` first); a feasibility pre-check (DEC-394 rejected it); "the refusal test locks in a data loss" (D2 (a) ratified it); `assert_ne!` of two seeds called probabilistic (fixed seeds, deterministic); "FR15 may promote the Deferred fillers before `x3`'s undo" (storing `x5` / `x4` runs no step (3), so no FR15; the test passes with the re-add present); two duplicates (the 32-bit draw from Edge and Blind; KB "Deferred arrival" wording from Blind and Auditor).

## Dev Notes

### Draft DEC-383 row (Task 0; D2 (a) folded in) and the DEC-394 row

| DEC-394 | 2026-11-30 | 7.8 D1 (a): a non-own Deferred arrival evicts as it goes — no feasibility pre-check. When it is drawn, or the non-own Deferred class runs out before it fits, it is refused and the entries it already displaced stay evicted, as with DEC-082's drawn arrival. Its victims are non-own Deferred entries only, which DEC-383 gives up first anyway, and a pre-check protects nothing a flood of small junk cannot already churn; the corner needs a large complex Deferred transaction against a byte-full pool. Rejected: a pre-check (free bytes plus every non-own Deferred length below the arrival's → refuse at once): a second scan and a second refusal path for that corner only. | FR31, FR33; DEC-082, DEC-383 | story 7.8 D1 | in force · 7.8 |


| DEC-383 | 2026-11-29 | Deferred-first FR33 eviction (Project Lead, after the Story 7.5 code review; built in Story 7.8). Victim classes in order: non-own Deferred → non-own ordinary → own Deferred → own ordinary, by a seeded uniform draw within a class (DEC-090). A non-own ordinary arrival does not join the non-own Deferred draws and joins every later one (narrows DEC-082). A non-own Deferred arrival draws only among the non-own Deferred entries and itself, and is refused when none is left (FR31's capacity outcome, Rejected, DEC-351). An own arrival is always admitted, draining in the class order. FR32 step (1) re-adds are Deferred arrivals. Reasoning: entry to the Deferred class is free (an unseeded initializer, a nonexistent output: no key to verify, DEC-350, DEC-353), so under a uniform non-own draw junk displaced verified, includable entries in proportion to its share; Deferred-first confines it to displacing other Deferred entries, and scarce room goes to the entries FR45 / FR13 / FR43 read. Accepted cost: honest Deferred entries go first under pressure, or are refused on arrival when only ordinary or own entries remain. A switch's non-own re-adds no longer displace surviving ordinary entries; refused before the forward walk frees room, they are dropped on every node without a non-own Deferred entry. Their initializer keeps them (an own arrival is always admitted; FR15, FR13). A UTXO-only complex transaction has no own node and may be lost network-wide (its sender resubmits). Rejected: the uniform non-own draw (the junk crowding); a sub-order by the verified bit, unverified Deferred before verified Deferred (the bit clears at every undo, DEC-364, so it protects nothing at a switch, and the initializer already keeps its own entries); refusing every Deferred arrival at capacity (it loses honest Deferred entries and re-adds even where only Deferred entries would go). | FR31, FR32, FR33; DEC-082, DEC-090, DEC-309, DEC-350, DEC-351, DEC-353 | PRD FR31, FR33; epics 7.8; story 7.8 | in force · 7.8 |

### KB divergences (fix in Task 0; from the create-story KB sweep)

1. **PRD FR33** describes Case 1 as "the candidate set is every mempool transaction not initialized by the local node, while any remains, then own, the arrival in every draw" and Case 2 as two stages. Rewrite it to the class order:
   - Case 1 splits into an ordinary arrival (ND without it, then NO / OD / OO with it) and a Deferred arrival (ND with it, then refused);
   - Case 2 becomes four stages (ND, NO, OD, OO; never the arrival);
   - state that "Deferred" is the entry's live marker;
   - keep the network-level preservation paragraph, adding that it holds within each class.
2. **PRD FR31**:
   - "a non-own arriving transaction taking part in every draw (DEC-082, DEC-089)" → "a non-own ordinary arrival taking part in every draw after the non-own Deferred class (DEC-082, DEC-383)";
   - "If the eviction fails to free sufficient space (the non-own arriving transaction is itself drawn)" gains "or, for a Deferred arrival, no non-own Deferred entry is left".
3. **PRD FR14**, the exception list: "a non-own arrival that loses the FR33 eviction draw" → "… or a Deferred arrival FR33 finds no room for (DEC-383)".
4. **PRD FR32 step (1)**: "subject to mempool capacity and to the eviction rules of FR33" gains "— a re-add is a Deferred arrival, so it displaces only non-own Deferred entries (DEC-383)".
5. **FR digest** (`moonblokz-blockchain-prd-fr-index.md`): FR14 (the exceptions), FR31, FR32 (step (1)), FR33 (rewrite as in 1).
6. **Operating model §7.7 row 3**: "at capacity evict at random, own transactions last, a non-own arrival joining every draw (DEC-082)" → the class order and the Deferred-arrival refusal (DEC-383). The Built cell gains "Deferred-first (7.8)".
7. **Operating model §6 "Mempool contents and eligibility"**: the maintenance cell names no eviction rule. Add "at capacity FR33 evicts non-own Deferred entries first; a Deferred arrival displaces only those (DEC-383)". The Built cell gains 7.8.
8. **Architecture §6.8**: the `own_node_id` comment ("local owner classification input for FR33") and the `IndexEntry` paragraph say nothing of the Deferred class. Add one sentence: `is_own` and `is_deferred` give FR33's four victim classes (DEC-383).
9. **Decision register**: the DEC-383 row (above), DEC-394 (D1), and DEC-082's status.

Checked, no change needed: ADR-009 (cites FR30–FR33 only); `moonblokz-blockchain-algorithm-summary.md` ("randomized eviction"); `moonblokz-blockchain-implementation.md` §mempool (it names "random eviction with own-transaction prioritization", still true); the mempool `README.md` (no eviction text); the storage PRD's FR33 (a different FR33).

### Knowledge-base scope (operating model rows to update on completion)

- §7.7 Transaction Lifecycle, row 3 (FR30, FR31, FR33): built (7.8) for Deferred-first.
- §6 Derived Projections, "Mempool contents and eligibility": built (7.8) for the eviction order.

A search of the operating model for "7.8" found only §7.8 *Restart* (a section number, unrelated).

### Architecture compliance and guardrails

- Mempool crate only (FR30, DEC-351): no key, window or chain logic enters it. The class is the entry's own two flags.
- §0 / §0.1: no new field; one routine instead of two; two helpers instead of four; no new public API.
- FR63: every draw comes from the crate's seeded `prng` (the `mempool` sub-seed, DEC-377). An empty stage consumes no draw, which keeps pre-7.8 sequences identical wherever no Deferred entry exists.
- The contiguous-storage invariant (FR30): `compact_after_removal` after each eviction, unchanged. `check_invariant` in the new tests.
- Cite code by file and function, never by line (DEC-266).

### Previous story intelligence (7.5, 7.4)

- 7.5 introduced `Flags` (`is_deferred`, `is_verified`, `is_scan_pending`), carried through both eviction paths into `insert_tx`. The staged routine keeps carrying it.
- 7.5's `the_scan_flag_survives_eviction` uses a Deferred non-own arrival into a pool full of ordinary entries. DEC-383 refuses that arrival every time (AC7 crate 8).
- 7.4's `a_restore_runs_through_the_step_pair_without_a_journal` relies on a non-own re-add winning a draw against ordinary fillers (AC7 blockchain 2).
- Test helpers: `add_flagged`, `flags_of`, `slot_of`, `starts` (crate); `put`, `fill_pool`, `in_pool`, `is_deferred`, `is_verified`, `pool_snapshot` (blockchain `api/tests/mempool_drive.rs`).
- The blockchain test profile's pool is `TEST_MEMPOOL_ENTRIES = 16`, `TEST_MEMPOOL_BYTES = MAX_BLOCK_SIZE` (`api/tests/mod.rs`).
- Workflow (memory): per-story branch off `main` in each repo's own directory, no worktree; draft PRs, never stacked; `bash -c` for multi-flag cargo loops; footprint same-path compare; mutation backup + `cmp` restore.

### Out of scope

- FR45 / FR13 / FR43 selection: they read ordinary entries only already.
- The verified-bit sub-order (DEC-383's rejected list).
- Any blockchain `src/` change. If a test shows one is needed, stop and report.
- Hardware timing of eviction: unchanged order of cost, so no new Epic 12 timing item.

### References

- `_bmad-output/planning-artifacts/epics.md` Story 7.8 (the ratified rule, ACs, notes).
- PRD FR14, FR30, FR31, FR32, FR33, FR63 (`moonblokz-info/moonblokz-blockchain-prd.md`); FR digest rows FR14, FR31–FR33.
- Operating model §6 "Mempool contents and eligibility", §7.7 row 3.
- Architecture §6.8 Mempool internals.
- Decision register DEC-082, DEC-089, DEC-090, DEC-223, DEC-309, DEC-350, DEC-351, DEC-353, DEC-364, DEC-374, DEC-376.
- `moonblokz-mempool/src/lib.rs` `try_add`, `evict_for_non_own_arriving`, `evict_for_own_arriving`, `count_*_slots`, `nth_*_slot`, `the_scan_flag_survives_eviction`.
- `moonblokz-blockchain/src/api/transaction_intake.rs` `classify_and_admit`; `api/mempool_drive.rs` `readd_to_mempool`; `api/tests/mempool_drive.rs` `fill_pool`, `a_restore_runs_through_the_step_pair_without_a_journal`, `the_drive_is_deterministic`; `api/tests/intake.rs` `an_arrival_the_eviction_draw_picks_is_rejected`.
- `moonblokz-info/moonblokz-system-constraints.md` §0, §0.1.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (claude-opus-5-5)

### Debug Log References

- `story-7-8-review.gates.log` (all gates, per scheme), `story-7-8-review.mutation.log` (13 mutants), `story-7-8-review.footprint.json` (main vs branch).

### Completion Notes List

- Create-story 2026-11-30: ultimate context engine analysis completed; comprehensive developer guide created. D1 (a) → DEC-394 and D2 (a) → DEC-383 ratified the same day.
- **Task 0 (KB, info PR #102, draft):** DEC-383 (with D2 (a)'s two consequences) and DEC-394 registered; DEC-082 marked narrowed. PRD FR33 rewritten to victim classes + Cases 1–3 (the algorithm's dependence on the Deferred marker stated in its opening sentence), FR31, FR14's capacity exception, FR32 step (1), Provenance. FR digest FR14 / FR31 / FR32 / FR33; operating model §6 mempool row and §7.7 row 3, both with `built (7.8)`; architecture §6.8 (`count_in` / `nth_in`, the staged routine); glossary "Deferred" (the eviction sense added, per the glossary rule). `moonblokz-index.md` checked: no file's scope changed.
- **Task 1 (mempool PR #9, draft, 155b8d5):** `evict_for(tx_len, deferred, own) -> bool` over `const STAGES` replaces `evict_for_non_own_arriving` / `evict_for_own_arriving`; `count_in` / `nth_in` replace the four `*_own_slot*` helpers. The arrival is drawn when `nth_in` has no `pick`-th entry (`pick == count`). After the walk `has_room_for` decides; for an own or ordinary arrival this is unreachable (the pool is empty by then), for a Deferred arrival into a byte-full pool with free slots it is the refusal (without it `insert_tx` would write past `byte_usage`).
- **Task 2:** 9 new crate tests (43 → 52 per scheme). The existing eviction tests are unchanged in substance; their `count_own_slots` / `count_non_own_slots` calls became the test helpers `own_slots` / `non_own_slots` (the methods no longer exist). `the_scan_flag_survives_eviction` Case 1 now flips two fillers to non-own Deferred (AC7 crate 8).
- **Task 3 (blockchain PR #53, draft, fce0a3a):** tests only — `a_junk_flood_never_displaces_an_ordinary_entry` (intake), `a_restore_readd_never_displaces_an_ordinary_entry`, and `a_restore_runs_through_the_step_pair_without_a_journal` with half the fillers non-own Deferred (`fill_pool` gained a `deferred` count; `txs_of` became a shared helper). Under `bls-min-pk` (133 B transfers) the 2 016 B test pool fills by bytes at 15 entries, so both new tests compare against the counts measured before the event, not `TEST_MEMPOOL_ENTRIES`. 728 → 730 tests per scheme.
- **Task 4:** 13 mutants, 13 killed. M12 (the final room check → `true`) survived the first pass (equivalent in slot-full pools, where `insert_tx` refuses for lack of a slot); `a_deferred_arrival_into_a_byte_full_pool_is_refused` was added and kills it.
- **Task 5:** node flash +20 B per scheme (146 380 → 146 400 / 219 744 → 219 764 / 215 600 → 215 620); blockchain probe flash +32 / +32 / +24 B; static RAM, node peaks (29 656 / 46 768 / 58 016 B) and every entry-point stack unchanged; margins 20 922 / 21 556 / 20 872 B, `max_nodes_fit` 1 410 / 447 / 527 unchanged.
- **Task 6:** all AC9 gates green (log above); `epics.md` 7.8 "built" note (archive `archive/epics-pre-7-8-dev-2026-11-30.md`). Review page `story-7-8-review.html` (generator `story-7-8-review.gen.py`), checked in both themes. Its "nobody decided" panel lists three implementation choices the PL has not ruled on: an empty class draws nothing; the own arrival's defensive fallback now refuses (unreachable); the live-marker reading of "Deferred" (written into AC1 and DEC-383's text at create-story).

- **Code review 2026-11-30:** RD1 (c) → DEC-395 built: `is_own_transaction(.., by_receiver)` with `!is_deferred` at `try_add`, `settle_deferred` restores the full class on promotion. 23 patches applied; crate tests 52 → 56, blockchain 730 per scheme; mutation 21/21 (the earlier 13 plus the `is_own` predicates, the drawn-arrival redraw, the count decrement and DEC-395's three points; the `u64` draw arithmetic is equivalent on the 64-bit host). Gates re-run into `story-7-8-review.gates.log` (blockchain per-scheme tests and clippy included). Footprint vs `main`: node flash +108 / +108 / +100 B, static RAM and peaks unchanged, margins 20 922 / 21 556 / 20 872 B; frames (schnorr, read from prologues; `try_add` / `evict_for` inline into `undo_committed_block`, `settle_deferred` into `reevaluate_deferred`, intake not linked on the node yet): `undo_committed_block` 2 220 → 2 236 B, `reevaluate_deferred` 2 124 → 2 132 B.

### File List

- `moonblokz-mempool/src/lib.rs` (modified)
- `moonblokz-blockchain/src/api/tests/intake.rs`, `src/api/tests/mempool_drive.rs` (modified)
- `moonblokz-info/`: `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-blockchain-architecture.md`, `moonblokz-decision-register.md`, `moonblokz-glossary.md` (modified)
- `_bmad-output/planning-artifacts/epics.md` (modified), `_bmad-output/archive/epics-pre-7-8-dev-2026-11-30.md` (new)
- `story-7-8-review.html`, `story-7-8-review.gen.py`, `story-7-8-review.footprint.json`, `story-7-8-review.gates.log`, `story-7-8-review.mutation.log` (new, workspace root)

## Change Log

- 2026-11-30: story created (create-story); the rule ratified 2026-11-29 (DEC-383), D1–D2 recommended.
- 2026-11-30: D1 RATIFIED (a) → DEC-394; D2 RATIFIED (a) → folded into DEC-383 (Project Lead). All decisions settled.
- 2026-11-30: dev-story — KB #102, mempool #9, blockchain #53 (drafts); 52 / 730 tests per scheme, 13/13 mutants, node flash +20 B; status → review.
- 2026-11-30: code review — RD1 (c) → DEC-395 (a Deferred arrival is own only by a signer relation; promotion restores DEC-081's class); 23 patches applied (mempool d27505d, blockchain 3e8b6b2, KB d071428); 56 / 730 tests per scheme; mutation 21/21; node flash +108 / +108 / +100 B vs main, RAM and peaks unchanged, frames `undo_committed_block` +16 B / `reevaluate_deferred` +8 B (schnorr); status → done.
