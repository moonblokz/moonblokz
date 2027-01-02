"""Two nodes on two boards (Story 12.6, AC9 points 2 and 3).

  python3 -I two_nodes.py <port of node #0> <port of node #1> <log file> <minutes>
Both boards have the build of build.py and no identity. Node #0 founds a chain, registers node #1
and gets a transfer every 3 minutes. Every line goes to the log file, a summary to the output.
"""
import os, re, select, sys, time, tty

ports, minutes = sys.argv[1:3], float(sys.argv[4])
log = open(sys.argv[3], "w")
fds = [os.open(p, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK) for p in ports]
for fd in fds:
    tty.setraw(fd)
buf, lines = [b"", b""], []


def listen(seconds, until=None, node=None):
    """Listens; ends early at a line of `node` with `until` in it, and says whether it came."""
    end = time.time() + seconds
    while (left := end - time.time()) > 0:
        for fd in select.select(fds, [], [], left)[0]:
            i = fds.index(fd)
            data = os.read(fd, 4096)
            if not data:
                print(f"node {i}: {ports[i]} closed: the board restarted or left USB")
                return False
            buf[i] += data
            *whole, buf[i] = buf[i].split(b"\n")
            for raw in whole:
                text = raw.decode(errors="replace").strip()
                lines.append((time.time(), i, text))
                log.write(f"{time.strftime('%H:%M:%S')} {i} {text[:300]}\n")
                log.flush()
                if until and i == node and until in text:
                    return True
    return not until


def send(i, text):
    os.write(fds[i], text.encode() + b"\r")


start = time.time()
for i in (1, 0):
    send(i, f"/I_{i}_{f'{2 - (i == 0):02x}' * 32}_")
    if not listen(60, "boot: StartedCollecting", i):
        sys.exit(f"node {i} did not start")
send(0, "/G_1000000000_")
if not listen(60, "genesis: block #0", 0):
    sys.exit("no genesis")
listen(60)
count, alive = 0, True
while alive and time.time() < start + 60 * minutes:
    send(0, f"/T_{count}_")
    count += 1
    alive = listen(180)

print(f"{(time.time() - start) / 60:.1f} minutes, {count} transactions submitted")
for i in (0, 1):
    mine = [t for _, by, t in lines if by == i]
    pick = lambda pattern: [m for t in mine if (m := re.search(pattern, t))]
    print(f"== node {i}: {len(mine)} lines")
    print("  starts:", len(pick("Starting up")), " board:", [m[0] for m in pick(r"board: .*")])
    print("  errors:", sorted({re.sub(r".*ERROR", "", t)[:150] for t in mine if "ERROR" in t}))
    print("  blocks created:", [m[1] for m in pick(r"created block (\d+)")])
    print("  dropped:", {m[1]: int(m[2]) for m in pick(r"queue full, (\w+) dropped, (\d+)")})
    stacks = [(int(m[1]), int(m[2])) for m in pick(r"stack high-water: core0 (\d+) B, core1 (\d+) B")]
    print("  deepest stacks (core 0, core 1):", tuple(map(max, zip(*stacks))) if stacks else None)
    pauses = [int(m[1]) for m in pick(r"longest pause (\d+) us")]
    print("  longest pauses of core 1 per minute, us:", pauses)
