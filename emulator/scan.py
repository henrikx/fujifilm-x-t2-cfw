"""Fuji's contrast scan at half press with the made-up lens of lens.py: plan, motor orders and steps of the AF task.
  emulator/python.sh emulator/scan.py MS [PEAK [WIDTH [POSITION [DEBUG]]]]"""
import os,sys,struct
sys.path[:0]=[os.path.dirname(os.path.abspath(__file__))]
import camera,watch
from lens import Lens
c=camera.Camera(picture='work/emu-py/frames/chart.bmp')
c.run(16000); watch.choose_tracking(c)
import math
wide=int(sys.argv[3]) if len(sys.argv)>3 and sys.argv[3].isdigit() else 160
peak=int(sys.argv[2]) if len(sys.argv)>2 else 0
at=int(sys.argv[4]) if len(sys.argv)>4 else 4000
L=Lens(c,at,contrast=(lambda x:.1+.9/(1+((x-peak)/wide)**2)) if peak else None); start=c.ms
s16=lambda a:c.word(a,'h'); u=lambda a:c.word(a,'I')
def say(tag,*regs):
    def f(core): sys.stdout.flush(); print(f'{c.ms-start:7.0f} {tag}',*[hex(c.reg(core,r)) for r in regs],'state',c.word(0x1c6d8a0),'pos',L.position,'lr',hex(c.reg(core,'lr')),flush=True)
    return f
def plan(core):
    P=0x1b31870
    sys.stdout.flush(); print(f'{c.ms-start:7.0f} PLAN: kind {c.word(P+1,"B")} dir {c.word(P+2,"B")} from {s16(P+8)} to {s16(P+10)} step {s16(P+0xe)} (x10 {s16(P+0x14)}) limits {s16(0x1b47bf0)}..{s16(0x1b47bf2)} why {c.word(0x1b48e08,"B")}  interval {u(0x1b48178)} speeds {[u(P+0x1c+4*i) for i in range(3)]}',flush=True)
stops={0x175a10c:say('request'),0x176bbcc:plan,0x1838ef0:say('MOTOR scan','r2'),0x1838e7c:say('MOTOR go to','r1'),0x1838eb0:say('MOTOR prepare','r3'),0x1769a44:say('result','r0'),0x176dda4:say('END empty','r1'),0x176cd24:say('END good')}
def rat(core):
    S=u(0x1c27840); print(f'{c.ms-start:7.0f} sample at {s16(0x1c2785a)} go k {c.word(0x1c27848,"B")} state {c.word(0x1c6d8a0)}',c.read(S+0x60,0x2c).hex()[:32],'contrast',L.sample,flush=True)
def end(core):
    S=u(0x1c27840); print(f'{c.ms-start:7.0f} END of scan: +8e peak {s16(S+0x8e)} +8c {c.word(S+0x8c,"B")} +160 {c.read(S+0x160,3).hex()} lens {round(L.now())}',flush=True)
stops[0x176c760]=rat; stops[0x176cd24]=end; stops[0x1736c84]=say('   next','r0')
H=[u(0x19a43c8+4*i) for i in range(47)]
for i,h in enumerate(H):
    if h and i not in (13,15): stops[h]=say(f'  handler {i} {h:x}')
c.half_press()
L.debug = "DEBUG" in sys.argv
try: L.run(int(sys.argv[1]),stops)
except Exception as e: print('E',str(e)[:600])
print('failure',str(c.b.failure())[:300])
for t,w,v in L.log: print(f'{t-start:7.1f} {w} {v}')
