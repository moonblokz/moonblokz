"""Model of the fragment buffer under forged packets, for the five rules of probe_evict.py.

An attacker sends one packet of a new block that does not exist every T seconds, all the time. A real block of 11
packets arrives (one per 0.4 s). Case 1: one packet is missing; it is asked for after 45 s and comes 30 s later.
Case 2: it is complete and waits for a busy application. Printed: the smallest T at which the block survives.
"""
PLACES, INTERVAL = 30, 45.0
def survives(rule, T, missing, until):
    items, start, end, step = [], 2000.0, None, 0.1   # items: [message, arrived, since, asked]
    def complete(m): return m == "real" and not missing and sum(i[0] == m for i in items) == 11
    def key(i):
        if rule == "b": return (0, 0, i[1])
        if rule == "a": return (0, 0, i[2])
        asked = min(j[3] for j in items if j[0] == i[0])
        return (complete(i[0]), 0, i[1]) if rule == "e" else (complete(i[0]), -asked if rule == "d" else 0, i[2])
    def store(m, t):
        if len(items) >= PLACES:
            drop = min((i for i in items if i[0] != m), key=key)[0]
            items[:] = [i for i in items if i[0] != drop]
        items.append([m, t, t, 0])
    arrivals = [start + 0.4 * n for n in range(11 - missing)]
    t, forged, n = 0.0, 0.0, 0
    while t < start + 4 + until:
        t += step
        for m in {i[0] for i in items}:
            g = [i for i in items if i[0] == m]
            if not complete(m) and len(g) < 11 and t - max(i[2] for i in g) >= INTERVAL:
                if min(i[3] for i in g) >= 3: items[:] = [i for i in items if i[0] != m]
                else:
                    asked = min(i[3] for i in g) + 1
                    for i in g: i[2], i[3] = t, asked
        if t >= forged: store(n, t); n += 1; forged += T
        while arrivals and t >= arrivals[0]: store("real", t); arrivals.pop(0)
        if t > start + 4.5 and sum(i[0] == "real" for i in items) < 11 - missing: return False
    return True
def smallest(rule, missing, until):
    return next((T / 10 for T in range(1, 200) if all(survives(rule, (T + k) / 10, missing, until) for k in range(0, 6))), None)
print("rule  missing packet, 75 s   complete, app busy 14 s   complete, app busy 180 s")
for rule in "abcde": print(f"{rule:4} {smallest(rule, 1, 75):>12} {smallest(rule, 0, 14):>24} {smallest(rule, 0, 180):>24}")
