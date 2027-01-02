"""Model of the fragment buffer under forged packets, for the rules of probe_evict.py and
f  what was asked for most often first, then the oldest fragment; complete or not makes no difference.

An attacker sends one packet every T seconds, all the time. A real block of 11 packets arrives (one per 0.4 s).
1: one of its packets is missing; it is asked for after 45 s and comes 30 s later.
2: the application is busy for 14 or 180 s, and the block arrives at the beginning of that time.
3: as 2, but it arrives in the middle.
Each is run with forged packets that start a block of 11 each, and with pairs that make a complete block of two.
Complete messages leave the buffer at once while the application is not busy.
Printed: the smallest T at which the real block survives.
"""
from concurrent.futures import ProcessPoolExecutor
PLACES, INTERVAL, START, STEP = 30, 45.0, 700.0, 0.1

def survives(rule, T, missing, busy, late, size):
    begin = START - late  # of the busy time
    until = 75 if missing else busy - late
    groups = {}  # message: [[arrived, since, asked], ...]
    full = lambda m: 11 if m == "real" else size
    def key(m):
        g = groups[m]; complete = len(g) == full(m)
        return {"a": lambda: (0, 0, min(i[1] for i in g)), "b": lambda: (0, 0, min(i[0] for i in g)),
                "c": lambda: (complete, 0, min(i[1] for i in g)), "e": lambda: (complete, 0, min(i[0] for i in g)),
                "f": lambda: (0, -min(i[2] for i in g), min(i[1] for i in g)),
                "d": lambda: (complete, -min(i[2] for i in g), min(i[1] for i in g))}[rule]()
    def store(m, t):
        if sum(map(len, groups.values())) >= PLACES: del groups[min((o for o in groups if o != m), key=key)]
        groups.setdefault(m, []).append([t, t, 0])
    real = [START + 0.4 * n for n in range(11 - missing)]
    forged, n = 0.0, 0
    for tick in range(int((START + 4 + until) / STEP)):
        t = tick * STEP
        for m in list(groups):
            g = groups[m]
            if len(g) == full(m) and t < begin and m != "real": del groups[m]; continue
            if len(g) < full(m) and t - max(i[1] for i in g) >= INTERVAL:
                asked = min(i[2] for i in g)
                if asked >= 3: del groups[m]
                else:
                    for i in g: i[1], i[2] = t, asked + 1
        if t >= forged: store(n // size if size < 11 else n, t); n += 1; forged += T
        while real and t >= real[0]: store("real", real.pop(0))
        if t > START + 4.5 and len(groups.get("real", [])) < 11 - missing: return False
    return True

def smallest(job):
    good = 0
    for T in range(1, 200):
        good = good + 1 if survives(job[0], T / 10, *job[1:]) else 0
        if good == 6: return (T - 5) / 10

CASES = [(1, 0, 0, 11), (1, 0, 0, 2), *[(0, b, l, s) for b in (14, 180) for l in (0, b // 2) for s in (11, 2)]]
if __name__ == "__main__":
    print("      missing packet   | busy 14 s, at begin, middle  | busy 180 s, at begin, middle")
    print("rule " + "   single   pairs" * 5)
    with ProcessPoolExecutor(10) as pool:
        r = list(pool.map(smallest, [(rule, *c) for rule in "abcdef" for c in CASES]))
    for i, rule in enumerate("abcdef"): print(f"{rule:4}" + "".join(f"{x!s:>8}" for x in r[10 * i:10 * i + 10]))
