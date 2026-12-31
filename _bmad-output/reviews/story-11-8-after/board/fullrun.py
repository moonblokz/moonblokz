import sys,os,time
SC='/path/to/scratchpad'
sys.path.insert(0,f'{SC}/fb-after/firmware/moonblokz-node-rp2040/tools/bench'); import bench
end=time.time()+7200
while not (bench.port() or os.path.isdir(bench.VOL)):
    if time.time()>end: sys.exit('no board within two hours')
    time.sleep(1)
print('board seen',flush=True); bad=0
for mode in ('before','after'):
    res=f'{SC}/fb-{mode}/firmware/moonblokz-node-rp2040/tools/bench/results'
    bench.flash(mode,f'{res}/schnorr-full-{mode}.erase.uf2')
    log=f'{SC}/schnorr-full-{mode}.log'
    ok=bench.collect(mode,log)
    if ok: open(log,'a').write(f'\n# host: {bench.PASSED}\n')
    open(f'{SC}/schnorr-full-{mode}.expected','w').write(open(f'{SC}/fb-{mode}.expected').read())
    ok=bench.summarize(mode,log) and ok
    print('RUN',mode,'passed' if ok else 'FAILED',flush=True); bad+=not ok
sys.exit(bad)
