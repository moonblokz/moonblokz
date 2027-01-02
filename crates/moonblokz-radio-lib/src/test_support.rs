//! Helpers for tests of the tasks, which need an Embassy executor for their timers

use crate::{RadioConfiguration, ScoringMatrix};
use core::future::Future;
use core::pin::Pin;
use std::boxed::Box;
use std::sync::mpsc;

/// Takes every record, so that the arguments of the log lines are evaluated in tests too
struct TestLogger;

impl log::Log for TestLogger {
    fn enabled(&self, _: &log::Metadata) -> bool {
        true
    }
    fn log(&self, _: &log::Record) {}
    fn flush(&self) {}
}

/// Turns every log level on
pub(crate) fn log_everything() {
    let _ = log::set_logger(&TestLogger);
    log::set_max_level(log::LevelFilter::Trace);
}

/// A value that lives as long as the test program, for the queues of the tasks
pub(crate) fn leak<T>(value: T) -> &'static T {
    Box::leak(Box::new(value))
}

/// Echo interval in minutes, its target in seconds, gathering time in minutes and delay per relay
/// position in seconds, with a retry interval of 200 s and no delay before sending
pub(crate) fn configuration(
    [echo, target, gathering, position]: [u16; 4],
    scoring_matrix: ScoringMatrix,
) -> RadioConfiguration {
    RadioConfiguration {
        delay_between_tx_packets: 0,
        delay_between_tx_messages: 0,
        echo_request_minimal_interval: echo,
        echo_messages_target_interval: target as u8,
        echo_gathering_timeout: gathering as u8,
        relay_position_delay: position as u8,
        scoring_matrix,
        retry_interval_for_missing_packets: 200,
        tx_maximum_random_delay: 0,
    }
}

#[embassy_executor::task(pool_size = 64)]
async fn run_boxed(future: Pin<Box<dyn Future<Output = ()>>>) {
    future.await
}

/// Runs a future on an executor of its own thread and returns its result
///
/// A panic in the future fails the test.
pub(crate) fn run<T: Send + 'static, F: Future<Output = T> + 'static>(
    make: impl FnOnce() -> F + Send + 'static,
) -> T {
    log_everything();
    let (sender, receiver) = mpsc::channel();
    std::thread::Builder::new()
        .stack_size(8 * 1024 * 1024)
        .spawn(move || {
            let executor: &'static mut embassy_executor::Executor =
                Box::leak(Box::new(embassy_executor::Executor::new()));
            executor.run(|spawner| {
                let future = async move {
                    let _ = sender.send(make().await);
                };
                spawner.spawn(run_boxed(Box::pin(future))).unwrap();
            })
        })
        .unwrap();
    receiver
        .recv_timeout(std::time::Duration::from_secs(60))
        .expect("the future panicked or did not end")
}
