# Story 6.16: Crypto Backends for the Node — k256 Schnorr with DEC-194, zkcrypto BLS, Retire the Allocating Backends (AR13, NFR1; DEC-194)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 is RATIFIED (Project Lead, 2026-11-16) as option (a), BIP-340 through `k256::schnorr`; D2 is RATIFIED (2026-11-16) as option (a); D3 is RATIFIED (2026-11-16) as option (a); D4 is RATIFIED (2026-11-16) as option (a′), neutral `schnorr` / `bls-min-sig` / `bls-min-pk` names forwarded end to end; D5 is RATIFIED (2026-11-16) as option (c), both BLS variants (`bls-min-sig`, `bls-min-pk`); D6 is RATIFIED (2026-11-16) as option (b), the PoP API now. D9, D10 and D11 are RATIFIED (2026-11-16) as option (a); D12 is RATIFIED (2026-11-16) as option (b), BLS RP2040 profiles; D13 is RATIFIED (2026-11-16) as option (a); D7 is RATIFIED (2026-11-16), USB timing build; D8 is RATIFIED (2026-11-16): `docs/` deleted, the `lmul` override deferred, `sha2` 0.11 now. All decisions are settled.** The ratified epics decisions (`epics.md` Story 6.16, 2026-11-14) are fixed inputs: `k256` 0.14 for Schnorr with no C code, malachite and num-bigint-dig removed, BLS kept on zkcrypto `bls12_381`, DEC-194 built here. Task 1 (the KB ratification change) runs first, now that D1–D8 are ratified. **BLS on the chain (AC8, D9–D13) moved to Story 6.17** (Project Lead, 2026-11-16): this story builds the crypto backends, the PoP API and the feature forwarding, and chain-types refuses the BLS variants until 6.17. Each AC names the decision it depends on.
>
> **This story runs before Story 6.6's dev-story.** 6.6 consumes AC3's `aggregate_signatures` and refreshes its stack figures from AC6.
>
> **Baselines (2026-11-16):**
> - `moonblokz-crypto-lib` `origin/main` = `367c5e1` (PR #1). The local checkout is still on the merged branch `chore/rustfmt-default` (`d7b7cdf`, identical content); its local `main` ref is stale (`d1cabaf`). **Task 2 switches it to `main` and fast-forwards first.** Line numbers below are for `367c5e1`.
> - `moonblokz-blockchain` `main` = `79ba625` (429 tests); `moonblokz-chain-types` `50d52d0`; `moonblokz-storage` `0f0afbb`; `moonblokz-configuration` `774d928`; `moonblokz-vote` `6737de1`; `moonblokz-mempool` `2bcaad3`; `moonblokz-info` `af47afb`.
> - Measurement evidence (QEMU `-icount`, thumbv6m firmware linked without an allocator), kept in `_bmad-output/implementation-artifacts/6-16-crypto-eval/` (sources, harness, `schnorr-results-table.txt`, `bls-zkcrypto/measure.log`).
> - Next free register numbers: **DEC-235** (freed by Story 6.6, whose D1 moved here) then **DEC-244**; **O-039**; **AR-026**.

## Story

As a protocol designer and blockchain-module developer,
I want the crypto library's node backends to be a constant-time, allocator-free `k256` Schnorr implementation carrying the DEC-194 aggregation and a standards-conforming zkcrypto `bls12_381` BLS implementation, with the allocating and forgeable backends removed from the crate and from every feature graph in the workspace,
so that every node signs and verifies in a fraction of a second within bounded memory, Story 6.6 can build approval evidence on a sound aggregate, and BLS stays available for stronger hardware and faster networks (AR13, NFR1; DEC-194).

## Acceptance Criteria

**AC1 — The Schnorr backend (D1, D2).** A new module `src/schnorr_k256_signer.rs` behind the feature `schnorr` (D4) implements every `CryptoTrait` item on `k256` 0.14.0 (`default-features = false, features = ["arithmetic", "schnorr"]`, no `precomputed-tables`). Adding `schnorr` amends the epics entry's ratified `features = ["arithmetic"]` (D1): it pulls `signature` 3 and, through `sha256 → digest → ecdsa-core/digest`, the optional `ecdsa` / `der` crates, which LTO strips from the firmware.
- **Representations (no duplicated state; `src/lib.rs:255-337` returns `&[u8; N]` and `&PublicKey`):** `PublicKey { bytes: [u8; 32] }`, validated in `new` through `VerifyingKey::from_bytes` and lifted again where it is used (about 1 M instructions, about 7 % of a verify); `Signature` / `MultiSignature { bytes: [u8; 64] }`, validated in `new` through `k256::schnorr::Signature::try_from` and re-parsed at verify; `Crypto { signing_key: SigningKey, public_key: PublicKey }`. Keeping bytes only also keeps 6.7's `&[&PublicKey]` for 40 signers at about 1.3 KB.
- **Single signatures are BIP-340 (D1):**
  - private key: 32 B, big-endian, `1 ≤ d < n` (`k256::schnorr::SigningKey::from_bytes`); `CryptoError::InvalidPrivateKey` otherwise;
  - public key: the 32 B x-only BIP-340 key (`VerifyingKey::to_bytes`); `PublicKey::new` is `VerifyingKey::from_bytes` (lift_x with even y; rejects `x ≥ p` and non-curve x);
  - `sign` and `multi_sign` (identical bytes, as today): `PrehashSigner::sign_prehash(message)`, which is BIP-340 with `aux_rand = 0³²` (deterministic, FR63; `k256-0.14.0/src/schnorr/signing.rs:222-237`), over the whole message (BIP-340 permits any length);
  - signature: `r ‖ s`, 32 B each, big-endian (BIP-340);
  - `verify_signature` / `verify_multi_signature`: `VerifyingKey::verify_raw` (BIP-340: full point check, even y, rejects the identity);
  - `Signature::new` / `MultiSignature::new` parse exactly 64 B (today's "at least the size" parsing is tightened, D1) and validate through `k256::schnorr::Signature::try_from`, which rejects `r ≥ p`, `s ≥ q`, and also `r = 0` and `s = 0` (`k256-0.14.0/src/schnorr.rs:132-147`; rejecting `s = 0` deviates from BIP-340 negligibly). The KB states the scheme as "BIP-340 as implemented by k256 0.14".
  - `sign` is infallible in the trait while `sign_prehash` returns a `Result`; it fails only if `k` or `s` is 0 for all 256 retries (probability about 2⁻²⁰⁴⁸): `expect` with that reason in the doc.
- **The DEC-194 aggregate (D1).** Over `k` BIP-340 signatures `(rᵢ, sᵢ)` on the same message `m` by keys `Pᵢ` (32 B x-only), in the given order; `q` is the secp256k1 group order and `p` the field prime:
  - `seed = SHA256(tagged "MoonBlokz/aggregate" ‖ r₁ ‖ … ‖ r_k ‖ P₁ ‖ … ‖ P_k ‖ m)`, with BIP-340-style tagging (`SHA256(SHA256(tag) ‖ SHA256(tag) ‖ data)`), all 32 B values untrimmed, big-endian, as on the wire; streamed, no concatenation buffer;
  - `wᵢ = (int_be(SHA256(tagged "MoonBlokz/weight" ‖ seed ‖ i as u32 BE)) mod (q − 1)) + 1` for `i = 0 … k−1`, so every weight is in `[1, q − 1]` (DEC-194's form, with fixed-width encodings: no trimming, no doubled index). The reduction is one conditional subtraction on the 256-bit integer (`2²⁵⁶ < 2(q − 1)`; `k256::U256` is available through k256); isolate it in a helper with boundary tests at `q − 2`, `q − 1`, `q` and `2²⁵⁶ − 1`, since hashing never reaches the `h ≥ q − 1` branch (probability about 2⁻¹²⁷);
  - `s = Σ wᵢ·sᵢ mod q`, with `sᵢ` read from the signature bytes (k256's `r` / `s` accessors and its `tagged_hash` are private, `schnorr.rs:221`, so the module has its own tagged hash);
  - serialization unchanged in shape: `count u16 ‖ s ‖ r₁ … r_k` (34 + 32·k B), with `count` and every 32 B value **big-endian**, consistent with BIP-340. This departs from the workspace's little-endian wire integers (DEC-195, DEC-218): a deliberate choice, recorded in D1;
  - `AggregatedSignature::new` keeps today's prefix parse (6.7 parses the aggregate out of the DEC-195 payload with `late_count` after it) together with `serialized_len`, and rejects `count == 0` at parse.
- **Aggregate verification (D1, D2):**
  - rejects `count == 0`, `count > MAX_AGGREGATED_SIGNATURES`, `count ≠ public_keys.len()`, `s ≥ q`, any `rᵢ ≥ p` or not liftable (today an all-zero 34 B aggregate with no keys verifies true; `schnorr_crypto_bigint_signer.rs:668-749`);
  - recomputes `seed`, `wᵢ` and `eᵢ = int_be(tagged_hash("BIP0340/challenge", rᵢ ‖ Pᵢ ‖ m)) mod q` (the BIP-340 challenge);
  - checks the **full point equation** `s·G = Σ wᵢ·Rᵢ + Σ (wᵢ·eᵢ)·Pᵢ`, with `Rᵢ = lift_x(rᵢ)` (even y; `VerifyingKey::from_bytes(rᵢ)` does exactly this). No x-only comparison (today's accepts the negated point);
  - computes the sums without a multiscalar call: per signer two scalar multiplications into an accumulator (D2), so the frame stays about 6 KB.
- **No `unsafe`.** Add `#![forbid(unsafe_code)]` to the crate if AC2 has none either.

**AC2 — The BLS backend (D5, D6).** A new module `src/bls_zkcrypto_signer.rs` behind the features `bls-min-sig` and `bls-min-pk` (D4, D5) on zkcrypto `bls12_381` 0.9.2 (`default-features = false, features = ["groups", "pairings", "experimental"]`; `sqrt-table` off, it pulls `alloc`), replacing `bls12_381-bls` and `dusk-bls12_381` (forgeable: `h0(m) = hash_to_scalar(m)·G1`, `bls12_381-bls-0.5.1/src/hash.rs:16-19`).
- **Both variants of the IETF proof-of-possession suite (D5, ratified):**
  - `bls-min-sig`: `BLS_SIG_BLS12381G1_XMD:SHA-256_SSWU_RO_POP_`, 48 B signatures in G1, 96 B keys in G2; sizes `SIGNATURE_SIZE = MULTI_SIGNATURE_SIZE = 48`, `PUBLIC_KEY_SIZE = 96`, `AGGREGATED_SIGNATURE_CONSTANT_SIZE = 50` (`count u16 ‖ 48 B`) — today's sizes;
  - `bls-min-pk`: `BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_POP_`, 96 B signatures in G2, 48 B keys in G1; sizes `96`, `48`, `98` (`count u16 ‖ 96 B`);
  - both: `_VARIABLE_SIZE = 0`, `PRIVATE_KEY_SIZE = 32`; hash-to-curve per RFC 9380 (`experimental`).
- **One generic core, no duplicated logic:** a private trait (or a small set of type parameters) names the signature group, the key group, the DST and the pairing argument order; hashing, KeyValidate, signing, aggregation and the pairing check are written once and instantiated for the selected variant. Only one variant is compiled into a build.
- **Private key:** 32 B big-endian (the suite's I2OSP form), `1 ≤ sk < r`; zkcrypto's `Scalar::from_bytes` is little-endian, so reverse the bytes.
- **Key validation (D6):** `PublicKey::new` is the suite's KeyValidate: `from_compressed` (which performs the subgroup check) plus an explicit identity rejection (`from_compressed` accepts the infinity encoding); signature parsing rejects the identity and non-subgroup points the same way.
- **Vectors:**
  - `bls-min-sig`: RFC 9380 Appendix J.9.1 (hash to G1); signature-level vectors generated once and pinned, after a one-off out-of-band cross-check against an independent implementation (a scratch project outside the workspace with the `blst` crate; the result recorded in the completion notes, nothing committed; the evaluation found zkcrypto and blst agree on the RFC 9380 G1 vector and on a PoP signature; nothing of that cross-check is committed, so no C enters the build);
  - `bls-min-pk`: RFC 9380 Appendix J.10.1 (hash to G2) and the Ethereum consensus-spec BLS tests (min-pk, POP DST) for sign / verify / aggregate, vendored with their source URL and commit.
- **Aggregation:** same message, `σ = Σ σᵢ`, verification against `Σ Pᵢ` (the POP suite's FastAggregateVerify). No `h1` coefficients. Its security against rogue keys rests on a verified proof of possession for every key (D6).
- **Verification without `alloc`:** `multi_miller_loop` and `G2Prepared` are `alloc`-gated (`pairings.rs:757`; `G2Prepared` at `:660`, struct `:676`), so verification uses two `pairing()` calls and a comparison. Hash-to-G2 works without `alloc` (`map_g2.rs:494`; only `ExpandMsgXmd::into_vec` needs it). Under `bls-min-sig` signing and verification hash to G1 and keys aggregate in G2; under `bls-min-pk` the reverse.
- `aggregate_signatures` takes and ignores the key bytes (AC3).
- **No `unsafe`** (today's `MaybeUninit` code, `bls_bls12_381_bls_signer.rs:239-280`, goes).
- **Not yet accepted by the chain:** chain-types refuses both BLS variants with a clear `compile_error!` ("BLS on the chain is Story 6.17") beside its Schnorr size asserts; Story 6.17 removes the refusal.

**AC3 — The trait (DEC-194, D6).**
- `CryptoTrait::aggregate_signatures(&self, signatures: &[&MultiSignature], public_keys: &[&[u8; PUBLIC_KEY_SIZE]], message: &[u8]) -> Result<AggregatedSignature, CryptoError>` (`src/lib.rs:366-370`). Length mismatch, empty input and more than `MAX_AGGREGATED_SIGNATURES` are errors. `verify_aggregated_signature` keeps its signature.
- **Proof of possession (D6, ratified):** two new methods,
  ```rust
  fn prove_possession(&self) -> Signature;
  fn verify_possession(&self, public_key: &PublicKey, proof: &Signature) -> bool;
  ```
  - the proof is a `Signature` (`SIGNATURE_SIZE` bytes), so the registration's `new_key_signature` field keeps its size per backend;
  - **Schnorr:** a BIP-340 signature by the key's owner over the domain-separated message `"MoonBlokz/pop" ‖ public key (32 B)` (ASCII tag, unterminated, as DEC-218's tags), so no ordinary signature over 32 B of data can serve as a proof and no proof as an ordinary signature; `verify_possession` is BIP-340 verification of that message against `public_key`;
  - **BLS (both variants):** the IETF suite's `PopProve` / `PopVerify` with the suite's PoP DST (`BLS_POP_BLS12381G1_XMD:SHA-256_SSWU_RO_POP_` for `bls-min-sig`, `BLS_POP_BLS12381G2_XMD:SHA-256_SSWU_RO_POP_` for `bls-min-pk`): the proof is `sk · H_pop(serialized public key)` in the signature group; verification runs KeyValidate on the key and the pairing check;
  - `verify_aggregated_signature`'s doc states its precondition: for BLS, every key must carry a verified proof of possession (the POP suite has no rogue-key coefficients); for Schnorr half-aggregation the precondition is not needed (each signature binds its own key through its challenge), but the chain verifies the proof at registration anyway.
- Every other trait item is unchanged.

**AC4 — Removal and features (D3, D4).**
- Delete `src/schnorr_malachite_signer.rs`, `src/schnorr_num_bigint_dig_signer.rs`, `src/schnorr_crypto_bigint_signer.rs` (D3), `src/bls_bls12_381_bls_signer.rs`, and their dependencies (`malachite-*`, `num-bigint-dig` git fork, `num-traits`, `crypto-bigint`, `bls12_381-bls`, `dusk-bls12_381`, `dusk-bytes`).
- Features: `schnorr`, `bls-min-sig` and `bls-min-pk` (D4, D5), plus at most a private `bls` helper feature both BLS variants enable (Cargo features are public, so the guards also reject `bls` without a variant); `default = ["schnorr"]` (today `schnorr-malachite`, `Cargo.toml:26`). The `compile_error!` guards (`lib.rs:94-136`) state "exactly one of the three".
- The `test_crypto_bigint_regression_vectors` test (`lib.rs:799-855`) is replaced by the official BIP-340 vectors, transcribed from `k256-0.14.0/src/schnorr.rs:229-560` (all 19 vectors of `bips/bip-0340/test-vectors.csv`; cite the CSV URL and commit):
  - **signing through the trait:** vectors 0 and 15–18 (`aux_rand = 0`); vectors 1–3 use non-zero `aux_rand` and may be checked directly with `SigningKey::sign_raw` (`#[doc(hidden)]`) or skipped;
  - **verification:** vectors 0–18, where a parse failure counts as "invalid" (5 and 14 fail at `PublicKey::new`, 12 and 13 at `Signature::new`);
  - plus fixed DEC-194 aggregate vectors generated once and pinned.
- **Dependencies (D8):** the Schnorr side hashes with `k256::sha2` (0.11, re-exported); `sha2` 0.10 is an optional dependency enabled only by the BLS variants (bls12_381 0.9.2's `ExpandMsgXmd` uses `digest` 0.10); chain-types moves to `sha2` 0.11 (D8.3). The constants are gated per selected feature (`lib.rs:138-180`): `schnorr`, `bls-min-sig`, `bls-min-pk` (D4, D5).
- `run_tests.sh` runs the three backend features, plus clippy `--all-targets -D warnings` and `cargo fmt --check` per backend; `run_miri.sh` is removed if no `unsafe` remains (workspace `AGENTS.md:38` and `:53` updated accordingly).
- `Cargo.lock` stays untracked (unchanged policy).

**AC5 — The workspace (D4).** Every crate builds and tests with the new feature (the consumer inventory in Dev Notes):
- chain-types: its three-backend feature forwarding (`Cargo.toml:16-19`, and the backend in its `default`, `:16`) and `compile_error!`s (`src/lib.rs:9-25`) are replaced by the three-way `schnorr` / `bls-min-sig` / `bls-min-pk` choice per D4; the Schnorr size asserts (`:46-51`) stay, and a `compile_error!` refuses `bls-min-sig` / `bls-min-pk` until Story 6.17.
- storage (`:23-25`, default `:13`), configuration (`:31-42`, default `:28`), vote (`:30-32`, default `:27`, dev-dep `:38`), mempool (`:14-16`, default `:12`), blockchain (`:41`, `:54-74`): per D4.
- **storage scripts:** `scripts/run_backend_matrix.sh:5`, `:8` and `scripts/check_backend_features.sh:4` (run by CI, `.github/workflows/rust.yml:60`) call a `schnorr` feature storage does not define today and lack `block-size-2016`; under D4 storage forwards `schnorr` again: add `block-size-2016` and run them in the matrix.
- pinned leaves: `test_crypto/Cargo.toml:17`, `tools/footprint/probe/Cargo.toml.in:14-15`, the storage examples (`examples/moonblokz-storage-std-example/Cargo.toml:9`, `…-embedded-example/Cargo.toml:21`), `moonblokz-lib`, `moonblokz-node/Cargo.toml:40-42` (with `default-features = false` it must forward `block-size-2016` too).
- **config-encoder** (`tools/config-encoder/Cargo.toml:18-25`): forwards `schnorr` only in this story (its BLS schemes and ID 33 are Story 6.17's).
- DEC-194 callers: the blockchain `NoCrypto` stub (`api.rs:7979-7986`, which also implements the two PoP methods), `test_crypto/src/main.rs:44`.
- **PoP consumers (D6):**
  - the chain-types registration builder `Registration::new_signed` (`src/transaction.rs:640-667`; today `crypto.sign(new_public_key)` at `:660`) writes `crypto.prove_possession()`, and its doc comment (`:636-638`) says so. **No assert** that `crypto.public_key()` equals `new_public_key`: `tier1_rejects_invalid_new_key_signature` (blockchain `staged_validation.rs:939-948`, `:988-1005`) deliberately builds through `new_signed` with key B and signer A, and must keep failing at Tier 1;
  - the blockchain's Tier 1 registration check (`src/staged_validation.rs:350-358`, the only verifier) parses the key and the proof and calls `verify_possession`; a parse failure is `Tier1Failure::InvalidNewKeySignature`, as today;
  - two blockchain test helpers compute the proof by hand with `new_signer.sign(&new_pk)` (`api.rs:9782`, `:14574`): they switch to `prove_possession()`, or every Story 5.4 registration test fails at Tier 1;
  - genesis (`api.rs:1369`) needs no change (its `crypto` is node 0's own key);
  - a new test: an ordinary signature over the key bytes is refused as a proof.
- Comments naming the old backend: `moonblokz-vote/src/lib.rs:725`, `:731`; READMEs (storage `README.md:64-80`, configuration `README.md:8`).
- **Fixtures:** block hashes cover the signature (`block.rs:188`), so every seed, ranking and tie-break derived from a fixture block changes. No test is removed (blockchain `cargo test --lib`, 429 today); the new PoP, ID 33 and layout tests add to it. A test with a literal expectation may need a re-derived fixture: fixture-only changes, each recorded in the completion notes.
- Gates: each repo's `cargo test`, clippy `--all-targets -D warnings`, `cargo fmt --check`; Miri `init_` in blockchain (6), mempool and vote (`AGENTS.md:39`). `moonblokz-node` builds for `thumbv6m-none-eabi`.
- **Delivery for places without a repo or commits:** `test_crypto` and `tools/` are not git repositories, and `moonblokz-node` / `moonblokz-lib` have no commits (the node repo is pending): local edits, listed in the File List; the node stays uncommitted.

**AC6 — Embedded proof and measurements (D2, D7).**
- **No allocator:** `test_crypto` (thumbv6m, `.cargo/config.toml`) links with each of the three backend features without a `#[global_allocator]`, exercising every trait item including the 40-signer aggregate; and `moonblokz-node` links.
- **Instruction counts** (QEMU `mps2-an385 -icount shift=0`) for keygen, sign, decompress, verify, aggregate-40 and verify-aggregate-40, per backend, with painted stack high-water marks.
- **Stack of the existing roots (the gate).** k256 frames are larger than crypto-bigint's (verify 10.0 KB painted against 3.0 KB; sign 5.9 KB against 3.2 KB). Estimates with the crypto frame at the bottom of each deepest path: `receive_block` 12 008 → about 19 KB, `initialize_from_storage` 15 888 → about 23 KB (the FR3 pass re-verifies), `process_genesis` 19 264 → about 22 KB (it signs), against the 24 576 B Core-1 budget (DEC-137). **Pass criterion (`schnorr`; the BLS schemes are Story 6.17's):** the Core-1 stack (`CORE1_STACK`, `moonblokz-node/src/main.rs:33`) is at least 1.25 × the deepest measured root (DEC-137's margin), and the scheme profile's RAM still fits 264 KB (D12). If the Schnorr profile cannot keep 24 KB, record the new Core-1 size (a DEC-137 update) or take the single-verify fallback decision below. Measured, not estimated.
  - `stack_depth.py` follows only `bl` (`:34-39`) and misses `blx` and `b.w` tail calls, so it under-reports this code: use painted high-water marks for the five probe roots, or `6-16-crypto-eval/stack_depth2.py` (it resolves `ldr rX,=fn; blx rX`) after extending it to follow `b.w` tail calls.
  - **If a root exceeds the budget:** the fallback is to verify single signatures through the sequential two-multiplication path (about 6 KB, about 1.2× slower). That is our own verification code beside the library's, so it needs a Project Lead decision before it is used.
- **Footprint (`tools/footprint`; `schnorr` here, the BLS profiles in Story 6.17).** Today the probe hard-codes one profile (`probe/src/main.rs:62-71`: 1000 / 500 / 600 / 40 / 256), its template pins `schnorr-crypto-bigint` (`Cargo.toml.in:14-15`), and `footprint.py` builds node and probe with defaults only (`:66`, `:79-84`) and calls the under-reporting `stack_depth.py` (`:89`). Make it executable:
  - ~~the probe declares the three scheme features; blockchain and storage are `default-features = false` with the scheme plus `block-size-2016`; `MAX_NODES` and the other caps are `#[cfg(feature = …)]` constants per profile;~~ *(moved to Story 6.17 AC3, Project Lead, code review 2026-11-16)*
  - ~~the probe's key is `[0u8; PUBLIC_KEY_SIZE]` (today `[0u8; 32]`, `:83`, which does not compile under BLS) and its support body is `44 + MULTI_SIGNATURE_SIZE` with `RX` sized from it (today `[u8; 128]` and `108`, `:136`, `:139`; under BLS the parse would fail and the root be optimized out);~~ *(moved to Story 6.17 AC3, Project Lead, code review 2026-11-16)*
  - ~~`footprint.py --scheme S` passes `--no-default-features --features S,…` to both builds; `--base` applies to `schnorr` only (the old code has no BLS);~~ *(moved to Story 6.17 AC3, Project Lead, code review 2026-11-16)*
  - it uses the extended `stack_depth2.py` (`6-16-crypto-eval/`, plus `b.w` tail calls), or painted marks from a QEMU build of the probe (the probe itself links only for the RP2040, `memory.x` at `0x10000100`);
  - the 264 KB inequality, per scheme: probe `SLOT` + the node's static RAM without `CORE1_STACK` + the scheme's `CORE1_STACK` + the mempool (about 24.3 KB, not linked yet) + the remaining KB §3.2 rows ≤ 264 KB;
  - check the flash headroom against `MAX_BLOCKS = 600` (system constraints §4); the k256 + BIP-340 backend measured about 40 KB in isolation.
- **Hardware timing (D7):** a timing build for the RP2040 (Waveshare RP2040-LoRa, DEC-180's reference board), without a debug probe (the Project Lead's board has USB-C only):
  - a separate binary in `test_crypto`: `[[bin]] name = "crypto_timing"`, `required-features = ["timing"]`, the embassy dependencies optional behind `timing` at the node's versions (embassy-rp 0.8, executor 0.9, time 0.5, embassy-usb 0.5, `portable-atomic` with `critical-section`) plus the workspace's `rp-usb-console` crate (`/Users/slp/moonblokz/rp-usb-console`, zero-heap USB CDC logging over the `log` macros; `start(spawner, LevelFilter, Peri<USB>, Option<Sender>)`, `src/lib.rs:566`; `moonblokz-node/src/main.rs` shows the call). The link-proof binary stays as it is;
  - **boot:** `test_crypto/memory.x` has no BOOT2 region and links with `-Tlink.x` only, so a UF2 of it would not start; with `CARGO_FEATURE_TIMING` set, `build.rs` writes the node's layout (BOOT2 `0x100`, FLASH at `0x10000100`, `moonblokz-node/memory.x`) and emits `cargo:rustc-link-arg-bin=crypto_timing=-Tlink-rp.x` (the node's pattern, `build.rs:32-34`);
  - flashing by UF2: BOOTSEL + drag-and-drop, the UF2 made by `elf2uf2-rs` (installed; `picotool` is not); after the first flash, `rp-usb-console`'s `/BS` command (followed by a newline, `src/lib.rs:347`) reboots into BOOTSEL for the next one;
  - timing with the RP2040's 1 µs timer (`embassy_time::Instant`); the M0+ has no DWT cycle counter;
  - every operation is measured first with USB idle, and the results are logged afterwards, paced (the console drops a message when its channel is full; messages are at most 255 B);
  - `--release` only (k256's `sign_raw` re-verifies under `debug_assertions`, `signing.rs:133-134`); one firmware per scheme (`schnorr`, `bls-min-sig`, `bls-min-pk`); operations: keygen, sign, verify, prove / verify possession, aggregate and verify-aggregate of 40;
  - the Project Lead runs it and reads the output with a serial terminal; the numbers replace DEC-180's malachite figures in the KB. Until then the KB carries the QEMU-based estimates, marked as estimates.
- **The archived harness** (`6-16-crypto-eval/`) references `../common/` and `src/main.rs` and an absolute job path in `run.sh:5`; to rebuild it, recreate `common/` from `schnorr-common/` (or `bls-common/`), put `main.rs` under `src/`, and fix the path.

**AC7 — Documentation.** crypto-lib `README.md` (features `:21-39`, usage `:55-67`, example `:71-109`, structure `:127-151`, testing `:167-194`), `AGENTS.md`, the crate docs (`lib.rs:26-60`); the stale `docs/` scan (23 files from 2026-02-28, several claiming backend equivalence) is deleted rather than patched (D8). KB per Task 1 and Task 8.

## Decisions

Status: D1 **RATIFIED** (Project Lead, 2026-11-16, option (a)). D2 **RATIFIED** (2026-11-16, option (a)). D3 **RATIFIED** (2026-11-16, option (a)). D4 **RATIFIED** (2026-11-16, option (a′), `schnorr` / `bls-min-sig` / `bls-min-pk`). D5 **RATIFIED** (2026-11-16, option (c), both variants). D6 **RATIFIED** (2026-11-16, option (b), PoP now). D9 **RATIFIED** (2026-11-16, option (a)). D10 **RATIFIED** (2026-11-16, option (a)). D11 **RATIFIED** (2026-11-16, option (a)). D12 **RATIFIED** (2026-11-16, option (b)). D13 **RATIFIED** (2026-11-16, option (a)). D7 **RATIFIED** (2026-11-16, UF2 + `rp-usb-console`). D8 **RATIFIED** (2026-11-16). All decisions are settled (create-story, 2026-11-16). Proposed register rows: DEC-235 (D1), DEC-244..255 (D2–D13). O-039 (the post-quantum path) and the Ristretto255 alternative are recorded from the epics entry; they are not decided here.

Each decision was checked against system-constraints §0 and §0.1 (DEC-139) and the Project Lead's rule against duplicated state and duplicated logic (2026-11-16).

- **D1 — RATIFIED (Project Lead, 2026-11-16, option (a)): single signatures become standard BIP-340 through `k256::schnorr`; the DEC-194 aggregate is specified on BIP-340 encodings with fixed-width, big-endian values and a full point check. (Proposed DEC-235.)**
  - **What exists.** Today's scheme is custom and quirky (`schnorr_crypto_bigint_signer.rs`): little-endian keys, `r`, `s` and hash integers; a plain `SHA256(tag ‖ m1 ‖ m2 ‖ m3)` "tagged hash"; trailing zero bytes trimmed from `R.x` before the challenge, from `r_sum`, and from the weight index (index 0 hashes as `[]`); the nonce from the *un-negated* key bytes; x-only verification that accepts the negated point; an empty aggregate that verifies true. The KB never specified endianness or trimming, and its claim that the three backends behave the same is false: malachite and num-bigint-dig fail to verify about 1 in 256 of their own signatures (they hash the untrimmed `r` in verify).
  - **Options:**
    - **(a)** BIP-340 for single signatures via `k256::schnorr` (`sign_prehash` with `aux_rand = 0`, `verify_raw`), and DEC-194 specified on BIP-340 encodings. Recommended:
      - no custom single-signature code: the library's audited path is used, not re-implemented (the Project Lead's rule against duplicated logic);
      - official test vectors replace a self-generated one;
      - every quirk above goes; sizes stay 32 / 64 B;
      - nothing is deployed, and DEC-194 changes the aggregate bytes anyway;
      - measured: links without an allocator, sign 12.1 M, verify 14.9 M instructions, 10 KB verify stack, about 40 KB flash (6 KB more than `arithmetic` alone; the BIP-340 firmware links only `sha2` 0.11, so how much of the 6 KB is `sha2` versus `signature` is not isolated).
    - It amends the epics entry's ratified `features = ["arithmetic"]` by adding `schnorr`, and puts the aggregate's integers in big-endian, unlike the workspace's little-endian wire integers (DEC-195, DEC-218), to stay consistent with BIP-340.
    - **(b)** a byte-compatible port of today's scheme on `k256` arithmetic (about 200 lines of our own code). Keeps the pinned vector (`lib.rs:816-822`) and the quirks; 34 KB flash. Not recommended: it preserves accidental behaviour nobody specified and keeps custom signature code.
  - **Determinism:** BIP-340 with zero auxiliary randomness is deterministic (the nonce depends on the key and the message only), so FR63 holds.
  - **Proof of possession at registration:** becomes the tagged BIP-340 proof of D6 (`"MoonBlokz/pop" ‖ key`), not an ordinary signature over the key.
  - **KB:** crypto algorithm doc (the Schnorr model `:242-427` rewritten with exact encodings), DEC-194 (the encoding), crypto implementation doc, blockchain algorithm summary `:228`, risk register §16.8 `:291`.

- **D2 — RATIFIED (Project Lead, 2026-11-16, option (a)): aggregate verification without a multiscalar call, two scalar multiplications per signer, one implementation; the single-verify fallback (AC6) needs a separate Project Lead decision if a measured root exceeds 24 576 B. (Proposed DEC-244.)**
  - **Measured (40 signers):** sequential constant-time multiplications 980 M instructions / 6.3 KB stack; `lincomb_vartime` with 1 signer per call 626 M / 20.6 KB; 4 per call 460 M / 50.2 KB.
  - **The constraint:** Story 6.7 verifies evidence at Tier 3 inside `receive_block` (12 008 B measured stack), and the Core-1 budget is 24 576 B (DEC-137), so the aggregate check must stay under about 12 KB. The single-signature verify frame (10.0 KB) is now larger than the sequential aggregate frame (6.3 KB), so the binding numbers are AC6's root estimates (up to about 23 KB), confirmed by measurement.
  - **Options:** (a) sequential, one implementation, about 6 KB. Recommended. (b) a build-time batch size (faster on roots with headroom). Not recommended: two code paths and a configuration nobody needs yet. (c) `lincomb_vartime` at 1 per call: does not fit under `receive_block`.
  - **Cost on an RP2040 (estimate):** about 10–25 s per 40-signer evidence check, against about 1.3–4.3 hours with today's crypto-bigint backend (643 G instructions) and about 2 minutes in the KB's malachite figures. Revisit with hardware numbers (D7) or Ristretto255 (epics open point) if it binds.

- **D3 — RATIFIED (Project Lead, 2026-11-16, option (a)): `schnorr-crypto-bigint` is removed, not kept as a host reference. (Proposed DEC-245.)** It is minutes per operation on an RP2040, not constant-time (secret-dependent double-and-add), and a second Schnorr implementation would be duplicated logic. Under D1 (a) it is not even a reference for the new encodings. (b) keep it host-only: rejected.

- **D4 — RATIFIED (Project Lead, 2026-11-16, option (a′) with neutral names): the Schnorr / BLS choice stays selectable end to end, through feature names that do not name the implementation: `schnorr` (default), `bls-min-sig` and `bls-min-pk` (D5); every crate that forwards a backend today forwards these three instead of the three Schnorr implementations. (Proposed DEC-246.)**
  - **Why:** with one Schnorr backend, today's three-way forwarding in chain-types, storage, configuration, vote, mempool and blockchain selects among nothing; but the Project Lead keeps BLS as a real option (stronger hardware, fast networks), so the Schnorr / BLS switch is kept in place for the whole stack.
  - **Names:** the implementation is not part of the feature name (Project Lead, 2026-11-16): `schnorr` selects the `k256` BIP-340 backend, `bls-min-sig` / `bls-min-pk` the zkcrypto `bls12_381` backend in that variant. `schnorr` replaces crypto-lib's internal family feature of the same name (`Cargo.toml:29`); the internal `bls` family feature (`:32`) may stay as a private helper both BLS variants enable, gating the shared code; module files keep their implementation names (`schnorr_k256_signer.rs`, `bls_zkcrypto_signer.rs`).
  - **Forwarding:** each forwarding crate declares `schnorr`, `bls-min-sig` and `bls-min-pk`, each forwarding the same name to its dependencies, `default` containing `schnorr`; the `compile_error!` guards state "exactly one of `schnorr`, `bls-min-sig`, `bls-min-pk`".
  - **chain-types refuses the BLS variants until Story 6.17** with a clear message, beside its size asserts (`src/lib.rs:46-51`); Story 6.17 (split off by the Project Lead, 2026-11-16) makes the chain accept them.
  - **Options considered:** (a) stop forwarding, the chain fixed on Schnorr; not taken (BLS would not be selectable from the chain side until a later story re-adds the selector). (a′) forward the two-way choice: **taken**, with neutral names. (b) forward a single Schnorr name: not taken.
  - **Side effect:** storage's scripts and CI step that call a `schnorr` feature (`scripts/run_backend_matrix.sh:5`, `:8`, `scripts/check_backend_features.sh:4`, `.github/workflows/rust.yml:60`) become valid again once storage forwards `schnorr`; check them, and fix only what still fails.

- **D5 — RATIFIED (Project Lead, 2026-11-16, option (c)): both BLS variants are kept as build choices, `bls-min-sig` (48 B signatures in G1, 96 B keys in G2) and `bls-min-pk` (96 B signatures in G2, 48 B keys in G1), sharing one generic core. (Proposed DEC-247.)**
  - **The trade-off:** min-sig suits wire sizes and hashes to the cheaper group; min-pk halves the per-node key array (`MAX_NODES` × key size: 96 KB → 48 KB at 1 000 nodes) and aggregates keys in the cheaper group.
  - **Ratification note.** The create-story recommended min-pk; the Project Lead first chose min-sig (key RAM can be relieved by an LRU public-key cache, architecture §12 `:1002`), then kept both, so a deployment picks the variant that fits its link and its node count.
  - **Options considered:** (a) min-pk only; (b) min-sig only; (c) both, **taken**. The create-story's objection to (c), two code paths, is met by the single generic core (AC2): only the group choice, the DST and the sizes differ.
  - **Consequences:** two backend features instead of one `bls` (D4); per-variant constants, vectors and measurements (Task 4 measures `bls-min-pk`; the evaluation already measured min-sig: about 0.77 G instructions per verify, 22.4 KB stack); the KB records both size sets.
  - **KB:** crypto docs (the IETF suite, both variants, the zkcrypto backend); system constraints / architecture BLS rows gain the min-pk sizes beside today's min-sig ones (DEC-141's 50 B and the radio `Support` message's 97 B hold for min-sig; min-pk gives 98 B and 145 B); the LRU key-cache note beside architecture §12.

- **D6 — RATIFIED (Project Lead, 2026-11-16, option (b)): the proof-of-possession API is built now, for both families, and the chain's registration uses it; `PublicKey::new` performs KeyValidate for BLS. (Proposed DEC-248.)**
  - **Why it matters:** the BLS POP suite aggregates by plain sums (no `h1` coefficients), so its aggregate verification is rogue-key safe only for keys with a verified proof of possession; the IETF suite gives the proof its own domain (`PopProve` / `PopVerify`), which the chain's current `Sig_sk(new_pk)` with the signing domain is not.
  - **Options considered:** (a) KeyValidate now, the PoP API later with the BLS-on-the-chain story (the create-story's recommendation, §0: no consumer); (b) the PoP API now: **taken** (Project Lead: "csináld meg most a pop-ot is").
  - **The consumer exists today:** the registration transaction's `new_key_signature` (blockchain algorithm `:358`, `:885`) is built in chain-types (`transaction.rs:660`) and verified at Tier 1 (`staged_validation.rs:350-358`); both switch to the new methods (AC5), so the API has callers in this story and is not speculative.
  - **The Schnorr proof gains a domain tag** (`"MoonBlokz/pop" ‖ key`): today's proof is an ordinary signature over the 32 B key, which shares its domain with every other signature the node makes. Nothing is deployed, so the change is free; the registration's size stays 64 B.
  - **BLS key-validation cost (min-sig, as measured; applies once the chain uses BLS, Story 6.17):** decompress-and-subgroup-check is about 50–89 M instructions per G2 key, paid on every BLS verify that parses a key (`verify_signature_bytes`); a 40-key aggregate check is about 41 s with per-use validation against about 9 s with pre-validated keys. The LRU cache of validated keys (D5's memory lever) is the remedy if it binds; record it in deferred-work.
  - **Signer distinctness** (no duplicate key in one aggregate) is the caller's check, not the crypto library's: record it for Story 6.7.
  - **KB:** blockchain algorithm `:358` ("a Schnorr-compatible signature of the public key itself" → the tagged proof per family) and `:885`; PRD FR6 / FR9 registration wording if it names the signature form; crypto algorithm doc (the two methods).

- **D7 — RATIFIED (Project Lead, 2026-11-16): hardware timings are measured on an RP2040 before the KB's DEC-180 figures are replaced; QEMU estimates are marked as estimates until then. The timing build uses UF2 flashing and USB serial output through the workspace's `rp-usb-console` crate (no debug probe). (Proposed DEC-249.)**
  - **Why:** DEC-180's figures (malachite, with an allocator) drive the KB's derived limits (system constraints §2.1: block verification, approval round, FR3 pass, the 15-minute grace step's basis, DEC-203; risk register `:116`, `:134`, `:136`), and the node never ran malachite.
  - **How (AC6):** a feature-gated timing binary in `test_crypto` on `embassy-rp` + `rp-usb-console`, measuring all three schemes; the Project Lead runs it; the derived limits are recomputed from the measured numbers in Task 8.
  - **Ratification note.** The create-story proposed `probe-rs` / RTT; the Project Lead's board has only USB-C and no probe, and the Project Lead named `rp-usb-console` for the output.
  - **If the hardware run is late,** the story can close; the measurement stays an open item, and the KB keeps the estimates marked as such.

- **D8 — RATIFIED (Project Lead, 2026-11-16): housekeeping. (Proposed DEC-250.)**
  1. **Delete crypto-lib's stale `docs/` scan** (23 generated files from 2026-02-28 that contradict the code); README and `AGENTS.md` carry the current facts. Accepted.
  2. **The ARMv6-M `__aeabi_lmul` override is deferred** (Project Lead: option (a)). On ARMv6-M `MULS` returns only the low 32 bits, so every `u64` product in the field arithmetic goes through the generic `compiler_builtins` routine (about 37 instructions); a 25-instruction branchless replacement (`6-16-crypto-eval/schnorr-common/lmul.rs`) cut 21–24 % of the instructions in k256, curve25519-dalek and libsecp256k1 in the evaluation. Not now, because it replaces a global symbol for the whole firmware, depends on symbol-override behaviour that a toolchain update could change, and brings `unsafe` assembly that Miri cannot run. Record in deferred-work: revisit if D7's hardware numbers show the CPU time binding (for example the BLS RP2040 profiles), then as an opt-in feature of the node firmware only, tested on QEMU against all three backends and with a multiply test set.
  3. **The workspace moves to `sha2` 0.11 now** (Project Lead). The only direct user is chain-types' `calculate_hash` (`src/hash.rs:3-21`, `Cargo.toml:29`, used by every other crate); the Schnorr backend hashes with `k256::sha2` (0.11). After the move a Schnorr build links one `sha2`. **BLS builds keep `sha2` 0.10 beside it:** zkcrypto `bls12_381` 0.9.2's hash-to-curve is bound to `digest` 0.10 (its `Cargo.toml`, `[dependencies.digest] version = "0.10"`), so the BLS backend takes `sha2` 0.10 for `ExpandMsgXmd<Sha256>`; flash is not binding on the BLS profiles (800 KB code region). `hash.rs`'s known-answer tests stay as they are (SHA-256 is unchanged; only the API's output type moves to `hybrid-array`). AC6 reports the Schnorr build's flash before and after.

- **D9–D13 — moved to Story 6.17 (BLS on the chain), ratified (Project Lead, 2026-11-16): derived wire layouts (D9), the `signature_scheme` chain parameter ID 33 (D10), the UTXO address stays the key (D11), BLS RP2040 profiles (D12), the three-backend test matrix (D13). Proposed DEC-251..255; their text is in `6-17-…md`.**

### Phases and merge order (second validation, 2026-11-16)

Built and merged in phases, each a gate, as stacked PRs (each repo's CI checks out its siblings at `main`; retarget each upper PR after its base merges):
1. **crypto-lib** (Tasks 3, 4; AC1–AC4; D8.1), all three backends, plus the `test_crypto` link proofs per scheme. This is what Story 6.6 needs.
2. **chain-types:** features (BLS refused), `sha2` 0.11, the PoP builder.
3. **configuration + config-encoder, storage, vote, mempool:** features, fixtures, storage scripts.
4. **blockchain:** features, `NoCrypto`, the Tier 1 PoP, the hand-made PoP helpers; radio-lib needs nothing here.
5. **Local work without a repo or commits:** the node's features, the probe and `footprint.py` for `schnorr`, the D7 timing binary.
6. **KB PRs:** Task 1 before phase 1, Task 8 at the end.

Story 6.17 (BLS on the chain) follows after these merges.

## Tasks / Subtasks

- [x] **Task 1: KB ratification change (D1–D8 are ratified; D9–D13 belong to Story 6.17)** — `moonblokz-info`, own branch and PR (`kb/story-6-16-ratification`).
  - [x] 1.1 Decision register: DEC-235, DEC-244..250 (D2–D8, including D8.2's deferred `lmul` override; D9–D13 are Story 6.17's); DEC-194 (encoding, built here, owner 6.16), DEC-180 (superseded once D7 measures; until then marked "malachite, with allocator; not the node build"), DEC-141 (D5), O-022 (BLS Miri: moot), O-032 (acceleration: the `lmul` note); O-039 (post-quantum path) and the Ristretto255 alternative from the epics entry.
  - [x] 1.2 Crypto docs (algorithm, implementation, concept): backends, features, exact encodings (D1), aggregate (DEC-194 per D1, D2), BLS suite (D5, D6), the false "equivalent backends" claims, the "default malachite" and "the node builds malachite" claims.
  - [x] 1.3 Also system constraints §2.1 (timings: estimates until D7) and the LRU key-cache note (D5). architecture §7.2 / §12 (BLS); blockchain algorithm summary `:16`, `:19`, `:228`; risk register `:116`, `:134`, `:136`, `:291`; storage implementation `:96`; index; glossary `:37`.
  - [x] 1.4 `epics.md`: 6.16 notes (D1–D13); 6.7: signer distinctness is the caller's check (D6); 6.6 (the trait is in place; refresh), 6.7 (aggregate check per D2, BIP-340 challenge), the remaining future work: a running BLS node (AR12 bridge) and the LRU key cache; signer distinctness for 6.7 (D6).
- [x] **Task 2: Baselines and branches.** crypto-lib to `main` (fast-forward to `367c5e1`); every repo's suite once (blockchain 429). Branch `story-6-16-crypto-backends` off `main` in crypto-lib and in every touched repo. No worktree.
- [x] **Task 3: The Schnorr backend (AC1, AC3, D1, D2, D6).** Tests first: BIP-340 vectors, the PoP round trip and its refusals (another key's proof; an ordinary signature over the key bytes), the DEC-194 rejects (empty, count 0, count mismatch, negated aggregate point, `s ≥ n`, unliftable `r`), swapped key order, swapped signature order, wrong key, dropped signer. Then the module.
- [x] **Task 4: The BLS backends (AC2, AC3, D5, D6), both variants through the generic core.** Tests first, per variant: the RFC 9380 hash-to-curve vector for its signature group, PopProve / PopVerify round trip and refusals (wrong key, identity key, a signature-DST proof), the IETF draft's signature vectors where available, KeyValidate rejects (identity, non-subgroup), aggregate same-message round trip, a forged-message attempt that must fail. Measure (QEMU harness).
- [x] **Task 5: Remove and rewire (AC4, AC5, D3, D4, D6).** Including the registration PoP consumers (chain-types builder, blockchain Tier 1). Delete the old backends and dependencies; features and guards; the workspace edits in Dev Notes; `NoCrypto`; `test_crypto`.
- [x] **Task 5d: `sha2` 0.11 (D8.3).** chain-types `Cargo.toml:29` and `src/hash.rs`; the BLS backend keeps its `sha2` 0.10 for hash-to-curve; every suite green.
- [x] **Task 6: Embedded proof and footprint (AC6).** `test_crypto` links per backend without an allocator; `moonblokz-node` links; QEMU counts and painted stacks; `tools/footprint --base`; the flash headroom check.
- [x] **Task 7: Hardware measurement build (AC6, D7).** The feature-gated `test_crypto` timing binary on `embassy-rp` + `rp-usb-console`, one UF2 per scheme, and run instructions for the Project Lead (BOOTSEL / UF2, serial terminal, the `BS` command).
- [x] **Task 8: Docs, gates and KB built status (AC5, AC7).** crypto-lib README / `AGENTS.md` / crate docs; delete `docs/` (D8); workspace `AGENTS.md` Miri lines; all gates; KB built status (crypto docs, system constraints §2.1 with estimates or measured numbers); `deferred-work.md` (the LRU key cache, the `lmul` override per D8.2); `sprint-status.yaml`; draft PRs per repo.

### Review Findings

Code review 2026-11-16 (Blind Hunter, Edge Case Hunter, Acceptance Auditor; full mode). 4 decision-needed, 15 patch, 2 defer, 15 dismissed.

- [x] [Review][Decision] **Resolved (Project Lead, 2026-11-16): (a) — keep DEC-248's encoding; fix the docs to the true claim and pin the prefix case in a test (→ patch).** Schnorr PoP is separated from ordinary signatures by a message prefix only — `prove_possession` is a BIP-340 signature over `"MoonBlokz/pop" ‖ key` (45 B) under the standard `BIP0340/challenge` tag (DEC-248 as ratified), so an ordinary `sign` of those exact 45 bytes is a valid proof. README, trait doc and the Tier-1 comment claim "no ordinary signature can serve as one"; the tests only try a 32-byte message. Options: (a) keep the ratified encoding, state the true claim (no MoonBlokz-signed preimage has that form; Schnorr aggregation does not rely on PoP) and pin the prefix case in a test; (b) a dedicated challenge tag, which needs our own BIP-340 verify beside k256's.
- [x] [Review][Decision] **Resolved (Project Lead, 2026-11-16): (a) — vendor the vectors now (→ patch).** AC2: the Ethereum consensus-spec min-pk BLS tests are not vendored — one sign vector, no commit; the KB (`moonblokz-crypto-algorythm.md`) still promises the set. Options: (a) vendor sign / verify / fast-aggregate-verify vectors with source URL and commit now; (b) amend AC2 and the KB to "one Ethereum vector + the blst cross-check".
- [x] [Review][Decision] **Resolved (Project Lead, 2026-11-16): (a) — deferral to 6.17 ratified; AC6 trimmed (→ patch).** AC6: the scheme-generic footprint probe (`--scheme`, `PUBLIC_KEY_SIZE` key, `44 + MULTI_SIGNATURE_SIZE` support, per-profile caps) is deferred to 6.17 without a recorded Project Lead decision; AC6 still lists it. Options: (a) ratify the deferral and trim AC6 (6.17 AC3 carries the same text); (b) build it now (dead code until BLS builds with the chain).
- [x] [Review][Decision] **Resolved (Project Lead, 2026-11-16): (a) — fix the 11 lints in this story's PRs (→ patch).** AC5 gate: clippy `--all-targets -D warnings` fails in storage (6 lints) and mempool (5 lints), all pre-existing in untouched sources; the completion notes say "all green". Options: (a) fix the 11 lints in this story's storage / mempool PRs; (b) amend AC5 and keep the chore in deferred-work.
- [x] [Review][Patch] (D1) PoP docs state the true claim; a test pins that `sign("MoonBlokz/pop" ‖ key)` verifies as a proof [moonblokz-crypto-lib README, lib.rs trait doc, schnorr_k256_signer.rs; blockchain staged_validation.rs comment]
- [x] [Review][Patch] (D2) Vendor the Ethereum min-pk sign / verify / fast-aggregate-verify vectors with source URL and commit [moonblokz-crypto-lib/src/bls_zkcrypto_signer.rs]
- [x] [Review][Patch] (D3) Trim AC6's footprint list to the `schnorr` parts and record the ratified deferral [this story, AC6]
- [x] [Review][Patch] (D4) Fix the pre-existing clippy lints: storage (6), mempool (5) [moonblokz-storage/src/backend_memory.rs, conformance.rs; moonblokz-mempool/src/lib.rs]
- [x] [Review][Patch] Trait docs: `aggregate_signatures` expects contributions already verified and keys valid (invalid input yields an aggregate that never verifies); signer distinctness is the caller's check [moonblokz-crypto-lib/src/lib.rs:302]
- [x] [Review][Patch] BLS `aggregate_signatures` returns an `Ok` identity sum that `AggregatedSignature::new` then refuses — refuse it at aggregation [moonblokz-crypto-lib/src/bls_zkcrypto_signer.rs]
- [x] [Review][Patch] Task 4: no test that a non-subgroup (on-curve) key or signature is refused [moonblokz-crypto-lib/src/bls_zkcrypto_signer.rs]
- [x] [Review][Patch] `aggregated_signature_refuses_a_zero_count` does not isolate the count rule under BLS (the point bytes are invalid too) [moonblokz-crypto-lib/src/lib.rs:890]
- [x] [Review][Patch] `a_forged_message_does_not_verify` comment promises scalar multiples that are not tried [moonblokz-crypto-lib/src/bls_zkcrypto_signer.rs]
- [x] [Review][Patch] README / AGENTS.md wording: the pinned DEC-194 vector is a regression vector, not a known answer; "audited" overclaims `bls12_381`'s `experimental` hash-to-curve [moonblokz-crypto-lib/README.md, AGENTS.md]
- [x] [Review][Patch] `run_tests.sh` does not run the doctests [moonblokz-crypto-lib/run_tests.sh]
- [x] [Review][Patch] AC1: the negligible-probability panic of Schnorr signing is in a `//` comment, not in the rustdoc [moonblokz-crypto-lib/src/lib.rs, schnorr_k256_signer.rs:247]
- [x] [Review][Patch] Schnorr `AggregatedSignature`: literal `34` instead of `AGGREGATED_SIGNATURE_CONSTANT_SIZE`; dead `> MAX_AGGREGATED_SIGNATURE_BYTES` check in `serialize` [moonblokz-crypto-lib/src/schnorr_k256_signer.rs]
- [x] [Review][Patch] AC6: the link proof aggregates 2 signers and skips the parse / serialize items [test_crypto/src/main.rs]
- [x] [Review][Patch] `build.rs` `include_bytes!`es the node's `memory.x` even for the link-proof build [test_crypto/build.rs]
- [x] [Review][Patch] AC5: the node does not forward `block-size-2016` explicitly [moonblokz-node/Cargo.toml:42]
- [x] [Review][Patch] `stack_depth.py` memoizes cycle-truncated depths (under-report) and misses `str rX, [sp]` spills without an offset [tools/footprint/stack_depth.py]
- [x] [Review][Patch] The archived `measure-schnorr.log` lost its last line (`CHECK neg_verify_agg ok`, present in the run output) [6-16-crypto-eval/final/measure-schnorr.log]
- [x] [Review][Patch] Completion notes say "Gates (all green)" although storage / mempool clippy fail; the link-proof and vector notes follow the decisions above [this story, Completion Notes]
- [x] [Review][Defer] BLS secret scalar is not zeroized on drop [moonblokz-crypto-lib/src/bls_zkcrypto_signer.rs] — deferred, hardening (the node keeps its key for life)
- [x] [Review][Defer] Every verify re-parses and re-validates keys (40 G2 decompressions per min-sig aggregate check) [moonblokz-crypto-lib/src/*_signer.rs] — deferred, the validated-key cache (D5)

## What does not exist (do not assume it)

- **No caller of `aggregate_signatures` / `verify_aggregated_signature` in production code.** Only crypto-lib tests, `test_crypto` and the `NoCrypto` stub (`moonblokz-blockchain/src/api.rs:7979-7994`).
- **No BLS anywhere outside crypto-lib today.** chain-types refuses it by size asserts (`src/lib.rs:46-51`); no crate has a BLS feature. This story adds the features (refused by chain-types); Story 6.17 makes the chain accept them.
- **No CI in crypto-lib** (no `.github/`); its gates are the two scripts.
- **No committed `Cargo.lock` in crypto-lib** (`.gitignore`); the local one is stale.
- **No hard-coded crypto bytes in the workspace** besides crypto-lib's regression test (`lib.rs:801-855`). Every other fixture computes keys and signatures at runtime (`Crypto::new([k; 32])`), and the signature fields filled with constants in chain-types / blockchain tests only exercise layout at 64 / 32 B.
- **No allocator in any firmware build.** Malachite's KB timings needed one.

## Dev Notes

### The scheme in numbers (evaluation, QEMU instruction counts; `6-16-crypto-eval/schnorr-results-table.txt`)

| Variant | Flash | sign | verify | 40-signer aggregate verify |
|---|---|---|---|---|
| crypto-bigint 0.6 (today) | 22.6 KB | 8 133 M | 15 939 M | 643 462 M |
| k256 0.14 custom scheme, sequential aggregate | 33.9 KB | 12.1 M | 15.0 M / 10.0 KB | 980 M / 6.3 KB |
| k256 0.14 `schnorr` (BIP-340) | 40.0 KB | 12.1 M / 5.9 KB | 14.9 M / 10.0 KB | — (custom, as above) |
| zkcrypto `bls12_381` 0.9.2, min-sig | 100.5 KB | 79 M | 772 M / 22.4 KB | 3 559 M / 25.6 KB (keys decompressed per use) |

Rough RP2040 time: instructions × 1.2–3 cycles / 125–133 MHz.

### Workspace consumers (D4, AC5)

- **Forwarding crates** (each names all three Schnorr backends today; none names BLS): chain-types `Cargo.toml:16-19`, `src/lib.rs:9-25`; storage `:23-25`; configuration `:31-42`; vote `:30-32` and dev-dep `:38` (pinned crypto-bigint); mempool `:14-16`; blockchain `:41`, `:54-74` (comment `:33-40`).
- **Pinned leaves:** config-encoder `tools/config-encoder/Cargo.toml:23-25`; `test_crypto/Cargo.toml:17`; footprint probe `Cargo.toml.in:14-15`; storage examples; `moonblokz-lib` (defaults); node `Cargo.toml:40` (blockchain default) and `:42` (storage `backend-rp2040,schnorr-crypto-bigint`).
- **Not connected:** vm, radio-lib, radio-simulator, probe, telemetry, log-collector, rp-usb-console.
- **Production crypto calls** (unchanged API): `sign` (chain-types `block.rs:870`, `transaction.rs:585`, `:660`, `:663`, `chain_config.rs:361`; blockchain `api.rs:1352`), `verify_signature` (`staged_validation.rs:233`), `multi_sign` (`api.rs:3285`), `verify_multi_signature` (`api.rs:2920-2924`).
- **Size couplings** (Schnorr 64 / 32 unchanged under D1): chain-types `lib.rs:50-51`, `block.rs:75`, `transaction.rs:43`; blockchain `node_info.rs:35`, `:219` (an all-zero key means "absent": still safe, x = 0 is not on secp256k1), `approval.rs:43`; node `src/main.rs:124` (literal 32). Under BLS the all-zero "absent" key stays safe: an all-zero compressed point lacks the compression flag and fails `from_compressed`. `moonblokz-node/src/main.rs:124` is the private key, 32 B on every backend: no change.

### Pitfalls

- **Endianness:** BIP-340 is big-endian everywhere; nothing of the old little-endian convention may survive in the new module (keys, `r`, `s`, the aggregate `count`).
- **The weight reduction is `mod (n − 1)`, then `+ 1`.** `Scalar::reduce` reduces mod `n`; do it on the 256-bit integer (one conditional subtraction suffices, since a 256-bit value is below `2(n − 1)`).
- **`count == 0`** must be refused at parse or verify (today it verifies true).
- **Mutation runs:** back up and byte-compare; never trust a killed run.
- **`stack_depth.py`** under-reports k256 and C code; use the painted QEMU high-water mark.

### Divergences found (report, do not resolve silently)

- The KB (DEC-180, system constraints `:95`, crypto implementation `:424`, `:450`) says the node builds malachite; every built artifact uses crypto-bigint.
- The KB and `docs/schnorr-implementation-model.md` say the three Schnorr backends behave the same; they differ (trimming, index encoding, verify).
- DEC-194 does not specify its byte encoding (fixed here, D1).
- The BLS sizes in DEC-141 (50 B aggregate), DEC-187 / DEC-234 (97 B radio `Support`) and DEC-195 hold for `bls-min-sig`; `bls-min-pk` adds 98 B and 145 B (D5).
- **Storage scripts:** `moonblokz-storage/scripts/run_backend_matrix.sh:5`, `:8` and `scripts/check_backend_features.sh:4` (CI `.github/workflows/rust.yml:60`) name a `schnorr` feature storage does not define today and lack `block-size-2016`; fixed in Task 5 per AC5 (D4 restores `schnorr`; add `block-size-2016`).
- `moonblokz-storage-implementation.md:96` names a `schnorr` feature that no longer exists.

### Out of scope

- **BLS on the chain:** Story 6.17 (AC8 and D9–D13: derived layouts, ID 33, the encoder's schemes, BLS RP2040 profiles, the three-backend matrix outside crypto-lib).
- A running BLS chain node on hardware: the AR12 bridge (Epic 8).
- The ARMv6-M multiply override (deferred, D8.2), Ristretto255, the post-quantum path (O-039).
- Story 6.6's evidence work (it consumes AC3).

### Project Structure Notes

- **`moonblokz-crypto-lib`:** `src/lib.rs` (trait, constants, guards, tests), `src/schnorr_k256_signer.rs`, `src/bls_zkcrypto_signer.rs`, `Cargo.toml`, `run_tests.sh`, `run_miri.sh` (removed if no `unsafe`), `README.md`, `AGENTS.md`, `docs/` (deleted).
- **Touched for features:** chain-types, storage, configuration (+ config-encoder), vote, mempool, blockchain, node, test_crypto, tools/footprint, storage examples, moonblokz-lib.
- **KB** in `moonblokz-info`, own PRs (Task 1 ratification, Task 8 built status).
- **Commits:** `feat(crypto): …`, `refactor(<crate>): crypto feature …`, one behaviour per commit, a "Story 6.16 (ACn)." trailer and the Co-Authored-By line.

### References

- `_bmad-output/planning-artifacts/epics.md` Story 6.16 (`:1878-1905`, the ratified decisions and open points).
- `_bmad-output/implementation-artifacts/6-16-crypto-eval/` (the evaluation harness and results); `6-6-…md` (D1 superseded, the consumer of AC3).
- crypto-lib (`367c5e1`): `src/lib.rs` (traits `:247-379`, constants `:138-180`, guards `:94-136`, tests `:381-855`), `src/schnorr_crypto_bigint_signer.rs` (today's scheme: `:432-533`, aggregate `:622-749`), `src/bls_bls12_381_bls_signer.rs`.
- `k256-0.14.0/src/schnorr/signing.rs:85-135`, `:221-235`; `verifying.rs:70-100`.
- BIP-340 (`bips/bip-0340.mediawiki`, `test-vectors.csv`); RFC 9380; the IETF BLS signature draft (ciphersuites, KeyValidate, FastAggregateVerify, PoP).
- KB: `moonblokz-crypto-algorythm.md` (`:87-124`, `:182-240`, `:242-485`, `:557-565`), `moonblokz-crypto-implementation.md` (`:130-157`, `:180-185`, `:214-257`, `:338-348`, `:358-416`, `:418-475`), `moonblokz-crypto-concept.md`, `moonblokz-decision-register.md` (DEC-141 `:142`, DEC-180 `:151`, DEC-194 `:160`, O-022 `:303`, O-032 `:313`, O-036 `:317`), `moonblokz-system-constraints.md` (`:66`, `:76-91`, `:93-109`, `:119-164`).

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (`claude-opus-5-5`), dev-story 2026-11-16.

### Debug Log References

- QEMU logs of the built trait: `6-16-crypto-eval/final/measure-{schnorr,bls-min-sig,bls-min-pk}.log` (harness `final/main.rs`, rebuild steps in `final/README.txt`).
- Footprint before / after (`main` against the story branches; one-off base run with the old feature name patched into the base probe and node).

### Completion Notes List

- **Gates (all green after the code review):** crypto-lib `run_tests.sh` (fmt; clippy `-D warnings`, llvm-cov nextest and doctests per scheme: `schnorr` 38, `bls-min-sig` 35, `bls-min-pk` 38 tests); chain-types 87 + 9; storage 23 + 7 plus `run_tests.sh` and both examples; configuration workspace (lib 67 + 1, encoder 24); vote 58; mempool 33; blockchain `cargo test --lib` **430** (429 + the PoP refusal test); clippy `--all-targets -D warnings` and `cargo fmt --check` in every repo (storage and mempool after fixing their pre-existing lints, review D4); Miri `init_`: blockchain 6, mempool 2, vote 2; `moonblokz-node` builds for thumbv6m.
- **No fixture re-derivation was needed** in any repo: no test pins a value derived from a signature.
- **AC6 no allocator:** `test_crypto` links per scheme with every trait item — 40 signers, the 40-signer aggregate with its keys, the PoP, and every parse / serialize item — no `__rust_alloc` / `__rdl_` symbols; text 43 280 / 101 276 / 103 348 B.
- **AC6 QEMU (built trait):** `schnorr` sign 12.1 M / 5.9 KB, verify 15.9 M / 10.1 KB, decompress 1.0 M, aggregate-40 1.5 M, verify-aggregate-40 1.02 G / 6.1 KB; `bls-min-sig` sign 79 M / 14.5 KB, verify 772 M / 22.5 KB, verify-aggregate-40 3.56 G / 26.0 KB; `bls-min-pk` sign 299 M / 41.3 KB, verify 895 M / 33.6 KB, aggregate-40 2.86 G / 22.7 KB, verify-aggregate-40 1.93 G / 35.6 KB. All positive and negative checks pass. The min-pk stacks (33–41 KB) are input for Story 6.17's per-profile Core 1.
- **AC6 stack gate — failed, resolved by the Project Lead:** the measured roots with k256 are `receive_block` 18 612 B, `initialize_from_storage` 22 364 B, `process_genesis` 25 692 B, `receive_support` 10 724 B, `on_tick` 1 008 B (before: 12 176 / 15 976 / 19 320 / 4 184 / 1 008). The k256 verify chain is ~10.2 KB (`verify_raw`'s inlined wNAF tables, not reducible on our side). 1.25 × 25 692 = 32 115 B > 24 576 B. Project Lead (2026-11-16): **Core 1 → 32 KB** (DEC-137 amended); the single-verify fallback was not taken. `CORE1_STACK` is 32 KB in the node (uncommitted, no repo); KB §3.2 Schnorr margin ~19 → ~11 KB.
- **Footprint:** flash (estimated node) 84.1 → 93.8 KiB (+9.6), static RAM without stack 114.0 → 113.8 KiB. `tools/footprint/stack_depth.py` is replaced by the extended `stack_depth2.py` (one tool): it also resolves `blx` through literals and follows `b` / `b.w` tail calls (over-reports a tail call by the caller's frame, never under-reports); the change moved the measured roots by ~100 B. Flash headroom against `MAX_BLOCKS = 600` holds (code budget ~800 KB).
- **AC6 footprint list:** the scheme-generic probe (`PUBLIC_KEY_SIZE` key, `44 + MULTI_SIGNATURE_SIZE` support, `--scheme`, per-profile caps) moved to Story 6.17 AC3 (Project Lead, code review 2026-11-16): BLS cannot build with the chain until then. Only the template's feature name changed here.
- **AC6 hardware timing (D7):** `test_crypto` bin `crypto_timing` (feature `timing`; embassy-rp 0.8, executor 0.9 with `arch-cortex-m` / `executor-thread`, time 0.5, `portable-atomic`, `log`, `rp-usb-console`). `build.rs` writes the node's `memory.x` and adds `-Tlink-rp.x` for that bin; the link-proof layout is renamed `memory-link-proof.x`, because the linker resolves `memory.x` from the package root before `OUT_DIR`. UF2s: `test_crypto/crypto_timing-{schnorr,bls-min-sig,bls-min-pk}.uf2` (`.boot2` at 0x10000000, vectors at 0x10000100). The binary measures everything first (USB idle), then logs `"<scheme> <op> <µs>"` lines every 10 s, paced 100 ms. **Run (Project Lead):** hold BOOTSEL, plug in USB-C, copy a UF2 to the `RPI-RP2` drive; open the serial port (e.g. `screen /dev/tty.usbmodem* 115200`); wait about 5 s plus the run (BLS: up to a few minutes) and read the lines; send `/BS` + Enter to reboot into BOOTSEL for the next UF2. Rebuild: `cd test_crypto && cargo build --release --no-default-features --features <scheme>,timing --bin crypto_timing && elf2uf2-rs target/thumbv6m-none-eabi/release/crypto_timing crypto_timing-<scheme>.uf2`. The numbers replace DEC-180 in the KB (DEC-249).
- **Vectors:** the Ethereum consensus-spec BLS tests are vendored (`src/bls_eth_vectors.rs`, `ethereum/bls12-381-tests` v0.1.2, commit `89ff3a8`): every `sign`, `verify` and `fast_aggregate_verify` case under `bls-min-pk`, and the G1 / G2 `deserialization` cases under both variants, whose not-in-subgroup points are asserted on-curve (the subgroup check). Plus the pinned `blst` cross-check (scratch tool, not committed) and RFC 9380 J.9.1 / J.10.1.
- **Cargo.lock:** `crypto-bigint` remains in lock files as a transitive dependency of `k256` / `elliptic-curve`; the removed backend's own use is gone.
- **BLS aggregate count is big-endian**, as the Schnorr one (code and KB; the algorithm doc's stale "not fixed" line corrected in the built-status commit).
- **Pre-existing, not touched:** `moonblokz-lib` does not build (storage API rename); five operating-model built-check findings owned by 6.4 / 6.5 / unowned. The storage / mempool clippy lints were fixed in review (D4).

### File List

- `moonblokz-crypto-lib`: `Cargo.toml`, `src/lib.rs`, `src/schnorr_k256_signer.rs` (new), `src/bls_zkcrypto_signer.rs` (new), the four old backend modules (deleted), `run_tests.sh`, `run_miri.sh` (deleted), `README.md`, `AGENTS.md`, `docs/` (23 files, deleted).
- `moonblokz-chain-types`: `Cargo.toml` (`sha2` 0.11; `src/hash.rs` needed no change), `src/lib.rs`, `src/transaction.rs` (`Registration::new_signed`).
- `moonblokz-storage`: `Cargo.toml`, `README.md`, `scripts/run_backend_matrix.sh`, `scripts/check_backend_features.sh`, `examples/moonblokz-storage-std-example/Cargo.toml`, `examples/moonblokz-storage-embedded-example/Cargo.toml`.
- `moonblokz-configuration`: `Cargo.toml`, `tools/config-encoder/Cargo.toml`.
- `moonblokz-vote`: `Cargo.toml`, `src/lib.rs` (comments).
- `moonblokz-mempool`: `Cargo.toml`.
- `moonblokz-blockchain`: `Cargo.toml`, `src/api.rs` (`NoCrypto`, PoP helpers), `src/staged_validation.rs` (Tier 1 `verify_possession`, new test).
- `moonblokz-info` (two branches): ratification (`20df645`, `864ad47`), built status (`4d6234b`).
- Local, no repo / no commits: `moonblokz-node/Cargo.toml`, `moonblokz-node/src/main.rs` (`CORE1_STACK` 32 KB); `test_crypto/Cargo.toml`, `build.rs`, `memory-link-proof.x` (renamed from `memory.x`), `src/main.rs`, `src/bin/crypto_timing.rs` (new), three UF2s; `tools/footprint/probe/Cargo.toml.in`, `tools/footprint/stack_depth.py`; workspace `AGENTS.md`.
- BMAD: this story, `sprint-status.yaml`, `deferred-work.md`, `planning-artifacts/epics.md` (6.16, 6.6, 6.7 notes), `6-16-crypto-eval/final/`.

## Change Log

- 2026-11-16: Code review (Blind Hunter, Edge Case Hunter, Acceptance Auditor): 4 decisions (Project Lead: keep DEC-248's Schnorr PoP with precise docs; vendor the Ethereum vectors; the scheme-generic probe moved to 6.17; fix the storage / mempool lints), 19 patches applied, 2 deferred, 15 dismissed → done.
- 2026-11-16: dev-story complete → review. Backends, PoP, feature forwarding, `sha2` 0.11, docs, embedded proof, QEMU measurements and the D7 timing build delivered. The stack gate failed (peak 25.1 KB against 24 KB); the Project Lead raised Core 1 to 32 KB (DEC-137 amended). The scheme-generic footprint probe is deferred to 6.17.

- 2026-11-16: The Project Lead accepted the corrected D10 note and chose to split the story: **BLS on the chain (AC8, D9–D13, Tasks 5b / 5c, the per-backend KB size list) moved to Story 6.17**; this story keeps the crypto backends (all three), the PoP API and its chain consumers, the feature forwarding (chain-types refusing the BLS variants until 6.17), `sha2` 0.11, the `docs/` deletion, the D7 hardware timing and the `schnorr` footprint.
- 2026-11-16: Second fresh-context validation of the added parts (1 blocker, 8 major, 12 minor; about 60 citations checked). Applied: **B1** the D10 note corrected (ID 33 is checked in `accept_content`; a foreign-scheme block fails to frame at Tier 1, which is not reordered; the explicit refusal is reachable at genesis and in the encoder; Project Lead to confirm the wording); **majors:** ID 33 specifics (absent-entry check, equality arm, `SIGNATURE_SCHEME` from the crypto crate, every `BuildLimits` literal, spec §6 / §4.5); the encoder forwards the three schemes; the PoP consumers (no assert in `new_signed`, the two hand-made proofs in blockchain helpers); the stack gate aligned with DEC-137 (Core-1 ≥ 1.25 × deepest root, per scheme); the probe and `footprint.py` made executable per scheme; the timing binary's BOOT2 layout and `-Tlink-rp.x`, `elf2uf2-rs`, `/BS`; Task 1 covers D1–D13; the optimized package list for debug runs and the dev-dependency rules; **minors** (16 balance entries under min-sig, citations, stale text, storage scripts with `block-size-2016`, the private `bls` helper feature, a grep recipe for size-pinned tests, the zero-key note, the test count, the `blst` cross-check tool, signer distinctness in Task 1.4) and the phase / merge order.
- 2026-11-16: D8 ratified: `docs/` deleted (1); the `__aeabi_lmul` override deferred to deferred-work with its revisit condition (2); the workspace moves to `sha2` 0.11 in this story (3), BLS builds keeping `sha2` 0.10 for zkcrypto's hash-to-curve. All 6.16 decisions are settled.
- 2026-11-16: D7 ratified with the Project Lead's hardware: UF2 flashing and USB serial output through the workspace's `rp-usb-console` crate instead of `probe-rs` / RTT (no debug probe); all three schemes are timed.
- 2026-11-16: D13 ratified as option (a): three-backend test matrix as gates, size-generic fixtures, `opt-level = 3` for the crypto crates in the dev profile.
- 2026-11-16: D12 ratified as option (b): BLS RP2040 profiles are built and measured here (node scheme features, per-scheme Core-1 stack, a fitted `MAX_NODES` per BLS variant, footprint per profile, BLS crypto timings in the D7 hardware run); a running BLS node waits for the AR12 bridge.
- 2026-11-16: D11 ratified as option (a): the UTXO address stays the raw key. The security argument for hash addresses (post-quantum hiding of unspent keys) is recorded as considered; how and whether to handle it is left for later.
- 2026-11-16: D10 ratified as option (a): configuration ID 33 `signature_scheme`, checked against `BuildLimits::signature_scheme` at acceptance, read before the configuration block's signature is verified.
- 2026-11-16: D9 ratified as option (a): layouts derived from the crypto constants, exact sizes per backend.
- 2026-11-16: The Project Lead brought BLS on the chain into this story. AC8 (sizes per backend, the chain-types / blockchain / configuration sites, size-generic tests, RAM and stack) and D9–D13 (derived layouts, `signature_scheme` chain parameter ID 33, the UTXO address stays the key, the RP2040 question (D12, later ratified as option (b): BLS RP2040 profiles), the three-backend test matrix with optimized crypto in debug) are added from an impact inventory; the "chain-types refuses BLS" text goes.
- 2026-11-16: D6 ratified as option (b) at the Project Lead's request: `prove_possession` / `verify_possession` are built now for Schnorr (a BIP-340 signature over `"MoonBlokz/pop" ‖ key`) and both BLS variants (the IETF `PopProve` / `PopVerify` DSTs); the chain's registration builder and Tier 1 check switch to them, so the API has callers. AC3, AC5 and the KB list follow.
- 2026-11-16: D5 changed by the Project Lead from min-sig to **both** variants: `bls-min-sig` and `bls-min-pk` as build choices sharing one generic core (only groups, DST and sizes differ). D4's features become `schnorr` / `bls-min-sig` / `bls-min-pk`; AC2, AC4, AC5 and AC6 follow; per-variant vectors (RFC 9380 J.9.1 + pinned cross-checked vectors; J.10.1 + Ethereum consensus tests) and measurements.
- 2026-11-16: D5 ratified as option (b), min-sig (48 B signatures, 96 B keys), against the create-story's min-pk recommendation: key RAM can be relieved later by an LRU public-key cache, wire sizes cannot. The crate's BLS sizes and the KB's BLS figures stay; vectors become RFC 9380 J.9.1 plus pinned, once cross-checked signature vectors.
- 2026-11-16: D4 ratified as option (a′) at the Project Lead's request: the Schnorr / BLS switch stays selectable through the whole stack, with feature names that do not name the implementation (`schnorr`, default, and `bls`); chain-types refuses `bls` with a clear message until the BLS chain layout exists. AC4, AC5 and the dependency note follow; storage's `schnorr` scripts become valid again.
- 2026-11-16: D3 ratified as option (a): the crypto-bigint backend is removed; the BIP-340 vectors replace its regression vector.
- 2026-11-16: D2 ratified as option (a): one sequential aggregate check (about 6 KB stack); the single-verify fallback stays a separate decision, taken only if AC6's measured root stacks exceed the budget.
- 2026-11-16: D1 ratified as option (a): BIP-340 through `k256::schnorr` (adds the `schnorr` feature to the ratified `arithmetic`), the DEC-194 aggregate on big-endian, fixed-width encodings with a full point check.
- 2026-11-16: Checklist validation by a fresh-context validator (1 blocker, 5 major, 9 minor; about 45 citations checked, 6 wrong). Applied:
  - **B1:** the footprint comparison breaks across the change (the probe template and the copied node name `schnorr-crypto-bigint`) and `stack_depth.py` under-reports k256: AC6 makes them backend-neutral, requires measured root stacks with a pass criterion of 24 576 B, and names the fallback;
  - **majors:** the root stack estimates (up to about 23 KB) in AC6 and D2; `k` for the signer count and `q` for the group order; BIP-340 vectors through the trait (0, 15–18 signed; 0–18 verified, parse failure = invalid) transcribed from k256's tests; byte-only type representations; the RP2040 measurement build (BOOT2, TIMER, RTT, release);
  - **minors:** delivery for non-repos; the archived harness's rebuild steps; the `sha2` layout; the weight-reduction helper and its boundary tests; `AggregatedSignature::new` prefix parse with `count == 0` refused; corrected figures (crypto-bigint aggregate 1.3–4.3 h, BLS verify stack 22.4 KB, 23 docs files, `G2Prepared` at `:660`, the unisolated 6 KB); `Signature::new` validation via k256 (also `r = 0`, `s = 0`); D1 amends the ratified feature list and chooses big-endian; BLS private-key encoding and vector sources; the full feature `default` lines; the storage scripts fixed definitively; vote / mempool Miri and per-backend clippy / fmt gates; fixture-only test changes; DEC-187 / DEC-234 / DEC-195 BLS sizes; signer distinctness for 6.7.
- 2026-11-16: Story created (create-story). D1–D8 proposed for Project Lead ratification (proposed DEC-235, DEC-244..250); status → ready-for-dev. Research covered:
  - crypto-lib's exact scheme (little-endian, trimmed hash inputs, x-only verification, an empty aggregate that verifies, and the malachite / num-bigint-dig verify divergence);
  - every workspace consumer and feature edge (no production aggregate caller; chain-types refuses BLS by size asserts);
  - new measurements: `k256::schnorr` (BIP-340) links without an allocator (40.0 KB flash, sign 12.1 M, verify 14.9 M instructions); the sequential aggregate check is 980 M at 6.3 KB stack.

  Ultimate context engine analysis completed - comprehensive developer guide created.
