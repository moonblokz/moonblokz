# Story 12.5: RP2040 Creation and Deadline-Registry Timing Bench (NFR1; DEC-510)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **RATIFIED (Project Lead, 2026-12-19): D1 (a) → DEC-531. Task 0 done (KB PR #126, register row in the Epic 9 reconciliation PR: the register's §7 tail is the same edit, so a separate PR against `main` would conflict; not stacked). Dev-story starts with Task 1.** Next free register numbers: **DEC-532**, **O-056**.
>
> **Baselines (2026-12-19, `main` after Story 8.7 and the Epic 9 reconciliation):**
>
> | Repository | `main` | Role |
> |---|---|---|
> | `moonblokz-node-rp2040` | `ea37348` | the bench binary (`src/bin/bench.rs`, feature `bench`), `tools/bench/`, `tools/footprint/` |
> | `moonblokz-blockchain` | `d4c56be` | test-only: the generator (`src/api/tests/bench_inputs.rs`); no production change |
> | `moonblokz-node-runtime` | `80ffc3b` | read-only (`node_seed`, the in-place init the bench repeats) |
> | `moonblokz-crypto-lib` | `9f6a3d3` | read-only (`CryptoTrait::sign`, timed directly by the bench) |
> | `moonblokz-storage` | `7270b6b` | read-only |
> | `moonblokz-info` | `923d4bb` (`main`); PR #126 open | Task 0 / Task 7 KB rows |
> | `rp-usb-console` | `b87a123` (on `github/main`) | read-only |
> | `hw-run-12-1/` | not in git | the unattended flow's helpers (`/BS`, `/RS`, flash-nuke) |
>
> **Verified at create-story (2026-12-19):** the 12.3 generator passes its host self-check on today's `main` under all three schemes (`cargo test --release --lib --no-default-features --features S,block-size-2015 bench_inputs -- --ignored`: 1 passed each; `inputs.bin` 47 353 / 45 465 / 58 101 B), and the bench binary builds (`schnorr`, `--features bench --bin bench`). The 12.3 tool chain is intact after Epic 8; this story extends it.

## Story

As the Project Lead,
I want the creation path and the deadline registry that Epic 8 built measured on the RP2040 before Epic 9 adds more terms to the same roots,
so that the roots' repeated per-call work is ruled on hardware numbers, not host extrapolations.

## Context

**What the epic asks (epics.md Story 12.5, DEC-510, DEC-529).** Extend Story 12.3's bench (DEC-418) and run it unattended under `schnorr`, `bls-min-sig`, `bls-min-pk`. It must report the RP2040 time of:
- one `on_tick` block creation: the FR45 fill at a full mempool, signing, and admission of the own block;
- `next_call` / `settle_call` with every registry term armed: creation, pacing release, replenishment, evidence emission, grace;
- the grace arm: `settle_grace` with the support evaluation at an expiry;
- the twin conflict scan: `due_twin_fact` over a full `H` window.

The footprint run must show the production firmware unchanged. It also reports whether `apply_transaction`'s `bls-min-sig` frame (1 492 B, against 812 / 404 B) lies on the node ELF's deepest task-poll path (DEC-529). The closure marks the deferred-work timing items with their figures, and the Project Lead then rules whether the registry's repeated work is shared inside one root. O-040 (ID 31's grace default) is not ruled here.

**What create-story found (F1–F4 shape D1 and the bench increment).**

- **F1 — The 12.3 bench cannot express time-driven state.** The bench is `src/bin/bench.rs` with records IDENTITY, MARK, BLOCK, TX, SUPPORT, RESTART and ERASE.
  - **No tick.** It calls only `receive_block`, `receive_transaction`, `receive_support` and `initialize_from_storage`. There is no `on_tick` record.
  - **Every term is always due.** Every record runs at `virtual_now(idx) = (idx + 1) << 32` ms, about 50 days apart. Every Epic 8 term (FR46's creation trigger (b) at `t_accept + ID 1`, FR9 pacing, the grace expiries, the replenishment jitter) is therefore always due at the next record. A state with a term armed but not yet due cannot be built.
  - **One fixed identity.** The identity is the first record for the whole file: node 15, deliberately never registered (never a subgroup member). Creation, though, needs the local node registered with its key and at the top of the head's creator order (`api/creation.rs` `creation_gate_open`: DEC-440, DEC-446).
- **F2 — The registry is private, and no state arms every term at once.**
  - **Private calls.** `settle_call` and `next_call` (`api/schedule.rs`) are private and run at the end of every state-changing root. DEC-415 therefore applies: they are measured by difference between public calls.
  - **The creation and evidence terms exclude each other.** `creation_instant` needs `creation_gate_open`, which requires no open run. `evidence_tip` (`api/proposer.rs`) needs the local node's own run with a complete accumulator.
  - **The replenishment term needs a short fill.** It is armed only while the fill is below ID 20's threshold (`replenishment_below`). The creation term is then trigger (b)'s instant, not `now`.
  - **Twin scan placement.** `creation_instant` runs `due_twin_fact` before `fill_bound`. A due fact block returns `now` and skips the fill, so the scan is timed in its "candidates, none due" state.
  - **Result.** Two maximal states exist, not one:
    - **Direct case:** recovery, creation at trigger (b), release, grace, replenishment, and the twin scan with candidates.
    - **Run case:** recovery, evidence, release, grace (run case: `fill_level` at `P_g`), replenishment.
- **F3 — One deferred-work item is partly moot.**
  - **1068's `twin_retry_due` is gone.** Story 8.7 (DEC-503) removed the twin hold, rounds and retries. The grace arms today are:
    - `settle_grace`, with `fact_due_direct` → `due_twin_fact` and the run case's `fill_level`;
    - `sibling_due`: one header read and one `vote_projection` while another proposer's run is open (`api/sibling.rs`);
    - `grace_admits`: one `vote_projection` in the run case;
    - `grace_tick`: the expiry's support arm (`api/grace.rs`).
  - **1053's "`fill_bound` twice" is now once in `settle_call`.** `settle_replenishment` passes its fill to `settle_grace`. The second pass is in `creation_instant`, so the root's count stays two while the creation gate is open.
- **F4 — The creation path's cost shape.**
  - **Fill before trigger.** `on_tick` → `create_own_block` → `create_block` → `assemble` runs the whole greedy fill before checking the triggers. Each included candidate runs `apply_transaction` on the derivation. A set verified bit skips its signatures (DEC-374), and every applied transaction is inverted afterwards.
  - **`FillShort` costs a full fill.** When trigger (a) by the exact fill and trigger (b) both fail, the tick still pays the fill and returns `Creation::FillShort`. The RAM bound `fill_bound` can reach the threshold while the exact fill does not.
  - **Signing.** It is one `CryptoTrait::sign` in `build_signed_into`. Schnorr signing is 163 ms on the board (DEC-249, system constraints §2.1). *Corrected at dev-story:* BLS signing was timed on the board too, in DEC-249's `crypto_timing` firmware (2.02 s / 4.07 s, crypto implementation §Measured costs); what was missing was the figure inside the chain's creation path.
  - **Admission.** `admit_created` runs the per-block step through the own core (DEC-446).
  - **Evidence emission.** `emit_evidence` builds the approval evidence into a 4.4 KB block slot. On `bls-min-sig` this made the tick the node's deepest task root: deferred-work 1046, peak +520 B, margin 21 034 B.
  - **The grace-expiry support call was never timed on the board.** DEC-417 left it to Story 8.5, which ran no hardware.

**What the hardware runs so far measured** (12.3 `tools/bench/results/summary.md`; system constraints §2.1):

| Measurement | Schnorr | `bls-min-sig` | `bls-min-pk` |
|---|---:|---:|---:|
| One signature verification | 236 ms | 13.4 s | 14.2 s |
| One block read + parse (W16 fit) | 1.72 ms | 2.25 ms | 1.81 ms |
| Non-member support (walk + ranking, no signature) | 7.6 ms | 7.7 ms | 8.0 ms |
| One approval-evidence check at `r_eff = 40` (DEC-423) | ~15 s | ~1.5 min | ~1.2 min |
| Bench painted Core 0 high-water | 35 604 B | 61 952 B | 64 128 B |

Pitfalls from 12.1–12.3:
- Lines over 255 B are truncated, and bursts over 10 lines are dropped: pace the output.
- `/BS` can take over 30 s while Core 0 is inside a BLS verification (`bench.py` waits 60 s and retries once).
- `/BS` has twice left the board off USB; it then needs a replug with BOOTSEL held.
- Run scheme loops under `bash -c`.
- A BLS run takes about 1 h 45 min per scheme.

## Acceptance Criteria

Notation:
- **Unit time:** as in Story 12.3, the RP2040 time of one repetition of a per-item operation.
- **Term increment:** the time one more armed registry term adds to the same cheap root at the same state (D1).
- **Count model:** the number of units a path performs at `W = 500`, `H = 50`, `MAX_BLOCKS = 600` and the production profile, read from the code's loop bounds and cited by function.
- **Full-size figure:** count model × unit time.

1. **Bench increment (D1; the 12.3 contract extended, backward compatible).**
   - **New record kinds:** `0x13` TICK (`on_tick`) and `0x22` CLOCK (payload `now` u64 LE). From a CLOCK record to the session's end, every record runs at that `now`; a later CLOCK sets a new value. Without CLOCK, `virtual_now(idx)` applies as today.
   - **Identity per session:** an IDENTITY record is also accepted before an ERASE, and that ERASE initialises the storage with the new identity.
   - **NextCall reporting:** every `R` line of a TICK record, and of a TX record inside a CLOCK session, also prints the returned `NextCall` (`next=<t>` or `next=idle`). The generator's self-check asserts the same value.
   - **TICK outcome codes:** 1 `Idle`, 2 `RelayReleasedBlock`, 3 `SendCreatedBlock`, 4 `SendSupport`, 5 `SendParentRecoveryRequest`, 6 `SendMempoolReplenishmentRequest`.
   - **Sign series:** a direct `CryptoTrait::sign` series (n = 8 over a 32-byte message, like the SEED series) runs at start-up.
   - **Unchanged:** the existing 12.3 records give the same outcomes as before. The production binary and its footprint are unchanged (AC5).
2. **Creation inputs and times (the epic's first item).** The generator adds a creation session. The local node is registered with its key and is the creator-order top of the head, as in Story 8.3's `creator_chain`. The mempool is filled to its production capacity (128 entries or 20 160 B) with valid transactions, and the session's CLOCK places each call. Per scheme, the bench reports:
   - (i) an `on_tick` that creates a block at trigger (a) from the full pool (`SendCreatedBlock`);
   - (ii) an `on_tick` whose exact fill falls short (`FillShort`, `Idle` or the next term), which costs the same fill without signing or admission;
   - (iii) an `on_tick` at trigger (b) with a small pool;
   - (iv) the sign series of AC1.

   Derived by difference (each states its two measurements):
   - signing plus own-block admission, as (i) − (ii);
   - the fill per included candidate, from (i) and (iii) against their included counts;
   - the walk per skipped candidate.
3. **Registry times (D1; the epic's second item).** In CLOCK sessions, one cheap root is timed repeatedly: a transaction refused before any signature check (a reference more than `W` above the active head's sequence, `Rejected` in `classify_transaction` step 1; it touches no state). A duplicate transaction is not cheap: `DuplicateInMempool` is decided after the per-transaction Tier 1, one signature verification (dev-story finding, 2026-12-19). Between repetitions the session arms one more term, and the following repetition measures it. The arming order:
   - **Direct case:**
     - (0) none;
     - (1) parent recovery: a Stored head awaiting its parent;
     - (2) creation at trigger (b), with the gate open and a candidate below the threshold;
     - (3) pacing release: a held child, `Deferred`;
     - (4) grace armed;
     - (5) replenishment scheduled;
     - (6) the twin scan with held-sibling candidates in `[f − H, f − 1]` but no fact block due, at 0, 1 and 2 candidates.
   - **Run case:** the local node's own open run with a complete accumulator, so the evidence term is armed, with the terms above that can co-exist with it.

   Each step's increment is the term's cost at that state, with the RAM passes over `MAX_BLOCKS` at full size (the production profile), and the root's NextCall shows the term is armed. Reported per scheme: every increment, the two maximal states' totals, and the count model of each term at full size: header reads, fill passes, `vote_projection` rewinds, and the scan's per-candidate reads (1053, 1062).
4. **Grace and support arms (the epic's third item; F3, F4).** Per scheme:
   - an `on_tick` at a grace expiry that emits the support (`SendSupport`, `grace_tick` with the support evaluation), at two subgroup sizes, giving the per-member slope and the count model at a full subgroup (`r = 40`, `2r − 1 = 79` members; DEC-417's method);
   - one root with `sibling_due` evaluated (another proposer's run open, the local node below the top within `k(now)`);
   - one root with `grace_admits` in the run case;
   - the evidence-emission tick (`emit_evidence`, `SendCreatedBlock` of the approval evidence).

   1068's `twin_retry_due` part is reported moot (DEC-503).
5. **Footprint (DEC-529; 1046).**
   - `footprint.py --scheme S` on the production build gives identical flash, static RAM, pool and node peak before and after, compared in the same path.
   - `footprint.py --bench-inputs` gives the bench ELF's entry-point peaks with `on_tick` added. The DEC-327 VM-mnemonic gate passes on the bench ELF.
   - The production node ELF's deepest task-poll path is printed per scheme. The story states whether `apply_transaction` lies on it under `bls-min-sig`; if it does, deferred-work 909 reopens as a RAM item for the Project Lead (DEC-529).
   - The 1046 evidence-emission frame is re-measured on the same run.
   - The blockchain task pool's size is reported (1058's `size_of::<Blockchain>` stand-in).
6. **Unattended runs.**
   - `tools/bench/bench.py` and `analyze.py` handle the new kinds.
   - Every scheme passes end to end with all records as expected. A reset or halt fails the run with its last line (12.3's checks).
   - A silent Core 0 stop is recorded in deferred-work 1005 if it recurs.
   - Results go to `tools/bench/results/` (`<scheme>-12-5.log`, the summary, `counts.tsv`), with the 12.5 figures in `summary.md` beside 12.3's.
7. **Closure.**
   - Deferred-work 1046, 1053, 1062 and 1068 carry their figures; 909 carries the DEC-529 answer; 1005 carries the watch result.
   - Any figure an order of magnitude above its host estimate is raised to the Project Lead.
   - The Project Lead rules whether the registry's repeated work is shared inside one root (DEC-510's closing question), on the term increments and the two maximal states.
   - The measured BLS signing time enters system constraints §2.1 and the crypto implementation's measured costs (Task 7).

*Scope:*
- `moonblokz-node-rp2040`: the bench binary, `tools/bench/`, and `tools/footprint/` only if needed;
- `moonblokz-blockchain`: test code only (the generator);
- `moonblokz-info`: the register and the measured-cost rows.

No production code, protocol or wire change in any crate.

## Decisions

Each follows system constraints §0.1 (DEC-139); no option adds production state.

**D1 — How the registry is measured: term increments over one cheap root in two maximal states, or something else.** **RATIFIED (a)** — Project Lead, 2026-12-19 → DEC-531.
- **(a) Term increments by difference (extends DEC-415).**
  - The bench gains a session clock and a tick (AC1). One cheap public root is timed as the session arms one term at a time. The root is a transaction refused before any signature check (a reference more than `W` above the active head's sequence), then `begin_call` / `settle_call` run. *(Corrected at dev-story: the create-story text named a duplicate transaction, whose verdict follows a signature verification.)*
  - Each increment is that term's cost, and the two maximal states (F2) give the worst per-root registry total. The epic's "every registry term armed" reads as "every term that can be armed together, in each of the two cases".
  - No code enters the blockchain crate, and the RAM passes run at the production `MAX_BLOCKS` because the bench uses the production profile.
- **(b) A `bench` feature in `moonblokz-blockchain`** with stage marks around `settle_call`, `next_call` and each term.
- **(c) Host instruction counts** of `settle_call` per term, scaled to the RP2040.
- **(d) One state with every term armed**, as the epic worded it.
- **Recommendation: (a).** It measures the registry exactly as the production code runs it, in the root that runs it, which is what DEC-510's closing question needs. The question is whether a shared `fill_bound` / scan inside one root saves enough to be worth it, and it needs both each term's share and the per-root total. The cheap root keeps the differences of the same order as the terms (a `MAX_BLOCKS` RAM pass is tens of microseconds to milliseconds; the timer resolves 1 µs). Header reads (1.7–2.3 ms each) and `vote_projection` rewinds dominate where they occur.
- **Rejected:**
  - (b): bench-only branches in the production crate, which DEC-415 rejected; the bench would no longer compile the production code exactly.
  - (c): DEC-510 rejected host counts, which missed on this board every time (DEC-401).
  - (d): no such state exists. The creation and evidence terms exclude each other, and the replenishment term excludes a trigger-(a) creation term (F2).
- **Amends:** the epic AC's "with every registry term armed" (DEC-510's rule text), read as the two maximal states.

*Not decisions (bench tooling, following DEC-418 / DEC-414):* the CLOCK / TICK / per-session IDENTITY records; the direct `CryptoTrait::sign` series (the bench links the crypto module, as it links `node_seed`); the grace-expiry support at a full subgroup given by count model from two subgroup sizes (DEC-417's method); the twin scan's "full `H` window" given by count model from 0 / 1 / 2 candidates at the fixtures' `H`.

## Tasks / Subtasks

- [x] **Task 0 — KB PR (after ratification)** (`moonblokz-info` PR #126, branch `epic-9-reconciliation`, draft against `main`)
  - [x] Register row DEC-531 (D1); DEC-510's status cell notes the amendment.
  - [x] The epics.md Story 12.5 note citing DEC-531 (the story file's ACs supersede where they differ).
- [x] **Task 1 — Generator increment (AC1–AC4)** (`moonblokz-blockchain`, tests only; `6427d45`)
  - [x] Write CLOCK / TICK / IDENTITY-before-ERASE records. The self-check replays them with the bench's semantics and asserts every TICK outcome and every reported `NextCall`.
  - [x] **Creation session (AC2):** a registered creator-order top (reuse `creator_chain` / `support_chain_on`) and a pool filled to production capacity with valid transactions (reuse phase M's builders). Ticks (i)–(iii), each labelled with its included-candidate count.
  - [x] **Registry series (AC3):** the cheap-refusal root repeated through the arming order, direct and run case. Each MARK names the armed set, and the self-check asserts the `NextCall` that proves the term armed.
  - [x] **Grace and support arms (AC4):** (the run-case `grace_admits` root not built, see Completion Notes) the expiry tick at two subgroup sizes, the `sibling_due` root, the run-case `grace_admits` root, and the evidence-emission tick (reuse the 8.5 / 8.6 grace and proposer fixtures).
  - [x] The existing 12.3 records unchanged; their outcomes still match.
- [x] **Task 2 — Bench binary (AC1)** (`moonblokz-node-rp2040`, `src/bin/bench.rs`; `ab02860`)
  - [x] TICK as an out-of-line `time_tick` wrapper (a `footprint.py` root like `time_block`). CLOCK, the session identity, `next=` on the `R` lines, and the SIGN series; lines < 255 B, paced.
- [x] **Task 3 — Host tooling (AC6)** (`ab02860`, `0a53f3e`)
  - [x] `bench.py`: the new kinds in `parse` / index checks. `analyze.py`: the AC2–AC4 differences, the term increments, and the count models with their cited functions; a missing label fails.
- [x] **Task 4 — Hardware runs (AC6)** under `schnorr`, `bls-min-sig`, `bls-min-pk` (the Project Lead's board, unattended; about 2 h per BLS scheme). Record a silent stop (1005).
- [x] **Task 5 — Figures (AC2–AC4)**: unit times, term increments, maximal-state totals, count models and full-size figures in the Completion Notes and `tools/bench/results/summary.md`.
- [x] **Task 6 — Footprint (AC5)**: production before / after in the same path; bench ELF peaks with `on_tick`; the deepest task-poll path per scheme and the DEC-529 answer; 1046's frame; the pool size.
- [x] **Task 7 — Closure (AC7)**:
  - [x] Deferred-work marks.
  - [x] Order-of-magnitude misses raised (none; see Completion Notes).
  - [x] The Project Lead's ruling on sharing the registry's work, as a closure decision D2 → DEC-532. First ratified 2026-12-19 as (a), not shared. Re-ruled 2026-12-20 after the code review's measurements (RD1 (a)) as D2′ (b): the twin scan runs once per root at an unchanged state and its result is handed on (owner 9.2); the rest is not shared (KB PR #126, `068068d`).
  - [x] BLS signing figures in `moonblokz-system-constraints.md` §2.1 and `moonblokz-crypto-implementation.md` (measured costs), in the KB PR.
  - [x] `terminology-check.py` 0 findings; `operating-model-built-check.py` no finding naming 12.5.

### Review Findings

Code review 2026-12-19: three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor) and the reviewer's own check. 2 decision-needed, 11 patch, 0 defer, 4 dismissed (noise or already met).

- [x] [Review][Decision] **RESOLVED (a), Project Lead 2026-12-19: measure first, then re-rule D2.** The generator gains a real twin candidate (same creator, fact block already in the window: `fact_unique` walks, no fact due), a held child in the run case (release), and a second fill size (the walk per skipped candidate). The three schemes are re-run, then D2 is presented again with the twin scan's per-root sharing (DEC-532 confirmed or amended). RD1 — DEC-532's basis is incomplete on the twin scan, and the run case lacks the release term.
  - `due_twin_fact` runs twice per root at the same state: in `creation_instant` and in `settle_grace` → `fact_due_direct`, both on the same head and `S_head + 1`. The tick adds a third call (`create_own_block`). So one scan per root is shareable, while DEC-532's reasoning says nothing in the registry is.
  - The measured candidates were deviation siblings by another creator (`c != creator_x`), so a real twin's `fact_unique` (a `W`-entry RAM walk plus one read per fact block naming `c`) never ran. 1062 was closed without it.
  - The direct maximal total (R3 − R0) leaves the twin scan out, and the "about 1.5 %" ignores it.
  - The run case (V) has no held child, so the release term (3.1 ms) is missing from the 3.5–3.7 ms.
  - The `fill_bound` and `vote_projection` figures in the row need their caveats: a one-entry pool, and the whole `sibling_due` tick.
- [x] [Review][Decision] **RESOLVED (a), Project Lead 2026-12-19: all accepted.** The `grace_admits` root's cost is the `vote_projection` the `sibling_due` tick measures. The arming order follows the code, whose terms arm together. The `--variant` file naming stays. The AC2 walk per skipped candidate is measured under RD1 (a). RD2 — Acknowledged AC deviations still need the Project Lead's ruling:
  - AC4: the run-case `grace_admits` root was not built (it runs the same `vote_projection` that the `sibling_due` tick measures);
  - AC2: the walk per skipped candidate is not derived (one fill size);
  - AC3: the arming order is merged, with replenishment in the base and creation and grace armed together;
  - AC6: results are named `<scheme>-creation.*`.
- [x] [Review][Patch] P1 — The 12.3 part of `summary.md` changed: `runs_of` folds Story 12.4's `-s124` logs, one of them partial, into 12.3's medians (for example the `bls-min-sig` restart went from 6.5 to 3.8 min). Exclude them, restore 12.3's text, and correct the Completion Notes claim [tools/bench/analyze.py:runs_of]
- [x] [Review][Patch] P2 — A partial or failed creation log aborts `analyze.py` before `summary.md` is written. Isolate the 12.5 section; refuse an incomplete run (`BENCH done`, one `BENCH start`, no `FAIL`); say so when there is more than one creation log [tools/bench/analyze.py:main, tools/bench/creation.py:report]
- [x] [Review][Patch] P3 — The `NextCall` check is skipped silently when `counts.tsv` or its `next` column is missing, and a board `next=` where the host wrote `-` is not flagged [tools/bench/bench.py:host_next, summarize]
- [x] [Review][Patch] P4 — `creation.py` guards:
  - G1 and G2 with equal `m` must fail, not drop rows;
  - `n` missing or ≤ 2 must fail;
  - the V support median count must come from the label;
  - a per-member slope within the repetition noise is reported as "no measurable slope", not extrapolated ×78 (story and 1068 say "≤ 0.3 ms" but `bls-min-pk` is 0.32) [tools/bench/creation.py:analyze]
- [x] [Review][Patch] P5 — `bench.rs`:
  - `identity_of` sits between `virtual_now`'s doc comment and the function;
  - a stale "BLS signing was never timed" comment;
  - the first IDENTITY skips the payload size check;
  - `signer` lives in the task future for the whole bench (scope it) [src/bin/bench.rs]
- [x] [Review][Patch] P6 — Generator asserts:
  - G1 and G2 subgroup sizes;
  - V's exact armed set (`Armed`);
  - CLOCK offsets monotonic within a session;
  - IDENTITY ends a session (no timed record, CLOCK or RESTART before the next ERASE);
  - TICK only inside a clock session;
  - the record after K2's host-only tick is an ERASE [src/api/tests/bench_inputs.rs]
- [x] [Review][Patch] P7 — AC1: the self-check does not assert `NextCall`; the fresh replay must compare its `next` with the builder mirror's per record [src/api/tests/bench_inputs.rs:Replay]
- [x] [Review][Patch] P8 — `footprint.py`:
  - `deepest_path` must come from the same root and tie as the peak;
  - pop it under `--base` too [tools/footprint/footprint.py:measure, main]
- [x] [Review][Patch] P9 — AC5 evidence: commit the footprint outputs (production before and after per scheme, the deepest paths, the bench ELF entries) [story-12-5 footprint evidence]
- [x] [Review][Patch] P10 — `--release` drops `debug_assert`s in the self-check: the gates also run the generator once without `--release` (Schnorr) [story-12-5-review.gates.log]
- [x] [Review][Patch] P11 — DEC-510's status cell: note that its premise "BLS signing was never timed on the board" was inaccurate (DEC-249 had timed it) [moonblokz-decision-register.md]

## Dev Notes

### Draft register row (Task 0, after ratification)

- **DEC-531 (D1):** Story 12.5 measures the FR46 registry as term increments: one cheap public root (a transaction refused before any signature check: a reference more than `W` above the active head's sequence) is timed while the session arms one term at a time, in the two maximal states (the direct case, and the local node's open-run case). The bench gains a session clock, an `on_tick` record and a per-session identity; no code enters the blockchain crate. Amends DEC-510's "with every registry term armed", which no state can satisfy: the creation and evidence terms exclude each other (no open run vs. the own open run), and the replenishment term excludes a trigger-(a) creation term. Reasoning: DEC-415's by-difference method, applied to the root that runs the registry; the closing question (share `fill_bound` / the scan inside one root) needs each term's share and the per-root total. Rejected: stage marks in the blockchain (DEC-415); host instruction counts (DEC-510, DEC-401); one state with every term armed (does not exist).

### Code map (what each AC times; cite by function, DEC-266)

| Item | Functions | Per-call work | Count driver (full size) |
|---|---|---|---|
| Creation tick | `api/calls.rs` `on_tick` → `api/proposer.rs` `create_own_block` → `api/creation.rs` `create_block` → `assemble` → `admit_created` | evidence / sibling / twin checks, the greedy fill (`apply_transaction` per included candidate, verified bits skip signatures, inversion), one `sign`, the own-block step | candidates walked (≤ 128), included (≤ 19 / 22 / 14 at 2015 B) |
| `FillShort` tick | as above, ending in `assemble`'s trigger check | the fill without signing or admission | same |
| Registry (every root) | `api/schedule.rs` `begin_call`, `settle_call`, `next_call`; `settle_replenishment`; `api/grace.rs` `settle_grace`, `grace_term`; `api/creation.rs` `creation_instant`, `fill_bound`, `creation_parameters`; `api/pacing.rs` `release_call`; `api/proposer.rs` `evidence_tip`; parent recovery `next_parent_recovery_call` | `fill_bound` (one mempool pass) twice while the gate is open; a `MAX_BLOCKS` scan (`holds_own_child`, `release_call`); chain-info resolutions | `MAX_BLOCKS` = 600; mempool ≤ 128 |
| Twin scan | `api/twin.rs` `due_twin_fact`; `api/fact.rs` `fact_unique` | a `MAX_BLOCKS` RAM pass; per candidate that can still win: `ancestor_at`, two `header_at` reads, `fact_unique` reads | held siblings in `[f − H, f − 1]`; reads per candidate |
| Grace arms | `settle_grace`, `fact_due_direct`, `grace_admits` (`vote_projection`), `api/sibling.rs` `sibling_due`, `grace_tick`, `api/support.rs` `evaluate_support` | one `vote_projection` rewind per run-case check; the support evaluation at an expiry | subgroup size (≤ 79 at `r = 40`); rewind depth |
| Evidence emission | `api/proposer.rs` `emit_evidence`, `build_evidence_into` | build into the 4.4 KB slot, own admission under the tip (the own evidence check skips the aggregate) | `r_eff` signers |

### Bench contract extension (generator ↔ bench, fixed at dev-story start)

12.3's format is unchanged (`kind` u8, `expect` u8, `len` u16 LE, payload; codes in 12.3's Dev Notes). Additions:

| Kind | Payload | Meaning |
|---|---|---|
| `0x01` IDENTITY (again) | `own_node_id` u32 LE ‖ private key | allowed before an ERASE: that ERASE initialises the storage with it |
| `0x13` TICK | empty | `on_tick(now)`; codes 1 `Idle`, 2 `RelayReleasedBlock`, 3 `SendCreatedBlock`, 4 `SendSupport`, 5 `SendParentRecoveryRequest`, 6 `SendMempoolReplenishmentRequest` |
| `0x22` CLOCK | `now` u64 LE (ms) | the session's `now` from here on, until the next CLOCK or the session's end |

`R` lines of TICK records, and of TX records inside a CLOCK session, gain ` next=<t>|idle`. The created block is not read back (`stored_block` is not timed). Each TICK's outcome is checked; its payload, such as the created block's bytes, is not.

### Knowledge-base scope (project-context: operating model)

No operating-model row changes: the story measures and changes no behaviour (searched for "12.5" and NFR1 on 2026-12-19: no row). KB rows touched: the register (DEC-531, DEC-510's status; DEC-529's status after AC5), system constraints §2.1 and the crypto implementation's measured costs (BLS signing; the creation and registry figures as a measured-cost note).

### Architecture compliance and guardrails

- **No production change** (AC5). The generator is `#[ignore]` test code; the bench stays behind `bench`.
- **In-place init** as the runtime does it: the `Blockchain` slot lives in the task loop, never `static` (12.3's sessions-as-loop-iterations fix).
- **Logging:** one paced line per result, under 255 B; never log key material (the identity line prints the node id only).
- **All three schemes** (DEC-255); the bench build needs `MOONBLOKZ_BENCH_INPUTS` and `MOONBLOKZ_NODE_ZERO_PUBLIC_KEY` per scheme.
- **Footprint:** compare checkouts in the same path; never edit a path-dep crate while measuring (memory note); read the node ELF's deepest task poll, not the probe (12.1, 8.3 lessons).
- **DEC-392:** no live chain is needed; everything runs on fixture stores and public calls.
- **DEC-509:** not in scope (no rule in the formal model's scope changes).
- **Shell:** scheme loops under `bash -c`; gate logs record each exit code (DEC-402 test ledger; memory note).

### Previous story intelligence (12.3, 8.3–8.7)

- 12.3: the generator, the record format and its self-check, `counts.tsv`, the inactivity deadline, the reset / index checks in `bench.py`, `footprint.py --bench-inputs`. The by-difference method (DEC-415) and the count model (DEC-414) carry over. The bench ran 328 records per scheme.
- 8.3: `creator_chain(local, percent)`, `park_clock`, `tick`, `submit_at` (`api/tests/creation.rs`) are the creation fixtures; `two_transfer_percent` sets ID 20 so that two transfers reach the threshold.
- 8.4: the registry tests (`api/tests/schedule.rs`, `pacing.rs`); a held child is `ReceiveBlockOutcome::Deferred`.
- 8.5 / 8.6: the grace and proposer fixtures (`api/tests/grace.rs`, `proposer.rs`, `fallback.rs`), the evidence-emission path.
- 8.7: twins are ordinary siblings (DEC-503); `twin_producer.rs` / `twin.rs` build held siblings for the scan.
- 12.3 hardware notes: `/BS` delays under BLS, off-USB drops, the one unexplained silent stop.

### Out of scope

- Sharing the registry's work, or any other optimisation: AC7 raises the decision, and the change is its own story or chore.
- O-040 (ID 31's grace default; the radio-dominated round time).
- The radio mapping and the `NextCall` loop (Story 12.6).

### References

- `_bmad-output/planning-artifacts/epics.md`: Story 12.5, the Epic 9 reconciliation (DEC-529).
- `_bmad-output/implementation-artifacts/epic-8-retro-2026-12-15.md` §5 D2 (DEC-510).
- `_bmad-output/implementation-artifacts/12-3-rp2040-per-block-timing-bench-restart-count.md`: the bench, contract and method.
- `_bmad-output/implementation-artifacts/deferred-work.md`: items 909, 1005, 1046, 1053, 1062, 1068, 1058 (cited by content; the triage summary lists them under 12.5).
- `moonblokz-info/moonblokz-decision-register.md`: DEC-401, DEC-414..418, DEC-423, DEC-424, DEC-503, DEC-510, DEC-529.
- `moonblokz-info/moonblokz-system-constraints.md` §2.1.
- `moonblokz-node-rp2040/{src/bin/bench.rs, tools/bench/bench.py, tools/bench/analyze.py, tools/footprint/footprint.py, tools/footprint/stack_depth.py}`; `moonblokz-blockchain/src/api/tests/{bench_inputs.rs, creation.rs, schedule.rs, grace.rs, proposer.rs, twin.rs}`.

## Dev Agent Record

### Agent Model Used

### Debug Log References

### Completion Notes List

- **D2 → DEC-532.**
  - **First ruling (2026-12-19):** (a), not shared.
  - **Re-ruled after the code review (2026-12-20, D2′ (b)):** inside one root, at an unchanged state, `due_twin_fact` runs once and its result is handed on. `settle_call` computes it once for `creation_instant` and `fact_due_direct`, and a tick that created nothing hands its scan to the closing `settle_call`. The owner is Story 9.2: an AC was added in epics.md, and deferred-work 1062 is re-owned. The rest of the registry is not shared: 1053 and 1068 are closed.
- **Code review re-run (RD1 (a), 2026-12-20).**
  - **Runs:** inputs from generator `196d1e5`, with K2b, the real-twin world R6–R8 and the P6 / P7 asserts. All three schemes passed. `NextCall` matched on 411 / 415 / 407 records out of 411 / 415 / 407. Painted Core 0 high-water 24 688 / 36 800 / 54 648 B.
  - **New figures (schnorr / `bls-min-sig` / `bls-min-pk`, ms):**

    | Figure | schnorr | `bls-min-sig` | `bls-min-pk` |
    |---|---:|---:|---:|
    | Walk per skipped candidate (K2 − K2b), including `top_after`'s 128-slot ranked scan | 2.11 | 2.17 | 2.05 |
    | Direct case with two deviation-sibling candidates (R5 − R0) | 14.0 | 14.6 | 14.0 |
    | One real twin (R7 − R6, fact block at d = 1) | 8.41 | 8.61 | 8.36 |
    | One real twin at full size, upper bound (walk ≤ H + W) | 14.5 | 23.2 | 17.4 |

    The real-twin walk per entry is below the noise: a bound of 0.02 / 0.05 ms, measured 0.03 ms under `bls-min-pk`.
  - **The run case cannot hold the pacing release:** inside the own run a child of the run block is invalid before FR9 could hold it (DEC-484, I-11). The 3.5–3.7 ms run-case total is therefore complete.
  - **How often the twin scan runs:** once per settled root (`creation_instant`); twice while grace is unarmed and the fill is empty (`settle_grace` → `fact_due_direct` short-circuits on `count > 0`); once more in a tick (`create_own_block`). The review's first reading, "twice per root", held only in that state.
  - **Support arm:** the per-member slope is below the signing spread, so it is a bound, not a slope. At 79 members the arm is ≤ 228 ms / 2.11 s / 4.28 s.
- **Code review (2026-12-19/20).** Both decisions were resolved: RD1 (a), RD2 (a). P1–P11 were applied:
  - **node-rp2040:** `72f2162`, `0f16f1f`, `743d899`, results `d788fdb`;
  - **blockchain:** `196d1e5`;
  - **KB:** `068068d`;
  - **footprint evidence:** `story-12-5-footprint/`, production `main` against the branch, identical under all three schemes, plus the bench ELF entries;
  - **P10:** the generator was run once without `--release` under Schnorr, byte-identical to the release output.

- Ultimate context engine analysis completed - comprehensive developer guide created.
- **Generator (Task 1, `6427d45`).** `bench_inputs.rs` writes a third variant `<scheme>/creation/`: 546 records per scheme (4 IDENTITY, 96 MARK, 49 BLOCK, 318 TX, 2 SUPPORT, 25 TICK, 7 ERASE, 45 CLOCK; 401 timed), `inputs.bin` 57 636 / 51 956 / 75 044 B. Sessions:
  - K1: node 1 at the support chain's head, 128-entry pool, creation at trigger (a) with 18 / 22 / 13 included.
  - K2: the same pool with ID 20 = 100, so the same fill ends `FillShort` (same included count, asserted on the host).
  - K3: an idle tick, then 2 transfers created at trigger (b).
  - R0–R5: node 5, the cheap-refusal root ×8 per step, arming replenishment → + recovery → + creation and grace → + pacing release → + one and two twin-scan candidates (held deviation siblings, no fact due). The armed set of every step is asserted against the in-crate term functions.
  - V: node 5's own deviation at its grace expiry, two members' supports, the cheap root in the run case with evidence armed, then the evidence emission tick.
  - G1 / G2: the grace-expiry support tick at m = 3 and m = 1, each followed by a `sibling_due`-only tick at the same instant.

  The self-check uses the bench seed `[0x5A; 32]`, so the host's `NextCall` per record (`counts.tsv` column `next`) is the board's. The 12.3 `main` and `evidence` outputs are byte-identical to the pre-story generator's under all three schemes (re-checked here).
- **Dev-story finding.** A duplicate transaction is not a cheap root: `DuplicateInMempool` is decided after the per-transaction Tier 1 signature verification. The root is a reference more than `W` above the active head's sequence, refused in `classify_transaction` step 1 (story, D1 text and the DEC-531 row corrected).
- **Driver ticks.** The generator adds the ticks a `NextCall` driver would make: the Ready entry's replenishment draw and an orphan's first request fall due in the past (the clock-off gaps). Without them the later `next` values would be meaningless.
- **Not built.** A run-case `grace_admits` root: it runs only at block intake, behind a Tier 3 signature check. No baseline block differs from it only in the rewind, and under BLS the rewind is below the signature noise. Its cost is the `vote_projection` rewind that `sibling_due` also makes, which G1 / G2 measure.
- **Bench (Task 2, `ab02860`).** TICK (`time_tick`, a footprint root), CLOCK, IDENTITY between sessions, `next=` on clock-session `R` lines, and the SIGN series. Clippy `-D warnings` clean under all schemes; builds against the 12.3 and creation inputs.
- **Tooling (Task 3).** `bench.py`: the new lines, the index check across `I` / `C`, `--variant creation`, the board-vs-host `next` check. `creation.py`: the figures by difference, each naming its two measurements. `analyze.py` appends them to `summary.md` after 12.3's figures (12.3's part byte-identical) and no longer takes `<scheme>-creation.log` for a repeated main run, which would have skewed 12.3's medians (`110999c`). `footprint.py --paths`: the deepest path with full function names; `--bench-inputs` gains the `time_tick` root (`0a53f3e`, `d24a651`, `d309d06`). Results are named `<scheme>-creation.*` (the `--variant` name) rather than AC6's `<scheme>-12-5.log`.
- **DEC-529 (AC5, measured 2026-12-19 on the story branch; production code unchanged).** `apply_transaction` is on no scheme's deepest task-poll path, so deferred-work 909 stays won't-do. The deepest roots:

  | Scheme | Node peak | Margin | Pool | Deepest root |
  |---|---:|---:|---:|---|
  | schnorr | 29 688 | 21 018 | 120 208 | `found_chain` → the rp2040 control-record repair |
  | bls-min-sig | 47 384 | 20 914 | 98 192 | `tick` → the proposer frames (2 120 + 2 424) → switch → acquisition → evidence verification → `G2Affine::from_compressed` (deferred-work 1046's path) |
  | bls-min-pk | 58 080 | 20 920 | 84 816 | `found_chain` → genesis → `build_signed_into` → `sign` → hash-to-G2 |

- **Hardware runs (Task 4, `b314707`).** All three schemes passed end to end on the Project Lead's board, every record seen, and the board's `NextCall` matched the host self-check on 359 of 359 records per scheme. Painted Core 0 high-water 24 688 / 36 792 / 54 648 B. No silent stop (1005). After the `bls-min-sig` run's `BENCH done` the board was off USB and needed a BOOTSEL replug before `bls-min-pk` (the known `/BS` drop).
- **Figures (Task 5; medians, ms; `tools/bench/results/summary.md`).**

  | Figure (how) | schnorr | `bls-min-sig` | `bls-min-pk` |
  |---|---:|---:|---:|
  | One `CryptoTrait::sign` (SIGN, n = 8) | 162.2 | 2 024.7 | 4 204.9 |
  | Creation at trigger (a), full pool (K1; included) | 580.9 (18) | 2 406.5 (22) | 4 553.4 (13) |
  | The same fill, `FillShort` (K2) | 257.8 | 258.4 | 252.0 |
  | Build, sign, admit the own block (K1 − K2) | 323.1 | 2 148.1 | 4 301.4 |
  | … of which admission (K1 − K2 − sign) | 160.9 | 123.4 | 96.5 |
  | Fill per included candidate, upper bound (K2 / n) | 14.3 | 11.7 | 19.4 |
  | Per further included candidate, fill + admission ((K1 − K3) / (n − 2)) | 20.9 | 15.5 | 25.2 |
  | Creation at trigger (b), 2 included (K3) | 246.3 | 2 097.3 | 4 276.6 |
  | Idle tick, gate open, empty pool | 3.21 | 2.48 | 2.41 |
  | Cheap-refusal root, replenishment armed (R0) | 1.36 | 1.11 | 1.12 |
  | + parent recovery (R1 − R0) | 0.03 | 0.01 | 0.00 |
  | + creation (b) and grace, one candidate (R2 − R1) | 0.16 | 0.20 | 0.18 |
  | + pacing release, one held child (R3 − R2) | 3.16 | 3.05 | 3.06 |
  | Direct case, every co-armable term (R3 − R0) | 3.34 | 3.26 | 3.24 |
  | Run case, evidence armed (V Q − R0) | 3.50 | 3.69 | 3.68 |
  | Twin scan per candidate ((R5 − R3) / 2) | 5.31 | 5.72 | 5.35 |
  | … full `H` window, one candidate per position (× 50) | 265 | 286 | 267 |
  | `sibling_due` tick (one header read, one `vote_projection`) | 44.4 | 20.4 | 19.8 |
  | Grace-expiry support arm, m = 1 / 3 (G2 / G1, `sibling_due` subtracted) | 209.6 / 209.6 | 2 049 / 2 049 | 4 228 / 4 229 |
  | … at a 79-member subgroup (count model) | 208 | 2 059 | 4 253 |
  | Approval-evidence emission tick (V) | 343.4 | 4 088.9 | 7 538.7 |
  | Deviation creation at the grace expiry (V) | 247.5 | 2 100.3 | 4 278.6 |

  Count models (cited by function, production profile `MAX_BLOCKS` 600, `MAX_NODES` 1000 / 258 / 211):
  - **Parent recovery** (`next_parent_recovery_call`): no pass.
  - **Creation and grace** (`creation_instant`, `settle_grace`): `fill_bound` twice per root (`replenishment_below`, `creation_instant`) over the pool's entries, `due_twin_fact`'s `MAX_BLOCKS` RAM pass, `grace_term`. Measured at a one-entry pool; the full-pool `fill_bound` is not isolated (the replenishment term needs a short fill).
  - **Pacing release** (`release_call`): one `MAX_BLOCKS` pass, plus `is_held_child`'s inner `MAX_BLOCKS` pass per held candidate. The figure is one held child.
  - **Twin scan** (`due_twin_fact`): two header reads per candidate that can still win, plus the rank; at most one candidate per held side block whose parent is active in `[f − H, f − 1]`.
  - **`vote_projection`** (`sibling_due`, `grace_admits`): per block of the run, one undo and one re-apply vote step, each `MAX_NODES`-proportional, which is why the Schnorr profile (1000 nodes) costs about twice the BLS profiles.
  - **Support arm** (`grace_tick`): one signature; the per-member slope is ≤ 0.3 ms, so the subgroup size does not matter.

  Not isolated: the walk per skipped candidate (one fill size in the inputs; it is inside the K2 / n bound), the run-case `grace_admits` root (above), the full-pool `fill_bound`.
- **Footprint (Task 6, AC5).** `footprint.py --scheme S` on `main` and on the story branches, same path: flash, static RAM, pool, node peak, poll frame, Core 1 stack and budget identical under all three schemes. Bench ELF (creation inputs), `on_tick` root 23 576 / 43 056 / 49 952 B, deepest task poll 35 848 / 55 288 / 62 064 B. The DEC-327 gate passes. The blockchain task pool (1058's `size_of::<Blockchain>` stand-in) is 120 208 / 98 192 / 84 816 B. 1046's frame is now `emit_evidence` 2 120 B + `build_evidence_into` 2 424 B (4 544 B), still `bls-min-sig`'s deepest path.
- **Order-of-magnitude check (Task 7).** No figure is an order of magnitude off a prior estimate:
  - The registry and twin-scan items had no host estimate.
  - In-chain signing matches DEC-249's `crypto_timing` figures: 162 against 163 ms, 2.02 against 2.02 s, and 4.20 against 4.07 s (+3.3 %).
  - DEC-510's reasoning premise, "BLS signing was never timed on the board", was inaccurate; DEC-249 had timed it.
- **Deferred-work marks (Task 7).** 909 carries the DEC-529 answer. 1005 carries the watch result. 1046, 1053, 1062 and 1068 carry their figures, closed by DEC-532 (not shared).

### File List

- PRs (drafts against `main`): moonblokz-blockchain #67, moonblokz-node-rp2040 #10, moonblokz-info #126.
- `moonblokz-blockchain`: `src/api/tests/bench_inputs.rs` (branch `story-12-5-creation-registry-bench`, `6427d45`).
- `moonblokz-node-rp2040` (branch `story-12-5-creation-registry-bench`):
  - `src/bin/bench.rs`;
  - `tools/bench/bench.py`, `tools/bench/creation.py` (new), `tools/bench/analyze.py`;
  - `tools/footprint/footprint.py`, `tools/footprint/stack_depth.py`;
  - `tools/bench/results/{schnorr,bls-min-sig,bls-min-pk}-creation.{log,counts.tsv,summary.md}`, `tools/bench/results/summary.md`.
- `moonblokz-info` (PR #126): `moonblokz-decision-register.md`.
- `_bmad-output`: this story, `deferred-work.md`, `sprint-status.yaml`, `epics.md`.

## Change Log

- 2026-12-19 — create-story: findings F1–F4; D1 recommended; generator and bench verified on today's `main`.
- 2026-12-19 — D1 ratified by the Project Lead (DEC-531); Task 0 in KB PR #126.
- 2026-12-20 — code review: RD1 (a) measured (K2b, real twins, run case), RD2 (a) accepted; P1–P11 applied; three schemes re-run; D2 re-ruled → DEC-532 amended (twin scan once per root, owner 9.2). Status → done.
- 2026-12-19 — dev-story: Tasks 1–7 done; hardware runs passed under all three schemes; deferred-work marked; D2 (a) ratified → DEC-532 (the registry's repeated work is not shared); KB figures and register rows in PR #126; gates in `story-12-5-review.gates.log`. Status → review.
