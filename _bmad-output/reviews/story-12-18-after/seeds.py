"""Measure how a block spreads, over many seeds, by controlling the simulator through its port.

Run from the folder of the simulator, with a release build:
  python3 -I seeds.py <simulator> <scene> <node> <first seed> <last seed> [<recordings folder>]
Each run: let 280 to 339 virtual seconds pass, measure from <node>, wait until the block has
reached all nodes or 300 virtual seconds have passed. The start differs from seed to seed,
because the nodes look for missing packets every 60 s since their start: with one fixed
start all runs would meet the same phase of it. Prints one line per seed, then a summary.
With a folder, the recording of each run is written there (repeat it with --replay).
"""

import json
import os
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

SIMULATOR, SCENE, NODE, FIRST, LAST = sys.argv[1:6]
FOLDER = sys.argv[6] if len(sys.argv) > 6 else None
LIMIT = 300


def warm_up(seed):
    return 280 + seed * 7 % 60


def run(seed):
    simulator = subprocess.Popen(
        [SIMULATOR, "--headless", "--port", "0", "--seed", str(seed)],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    port = simulator.stdout.readline().strip()
    commands = [
        {"cmd": "load", "scene": SCENE},
        {"cmd": "speed", "percent": "max"},
        {"cmd": "wait", "seconds": warm_up(seed)},
        {"cmd": "measure", "node": int(NODE), "id": 1},
        {"cmd": "wait", "seconds": LIMIT, "measurement": 1},
        {"cmd": "measurement", "id": 1},
        {"cmd": "status"},
        {"cmd": "recording"},
        {"cmd": "quit"},
    ]
    client = subprocess.run(
        [SIMULATOR, "send", "--port", port] + [json.dumps(c) for c in commands],
        stdout=subprocess.PIPE, text=True)
    simulator.wait()
    answers = [json.loads(line) for line in client.stdout.splitlines()]
    if client.returncode not in (0, 2) or len(answers) != len(commands):
        raise SystemExit(f"seed {seed}: {answers[-1:]}")
    answers = [answer["ok"] for answer in answers]
    if FOLDER:
        with open(os.path.join(FOLDER, f"seed-{seed}.json"), "w") as file:
            json.dump(answers[7], file)
    return seed, answers[5], answers[6]


def seconds(milestone):
    return milestone["after_ms"] / 1000 if milestone else None


with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
    runs = list(pool.map(run, range(int(FIRST), int(LAST) + 1)))

print("seed  start  half_s   all_s  reached  packets  requests  collisions  trace")
for seed, block, status in runs:
    half, all_ = (seconds(block["milestones"][share]) for share in ("50", "100"))
    requests = status["sent_by_type"].get("5", 0)
    print(f"{seed:4}  {warm_up(seed):5}  {half or '-':>6}  {all_ or '-':>6}  {len(block['reached']):7}  "
          f"{block['packets']:7}  {requests:8}  {status['collisions']:10}  {status['trace']}")


def summary(name, values):
    known = sorted(v for v in values if v is not None)
    if known:
        print(f"{name}: median {statistics.median(known):.1f}, mean {statistics.mean(known):.1f}, "
              f"min {known[0]:.1f}, max {known[-1]:.1f}, {len(known)} of {len(values)} runs")


summary("time to half of the nodes (s)", [seconds(b["milestones"]["50"]) for _, b, _ in runs])
summary("time to all nodes (s)", [seconds(b["milestones"]["100"]) for _, b, _ in runs])
summary("packets of the block", [b["packets"] for _, b, _ in runs])
asked = sum("5" in s["sent_by_type"] for _, _, s in runs)
print(f"missing packets were asked for in {asked} of {len(runs)} runs")
summary("collisions", [s["collisions"] for _, _, s in runs])
slowest = sorted(runs, key=lambda r: -(seconds(r[1]["milestones"]["50"]) or float("inf")))[:5]
print("slowest to half:", ", ".join(str(seed) for seed, _, _ in slowest))
