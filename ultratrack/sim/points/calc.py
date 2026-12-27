"""Own point against the whole window, farther search. Fuji's rule taken as: nearest valid peak of the points (window rule = one mixed curve as wrong_ask.py had it).
Subject: ellipse W x H px of 640, centred with a random offset to the 45 px grid. background b depths behind."""
import numpy as np
rng=np.random.default_rng(5)
X=1.25+2.5*np.arange(5)
def peak(v):
    i=int(v.argmax())
    if not 0<i<4: return None
    a,b,c=v[i-1:i+2]; return X[i]+2.5*(a-c)/(2*(a-2*b+c))
def curve(sh,s,b,w,cs,cb): 
    k=lambda at:1/(1+((X-at)/w)**2)
    v=.1+(1-sh)*.9*cs*k(s)+sh*.9*cb*k(b)
    return v*(1+rng.normal(0,.02,5))
g=(np.arange(45)-22)
def shares(W,H,ox,oy):
    out=np.zeros((5,5))
    for j in range(5):
        for i in range(5):
            x=(i-2)*45+g[None,:]-ox; y=(j-2)*45+g[:,None]-oy
            out[j,i]=1-((x/(W/2))**2+(y/(H/2))**2<1).mean()
    return out
def run(W,H,moved,n=1500,slip=0):
    res=dict(win=[0,0,0],own=[0,0,0],ownbg=[0,0,0]) # right, wrong(>3 from the truth), none
    for _ in range(n):
        ox,oy=rng.uniform(-22.5,22.5,2); a=rng.normal(0,slip,2) if slip else (0,0)
        sh=shares(W,H,np.clip(ox+a[0],-90,90),np.clip(oy+a[1],-90,90)); m=rng.uniform(3,8) if moved else 0.; b=m+rng.uniform(3,12); w=rng.uniform(2,8); cs,cb=np.exp(rng.normal(0,.7,2))
        t=lambda p:2 if p is None else int(abs(p-m)>3)
        res['win'][t(peak(curve(sh.mean(),m,b,w,cs,cb)))]+=1
        own=peak(curve(sh[2,2],m,b,w,cs,cb)); res['own'][t(own)]+=1
        far=[peak(curve(sh[j,i],m,b,w,cs,cb*np.exp(rng.normal(0,.3)))) for j in range(5) for i in range(5) if sh[j,i]>.98]
        far=[f for f in far if f is not None]
        if own is not None and far and np.median(far)-own<2.5: own=None
        res['ownbg'][t(own)]+=1
    return {k:[round(100*x/n) for x in v] for k,v in res.items()}
print('W x H px | moved | right/wrong/none %: whole window | own point | own point, not where the background points are')
for name,W,H in (('head 1 m',142,190),('head 2 m',71,95),('body 2 m',213,400),('body 4 m',107,300),('head 4 m',36,48),('body 8 m',53,150)):
    for slip in (0,20):
        for moved in (0,1):
            r=run(W,H,moved,slip=slip); print(f'{name:9} {W:4}x{H:4} slip {slip:2} {"moved" if moved else "still"}',*r.values(),sep=' | ')
