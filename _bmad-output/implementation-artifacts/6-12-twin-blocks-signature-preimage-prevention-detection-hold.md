# Story 6.12: Twin Blocks — Signature Preimage, Prevention, Detection & Fork-Choice Hold (FR70, FR40, FR57)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **All decisions are RATIFIED (Project Lead, 2026-11-20): D1–D4 (a), D5 (b), D6 (a), D7 (a); D3 with the bound-first order.** Dev-story starts with the KB ratification PR (Task 2). Read "Decisions" before anything else: four of them change what an epic AC means, and three hand an AC to its first real consumer.
>
> This file reconciles `epics.md` Story 6.12 with the PRD and with the source after Story 6.10. Where they differ, this file wins.
>
> **Baselines (2026-11-20):**
> - `moonblokz-blockchain` `main` = `b3256c6` (merge of PR #41, Story 6.10). Only `main` exists locally and on `origin`.
> - `moonblokz-chain-types` `main` = `92d6fab`. **This story changes it** (D1, the signature preimage).
> - `moonblokz-info` `main` = `2ce5340`, clean.
> - Unchanged: `moonblokz-crypto-lib` `9f6a3d3`, `moonblokz-vote` `f87caf7`, `moonblokz-storage` `53ce574`, `moonblokz-radio-lib` `5403fdd`.
> - Next free register numbers: **DEC-272**, **O-043**, **AR-027**. The `O-` rows live in the decision register's §8; `moonblokz-open-gaps-register.md` uses `OG-`.
> - 533 `#[test]` in blockchain.
> - Footprint before: `story-6-10-review.footprint.json` at the workspace root. Re-measure at Task 1 in the same path (memory: `--base` shifts by build path).
> - BLS margins in the last footprint: 101 B (`bls-min-sig`) and 21 B (`bls-min-pk`). **No new RAM table fits** without re-fitting `PROFILE_MAX_NODES`. Every decision below adds 0 B of static RAM.

## Story

As a blockchain-module developer,
I want the creator signature to sign the header plus the payload hash, and fork choice to refuse a switch across a same-parent twin,
so that a creator who signs two children of one parent can never steer a ready node onto its second twin, and a twin can later be proven from a header and a payload hash alone (FR70, DEC-162, DEC-163).

## Acceptance Criteria

**AC1 — The creator-signature preimage is `header_without_signature ‖ H(payload)` (FR70, FR9 Tier 1, I-42; D1).**
- `chain-types`: one preimage function builds `bytes[0..SIGNATURE_OFFSET) ‖ SHA-256(payload)`. `SIGNATURE_OFFSET` is 58, so the preimage is a fixed 90 B for all three schemes.
  - `H` is `calculate_hash`. The payload is the exact framed payload `bytes[HEADER_SIZE..len)`, the same `len` the verifier sees today (`view_retained` / `exact_view`).
  - `BlockBuilder::build_signed` signs it. `BlockView` exposes it as `pub fn signing_preimage(&self) -> [u8; SIGNING_PREIMAGE_SIZE]`, the only new public surface. Internally it delegates to a function over `(header prefix, payload hash)` that 6.13's twin proof will expose.
  - **As built (code review P12, P15):** `build_signed` signs the same bytes in place. It writes `H(payload)` into the signature field and signs `data[..90]`, so no second buffer is live across the signing call; the signature then overwrites the hash. There is no zero-fill. `SIGNING_PREIMAGE_SIZE` is crate-private, and `BlockView::signing_preimage` is the only new public item. The golden and round-trip tests pin signer and verifier together.
- The block hash still covers the whole block, signature included (`BlockView::hash` is unchanged).
- `verify_block_creator_signature` (`api/step.rs`) builds the 90 B preimage instead of its `[0u8; MAX_BLOCK_SIZE]` copy. Its four call sites are unchanged:
  - `tier1_admit` block #0;
  - `tier1_admit` Ready conditional;
  - `derive_block`;
  - `switch_signature_prepass`.
  - Keep `#[inline(never)]`. The frame's reason changes from "the 2 KB preimage" to "the payload hash". Update the comment.
- **Domain separation stays true and is pinned.** `chain-types` gets a `const` assert that `SIGNING_PREIMAGE_SIZE` differs from `NODE_TRANSFER_SIZE`. A node transfer is the only fixed-size transaction whose type byte (1) equals the block version (1); its size is 101 / 85 / 133 B per scheme. Registration (type 2) and complex (type 3) separate by their first byte. The crypto-lib PoP comment ("blocks start with the version") stays true.
- No signature or hash golden vectors exist anywhere. Add one in `chain-types`: the preimage of a fixed header and payload, pinned byte by byte.

**AC2 — One twin predicate, derived at the decision point (FR70 definition; D2).**
- A `pub(super)` helper in `api/switch.rs` decides whether candidate block `x` is a twin of active block `y`.
  - `x` and `y` are children of the same retained parent. This holds by construction at the FR22 site (AC3).
  - Both blocks are read through the existing header reader, so 2 reads. They are twins iff they have the same creator and different hashes, and `x`'s creator signature is valid.
  - `y` is committed, so its signature is already accepted.
  - `x`'s signature is checked with `verify_block_creator_signature` unless `FLAG_SIGNATURE_VERIFIED` is set.
  - The predicate takes `&self`, so 10.1's read-only query can reuse it (D7). The caller (`compare_and_switch`, `&mut self`) marks bit 5 on a verified signature (DEC-157). The key is branch-independent: `x` and `y` share the parent and `y`'s creator is seeded on the shared prefix.
- Results:
  - Invalid signature: **not** a twin. The switch proceeds to `switch_signature_prepass`, which deletes the forgery as today.
  - A failed read: a local fault (`Kept`-like). The predicate answers "held" and nothing is deleted. Local I/O is never evidence.
- No new field, flag bit, table or init parameter. `BlockEntry` stays 80 B and bit 7 stays free for Story 6.13.
- **As built (code review P1, P2, P3, P13, P15):**
  - There is no hash-inequality compare: FR11 already makes two entries at one sequence differ.
  - A same-creator candidate whose signature is invalid is `Twin::Forged`. The hold deletes it with its descendants as exact evidence, as the pre-pass would.
  - An underivable key (pre-seed trust only) is `Unknown`, and the candidate is held.
  - An `ancestor_at` fault holds.
  - Both blocks are read into one buffer.

**AC3 — The FR22 hold (FR70, FR22, §7.9 step 2, AR-002, AR-020; D3).**
- In `compare_and_switch`, every candidate that outranks the active branch (`switch_target`'s RAM ranking, unchanged) is checked in rank order. A candidate is **held** when:
  - its first divergent block is `ancestor_at(head, a.seq + 1)` and the active side's is `ancestor_at(active_head, a.seq + 1)`, where `a` = `common_ancestor(head)`; and
  - AC2 says the two blocks are twins.
- **Bound first (D3).** For each candidate, the RAM-only checks run before the hold's reads: `common_ancestor`, then `in_place_switch_allowed` (the FR58 bound), then the first divergent pair. A bound-refused candidate costs no read. It ends the loop, as today's `NotAdmitted` does; retrying the next candidate after a bound refusal is not 6.12's.
- A held candidate drops out, and the next-ranked candidate that outranks the active branch is compared. There are at most two, so ≤ 4 header reads and ≤ 2 creator-signature checks per call, each checked once (bit 5).
- When no candidate is left, nothing changes, as for `NotAdmitted`.
- The hold applies on every path into `compare_and_switch`: admission, the re-entry after a failed restore, and the restart comparison (`initialize_from_storage`).
- 6.12 has no verdict (6.13), so every twin is held. 6.13 adds the "unless the candidate carries a verdict for its twin" exception at this one site.
- Unaffected:
  - **Honest forks** (different creators at `a + 1`).
  - **Same-creator blocks on different parents.** They are never compared, because the first divergent blocks share `a`.
  - **Forward extension** of the active head ("the chain keeps extending").
- **Correction (2026-11-20, D5 review):** AR-026's "builds twice" case is **not** a twin. Its two evidence blocks lie on branches that fork inside `d`'s run, so they have different parents, which FR70 calls legitimate. The hold does not touch it.
- FR64: leave the refusal comment at the hold site (`// FR64 (Epic 11 LogSink): …`), following `switch_toward`'s pattern.

**AC4 — FR70 prevention goes to Story 8.3 (FR70, FR45; D5).**
- 6.12 adds no prevention code.
- `build_evidence_block` already cannot sign a same-parent twin:
  - `holds_own_evidence` (6.7 AC10) stops a second build over `d` while the first evidence block is held;
  - two builds at one tip are byte-identical.
- Block kinds do not compete, because fixed rules that follow from the earlier blocks decide every head extension. While the node's own child `B` of `T` is held, `T` cannot be its head again.
- The FR70 check (an explicit helper, or a structural invariant of the creator path) is decided and built by Story 8.3. Record that in the epics 8.3 reconciliation note (Task 2), together with this analysis. DEC-162's prevention owner becomes 8.3.
- `process_genesis` needs nothing: storage is empty.

**AC5 — Hand-offs, with owners recorded (D4, D6, D7).**
- **Intake detection + FR64 record (epic AC3)**: moves to Story 6.13, whose twin-vote emission is detection's first runtime consumer. Under D2 nothing in 6.12 reads a recorded conflict.
  - 6.13 calls the AC2 predicate at intake against the stored children of `P`.
  - The FR64 emission stays with 11.2.
  - Add a deferred-work row and an epics 6.13 reconciliation note.
  - The 6.13 note hands over three open points (D4):
    - a twin pair arriving before `P` (a `resolve_pending_tails` hook, or FR70's "needs `P` held");
    - whether to verify an unverified sibling at intake in Collecting (FR70 needs both signatures valid);
    - detection from a twin vote naming a block the node does not hold (FR71).
- **FR57 own-block exemption**: moves to Story 9.6, the story that builds FR57. Amend its ACs.
  - FR19 eviction (`ChainHeadsTable::evict_one`) and the FR58 reclaim (`reclaim_out_of_bound`) stay untouched. They are safe by structure: neither leaves the parent of a deleted own block as a tip the node could become head on (D6).
  - Record two residuals under AR-002 (D6): the FR5 fallback that deletes an own candidate head, and the R3 resurrection of a parent without its own child after a restart.
- **FR40 disputed flag**: moves to Story 10.1. The query body is `todo!` and `TransactionState::Confirmed` is a unit variant.
  - Amend the 10.1 ACs. Its `final` AC (DEC-182, I-48) already refers to "the disputed flag is clear", but no AC defines the flag.
  - The flag is computed at query time with the AC2 predicate (`&self`):
    - one RAM pass for side children of active blocks in `[S_head − H + 1, confirming seq]`;
    - then two header reads per such sibling, and a signature check only for an unverified sibling of the same creator.
  - **`final` ⇒ not disputed by construction.** A confirmation at depth ≥ `H` has an empty range. 10.1's `final` is then depth alone; the "disputed clear" clause is vacuous. Record that in the 10.1 note.
  - 6.13 adds "and the active chain carries no verdict for it" to the same computation.
- **Sequence-0 "twins"** (two node-#0 blocks #0) are not FR70 twins in practice. The single-genesis guard refuses the second with `DuplicateGenesis` before any comparison. Say so in FR70's PRD text (one clause).

**AC6 — Tests.**
- **chain-types:**
  - the preimage golden (AC1);
  - `build_signed` → `BlockView::signing_preimage` → `verify_signature` round trip under each scheme;
  - a payload byte flip and a header byte flip each break the signature;
  - a signature-field flip changes the hash but not the preimage.
- **Migrate the one hand signer.** `api/tests/proposer.rs` `a_block_with_bytes_after_its_payload_is_refused` signs the raw wire bytes. Re-sign it over the new preimage of the trailing-bytes view, or it passes vacuously on the signature. It must still be refused for its framing; assert the exact reason.
- Every `build_signed` user is transparent: about 60 sites across `api/tests/fixtures.rs`, `staged_validation.rs`, `snake_chain.rs`, `intake.rs`, the other `api/tests/*` files, genesis, proposer and `moonblokz-vote`. Confirm the suite is green without editing them.
- **Hold (`api/tests/switch.rs`):**
  - **Twin held:** a ready chain at head `y` (creator `c` on `P`). Admit `x` (creator `c`, parent `P`, different payload) and extend `x` until its branch outranks the active one. There is no switch, the active head is unchanged, and `x`'s branch is still stored and valued.
  - **Positive control:** the same with a different creator at `x`. It switches.
  - **Next-ranked:** a held twin branch plus an honest branch that also outranks the active one. The honest branch wins.
  - **Forged twin:** `x` claims creator `c` with an invalid signature. It is not held; the prepass deletes it (`Deleted`).
  - **Different parents:** `c` at `s` on `P'` ≠ `P`. Not held (FR21 decides).
  - **Deep twin:** the twin lies below a divergence point whose first blocks have different creators. Not held.
  - **Counters:**
    - exactly one `BLOCK_SIGNATURE_VERIFICATIONS` bump for `x` across two comparisons (bit 5);
    - exactly 0 for a candidate whose first block has another creator, where the creator compare happens first;
    - use an exact `assert_eq!` on the delta, never `>`.
  - **Read failure:** a failing storage read of either block is held, with nothing deleted.
  - **Restart:** `initialize_from_storage` over a tree holding the twin branch does not switch to it.
  - **Chain keeps extending:** an active-head child is still promoted while a twin branch is held.
- **AR16 replay (FR63):** one fixed stream with a twin, a different-parent same-creator block and an honest fork, run twice through `run()` (template: `evidence_verdicts_are_replay_deterministic`). Equal outcomes, head, branch value and entries.
- **Mutation checks** (back up, run, `cmp`-restore; never trust a killed run; parse `cargo test` without `-q`). Each mutant must fail at least one test:
  - N1: preimage `HEADER_SIZE` instead of `SIGNATURE_OFFSET`;
  - N2: drop the creator compare;
  - N3: drop the hash inequality;
  - N4: skip the candidate signature;
  - N5: return after the first held candidate.
  - **As run (code review P15):** N3 has no code (no hash compare). Added: N1b (hash the whole block), N1c (the signer skips the hash), N6 (`Unknown` does not hold), N7 (no bound-first return), N8 (no bit-5 mark), N9 (hold disabled), N10 (forged not deleted), N11 (index fault not held) and N12 (pre-pass local fault proceeds). All 13 are killed.
- **Rename the comparison-node fixtures named `twin`** (94 uses in `api/tests/switch.rs`, `forward.rs`, `window.rs`, `proposer.rs`; `approval.rs` / `support.rs` comments) to `replica`. The word now names the protocol object. No assertion changes.

**AC7 — Knowledge base (Task 2 opens it first; the code PR flips the status).**
- **PRD:**
  - FR70: the preimage clause per D1. Detection names 6.13 as the intake consumer (D4). Sequence 0 is handled by the single-genesis guard (AC5).
  - FR45: "signature over header plus payload" becomes the FR70 preimage.
  - FR9 Tier 1 text is unchanged.
  - FR40: one clause, the flag is computed at query time (D7).
  - FR57: the guard owner is 9.6.
  - FR index rows FR70, FR45 and FR64 (add FR70–72 to the list).
  - Provenance line.
- **Operating model:**
  - I-42 "built (6.12)", wording per D1;
  - §7.9 step 1 → "6.13 (intake call), predicate built (6.12)", step 2 → "built (6.12)", step 3 → "10.1";
  - §7.3 step 3 the twin hold → "built (6.12)";
  - §7.5 step 4 wording;
  - §2 deletion row: add FR57's own-block exemption (9.6).
- **Architecture:**
  - §3 / :583 twin paragraph: the hold sits in `compare_and_switch`'s candidate loop, not "before `switch_toward`"; detection is 6.13's.
  - §8: the creator-signature frame is no longer block-sized (DEC-136 note).
  - §6.2: bit 7 stays free.
- **Algorithm document:** "Block creator signature for the entire block" (`moonblokz-blockchain-algorythm.md` signature field) becomes the FR70 preimage.
- **Decision register:**
  - DEC-272..275 rows (Decisions);
  - DEC-162 and DEC-163 → `in force · done (6.12; DEC-272..275)` once the code merges;
  - DEC-136 note.
- **Risk register:**
  - AR-002 residuals: the FR19/FR58 own-block residual (D6), and the hold is per-candidate, not per-conflict.
  - AR-026 owner: correct "the equivocation case: 6.12, 6.13". The case is a different-parent rebuild by a non-honest proposer, outside FR70, and stays an accepted residual (DEC-204 local non-switch). An honest proposer cannot cause it: `holds_own_evidence` (6.7 AC10) refuses a second build over `d` while the first evidence is held (D5).
- Run `python3 -I /Users/slp/moonblokz/operating-model-built-check.py` after the flip.

**AC8 — Gates and footprint.**
- **Per scheme `S` ∈ {schnorr, bls-min-sig, bls-min-pk}**, under `bash -c` (zsh does not word-split):
  - `moonblokz-chain-types`: `cargo test --no-default-features --features S,block-size-2016` and `cargo clippy --all-targets … -- -D warnings`.
  - `moonblokz-blockchain`: `cargo test --lib --no-default-features --features S,block-size-2016` and clippy likewise.
  - `moonblokz-vote`, `moonblokz-mempool`, `moonblokz-configuration`: their suites per AGENTS.md, since they build blocks through chain-types.
  - `moonblokz-storage` `./run_tests.sh`.
- `cargo fmt --check` in every touched repo.
- `cargo +nightly miri test init_` in `moonblokz-blockchain`. Layout is unchanged; run it anyway as the standing gate.
- **Footprint**, `python3 tools/footprint/footprint.py --scheme S` for the three schemes, in the Task 1 path:
  - static RAM equal;
  - flash: the predicate, the loop and the guard, a few hundred bytes;
  - **stack: the roots through `verify_block_creator_signature` should drop.** Report each root's delta. `process_genesis` (the Core 1 peak) must not grow.
  - If any scheme's peak moves up, stop and report to the Project Lead before any re-fit.
  - Save as `story-6-12-review.footprint.json`.

## Decisions

**§0.1 (DEC-139) checks for all seven:**
- **Ratified principles touched:**
  - DEC-162 (definition, preimage, prevention, "no new durable state");
  - DEC-163 (hold, no freeze, disputed);
  - DEC-019 (a block is written before it is broadcast; validate before the write);
  - DEC-157 (a verified signature is marked, never re-verified);
  - DEC-152 / DEC-155 (FR22's RAM ranking, value → size → hash);
  - DEC-193 (try the next-ranked head);
  - DEC-136 (crypto frames own their buffers);
  - DEC-248 (PoP domain separation by message form);
  - DEC-266 (cite code by function).
- **Incremental mechanism:** none replaced. FR21's `branch_value` maintenance and FR22's RAM ranking stay; the hold filters after the ranking.
- **New state:** none. The rule "event-time information before new state" chose D2: the switch site already has both first divergent blocks in hand.

**D1 — The exact preimage: omit the signature field or zero it (RATIFIED (a), Project Lead, 2026-11-20; DEC-272).**
- Sources disagree:
  - PRD FR70 and DEC-162 say `header_without_signature ‖ H(payload)`.
  - I-42, the algorithm summary and the epic AC say "the header with the signature zeroed followed by `H(payload)`".
- The signature is the header's **last** field (`SIGNATURE_OFFSET = 58`), so "without" is a contiguous prefix.
- **(a) Recommended — omit:** `bytes[0..58) ‖ SHA-256(payload)`, 90 B for every scheme.
  - Matches FR70's literal text.
  - No zero-fill step; scheme-independent size.
  - The smallest verifier frame (90 + 32 B versus 2016 B today).
  - The twin proof (6.13) needs the same 58 header bytes plus the signature it verifies.
- **(b) Zeroed:** `bytes[0..HEADER_SIZE)` with the signature zeroed `‖ SHA-256(payload)`, 154 / 138 / 186 B.
  - The zero bytes add nothing cryptographically.
  - The size varies by scheme.
- Under both options, `H` = SHA-256 (`calculate_hash`), and the payload is the exact framed `[HEADER_SIZE..len)`.
- (a) rewords I-42, the summary and the epics text.

**D2 — Where twin knowledge lives (RATIFIED (a), Project Lead, 2026-11-20; DEC-273, with D3).**
- The epic says the conflict "is recorded for the FR22 comparison". FR70 / DEC-162 say it is known when the node "stores both twins", with "no new durable state". No KB text sizes a conflict record (system constraints §3.1 and operating model §6 have none).
- **(a) Recommended — no state; derive at the decision point.**
  - At FR22 the two first divergent blocks are in hand. Two header reads plus at most one signature check tell twin from fork.
  - Cost is bounded per call (≤ 2 candidates: ≤ 4 reads, ≤ 2 verifications once each), next to a switch walk that reads every block it replays.
  - Restart needs nothing rebuilt.
  - The same predicate serves 6.13's intake detection and 10.1's disputed flag.
- **A twin beside an old active block (Project Lead query, 2026-11-20).** (a) holds at any depth.
  - At arrival `[x]` is an inadmissible side head (`is_admissible`: a matured window admits a tip only at the active head's height), so nothing is read.
  - Once an extended twin branch outranks the active one, its common ancestor is still `P`, so the first divergent pair is `(x, y)` and it is held. Depth adds only the RAM `ancestor_at` walk.
  - `s ≤ S_head − H`: FR58 refuses the switch and the reclaim deletes the branch. `s = S_tail`: `P` is dropped, so `x` never connects.
  - What (a) does not give is knowledge at arrival. Its consumers are 6.13 (D4) and 10.1 (D7), and each computes it itself with the same predicate.
- **(b) A per-entry "has a same-creator sibling" RAM bit, set at intake.**
  - 0 B if placed in `BlockEntry`'s 2 B padding (bit 7 belongs to 6.13).
  - It needs reads at every admission that has a sibling, a rebuild pass at restart (the bits are RAM-only, so without it the hold silently lapses after a restart), and still a read when a parent has ≥ 3 children.
  - It makes `consider` RAM-only for held heads, but moves reads from the rare switch to the more frequent sibling admission.
- **(c) A ring of `(c, s, P)` conflicts.** New RAM (≥ 9 B per entry plus a cursor) breaks the 21 B / 101 B BLS margins, and needs a bound, eviction and a restart rule. Rejected.

**D3 — Where the hold sits and what a held candidate does (RATIFIED (a) with the bound-first order, Project Lead, 2026-11-20; DEC-273).**
- `compare_and_switch` returns after the first `switch_toward` outcome. Today it never tries the second candidate.
- **(a) Recommended — in `compare_and_switch`, over the outranking candidates in rank order.**
  - A held one drops out and the next is compared. This is DEC-193's spirit: a refused head does not shadow a valid one.
  - `switch_target` stays the RAM ranking; the reads happen only for candidates that already outrank the active branch.
  - DEC-193's own retry, after a `Deleted` switch, is `in force · 9.7` and not built (`SwitchOutcome`'s doc names 9.7). Shape the loop so that 9.7 only adds `Deleted` to the "try the next" outcomes. Do not build that retry here.
- **(b) Inside `switch_toward`, as a `NotAdmitted` next to the FR58 bound** (operating model §7.3 places it in the "Bound" gate).
  - Starvation: an attacker-extended twin branch that is the driver's best shadows every honest branch admitted alongside it, call after call.
  - Rejected. The §7.3 row is reworded instead.
- **(c) In `consider` / `switch_target`.** It would put reads into the side-branch driver's per-head loop (`forward.rs`, up to `MAX_BRANCH_COUNT` heads). Rejected.

**D4 — Intake detection and its FR64 record (RATIFIED (a), Project Lead, 2026-11-20; DEC-274, with D6, D7).**
- **(a) Recommended — hand the intake call to 6.13.**
  - Under D2 (a) nothing in 6.12 consumes an intake detection, and the FR64 sink is 11.2.
  - Code with no observable effect is §0-excluded.
  - 6.13's twin vote ("a member signs one twin vote for its first-adopted twin") is the first consumer, and it calls the AC2 predicate.
- **(b) Build intake detection now and surface it in `ReceiveBlockOutcome`.** That is a public variant with no consumer. Rejected.

**D5 — Prevention site (RATIFIED (b), Project Lead, 2026-11-20; DEC-275).**
- No ordinary block creation exists (Story 8.3). The only non-genesis signer is `build_evidence_block`, which is unreachable in production until Epic 8 (`cfg_attr(not(test), allow(dead_code))`).
- **That signer already cannot produce a same-parent twin.**
  - `holds_own_evidence` (`api/support.rs`, 6.7 AC10) releases the accumulator, and the builder returns `None` once any own evidence block descending from `d` is held, active or side. A second evidence block over `d` is never built while the first is in the tree.
  - Two builds at one tip before the first is stored are deterministic and give one block, one hash (FR11 duplicate, not a twin): the deterministic Schnorr nonce (zero aux), deterministic BLS, and late entries derived from the engine at the tip.
  - The first evidence block is written before it is broadcast (DEC-019, Epic 8), so it is held before anyone sees it.
- **Block kinds do not compete (Project Lead, 2026-11-20).** Which block a head extension gets is decided by fixed rules that follow from the earlier blocks. An honest node therefore never builds two kinds on one tip.
- What is left is a **second build on a tip the node has already extended**:
  - The node writes its own block `B` before broadcasting it (DEC-019), and `B` goes through the ordinary acceptance path, so its head moves to `B`.
  - While `B` is held, its parent `T` is not a tip. Neither a switch nor the FR2 acquisition can make `T` the head again.
  - A second, different child of `T` (for example an ordinary block with other mempool transactions after a restart) needs `B` deleted first. That is the D6 own-block-deletion question. It is also why FR70 pairs the check with FR57's no-evict rule: a tree scan cannot find a `B` that was deleted.
- **(b) Recommended — hand the FR70 check to 8.3,** with the analysis above recorded in the 8.3 note.
  - 8.3 builds the creator path and decides whether the check is an explicit helper ("the tree holds a child of this parent that I created") or an invariant that the path's structure already guarantees.
  - Amend the 8.3 ACs. DEC-162's prevention owner becomes 8.3.
  - Real protection depends on keeping own blocks (D6).
- **(a) Build the helper now and guard `build_evidence_block`.** It duplicates what `holds_own_evidence` already guarantees for that builder, and it protects only against a case that cannot exist before 8.3. Under §0 that is code with no production consumer today. Rejected on review.
- AR-026's different-parent case is not FR70's (see AC3 correction). Correct its owner text (AC7).

**D6 — The FR57 own-block exemption (RATIFIED (a), Project Lead, 2026-11-20; DEC-274). Analysis revised 2026-11-20 after D5.**
- After D5, prevention rests on one fact: while the node's own child `B` of `T` is held, `T` cannot be its head again. A self-twin needs `B` deleted **and** `T` left behind as a tip the node can become head on.
- **Each deletion path:**
  - **FR19 `evict_one`:** deletes the whole branch tip-backward until a shared block (another head passes through it, so it has another child) or an active block (which has an active child, or is the head, and then `B` would have been promoted). `T` never remains as a lone tip. Safe by structure.
  - **FR57 (9.6, PRD text):** evicts a single whole side branch back to the nearest shared or active ancestor, so it has the same shape as FR19 and is safe by structure too. The PRD's own-block exemption makes it stricter: the walk stops at `B`.
  - **FR58 reclaim:** removes forks at or below `S_head − H − 1`. Their parents lie outside the switch bound and can never become the head. Safe.
  - **Tail drop:** below `S_tail`. Outside FR70's scope ("above `S_tail`").
  - **FR5 fallback (unidentified offender):** deletes **exactly one block, the candidate head**. If that is the node's own `B` (for example a restart right after writing `B`, then a pass failure that names no block), `T` becomes the candidate head. A later Ready at `T` lets the node build again at `T + 1` with different mempool content: a self-twin. The FR5 deletion is the forward-progress mechanism (memory: FR5 durable deletion prevents the livelock), so exempting own blocks from it is not free.
  - **R3 resurrection (lazy deletion, Epic 6 reconciliation):** after a restart a released slot that was not overwritten comes back. `T` can return without `B` (whose slot was reused). Acquisition would have to pick that stale, shorter branch.
- **(a) Recommended:**
  - Hand FR57's exemption to 9.6 (amend its ACs; FR57's text already has it).
  - FR19 and FR58 unchanged, recorded as safe by structure.
  - Record the FR5-fallback and R3 paths under AR-002 as residuals. Both need a restart plus a further rare event, and both end in a twin that the D3 hold and 6.13's verdict handle like any other.
- **(b) Close the FR5 path now:** the fallback deletes the highest non-own block of the candidate, or none when the head is own. It changes FR5's forward-progress rule and risks the collecting ↔ processing livelock it exists to prevent. Not recommended without a livelock argument.
- **(c) Add an own-block exemption to FR19 eviction.** Unnecessary: FR19 is safe by structure (above).

**D7 — The FR40 disputed flag (RATIFIED (a), Project Lead, 2026-11-20; DEC-274).**
- **(a) Recommended — hand it to 10.1.** The query body is `todo!`; amend 10.1's ACs to add `disputed` and `final` (DEC-182).
- **(b) Change `TransactionState::Confirmed` now.** That is a public shape with no producer. Rejected.

## Tasks / Subtasks

- [x] **Task 1 — Baseline (AC8).**
  - Branch `story-6-12-twin-blocks` off `main` in `moonblokz-chain-types`, `moonblokz-blockchain` and `moonblokz-info`, each in its own directory (no worktree).
  - Record the three-scheme footprint at `b3256c6` / `92d6fab` in the workspace path.
  - Run the full test count per scheme (no `-q`).
- [x] **Task 2 — KB ratification PR first (AC7).**
  - `moonblokz-info`: DEC-272..275 rows, PRD FR70 / FR45 / FR40 / FR57 clauses, FR index, operating model rows with status "6.12", architecture, algorithm document, AR-002 / AR-026.
  - `epics.md` reconciliation notes under 6.12 (this file wins), 6.13 (the intake call; type-5 bit is bit 7 only, not "bits 6–7"), 8.3 (the helper), 9.6 (the exemption), 10.1 (`disputed` / `final`).
  - `deferred-work.md` rows for D4 / D6 / D7.
- [x] **Task 3 — Preimage in chain-types (AC1).**
  - The preimage function, `SIGNING_PREIMAGE_SIZE`, `BlockView::signing_preimage`, `build_signed` over it.
  - The `const` assert and the golden.
  - Bump nothing else. Commit `feat(chain-types): …`.
- [x] **Task 4 — Verifier (AC1).**
  - `verify_block_creator_signature` over `view.signing_preimage()`; the comment rewritten.
  - Migrate `a_block_with_bytes_after_its_payload_is_refused`.
- [x] **Task 5 — Twin predicate and hold (AC2, AC3)** in `api/switch.rs`. Keep `switch_target` RAM-only; the loop lives in `compare_and_switch`.
- [x] **Task 6 — (removed by D5 (b): prevention is Story 8.3's.)**
- [x] **Task 7 — Tests, the fixture rename and the mutation run (AC6).** List every migrated or renamed test in the Completion Notes. Never weaken an assertion.
- [x] **Task 8 — Gates, footprint, KB flip (AC8, AC7).**
  - `operating-model-built-check.py`; sprint-status.
  - Draft PRs against `main` in chain-types, blockchain and info, **never stacked**. Their bodies give the gates, the footprint table, the touched repos, a merge-together note (chain-types and blockchain must land together) and the protocol-compatibility note: no deployed device runs the chain, so no migration is needed (6.10 precedent).

### Review Findings

Code review 2026-11-20: three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor). 2 decision-needed, 15 patch, 2 defer, 7 dismissed.

- [x] [Review][Decision] **A held twin that is the side-branch driver's best hides every lower outranking head on driver-only comparisons (edge).**
  - `connect_side_branches` returns one best. On the Ready entry, restart, re-entry and merge paths (`[None, driver_best]`), dropping the held twin leaves no candidate. An honest head that outranks the active branch but ranks below the twin is compared only when it next extends.
  - Options:
    - (a) Accept: the honest head is compared at its next admission. Record it as an AR-002 residual.
    - (b) The driver returns its two best heads (RAM only; up to three candidates).
    - (c) On a held driver best, rescan `chain_heads` for the next outranking head (reads per outranking head).
  - **Resolved (a), Project Lead, 2026-11-20:** accepted and recorded as an AR-002 residual.
- [x] [Review][Decision] **AC8: the BLS peaks grew (auditor).** `bls-min-sig` `receive_block` / `initialize_from_storage` +16 B, `bls-min-pk` `process_genesis` +32 B, against "must not grow". The Core 1 gate holds under every scheme. Re-measure after the patches (P3 removes a nested 2 KB buffer).
  - Options:
    - (a) Accept the measured residual with the Core 1 gate holding, and record it in AC8 and the PR.
    - (b) Require zero growth: further restructuring, e.g. hashing into the block buffer directly.
  - **Resolved (a), Project Lead, 2026-11-20.** Re-measured after the patches: `bls-min-sig` `receive_block` / `initialize_from_storage` +24 B (peak 46 544, about 150 B of slack against the 58 368 B reservation), `bls-min-pk` `process_genesis` +32 B. Static RAM is unchanged and the Core 1 gate holds under every scheme. Saved as `after_review` in `story-6-12-review.footprint.json`.
- [x] [Review][Patch] **P1 — A proven-forged same-creator sibling is thrown away and verified again on the switch walk (edge + auditor).**
  - `twin_of`'s `Some(false)` becomes exact evidence. `twin_held` deletes `x`'s subtree as `PrePass::Invalid` does, and the candidate drops out: no second verification and no walk. The key is the shared prefix's, which is the DEC-273 argument.
  - Add an end-to-end test: a forged sibling stored while collecting is deleted at the Ready entry, with exactly 1 verification. [`api/switch.rs` `twin_of`, `twin_held`; `api/tests/twin.rs`]
- [x] [Review][Patch] **P2 — An `ancestor_at` error lets the candidate through, though the doc says a check that cannot complete holds (blind + edge).** Map `Err` to "held". `Ok(None)` (no active block above the ancestor) stays "not held". [`api/switch.rs` `twin_held`]
- [x] [Review][Patch] **P3 — `twin_of` keeps two 2 KB buffers live (its own and `header_at`'s), and the verifier's new comment is false (blind + edge + auditor).** Read `y` and then `x` into one buffer (DEC-136). Rewrite the `verify_block_creator_signature` comment: its frame holds the hash and the 90-byte preimage; callers' read buffers are live. [`api/switch.rs` `twin_of`; `api/step.rs`]
- [x] [Review][Patch] **P4 — `fr22_non_triggers_compare_nothing` and `fr22_comparison_reads_nothing` were not migrated (auditor).** Their forks are twins, so they now pass through the hold, and no test reaches `PrePass::Local`. Make them honest forks and restore the pre-pass local-fault coverage. [`api/tests/switch.rs`]
- [x] [Review][Patch] **P5 — `a_failed_read_holds_and_deletes_nothing` does not discriminate: with the hold off, the undo fails on the same read (blind + auditor).** Pin that the switch is never attempted. Add direct `Unknown` tests: `x`'s read fails, `y`'s read fails. [`api/tests/twin.rs`]
- [x] [Review][Patch] **P6 — `fr23_tail_advances_wait_for_the_commit` lost the "last descendant deleted" assertion in the re-index (blind).** Assert `blocks[5]` is deleted. [`api/tests/switch.rs`]
- [x] [Review][Patch] **P7 — The hand-signer test does not assert the exact reason (auditor, AC6).** Add `tier1_gate` → `Tier1Failure::MalformedPayload`. [`api/tests/proposer.rs`]
- [x] [Review][Patch] **P8 — The restart test ignores `initialize_from_storage`'s outcome (blind).** Assert `ResumedReady`. Document that FR2's lowest-hash pick decides which twin a restart resumes on (edge). [`api/tests/twin.rs`]
- [x] [Review][Patch] **P9 — `a_twin_of_the_active_block_is_held` never asserts that `x4`'s branch outranks, and has no deeper case (edge).** Assert the FR21 rank. After `a4`, extend the twin branch until it outranks again: still held (the "any depth" claim). [`api/tests/twin.rs`]
- [x] [Review][Patch] **P10 — Test docs that claim more or other than the test checks (blind + auditor):**
  - `fr22_side_extension…`'s `f3` is a side twin of `a3`; it is honest only against the active `g3`;
  - the evidence test says "held both times";
  - `fr23_signature_prepass` says "no read of the old head";
  - `same_creator_blocks_on_different_parents_are_not_held` should be documented as a guard against a predicate that matches any same-creator block at one sequence.
  [`api/tests/switch.rs`, `evidence.rs`, `twin.rs`]
- [x] [Review][Patch] **P11 — A stale comment: `genesis.rs` says `build_signed` signs "the full canonical block bytes with this field zero-filled" (edge).** [`api/genesis.rs`]
- [x] [Review][Patch] **P12 — `SIGNING_PREIMAGE_SIZE` is a public re-export with no consumer (auditor, §0).** Make it crate-private, and fold the one-caller private helper into `BlockView::signing_preimage`. [`moonblokz-chain-types/src/block.rs`, `lib.rs`]
- [x] [Review][Patch] **P13 — A missing key holds (`Unknown`), unspecified by AC2 (blind + auditor).** Document it in `twin_of`: it is reachable only under pre-seed trust, and a same-creator candidate is never switched to either way. [`api/switch.rs`]
- [x] [Review][Patch] **P14 — KB consistency (blind + edge + auditor).**
  - DEC-272 and the architecture say "built once"; correct to: the same bytes, signed in place, copied by the verifier, pinned by the round trip.
  - Rewrite architecture §8 row (2).
  - DEC-162's text still says "zeroed"; mark it amended by DEC-272.
  - The FR index says "above"; make it "at or above".
  - AR-002 and DEC-274 disagree on FR57. FR19 and FR58 are safe by structure; FR57 keeps its PRD exemption (9.6).
  - DEC-275's "cannot become its head again" needs "except the AR-002 residuals".
  - Align PRD FR70's prevention sentence with DEC-275.
  - AR-002's status cell: add the built marker, the new owners and "the hold is per candidate".
  - AR-026 cites DEC-274; it should be DEC-275.
  - §7.9 "On failure": add "or a DEC-205 re-entry".
  - Reword the epics 6.12 AC ("zeroed").
  - Add the missing deferred-work row for the hold's FR64 event (11.2).
- [x] [Review][Patch] **P15 — The story text lags the implementation (auditor):**
  - AC1: in-place signing, no zero-fill;
  - AC2: no hash compare, and a missing key holds;
  - AC6: define mutants N1–N9 as run, N3 having no code;
  - the Completion Notes.
- [x] [Review][Defer] **Node #0's 90-byte block preimage can parse as a chain-config content payload (count 1, an 86-byte value) at sequences ≥ 86·2¹⁶ with suitable bytes. Node #0 signs both with one key and no domain tag (edge).** — deferred, pre-existing: the full-block preimage had the same class. Domain-separating node #0's content signature is a cross-cutting crypto question; record it under the risk register.
- [x] [Review][Defer] **A `y` committed under pre-seed trust is never re-proved; a forged `y` anchors the hold (edge).** — deferred, pre-existing: the pre-seed zone trusts blocks by design (FR3). The hold only inherits that trust.

## What does not exist (do not assume it)

- **No block preimage helper and no golden vector.** `build_signed` zero-fills and signs the full block; the verifier copies 2 KB.
- **No twin type, flag, table or log.** There is no FR64 sink (Epic 11) and no `payload_type = 5` (6.13).
- **No `creator` in `BlockEntry`.** A creator costs a header read (`header_votes_at` / `header_at`, own 2 KB buffer).
- **No ordinary block creation** (8.3). `creator.rs`, `scheduler.rs` and `emit_scratch.rs` are skeletons.
- **No FR57 eviction** (9.6). A full table returns `Rejected(Unstorable)`.
- **No FR40 body** (10.1). `query_transaction_state` is a `NotReady` gate plus `todo!`, and `TransactionState::Confirmed` is a unit variant.
- **No retry in `compare_and_switch`.** AC3 adds the only one (held candidates). The DEC-193 retry after `Deleted` stays 9.7's.

## Dev Notes

### Why derive, not record

- The FR22 site already has `a`, so both first divergent blocks are children of `a`. Sibling-ness is free, and only the creator and the candidate's signature cost anything.
- A twin that never reaches FR22 is harmless to fork choice:
  - both twins on side branches;
  - an orphan pair before `P` arrives (FR70: detection "needs `P` held").
- Its other consumers (6.13 votes, 10.1 flag) run their own bounded checks with the same predicate.

### Code map (at `b3256c6` / `92d6fab`)

- **chain-types `block.rs`:**
  - the layout constants (`SIGNATURE_OFFSET` private = 58, `HEADER_SIZE = 58 + SIGNATURE_SIZE`, `PAYLOAD_OFFSET`);
  - `BlockView::{hash, payload, signature, serialized_bytes}`;
  - `BlockBuilder::build_signed` (the zero-fill-and-sign block);
  - `calculate_hash` (`hash.rs`, SHA-256).
- **Transaction sizes** (`transaction.rs`): `NODE_TRANSFER_SIZE = 5 + 32 + SIGNATURE_SIZE`; types 1 / 2 / 3. The block `version` is 1 (`process_genesis`, `genesis_block_zero`).
- **`api/step.rs`:**
  - `verify_block_creator_signature` (`#[inline(never)]`, the 2 KB copy today);
  - `verify_tx_signature`, which is unchanged: it zero-fills the transaction's own signature and does not use the block preimage.
- **`api/switch.rs`:**
  - `consider`, `switch_target` (RAM ranking);
  - `compare_and_switch` (callers: `receive_block`, the re-entry in `api/proposer.rs`, `initialize_from_storage` in `api/restart.rs`);
  - `switch_toward` (`common_ancestor` → `in_place_switch_allowed` → `switch_signature_prepass` → walk);
  - `common_ancestor`.
- **`api/mod.rs`:**
  - `ancestor_at` (RAM walk);
  - `header_at` / `header_votes_at` (the one header reader, own buffer);
  - `local_node_id`;
  - `SwitchOutcome`.
- **`api/proposer.rs`:** `build_evidence_block` (signs at `tip_seq + 1` on `tip_idx` as `local_node_id`, then `builder.build_signed`).
- **`blocks.rs`:** `BlockEntry` (80 B, size-asserted), flags 0–6 used and bit 7 free, `FLAG_SIGNATURE_VERIFIED`, `mark_signature_verified`.
- **Sibling scan template:** `delete_forks_at` (`api/window.rs`), 6.4's resolution stop (`parent_ref` children, then a creator read).
- **Fixtures** (`api/tests/fixtures.rs`):
  - `headed(seq, prev, creator, key, …, add)` builds a twin with a different payload;
  - `resign`, `reheader`, `key_of`;
  - `local_node`, `ready_genesis`, `two_creator_chain`;
  - `verified(bc, block)`;
  - counters in `crate::approval::test_seams`.

### Memory and binary size (system-constraints §0)

- **RAM:** 0 B static. `BlockEntry` stays 80 B.
- **Stack:** the verifier frame shrinks from about 2 KB to 90 + 32 B plus locals. The hold's header reads use the existing `#[inline(never)]` reader frame, which is already on the `receive_block` path.
- **Flash:**
  - one preimage function, shared by signer and verifier;
  - one predicate;
  - one candidate loop;
- **Runtime:**
  - The hold costs ≤ 4 reads and ≤ 2 verifications per `compare_and_switch` that has outranking candidates, each block verified at most once.

### Pitfalls

- **Payload length.** `H(payload)` must use the exact framed length. A block read from a padded durable slot must hash `[HEADER_SIZE..entry.len)`, never the slot. `view_retained` / `exact_view` already give that.
- **Do not verify `y`.** It is committed and its signature accepted (bit 6). Re-verifying it costs a BLS verification for nothing (DEC-157).
- **Compare creators before verifying `x`.** An honest fork must cost 0 verifications (AC6 counter test).
- **A read failure is not evidence** (6.3, 6.7). "Held", nothing deleted, no flag set.
- **The fixture rename is mechanical.** Run the full suite before and after, with equal counts.
- **Three schemes:** `HEADER_SIZE` differs per scheme; the preimage does not. Fixtures must not hard-code 122.
- **No stacked PRs.** chain-types and blockchain land in one sitting; the blockchain PR states the pairing.

### Divergences found (report, do not resolve silently)

1. **Preimage wording.** FR70 / DEC-162 say "without", while I-42, the summary and the epics say "zeroed". FR45 says "header plus payload", and the algorithm document says "the entire block". D1 settles all of them.
2. **"Recorded" conflict vs. "no new durable state".** No KB size or lifetime exists for a record (D2).
3. **The §7.3 / architecture text puts the hold "before `switch_toward`"** in the Bound gate. D3 (a) puts it in the candidate loop.
4. **FR57's own-block exemption** is in FR57, FR9 and DEC-162, but missing from operating model §2 and from the Story 9.6 ACs (D6).
5. **FR40 `disputed`** is in the PRD and DEC-163, but no Story 10.1 AC defines it. 10.1's `final` AC presupposes it (D7).
6. **The disputed condition's bound.** FR70 / FR40 / DEC-163 say "within the FR58 switch bound"; the FR index row and §7.9 step 3 omit it. Fix the two KB rows.
7. **Epics 6.13** says type 5 takes "a third bit from the free bits 6–7". Bit 6 is `FLAG_SIGNATURES_ACCEPTED` (DEC-259), so only bit 7 is free.
8. **The architecture §8 / DEC-136 "block-sized signature preimage" frame** predates FR70.
9. **FR64's index row** omits FR70–72, and the defmt level table places no twin event.

### Out of scope

- The twin vote, `0x0A`, the evidence block (`payload_type = 5`), the verdict and its exception to the hold, the FR72 exclusion, and intake detection: all **6.13**.
- The disputed flag: **10.1**.
- The FR57 guard: **9.6**.
- Ordinary creation: **8.3**.
- FR64 emission: **11.2**.

### Project Structure Notes

- Commits: `feat(chain-types): …`, `feat(blockchain): …`, `test(blockchain): …`, `docs(info): …`. Each ends with a `Story 6.12 (ACn).` trailer and `Co-Authored-By`.
- Branch `story-6-12-twin-blocks` in each repo.

### References

- `epics.md` Story 6.12 and 6.13, and Epic 6 header E6-5 / E6-6.
- PRD: FR70 (§"Equivocation (Twin Blocks)"), FR71, FR72, FR40, FR45, FR57, FR58, FR22, FR21, FR9, FR63, FR64.
- Operating model: §7.9, §7.3 step 3, §7.5 step 4, §2 deletion row, I-42, I-48.
- Decision register: DEC-162, DEC-163, DEC-164, DEC-136, DEC-157, DEC-182, DEC-193, DEC-248, DEC-259, DEC-266.
- Risk register: AR-002, AR-020, AR-026.
- Architecture: the twin paragraph, §6.2, §8.
- `deferred-work.md`:
  - 6.4's `kind = 1` ring item (6.13's);
  - the single-genesis-guard items from 4.4 and 6.10;
  - the FR57 / 9.6 items;
  - the FR64 / 11.2 rows.
- Story files:
  - 6.2 D4 / D6;
  - 6.3 (hold before the walk);
  - 6.4 resolution stop;
  - 6.7 D1 cost 2 (AR-026);
  - 6.10 review (counter, isolation and KB-completeness lessons).

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), dev-story 2026-11-20.

### Debug Log References

- Baseline (Task 1, `b3256c6` / `92d6fab`): blockchain 533 tests × 3 schemes, chain-types 93 + 9 doc × 3; footprint (schnorr) blockchain flash 76 824 B, RAM 108 528 B, `receive_block` 18 660 B, `process_genesis` 23 420 B, margin 4 373 B.
- First hold run: 15 existing tests failed (14 `api/tests/switch.rs`, 1 `api/tests/evidence.rs`). Their forks were FR70 twins: same creator at the first divergent block (e.g. `heavier_sibling`, "node #1's sibling of `a3`", where `a3` is node #1's). In the two-node fixture world no higher-valued sibling by another creator exists at that point, so each fork had to be rebuilt as an honest one.

### Implementation Plan

- `chain-types`: one private `signing_preimage(header, payload_hash)`, the public `BlockView::signing_preimage`, `SIGNING_PREIMAGE_SIZE` (90) with the DEC-248 length assertion; `build_signed` signs it. The zero-fill of the signature field before signing was dropped (the buffer starts zeroed and the field is no longer signed).
- `api/switch.rs`: `Twin { No, Yes { verified_now }, Unknown }`; `twin_of(&self, x, y)` (header read of `y`, read of `x`, creator compare first, signature only when the creators match and bit 5 is unset); `twin_held(&mut self, head)` (common ancestor → FR58 bound → first divergent pair → `twin_of`, marks bit 5); `unheld_switch_target` wraps the unchanged `switch_target`, dropping a held head from the candidates. `compare_and_switch` calls it.
- No hash-inequality compare: two entries at one sequence never share a hash (FR11), so the story's mutant N3 has no code to mutate (6.10 lesson: no dead compares).
- No `key_is_branch_independent` gate in `twin_of`: `y`'s creator is seeded on the shared prefix, so the active-head key is every branch's key.

### Completion Notes List

- **AC1 / DEC-272 — preimage.**
  - `chain-types`: `BlockView::signing_preimage` and `SIGNING_PREIMAGE_SIZE` (90).
  - `build_signed` signs in place: it writes `H(payload)` into the signature field and signs `data[..90]`. With a separate preimage buffer, `bls-min-pk` `process_genesis` grew 120 B; in place it grows 32 B.
  - Assertions: the length differs from `NODE_TRANSFER_SIZE` (DEC-248), and it fits in the header.
  - The verifier hashes the payload and verifies 90 B; its 2 KB copy is gone.
  - The one hand signer, `a_block_with_bytes_after_its_payload_is_refused`, now signs the new preimage and asserts its signature is valid. Its refusal is the framing's, not the signature's.
- **AC2 / AC3 / DEC-273 — the hold.**
  - Built: `Twin`, `twin_of(&self)`, `twin_held` and `unheld_switch_target` in `api/switch.rs`.
  - `switch_target` is unchanged (RAM ranking). Order: RAM checks first, then one header read of `y`, a read of `x`, and a signature check only on a creator match with bit 5 unset. The caller marks bit 5.
  - `twin_held` is `pub(super)` for the bound test, as `switch_toward` is.
  - No hash-inequality compare: FR11 makes it impossible, so mutant N3 has no code.
  - No `key_is_branch_independent` gate: `y`'s creator is seeded on the shared prefix.
- **Fifteen existing tests switched across twins** (a sibling by the active block's own creator, e.g. `heavier_sibling`). Migrated to honest forks with a different creator at the divergence point. A fork subagent did fourteen; I reviewed them and did the evidence and local-failure cases.
  - `fr22_side_extension_and_fork_that_outrank_switch`: node #0's `g3` (worth 0), node #1's `g4`. The forged fork moves to #3, node #1's. "a tie lost by hash" now reads "a lower value".
  - `fr22_admissibility_follows_the_w6_window`: `s103` / `n105` are node #7's. Node #0 is the only keyed node on the W6 segment, so the refusal is now `UnseededActor`, not I-09. The intent, "the replay refuses the forged branch and deletes it", stays.
  - `fr23_switch_matches_a_fresh_node_on_the_new_chain`: `zero_tip_chain` at depth 1 (literal: `branch_value_of(a3)` 1005 → 0) and `honest_depth_two` at depth 2.
  - `fr23_replay_resolves_utxo_against_the_new_chain`: node #0 / node #1 roles swapped. `n4` wins by value instead of size; part 2's `x5` is at 2015.
  - `fr23_seed_sources_are_restored_by_the_backward_scan`: `n3` is node #1's.
  - `fr23_replay_checks_key_uniqueness_on_the_new_branch`: part 1 on the zero-tip chain. Part 2 moves to #3, because a #2 fork cannot be honest with only node #0 registered.
  - `fr23_evidence_restores_and_deletes_the_offender`, `fr23_switch_survives_a_restart`: zero-tip chain.
  - `fr23_restore_failure_reenters_collecting`: `reads_left` 2 → 3, because the twin check reads `a3`'s header once.
  - `fr23_restore_failure_on_the_new_branch_reenters_collecting`: `failing_zero_tip_chain`.
  - `fr23_admission_order_does_not_change_the_outcome`: `honest_depth_two`.
  - `fr23_signature_prepass`: attempts 0 → 1 (the twin check's header read). Part 2 moves to #3 / #4.
  - `fr23_replay_binds_against_the_horizon`: a W6 base registering node #1 in `b3`.
  - `fr23_tail_advances_wait_for_the_commit`: the fork moves from `b2` to `b3`. Literal: window (3,8) → (4,9), head #8 → #9, indices +1.
  - `evidence::a_switch_judges_the_evidence_of_the_new_branch`: `e` and `e'` were the proposer's two children of `d`, a twin.
    - Split in two. `a_second_evidence_of_one_deviation_is_a_held_twin` asserts the hold: FR21 ranks the twin branch first at `e'` or `x8` depending on the scheme; `e'` is never judged.
    - `a_switch_judges_the_evidence_of_the_new_branch` is now an honest fork: proposer 4's `d4, e4, x8` against proposer 2's `d2, e2`. Its walk-coverage assertions are kept.
  - `fr23_local_failures_keep_the_candidate`: still passed, but vacuously, through the hold. Parts 1, 2 and 4 now use honest forks. Part 1's read count is 2 → 3; part 4 moves to #3. A mutation without the read fault confirmed part 4 is not vacuous.
  - New fixtures: `real_after`, `valued_by` (fixtures.rs); `zero_tip`, `zero_tip_chain`, `failing_zero_tip_chain`, `faulty_zero_tip_chain` (replacing `faulty_two_creator_chain`), `honest_depth_two`, `full_w6_genesis_with_node_one`, `w6_node_one_prefix`, `seeding_balance_block` (switch.rs).
  - `failing_genesis` and `failing_two_creator_chain` move to fixtures.rs, now shared with twin.rs.
- **New tests** (`api/tests/twin.rs`, 9):
  - held twin (also once extended; the chain keeps extending);
  - honest fork switches;
  - held twin yields to the next-ranked candidate, with its bit-5 mark;
  - different parents not held;
  - exact verification counters;
  - failed read holds;
  - restart comparison holds;
  - a bound-refused candidate reads nothing;
  - AR16 replay.
- **Rename:** the comparison nodes `twin` → `replica` in `forward.rs`, `switch.rs` and `window.rs`. The domain uses stay. window.rs's "forged twin of the winner" now reads "forged sibling".
- **Mutation run** (backup, `cmp` restore, full suite, no `-q`): N1, N1b, N2, N4, N5, N6, N7, N8 and N9 all killed. N7 (bound-first) survived at first and is killed by the added bound test.
- **Gates:**
  - blockchain 543/543 under schnorr, bls-min-sig and bls-min-pk (was 533);
  - chain-types 97 + 9 (was 93 + 9);
  - clippy `-D warnings` clean and `cargo fmt --check` clean, both repos;
  - Miri `init_` 6/6;
  - dependents unchanged and green: vote 60, mempool 33, configuration 70 + 1, config-encoder 25, storage `run_tests.sh`;
  - no `embassy` / `alloc` in the dependency tree.
- **Footprint** (`story-6-12-review.footprint.json`, same path): static RAM equal under every scheme.
  - Flash: +424 / +464 / +380 B.
  - schnorr: `receive_block` −296 B, `process_genesis` −1 800 B.
  - BLS: `receive_block` / `initialize_from_storage` +16 B (the twin check's frame beside the walk).
  - `bls-min-pk` `process_genesis` +32 B, its peak.
  - The Core 1 gate holds under every scheme and no re-fit is needed. `bls-min-sig`'s reservation equals its requirement, with about 160 B of peak slack left.
  - **Reported to the Project Lead (AC8):** these are upward moves of a scheme's peak, by 16 and 32 B.
- **KB:**
  - Ratification PR petersallai/moonblokz-info#87: DEC-272..275, PRD, FR index, operating model, architecture, algorithm documents, AR-002, AR-026.
  - The same PR's built flip: I-42 built; §7.9 steps 1 and 2; §7.3 / §7.5; DEC-272 / DEC-273 done. `operating-model-built-check.py` reports 0 findings, down from 3 pre-existing on `main`, which were fixed as conformance.
  - epics notes under 6.12, 6.13, 8.3, 9.6 and 10.1; deferred-work rows.
- **PRs (draft, against `main`, merge together):** petersallai/moonblokz-chain-types#10, petersallai/moonblokz-blockchain#42, petersallai/moonblokz-info#87.

### File List

- moonblokz-chain-types: `src/block.rs`, `src/lib.rs`
- moonblokz-blockchain: `src/api/step.rs`, `src/api/switch.rs`, `src/api/tests/mod.rs`, `src/api/tests/twin.rs` (new), `src/api/tests/switch.rs`, `src/api/tests/evidence.rs`, `src/api/tests/fixtures.rs`, `src/api/tests/proposer.rs`, `src/api/tests/forward.rs`, `src/api/tests/window.rs`
- moonblokz-info: `moonblokz-blockchain-prd.md`, `moonblokz-blockchain-prd-fr-index.md`, `moonblokz-blockchain-operating-model.md`, `moonblokz-blockchain-architecture.md`, `moonblokz-blockchain-algorythm.md`, `moonblokz-blockchain-algorithm-summary.md`, `moonblokz-decision-register.md`, `moonblokz-algorithmic-risk-register.md`
- _bmad-output: `planning-artifacts/epics.md`, `implementation-artifacts/deferred-work.md`, `implementation-artifacts/sprint-status.yaml`, this story file
- workspace root: `story-6-12-review.footprint.json`

## Change Log

- 2026-11-20 — Created by create-story. D1–D7 proposed (a), awaiting Project Lead ratification.
- 2026-11-20 — D1 ratified (a). D2 queried for a twin arriving beside an old active block: the hold still applies (common ancestor = `P` at any depth; the branch is inadmissible until it reaches the active head, so nothing is read before then; out-of-bound and below-tail cases are refused by FR58 / never connect). Recorded under D2.
- 2026-11-20 — D2 ratified (a).
- 2026-11-20 — D3 ratified (a), with the FR58 bound check (RAM) ahead of the hold's reads; a bound-refused candidate ends the loop as today.
- 2026-11-20 — D4 ratified (a); the three intake-detection open points go to the 6.13 note.
- 2026-11-20 — D5 re-examined before ratification: `holds_own_evidence` (6.7 AC10) already stops a second evidence build over `d`; AR-026's case has different parents, so it is not a twin. Recommendation changed to (b), the generic guard to 8.3. AC3 / AC7 corrected; AC4, its tests, N6 and Task 6 to be rewritten once D5 is ratified.
- 2026-11-20 — D5: the Project Lead noted that fixed rules derived from the earlier blocks decide every head-extension competition. The "competing kinds" danger is withdrawn; the remaining gap is own-block deletion (D6).
- 2026-11-20 — D5 ratified (b): AC4 becomes the 8.3 hand-off; the prevention tests, N6 and Task 6 are removed.
- 2026-11-20 — D6 re-analysed after D5: FR19 / FR57 / FR58 are safe by structure (whole-branch eviction to a shared or active ancestor). The remaining self-twin paths are the FR5 single-head fallback and R3 resurrection, both recorded as AR-002 residuals.
- 2026-11-20 — D6 ratified (a).
- 2026-11-20 — D7 ratified (a). `final` ⇒ not disputed by construction (empty range at depth ≥ `H`); the AC2 predicate is `&self` so 10.1 can reuse it. All decisions ratified.
- 2026-11-20 — dev-story: preimage (chain-types), verifier and FR22 hold (blockchain), 15 tests migrated to honest forks, 9 new twin tests, mutation run, gates and footprint green; KB ratified and flipped; draft PRs chain-types#10, blockchain#42, info#87. Status → review.
- 2026-11-20 — Code review (three layers): 2 decisions (1a, 2a), 15 patches applied, 2 deferred, 7 dismissed. 546/546 under all three schemes; 13 mutants killed; footprint re-measured (Core 1 gate holds). PRs updated. Status → done.
