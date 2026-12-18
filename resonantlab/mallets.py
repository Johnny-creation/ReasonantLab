"""Two-grip marimba and granular maraca. Streaming interaction, SI units."""
from __future__ import annotations

import ctypes as ct
from functools import lru_cache
import hashlib
from pathlib import Path
import platform
import subprocess
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
RATE, FS = 2400, 48000
KINDS = ('marimba', 'maracas')
PANELS = {
    'marimba': ('双槌 · 削切音条 · 共鸣管', '两只槌各敲一次。沿长轴移动，比较支点与音条中央。',
                1.9, [('左槌音条','',1,52,1,10), ('右槌音条','',1,52,1,17),
                     ('沿音条位置','%',12,88,1,50), ('下行时间','ms',24,85,1,42),
                     ('两击间隔','ms',0,450,1,215)]),
    'maracas': ('手柄 · 37 颗粒 · 球壳', '沿不同角度往复摇动。改变制动时间，观察手柄停下后的碰撞。',
                1.2, [('单侧行程','mm',0,75,1,48), ('摇动速率','Hz',3,8,.1,5.),
                     ('仰角','°',-90,90,1,27), ('方位角','°',-90,90,1,16),
                     ('制动时间','ms',8,230,1,35)])
}


def panel(kind):
    if kind not in KINDS:
        raise ValueError('unknown percussion instrument')
    return PANELS[kind]


def controls(kind):
    panel(kind)
    if kind == 'marimba':
        return [f'{side}_{axis}_m' for side in ('left','right') for axis in ('dx','dy','drop')]
    return ['grip_dx_m','grip_dy_m','grip_dz_m']


def _ramp(t, start, duration):
    return .5-.5*np.cos(np.pi*np.clip((t-start)/duration, 0., 1.))


@lru_cache(maxsize=2)
def _data(kind):
    filename = 'mallets_bars.npz' if kind == 'marimba' else 'mallets_shell.npz'
    with np.load(HERE/filename, allow_pickle=False) as source:
        arrays = {k:source[k] for k in source.files}
    for item in arrays.values():
        item.setflags(write=False)
    return arrays


def _gestures(t, hits):
    """Map selected targets to positions, before any physical integration."""
    x = np.zeros((len(t), 6))
    bars = _data('marimba')
    for mallet in (0,1):
        pos = x[:, 3*mallet:3*mallet+3]
        previous = np.zeros(2)
        move_start = .005
        selected = [h for h in hits if h[0] == mallet]
        for _,bar,point,start,duration in selected:
            target = np.array([bars['x'][bar]+(.09 if mallet==0 else -.09),
                               bars['y'][bar]+bars['length'][bar]*(point-.5)+.13])
            move_length = max(.02, start-move_start-.025)
            pos[:,:2] += _ramp(t,move_start,move_length)[:,None]*(target-previous)
            previous = target
            drop = .995-bars['z'][bar]-.0165+.0015
            pos[:,2] += drop*(_ramp(t,start,duration)-_ramp(t,start+duration,.049))
            move_start = start+duration+.061
        pos[:,:2] -= _ramp(t,move_start,.185)[:,None]*previous
    return x


def motion(kind, params, duration=1.2):
    knobs = panel(kind)[3]
    if (len(params) != len(knobs) or any(not k[2]<=v<=k[3] or (k[4]==1 and v!=int(v))
                                         for v,k in zip(params,knobs))):
        raise ValueError('control outside panel bounds')
    t = np.arange(round(duration*RATE)+1)/RATE
    a,b,c,d,e = params
    if kind=='marimba':
        return _gestures(t,[(0,int(a)-1,c/100.,.19,d*.001),
                            (1,int(b)-1,c/100.,.19+e*.001,d*.001)])
    # Start and stop near a position zero. The grains retain their momentum.
    stop = .024+round(1.43*b)/(2.*b)
    brake = .001*e
    envelope = _ramp(t,.024,.071)*(1.-_ramp(t,stop-.5*brake,brake))
    stroke = a*.001*np.sin(2*np.pi*b*(t-.024))*envelope
    tilt,azimuth = np.deg2rad([c,d])
    direction = [np.cos(tilt)*np.cos(azimuth),np.cos(tilt)*np.sin(azimuth),np.sin(tilt)]
    return stroke[:,None]*direction


def example(kind, seconds=2.):
    knobs = panel(kind)[3]
    if kind == 'maracas':
        return motion(kind,[k[-1] for k in knobs],duration=seconds)
    t = np.arange(round(seconds*RATE)+1)/RATE
    return _gestures(t,[(0,5,.5,.18,.043),(1,12,.41,.31,.039),
                        (0,16,.55,.46,.047),(1,19,.5,.61,.041),
                        (0,23,.47,.77,.048),(1,26,.45,.89,.040),
                        (0,12,.50,1.08,.043),(1,24,.50,1.08,.044)])


@lru_cache(maxsize=1)
def _kernel():
    src = HERE/'mallets.c'
    tag = hashlib.sha256(platform.platform().encode()+src.read_bytes()).hexdigest()[:20]
    cache = Path.home()/'.cache'/'resonantlab'/'native'
    cache.mkdir(parents=True,exist_ok=True)
    path = cache/f'mallets_{tag}.so'
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=cache) as build:
            tmp = Path(build)/'mallets.so'
            subprocess.run(['cc','-std=c99','-O3','-fPIC','-shared',str(src),
                            '-o',str(tmp),'-lm'],check=True)
            tmp.replace(path)
    lib=ct.CDLL(str(path))
    p=ct.c_void_p
    for name in KINDS:
        getattr(lib,name+'_bytes').restype=ct.c_size_t
        getattr(lib,name+'_run').argtypes=[p,ct.c_int,p,p,p]
    lib.marimba_init.argtypes=[p,p,p]
    lib.marimba_init.restype=None
    lib.maracas_init.argtypes=[p,p,p,p,p]
    for name in KINDS:
        getattr(lib,name+'_read').argtypes=[p,p,p]
        getattr(lib,name+'_read').restype=None
    return lib


class _Percussion:
    def __init__(self,kind,substeps):
        if substeps not in (1,2,4):
            raise ValueError('substeps must be 1, 2 or 4')
        self.kind=kind
        self._lib=_kernel()
        self._state=ct.create_string_buffer(getattr(self._lib,kind+'_bytes')())
        self._init=getattr(self._lib,kind+'_init')
        self._run=getattr(self._lib,kind+'_run')
        self._data=_data(kind)
        self.elapsed=0

    def reset(self):
        flag=self._init(self._state,*(a.ctypes.data for a in self._cfg))
        if flag:
            raise ValueError('invalid modal basis')
        self.elapsed=0

    def snapshot(self):
        return self._cfg,self.elapsed,self._state.raw

    def restore(self, checkpoint):
        config,elapsed,raw=checkpoint
        if config is not self._cfg or len(raw)!=len(self._state):
            raise ValueError('checkpoint requires the same instance')
        self._state.raw=raw
        self.elapsed=elapsed

    def _advance(self,ctrl,limits,width):
        c=np.ascontiguousarray(ctrl,dtype=np.float64)
        if (c.ndim!=2 or c.shape[1]!=len(limits) or not 2<=len(c)<=600001
                or not np.isfinite(c).all() or np.any(np.abs(c)>limits)):
            raise ValueError('invalid tool displacement')
        ticks=len(c)-1
        pressure=np.empty(ticks*20)
        trace=np.zeros((ticks,width))
        status=self._run(self._state,ticks,c.ctypes.data,pressure.ctypes.data,trace.ctypes.data)
        if status or not np.isfinite(pressure).all() or not np.isfinite(trace).all():
            at=self.elapsed+status
            self.reset()
            raise FloatingPointError(f'{self.kind} outside numerical envelope at tick {at}')
        self.elapsed+=ticks
        return pressure,trace


class Marimba(_Percussion):
    """Unloaded shank coordinates in metres, drop positive downwards."""
    def __init__(self,*,substeps=1,stiffness=320000.,tube_scale=1.,coupling=1.):
        super().__init__('marimba',substeps)
        if not (8.e4<=stiffness<=1.1e6 and .8<=tube_scale<=1.25 and 0<=coupling<=1):
            raise ValueError('outside bar solver parameter range')
        b=self._data
        fields=('x','y','z','length','width','radius','pipe_length','transfer',
                'omega','rate','radiation','modes')
        config=np.ascontiguousarray(np.column_stack([b[k].reshape(52,-1)
                                                     for k in fields]),dtype=np.float64)
        if config.shape!=(52,1008) or not np.isfinite(config).all():
            raise ValueError('bad bar reduction')
        self._cfg=(config,np.array([substeps,stiffness,tube_scale,coupling],dtype=float))
        self.reset()

    def observe(self):
        bars,pipes=np.empty((52,10)),np.empty((52,3))
        self._lib.marimba_read(self._state,bars.ctypes.data,pipes.ctypes.data)
        displacement=np.einsum('ijk,ij->ik',self._data['modes'],bars)
        return dict(bar_q=bars,tube_q=pipes,bar_m=displacement)

    def advance(self,ctrl):
        audio,z=self._advance(ctrl,[1.05,.72,.115]*2,174)
        return dict(audio=audio,reaction=z[:,:6].reshape(-1,2,3),
                    mallet_m=z[:,6:12].reshape(-1,2,3),mallet_m_s=z[:,12:18].reshape(-1,2,3),
                    vibration=z[:,18:70],mouth_m=z[:,70:122],impact_N=z[:,122:])


class Maracas(_Percussion):
    """One handheld vessel. The three controls translate the grip in metres."""
    def __init__(self,*,substeps=1,gravity=9.81,restitution=.57,grains=37):
        super().__init__('maracas',substeps)
        if (not isinstance(grains,int) or not 0<=grains<=37
                or not 0<=gravity<=15. or not 0<=restitution<=.95):
            raise ValueError('outside granular model parameter range')
        self.grains=grains
        b=self._data
        mass=4*np.pi*b['grain_radius']**3*b['grain_density']/3
        shell=[b['radius'],b['shell_mass']+b['handle_mass'],b['grain_radius'],mass]
        options=[substeps,gravity,restitution,grains]
        self._cfg=tuple(np.ascontiguousarray(x,dtype=np.float64) for x in
                        (shell,b['modes'],b['initial'],options))
        if (self._cfg[1].shape!=(32,5) or self._cfg[2].shape!=(37,3)
                or not all(np.isfinite(x).all() for x in self._cfg)):
            raise ValueError('bad shell reduction')
        self.reset()

    def observe(self):
        p=np.empty((self.grains,3))
        v=np.empty_like(p)
        self._lib.maracas_read(self._state,p.ctypes.data,v.ctypes.data)
        return dict(grain_m=p,grain_m_s=v)

    def advance(self,ctrl):
        audio,z=self._advance(ctrl,[.20]*3,17)
        return dict(audio=audio,reaction=z[:,:3],vessel_m=z[:,3:6],vessel_m_s=z[:,6:9],
                    wall_hits=z[:,9],pair_hits=z[:,10],wall_Ns=z[:,11],approach_m_s=z[:,12],
                    grains_kinetic_J=z[:,13],outer_radius_m=z[:,14],vibration=z[:,15],
                    shell_kinetic_J=z[:,16])


def create(kind,**kwargs):
    panel(kind)
    return (Marimba if kind=='marimba' else Maracas)(**kwargs)
