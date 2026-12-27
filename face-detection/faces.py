"""Puts invented faces into the results of the face detector and prints what the firmware makes of them.

emulator/python.sh face-detection/faces.py C 0 KEYS   (C or S; area mode written into memory, 0 = leave it;
KEYS = keys pressed in the face menu, "up" turns it on). Results: face-detection.md."""
import sys,struct,collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'emulator'))
from camera import *
focus,area=sys.argv[1],int(sys.argv[2]); tag=f'{focus}{area}'
c=Camera(focus=focus); c.run(17000)
def k(*names):
    for name in names: c.key(name); c.run(150); c.key(name,False); c.run(600)
k('menu','left','down','right',*['down']*8,'right'); c.screenshot('sub-'+tag)
k(*sys.argv[3].split(',')); c.screenshot('sub2-'+tag); k('menu','back','back'); c.run(1500)
if area: c.area_mode(area)
print('c8',c.read(SETTINGS+0xc8,8).hex(),'area',c.word(SETTINGS+0xa5,'B'),'flags',c.read(0x1cfb30c,4).hex())
n=collections.Counter(); log=[]; seq=[]; FACE=None; frame=[0]
def start(core):
    p=c.reg(core,'r1'); q=c.reg(core,'r0')
    if n['start']<2: print(round(c.ms),'start',c.read(q,5).hex(),'thr reg',hex(c.word(0x1aa90bc)),[hex(x) for x in struct.unpack('<4I',c.read(p,16))])
    n['start']+=1
def inject(core):
    f=FACE(frame[0]) if FACE else []
    c.write(0x22ec260, struct.pack('<%dI'%(1+3*len(f)),len(f),*[w for g in f for w in g])); frame[0]+=1; seq.append([round(c.ms),len(f),None])
def after(core):
    if seq: seq[-1][2]=c.word(0x22ec360,'B')
def follow(core): n['follow face' if c.reg(core,'r1') else 'follow no face']+=1
def cnt(a):
    return lambda core: n.update([a])
stops={0x18da348:start,0x18db388:inject,0x18d37b0:after,0x1758cac:cnt('AF reads faces'),0x1883a08:follow,0x17206f0:cnt('faceon'),0x17b0734:cnt('AF reports point'),0x1769fc8:cnt('AF request'),0x1893670:cnt('chase start'),0x17be840:cnt('window at follower')}
def go(ms,what):
    n.clear(); seq.clear(); c.run(ms,stops); print('--',what,dict(n)); print('  ',''.join(f'{a}{b} ' for t,a,b in seq[:30]), round((seq[-1][0]-seq[0][0])/max(1,len(seq)-1),1) if seq else '')
def face(size=4,angle=0,direction=0,score=20,x=0x5000,y=0x3800): return (size|angle<<8|direction<<12|score<<16, x, y)
go(800,'no face')
b=[0]
FACE=lambda i:[face()]
go(1200,'face always'); c.screenshot('box-'+tag)
print('info',c.read(0x1c28410,0x60).hex())
FACE=None; go(1200,'gone'); 
FACE=lambda i:[face()] if i%4==0 else []
go(1500,'1 of 4'); FACE=None; go(1000,'gone')
FACE=lambda i:[face()] if i%2==0 else []
go(1500,'1 of 2'); FACE=None; go(1000,'gone')
FACE=lambda i:[face(score=1)]
go(800,'score 1'); FACE=None; go(500,'gone')
c.write(0x22ec9de,[100,100]); FACE=lambda i:[face()]; go(800,'100 percent'); FACE=None; go(600,'gone'); c.write(0x22ec9de,[50,40])
FACE=lambda i:[face(size=0,score=14)]; go(600,'size 0 score 14'); FACE=lambda i:[face(size=0,score=15)]; go(600,'size 0 score 15'); FACE=None; go(500,'gone'); FACE=lambda i:[face(x=0x9000,y=0x5000)]; go(600,'corner')
c.half_press(); go(3000,'half press, face')
print('chosen point',c.word(SETTINGS+4),c.word(SETTINGS+8),'contrast',c.read(0x1be10d0,2).hex()); print('AF faces',c.word(0x1dae394),c.word(0x1dae708),c.word(0x1daea7c),'use',c.read(0x1be11a1,1).hex(), c.read(0x1dae708,0x24).hex()); c.screenshot('half-'+tag)

c.half_press(False); FACE=None; go(1500,'released'); c.half_press(); go(3000,'half press, no face'); print('AF faces',c.word(0x1dae708),'contrast',c.read(0x1be10d0,2).hex()); c.screenshot('halfno-'+tag); FACE=lambda i:[face(x=0x9000,y=0x5000)]; go(3000,'face comes during the press'); print('AF faces',c.word(0x1dae708)); c.screenshot('late-'+tag)
