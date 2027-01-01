//! Connection matrix parsing utilities shared between simulation and analyzer.

use embassy_time::Instant;
use std::collections::HashMap;

/// Decoded connection matrix for a requester node.
#[derive(Debug, Clone)]
pub struct ConnectionMatrix {
    pub requester_node_id: u32,
    pub node_count: usize,
    /// Timestamp from the log line that ended the matrix.
    pub timestamp: Instant,
    /// Node IDs in row/column order.
    pub node_ids: Vec<u32>,
    /// Link quality values [row][col], 0-63.
    pub values: Vec<Vec<u8>>,
}

/// A matrix of which the end has not been read yet.
#[derive(Debug, Default)]
struct Unfinished {
    node_count: usize,
    /// Rows in the order in which they came; a long row comes in several lines.
    rows: Vec<(u32, Vec<u8>)>,
}

/// Stateful parser for *TM9* connection matrix logs.
///
/// The lines of several nodes may be mixed: each node has its own state.
#[derive(Debug, Default)]
pub struct ConnectionMatrixParser {
    unfinished: HashMap<u32, Unfinished>,
}

impl ConnectionMatrixParser {
    pub fn new() -> Self {
        Self::default()
    }

    /// Handle a single log content line (after the [node_id] prefix).
    ///
    /// Returns the matrix when its end line is read. A matrix with a missing or
    /// damaged row is dropped: its columns are named by the order of the rows.
    pub fn handle_line(
        &mut self,
        requester_node_id: u32,
        timestamp: Instant,
        content: &str,
    ) -> Option<ConnectionMatrix> {
        if !content.contains("*TM9*") {
            return None;
        }

        if let Some(node_count) = parse_start_line(content) {
            let rows = Vec::new();
            self.unfinished
                .insert(requester_node_id, Unfinished { node_count, rows });
        } else if let Some((row_node_id, values_chunk)) = parse_row_line(content) {
            let rows = &mut self.unfinished.get_mut(&requester_node_id)?.rows;
            let values = decode_chunk(values_chunk)?;
            match rows.iter_mut().find(|(id, _)| *id == row_node_id) {
                Some((_, row)) => row.extend(values),
                None => rows.push((row_node_id, values)),
            }
        } else if is_end_line(content) {
            let Unfinished { node_count, rows } = self.unfinished.remove(&requester_node_id)?;
            if node_count == 0
                || rows.len() != node_count
                || rows.iter().any(|(_, row)| row.len() != node_count)
            {
                return None;
            }
            let (node_ids, values) = rows.into_iter().unzip();
            return Some(ConnectionMatrix {
                requester_node_id,
                node_count,
                timestamp,
                node_ids,
                values,
            });
        }
        None
    }
}

fn parse_start_line(content: &str) -> Option<usize> {
    let marker = "Logging Connection Matrix, node_count:";
    let idx = content.find(marker)?;
    let tail = &content[idx + marker.len()..];
    tail.trim().parse::<usize>().ok()
}

fn parse_row_line(content: &str) -> Option<(u32, &str)> {
    let marker = "connection_matrix_row:";
    let idx = content.find(marker)?;
    let tail = &content[idx + marker.len()..];
    let mut parts = tail.splitn(2, ", values:");
    let row_str = parts.next()?.trim();
    let values = parts.next()?.trim();
    let row_id = row_str.parse::<u32>().ok()?;
    Some((row_id, values))
}

fn is_end_line(content: &str) -> bool {
    content.contains("Logging Connection Matrix ended")
}

fn decode_chunk(values: &str) -> Option<Vec<u8>> {
    let mut decoded = Vec::with_capacity(values.len());
    for c in values.bytes() {
        let v = match c {
            b'A'..=b'Z' => c - b'A',
            b'a'..=b'z' => 26 + (c - b'a'),
            b'0'..=b'9' => 52 + (c - b'0'),
            b'-' => 62,
            b'_' => 63,
            _ => return None,
        };
        decoded.push(v);
    }
    Some(decoded)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn decode_values() {
        let v = decode_chunk("Aa0-_").unwrap();
        assert_eq!(v, vec![0, 26, 52, 62, 63]);
    }

    fn parse(lines: &[(u32, &str)]) -> Vec<ConnectionMatrix> {
        let mut parser = ConnectionMatrixParser::new();
        lines
            .iter()
            .filter_map(|(node, line)| {
                parser.handle_line(*node, Instant::MIN, &format!("*TM9* {line}"))
            })
            .collect()
    }

    const START: &str = "Logging Connection Matrix, node_count: 2";
    const END: &str = "Logging Connection Matrix ended";

    #[test]
    fn matrices_of_two_nodes_may_be_mixed() {
        let found = parse(&[
            (1, START),
            (2, START),
            (1, "connection_matrix_row: 1, values: _A"),
            (2, "connection_matrix_row: 2, values: _B"),
            (1, "connection_matrix_row: 2, values: C_"),
            (1, END),
            (2, "connection_matrix_row: 1, values: D_"),
            (2, END),
        ]);
        assert_eq!(found.len(), 2);
        assert_eq!(found[0].node_ids, [1, 2]);
        assert_eq!(found[0].values, [[63, 0], [2, 63]]);
        assert_eq!(found[1].node_ids, [2, 1]);
        assert_eq!(found[1].values, [[63, 1], [3, 63]]);
    }

    #[test]
    fn a_matrix_with_a_missing_row_is_dropped() {
        let lines = [
            (1, START),
            (1, "connection_matrix_row: 1, values: _A"),
            (1, END),
        ];
        assert!(parse(&lines).is_empty());
    }
}
