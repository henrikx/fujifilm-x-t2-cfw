#!/usr/bin/env python3
"""Does the change of brightness in the emulator's live view lose the subject? The runs recorded by follow.py go through the follower in
Unicorn as they are, and with every picture brought back to the brightness (quantiles) of the file that was shown. From the project root."""
import pickle,struct,sys,json,numpy as np
sys.path[:0]=['ultratrack/sim','emulator']; import chase,arm_movement
from follow import FRAME
def unpack(b,w):
    a=np.frombuffer(b,np.uint8).reshape(w*3//4,w*2).copy(); y=np.stack([a[:,0::4],a[:,1::4]],2).reshape(w*3//4,w); return a,y
def put(a,y): a=a.copy(); a[:,0::4]=y[:,0::2]; a[:,1::4]=y[:,1::2]; return a.tobytes()
def pic(d,k):
    b=open(f'work/emu-py/frames/{d}/{k:03}.bmp','rb').read(); a=np.frombuffer(b,np.uint8,640*426*3,54).reshape(426,640,3)[::-1,:,::-1]; return a@np.array([.299,.587,.114])
q=np.linspace(0,1,129)
for n,d in (('fern120','fern-f35-v120'),('flow240','flowers-f35-v240')):
    true=json.load(open(f'work/emu-py/frames/{d}/true.json'))
    for v in ('stock','arm'):
        L=pickle.load(open(f'work/emu-out/{n}-{v}.pkl','rb'))
        ref=None
        for even in (0,1):
            c=chase.Chase(patches=arm_movement.patches() if v=='arm' else None,picture='3:2'); out=[]
            for e in L:
                if 'level' not in e: continue
                p=bytearray(e['message'])
                for i,(off,w) in enumerate(((0x24,320),(0x28,160))):
                    b=e['level'][w]
                    if even:
                        a,y=unpack(b,w); h=y.shape[0]; r=slice(h//18+1,h-h//18-1)
                        g=np.interp(y,np.maximum.accumulate(np.quantile(y[r],q)+np.arange(129)*1e-6),np.quantile(pic(d,e['k']),q)); y2=y.copy(); y2[r]=g[r]; b=put(a,y2)
                    struct.pack_into('<I',p,off,chase.IMAGES+chase.IMAGE_LEN*(i+1)); c.uc.mem_write(chase.IMAGES+chase.IMAGE_LEN*(i+1),bytes(b))
                struct.pack_into('<II',p,4,chase.WORK,chase.WORK_LEN); struct.pack_into('<I',p,0x50,chase.CALLBACK); c._post(FRAME,bytes(p))
                R=c.rect(); out.append((e['k'],round((R[0]+R[2])/2),round(true[e['k']][0]),c.read(chase.LOST_COUNT,'i')))
            print(n,v,'even brightness' if even else 'as recorded','(pic, area x, true x, lost):',out[3:9:2],out[-1])
        if v=='stock':
            print('  mean Y by frame',[round(unpack(e['level'][320],320)[1][30:210].mean()) for e in L if 'level' in e])
