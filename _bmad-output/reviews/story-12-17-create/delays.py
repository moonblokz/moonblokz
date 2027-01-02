"""Compare delays of the radio (Story 12.17): the sizes of D2, the rules of D3, messages by age (D4).

  python3 -I delays.py <probe simulator> <scene> <load> <seeds> <base> <setting> ...
Load: one, five, round (as in measure.py). Base and settings: key=value:key=value; a setting changes the base.
  B bandwidth in kHz, P ms between packets, M s between messages, S s per relay position, J random ms per message,
  I s until missing packets are asked for, N echo interval in minutes, G echo gathering in minutes,
  F s within which the first echo request is sent, R requests that belong to the start, A s within which the nodes join one after the other,
  Z the sender of the one block (default: the first node of the scene),
  E 1: a heard copy moves a waiting relay only if it reached a further node (D8),
  X,Y pause after a busy channel: at least, random part, U s before the first block, O s of observation, V ms to verify
"""
import json, os, statistics, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
SIM, SCENE, LOAD, SEEDS, BASE = sys.argv[1:6]
WORK = tempfile.mkdtemp()
scene = json.load(open(SCENE))
IDS = [n["node_id"] for n in scene["nodes"]]
SENDERS = [IDS[i * len(IDS) // 5] for i in range(5)] if LOAD == "five" else IDS[:1]
FIRST = 500000 if LOAD == "round" else 1
FIELDS = {"P": "delay_between_tx_packets", "M": "delay_between_tx_messages", "S": "relay_position_delay", "J": "tx_maximum_random_delay",
          "I": "retry_interval_for_missing_packets", "N": "echo_request_minimal_interval", "G": "echo_gathering_timeout"}
read = lambda t: dict(p.split("=") for p in t.split(":") if p)

def run(job):
    text, seed = job
    s = {"U": "900", "O": "400", "V": "250", "L": "3,3,2,5,30,2,30"} | read(BASE) | read(text)
    c = json.loads(json.dumps(scene))
    for k, f in FIELDS.items():
        if k in s: c["radio_module_config"][f] = int(s[k])
    if "B" in s: c["lora_parameters"]["bandwidth"] = int(s["B"]) * 1000
    path, out = (os.path.join(WORK, f"{abs(hash(text))}-{seed}.{e}") for e in ("json", "out"))
    json.dump(c, open(path, "w"))
    env = dict(os.environ, PROBE_OUT=out, PROBE_LIMITS=s["L"], PROBE_VERIFY_MS=s["V"], PROBE_TICK_S="1", PROBE_HOLD="2", PROBE_TXWAIT="1", PROBE_ASK="1",
               PROBE_KEEP="1", PROBE_CAD_MIN=s.get("X", "0"), PROBE_CAD_ADD=s.get("Y", "0"), PROBE_FIRST_S=s.get("F", "0"), PROBE_BOOT=s.get("R", "0"), PROBE_JOIN_S=s.get("A", "0"), PROBE_REDRAW=s.get("E", "0"))
    p = subprocess.Popen([SIM, "--headless", "--port", "0", "--seed", str(seed)], env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    port = p.stdout.readline().strip()
    q = [{"cmd": "load", "scene": path}, {"cmd": "speed", "percent": "max"}, {"cmd": "wait", "seconds": int(s["U"]) + seed * 7 % 60}, {"cmd": "status"}]
    for i, node in enumerate([int(s["Z"])] if "Z" in s else SENDERS): q += [{"cmd": "measure", "node": node, "id": FIRST + i}, {"cmd": "wait", "seconds": 5}]
    q += [{"cmd": "wait", "seconds": int(s["O"]) - 5 * len(SENDERS)}] + [{"cmd": "measurement", "id": FIRST + i} for i in range(len(SENDERS))] + [{"cmd": "status"}, {"cmd": "quit"}]
    r = subprocess.run([SIM, "send", "--port", port] + [json.dumps(x) for x in q], stdout=subprocess.PIPE, text=True)
    p.wait()
    a = [json.loads(l)["ok"] for l in r.stdout.splitlines()]
    return text, a[-2 - len(SENDERS):-2], {k: a[-2][k] - a[3][k] for k in ("sent", "collisions")}, a[-2]["sent_by_type"], a[3]["sent_by_type"], json.load(open(out))

settings = sys.argv[6:] or [""]
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
    results = list(pool.map(run, [(s, n) for s in settings for n in range(1, int(SEEDS) + 1)]))
med = lambda v: f"{statistics.median(v):.0f}" if v else "-"
print(f"== {os.path.basename(SCENE)[:-5]}, {LOAD}, base {BASE}, {SEEDS} seeds")
print(f"{'setting':22} {'all':>8} {'mean':>6} {'s 50%':>6} {'s 90%':>6} {'s all':>6} {'block p.':>8} {'requests':>8} {'collis.':>8} {'supports':>8} {'echo p.':>7} {'echo before':>11}")
for name in settings:
    m = [r for r in results if r[0] == name]; b = [x for r in m for x in r[1]]
    t = {k: [x["milestones"][k]["after_ms"] / 1000 for x in b if x["milestones"].get(k)] for k in ("50", "90", "100")}
    d = lambda k: statistics.mean(r[3].get(k, 0) - r[4].get(k, 0) for r in m)
    print(f"{name or '(base)':22} {len(t['100']):>4}/{len(b)} {statistics.mean(len(x['reached']) for x in b):6.1f} {med(t['50']):>6} {med(t['90']):>6} {med(t['100']):>6} "
          f"{d('6'):8.0f} {d('5'):8.1f} {statistics.mean(r[2]['collisions'] for r in m):8.0f} {statistics.mean(r[5]['supports'] for r in m):8.0f} {d('1') + d('2') + d('3'):7.0f} {statistics.mean(sum(r[4].get(k, 0) for k in '123') for r in m):11.0f}")
