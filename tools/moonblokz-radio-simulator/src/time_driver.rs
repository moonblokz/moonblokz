//! The stepped clock: virtual time of the whole program (DEC-694).
//!
//! Virtual time does not follow the computer's clock. It stands still while any
//! task has work, and then jumps to the next deadline. The time a computation
//! takes on this computer is therefore never part of a virtual time, and a run
//! with the same seed and the same commands is the same run.
//!
//! With a speed in percent the jump waits until it is due in real time. Between
//! two deadlines time then moves on in small steps, so that the window and the
//! arrival of a command see a present time. No task sees these steps: a task
//! runs only when a deadline or a command wakes it.
//!
//! If the computer is too slow for the chosen speed, the simulation runs slower.
//! It does not try to catch up.
//!
//! The loop that steps the clock is in `runner.rs`.

use core::task::Waker;
use embassy_time_driver::{Driver, TICK_HZ, time_driver_impl};
use std::collections::BTreeMap;
use std::sync::{Mutex, MutexGuard};
use std::time::{Duration, Instant as StdInstant};

/// A jump that comes later than this counts as lost time.
const TOLERANCE: Duration = Duration::from_millis(20);
/// The fastest and the slowest speed in percent of real time.
pub const SPEED_RANGE: std::ops::RangeInclusive<u32> = 1..=1000;

/// How fast virtual time runs.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Speed {
    /// Percent of real time.
    Percent(u32),
    /// Not held back at all.
    Max,
}

/// What [`Clock::advance`] did.
#[derive(Debug, PartialEq, Eq)]
pub enum Step {
    /// Time has jumped to the next deadline or to the limit.
    Moved,
    /// The next deadline is not due yet; it will be after this real time.
    Wait(Duration),
    /// Time stands still, or nobody waits for anything.
    Idle,
}

pub struct Clock {
    now: u64,
    /// Who waits for which deadline. Within a deadline in order of registration.
    queue: BTreeMap<u64, Vec<Waker>>,
    speed: Speed,
    paused: bool,
    /// A real time and the virtual time that belongs to it.
    anchor: Option<(StdInstant, u64)>,
    /// Real time the computer was too slow by, since it was last asked for.
    lost: Duration,
}

impl Clock {
    const fn new() -> Self {
        Self {
            now: 0,
            queue: BTreeMap::new(),
            speed: Speed::Percent(100),
            paused: true,
            anchor: None,
            lost: Duration::ZERO,
        }
    }

    pub fn now(&self) -> u64 {
        self.now
    }

    /// As at the start of the program, for the next test.
    #[cfg(test)]
    pub fn reset(&mut self) {
        *self = Self::new();
    }

    pub fn speed(&self) -> Speed {
        self.speed
    }

    pub fn is_paused(&self) -> bool {
        self.paused
    }

    /// Changes the speed, or stops and starts time.
    ///
    /// The window does this from its own thread, perhaps while a task runs. So the
    /// present time does not move here: only the run loop moves it.
    fn set(&mut self, speed: Speed, paused: bool) {
        self.speed = speed;
        self.paused = paused;
        self.anchor = None;
    }

    /// Whether somebody waits for the present time or for an earlier one.
    pub fn is_due(&self) -> bool {
        self.queue.keys().next().is_some_and(|at| *at <= self.now)
    }

    /// Takes everybody who waits for the present time or for an earlier one.
    fn take_due(&mut self) -> Vec<Waker> {
        let mut due = Vec::new();
        while let Some(entry) = self.queue.first_entry()
            && *entry.key() <= self.now
        {
            due.append(&mut entry.remove());
        }
        due
    }

    /// Moves time towards the next deadline, but never beyond `limit`.
    pub fn advance(&mut self, limit: Option<u64>, real: StdInstant) -> Step {
        // `u64::MAX` is how a task waits for nothing
        let deadline = self
            .queue
            .keys()
            .next()
            .copied()
            .filter(|at| *at < u64::MAX);
        if self.paused {
            return Step::Idle;
        }
        let Some(target) = deadline.into_iter().chain(limit).min() else {
            // Nobody waits (the end of a visualized log), but time goes on.
            if self.speed == Speed::Max {
                return Step::Idle;
            }
            self.anchor.get_or_insert((real, self.now));
            self.drift(real);
            return Step::Wait(Duration::MAX);
        };
        if let Speed::Percent(percent) = self.speed {
            let (anchor_real, anchor_virtual) = *self.anchor.get_or_insert((real, self.now));
            let due = anchor_real + real_duration(target.saturating_sub(anchor_virtual), percent);
            if due > real {
                let before = self.now;
                self.drift(real);
                // just before the target: reaching it belongs to the jump
                self.now = self.now.min(target.saturating_sub(1)).max(before);
                return Step::Wait(due - real);
            }
            let late = real - due;
            if late > TOLERANCE {
                self.lost += late;
                self.anchor = Some((real, target));
            }
        }
        self.now = self.now.max(target);
        Step::Moved
    }

    /// Lets time follow real time up to just before the next deadline.
    fn drift(&mut self, real: StdInstant) {
        let (Speed::Percent(percent), false, Some((anchor_real, anchor_virtual))) =
            (self.speed, self.paused, self.anchor)
        else {
            return;
        };
        let elapsed = real.saturating_duration_since(anchor_real).as_nanos();
        let ticks = elapsed * u128::from(percent) * u128::from(TICK_HZ) / 100_000_000_000;
        let before_next = self
            .queue
            .keys()
            .next()
            .map_or(u64::MAX, |at| at.saturating_sub(1));
        self.now = self
            .now
            .max((anchor_virtual + ticks as u64).min(before_next));
    }

    /// The time lost since the last call.
    pub fn take_lost(&mut self) -> Duration {
        std::mem::take(&mut self.lost)
    }

    fn wait_for(&mut self, at: u64, waker: &Waker) {
        let waiting = self.queue.entry(at).or_default();
        if !waiting.iter().any(|known| known.will_wake(waker)) {
            waiting.push(waker.clone());
        }
    }
}

/// How long so many ticks take at a speed in percent.
fn real_duration(ticks: u64, percent: u32) -> Duration {
    let nanos = u128::from(ticks) * 100_000_000_000 / (u128::from(TICK_HZ) * u128::from(percent));
    Duration::from_nanos(u64::try_from(nanos).unwrap_or(u64::MAX))
}

static CLOCK: Mutex<Clock> = Mutex::new(Clock::new());

/// The clock of the program.
pub fn clock() -> MutexGuard<'static, Clock> {
    CLOCK.lock().unwrap()
}

/// Wakes everybody whose deadline has come. Without the lock: waking may ask the time.
pub fn wake_due() {
    let due = clock().take_due();
    due.into_iter().for_each(Waker::wake);
}

/// Sets the speed; time that stands still goes on standing still.
pub fn set_speed(speed: Speed) {
    let mut clock = clock();
    let paused = clock.is_paused();
    clock.set(speed, paused);
    drop(clock);
    crate::runner::notify();
}

/// Stops time or lets it run.
pub fn set_paused(paused: bool) {
    let mut clock = clock();
    let speed = clock.speed();
    clock.set(speed, paused);
    drop(clock);
    crate::runner::notify();
}

struct SteppedDriver;

impl Driver for SteppedDriver {
    fn now(&self) -> u64 {
        clock().now()
    }

    fn schedule_wake(&self, at: u64, waker: &Waker) {
        clock().wait_for(at, waker);
    }
}

time_driver_impl!(static DRIVER: SteppedDriver = SteppedDriver);

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::Arc;
    use std::sync::atomic::{AtomicU32, Ordering};

    struct Counter(AtomicU32);
    impl std::task::Wake for Counter {
        fn wake(self: Arc<Self>) {
            self.0.fetch_add(1, Ordering::SeqCst);
        }
    }

    fn waker() -> (Arc<Counter>, Waker) {
        let counter = Arc::new(Counter(AtomicU32::new(0)));
        (counter.clone(), Waker::from(counter))
    }

    fn running(speed: Speed) -> Clock {
        let mut clock = Clock::new();
        clock.set(speed, false);
        clock
    }

    #[test]
    fn time_jumps_from_deadline_to_deadline() {
        let real = StdInstant::now();
        let mut clock = running(Speed::Max);
        for at in [300, 100, 200] {
            clock.wait_for(at, &waker().1);
        }
        for at in [100, 200, 300] {
            assert_eq!(clock.advance(None, real), Step::Moved);
            assert_eq!(clock.now(), at);
            assert_eq!(clock.take_due().len(), 1);
        }
        assert_eq!(clock.advance(None, real), Step::Idle);
    }

    /// Time never goes back, and a deadline in the past is due at once.
    #[test]
    fn a_deadline_in_the_past_is_due_now() {
        let real = StdInstant::now();
        let mut clock = running(Speed::Max);
        assert_eq!(clock.advance(Some(500), real), Step::Moved);
        clock.wait_for(200, &waker().1);
        assert!(clock.is_due());
        assert_eq!(clock.take_due().len(), 1);
        assert_eq!(clock.now(), 500);
    }

    #[test]
    fn a_limit_stops_before_the_next_deadline() {
        let real = StdInstant::now();
        let mut clock = running(Speed::Max);
        clock.wait_for(1000, &waker().1);
        assert_eq!(clock.advance(Some(400), real), Step::Moved);
        assert_eq!(clock.now(), 400);
        assert!(!clock.is_due());
    }

    #[test]
    fn nobody_is_waited_for_at_the_end_of_time() {
        let real = StdInstant::now();
        let mut clock = running(Speed::Max);
        clock.wait_for(u64::MAX, &waker().1);
        assert_eq!(clock.advance(None, real), Step::Idle);
        assert_eq!(clock.now(), 0);
    }

    /// The window lets its drawings disappear by this clock.
    #[test]
    fn time_goes_on_when_nobody_waits() {
        let real = StdInstant::now();
        let mut clock = running(Speed::Percent(200));
        clock.advance(None, real);
        let step = clock.advance(None, real + Duration::from_secs(1));
        assert_eq!(step, Step::Wait(Duration::MAX));
        assert_eq!(clock.now(), 2_000_000);
    }

    #[test]
    fn time_stands_still_while_paused() {
        let real = StdInstant::now();
        let mut clock = running(Speed::Percent(100));
        clock.wait_for(1_000_000, &waker().1);
        clock.advance(None, real);
        clock.advance(None, real + Duration::from_millis(300));
        clock.set(Speed::Percent(100), true);
        assert_eq!(clock.now(), 300_000);
        let later = real + Duration::from_secs(9);
        assert_eq!(clock.advance(None, later), Step::Idle);
        clock.set(Speed::Percent(100), false);
        assert_eq!(
            clock.advance(None, later),
            Step::Wait(Duration::from_millis(700))
        );
        assert_eq!(clock.now(), 300_000);
    }

    /// At 200 % a second takes half a second, and up to the deadline time moves along.
    #[test]
    fn a_speed_holds_the_jump_back() {
        let real = StdInstant::now();
        let mut clock = running(Speed::Percent(200));
        clock.wait_for(1_000_000, &waker().1);
        assert_eq!(
            clock.advance(None, real),
            Step::Wait(Duration::from_millis(500))
        );
        clock.advance(None, real + Duration::from_millis(100));
        assert_eq!(clock.now(), 200_000);
        assert!(!clock.is_due());
        let due = real + Duration::from_millis(500);
        assert_eq!(clock.advance(None, due), Step::Moved);
        assert_eq!(clock.now(), 1_000_000);
        assert_eq!(clock.take_lost(), Duration::ZERO);
    }

    /// A change of speed does not move the present time, in either direction.
    #[test]
    fn a_change_of_speed_keeps_the_time() {
        let real = StdInstant::now();
        let mut clock = running(Speed::Percent(1000));
        clock.wait_for(3_600_000_000, &waker().1);
        clock.advance(None, real);
        let change = real + Duration::from_secs(60);
        clock.advance(None, change);
        clock.set(Speed::Percent(1), false);
        assert_eq!(clock.now(), 600_000_000);
        clock.advance(None, change);
        clock.advance(None, change + Duration::from_secs(1));
        assert_eq!(clock.now(), 600_010_000);
    }

    /// The computer was busy for 2 s: the next deadline is not already due.
    #[test]
    fn a_slow_computer_makes_the_simulation_slower_not_late() {
        let real = StdInstant::now();
        let mut clock = running(Speed::Percent(100));
        clock.wait_for(100_000, &waker().1);
        clock.wait_for(600_000, &waker().1);
        clock.advance(None, real);
        let late = real + Duration::from_millis(2100);
        assert_eq!(clock.advance(None, late), Step::Moved);
        assert_eq!(clock.now(), 100_000);
        clock.take_due();
        assert_eq!(
            clock.advance(None, late),
            Step::Wait(Duration::from_millis(500))
        );
        assert_eq!(clock.take_lost(), Duration::from_secs(2));
    }

    #[test]
    fn one_waiter_is_woken_once() {
        let (counter, waker) = waker();
        let mut clock = running(Speed::Max);
        clock.wait_for(5, &waker);
        clock.wait_for(5, &waker);
        clock.advance(None, StdInstant::now());
        clock.take_due().into_iter().for_each(Waker::wake);
        assert_eq!(counter.0.load(Ordering::SeqCst), 1);
    }
}
