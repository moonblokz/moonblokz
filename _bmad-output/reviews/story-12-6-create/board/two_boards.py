"""Two boards with the radio example: blocks in both directions, then both at once (Story 12.6, AC9 point 1).

  python3 -I two_boards.py <port A> <port B> <log file> [alternating blocks per board] [rounds at once]
Needs the trial build of this folder with "waiting before retry" and "*TM5*" logged at debug level.
"""
import os, re, select, sys, termios, time, tty

ports, log = sys.argv[1:3], open(sys.argv[3], "w")
single, both = (int(v) for v in (sys.argv[4:6] + ["5", "8"][len(sys.argv) - 4:]))
fds = [os.open(p, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK) for p in ports]
for fd in fds:
    tty.setraw(fd)
buf, lines = [b"", b""], []


def listen(seconds):
    end = time.time() + seconds
    while (left := end - time.time()) > 0:
        for fd in select.select(fds, [], [], left)[0]:
            i = fds.index(fd)
            data = os.read(fd, 4096)
            if not data:
                sys.exit(f"{ports[i]} closed: the board restarted or left USB")
            buf[i] += data
            *whole, buf[i] = buf[i].split(b"\n")
            for raw in whole:
                text = raw.decode(errors="replace").strip()
                lines.append((time.time(), i, text))
                log.write(f"{time.time():.3f} {'AB'[i]} {text[:230]}\n")


def send(i, text):
    os.write(fds[i], text.encode() + b"\r")


listen(0.5)
for i in (0, 1):
    send(i, "/S_0_")
listen(12)
start, first = len(lines), int(time.time()) % 1000000 * 100
plan = []
listen(6 if single == 0 else 0)
for n in range(2 * single):
    plan.append((first + n, n % 2, "alternating"))
    send(n % 2, f"/M_{first + n}_")
    listen(6)
listen(6)
half = len(lines)
for n in range(both):
    for i in (0, 1):
        plan.append((first + 50 + 2 * n + i, i, "at once"))
        send(i, f"/M_{first + 50 + 2 * n + i}_")
    listen(16)  # the later one ends after about 9 s, and its pause of 5 s has to be over
listen(150)  # missing packets are asked for every 45 s, three times

for kind, part in (("alternating", lines[start:half]), ("at once", lines[half:])):
    print(f"== {kind}")
    for i in (0, 1):
        mine = [s for s, by, k in plan if by == i and k == kind]
        heard = {s: {int(m.group(1)) for _, j, t in lines if j != i and "*TM2*" in t and f"sequence: {s}," in t and (m := re.search(r"packet: (\d+)/", t))} for s in mine}
        took = [max(x) - min(x) for s in mine if (x := [at for at, j, t in lines if j == i and "*TM1*" in t and f"sequence: {s}," in t])]
        done = [s for s in mine if any(j != i and "*TM6*" in t and f"sequence: {s} " in t for _, j, t in lines)]
        text = " ".join(t for _, j, t in part if j == i)
        print(f"{'AB'[i]} sent {len(mine)} blocks, complete at the other {len(done)}, packets heard {sum(map(len, heard.values()))}/{11 * len(mine)}, "
              f"first to last packet {min(took, default=0):.1f} to {max(took, default=0):.1f} s; busy {text.count('Channel busy')}, CAD error {text.count('CAD error')}, "
              f"CAD timeout {text.count('CAD timeout')}, CRC mismatch {text.count('*TM5*')}, requests for packets {len(re.findall(r'.TM1. Packet transmitted: type: 5,', text))}")
bad = [f"{'AB'[i]} {t[:160]}" for _, i, t in lines if re.search(r"ERROR|WARN|lines lost", t)]
print("errors, warnings and lost lines:", len(bad), *bad[:10], sep="\n  ")
