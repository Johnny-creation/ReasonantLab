"""Suspended open steel bar driven by a spring-held spherical beater.
The force input is computed with the relative displacement of the moving
tip and resonator. Microphone radiation uses a causal retarded dipole sum.
"""
import ctypes as ct
from functools import lru_cache
from pathlib import Path
import hashlib,platform,tempfile,subprocess
import numpy as np
from scipy.interpolate import CubicSpline
from .triangle import _geometry, BEATER_RADIUS, BEATER_MASS, POISSON
RATE=2400
FS=48000
KEYS=('grip_travel_m','arc_fraction','out_of_plane_rad','pinch_N','pinch_arc','finger_impedance_Ns_m')

@lru_cache(maxsize=1)
def library():
    f=Path(__file__).with_name('ringing.c')
    tag=hashlib.sha256(f.read_bytes()+platform.platform().encode()).hexdigest()[:20]
    cache=Path.home()/'.cache/resonantlab/native'
    cache.mkdir(parents=True,exist_ok=True)
    so=cache/('ring_'+tag+'.so')
    if not so.is_file():
        with tempfile.TemporaryDirectory(dir=cache) as d:
            tmp=Path(d)/'lib.so'
            subprocess.run(['cc','-std=c99','-fPIC','-O3','-shared',str(f),'-lm','-o',str(tmp)],check=True)
            tmp.replace(so)
    lib=ct.CDLL(str(so))
    lib.ring_bytes.restype=ct.c_size_t
    lib.ring_block.argtypes=[ct.c_void_p]+[ct.c_int]*5+[ct.c_void_p]*9
    lib.ring_block.restype=ct.c_int
    return lib

@lru_cache(maxsize=10)
def modes(length,elements,diameter,young,density,cord,loss):
    nodes,omega,P=_geometry(length,elements,diameter,young,density)
    # Linearisation about the pre-tensioned equilibrium. The top strap's
    # attachment has two compliant transverse directions and a stiffer loop.
    k=np.diag(omega**2)
    # The hook stays at the same material station under mesh refinement.
    fillet=.085*length
    straight=.84*length-np.sqrt(3.)*fillet
    side=length-2*np.sqrt(3.)*fillet
    arc=2*np.pi*fillet/3
    apex=(straight+1.5*arc+side)/(2*straight+side+2*arc)
    hook=CubicSpline(np.linspace(0.,1.,len(P)),P)(apex)
    mass=np.linalg.norm(np.diff(nodes,axis=0),axis=1).sum()*density*np.pi*diameter**2/4
    kh=mass*9.80665/.055
    k+=cord*hook.T@np.diag([kh,kh,8000.])@hook
    k[:6,:6]+=cord*(9.80665/(length*.63))*np.eye(6)
    val,T=np.linalg.eigh(k)
    W=np.sqrt(np.maximum(0.,val))
    shape=P@T
    decay=loss*(.86+2.5e-9*W**2)+cord*.029*np.sum((hook@T)**2,axis=0)
    decay[:6]+=2.*cord
    return nodes,W,shape,decay

def radiation(nodes,P,diameter,mic):
    """Sheet of transverse dipoles, each segment with its own propagation delay.

    Compact cross-section approximation. Effective force on air uses displaced
    air and cylindrical added mass. Pressure is proportional to
    n.(F/r^2 + dF/dt/(cr)) evaluated at retarded time. No empirical mode gain.
    """
    edge=np.diff(nodes,axis=0);ds=np.linalg.norm(edge,axis=1)
    t=edge/ds[:,None]
    vec=mic-(nodes[1:]+nodes[:-1])*.5
    distance=np.linalg.norm(vec,axis=1)
    if distance.min()<diameter or distance.max()>6.9:raise ValueError('mic outside radiation domain')
    look=vec/distance[:,None]
    look-=t*np.sum(t*look,axis=1)[:,None]
    weight=np.einsum('ki,kij->kj',look,(P[1:]+P[:-1])*.5)
    weight*=((2*1.204*np.pi*(diameter/2)**2*ds)/(4*np.pi))[:,None]
    taps=distance*FS/343.
    base=np.floor(taps).astype(int)
    lo=int(base.min());hi=int(base.max())+2
    H=np.zeros((hi-lo+1,P.shape[2]))
    for d,z in [(0,1-(taps-base)),(1,taps-base)]:
        amp=weight*z[:,None]
        np.add.at(H,base+d-lo,amp*(distance**-2+FS/(343.*distance))[:,None])
        np.add.at(H,base+d+1-lo,-amp*(FS/(343.*distance))[:,None])
    return lo,hi,H

class Suspended:
    def __init__(self,*,length=.18,diameter=.010,young=200e9,density=7850.,
                 elements=192,cord=1.,loss=1.,mic=(.13,.64,.19),substeps=12):
        if not (isinstance(elements,int) and 32<=elements<=512 and isinstance(substeps,int)
                and 8<=substeps<=64 and .14<=length<=.24 and .007<=diameter<=.0115
                and 1.e11<=young<=2.5e11 and 6000<=density<=8700 and 0<=cord<=4 and .1<=loss<=20):
            raise ValueError('outside validated mechanical domain')
        mic=np.asarray(mic,dtype=float)
        if mic.shape!=(3,) or not np.isfinite(mic).all():raise ValueError('invalid mic')
        self.nodes,self.omega,self.phi,decay=modes(length,elements,diameter,young,density,cord,loss)
        self.substeps=substeps
        self.diameter=diameter
        self.elements=elements
        self.shape=CubicSpline(np.linspace(0.,1.,len(self.phi)),self.phi)
        self.curve=CubicSpline(np.linspace(0.,1.,len(self.nodes)),self.nodes)
        dt=1/(FS*substeps)
        f=self.omega
        s=dt*np.sinc(f*dt/np.pi)
        self.coef=np.ascontiguousarray([np.cos(f*dt),s,s*f*f,np.exp(-2*dt*decay),f*f])
        self.lo,self.hi,self.H=radiation(self.nodes,self.phi,diameter,mic)
        r=1/(1/BEATER_RADIUS+2/diameter)
        e=1/((1-POISSON**2)*(1/young+1/200e9))
        self.params=np.array([4*e*np.sqrt(r)/3,BEATER_MASS,1550.,4.2,.024])
        self.lib=library()
        self.reset()
    def reset(self):
        self.state=ct.create_string_buffer(self.lib.ring_bytes())
    def project(self,u):
        idx=u*self.elements
        i=np.minimum(idx.astype(int),self.elements-1)
        return i,self.shape(u)
    def advance(self,ctrl):
        u=np.ascontiguousarray(ctrl,dtype=np.float64)
        if u.ndim!=2 or u.shape[1]!=6 or not 2<=len(u)<=600001 or not np.isfinite(u).all():
            raise ValueError('expected finite trajectory with six coordinates')
        if np.any(u<[-.06,0,-np.pi,0,0,0]) or np.any(u>[.05,1,np.pi,12,1,40]) or np.max(abs(np.diff(u[:,0])))*RATE>6.:
            raise ValueError('outside beater domain')
        n=len(u)-1;m=len(self.omega)
        i,P=self.project(u[:-1,1])
        v=self.curve(u[:-1,1],1)
        v/=np.linalg.norm(v,axis=1,keepdims=True)
        direction=np.column_stack([-v[:,2]*np.cos(u[:-1,2]),np.sin(u[:-1,2]),v[:,0]*np.cos(u[:-1,2])])
        h=np.ascontiguousarray(np.einsum('ni,nim->nm',direction,P))
        _,b=self.project(u[:-1,4]);b=np.ascontiguousarray(b)
        samples=np.zeros(n*20);trace=np.zeros((n,10));vibration=np.empty((n,m))
        args=[self.coef,h,b,u,self.H,self.params,samples,trace,vibration]
        rc=self.lib.ring_block(self.state,n,m,self.substeps,self.lo,self.hi,*[x.ctypes.data for x in args])
        if rc or not np.isfinite(samples).all():
            self.reset()
            raise FloatingPointError(f'triangle outside numerical domain {rc}')
        return dict(audio=samples,reaction=-trace[:,0],vibration=vibration,
                    grip_reaction=-trace[:,1],peak_n=trace[:,2],indentation_m=trace[:,3],
                    rebound_m_s=trace[:,4],finger_loss_j=trace[:,5],tip_m=trace[:,6],
                    tip_speed=trace[:,7],energy_j=trace[:,8],contact_velocity=trace[:,9])
def controls(kind='triangle'):return list(KEYS)
def create(kind='triangle',**kwargs):
    if kind!='triangle':raise KeyError(kind)
    return Suspended(**kwargs)

def drive(seconds=2.,hits=((.08,.17,1.),),pinch_at=None,*,yaw=.643501109,grip=.44):
    """Move the strike guide while retracted. Hit triples are (time, arc, travel scale)."""
    t=np.arange(round(seconds*RATE)+1)/RATE
    c=np.zeros((len(t),6));c[:,2]=yaw;c[:,4]=grip;c[:,5]=15.
    if hits:c[:,1]=hits[0][1]
    prev=None
    for when,arc,scale in hits:
        if prev is not None:
            old,start=prev
            span=when-start
            if span<=.08:raise ValueError('insufficient time to clear and move the guide')
            q=np.clip((t-start-.070)/(span-.080),0.,1.)
            c[:,1]+=(arc-old)*q*q*(3.-2.*q)
        prev=arc,when
        u=(t-when)/.039
        c[:,0]+=.027*scale*np.sin(np.pi*np.clip(u,0,1))**2
    if pinch_at is not None:
        c[:,3]=5.*np.clip((t-pinch_at)/.012,0,1)
    return c

def example(kind='triangle',seconds=2.):
    return drive(seconds,[(.03+seconds*k,power[0],power[1]) for k,power in
                   zip((.03,.245,.53),[(.15,.90),(.48,1.),(.84,1.07)])
                   if k==.03 or seconds>=.4],seconds*.85)

