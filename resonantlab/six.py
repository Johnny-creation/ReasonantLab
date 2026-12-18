"""Six speaking lengths, one mobile bridge, radiating orthotropic top and air.
Forward model operates in metres, newtons and seconds. No WAV or pitch input.
"""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import ctypes as ct
import hashlib, os, subprocess, sys
import numpy as np
from scipy.linalg import eigh

FS=48000
NAMES=('E2','A2','D3','G3','B3','E4')
L=np.sqrt((.648**2-.009**2)+((np.arange(6)-2.5)*.0036)**2)
D=np.array([1.346,1.067,.813,.610,.406,.305])*1e-3
# Effective line densities of wound strings, solid density for the plain pair.
MU=np.r_[.00973,.00654,.00370,.00208,7850*np.pi*D[4:]**2/4]
EI=200.e9*np.pi/64*(np.r_[.485,.450,.406,.355,.406,.305]*1.e-3)**4

@dataclass(frozen=True)
class Setup:
    tension:tuple=(111.,133.,134.,134.,103.,104.)
    loss:tuple=(.64,.62,.60,.60,.55,.55)
    treble:tuple=(.16,)*6
    modes:int=42
    order:int=10
    top_loss:float=.034
    mass:float=2.10
    flex:float=1.
    volume:float=.014119062
    # Optional dissipation on unplayed strings for the muting control.
    mute:tuple=(0.,)*6
    spatial:bool=False
    radiation_db:tuple=(0.,)*12
    # Set to zero for support isolation of a subset of strings.
    connected:tuple=(1.,)*6

@lru_cache(maxsize=8)
def build(cfg):
    n=cfg.modes; o=cfg.order
    if not 8<=n<=96 or not 3<=o<=18:raise ValueError('mode truncation')
    for a in [cfg.tension,cfg.loss,cfg.treble,cfg.mute,cfg.connected]:
        if len(a)!=6 or not np.isfinite(a).all() or min(a)<0:raise ValueError('invalid six-string parameters')
    if min(cfg.tension)<10 or max(cfg.tension)>250 or min(cfg.mass,cfg.flex,cfg.top_loss,cfg.volume)<=0:
        raise ValueError('invalid plate or tension')
    x,y=.450,.315
    i,j=np.mgrid[1:o+1,1:o+1].reshape(2,-1)
    a,b=i*np.pi/x,j*np.pi/y
    nt=6*n+o*o+1; top=slice(6*n,-1)
    M=np.zeros((nt,nt));K=M.copy();C=np.zeros(nt)
    mp=cfg.mass*x*y/4
    kp=cfg.flex*x*y/4*(140*a**4+90*a*a*b*b+58*b**4)
    M[top,top]=np.diag(np.full(o*o,mp));K[top,top]=np.diag(kp)
    C[top]=cfg.top_loss*np.sqrt(kp*mp)
    foot=np.zeros((6,nt))
    harmonic=np.arange(1,n+1)
    for s,(mu,length,T) in enumerate(zip(MU,L,cfg.tension)):
        # Local saddle contacts use translated finite footprints on the SAME top.
        yy=y*.5+(.027-s*.0108)
        foot[s,top]=cfg.connected[s]*np.sin(.184*a)*np.sin(yy*b)*np.sinc(a*.025/(2*np.pi))*np.sinc(b*.065/(2*np.pi))
        H=foot[s]
        k=harmonic*np.pi/length
        sl=slice(s*n,(s+1)*n)
        M[sl,sl]=np.eye(n)*(mu*length/2)
        stiff=(T*k*k+EI[s]*k**4)*length/2
        K[sl,sl]=np.diag(stiff)
        M[sl,top]=mu*np.outer(1/k,H[top])
        M[top,sl]=M[sl,top].T
        M[top,top]+=mu*length/3*np.outer(H[top],H[top])
        K[top,top]+=T/length*np.outer(H[top],H[top])
        freq2=stiff/(mu*length/2)
        C[sl]=mu*length*(cfg.loss[s]+cfg.treble[s]*freq2/(2*np.pi*1000)**2+cfg.mute[s])
    vent=np.pi*.0495**2
    A=np.zeros(nt); A[top]=(1.-(-1.)**i)*(1.-(-1.)**j)/(a*b); A[-1]=vent
    M[-1,-1]=1.204*vent*(.0029+1.7*.0495)
    K+=1.204*343.**2/cfg.volume*np.outer(A,A)
    C[-1]=.13*np.sqrt(M[-1,-1]*K[-1,-1])
    w2,U=eigh(K,M,check_finite=False,driver='gvd')
    if not (w2>0).all():raise RuntimeError('non-positive energy')
    live=w2<(2*np.pi*19800.)**2
    U=U[:,live]; w2=w2[live]; rate=.5*(C@(U*U))
    wd=np.sqrt(w2-rate**2)
    decay=np.exp(-rate/FS); co=decay*np.cos(wd/FS); si=decay*np.sin(wd/FS)/wd
    coef=np.array([co+rate*si,si,-w2*si,co-rate*si,(1.-co-rate*si)/w2,si])
    # Low order near-field microphone approximation. Aperture and plate volume
    # velocities contribute with opposite signs for inward motion of the top.
    R=A.copy()
    # Off-axis radiation from the top, integrated against smooth 1/r weights.
    xx,yy=np.mgrid[.5:32:1,.5:32:1].reshape(2,-1)/32.
    weight=1./np.sqrt(.38**2+(xx*x-.315)**2+(yy*y-.065)**2)
    R[top]=(np.sin(np.outer(a,x*xx))*np.sin(np.outer(b,y*yy)))@weight*(x*y/len(xx))
    R[-1]=vent/np.sqrt(.38**2+(.315-.316)**2+(.065-.1575)**2)
    response=R@U
    if cfg.spatial:
        # Modal radiation efficiency. Integrate a baffled surface at each
        # eigenfrequency and retain signed magnitude (no time-of-flight).
        phi=(np.sin(np.outer(a,x*xx))*np.sin(np.outer(b,y*yy)))
        surface=U[top].T@phi
        k=np.sqrt(w2)/343.
        delay=np.exp(-1j*np.outer(k,1./weight))
        field=(surface*weight*delay).sum(axis=1)*x*y/len(xx)
        field+=U[-1]*R[-1]*np.exp(-1j*k*vent/R[-1])
        response=np.copysign(abs(field),response)
    db=np.interp(np.log2(np.sqrt(w2)/(2*np.pi)),np.linspace(np.log2(80.),np.log2(7600.),12),cfg.radiation_db)
    return U,foot,coef,1.204/(4*np.pi)*response*10.**(db/20.),w2,rate

@lru_cache(None)
def core():
    src=Path(__file__).with_name('six_core.c')
    cache=Path(os.environ.get('RESONANTLAB_CACHE',str(Path.cwd()/'.cache'/'resonantlab')))
    cache.mkdir(parents=True,exist_ok=True)
    so=cache/('modes_'+hashlib.sha256(src.read_bytes()).hexdigest()[:14]+'.so')
    if not so.exists():
        tmp=so.with_suffix('.'+str(os.getpid())+'.so')
        subprocess.run([os.environ.get('CC','cc'),'-std=c99','-O3','-ffp-contract=fast','-fPIC','-shared',str(src),'-o',str(tmp),'-lm'],check=True)
        tmp.replace(so)
    fun=ct.CDLL(str(so.resolve())).advance
    P=ct.c_void_p;I=ct.c_int
    fun.argtypes=[I,I,P,P,P,ct.c_double,ct.c_double,I,P,P]
    fun.restype=None
    return fun

def point(cfg,foot,s,position):
    v=(1-position)*foot[s].copy()
    k=np.arange(1,cfg.modes+1)*np.pi
    v[s*cfg.modes:(s+1)*cfg.modes]=np.sin(k*position)*np.sinc(k*.0015/(2*np.pi*L[s]))
    return v

class Duplex:
    """One persistent acoustic state. Reuse start() to pick another string."""
    def __init__(self,string='E2',position=.22,cfg=Setup(),edge=.00125,kp=4200.,fall=5.):
        self.cfg=cfg
        self.U,self.foot,self.coef,self.R,self.w2,self.rate=build(cfg)
        self.n=len(self.R);self.state=np.zeros((2,self.n))
        self.meta=np.zeros(6);self._out=[];self.advance=core()
        self.start(string,position,edge,kp,fall)
    def start(self,string,position=.22,edge=.00125,kp=4200.,fall=5.):
        if not .02<=position<=.98 or not 0<kp<=9500 or not 0.<edge<=.005 or not 1<=fall<=80:raise ValueError('pick settings')
        self.s=NAMES.index(string);self.position=position
        vec=point(self.cfg,self.foot,self.s,position)@self.U
        coef=self.coef.copy();coef[4:]*=vec
        self.c=np.ascontiguousarray(np.vstack((coef,vec,self.R)))
        self.pl=np.array([kp,edge,.13,fall],dtype=np.float64)
        self.meta[:2]=self.state@vec; self.meta[2:]=0.
        self._pc=self.c.ctypes.data;self._pst=self.state.ctypes.data;self._pm=self.meta.ctypes.data;self._pp=self.pl.ctypes.data
    @property
    def y(self):return float(self.meta[0])
    @property
    def v(self):return float(self.meta[1])
    @property
    def force(self):return float(self.meta[4])
    @property
    def released(self):return bool(self.meta[2]>=1.)
    def block(self,count,z=0.,v=0.,enabled=False):
        if count<=0 or count>FS*60:raise ValueError('block length')
        buf=np.empty((count,3))
        self.advance(self.n,count,self._pst,self._pc,self._pm,z,v,int(enabled),self._pp,buf.ctypes.data)
        self._out.append(buf)
        return float(self.meta[3])
    def step(self,z,v,enabled=True):
        return self.block(10,z,v,enabled)
    def audio(self):
        return np.concatenate(self._out)[:,0]
    def ring(self,seconds):
        if round(seconds*FS)>0:self.block(round(seconds*FS))
    def energy(self):
        return .5*float(self.state[1]@self.state[1]+self.w2@np.square(self.state[0]))
    def energies(self):
        """String energy in each relative (sine) basis, excluding moving feet."""
        n=self.cfg.modes
        q,v=(self.state@self.U[:6*n].T).reshape(2,6,n)
        k=np.arange(1,n+1)*np.pi/L[:,None]
        stiffness=np.array(self.cfg.tension)[:,None]*k**2+EI[:,None]*k**4
        return L*.25*np.sum(MU[:,None]*v*v+stiffness*q*q,axis=1)
