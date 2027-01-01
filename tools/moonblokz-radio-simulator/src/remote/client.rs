//! Sends commands to a running simulator, for scripts and for the shell.

use serde_json::Value;
use std::io::{BufRead, BufReader, Write};
use std::net::{Ipv4Addr, TcpStream};
use std::process::ExitCode;

/// Used by `send` if no port is named.
pub const DEFAULT_PORT: u16 = 7440;

/// Every answer was `ok`.
const DONE: u8 = 0;
/// An answer was an error, or there was none. The commands after it are not sent.
const FAILED: u8 = 1;
/// Every answer was `ok`, but a `wait` ended by its time limit.
const TIMED_OUT: u8 = 2;

/// Sends the commands one after the other and prints the answers.
pub fn send(port: u16, commands: &[String]) -> ExitCode {
    match exchange(port, commands) {
        Ok(code) => ExitCode::from(code),
        Err(error) => {
            eprintln!("No answer from the simulator on port {port}: {error}");
            ExitCode::from(FAILED)
        }
    }
}

fn exchange(port: u16, commands: &[String]) -> std::io::Result<u8> {
    let stream = TcpStream::connect((Ipv4Addr::LOCALHOST, port))?;
    let mut answers = BufReader::new(&stream);
    let mut code = DONE;
    for command in commands {
        // a command written over several lines is still one command
        let line = command.replace(['\n', '\r'], " ");
        (&stream).write_all(format!("{line}\n").as_bytes())?;
        let mut answer = String::new();
        if answers.read_line(&mut answer)? == 0 {
            return Err(std::io::ErrorKind::UnexpectedEof.into());
        }
        print!("{answer}");
        let answer: Value = serde_json::from_str(&answer)?;
        let Some(ok) = answer.get("ok") else {
            return Ok(FAILED);
        };
        let waited_for = ok.get("measurement").is_some();
        if waited_for && ok.get("met") == Some(&Value::Bool(false)) {
            code = TIMED_OUT;
        }
    }
    Ok(code)
}
