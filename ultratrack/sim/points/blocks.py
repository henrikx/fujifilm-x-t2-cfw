import sys, struct
sys.argv = ['x', 'found'] ; mode = __import__('os').environ.get('MODE','cols')
sys.path[:0]=["/proj/ultratrack/emulator","/proj/emulator"]
import ours_short_search as o
from lens import SUMS
D, S = o.DEPTH, o.SUBJECT
one = lambda x, at, w=4: .1 + .9/(1+((x-at)/(w*D))**2)
# best place of each of the 49 blocks, by column
def places():
    if mode=='cols': return [S + D*(3 + (i%7)) for i in range(49)]          # +3..+9 depths: every column its own
    if mode=='mix':  return [S + D*4 if i%7 in (0,1) else S + D*8 for i in range(49)]   # "subject" in two columns, 'behind' in the others
def places2():
    m=mode; 
    if m.startswith('noise'): return [S if i%7 in (0,1) else S-6*D for i in range(49)]
    sub={'wall':S,'moved':S-4*D,'moved2':S-4*D,'near':S+4*D}[mode]; back={'wall':S-6*D,'moved':S-9*D,'moved2':S-6*D,'near':S-9*D}[mode]
    return [sub if i%7 in (0,1) and i//7 in (1,2,3) else back for i in range(49)]
P = places() if mode in ('cols','mix') else places2()
s = o.Run()
L = s.lens
def scale(core):
    if L.asked and s.c.reg(core,'sp') == L.asked[0]:
        order, L.asked = L.asked[1], None
        if s.c.reg(core,'r0') != 1: return
        at = s.c.word(order+2,'h'); way = L.path[2]-L.path[1]
        at += round((way>0)-(way<0))*L.step//2
        if s.active_blocks:
            ks=[one(at,p) for p in P]
            if mode.startswith('noise'):
                import random
                global R
                try: R
                except NameError: R=random.Random(int(mode[5:]))
                ks=[(.3 if i%7==4 else k)*(1+R.gauss(0,(0,.03,.07,.12,.2,0,0)[i//7])) for i,k in enumerate(ks)]
            v={8: ks*4, 0x10: ks*8, 0xc:[sum(ks)/49]*10}
        else: v={8:[one(at,S)]*196,0x10:[one(at,S)]*392,0xc:[one(at,S)]*10}
        for offset,n,full in SUMS:
            a=s.c.word(order+offset)
            if a: s.c.write(a, struct.pack(f'<{n}I',*[round(full*k) for k in v[offset][:n]]))
s.active_blocks=False
L.scale=scale
def dump(tag):
    c=s.c; log=c.word(0x1c2794c); w=c.word(0x1c2783c)
    print(tag,'flag',c.word(0x1dcfd5c,'B'),'cols/rows',c.word(w+0x44c,'B'),c.word(w+0x44d,'B'),'origin',c.read(w+0x4c,8).hex(' '))
    t=c.read(log+0x1e6d78,49*12); m=c.read(log+0x17dd74,49)
    for r in range(7): print('   ',' '.join(f'{t[12*(7*r+k)]}:{struct.unpack_from("<h",t,12*(7*r+k)+4)[0]:6d}' for k in range(7)), m[7*r:7*r+7].hex(' '))
    S_=c.word(0x1c27840); print('    result',c.read(S_+0x8c,16).hex(' '),'inside',c.word(S_+0x160,'B'))
    r=s.now; print('    record kind',c.word(r+4,'B'),'PEAK',c.word(r+0x4b2,'h'),'chosen',c.word(r+0xe,'B'),'n',c.word(r+0xa,'B'))
    print('    cands',[(c.word(r+0xdc+20*k,'B'),c.word(r+0xdc+20*k+2,'h')) for k in range(25)])
old=s.result
def result(core):
    if s.records and s.records[-1][1]>=7: dump(f'--- {s.c.ms-s.zero:.0f} ms')
    old(core)
s.stops[0x1769a44]=result
def farther(core):
    if not s.active_blocks: return
    a=s.sym['w']
    for k in range(0,400,4):
        if s.c.word(a+k,'i')==10*D: s.c.write(a+k,struct.pack('<i',-10*D)); s.say('wish turned to farther, w +',hex(k)); break
print({k:hex(v) for k,v in s.sym.items() if k in ('w','on_plan','shared')})
if mode!='near': s.stops[0x17b72f0]=farther
try:
    o.held(s); s.active_blocks=True; s.ask(1); s.run(350)
except Exception as e: print('STOP',e)
s.end()
