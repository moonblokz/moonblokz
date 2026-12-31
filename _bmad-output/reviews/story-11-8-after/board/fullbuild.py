import sys,os
SC='/path/to/scratchpad'; mode=sys.argv[1]
sys.path.insert(0,f'{SC}/fb-{mode}/firmware/moonblokz-node-rp2040/tools/bench'); import bench
assert f'fb-{mode}' in bench.NODE
d=f'{SC}/fb-in/schnorr'
os.makedirs(bench.RESULTS,exist_ok=True)
out=bench.replay_here('schnorr',d); open(f'{SC}/fb-{mode}.expected','w').write(out)
print(mode,'answers',bench.count(bench.answers(out)),bench.answers(out)[None])
print(mode,bench.build('schnorr',d,f'schnorr-full-{mode}'))
