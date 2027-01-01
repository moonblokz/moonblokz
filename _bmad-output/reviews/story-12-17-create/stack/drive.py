import sys,os,re,subprocess,importlib.util
v=sys.argv[1]; B=os.path.dirname(os.path.abspath(__file__)); fp=f"{B}/{v}/firmware/moonblokz-node-rp2040/tools/footprint/"
sp=importlib.util.spec_from_file_location("footprint",fp+"footprint.py"); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
sc=f"{B}/out-{v}"; os.makedirs(sc,exist_ok=True)
env=dict(os.environ,CARGO_TARGET_DIR=sc+"/target",CARGO_BUILD_JOBS="3",**m.baked_files(sc,"schnorr"))
r=subprocess.run(["cargo","build","--release","--no-default-features","--features","schnorr,logging"],cwd=f"{B}/{v}/firmware/moonblokz-node-rp2040",env=env,stderr=subprocess.PIPE,text=True)
if r.returncode: sys.exit(v+" FAILED\n"+r.stderr[-2500:])
elf=sc+"/target/thumbv6m-none-eabi/release/moonblokz-node-rp2040"
s=m.sections(elf); print("=====",v,"flash",m.flash_of(s),"static",s.get(".data",0)+s.get(".bss",0)+s.get(".uninit",0))
dis=subprocess.run(["arm-none-eabi-objdump","-d","--no-show-raw-insn",elf],stdout=subprocess.PIPE,text=True).stdout; open(sc+"/dis","w").write(dis)
roots=sorted(set(m.NODE_ROOTS.findall(dis)))
o=subprocess.run([sys.executable,"-I",B+"/stack_radio.py","--logger",sc+"/dis"]+roots,stdout=subprocess.PIPE,text=True).stdout
open(sc+"/stack","w").write(o)
for d,path in re.findall(r"== \S+: worst-case (\d+) B\n((?:[ \t]+\d+[ \t]+.*\n?)+)",o):
    L=[l.strip()[:150] for l in path.rstrip().split("\n")]
    if "radio" in path: print(d,*L[:7],sep="\n    ")
n=subprocess.run(["arm-none-eabi-nm","-S","-C","--size-sort",elf],stdout=subprocess.PIPE,text=True).stdout
for l in reversed(n.splitlines()):
    f=l.split(None,3)
    if len(f)==4 and f[2] in "bBdD" and int(f[1],16)>=400: print("  static",int(f[1],16),f[3][:120])
