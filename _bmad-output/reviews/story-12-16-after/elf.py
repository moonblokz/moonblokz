import struct,sys
def size(p):
    d=open(p,'rb').read(); off,=struct.unpack_from('<I',d,32); es,n,si=struct.unpack_from('<HHH',d,46)
    h=[struct.unpack_from('<10I',d,off+i*es) for i in range(n)]; st=h[si][4]; fl=ram=0
    for s in h:
        if not s[2]&2: continue
        a=s[3]
        if a>=0x20000000: ram+=s[5]; fl+=s[5] if s[1]!=8 and d[st+s[0]:st+s[0]+5]==b'.data' else 0
        else: fl+=s[5]
    return fl,ram
for p in sys.argv[1:]: print(p.split('/tmp/')[-1],'flash %d B, static RAM %d B'%size(p))
