//! The loop that runs everything except the window.
//!
//! It polls the tasks until none has work left, and only then lets time move to
//! the next deadline (DEC-694). In between it takes the commands of the window
//! and of the control port. A command is therefore always carried out between
//! two moments of the simulation, and its virtual time says exactly when.
//!
//! Commands that act on the network are kept with this time. Together with the
//! scene and the seed they are the [`Recording`] of the run.

use embassy_executor::{Spawner, raw::Executor};
use embassy_sync::channel::TrySendError;
use embassy_time::{Duration, Instant};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::collections::VecDeque;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Condvar, Mutex, Weak, mpsc};
use std::time::{Duration as StdDuration, Instant as StdInstant};

use crate::analyzer::{self, AnalyzerMode};
use crate::remote::command::{Answer, Command, NamedSpeed, Request, SpeedSetting};
use crate::simulation::collector::{Collector, Events, MILESTONES, checksum};
use crate::simulation::log_capture::{drain_captured_logs, lost_lines};
use crate::simulation::network::{read_scene, start};
use crate::simulation::types::{NetworkCommand, NetworkCommandQueue, NetworkCommandSender};
use crate::time_driver::{self, SPEED_RANGE, Speed, Step, clock};
use crate::ui::{NodeInfo, OperatingMode, UICommand, UIRefreshState};
use crate::{UICommandQueue, UICommandQueueSender, UIRefreshQueueSender};

/// Commands that may wait to be taken by the loop.
const COMMAND_QUEUE_SIZE: usize = 100;
/// While time follows real time, it is brought up to date this often.
const TIME_SLICE: StdDuration = StdDuration::from_millis(20);

/// Why the loop should not sleep.
struct Signal {
    /// A task has work.
    tasks: bool,
    /// A command has come, or the clock was changed.
    other: bool,
}
static SIGNAL: Mutex<Signal> = Mutex::new(Signal {
    tasks: false,
    other: false,
});
static SIGNAL_CHANGED: Condvar = Condvar::new();

/// Embassy calls this when a task has work.
//
// SAFETY: `__pender` is the symbol `embassy-executor` declares and calls with
// this signature. No other crate of the program defines it: the executor's
// `arch-*` features, which would, are off.
#[unsafe(export_name = "__pender")]
fn pender(_context: *mut ()) {
    SIGNAL.lock().unwrap().tasks = true;
    SIGNAL_CHANGED.notify_one();
}

/// Wakes the loop, for a command or a change of the clock.
pub fn notify() {
    SIGNAL.lock().unwrap().other = true;
    SIGNAL_CHANGED.notify_one();
}

fn sleep(longest: Option<StdDuration>) {
    let signal = SIGNAL.lock().unwrap();
    let quiet = |signal: &mut Signal| !signal.tasks && !signal.other;
    let mut signal = match longest {
        Some(longest) => {
            SIGNAL_CHANGED
                .wait_timeout_while(signal, longest, quiet)
                .unwrap()
                .0
        }
        None => SIGNAL_CHANGED.wait_while(signal, quiet).unwrap(),
    };
    signal.other = false;
}

/// Hands commands to the loop. Used by the window and by the control port.
#[derive(Clone)]
pub struct CommandSender(mpsc::SyncSender<UICommand>);

impl CommandSender {
    /// The error says why the command was not taken.
    pub fn try_send(&self, command: UICommand) -> Result<(), String> {
        self.0.try_send(command).map_err(|error| match error {
            mpsc::TrySendError::Full(_) => "too many commands are waiting",
            mpsc::TrySendError::Disconnected(_) => "the simulator has stopped",
        })?;
        notify();
        Ok(())
    }
}

pub fn command_queue() -> (CommandSender, mpsc::Receiver<UICommand>) {
    let (sender, receiver) = mpsc::sync_channel(COMMAND_QUEUE_SIZE);
    (CommandSender(sender), receiver)
}

/// Everything that is needed to repeat a run with the same program.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct Recording {
    /// The program that made it.
    pub version: String,
    pub seed: u64,
    pub scene: String,
    /// Checksum of the scene file.
    pub scene_checksum: String,
    pub commands: Vec<RecordedCommand>,
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub struct RecordedCommand {
    /// Virtual time in ticks of the clock (µs).
    pub at: u64,
    #[serde(flatten)]
    pub command: NetworkCommand,
}

impl Recording {
    pub fn read(path: &str) -> Result<Self, String> {
        let data =
            std::fs::read(path).map_err(|err| format!("Error reading the recording: {err}"))?;
        let recording: Self = serde_json::from_slice(&data)
            .map_err(|err| format!("The recording is not valid: {err}"))?;
        // `deny_unknown_fields` does not reach the flattened commands
        let content: Value = serde_json::from_slice(&data).unwrap_or_default();
        if serde_json::to_value(&recording).ok() != Some(content) {
            return Err("The recording is not valid: it has unknown fields".to_string());
        }
        if !recording.commands.is_sorted_by_key(|command| command.at) {
            return Err("The recording is not valid: its commands are not in order".to_string());
        }
        Ok(recording)
    }
}

enum Mode {
    /// Nothing has been chosen yet.
    None,
    Simulation(Box<Simulation>),
    Analyzer(UICommandQueueSender),
}

struct Simulation {
    events: Events,
    commands: NetworkCommandSender,
    recording: Recording,
}

/// What somebody waits for.
#[derive(Clone, Copy)]
enum Goal {
    /// For virtual time to pass.
    Time,
    /// For a measurement to reach a share (%) of the nodes.
    Measurement(u32, u8),
    /// For the connection matrix of a node.
    Matrix(u32),
}

/// Somebody waits for a moment of the simulation.
struct Wait {
    goal: Goal,
    until: Instant,
    /// Time stood still before and does so again afterwards.
    pause_again: bool,
    answer: mpsc::Sender<Answer>,
    client: Weak<()>,
}

pub struct Runner {
    executor: &'static Executor,
    spawner: Spawner,
    commands: mpsc::Receiver<UICommand>,
    window: Option<UIRefreshQueueSender>,
    seed: u64,
    mode: Mode,
    /// What is left to repeat of a recording.
    replay: VecDeque<RecordedCommand>,
    waits: Vec<Wait>,
    /// When the window was last told how far the computer falls behind.
    lag_reported: StdInstant,
    is_lagging: bool,
    /// What the window has to get although its queue is full.
    untold: VecDeque<UIRefreshState>,
}

/// Whether the loop has ended, which it does only with a panic.
static STOPPED: AtomicBool = AtomicBool::new(false);

pub fn has_stopped() -> bool {
    STOPPED.load(Ordering::Relaxed)
}

impl Drop for Runner {
    fn drop(&mut self) {
        STOPPED.store(true, Ordering::Relaxed);
    }
}

impl Runner {
    ///
    /// # Parameters
    ///
    /// * `window` - Where the window takes its events from, if there is one
    /// * `seed` - Seed of the simulation
    /// * `replay` - A recording to repeat
    pub fn new(
        commands: mpsc::Receiver<UICommand>,
        window: Option<UIRefreshQueueSender>,
        seed: u64,
        replay: Option<Recording>,
    ) -> Self {
        // INTENTIONAL LEAK: the executor lives as long as the program.
        let executor: &'static Executor = Box::leak(Box::new(Executor::new(std::ptr::null_mut())));
        let mut runner = Self {
            executor,
            spawner: executor.spawner(),
            commands,
            window,
            seed,
            mode: Mode::None,
            replay: VecDeque::new(),
            waits: Vec::new(),
            lag_reported: StdInstant::now(),
            is_lagging: false,
            untold: VecDeque::new(),
        };
        if let Some(recording) = replay
            && let Err(error) = runner.start_replay(recording)
        {
            log::error!("{error}");
            if runner.window.is_none() {
                std::process::exit(1);
            }
            runner.start_failed(error);
        }
        runner
    }

    /// Runs for ever.
    pub fn run(mut self) -> ! {
        loop {
            match self.turn() {
                Step::Moved => {}
                Step::Wait(rest) => sleep(Some(rest.min(TIME_SLICE))),
                Step::Idle if self.untold.is_empty() => sleep(None),
                Step::Idle => sleep(Some(TIME_SLICE)),
            }
        }
    }

    /// One round: the tasks, then a command or a step of the clock.
    fn turn(&mut self) -> Step {
        while std::mem::take(&mut SIGNAL.lock().unwrap().tasks) {
            // SAFETY: `poll` must not be called again while it runs and only on the
            // thread of the executor. This is the only call; the executor was made by
            // `new`, and a `Runner` cannot change its thread (`Spawner` is not `Send`).
            // No task can reach it.
            unsafe { self.executor.poll() };
        }
        if clock().is_due() {
            time_driver::wake_due();
            return Step::Moved;
        }
        // Here nobody has work left at this moment of virtual time.
        self.file_log_lines();
        self.tell_window();
        if self.finish_waits() || self.repeat_command() || self.take_command() {
            return Step::Moved;
        }
        self.report_lag();
        let stop = self.next_stop();
        clock().advance(stop, StdInstant::now())
    }

    fn tell_window(&mut self) {
        let Some(window) = &self.window else {
            return self.untold.clear();
        };
        while let Some(event) = self.untold.pop_front() {
            if let Err(TrySendError::Full(event)) = window.try_send(event) {
                self.untold.push_front(event);
                return;
            }
        }
    }

    fn file_log_lines(&self) {
        let lines = drain_captured_logs();
        if let Mode::Simulation(simulation) = &self.mode
            && !lines.is_empty()
        {
            simulation.events.log_lines(lines);
        }
    }

    /// The next moment at which something has to happen that no task waits for.
    fn next_stop(&self) -> Option<u64> {
        let waits = self.waits.iter().map(|wait| wait.until.as_ticks());
        waits
            .chain(self.replay.front().map(|command| command.at))
            .min()
    }

    /// Answers those whose moment has come.
    fn finish_waits(&mut self) -> bool {
        let Mode::Simulation(simulation) = &self.mode else {
            return false;
        };
        let now = Instant::now();
        let collector = simulation.events.collector();
        let is_met = |wait: &Wait| match wait.goal {
            Goal::Time => now >= wait.until,
            Goal::Measurement(id, share) => collector.is_reached(id, share),
            Goal::Matrix(node) => collector.matrices.contains_key(&node),
        };
        let finished: Vec<Wait> = self
            .waits
            .extract_if(.., |wait| {
                is_met(wait) || now >= wait.until || wait.client.strong_count() == 0
            })
            .collect();
        for wait in &finished {
            let answer = match wait.goal {
                Goal::Time => Ok(json!({ "time_ms": now.as_millis(), "met": true })),
                Goal::Measurement(id, _) => Ok(json!({
                    "time_ms": now.as_millis(),
                    "met": is_met(wait),
                    "measurement": id,
                })),
                Goal::Matrix(node) => match collector.matrices.get(&node) {
                    Some(matrix) => Ok(json!({
                        "node": node,
                        "time_ms": matrix.timestamp.as_millis(),
                        "nodes": matrix.node_ids,
                        "values": matrix.values,
                    })),
                    None => Err("the node did not answer".to_string()),
                },
            };
            let _ = wait.answer.send(answer);
        }
        if finished.iter().any(|wait| wait.pause_again) {
            // time stands still again when nobody needs it any more
            match self.waits.first_mut() {
                Some(other) => other.pause_again = true,
                None => time_driver::set_paused(true),
            }
        }
        !finished.is_empty()
    }

    /// Lets time run until the goal is met, for so long, or until the client has gone.
    fn wait(
        &mut self,
        (goal, longest): (Goal, Duration),
        answer: mpsc::Sender<Answer>,
        client: Weak<()>,
    ) {
        let pause_again = clock().is_paused();
        if pause_again {
            time_driver::set_paused(false);
        }
        self.waits.push(Wait {
            goal,
            until: Instant::now() + longest,
            pause_again,
            answer,
            client,
        });
    }

    /// Stops time or lets it run, because somebody asked for it.
    ///
    /// Who stops time during a wait and lets it run again changes nothing: it still
    /// stands still after the wait. Only `run` while it runs lets it run on.
    fn set_paused(&mut self, paused: bool) {
        if !paused && !clock().is_paused() {
            for wait in &mut self.waits {
                wait.pause_again = false;
            }
        }
        time_driver::set_paused(paused);
    }

    fn start_replay(&mut self, recording: Recording) -> Result<(), String> {
        self.seed = recording.seed;
        self.load(&recording.scene, Some(&recording.scene_checksum), None)?;
        if recording.version != env!("CARGO_PKG_VERSION") {
            log::warn!("The recording was made by another version; the run may differ");
        }
        self.replay = recording.commands.into();
        Ok(())
    }

    /// Carries out the next command of a recording if its moment has come.
    fn repeat_command(&mut self) -> bool {
        let now = Instant::now().as_ticks();
        let Some(next) = self.replay.pop_front_if(|next| next.at <= now) else {
            return false;
        };
        if let Err(error) = self.act(next.command) {
            self.alert(format!("The recording cannot be repeated: {error}"));
            self.replay.clear();
        } else if self.replay.is_empty() {
            log::info!("All commands of the recording have been carried out");
        }
        true
    }

    fn take_command(&mut self) -> bool {
        let Ok(command) = self.commands.try_recv() else {
            return false;
        };
        match command {
            UICommand::Remote(request) => self.answer(request),
            UICommand::SetPaused(paused) => self.set_paused(paused),
            UICommand::StartMode {
                mode,
                scene_path,
                log_path,
            } => {
                let started = match mode {
                    OperatingMode::Simulation => self.load(&scene_path, None, None),
                    OperatingMode::RealtimeTracking => {
                        self.analyze(AnalyzerMode::RealtimeTracking, scene_path, log_path)
                    }
                    OperatingMode::LogVisualization => {
                        self.analyze(AnalyzerMode::LogVisualization, scene_path, log_path)
                    }
                };
                if let Err(error) = started {
                    self.start_failed(error);
                }
            }
            command => self.carry_out(command),
        }
        true
    }

    /// A command of the window for the mode that is active.
    fn carry_out(&mut self, command: UICommand) {
        match &self.mode {
            Mode::None => log::warn!("Command without a mode: {command:?}"),
            Mode::Analyzer(analyzer) => {
                if analyzer.try_send(command).is_err() {
                    log::warn!("The analyzer takes no more commands");
                }
            }
            Mode::Simulation(simulation) => {
                let result = match command {
                    UICommand::RequestNodeInfo(node) => {
                        simulation.show_node(node);
                        Ok(())
                    }
                    UICommand::StartMeasurement(node, id) => self
                        .intervene(NetworkCommand::Measure { node, id })
                        .map_err(|error| format!("The measurement was not started: {error}")),
                    UICommand::RequestConnectionMatrix(node) => {
                        self.intervene(NetworkCommand::Matrix { node })
                    }
                    UICommand::SaveRecording(path) => simulation.save_recording(&path),
                    other => Err(format!("Not possible in a simulation: {other:?}")),
                };
                if let Err(error) = result {
                    self.alert(error);
                }
            }
        }
    }

    /// Somebody acts on the network. A recording that is being repeated ends here:
    /// from now on this is another run.
    fn intervene(&mut self, command: NetworkCommand) -> Result<(), String> {
        self.act(command)?;
        if !self.replay.is_empty() {
            self.replay.clear();
            self.alert(
                "The repetition of the recording ends here. The run goes on as a new one."
                    .to_string(),
            );
        }
        Ok(())
    }

    /// Carries out a command that acts on the network, and records it.
    fn act(&mut self, command: NetworkCommand) -> Result<(), String> {
        self.simulation()?;
        let Mode::Simulation(simulation) = &mut self.mode else {
            unreachable!("just checked");
        };
        let mut collector = simulation.events.collector();
        let (NetworkCommand::Measure { node, .. } | NetworkCommand::Matrix { node }) = command;
        if !collector.nodes.contains_key(&node) {
            return Err(format!("unknown node {node}"));
        }
        if let NetworkCommand::Measure { id, .. } = command
            && (id == 0 || collector.measurements.contains_key(&id))
        {
            return Err(format!("the measurement number {id} is already used"));
        }
        simulation
            .commands
            .try_send(command)
            .map_err(|_| "the simulation takes no more commands".to_string())?;
        match command {
            NetworkCommand::Measure { node, id } => collector.start_measurement(id, node),
            // an old matrix must not pass for the answer
            NetworkCommand::Matrix { node } => drop(collector.matrices.remove(&node)),
        }
        drop(collector);
        simulation.recording.commands.push(RecordedCommand {
            at: Instant::now().as_ticks(),
            command,
        });
        Ok(())
    }

    /// Loads a scene and starts the simulation.
    ///
    /// # Parameters
    ///
    /// * `expected` - The checksum the file must have
    /// * `paused` - Whether time stands still; without a wish only if there is no window
    fn load(
        &mut self,
        scene_path: &str,
        expected: Option<&str>,
        paused: Option<bool>,
    ) -> Result<(), String> {
        self.must_be_idle()?;
        let (scene, data) = read_scene(scene_path)?;
        let scene_checksum = format!("{:016x}", checksum(&data));
        if expected.is_some_and(|expected| expected != scene_checksum) {
            return Err("The scene has changed since the recording was made".to_string());
        }
        // The path must still be right when the recording is used somewhere else.
        let scene_path = std::fs::canonicalize(scene_path)
            .map_or(scene_path.to_string(), |path| path.display().to_string());
        let events = Events::new(self.window);
        // INTENTIONAL LEAK: the tasks of the simulation live as long as the program.
        let commands: &'static NetworkCommandQueue =
            Box::leak(Box::new(NetworkCommandQueue::new()));
        start(
            self.spawner,
            scene,
            self.seed,
            events.clone(),
            commands.receiver(),
        )?;
        events.show(UIRefreshState::SimulationStarted(events.clone()));
        log::info!("Scene {scene_path} loaded, seed {}", self.seed);
        self.mode = Mode::Simulation(Box::new(Simulation {
            events,
            commands: commands.sender(),
            recording: Recording {
                version: env!("CARGO_PKG_VERSION").to_string(),
                seed: self.seed,
                scene: scene_path,
                scene_checksum,
                commands: Vec::new(),
            },
        }));
        time_driver::set_paused(paused.unwrap_or(self.window.is_none()));
        Ok(())
    }

    fn analyze(
        &mut self,
        mode: AnalyzerMode,
        scene_path: String,
        log_path: Option<String>,
    ) -> Result<(), String> {
        self.must_be_idle()?;
        let window = self.window.ok_or("The analyzer needs the window")?;
        let log_path = log_path.ok_or("The analyzer needs a log file")?;
        // INTENTIONAL LEAK: as above.
        let commands: &'static UICommandQueue = Box::leak(Box::new(UICommandQueue::new()));
        analyzer::start(
            self.spawner,
            mode,
            &scene_path,
            &log_path,
            window,
            commands.receiver(),
        )?;
        self.mode = Mode::Analyzer(commands.sender());
        // The port may have set another speed; here it has no say (DEC-693).
        time_driver::set_speed(Speed::Percent(100));
        time_driver::set_paused(false);
        Ok(())
    }

    fn must_be_idle(&self) -> Result<(), String> {
        match self.mode {
            Mode::None => Ok(()),
            Mode::Simulation(_) => {
                Err("a scene is already loaded; start the program again for another one".into())
            }
            Mode::Analyzer(_) => Err(ANALYZER_ACTIVE.to_string()),
        }
    }

    fn alert(&mut self, text: String) {
        log::warn!("{text}");
        self.untold.push_back(UIRefreshState::Alert(text));
    }

    /// Nothing was started: the window asks again, unless something already runs,
    /// loaded through the port while the window was asking for a file.
    fn start_failed(&mut self, error: String) {
        if matches!(self.mode, Mode::None) {
            self.untold.push_back(UIRefreshState::StartFailed);
        }
        self.alert(error);
    }

    /// Tells the window once per second of real time whether the computer keeps up.
    fn report_lag(&mut self) {
        let Mode::Simulation(simulation) = &self.mode else {
            return;
        };
        if self.lag_reported.elapsed() < StdDuration::from_secs(1) {
            return;
        }
        self.lag_reported = StdInstant::now();
        let lost = clock().take_lost();
        if self.is_lagging || !lost.is_zero() {
            self.is_lagging = !lost.is_zero();
            let lost = Duration::from_millis(lost.as_millis() as u64);
            simulation
                .events
                .show(UIRefreshState::SimulationDelayWarningChanged(lost));
        }
    }

    /// Answers a command of the control port, now or when its moment has come.
    fn answer(&mut self, request: Request) {
        let Request {
            command,
            answer,
            client,
        } = request;
        let started = match command {
            Command::Wait {
                seconds,
                measurement,
                percent,
            } => self
                .check_wait(seconds, measurement, percent)
                .map(|goal| self.wait(goal, answer.clone(), client)),
            Command::Matrix { node } => self
                .intervene(NetworkCommand::Matrix { node })
                .map(|()| self.wait((Goal::Matrix(node), MATRIX_TIMEOUT), answer.clone(), client)),
            command => {
                let _ = answer.send(self.reply(command));
                return;
            }
        };
        if let Err(error) = started {
            let _ = answer.send(Err(error));
        }
    }

    fn check_wait(
        &self,
        seconds: f64,
        measurement: Option<u32>,
        percent: u8,
    ) -> Result<(Goal, Duration), String> {
        let simulation = self.simulation()?;
        if !(0.0..=1e9).contains(&seconds) {
            return Err("seconds has to be between 0 and 1000000000".to_string());
        }
        if percent > 100 {
            return Err("percent has to be between 0 and 100".to_string());
        }
        let goal = match measurement {
            None => Goal::Time,
            Some(id) => {
                simulation.measurement(id)?;
                Goal::Measurement(id, percent)
            }
        };
        Ok((goal, Duration::from_micros((seconds * 1e6).round() as u64)))
    }

    fn reply(&mut self, command: Command) -> Answer {
        let time = || json!({ "time_ms": Instant::now().as_millis() });
        match command {
            Command::Status {} => Ok(self.status()),
            Command::Load { scene, paused } => {
                self.load(&scene, None, paused)?;
                let nodes = self.simulation()?.events.collector().nodes.len();
                Ok(json!({ "nodes": nodes }))
            }
            Command::Speed { percent } => {
                if matches!(self.mode, Mode::Analyzer(_)) {
                    return Err(ANALYZER_ACTIVE.to_string());
                }
                let speed = match percent {
                    SpeedSetting::Percent(value) if SPEED_RANGE.contains(&value) => {
                        Speed::Percent(value)
                    }
                    SpeedSetting::Percent(_) => {
                        return Err("percent has to be between 1 and 1000, or \"max\"".to_string());
                    }
                    SpeedSetting::Named(NamedSpeed::Max) => Speed::Max,
                };
                time_driver::set_speed(speed);
                Ok(json!({ "speed": percent }))
            }
            Command::Pause {} => {
                self.simulation()?;
                self.set_paused(true);
                Ok(time())
            }
            Command::Run {} => {
                self.simulation()?;
                self.set_paused(false);
                Ok(time())
            }
            Command::Measure { node, id } => {
                let id = match id {
                    Some(id) => id,
                    None => self.simulation()?.free_measurement_id(),
                };
                self.intervene(NetworkCommand::Measure { node, id })?;
                Ok(json!({ "id": id }))
            }
            Command::Measurement { id } => self.simulation()?.measurement(id),
            Command::Node { node, last } => self.simulation()?.node(node, last),
            Command::Recording {} => serde_json::to_value(&self.simulation()?.recording)
                .map_err(|error| error.to_string()),
            // The connection ends the program when it has sent the answer.
            Command::Quit {} => Ok(json!({})),
            Command::Wait { .. } | Command::Matrix { .. } => {
                unreachable!("answered when their moment has come")
            }
        }
    }

    fn status(&self) -> Value {
        let clock = clock();
        let (paused, speed) = (clock.is_paused(), clock.speed());
        drop(clock);
        let mut status = json!({
            "version": env!("CARGO_PKG_VERSION"),
            "seed": self.seed,
            "mode": match self.mode {
                Mode::None => "none",
                Mode::Simulation(_) => "simulation",
                Mode::Analyzer(_) => "analyzer",
            },
            "paused": paused,
            "speed": match speed {
                Speed::Percent(percent) => SpeedSetting::Percent(percent),
                Speed::Max => SpeedSetting::Named(NamedSpeed::Max),
            },
            "time_ms": Instant::now().as_millis(),
        });
        if let Mode::Simulation(simulation) = &self.mode {
            let collector = simulation.events.collector();
            status["scene"] = json!(simulation.recording.scene);
            status["nodes"] = json!(collector.nodes.len());
            status["sent"] = json!(collector.sent);
            status["sent_by_type"] = json!(collector.sent_by_type);
            status["received"] = json!(collector.received);
            status["collisions"] = json!(collector.collided);
            status["measurements"] = json!(collector.measurements.keys().collect::<Vec<_>>());
            status["trace"] = json!(format!("{:016x}", collector.trace()));
            status["replay_left"] = json!(self.replay.len());
            status["log_lines_lost"] = json!(lost_lines());
        }
        status
    }

    fn simulation(&self) -> Result<&Simulation, String> {
        match &self.mode {
            Mode::Simulation(simulation) => Ok(simulation),
            Mode::None => Err("no scene is loaded".to_string()),
            Mode::Analyzer(_) => Err(ANALYZER_ACTIVE.to_string()),
        }
    }
}

const ANALYZER_ACTIVE: &str = "not available while an analyzer mode is active";
/// How long (virtual) a node may take to write its connection matrix.
const MATRIX_TIMEOUT: Duration = Duration::from_secs(10);

impl Simulation {
    /// Shows a node in the inspector of the window.
    fn show_node(&self, node_id: u32) {
        let info = self
            .events
            .collector()
            .nodes
            .get(&node_id)
            .map(|node| NodeInfo {
                node_id,
                radio_packets: node.packets.iter().cloned().collect(),
                messages: node.messages.iter().cloned().collect(),
                log_lines: node.log_lines.iter().cloned().collect(),
                probe_version: None,
                node_version: None,
            });
        if let Some(info) = info {
            self.events.show(UIRefreshState::NodeInfo(info));
        }
    }

    fn save_recording(&self, path: &str) -> Result<(), String> {
        let text = serde_json::to_string_pretty(&self.recording).map_err(|err| err.to_string())?;
        std::fs::write(path, text).map_err(|err| format!("The recording was not saved: {err}"))
    }

    /// The same number in every run: it is part of what the nodes send.
    fn free_measurement_id(&self) -> u32 {
        let collector = self.events.collector();
        (1..=u32::MAX)
            .find(|id| !collector.measurements.contains_key(id))
            .unwrap_or(0)
    }

    fn measurement(&self, id: u32) -> Answer {
        let collector: &Collector = &self.events.collector();
        let Some(measurement) = collector.measurements.get(&id) else {
            return Err(format!("unknown measurement {id}"));
        };
        let after = |time: Instant| (time - measurement.started).as_millis();
        let milestones: serde_json::Map<String, Value> = MILESTONES
            .iter()
            .zip(&measurement.milestones)
            .map(|(share, milestone)| {
                let value = milestone
                    .map(|(time, packets)| json!({ "after_ms": after(time), "packets": packets }));
                (share.to_string(), json!(value))
            })
            .collect();
        let reached: Vec<Value> = measurement
            .reached
            .iter()
            .map(|(node, time)| json!({ "node": node, "after_ms": after(*time) }))
            .collect();
        Ok(json!({
            "id": id,
            "node": measurement.node,
            "started_ms": measurement.started.as_millis(),
            "nodes": collector.nodes.len(),
            "reached": reached,
            "milestones": milestones,
            "packets": measurement.packets,
        }))
    }

    /// What is known about a node, with the newest `last` entries of each list.
    fn node(&self, node_id: u32, last: usize) -> Answer {
        let collector: &Collector = &self.events.collector();
        let Some(node) = collector.nodes.get(&node_id) else {
            return Err(format!("unknown node {node_id}"));
        };
        let (packets, packets_dropped) = node.packets.last(last);
        let (messages, messages_dropped) = node.messages.last(last);
        let (log_lines, log_lines_dropped) = node.log_lines.last(last);
        let packets: Vec<Value> = packets
            .map(|packet| {
                json!({
                    "time_ms": packet.timestamp.as_millis(),
                    "from": packet.sender_node,
                    "type": packet.message_type,
                    "index": packet.packet_index,
                    "count": packet.packet_count,
                    "size": packet.packet_size,
                    "quality": packet.link_quality,
                    "collision": packet.collision,
                    "sequence": packet.sequence,
                })
            })
            .collect();
        let messages: Vec<Value> = messages
            .map(|message| {
                json!({
                    "time_ms": message.timestamp.as_millis(),
                    "from": message.sender_node,
                    "type": message.message_type,
                    "sequence": message.sequence,
                    "length": message.length,
                    "outgoing": message.is_outgoing,
                })
            })
            .collect();
        let log_lines: Vec<Value> = log_lines
            .map(|line| {
                json!({
                    "time_ms": line.timestamp.as_millis(),
                    "level": format!("{:?}", line.level).to_uppercase(),
                    "text": line.content,
                })
            })
            .collect();
        let links: Vec<Value> = node
            .links
            .iter()
            .map(|(from, link)| {
                json!({
                    "from": from,
                    "quality": link.quality,
                    "received": link.received,
                    "collisions": link.collided,
                })
            })
            .collect();
        Ok(json!({
            "node": node_id,
            "position": { "x": node.position.x, "y": node.position.y },
            "packets": packets,
            "packets_dropped": packets_dropped,
            "messages": messages,
            "messages_dropped": messages_dropped,
            "log_lines": log_lines,
            "log_lines_dropped": log_lines_dropped,
            "links": links,
        }))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{UIRefreshQueue, UIRefreshQueueReceiver};

    struct Window {
        runner: Runner,
        commands: CommandSender,
        events: UIRefreshQueueReceiver,
        client: std::sync::Arc<()>,
    }

    impl Window {
        fn open(replay: Option<Recording>) -> Self {
            let queue: &'static UIRefreshQueue = Box::leak(Box::new(UIRefreshQueue::new()));
            let (commands, receiver) = command_queue();
            Self {
                runner: Runner::new(receiver, Some(queue.sender()), 1, replay),
                commands,
                events: queue.receiver(),
                client: Default::default(),
            }
        }

        /// Lets the loop go on until it would sleep.
        fn settle(&mut self) {
            while self.runner.turn() == Step::Moved {}
        }

        fn ask(&mut self, command: Command) -> Answer {
            let (answer, answered) = mpsc::channel();
            let client = std::sync::Arc::downgrade(&self.client);
            let request = UICommand::Remote(Request {
                command,
                answer,
                client,
            });
            self.commands.try_send(request).unwrap();
            self.settle();
            answered.try_recv().unwrap()
        }

        fn start(&mut self, mode: OperatingMode, scene: &str, log: Option<&str>) {
            let command = UICommand::StartMode {
                mode,
                scene_path: scene.to_string(),
                log_path: log.map(str::to_string),
            };
            self.commands.try_send(command).unwrap();
            self.settle();
        }

        /// What the window gets, without what is only drawn.
        fn seen(&mut self) -> Vec<String> {
            let mut seen = Vec::new();
            while let Ok(event) = self.events.try_receive() {
                let name = format!("{event:?}");
                seen.push(name.split(['(', ' ']).next().unwrap().to_string());
                self.settle();
            }
            seen
        }
    }

    const SCENE: &str = "scenes/simulation/basic.json";

    fn load() -> Command {
        Command::Load {
            scene: SCENE.to_string(),
            paused: Some(true),
        }
    }

    /// One test, because clock and signal belong to the whole program.
    #[test]
    fn what_the_window_sees() {
        let _turn = crate::simulation::log_capture::buffer_for_test();
        a_failed_start_asks_again();
        the_window_keeps_up_with_what_comes_from_outside();
        an_analyzer_is_not_controlled_by_the_port();
    }

    fn a_failed_start_asks_again() {
        let mut window = Window::open(None);
        window.start(OperatingMode::Simulation, "no/such/file", None);
        assert_eq!(window.seen(), ["StartFailed", "Alert"]);
        window.start(OperatingMode::LogVisualization, SCENE, Some("no/such/file"));
        assert_eq!(window.seen(), ["StartFailed", "Alert"]);
    }

    /// A scene is loaded from outside while the window asks for a file. One case,
    /// because a program can start one simulation only.
    fn the_window_keeps_up_with_what_comes_from_outside() {
        let recording = Recording {
            version: env!("CARGO_PKG_VERSION").to_string(),
            seed: 1,
            scene: SCENE.to_string(),
            scene_checksum: format!("{:016x}", checksum(&std::fs::read(SCENE).unwrap())),
            commands: vec![RecordedCommand {
                at: u64::MAX / 2,
                command: NetworkCommand::Matrix { node: 5 },
            }],
        };
        let mut window = Window::open(Some(recording));
        time_driver::set_paused(true);
        window.settle();
        assert!(window.seen().contains(&"SimulationStarted".to_string()));
        window.start(OperatingMode::Simulation, SCENE, None);
        assert_eq!(window.seen(), ["Alert"]);

        // who looks at a node through the port does not change what the window shows
        window.ask(Command::Node { node: 5, last: 9 }).unwrap();
        assert!(window.seen().is_empty());
        let select = UICommand::RequestNodeInfo(5);
        window.commands.try_send(select).unwrap();
        window.settle();
        assert_eq!(window.seen(), ["NodeInfo"]);
        assert_eq!(window.runner.replay.len(), 1);

        // the window is not drawn when a command ends the replay
        let queue = window.runner.window.unwrap();
        while queue.try_send(UIRefreshState::VisualizationEnded).is_ok() {}
        window.ask(Command::Measure { node: 5, id: None }).unwrap();
        assert!(window.runner.replay.is_empty());
        assert!(window.seen().contains(&"Alert".to_string()));
        clock().reset();
    }

    fn an_analyzer_is_not_controlled_by_the_port() {
        let log = std::env::temp_dir().join(format!("empty-{}.log", std::process::id()));
        std::fs::write(&log, "").unwrap();
        let mut window = Window::open(None);
        let fastest = SpeedSetting::Named(NamedSpeed::Max);
        window.ask(Command::Speed { percent: fastest }).unwrap();
        let scene = "scenes/analyzer/diosd.json";
        window.start(OperatingMode::LogVisualization, scene, log.to_str());
        std::fs::remove_file(&log).unwrap();
        let status = window.ask(Command::Status {}).unwrap();
        assert_eq!(status["mode"], "analyzer");
        assert_eq!(status["speed"], 100);
        for command in [
            load(),
            Command::Speed { percent: fastest },
            Command::Pause {},
            Command::Run {},
            Command::Measure { node: 3, id: None },
            Command::Matrix { node: 3 },
            Command::Node { node: 3, last: 1 },
            Command::Measurement { id: 1 },
            Command::Recording {},
        ] {
            let name = format!("{command:?}");
            assert_eq!(window.ask(command), Err(ANALYZER_ACTIVE.into()), "{name}");
        }
        clock().reset();
    }
}
