//! Story 6.16 AC6: QEMU instruction counts and painted stacks of the final
//! `moonblokz-crypto` trait, one build per scheme (`--features <scheme>,qemu`).
#![no_std]
#![no_main]

use core::hint::black_box;
use cortex_m_rt::entry;
use moonblokz_crypto::{
    Crypto, CryptoTrait, MultiSignature, PRIVATE_KEY_SIZE, PUBLIC_KEY_SIZE, PublicKey,
    MultiSignatureTrait, PublicKeyTrait,
};
use panic_halt as _;

const N: usize = 40;

#[cfg(not(feature = "qemu"))]
mod meas {
    pub fn init() {}
    pub struct M;
    #[inline(always)]
    pub fn start() -> M {
        M
    }
    #[inline(always)]
    pub fn stop(_m: M, _name: &str) {}
    pub fn check(_ok: bool, _name: &str) {}
    pub fn done() -> ! {
        loop {
            cortex_m::asm::nop();
        }
    }
}

#[cfg(feature = "qemu")]
mod meas {
    use cortex_m_semihosting::{debug, hprintln};

    static mut TICKS_PER_KINSN_X1000: u64 = 0; // ticks per 1e6 instructions

    // CMSDK APB TIMER0 on mps2-an385: 32-bit down counter at SYSCLK, no IRQ needed.
    const T0: usize = 0x4000_0000;
    fn now() -> u64 {
        let v = unsafe { core::ptr::read_volatile((T0 + 4) as *const u32) };
        (u32::MAX - v) as u64
    }

    unsafe extern "C" {
        static mut __sheap: u32;
    }
    const PAT: u32 = 0xA5C3_5A3C;

    fn sp() -> usize {
        cortex_m::register::msp::read() as usize
    }

    #[inline(never)]
    fn paint() -> usize {
        let lo = &raw mut __sheap as usize;
        let top = sp() - 64;
        let mut p = lo;
        while p < top {
            unsafe { core::ptr::write_volatile(p as *mut u32, PAT) };
            p += 4;
        }
        lo
    }
    fn low_water(lo: usize) -> usize {
        let mut p = lo;
        while unsafe { core::ptr::read_volatile(p as *const u32) } == PAT {
            p += 4;
        }
        p
    }

    pub fn init() {
        unsafe {
            core::ptr::write_volatile((T0 + 8) as *mut u32, u32::MAX);
            core::ptr::write_volatile((T0 + 4) as *mut u32, u32::MAX);
            core::ptr::write_volatile(T0 as *mut u32, 1);
        }
        // Calibrate: loop of exactly 2 instructions per iteration.
        let iters: u32 = 5_000_000;
        let t0 = now();
        unsafe {
            core::arch::asm!(
                "2:",
                "subs {0}, #1",
                "bne 2b",
                inout(reg) iters => _,
            );
        }
        let t1 = now();
        let ticks = t1 - t0;
        unsafe { TICKS_PER_KINSN_X1000 = ticks * 1_000_000 / (2 * 5_000_000u64) };
        hprintln!("calib: {} ticks for 10M insns", ticks);
    }

    pub struct M {
        t: u64,
        sp: usize,
        lo: usize,
    }
    #[inline(always)]
    pub fn start() -> M {
        let lo = paint();
        let sp = sp();
        M { t: now(), sp, lo }
    }
    #[inline(always)]
    pub fn stop(m: M, name: &str) {
        let t = now();
        let ticks = t - m.t;
        let tpm = unsafe { TICKS_PER_KINSN_X1000 };
        let insns = ticks * 1_000_000 / tpm;
        let lw = low_water(m.lo);
        hprintln!(
            "OP {:<12} insns={:>12} stack={:>6} B",
            name,
            insns,
            m.sp.saturating_sub(lw)
        );
    }
    pub fn check(ok: bool, name: &str) {
        hprintln!("CHECK {} {}", name, if ok { "ok" } else { "FAIL" });
    }
    pub fn done() -> ! {
        debug::exit(debug::EXIT_SUCCESS);
        loop {}
    }
}


#[entry]
fn main() -> ! {
    meas::init();
    let msg: &[u8] = black_box(b"MoonBlokz block hash: 0123456789");

    let m = meas::start();
    let first = Crypto::new(black_box([1u8; PRIVATE_KEY_SIZE])).ok().unwrap();
    meas::stop(m, "keygen");
    let signers: [Crypto; N] = core::array::from_fn(|i| {
        if i == 0 {
            Crypto::new([1u8; PRIVATE_KEY_SIZE]).ok().unwrap()
        } else {
            Crypto::new(black_box([i as u8 + 1; PRIVATE_KEY_SIZE])).ok().unwrap()
        }
    });
    black_box(&first);

    let m = meas::start();
    let sig = signers[0].sign(msg);
    meas::stop(m, "sign");

    let key_bytes = *signers[0].public_key().serialize();
    let m = meas::start();
    let key = PublicKey::new(black_box(&key_bytes[..]));
    meas::stop(m, "decompress");
    meas::check(key.is_ok(), "decompress");

    let m = meas::start();
    let ok = signers[0].verify_signature(msg, &sig, signers[0].public_key());
    meas::stop(m, "verify");
    meas::check(black_box(ok), "verify");

    let m = meas::start();
    let proof = signers[1].prove_possession();
    meas::stop(m, "prove_pop");

    let m = meas::start();
    let ok = signers[0].verify_possession(signers[1].public_key(), &proof);
    meas::stop(m, "verify_pop");
    meas::check(black_box(ok), "verify_pop");

    let m = meas::start();
    let first_multi = signers[0].multi_sign(msg);
    meas::stop(m, "multi_sign");
    let multi: [MultiSignature; N] = core::array::from_fn(|i| {
        if i == 0 { MultiSignature::new(first_multi.serialize()).ok().unwrap() } else { signers[i].multi_sign(msg) }
    });
    let sigs: [&MultiSignature; N] = core::array::from_fn(|i| &multi[i]);
    let kb: [&[u8; PUBLIC_KEY_SIZE]; N] = core::array::from_fn(|i| signers[i].public_key().serialize());
    let keys: [&PublicKey; N] = core::array::from_fn(|i| signers[i].public_key());

    let m = meas::start();
    let agg = signers[0].aggregate_signatures(black_box(&sigs), &kb, msg);
    meas::stop(m, "aggregate40");
    meas::check(agg.is_ok(), "aggregate40");
    let agg = agg.ok().unwrap();

    let m = meas::start();
    let ok = signers[0].verify_aggregated_signature(msg, black_box(&agg), &keys);
    meas::stop(m, "verify_agg40");
    meas::check(black_box(ok), "verify_agg40");

    let ok = signers[0].verify_aggregated_signature(b"another message", &agg, &keys);
    meas::check(!ok, "neg_verify_agg");
    meas::done()
}
