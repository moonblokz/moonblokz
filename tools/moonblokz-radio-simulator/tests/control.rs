//! The whole program without a window, controlled through its port.

use serde_json::{Value, json};
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{Ipv4Addr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Output, Stdio};
use std::time::{Duration, Instant};

const PROGRAM: &str = env!("CARGO_BIN_EXE_moonblokz-radio-simulator");
const LARGE_SCENE: &str = "scenes/simulation/100_random_nodes.json";
const SMALL_SCENE: &str = "scenes/simulation/basic.json";

/// A running simulator; it ends with the value.
struct Simulator {
    process: Child,
    port: u16,
}

impl Drop for Simulator {
    fn drop(&mut self) {
        let _ = self.process.kill();
        let _ = self.process.wait();
    }
}

struct Connection(BufReader<TcpStream>);

impl Connection {
    fn send(&mut self, text: &str) {
        let _ = self.0.get_mut().write_all(text.as_bytes());
    }

    /// The next line, or `None` at the end of the connection.
    fn line(&mut self) -> Option<Value> {
        let mut line = String::new();
        match self.0.read_line(&mut line) {
            Ok(0) | Err(_) => None,
            Ok(_) => Some(serde_json::from_str(&line).unwrap()),
        }
    }

    fn ask(&mut self, command: Value) -> Result<Value, String> {
        self.send(&format!("{command}\n"));
        let mut answer = self.line().expect("the connection has ended");
        match answer.get_mut("ok") {
            Some(ok) => Ok(ok.take()),
            None => Err(answer["error"].as_str().unwrap().to_string()),
        }
    }

    fn ok(&mut self, command: Value) -> Value {
        self.ask(command.clone())
            .unwrap_or_else(|error| panic!("{command}: {error}"))
    }
}

impl Simulator {
    fn start(options: &[&str]) -> Self {
        let mut process = Command::new(PROGRAM)
            .args(["--headless", "--port", "0"])
            .args(options)
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()
            .unwrap();
        let mut line = String::new();
        BufReader::new(process.stdout.as_mut().unwrap())
            .read_line(&mut line)
            .unwrap();
        let port = line.trim().parse().expect("the port");
        Self { process, port }
    }

    fn connect(&self) -> Connection {
        let stream = TcpStream::connect((Ipv4Addr::LOCALHOST, self.port)).unwrap();
        stream
            .set_read_timeout(Some(Duration::from_secs(60)))
            .unwrap();
        Connection(BufReader::new(stream))
    }

    /// With a scene, as fast as possible.
    fn loaded(options: &[&str], scene: &str) -> (Self, Connection) {
        let simulator = Self::start(options);
        let mut connection = simulator.connect();
        connection.ok(json!({"cmd": "load", "scene": scene}));
        connection.ok(json!({"cmd": "speed", "percent": "max"}));
        (simulator, connection)
    }
}

/// Runs the program to its end, which has to come soon.
fn run(arguments: &[&str]) -> Output {
    let mut process = Command::new(PROGRAM)
        .args(arguments)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    let start = Instant::now();
    while process.try_wait().unwrap().is_none() {
        if start.elapsed() > Duration::from_secs(30) {
            process.kill().unwrap();
            panic!("the program goes on running: {arguments:?}");
        }
        std::thread::sleep(Duration::from_millis(5));
    }
    process.wait_with_output().unwrap()
}

/// A file that is not used by another test.
fn file(name: &str, content: &str) -> PathBuf {
    let path = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(name);
    std::fs::write(&path, content).unwrap();
    path
}

/// Two measurements, the second from another node.
fn script(connection: &mut Connection) -> Value {
    connection.ok(json!({"cmd": "wait", "seconds": 120.000123}));
    connection.ok(json!({"cmd": "measure", "node": 6000}));
    connection.ok(json!({"cmd": "wait", "seconds": 20}));
    connection.ok(json!({"cmd": "measure", "node": 6050}));
    connection.ok(json!({"cmd": "wait", "seconds": 40}));
    connection.ok(json!({"cmd": "matrix", "node": 6001}));
    outcome(connection)
}

/// What has to be the same in the same run.
fn outcome(connection: &mut Connection) -> Value {
    let status = connection.ok(json!({"cmd": "status"}));
    json!([
        status["trace"],
        status["time_ms"],
        status["sent_by_type"],
        connection.ok(json!({"cmd": "measurement", "id": 1})),
        connection.ok(json!({"cmd": "measurement", "id": 2})),
        connection.ok(json!({"cmd": "node", "node": 6001, "last": 1000})),
    ])
}

fn outcome_of(seed: &str) -> Value {
    let (_simulator, mut connection) = Simulator::loaded(&["--seed", seed], LARGE_SCENE);
    script(&mut connection)
}

#[test]
fn the_same_seed_gives_the_same_run() {
    let first = outcome_of("7");
    assert!(
        first[3]["reached"].as_array().unwrap().len() > 50,
        "the block has to spread for the comparison to say something"
    );
    assert_eq!(first, outcome_of("7"));
    assert_ne!(first[0], outcome_of("8")[0]);
}

/// Another program changes the speed and looks at nodes meanwhile.
#[test]
fn looking_on_does_not_change_the_run() {
    let (simulator, mut connection) = Simulator::loaded(&["--seed", "7"], LARGE_SCENE);
    let mut other = simulator.connect();
    let (done, is_done) = std::sync::mpsc::channel::<()>();
    let onlooker = std::thread::spawn(move || {
        let mut rounds = 0;
        while is_done.try_recv() == Err(std::sync::mpsc::TryRecvError::Empty) {
            let busy = other.ok(json!({"cmd": "status"}))["paused"] == json!(false);
            other.ok(json!({"cmd": "node", "node": 6001}));
            other.ok(json!({"cmd": "speed", "percent": 900 + rounds % 100}));
            if busy {
                other.ok(json!({"cmd": "speed", "percent": "max"}));
                rounds += 1;
            }
            other.ok(json!({"cmd": "speed", "percent": "max"}));
        }
        rounds
    });
    let disturbed = script(&mut connection);
    drop(done);
    assert!(onlooker.join().unwrap() > 3, "nobody looked on");
    assert_eq!(disturbed, outcome_of("7"));
}

/// Time stopped in the middle of a wait goes on afterwards and stops at the same moment.
#[test]
fn a_pause_during_a_wait_changes_nothing() {
    let (simulator, mut connection) = Simulator::loaded(&["--seed", "3"], LARGE_SCENE);
    // slow enough that the pause comes before the end of the wait
    connection.ok(json!({"cmd": "speed", "percent": 5}));
    let mut other = simulator.connect();
    connection.send("{\"cmd\":\"wait\",\"seconds\":5}\n");
    while other.ok(json!({"cmd": "status"}))["time_ms"] == json!(0) {}
    let stopped = other.ok(json!({"cmd": "pause"}))["time_ms"].clone();
    assert!(stopped.as_u64().unwrap() < 5000);
    std::thread::sleep(Duration::from_millis(100));
    let status = other.ok(json!({"cmd": "status"}));
    assert_eq!(
        (&status["time_ms"], &status["paused"]),
        (&stopped, &json!(true))
    );
    other.ok(json!({"cmd": "run"}));
    other.ok(json!({"cmd": "speed", "percent": "max"}));
    assert_eq!(connection.line().unwrap()["ok"]["time_ms"], 5000);
    let (_simulator, mut undisturbed) = Simulator::loaded(&["--seed", "3"], LARGE_SCENE);
    undisturbed.ok(json!({"cmd": "wait", "seconds": 5}));
    assert_eq!(
        other.ok(json!({"cmd": "status"}))["trace"],
        undisturbed.ok(json!({"cmd": "status"}))["trace"]
    );
}

#[test]
fn a_recording_repeats_the_run() {
    let (_simulator, mut connection) = Simulator::loaded(&["--seed", "7"], LARGE_SCENE);
    let first = script(&mut connection);
    let recording = connection.ok(json!({"cmd": "recording"}));
    assert_eq!(recording["commands"].as_array().unwrap().len(), 3);
    assert_eq!(recording["commands"][0]["at"], 120_000_123);
    let path = file("repeat.json", &recording.to_string());

    let replay = Simulator::start(&["--replay", path.to_str().unwrap()]);
    let mut connection = replay.connect();
    connection.ok(json!({"cmd": "speed", "percent": "max"}));
    assert_eq!(connection.ok(json!({"cmd": "status"}))["replay_left"], 3);
    connection.ok(json!({"cmd": "wait", "seconds": 180.000123}));
    assert_eq!(outcome(&mut connection), first);
    assert_eq!(connection.ok(json!({"cmd": "recording"})), recording);
}

/// Who intervenes in a replay gets a run of their own, with its own recording.
#[test]
fn a_command_ends_the_replay() {
    let (_simulator, mut connection) = Simulator::loaded(&["--seed", "7"], LARGE_SCENE);
    script(&mut connection);
    let recording = connection.ok(json!({"cmd": "recording"}));
    let path = file("intervene.json", &recording.to_string());

    let replay = Simulator::start(&["--replay", path.to_str().unwrap()]);
    let mut connection = replay.connect();
    connection.ok(json!({"cmd": "speed", "percent": "max"}));
    connection.ok(json!({"cmd": "wait", "seconds": 130}));
    connection.ok(json!({"cmd": "node", "node": 6001}));
    assert_eq!(connection.ok(json!({"cmd": "status"}))["replay_left"], 2);
    // a command that is refused changes nothing
    assert!(
        connection
            .ask(json!({"cmd": "measure", "node": 1}))
            .is_err()
    );
    assert_eq!(connection.ok(json!({"cmd": "status"}))["replay_left"], 2);
    connection.ok(json!({"cmd": "measure", "node": 6002, "id": 9}));
    connection.ok(json!({"cmd": "wait", "seconds": 60}));
    let status = connection.ok(json!({"cmd": "status"}));
    assert_eq!(status["replay_left"], 0);
    assert_eq!(status["measurements"], json!([1, 9]));
    let own = connection.ok(json!({"cmd": "recording"}));
    assert_eq!(own["commands"].as_array().unwrap().len(), 2);
}

#[test]
fn a_recording_that_does_not_fit_is_refused() {
    let content = std::fs::read_to_string(SMALL_SCENE).unwrap();
    let scene = file("changing_scene.json", &content);
    let (_simulator, mut connection) = Simulator::loaded(&[], scene.to_str().unwrap());
    connection.ok(json!({"cmd": "measure", "node": 5}));
    let recording = connection.ok(json!({"cmd": "recording"}));
    let refused = |name: &str, text: &str, why: &str| {
        let path = file(name, text);
        let options = ["--headless", "--port", "0", "--replay"];
        let output = run(&[&options[..], &[path.to_str().unwrap()]].concat());
        let errors = String::from_utf8_lossy(&output.stderr).to_string();
        assert!(!output.status.success() && errors.contains(why), "{errors}");
    };
    let text = recording.to_string();
    refused("broken.json", &text[..text.len() - 2], "not valid");
    refused(
        "unknown.json",
        &text.replace("\"measure\"", "\"erase\""),
        "not valid",
    );
    refused(
        "field.json",
        &text.replace("\"node\"", "\"extra\":1,\"node\""),
        "unknown fields",
    );
    let mut wrong_node = recording.clone();
    wrong_node["commands"] = json!([
        {"at": 5, "cmd": "measure", "node": 5, "id": 1},
        {"at": 4, "cmd": "measure", "node": 5, "id": 2},
    ]);
    refused("order.json", &wrong_node.to_string(), "not in order");
    std::fs::write(&scene, content + "\n").unwrap();
    refused("changed.json", &text, "scene has changed");
}

#[test]
fn every_wrong_command_gets_an_error_that_names_the_cause() {
    let simulator = Simulator::start(&[]);
    let mut connection = simulator.connect();
    let mut refused = |command: Value, why: &str| {
        let error = connection.ask(command.clone()).expect_err(why);
        assert!(error.contains(why), "{command}: {error}");
    };
    for command in [
        json!({"cmd": "measure", "node": 5}),
        json!({"cmd": "wait", "seconds": 1}),
        json!({"cmd": "node", "node": 5}),
        json!({"cmd": "matrix", "node": 5}),
        json!({"cmd": "measurement", "id": 1}),
        json!({"cmd": "recording"}),
        json!({"cmd": "run"}),
        json!({"cmd": "pause"}),
    ] {
        refused(command, "no scene is loaded");
    }
    refused(
        json!({"cmd": "load", "scene": "no/such/file"}),
        "Error reading",
    );
    refused(json!({"cmd": "load", "scene": "scenes"}), "not a file");
    let secret = file("secret.txt", "password=12345\n");
    let error = simulator
        .connect()
        .ask(json!({"cmd": "load", "scene": secret}))
        .unwrap_err();
    assert!(
        error.contains("line 1") && !error.contains("pass"),
        "{error}"
    );
    let secret = file("secret.json", "{\"path_loss_parameters\": \"password\"}");
    let error = simulator
        .connect()
        .ask(json!({"cmd": "load", "scene": secret}))
        .unwrap_err();
    assert!(!error.contains("password"), "{error}");

    let mut connection = simulator.connect();
    assert_eq!(
        connection.ok(json!({"cmd": "load", "scene": SMALL_SCENE})),
        json!({"nodes": 5})
    );
    connection.ok(json!({"cmd": "measure", "node": 5, "id": 3}));
    let mut refused = |command: Value, why: &str| {
        let error = connection.ask(command.clone()).expect_err(why);
        assert!(error.contains(why), "{command}: {error}");
    };
    refused(
        json!({"cmd": "load", "scene": SMALL_SCENE}),
        "already loaded",
    );
    refused(json!({"cmd": "measure", "node": 99}), "unknown node 99");
    refused(json!({"cmd": "matrix", "node": 99}), "unknown node 99");
    refused(json!({"cmd": "node", "node": 99}), "unknown node 99");
    refused(
        json!({"cmd": "measure", "node": 5, "id": 3}),
        "already used",
    );
    refused(
        json!({"cmd": "measure", "node": 5, "id": 0}),
        "already used",
    );
    refused(
        json!({"cmd": "measurement", "id": 4}),
        "unknown measurement",
    );
    refused(
        json!({"cmd": "wait", "seconds": 1, "measurement": 4}),
        "unknown measurement",
    );
    refused(json!({"cmd": "wait", "seconds": -1}), "seconds");
    refused(json!({"cmd": "speed", "percent": 0}), "percent");
    refused(json!({"cmd": "speed", "percent": 1001}), "percent");
}

/// What a web page can send: nothing of it is carried out.
#[test]
fn an_http_request_ends_the_connection() {
    let (simulator, mut connection) = Simulator::loaded(&[], SMALL_SCENE);
    let mut page = simulator.connect();
    page.send("POST / HTTP/1.1\r\nHost: localhost\r\n\r\n{\"cmd\":\"measure\",\"node\":5}\n");
    assert!(page.line().unwrap()["error"].is_string());
    assert!(page.line().is_none());
    assert_eq!(
        connection.ok(json!({"cmd": "status"}))["measurements"],
        json!([])
    );
}

#[test]
fn a_line_has_at_most_64_kib() {
    let simulator = Simulator::start(&[]);
    let line = |length: usize| {
        let command = "{\"cmd\":\"status\"}";
        format!("{command}{}\n", " ".repeat(length - command.len()))
    };
    let mut connection = simulator.connect();
    connection.send(&line(64 * 1024));
    assert!(connection.line().unwrap()["ok"].is_object());
    connection.send(&line(64 * 1024 + 1));
    let error = connection.line().unwrap()["error"].to_string();
    assert!(error.contains("65536"), "{error}");
    assert!(connection.line().is_none());
}

#[test]
fn there_are_at_most_8_connections() {
    let simulator = Simulator::start(&[]);
    let mut open: Vec<Connection> = (0..8).map(|_| simulator.connect()).collect();
    for connection in &mut open {
        connection.ok(json!({"cmd": "status"}));
    }
    let mut ninth = simulator.connect();
    assert!(ninth.line().unwrap()["error"].is_string());
    assert!(ninth.line().is_none());
    // a place becomes free again
    open.pop();
    let start = Instant::now();
    loop {
        let mut next = simulator.connect();
        next.send("{\"cmd\":\"status\"}\n");
        if next.line().is_some_and(|answer| answer["ok"].is_object()) {
            break;
        }
        assert!(start.elapsed() < Duration::from_secs(10));
        std::thread::sleep(Duration::from_millis(20));
    }
}

#[test]
fn a_wait_blocks_only_its_own_connection() {
    let (simulator, mut waiting) = Simulator::loaded(&[], SMALL_SCENE);
    waiting.ok(json!({"cmd": "speed", "percent": 100}));
    waiting.send("{\"cmd\":\"wait\",\"seconds\":3600}\n");
    let mut other = simulator.connect();
    let start = Instant::now();
    while other.ok(json!({"cmd": "status"}))["paused"] == json!(true) {
        assert!(start.elapsed() < Duration::from_secs(10));
    }
    other.ok(json!({"cmd": "measure", "node": 5}));
    other.ok(json!({"cmd": "speed", "percent": "max"}));
    assert_eq!(waiting.line().unwrap()["ok"]["met"], json!(true));
}

/// Clients that go away in the middle of a wait leave nothing behind.
#[test]
fn an_abandoned_wait_ends() {
    let (simulator, mut connection) = Simulator::loaded(&[], SMALL_SCENE);
    connection.ok(json!({"cmd": "speed", "percent": 100}));
    for _ in 0..7 {
        simulator
            .connect()
            .send("{\"cmd\":\"wait\",\"seconds\":100000}\n");
    }
    let start = Instant::now();
    while connection.ok(json!({"cmd": "status"}))["paused"] == json!(true) {
        assert!(start.elapsed() < Duration::from_secs(10));
    }
    while connection.ok(json!({"cmd": "status"}))["paused"] == json!(false) {
        assert!(start.elapsed() < Duration::from_secs(10));
    }
    std::thread::sleep(Duration::from_millis(300));
    let mut others: Vec<Connection> = (0..7).map(|_| simulator.connect()).collect();
    for other in &mut others {
        other.ok(json!({"cmd": "status"}));
    }
    let before = connection.ok(json!({"cmd": "status"}))["time_ms"].clone();
    let after = connection.ok(json!({"cmd": "wait", "seconds": 0.001}));
    assert_eq!(
        after["time_ms"].as_u64().unwrap() - before.as_u64().unwrap(),
        1
    );
}

/// Without a window time stands still, except for somebody who waits.
#[test]
fn time_stands_still_between_commands() {
    let (_simulator, mut connection) = Simulator::loaded(&[], SMALL_SCENE);
    connection.ok(json!({"cmd": "wait", "seconds": 1.5}));
    std::thread::sleep(Duration::from_millis(100));
    let status = connection.ok(json!({"cmd": "status"}));
    assert_eq!(
        (&status["time_ms"], &status["paused"]),
        (&json!(1500), &json!(true))
    );
    connection.ok(json!({"cmd": "run"}));
    let start = Instant::now();
    while connection.ok(json!({"cmd": "status"}))["time_ms"] == json!(1500) {
        assert!(start.elapsed() < Duration::from_secs(10));
    }
}

/// At 1000 % half a virtual minute takes three seconds.
#[test]
fn the_speed_is_kept() {
    let (_simulator, mut connection) = Simulator::loaded(&[], SMALL_SCENE);
    connection.ok(json!({"cmd": "speed", "percent": 1000}));
    let start = Instant::now();
    connection.ok(json!({"cmd": "wait", "seconds": 30}));
    let took = start.elapsed();
    // the upper limit leaves room for a busy computer
    assert!(took >= Duration::from_millis(2990), "{took:?}");
    assert!(took < Duration::from_secs(20), "{took:?}");
}

#[test]
fn the_client_tells_by_its_exit_code() {
    let (simulator, _connection) = Simulator::loaded(&[], SMALL_SCENE);
    let port = simulator.port.to_string();
    let send = |commands: &[&str]| {
        let output = run(&[&["send", "--port", &port], commands].concat());
        let answers = String::from_utf8_lossy(&output.stdout).lines().count();
        (output.status.code().unwrap(), answers)
    };
    let status = r#"{"cmd":"status"}"#;
    assert_eq!(send(&[status, "{\n\"cmd\": \"status\"\n}"]), (0, 2));
    assert_eq!(send(&[r#"{"cmd":"measure","node":5}"#]), (0, 1));
    let too_short = r#"{"cmd":"wait","seconds":0,"measurement":1}"#;
    assert_eq!(send(&[too_short, status]), (2, 2));
    // what comes after an error is not sent
    assert_eq!(send(&[r#"{"cmd":"node","node":99}"#, status]), (1, 1));
    assert_eq!(send(&[too_short, "nonsense"]), (1, 2));
    assert_eq!(send(&[r#"{"cmd":"quit"}"#]), (0, 1));
    assert_eq!(send(&[status]), (1, 0));
}

#[test]
fn a_wrong_start_ends_with_a_message() {
    let simulator = Simulator::start(&[]);
    let taken = simulator.port.to_string();
    for arguments in [
        &["--headless"][..],
        &["--unknown"],
        &["--headless", "--port", &taken],
        &["--headless", "--port", "0", "--replay", "no/such/file"],
        &["send"],
    ] {
        let output = run(arguments);
        assert!(!output.status.success(), "{arguments:?}");
        assert!(!output.stderr.is_empty(), "{arguments:?}");
        assert!(output.stdout.is_empty(), "{arguments:?}");
    }
}

/// The number of the port is all that a script reads from standard output.
#[test]
fn only_the_port_is_on_standard_output() {
    let (mut simulator, mut connection) = Simulator::loaded(&[], SMALL_SCENE);
    connection.ok(json!({"cmd": "wait", "seconds": 100}));
    connection.ok(json!({"cmd": "quit"}));
    assert!(simulator.process.wait().unwrap().success());
    let mut rest = String::new();
    let output = simulator.process.stdout.as_mut().unwrap();
    output.read_to_string(&mut rest).unwrap();
    assert_eq!(rest, "");
}
