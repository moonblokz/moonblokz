import glob,os,re,select,subprocess,sys,time,tty
VOL='/Volumes/RPI-RP2'; T='/Users/slp/.claude/jobs/b78af3cd/tmp'
log=open(T+'/board-check.log','a')
def say(s): print(s,flush=True); log.write(s+'\n'); log.flush()
def wait(c,t,w):
    e=time.time()+t
    while time.time()<e:
        if c(): return
        time.sleep(.2)
    say('FAILED: timeout '+w); sys.exit(1)
def port():
    p=glob.glob('/dev/cu.usbmodem*'); return p[0] if p else None
def op():
    wait(port,30,'port'); time.sleep(.5)
    fd=os.open(port(),os.O_RDWR|os.O_NOCTTY|os.O_NONBLOCK); tty.setraw(fd); return fd
def listen(secs):
    fd=op(); buf=b''; e=time.time()+secs
    while time.time()<e:
        try:
            if select.select([fd],[],[],.5)[0]: buf+=os.read(fd,4096)
        except BlockingIOError: pass
        # one whole report
        t=buf.decode(errors='replace'); m=re.search(r'MC boot.*?MC result \w+',t,re.S)
        if m: break
    os.close(fd)
    if not m: say('FAILED: no report; got '+repr(buf[-300:])); sys.exit(1)
    say(re.sub(r'\r','',m.group(0)))
def cmd(c):
    fd=op(); os.write(fd,(c+'\r').encode()); time.sleep(.3); os.close(fd)
a=sys.argv[1]
if a=='flash':
    say('== '+time.strftime('%F %T')+' /BS, flash markcheck, first 64 KB of storage erased')
    cmd('/BS'); wait(lambda:os.path.isdir(VOL),30,'BOOTSEL')
    for _ in range(3):
        time.sleep(2); subprocess.run(['cp','-X',T+'/mc.erase.uf2',VOL+'/'],stderr=subprocess.DEVNULL)
        e=time.time()+20
        while time.time()<e and os.path.isdir(VOL): time.sleep(.2)
        if not os.path.isdir(VOL): break
    else: say('FAILED: copy'); sys.exit(1)
    listen(30)
elif a=='reset':
    say('== '+time.strftime('%F %T')+' /RS (chip reset)'); cmd('/RS'); time.sleep(3); listen(30)
elif a=='read':
    say('== '+time.strftime('%F %T')+' '+sys.argv[2]); listen(30)
