"""Deliberate faults of Story 12.18: each has to make a test fail (DEC-592).

  python3 -I mutants.py <repository> <empty work folder> [<number of copies>]
Works on copies of the two crates, never on the repository itself.
"""
import os
import queue
import re
import shutil
import subprocess
import sys
import threading

SIM = "tools/moonblokz-radio-simulator"
MUTANTS = [
    # criterion, file, old, new
    ("1.1", "main.rs", "if options.headless && options.port.is_none()", "if false"),
    ("2.2", "runner.rs", "if !collector.nodes.contains_key(&node)", "if false"),
    ("2.2", "runner.rs", "(id == 0 || collector.measurements.contains_key(&id))", "false"),
    ("2.3", "remote/port.rs", "line.len() > MAX_LINE_BYTES", "false"),
    ("2.3", "remote/port.rs", "Arc::strong_count(&open) > MAX_CONNECTIONS", "false"),
    ("2.4", "remote/port.rs", "return hang_up(&mut reader);", "continue;"),
    ("2.5", "simulation/network.rs", 'None => format!("at line {} column {}", err.line(), err.column()),', "None => text,"),
    ("3.1", "simulation/collector.rs", "        self.collector().observe(&event);\n        self.show(event);",
     "        if self.window.as_ref().is_none_or(|w| !w.is_full()) {\n            self.collector().observe(&event);\n        }\n        self.show(event);"),
    ("3.2", "simulation/collector.rs", "reached * 100 >= all", "reached * 100 > all"),
    ("3.3", "simulation/collector.rs", "self.measurements.get_mut(&id) else", "self.measurements.values_mut().next() else"),
    ("3.4", "simulation/collector.rs", "            self.dropped += 1;\n", ""),
    ("5.1", "simulation/signal_calculations.rs", "normal.sample(rng)", "{ let _ = rng; normal.sample(&mut rand::thread_rng()) }"),
    ("5.1", "simulation/network.rs", "StdRng::seed_from_u64(seed),", "StdRng::seed_from_u64(1),"),
    ("5.3", "simulation/network.rs", "let mut z = seed.wrapping_add(", "let _ = seed;\n    let mut z = 0u64.wrapping_add("),
    ("2.3", "runner.rs", "|| wait.client.strong_count() == 0", ""),
    ("4.1", "runner.rs", "if matches!(self.mode, Mode::None) {\n            self.untold", "if true {\n            self.untold"),
    ("4.3", "runner.rs", "Command::Node { node, last } => self.simulation()?.node(node, last),", "Command::Node { node, last } => {\n                self.simulation()?.show_node(node);\n                self.simulation()?.node(node, last)\n            }"),
    ("5.1", "simulation/network.rs", "std::collections::BTreeMap;", "std::collections::{BTreeMap as _, HashMap as BTreeMap};"),
    ("5.6", "runner.rs", "if serde_json::to_value(&recording).ok() != Some(content)", "if false && content.is_null()"),
    ("5.7", "runner.rs", "                self.untold.push_front(event);\n", "                drop(event);\n"),
    ("D4", "runner.rs", "        time_driver::set_speed(Speed::Percent(100));\n", ""),
    ("6.2", "simulation/network.rs", "if other_start <= start {", "if other_start < start {"),
    ("6b", "simulation/network.rs", "!(0.0..=65535.0).contains(&scene.lora_parameters.preamble_symbols)", "scene.lora_parameters.preamble_symbols < 0.0"),
    ("clock", "time_driver.rs", "            self.drift(real);\n            return Step::Wait(Duration::MAX);", "            return Step::Wait(Duration::MAX);"),
    ("5.5", "runner.rs", "if !paused && !clock().is_paused()", "if !paused"),
    ("5.6", "runner.rs", "            at: Instant::now().as_ticks(),", "            at: Instant::now().as_millis() * 1000,"),
    ("5.6", "runner.rs", "expected.is_some_and(|expected| expected != scene_checksum)", "false && expected.is_some()"),
    ("5.6", "runner.rs", "if !recording.commands.is_sorted_by_key(|command| command.at)", "if false"),
    ("5.7", "runner.rs", "        self.act(command)?;\n        if !self.replay.is_empty() {\n            self.replay.clear();", "        self.act(command)?;\n        if !self.replay.is_empty() {"),
    ("6.1", "simulation/network.rs", "!p.processed && *end <= now", "!p.processed"),
    ("6.1", "simulation/network.rs", ".min_by_key(|(_, _, end)| *end)", ".next()"),
    ("6.2", "simulation/network.rs", "other_rssi - rssi > CAPTURE_THRESHOLD", "rssi - other_rssi > CAPTURE_THRESHOLD"),
    ("6.2", "simulation/network.rs", "&& rssi - other_rssi <= CAPTURE_THRESHOLD", ""),
    ("6.2", "simulation/network.rs", "other_rssi - noise_floor > snr_limit", "other_rssi > snr_limit"),
    ("clock", "simulation/network.rs", "item.end_time <= now", "item.end_time < now"),
    ("clock", "time_driver.rs", ".is_some_and(|at| *at <= self.now)", ".is_some_and(|at| *at < self.now)"),
    ("clock", "time_driver.rs", "self.anchor = Some((real, target));", ""),
    ("clock", "time_driver.rs", "self.now = self.now.min(target.saturating_sub(1)).max(before);", "let _ = before; self.now = target;"),
    ("D2", "runner.rs", "paused.unwrap_or(self.window.is_none())", "paused.unwrap_or(false)"),
    ("6b.4", "simulation/types.rs", "                self.backlog.push_front(message);\n", "                drop(message);\n"),
    ("6b.5", "simulation/network.rs", "scene.nodes.len() > MAX_NODE_COUNT", "scene.nodes.len() > 10000"),
    ("6b.20", "common/connection_matrix.rs", "|| rows.len() != node_count", ""),
    ("6b.21", "common/connection_matrix.rs", "self.unfinished.get_mut(&requester_node_id)?", "self.unfinished.values_mut().next()?"),
    ("7", "remote/client.rs", "return Ok(FAILED);", "continue;"),
    ("7", "remote/client.rs", "code = TIMED_OUT;", "code = DONE;"),
]


def worker(folder, jobs, results):
    while True:
        try:
            number, (criterion, file, old, new) = jobs.get_nowait()
        except queue.Empty:
            return
        path = os.path.join(folder, SIM, "src", file)
        with open(path) as source:
            text = source.read()
        if text.count(old) != 1:
            results[number] = f"NOT APPLIED ({text.count(old)} places)"
            continue
        with open(path, "w") as source:
            source.write(text.replace(old, new))
        try:
            run = subprocess.run(["cargo", "test", "--offline", "--no-fail-fast"],
                                 cwd=os.path.join(folder, SIM), capture_output=True,
                                 text=True, timeout=240, start_new_session=True)
            failed = sorted(set(re.findall(r"^test (\S+) \.\.\. FAILED", run.stdout, re.M)))
            if failed:
                results[number] = "found by " + ", ".join(name.split("::")[-1] for name in failed)
            elif run.returncode:
                results[number] = "NOT COMPILED " + run.stderr[-600:]
            else:
                results[number] = "NOT FOUND"
        except subprocess.TimeoutExpired:
            results[number] = "found: a test does not end"
        with open(path, "w") as source:
            source.write(text)


repository, work = sys.argv[1:3]
copies = int(sys.argv[3]) if len(sys.argv) > 3 else 3
jobs, results, threads = queue.Queue(), {}, []
for job in enumerate(MUTANTS):
    jobs.put(job)
for copy in range(copies):
    folder = os.path.join(work, str(copy))
    for part in ("crates/moonblokz-radio-lib", SIM):
        shutil.copytree(os.path.join(repository, part), os.path.join(folder, part), symlinks=True,
                        ignore=shutil.ignore_patterns("release", "incremental", ".git"))
    threads.append(threading.Thread(target=worker, args=(folder, jobs, results)))
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()
for number, (criterion, file, old, new) in enumerate(MUTANTS):
    print(f"{criterion:6} {file}: {old.strip().splitlines()[0][:70]}\n       {results[number]}")
found = sum(result.startswith("found") for result in results.values())
print(f"{found} of {len(MUTANTS)} found")
