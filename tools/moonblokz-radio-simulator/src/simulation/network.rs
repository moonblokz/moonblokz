//! Central network task driving the simulated channel.
//!
//! It waits for an event of a node, a command, or the end of the next CAD or
//! airtime window, and then evaluates what has ended: CAD windows, and packets
//! with their SINR and collisions.
//!
//! Everything here happens in an order that is the same in every run: the nodes
//! are visited by their identifier, and the one random generator comes from the
//! seed (DEC-694).

use embassy_executor::Spawner;
use embassy_futures::select::{Either3, select3};
use embassy_time::{Duration, Instant, Timer};
use moonblokz_radio_lib::{MAX_NODE_COUNT, MessageType, RadioMessage, RadioPacket, ScoringMatrix};
use rand::{SeedableRng, rngs::StdRng};
use std::collections::BTreeMap;
use std::fs;

use crate::ui::{NodeUIState, UIRefreshState};

use super::collector::Events;
use super::geometry::{distance_from_d2, distance2, is_intersect};
use super::node_task::node_task;
use super::signal_calculations::{
    calculate_air_time, calculate_effective_distance, calculate_rssi, calculate_snr_limit,
    dbm_to_mw, get_cad_time, mw_to_dbm,
};
use super::types::{
    AirtimeWaitingPacket, CAPTURE_THRESHOLD, CadItem, NetworkCommand, NetworkCommandReceiver, Node,
    NodeInputMessage, NodeInputQueue, NodeMessage, NodeOutputMessage, NodeOutputPayload,
    NodesOutputQueue, Point, Scene,
};

/// The largest scene file that is read.
const MAX_SCENE_BYTES: u64 = 64 * 1024 * 1024;

/// Validate scene configuration to reject malformed inputs.
///
/// Checks for common issues that would cause runtime problems:
/// - More nodes than the radio library has tasks for
/// - Node positions outside world bounds (0-10000)
/// - Unrealistic radio strength values (outside -30 to +30 dBm)
/// - Invalid LoRa parameters (SF must be 5-12, bandwidth must be positive)
/// - Invalid path loss parameters (exponent must be positive)
/// - Obstacle geometry issues (invalid rectangles, zero-radius circles)
/// - Duplicate node IDs
///
/// # Parameters
///
/// * `scene` - The parsed scene to validate
///
/// # Returns
///
/// `Ok(())` if validation passes, `Err(String)` with error description if validation fails.
fn validate_scene(scene: &Scene) -> Result<(), String> {
    // World coordinate bounds as per Obstacle documentation
    const MAX_WORLD_COORD: f64 = 10000.0;
    const MIN_RADIO_STRENGTH: f32 = -50.0;
    const MAX_RADIO_STRENGTH: f32 = 50.0;

    // Check node count
    if scene.nodes.is_empty() {
        return Err("Scene must contain at least one node".to_string());
    }
    if scene.nodes.len() > MAX_NODE_COUNT {
        return Err(format!(
            "Node count {} exceeds maximum of {}",
            scene.nodes.len(),
            MAX_NODE_COUNT
        ));
    }

    // Check for duplicate node IDs
    let mut node_ids = std::collections::HashSet::new();
    for node in &scene.nodes {
        if !node_ids.insert(node.node_id) {
            return Err(format!("Duplicate node_id found: {}", node.node_id));
        }
    }

    // Validate each node
    for node in &scene.nodes {
        // Check position bounds
        if node.position.x > MAX_WORLD_COORD || node.position.y > MAX_WORLD_COORD {
            return Err(format!(
                "Node {} position ({}, {}) exceeds world bounds (0-{})",
                node.node_id, node.position.x, node.position.y, MAX_WORLD_COORD
            ));
        }

        // Check radio strength is realistic
        if node.radio_strength < MIN_RADIO_STRENGTH || node.radio_strength > MAX_RADIO_STRENGTH {
            return Err(format!(
                "Node {} radio_strength {} dBm outside realistic range ({} to {} dBm)",
                node.node_id, node.radio_strength, MIN_RADIO_STRENGTH, MAX_RADIO_STRENGTH
            ));
        }
    }

    // Validate LoRa parameters
    if scene.lora_parameters.spreading_factor < 5 || scene.lora_parameters.spreading_factor > 12 {
        return Err(format!(
            "Invalid spreading_factor {}, must be 5-12",
            scene.lora_parameters.spreading_factor
        ));
    }
    if scene.lora_parameters.bandwidth == 0 {
        return Err("Invalid bandwidth, must be positive".to_string());
    }
    if scene.lora_parameters.coding_rate < 1 || scene.lora_parameters.coding_rate > 4 {
        return Err(format!(
            "Invalid coding_rate {}, must be 1-4 (representing 4/5 to 4/8)",
            scene.lora_parameters.coding_rate
        ));
    }
    if !(0.0..=65535.0).contains(&scene.lora_parameters.preamble_symbols) {
        return Err("Invalid preamble_symbols, must be between 0 and 65535".to_string());
    }

    // Validate path loss parameters
    if scene.path_loss_parameters.path_loss_exponent <= 0.0 {
        return Err("Invalid path_loss_exponent, must be positive".to_string());
    }
    if scene.path_loss_parameters.shadowing_sigma < 0.0 {
        return Err("Invalid shadowing_sigma, must be non-negative".to_string());
    }

    // Validate obstacles
    for (idx, obstacle) in scene.obstacles.iter().enumerate() {
        match obstacle {
            super::types::Obstacle::Rectangle { position } => {
                // Check bounds
                if position.top_left.x > MAX_WORLD_COORD
                    || position.top_left.y > MAX_WORLD_COORD
                    || position.bottom_right.x > MAX_WORLD_COORD
                    || position.bottom_right.y > MAX_WORLD_COORD
                {
                    return Err(format!(
                        "Obstacle {} (rectangle) has coordinates exceeding world bounds (0-{})",
                        idx, MAX_WORLD_COORD
                    ));
                }
                // Check that top-left is actually top-left and bottom-right is bottom-right
                if position.top_left.x >= position.bottom_right.x
                    || position.top_left.y >= position.bottom_right.y
                {
                    return Err(format!(
                        "Obstacle {} (rectangle) has invalid geometry: top-left ({}, {}) must be strictly less than bottom-right ({}, {})",
                        idx,
                        position.top_left.x,
                        position.top_left.y,
                        position.bottom_right.x,
                        position.bottom_right.y
                    ));
                }
            }
            super::types::Obstacle::Circle { position } => {
                // Check bounds
                if position.center.x > MAX_WORLD_COORD || position.center.y > MAX_WORLD_COORD {
                    return Err(format!(
                        "Obstacle {} (circle) center ({}, {}) exceeds world bounds (0-{})",
                        idx, position.center.x, position.center.y, MAX_WORLD_COORD
                    ));
                }
                // Check radius is non-zero and reasonable
                if position.radius == 0.0 {
                    return Err(format!("Obstacle {} (circle) has zero radius", idx));
                }
                // Check circle doesn't extend beyond world bounds
                let max_extent_x = position.center.x + position.radius;
                let max_extent_y = position.center.y + position.radius;
                if max_extent_x > MAX_WORLD_COORD || max_extent_y > MAX_WORLD_COORD {
                    return Err(format!(
                        "Obstacle {} (circle) extends beyond world bounds (0-{})",
                        idx, MAX_WORLD_COORD
                    ));
                }
            }
        }
    }

    Ok(())
}

/// Reads and checks a scene file.
///
/// The error says what is wrong and where, but repeats nothing of the content:
/// the path may come from another program.
pub fn read_scene(config_file_path: &str) -> Result<(Scene, Vec<u8>), String> {
    let file = fs::metadata(config_file_path)
        .map_err(|err| format!("Error reading config file: {err}"))?;
    if !file.is_file() || file.len() > MAX_SCENE_BYTES {
        return Err("Error reading config file: not a file, or too large".to_string());
    }
    let data =
        fs::read(config_file_path).map_err(|err| format!("Error reading config file: {err}"))?;
    let mut scene = serde_json::from_slice::<Scene>(&data).map_err(|err| {
        // serde quotes the content, except when it names a field of ours
        let text = err.to_string();
        let what = match text.strip_prefix("missing field") {
            Some(_) => text,
            None => format!("at line {} column {}", err.line(), err.column()),
        };
        format!("Error parsing config file: {what}")
    })?;

    // If background_image is specified, prepend the scene file's directory
    if let Some(ref bg_image) = scene.background_image {
        use std::path::Path;
        if let Some(parent_dir) = Path::new(config_file_path).parent() {
            let full_path = parent_dir.join(bg_image);
            scene.background_image = Some(full_path.to_string_lossy().to_string());
        }
    }

    // Pre-calculate scaling factors for distance calculations
    let world_width = scene.world_bottom_right.x - scene.world_top_left.x;
    let world_height = scene.world_bottom_right.y - scene.world_top_left.y;
    scene.scale_x = scene.width / world_width;
    scene.scale_y = scene.height / world_height;

    validate_scene(&scene).map_err(|err| format!("Invalid scene configuration: {err}"))?;
    Ok((scene, data))
}

/// Initialize and publish scene state to the UI.
///
/// Sends initial updates to the UI including:
/// - Link quality threshold values (poor/excellent limits)
/// - Complete node list with positions and pre-calculated effective radio ranges
/// - Obstacle list for map rendering
///
/// # Parameters
///
/// * `scene` - The loaded scene configuration
/// * `events` - Collector and window
fn initialize_scene_ui(scene: &Scene, events: &Events) {
    let scoring_matrix = ScoringMatrix::new_from_encoded(&scene.radio_module_config.scoring_matrix);
    let poor_limit = scoring_matrix.poor_limit;
    let excellent_limit = scoring_matrix.excellent_limit;

    events.emit(UIRefreshState::PoorAndExcellentLimits(
        poor_limit,
        excellent_limit,
    ));

    // Publish initial nodes to the UI (radio_strength rendered as effective distance in world units).
    events.emit(UIRefreshState::NodesUpdated(
        scene
            .nodes
            .iter()
            .map(|n| NodeUIState {
                node_id: n.node_id,
                position: Point {
                    x: n.position.x,
                    y: n.position.y,
                },
                radio_strength: calculate_effective_distance(
                    n.radio_strength as f32,
                    &scene.lora_parameters,
                    &scene.path_loss_parameters,
                ) as u32,
            })
            .collect(),
    ));

    // Publish obstacles to the UI
    events.emit(UIRefreshState::ObstaclesUpdated(scene.obstacles.clone()));

    // Publish scene dimensions to the UI
    {
        events.emit(UIRefreshState::SceneDimensionsUpdated(
            scene.world_top_left.clone(),
            scene.world_bottom_right.clone(),
            scene.width,
            scene.height,
        ));
    }

    if let Some(ref bg_image) = scene.background_image {
        log::info!("Background image specified: {:?}", bg_image);
        events.emit(UIRefreshState::BackgroundImageUpdated(Some(
            bg_image.clone(),
        )));
    }
}

/// Initialize nodes map and spawn node tasks.
///
/// For each node in the scene:
/// 1. Creates dedicated input/output queues for communication
/// 2. Spawns an async `node_task` to manage that node's radio stack
/// 3. Pre-calculates effective radio distance for range checks
/// 4. Initializes runtime-only fields (message history, event queues)
///
/// # Parameters
///
/// * `spawner` - Embassy spawner for creating async tasks
/// * `scene` - The loaded scene configuration
/// * `seed` - Seed of the run
/// * `nodes_output_channel` - Shared output channel for all nodes
///
/// # Returns
///
/// The nodes by identifier, or which one could not be started.
fn initialize_nodes(
    spawner: &Spawner,
    scene: &mut Scene,
    seed: u64,
    nodes_output_channel: &'static NodesOutputQueue,
) -> Result<BTreeMap<u32, Node>, String> {
    let mut nodes_map: BTreeMap<u32, Node> = BTreeMap::new();

    for mut node in scene.nodes.drain(..) {
        // INTENTIONAL LEAK: Box::leak provides 'static lifetime for Embassy channels.
        // Required to use the embedded moonblokz-radio-lib code in the simulator.
        let node_input_channel = Box::leak(Box::new(NodeInputQueue::new()));
        spawner
            .spawn(node_task(
                *spawner,
                scene.radio_module_config.clone(),
                node.node_id,
                node_seed(seed, node.node_id),
                nodes_output_channel.sender(),
                node_input_channel.receiver(),
            ))
            .map_err(|_| format!("Node {} could not be started", node.node_id))?;

        node.node_input_queue_sender = Some(node_input_channel.sender());
        node.cached_effective_distance = calculate_effective_distance(
            node.radio_strength,
            &scene.lora_parameters,
            &scene.path_loss_parameters,
        );
        nodes_map.insert(node.node_id, node);
    }

    Ok(nodes_map)
}

/// The seed of one node, from the seed of the run and the node's identifier.
///
/// The step of SplitMix64: neighbouring identifiers get unrelated seeds.
fn node_seed(seed: u64, node_id: u32) -> u64 {
    let mut z = seed.wrapping_add((u64::from(node_id) + 1).wrapping_mul(0x9E37_79B9_7F4A_7C15));
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

/// Calculate the next interesting event time (earliest CAD or airtime completion).
///
/// Scans all nodes to find the earliest timestamp when something needs processing:
/// - Airtime windows ending (packet reception evaluation)
/// - CAD (Channel Activity Detection) windows ending
///
/// Returns `Instant::MAX` if no events are pending.
///
/// # Parameters
///
/// * `nodes_map` - Map of all nodes with their pending events
///
/// # Returns
///
/// The `Instant` of the next event requiring processing.
fn calculate_next_event_time(nodes_map: &BTreeMap<u32, Node>) -> Instant {
    let mut next_event = Instant::MAX;

    for node in nodes_map.values() {
        for airtime_packet in &node.airtime_waiting_packets {
            if !airtime_packet.processed {
                let packet_end = airtime_packet.start_time + airtime_packet.airtime;
                if packet_end < next_event {
                    next_event = packet_end;
                }
            }
        }

        for cad_item in &node.cad_waiting_list {
            if cad_item.end_time < next_event {
                next_event = cad_item.end_time;
            }
        }
    }

    next_event
}

/// Handle a radio packet transmission from a node.
///
/// Processing steps:
/// 1. Record the transmission in the sender's message history
/// 2. Queue the sender's own airtime window (for self-interference modeling)
/// 3. Update global packet counters and notify UI
/// 4. Find all target nodes within radio range and not blocked by obstacles
/// 5. Distribute the packet to each target by queueing their airtime windows
///
/// Special handling for AddBlock messages: notifies UI to track measurement progress.
///
/// # Parameters
///
/// * `node_id` - ID of the transmitting node
/// * `packet` - The radio packet being transmitted
/// * `nodes_map` - Mutable map of all nodes
/// * `scene` - Scene configuration (for propagation parameters)
/// * `rng` - Random numbers of the channel
/// * `events` - Collector and window
fn handle_radio_transfer(
    node_id: u32,
    packet: RadioPacket,
    nodes_map: &mut BTreeMap<u32, Node>,
    scene: &Scene,
    rng: &mut StdRng,
    events: &Events,
) {
    // Handle special message types for UI
    let sequence: Option<u32> = if packet.message_type() == MessageType::AddBlock as u8 {
        let seq = u32::from_le_bytes([
            packet.data[5],
            packet.data[6],
            packet.data[7],
            packet.data[8],
        ]);
        events.emit(UIRefreshState::SendMessageInMeasurement(seq));
        Some(seq)
    } else if packet.message_type() == MessageType::RequestBlockPart as u8 {
        // For RequestBlockPart, sequence is at the same offset as AddBlock
        Some(u32::from_le_bytes([
            packet.data[5],
            packet.data[6],
            packet.data[7],
            packet.data[8],
        ]))
    } else {
        None
    };

    let (node_position, node_radio_strength, node_effective_distance) = {
        let node = match nodes_map.get_mut(&node_id) {
            Some(n) => n,
            None => return,
        };

        events.packet(
            node_id,
            NodeMessage {
                timestamp: Instant::now(),
                message_type: packet.message_type(),
                sender_node: node_id,
                packet_size: packet.length,
                packet_index: packet.packet_index() + 1,
                link_quality: 63,
                packet_count: packet.total_packet_count(),
                collision: false,
                sequence,
            },
        );

        // Enqueue the transmitter's own airtime window for collision modeling.
        let airtime_ms =
            (calculate_air_time(&scene.lora_parameters, packet.length) * 1000.0) as u64;
        node.push_airtime_packet(AirtimeWaitingPacket {
            packet: packet.clone(),
            sender_node_id: node_id,
            start_time: Instant::now(),
            airtime: Duration::from_millis(airtime_ms),
            rssi: calculate_rssi(0.0, node.radio_strength, &scene.path_loss_parameters, rng),
            processed: true,
        });

        (
            node.position.clone(),
            node.radio_strength,
            node.cached_effective_distance,
        )
    };

    // Notify UI of transmission
    events.emit(UIRefreshState::NodeSentRadioMessage(
        node_id,
        packet.message_type(),
        node_effective_distance as u32,
    ));

    // Find target receivers within range and not occluded
    let target_node_ids = find_target_nodes(
        node_id,
        &node_position,
        node_effective_distance,
        nodes_map,
        scene,
    );

    // Queue packet reception for each target
    distribute_packet_to_targets(
        &packet,
        node_id,
        &node_position,
        node_radio_strength,
        &target_node_ids,
        nodes_map,
        scene,
        rng,
    );
}

/// Find all target nodes within radio range and not blocked by obstacles.
///
/// Uses squared distance for efficiency (avoiding sqrt in the hot path).
/// Only nodes within the sender's effective distance AND with clear line-of-sight
/// (no obstacle intersection) are included.
///
/// # Parameters
///
/// * `sender_id` - ID of the transmitting node (excluded from targets)
/// * `sender_position` - 2D position of the sender
/// * `sender_effective_distance` - Pre-calculated maximum range
/// * `nodes_map` - Map of all nodes
/// * `scene` - Scene configuration (for obstacle checks)
///
/// # Returns
///
/// Vector of node IDs that can receive the transmission.
fn find_target_nodes(
    sender_id: u32,
    sender_position: &Point,
    sender_effective_distance: f32,
    nodes_map: &BTreeMap<u32, Node>,
    scene: &Scene,
) -> Vec<u32> {
    let eff2 = (sender_effective_distance as f64).powi(2);
    let mut target_ids = Vec::new();

    for (&other_id, other_node) in nodes_map.iter() {
        if other_id == sender_id {
            continue;
        }

        let d2 = distance2(sender_position, &other_node.position, scene);
        if d2 < eff2 {
            if !is_intersect(sender_position, &other_node.position, &scene.obstacles) {
                target_ids.push(other_id);
            }
        }
    }

    target_ids
}

/// Distribute a packet to all target nodes, computing RSSI and airtime.
///
/// For each target node:
/// 1. Calculate the distance from sender to receiver
/// 2. Compute received signal strength (RSSI) including path loss and shadowing
/// 3. Calculate packet airtime based on LoRa parameters
/// 4. Queue an `AirtimeWaitingPacket` for later collision evaluation
///
/// The queued packets are processed by the main event loop when their airtime expires.
///
/// # Parameters
///
/// * `packet` - The radio packet to distribute
/// * `sender_id` - ID of the sender (for logging)
/// * `sender_position` - Sender's 2D position (for distance calculation)
/// * `sender_radio_strength` - Sender's TX power in dBm
/// * `target_node_ids` - List of nodes within range
/// * `nodes_map` - Mutable map of all nodes
/// * `scene` - Scene configuration (for propagation model)
/// * `rng` - Random numbers of the channel
fn distribute_packet_to_targets(
    packet: &RadioPacket,
    sender_id: u32,
    sender_position: &Point,
    sender_radio_strength: f32,
    target_node_ids: &[u32],
    nodes_map: &mut BTreeMap<u32, Node>,
    scene: &Scene,
    rng: &mut StdRng,
) {
    let airtime_ms = (calculate_air_time(&scene.lora_parameters, packet.length) * 1000.0) as u64;

    for &target_id in target_node_ids {
        let target_node = match nodes_map.get_mut(&target_id) {
            Some(n) => n,
            None => continue,
        };

        let d2 = distance2(sender_position, &target_node.position, scene);
        let distance = distance_from_d2(d2);
        target_node.push_airtime_packet(AirtimeWaitingPacket {
            packet: packet.clone(),
            sender_node_id: sender_id,
            start_time: Instant::now(),
            airtime: Duration::from_millis(airtime_ms),
            rssi: calculate_rssi(
                distance as f32,
                sender_radio_strength,
                &scene.path_loss_parameters,
                rng,
            ),
            processed: false,
        });
    }
}

/// Process CAD (Channel Activity Detection) requests for all nodes.
///
/// CAD is used by nodes to sense if the channel is busy before transmitting.
/// For each pending CAD request:
/// 1. Check if any airtime windows overlap with the CAD window
/// 2. Send CAD response (true if activity detected, false otherwise)
/// 3. Remove completed CAD items from the waiting list
///
/// This models the LoRa CAD feature which detects preambles without full decoding.
///
/// # Parameters
///
/// * `nodes_map` - Mutable map of all nodes with pending CAD requests
/// * `now` - The present time
fn process_cad_requests(nodes_map: &mut BTreeMap<u32, Node>, now: Instant) {
    for node in nodes_map.values_mut() {
        // the clock stops exactly at the end of a window, so an end that is now has passed
        let (ended, open): (Vec<_>, Vec<_>) = std::mem::take(&mut node.cad_waiting_list)
            .into_iter()
            .partition(|item| item.end_time <= now);
        node.cad_waiting_list = open;
        for cad_item in ended {
            let activity = node.airtime_waiting_packets.iter().any(|packet| {
                packet.start_time < cad_item.end_time
                    && packet.start_time + packet.airtime > cad_item.start_time
            });
            node.deliver(NodeInputMessage::CADResponse(activity));
        }
    }
}

/// Clean up outdated airtime packets and find the next packet to process: of
/// those whose airtime is over, the one that ended first.
///
/// A packet still on the air is not evaluated: what starts before its end can
/// still destroy it.
fn find_next_packet_to_process(
    node: &mut Node,
    now: Instant,
) -> Option<(usize, Instant, Instant, f32)> {
    // Find earliest start time of unprocessed packets
    let earliest_start_time = node
        .airtime_waiting_packets
        .iter()
        .filter(|p| !p.processed)
        .map(|p| p.start_time)
        .min()
        .unwrap_or(now);

    // Clean up processed packets that are no longer relevant
    node.airtime_waiting_packets.retain(|packet| {
        !packet.processed || packet.start_time + packet.airtime >= earliest_start_time
    });

    node.airtime_waiting_packets
        .iter()
        .enumerate()
        .map(|(i, p)| (i, p, p.start_time + p.airtime))
        .filter(|(_, p, end)| !p.processed && *end <= now)
        .min_by_key(|(_, _, end)| *end)
        .map(|(i, p, end)| (i, p.start_time, end, p.rssi))
}

/// Whether another packet on the air at the same time costs the receiver this one.
///
/// A receiver stays with the packet it is locked to: the earlier one, if it can
/// be received at all. Only a later packet that is much stronger takes it away.
/// Of two that start at the same moment only a much stronger one is received.
fn is_destroyed_by(
    (start, rssi): (Instant, f32),
    (other_start, other_rssi): (Instant, f32),
    noise_floor: f32,
    snr_limit: f32,
) -> bool {
    if other_start <= start {
        other_rssi - noise_floor > snr_limit && rssi - other_rssi <= CAPTURE_THRESHOLD
    } else {
        other_rssi - rssi > CAPTURE_THRESHOLD
    }
}

/// Process packet reception, including collision detection and SINR calculation.
///
/// Determines whether a packet is successfully received by:
/// 1. Computing total noise (baseline noise floor + interfering signals)
/// 2. Calculating SINR (Signal to Interference plus Noise Ratio)
/// 3. Checking for destructive collisions (capture effect)
/// 4. Comparing SINR against the required SNR limit
///
/// ## Collision Detection
///
/// - **Lock and capture**: see [`is_destroyed_by`]
/// - **Interference**: Overlapping signals add to noise floor
///
/// Successful packets are delivered to the node's input queue with link quality.
/// Collisions are logged to the message history but not delivered.
///
/// # Parameters
///
/// * `node` - Mutable reference to the receiving node
/// * `packet_index` - Index of packet in the airtime waiting list
/// * `packet_start` - When packet transmission started
/// * `packet_end` - When packet transmission ends
/// * `packet_rssi` - Received signal strength in dBm
/// * `scene` - Scene configuration (for SNR limit)
/// * `events` - Collector and window
fn process_packet_reception(
    node: &mut Node,
    packet_index: usize,
    packet_start: Instant,
    packet_end: Instant,
    packet_rssi: f32,
    scene: &Scene,
    events: &Events,
) {
    node.airtime_waiting_packets[packet_index].processed = true;

    let snr_limit = calculate_snr_limit(&scene.lora_parameters);
    let mut sum_noise = dbm_to_mw(scene.path_loss_parameters.noise_floor);
    let mut collision = false;
    let mut destructive_collision = false;

    // Check for overlapping packets and collisions
    for (i, other_packet) in node.airtime_waiting_packets.iter().enumerate() {
        if i == packet_index {
            continue;
        }

        let other_start = other_packet.start_time;
        let other_end = other_start + other_packet.airtime;

        // Check if packets overlap in time
        if other_start < packet_end && other_end > packet_start {
            destructive_collision |= is_destroyed_by(
                (packet_start, packet_rssi),
                (other_start, other_packet.rssi),
                scene.path_loss_parameters.noise_floor,
                snr_limit,
            );

            sum_noise += dbm_to_mw(other_packet.rssi);
            collision = true;
        }
    }

    let total_noise = mw_to_dbm(sum_noise);
    let sinr = packet_rssi - total_noise;
    let link_quality = moonblokz_radio_lib::calculate_link_quality(packet_rssi as i16, sinr as i16);

    let packet = &node.airtime_waiting_packets[packet_index];

    // Extract sequence for AddBlock and RequestBlockPart messages
    let sequence: Option<u32> = if packet.packet.message_type() == MessageType::AddBlock as u8 {
        Some(u32::from_le_bytes([
            packet.packet.data[5],
            packet.packet.data[6],
            packet.packet.data[7],
            packet.packet.data[8],
        ]))
    } else if packet.packet.message_type() == MessageType::RequestBlockPart as u8 {
        // For RequestBlockPart, sequence is at the same offset as AddBlock
        Some(u32::from_le_bytes([
            packet.packet.data[5],
            packet.packet.data[6],
            packet.packet.data[7],
            packet.packet.data[8],
        ]))
    } else {
        None
    };

    let received = sinr >= snr_limit && !destructive_collision;
    if !received && !collision {
        return; // too weak, and nobody else was on the air
    }
    events.packet(
        node.node_id,
        NodeMessage {
            timestamp: Instant::now(),
            message_type: packet.packet.message_type(),
            sender_node: packet.sender_node_id,
            packet_size: packet.packet.length,
            packet_index: packet.packet.packet_index() + 1,
            packet_count: packet.packet.total_packet_count(),
            collision: !received,
            link_quality,
            sequence,
        },
    );
    if received {
        let packet = packet.packet.clone();
        node.deliver(NodeInputMessage::RadioTransfer(
            moonblokz_radio_lib::ReceivedPacket {
                packet,
                link_quality,
            },
        ));
    }
}

/// Process all pending packet receptions across all nodes.
fn process_all_packet_receptions(
    nodes_map: &mut BTreeMap<u32, Node>,
    scene: &Scene,
    events: &Events,
    now: Instant,
) {
    for node in nodes_map.values_mut() {
        while let Some((packet_index, packet_start, packet_end, packet_rssi)) =
            find_next_packet_to_process(node, now)
        {
            process_packet_reception(
                node,
                packet_index,
                packet_start,
                packet_end,
                packet_rssi,
                scene,
                events,
            );
        }
    }
}

/// Starts the nodes of a scene and the task that connects them.
pub fn start(
    spawner: Spawner,
    mut scene: Scene,
    seed: u64,
    events: Events,
    commands: NetworkCommandReceiver,
) -> Result<(), String> {
    initialize_scene_ui(&scene, &events);
    // INTENTIONAL LEAK: Box::leak provides 'static lifetime for Embassy channels.
    // Required to use the embedded moonblokz-radio-lib code in the simulator.
    let nodes_output_channel = Box::leak(Box::new(NodesOutputQueue::new()));
    let nodes_map = initialize_nodes(&spawner, &mut scene, seed, nodes_output_channel)?;
    spawner
        .spawn(network_task(
            scene,
            nodes_map,
            nodes_output_channel,
            StdRng::seed_from_u64(seed),
            events,
            commands,
        ))
        .map_err(|_| "The simulation is already running".to_string())
}

/// Central network task; see the description of the module.
#[embassy_executor::task]
async fn network_task(
    scene: Scene,
    mut nodes_map: BTreeMap<u32, Node>,
    nodes_output_channel: &'static NodesOutputQueue,
    mut rng: StdRng,
    events: Events,
    commands: NetworkCommandReceiver,
) {
    let cad_time = get_cad_time(&scene.lora_parameters);

    loop {
        // A node with a full queue has no event to wait for: ask again soon.
        let mut wait_deadline = calculate_next_event_time(&nodes_map);
        for node in nodes_map.values_mut() {
            if node.flush_backlog() {
                wait_deadline = wait_deadline.min(Instant::now() + Duration::from_millis(1));
            }
        }

        match select3(
            nodes_output_channel.receiver().receive(),
            commands.receive(),
            Timer::at(wait_deadline),
        )
        .await
        {
            Either3::First(NodeOutputMessage { node_id, payload }) => match payload {
                NodeOutputPayload::RadioTransfer(packet) => {
                    handle_radio_transfer(
                        node_id,
                        packet,
                        &mut nodes_map,
                        &scene,
                        &mut rng,
                        &events,
                    );
                }
                NodeOutputPayload::MessageReceived(_message) => {
                    // TODO: handle message receipt UI/state if needed
                }
                NodeOutputPayload::FullMessage(message) => events.message(node_id, message),
                NodeOutputPayload::RequestCAD => {
                    if let Some(node) = nodes_map.get_mut(&node_id) {
                        let now = Instant::now();
                        node.cad_waiting_list.push(CadItem {
                            start_time: now,
                            end_time: now + cad_time,
                        });
                    }
                }
                NodeOutputPayload::NodeReachedInMeasurement(measurement_id) => {
                    events.emit(UIRefreshState::NodeReachedInMeasurement(
                        node_id,
                        measurement_id,
                    ));
                }
            },
            Either3::Second(command) => {
                // the runner has checked the identifier of the node
                let (node_id, message) = match command {
                    NetworkCommand::Measure { node, id } => {
                        let message_body: [u8; 2000] = [22; 2000];
                        // 2000 bytes always fit into a message
                        let Ok(message) = RadioMessage::add_block_with(node, id, &message_body)
                        else {
                            continue;
                        };
                        (node, NodeInputMessage::SendMessage(message))
                    }
                    NetworkCommand::Matrix { node } => {
                        (node, NodeInputMessage::RequestConnectionMatrix)
                    }
                };
                if let Some(node) = nodes_map.get_mut(&node_id) {
                    node.deliver(message);
                }
            }
            Either3::Third(_) => {
                let now = Instant::now();
                process_cad_requests(&mut nodes_map, now);
                process_all_packet_receptions(&mut nodes_map, &scene, &events, now);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::simulation::types::{NODE_BACKLOG_CAPACITY, NODE_INPUT_QUEUE_SIZE};

    const NOISE_FLOOR: f32 = -120.0;
    const SNR_LIMIT: f32 = -7.5;

    fn millis(ms: u64) -> Instant {
        Instant::from_millis(ms)
    }

    fn scene() -> Scene {
        read_scene("scenes/simulation/basic.json").unwrap().0
    }

    /// A node that has its queue, which nobody empties.
    fn node() -> (Node, &'static NodeInputQueue) {
        let queue: &'static NodeInputQueue = Box::leak(Box::new(NodeInputQueue::new()));
        let mut node = scene().nodes.remove(0);
        node.node_input_queue_sender = Some(queue.sender());
        (node, queue)
    }

    fn packet(sender_node_id: u32, start: u64, airtime: u64, rssi: f32) -> AirtimeWaitingPacket {
        AirtimeWaitingPacket {
            packet: RadioPacket {
                data: [6; moonblokz_radio_lib::RADIO_PACKET_SIZE],
                length: 50,
            },
            sender_node_id,
            start_time: millis(start),
            airtime: Duration::from_millis(airtime),
            processed: false,
            rssi,
        }
    }

    /// Something else wakes the network in the middle of a packet: it has to wait.
    #[test]
    fn a_packet_is_not_evaluated_before_its_end() {
        let (mut node, _) = node();
        node.airtime_waiting_packets = vec![packet(2, 0, 100, -90.0)];
        assert!(find_next_packet_to_process(&mut node, millis(50)).is_none());
        // starts after the event and disturbs what is still on the air
        node.airtime_waiting_packets.push(packet(3, 60, 100, -60.0));
        assert!(find_next_packet_to_process(&mut node, millis(99)).is_none());
        let found = find_next_packet_to_process(&mut node, millis(100)).unwrap();
        assert_eq!((found.0, found.1, found.2), (0, millis(0), millis(100)));
    }

    /// A long packet that began first must not be taken before a short one that ended first.
    #[test]
    fn packets_are_evaluated_in_the_order_of_their_ends() {
        let (mut node, _) = node();
        node.airtime_waiting_packets = vec![packet(2, 0, 300, -90.0), packet(3, 50, 100, -90.0)];
        let found = find_next_packet_to_process(&mut node, millis(400)).unwrap();
        assert_eq!(found.0, 1);
    }

    /// The interferer is evaluated first, and still counts for the longer packet.
    #[test]
    fn an_evaluated_packet_goes_on_disturbing() {
        let (mut node, _) = node();
        let mut short = packet(3, 50, 100, -60.0);
        short.processed = true;
        node.airtime_waiting_packets = vec![packet(2, 0, 300, -90.0), short];
        assert!(find_next_packet_to_process(&mut node, millis(300)).is_some());
        assert_eq!(node.airtime_waiting_packets.len(), 2);
    }

    fn destroyed(packet: (u64, f32), other: (u64, f32)) -> bool {
        is_destroyed_by(
            (millis(packet.0), packet.1),
            (millis(other.0), other.1),
            NOISE_FLOOR,
            SNR_LIMIT,
        )
    }

    /// Two packets, the second starts later: who of them is lost, by the difference in dB.
    #[test]
    fn the_receiver_stays_with_the_first_packet_up_to_6_db() {
        let first = (0, -90.0);
        for (later_rssi, first_lost, later_lost) in [
            (-100.0, false, true),
            (-90.0, false, true),
            (-84.1, false, true),
            (-83.9, true, false),
        ] {
            let later = (10, later_rssi);
            assert_eq!(destroyed(first, later), first_lost, "{later_rssi}");
            assert_eq!(destroyed(later, first), later_lost, "{later_rssi}");
        }
    }

    #[test]
    fn of_two_packets_at_the_same_moment_at_most_one_is_received() {
        for (rssi, other, lost) in [
            (-90.0, -90.0, true),
            (-90.0, -95.9, true),
            (-90.0, -96.1, false),
            (-90.0, -60.0, true),
        ] {
            assert_eq!(destroyed((5, rssi), (5, other)), lost, "{other}");
        }
    }

    /// Nobody locks to a packet that cannot be received: -127.5 dBm is the limit here.
    #[test]
    fn a_packet_too_weak_to_be_received_holds_nobody() {
        let later = (10, -126.0);
        assert!(!destroyed(later, (0, -127.6)));
        assert!(destroyed(later, (0, -127.4)));
    }

    /// The rules in use: the stronger and earlier packet arrives, the other is a collision.
    #[test]
    fn of_two_packets_the_earlier_one_is_received() {
        let (mut node, queue) = node();
        let node_id = node.node_id;
        let scene = scene();
        let events = Events::new(None);
        events.emit(UIRefreshState::NodesUpdated(vec![NodeUIState {
            node_id,
            position: Point { x: 0.0, y: 0.0 },
            radio_strength: 1,
        }]));
        node.airtime_waiting_packets = vec![packet(8, 0, 100, -60.0), packet(9, 50, 100, -80.0)];
        let mut nodes = BTreeMap::from([(node_id, node)]);
        process_all_packet_receptions(&mut nodes, &scene, &events, millis(150));
        let collector = events.collector();
        let seen: Vec<_> = collector.nodes[&node_id]
            .packets
            .iter()
            .map(|packet| (packet.sender_node, packet.collision))
            .collect();
        assert_eq!(seen, [(8, false), (9, true)]);
        assert_eq!(queue.len(), 1);
    }

    /// The clock stops exactly at the end of a window.
    #[test]
    fn a_channel_check_is_answered_at_its_end() {
        let (mut node, queue) = node();
        node.cad_waiting_list = vec![
            CadItem {
                start_time: millis(90),
                end_time: millis(110),
            },
            CadItem {
                start_time: millis(100),
                end_time: millis(120),
            },
        ];
        node.airtime_waiting_packets = vec![packet(2, 0, 100, -90.0)];
        let mut nodes = BTreeMap::from([(1, node)]);
        process_cad_requests(&mut nodes, millis(109));
        assert!(queue.is_empty());
        process_cad_requests(&mut nodes, millis(110));
        assert!(matches!(
            queue.try_receive(),
            Ok(NodeInputMessage::CADResponse(true))
        ));
        assert!(queue.is_empty());
        process_cad_requests(&mut nodes, millis(120));
        // the packet ended when this window began
        assert!(matches!(
            queue.try_receive(),
            Ok(NodeInputMessage::CADResponse(false))
        ));
    }

    /// A full queue neither stops the network nor loses an answer, and the order stays.
    #[test]
    fn a_busy_node_gets_everything_later() {
        let (mut node, queue) = node();
        let count = NODE_INPUT_QUEUE_SIZE * 2 + 1;
        for i in 0..count {
            node.deliver(NodeInputMessage::CADResponse(i % 3 == 0));
        }
        assert!(queue.is_full());
        let mut got = Vec::new();
        for _ in 0..count {
            while let Ok(NodeInputMessage::CADResponse(activity)) = queue.try_receive() {
                got.push(activity);
            }
            node.flush_backlog();
        }
        assert_eq!(got.len(), count);
        assert!(got.iter().enumerate().all(|(i, a)| *a == (i % 3 == 0)));
        assert!(!node.flush_backlog());
        for _ in 0..NODE_BACKLOG_CAPACITY + NODE_INPUT_QUEUE_SIZE + 5 {
            node.deliver(NodeInputMessage::CADResponse(true));
        }
        assert_eq!(node.backlog.len(), NODE_BACKLOG_CAPACITY);
    }

    #[test]
    fn the_seed_of_a_node_depends_on_run_and_node() {
        assert_eq!(node_seed(1, 7), node_seed(1, 7));
        assert_ne!(node_seed(1, 7), node_seed(1, 8));
        assert_ne!(node_seed(1, 7), node_seed(2, 7));
    }

    /// Airtimes are computed from it; an endless one would stop the program.
    #[test]
    fn an_endless_preamble_is_refused() {
        let mut scene = scene();
        for (symbols, is_valid) in [(65535.0, true), (3e38, false), (f32::NAN, false)] {
            scene.lora_parameters.preamble_symbols = symbols;
            assert_eq!(validate_scene(&scene).is_ok(), is_valid, "{symbols}");
        }
    }

    #[test]
    fn a_scene_has_at_most_as_many_nodes_as_can_run() {
        let mut scene = scene();
        let (x, y) = (scene.nodes[0].position.x, scene.nodes[0].position.y);
        let mut fill = |count: usize| {
            scene.nodes = (1..=count as u32)
                .map(|node_id| Node {
                    node_id,
                    position: Point { x, y },
                    radio_strength: 20.0,
                    node_input_queue_sender: None,
                    backlog: Default::default(),
                    airtime_waiting_packets: Vec::new(),
                    cad_waiting_list: Vec::new(),
                    cached_effective_distance: 0.0,
                })
                .collect();
            validate_scene(&scene)
        };
        assert!(fill(MAX_NODE_COUNT).is_ok());
        assert!(fill(MAX_NODE_COUNT + 1).is_err());
    }
}
