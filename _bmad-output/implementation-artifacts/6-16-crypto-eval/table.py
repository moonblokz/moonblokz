import re, os, glob
S = os.path.dirname(os.path.abspath(__file__))
size = {}
for f in glob.glob(S + '/logs/*.qemu.log'):
    pass
rows = {}
for f in sorted(glob.glob(S + '/logs/*.qemu.log')):
    L = os.path.basename(f)[:-len('.qemu.log')]
    for line in open(f):
        m = re.search(r'OP (\S+) ticks=(\d+) stack=(\d+)', line)
        if m: rows.setdefault(L, {})[m.group(1)] = (int(m.group(2)) * 40, int(m.group(3)))
import subprocess
for L in rows:
    e = S + '/elf/' + L + '.elf'
    if os.path.exists(e):
        out = subprocess.run(['arm-none-eabi-size', '-A', e], capture_output=True, text=True).stdout
        a = {l.split()[0]: int(l.split()[1]) for l in out.splitlines() if l.startswith('.')}
        size[L] = (a.get('.vector_table',0)+a.get('.text',0)+a.get('.rodata',0)+a.get('.data',0), a.get('.data',0)+a.get('.bss',0))
base = rows.get('baseline-cb06', {})
ops = ['keygen', 'sign', 'decompress', 'verify', 'aggverify40']
print('| variant | flash B | static RAM B | ' + ' | '.join(ops) + ' |')
print('|' + '---|' * (3 + len(ops)))
for L, r in sorted(rows.items(), key=lambda kv: kv[1].get('aggverify40', (1e18,))[0]):
    if 'keygen' not in r: continue
    cells = []
    for o in ops:
        ins, st = r[o]
        rat = (' (x%.0f)' % (base[o][0] / ins)) if o in base and L != 'baseline-cb06' else ''
        cells.append('%.2fM / %.1fK%s' % (ins / 1e6, st / 1024, rat))
    fl, ram = size.get(L, (0, 0))
    print('| %s | %d | %d | %s |' % (L, fl, ram, ' | '.join(cells)))
