//! # TX Scheduler Module
//!
//! Manages transmission timing and packet scheduling to avoid collisions and ensure
//! fair channel access in the radio mesh network.
//!
//! ## Architecture
//!
//! The TX Scheduler is implemented as an async task that:
//! - Receives messages from the outgoing message queue
//! - Fragments messages into packets
//! - Schedules packet transmission with appropriate delays
//! - Monitors RX state to avoid transmitting during multi-packet reception
//!
//! ## Transmission Strategy
//!
//! 1. **Initial Random Delay**: Each message starts with a random delay to
//!    reduce the probability of collisions when multiple nodes want to transmit
//!
//! 2. **Inter-Packet Delay**: Configurable delay between packets of the same message
//!
//! 3. **Inter-Message Delay**: Configurable delay between different messages to ensure
//!    fair channel access and handle duty cycle limitations
//!
//! 4. **RX State Awareness**: Pauses transmission during multi-packet reception to
//!    avoid interrupting incoming messages
//!
//! ## Configuration
//!
//! - `delay_between_tx_packets`: Delay in milliseconds between individual packets
//! - `delay_between_tx_messages`: Delay in seconds between complete messages
//! - Random jitter is added to prevent systematic collisions

// The task macro copies the parameter list, so an `allow` on the item does not reach it.
#![allow(clippy::too_many_arguments)]

use crate::node_scope::in_node;
use core::cmp::{max, min};
use core::future::{poll_fn, Future};
use embassy_futures::select::{select, Either};
use embassy_time::{Duration, Instant, Timer};
use log::log;
use rand_core::SeedableRng;
use rand_wyrand::WyRand;

use crate::MAX_NODE_COUNT;
use crate::{
    random_below, CurrentConfiguration, OutgoingMessageQueueReceiver, OutgoingRoom, RxState,
    TxPacketQueueSender,
};

/// Handle RX state updates and update the delay timeout accordingly
fn calculate_rx_state_delay_timeout(
    rxstate: RxState,
    rx_state_delay_timeout: Instant,
    delay_between_packets: u16,
) -> Instant {
    match rxstate {
        RxState::PacketedRxInProgress(packet_index, total_packet_count) => {
            let remaining_packets = (total_packet_count as u64)
                .saturating_sub(packet_index as u64)
                .max(1);
            let new_delay_timeout = Instant::now()
                + Duration::from_millis(remaining_packets * delay_between_packets as u64);
            let updated_timeout = max(rx_state_delay_timeout, new_delay_timeout);
            log!(
                log::Level::Trace,
                "Multi-packet RX in progress: packet {}/{}, TX delayed for: {} ms",
                packet_index,
                total_packet_count,
                updated_timeout
                    .saturating_duration_since(Instant::now())
                    .as_millis()
            );
            updated_timeout
        }
        RxState::PacketedRxEnded => {
            log!(
                log::Level::Trace,
                "Multi-packet RX ended, clearing TX delay"
            );
            // A hold that is over already stays over: the random delay counts from its end
            min(rx_state_delay_timeout, Instant::now())
        }
    }
}

/// The time until which a received multi-packet message holds back sending
struct RxHold {
    rx_state_queue_receiver: crate::RxStateQueueReceiver,
    until: Instant,
    configuration: CurrentConfiguration,
}

impl RxHold {
    /// Waits until `deadline`, or until a receive state changes the hold; `true` at the deadline
    ///
    /// The scheduler takes receive states while it waits too: one that stayed in the queue
    /// would count from the time it is read, and hold back the next message for no reason.
    async fn wait(&mut self, deadline: Instant) -> bool {
        match select(Timer::at(deadline), self.rx_state_queue_receiver.receive()).await {
            Either::First(_) => true,
            Either::Second(rx_state) => {
                self.take(rx_state);
                false
            }
        }
    }

    /// Waits until the device has room for a packet; takes receive states meanwhile
    async fn wait_for_room(&mut self, radio_device_sender: &TxPacketQueueSender) {
        while let Either::Second(rx_state) = select(
            poll_fn(|cx| radio_device_sender.poll_ready_to_send(cx)),
            self.rx_state_queue_receiver.receive(),
        )
        .await
        {
            self.take(rx_state);
        }
    }

    fn take(&mut self, rx_state: RxState) {
        let delay_between_packets = self.configuration.newest().delay_between_tx_packets;
        self.until = calculate_rx_state_delay_timeout(rx_state, self.until, delay_between_packets);
    }
}

/// Send all packets of a message to the radio device
async fn send_message_to_radio(
    message: &crate::RadioMessage,
    radio_device_sender: &TxPacketQueueSender,
    delay_between_packets_duration: Duration,
    rx_hold: &mut RxHold,
) {
    let packet_count = message.get_packet_count();
    log!(
        log::Level::Trace,
        "Sending message to radio device: type: {}, packet count: {}",
        message.message_type(),
        packet_count
    );

    for i in 0..packet_count {
        // Get the packet to send
        if let Some(packet) = message.get_packet(i) {
            rx_hold.wait_for_room(radio_device_sender).await;
            // Cannot fail: no other task sends here, so the place is still free
            let _ = radio_device_sender.try_send(packet);
            log!(
                log::Level::Trace,
                "Sent packet to radio device: packet: {}/{}",
                i + 1,
                packet_count
            );
            let next_packet = Instant::now() + delay_between_packets_duration;
            while !rx_hold.wait(next_packet).await {}
        } else {
            log!(
                log::Level::Error,
                "Failed to get packet {}/{} from message",
                i,
                message.get_packet_count()
            );
        }
    }
}

/// TX Scheduler Task
///
/// This task manages the transmission scheduling for radio packets. It ensures that:
/// 1. Messages are transmitted in the order they are received
/// 2. A configurable minimum delay is maintained between transmissions
/// 3. Failed transmissions don't affect the timing of subsequent transmissions
/// 4. Individual packets within a message respect packet-level delays (handled by the radio device)
///
/// The scheduler waits for incoming messages from the outgoing message queue and
/// forwards them to the radio device while respecting timing constraints.
///
/// # Parameters
/// * `outgoing_message_queue_receiver` - Receiver for incoming messages to transmit
/// * `outgoing_room` - Signalled for each message taken out of that queue
/// * `radio_device_sender` - Sender for forwarding packets to the radio device
/// * `configuration` - Delays between packets and messages, and the random part; looked at
///   anew for each message
/// * `own_node_id` - This node's unique identifier, for the logger
/// * `rng_seed` - Seed for the random number generator to ensure varied timing
///
#[embassy_executor::task(pool_size = MAX_NODE_COUNT)]
pub(crate) fn tx_scheduler_task(
    outgoing_message_queue_receiver: OutgoingMessageQueueReceiver,
    outgoing_room: &'static OutgoingRoom,
    rx_state_queue_receiver: crate::RxStateQueueReceiver,
    radio_device_sender: TxPacketQueueSender,
    configuration: CurrentConfiguration,
    own_node_id: u32,
    rng_seed: u64,
) -> impl Future<Output = ()> {
    in_node(
        own_node_id,
        tx_scheduler(
            outgoing_message_queue_receiver,
            outgoing_room,
            rx_state_queue_receiver,
            radio_device_sender,
            configuration,
            rng_seed,
        ),
    )
}

async fn tx_scheduler(
    outgoing_message_queue_receiver: OutgoingMessageQueueReceiver,
    outgoing_room: &'static OutgoingRoom,
    rx_state_queue_receiver: crate::RxStateQueueReceiver,
    radio_device_sender: TxPacketQueueSender,
    configuration: CurrentConfiguration,
    rng_seed: u64,
) {
    let mut rng = WyRand::seed_from_u64(rng_seed);
    let mut last_tx_time = Instant::now();
    let mut rx_hold = RxHold {
        rx_state_queue_receiver,
        until: Instant::now(),
        configuration,
    };
    log!(log::Level::Info, "TX scheduler task started");
    loop {
        match select(
            outgoing_message_queue_receiver.receive(),
            rx_hold.rx_state_queue_receiver.receive(),
        )
        .await
        {
            Either::First(message) => {
                outgoing_room.signal(());
                // A reply of which no packet exists: nothing to send and nothing to wait for.
                // (As a guard of the arm this would keep a second copy of the message.)
                if message.get_packet_count() == 0 {
                    continue;
                }
                let configuration = rx_hold.configuration.newest();
                let between_packets =
                    Duration::from_millis(configuration.delay_between_tx_packets as u64);
                let between_messages =
                    Duration::from_secs(configuration.delay_between_tx_messages as u64);
                let maximum_random_delay = configuration.tx_maximum_random_delay as u64;
                // Drawn once per message and added to every wait, also to none: nodes that
                // answer the same event would otherwise start at the same moment
                let random_delay =
                    Duration::from_millis(random_below(&mut rng, maximum_random_delay));
                let earliest = max(Instant::now(), last_tx_time + between_messages);
                while !rx_hold
                    .wait(max(earliest, rx_hold.until) + random_delay)
                    .await
                {}
                send_message_to_radio(
                    &message,
                    &radio_device_sender,
                    between_packets,
                    &mut rx_hold,
                )
                .await;
                last_tx_time = Instant::now();
            }
            Either::Second(rx_state) => rx_hold.take(rx_state),
        }
    }
}

#[cfg(all(test, feature = "std"))]
mod tests {
    use super::*;
    use crate::test_support::{configuration, leak, run};
    use crate::{OutgoingMessageQueue, RadioConfigurationWatch, RadioMessage, RxStateQueue};
    use embassy_sync::blocking_mutex::raw::CriticalSectionRawMutex;
    use embassy_sync::channel::Channel;

    struct Rig {
        out: &'static OutgoingMessageQueue,
        state: &'static RxStateQueue,
        tx: &'static Channel<
            CriticalSectionRawMutex,
            crate::RadioPacket,
            { crate::TX_PACKET_QUEUE_SIZE },
        >,
        configuration: &'static RadioConfigurationWatch,
    }

    /// Milliseconds between packets, seconds between messages and the maximum random delay
    fn pace(packets: u16, messages: u8, random: u16) -> crate::RadioConfiguration {
        crate::RadioConfiguration {
            delay_between_tx_packets: packets,
            delay_between_tx_messages: messages,
            tx_maximum_random_delay: random,
            ..configuration([1; 4], crate::ScoringMatrix::new([[0; 4]; 4], 0, 0, 0))
        }
    }

    /// Runs `test` beside a scheduler without a pause between messages
    async fn with_scheduler<F: Future>(
        packet_delay: u16,
        random: u16,
        seed: u64,
        test: impl FnOnce(Rig) -> F,
    ) -> F::Output {
        scheduler_beside(packet_delay, 0, random, seed, test).await
    }

    /// The same with a pause between messages, in seconds
    async fn with_pause<F: Future>(pause: u8, test: impl FnOnce(Rig) -> F) -> F::Output {
        scheduler_beside(0, pause, 0, 1, test).await
    }

    async fn scheduler_beside<F: Future>(
        packet_delay: u16,
        pause: u8,
        random: u16,
        seed: u64,
        test: impl FnOnce(Rig) -> F,
    ) -> F::Output {
        let rig = Rig {
            out: leak(OutgoingMessageQueue::new()),
            state: leak(RxStateQueue::new()),
            tx: leak(Channel::new()),
            configuration: leak(RadioConfigurationWatch::new_with(pace(
                packet_delay,
                pause,
                random,
            ))),
        };
        let task = tx_scheduler(
            rig.out.receiver(),
            leak(crate::OutgoingRoom::new()),
            rig.state.receiver(),
            rig.tx.sender(),
            CurrentConfiguration::of(rig.configuration).unwrap(),
            seed,
        );
        match select(task, test(rig)).await {
            Either::First(()) => panic!("the scheduler ended"),
            Either::Second(result) => result,
        }
    }

    #[test]
    fn a_message_on_an_idle_channel_waits_a_random_time_within_the_maximum() {
        let mut delays = [0; 6];
        for (seed, delay) in delays.iter_mut().enumerate() {
            *delay = run(move || {
                with_scheduler(1, 400, seed as u64, |rig| async move {
                    let start = Instant::now();
                    rig.out.send(RadioMessage::request_echo_with(1)).await;
                    rig.tx.receive().await;
                    start.elapsed().as_millis()
                })
            });
        }
        let (min, max) = (delays.iter().min().unwrap(), delays.iter().max().unwrap());
        assert!(*max <= 480, "{delays:?}");
        assert!(max - min > 80, "{delays:?}");
    }

    #[test]
    fn a_receive_state_heard_while_sending_does_not_hold_back_the_next_message() {
        let second_after = run(|| {
            with_scheduler(300, 0, 1, |rig| async move {
                let start = Instant::now();
                let block = RadioMessage::add_block_with(1, 5, &[7; 300]).unwrap();
                rig.out.send(block).await;
                rig.tx.receive().await;
                // One packet is still to come: it holds back sending until 350 ms
                Timer::after_millis(50).await;
                rig.state.send(RxState::PacketedRxInProgress(1, 2)).await;
                rig.tx.receive().await;
                rig.out.send(RadioMessage::request_echo_with(1)).await;
                rig.tx.receive().await;
                start.elapsed().as_millis()
            })
        });
        // The second packet goes out at 300 ms, its pause ends at 600 ms
        assert!((600..750).contains(&second_after), "{second_after} ms");
    }

    #[test]
    fn zero_timing_values_send_at_once() {
        let elapsed = run(|| {
            with_scheduler(0, 0, 1, |rig| async move {
                let start = Instant::now();
                rig.state.send(RxState::PacketedRxInProgress(1, 2)).await;
                for _ in 0..3 {
                    rig.out.send(RadioMessage::request_echo_with(1)).await;
                    rig.tx.receive().await;
                }
                start.elapsed().as_millis()
            })
        });
        assert!(elapsed < 200, "{elapsed} ms");
    }

    #[test]
    fn the_end_of_a_reception_does_not_restart_the_random_delay() {
        let sent = run(|| {
            with_scheduler(1, 400, 3, |rig| async move {
                rig.out.send(RadioMessage::request_echo_with(1)).await;
                for _ in 0..60 {
                    Timer::after_millis(20).await;
                    rig.state.send(RxState::PacketedRxEnded).await;
                }
                rig.tx.try_receive().is_ok()
            })
        });
        assert!(sent);
    }

    #[test]
    fn a_message_without_packets_takes_no_time() {
        let elapsed = run(|| {
            with_pause(2, |rig| async move {
                let start = Instant::now();
                let nothing = [false; crate::RADIO_MAX_PACKET_COUNT];
                let empty = RadioMessage::add_block_with_packet_list(1, 5, &[7; 300], nothing);
                // The start counts as a transmission: both messages wait for the same moment
                rig.out.send(empty.unwrap()).await;
                rig.out.send(RadioMessage::request_echo_with(1)).await;
                rig.tx.receive().await;
                start.elapsed().as_millis()
            })
        });
        assert!(elapsed < 3500, "{elapsed} ms");
    }

    #[test]
    fn a_device_that_is_behind_loses_no_packet_and_blocks_no_receive_state() {
        let indices = run(|| {
            with_scheduler(0, 0, 1, |rig| async move {
                let block = || RadioMessage::add_block_with(1, 5, &[7; 2000]).unwrap();
                let packets = block().get_packet_count();
                let messages = crate::TX_PACKET_QUEUE_SIZE / packets + 1;
                let send = async {
                    for _ in 0..messages {
                        rig.out.send(block()).await;
                    }
                };
                let device = async {
                    while !rig.tx.is_full() {
                        Timer::after_millis(5).await;
                    }
                    Timer::after_millis(50).await;
                    // More than the queue of the states holds: the scheduler still takes them
                    for _ in 0..2 * crate::RX_STATE_QUEUE_SIZE {
                        rig.state.send(RxState::PacketedRxEnded).await;
                    }
                    let mut indices = Vec::new();
                    for _ in 0..messages * packets {
                        indices.push(rig.tx.receive().await.packet_index() as usize);
                    }
                    (indices, packets)
                };
                embassy_futures::join::join(send, device).await.1
            })
        });
        let (indices, packets) = indices;
        assert!(indices
            .iter()
            .enumerate()
            .all(|(i, index)| *index == i % packets));
    }

    #[test]
    fn a_new_pause_counts_for_the_next_message_only() {
        let (running, later) = run(|| {
            with_pause(1, |rig| async move {
                let message = || RadioMessage::request_echo_with(1);
                rig.out.send(message()).await;
                rig.tx.receive().await;
                let start = Instant::now();
                rig.out.send(message()).await;
                // The scheduler has taken it and waits
                while !rig.out.is_empty() {
                    embassy_futures::yield_now().await;
                }
                rig.configuration.sender().send(pace(0, 0, 0));
                rig.tx.receive().await;
                let running = start.elapsed().as_millis();
                rig.out.send(message()).await;
                rig.tx.receive().await;
                (running, start.elapsed().as_millis() - running)
            })
        });
        assert!(running >= 900 && later < 500, "{running} {later}");
    }
}
