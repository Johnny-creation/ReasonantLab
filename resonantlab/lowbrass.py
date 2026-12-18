"""Lip-driven, folded low brass with rotating and sliding selector ports."""
from __future__ import annotations
import ctypes as ct
from functools import lru_cache
from pathlib import Path
import hashlib, platform, tempfile, subprocess
from dataclasses import asdict
import numpy as np
from .brass import _make,LIP_MASS_PER_AREA
from .reeds import C,RHO,FS,RATE,_grid,_pose,PressurePipe


KINDS=('horn','tuba')
HORN=_make('horn','https://usa.yamaha.com/products/musical_instruments/winds/frenchhorns/yhr-314ii/specs.html',
    ((0.,2.1),(12.,2.1),(50.,3.4),(130.,6.),(1110.,6.),(1800.,6.7),
     (2330.,7.55),(2750.,9.1),(3020.,11.),(3230.,13.),(3400.,16.),
     (3520.,21.),(3600.,30.),(3640.,42.),(3670.,61.),(3689.,90.),(3700.,150.)),
    10.5,144.,3.4)
TUBA=_make('tuba','https://usa.yamaha.com/products/musical_instruments/winds/tubas/ybb-105/specs.html',
    ((0.,4.4),(21.,4.4),(83.,6.5),(161.,8.4),(815.,8.4),(1450.,10.),
     (2020.,12.3),(2780.,14.),(3290.,16.),(3800.,19.5),(4230.,26.),
     (4680.,36.),(4990.,47.),(5180.,57.),(5270.,72.),(5330.,96.),
     (5373.,124.),(5390.,149.),(5400.,183.)),
    16.,79.,15.2)
ROUTES=(((147.,173.,1,449.),(188.,214.,2,219.),(229.,255.,3,688.)),
        ((175.,212.,1,654.),(231.,268.,2,321.),(287.,324.,3,1019.)))
TRAVEL=(90.,20.)
DEFAULTS=((8500,.45),(3000,.75))


def geometry(k):return (HORN,TUBA)[KINDS.index(k)]


def controls(k):
    return ['pressure_pa','lip_tension_ratio','rest_gap_mm',*[
        f'rotor_{j}_deg' if geometry(k) is HORN else f'piston_{j}_mm' for j in range(1,4)]]


def parameters(k):
    i=KINDS.index(k);g=geometry(k)
    return dict(profile=asdict(g),controls=controls(k),reference=g.reference,units='mm',
        branches_start_end_id_extra=ROUTES[i],port_travel_deg_or_mm=TRAVEL[i],
        air_kg_m3=RHO,sound_m_s=C,lip_mass_per_area_kg_m2=LIP_MASS_PER_AREA,
        alloy_kg_m3=8490,assumptions='Designed flare, branch lengths, folds, lip and valve dimensions. '
        'Published bore diameter, nominal unfolded length and valve type. Tuba bell diameter from manufacturer.')


def panel(k):
    i=KINDS.index(k);p,t=DEFAULTS[i]
    return (('圆号 · 三组旋转阀 · 盘管','大号 · 三组活塞 · 回弯扩张管')[i],
            '长按送气，改变唇张力听换区。转阀角度或活塞行程改变接入的旁通管。',
            .3,[('吹压','Pa',0,13000,10,p),('唇张力','×',.2,6,.01,t),
                *[(f'转阀 {j}','°',0,90,.5,0) if i==0 else
                  (f'活塞 {j}','mm',0,20,.1,0) for j in range(1,4)]])


def motion(k,params,duration=1.2):
    p,t,*valves=params
    u=np.empty((_pose(panel(k)[3],params,duration),6))
    u[:]=p,t,.5,*valves
    return u


def example(k,seconds=2.):
    u=motion(k,[x[-1] for x in panel(k)[3]],seconds)
    t=np.linspace(0,1,len(u))
    u[:,0]*=np.interp(t,[.02,.02+min(.045,.003/seconds) if k=="horn" else .065,.77,.85],[0,1,1.07,0])
    u[:,3]=np.interp(t,[.29,.31,.68,.70],[0,1,1,0])*TRAVEL[KINDS.index(k)]
    u[:,4]=np.interp(t,[.43,.45,.59,.61],[0,1,1,0])*TRAVEL[KINDS.index(k)]
    return u


def ports(k):
    """Intersection of two circular ports. Rotor centres follow a circular arc."""
    i=KINDS.index(k);s=np.linspace(0.,1.,8193)
    def area(u):
        x=np.clip((np.sqrt(2.)*np.sin(np.pi*.25*u) if i==0 else u),0.,1.)
        return np.maximum(0.,(2/np.pi)*(np.arccos(x)-x*np.sqrt(1.-x*x)))
    direct,side=area(s),area(1.-s)
    # Distinguish area from the orthogonal wave-amplitude coordinates.
    # Total conductance is held fixed in the underlying lossless selector.
    mix=2/np.pi*np.arctan2(np.sqrt(side),np.sqrt(direct))
    return s*TRAVEL[i],mix


@lru_cache(None)
def _native():
    src=Path(__file__).with_suffix('.c')
    tag=hashlib.sha256(platform.platform().encode()+src.read_bytes()+src.with_name('reeds.c').read_bytes())
    cache=Path.home()/'.cache'/'resonantlab'/'native'
    cache.mkdir(exist_ok=True,parents=True)
    dest=cache/('lowbrass_'+tag.hexdigest()[:22]+'.so')
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=cache) as d:
            tmp=Path(d)/'build.so'
            subprocess.run(['cc','-fPIC','-shared','-O3','-std=c99',str(src),'-lm','-o',str(tmp)],check=True)
            tmp.replace(dest)
    lib=ct.CDLL(str(dest));p=ct.c_void_p;i=ct.c_int
    lib.pipe_size.restype=ct.c_size_t
    lib.pipe_init.argtypes=[p,p,i,p,i,p]
    lib.pipe_run.argtypes=[p,i,p,p,p,p,p]
    return lib


class LowBrass(PressurePipe):
    def __init__(self,k,*,oversample=2,length_scale=1.,cell_mm=None,
                 feedback=True,loss_scale=1.):
        i=KINDS.index(k);self.kind=k;g=self.profile=geometry(k)
        if cell_mm is None:cell_mm=(38.,55.)[i]
        if (oversample not in (2,4) or not .9<=length_scale<=1.1 or
                not .2<=loss_scale<=2 or not 18<=cell_mm<=85):
            raise ValueError('invalid mesh')
        self._rate=int(FS*oversample)
        self.position,self.mixing=ports(k)
        self.bounds=np.array([18000.,6.,1.5,*([TRAVEL[i]]*3)])
        # Long bores require a coarser section length than the shorter winds.
        # Always retain each flare, port and leadpipe transition.
        cylinders=[(a,b,j,extra*length_scale) for a,b,j,extra in ROUTES[i]]
        self.tube,self.loads=_grid(g,length_scale=length_scale,cell_mm=cell_mm,cylinders=cylinders)
        self.config=np.array([self._rate,RHO,C,6,2,.001*g.gap_mm,.001*g.width_mm,
            1.e-6*g.pressure_area_mm2,g.static_closure_pa,g.frequency_hz,g.damping_s,
            g.recovery,g.throat_mm2*1e-6,1,bool(feedback),loss_scale,g.cavity_cm3*1e-6,g is HORN])
        for a in (self.bounds,self.tube,self.loads,self.config):a.flags.writeable=False
        self._lib=_native()
        self._state=ct.create_string_buffer(self._lib.pipe_size())
        self.reset()

    def _run(self,ctrl,probe):
        u=np.array(ctrl,dtype=float,copy=True)
        if (u.ndim!=2 or u.shape[1]!=6 or not np.isfinite(u).all()
            or np.any(u>self.bounds) or np.any(u<0)):raise ValueError('invalid brass trajectory')
        u[:,3:]/=self.position[-1]
        r=super()._run(u,probe)
        if not probe:
            r['position']=r['opening']*self.position[-1]
            r['bypass_fraction']=np.interp(r['position'],self.position,np.sin(.5*np.pi*self.mixing)**2)
        return r


def create(kind,**opts):return LowBrass(kind,**opts)


def apply_pose(binding,r,u):
    from pxr import Gf
    for j,x in enumerate(r['position'][-1],1):
        if binding.kind=='horn':
            angle=np.radians(x)
            start,end,_,_=ROUTES[0][j-1]
            binding.set(f'Valves/Rotor_{j}','xformOp:rotateY',float(x))
            binding.set(f'Valves/Arm_{j}','xformOp:rotateY',float(x))
            binding.set(f'Valves/Link_{j}','xformOp:translate',
                Gf.Vec3d(.0005*(start+end)-.014*np.cos(angle),-.025,.014*np.sin(angle)))
        else:binding.set(f'Valves/Piston_{j}','xformOp:translate',Gf.Vec3d(0.,0.,-.001*float(x)))
    for i in range(2):
        path=f'Exciter/Blade{i+1}'
        points=binding.initial(path).copy()
        points[:,2]+=(-1)**i*(r[f'blade{i+1}_m'][-1]+.0005*(u[-1,2]-.5))
        binding.deform(path,points)

