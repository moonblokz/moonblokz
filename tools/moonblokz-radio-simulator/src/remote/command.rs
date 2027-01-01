//! The commands of the control port.

use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::sync::{Arc, Weak, mpsc};
use std::time::Duration;

use crate::runner::{CommandSender, notify};
use crate::ui::UICommand;

/// The answer to a command, or what was wrong with it.
pub type Answer = Result<Value, String>;

/// A command, one JSON object per line: `{"cmd":"measure","node":6000}`.
//
// The commands without a field are empty structs: only so serde refuses unknown fields.
#[derive(Debug, Deserialize, PartialEq)]
#[serde(tag = "cmd", rename_all = "lowercase", deny_unknown_fields)]
pub enum Command {
    Status {},
    Load {
        scene: String,
        paused: Option<bool>,
    },
    Speed {
        percent: SpeedSetting,
    },
    Pause {},
    Run {},
    Measure {
        node: u32,
        id: Option<u32>,
    },
    /// Waits for virtual time to pass, or for a measurement to get so far.
    Wait {
        seconds: f64,
        measurement: Option<u32>,
        #[serde(default = "all")]
        percent: u8,
    },
    Measurement {
        id: u32,
    },
    Node {
        node: u32,
        #[serde(default = "last")]
        last: usize,
    },
    Matrix {
        node: u32,
    },
    Recording {},
    Quit {},
}

fn all() -> u8 {
    100
}

fn last() -> usize {
    100
}

/// A number of percent or `"max"`.
#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
#[serde(untagged)]
pub enum SpeedSetting {
    Percent(u32),
    Named(NamedSpeed),
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum NamedSpeed {
    Max,
}

/// A command on its way to the run loop, with the way back for its answer.
#[derive(Debug)]
pub struct Request {
    pub command: Command,
    pub answer: mpsc::Sender<Answer>,
    /// Gone when nobody waits for the answer any more.
    pub client: Weak<()>,
}

/// How often a connection looks whether its client is still there.
const CLIENT_CHECK: Duration = Duration::from_millis(100);

/// Has a command carried out and waits for its answer, as long as the client is there.
pub fn carry_out(
    command: Command,
    commands: &CommandSender,
    is_client_gone: impl Fn() -> bool,
) -> Answer {
    let (answer, answered) = mpsc::channel();
    let here = Arc::new(());
    commands.try_send(UICommand::Remote(Request {
        command,
        answer,
        client: Arc::downgrade(&here),
    }))?;
    loop {
        match answered.recv_timeout(CLIENT_CHECK) {
            Ok(answer) => return answer,
            Err(mpsc::RecvTimeoutError::Timeout) if !is_client_gone() => {}
            Err(mpsc::RecvTimeoutError::Timeout) => {
                drop(here);
                notify();
                return Err("the client has gone".to_string());
            }
            Err(mpsc::RecvTimeoutError::Disconnected) => {
                return Err("the simulator has stopped".to_string());
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn read(line: &str) -> Option<Command> {
        serde_json::from_str(line).ok()
    }

    #[test]
    fn commands_are_read() {
        assert_eq!(read(r#"{"cmd":"status"}"#), Some(Command::Status {}));
        assert_eq!(
            read(r#"{"cmd":"speed","percent":"max"}"#),
            Some(Command::Speed {
                percent: SpeedSetting::Named(NamedSpeed::Max)
            })
        );
        assert_eq!(
            read(r#"{"cmd":"wait","seconds":1.5}"#),
            Some(Command::Wait {
                seconds: 1.5,
                measurement: None,
                percent: 100
            })
        );
    }

    #[test]
    fn a_full_queue_is_an_error() {
        let (sender, receiver) = crate::runner::command_queue();
        while sender.try_send(UICommand::SetPaused(true)).is_ok() {}
        let error = carry_out(Command::Status {}, &sender, || false).unwrap_err();
        assert!(error.contains("too many"), "{error}");
        drop(receiver);
        let error = carry_out(Command::Status {}, &sender, || false).unwrap_err();
        assert!(error.contains("stopped"), "{error}");
    }

    #[test]
    fn what_is_not_known_is_refused() {
        for line in [
            r#"{"cmd":"status","nodes":1}"#,
            r#"{"cmd":"measure","node":1,"count":3}"#,
            r#"{"cmd":"measure"}"#,
            r#"{"cmd":"measure","node":-1}"#,
            r#"{"cmd":"speed","percent":"fast"}"#,
            r#"{"cmd":"format"}"#,
            r#"{"node":1}"#,
            "POST / HTTP/1.1",
            "",
        ] {
            assert_eq!(read(line), None, "{line}");
        }
    }
}
