"""Does it matter who answers a request for block parts? (Story 12.6, D7)

  python3 -I parts.py <simulator> <scene> <load> <seeds> <base> <name>=<key=value:...> ...
Made from story-12-17-create/finished.py, load and keys as there (B, P, M, S, J, I, N, G, U, O). Needs the
simulator changed by parts_probe.py. X: percent of the nodes that give parts of a block they received (the
creator always does); Y=1: a side block, its signatures are accepted nowhere. Q=1: what was handed over unaccepted is collected, but not asked for.
Prints also the blocks that did not reach all nodes, and the 95th percentile of the time to all.
"""
import json, os, statistics, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
SIM, SCENE, LOAD, SEEDS, BASE = sys.argv[1:6]
WORK = tempfile.mkdtemp()
scene = json.load(open(SCENE))
IDS = [n["node_id"] for n in scene["nodes"]]
N = {"five": 5, "ten": 10}.get(LOAD, 1)
SENDERS = [IDS[i * len(IDS) // N] for i in range(N)]
FIRST = 500000 if LOAD == "round" else 1
FIELDS = {"P": "delay_between_tx_packets", "M": "delay_between_tx_messages", "S": "relay_position_delay", "J": "tx_maximum_random_delay",
          "I": "retry_interval_for_missing_packets", "N": "echo_request_minimal_interval", "G": "echo_gathering_timeout"}
read = lambda t: dict(p.split("=") for p in t.split(":") if p)

def run(job):
    text, seed = job
    own = text.split("=", 1)[1]
    s = {"U": "900", "O": "400"} | read(BASE) | read(own)
    c = json.loads(json.dumps(scene))
    for k, f in FIELDS.items():
        if k in s: c["radio_module_config"][f] = int(s[k])
    if "B" in s: c["lora_parameters"]["bandwidth"] = int(s["B"]) * 1000
    path = os.path.join(WORK, f"{abs(hash(text))}-{seed}.json")
    json.dump(c, open(path, "w"))
    out = path + ".out"
    env = dict(os.environ, PROBE_ANSWER=s["X"], PROBE_SIDE=s["Y"], PROBE_NOASK=s.get("Q", "0"))
    p = subprocess.Popen([SIM, "--headless", "--port", "0", "--seed", str(seed)], env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    port = p.stdout.readline().strip()
    q = [{"cmd": "load", "scene": path}, {"cmd": "speed", "percent": "max"}, {"cmd": "wait", "seconds": int(s["U"]) + seed * 7 % 60}, {"cmd": "status"}]
    for i, node in enumerate([int(s["Z"])] if "Z" in s else SENDERS): q += [{"cmd": "measure", "node": node, "id": FIRST + i}, {"cmd": "wait", "seconds": 5}]
    q += [{"cmd": "wait", "seconds": int(s["O"]) - 5 * len(SENDERS)}] + [{"cmd": "measurement", "id": FIRST + i} for i in range(len(SENDERS))] + [{"cmd": "status"}, {"cmd": "quit"}]
    r = subprocess.run([SIM, "send", "--port", port] + [json.dumps(x) for x in q], stdout=subprocess.PIPE, text=True)
    p.wait()
    a = [json.loads(l)["ok"] for l in r.stdout.splitlines()]
    return text, a[-2 - len(SENDERS):-2], {k: a[-2][k] - a[3][k] for k in ("collisions",)}, a[-2]["sent_by_type"], a[3]["sent_by_type"], json.load(open(out)) if os.path.exists(out) else None

settings = sys.argv[6:]
with ThreadPoolExecutor(8) as pool:
    results = list(pool.map(run, [(s, n) for s in settings for n in range(1, int(SEEDS) + 1)]))
med = lambda v: f"{statistics.median(v):.0f}" if v else "-"
print(f"== {os.path.basename(SCENE)[:-5]}, {LOAD}, base {BASE}, {SEEDS} seeds")
print(f"{'setting':22} {'all':>8} {'mean':>6} {'s 50%':>6} {'s 90%':>6} {'s all':>6} {'95%':>5} {'block p.':>8} {'requests':>8} {'collis.':>8} {'echo p.':>7} {'echo before':>11}")
for name in settings:
    m = [r for r in results if r[0] == name]; b = [x for r in m for x in r[1]]
    t = {k: [x["milestones"][k]["after_ms"] / 1000 for x in b if x["milestones"].get(k)] for k in ("50", "90", "100")}
    d = lambda k: statistics.mean(r[3].get(k, 0) - r[4].get(k, 0) for r in m)
    print(f"{name.split('=')[0]:22} {len(t['100']):>4}/{len(b)} {statistics.mean(len(x['reached']) for x in b):6.1f} {med(t['50']):>6} {med(t['90']):>6} {med(t['100']):>6} {sorted(t["100"])[int(len(t["100"]) * .95)] if t["100"] else 0:5.0f} "
          f"{d('6'):8.0f} {d('5'):8.1f} {statistics.mean(r[2]['collisions'] for r in m):8.0f} {d('1') + d('2') + d('3'):7.0f} {statistics.mean(sum(r[4].get(k, 0) for k in '123') for r in m):11.0f}")
