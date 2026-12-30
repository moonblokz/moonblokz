#![no_std]
#![no_main]
//! Same workload as k256-14, on curve25519-dalek 4.x (Edwards25519).
//! Signature = (R compressed Edwards-y 32 B, s 32 B LE); s·B = R + e·P.
//! Hashing/nonce/weights identical to k256-14 (tagged SHA-256, 32 B reduced mod l).
//! verify: cofactorless (compare encodings, like RFC 8032 / ed25519-dalek verify).
//! verify8 (extra op): cofactored [8](sB - eP - R) == O, needs R decompress.
//! aggverify40: cofactored: [8](Σw·R + Σw·e·P - s·B) == O.
use core::hint::black_box;
use cortex_m_rt::entry;
#[path = "../../common/harness.rs"]
mod harness;
#[cfg(feature = "lmul")]
#[path = "../../common/lmul.rs"]
mod lmul;
use curve25519_dalek::{edwards::CompressedEdwardsY, traits::IsIdentity, EdwardsPoint, Scalar};
use harness::*;

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { loop {} }

#[cfg(feature = "chunk1")]
const CHUNK: usize = 1;
#[cfg(feature = "chunk8")]
const CHUNK: usize = 8;
#[cfg(not(any(feature = "chunk1", feature = "chunk8")))]
const CHUNK: usize = 4;

fn reduce(b: [u8; 32]) -> Scalar { Scalar::from_bytes_mod_order(b) }
fn scalar(b: &[u8]) -> Option<Scalar> { Scalar::from_canonical_bytes(<[u8; 32]>::try_from(b).unwrap()).into() }

pub struct Signer { sk: Scalar, sk_bytes: [u8; 32], pk: [u8; 32] }

#[inline(never)]
fn op_keygen(sk_bytes: [u8; 32]) -> Signer {
    let sk = reduce(sk_bytes);
    assert!(sk != Scalar::ZERO);
    let p = EdwardsPoint::mul_base(&sk);
    Signer { sk, sk_bytes, pk: p.compress().to_bytes() }
}

#[inline(never)]
fn op_sign(s: &Signer, m: &[u8]) -> [u8; 64] {
    let mut ctr = 0u32;
    let k = loop {
        let k = reduce(tagged_hash(b"nonce", &s.sk_bytes, m, &ctr.to_le_bytes()));
        if k != Scalar::ZERO { break k; }
        ctr += 1;
    };
    let rb = EdwardsPoint::mul_base(&k).compress().to_bytes();
    let e = reduce(tagged_hash(b"challenge", &rb, &s.pk, m));
    let sig_s = k + e * s.sk;
    let mut out = [0u8; 64];
    out[..32].copy_from_slice(&rb);
    out[32..].copy_from_slice(sig_s.as_bytes());
    out
}

#[inline(never)]
fn op_decompress(x: &[u8; 32]) -> Option<EdwardsPoint> { CompressedEdwardsY(*x).decompress() }

#[inline(never)]
fn op_verify(pk: &EdwardsPoint, pkb: &[u8; 32], m: &[u8], sig: &[u8; 64]) -> bool {
    let rx: [u8; 32] = sig[..32].try_into().unwrap();
    let Some(s) = scalar(&sig[32..]) else { return false };
    let e = reduce(tagged_hash(b"challenge", &rx, pkb, m));
    let r = EdwardsPoint::vartime_double_scalar_mul_basepoint(&-e, pk, &s);
    r.compress().to_bytes() == rx
}

#[inline(never)]
fn op_verify8(pk: &EdwardsPoint, pkb: &[u8; 32], m: &[u8], sig: &[u8; 64]) -> bool {
    let rx: [u8; 32] = sig[..32].try_into().unwrap();
    let Some(s) = scalar(&sig[32..]) else { return false };
    let Some(r) = op_decompress(&rx) else { return false };
    let e = reduce(tagged_hash(b"challenge", &rx, pkb, m));
    let d = EdwardsPoint::vartime_double_scalar_mul_basepoint(&-e, pk, &s) - r;
    d.mul_by_cofactor().is_identity()
}

fn agg_seed(rs: &[[u8; 32]; N_AGG], pks: &[[u8; 32]; N_AGG], m: &[u8]) -> [u8; 32] {
    use sha2::{Digest, Sha256};
    let mut h = Sha256::new();
    h.update(b"aggregate");
    for r in rs { h.update(r); }
    for p in pks { h.update(p); }
    h.update(m);
    h.finalize().into()
}
fn weight(seed: &[u8; 32], i: usize) -> Scalar { reduce(tagged_hash(b"rand", seed, &(i as u32).to_le_bytes(), &[])) }

#[inline(never)]
fn op_aggregate(sigs: &[[u8; 64]; N_AGG], pks: &[[u8; 32]; N_AGG], m: &[u8]) -> ([[u8; 32]; N_AGG], [u8; 32]) {
    let rs: [[u8; 32]; N_AGG] = core::array::from_fn(|i| sigs[i][..32].try_into().unwrap());
    let seed = agg_seed(&rs, pks, m);
    let mut s = Scalar::ZERO;
    for i in 0..N_AGG {
        s += weight(&seed, i) * scalar(&sigs[i][32..]).unwrap();
    }
    (rs, s.to_bytes())
}

/// Width-5 NAF (digits odd, |d| < 16), same algorithm as dalek's
/// pub(crate) Scalar::non_adjacent_form(5).
#[cfg(not(feature = "pairwise"))]
fn naf5(s: &Scalar) -> [i8; 256] {
    const W: usize = 5;
    let b = s.as_bytes();
    let mut x = [0u64; 5];
    for i in 0..4 { x[i] = u64::from_le_bytes(b[8 * i..8 * i + 8].try_into().unwrap()); }
    let width = 1u64 << W;
    let mask = width - 1;
    let mut naf = [0i8; 256];
    let mut pos = 0;
    let mut carry = 0u64;
    while pos < 256 {
        let (idx, bit) = (pos / 64, pos % 64);
        let buf = if bit < 64 - W { x[idx] >> bit } else { (x[idx] >> bit) | (x[idx + 1] << (64 - bit)) };
        let window = carry + (buf & mask);
        if window & 1 == 0 { pos += 1; continue; }
        if window < width / 2 { carry = 0; naf[pos] = window as i8; }
        else { carry = 1; naf[pos] = (window as i8).wrapping_sub(width as i8); }
        pos += W;
    }
    naf
}

/// Straus/wNAF-5 vartime multiscalar mul over a fixed-size array, using only
/// dalek's public API (EdwardsPoint add/sub + group::Group::double). dalek's own
/// VartimeMultiscalarMul is #[cfg(feature = "alloc")] (Vec-based).
#[cfg(not(feature = "pairwise"))]
#[inline(never)]
fn lincomb_vartime<const K: usize>(terms: &[(EdwardsPoint, Scalar); K]) -> EdwardsPoint {
    use curve25519_dalek::traits::Identity;
    use group::Group;
    let nafs: [[i8; 256]; K] = core::array::from_fn(|i| naf5(&terms[i].1));
    let tabs: [[EdwardsPoint; 8]; K] = core::array::from_fn(|i| {
        let p = terms[i].0;
        let p2 = p.double();
        let mut t = [p; 8];
        for j in 1..8 { t[j] = &t[j - 1] + &p2; }
        t
    });
    let mut top = 255;
    while top > 0 && nafs.iter().all(|n| n[top] == 0) { top -= 1; }
    let mut r = <EdwardsPoint as Identity>::identity();
    let mut i = top as isize;
    while i >= 0 {
        r = r.double();
        for k in 0..K {
            let d = nafs[k][i as usize];
            if d > 0 { r = &r + &tabs[k][(d / 2) as usize]; }
            else if d < 0 { r = &r - &tabs[k][(-d / 2) as usize]; }
        }
        i -= 1;
    }
    r
}

#[inline(never)]
fn op_aggverify(pks: &[EdwardsPoint; N_AGG], pkb: &[[u8; 32]; N_AGG], rs: &[[u8; 32]; N_AGG], s: &[u8; 32], m: &[u8]) -> bool {
    use curve25519_dalek::traits::Identity;
    let Some(s) = scalar(s) else { return false };
    let seed = agg_seed(rs, pkb, m);
    let mut acc = EdwardsPoint::identity();
    #[cfg(feature = "pairwise")]
    {
        // library-only path: one vartime_double_scalar_mul_basepoint per point (b = 0)
        let _ = CHUNK;
        for i in 0..N_AGG {
            let Some(r) = op_decompress(&rs[i]) else { return false };
            let w = weight(&seed, i);
            let e = reduce(tagged_hash(b"challenge", &rs[i], &pkb[i], m));
            acc += EdwardsPoint::vartime_double_scalar_mul_basepoint(&w, &r, &Scalar::ZERO);
            acc += EdwardsPoint::vartime_double_scalar_mul_basepoint(&(w * e), &pks[i], &Scalar::ZERO);
        }
    }
    #[cfg(not(feature = "pairwise"))]
    {
        let mut c = 0;
        while c < N_AGG {
            let mut terms = [(EdwardsPoint::identity(), Scalar::ZERO); 2 * CHUNK];
            for j in 0..CHUNK {
                let i = c + j;
                let Some(r) = op_decompress(&rs[i]) else { return false };
                let w = weight(&seed, i);
                let e = reduce(tagged_hash(b"challenge", &rs[i], &pkb[i], m));
                terms[2 * j] = (r, w);
                terms[2 * j + 1] = (pks[i], w * e);
            }
            acc += lincomb_vartime(&terms);
            c += CHUNK;
        }
    }
    (acc - EdwardsPoint::mul_base(&s)).mul_by_cofactor().is_identity()
}

#[entry]
fn main() -> ! {
    init();
    #[cfg(feature = "bench")]
    hprintln!("CAL ticks_for_2M_insns={}", calibrate(1_000_000));
    let msg = black_box(MSG);
    let s0 = measure("keygen", || op_keygen(black_box(secret(0))));
    let sig = measure("sign", || op_sign(&s0, msg));
    let pk = measure("decompress", || op_decompress(black_box(&s0.pk))).unwrap();
    let ok = measure("verify", || op_verify(&pk, &s0.pk, msg, black_box(&sig)));
    assert!(ok);
    let ok = measure("verify8", || op_verify8(&pk, &s0.pk, msg, black_box(&sig)));
    assert!(ok);
    let mut bad = sig;
    bad[40] ^= 1;
    assert!(!op_verify(&pk, &s0.pk, msg, black_box(&bad)));
    let mut pkb = [[0u8; 32]; N_AGG];
    let mut sigs = [[0u8; 64]; N_AGG];
    for i in 0..N_AGG {
        let s = op_keygen(black_box(secret(i)));
        sigs[i] = op_sign(&s, msg);
        pkb[i] = s.pk;
    }
    let pks: [EdwardsPoint; N_AGG] = core::array::from_fn(|i| op_decompress(&pkb[i]).unwrap());
    let (rs, s) = measure("aggregate40", || op_aggregate(black_box(&sigs), &pkb, msg));
    let ok = measure("aggverify40", || op_aggverify(&pks, &pkb, black_box(&rs), &s, msg));
    assert!(ok);
    let mut bad_s = s;
    bad_s[0] ^= 1;
    assert!(!op_aggverify(&pks, &pkb, &rs, black_box(&bad_s), msg));
    #[cfg(feature = "bench")]
    hprintln!("DONE");
    done()
}
