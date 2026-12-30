#!/usr/bin/env python3
"""Story 11.7: digest of every answer on this computer, before and after the move.

  story-11-7-answers.py ROOT OUT.json

Uses the repository's own bench.py. For each scheme and variant it writes the
digest over all, the number of answers and every single answer, so two files can
be compared line by line. Nothing is emulated: `bench.py --emulated` does that.
"""
import concurrent.futures, importlib.util, json, os, sys

root, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
node = os.path.join(root, 'firmware', 'moonblokz-node-rp2040')
node = node if os.path.isdir(node) else os.path.join(root, 'moonblokz-node-rp2040')
spec = importlib.util.spec_from_file_location('bench', os.path.join(node, 'tools', 'bench', 'bench.py'))
bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
inputs = os.path.join(node, 'target', 'bench-inputs')
RUNS = [('schnorr', v) for v in bench.VARIANTS] + [('bls-min-sig', 'creation'), ('bls-min-pk', 'creation')]
for scheme in dict.fromkeys(s for s, _ in RUNS):
    bench.generate(scheme, inputs)


def one(run):
    scheme, variant = run
    found = bench.answers(bench.replay_here(scheme, bench.variant_dir(inputs, scheme, variant)))
    assert found.get(None) and bench.count(found), run
    return f'{scheme} {variant}', {'digest': found.pop(None), 'answers': len(found),
                                   'each': {str(k): list(v) for k, v in sorted(found.items())}}


with concurrent.futures.ThreadPoolExecutor(3) as pool:
    result = dict(pool.map(one, RUNS))
json.dump(result, open(out, 'w'), indent=1)
for k, v in result.items():
    print(k, v['digest'], v['answers'])
