"""Run the probe with several settings and compare them (Story 12.17).

  python3 -I measure.py <probe simulator> <scene> <load> <seeds> <setting> ...
Load: `one` (one block), `five` (five blocks from five nodes, 5 s apart), `round` (one block that 40 nodes support).
Setting: name:key=value:key=value, keys L (limits), V (ms to verify), T (tick, s), R (redraw rule), H (hold), W (scheduler waits), A (ask), K (keep), I (interval of the scene, s).
Start and seeds as in reviews/story-12-18-after/seeds.py. Each run is followed for 300 virtual seconds
after the first block. Prints per setting: blocks, times, traffic, and for each buffer the places taken
at the 99.9th percentile and at most, and what was lost by message type (5 part request, 6 block, 9 support, 15 question).
"""
import json
import os
import statistics
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

SIM, SCENE, LOAD, SEEDS = sys.argv[1:5]
WORK = tempfile.mkdtemp()
scene = json.load(open(SCENE))
IDS = [n["node_id"] for n in scene["nodes"]]
SENDERS = [IDS[i * len(IDS) // 5] for i in range(5)] if LOAD == "five" else IDS[:1]
FIRST = 500000 if LOAD == "round" else 1


def setting(text):
    name, *pairs = text.split(":")
    return name, dict(p.split("=") for p in pairs)


def run(job):
    (name, s), seed = job
    path = SCENE
    if "I" in s:
        path = os.path.join(WORK, f"{name}-{seed}.json")
        changed = json.loads(json.dumps(scene))
        changed["radio_module_config"]["retry_interval_for_missing_packets"] = int(s["I"])
        json.dump(changed, open(path, "w"))
    out = os.path.join(WORK, f"{name}-{seed}.out")
    env = dict(os.environ, PROBE_OUT=out, PROBE_VERIFY_MS=s.get("V", "0"), PROBE_TICK_S=s.get("T", "0"), PROBE_REDRAW=s.get("R", "0"), PROBE_HOLD=s.get("H", "0"), PROBE_TXWAIT=s.get("W", "0"), PROBE_ASK=s.get("A", "0"), PROBE_KEEP=s.get("K", "0"))
    if "L" in s:
        env["PROBE_LIMITS"] = s["L"]
    p = subprocess.Popen([SIM, "--headless", "--port", "0", "--seed", str(seed)], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    port = p.stdout.readline().strip()
    c = [{"cmd": "load", "scene": path}, {"cmd": "speed", "percent": "max"}, {"cmd": "wait", "seconds": 280 + seed * 7 % 60}]
    for i, node in enumerate(SENDERS):
        c += [{"cmd": "measure", "node": node, "id": FIRST + i}, {"cmd": "wait", "seconds": 5}]
    c += [{"cmd": "wait", "seconds": 300 - 5 * len(SENDERS)}]
    c += [{"cmd": "measurement", "id": FIRST + i} for i in range(len(SENDERS))] + [{"cmd": "status"}, {"cmd": "quit"}]
    r = subprocess.run([SIM, "send", "--port", port] + [json.dumps(x) for x in c], stdout=subprocess.PIPE, text=True)
    p.wait()
    a = [json.loads(line) for line in r.stdout.splitlines()]
    assert len(a) == len(c) and all("ok" in x for x in a), a[-1:]
    a = [x["ok"] for x in a]
    return name, a[-2 - len(SENDERS):-2], a[-2], json.load(open(out))


settings = [setting(t) for t in sys.argv[5:]]
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
    results = list(pool.map(run, [(s, seed) for s in settings for seed in range(1, int(SEEDS) + 1)]))

med = lambda v: f"{statistics.median(v):.1f}" if v else "-"
for name, _ in settings:
    mine = [r for r in results if r[0] == name]
    blocks = [b for r in mine for b in r[1]]
    t = {k: [b["milestones"][k]["after_ms"] / 1000 for b in blocks if b["milestones"].get(k)] for k in ("50", "90", "100")}
    print(f"{name}: reached mean {statistics.mean(len(b['reached']) for b in blocks):.1f}, min {min(len(b['reached']) for b in blocks)}; "
          f"all in {len(t['100'])}/{len(blocks)}; s to 50/90/100 %: {med(t['50'])} {med(t['90'])} {med(t['100'])}; max to 50 %: {max(t['50'], default=0):.0f}; "
          f"packets sent {statistics.mean(r[2]['sent'] for r in mine):.0f}, block {statistics.mean(r[2]['sent_by_type'].get('6', 0) for r in mine):.0f}, "
          f"part requests {statistics.mean(r[2]['sent_by_type'].get('5', 0) for r in mine):.1f}, collisions {statistics.mean(r[2]['collisions'] for r in mine):.0f}, "
          f"supports received {statistics.mean(r[3]['supports'] for r in mine):.0f}")
    for buffer in ("out", "in", "results", "pool", "fragments", "tx"):
        seen, lost = {}, {}
        for r in mine:
            for k, v in r[3][buffer]["seen"].items():
                seen[int(k)] = seen.get(int(k), 0) + v
            for k, v in r[3][buffer]["lost"].items():
                lost[int(k)] = lost.get(int(k), 0) + v
        total, count, p999 = sum(seen.values()), 0, 0
        for k in sorted(seen):
            count += seen[k]
            if count >= 0.999 * total:
                p999 = k
                break
        print(f"    {buffer:9} taken 99.9 % {p999}, max {max(seen, default=0)}; lost per run {({k: round(v / len(mine), 2) for k, v in sorted(lost.items())}) or 0}")
