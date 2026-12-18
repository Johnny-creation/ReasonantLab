"""Seventeen symmetric free reeds and vented standing pipes on one windchest."""
import ctypes as ct
from dataclasses import dataclass
from functools import lru_cache
import hashlib
from pathlib import Path
import platform
import subprocess
import tempfile

import numpy as np

from .reeds import C, RHO, FS, RATE, _pose

COUNT = 17
FIELDS = ('reaction','vibration','chamber_pa','feed_m3_s','sum_m3_s','continuity_m3_s',
          'mechanical_j','balance_error_j')
TRACKS = ('tongue_m','speed_m_s','bore_pa','inlet_m3_s','top_m3_s','coverage')
SELECTED = (6,2,8,10)
E, DENSITY = 105e9, 8600.
THICK, WIDTH = .2, 2.6
Q = 105.
VOLUME = 185.
RESISTANCE = 1.25e6
INERTANCE = RHO*.078/(np.pi*.0058**2)
LEAK = .012
RADIUS, VENT_RADIUS, VENT_WALL = 4.7,2.25,1.65
# Pipe and flexible cantilever lengths in mm. Pipes 6 and 7 are inversions
# of the measured isolated resonances in Cottingham & Dieckman Table 1.
LENGTHS = (381.,353.,321.,302.,274.,237.,237.,216.,199.,182.,167.,154.,141.,129.,119.,104.,92.)
TONGUES = (18.5,17.8,17.,16.5,15.8,14.8634,15.1785,14.2,13.7,13.1,12.5,
           12.0,11.5,10.95,10.6,10.2,9.99)
HOLES = tuple((43 if i<10 else 27)+4*(i%4) for i in range(COUNT))
AZIMUTH = tuple((i+.5)*360/COUNT for i in [0,16,1,15,2,14,3,13,4,12,5,11,6,10,7,9,8])


@dataclass(frozen=True)
class Sheng:
    kind: str='sheng'
    reference: str='https://doi.org/10.1121/1.3167422'


def geometry(kind):
    if kind!='sheng':
        raise ValueError('expected sheng')
    return Sheng()


def controls(kind):
    geometry(kind)
    return ['pressure_pa',*[f'cover_{i+1}' for i in range(COUNT)],'slot_leak_mm2']


def panel(kind):
    geometry(kind)
    return ('自由簧 · 共用气室 · 十七根音管',
            '按住送气，负压为吸气。封闭多个指孔可使相应音管同时起振。',
            2.2,[('口压','Pa',-2200,2200,10,850),
                 *[(f'第{i}管封孔','%',0,100,1,100 if i==6 else 0) for i in SELECTED]])


def motion(kind,params,duration=1.2):
    n = _pose(panel(kind)[3],params,duration)
    u = np.zeros((n,COUNT+2))
    u[:,0] = params[0]
    u[:,SELECTED] = np.asarray(params[1:])*.01
    u[:,-1] = LEAK
    return u


def example(kind,seconds=2.):
    u = motion(kind,[p[-1] for p in panel(kind)[3]],seconds)
    t = np.linspace(0.,1.,len(u))
    u[:,0] *= np.interp(t,[0,.02,.065,.4,.52,.75,.81,1],[0,0,1,1,1.1,1,0,0])
    u[:,2] = np.interp(t,[.26,.27,.69,.7],[0,1,1,0])
    u[:,10] = np.interp(t,[.45,.46,.57,.58],[0,1,1,0])
    u[:,6] = np.interp(t,[.60,.61],[1,0])
    return u


def dimensions(quality=Q,scale=1.,length_scale=1.):
    length = np.array(LENGTHS)*.001*length_scale
    reed = .001*np.array(TONGUES)*scale
    area = reed*WIDTH*.001
    mass = .25*area*THICK*.001*DENSITY
    omega = (1.875104**2)*THICK*.001/reed**2*np.sqrt(E/(12*DENSITY))
    # First Euler-Bernoulli mode approximated at the tip coordinate.
    data = np.empty((COUNT,11))
    data[:,0] = length
    data[:,1] = RADIUS*.001
    data[:,2] = np.asarray(HOLES)*.001
    data[:,3:5] = VENT_RADIUS*.001,VENT_WALL*.001
    data[:,5] = mass
    data[:,6] = mass*omega**2
    data[:,7] = mass*omega/quality
    data[:,8] = .3915*area
    data[:,9] = .46*(WIDTH*.001+.783*reed)
    data[:,10] = np.hypot(1.,length-.24)
    return data


def parameters(kind):
    return dict(kind=kind,controls=controls(kind),reference=geometry(kind).reference,
                source_scope='Isolated frequencies of reeds and pipes 6 and 7 constrain estimated dimensions',
                length_mm=LENGTHS,reed_length_mm=TONGUES,azimuth_deg=AZIMUTH,vent_mm=HOLES,
                pipe_inner_radius_mm=RADIUS,hole_radius_mm=VENT_RADIUS,wall_mm=VENT_WALL,
                tongue_kg_m3=DENSITY,tongue_E_pa=E,tongue_thickness_mm=THICK,tongue_width_mm=WIDTH,
                chamber_cm3=VOLUME,feed_inertance_kg_m4=INERTANCE,feed_resistance_pa_s_m3=RESISTANCE,
                q_factor=Q,discharge_factor=.46,slot_mm2=LEAK,rho_kg_m3=RHO,c_m_s=C)


@lru_cache(maxsize=1)
def _native():
    src = Path(__file__).resolve().with_suffix('.c')
    key = hashlib.sha256(platform.platform().encode()+src.read_bytes()+
                         src.with_name('reeds.c').read_bytes()).hexdigest()[:20]
    path = Path.home()/'.cache'/'resonantlab'/'native'/f'sheng_{key}.so'
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=path.parent) as d:
            name = Path(d)/'solver.so'
            subprocess.run(['cc','-O3','-std=c99','-fPIC','-shared',str(src),
                            '-o',str(name),'-lm'],check=True)
            name.replace(path)
    api = ct.CDLL(str(path))
    p,i = ct.c_void_p,ct.c_int
    api.sheng_size.restype = ct.c_size_t
    api.sheng_init.argtypes = [p,p,p]
    api.sheng_init.restype = i
    api.sheng_run.argtypes = [p,i,p,p,p,p,i,p,i,p]
    api.sheng_run.restype = i
    return api


class FreeReeds:
    def __init__(self,kind,*,feedback=True,oversample=2,quality=Q,reed_scale=1.,
                 length_scale=1.,resistance=RESISTANCE,volume_cm3=VOLUME):
        geometry(kind)
        if (oversample not in (2,4) or not 10<=quality<=300 or
                not .8<=reed_scale<=1.2 or not .85<=length_scale<=1.15 or
                not 1e4<=resistance<=5e6 or not 100<=volume_cm3<=500):
            raise ValueError('acoustic parameters outside working range')
        self.rate = int(FS*oversample)
        self.data = dimensions(quality,reed_scale,length_scale)
        self.config = np.array([self.rate,RHO,C,volume_cm3*1.e-6,resistance,INERTANCE,
                                bool(feedback)],dtype=float)
        self.data.flags.writeable = self.config.flags.writeable = False
        self.api = _native()
        self.state = ct.create_string_buffer(self.api.sheng_size())
        self.reset()

    def reset(self):
        if self.api.sheng_init(self.state,self.config.ctypes.data,self.data.ctypes.data):
            raise ValueError('pipe delays outside working range')

    def advance(self,ctrl):
        return self._run(ctrl,0)

    def observe_pipe(self,ctrl,pipe):
        """Advance with additional solver-rate tip and inlet pressure data."""
        if pipe not in range(1,COUNT+1) or len(ctrl)>2*RATE+1:
            raise ValueError('observe one of 17 pipes for up to two seconds')
        return self._run(ctrl,0,int(pipe))

    def _run(self,ctrl,probe,monitor=0):
        u = np.ascontiguousarray(ctrl,dtype=float)
        if (u.ndim!=2 or u.shape[1]!=COUNT+2 or not 2<=len(u)<=600001 or
                not np.all(np.isfinite(u)) or np.any(abs(u[:,0])>2500) or
                np.any(u[:,1:]<0) or np.any(u[:,1:-1]>1) or np.any(u[:,-1]>.2)):
            raise ValueError('invalid sheng input')
        n = len(u)-1
        pcm = np.empty(n*20)
        trace = np.empty((n,len(FIELDS)))
        voices = np.empty((n,COUNT,len(TRACKS)))
        test = np.empty(n*(self.rate//RATE)) if probe else None
        diag = np.empty((n*(self.rate//RATE),2)) if monitor else None
        err = self.api.sheng_run(self.state,n,u.ctypes.data,pcm.ctypes.data,trace.ctypes.data,
                                 voices.ctypes.data,probe,None if test is None else test.ctypes.data,
                                 monitor,None if diag is None else diag.ctypes.data)
        if err or not all(np.all(np.isfinite(x)) for x in (pcm,trace,voices)):
            self.reset()
            raise FloatingPointError('invalid pressure or reed state')
        if probe:
            return self.rate,test
        r = dict(audio=pcm,**dict(zip(FIELDS,trace.T,strict=True)),
                 **dict(zip(TRACKS,voices.transpose(2,0,1),strict=True)))
        return (r,diag) if monitor else r

    def impedance_impulse(self,pipe,covered=1.,seconds=.4):
        if pipe not in range(1,COUNT+1) or not 1/RATE<=seconds<=2.:
            raise ValueError('pipe or probe duration')
        self.reset()
        u = np.zeros((round(seconds*RATE)+1,COUNT+2))
        u[:,int(pipe)] = covered
        x = self._run(u,int(pipe))
        self.reset()
        return x


def create(kind,**options):
    return FreeReeds(kind,**options)


def apply_pose(binding,r,u):
    for i,delta in enumerate(r['tongue_m'][-1],1):
        part = f'Pipes/Stem_{i:02}/Tongue'
        pts = binding.initial(part).copy()
        z = (pts[:,2]-pts[:,2].min())/np.ptp(pts[:,2])
        # First clamped-free mode, in the local radial direction.
        b = 1.875104
        coeff = (np.cosh(b)+np.cos(b))/(np.sinh(b)+np.sin(b))
        phi = np.cosh(b*z)-np.cos(b*z)-coeff*(np.sinh(b*z)-np.sin(b*z))
        pts[:,0] -= delta*phi/phi.max()
        binding.deform(part,pts)
        binding.set(f'Pipes/Stem_{i:02}','rl:coverage',float(r['coverage'][-1,i-1]))
