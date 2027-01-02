//! Links the radio library with everything it does, so that the footprint tool
//! measures its static RAM and the stack of its tasks. Never flashed.

use embassy_executor::Spawner;
use lora_phy::mod_params::{Bandwidth, CodingRate, SpreadingFactor};
use moonblokz_radio_lib::radio_devices::rp_lora_sx1262::RadioDevice;
use moonblokz_radio_lib::*;

#[embassy_executor::task]
pub async fn radio_task(spawner: Spawner) {
    // SAFETY: this build is never run.
    let p = unsafe { embassy_rp::Peripherals::steal() };
    let mut device = RadioDevice::new();
    let started = device
        .initialize(
            p.PIN_13.into(),
            p.PIN_23.into(),
            p.PIN_16.into(),
            p.PIN_18.into(),
            Some(p.PIN_17.into()),
            p.SPI1,
            p.PIN_14,
            p.PIN_15,
            p.PIN_24,
            p.DMA_CH0.into(),
            p.DMA_CH1.into(),
            None,
            900_000_000,
            SpreadingFactor::_7,
            Bandwidth::_125KHz,
            CodingRate::_4_5,
        )
        .await;
    if started.is_err() {
        log::error!("radio device");
    }
    let mut manager = RadioCommunicationManager::new();
    let config = RadioConfiguration {
        delay_between_tx_packets: 400,
        delay_between_tx_messages: 5,
        echo_request_minimal_interval: 1440,
        echo_messages_target_interval: 100,
        echo_gathering_timeout: 10,
        relay_position_delay: 5,
        scoring_matrix: ScoringMatrix::new_from_encoded(&SCORING_MATRIX_DEFAULT),
        retry_interval_for_missing_packets: 45,
        tx_maximum_random_delay: 200,
    };
    if manager.initialize(config, &spawner, device, 1, 1).is_err() {
        log::error!("radio");
    }
    loop {
        if let Ok(IncomingMessageItem::NewMessage(message)) = manager.receive_message().await {
            let body = message.payload();
            let answer = match message.message_type() {
                0 => RadioMessage::add_block_with(1, 2, body),
                1 => RadioMessage::add_transaction_with(1, 2, 3, body),
                2 => Ok(RadioMessage::get_mempool_state_with(1)),
                _ => Ok(RadioMessage::request_full_block_with(1, 2, &[3; 32])),
            };
            if let Ok(answer) = answer {
                let _ = manager.send_message(answer);
            }
            let _ =
                manager.report_message_processing_status(MessageProcessingResult::NewBlockAdded {
                    message,
                    signatures_accepted: true,
                });
        }
    }
}
