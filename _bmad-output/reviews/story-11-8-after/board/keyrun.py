import sys,os,subprocess,select,time,re
SC='/path/to/scratchpad'; R='/path/to/moonblokz'
sys.path.insert(0,R+'/firmware/moonblokz-node-rp2040/tools/bench'); import bench
for mode,s in [('before','schnorr'),('after','schnorr'),('after','bls-min-sig'),('after','bls-min-pk')]:
    uf=f'{SC}/kb-{mode}-{s}.uf2'
    bench.flash(f'{mode}-{s}',uf)
    fd=bench.open_port(); buf=b''; got=[]; end=time.time()+400
    while time.time()<end and len(got)<3:
        try:
            if select.select([fd],[],[],1)[0]: buf+=os.read(fd,4096)
        except OSError: time.sleep(1); fd=bench.open_port(); continue
        got=re.findall(r'(?:KEYS|FAIL|RESET)[^\r\n]*',buf.decode(errors='replace'))
        if any('KEYS' in g for g in got): break
    os.close(fd); print(mode,s,got[-1:] ,flush=True)
