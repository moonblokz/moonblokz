//! Helpers for tests of the tasks, which need an Embassy executor for their timers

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
