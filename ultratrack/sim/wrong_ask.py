"""Can a wrong ask to search farther be told from a right one by the samples of the scan? The subject at 0 (wrong ask) or moved to m
(right ask), what is behind it at b, with a share a of the window; w: half width of a peak, all in depths of field. The samples lie as Fuji's do in the emulator."""
import numpy as np, itertools
def k(x,at,w): return 1/(1+((x-at)/w)**2)
first, step, n = 1.25, 2.5, 5           # as seen in the emulator: the first sample half a step on, the last just beyond the end
def curve(w, share, subj, back, base=.1):
    f=lambda x: base+(1-share)*.9*k(x,subj,w)+share*.9*k(x,back,w)
    return np.array([f(first+step*i) for i in range(n)]), f(0.)
def peak(v):
    i=int(v.argmax()); return i if 0<i<n-1 or (i==0 and False) else None
W=(2,3.5,5,8)
wrong=[];right=[]
for w,a,b in itertools.product(W,(.3,.4,.5,.6,.7,.8,.9),range(3,11)):
    v,s=curve(w,a,0,b); i=peak(v)
    if i is not None: wrong.append((w,a,b,v,s,i))
for w,a,m,extra in itertools.product(W,(0,.3,.5,.7),range(3,9),(3,6,10,15)):
    v,s=curve(w,a,m,m+extra); i=peak(v)
    if i is not None and abs(first+step*i-m)<=2.5: right.append((w,a,m,v,s,i))
print('wrong ones with a peak',len(wrong),'of',len(W)*7*8,'; right ones found',len(right),'of',len(W)*4*6*4)
rules={'second sample lower than the first':lambda v,s,i: v[1]<v[0],
 'a valley before the peak, 3 %':lambda v,s,i: v[:i+1].min()<.97*v[0],
 'first sample lower than the start, known exactly':lambda v,s,i: v[0]<s,
 'any valley, start known exactly':lambda v,s,i: v[:i+1].min()<s}
for name,f in rules.items():
    print(f'{name}: keeps out {sum(bool(f(v,s,i)) for *_,v,s,i in wrong)} of {len(wrong)} wrong, loses {sum(bool(f(v,s,i)) for *_,v,s,i in right)} of {len(right)} right')
for name,g in (('peak / first sample',lambda v,s,i:v[i]/v[0]),('peak / start',lambda v,s,i:v[i]/s)):
    x=max(g(v,s,i) for *_,v,s,i in wrong); y=np.array([g(v,s,i) for *_,v,s,i in right])
    print(f'{name}: the largest of the wrong {x:.2f}; asking for more keeps {np.mean(y>x):.0%} of the right ones')
print('by width, wrong ones let through by "any valley, start known":',{w:f"{sum(1 for q in wrong if q[0]==w and not q[3][:q[5]+1].min()<q[4])} of {sum(q[0]==w for q in wrong)}" for w in W})
print([(q[0],q[1],q[2]) for q in wrong if not q[3][:q[5]+1].min()<q[4]][:12])

near=[];n=0
for w,a,m,b in itertools.product(W,(0,.3,.5,.7),range(3,9),(3,6,10,15)):
    f=lambda x: .1+(1-a)*.9*k(x,m,w)+a*.9*k(x,-b,w)
    v=np.array([f(first+step*i) for i in range(5)]); n+=1
    i=peak(v); near.append(i is not None and abs(first+step*i-m)<=2.5)
print('right ones nearer, with the background behind:', sum(near), 'of', n)
