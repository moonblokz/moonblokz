// Story 9.9 AC1.6: is a slot's mark durable on a real board?
//
// First boot on blank slots: saves six blocks, marks four, and records what
// each mark changed in the raw sector and how long it took. Every later boot
// only reads. The report repeats every 3 s.
//
//   slot 0 flag 0  marked, then slot 1 is saved beside it
//   slot 1 flag 1  marked
//   slot 2 flag 1  marked after slot 3
//   slot 3 flag 0  marked
//   slot 4 flag 0  marked, then saved again: the mark must be gone
//   slot 5 flag 1  never marked
#![no_std]
#![no_main]
#![allow(dead_code)]

#[path = "../profile.rs"]
mod profile;

use core::panic::PanicInfo;
use embassy_executor::{Executor, Spawner};
use embassy_rp::multicore::Stack;
use embassy_rp::pac;
use embassy_time::{Instant, Timer};
use moonblokz_chain_types::{Block, MAX_BLOCK_SIZE};
use moonblokz_storage::StorageTrait;
use profile::*;
use static_cell::StaticCell;

static mut CORE1_STACK: Stack<8192> = Stack::new();
static EXECUTOR_CORE1: StaticCell<Executor> = StaticCell::new();
static BEFORE: StaticCell<[u8; 4096]> = StaticCell::new();

const FLAGS: [bool; 6] = [false, true, true, false, false, true];
const MARKED: [bool; 6] = [true, true, true, true, false, false];

fn storage_flash_offset() -> usize {
    unsafe extern "C" {
        unsafe static __storage_flash_offset: u32;
    }
    core::ptr::addr_of!(__storage_flash_offset) as usize
}

#[panic_handler]
fn panic(_info: &PanicInfo) -> ! {
    rp2040_hal::reset()
}

/// A raw flash byte, past the XIP cache.
fn raw(offset: usize) -> u8 {
    unsafe { core::ptr::read_volatile((0x1300_0000 + offset) as *const u8) }
}

fn content(slot: u32) -> [u8; MAX_BLOCK_SIZE] {
    let mut bytes = [0u8; MAX_BLOCK_SIZE];
    let mut x = 0x9E37_79B9u32 ^ (slot + 1).wrapping_mul(0x0101_6B2F);
    for b in bytes.iter_mut() {
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        *b = x as u8;
    }
    bytes[0] = 1;
    bytes
}

fn save(storage: &mut NodeStorage, slot: u32) -> bool {
    Block::from_bytes(&content(slot))
        .is_ok_and(|b| storage.save_block(slot, &b, FLAGS[slot as usize]).is_ok())
}

/// What one mark did to its sector.
#[derive(Clone, Copy, Default)]
struct Mark {
    slot: u32,
    ok: bool,
    us: u64,
    changed: usize,
    at: usize,
    old: u8,
    new: u8,
}

fn mark(storage: &mut NodeStorage, slot: u32, sector: usize, before: &mut [u8; 4096]) -> Mark {
    for (i, b) in before.iter_mut().enumerate() {
        *b = raw(sector + i);
    }
    let start = Instant::now();
    let ok = storage.mark_block(slot).is_ok();
    let mut m = Mark { slot, ok, us: start.elapsed().as_micros(), ..Default::default() };
    for (i, b) in before.iter().enumerate() {
        let now = raw(sector + i);
        if now != *b {
            m.changed += 1;
            (m.at, m.old, m.new) = (i, *b, now);
        }
    }
    m
}

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let reset = pac::VREG_AND_CHIP_RESET.chip_reset().read();
    let (por, run) = (reset.had_por(), reset.had_run());
    let watchdog = pac::WATCHDOG.reason().read().0;
    let p = embassy_rp::init(Default::default());
    let usb = p.USB;
    embassy_rp::multicore::spawn_core1(
        p.CORE1,
        unsafe { &mut *core::ptr::addr_of_mut!(CORE1_STACK) },
        move || {
            EXECUTOR_CORE1.init(Executor::new()).run(|spawner| {
                rp_usb_console::start(spawner, log::LevelFilter::Info, usb, None);
            });
        },
    );
    Timer::after_secs(2).await;
    let Ok(mut storage) = NodeStorage::new(p.FLASH, storage_flash_offset()) else {
        loop {
            log::error!("MC no storage");
            Timer::after_secs(3).await;
        }
    };
    let slots = FLASH_SIZE - storage.capacity() as usize / 2 * 4096;
    let sector = |slot: u32| slots + slot as usize / 2 * 4096;
    let blank = (0..3 * 4096).all(|i| raw(slots + i) == 0xFF);
    let mut marks = [Mark::default(); 5];
    let mut saves = true;
    if blank {
        let before = BEFORE.init([0; 4096]);
        let s = &mut storage;
        saves &= save(s, 0);
        marks[0] = mark(s, 0, sector(0), before);
        saves &= save(s, 1);
        marks[1] = mark(s, 1, sector(1), before);
        saves &= save(s, 2) && save(s, 3);
        marks[2] = mark(s, 3, sector(3), before);
        marks[3] = mark(s, 2, sector(2), before);
        saves &= save(s, 4) && save(s, 5);
        marks[4] = mark(s, 4, sector(4), before);
        saves &= save(s, 4);
    }
    let mut out = [0u8; MAX_BLOCK_SIZE];
    loop {
        log::info!(
            "MC boot phase={} por={} run={} wd={} saves={} up={}",
            if blank { "write" } else { "read" }, por, run, watchdog, saves,
            Instant::now().as_secs()
        );
        Timer::after_millis(40).await;
        if blank {
            for m in marks {
                log::info!(
                    "MC mark slot={} ok={} us={} changed={} at={} {:02x}->{:02x}",
                    m.slot, m.ok, m.us, m.changed, m.at, m.old, m.new
                );
                Timer::after_millis(40).await;
            }
        }
        let mut pass = true;
        for slot in 0..6u32 {
            let i = slot as usize;
            let flag = storage.read_block_into(slot, &mut out);
            let same = out == content(slot);
            let marked = storage.is_marked(slot);
            let byte = raw(sector(slot) + (i % 2) * 2048 + MAX_BLOCK_SIZE);
            let good = matches!(flag, Ok(f) if f == FLAGS[i]) && same
                && matches!(marked, Ok(m) if m == MARKED[i]);
            pass &= good;
            log::info!(
                "MC slot={} read_ok={} flag={} content={} marked={} byte={:02x} good={}",
                slot, flag.is_ok(), flag.unwrap_or(false), same, marked.unwrap_or(false), byte, good
            );
            Timer::after_millis(40).await;
        }
        log::info!("MC result {}", if pass && saves { "PASS" } else { "FAIL" });
        Timer::after_secs(3).await;
    }
}
