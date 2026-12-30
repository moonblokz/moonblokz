# MoonBlokz Blockchain — Algorithmic Specification Digest

Purpose: compact, implementation-free restatement of the consensus/ledger algorithm for adversarial analysis. Derived from the `moonblokz-info` knowledge base (state 2026-10-19). Authority: Blockchain PRD (FR*) > ADRs > algorithm doc; on divergence the PRD wins. Bracketed tags `[FRn]`, `[ADR-n]`, `[OG-n]`, `[DEC-n]` point to sources. §15 lists spec gaps/drifts; §16 lists security-relevant facts (stated, not evaluated).

---

## 0. System model

- Nodes: constrained devices on lossy, low-bandwidth broadcast radio (LoRa-class); partial, delayed, conflicting knowledge; no global clock; each node has only a local monotonic clock.
- Permissioned-by-sponsorship identity: a node exists only after an existing node registers its key (pays `price`). Node ids are contiguous, stride-1, never reused.
- Consensus class: leader-based, vote-weighted, best-effort / eventually consistent. Fork choice is a heaviest-branch rule over vote-derived block values. No PoW/PoS, no BFT finality.
- Bounded history: each node retains only a sliding window of `W` active-chain blocks (+ optional horizon `Hv`); essential state is re-emitted at the head before it drops (`snake_chain`).
- Explicit non-goals: radio flooding/jamming by a stronger adversary; physical isolation with controlled misinformation; recovery from long disconnection (operator action) [concept §Security Framing, FR60].

## 1. Notation and primitives

- `H` = SHA-256. Hash order for tie-breaks: digest as big-endian unsigned integer.
- `Sig` = one build-time backend: Schnorr over secp256k1 (pk = 32 B x-only, even-y; sig = (r,s), 64 B) or BLS12-381 (pk 96 B, sig 48 B). `MAX_AGG = 50` [crypto-algo].
  - Schnorr sign: `k = H_tag("nonce", sk ‖ m ‖ ctr)` (deterministic), `R = kG` normalized to even y, `e = H_tag("challenge", r ‖ pk ‖ m) mod n`, `s = k + e·sk mod n`. Verify: `r < p, s < n, x(sG − eP) = r`.
  - Schnorr aggregate (same message `m` for all signers): `r_sum = Σ r_i mod p`; `seed = H_tag("aggregate", r_sum ‖ r_sum ‖ m)`; `w_i = H_tag("rand", seed ‖ i) ∈ [1, n−1]`; `s* = Σ w_i s_i mod n`; artifact = `(count, s*, r_1..r_k)`, 34+32k B. Verify: `x(s*G − Σ w_i e_i P_i) = x(Σ w_i R_i)`; order-dependent.
  - BLS aggregate: library multisig aggregation, constant 50 B.
- Chain quantities: `S_head`, `S_tail` (tail = oldest active block; `= 0` until length `W`); `W` = window length (chain-config); `Hv ∈ [0, W]` per-node verification horizon (default `⌊W/10⌋`, not consensus).
- `M` = `max_known_node_id` watermark; node `n` exists ⇔ `n ∈ [0, M]`.
- `av(n)` = accumulated vote of node `n` (u32, checked arithmetic); `vs` = `vote_scale`, `vi` = `vote_interest`.
- `pk0` = node #0 public key, compiled into every node (immutable trust anchor) [FR69].

## 2. Data model (wire-level, little-endian, binary)

**Block** `b = (header, payload)`, `|b| ≤ L = block_size_limit ≤ 2016 B`.
Header: `version u8 (=1) | sequence u32 | creator u32 | mined_amount u32 | payload_type u8 | consumed_votes u32 | first_voted_node u32 | consumed_votes_from_first_voted_node u32 | previous_hash [32] | signature`.
- `hash(b) = H(bytes(b))` — signature bytes included.
- `signature = Sig_{sk(creator)}(bytes(b) with signature field zeroed)`.
- `sequence(b) = sequence(parent) + 1`; `sequence = u32::MAX` always invalid (no wrap in MVP) [FR53].
- `payload_type ∈ {1 tx, 2 balance, 3 chain-config, 4 approval-evidence}`.

**Transaction block** (type 1): `count u16`, list of txs; each tx starts `type u8 | vote u32`.
Rule: a tx block must not contain both a registration (T2) and a complex tx (T3) [FR6/FR9 T1].

- **T1 node transfer**: `anchor u32, initializer, receiver, amount u64, fee u32, comment u64, sig`. `sig = Sig_{sk(initializer)}(tx bytes, sig zeroed)` (covers `type`, `vote`).
- **T2 registration**: `initializer, new_node_id, registration_price u64, fee u64, new_pk, new_key_sig = Sig_{sk_new}(new_pk), sig = Sig_{sk(initializer)}(tx bytes, sig zeroed)`. No anchor.
- **T3 complex**: `in_count u8, out_count u8`, inputs, outputs (≥ 1 output; UTXO outputs per block ≤ `max_block_utxo_output`).
  - UTXO input: `(block_sequence q u32, output_index i u8, amount a u64, sig)`; `sig` by the key = referenced output address, "over this input and all outputs" (preimage unspecified [OG-013]). `i` = position in the referenced block's UTXO-output stream (UTXO outputs only, tx order, output order) [ADR-016, DEC-131].
  - Balance input: `(anchor, initializer, amount, comment, sig)`, sig "over this input and all outputs".
  - UTXO output: `(address = pk [32], amount)`. Balance output: `(receiver u32, amount)`.
  - `fee = Σ in − Σ out ≥ 0`. Zero inputs ⇒ valid only as `snake_chain` carry-forward (§10.3).

**Balance block** (type 2): `count u16, max_node_id u32` (= chain-global `M` at this sequence), entries `NodeInfo = (owner u32, balance u64, vote_count u32, public_key)` = owner's state at `sequence − 1`.

**Chain-config block** (type 3): `count u16, {key u8, len u8, value}*, content_sig = Sig_{sk0}(content region)`. `key`: bit7 = literal/bytecode, bits0–6 = param id ∈ [1,126]. Override set over code defaults. Unknown id ⇒ reject. Bytecode values run on a deterministic, fuel-bounded VM; failure ⇒ default ⇒ fallback literal. Configuration is immutable for the chain's lifetime; every chain-config block is byte-identical [FR7, FR8, FR17, config-spec].

**Approval-evidence block** (type 4): `supporter_vote_sum u64 | aggregated_signature | supporter_id list`. Byte encoding and binding to the approved deviation block unspecified [OG-008].

**Support message** (off-chain): `(supporter_id, deviation_sequence, deviation_block_hash, sig)`; signed content = `(proposer, deviation_sequence, deviation_block_hash)` per FR12 (FR26 names the field "signature over deviation_block_sequence"; see §15).

## 3. Node state

- Durable (authoritative): `node_id`, private key (outside the module), locked chain-config, retained blocks [FR59].
- Derived (recomputable from the window, per-block invertible) [FR34]: `balance(n)`, `av(n)`, `id→pk`, `M`, `seed_source_sequence(n)`, per-block available-UTXO bitfield `U_q[i] ∈ {0,1}` (1 ⇔ output exists and is unspent on the current active chain) [ADR-016, DEC-132]. Creator order = sort by `(av desc, id asc)` [FR38].
- Block tree with statuses Stored / Connected / Active; `chain_heads` table (bounded) of all tips with `branch_value` for Connected/Active heads [FR18, FR19].
- Mempool: non-durable, per-node, randomized eviction; not consensus-relevant [FR30–FR33].

## 4. Lifecycle

`collecting → (processing pass) → ready`; a failed pass returns to collecting. Restart always re-enters collecting [FR1–FR5, FR59].

- **Collecting**: store every parseable block passing Tier 1; recover missing parents (≤ 1 request per tick: most-overdue Stored head; per-head retry and global min-emit throttles) [FR19, FR46]. Stop when a continuous segment is (genesis-anchored ∨ length ≥ `W`) ∧ contains a chain-config block; choose `argmax tip.sequence`, tie `argmin tip.hash` (not branch value) [FR2].
- Config commitment: the first chain-config block with a valid `content_sig` (vs `pk0`) that the config module accepts is tentatively loaded; before ready the candidate's config must byte-match it, then it is durably locked (set-once). Chain-config-derived failures invalidate blocks only after the lock (except the UTXO-ref distance and per-block UTXO-output cap) [FR8, FR9, DEC-129, DEC-133].
- **Processing pass** (single forward pass, non-resumable) [FR3, FR6]: backward-mark candidate; preload its config (all config blocks byte-identical); forward-rebuild all derived state; validate every block/tx.
  - Seeding: each node is seeded from its earliest in-segment balance entry, else its in-segment registration. **Pre-seed rule**: checks that depend on a node's state before its seed are auto-accepted; structural, config-derived and UTXO-reference checks still run.
  - Window-anchored candidate: replay obligations whose dropping block precedes the segment are trusted; a UTXO input referencing a block below the anchor is trusted (declared amount included) if `≤ W` back, invalid if more [FR3, FR6, DEC-129].
  - `M` starts from the earliest balance block's `max_node_id` (or 0 at genesis).
  - Failure ⇒ atomic discard of working state; delete the earliest offending block + its descendants (or, if unidentifiable, the candidate head only); back to collecting [FR5].
- **Ready**: intake, extension, fork choice, block production, approval.

## 5. Block intake and validity

Outcome per block ∈ {Accepted-new, Already-known, Invalid-evidence, Out-of-window, Deferred} [FR10]. Duplicate key: `(sequence, hash)` [FR11].

- **Out-of-window** (ready only): `S_new ≥ S_head + W` or `S_new < S_tail` ⇒ discard, not stored; the forward case is logged as long-disconnect [FR60].
- **Tier 1** (bytes + locked config; failure ⇒ not stored; the list is exhaustive) [FR9, FR16]: version; payload schema; `|b| ≤ L`; config content = locked content; ready-window membership; `s > anchor` for T1 and every balance input; no-self-vote; T3 with inputs: `Σ declared in ≥ Σ out`, no u64 overflow; T2/T3 mutual exclusion; `new_key_sig` valid; anchor checks (`new_node_id=0 ⇒ new_pk = pk0`; balance entry `owner=0 ⇒ pk = pk0`; `content_sig` valid vs `pk0`); `sequence ≠ u32::MAX`; UTXO-output count cap; UTXO `q < s` (code-level [OG-011]).
  - Creator signature is exact evidence **only** for a ready-state direct extension of the active head with a derivable key; otherwise signature checks are opportunistic (failure does not invalidate) and deferred to Tier 3.
  - For a ready direct head extension, also exact evidence: a non-proposer block above a deviation block; a carry-forward failing §10.3 (i)–(v).
- **Tier 2** (Connected; ancestry reaches the active chain; lookups only): config compliance at its sequence (fee policy, price, custodian fee, approval threshold); `mined_amount = mining_reward`; UTXO input `q` retained, `i` in range, declared `a` = actual amount; `new_pk` unique; structural `snake_chain` checks if the `D−W` reference is retained (else deferred to Tier 3 / deep zone).
- **Tier 3** (Active; replay of derived state; via processing pass, chain-switch replay, or ready head extension): `consumed_votes`, `first_voted_node`, `consumed_votes_from_first_voted_node` match the projected vote state; creator credit; NodeInfo = state at `s−1`, `max_node_id = M`; all tx rules of §6; `U_q[i] = 1`; carry-forward state; replay presence and order; evidence (subgroup membership, count ≥ `r`, aggregate verifies, ≤ `MAX_AGG`, `supporter_vote_sum` recomputed); creator entitled (top / admitted fallback / proposer).
- **Pacing soft-fail** (ready intake, ordinary tx blocks only): if `fill(b) < θ·L` ∧ `arrival(b) − arrival(parent) < inter_block_interval` (local arrival times) ⇒ Deferred, re-evaluated after the remainder; not invalid.
- Direct head extension in ready: validate first; valid ⇒ Stored→Active, becomes head; invalid ⇒ not stored. Then stored children of the new head are applied, lowest hash first [ready-phase §, FR16].
- Invalid ⇒ deletion of the block + descendants (closed list of deletion paths) [FR5, FR9, FR19].

## 6. Transaction validity (at inclusion in block at sequence `s`)

Common: every referenced id (initializer, receiver, balance-in initializer, balance-out receiver, `vote`) `∈ [0, M]`. No-self-vote: `vote ≠ initializer` (T1, T2), `vote ≠` any balance-input initializer (T3); permanent exemption `initializer = 0 ∧ vote = 0`; `vote = 0` is always a valid target. Block #0 is exempt [FR6, FR37, FR54].

- T1: `s > anchor`; `balance(init) ≥ amount + fee`; sig valid; key `(init, recv, amount, anchor, comment)` not already confirmed on the candidate chain; fee within per-byte `[min, max]` policy (exact predicate unspecified).
- T2: `balance(init) ≥ price + fee`; `new_node_id = M + 1` (strictly sequential within a block); `new_pk` unique on chain; `new_key_sig`, sig valid. Effect: `M += 1`, bind `id → pk`; `price` is burned.
- T3 (≥ 1 input): each UTXO input `(q,i,a)`: block `q` on the active chain, `q ≥ S_tail`, `U_q[i] = 1`, `a = amount(q,i)`; each balance input: `s > anchor`, balance sufficient; all sigs valid; `Σ in ≥ Σ out`; no negative balance; input set not already confirmed. Effect: clear `U_q[i]`, set the block's own output bits.
- Mempool intake only (ready) [FR14]: `anchor ≥ S_tail` (no upper bound); UTXO `q ≥ S_tail`; unknown `vote` target ⇒ Deferred (never Rejected); competing spends admitted; uniqueness keys as above (T2 key = `new_pk`; T3 key = full ordered input set).

## 7. Vote dynamics and creator selection

For every accepted block `b` with creator `c`, in order [FR37]:
1. `∀n: av(n) += min(⌊av(n)·vi / vs⌋, vs)` (anti-capture interest; also applied to `c`).
2. `∀ tx ∈ b`, except carry-forward: `av(tx.vote) += vs`.
3. `consumed_votes(b) := av(c)` (post-1,2, pre-reset); `av(c) := 0`. Deviation block: additionally `av(first_voted_node) := 0`, with `consumed_votes_from_first_voted_node` = its pre-reset value (audit only).
4. Overflow of any `av` ⇒ block invalid.

Expected creator at `s+1` = top of the creator order after block `s`; ties are broken by lowest id; zero-vote nodes are included (node 0 leads in the all-zero state) [FR38, FR44]. The vote target is chosen outside the chain by the tx creator (radio scoring module) and is not validated beyond existence and no-self-vote [FR55].

## 8. Block production

- Ordinary block when `mempool_fill ≥ θ·L` or (`inter_block_interval` elapsed ∧ ≥ 1 includable tx). Empty blocks are never produced; no traffic ⇒ no blocks (stall is not an error) [FR45].
- Replay obligations (§10) are emitted as soon as the node is eligible (top, admitted fallback, or proposer), with no fill or timer wait; they take precedence over ordinary content and over evidence emission [FR45, FR49].
- Content order: replay first, then fee-per-byte, own txs first, `hash_crc32`, bytes. `mined_amount = mining_reward`.

## 9. Fallback and approval

**Grace expansion** [Alg 5, FR44, FR47]: with `g = grace_period_window_ms`, after `k` local expiries the admitted creator set = top `k+1` of the creator order (prefix). Expiry changes no vote and does not shift the order; the original top may still produce at any time, and its block beats an approval-less deviation branch. The time origin of the window is not specified (§15).

**Deviation block** `d` at sequence `p` by admitted `x ≠ u` (`u` = top at `p−1`): `first_voted_node = u`, `consumed_votes = av(x)`; on acceptance `av(x) := 0`, `av(u) := 0` [FR28, FR37]. Accepted immediately as an active extension. `v(d) = av(x)`; the spec asserts `av(x) < av(u)`, so that an approval-less deviation branch cannot overtake the normal branch [FR21, FR28] (cf. §16.2).

**Subgroup** [ADR-015, FR12], evaluated on the evaluator's local active chain:
- `A` = nodes that created ≥ 1 block or transaction within the active window.
- `seed = H(hash(tail) ‖ x ‖ p)`; `node_value(n) = (H(seed ‖ n) mod 2³²)·2³² + n`.
- `m = min(2r − 1, |A|)`, `r = required_support ∈ [1, MAX_AGG]`; subgroup = the `m` smallest `node_value` in `A`.

**Support** [FR12]: node `n` signs iff `x` is inside `n`'s local grace window ∧ `n ∈ A` ∧ `n ∈ subgroup` ∧ `n` has not supported a different block for the same `(x, p)` ∧ no tail replay pending locally. Relay [FR26]: Accepted iff format OK ∧ LRU-not-duplicate, plus (when evaluable) sig valid, tuple coherent, and, if `d` is on the local active chain, supporter ∈ subgroup ∧ no evidence yet.

**Evidence** [FR27]: only the proposer `x` accumulates; once `|supports| ≥ r` it emits evidence `e` with
`supporter_vote_sum = (⌊m/2⌋ + 1)·av_{p−1}(x) + av_{p−1}(u)`
(independent of which `r` members signed). Only `x` may create blocks above `d` on that branch (any other creator ⇒ exact evidence). Intervening replay blocks and `e` carry `consumed_votes = 0` and `first_voted_node = x`; replays are spaced by `deviation_replay_insertion_delay_ms`, `e` is emitted with no delay. If the needed support never arrives, the subgroup is not widened; the next grace expiry admits the next candidate with a fresh subgroup [ADR-015].
Resulting contribution at `p`: `v(d) + v(e) = (⌊m/2⌋+2)·av(x) + av(u) > av(u)` [FR12 (a)].

## 10. `snake_chain` (bounded window)

### 10.1 Window
Active length `≤ W`; the tail does not advance before length `W`. Extending past `W` drops tail block `t`. If `t` carries essential state, the new head must be (or carry) the matching replay, else the head is invalid [FR48]. Each dropping block triggers ≤ 1 replay category (T2/T3 exclusion), so one head always suffices:

| dropping `t` | required head content |
|---|---|
| chain-config | byte-identical chain-config block [FR49] |
| balance block, or tx block holding the only in-window seed of some node | balance block (§10.2) |
| tx block with unspent UTXO outputs | zero-input carry-forward tx (§10.3), plus optional ordinary txs (no T2) |
| evidence block | none |

The replay creator receives `replay_block_reward` [FR36 (c)].

### 10.2 Balance coverage [FR50]
Invariant: every registered node has a seed source (balance entry or registration) inside the window.
- Trigger 1: nodes with `seed_source_sequence = S_tail` ⇒ mandatory entries.
- Trigger 2: length = `W` ∧ nothing else due ∧ blocks since the last balance block `> ⌈W / ⌈N/K⌉⌉` (`N = M+1`, `K` = entries per block).
- Fill: mandatory entries, then canonical bonus pack ordered by `(seed_source_sequence asc, id asc)` up to `L`; any other set is invalid. Entries = state at `s−1`.

### 10.3 UTXO carry-forward [FR51, ADR-016]
For a dropping tx block `t` with unspent set `O = {o : U_t[o] = 1}`: one zero-input tx at the head (1:1 with `t`, no coalescing), outputs `{(addr_o, a_o − c) : o ∈ O, a_o ≥ c}`, `c = custodian_fee`; outputs with `a_o < c` are discarded. Acceptance requires (i) the tail advances by exactly one; (ii) `t` is type 1 with UTXOs; (iii) output multiset = `O` after the fee; (iv) below-fee outputs omitted; (v) no extra outputs. Carry-forward is vote-neutral and fee-free. New references are `(head_seq, i')`; old references die.

## 11. Fork choice

- Per-block value: `v(b) = consumed_votes(b)` (normal); `v(e) = supporter_vote_sum` (evidence); `0` for replay blocks between `d` and `e` [FR21].
- `BV(h) = Σ_{b ∈ (S_tail, h]} v(b)`, relative to the common `S_tail`; maintained incrementally (on tail slide subtract `v(tail)` from all heads).
- Admissible head: a continuous tip-ending segment of `≥ W` blocks (before maturity: the whole genesis-anchored chain); only Connected/Active heads.
- Active = `argmax BV` over admissible heads; ties: larger tip `|b|` ⇒ lower tip creator id ⇒ lower tip hash.
- Re-evaluation triggers: only a non-active head being extended (incl. a new fork) or Stored→Connected; that head alone is compared with the active head [FR22].
- Switch [FR23, FR58], divergence point `D`:
  - Cheap zone `D ≥ S_tail + W − Hv`: atomic undo to `D` and redo forward with Tier 3 (mempool reconciled per block; failure ⇒ FR5 on the candidate).
  - Deep zone `S_tail ≤ D < S_tail + W − Hv`: only if `tip ≥ S_tail + W − 1` ∧ `BV` higher ⇒ full processing pass on the candidate; on failure re-run on the original chain; on failure again ⇒ collecting.
  - `D < S_tail`: the branch is reclaimed and can never be switched to.
- Storage pressure: evict exactly one side branch, lowest `BV` (ties: lowest tip seq, creator id, hash), back to the shared ancestor; active blocks are never evicted [FR57]. `chain_heads` overflow: evict the non-active head with the lowest `head_sequence` [FR19].

## 12. Economics (supply flows)

- Genesis: node #0 self-transfer of `initial_total_network_currency` [FR54].
- Per accepted block, creator credit: `mining_reward` (minted) + Σ fees (T1/T2 explicit `fee`; T3 `in − out`; carry-forward 0) + `replay_block_reward` per replay-bearing block (minted; no debit counterpart specified) [FR36].
- Burned: `registration_price` per registration; `custodian_fee` per carried-forward UTXO per carry-forward; discarded below-fee UTXOs.
- Vote credit per tx = `vs`, independent of amount or fee.

## 13. Genesis and trust anchor [FR54, FR69]

Block #0 (by node 0, `previous_hash = 0³²`): registration of node 0 (`new_node_id = 0`, `new_pk = pk0`) + self-transfer of the initial supply, `vote = 0`; bypasses balance and fee checks; `M := 0`. Block #1: chain-config with `content_sig` by `sk0`. Bootstrap exceptions apply only if sequence ∈ {0,1} ∧ content matches. `initiateGenesis` only on node 0; it locks the config and goes ready directly. Any artifact asserting a node-0 key `≠ pk0` is exact evidence.

## 14. Parameters (chain-config ids; defaults) [config-spec §4.1]

| id | param | default | | id | param | default |
|---:|---|---|---|---:|---|---|
| 1 | `inter_block_interval_ms` | 60 000 | | 20 | `block_fill_threshold_percent` θ | 80 |
| 2 | `grace_period_window_ms` g | 30 000 | | 21 | `active_chain_length` W | 500 |
| 3 | `block_size_limit` L | 2016 | | 22 | `mempool_replenishment_interval_ms` | 500 000 |
| 4 | `max_block_utxo_output` | 255 | | 23 | `custodian_fee` c | 1 |
| 5 | `mining_reward` | 0 | | 24 | `registration_price` | 100 |
| 6 | `vote_scale` vs | 1000 | | 25 | `tx_fee_per_byte_min` | 0 |
| 7 | `vote_interest` vi | 5 | | 26 | `tx_fee_per_byte_max` | 1000 |
| 8 | parent retry per head ms | 120 000 | | 27 | `deviation_replay_insertion_delay_ms` | 300 000 |
| 9 | parent min emit ms | 10 000 | | 28 | `replay_block_reward` | 100 |
| 10 | `required_support` r | 3 (⇒ m = 5) | | 29 | VM fuel limit | (= ceiling) |

Literal-only (bound-checked at acceptance): 3, 4, 10, 21. Others may be bytecode programs reading other params and chain-info (currently: registered-node count). Acceptance checks include `1 ≤ r ≤ MAX_AGG`, `vs ≠ 0`, `W ≤` build capacity, `θ ≤ 100`, `fee_min ≤ fee_max` (literals only) [config-spec §6].

## 15. Specification gaps, ambiguities, drifts (from sources)

- [OG-008] Evidence payload byte encoding and its binding to the approved deviation block (hash/sequence) are unspecified.
- [OG-013] UTXO/balance-input signature preimage ("this input + all outputs") is undefined: header, tags, counts, and `vote` coverage are unstated.
- [OG-011] UTXO causality (`q < s`, no same-block spend) exists only in code, not in FR6/FR9.
- [OG-012] UTXO reference bound is worded three ways (retained tree / retained window / `q ≥ S_tail`).
- Support-message signed content: FR12 = `(proposer, sequence, block_hash)`; FR26 field = "signature over deviation_block_sequence".
- Carry-forward discard: Algorithm 12 wording ("amount becomes smaller than fee") vs FR51 (iv) (`a < c` ⇒ discard); read literally, `a = c` yields a zero-amount output.
- Grace-period window origin (what starts the timer) is "Not specified" (operating model). How a receiver/pass checks "admitted grace-period fallback" (invariant I-10) for historical blocks is not defined.
- Fee policy: only "per-byte min/max bounds"; the exact validity predicate is not stated.
- Post-MVP: sequence wrap [OG-010]; long-disconnect recovery [OG-006]; concurrent ingestion during processing [OG-007]; dynamic custodian fee / UTXO saturation [OG-005].

## 16. Security-relevant facts (stated, not evaluated)

1. Time-dependent rules (grace admission, pacing soft-fail, support eligibility) use each node's local clock and local arrival times; there is no chain-verifiable time.
2. `consumed_votes(b)` includes vote credits from transactions inside `b` itself (§7 order). `BV` is a sum of these values.
3. No-self-vote forbids only `vote = initializer`; voting for any other existing id is unrestricted. Each tx adds `vs` regardless of value; `tx_fee_per_byte_min` defaults to 0.
4. Interest bump ≤ `vs` per block per node; with defaults, ~0.5 %/block until `av ≥ 200·vs`.
5. Support non-conflict is scoped to `(proposer, sequence)`: one node may support deviations by different proposers at the same sequence. `A` and `seed` are evaluated per branch on the supporter's local chain.
6. If `|A| < r`, no evidence can be formed (threshold stays `r`; `m` is capped at `|A|`). The seed `H(tail_hash ‖ x ‖ p)` contains no proposer-controlled block content; tail hash is fixed `W` blocks earlier.
7. `supporter_vote_sum` is a closed form of chain state, not of the signer set.
8. Schnorr aggregate weights depend on `(Σ r_i mod p, m, i)` only, not on the public keys. Registration requires `new_key_sig = Sig_{sk_new}(new_pk)` (proof of possession, ordinary signature type).
9. `hash(b)` covers the signature; the block signature covers the bytes with the signature field zeroed.
10. Block-level rules for T1/balance inputs are `s > anchor` + no duplicate within the retained candidate chain; the lower bound `anchor ≥ S_tail` appears only at mempool intake (FR14) and mempool reconciliation (FR32). No block-validity rule requiring it was found.
11. UTXO references `(q, i)` are branch-relative: after a reorg the same pair may name a different output; spends of outputs re-included at a different position become invalid [ADR-016].
12. Outside direct head extensions, blocks are stored before signature/state validation (opportunistic signatures; Tier 3 deferred); bounded storage is reclaimed by lowest-`BV` side-branch eviction.
13. Bootstrap acquisition picks the highest tip sequence (not value) among qualifying segments; the processing pass auto-accepts pre-seed state-dependent checks and trusts obligations and UTXO references preceding a window-anchored segment.
14. Ready nodes discard blocks with `S_new ≥ S_head + W`; forks with `D < S_tail` are deleted, so a partition longer than `W` blocks becomes a permanent fork (operator recovery only).
15. No equivocation detection or penalty is specified; same-creator same-sequence conflicts are resolved only by the FR21 tie-break (size ⇒ creator id ⇒ hash).
16. Configuration is immutable and anchored to compiled-in `pk0`; any change requires a new chain. Unknown config ids cause rejection (firmware-capability gating).
17. Branch switching is local and pairwise (triggered head vs active head only); `Hv` differs per node and changes only the switch path (cheap vs deep), not the selected chain.
