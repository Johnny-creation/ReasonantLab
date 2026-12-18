"""Streaming two-stick instruments: snare, copper kettle, and Chinese opera gong."""
from __future__ import annotations

import ctypes as ct
from functools import lru_cache
import hashlib
from pathlib import Path
import platform
import subprocess
import tempfile

import numpy as np

HERE=Path(__file__).resolve().parent
KINDS=('snare','timpani','gong')
RATE,FS=2400,48000
# Initial clearances, effective stick mass, compression coefficient, shank
# stiffness, physical tip radius. The stick heads move relative to a level
# local strike plane; world orientation is applied by the USD binding.
TIPS={'snare':(.054,.028,2.2e6,1900.,.006),
      'timpani':(.066,.038,3.2e5,1820.,.022),
      'gong':(.069,.055,3.e6,2600.,.026)}
DETAILS={
    'snare':('鼓棒 · 双膜 · 腔压 · 响弦','关闭响弦，对比底膜在腔内压力推动下的自由振动。',.04,
             27,32,5.,('响弦合紧','%',0,100,1,100)),
    'timpani':('毡槌 · 鼓膜 · 铜锅 · 踏板','改变踏板深度调节鼓膜张力。偏心落槌更容易激发有节径的振型。',.11,
               69,39,5.,('踏板下压','%',0,100,1,43)),
    'gong':('锣槌 · 平面锣心 · 锥形锣肩','改变挥槌速度，比较强击与弱击后的音高变化。',.043,
            11,35,4.,('击后手触','%',0,100,1,0))
}


def panel(kind):
    if kind not in KINDS:
        raise ValueError('unknown circular percussion')
    chain,note,gain,point,duration,over,mechanism=DETAILS[kind]
    max_radius=45 if kind=='gong' else 89
    return (chain,note,gain,[('击点半径','%',0,max_radius,1,point),
                            ('下行时间','ms',23,90,1,duration),
                            ('越过表面','mm',-24,11,.5,over),
                            ('两击间隔','ms',100,560,1,335),mechanism])


def controls(kind):
    panel(kind)
    return [f'{side}_{axis}_m' for side in ('left','right') for axis in
            ('dx','dy','drop')]+['lever','mute']


@lru_cache(maxsize=3)
def data(kind):
    panel(kind)
    with np.load(HERE/f'drums_{kind}.npz',allow_pickle=False) as f:
        cfg={k:f[k] for k in f.files}
    for value in cfg.values():
        value.setflags(write=False)
    return cfg


def _ramp(t,start,length):
    return .5-.5*np.cos(np.pi*np.clip((t-start)/length,0.,1.))


def _sequence(kind,seconds,hits,level):
    """The trajectory builder may select positions. The solver sees no events."""
    t=np.arange(round(seconds*RATE)+1)/RATE
    x=np.zeros((len(t),8))
    for side in (0,1):
        u=x[:,3*side:3*side+3]
        previous=np.zeros(2)
        at=0.
        for stick,start,fraction,duration,extra in hits:
            if stick!=side:
                continue
            sign=2*side-1
            radius=float(data(kind)['radius'])*fraction
            target=np.array([sign*(radius*np.cos(.38)-.04),-radius*np.sin(.38)])
            u[:,:2]+=_ramp(t,at,max(start-at-.023,.012))[:,None]*(target-previous)
            release=start+duration*(.93 if kind=='gong' else .945)
            u[:,2]+=(TIPS[kind][0]+extra)*(_ramp(t,start,duration)-_ramp(t,release,.013))
            previous=target
            at=start+duration+.048
        u[:,:2]-=_ramp(t,at,.088)[:,None]*previous
    if kind=='gong':
        x[:,7]=level*(_ramp(t,.79,.045)-_ramp(t,1.05,.09))
    else:
        x[:,6]=level*(_ramp(t,0.,.047)-_ramp(t,max(.98,seconds-.21),.14))
    return x


def motion(kind,params,duration=1.2):
    knobs=panel(kind)[3]
    if len(params)!=5 or any(not k[2]<=v<=k[3] for v,k in zip(params,knobs)):
        raise ValueError('control outside panel bounds')
    point,speed,extra,delay,lever=params
    return _sequence(kind,duration,[(side,.129+side*delay*.001,point*.01,speed*.001,extra*.001)
                                    for side in (0,1)],lever*.01)


def example(kind,seconds=2.):
    panel(kind)
    if kind=='snare':
        hits=[(0,.099,.14,.032,.005),(1,.32,.51,.046,.004),
              (0,.49,.25,.049,.003),(1,.66,.18,.038,.004),
              (0,.76,.27,.032,.005),(1,.86,.26,.04,.004),
              (0,.96,.23,.036,.004),(1,1.09,.26,.041,.004),
              (0,1.31,.14,.028,.006)]
        return _sequence(kind,seconds,hits,1.)
    if kind=='timpani':
        x=_sequence(kind,seconds,[(0,.154,.69,.042,.004),(1,.68,.60,.049,.003),
                                  (0,1.09,.70,.036,.004)],0.)
        t=np.arange(len(x))/RATE
        x[:,6]=.19*_ramp(t,0.,.085)+.52*_ramp(t,.38,.32)-.71*_ramp(t,1.63,.235)
        return x
    return _sequence(kind,seconds,[(0,.095,.14,.051,.004),(1,.70,.06,.024,.010)],0.)


@lru_cache(maxsize=1)
def _kernel():
    src=HERE/'drums.c'
    digest=hashlib.sha256(platform.platform().encode()+src.read_bytes()).hexdigest()[:20]
    build=Path.home()/'.cache'/'resonantlab'/'native'
    build.mkdir(parents=True,exist_ok=True)
    path=build/f'drums_{digest}.so'
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=build) as directory:
            tmp=Path(directory)/'lib.so'
            subprocess.run(['cc','-std=c99','-O3','-fPIC','-shared',str(src),
                            '-o',str(tmp),'-lm'],check=True)
            tmp.replace(path)
    lib=ct.CDLL(str(path))
    p=ct.c_void_p
    lib.drum_bytes.restype=ct.c_size_t
    lib.drum_init.argtypes=[p]*7
    lib.drum_run.argtypes=[p,ct.c_int,p,p,p]
    lib.drum_read.argtypes=[p]*4
    lib.drum_read.restype=None
    return lib


def _arrays(kind,b,substeps,coupling,nonlinear):
    if substeps not in (1,2,4) or not 0.<=coupling<=1. or not 0.<=nonlinear<=1.:
        raise ValueError('outside numerical parameter range')
    modes=np.concatenate([b[k] for k in ('omega','rate','observer')])
    dummy=np.zeros(1)
    k=KINDS.index(kind)
    rise=2870. if kind=='timpani' else 0.
    if kind=='gong':
        conf=[k,substeps,b['radius'],*TIPS[kind][:4],1.,0.,0.,0.,0.,0.,0.,0.,nonlinear]
        aux=np.r_[b['dr'].ravel(),b['da'].ravel(),b['stretch']]
        arrays=[conf,b['grid'],modes,aux,dummy,dummy]
        sizes=[16,4225*32,3*32,96*65,1,1]
    else:
        conf=[k,substeps,b['radius'],*TIPS[kind][:4],b['tension'],rise,
              1.204*343.**2/b['volume'],b['cup_area'],b['cup_kg'],b['cup_K'],
              len(b['modes']),coupling,0.]
        modes=np.r_[modes,b['lower_omega'],b['lower_rate'],b['lower_observer']]
        wire=np.r_[b['span'],b['wire_T'],b['wire_mu']]
        arrays=[conf,b['grid'],modes,b['modes'],b['wires'],wire]
        sizes=[16,4225*64,6*64,(20 if kind=='snare' else 19)*129,12*15*64,25]
    packed=tuple(np.ascontiguousarray(x,dtype=np.float64) for x in arrays)
    if any(a.size!=n or not np.isfinite(a).all() for a,n in zip(packed,sizes)):
        raise ValueError('bad structure file')
    return packed


class Drum:
    def __init__(self,kind,*,substeps=1,coupling=1.,nonlinear=1.):
        self.kind=kind
        self.b=data(kind)
        self.cfg=_arrays(kind,self.b,substeps,coupling,nonlinear)
        self.lib=_kernel()
        self._state=ct.create_string_buffer(self.lib.drum_bytes())
        self.reset()

    def reset(self):
        if self.lib.drum_init(self._state,*(a.ctypes.data for a in self.cfg)):
            raise ValueError('invalid drum configuration')
        self.elapsed=0

    def snapshot(self):
        return self.cfg,self.elapsed,self._state.raw

    def restore(self,checkpoint):
        cfg,elapsed,raw=checkpoint
        if cfg is not self.cfg or len(raw)!=len(self._state):
            raise ValueError('checkpoint belongs to another instrument')
        self.elapsed=elapsed
        self._state.raw=raw

    def observe(self):
        face=np.zeros(len(self.b['omega']))
        lower=np.zeros(64)
        wire=np.zeros((12,17))
        self.lib.drum_read(self._state,face.ctypes.data,lower.ctypes.data,wire.ctypes.data)
        return dict(face_q=face,lower_q=lower,wire_m=wire)

    def advance(self,ctrl):
        c=np.ascontiguousarray(ctrl,dtype=float)
        if (c.ndim!=2 or c.shape[1]!=8 or not 2<=len(c)<=600001 or
                not np.isfinite(c).all() or np.any(np.abs(c[:,:6])>[.48,.48,.095]*2)
                or c[:,6:].min()<0. or c[:,6:].max()>1.):
            raise ValueError('invalid stick, lever or palm controls')
        ticks=len(c)-1
        z=np.zeros((ticks,35))
        audio=np.empty(ticks*20)
        status=self.lib.drum_run(self._state,ticks,c.ctypes.data,audio.ctypes.data,z.ctypes.data)
        if status or not np.isfinite(audio).all() or not np.isfinite(z).all():
            tick=self.elapsed+status
            self.reset()
            raise FloatingPointError(f'{self.kind} outside numerical envelope at {tick}')
        self.elapsed+=ticks
        return dict(audio=audio,reaction=z[:,:6].reshape(-1,2,3),tip_m=z[:,6:12].reshape(-1,2,3),
                    tip_m_s=z[:,12:18].reshape(-1,2,3),impact_N=z[:,18:20],vibration=z[:,20:23],
                    pressure_Pa=z[:,23],snare_N=z[:,24],snare_hits=z[:,25],
                    wires_kinetic_J=z[:,26],stretch_J=z[:,27],mute_N=z[:,28],
                    actuator=z[:,29],tension_N_m=z[:,30],face_kinetic_J=z[:,31],
                    lower_kinetic_J=z[:,32],kettle_kinetic_J=z[:,33],kettle_m=z[:,34])


def create(kind,**options):
    return Drum(kind,**options)


def tip_world(kind,pos):
    """Local strike-plane coordinates to USD world metres."""
    x,y,drop=pos
    h=TIPS[kind][0]+TIPS[kind][-1]-drop
    return (x,-h,.70+y) if kind=='gong' else (x,y,.83+h)


def apply_pose(binding,r,u):
    """Author one physical endpoint using the modal fields behind r."""
    from pxr import Gf
    inst=binding.inst.core
    b=inst.b
    kind=inst.kind
    state=inst.observe()
    for name,xyz in zip(('Left','Right'),r['tip_m'][-1]):
        binding.set('Tools/'+name,'xformOp:translate',Gf.Vec3d(*tip_world(kind,xyz)))
    face=binding.initial('Face').copy()
    delta=b['mesh']@state['face_q']
    if kind=='gong':
        face[:,1]+=np.tile(delta,2)
    else:
        face[:,2]-=delta
    binding.deform('Face',face)
    actuator=float(r['actuator'][-1])
    if kind=='snare':
        lower=binding.initial('Resonant').copy()
        lower[:,2]-=b['lower_mesh']@state['lower_q']
        binding.deform('Resonant',lower)
        binding.set('Release','xformOp:rotateY',-52.*actuator)
        for j,wire in enumerate(state['wire_m']):
            path=f'Snares/W{j+1:02d}'
            pts=binding.initial(path).copy()
            pts[:,2]+=.007*actuator-np.repeat(wire,8)
            binding.deform(path,pts)
    if kind=='timpani':
        binding.set('Pedal','xformOp:rotateX',18.*actuator)
        binding.set('Hoop','xformOp:translate',Gf.Vec3d(0.,0.,-.004*actuator))
        pts=binding.initial('Kettle').copy()
        pts[:,2]-=float(r['kettle_m'][-1])*np.clip((.83-pts[:,2])/b['depth'],0.,1.)
        binding.deform('Kettle',pts)
