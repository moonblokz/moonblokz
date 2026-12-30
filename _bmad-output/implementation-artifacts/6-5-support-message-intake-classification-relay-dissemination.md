# Story 6.5: Support-Message Intake, Classification & Relay Dissemination (FR26)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 is RATIFIED (Project Lead, 2026-11-12) as option (b), a `SupportView`. D2 and D3 are RATIFIED as recommended (2026-11-12). D4 (option (a)), D5 (with (iv-c)) D6 (option (b)) and D7 (as recommended) are RATIFIED (2026-11-13). All of D1–D7 are ratified.** Task 1, the KB change, runs only after the Project Lead ratifies them. The ACs are written for the recommended option of each decision, and each AC names the decision it depends on. If a decision is ratified differently, update the AC before Task 3.
>
> **Read "Decisions" and "What does not exist" before starting.** This file reconciles `epics.md` Story 6.5 (`:1372-1416`) against the PRD (FR26, FR27, FR63), the decision register, the architecture, the operating model, the radio doc and the source. Where they differ, this file wins.
>
> **Baselines (2026-11-12):**
> - `moonblokz-blockchain` `main` = `334970c` (Story 6.4 merge #33). 393 tests, clippy clean. `api.rs` is 19 781 lines; production code ends at `:7277`, and `mod tests {` is at `:7280` (its `#[cfg(test)]` at `:7279`). The Story 6.4 test banner is at `:18825` and runs to the end of the file.
> - Crypto-lib line numbers in this file are for **`main`** (`d1cabaf`): `MultiSignatureTrait::new` `:240`, `PublicKeyTrait::new` `:283`, `verify_multi_signature` `:317`. The local `chore/rustfmt-default` checkout has them at `:274`, `:317`, `:351`.
> - `moonblokz-radio-lib` `main` = `cc25c66` (PR #3, rustfmt-default). It is a path-dep of `moonblokz-node` and `moonblokz-radio-simulator`, not of the blockchain.
> - `moonblokz-info` `main` = `5ba1e6b` (PR #70, the 6.4 ratification and built status).
> - `moonblokz-configuration` `main` = `774d928`, `moonblokz-vote` `main` = `6737de1`. No change is expected in either.
> - `moonblokz-crypto-lib`: the local checkout is on `chore/rustfmt-default` (`d7b7cdf`, one formatting commit ahead of `main`). Do not touch it; 6.5 needs no crypto change.
> - Next free register numbers: **DEC-229**, **O-039**, **AR-023**.
>
> Line numbers below are for these commits.

## Story

As a blockchain-module developer,
I want the FR26 support-message intake surface that classifies every inbound support message as Accepted or Rejected in every lifecycle state, with a bounded relay-dedupe cache, and the radio layer's `Support` message carrying the DEC-187 content,
so that the network converges fast on deviance resolution with bounded memory and deterministic, transport-independent classification, and Story 6.6's proposer receives exactly the supports it needs (FR26, FR63, NFR1, NFR5; DEC-187, DEC-199, DEC-218).

## Acceptance Criteria

**AC1 — The intake surface (FR26, FR63, FR65, AR4; D1).**
- **The inbound view (D1, ratified).** `approval.rs` gains a public borrowed view, re-exported from `lib.rs` next to `SupportMessage`:
  ```rust
  pub struct SupportView<'a> { body: &'a [u8] }
  impl<'a> SupportView<'a> {
      pub fn from_bytes(body: &'a [u8]) -> Option<Self>
  }
  ```
  - `body` is the **hop-invariant** part of the radio `Support` message: radio bytes `[5..len)`. That is `deviation_sequence u32 ‖ supporter_node_id u32 ‖ proposer_node_id u32 ‖ deviation_block_hash [32] ‖ support_signature [MULTI_SIGNATURE_SIZE]`.
    - All integers are little-endian (DEC-218).
    - The length is 108 B with Schnorr and 92 B with BLS.
  - **`from_bytes` is FR26 (i).** It returns `Some` iff `body.len() == 44 + MULTI_SIGNATURE_SIZE` exactly. It is the only constructor, and it does no other check: the field values are classified by `receive_support`.
  - **Public surface: the type and `from_bytes` only.**
    - The field reads are `pub(crate)` fixed-offset helpers in `approval.rs`, used by `receive_support`. There are no public accessors (§0).
    - It has no derives: it holds a borrowed slice, and no consumer needs `Debug` / `Clone`.
  - The radio type byte and the relay sender (`[0]`, `[1..5)`) are not part of the body. Classification therefore cannot depend on the transport origin, by construction (FR26, FR63).
  - This follows the `BlockView` precedent: the bridge parses with the module's own parser, and a `None` is that parser's format rejection.
- **The method.** `api.rs` gains, next to `receive_block` (`:2549`), the signature of architecture §3.1 (`:296-297`) unchanged:
  ```rust
  pub fn receive_support(&mut self, support: SupportView<'_>, now: u64) -> CallResult<ReceiveSupportOutcome>
  ```
  - **The bridge contract:**
    - `SupportView::from_bytes(..) == None` is handled exactly like `Rejected`: drop it and do not relay it.
    - `receive_support` is called only with a parsed view.
    - Record this in both docs.
  - `now` is unused. The parameter stays because every other intake entry point takes it (architecture §3.1).
- **The outcome.** A public enum in `api.rs`, next to `ReceiveBlockOutcome` (`:352`). Every other outcome enum lives there (`:217`, `:352`, `:433`). Re-export it from `lib.rs` the way `ReceiveBlockOutcome` is re-exported:
  ```rust
  #[cfg_attr(test, derive(Debug))]
  #[derive(PartialEq, Eq)]
  pub enum ReceiveSupportOutcome { Accepted, Rejected }
  ```
  - It has no reason payload, by FR10's minimal-response convention.
  - `Accepted` means "relay it": the bridge reports `MessageProcessingResult::NewSupportAdded(message)` to the radio layer (radio-lib `lib.rs:843-846`). `Rejected` means drop it and do not relay it.
  - The bridge itself (AR12) is out of scope; record this mapping in the outcome's doc.
- **`NextCall`.** Support intake schedules nothing, so it returns `self.next_parent_recovery_call()` (`api.rs:6487`).
  - Never return `NextCall::Idle` unconditionally. The bridge re-arms its timer from the latest call, so `Idle` would drop a pending parent-recovery deadline.
- **`restart_refused`.** A node with `restart_refused` set (`:863`) returns `(Rejected, NextCall::Idle)`, exactly like `receive_block`'s gate (`:2566-2571`).
  - The field's doc says the module stops accepting work once it is set, and relaying is work.
  - A refused node schedules nothing, so `Idle` is correct there and is the precedent.
- **No FR1 gate.** The method runs in Collecting and Ready. Processing is never observable between calls (operating model `:12`), so there is no third case to build. FR1's gating list is not extended.
- **No durable write, no chain-state change.** Intake changes neither the active chain, a branch value, `chain_heads`, the non-conflict ring, the support floor `F`, nor storage. Its only state change is the dedupe cache (AC3).

**AC2 — Check order and the per-state rule (FR26 (i)–(v); D3, D4, D5).** The checks run in this order: cheapest first, and the 1.9 s signature verification (system constraints `:104`) last. The first failing check returns `Rejected`; reaching the end returns `Accepted` and inserts the key.
1. **(i) Format.** This is `SupportView::from_bytes` (AC1, D1), done before the call. Inside `receive_support` the view is already length-checked, and the fields are read at fixed offsets.
   - `MultiSignature::new` is **not** called by `from_bytes`. On Schnorr it only checks the length (crypto-lib `schnorr_crypto_bigint_signer.rs:132-153`). It runs in step 7, only when the signature is verified.
2. **(v) Dedupe lookup.** Compute the key (AC3). A cache hit returns `Rejected` ("already known, not relayed again").
3. **On the active chain (D4).** The deviation is **on the active chain** (short: *on-chain*) iff all of the following hold. (FR26's "locally resolved" is renamed: "resolved" stays reserved for DEC-198 / DEC-219's `s ≤ F`.)
   - the node `is_ready()`;
   - `BlockTable::find(deviation_sequence, &hash)` (`blocks.rs:426`) returns an entry flagged `is_on_active_chain`;
   - `S_tail ≤ deviation_sequence ≤ S_head` (`active_snake_chain_window()`, `api.rs:6588`). Window membership is by sequence, never by the flag, because horizon blocks below the tail keep the flag (the 6.14 pitfall).
4. **When on-chain: the supporter watermark, and (iii) tuple coherence (D4).**
   - **The watermark (RAM, first).** `supporter_node_id > node_info.max_known_node_id()` (`node_info.rs:240`) means `Rejected`.
     - A valid supporter for an on-chain `d` is in `A` at `p − 1` on this chain. Node ids are contiguous, so its id is at most the head's watermark (the F2 watermark rule).
     - This also rejects every id `≥ MAX_NODES`.
     - Do **not** use `public_key_of == None` as the criterion: a node in the pre-seed zone can lack a key (`api.rs:4577-4580`).
   - **The header.** Read `d`'s header once (`header_at`, `api.rs:2900`), which gives `(creator_d, first_voted_d)`.
     - **`proposer_node_id == creator_d`**, else `Rejected`. The signed content binds the proposer, and an honest supporter signs only `x.creator()` (6.4 AC7). A mismatched proposer would also select a different subgroup in (iv).
     - **`d` is in deviation form:** `creator_d ≠ first_voted_d`, else `Rejected`. FR12 never supports a normal-form block (6.4 AC3).
     - **A failed read is local:** (iii) and (iv-b) are deferred, and (iv-a) still runs. Never reject on local I/O.
5. **When on-chain: (iv-a) and (iv-b) of the subgroup gate (D5).**
   - **(iv-a), the evidence half: RAM only, always evaluated when on-chain.**
     - Walk the active chain from `active_chain_head_idx` down to `p + 1` by `parent_ref`, at most `W` RAM hops and no reads.
     - Any entry whose `payload_type()` is `PAYLOAD_TYPE_APPROVAL` (flags bits 3–4, `blocks.rs:205`) means `Rejected`: the deviation already has its evidence.
   - **(iv-b), the subgroup half: evaluated only when all of these hold, otherwise deferred.**
     - `d`'s header was read (step 4);
     - `self.active_set.is_valid()` (6.4 gates on it at `api.rs:2690`). The counter is invalidated at `:3216`, `:5396`, `:5709`, `:6162`, `:6211` and `:6770`, and an invalid counter gives a garbage verdict in both directions;
     - `active_chain_length()`, `verification_horizon()` and `active_configuration()` (for `required_support`) are all `Some`;
     - `p + H > S_head` (the 6.4 bound: the `p − 1` correction's dropped blocks are still in the horizon, so at most `2H` reads);
     - every active block in `(p, S_head]` is by `creator_d`. This is the walk the 6.4 shape check already does, so share it (AC4).
   - **When it is evaluated:**
     - `u = first_voted_d`. That is the validated header, which is sound because `d` is on the active chain at `S_tail ≤ p`.
     - The supporter must be in `A'` at `p − 1` and among the `m` smallest `node_value`s, with `A' = A \ {proposer, u}` and `r_eff` / `m` as in FR12. Otherwise `Rejected`.
     - The seed uses 6.4's `circulating_currency_at` stub (DEC-212).
     - A local read failure inside the walk or the `p − 1` correction makes `in_subgroup_at` return `None`, which defers (iv-b) (AC4).
6. **(iv-c) The `u`-block stop (D5; Ready, on-chain or not; Project Lead, 2026-11-13).** A node that holds the originally-top node `u`'s own block at `p` stops relaying supports for deviations at `p`: the deviation can no longer win (supporters stop, DEC-183; the proposer discards, FR27), so every further relay is wasted airtime.
   - **`u` and `p − 1` come from the first applicable source.** Each source is a header that cannot be forged to someone else's harm:
     - (a) on-chain: `u = first_voted_d` (step 4's read, validated), `p − 1 = d.parent_ref`;
     - (b) the hash is held off-chain, and its parent is the active-chain block at `p − 1` (`ancestor_at(head, p − 1)`): read its header (1 read), `u` = its `first_voted_node`, unless it is in normal form. Its header is only Tier 2, but a forged one can stop only its own creator's supports;
     - (c) the hash is not held, and the active block at `p` (`ancestor_at(head, p)`) is an approval-less deviation (deviation form; no type-4 above `p`, by the (iv-a) flag walk): read its header (1 read), `u` = its `first_voted_node` (validated), and `p − 1` is its parent;
     - (d) otherwise the check is not evaluable and is deferred.
   - **The stop.**
     - Find a child of `p − 1` (`parent_ref == idx(p − 1)`, a RAM scan) that is not the deviation block itself, is **validated** (`is_on_active_chain()` or `is_signature_verified()`, both RAM flags), and whose creator is `u` (one `header_at` per such sibling). If one exists, the support is `Rejected`.
     - **Validated only,** because stopping relay is the dangerous direction (liveness): a planted, unverified "`u`-block" must not silence a legitimate deviation. A genuine `u`-block that is still unverified (`u`'s key not branch-independent at `p − 1`) only loses the shortcut, which is the safe direction.
     - A failed read skips that sibling. Local I/O never rejects.
   - **The scan is 6.4's resolution-stop scan** (`api.rs:2767-2779`), factored into one helper shared with `evaluate_support` (AC4). There is no second traversal.
   - **Cost:** a RAM scan of `MAX_BLOCKS` `parent_ref`s, at most 1 header read for `u` in cases (b) / (c), and 1 read per validated sibling (typically none).
7. **(ii) The signature, whenever the key is derivable (D4).**
   - **Derivable** means one of:
     - `supporter_node_id == 0` (the trust anchor, `node_zero_public_key`, in every state);
     - Ready and on-chain, and `node_info.public_key_of(supporter)` is `Some`;
     - Ready, not on-chain, `key_is_branch_independent(supporter, S_tail)` (`api.rs:4618`), and `public_key_of(supporter)` is `Some`.
   - In Collecting, only node 0's key is derivable: the key table is empty outside Ready (`node_info.reset()` at `:1427`, `:1531`, `:3365`, `:3537`, `:5205`, `:3031`).
   - **The practical reach of the third case is narrow (D4).** FR50 balance replays move each node's seed source to the newest balance block (`move_seed_source`, `api.rs:4153-4156`), which lies inside the window. So outside an on-chain deviation, a key is in practice derivable only for node 0, for a released seed source (`SEED_SOURCE_RELEASED`, `:6395`), or for a node seeded exactly at the tail.
   - If derivable: build `support_message_bytes(proposer, deviation_sequence, &hash)` (`approval.rs:126`), then `MultiSignature::new(sig)` and `PublicKey::new(key)`. Mapping `Err` to `false`, call `self.crypto.verify_multi_signature(..)`. `false` means `Rejected`.
   - Do the verification in its own `#[inline(never)]` frame (the `verify_signature_bytes` pattern, `staged_validation.rs:223-237`).
   - Not derivable: deferred.
8. **Accept.** Insert the key into the cache (AC3) and return `Accepted`.
- **Not on-chain** (Collecting; Ready with the block absent, off the active chain, or outside the window): steps 4 and 5 are skipped, step 6 runs in Ready (cases (b) to (d)), and step 7 runs only for a derivable key. That is FR26's active-chain-coverage exception, read as D4 ratifies it.
- **Determinism (FR63, NFR5).** The outcome is a function of `body` plus the module state (blocks, window, key table, configuration and the dedupe cache). It touches no `Prng`, and the subgroup is chain-derived (6.4 AC8).

**AC3 — The relay-dedupe cache (FR26 (v), NFR1; DEC-199; D2, D3).**
- **The struct.** `SupportDedupe` in `approval.rs`, a `Blockchain` field next to `non_conflict` (`api.rs:944`), with a size comment in the same style.
  - It holds `entries: [[u8; 12]; 128]` (1 536 B; packed so that the KB's "128 × 12 B" is the real size) and a `next: u8` FIFO cursor.
  - An entry is `deviation_sequence u32 ‖ key u32 ‖ node u32`. The fields are key-agnostic, so that Story 6.13's twin vote (`(s, key, voter)`, DEC-199) uses the same struct with no change.
- **The key (D2).** `key = key_of(&calculate_hash(&body[4..]))`, with `body` the view's slice: the first 4 bytes, LE, of a SHA-256 over everything after the sequence (supporter, proposer, hash and signature). Reuse `NonConflictRing::key_of` (`approval.rs:211`); do not write a second helper.
  - The digest covers the proposer. A copy with only the proposer field changed is therefore a different entry, so a forger cannot pre-empt the real message's cache slot (D2).
- **Policy (D3).**
  - **Lookup** is a linear scan of the 128 entries for `(sequence, key, node)`.
  - **Insert** happens only on `Accepted`. It overwrites `entries[next]` and advances `next` modulo 128 (FIFO: the oldest insertion goes first). A hit does not refresh the entry.
  - **Empty slots** are all `0xFF` bytes, with no separate occupancy flag. The only input that can match an empty slot is the exact triple `(u32::MAX, 0xFFFF_FFFF, u32::MAX)`. That is a junk message, and treating it as a duplicate (`Rejected`) is harmless, so no special case is needed. Pin it with one unit test.
- **Lifetime.** `const fn new()` builds an empty cache. Initialize it in `new` / `init` only. It is never cleared afterwards, not even at a DEC-205 re-entry to collecting. It is non-durable (FR59), so a restart is a fresh `init`.
- **Own emissions.** When Story 6.4's `evaluate_support` emits (`api.rs:2802-2809`), insert the emitted message's key too. Otherwise the node re-relays its own support when a neighbour echoes it back. This is the one 6.4 path that changes.
  - The key needs the post-sequence bytes in wire order. Add one private helper in `approval.rs`, `support_body_tail(supporter, proposer, &hash, &sig) -> [u8; 40 + MULTI_SIGNATURE_SIZE]`, so that emission and intake hash the identical layout.
  - Intake hashes the view's `body[4..]` directly. The test helper of AC7 builds the full body as `sequence ‖ support_body_tail(..)`.
  - The Schnorr nonce is deterministic (crypto-lib `sign_common`), so a 6.4 re-send is byte-identical and hits this key.
- **Constructor tests.** Update `init_sets_expected_defaults` (`:7716`, an exhaustive destructure) and `init_is_equivalent_to_new` (`:7790`), and give the type `#[cfg_attr(test, derive(PartialEq))]`. Run Miri `init_`.

**AC4 — Reuse the 6.4 subgroup code for any node (FR26 (iv), FR12; D5).**
- **`local_in_subgroup` (`api.rs:2824`) becomes `in_subgroup_at(&self, node: u32, …) -> Option<bool>`.** The local node is no longer hard-wired (`:2863`, `:2865`, `:2868`).
  - 6.4's `evaluate_support` passes `self.local_node_id` and maps `None` to no support, as today. Intake passes the supporter and maps `None` to "defer (iv-b)".
  - **`None` means a local failure,** that is, a failed `ancestor_at` or `header_at` in the `p − 1` correction (`:2843-2852`). In intake a local I/O failure must never become `Rejected`.
  - **`Some(false)` is the only "not a member".** That includes a returning creator `≥ MAX_NODES` (`:2843-2852`): it comes from a validated block, so it is chain data, not local I/O.
  - **Bounds:** `node > last_node` (`max_known_node_id().min(MAX_NODES − 1)`) is `Some(false)`. Check it **before** the `member` closure indexes `returned[node]` (`:2858-2862`), which is evaluated eagerly. For intake, AC2's watermark check already guarantees this, but the helper must not rely on its caller.
- **The walk above `p`.** 6.4 does this walk inline in `evaluate_support` (`:2753-2765`: creators must equal `creator_d`, no `PAYLOAD_TYPE_APPROVAL`). Factor it into one private helper shared by both callers.
  - It returns a tri-state: **evidence** (a type-4 block above `p`), **foreign** (another creator above `p`), or **clean**, plus **read failed**.
  - The evidence part is RAM only (flags) and runs first, over the whole active chain above `p`.
  - The creator part reads headers (the `header_at(cur)?` at `:2757` becomes the read-failed state) and runs only under `p + H > S_head`.
  - 6.4 maps every state but clean to no support, as today. Its 393-test suite, including M1–M13, stays green.
- **The sibling scan (AC2 step 6, (iv-c)).** 6.4's resolution-stop scan (`api.rs:2767-2779`: children of `p − 1`, creator `u`) becomes one private helper shared by `evaluate_support` and intake.
  - It takes one `validated_only: bool`:
    - **6.4 passes `false`,** so its behaviour is unchanged: any held `u`-block stops emission, which is the conservative direction for a signer;
    - **intake passes `true`** (on the active chain or signature-verified).
  - The `parent_ref` and flag filters run before any `header_at`, so only candidate siblings cost a read.
  - A failed read skips that sibling for intake. For 6.4 it keeps its current outcome (no support).
  - The helper may walk down from the `chain_heads` tips instead of scanning the table, if that is measured faster: every retained block is a head or an ancestor of one. Keep a single implementation either way.
- **Pure functions** (`subgroup_seed`, `node_value`, `subgroup_size`, `in_subgroup`) are reused unchanged.

**AC5 — Radio-lib `Support` layout (DEC-187, DEC-218; radio doc `:305-307`; D6).** This goes in `moonblokz-radio-lib`, on its own branch and PR.
- **Constructor.** `RadioMessage::support_with` (`radio_message.rs:1141-1165`) gets the DEC-187 layout:
  - `[0]` `0x09` ‖ `[1..5)` sender ‖ `[5..9)` `deviation_sequence` ‖ `[9..13)` supporter ‖ `[13..17)` proposer ‖ `[17..49)` `deviation_block_hash` ‖ `[49..)` signature.
  - That is 113 B with Schnorr and 97 B with BLS. radio-lib has no crypto dependency, so the signature stays a caller-supplied `&[u8]`.
  - **Refuse** a signature that would make the message longer than `RADIO_PACKET_SIZE` (215 B; the signature can be at most 166 B). Return the crate's `MessageError`, never panic. Today an oversized signature panics at `:1156-1158` or later in `get_packet` (`:1298-1299`).
  - Keep the parameter order readable: `(node_id, sequence, supporter, proposer, hash: &[u8; 32], signature: &[u8])`.
- **The body accessor.** Add one method that returns the hop-invariant bytes `[5..len)` for a `Support` message and `None` for any other type. This is the slice the bridge passes to `receive_support`.
  - Do not add per-field getters. The blockchain parses the body (§0: no convenience accessors).
- **Relay distinctness (the wait-pool collision, D6).**
  - **The bug.** `payload_checksum()` (`radio_message.rs:1430-1443`) returns `None` for `Support`, and `WaitPool::update_message` (`wait_pool.rs:341-360`) treats `None` as a wildcard.
    - So `add_or_update_message` (`wait_pool.rs:453`; its update block is `:461-472`) **merges** a second support for the same sequence from another supporter into the first entry, and never relays it.
    - One approval round is about 79 supports at the same `p` (AR-007), so this would stall every round.
  - **Where `Support` actually goes.** It is single-packet (`radio_packet.rs:148-159`), so `rx_handler.rs:263-279` hands it straight to `process_message`. The two `Support` paths are:
    - `relay_manager.rs:776-800`: `contains_message_or_reply` (full `PartialEq`), then `update_message(…)` at `:791` for scoring;
    - `:948-971`: `NewSupportAdded` → `add_or_update_message` → `update_message`.
    - `LastReceivedMessages`, `CheckIfAlreadyHaveMessage` and `process_received_packet` (`relay_manager.rs:595-604`) are on the multi-packet branch only, and never see a `Support`.
  - **The fix: for `Support`, `update_message` matches an item only by full equality,** `item.message == *message` (`PartialEq` over `[5..len)`, `radio_message.rs:1702-1719`, which ignores the relay sender).
    - Both call sites have the message (`relay_manager.rs:791`, `wait_pool.rs:463`), so pass it in. Other types keep the `(type, sequence, checksum)` match unchanged.
    - This also fixes the scoring at `:791`, which today credits the first `Support` item with the same sequence instead of the matching one.
  - **Do not add a `Support` arm to either `payload_checksum()`.**
    - CRC32C is affine. An attacker who has seen a real support S can build an S′ (another proposer, or an unregistered supporter) with the same `(sequence, CRC32C)` by adjusting four signature bytes. S′ is accepted unverified in the deferred case and then shadows S in the wait pool.
    - That would reopen in the radio the forgery hole D2 closes in the blockchain.
    - `RadioPacket::payload_checksum`'s `Support` arm would also have no consumer, because `Support` is never multi-packet (§0).
- **Docs.**
  - `sequence()`'s doc and comment (`:1343-1354`) must match the code. It returns a sequence for AddBlock, RequestFullBlock, Support and RequestBlockPart; the comment "Only AddBlock and AddTransaction" is wrong twice, because AddTransaction has none.
  - `RadioPacket::payload_checksum`'s doc (`radio_packet.rs:115-117`) wrongly lists `Support` and omits `AddTransaction`: fix the doc only.
  - The wait-pool docs state the full-equality rule for `Support`.
  - `README.md:92` ("All other messages fit in ~100 bytes"): Support is 113 B.
  - `README.md:189`: the Support relay rule.
- **Tests.**
  - layout round-trip at Schnorr and BLS signature lengths;
  - an oversized signature is refused;
  - the body accessor returns `None` for other types;
  - two supports with the same sequence and different supporters are both queued in the wait pool (red on `main`, green after the fix);
  - an identical copy, even from another relay sender, still updates the existing item;
  - the `:791` scoring update credits the matching item, not the first one with the same sequence.
- **Wait-pool capacity (flag, no change).** `WAIT_POOL_SIZE` is 5, 10 or 20 (`lib.rs:184-190`), against about 79 supports per round at the same `p`. After the fix, supports compete for slots and the lowest-scoring ones are dropped (`wait_pool.rs:440-452`). Record this for AR-007's simulator confirmation, in deferred-work.
- **TwinVote `0x0A` is not added** (DEC-202: Story 6.13 allocates it).

**AC6 — Proposer and twin-vote seams: none built (FR27, FR71; D7).**
- When the local node is the proposer, 6.5 classifies like any other node. The FR27 accumulation call is Story 6.6's, inside `receive_support` after `Accepted`. 6.5 adds no hook, field or `todo!`.
- **The epics AC "the proposer's deviation is always on its own active chain, so gate (iv) always runs" is superseded by DEC-200.** In the sibling case gate (iv) is deferred, and FR27's accumulator-time check is authoritative. Note this in the doc of `receive_support`.
- Twin votes (FR71) are not classified here. 6.13 decides their intake surface (the architecture has only `receive_support`) and reuses `SupportDedupe`.

**AC7 — Tests (deterministic; no production divergence).** Put the integration tests in a new `// ---- Story 6.5 ----` banner at the end of `api.rs` `mod tests`, and reuse the 6.4 fixtures:
- `support_chain(local)` (`:19160`): W = 16, `u = 1`, `A = {0, 1, 3, 4}`, node 2 registered and idle;
- `long_support_chain` (`:19678`): W = 8, H = 1;
- `deviation_after` (`:19166`), `local_node` (`:19054`), `key_of` (`:19048`);
- `support_for(node, block)` (`:19180`) to produce real signed supports from subgroup members.
Build the body with a small test helper from a `SupportMessage`: `sequence ‖ support_body_tail(..)` (AC3's private helper). Do not add any other serializer.

The tests below are all deterministic:
1. **Ready, on-chain, member, valid → `Accepted`.**
   - Use the message 6.4 actually emits for a direct deviation, received by a third node.
   - A second identical delivery → `Rejected` (dedupe).
   - Relaying-sender independence holds by construction; assert it in the doc, not by a test.
2. **One `Rejected` test per check, each from the otherwise-accepted fixture of test 1, mutating one thing:**
   - `SupportView::from_bytes` returns `None` for a body one byte short and one byte long (a unit test in `approval.rs`; there is no `receive_support` call, because a `None` never reaches it);
   - a bad signature from a derivable supporter;
   - `proposer ≠ creator_d`;
   - `d` in normal form;
   - a supporter outside `A'` (proposer, `u`, idle node 2);
   - a supporter id above `max_known_node_id`, and an id `≥ MAX_NODES` (the watermark; no panic). Both are also rejected while (iv-b) is deferred, for example on a `p + H ≤ S_head` fixture;
   - a supporter in `A'` but not among the `m` smallest. The default fixture cannot express this (`A' = {0, 3}`, so `m = |A'|`); use 6.4's `required_support = 1` fixture (`api.rs:19560-19567`);
   - a type-4 block above `d` on the active chain;
   - `restart_refused` (with `NextCall::Idle`).
3. **The deferred paths.** Each test also pins that the deferred check *would* have failed:
   - **Collecting**, any supporter but node 0, garbage signature → `Accepted`;
   - **Collecting, supporter 0**, bad signature → `Rejected`;
   - **Ready, `d` unknown** (the hash is not held):
     - a supporter whose seed source is released (`SEED_SOURCE_RELEASED`), with a bad signature → `Rejected`. Build the fixture on a chain carried past `W + H` whose balance replay releases that node, or use node 0 if no release fixture is reachable, and say which in the completion notes;
     - a registered supporter seeded inside the window, with a bad signature → `Accepted` (the deferral, D4's narrow reach);
   - **Ready, `d` on a side branch** (6.4's shape (b) sibling) → `Accepted`. This pins the deferral of (iii) / (iv); supporter 3's key is not derivable there;
   - **Ready, `p < S_tail`** (outside the window) → (iii) / (iv) deferred;
   - **Ready, `p + H ≤ S_head`** → (iv-b) deferred, and (iv-a) still evaluated: a type-4 block above → `Rejected`;
   - **Ready, a foreign creator above `d`** → (iv-b) deferred;
   - **Ready, an invalid active-set counter** (e.g. right after a `commit_switch` early stop or an active-head deletion, the 6.4 invalidation paths) → (iv-b) deferred, not a garbage verdict;
   - **Ready, a failed read** in the `p − 1` correction (`FailingReadStorage`, `:13764`) → (iv-b) deferred, never `Rejected`.
3b. **The `u`-block stop (iv-c).** Each test starts from a fixture that is `Accepted` without the `u`-block:
   - **case (a), on-chain `d`:**
     - a validated (signature-verified) `u`-block sibling at `p` → `Rejected`;
     - the same sibling unverified → `Accepted` (the validated-only rule);
   - **case (b), the deviation held off-chain:** `u`'s block is the active block at `p` → `Rejected`;
   - **case (c), the hash not held:** the active block at `p` is another proposer's approval-less deviation, and a verified `u`-block sibling exists → `Rejected`;
   - **case (d), not evaluable** (the hash not held, and the active block at `p` is in normal form or absent) → deferred;
   - **a failed read** of a candidate sibling → not `Rejected`;
   - **6.4 regression:** an *unverified* held `u`-block still stops 6.4's emission (`validated_only = false`).
4. **The cache:**
   - FIFO eviction after 128 accepted inserts (the 129th insert drops the first; the first then re-accepts);
   - a hit does not refresh the entry;
   - `Rejected` messages are not inserted;
   - the cache survives a DEC-205 re-entry to collecting;
   - a proposer-field forgery of an accepted message gets its own key.
5. **Own emission:** after 6.4 emits, receiving the same body → `Rejected`.
6. **`NextCall`:** with a Stored head awaiting a parent, `receive_support` returns the same `NextCall::At` as `on_tick`'s computation, never `Idle`.
7. **AR16 replay:** two nodes built from the same blocks, fed the same support stream in the same order, produce the same outcome sequence. Include a stream with a dedupe hit, an eviction and a deferred message.
8. **6.4 regression:** M1–M13 and the 6.4 integration tests stay green with `in_subgroup_at`, and the emitted messages are byte-identical.

**Negative checks.** Mutate each of these and confirm a test fails; record each in the completion notes:
- N1: the dedupe key without the proposer;
- N2: the bounds check after the `returned[node]` index;
- N3: (iv-a) skipped;
- N4: (iii) `proposer == creator_d` skipped;
- N5: the window test by the flag instead of by sequence;
- N6: insert on `Rejected`;
- N7: `NextCall::Idle` returned;
- N8: (ii) skipped for a derivable key when not on-chain (D4);
- N9: (iv-b) evaluated with an invalid counter;
- N10: `in_subgroup_at`'s `None` mapped to `Rejected`;
- N11: the watermark check removed;
- N12 (radio-lib): the `Support` wait-pool match by `(type, sequence)` only;
- N13: (iv-c) without the validated-only filter (a planted unverified `u`-block stops the relay);
- N14: (iv-c) skipped;
- N15: the shared scan called with `validated_only = true` from 6.4 (its regression test catches it).

**AC8 — Gates and footprint.**
- **Gates:**
  - in `moonblokz-blockchain`: `cargo test --lib`, `cargo clippy --all-targets -- -D warnings`, `cargo fmt --check`, and `cargo +nightly miri test init_` (new field);
  - in `moonblokz-radio-lib`: its test suite under the default features plus `std`, the way PR #3 ran it, plus clippy and fmt.
- **Footprint.** Run `tools/footprint` against `main` and add `story-6-5-review.footprint.json` at the workspace root (`/Users/slp/moonblokz/`), next to the 6.4 one. Expected:
  - **static RAM:** +1 537 B, or 1 540 with padding (the cache plus the cursor), as budgeted in architecture §7.1 `:779`;
  - **flash:** a few hundred bytes (the parse, the cache and the check sequence; SHA-256 and the multi-signature verification are already linked);
  - **`receive_support` stack:** the read frame (`header_at`), the `[bool; MAX_NODES]` of `in_subgroup_at` (about 1 KB at the reference build) and the verification frame must not overlap one another.
    - Measure the D2 key's SHA-256 frame (estimated 0.2–0.5 KB: the `sha2` state plus the compression schedule). It runs at step 2, before those frames, and must not nest inside any of them.
    - Measure the 6.4 emission path's extra `support_body_tail` buffer (104 B with Schnorr).
    - Record both numbers. It must stay under `process_genesis`'s 19 264 B peak. Read the prologues, because `emit-stack-sizes` reports 0 for some M0+ frames.

## Decisions

Status: D1 **RATIFIED** (Project Lead, 2026-11-12, option (b): `SupportView`). D2, D3 **RATIFIED** (2026-11-12, as recommended). D4 **RATIFIED** (2026-11-13, option (a)). D5 **RATIFIED** (2026-11-13, as recommended, with (iv-c) added in discussion). D6 **RATIFIED** (2026-11-13, option (b): full-equality matching). D7 **RATIFIED** (2026-11-13, as recommended). All of D1–D7 are ratified. Proposed register rows: DEC-229..234 for D1–D6 in order. D7 is scoping, recorded in `epics.md` notes. AR-023 is proposed by D4.

Each decision was checked against system-constraints §0 and §0.1 (DEC-139):
- rule 1, ratified principles before local simplicity;
- rule 2, keep a specified incremental mechanism, and runtime cost counts;
- rule 3, event-time information before new state.

- **D1 — RATIFIED (Project Lead, 2026-11-12, option (b)): the inbound type is a public borrowed `SupportView<'a>` in `approval.rs`. Its only constructor, `from_bytes(&[u8]) -> Option<Self>`, is the FR26 (i) format check over the radio message's hop-invariant bytes `[5..len)`. `receive_support(&mut self, support: SupportView<'_>, now) -> CallResult<ReceiveSupportOutcome>` is architecture §3.1's signature unchanged. (Proposed DEC-229; keeps DEC-215's `SupportView` name; amends architecture §2.2: the view lives in the blockchain, not in chain-types.)**
  - **Ratification note.** The create-story recommended (a), a raw `&[u8]`. The Project Lead chose the view:
    - It follows the `BlockView` precedent: `receive_block` takes a view that the bridge parses with the module's own parser. So a format rejection as the parser's `None` is already the accepted pattern for blocks.
    - It gives a type-safe boundary: a raw slice could be passed with the radio header still in front.
    - It keeps architecture §3.1 and DEC-215 as written.
  - **The gap it closes.**
    - FR26 (i) says "a normal block-header prefix followed by a payload". That would be 122 B of header and multi-packet, and nobody builds it (epics reconciliation note).
    - No layout of the inbound bytes was fixed anywhere: the radio frame order (sequence, supporter, proposer, …) differs from the `SupportMessage` field order (supporter, proposer, sequence, …).
    - The body is DEC-187's radio layout minus the type byte and the relay sender, so transport-origin independence holds by construction.
  - **Options considered:**
    - **(a)** a raw `&[u8]` body parsed inside `receive_support`, which returns `Rejected` on a bad length. Not taken.
    - **(b)** the view. Taken.
    - **(c)** pass `&SupportMessage`, the owned outbound type: a 108 B copy, and the length check becomes the bridge's `try_into`. Not taken.
  - **Shape (§0).**
    - The public surface is the type and `from_bytes`. The field reads are `pub(crate)` fixed-offset helpers in `approval.rs`, with no public accessors and no derives.
    - The view is not on-chain data, so it is not a chain-types type.
    - The bridge treats `None` exactly like `Rejected` (no relay).
  - **Checks:**
    - **§0:** the parse code is the same as (a), only the type is public.
    - **§0.1 rule 1:** FR26 (i) is met by the module's own parser, as `BlockView::from_bytes` is for blocks.
  - **KB:**
    - FR26 (i) gets the body layout, drops the "block-header prefix", and states that the module's `SupportView::from_bytes` performs the check;
    - architecture §2.2 (no chain-types Support view; the view is the blockchain's);
    - architecture §3.1 is unchanged except a note on the body layout;
    - DEC-215 gets a note that the name is now built;
    - the radio doc names the body slice.

- **D2 — RATIFIED (Project Lead, 2026-11-12, as recommended): the dedupe key is the first 4 bytes of `SHA-256(body[4..])`, which covers supporter, proposer, hash and signature, in place of `crc32(deviation_block_hash ‖ support_signature)`. The 12 B entry `(sequence, key, node)` is unchanged. (Proposed DEC-230; amends DEC-199, FR26 (v) and FR71's twin key form.)**
  - **The gaps:**
    - The blockchain crate has no crc32. The workspace has only private copies: IEEE in the mempool and storage, CRC32C in radio-lib. DEC-199 does not name the polynomial.
    - 6.4 (DEC-219) already replaced the ring's `crc32(hash)` with a digest prefix for the same reason, and left the LRU key to 6.5.
  - **A hole in the specified key.**
    - `crc32(hash ‖ signature)` does not cover the **proposer**.
    - When the supporter's key is not derivable (Collecting, or, by D4's narrow reach, almost every supporter of a deviation that is not on this node's active chain), a forger can copy an observed support, change only `proposer_node_id`, and race it ahead of the real copy.
    - The forgery is `Accepted` (deferred checks) and occupies the real message's `(sequence, key, supporter)` slot. The real one is then `Rejected` as a duplicate and is never relayed by that node.
    - Covering the whole post-sequence body closes it: the forgery gets its own key.
  - **Options:**
    - **(a) SHA-256 prefix over `body[4..]`.**
      - 0 B of new code: `calculate_hash` and `key_of` are linked already.
      - Two SHA-256 compressions per message. That is noise next to a 1.9 s verification and the radio airtime.
      - It is not linear: making a forgery hit a seen message's 32-bit key takes about `2³²` hashes, online, within the message's lifetime.
    - **(b) A private bitwise CRC-32 (IEEE, the mempool's 10-line pattern) over `body[4..]`.** About 60 B of flash, and a fourth private copy in the workspace.
      - **Insecure (found while explaining D2):** CRC is affine. A forger who changes the proposer can fix any 4 signature bytes so that the CRC is unchanged, so coverage alone does not close the hole. This is the same reason D6 (a) was rejected at validation.
    - **(c) Literal DEC-199: `crc32(hash ‖ sig)`.** It keeps the proposer hole, and a signature-byte forgery can match its CRC too.
  - **Recommendation (a).**
    - **§0:** no new code.
    - **§0.1 rule 1:** DEC-199's capacity and entry form are kept; only the key's function and coverage change, and the reason is recorded.
    - The key must come from a cryptographic digest; coverage alone is not enough.
    - The twin key gets the same treatment at 6.13: a digest over its signed fields plus its signature.
  - **KB:** DEC-199's key sentence (amendment note); FR26 (v); FR71's twin key; operating model §6 `:213`.

- **D3 — RATIFIED (Project Lead, 2026-11-12, as recommended): the cache is a FIFO ring, not an LRU. A hit does not refresh. Insert happens only on `Accepted`, and lookup comes right after the format check. The cache is never cleared after construction. (Proposed DEC-231; amends the "LRU" wording of FR26 and operating model §6.)**
  - **The conflict.** The epics AC says "oldest entries are evicted". FR26 and operating model `:213` say "least recently used".
  - **FIFO versus LRU.**
    - A hit already returns `Rejected` and stops the relay, so refreshing only extends the life of an entry whose copies keep arriving.
    - 128 inserts outlive a full round (79) plus overlap (DEC-199's own sizing).
    - A true LRU needs either a move per hit (up to 127 × 12 B shifted) or a per-entry age (more RAM).
    - FIFO is a 1-byte cursor.
  - **Insert only on Accepted.**
    - The cache means "already relayed by this node" (FR26: "a duplicate is Rejected and not relayed again").
    - Inserting rejections would let an attacker evict honest entries with garbage, and would not stop a flood anyway: fresh garbage gets fresh keys.
    - A rejected message is not relayed by honest nodes, so its copies come only from its originator.
  - **Never cleared.** Like the ring (DEC-219), a DEC-205 re-entry keeps it. Clearing would re-relay a round that the neighbours already have. It is lost on restart (FR59).
  - **Checks:**
    - **§0:** the 1 536 B DEC-199 budget plus 1 B.
    - **§0.1 rule 2:** no specified incremental mechanism is replaced. The bounded worst case is one duplicate relay per eviction, which FR26 accepts.
  - **KB:** FR26 ("fixed-size FIFO"); operating model §6 `:213` ("oldest insertion evicted"); FR-index digest.

- **D4 — RATIFIED (Project Lead, 2026-11-13, option (a)): "on the active chain", the derivable key and which checks apply where. (Proposed DEC-232, plus AR-023.)**
  - **Naming (Project Lead discussion, 2026-11-13).** FR26 (iv)'s "locally resolved on the active chain" is renamed "on the active chain" (short: on-chain). "Resolved" already means `s ≤ F` in DEC-198 / DEC-219 (the ring's closed sequence), and the two are unrelated. This is also a receiver-side notion only: whether a node may *emit* support is FR12's (6.4 `evaluate_support`), which is broader (DEC-200 shape (b) supports an off-chain sibling).
  - **On the active chain** means: Ready, the hash at `deviation_sequence` found on the active chain, and `S_tail ≤ deviation_sequence ≤ S_head`, with the window taken by sequence.
  - **(iii) is evaluated only when on-chain,** and there it is exact: `proposer == creator(d)` and `d` is in deviation form. When not on-chain (including "outside the window") it is deferred.
    - This resolves the KB contradiction: (iii) says "in the window" or `Rejected`, while the coverage exception says out-of-window is `Accepted`. The exception wins, because it is the specific rule.
    - "Known node on the active chain or its connected ancestry" is undefined anywhere in the KB. It is replaced by the exact check, which subsumes it.
  - **(ii) runs whenever the key is derivable, on-chain or not.**
    - The derivable key: node 0 always; when on-chain, any registered key (every key in the table is the key on `d`'s branch, because `d` is on the active chain); when not on-chain, a key that is branch-independent at `S_tail` (Tier 1's DEC-157 rule).
    - **The conflict:**
      - FR26 (ii) and the epics AC say "derivable but invalid → Rejected" without restriction, and the exception's own parenthesis defers "(ii signature against not-yet-derivable key)".
      - But the exception's "Accepted on (i) and (v) alone", the FR-index digest (`:50`) and operating model §7.6 step 4 (`:306`) say the signature is checked only "once the deviation is on the local active chain".
    - **The practical reach (found at validation).** FR50 balance replays move every node's seed source to the newest balance block inside the window (`api.rs:4153-4156`). So when the deviation is not on-chain, `key_is_branch_independent(supporter, S_tail)` holds in practice only for node 0, a released seed source, or a key seeded exactly at the tail. The fixtures show it: in `long_support_chain` nodes 1–5 are seeded at #10 with the tail at #4.
      - A better bound needs each id's registration sequence, which is not stored. Rule 3 rejects adding it for this.
    - **Options:**
      - **(a) Verify whenever derivable, by Tier 1's DEC-157 rule** (FR26 (ii)'s literal text).
        - The cost is one RAM call plus a 1.9 s verification per hop in the rare derivable case.
        - A forgery naming node 0 or a released-seed supporter dies at its first hop. Any other off-chain support is relayed unverified, as in (b).
      - **(b) Verify only when on-chain.** This drops one branch of code and matches the digests (FR-index `:50`, operating model `:306`), but it contradicts FR26 (ii)'s text.
    - **Recommendation (a).**
      - It is FR26 (ii)'s own rule, and Tier 1 already uses the same `key_is_branch_independent` call. The code cost is one call.
      - The digests are corrected.
      - The benefit is narrow, and this file says so. If the Project Lead prefers (b), FR26 (ii) is amended instead, and AC2 step 7 loses its third case.
  - **The watermark (found at validation).** When on-chain, a supporter id above `max_known_node_id` cannot be in `A` at `p − 1` (node ids are contiguous), so it is `Rejected` by one RAM compare. That holds even when (iv-b) is deferred, so unregistered ids are not relayed for an on-chain deviation.
  - **AR-023 (accepted risk).** When the deviation is not on-chain, a support whose supporter key is not derivable is relayed unverified. In practice that is every supporter except node 0 and released-seed nodes.
    - **What it covers:**
      - forgeries naming any supporter or proposer;
      - unregistered ids;
      - a registered key holder minting any number of distinct valid signatures (nonce freedom), each with its own dedupe key;
      - accepted junk evicting honest entries from the FIFO cache, which costs at most duplicate relays.
    - **The bound:** each node relays each distinct message once (D3), under the radio duty cycle. The proposer's FR27 check, and every node where the deviation is on-chain, filter the junk.
    - **Why it is accepted:** FR26 accepts it to keep propagation fast across knowledge gaps. Record it so that it is a known risk, not a silent one.
  - **Checks:** §0, one RAM compare and one call; §0.1 rule 1, FR26's literal text; rule 2, verification is last, after every RAM check and the bounded reads; rule 3, no new state.
  - **KB:** FR26 (ii) / (iii) / exception wording; FR-index `:50`; operating model §3 `:41` and §7.6 step 4 `:306`; AR-023.

- **D5 — RATIFIED (Project Lead, 2026-11-13, as recommended, with the (iv-c) `u`-block stop added in discussion): (iv) splits into a RAM-only evidence half, always evaluated when on-chain, and a subgroup half, evaluated only within the 6.4 bound `p + H > S_head` with a clean shape above `d` and deferred otherwise. (Proposed DEC-233.)**
  - **The evidence half needs no 6.6 payload format.**
    - FR26 (iv) asks for evidence "for this proposal on the local active chain". By FR27 only `d`'s creator extends `d` until its evidence, so the first type-4 block above `d` on the active chain **is** `d`'s evidence. `BlockEntry.flags` caches the payload type (RAM).
    - This differs from 6.4 D9: the DEC-183 stop asks about evidence for *any* deviation at `p`, held *anywhere*, and that needs the payload's `deviation_sequence` (6.6).
    - "Valid": until 6.7, a type-4 block is admitted unvalidated (the `_` arm, `api.rs:4067-4072`), and today `content_length` admits only an all-zero approval payload. So the check is as strong as the chain it reads. 6.7 makes it exact with no change here.
  - **The subgroup half's cost.**
    - `A` at `p − 1` comes from 6.4's counter, corrected by the blocks above `p` and the blocks they dropped. That is at most `2H` reads, but only while the dropped blocks are still in the horizon, that is `p + H > S_head` (DEC-213).
    - **When can an on-chain `d` lie at `p + H ≤ S_head`?** (Project Lead question, 2026-11-13.) FR58 refuses every *new* block at `s ≤ S_head − H`, so no new fork can appear there. But `d` itself was admitted while `p` was live, and the chain then grew above it. Only three shapes reach that depth:
      1. **`d`'s evidence is above it.** This is the normal case after an approval: (iv-a) rejects it (a RAM walk, any depth).
      2. **Only the proposer's replay blocks are above it, at least `H − 1` of them, with no evidence.** It is rare: it needs at least `H − 1` consecutive due replay obligations, under FR29 pacing. **This is the only case where the bound matters.**
      3. **A foreign creator is above it with no evidence.** That violates FR27 (exact evidence at Tier 1 from 6.7), and (iv-b) defers.
    - In shape 2, the dropped blocks the `p − 1` correction needs are below the horizon and released, so (iv-b) is not evaluable.
    - **Options for shape 2:**
      - **(a) Defer at `p + H ≤ S_head`** ("not evaluable", FR26's own rule).
      - **(b) Reject there.** But in shape 2 only the proposer may extend (FR27), and new supports have stopped (supporters' `F ≥ S_head − H`, 6.4 check 1). So the supports still in flight are the proposer's last chance to reach `r_eff`, and rejecting them would make the stall certain.
      - **(c) A `W`-read walk,** which fails below the horizon anyway.
    - **Recommend (a).**
  - **A foreign creator above `d` with no evidence** violates FR27 (6.7 makes it exact evidence at Tier 1). The 6.4 correction assumes the shape, so (iv-b) defers there too.
  - **Checks:**
    - **§0:** no new state; the 6.4 helper is generalized (AC4), not duplicated.
    - **§0.1 rule 2:** 6.4's specified counter (DEC-213) is reused, with its bounded `2H` reads; no recomputation.
    - **Rule 3:** none.
    - **Cost per accepted support when on-chain:** 1 header read, at most `2H` reads, `|A'|` hashes, and 1 verification. Each node evaluates each distinct message once (D3).
  - **(iv-c), the `u`-block stop at intake (Project Lead discussion, 2026-11-13).** FR26 does not ask for it; this is an FR26 extension, agreed in discussion and ratified with D5.
    - **Why:** once a node holds `u`'s own block at `p`, the deviation cannot legitimately win. Supporters stop (DEC-183, 6.4 check 6), and the proposer discards its accumulator (FR27). Every further relay is wasted airtime on a duty-cycle-bound channel: about 79 × 113 B per round, per node. The intake stop ends the propagation where the non-deviation block is already known.
    - **Cost (the create-story's first objection, withdrawn):**
      - the scan is RAM only (`parent_ref` compares over `MAX_BLOCKS`);
      - a storage read is paid only per validated sibling found, typically none;
      - plus at most one header read for `u` in the off-chain cases.
    - **`u` from a header that cannot be turned against someone else.**
      - On-chain: `d`'s validated header.
      - Off-chain with the deviation held: its own header. If that is forged, only its own creator's supports stop.
      - Otherwise: the active approval-less deviation's validated header at `p`.
      - Else: deferred.
    - **Validated `u`-blocks only.** Stopping relay is the liveness-dangerous direction, so a planted unverified `u`-block must not silence a deviation. The emission side keeps 6.4's stricter "any held `u`-block" rule (AC4: one shared scan, one flag).
  - **KB:**
    - FR26 (iv): the two halves, the deferral bound, and the (iv-c) `u`-block stop;
    - operating model §7.6 step 4, and I-49 (the stop also applies at intake);
    - DEC-183's note: the active-chain evidence half is RAM-checkable at intake, and the `u`-block stop also gates relay.

- **D6 — RATIFIED (Project Lead, 2026-11-13, option (b)): the radio-lib `Support` change, including the relay-collision fix, lands in this story. The wait pool matches a `Support` by full equality (`PartialEq` over `[5..len)`), not by a checksum. (Proposed DEC-234; radio doc G9 / C5.)**
  - **The bug found at create-story.** The radio-lib wait pool matches a `Support` only by `(type, sequence)`, because its checksum is `None` and the wait pool treats `None` as a wildcard. A round's supports for one `p` from different supporters therefore merge into one wait-pool entry, and only the first is relayed. FR26 relay cannot work until this is fixed.
  - **Options:**
    - **(a) A computed CRC32C for `Support` over `[9..len)`** returned by `payload_checksum()`.
      - **Rejected at validation.** `Support` is single-packet, so the other checksum-keyed paths (`LastReceivedMessages`, `CheckIfAlreadyHaveMessage`, `process_received_packet`) never see it; the claimed benefit does not exist.
      - CRC32C is affine, so an attacker who has seen a real support can build a forgery with the same checksum by adjusting four signature bytes. In the deferred case the forgery is accepted unverified, and it then shadows the real support in the wait pool. That reopens the hole D2 closes.
    - **(b) Match `Support` by full equality in `update_message`,** passing the message from the two call sites that have it.
      - A forgery differs in some byte, so it never shadows the real message.
      - It also fixes the `:791` scoring misattribution.
      - It adds no checksum code.
  - **Recommend (b).** The radio-lib is a path-dep of the node and the simulator, but neither sends a `Support` today, so nothing breaks.
    - **§0:** one comparison branch, no new code path.
    - **§0.1 rule 1:** the AGENTS.md radio invariants (rebroadcast suppression, bounded queues) are kept.
  - **KB:**
    - radio doc C5 `:296-307` (the layout is built), C2 (bytes 9..13 carry the supporter for `Support`, and there is no checksum), G9 (the wait pool matches `Support` by full equality);
    - the wait-pool capacity flag (5 / 10 / 20 items against about 79 supports per round) goes to AR-007;
    - `moonblokz-radio-implementation.md` if it describes the old layout;
    - the BLS size (97 B) next to the Schnorr 113 B.

- **D7 — RATIFIED (Project Lead, 2026-11-13, as recommended): scope — what 6.5 does not build.** These are not register rows; the owners are recorded in `epics.md`.
  - the FR27 accumulation call after `Accepted` → 6.6;
  - the evidence's validity → 6.7 (D5 reads the flag);
  - twin-vote intake, its surface and `0x0A` → 6.13 (the cache is reused as is);
  - the bridge mapping `Accepted` → `NewSupportAdded` → AR12 (no bridge exists: `moonblokz-node`'s core 1 is an empty loop);
  - FR12's own emission is unchanged, except for the own-key insert (AC3).

## Tasks / Subtasks

- [x] **Task 1: KB ratification change (after D1–D7 are ratified)** — `moonblokz-info`, own branch and PR (`kb/story-6-5-ratification`). A general-purpose subagent may do it; review its diff.
  - [x] 1.1 Decision register:
    - DEC-229..234;
    - amendment notes on DEC-199 (key, FIFO), DEC-215 (`SupportView` built in `approval.rs`), DEC-187 (the body), DEC-183 (the intake-time evidence half, and the `u`-block stop at intake);
    - AR-023 in the risk register, plus AR-024: the radio-lib's AddBlock `(seq, CRC32C)` relay identity is forgeable, open, owner AR12 bridge / radio (Divergences).
  - [x] 1.2 PRD:
    - FR26 (i) body layout (D1), (ii) / (iii) / exception (D4), (iv) halves, bound and the (iv-c) `u`-block stop (D5), (v) key and FIFO (D2, D3);
    - FR71's twin key (D2);
    - a Provenance bullet;
    - the FR-index digest for FR26.
  - [x] 1.3 Architecture:
    - §2.2 (no chain-types Support view; `SupportView` is the blockchain's);
    - §3.1: the signature is unchanged; add a note on the body layout;
    - §3.2 `ReceiveSupportOutcome { Accepted, Rejected }`;
    - §4.2: `approval.rs` holds the cache and the intake checks, while `intake.rs`'s FR26 row stays the stateless dispatcher or is corrected;
    - §7.1 `:779` (FIFO, 1 537 B).
  - [x] 1.4 Operating model: §3 `:41` (Ready row per D4), §6 `:213` (FIFO, the key), §7.6 step 4 `:306`, I-49 `:143` (the `u`-block stop also at intake).
  - [x] 1.5 Radio doc and radio implementation doc (D6).
  - [x] 1.6 `epics.md`:
    - the 6.5 notes (D1–D7, the DEC-200 supersession of the proposer AC);
    - 6.6 (the accumulation call goes in `receive_support` after `Accepted`);
    - 6.7 (D5's evidence flag becomes exact);
    - 6.13 (the twin key per D2, the cache reuse, the intake surface open).
  - [x] 1.7 **Adjacent stale text** (governance cleanup; flag each in the PR):
    - epics E6-2 "signature over `deviation_block_sequence`";
    - epics 6.4 AC's `AcceptedAndSendSupport(SupportView)`;
    - system constraints `:97` ("relays only after accepting") gets D4's deferred-case caveat.
- [x] **Task 2: Baseline.**
  - Run `cargo test --lib` and clippy in `moonblokz-blockchain` (expected 393) and the radio-lib test suite. Record the counts.
  - Branch `story-6-5-support-intake` off `main` in the blockchain and radio-lib repos. No worktree.
- [x] **Task 3: Radio-lib (AC5, D6).**
  - The layout, the refusal, the body accessor, the full-equality wait-pool match for `Support`, the docs and the tests.
  - Write the wait-pool collision test first, and see it fail on `main`.
- [x] **Task 4: Generalize the 6.4 subgroup code (AC4).**
  - `in_subgroup_at(node, …)` with the bounds check first.
  - The shared above-`p` walk.
  - The full suite stays at 393 green, and the 6.4 messages are byte-identical.
- [x] **Task 5: The cache (AC3, D2, D3).**
  - `SupportDedupe`, the field, the constructors, the destructure tests, Miri `init_`.
  - The own-emission insert in `evaluate_support`.
  - The cache unit tests in `approval.rs`.
- [x] **Task 6: Intake (AC1, AC2, D1, D4, D5).**
  - `SupportView` (with `from_bytes` and the `pub(crate)` field reads), `ReceiveSupportOutcome`, `receive_support` and the check sequence.
  - The (iv-c) `u`-block stop through the shared sibling scan (AC4).
  - The `#[inline(never)]` verification frame.
  - The doc: the bridge mapping, the DEC-200 note and the per-state table.
- [x] **Task 7: Tests (AC7).** The integration tests, the AR16 replay, and the negative checks N1–N15.
- [x] **Task 8: Gates, footprint and KB built status (AC8).**
  - Gates per AC8. The footprint JSON.
  - KB built status:
    - operating model §3 `:41`, §6 `:213`, §7.6 step 4;
    - the DEC-187 / DEC-199 statuses and D1–D6 rows;
    - the radio doc's "specified changes, not yet implemented" (`:305`): the `Support` line moves to built.
  - `deferred-work.md`: `:405` "radio-lib `Support` layout → 6.5" resolved, plus new items: the wait-pool capacity (AR-007), the `receive_transaction` `Idle` flag, the deep approval-less `d` liveness dead end (owner 6.6), the forgeable AddBlock `(seq, CRC32C)` relay identity (owner AR12 bridge / radio; risk-register entry, AR-011 analogue), and the 6.4 emission stop counting unverified `u`-blocks (owner: review / 6.6). `sprint-status.yaml`.
  - Draft PRs per repo.

### Review Findings

Code review 2026-11-13 (Fable: Blind Hunter, Edge Case Hunter, Acceptance Auditor). 2 decision-needed (resolved: 1c salt, 2a flash accepted), 13 patch (all applied), 4 defer, 13 dismissed.

- [x] [Review][Decision] **The 4-byte dedupe key can be ground** — **resolved (Project Lead, 2026-11-13): option (c), a per-node secret salt** (8 B, `Prng::derive_subseed("support-dedupe")` of the construction seed; the key stays 4 B, the entry 12 B; DEC-230 amended; the production seed must be unpredictable, architecture decision 2). About `2³²` SHA-256 calls (well under a second on a GPU) find a junk body with a seen support's `(sequence, key, supporter)`. That suppresses the real copy's relay at nodes that accept the junk unverified, which are off-chain nodes; the proposer verifies its own on-chain deviation, so it is not affected. D2's "cannot be steered" holds only against an affine CRC.
  - Options: keep 4 B, correct the doc and add this to AR-023; or an 8-byte key (16 B entries, +512 B static RAM).
- [x] [Review][Decision] **Flash grows by about 3.3 KB, about 10× AC8's "a few hundred bytes"** — **resolved (Project Lead, 2026-11-13): accepted** (architecture §7.1 note). The intake links the multi-signature verification, which no path called before. FR26 (ii) requires it, and 6.6 / 6.7 need it anyway.
  - Options: accept and update AC8 / architecture §7.1; or reduce (no obvious lever).
- [x] [Review][Patch] `creator_block_at` matches every root when `parent == NONE_REF`: defer instead (return `None`) [moonblokz-blockchain/src/api.rs `creator_block_at`]
- [x] [Review][Patch] `p + h <= s_head` can overflow `u32`: use `s_head - p >= h` [moonblokz-blockchain/src/api.rs `on_chain_support_holds`]
- [x] [Review][Patch] Run the RAM-only (iv-a) walk before (iii)'s header read, and align the FR26 order sentence (KB #72) and the story notes with the implemented order: watermark, (iv-a), (iii), (iv-c), (iv-b), (ii) [api.rs `on_chain_support_holds`; moonblokz-info PRD FR26]
- [x] [Review][Patch] Correct `support_dedupe_key`'s doc ("cannot be steered"): a 4-byte digest prefix resists only a crafted collision without grinding (per the decision above) [moonblokz-blockchain/src/approval.rs]
- [x] [Review][Patch] N8 as specified survives: test the third derivable-key case, a non-zero supporter whose seed source is moved to the tail, both with a bad and a good signature [api.rs tests]
- [x] [Review][Patch] `a_failed_read_of_a_sibling_does_not_stop_the_relay` can pass for the wrong reason: assert that `u` is verified and that its slot was read (`attempts > 0`) [api.rs tests]
- [x] [Review][Patch] The AR16 replay test has no eviction (AC7 test 7): add one [api.rs tests]
- [x] [Review][Patch] Watermark under a deferred (iv-b): add an id `≥ MAX_NODES` beside id 9 (AC7 test 2) [api.rs tests]
- [x] [Review][Patch] (iv-c) case (b) with `u`'s block as the active block at `p` and the deviation held beside it (AC7 3b; the `is_on_active_chain` arm of the validated filter) [api.rs tests]
- [x] [Review][Patch] Thin pins (AC7 3, 4):
  - the side-branch test also pins the deferral of (iii) with a wrong proposer;
  - case (d) also tests an absent active block at `p`;
  - an intake test shows a proposer-field forgery and the real message both `Accepted`.
  [api.rs tests]
- [x] [Review][Patch] `an_identical_support_from_another_relay_updates_its_item` holds even if the second add were dropped: assert the item's connections were updated [moonblokz-radio-lib/src/wait_pool.rs tests]
- [x] [Review][Patch] The second mutation run started from a file that still held the N2 mutation, so its claims are contaminated (N11's `an_on_chain_support_from_an_unknown_id_is_rejected` failed only through N2's panic): re-run N1–N15 on the clean code and correct the completion notes [story completion notes]
- [x] [Review][Patch] AC8: record the D2 key's SHA-256 frame and the emission's `support_body_tail` buffer (the stack numbers AC8 asks for) [story completion notes; tools/footprint]
- [x] [Review][Defer] Junk supports (AR-023) now take one radio wait-pool item each and can displace block and transaction relays when the 5 / 10 / 20 slots fill [moonblokz-radio-lib/src/wait_pool.rs] — deferred: AR-007 / AR-023 simulator confirmation
- [x] [Review][Defer] An on-chain subgroup member can mint any number of distinct valid signatures for one support (nonce freedom), each a new dedupe key, relayed by every node [api.rs `receive_support`] — deferred: AR-023 scope (bounded by the duty cycle); revisit if a logical-identity key is wanted for verified supports
- [x] [Review][Defer] `Accepted` does not tell a verified support from a deferred one: Story 6.6 must verify each accumulated signature itself before aggregating [api.rs `receive_support`] — deferred: 6.6
- [x] [Review][Defer] (iv-c) case (c) takes `u` and `p − 1` from the local active block at `p`. A support for a deviation on a competing fork, not held locally, is stopped when a `u`-block exists at the local `p` [api.rs `off_chain_u_block_stops`] — deferred: as ratified (DEC-233); a propagation loss for another fork only

## What does not exist (do not assume it)

- **No intake code.** `receive_support`, `ReceiveSupportOutcome` and `SupportView` do not exist. The only forward-tags are `intake.rs:1`, `intake.rs:18` and `approval.rs:125`.
- **No crc32 in the blockchain crate**, and no dependency on any crate that has one. The private copies are in the mempool (`lib.rs:986-1003`, IEEE), storage (`backend_memory.rs:141-156`, `backend_rp2040.rs:480-495`, IEEE) and radio-lib (`radio_message.rs:60-74`, CRC32C).
- **No keys outside Ready** except node 0's (`node_zero_public_key`). The key table holds the state at the active head.
- **No approval payload format** (DEC-195 is ratified, not built). `content_length` accepts only an all-zero type-4 payload (chain-types `block.rs:293-298`), and the per-block step's `_` arm skips type 4 (`api.rs:4067-4072`). Only the flag cache knows a block's type.
- **No bridge.** `moonblokz-node` has no commits, and its core-1 task is an empty loop. Nothing outside the blockchain calls `receive_block` or `on_tick`. The simulator uses radio-lib with a fake application layer.
- **No `Support` sender or reader anywhere.** `support_with` is used only in its doc example. radio-lib has no `Support` accessor and no `Support` test, and no crypto dependency or signature-size feature.
- **No BLS feature in `moonblokz-blockchain`** (features: `schnorr-crypto-bigint` (default), `schnorr-malachite`, `schnorr-num-bigint-dig`, `block-size-*`). The 92 B BLS body is computed from `MULTI_SIGNATURE_SIZE`; no BLS test runs in this crate.
- **No twin-vote type** (radio `0x0A` is unallocated; FR71 is 6.12 / 6.13).
- **`Processing` is never observable between calls.** Set at `api.rs:2958` and left within the same call.

## Dev Notes

### Existing code to reuse (`main` = `334970c`)

- **6.4 support code:**
  - `approval.rs`: `support_message_bytes` `:126`, `SUPPORT_MESSAGE_SIZE` `:61`, `subgroup_seed` `:66`, `node_value` `:79`, `subgroup_size` `:91`, `in_subgroup` `:104`, `NonConflictRing::key_of` `:211`, `ActiveSetCounter::in_set_at_parent` `:387` (bounds-checked).
  - `api.rs`: `evaluate_support` `:2676` (the shape walk `:2753-2765`, the emission `:2795-2809`), `local_in_subgroup` `:2824`, `circulating_currency_at` `:2893`, `header_at` `:2900`, `sign_support` `:2910`.
- **Chain geometry:**
  - `BlockTable::find` `blocks.rs:426` (an O(`MAX_BLOCKS`) RAM scan);
  - `is_on_active_chain` `:209`, `payload_type` `:205`;
  - `ancestor_at` `api.rs:6029`, `active_snake_chain_window` `:6588`, `verification_horizon` `:7113`, `active_chain_length` `:7103`;
  - `active_chain_head_idx` `:893`.
- **Keys:**
  - `node_info.public_key_of` `node_info.rs:217`, `max_known_node_id` `:240`;
  - `key_is_branch_independent` `api.rs:4618`;
  - the node-0 resolution pattern in `verify_block_creator_signature` (`:4584`, node 0 → `node_zero_public_key`).
- **Verification pattern:** `verify_signature_bytes` `staged_validation.rs:223-237`. Crypto: `MultiSignatureTrait::new(&[u8]) -> Result<Self, CryptoError>`, `PublicKeyTrait::new`, `CryptoTrait::verify_multi_signature(&self, msg, &MultiSignature, &PublicKey) -> bool` (crypto-lib `main` `lib.rs:240`, `:283`, `:317`). `CryptoError` derives nothing, so use `.ok()` or `match`.
- **Scheduling:** `next_parent_recovery_call` `api.rs:6487`; `NextCall` / `CallResult` `:62-80`.
- **Constructors:** `init` `:1114` (unsafe per-field writes; `non_conflict` at `:1162`), `new` `:1178`, `init_sets_expected_defaults` `:7716`, `init_is_equivalent_to_new` `:7790`.
- **Radio-lib:**
  - `support_with` `radio_message.rs:1141`, `checksum` `:60`, `payload_checksum` `:1430`, `sequence` `:1348`, `PartialEq` `:1702-1719` (ignores the sender bytes);
  - `RadioPacket::payload_checksum` `radio_packet.rs:122`;
  - `WaitPool::update_message` `wait_pool.rs:341`, `add_or_update_message` `:461`;
  - `MessageProcessingResult::NewSupportAdded` `lib.rs:843`;
  - `RADIO_PACKET_SIZE` `lib.rs:145`.

### Pitfalls the Epic 5 and 6 reviews kept finding

- **The flag versus the window.** "On-chain" is window membership by sequence. The flag also covers the horizon.
- **Local I/O is not evidence.** A failed header read defers its check. It never rejects.
- **Indexing before bounds.** A wire id indexes nothing until it has been checked against `last_node`: `returned[node]` (AC4), `public_key_of` (already bounds-checked).
- **Vacuous tests.** Every `Rejected` test mutates one thing of an `Accepted` fixture, and every deferred test pins that the deferred check *would* have failed.
- **`debug_assert!` as the only guard.** Every check is a runtime check.
- **Doc overclaims.** The `receive_support` doc states the per-state table and D4's verification rule exactly, and the DEC-200 proposer note.

### Memory and binary size (system-constraints §0)

- **Static RAM:** the cache, 1 536 B, plus a 1 B cursor. That is DEC-199's budget (architecture §7.1 `:779`). Nothing else.
- **Stack:**
  - the 45 B signed content and the parsed fields;
  - `header_at`'s read buffer in its own frame;
  - `in_subgroup_at`'s `[bool; MAX_NODES]` (about 1 KB at the reference build) in its own frame;
  - the verification's `MultiSignature` and `PublicKey` in their own frame.
  - None of them overlap.
- **Code:** `SupportView` and its parse, the check sequence, the cache, the generalization of 6.4's helper, one radio-lib wait-pool comparison branch and a constructor.

### Knowledge-base scope (rows to update at build time, Task 8)

- **Operating model:** §3 `:41` (built), §6 `:213` (built, FIFO), §7.6 step 4 `:306` (built).
- **Decision register:** DEC-187 (6.5 part done), DEC-199 (built, amended), D1–D6 rows; AR-004 (6.5 part).
- **Radio doc:** C5 and G9; the "not yet implemented" list.
- **Architecture:** §7.1 (the measured RAM).

### Divergences found (report, do not resolve silently)

- **FR26 (i)'s "normal block-header prefix"** matches neither DEC-187 nor the radio layout (D1).
- **Architecture §2.2** puts a Support view in chain-types; D1 (ratified) puts `SupportView` in the blockchain's `approval.rs`. §3.1's signature is kept.
- **FR26 (iii) versus the coverage exception** (out-of-window), and the undefined "connected ancestry" (D4).
- **FR26 (ii) versus the FR-index, operating model §7.6 and the exception's "alone"**: whether a derivable key is checked off the active chain (D4).
- **DEC-199's key** omits the proposer, and no polynomial is named (D2).
- **"LRU" versus "oldest evicted"** (D3).
- **The epics AC "the proposer's deviation is always on its own active chain"** is superseded by DEC-200 (AC6). Story 6.6's AC (`epics.md:1426`) predates DEC-200 in the same way.
- **The radio-lib wait-pool collision** for `Support` (D6). Also radio doc G9 does not mention the `None` wildcard, and the wait pool (5 / 10 / 20 items) is far smaller than a round of about 79 supports (AR-007, flag only).
- **Radio sizes are Schnorr-only** in DEC-187 and the radio doc (113 B); BLS is 97 B.
- **`receive_transaction` / `submit_local_transaction`** return `NextCall::Idle` while not Ready (`api.rs:6461`, `:6476`). A pending parent-recovery deadline in Collecting would be dropped if the bridge re-arms from that call. Not 6.5's to fix: flag for Epic 7 / 10 (deferred-work).
- **A possible liveness dead end for 6.6 (from the Project Lead's FR58 question, 2026-11-13).** An approval-less `d` that is at least `H` deep, with only its proposer's replay blocks above it:
  - receives no new supports, because of the `F` floor;
  - only the proposer may extend it (FR27).
  If the in-flight supports do not reach `r_eff`, nobody can make progress. DEC-219 flagged the FR58 closure for 6.6 / 6.7, but the way out is not decided. 6.5 defers (D5 (a)) and so does not make it worse. Record it in deferred-work (owner 6.6).
- **The radio-lib's AddBlock identity `(type, sequence, CRC32C)` is forgeable (Project Lead discussion of D6, 2026-11-13; outside 6.5's scope).** CRC32C is affine.
  - **The attack:**
    1. An attacker reads `(seq, CRC)` from the first packet header of a real block.
    2. It builds its own block with that sequence, fixing 4 bytes to hit the same CRC. It needs only the CRC value, not the real content.
    3. Suppose the fake reaches a node X first, and X's blockchain admits it (for example as an unverified side block). The bridge then reports `NewBlockAdded`, and X's `LastReceivedMessages` holds `(seq, CRC)` (`rx_handler.rs:578-630`).
    4. X then drops the real block's packets as "already have" at the first packet (`:395-420`). The `CheckIfAlreadyHaveMessage` reply the bridge gives can do the same.
  - **Why it is not fixed here:** the impact depends on the bridge (AR12, not built), and the radio layer needs the CRC for its early multi-packet decision.
  - **Records:** a new risk in the risk register (an AR-011 analogue for block relay), and deferred-work (owner: AR12 bridge / radio).
  - For `Support`, D6 (b) avoids the problem by full equality.
- **6.4's emission stop counts unverified `u`-blocks** (`api.rs:2767-2779`). A planted fake `u`-block would block emission. It is usually self-cleaning: it outweighs the approval-less deviation, so the FR22 switch attempt fails it at Tier 3 and deletes it in the same call. 6.5 keeps 6.4's behaviour (AC4, `validated_only = false`) and records this for review (deferred-work).
- **AR-007 / system constraints `:104`:** a 1.9 s verification per support per hop. D4 (a) keeps it for the derivable deferred case; the stack and time measurement on hardware stays with the bridge (AR12).

### Out of scope

- **6.6:** the FR27 accumulation after `Accepted`, the evidence builder, the DEC-195 format, O-037.
- **6.7:** evidence validation (makes D5's flag exact).
- **6.13:** the twin-vote intake, `0x0A TwinVote`, the twin key (D2 form), the ring's `kind = 1`.
- **AR12 bridge:** the radio ↔ blockchain wiring, the `NewSupportAdded` report, framing the outbound `SupportMessage` with `support_with`.
- **8.5:** grace (6.4's seam), unchanged.

### Project Structure Notes

- **`moonblokz-blockchain`:**
  - `src/approval.rs`: `SupportView`, `SupportDedupe`, `support_body_tail`, and the view and cache unit tests;
  - `src/api.rs`: `ReceiveSupportOutcome`, `receive_support`, `in_subgroup_at` (renamed from `local_in_subgroup`), the shared above-`p` walk, the own-emission insert, the field, the constructors and the integration tests;
  - `src/lib.rs`: the re-exports (`SupportView`, `ReceiveSupportOutcome`).
- **`moonblokz-radio-lib`:**
  - `src/messages/radio_message.rs` (the layout and the body accessor);
  - `src/wait_pool.rs` and `src/relay_manager.rs` (the full-equality `Support` match, D6);
  - `src/messages/radio_packet.rs` (a doc fix only);
  - the tests and `README.md`.
- **No change:** `moonblokz-configuration`, `moonblokz-vote`, `moonblokz-chain-types`, `moonblokz-crypto-lib`, `moonblokz-mempool`.
- **KB** in `moonblokz-info`, own PRs: the ratification in Task 1 and the built status in Task 8.
- **Commits:** `feat(radio): …` / `fix(radio): …` / `feat(blockchain): …`, one behaviour per commit, a "Story 6.5 (ACn)." trailer and the Co-Authored-By line.

### References

- `_bmad-output/planning-artifacts/epics.md`: the Epic 6 header `:1035-1072` (E6-2 `:1058`, E6-6 `:1062`); Story 6.5 `:1372-1416`; 6.6 `:1418`; 6.7 `:1492`; 6.13 `:1676`.
- `moonblokz-info/moonblokz-blockchain-prd.md`: FR1 `:153`, FR12 `:175`, FR16 `:179`, FR26 `:203`, FR27 `:204`, FR63 `:264`, FR65 `:274`, FR71 `:284`, NFR1 `:290`, NFR5 `:296`; FR-index `moonblokz-blockchain-prd-fr-index.md:50`.
- `moonblokz-info/moonblokz-decision-register.md`: DEC-183 `:152`, DEC-185 `:154`, DEC-187 `:156`, DEC-195 `:161`, DEC-198 `:164`, DEC-199 `:165`, DEC-200 `:166`, DEC-202 `:168`, DEC-213 `:171`, DEC-215 `:260`, DEC-218 `:174`, DEC-219 `:175`; O-006 `:281`.
- `moonblokz-info/moonblokz-blockchain-architecture.md`: §1 `:104`, §2.2 `:174`, §3.1 `:296-297`, §3.2 `:348`, `:355`, §4.2 `:561`, `:567`, `:570`, §7.1 `:777-790`.
- `moonblokz-info/moonblokz-blockchain-operating-model.md`: `:11-12`, §3 `:41-42`, §6 `:211-213`, §7.6 `:306-307`, I-49 `:143`.
- `moonblokz-info/moonblokz-radio-algorythm.md`: C1 `:188`, C2 `:190-198`, C5 `:296-308`, F9 `:526-538`, G9 `:640-654`, G10 `:666`.
- `moonblokz-info/blockchain-adrs/ADR-015-approval-subgroup-selection.md` §Encodings `:66-76`.
- `moonblokz-info/moonblokz-algorithmic-risk-register.md`: AR-004 `:25`, AR-007 `:125-134`, AR-011 `:32`, scope `:7-8`.
- `moonblokz-info/moonblokz-system-constraints.md`: §0, §0.1, `:97`, `:104`, `:125`.
- `_bmad-output/implementation-artifacts/`:
  - `6-4-…md` (AC3–AC7, D2, D3, D8; the fixtures and the footprint method);
  - `6-14-…md` (the window versus the flag);
  - `deferred-work.md:405`.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), dev-story 2026-11-13. Task 1 (KB ratification) and the Task 8 KB built status were done by general-purpose subagents; both diffs were reviewed.

### Debug Log References

- **Baselines:** blockchain `334970c` 393 tests (debug, about 20 min); radio-lib `cc25c66` 57 unit + 16 doc (12 ignored).
- **Iterations used `cargo test --release --lib`** (about 45 s). There, `set_lifecycle_phase_rejects_collecting_to_ready` fails by design (a `debug_assert` `should_panic` test). The final gate is the debug run.
- **A first mutation run was killed mid-run and left the N2 mutation in `api.rs`.** It was found by inspection and restored by hand. A later run then showed that no test exercised the helper's own bounds guard, so `the_subgroup_helper_refuses_an_out_of_range_id_itself` was added. The final N2 and N8 runs restored the file from a byte-compared backup.
- **Fixture notes:**
  - a `u`-block built with salt 81 is admitted and then deleted by this chain (fixture content), so the read-failure test uses salt 77;
  - the 1000+`i` supporter ids of the eviction test have invalid fixture keys, so those messages are unsigned (Collecting checks only node 0's signature).

### Completion Notes List

- **AC1 / D1.** `SupportView<'a>` is in `approval.rs`. `from_bytes` is the exact-length FR26 (i) check, and the field reads are `pub(crate)`. `ReceiveSupportOutcome { Accepted, Rejected }` is in `api.rs`, following the outcome-enum precedent; both are re-exported. `receive_support` has the architecture §3.1 signature, returns `next_parent_recovery_call()`, and returns `(Rejected, Idle)` on `restart_refused`.
- **AC2 order.** dedupe → on-chain test → watermark → (iii) → (iv-a) → (iv-c) → (iv-b) → (ii). (iv-c) runs before (iv-b) because it is cheaper; the story numbered (iv-c) step 6 after (iv-b). All checks must hold, so the order changes cost only.
- **AC3 / D2 / D3.** `SupportDedupe` is 128 packed 12 B entries plus a `u8` cursor plus an 8 B salt (added by the code review: `size_of` 1 545; static RAM +1 544 against `main`).
  - Empty slots are all `0xFF`.
  - The key is `key_of(SHA-256(salt ‖ body[4..]))`; the salt is `Prng::new(seed).derive_subseed(DEDUPE_SALT_LABEL)` (code review, DEC-230 amended).
  - Own emissions are keyed through `support_body_tail` and inserted only if absent.
- **AC4.** `local_in_subgroup` became `in_subgroup_at(node) -> Option<bool>`, with the bounds check first.
  - The walk above `p` is `active_above` → `AboveP { Clean, Evidence, Foreign, Unreadable }`: the RAM approval pass runs first, then the creator reads.
  - The sibling scan is `creator_block_at(.., validated_only)`.
  - 6.4's behaviour is unchanged: all 393 earlier tests pass, including M1–M13.
- **(iv-c) case (d) is a known gap:** the deviation is not held and the active block at `p` is `u`'s own normal-form block, so `u` cannot be derived. Pinned by `the_u_block_stop_is_not_evaluable_without_a_deviation_header`, recorded in deferred-work.
- **AC5 / D6 (radio-lib).**
  - `support_with(node, sequence, supporter, proposer, &hash, signature) -> Result<_, MessageError>`, which refuses a message over 215 B, and `support_body()` returns `[5..len)`.
  - `WaitPool::update_message` takes the full message where the caller has it, and a `Support` matches only an identical one. The packet path passes `None`, because `Support` is never multi-packet.
  - `#[allow(clippy::too_many_arguments)]` on `update_message`. radio-lib clippy is not clean on `main` (7 pre-existing lints); 6.5 adds none.
- **AC7 tests:** 32 new in the blockchain (3 in `approval.rs`, 29 in `api.rs`) and 8 in radio-lib. Two test-only aids:
  - `BlockTable::stamp_payload_type` (`#[cfg(test)]`): no admission path can produce an approval block before 6.6 / 6.7;
  - `FailingReadStorage<const N>` (a default capacity, so a 16-slot inner store fits the longer chain), and `long_support_chain_on<S>`.
- **Negative checks — every mutation fails at least one test** (re-run on clean code after the code review; an earlier run had started from a file still holding the N2 mutation, which made N11's first test fail through N2's panic):
  - N1 `the_dedupe_key_covers_the_proposer…`, `a_proposer_forgery_does_not_take_the_real_supports_slot`;
  - N2 `the_subgroup_helper_refuses_an_out_of_range_id_itself`;
  - N3 `an_on_chain_support_after_the_evidence_is_rejected`, `a_deep_deviation_defers_only_the_subgroup_half`;
  - N4 `an_on_chain_support_naming_another_proposer_is_rejected`;
  - N5 `a_support_below_the_tail_is_deferred`;
  - N6 `only_accepted_supports_are_cached_and_the_cache_survives_a_re_entry`;
  - N7 `support_intake_keeps_the_pending_deadline`;
  - N8, as specified: `a_key_seeded_at_the_tail_is_checked_off_the_active_chain` (the seed source is moved to the tail by hand; no block fixture reaches it);
  - N9 `an_invalid_counter_defers_the_subgroup_half`;
  - N10 `a_failed_read_in_the_correction_defers_the_subgroup_half`;
  - N11 `a_deep_deviation_defers_only_the_subgroup_half` (only that one: on the active chain the subgroup helper's own guard also rejects an unknown id);
  - N12 (radio-lib) three wait-pool tests;
  - N13 and N15 `an_unverified_u_block_stops_emission_but_not_relay`;
  - N14 `a_verified_u_block_beside_an_on_chain_deviation_stops_the_relay`, `a_failed_read_of_a_sibling_does_not_stop_the_relay`;
  - N16 (code review, the `NONE_REF` guard) `the_sibling_scan_defers_on_an_unresolved_parent`.
- **Gates (AC8):**
  - blockchain `cargo test --lib`: 425 passed (baseline 393); clippy `--all-targets -D warnings` clean; `cargo fmt --check` clean; `cargo +nightly miri test init_`: 6 passed;
  - radio-lib `cargo test` with echo and with simulator: 65 unit + 16 doc each; clippy: no new lint; fmt clean.
- **Footprint** (`story-6-5-review.footprint.json`, reference build against `main`):
  - static RAM 103 432 → 104 968 B (+1 536) before the code review; 104 976 B with the review's 8 B salt;
  - flash 53 248 → 53 356 B (+108) with the old probe, where `receive_support` is dead-stripped. With the new `probe_support` root it is 56 596 B, about 3.3 KB in all. The intake links the multi-signature verification, which no path called before. **This is above the story's "a few hundred bytes" estimate.**
  - `receive_support` stack 3 920 B, 4 016 B after the review (the 112 B salted preimage); the worst path is the signature verification. `receive_block` 12 120 B on `main` and 12 008 B live, `process_genesis` 19 264 B: under the 24 KiB Core 1 stack.
  - **The AC8 frames** (code review): the dedupe key's SHA-256 chain is `calculate_hash` 400 B + `sha256::compress` 304 B + the digest round 72 B (about 776 B), plus the 112 B preimage inside the intake's own 304 B frame. It runs at step 2, before the read, subgroup and verification frames, and nests in none of them. The emission's 104 B `support_body_tail` buffer lives in the `receive_block` frames and does not raise that peak.
  - **Flash +3.3 KB accepted** by the Project Lead at the code review.
  - The probe and `footprint.py` gained the `probe_support` root (`tools/footprint`).
- **PRs (draft):** moonblokz-radio-lib #4, moonblokz-blockchain #34, moonblokz-info #72 (ratification and built status).
- **For the Project Lead:** AR-023 and AR-024 were entered "Not rated at entry"; please rate them.

### File List

- `moonblokz-radio-lib/src/messages/radio_message.rs`, `src/messages/radio_packet.rs`, `src/wait_pool.rs`, `src/relay_manager.rs`, `README.md`
- `moonblokz-blockchain/src/api.rs`, `src/approval.rs`, `src/blocks.rs`, `src/lib.rs`
- `moonblokz-info/`: decision register, algorithmic risk register, blockchain PRD, PRD FR index, blockchain architecture, operating model, radio algorythm, system constraints
- `tools/footprint/footprint.py`, `tools/footprint/probe/src/main.rs`
- `_bmad-output/planning-artifacts/epics.md`; `_bmad-output/implementation-artifacts/deferred-work.md`, `sprint-status.yaml`, this file
- `story-6-5-review.footprint.json`

## Change Log

- 2026-11-13: Code review (Fable: Blind Hunter, Edge Case Hunter, Acceptance Auditor): 2 decisions, 13 patches, 4 deferred, 13 dismissed. **Decision 1 (c):** a per-node secret salt keys the dedupe cache (the 4-byte key could be ground); DEC-230 amended, and the production seed must be unpredictable. **Decision 2 (a):** flash +3.3 KB accepted.
  - **Code patches:**
    - `creator_block_at` defers on `NONE_REF`;
    - `s_head - p >= h` replaces `p + h <= s_head`;
    - (iv-a) runs before (iii)'s read, with the FR26 order aligned in the KB.
  - **Tests:** N8 as specified, the active `u`-block case (b), the proposer forgery, eviction in the replay test, the `≥ MAX_NODES` watermark under deferral, thicker pins, a stronger wait-pool test, and N16.
  - **Mutations:** re-run cleanly.
  - **AC8 frames** recorded.
  - **Gates:** `cargo test --lib` 429 passed, clippy and fmt clean, Miri `init_` 6 passed; radio-lib 65 unit + 16 doc.
  - **Commits:** blockchain `fix(blockchain): Story 6.5 code-review follow-ups`, radio-lib `55ccae3`, KB `947f446`.
  - Status → done.
- 2026-11-13: dev-story complete; status → review.
  - Changes in draft PRs: radio-lib #4, blockchain #34, KB #72.
  - 425 blockchain tests; negative checks N1–N15 fail a test (N8 through node 0).
  - Flash +3.3 KB, above the story's estimate (the multi-signature verification is now linked).
- 2026-11-13: D7 ratified as recommended. All of D1–D7 are ratified, and dev-story may start (Task 1, the KB ratification, first).
- 2026-11-13: D6 ratified as option (b): the wait pool matches `Support` by full equality. Discussion found that the radio-lib's AddBlock relay identity `(seq, CRC32C)` is forgeable in the same way. It is recorded as a divergence, a deferred-work item and proposed AR-024 (owner AR12 bridge / radio) and is not changed here. The `sequence()` doc fix now also covers AddTransaction.
- 2026-11-13: D4 ratified as option (a): (ii) runs whenever the key is derivable, by Tier 1's rule, with its narrow reach stated, and AR-023 is recorded. D5 ratified as recommended: (iv-a) is the RAM flag walk; (iv-b) defers at `p + H ≤ S_head` and on a foreign creator, an invalid counter, a missing configuration or a local read failure; (iv-c) is the `u`-block stop.
- 2026-11-13: D5 made precise after the Project Lead's FR58 question. An on-chain `d` reaches `p + H ≤ S_head` only with its evidence above it ((iv-a) rejects), with at least `H − 1` of its own replay blocks above it (the deferral case), or with a foreign creator above it (deferred). A possible liveness dead end of the second shape is recorded for 6.6.
- 2026-11-13: Project Lead discussion of D4:
  - **The term:** D4's "resolved" is renamed "on the active chain" (on-chain), because "resolved" is DEC-198 / DEC-219's `s ≤ F`; it is a receiver-side notion, not the FR12 emission condition.
  - **D5 gains (iv-c),** the `u`-block stop at intake (AC2 step 6): `u` comes from a header that cannot be forged to someone else's harm; only validated `u`-blocks stop the relay; it uses one sibling scan shared with 6.4 (`validated_only`), and 6.4's behaviour is unchanged.
  - **Steps renumbered:** (ii) is now step 7.
  - **Added:** tests 3b, negative checks N13–N15, and the deferred-work items.
- 2026-11-12: D3 ratified as recommended (FIFO with a 1 B cursor, no refresh on hit, insert only on `Accepted`, lookup right after the format check, never cleared after construction).
- 2026-11-12: D2 ratified as recommended (the SHA-256 prefix key over supporter, proposer, hash and signature). Static RAM is unchanged (12 B entries). The transient key-hash frame and the emission buffer are added to AC8's measurement.
- 2026-11-12: D2 reasoning corrected while explaining it to the Project Lead: option (b), a CRC-32 over the whole body, is also forgeable (CRC is affine). Only a cryptographic digest closes the hole, which strengthens the recommendation of (a).
- 2026-11-12: D1 ratified by the Project Lead as option (b): a public borrowed `SupportView<'a>` in `approval.rs` with `from_bytes` as the FR26 (i) check (the `BlockView` precedent), and `receive_support(support: SupportView<'_>, now)` per architecture §3.1. AC1, AC2 (i), AC7, the tasks, the structure notes and the Task 1 KB scope are updated.
- 2026-11-12: Story created (create-story). D1–D7 proposed for Project Lead ratification (proposed DEC-229..234, AR-023); status → ready-for-dev. Research covered:
  - the KB's FR26 / DEC-187 / DEC-199 state and 15 contradictions or gaps;
  - the post-6.4 blockchain source (the subgroup helper hard-wires the local node, there are no keys outside Ready, and the evidence flag is in RAM);
  - the radio-lib, which has a wait-pool collision that would merge every round's supports.

  Ultimate context engine analysis completed - comprehensive developer guide created.
- 2026-11-12: Checklist validation by a fresh-context validator (1 blocker, 4 major, 13 minor). Applied:
  - **B1, D6 reversed to full-equality matching:** `Support` is single-packet, so the checksum paths never see it, and an affine CRC32C checksum would let a forgery shadow the real support in the wait pool;
  - **M1:** (iv-b) requires a valid active-set counter and the configuration;
  - **M2:** `in_subgroup_at` returns `Option<bool>`, and the above-`p` walk is a tri-state, so local I/O defers instead of rejecting;
  - **M3:** D4's practical reach is narrow (FR50 moves seed sources into the window); AR-023 rewritten;
  - **M4:** the supporter watermark rejects ids above `max_known_node_id` when on-chain;
  - **minors:** the outcome enum moves to `api.rs`; `restart_refused` returns `Idle` (precedent); `support_body_tail` is the shared helper; the fixture choices (`required_support = 1`, released seed source); the footprint path; corrected line numbers (crypto-lib `main`, `mod tests`, `wait_pool.rs:453`, `api.rs:6461`, `node_info.reset()` at `:1531`).
