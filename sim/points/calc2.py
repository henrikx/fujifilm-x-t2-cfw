"""Rough noise in a point's contrast (movement in the picture during the scan), and what further rules help. Farther, 1/125."""
import numpy as np
rng=np.random.default_rng(6)
X=1.25+2.5*np.arange(5); g=np.arange(45)-22
def peak(v):
    i=int(v.argmax())
    if not 0<i<4: return None
    a,b,c=v[i-1:i+2]; return X[i]+2.5*(a-c)/(2*(a-2*b+c))
def shares(W,H,ox,oy):
    x=(np.arange(5)-2)[:,None]*45+g[None,:]-ox; y=(np.arange(5)-2)[:,None]*45+g[None,:]-oy
    return np.array([[1-(((x[i][None,:]/(W/2))**2+(y[j][:,None]/(H/2))**2)<1).mean() for i in range(5)] for j in range(5)])
def run(W,H,d,moved,noise,slip=15,n=800):
    per=35**2/1000/d/17.3e-3          # depths of field for the subject's whole distance: change of size x per = depths
    r=np.zeros((4,3),int)
    for _ in range(n):
        ox,oy=np.clip(rng.uniform(-22.5,22.5,2)+rng.normal(0,slip,2),-90,90); sh=shares(W,H,ox,oy)
        m=rng.uniform(4,8) if moved else 0.; b=m+rng.uniform(3,12); w=rng.uniform(2,8)
        c=np.exp(rng.normal(0,.5,(5,5,2))); k=lambda at:1/(1+((X-at)/w)**2)
        V=np.array([[ (.1+(1-sh[j,i])*.9*c[j,i,0]*k(m)+sh[j,i]*.9*c[j,i,1]*k(b))*(1+rng.normal(0,noise,5)) for i in range(5)] for j in range(5)])
        t=lambda p:2 if p is None else int(abs(p-m)>3)
        r[0][t(peak(V.mean((0,1))))]+=1
        own=peak(V[2,2]); r[1][t(own)]+=1
        far=[p for j in range(5) for i in range(5) if sh[j,i]>.98 and (p:=peak(V[j,i])) is not None]
        if own is not None and len(far)>2 and np.median(far)-own<2.5: own=None
        r[2][t(own)]+=1
        size=(m if moved else rng.uniform(4,8))+rng.normal(0,.03*per)          # the change the size speaks of; a needless ask speaks of 4 to 8 too
        if own is not None and abs(own-size)>3: own=None
        r[3][t(own)]+=1
    return [list(map(int,np.round(100*x/n))) for x in r]
print('right/wrong/none %: window | own point | + background points | + agrees with the size')
for name,W,H,d in (('head 1 m',142,190,1),('body 2 m',213,400,2),('head 2 m',71,95,2),('body 4 m',107,300,4),('head 4 m',36,48,4)):
    for noise in (.05,.15,.3):
        for moved in (0,1): print(f'{name} noise {noise:.0%} {"moved" if moved else "still"}',*run(W,H,d,moved,noise),sep=' | ')
