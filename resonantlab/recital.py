"""Score-driven virtual fingertips and an inertially coupled, fretted guitar.
The input specifies time, string, fret and articulation, never output frequencies.
"""
from pathlib import Path
import subprocess, ctypes, hashlib, itertools, math, tempfile
import numpy as np
from dataclasses import replace
from .six import L,EI,MU,FS,build
from .live import settings
HERE=Path(__file__).resolve().parent
OUT=Path("runs/wings")
PROFILE=HERE/'steel.json'
# tension changes when detuning by a whole tone. Final values refined by test plucks.
TENSIONS=np.array([88.28980537,132.74404989,134.34889303,133.48668025,82.55477101,82.88594128])
def mechanical(tension=None):
    base,*_=settings(PROFILE)
    profile=replace(base,connected=(0.,)*6,spatial=True,top_loss=.040)
    U,_,_,rad,w2,rate=build(profile)
    keep=np.sum(U[252:]**2,axis=0)>1.e-10
    u=U[252:352,keep]
    freq=np.sqrt(w2[keep])
    assert len(freq)==101
    # Distributed forces at the bridge; same plate and air as the six-string rig.
    i,j=np.mgrid[1:11,1:11].reshape(2,-1)
    a,b=i*np.pi/.450,j*np.pi/.315
    foot=lambda x,y,dx,dy:(np.sin(x*a)*np.sin(y*b)*np.sinc(a*dx/(2*np.pi))*np.sinc(b*dy/(2*np.pi)))@u
    ports=[.64*foot(.184,.1575+(.027-s*.0108),.025,.065) for s in range(6)]
    hit=foot(.263,.088,.021,.023)
    body=np.vstack([(2*FS*np.sin(.5*freq/FS))**2,2*rate[keep],rad[keep],hit,*ports])
    cfg=np.array([MU,EI,TENSIONS if tension is None else tension,
                  np.array([1.5,1.5,1.8,1.2,1.6,1.6]),np.maximum(base.treble,.85)+1.6,L]).T
    return np.ascontiguousarray(cfg),np.ascontiguousarray(body)
def compile_kernel():
    p=HERE/'recital.c'
    so=Path('.cache/resonantlab')/('recital_'+hashlib.sha256(p.read_bytes()).hexdigest()[:16]+'.so')
    so.parent.mkdir(exist_ok=True,parents=True)
    if not so.exists():
        with tempfile.TemporaryDirectory(dir=so.parent) as temp:
            dest=Path(temp)/so.name
            subprocess.run(['cc','-std=c99','-O3','-ffast-math','-shared','-fPIC',str(p),'-o',str(dest),'-lm'],check=True)
            dest.replace(so)
    f=ctypes.CDLL(str(so.resolve())).perform
    f.argtypes=[ctypes.c_int]*2+[ctypes.c_void_p]*7;f.restype=None
    return f
def perform(dur,events,tension=None):
    """Run the contact model. Each sorted row is [start sample, wire (bass=0),
    fret, mode, partial, position (m), release depth (m), speed (m/s),
    stiffness (N/m), unload samples, mute sample, pre-mute sample,
    speaking length (m), body impulse peak (N)].
    """
    if not math.isfinite(dur) or not 1 <= dur*FS <= 2**30:
        raise ValueError('duration outside simulation clock')
    n=round(dur*FS)
    ev=np.ascontiguousarray(events,dtype='float64')
    if ev.ndim != 2 or ev.shape[1]!=14 or not np.isfinite(ev).all():
        raise ValueError('expected finite (events,14) command matrix')
    if np.any(np.diff(ev[:,0]) < 0) or np.any((ev[:,0]<0)|(ev[:,0]>=n)):
        raise ValueError('events out of order or outside take')
    for col,lower,upper in [(0,0,n-1),(1,0,5),(2,0,36),(3,0,3),(4,1,42),
                            (9,1,48000),(10,0,2**31-1),(11,0,2**31-1)]:
        x=ev[:,col]
        if np.any((x<lower)|(x>upper)|(x!=np.floor(x))):
            raise ValueError(f'invalid integer in command column {col}')
    if np.any(ev[:,5:9]<=0) or np.any(ev[:,5]>=ev[:,12]) or np.any(ev[:,13]<0):
        raise ValueError('invalid contact geometry or excitation')
    if tension is not None:
        tension=np.asarray(tension,dtype=float)
        if tension.shape!=(6,) or not np.isfinite(tension).all() or np.any(tension<=0):
            raise ValueError('six positive finite tensions required')
    cfg,body=mechanical(tension)
    a=np.zeros((n,2),'f');vis=np.zeros(((n+799)//800,6,44),'f')
    meas=np.zeros((len(ev),6),'f');loads=np.zeros(((n+9)//10,6),'f')
    compile_kernel()(n,len(ev),*[x.ctypes.data for x in (ev,cfg,body,a,vis,meas,loads)])
    if not np.isfinite(a).all():raise FloatingPointError("unstable motion")
    return a,vis,meas,loads
def arrange(score,bars=None):
    rng=np.random.default_rng(14517)
    beat=60/score['bpm']; start=.40
    seq=[];rows=[]
    prev=[0]*6
    for ti,ng in itertools.groupby(score['notes'],key=lambda x:x['t']):
        g=list(ng)
        if bars and g[0]['bar']>bars:break
        base=ti*beat+start
        is_x=any(x['f']==-1 for x in g)
        spread=any(x.get('sweep') for x in g)
        mode='slap' if is_x else 'brush' if (spread or (len(g)>=5 and not any(x['harm'] for x in g))) else 'together' if len(g)>1 else 'single'
        hand=1 if ti*4%2==0 else -1
        if spread:hand=-1
        accent=(1.08 if ti%2==0 else 1.0 if ti%1==0 else .92 if ti%1==.5 else .82)
        accent*=1+.036*math.sin(ti*.262)
        if any(x.get('accent') for x in g):accent*=1.15
        top=min(x['s'] for x in g)
        swing=.0013*math.sin(ti*1.5)+rng.uniform(-.001,.001)
        for jj,n in enumerate(g):
            s=6-n['s'];kind=n['kind']
            harm=n['harm'];dead=n['f']<0
            h=n.get('partial',1)
            fr=0 if kind=='natural_harmonic' else prev[s] if dead else n['f']
            prev[s]=fr
            length=L[s]*2**(-fr/12)
            dt=(s-2.5)*.0048*hand if mode=='brush' else rng.uniform(-.0007,.0007)
            if kind=='tap_harmonic':dt=(s-2.5)*.00055
            t=base+dt+swing
            power=accent*(.77 if len(g)>=5 else .90 if len(g)>=3 else 1.)*(1.12 if n['s']==top else .97)
            if s<=1:power*=.83
            if s==2:power*=.87
            if kind=='natural_harmonic' or kind=='tap_harmonic':power*=1.8
            if kind in ['hammer','slide','shift_slide']:power*=.60
            power*=rng.uniform(.927,1.065)
            mode_id=2 if kind=='body_hit' else 1 if dead else 3 if kind in ('slide','shift_slide') else 0
            pos=.085-.004*(s-2)+.023*math.sin(ti*.33)+rng.uniform(-.006,.006)
            if kind=='tap_harmonic':pos=length*.42
            if dead:pos=.137+.009*s
            edge=(.00082 if dead else .00117)*power
            speed=(.78 if harm else .43)+.112*power
            kp=2000 if not dead else 3600
            fall=(6 if s<3 else 4) if not dead else 2
            end=t+beat*n['dur']+(.26 if s<3 else .175)
            if harm:end+=.18
            if dead:end=t+.059
            if ti>score['beats']-1:end=t+2.15
            if ti+1.25>=score['beats'] and not dead:end=t+2.15
            row=[t-.008,s,fr,mode_id,h,pos,edge,speed,kp,fall,end,10000.,length,
                 (6.8 if kind=='body_hit' else 3.6 if kind=='nail' else 2.5) if dead and jj==0 else 0.]
            event={**n,'t':round(t,7),'end':end,'x':pos,'stop':fr,'gesture':mode,'beat':ti}
            rows.append((row,event))
    rows.sort(key=lambda x:x[0][0])
    last={}
    for j,(r,e) in enumerate(rows):
        s=r[1]
        if s in last:
            prevrow,p=rows[last[s]]
            p['end']=min(p['end'],r[0]-.002)
            if prevrow[2]!=r[2] and r[3]!=3:prevrow[11]=r[0]-.016
        last[s]=j
    for row,_ in rows:
        for k in [0,10,11]:row[k]=round(FS*row[k])
    return np.array([x[0] for x in rows],float),[x[1] for x in rows],round((start+(2*bars if bars else score['beats'])*beat+2.4)*30)/30
def tune():
    T=TENSIONS.copy()
    target=440*2.**((np.array([38,45,50,55,57,62])-69)/12)
    for it in range(4):
        obs=[]
        for s in range(6):
            r=[0,s,0,0,1,.110,.00115,.555,1850,7,100000,999999,L[s],0.]
            a,v,m,_=perform(1.25,[r],T)
            u=a[2700:57100,0].astype(float)
            sp=np.abs(np.fft.rfft(u*np.hanning(len(u)),n=262144))
            p=round(target[s]*262144/FS)
            k=np.argmax(sp[p-23:p+24])+p-23
            A,B,C=np.log(sp[k-1:k+2])
            obs.append((k+.5*(A-C)/(A+C-2*B))*FS/262144)
        err=1200*np.log2(obs/target)
        print('T, f0 and cents',T, np.round(obs,3),np.round(err,2),flush=True)
        if max(abs(err))<.5:break
        T*=np.clip((target/np.array(obs))**2,.93,1.07)
    return T
if __name__=='__main__':tune()
