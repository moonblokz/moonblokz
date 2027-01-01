//! The control port: one JSON command per line, one answer per line.
//!
//! It listens on 127.0.0.1 only. Any program of this computer can connect. A web
//! page can too, with an HTTP request that carries a command as its body; so the
//! first line that is not a command ends the connection, and an HTTP request
//! always begins with one.

use serde_json::json;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{Ipv4Addr, Shutdown, TcpListener, TcpStream};
use std::sync::Arc;
use std::thread;
use std::time::Duration;

use super::command::{Answer, Command, carry_out};
use crate::runner::CommandSender;

/// The longest command, without the end of the line.
pub const MAX_LINE_BYTES: usize = 64 * 1024;
pub const MAX_CONNECTIONS: usize = 8;

/// Opens the port; 0 takes a free one. Returns the number of the port.
pub fn open(port: u16, commands: CommandSender) -> std::io::Result<u16> {
    let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, port))?;
    let port = listener.local_addr()?.port();
    thread::Builder::new()
        .name("control-port".to_string())
        .spawn(move || listen(&listener, &commands))?;
    Ok(port)
}

fn listen(listener: &TcpListener, commands: &CommandSender) {
    // One reference per open connection, besides this one.
    let open = Arc::new(());
    for stream in listener.incoming() {
        let Ok(stream) = stream else {
            // for example too many open files: do not spin
            thread::sleep(Duration::from_millis(100));
            continue;
        };
        if Arc::strong_count(&open) > MAX_CONNECTIONS {
            let _ = send(
                &stream,
                &Err(format!("more than {MAX_CONNECTIONS} connections")),
            );
            continue;
        }
        let guard = open.clone();
        let commands = commands.clone();
        let started = thread::Builder::new()
            .name("control-connection".to_string())
            .spawn(move || {
                let _ = serve(&stream, &commands);
                drop(guard);
            });
        if let Err(error) = started {
            log::error!("A connection to the control port was dropped: {error}");
        }
    }
}

fn serve(stream: &TcpStream, commands: &CommandSender) -> std::io::Result<()> {
    let mut reader = BufReader::new(stream);
    let mut line = Vec::new();
    loop {
        line.clear();
        // one byte more than allowed, and one for the end of the line
        let limit = MAX_LINE_BYTES as u64 + 2;
        reader.by_ref().take(limit).read_until(b'\n', &mut line)?;
        if line.is_empty() {
            return Ok(());
        }
        if line.ends_with(b"\n") {
            line.pop();
        }
        let command = if line.len() > MAX_LINE_BYTES {
            Err(format!("a command has at most {MAX_LINE_BYTES} bytes"))
        } else {
            serde_json::from_slice::<Command>(&line)
                .map_err(|error| format!("not a command: {error}"))
        };
        match command {
            Ok(command) => {
                let is_end = command == Command::Quit {};
                let answer = carry_out(command, commands, || is_closed(stream));
                send(stream, &answer)?;
                if is_end {
                    log::info!("Ended through the control port");
                    std::process::exit(0);
                }
            }
            Err(error) => {
                send(stream, &Err(error))?;
                return hang_up(&mut reader);
            }
        }
    }
}

/// Whether the client has closed the connection, or its sending half.
///
/// Without this an abandoned `wait` would let time run on and keep its place.
fn is_closed(stream: &TcpStream) -> bool {
    if stream.set_nonblocking(true).is_err() {
        return true;
    }
    let seen = stream.peek(&mut [0]);
    let blocks = stream.set_nonblocking(false).is_ok();
    match seen {
        Ok(count) => count == 0 || !blocks,
        Err(error) => error.kind() != std::io::ErrorKind::WouldBlock || !blocks,
    }
}

/// Ends the connection so that the last answer arrives.
///
/// Closing while input is still unread would throw the answer away.
fn hang_up(reader: &mut BufReader<&TcpStream>) -> std::io::Result<()> {
    let stream = *reader.get_ref();
    stream.shutdown(Shutdown::Write)?;
    stream.set_read_timeout(Some(Duration::from_millis(500)))?;
    std::io::copy(&mut reader.take(1024 * 1024), &mut std::io::sink())?;
    Ok(())
}

fn send(mut stream: &TcpStream, answer: &Answer) -> std::io::Result<()> {
    let mut line = match answer {
        Ok(value) => json!({ "ok": value }),
        Err(error) => json!({ "error": error }),
    }
    .to_string();
    line.push('\n');
    stream.write_all(line.as_bytes())
}
