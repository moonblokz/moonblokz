//! Experimental override of `__aeabi_lmul` (64x64->64 multiply libcall that
//! ARMv6-M code uses for every 32x32->64 product). Branchless 4x MULS
//! schoolbook; ~24 instructions incl. call overhead vs ~37 in compiler_builtins.
core::arch::global_asm!(
    ".section .text.__aeabi_lmul,\"ax\",%progbits",
    ".global __aeabi_lmul",
    ".type __aeabi_lmul,%function",
    ".thumb_func",
    "__aeabi_lmul:",
    "push {{r4, r5, r6, r7, lr}}",
    "muls r1, r2",          // a_hi*b_lo
    "muls r3, r0",          // b_hi*a_lo
    "adds r7, r1, r3",      // cross (mod 2^32)
    "lsrs r4, r0, #16",     // a1
    "uxth r0, r0",          // a0
    "lsrs r5, r2, #16",     // b1
    "uxth r2, r2",          // b0
    "movs r6, r0",
    "muls r6, r2",          // a0*b0
    "muls r0, r5",          // a0*b1
    "muls r2, r4",          // a1*b0
    "muls r4, r5",          // a1*b1
    "adds r0, r0, r2",      // mid = a0b1 + a1b0, C = carry
    "movs r5, #0",
    "adcs r5, r5",          // r5 = carry
    "lsls r5, r5, #16",
    "adds r4, r4, r5",      // hi += carry<<16
    "lsls r5, r0, #16",
    "lsrs r0, r0, #16",
    "adds r6, r6, r5",      // lo = a0b0 + mid<<16
    "adcs r4, r0",          // hi += mid>>16 + c
    "adds r1, r4, r7",      // hi += cross
    "movs r0, r6",
    "pop {{r4, r5, r6, r7, pc}}",
    ".size __aeabi_lmul, . - __aeabi_lmul",
);
