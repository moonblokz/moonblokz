// Shared BLS evaluation harness. Included by every candidate's main.rs, which
// must define `mod imp` with:
//   type Sk; fn keygen(&[u8;32]) -> (Sk, [u8;96]); fn sign(&Sk,&[u8]) -> [u8;48];
//   fn sig_deser(&[u8;48]) -> bool; fn pk_deser(&[u8;96]) -> bool;
//   fn verify(&[u8;96],&[u8],&[u8;48]) -> bool;
//   fn aggregate(&[[u8;48]]) -> Option<[u8;48]>;
//   fn verify_agg(&[[u8;96]],&[u8],&[u8;48]) -> bool;
// Signatures in G1 (48 B compressed), public keys in G2 (96 B compressed).
// No global allocator anywhere.

use core::hint::black_box;
use cortex_m_rt::entry;

pub const N: usize = 40;

#[inline(never)]
#[unsafe(no_mangle)]
fn op_keygen(seed: &[u8; 32]) -> (imp::Sk, [u8; 96]) {
    imp::keygen(seed)
}
#[inline(never)]
#[unsafe(no_mangle)]
fn op_sign(sk: &imp::Sk, msg: &[u8]) -> [u8; 48] {
    imp::sign(sk, msg)
}
#[inline(never)]
#[unsafe(no_mangle)]
fn op_sig_deser(sig: &[u8; 48]) -> bool {
    imp::sig_deser(sig)
}
#[inline(never)]
#[unsafe(no_mangle)]
fn op_pk_deser(pk: &[u8; 96]) -> bool {
    imp::pk_deser(pk)
}
#[inline(never)]
#[unsafe(no_mangle)]
fn op_verify(pk: &[u8; 96], msg: &[u8], sig: &[u8; 48]) -> bool {
    imp::verify(pk, msg, sig)
}
#[inline(never)]
#[unsafe(no_mangle)]
fn op_aggregate(sigs: &[[u8; 48]]) -> Option<[u8; 48]> {
    imp::aggregate(sigs)
}
#[inline(never)]
#[unsafe(no_mangle)]
fn op_verify_agg(pks: &[[u8; 96]], msg: &[u8], agg: &[u8; 48]) -> bool {
    imp::verify_agg(pks, msg, agg)
}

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

#[cfg(not(feature = "custom_main"))]
#[entry]
fn main() -> ! {
    meas::init();
    let msg: &[u8] = black_box(b"MoonBlokz block hash: 0123456789");
    let mut pks = [[0u8; 96]; N];
    let mut sigs = [[0u8; 48]; N];
    for i in 0..N {
        let mut seed = [0x11u8; 32];
        seed[0] = i as u8 + 1;
        seed[31] = 0x07; // keep it a canonical scalar for raw-scalar APIs
        let seed = black_box(seed);
        let m = meas::start();
        let (sk, pk) = op_keygen(&seed);
        if i == 0 {
            meas::stop(m, "keygen");
        }
        pks[i] = pk;
        let m = meas::start();
        sigs[i] = op_sign(black_box(&sk), msg);
        if i == 0 {
            meas::stop(m, "sign");
        }
    }
    let pks = black_box(pks);
    let sigs = black_box(sigs);

    let m = meas::start();
    let ok = op_sig_deser(&sigs[0]);
    meas::stop(m, "sig_deser");
    meas::check(black_box(ok), "sig_deser");

    let m = meas::start();
    let ok = op_pk_deser(&pks[0]);
    meas::stop(m, "pk_deser");
    meas::check(black_box(ok), "pk_deser");

    let m = meas::start();
    let ok = op_verify(&pks[0], msg, &sigs[0]);
    meas::stop(m, "verify");
    meas::check(black_box(ok), "verify");

    let m = meas::start();
    let agg = op_aggregate(&sigs);
    meas::stop(m, "aggregate40");
    let agg = black_box(agg);
    meas::check(agg.is_some(), "aggregate40");
    let agg = agg.unwrap_or([0u8; 48]);

    let m = meas::start();
    let ok = op_verify_agg(&pks, msg, &agg);
    meas::stop(m, "verify_agg40");
    meas::check(black_box(ok), "verify_agg40");

    // Negative checks (wrong key / one key missing) must fail.
    let bad = op_verify(&pks[1], msg, &sigs[0]);
    meas::check(!black_box(bad), "neg_verify");
    let bad = op_verify_agg(&pks[..N - 1], msg, &agg);
    meas::check(!black_box(bad), "neg_verify_agg");
    meas::done()
}
