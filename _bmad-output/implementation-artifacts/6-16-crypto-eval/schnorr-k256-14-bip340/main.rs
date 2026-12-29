#![no_std]
#![no_main]
use core::hint::black_box;
use cortex_m_rt::entry;
#[path = "../../common/harness.rs"]
mod harness;
use harness::*;
use k256::schnorr::{Signature, SigningKey, VerifyingKey};
use k256::FieldBytes;

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { loop {} }

#[inline(never)]
fn op_keygen(sk: [u8; 32]) -> SigningKey { SigningKey::from_bytes(&FieldBytes::from(sk)).unwrap() }
#[inline(never)]
fn op_sign(k: &SigningKey, m: &[u8]) -> [u8; 64] { k.sign_raw(m, &[0u8; 32]).unwrap().to_bytes() }
#[inline(never)]
fn op_decompress(x: &[u8; 32]) -> Option<VerifyingKey> { VerifyingKey::from_bytes(&FieldBytes::from(*x)).ok() }
#[inline(never)]
fn op_verify(vk: &VerifyingKey, m: &[u8], sig: &[u8; 64]) -> bool {
    match Signature::try_from(&sig[..]) { Ok(s) => vk.verify_raw(m, &s).is_ok(), Err(_) => false }
}

#[entry]
fn main() -> ! {
    init();
    #[cfg(feature = "bench")]
    hprintln!("CAL ticks_for_2M_insns={}", calibrate(1_000_000));
    let msg = black_box(MSG);
    let sk = measure("keygen", || op_keygen(black_box(secret(0))));
    let sig = measure("sign", || op_sign(&sk, msg));
    let pkb: [u8; 32] = sk.verifying_key().to_bytes().into();
    let vk = measure("decompress", || op_decompress(black_box(&pkb))).unwrap();
    let ok = measure("verify", || op_verify(&vk, msg, black_box(&sig)));
    assert!(ok);
    let mut bad = sig; bad[5] ^= 1;
    assert!(!op_verify(&vk, msg, &bad));
    #[cfg(feature = "bench")]
    hprintln!("DONE");
    done()
}
