#![no_std]
#![no_main]
use panic_halt as _;
mod imp {
    use bls12_381 as bls;
    use bls12_381::hash_to_curve::{ExpandMsgXmd, HashToCurve};
    fn hash_g1(msg: &[u8]) -> bls::G1Projective {
        <bls::G1Projective as HashToCurve<ExpandMsgXmd<sha2::Sha256>>>::hash_to_curve([msg], DST)
    }
    fn g1_id() -> bls::G1Projective { bls::G1Projective::identity() }
    fn g2_id() -> bls::G2Projective { bls::G2Projective::identity() }
    #[allow(dead_code)]
    fn gt_id() -> bls::Gt { bls::Gt::identity() }
    include!("../../common/zkfamily.rs");
}
include!("../../common/harness.rs");
