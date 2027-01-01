"""Story 12.18, create-story: how far do two simulator runs with one seed agree?

Patches a throwaway COPY of the repository (never the repository itself):
    probe_seed.py <copy>      the copy holds crates/moonblokz-radio-lib and tools/moonblokz-radio-simulator
    cd <copy>/tools/moonblokz-radio-simulator && cargo build --release
Run: PROBE_SCENE=<scene> PROBE_SEED=<n> PROBE_NODE=<id> PROBE_TRACE=<file> [PROBE_CLOCK=stepped] [PROBE_PACED=1] [PROBE_FULL_AIRTIME=1] [PROBE_CAPTURE_LATER=1] [PROBE_LOCK=1]
     [PROBE_UNTIL=<virtual seconds>] target/release/moonblokz-radio-simulator
"""
import sys
ROOT = sys.argv[1]
SIM = ROOT + '/tools/moonblokz-radio-simulator/'


def patch(path, *pairs):
    s = open(path).read()
    for old, new, count in pairs:
        assert count is None or s.count(old) == count, (path, old, s.count(old))
        s = s.replace(old, new)
    open(path, 'w').write(s)


# Own executor loop: the library's simulator device must not bring embassy's desktop executor.
patch(ROOT + '/crates/moonblokz-radio-lib/Cargo.toml',
      ('std=["embassy-executor/arch-std","embassy-executor/executor-thread",', 'std=[', 1))
patch(SIM + 'Cargo.toml',
      ('features = ["arch-std","executor-thread"]', 'features = []', 1))

# One seeded source for the shadowing of the channel.
patch(SIM + 'src/simulation/signal_calculations.rs',
      ('use rand::thread_rng;', '', 1),
      ('let mut rng = thread_rng();\n        normal.sample(&mut rng)',
       'crate::probe::with_rng(|rng| normal.sample(rng))', 1))

# Nodes in a fixed order; packets counted that are evaluated before their airtime is over.
patch(SIM + 'src/simulation/network.rs',
      ('std::collections::HashMap<u32, Node>', 'HashMap<u32, Node>', 1),
      ('HashMap', 'BTreeMap', None),
      # a clock that stops exactly at the end of the window would wait for it forever
      ('if cad_item.end_time < now {', 'if cad_item.end_time <= now {', 1),
      ('retain(|item| item.end_time >= now)', 'retain(|item| item.end_time > now)', 1),
      ('.find(|(_, p)| !p.processed)',
       '.find(|(_, p)| !p.processed && (!crate::probe::full_airtime() || p.start_time + p.airtime <= Instant::now()))', 1),
      ('    node.airtime_waiting_packets[packet_index].processed = true;\n',
       '    node.airtime_waiting_packets[packet_index].processed = true;\n'
       '    crate::probe::evaluated(packet_end);\n', 1),
      # the rule as its comment says it: the LATER packet is the stronger one
      ('packet_rssi - other_packet.rssi > CAPTURE_THRESHOLD',
       '(if crate::probe::capture_later() { other_packet.rssi - packet_rssi } else { packet_rssi - other_packet.rssi }) > CAPTURE_THRESHOLD', 1),
      # the earlier packet holds the receiver if it can be received, unless the later one is much stronger
      ('if other_start < packet_start && other_packet.rssi > snr_limit {',
       'if other_start < packet_start && (if crate::probe::lock() {\n'
       '                other_packet.rssi - scene.path_loss_parameters.noise_floor > snr_limit && packet_rssi - other_packet.rssi <= CAPTURE_THRESHOLD\n'
       '            } else { other_packet.rssi > snr_limit }) {', 1),
      ('    // Find target receivers within range and not occluded\n',
       '    crate::probe::sent(node_id, packet.message_type());\n', 1))

# A clock that is set instead of measured.
patch(SIM + 'src/time_driver.rs',
      ('        let v = map_real_to_virtual(real_now());\n        v\n',
       '        if crate::probe::stepped() { return STEPPED_NOW.load(std::sync::atomic::Ordering::SeqCst); }\n'
       '        map_real_to_virtual(real_now())\n', 1),
      ('        ensure_scheduler_thread();\n', '        if !crate::probe::stepped() { ensure_scheduler_thread(); }\n', 1),
      ('struct ScaledDriver;\n', '''struct ScaledDriver;

static STEPPED_NOW: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

pub fn next_deadline_ticks() -> u64 { *sched().lock().unwrap().queue.first_key_value().expect("nobody waits").0 }

/// Jumps to the next deadline and wakes who waits for it.
pub fn step() {
    let wakers = {
        let mut s = sched().lock().unwrap();
        let (at, wakers) = s.queue.pop_first().expect("nobody waits for anything");
        STEPPED_NOW.fetch_max(at, std::sync::atomic::Ordering::SeqCst);
        wakers
    };
    wakers.into_iter().for_each(Waker::wake);
}
''', 1))

patch(SIM + 'src/main.rs',
      ('use embassy_executor::{Executor, Spawner};', 'use embassy_executor::{Spawner, raw::Executor};', 1),
      ('mod ui;\n', 'mod ui;\nmod probe;\n', 1),
      ('Box::leak(Box::new(Executor::new()));\n            executor.run(|spawner| embassy_init(spawner, ui_refresh_tx, ui_command_rx));',
       'Box::leak(Box::new(Executor::new(std::ptr::null_mut())));\n'
       '            embassy_init(executor.spawner(), ui_refresh_tx, ui_command_rx);\n'
       '            probe::run(executor, ui_refresh_rx, ui_command_tx)', 1),
      ('    // Start the GUI on the main thread (required on macOS',
       '    _embassy_handle.join().unwrap();\n    return;\n    #[allow(unreachable_code)]\n'
       '    // Start the GUI on the main thread (required on macOS', 1))

open(SIM + 'src/probe.rs', 'w').write(r'''
use crate::ui::{UICommand, UIRefreshState};
use embassy_time::Instant;
use rand::{SeedableRng, rngs::StdRng};
use std::io::Write;
use std::sync::{Condvar, LazyLock, Mutex};

fn env(name: &str) -> Option<String> { std::env::var(name).ok() }
pub fn stepped() -> bool { static V: LazyLock<bool> = LazyLock::new(|| env("PROBE_CLOCK").as_deref() == Some("stepped")); *V }
pub fn paced() -> bool { static V: LazyLock<bool> = LazyLock::new(|| env("PROBE_PACED").is_some()); *V }
pub fn capture_later() -> bool { static V: LazyLock<bool> = LazyLock::new(|| env("PROBE_CAPTURE_LATER").is_some()); *V }
pub fn lock() -> bool { static V: LazyLock<bool> = LazyLock::new(|| env("PROBE_LOCK").is_some()); *V }
pub fn full_airtime() -> bool { static V: LazyLock<bool> = LazyLock::new(|| env("PROBE_FULL_AIRTIME").is_some()); *V }

static RNG: LazyLock<Mutex<StdRng>> = LazyLock::new(|| Mutex::new(StdRng::seed_from_u64(env("PROBE_SEED").unwrap().parse().unwrap())));
pub fn with_rng<T>(f: impl FnOnce(&mut StdRng) -> T) -> T { f(&mut RNG.lock().unwrap()) }

static TRACE: LazyLock<Mutex<std::io::BufWriter<std::fs::File>>> =
    LazyLock::new(|| Mutex::new(std::io::BufWriter::new(std::fs::File::create(env("PROBE_TRACE").unwrap()).unwrap())));
pub fn sent(node: u32, kind: u8) { writeln!(TRACE.lock().unwrap(), "{} {node} {kind}", Instant::now().as_millis()).unwrap(); }

// evaluated packets, those evaluated early, sum and maximum of the missing ms
static EARLY: Mutex<(u64, u64, u64, u64)> = Mutex::new((0, 0, 0, 0));
pub fn evaluated(end: Instant) {
    let missing = end.saturating_duration_since(Instant::now()).as_millis();
    let mut e = EARLY.lock().unwrap();
    e.0 += 1;
    if missing > 0 { e.1 += 1; e.2 += missing; e.3 = e.3.max(missing); }
}

static PENDED: (Mutex<bool>, Condvar) = (Mutex::new(false), Condvar::new());
#[unsafe(export_name = "__pender")]
fn pender(_: *mut ()) { *PENDED.0.lock().unwrap() = true; PENDED.1.notify_one(); }

pub fn run(executor: &'static embassy_executor::raw::Executor, rx: crate::UIRefreshQueueReceiver, tx: crate::UICommandQueueSender) {
    let until: u64 = env("PROBE_UNTIL").map_or(400, |v| v.parse().unwrap());
    let started = std::time::Instant::now();
    if !stepped() { crate::time_driver::set_simulation_speed_percent(1000); }
    tx.try_send(UICommand::LoadFile(env("PROBE_SCENE").unwrap())).unwrap();
    let (mut asked, mut totals, mut reached) = (false, (0, 0, 0), Vec::new());
    loop {
        loop {
            if std::mem::take(&mut *PENDED.0.lock().unwrap()) { unsafe { executor.poll() }; } else { break; }
            while let Ok(event) = rx.try_receive() {
                match event {
                    UIRefreshState::NodeReachedInMeasurement(_, 1000) => reached.push(Instant::now().as_millis() - 280_000),
                    UIRefreshState::RadioMessagesCountUpdated(a, b, c) => totals = (a, b, c),
                    UIRefreshState::Alert(text) => panic!("{text}"),
                    _ => {}
                }
            }
        }
        let now = Instant::now().as_secs();
        if !asked && now >= 280 { asked = true; tx.try_send(UICommand::StartMeasurement(env("PROBE_NODE").unwrap().parse().unwrap(), 1000)).unwrap(); continue; }
        if now >= until { break; }
        if stepped() {
            if paced() { // ten times real speed
                let due = std::time::Duration::from_micros(Instant::from_ticks(crate::time_driver::next_deadline_ticks()).as_micros() / 10);
                std::thread::sleep(due.saturating_sub(started.elapsed()));
            }
            crate::time_driver::step();
        } else {
            let guard = PENDED.0.lock().unwrap();
            drop(PENDED.1.wait_while(guard, |p| !*p).unwrap());
        }
    }
    TRACE.lock().unwrap().flush().unwrap();
    let at = |share: usize| reached.get((99 * share).div_ceil(100) - 1).copied();
    println!("RESULT reached {} ms to 50/90/100 % {:?} {:?} {:?} sent/received/collided {totals:?} evaluated/early/sum/max ms {:?} real s {:.1}",
        reached.len(), at(50), at(90), at(100), EARLY.lock().unwrap(), started.elapsed().as_secs_f32());
}
''')
