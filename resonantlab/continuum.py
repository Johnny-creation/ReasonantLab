"""Streaming, action-only guitar. Positions mm in the original Dex frame.
x from saddle toward nut, y towards bass, z out of soundboard. SI responses.
No score, note number, prerecorded sound or articulation switch in the kernel.
"""
from pathlib import Path
from dataclasses import dataclass
from functools import lru_cache
import ctypes as ct
import hashlib, subprocess, tempfile, sys, platform
import numpy as np
from .six import MU, EI, D
from .recital import TENSIONS

RATE, FS, TOOLS, WIDTH = 2400, 48000, 16, 150
SCALE = 647.909716
# Safe numerical working envelope for the shipped line densities and grid.
LIMIT = np.array([290.,270.,235.,187.,201.,123.])
FIELDS = ('tension','length_change','fret','fret_force','torque','knob',
          'nut_slip','tail_tension','broken','wire_energy','bridge','contact',
          'fret_impulse','wood_force','released_energy','peak_load','neighbor_force',
          'stick_seconds','slip_seconds','twist_norm')

def config(tension=TENSIONS, breaking=LIMIT, raised=()):
    """Fret crown deviations in mm from the nominal 4.94 mm elevation."""
    T=np.broadcast_to(tension,(6,))
    B=np.broadcast_to(breaking,(6,))
    if not np.all((T>=0)&(T<B)&(B<=LIMIT)):
        raise ValueError('outside wire working envelope')
    core=np.array([.485,.450,.406,.355,.406,.305])*.001
    c=np.zeros((6,26))
    c[:,:6]=np.column_stack((MU,D,EI,200.e9*np.pi*core**2/4,T,B))
    for j,f,h in raised:
        if j not in range(6) or f not in range(1,21) or not -2<=h<=2.:
            raise ValueError('expected string 0..5, fret 1..20 and height in mm')
        c[j,5+f]=.001*h
    return c

@lru_cache(maxsize=3)
def library(variant='steel_guitar'):
    flags={'steel_guitar':[], 'electric_guitar':['-DRL_SOLID'], 'classical_guitar':['-DRL_NYLON']}[variant]
    root=Path(__file__).parent.resolve()
    src=root/'continuum.c'
    tag=hashlib.sha256((sys.platform+platform.machine()).encode())
    tag.update(variant.encode())
    if variant=='electric_guitar':
        for f in ('pickup.h','solid_body.h'):tag.update((root/f).read_bytes())
    for f in [src,root/'peg.h',root/'spatial_body.h',root/'flexible_pick.h']:
        tag.update(f.read_bytes())
    build=Path.home()/'.cache'/'resonantlab'/'native'
    build.mkdir(parents=True,exist_ok=True)
    path=build/('continuum_'+tag.hexdigest()[:20]+'.so')
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=build) as d:
            tmp=Path(d)/'lib.so'
            subprocess.run(['cc','-O3','-std=c99','-ffp-contract=fast','-fPIC','-shared',*flags,str(src),
                            '-o',str(tmp),'-lm'],check=True)
            tmp.replace(path)
    lib=ct.CDLL(str(path))
    p=ct.c_void_p
    lib.guitar_bytes.restype=ct.c_size_t
    lib.guitar_init.argtypes=[p,p]
    lib.guitar_init.restype=None
    lib.guitar_helix.argtypes=[p,ct.c_int]
    lib.guitar_helix.restype=None
    lib.guitar_texture.argtypes=[p,ct.c_double]
    lib.guitar_texture.restype=None
    lib.guitar_forces.argtypes=[p,p]
    lib.guitar_forces.restype=None
    lib.guitar_pick.argtypes=[p,p]
    lib.guitar_pick.restype=None
    lib.guitar_run.argtypes=[p,ct.c_int,p,p,p,p,p,ct.c_int,p,p]
    lib.guitar_run.restype=ct.c_int
    if variant=='electric_guitar':
        lib.guitar_circuit.argtypes=[p,p,p]
        lib.guitar_circuit.restype=None
    return lib

@dataclass
class Response:
    audio:np.ndarray
    trace:np.ndarray
    force:np.ndarray
    xyz:np.ndarray
    body:np.ndarray
    tap:np.ndarray
    pick:np.ndarray|None=None
    tool_normal_N:np.ndarray|None=None
    def __getitem__(self,field):
        return self.trace[:,:,FIELDS.index(field)]

def empty(seconds):
    return np.zeros((1+int(round(seconds*RATE)),WIDTH))

def pads(control):
    return control[:,:144].reshape(-1,TOOLS,9)

@dataclass(frozen=True)
class Cantilever:
    """Equivalent moving mass and first bending compliance of a clamped blade."""
    length_m:float=.016
    width_m:float=.010
    thickness_m:float=.00080
    young_pa:float=2.1e9
    density:float=1150.
    damping_ratio:float=.11
    grip_N_m:float=24000.

    def coefficients(self):
        L,b,h,E,rho,z,k=(self.length_m,self.width_m,self.thickness_m,
                        self.young_pa,self.density,self.damping_ratio,self.grip_N_m)
        if not (.008<=L<=.032 and .004<=b<=.02 and .0004<=h<=.002 and
                 3e8<=E<=8e9 and 700<=rho<=3000 and 0<=z<=.4 and 100<=k<=50000):
            raise ValueError('blade outside calibrated numerical domain')
        m=.236*rho*b*h*L
        # Rigidity about the two centroidal axes and axial holder compliance.
        stiff=np.array([E*h*b**3/(4*L**3),E*b*h**3/(4*L**3),E*b*h/L])
        stiff=1./(1./stiff+1./k)
        if np.sqrt((stiff.max()+11400.)/m)/96000>.85:
            raise ValueError('blade too light for contact time step')
        return np.r_[m,stiff,2*z*np.sqrt(m*stiff),L]


class Guitar:
    def __init__(self,*,helix=0,pick=None,tool_contacts=False,**kwargs):
        self.tool_contacts=bool(tool_contacts)
        self.pick_cfg=None if pick is None else pick.coefficients()
        if helix not in (-1,0,1): raise ValueError('expected winding handedness -1, 0 or 1')
        self.helix=int(helix)
        self.cfg=config(**kwargs)
        self.lib=library()
        self.mem=ct.create_string_buffer(self.lib.guitar_bytes())
        self.reset()
    def reset(self):
        self.lib.guitar_init(self.mem,self.cfg.ctypes.data)
        self.lib.guitar_helix(self.mem,self.helix)
        if self.pick_cfg is not None:
            self.lib.guitar_pick(self.mem,self.pick_cfg.ctypes.data)
        self.elapsed=0
    def advance(self,ctrl,stride=40,*,roll=None):
        """One endpoint is shared with the next call. Returns raw pressure
        proxy at 48 kHz, force and diagnostics at 2.4 kHz, XYZ in mm."""
        c=np.ascontiguousarray(ctrl,dtype=np.float64)
        if c.ndim!=2 or c.shape[1]!=WIDTH or not 2<=len(c)<=600001 or not np.isfinite(c).all():
            raise ValueError('invalid control knots')
        if not isinstance(stride,int) or not 1<=stride<=600000:raise ValueError('stride')
        p=pads(c)
        if (np.any(np.abs(p[:,:,:3])>2000) or np.any(np.abs(c[:,144:])>150) or
            np.any(p[:,:,3:]<0) or np.any(p[:,:,3:]>[65,90,2.,80000,8.,5]) or
            np.any((p[:,:,3]>0)&(p[:,:,6]<10)) or np.any(p[:,:,8]%1!=0)):
            raise ValueError('tool geometry, material or knob out of range')
        n=len(c)-1
        flex=None
        args=(None,None)
        if self.pick_cfg is not None:
            angle=np.zeros(n+1) if roll is None else np.ascontiguousarray(roll,dtype=float)
            if (not np.all(p[:,0,3]>0) or np.max(p[:,0,6])>11400 or np.max(p[:,0,7])>.75
                or angle.shape!=(n+1,) or not np.isfinite(angle).all()
                or np.max(abs(np.diff(angle)))*RATE>60.
                or np.max(abs(np.diff(p[:,0,:3],axis=0)))*2.4>4.):
                raise ValueError('blade requires one continuous bounded tool in slot 0')
            flex=np.zeros((n,12))
            args=(angle.ctypes.data,flex.ctypes.data)
        elif roll is not None:
            raise ValueError('roll requires a compliant pick')
        out=np.zeros((n,6*len(FIELDS)+2))
        forces=np.zeros((n,16,3))
        states=np.zeros(((n+stride-1)//stride,6,49,3),'f')
        pcm=np.empty(n*20,'f')
        detail=None
        if self.tool_contacts:
            detail=np.zeros((n,TOOLS,6))
            self.lib.guitar_forces(self.mem,detail.ctypes.data)
        err=self.lib.guitar_run(self.mem,n,*[x.ctypes.data for x in (c,pcm,out,forces,states)],stride,*args)
        if err or not np.isfinite(pcm).all() or not np.isfinite(out).all():
            tick=self.elapsed+err
            self.reset()
            raise FloatingPointError(f'guitar outside numerical envelope at tick {tick}')
        self.elapsed+=n
        return Response(pcm,out[:,:-2].reshape(n,6,len(FIELDS)),forces,states,out[:,-2],out[:,-1],flex,detail)

def dex_inputs(a,knobs=None):
    """Use existing ten fingertip trajectories. No reading of gesture codes.
    The left thumb is behind the neck, outside the speaking span."""
    from .dexkin import RAD
    if a.ndim!=4 or a.shape[1:]!=(2,5,5):raise ValueError('expected Dex frames')
    c=empty((len(a)-1)/RATE)
    p=pads(c)
    for i in range(1,10):
        h,d=divmod(i,5); tip=a[:,h,d]
        p[:,i,:3]=tip[:,:3]
        p[:,i,3]=RAD[d]
        p[:,i,4]=np.abs(tip[:,3])*.5
        p[:,i,1]+=(1 if h else -1)*tip[:,3]*.5
        p[:,i,5:]=(.68,4600.,.48,5) if h else (.86,5300.,.57,0)
    # Dex supplies unloaded targets, some below the wooden fingerboard.
    # Model a soft travel stop on the fretting carriage before contact.
    # The same setting is applied to every frame irrespective of score.
    left=p[:,1:5]
    over=left[:,:,2]-left[:,:,3]-4.37
    left[:,:,2]=left[:,:,3]+4.37+.5*(over+np.sqrt(over*over+.085))
    # The contact patch is 2 mm toward the nut from the last-link
    # centre, with a 4 mm flattened strip between hemispherical ends.
    left[:,:,4]+=2.
    left[:,:,0]+=2.
    if knobs is not None:c[:,144:]=knobs
    return c
