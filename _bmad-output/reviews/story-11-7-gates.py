#!/usr/bin/env python3
"""Story 11.7: the same gates, digests and footprints before and after the move.

  story-11-7-gates.py ROOT OUT [--jobs N] [--only REGEX]

ROOT is the folder with the old sibling checkouts or the new repository; the
layout is recognised. Every command's output goes to OUT/<job>.log, and
OUT/summary.tsv gets one line per command: job, exit code, tests passed, failed,
ignored, seconds. The exit code is 0 only if every command's is.
"""
import argparse, concurrent.futures, os, re, subprocess, sys, time

a = argparse.ArgumentParser(); a.add_argument('root'); a.add_argument('out')
a.add_argument('--jobs', type=int, default=3); a.add_argument('--only', default='.')
a = a.parse_args(); ROOT = os.path.abspath(a.root); OUT = os.path.abspath(a.out)
NEW = os.path.isdir(os.path.join(ROOT, 'crates'))
PLACE = {'node-rp2040': 'firmware', 'radio-simulator': 'tools'}
SCHEMES = ['schnorr', 'bls-min-sig', 'bls-min-pk']
T = 'thumbv6m-none-eabi'


def repo(name):
    return os.path.join(ROOT, *([PLACE.get(name, 'crates')] if NEW else []), 'moonblokz-' + name)


jobs = []  # (name, folder, target folder, command)


def job(name, crate, cmd, group):
    jobs.append((name, repo(crate), group, cmd))


for s in SCHEMES:
    tier = f'--no-default-features --features {s},block-size-2015'
    for c in ['chain-types', 'configuration', 'vote', 'mempool', 'blockchain', 'node-runtime']:
        lib = ' --lib' if c == 'blockchain' else ''
        for log in ([False, True] if c in ('vote', 'mempool', 'blockchain') else [False]):
            f = tier + (',logging' if log else ''); n = f'{c}.{s}' + ('.logging' if log else '')
            job('test.' + n, c, f'cargo test{lib} {f}', s)
            job('clippy.' + n, c, f'cargo clippy --all-targets {f} -- -D warnings', s)
    e = f'-p moonblokz-config-encoder --no-default-features --features {s}'
    job(f'test.config-encoder.{s}', 'configuration', f'cargo test {e}', s)
    job(f'test.crypto-lib.{s}', 'crypto-lib', f'cargo test --no-default-features --features {s}', s)
    job(f'clippy.crypto-lib.{s}', 'crypto-lib', f'cargo clippy --all-targets --no-default-features --features {s} -- -D warnings', s)
    for b in ['backend-memory', 'backend-rp2040']:
        job(f'test.storage.{b}.{s}', 'storage', f'cargo test --no-default-features --features {b},{s},block-size-2015', s)
    job(f'thumb.node-runtime.{s}', 'node-runtime', f'cargo build --release --target {T} {tier}', s)
    for log in ['', ',logging']:
        job(f'firmware.{s}' + log.replace(',', '.'), 'node-rp2040', f'cargo build --release --no-default-features --features {s}{log}', 'fw-' + s)
job('test.vm', 'vm', 'cargo test --workspace', 'misc')
job('clippy.vm', 'vm', 'cargo clippy --workspace --all-targets -- -D warnings', 'misc')
job('test.radio-lib', 'radio-lib', 'cargo test-all', 'misc')
job('clippy.radio-lib', 'radio-lib', 'cargo clippy --all-targets --no-default-features --features std,radio-device-echo,memory-config-large -- -D warnings', 'misc')
job('test.radio-simulator', 'radio-simulator', 'cargo test', 'misc')
job('storage.exclusivity', 'storage', './scripts/check_backend_features.sh', 'misc')
job('test.bench-tool', 'node-rp2040', 'python3 tools/bench/test_bench.py', 'misc')
for c in ['blockchain', 'mempool', 'vote']:
    job(f'miri.{c}', c, 'cargo +nightly miri test init_', 'miri')
for c in ['chain-types', 'crypto-lib', 'vm', 'configuration', 'vote', 'mempool', 'storage', 'blockchain', 'radio-lib', 'node-runtime', 'node-rp2040', 'radio-simulator']:
    job(f'fmt.{c}', c, 'cargo fmt --check', 'fmt')

jobs = [j for j in jobs if re.search(a.only, j[0])] or sys.exit('no command matches --only')
os.makedirs(OUT, exist_ok=True)
KEY = {'schnorr': 32, 'bls-min-sig': 96, 'bls-min-pk': 48}  # the public key of each scheme
for name, size in (*KEY.items(), ('config', 64)):
    open(os.path.join(OUT, name + '.dummy'), 'wb').write(bytes(size))
ENV = dict(os.environ, RUST_MIN_STACK='4194304', CARGO_TERM_COLOR='never',
           MOONBLOKZ_GENESIS_CHAIN_CONFIG=os.path.join(OUT, 'config.dummy'))


def run(j):
    name, cwd, group, cmd = j
    start = time.time()
    scheme = next((s for s in SCHEMES if s in name), 'schnorr')
    env = dict(ENV, MOONBLOKZ_NODE_ZERO_PUBLIC_KEY=os.path.join(OUT, scheme + '.dummy'),
               CARGO_TARGET_DIR=os.path.join(OUT, 'target-' + group), CARGO_BUILD_JOBS='4')
    r = subprocess.run(cmd, shell=True, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
    open(os.path.join(OUT, name + '.log'), 'w').write(f'$ cd {cwd} && {cmd}\n{r.stdout}\nexit {r.returncode}\n')
    n = [sum(map(int, re.findall(rf'(\d+) {w}[;.]', r.stdout))) for w in ('passed', 'failed', 'ignored')]
    n[0] += sum(map(int, re.findall(r'^Ran (\d+) tests?', r.stdout, re.M)))  # Python's unittest
    row = [name, r.returncode, *n, round(time.time() - start)]
    print(*row, sep='\t', flush=True)
    return row


groups = {}
for j in jobs:
    groups.setdefault(j[2], []).append(j)  # one target folder, one command at a time
with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
    rows = [r for g in pool.map(lambda g: [run(j) for j in g], groups.values()) for r in g]
old = {}
path = os.path.join(OUT, 'summary.tsv')
if os.path.exists(path):
    old = {l.split('\t')[0]: l for l in open(path).read().splitlines()}
old.update({r[0]: '\t'.join(map(str, r)) for r in rows})
open(path, 'w').write('\n'.join(old[k] for k in sorted(old)) + '\n')
bad = [r[0] for r in rows if r[1]]
print(f'{len(rows)} commands, {len(bad)} with an error: {bad}')
sys.exit(bool(bad))
