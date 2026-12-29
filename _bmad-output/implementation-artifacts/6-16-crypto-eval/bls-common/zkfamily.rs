// Shared min-sig BLS (sig in G1, pk in G2) over a zkcrypto-API crate aliased as `bls`.
// Expects `hash_g1(msg) -> bls::G1Projective` defined by the includer.
use bls::{G1Affine, G1Projective, G2Affine, G2Projective, Scalar};
pub const DST: &[u8] = b"BLS_SIG_BLS12381G1_XMD:SHA-256_SSWU_RO_POP_";
pub type Sk = Scalar;

pub fn keygen(seed: &[u8; 32]) -> (Sk, [u8; 96]) {
    let mut wide = [0u8; 64];
    wide[..32].copy_from_slice(seed);
    let sk = Scalar::from_bytes_wide(&wide);
    let pk = G2Affine::from(G2Affine::generator() * sk);
    (sk, pk.to_compressed())
}
pub fn sign(sk: &Sk, msg: &[u8]) -> [u8; 48] {
    G1Affine::from(hash_g1(msg) * sk).to_compressed()
}
pub fn sig_deser(sig: &[u8; 48]) -> bool {
    bool::from(G1Affine::from_compressed(sig).is_some())
}
pub fn pk_deser(pk: &[u8; 96]) -> bool {
    let p = G2Affine::from_compressed(pk);
    bool::from(p.is_some()) && !bool::from(p.unwrap().is_identity())
}
fn core_verify(pk: &G2Affine, msg: &[u8], sig: &G1Affine) -> bool {
    let h = G1Affine::from(hash_g1(msg));
    pairing_check(sig, &h, pk)
}
pub fn verify(pk: &[u8; 96], msg: &[u8], sig: &[u8; 48]) -> bool {
    let pk = G2Affine::from_compressed(pk);
    let sig = G1Affine::from_compressed(sig);
    if !bool::from(pk.is_some() & sig.is_some()) {
        return false;
    }
    let pk = pk.unwrap();
    if bool::from(pk.is_identity()) {
        return false;
    }
    core_verify(&pk, msg, &sig.unwrap())
}
pub fn aggregate(sigs: &[[u8; 48]]) -> Option<[u8; 48]> {
    let mut acc = g1_id();
    for s in sigs {
        let p = G1Affine::from_compressed(s);
        if !bool::from(p.is_some()) {
            return None;
        }
        acc += p.unwrap();
    }
    Some(G1Affine::from(acc).to_compressed())
}
pub fn verify_agg(pks: &[[u8; 96]], msg: &[u8], agg: &[u8; 48]) -> bool {
    let mut acc = g2_id();
    for k in pks {
        let p = G2Affine::from_compressed(k);
        if !bool::from(p.is_some()) {
            return false;
        }
        let p = p.unwrap();
        if bool::from(p.is_identity()) {
            return false;
        }
        acc += p;
    }
    let sig = G1Affine::from_compressed(agg);
    if !bool::from(sig.is_some()) {
        return false;
    }
    core_verify(&G2Affine::from(acc), msg, &sig.unwrap())
}

// e(sig, g2) == e(H(m), pk)
#[cfg(not(feature = "mml"))]
fn pairing_check(sig: &G1Affine, h: &G1Affine, pk: &G2Affine) -> bool {
    bls::pairing(sig, &G2Affine::generator()) == bls::pairing(h, pk)
}
#[cfg(feature = "mml")]
fn pairing_check(sig: &G1Affine, h: &G1Affine, pk: &G2Affine) -> bool {
    use bls::{G2Prepared, multi_miller_loop};
    let ng2 = G2Prepared::from(-G2Affine::generator());
    let pkp = G2Prepared::from(*pk);
    multi_miller_loop(&[(sig, &ng2), (h, &pkp)]).final_exponentiation() == gt_id()
}
