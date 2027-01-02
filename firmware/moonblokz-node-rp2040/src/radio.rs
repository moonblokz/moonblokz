//! The LoRa radio of the board (Core 1): finds out which kind of board this is,
//! and starts the radio library with the pins of that kind.

use embassy_executor::Spawner;
use embassy_rp::Peri;
use embassy_rp::gpio::{AnyPin, Input, Level, Output, Pull};
use embassy_rp::peripherals::*;
use embassy_sync::blocking_mutex::raw::CriticalSectionRawMutex;
use embassy_sync::signal::Signal;
use embassy_time::{Duration, Instant, Timer, block_for, with_timeout};
use lora_phy::mod_params::{Bandwidth, CodingRate, SpreadingFactor};
use lora_phy::sx126x::TcxoCtrlVoltage;
use moonblokz_radio_lib::radio_devices::rp_lora_sx1262::RadioDevice;
use moonblokz_radio_lib::{RadioCommunicationManager, RadioConfigurationWatch};
use static_cell::StaticCell;

/// The radio's parameters, from the runtime on Core 0.
pub static PARAMETERS: RadioConfigurationWatch = RadioConfigurationWatch::new();
/// The node's identifier and the radio's seed, from Core 0. `PARAMETERS` holds a
/// set by then.
pub static IDENTITY: Signal<CriticalSectionRawMutex, (u32, u64)> = Signal::new();
/// The radio for the runtime, from Core 1; not initialized if no radio answered.
pub static RADIO: Signal<CriticalSectionRawMutex, &'static RadioCommunicationManager> =
    Signal::new();

const FREQUENCY_HZ: u32 = 900_000_000;
const SPREADING_FACTOR: SpreadingFactor = SpreadingFactor::_7;
const BANDWIDTH: Bandwidth = Bandwidth::_125KHz;
const CODING_RATE: CodingRate = CodingRate::_4_5;
/// `RadioDevice::initialize` waits for the chip without a limit of its own.
const START_LIMIT: Duration = Duration::from_secs(2);

/// Everything one of the two kinds of board has the SX1262 on.
pub struct Parts {
    // A Raspberry Pi Pico with a LoRa module.
    pub module_nss: Peri<'static, PIN_3>,
    pub module_reset: Peri<'static, PIN_15>,
    pub module_dio1: Peri<'static, PIN_20>,
    pub module_busy: Peri<'static, PIN_2>,
    pub module_clk: Peri<'static, PIN_10>,
    pub module_mosi: Peri<'static, PIN_11>,
    pub module_miso: Peri<'static, PIN_12>,
    // A board of one piece. Its MOSI is the module's reset.
    pub one_piece_nss: Peri<'static, PIN_13>,
    pub one_piece_reset: Peri<'static, PIN_23>,
    pub one_piece_dio1: Peri<'static, PIN_16>,
    pub one_piece_busy: Peri<'static, PIN_18>,
    pub one_piece_transmit: Peri<'static, PIN_17>,
    pub one_piece_clk: Peri<'static, PIN_14>,
    pub one_piece_miso: Peri<'static, PIN_24>,
    pub spi: Peri<'static, SPI1>,
    pub tx_dma: Peri<'static, DMA_CH0>,
    pub rx_dma: Peri<'static, DMA_CH1>,
}

/// Starts the radio once Core 0 has the node's identity, and hands it over. It warns with
/// the cause if that fails; the runtime then logs the one error.
#[embassy_executor::task]
pub async fn start(spawner: Spawner, parts: Parts) {
    static MANAGER: StaticCell<RadioCommunicationManager> = StaticCell::new();
    let (own_node_id, seed) = IDENTITY.wait().await;
    let radio = MANAGER.init(RadioCommunicationManager::new());
    if let Some(device) = device(parts).await
        && radio
            .initialize(&PARAMETERS, &spawner, device, own_node_id, seed)
            .is_err()
    {
        log::warn!("radio: its tasks did not start");
    }
    RADIO.signal(radio);
}

/// The radio device of whichever board this is.
async fn device(mut parts: Parts) -> Option<RadioDevice> {
    let module = answers(Pins {
        nss: parts.module_nss.reborrow().into(),
        reset: parts.module_reset.reborrow().into(),
        busy: parts.module_busy.reborrow().into(),
        clk: parts.module_clk.reborrow().into(),
        mosi: parts.module_mosi.reborrow().into(),
        miso: parts.module_miso.reborrow().into(),
    })
    .await;
    let one_piece = !module
        && answers(Pins {
            nss: parts.one_piece_nss.reborrow().into(),
            reset: parts.one_piece_reset.reborrow().into(),
            busy: parts.one_piece_busy.reborrow().into(),
            clk: parts.one_piece_clk.reborrow().into(),
            mosi: parts.module_reset.reborrow().into(),
            miso: parts.one_piece_miso.reborrow().into(),
        })
        .await;

    let mut device = RadioDevice::new();
    let started = if module {
        log::info!("board: with a LoRa module");
        let start = device.initialize(
            parts.module_nss.into(),
            parts.module_reset.into(),
            parts.module_dio1.into(),
            parts.module_busy.into(),
            None,
            parts.spi,
            parts.module_clk,
            parts.module_mosi,
            parts.module_miso,
            parts.tx_dma.into(),
            parts.rx_dma.into(),
            Some(TcxoCtrlVoltage::Ctrl1V7),
            FREQUENCY_HZ,
            SPREADING_FACTOR,
            BANDWIDTH,
            CODING_RATE,
        );
        with_timeout(START_LIMIT, start).await
    } else if one_piece {
        log::info!("board: of one piece");
        let start = device.initialize(
            parts.one_piece_nss.into(),
            parts.one_piece_reset.into(),
            parts.one_piece_dio1.into(),
            parts.one_piece_busy.into(),
            Some(parts.one_piece_transmit.into()),
            parts.spi,
            parts.one_piece_clk,
            parts.module_reset,
            parts.one_piece_miso,
            parts.tx_dma.into(),
            parts.rx_dma.into(),
            None,
            FREQUENCY_HZ,
            SPREADING_FACTOR,
            BANDWIDTH,
            CODING_RATE,
        );
        with_timeout(START_LIMIT, start).await
    } else {
        log::warn!("board: no radio answers on the pins of a known kind");
        return None;
    };
    if !matches!(started, Ok(Ok(()))) {
        log::warn!("radio: the chip did not start");
        return None;
    }
    Some(device)
}

// The check for the kind of board (DEC-730). The SX1262 is reset over the pins of
// one kind and asked for its LoRa sync word, whose value after a reset is known;
// another value is written and has to come back. Each wait has a limit, and the
// pins are free again afterwards.

const WRITE_REGISTER: u8 = 0x0D;
const READ_REGISTER: u8 = 0x1D;
const SYNC_WORD: [u8; 2] = [0x07, 0x40];
const SYNC_WORD_AFTER_RESET: [u8; 2] = [0x14, 0x24];
const TEST_WORD: [u8; 2] = [0xA5, 0x3C];

struct Pins<'a> {
    nss: Peri<'a, AnyPin>,
    reset: Peri<'a, AnyPin>,
    busy: Peri<'a, AnyPin>,
    clk: Peri<'a, AnyPin>,
    mosi: Peri<'a, AnyPin>,
    miso: Peri<'a, AnyPin>,
}

/// The chip, read and written bit by bit: the SPI unit would need its pins for good.
struct Chip<'a> {
    nss: Output<'a>,
    busy: Input<'a>,
    clk: Output<'a>,
    mosi: Output<'a>,
    miso: Input<'a>,
}

impl Chip<'_> {
    async fn is_ready(&self) -> bool {
        let end = Instant::now() + Duration::from_millis(50);
        while self.busy.is_high() {
            if Instant::now() > end {
                return false;
            }
            Timer::after_micros(100).await;
        }
        true
    }

    /// SPI mode 0, highest bit first, slow enough for any wiring.
    fn exchange<const N: usize>(&mut self, mut bytes: [u8; N]) -> [u8; N] {
        const HALF: Duration = Duration::from_micros(2);
        self.nss.set_low();
        block_for(HALF);
        for byte in &mut bytes {
            let out = *byte;
            for bit in (0..8).rev() {
                self.mosi.set_level(Level::from((out >> bit) & 1 == 1));
                block_for(HALF);
                self.clk.set_high();
                *byte = (*byte << 1) | u8::from(self.miso.is_high());
                block_for(HALF);
                self.clk.set_low();
            }
        }
        self.nss.set_high();
        bytes
    }

    async fn sync_word(&mut self) -> Option<[u8; 2]> {
        if !self.is_ready().await {
            return None;
        }
        let [a, b] = SYNC_WORD;
        let [_, _, _, _, x, y] = self.exchange([READ_REGISTER, a, b, 0, 0, 0]);
        Some([x, y])
    }
}

/// Whether an SX1262 answers on these pins: 25 ms with a chip, 62 ms without.
async fn answers(pins: Pins<'_>) -> bool {
    let mut reset = Output::new(pins.reset, Level::Low);
    let mut chip = Chip {
        nss: Output::new(pins.nss, Level::High),
        // Without a chip a pulled-up line stays high: busy, and no value that fits.
        busy: Input::new(pins.busy, Pull::Up),
        clk: Output::new(pins.clk, Level::Low),
        mosi: Output::new(pins.mosi, Level::Low),
        miso: Input::new(pins.miso, Pull::Up),
    };
    Timer::after_millis(2).await;
    reset.set_high();
    Timer::after_millis(10).await;
    if chip.sync_word().await != Some(SYNC_WORD_AFTER_RESET) {
        return false;
    }
    let ([a, b], [x, y]) = (SYNC_WORD, TEST_WORD);
    chip.exchange([WRITE_REGISTER, a, b, x, y]);
    chip.sync_word().await == Some(TEST_WORD)
}
