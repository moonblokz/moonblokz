import sys,re,subprocess
for v in sys.argv[1:]:
    o=open(f"out-{v}/stack").read(); roots=re.findall(r"== (\S+): worst-case",o)
    r=subprocess.run([sys.executable,"-I","stack_radio.py","--logger",f"out-{v}/dis"]+roots,stdout=subprocess.PIPE,text=True).stdout
    t={}
    for root,d in re.findall(r"== (\S+): worst-case (\d+)",r):
        for k in("rx_handler","tx_scheduler","rp_lora","radio_task","blockchain_task"):
            if k in root: t[k]=int(d)
    h=[l for l in open(f"res-{v}") if l.startswith("=====")]; print(h[0].strip() if h else v, t)
