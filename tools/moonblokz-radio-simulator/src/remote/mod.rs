//! Control of the running simulator by other programs of this computer.
//!
//! - `command`: the commands and their answers
//! - `port`: takes commands on a local TCP port
//! - `client`: sends commands to another running simulator
//!
//! This has nothing to do with `control`, the client of the Telemetry Hub.

pub mod client;
pub mod command;
pub mod port;
