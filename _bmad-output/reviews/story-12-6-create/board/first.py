"""What the first sending of each block reached, from a log of two_boards.py: python3 -I first.py <log>"""

import re,sys
E=[]
for l in open(sys.argv[1],errors='replace'):
    m=re.match(r'([\d.]+) ([AB]) (.*)',l)
    if m: E.append((float(m[1]),m[2],m[3]))
T=E[0][0]; tot=[0,0]; n=[0,0]
start={}
for t,b,x in E:
    k=re.search(r'TM7.*sequence: (\d+)',x)
    if k: start[k[1]]=(t,b)
for s,(t0,b) in sorted(start.items()):
    if len(s)<8 or int(s[-2:])<50: continue
    tx=[t for t,c,x in E if c==b and 'TM1' in x and f'sequence: {s},' in x and ' type: 6' in x][:11]
    rx=[int(re.search(r'packet: (\d+)/',x)[1]) for t,c,x in E if c!=b and 'TM2' in x and f'sequence: {s},' in x and ' type: 6' in x and t<=tx[-1]+.3]
    req=[round(t-t0) for t,c,x in E if c!=b and 'TM1' in x and 'type: 5,' in x and f'sequence: {s},' in x]
    done=[round(t-t0) for t,c,x in E if c!=b and 'TM6' in x and f'sequence: {s} ' in x]
    print(s,b,f'sent {tx[0]-t0:.1f}-{tx[-1]-t0:.1f}','heard first',sorted(rx),'asked',req,'complete',done)
