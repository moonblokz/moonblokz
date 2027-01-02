//! Finds out which kind of board this is (Story 12.6, D12)
//!
//! The SX1262 is reset over the pins of one kind and asked for its LoRa sync word, whose value
//! after a reset is known. Each wait has a time limit, and the pins are free again afterwards.

use embassy_rp::gpio::{AnyPin, Input, Level, Output, Pull};
use embassy_rp::Peri;
use embassy_time::{block_for, Duration, Instant, Timer};

const SYNC_WORD: [u8; 2] = [0x07, 0x40];
const SYNC_WORD_AFTER_RESET: [u8; 2] = [0x14, 0x24];
const TEST_WORD: [u8; 2] = [0xA5, 0x3C];
const WRITE_REGISTER: u8 = 0x0D;
const READ_REGISTER: u8 = 0x1D;

pub struct Pins<'a> {
    pub nss: Peri<'a, AnyPin>,
    pub reset: Peri<'a, AnyPin>,
    pub busy: Peri<'a, AnyPin>,
    pub clk: Peri<'a, AnyPin>,
    pub mosi: Peri<'a, AnyPin>,
    pub miso: Peri<'a, AnyPin>,
}

struct Chip<'a> {
    nss: Output<'a>,
    busy: Input<'a>,
    clk: Output<'a>,
    mosi: Output<'a>,
    miso: Input<'a>,
}

impl Chip<'_> {
    async fn ready(&self) -> bool {
        let end = Instant::now() + Duration::from_millis(50);
        while self.busy.is_high() {
            if Instant::now() > end {
                return false;
            }
            Timer::after_micros(100).await;
        }
        true
    }

    /// Mode 0, highest bit first, slow enough for any wiring
    fn exchange<const N: usize>(&mut self, mut bytes: [u8; N]) -> [u8; N] {
        self.nss.set_low();
        block_for(Duration::from_micros(2));
        for byte in &mut bytes {
            let out = *byte;
            for bit in (0..8).rev() {
                self.mosi.set_level(Level::from(out >> bit & 1 == 1));
                block_for(Duration::from_micros(2));
                self.clk.set_high();
                *byte = *byte << 1 | self.miso.is_high() as u8;
                block_for(Duration::from_micros(2));
                self.clk.set_low();
            }
        }
        self.nss.set_high();
        bytes
    }

    async fn sync_word(&mut self) -> Option<[u8; 2]> {
        if !self.ready().await {
            return None;
        }
        let [a, b] = SYNC_WORD;
        let [_, _, _, _, x, y] = self.exchange([READ_REGISTER, a, b, 0, 0, 0]);
        Some([x, y])
    }
}

/// Whether an SX1262 answers over these pins
pub async fn answers(name: &str, pins: Pins<'_>) -> bool {
    let start = Instant::now();
    let mut reset = Output::new(pins.reset, Level::High);
    let mut chip = Chip {
        nss: Output::new(pins.nss, Level::High),
        // Without a chip a pulled-up line stays high: busy, and no value that fits
        busy: Input::new(pins.busy, Pull::Up),
        clk: Output::new(pins.clk, Level::Low),
        mosi: Output::new(pins.mosi, Level::Low),
        miso: Input::new(pins.miso, Pull::Up),
    };
    reset.set_low();
    Timer::after_millis(2).await;
    reset.set_high();
    Timer::after_millis(10).await;
    let first = chip.sync_word().await;
    // Only for the trial: a written value comes back, so that the answer is no chance
    let mut second = None;
    if first.is_some() {
        let ([a, b], [x, y]) = (SYNC_WORD, TEST_WORD);
        chip.exchange([WRITE_REGISTER, a, b, x, y]);
        second = chip.sync_word().await;
        reset.set_low();
        Timer::after_millis(2).await;
        reset.set_high();
        Timer::after_millis(10).await;
    }
    log::info!(
        "BOARD pins={} after-reset={:02x?} written={:02x?} us={}",
        name,
        first,
        second,
        start.elapsed().as_micros()
    );
    first == Some(SYNC_WORD_AFTER_RESET) && second == Some(TEST_WORD)
}
