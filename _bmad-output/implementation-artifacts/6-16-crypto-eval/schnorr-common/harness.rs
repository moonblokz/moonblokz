//! Shared measurement harness. Without feature `bench`: ops run once, results
//! black_boxed (RP2040 link/size build). With `bench` (QEMU mps2-an385):
//! SysTick-based instruction-count proxy under `-icount shift=0`, stack
//! high-water mark by painting, semihosting output.
#[cfg(feature = "bench")]
mod imp {
    pub use cortex_m_semihosting::hprintln;

    // mps2-an385 timers (polled, no interrupts: QEMU delivers timer IRQs
    // late under -icount, so wrap counting via SysTick lost periods).
    // TIMER0: CMSDK APB timer, 32-bit down counter at PCLK (fine).
    // DUALTIMER timer 1: free-running 32-bit, prescale /256 (coarse),
    // used only to resolve how many times the fine counter wrapped.
    const T0_CTRL: *mut u32 = 0x4000_0000 as *mut u32;
    const T0_VALUE: *mut u32 = 0x4000_0004 as *mut u32;
    const T0_RELOAD: *mut u32 = 0x4000_0008 as *mut u32;
    const DT1_LOAD: *mut u32 = 0x4000_2000 as *mut u32;
    const DT1_VALUE: *mut u32 = 0x4000_2004 as *mut u32;
    const DT1_CTRL: *mut u32 = 0x4000_2008 as *mut u32;

    pub fn init() {
        unsafe {
            core::ptr::write_volatile(T0_RELOAD, 0xFFFF_FFFF);
            core::ptr::write_volatile(T0_VALUE, 0xFFFF_FFFF);
            core::ptr::write_volatile(T0_CTRL, 1);
            core::ptr::write_volatile(DT1_LOAD, 0xFFFF_FFFF);
            // enable | prescale /256 | 32-bit | free-running
            core::ptr::write_volatile(DT1_CTRL, 0x80 | (0b10 << 2) | 0x02);
        }
    }

    #[derive(Clone, Copy)]
    pub struct Stamp { fine: u32, coarse: u32 }

    #[inline(never)]
    pub fn now() -> Stamp {
        unsafe {
            let fine = core::ptr::read_volatile(T0_VALUE);
            let coarse = core::ptr::read_volatile(DT1_VALUE);
            Stamp { fine, coarse }
        }
    }

    /// Elapsed fine ticks between two stamps.
    pub fn elapsed(a: Stamp, b: Stamp) -> u64 {
        let fine = a.fine.wrapping_sub(b.fine) as u64; // down counter
        let coarse = (a.coarse.wrapping_sub(b.coarse) as u64) * 256;
        // fine is exact modulo 2^32; pick the wrap count closest to coarse
        let k = (coarse.saturating_sub(fine) + (1u64 << 31)) >> 32;
        fine + (k << 32)
    }

    unsafe extern "C" {
        static mut __sheap: u32;
    }
    const PAINT: u32 = 0xC5C5_C5C5;

    #[inline(always)]
    fn sp() -> u32 {
        cortex_m::register::msp::read()
    }

    #[inline(never)]
    fn paint(lo: u32, hi: u32) {
        let mut a = lo;
        while a < hi {
            unsafe { core::ptr::write_volatile(a as *mut u32, PAINT) };
            a += 4;
        }
    }

    #[inline(never)]
    fn lowest_touched(lo: u32, hi: u32) -> u32 {
        let mut a = lo;
        while a < hi {
            if unsafe { core::ptr::read_volatile(a as *const u32) } != PAINT {
                return a;
            }
            a += 4;
        }
        hi
    }

    /// Ticks for a calibrated loop of 2*n instructions.
    #[inline(never)]
    pub fn calibrate(n: u32) -> u64 {
        let t0 = now();
        unsafe {
            core::arch::asm!("1:", "subs {0}, #1", "bne 1b", inout(reg) n => _);
        }
        elapsed(t0, now())
    }

    #[inline(never)]
    pub fn measure<R>(name: &str, f: impl FnOnce() -> R) -> R {
        let lo = core::ptr::addr_of!(__sheap) as u32;
        let top = sp() - 256;
        paint(lo, top);
        let t0 = now();
        let r = core::hint::black_box(f());
        let t1 = now();
        let dt = elapsed(t0, t1);
        let low = lowest_touched(lo, top);
        let stack = top + 256 - low;
        hprintln!("OP {} ticks={} stack={}", name, dt, stack);
        r
    }

    pub fn done() -> ! {
        cortex_m_semihosting::debug::exit(cortex_m_semihosting::debug::EXIT_SUCCESS);
        loop {}
    }
}

#[cfg(not(feature = "bench"))]
mod imp {
    pub fn init() {}
    #[inline(always)]
    pub fn measure<R>(_name: &str, f: impl FnOnce() -> R) -> R {
        core::hint::black_box(f())
    }
    pub fn done() -> ! {
        loop {
            cortex_m::asm::nop();
        }
    }
}

pub use imp::*;

/// Tagged SHA-256 as in the moonblokz scheme: H(tag || m1 || m2 || m3).
pub fn tagged_hash(tag: &[u8], m1: &[u8], m2: &[u8], m3: &[u8]) -> [u8; 32] {
    use sha2::{Digest, Sha256};
    let mut h = Sha256::new();
    h.update(tag);
    h.update(m1);
    h.update(m2);
    h.update(m3);
    h.finalize().into()
}

pub const N_AGG: usize = 40;
pub const MSG: &[u8] = b"MoonBlokz block header hash ....";

/// Deterministic test secret for signer i (never zero, < n).
pub fn secret(i: usize) -> [u8; 32] {
    let mut s = [0x11u8; 32];
    s[0] = 0x5a;
    s[31] = i as u8 + 1;
    s[30] = (i as u8).wrapping_mul(37);
    s
}
