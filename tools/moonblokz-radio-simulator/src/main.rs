//! # MoonBlokz Radio Simulator - Main Entry Point
//!
//! This is the main entry point for the MoonBlokz Radio Simulator, a desktop application
//! that simulates radio network behavior for testing the MoonBlokz mesh protocol.
//!
//! ## Purpose
//!
//! The simulator validates multi-node mesh networking behavior without requiring physical
//! hardware deployment. It runs hundreds of simulated nodes in a single process, each
//! executing the same embedded codebase used in real radio modules.
//!
//! ## Architecture Overview
//!
//! The application has two main components running on separate threads:
//!
//! 1. **UI Thread (main)**: Runs the egui/eframe GUI on the main thread (required for macOS).
//!    Displays:
//!    - Top panel: System metrics and simulation controls (speed, pause)
//!    - Right panel: Node inspector showing detailed message streams
//!    - Central map: Visual representation of nodes, obstacles, and radio transmissions
//!
//! 2. **Embassy Executor Thread**: Runs the async simulation tasks and steps their clock
//!    (`runner.rs`). Manages all simulated nodes and the central network coordination task.
//!
//! With `--port` a control port is open (`remote`); with `--headless` there is no window.
//!
//! ## Communication Channels
//!
//! Two bounded channels coordinate between the UI and simulation:
//! - `UIRefreshChannel`: Network → UI updates (node states, metrics, events)
//! - `CommandSender`: UI and control port → run loop (load scene, select node, start measurement)
//!
//! ## Design Rationale
//!
//! This lightweight multi-node simulation architecture avoids the overhead of VM-based
//! emulation while preserving the exact async task model, timing logic, and radio behavior
//! from the embedded codebase. It enables rapid iteration, large-scale testing, and
//! controlled experiments with arbitrary topologies without deploying physical hardware.

use eframe::egui;
use embassy_sync::blocking_mutex::raw::CriticalSectionRawMutex;
use env_logger::Builder;
use log::{LevelFilter, error, info};
use std::process::ExitCode;
use std::thread;

mod analyzer;
mod common;
mod control;
mod remote;
mod runner;
mod simulation;
mod time_driver;
mod ui;

use runner::{Recording, Runner};

/// Capacity of the UI refresh channel (network → UI).
/// Large enough to handle bursts of node updates without blocking the simulation.
pub const UI_REFRESH_CHANNEL_SIZE: usize = 500;
/// Bounded channel for sending UI state updates from the network task to the UI.
pub type UIRefreshQueue = embassy_sync::channel::Channel<
    CriticalSectionRawMutex,
    ui::UIRefreshState,
    UI_REFRESH_CHANNEL_SIZE,
>;
/// Receiver side of the UI refresh channel.
pub type UIRefreshQueueReceiver = embassy_sync::channel::Receiver<
    'static,
    CriticalSectionRawMutex,
    ui::UIRefreshState,
    UI_REFRESH_CHANNEL_SIZE,
>;
/// Sender side of the UI refresh channel.
pub type UIRefreshQueueSender = embassy_sync::channel::Sender<
    'static,
    CriticalSectionRawMutex,
    ui::UIRefreshState,
    UI_REFRESH_CHANNEL_SIZE,
>;

/// Capacity of the analyzer's command channel (run loop → analyzer).
/// Smaller than refresh channel as user commands are infrequent.
pub const UI_COMMAND_CHANNEL_SIZE: usize = 100;
/// Bounded channel for handing commands of the UI to the analyzer.
pub type UICommandQueue =
    embassy_sync::channel::Channel<CriticalSectionRawMutex, ui::UICommand, UI_COMMAND_CHANNEL_SIZE>;
/// Receiver side of the UI command channel.
pub type UICommandQueueReceiver = embassy_sync::channel::Receiver<
    'static,
    CriticalSectionRawMutex,
    ui::UICommand,
    UI_COMMAND_CHANNEL_SIZE,
>;
/// Sender side of the UI command channel.
pub type UICommandQueueSender = embassy_sync::channel::Sender<
    'static,
    CriticalSectionRawMutex,
    ui::UICommand,
    UI_COMMAND_CHANNEL_SIZE,
>;

/// Embedded PNG icon data for the application window.
const APP_ICON_BYTES: &[u8] = include_bytes!("../icons/moonblokz_icon.png");

/// Load and decode the application icon from embedded PNG data.
///
/// # Returns
///
/// `Some(IconData)` if the icon loads successfully, `None` if decoding fails.
/// Failure is logged but non-fatal (the app will run without a custom icon).
fn load_app_icon() -> Option<egui::IconData> {
    match image::load_from_memory(APP_ICON_BYTES) {
        Ok(img) => {
            let rgba = img.to_rgba8();
            let (width, height) = (rgba.width(), rgba.height());
            Some(egui::IconData {
                rgba: rgba.into_raw(),
                width,
                height,
            })
        }
        Err(err) => {
            error!("Failed to decode embedded app icon: {err}");
            None
        }
    }
}

const USAGE: &str = "\
moonblokz-radio-simulator [--port <n> [--headless]] [--seed <n>] [--replay <file>]
moonblokz-radio-simulator send [--port <n>] '<command>' ...

  --port <n>       open the control port on 127.0.0.1; 0 takes a free one and prints it
  --headless       no window; needs --port
  --seed <n>       seed of the simulation; without it one is drawn
  --replay <file>  repeat a recording
  send             send commands to a running simulator (port 7440 if none is named)";

/// How the program was asked to run.
#[derive(Debug, Default, PartialEq)]
struct Options {
    port: Option<u16>,
    headless: bool,
    seed: Option<u64>,
    replay: Option<String>,
}

impl Options {
    fn read(mut arguments: impl Iterator<Item = String>) -> Result<Self, String> {
        fn value<T: std::str::FromStr>(
            option: &str,
            arguments: &mut impl Iterator<Item = String>,
        ) -> Result<Option<T>, String> {
            let value = arguments.next().and_then(|text| text.parse().ok());
            value
                .map(Some)
                .ok_or_else(|| format!("{option} needs a valid value"))
        }
        let mut options = Self::default();
        while let Some(option) = arguments.next() {
            match option.as_str() {
                "--port" => options.port = value("--port", &mut arguments)?,
                "--headless" => options.headless = true,
                "--seed" => options.seed = value("--seed", &mut arguments)?,
                "--replay" => options.replay = value("--replay", &mut arguments)?,
                other => return Err(format!("Unknown option {other}")),
            }
        }
        if options.headless && options.port.is_none() {
            return Err("--headless needs --port: nothing could control it".to_string());
        }
        if options.replay.is_some() && options.seed.is_some() {
            return Err("--replay brings its own seed".to_string());
        }
        Ok(options)
    }
}

/// Sends commands to another running simulator.
fn send(mut arguments: Vec<String>) -> ExitCode {
    let mut port = remote::client::DEFAULT_PORT;
    if arguments.first().is_some_and(|first| first == "--port") {
        let Some(number) = arguments.get(1).and_then(|text| text.parse().ok()) else {
            return failed("--port needs a valid value");
        };
        port = number;
        arguments.drain(..2);
    }
    if arguments.is_empty() {
        return failed(USAGE);
    }
    remote::client::send(port, &arguments)
}

fn main() -> ExitCode {
    let mut arguments = std::env::args().skip(1).peekable();
    match arguments.peek().map(String::as_str) {
        Some("send") => return send(arguments.skip(1).collect()),
        Some("--help" | "-h") => {
            println!("{USAGE}");
            return ExitCode::SUCCESS;
        }
        _ => {}
    }
    let options = match Options::read(arguments) {
        Ok(options) => options,
        Err(error) => return failed(&format!("{error}\n\n{USAGE}")),
    };

    // Initialize log capture buffer before setting up the logger
    simulation::log_capture::init_log_capture();

    // Build the env_logger without initializing it
    let env_logger = Builder::new()
        .filter_level(LevelFilter::Info)
        .filter(Some("moonblokz_radio_simulator"), LevelFilter::Debug)
        .filter(Some("moonblokz_radio_lib"), LevelFilter::Info)
        .build();

    // Wrap it in our TeeLogger that captures the nodes' logs
    let tee_logger = simulation::log_capture::TeeLogger::new(env_logger);
    let max_level = tee_logger.filter();

    // Set the global logger
    log::set_boxed_logger(Box::new(tee_logger)).expect("Failed to set logger");
    log::set_max_level(max_level);

    info!("Starting up");

    let replay = match options.replay.as_deref().map(Recording::read).transpose() {
        Ok(replay) => replay,
        Err(error) => return failed(&error),
    };

    // INTENTIONAL LEAK: the channel between the run loop and the window lives as
    // long as the program; Embassy needs it to be 'static.
    let window = (!options.headless).then(|| {
        let channel: &'static UIRefreshQueue = Box::leak(Box::new(UIRefreshQueue::new()));
        channel
    });
    let window_tx = window.map(|channel| channel.sender());
    let (command_tx, command_rx) = runner::command_queue();

    if let Some(port) = options.port {
        match remote::port::open(port, command_tx.clone()) {
            // the only line on standard output: a script reads the number
            Ok(port) => println!("{port}"),
            Err(error) => return failed(&format!("The control port {port} is not free: {error}")),
        }
    }

    let seed = options.seed.unwrap_or_else(rand::random);
    // Large stack size (192 MB) is needed to accommodate the state of hundreds or thousands
    // of simulated nodes, each with their own async tasks and queues.
    let run_loop = thread::Builder::new()
        .stack_size(192 * 1024 * 1024)
        .name("embassy-executor".to_string())
        .spawn(move || {
            Runner::new(command_rx, window_tx, seed, replay).run();
        })
        .expect("failed to spawn embassy thread");

    let Some(window) = window else {
        // it ends only with a panic, which has printed its message
        let _ = run_loop.join();
        return ExitCode::FAILURE;
    };
    let ui_refresh_rx = window.receiver();

    // Start the GUI on the main thread (required on macOS for AppKit integration).
    // Configure the window with minimum size and custom icon.
    let mut viewport = egui::ViewportBuilder::default().with_min_inner_size([1000.0, 800.0]);
    if let Some(icon) = load_app_icon() {
        viewport = viewport.with_icon(icon);
    }
    let native_options = eframe::NativeOptions {
        viewport,
        ..Default::default()
    };
    // Run the eframe event loop with our AppState managing UI updates
    let ended = eframe::run_native(
        "MoonBlokz Radio Simulator/Analyzer",
        native_options,
        Box::new(move |cc| {
            Ok::<_, Box<dyn std::error::Error + Send + Sync>>(Box::new(ui::AppState::new(
                ui_refresh_rx,
                command_tx,
                cc.storage,
            )))
        }),
    );
    if let Err(error) = ended {
        return failed(&format!("The window could not be opened: {error}"));
    }
    ExitCode::SUCCESS
}

fn failed(error: &str) -> ExitCode {
    eprintln!("{error}");
    ExitCode::FAILURE
}

#[cfg(test)]
mod tests {
    use super::*;

    fn read(line: &str) -> Result<Options, String> {
        Options::read(line.split_whitespace().map(str::to_string))
    }

    #[test]
    fn options_are_read() {
        assert_eq!(read(""), Ok(Options::default()));
        let all = Options {
            port: Some(0),
            headless: true,
            seed: Some(u64::MAX),
            replay: None,
        };
        assert_eq!(
            read("--headless --seed 18446744073709551615 --port 0"),
            Ok(all)
        );
    }

    #[test]
    fn what_makes_no_sense_is_refused() {
        for line in [
            "--headless",
            "--port",
            "--port 65536",
            "--seed x",
            "--prot 1",
            "--replay",
            "--replay a.json --seed 1",
        ] {
            assert!(read(line).is_err(), "{line}");
        }
    }
}
