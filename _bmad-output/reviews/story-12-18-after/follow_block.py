"""Follow one block through a run, packet by packet, by asking every node through the port.

From the folder of the simulator: python3 -I follow_block.py <simulator> <seed> <seconds> <file for the answers of the nodes>
Types: 5 request for missing parts, 6 block. Times are seconds since the measurement began (280 s after the start).
"""
import json,subprocess,sys
SIM,seed,secs=sys.argv[1:4]
scene=json.load(open('scenes/simulation/100_random_nodes.json')); ids=[n['node_id'] for n in scene['nodes']]
p=subprocess.Popen([SIM,'--headless','--port','0','--seed',seed],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
port=p.stdout.readline().strip()
def send(*c):
    o=subprocess.run([SIM,'send','--port',port]+[json.dumps(x) for x in c],stdout=subprocess.PIPE,text=True).stdout
    return [json.loads(l)['ok'] for l in o.splitlines()]
r=send({"cmd":"load","scene":"scenes/simulation/100_random_nodes.json"},{"cmd":"speed","percent":"max"},{"cmd":"wait","seconds":280},{"cmd":"measure","node":6000,"id":1},{"cmd":"wait","seconds":float(secs)},{"cmd":"measurement","id":1})
m=r[-1]; print('reached',[(x['node'],round(x['after_ms']/1000,1)) for x in m['reached']][:60])
nodes=send(*[{"cmd":"node","node":i,"last":1000} for i in ids]); send({"cmd":"quit"}); p.wait()
ev=[]; 
for n in nodes:
    for k in n['packets']:
        if k['from']==n['node'] and k['type'] in(5,6,9,4): ev.append((k['time_ms']/1000-280,n['node'],k['type'],k['index'],k['count']))
ev.sort(); runs=[]
for t,n,ty,i,c in ev:
    if t<0: continue
    if runs and runs[-1][1]==n and runs[-1][2]==ty: runs[-1][3].append(i); runs[-1][4]=t
    else: runs.append([t,n,ty,[i],t])
for a in runs: print(f"{a[0]:7.2f}-{a[4]:7.2f} node {a[1]} type {a[2]} packets {a[3]}")
json.dump(nodes,open(f'{sys.argv[4]}','w'))
