# Estimate Cortex-M0+ cycles per instruction from a QEMU `-d in_asm,exec,nochain`
# stream on stdin. Usage: ... 2>&1 1>/dev/null | python3 -I cpi.py <max_exec_lines> [skip_lines]
# Cycle table: ARM Cortex-M0+ TRM (zero-wait-state memory; RP2040 single-cycle MULS).
import sys, re

limit = int(sys.argv[1]); skip = int(sys.argv[2]) if len(sys.argv) > 2 else 0
ins_re = re.compile(r'^0x([0-9a-f]+):\s+(?:[0-9a-f]{4}(?: [0-9a-f]{4})?)\s+(\S+)\s*(.*)$')
tr_re = re.compile(r'^Trace \d+: \S+ \[[0-9a-f]+/([0-9a-f]+)/')
tbs = {}  # pc -> list of (addr, op, args)
cur = None
ex = 0
counts = {}  # pc -> exec count
order_prev = None
taken = {}  # pc -> [taken, not]
for line in sys.stdin:
    if line.startswith('IN:'):
        cur = []; continue
    if cur is not None:
        m = ins_re.match(line)
        if m:
            cur.append((int(m.group(1), 16), m.group(2), m.group(3))); continue
        if cur:
            tbs[cur[0][0]] = cur
        cur = None
    m = tr_re.match(line)
    if m:
        pc = int(m.group(1), 16)
        ex += 1
        if ex <= skip:
            order_prev = pc; continue
        counts[pc] = counts.get(pc, 0) + 1
        if order_prev is not None:
            prev_next = taken.setdefault(('n', order_prev), {})
            prev_next[pc] = prev_next.get(pc, 0) + 1
        order_prev = pc
        if ex - skip >= limit:
            break

def nregs(args):
    a = args[args.find('{') + 1: args.find('}')]
    n = 0
    for part in a.split(','):
        part = part.strip()
        if '-' in part:
            x, y = part.split('-'); n += int(y.strip()[1:]) - int(x.strip()[1:]) + 1
        elif part:
            n += 1
    return n, ('pc' in a)

def cost(op, args, is_last, taken_frac):
    o = op.split('.')[0]
    if o in ('ldr', 'ldrb', 'ldrh', 'ldrsb', 'ldrsh', 'str', 'strb', 'strh'):
        return 2
    if o in ('push',):
        return 1 + nregs(args)[0]
    if o in ('pop',):
        n, pc = nregs(args); return (3 if pc else 1) + n
    if o in ('ldm', 'ldmia', 'stm', 'stmia'):
        return 1 + nregs(args)[0]
    if o == 'bl':
        return 3
    if o in ('bx', 'blx'):
        return 2 if o == 'bx' else 2
    if o == 'b':
        return 2
    if o.startswith('b') and len(o) in (3,) and o not in ('bic', 'bkpt'):  # bne/beq/bcs...
        return 1 + taken_frac
    if o in ('mrs', 'msr', 'dmb', 'dsb', 'isb'):
        return 3
    if (o in ('mov', 'add') and args.strip().startswith('pc')):
        return 2
    return 1

tot_i = tot_c = 0
mix = {}
for pc, n in counts.items():
    tb = tbs.get(pc)
    if not tb:
        continue
    nxt = taken.get(('n', pc), {})
    last_addr, last_op, last_args = tb[-1]
    fall = last_addr + 2
    tot_next = sum(nxt.values()) or 1
    tf = sum(v for k, v in nxt.items() if k != fall) / tot_next
    for i, (a, op, args) in enumerate(tb):
        c = cost(op, args, i == len(tb) - 1, tf if i == len(tb) - 1 else 0)
        tot_i += n; tot_c += n * c
        k = op.split('.')[0]
        k = 'ldr/str' if k.startswith(('ldr', 'str')) else ('b<cond>' if (k.startswith('b') and len(k) == 3 and k not in ('bic',)) else k)
        mix[k] = mix.get(k, 0) + n
print(f'exec TBs {ex - skip}, insns {tot_i}, est M0+ cycles {tot_c}, CPI {tot_c / max(tot_i, 1):.3f}')
for k, v in sorted(mix.items(), key=lambda kv: -kv[1])[:12]:
    print(f'  {k:10} {100 * v / tot_i:5.1f}%')
