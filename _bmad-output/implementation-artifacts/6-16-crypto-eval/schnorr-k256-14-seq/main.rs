#![no_std]
#![no_main]
use core::hint::black_box;
use cortex_m_rt::entry;
#[path = "../../common/harness.rs"]
mod harness;
#[cfg(feature = "lmul")]
#[path = "../../common/lmul.rs"]
mod lmul;
use harness::*;
use k256::elliptic_curve::{
    group::Group,
    ops::{LinearCombination, Reduce},
    point::{AffineCoordinates, DecompressPoint},
    subtle::{Choice, ConditionallySelectable},
    PrimeField,
};
use k256::{AffinePoint, FieldBytes, ProjectivePoint, Scalar};

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { loop {} }

#[cfg(feature = "chunk1")]
const CHUNK: usize = 1;
#[cfg(feature = "chunk8")]
const CHUNK: usize = 8;
#[cfg(not(any(feature = "chunk1", feature = "chunk8")))]
const CHUNK: usize = 4;

fn reduce(b: [u8; 32]) -> Scalar { <Scalar as Reduce<FieldBytes>>::reduce(&FieldBytes::from(b)) }
fn scalar(b: &[u8]) -> Option<Scalar> { Scalar::from_repr(FieldBytes::from(<[u8; 32]>::try_from(b).unwrap())).into() }

pub struct Signer { sk: Scalar, sk_bytes: [u8; 32], pk: [u8; 32] }

#[inline(never)]
fn op_keygen(sk_bytes: [u8; 32]) -> Signer {
    let sk = scalar(&sk_bytes).unwrap();
    assert!(!bool::from(sk.is_zero()));
    let p = ProjectivePoint::mul_by_generator(&sk).to_affine();
    let sk = Scalar::conditional_select(&sk, &-sk, p.y_is_odd());
    Signer { sk, sk_bytes, pk: p.x().into() }
}

#[inline(never)]
fn op_sign(s: &Signer, m: &[u8]) -> [u8; 64] {
    let mut ctr = 0u32;
    let k0 = loop {
        let k = reduce(tagged_hash(b"nonce", &s.sk_bytes, m, &ctr.to_le_bytes()));
        if !bool::from(k.is_zero()) { break k; }
        ctr += 1;
    };
    let r = ProjectivePoint::mul_by_generator(&k0).to_affine();
    let k = Scalar::conditional_select(&k0, &-k0, r.y_is_odd());
    let rx: [u8; 32] = r.x().into();
    let e = reduce(tagged_hash(b"challenge", &rx, &s.pk, m));
    let sig_s = k + e * s.sk;
    let mut out = [0u8; 64];
    out[..32].copy_from_slice(&rx);
    let sb: [u8; 32] = sig_s.to_bytes().into();
    out[32..].copy_from_slice(&sb);
    out
}

#[inline(never)]
fn op_decompress(x: &[u8; 32]) -> Option<AffinePoint> {
    Option::from(AffinePoint::decompress(&FieldBytes::from(*x), Choice::from(0)))
}

#[inline(never)]
fn op_verify(pk: &AffinePoint, pkb: &[u8; 32], m: &[u8], sig: &[u8; 64]) -> bool {
    let rx: [u8; 32] = sig[..32].try_into().unwrap();
    let Some(s) = scalar(&sig[32..]) else { return false };
    let e = reduce(tagged_hash(b"challenge", &rx, pkb, m));
    #[cfg(feature = "ctime")]
    let r = ProjectivePoint::lincomb(&[(ProjectivePoint::GENERATOR, s), (ProjectivePoint::from(*pk), -e)]);
    #[cfg(not(feature = "ctime"))]
    let r = {
        use k256::elliptic_curve::ops::MulByGeneratorVartime;
        ProjectivePoint::mul_by_generator_and_mul_add_vartime(&s, &-e, &ProjectivePoint::from(*pk))
    };
    if bool::from(r.is_identity()) { return false; }
    let r = r.to_affine();
    let x: [u8; 32] = r.x().into();
    x == rx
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
    (rs, s.to_bytes().into())
}

#[inline(never)]
fn op_aggverify(pks: &[AffinePoint; N_AGG], pkb: &[[u8; 32]; N_AGG], rs: &[[u8; 32]; N_AGG], s: &[u8; 32], m: &[u8]) -> bool {
    let Some(s) = scalar(s) else { return false };
    let seed = agg_seed(rs, pkb, m);
    let mut acc = ProjectivePoint::IDENTITY;
    let mut c = 0;
    while c < N_AGG {
        let mut terms = [(ProjectivePoint::IDENTITY, Scalar::ZERO); 2 * CHUNK];
        for j in 0..CHUNK {
            let i = c + j;
            let Some(r) = op_decompress(&rs[i]) else { return false };
            let w = weight(&seed, i);
            let e = reduce(tagged_hash(b"challenge", &rs[i], &pkb[i], m));
            terms[2 * j] = (ProjectivePoint::from(r), w);
            terms[2 * j + 1] = (ProjectivePoint::from(pks[i]), w * e);
        }
        #[cfg(feature = "seq")]
        { for t in terms.iter() { acc += t.0 * t.1; } }
        #[cfg(all(not(feature = "seq"), feature = "ctime"))]
        { acc += ProjectivePoint::lincomb(&terms); }
        #[cfg(all(not(feature = "seq"), not(feature = "ctime")))]
        { acc += ProjectivePoint::lincomb_vartime(&terms); }
        c += CHUNK;
    }
    (acc - ProjectivePoint::mul_by_generator(&s)).is_identity().into()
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
    let mut pkb = [[0u8; 32]; N_AGG];
    let mut sigs = [[0u8; 64]; N_AGG];
    for i in 0..N_AGG {
        let s = op_keygen(black_box(secret(i)));
        sigs[i] = op_sign(&s, msg);
        pkb[i] = s.pk;
    }
    let pks: [AffinePoint; N_AGG] = core::array::from_fn(|i| op_decompress(&pkb[i]).unwrap());
    let (rs, s) = measure("aggregate40", || op_aggregate(black_box(&sigs), &pkb, msg));
    let ok = measure("aggverify40", || op_aggverify(&pks, &pkb, black_box(&rs), &s, msg));
    assert!(ok);
    #[cfg(feature = "bench")]
    hprintln!("DONE");
    done()
}
