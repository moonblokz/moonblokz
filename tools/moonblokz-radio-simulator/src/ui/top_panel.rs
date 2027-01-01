//! # Top Panel - System Metrics and Controls
//!
//! This module renders the fixed-height top panel displaying:
//! - Column 1: Core system metrics (sim time, node count, throughput, collision rate)
//! - Column 2: Measurement data (distribution percentage, milestone times, packets/node ratio)
//! - Column 3: Simulation controls (speed slider, pause, recording, node ID display)
//!
//! The panel uses a 3-column layout to organize information clearly and provides
//! real-time feedback on simulation performance and network behavior.

use crate::time_driver::{SPEED_RANGE, Speed, set_speed};
use crate::ui::{AppState, OperatingMode, UICommand};
use chrono::{Local, TimeZone};
use eframe::egui;
use embassy_time::Duration;

/// Render the top panel with metrics and controls.
///
/// Creates a fixed-height (150px) top panel with three columns:
/// 1. System metrics showing simulation time, node count, and packet statistics
/// 2. Measurement data showing distribution progress and milestone times
/// 3. Control widgets for adjusting simulation speed and display options
///
/// # Parameters
///
/// * `ctx` - egui context
/// * `state` - Mutable application state for reading metrics and updating controls
pub fn render(ctx: &egui::Context, state: &mut AppState) {
    egui::TopBottomPanel::top("top_metrics")
        .exact_height(150.0)
        .show(ctx, |ui| {
            let throughput_tx = if state.start_time.elapsed().as_secs() > 0 {
                ((state.total_sent_packets as f64 / state.start_time.elapsed().as_secs() as f64)
                    * 60.0) as u64
            } else {
                0
            };

            let throughput_rx = if state.start_time.elapsed().as_secs() > 0 {
                ((state.total_received_packets as f64
                    / state.start_time.elapsed().as_secs() as f64)
                    * 60.0) as u64
            } else {
                0
            };

            let collision_rate = if state.total_received_packets > 0 {
                (state.total_collision as f64
                    / (state.total_received_packets as f64 + state.total_collision as f64))
                    * 100.0
            } else {
                0.0
            };

            ui.columns(3, |cols| {
                // Column 1: Title + core metrics
                cols[0].vertical(|ui| {
                    ui.heading("System Metrics");
                    ui.separator();
                    ui.horizontal(|ui| {
                        ui.label("Sim time:");
                        // Format time based on operating mode
                        let sim_time_str = match state.operating_mode {
                            OperatingMode::Simulation => {
                                // In simulation mode, show seconds since start
                                let sim_secs = embassy_time::Instant::now().as_secs();
                                format!("{:<6}", format!("{}s", sim_secs))
                            }
                            OperatingMode::RealtimeTracking | OperatingMode::LogVisualization => {
                                // In analyzer modes, use last_simulation_time with local timezone
                                if let Some(last_sim_time) = state.last_simulation_time {
                                    let timestamp_secs = last_sim_time.as_secs() as i64;
                                    let local_time =
                                        Local.timestamp_opt(timestamp_secs, 0).single();
                                    match local_time {
                                        Some(dt) => dt.format("%H:%M:%S").to_string(),
                                        None => "--:--:--".to_string(),
                                    }
                                } else {
                                    "--:--:--".to_string()
                                }
                            }
                        };
                        ui.label(egui::RichText::new(sim_time_str).monospace().strong());
                        ui.label("Total TX: ");
                        ui.label(
                            egui::RichText::new(state.total_sent_packets.to_string()).strong(),
                        );
                    });

                    let nodes_count_str = format!("{:<7}", state.nodes.len()); // fixed 7 chars, left-aligned (e.g., "42    ")

                    ui.horizontal(|ui| {
                        ui.label("Nodes:");
                        ui.label(egui::RichText::new(nodes_count_str).monospace().strong());
                        ui.label("  Echo results: ");
                        ui.label(egui::RichText::new(state.echo_result_count.to_string()).strong());
                    });
                    ui.horizontal(|ui| {
                        ui.label("Throughput(TX):");
                        ui.label(egui::RichText::new(format!("{}", throughput_tx)).strong());
                        ui.label("packets/minutes");
                    });
                    ui.horizontal(|ui| {
                        ui.label("Throughput(RX):");
                        ui.label(egui::RichText::new(format!("{}", throughput_rx)).strong());
                        ui.label("packets/minutes");
                    });

                    // Only show collision rate in Simulation mode (not available in analyzer modes)
                    if state.operating_mode == OperatingMode::Simulation {
                        ui.horizontal(|ui| {
                            ui.label("Collision rate:");
                            ui.label(
                                egui::RichText::new(format!("{:.2}", collision_rate)).strong(),
                            );
                            ui.label("%");
                        });
                    }
                });

                // Column 2: Measured distribution
                cols[1].vertical(|ui| {
                    render_measured_data(ui, state);
                });

                // Column 3: Controls
                cols[2].vertical(|ui| {
                    render_controls(ui, state);
                });
            });
        });
}

/// Render the measurement data column.
///
/// Displays current measurement progress including:
/// - Total measurement time and packet count
/// - Distribution percentage (what % of nodes have been reached)
/// - Milestone times (50%, 90%, 100% distribution reached)
/// - Packets per node ratio for each milestone
///
/// Automatically detects and records milestone times as they are reached.
///
/// # Parameters
///
/// * `ui` - egui UI context
/// * `state` - Mutable state for updating milestone times
fn render_measured_data(ui: &mut egui::Ui, state: &mut AppState) {
    let measurement_duration_string = if state.measurement_identifier > 0 {
        let measurement_total_time_with_s = format!("{}s", state.measurement_total_time);
        format!("{:<7}", measurement_total_time_with_s)
    } else {
        "-".into()
    };

    let distribution_percentage = if state.nodes.len() > 0 && state.measurement_identifier > 0 {
        (state.reached_nodes.len() as f64 / state.nodes.len() as f64) * 100.0
    } else {
        0.0
    };

    let distribution_percentage_string =
        if state.nodes.len() > 0 && state.measurement_identifier > 0 {
            format!("{:.0}", distribution_percentage)
        } else {
            "-".into()
        };

    // In a simulation the collector knows the times exactly.
    if state.simulation.is_none() {
        if distribution_percentage >= 50.0 && state.measurement_50_time == 0 {
            state.measurement_50_time = state.measurement_start_time.elapsed().as_secs();
            state.measurement_50_message_count = state.measurement_total_message_count;
        }

        if distribution_percentage >= 90.0 && state.measurement_90_time == 0 {
            state.measurement_90_time = state.measurement_start_time.elapsed().as_secs();
            state.measurement_90_message_count = state.measurement_total_message_count;
        }

        if distribution_percentage >= 99.9 && state.measurement_100_time == 0 {
            state.measurement_100_time = state.measurement_start_time.elapsed().as_secs();
            state.measurement_100_message_count = state.measurement_total_message_count;
        }
    }

    let measurement_50_time_string = if state.measurement_50_time > 0 {
        format!("{}s", state.measurement_50_time)
    } else {
        "-".into()
    };
    let measurement_90_time_string = if state.measurement_90_time > 0 {
        format!("{}s", state.measurement_90_time)
    } else {
        "-".into()
    };
    let measurement_100_time_string = if state.measurement_100_time > 0 {
        format!("{}s", state.measurement_100_time)
    } else {
        "-".into()
    };

    let p_per_n_string = if state.measurement_total_message_count > 0 && state.nodes.len() > 0 {
        format!(
            "{}",
            (state.measurement_total_message_count * 100) / state.nodes.len() as u32
        )
    } else {
        "-".into()
    };

    let p_per_n_50_string = if state.measurement_50_message_count > 0 && state.nodes.len() > 0 {
        format!(
            "{}",
            (state.measurement_50_message_count * 100) / state.nodes.len() as u32
        )
    } else {
        "-".into()
    };

    let p_per_n_90_string = if state.measurement_90_message_count > 0 && state.nodes.len() > 0 {
        format!(
            "{}",
            (state.measurement_90_message_count * 100) / state.nodes.len() as u32
        )
    } else {
        "-".into()
    };

    let p_per_n_100_string = if state.measurement_100_message_count > 0 && state.nodes.len() > 0 {
        format!(
            "{}",
            (state.measurement_100_message_count * 100) / state.nodes.len() as u32
        )
    } else {
        "-".into()
    };

    ui.heading("Measured data");
    ui.separator();
    ui.horizontal(|ui| {
        ui.label("Total time: ");
        ui.label(
            egui::RichText::new(measurement_duration_string)
                .strong()
                .monospace(),
        );
        ui.label("packets: ");
        ui.label(
            egui::RichText::new(format!("{}", state.measurement_total_message_count)).strong(),
        );
    });
    ui.horizontal(|ui| {
        ui.label("Distribution: ");
        ui.label(
            egui::RichText::new(format!("{}", distribution_percentage_string))
                .strong()
                .monospace(),
        );
        ui.label("% ");
        ui.label("  P/N: ");
        ui.label(egui::RichText::new(p_per_n_string).strong());
        ui.label("%");
    });
    ui.horizontal(|ui| {
        ui.label("50% time: ");
        ui.label(egui::RichText::new(format!("{}", measurement_50_time_string)).strong());
        ui.label("   P/N:");
        ui.label(egui::RichText::new(p_per_n_50_string).strong());
        ui.label("%");
    });
    ui.horizontal(|ui| {
        ui.label("90% time: ");
        ui.label(egui::RichText::new(format!("{}", measurement_90_time_string)).strong());
        ui.label("   P/N:");
        ui.label(egui::RichText::new(p_per_n_90_string).strong());
        ui.label("%");
    });
    ui.horizontal(|ui| {
        ui.label("100% time: ");
        ui.label(egui::RichText::new(format!("{}", measurement_100_time_string)).strong());
        ui.label("   P/N:");
        ui.label(egui::RichText::new(p_per_n_100_string).strong());
        ui.label("%");
    });
}

/// Render the speed of virtual time; a simulation can also be stopped and recorded.
///
/// What is shown is read from the clock: the control port can change it too.
fn render_speed(ui: &mut egui::Ui, state: &mut AppState) {
    let clock = crate::time_driver::clock();
    let (speed, paused) = (clock.speed(), clock.is_paused());
    drop(clock);
    ui.horizontal(|ui| {
        ui.label("Speed:");
        let mut percent = match speed {
            Speed::Percent(percent) => percent,
            Speed::Max => 1000,
        };
        let slider = egui::Slider::new(&mut percent, SPEED_RANGE)
            .logarithmic(true)
            .suffix("%");
        if ui.add_enabled(speed != Speed::Max, slider).changed() {
            set_speed(Speed::Percent(percent));
        }
    });
    ui.horizontal(|ui| {
        if state.operating_mode == OperatingMode::Simulation {
            let mut fastest = speed == Speed::Max;
            if ui.checkbox(&mut fastest, "As fast as possible").changed() {
                set_speed(if fastest {
                    Speed::Max
                } else {
                    Speed::Percent(100)
                });
            }
            if ui.button(if paused { "Run" } else { "Pause" }).clicked() {
                let _ = state.ui_command_tx.try_send(UICommand::SetPaused(!paused));
            }
        }
        if ui.button("Reset").clicked() {
            set_speed(Speed::Percent(100));
        }
        if state.operating_mode == OperatingMode::Simulation
            && ui
                .button("Save recording")
                .on_hover_text("Seed, scene and commands of this run, to repeat it with --replay")
                .clicked()
        {
            state.save_recording();
        }
    });
}

/// Render the controls column.
///
/// Provides interactive widgets for:
/// - Speed, pause and recording: see [`render_speed`]
/// - Show node IDs checkbox: Toggle node ID labels on the map
/// - Delay warning: Display if the computer is too slow for the chosen speed
///
/// Controls adapt based on operating mode:
/// - Simulation: Full controls
/// - Real-time Tracking: Hide speed controls, show delay indicator
/// - Log Visualization: Show the speed only
///
/// # Parameters
///
/// * `ui` - egui UI context
/// * `state` - Mutable state for updating control values
fn render_controls(ui: &mut egui::Ui, state: &mut AppState) {
    ui.heading("Controls");
    ui.separator();

    match state.operating_mode {
        OperatingMode::Simulation => {
            // Full controls for simulation mode
            ui.horizontal(|ui| {
                ui.label("Mode:");
                ui.label(egui::RichText::new("Simulation").strong());
                ui.add_space(20.0);
                let mut show_ids = state.show_node_ids;
                if ui.checkbox(&mut show_ids, "Show node IDs").changed() {
                    state.show_node_ids = show_ids;
                }
            });
            render_speed(ui, state);
            ui.horizontal(|ui| {
                ui.label("Log level:");
                egui::ComboBox::from_id_source("log_level_selector")
                    .selected_text(format!("{}", state.log_level_filter))
                    .show_ui(ui, |ui| {
                        for level in [
                            log::LevelFilter::Trace,
                            log::LevelFilter::Debug,
                            log::LevelFilter::Info,
                            log::LevelFilter::Warn,
                            log::LevelFilter::Error,
                        ] {
                            if ui
                                .selectable_value(
                                    &mut state.log_level_filter,
                                    level,
                                    format!("{}", level),
                                )
                                .changed()
                            {
                                crate::simulation::log_capture::show_level(state.log_level_filter);
                            }
                        }
                    });
            });
        }
        OperatingMode::RealtimeTracking => {
            // Real-time mode: show delay indicator instead of speed controls
            ui.horizontal(|ui| {
                ui.label("Mode:");
                ui.label(egui::RichText::new("Real-time Tracking").strong());
                ui.add_space(20.0);
                let mut show_ids = state.show_node_ids;
                if ui.checkbox(&mut show_ids, "Show node IDs").changed() {
                    state.show_node_ids = show_ids;
                }
            });
            ui.horizontal(|ui| {
                ui.label("Delay:");
                let total_secs = state.simulation_delay.as_secs();
                let mins = total_secs / 60;
                let secs = total_secs % 60;
                ui.label(egui::RichText::new(format!("{:02}:{:02}", mins, secs)).strong());
            });

            // Network Commands section
            ui.add_space(5.0);
            ui.separator();
            ui.label(egui::RichText::new("Network Commands").strong());

            let button_enabled = state.control_available;
            let button_tooltip = if button_enabled {
                ""
            } else {
                "Control not available. Add config.toml to the scene directory."
            };

            ui.horizontal(|ui| {
                ui.add_enabled_ui(button_enabled, |ui| {
                    if ui
                        .button("Update Interval")
                        .on_disabled_hover_text(button_tooltip)
                        .on_hover_text("Configure active/inactive update intervals for all nodes")
                        .clicked()
                    {
                        state.open_set_update_interval_modal();
                    }
                    if ui
                        .button("Log Level")
                        .on_disabled_hover_text(button_tooltip)
                        .on_hover_text("Set log level and filter for all nodes")
                        .clicked()
                    {
                        state.open_set_log_level_modal(None);
                    }
                    if ui
                        .button("Node Command")
                        .on_disabled_hover_text(button_tooltip)
                        .on_hover_text("Send a custom command to all nodes")
                        .clicked()
                    {
                        state.open_send_command_modal(None);
                    }
                    if ui
                        .button("Auto AddBlock")
                        .on_disabled_hover_text(button_tooltip)
                        .on_hover_text(
                            "Configure automatic AddBlock sending interval for all nodes",
                        )
                        .clicked()
                    {
                        state.open_auto_addblock_modal(None);
                    }
                });
            });
        }
        OperatingMode::LogVisualization => {
            // Log visualization: speed controls only
            ui.horizontal(|ui| {
                ui.label("Mode:");
                ui.label(egui::RichText::new("Log Visualization").strong());
                ui.add_space(20.0);
                let mut show_ids = state.show_node_ids;
                if ui.checkbox(&mut show_ids, "Show node IDs").changed() {
                    state.show_node_ids = show_ids;
                }
            });
            render_speed(ui, state);
        }
    }

    // Show delay warning for simulation mode
    if state.operating_mode == OperatingMode::Simulation
        && state.simulation_delay > Duration::from_ticks(0)
    {
        ui.separator();
        let warn_text = format!(
            "The computer is too slow for this speed: {} ms lost in the last second. \
             The simulation runs slower, its result stays the same.",
            state.simulation_delay.as_millis()
        );
        ui.label(egui::RichText::new(warn_text).color(egui::Color32::RED));
    }

    // Show visualization ended indicator
    if state.visualization_ended {
        ui.separator();
        ui.label(egui::RichText::new("✅ Log visualization complete").color(egui::Color32::GREEN));
    }
}
