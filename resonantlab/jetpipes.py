"""Jet-edge feedback from a lateral duct, end notch or directed open pipe."""
from __future__ import annotations
import ctypes as ct
from dataclasses import asdict
from functools import lru_cache
import hashlib,platform,subprocess,tempfile
from pathlib import Path
import numpy as np

from .flutes import Instrument,Hole,RATE,FS,RHO,SOUND_SPEED,_profile
from .reeds import _pose

KINDS=('piccolo','xiao','panpipes')
PICCOLO=Instrument('piccolo','https://newt.phys.unsw.edu.au/music/people/publications/Fletcher1997.pdf',
    ((-11.,5.5),(0.,5.5),(62.,5.45),(145.,4.83),(218.,4.12),(240.,4.),(262.,4.5)),
    (4.35,3.85,3.3),1.95,3.65,
    tuple(Hole(x,r,2.8,i+1) for i,(x,r) in enumerate(zip(
        (79.,87.,95.,106.,115.,126.,137.,148.,160.,172.,185.,197.,210.,222.,234.,246.),
        (1.5,1.6,1.7,2.6,2.65,2.85,2.9,3.,3.,3.,3.,3.,3.,3.05,3.1,3.1)))))
XIAO=Instrument('xiao','https://omeka-s.grinnell.edu/s/MusicalInstruments/item/1250',
    ((0.,8.5),(100.,8.4),(325.,8.2),(526.,8.),(690.88,8.2)),
    (5.,4.9,2.5),3.5,6.3,
    tuple(Hole(x,r,3.5,i+1) for i,(x,r) in enumerate(zip(
        (256.,281.,314.,350.,396.,434.),(4.,4.3,4.1,4.2,4.3,4.1))))+
        (Hole(525.78,4.2,3.5,copies=2),Hole(553.,4.3,3.5),Hole(595.,4.0,3.5)))
PANREF='https://zaguan.unizar.es/record/130233/files/texto_completo.pdf%3B'
LENGTHS=(213.,178.,144.,121.,102.,87.,68.,54.)
RADII=(5.5,5.,4.75,5.5,4.5,4.5,3.75,3.5)
CENTRES=tuple(17.*(i-3.5) for i in range(8))
TRACE=('reaction','vibration','jet_m_s','jet_work_J','edge_loss_J','stored_J','residual_J',
       'mic_mean_sq_Pa2','beam_fraction')


def geometry(kind):
    if kind=='piccolo':return (PICCOLO,)
    if kind=='xiao':return (XIAO,)
    if kind=='panpipes':
        return tuple(Instrument(kind,PANREF,((0.,r),(x,r)),(.83*r,.85*r,.45),1.75,
                                .84*r,()) for x,r in zip(LENGTHS,RADII))
    raise ValueError(kind)


def controls(kind):
    g=geometry(kind)[0]
    p=['breath_Pa','jet_angle_deg','lip_height_mm']
    return p+(['lip_center_mm','spread_sigma_mm'] if kind=='panpipes' else
              [f'open_{j+1:02}' for j in range(g.ports)]+['leak_mm2'])


def parameters(kind):
    return dict(profiles=[asdict(g) for g in geometry(kind)],units='mm',reference=geometry(kind)[0].reference,
                controls=controls(kind),rho=RHO,sound_speed=SOUND_SPEED,diagnostics=TRACE,
                tube_centres_mm=CENTRES if kind=='panpipes' else [0.],
                load=('open foot, cork' if kind=='piccolo' else
                      'end notch, open foot' if kind=='xiao' else 'open rim, sealed base'))


def panel(kind):
    g=geometry(kind)[0]
    title={'piccolo':'横吹 · 逆锥管 · 十六键','xiao':'端吹 · 缺口 · 六指孔与出音孔',
           'panpipes':'八根独立闭管 · 可移动气束'}[kind]
    p,h={'piccolo':(410,1.1),'xiao':(175,1.4),'panpipes':(410,1.35)}[kind]
    if kind=='panpipes':
        last=[('横向位置','mm',-67,67,.5,CENTRES[3]),('气束宽度 σ','mm',1.,9.,.1,3.)]
        desc='持续送气，横向掠过各管口。气束扩散时也可吹响邻管。'
    else:
        last=[('末端开孔','孔',0,g.ports,.05,0),('漏气面积','mm²',0,1,.01,0)]
        desc='持续送气并改变嘴唇角度、开口高度与指法。'
    return (title,desc,1.1,[('吹压','Pa',0,1600,5,p),('角度','°',-12,12,.1,0),
            ('唇缝','mm',.2,2.,.01,h),*last])


def motion(kind,params,duration=1.2):
    n=_pose(panel(kind)[3],params,duration)
    u=np.empty((n,len(controls(kind))))
    u[:,:3]=params[:3]
    if kind=='panpipes':u[:,3:]=params[3:]
    else:
        u[:,3:-1]=np.clip(params[3]-np.arange(u.shape[1]-4)[::-1],0.,1.)
        u[:,-1]=params[4]
    return u


def example(kind,seconds=2.):
    u=motion(kind,[x[-1] for x in panel(kind)[3]],seconds)
    t=np.linspace(0,1,len(u))
    u[:,0]*=np.interp(t,[.015,.055,.56,.78,.815,.88],[0,1,1,1.12,1,0])
    if kind=='panpipes':
        u[:,3]=np.interp(t,[0,.32,.37,.53,.58,.67,.735,.8],
            [CENTRES[j] for j in (3,3,4,4,7,7,3,3)])
    else:
        u[:,-2]=np.interp(t,[.26,.29,.72,.75],[0,1,1,0])
        u[:,-3]=np.interp(t,[.44,.48,.6,.63],[0,1,1,0])
    return u


@lru_cache(None)
def _native():
    src=Path(__file__).with_suffix('.c')
    tag=hashlib.sha256(platform.platform().encode()+src.read_bytes()+src.with_name('flutes.c').read_bytes())
    cache=Path.home()/'.cache'/'resonantlab'/'native'
    cache.mkdir(exist_ok=True,parents=True)
    dest=cache/('jetpipes_'+tag.hexdigest()[:22]+'.so')
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=cache) as d:
            tmp=Path(d)/'build.so'
            subprocess.run(['cc','-fPIC','-shared','-O3','-std=c99',str(src),'-lm','-o',str(tmp)],check=True)
            tmp.replace(dest)
    lib=ct.CDLL(str(dest));p=ct.c_void_p;i=ct.c_int
    lib.jet_size.restype=ct.c_size_t
    lib.jet_init.argtypes=[p,i,i,p,p,p]
    lib.jet_run.argtypes=[p,i,p,p,p,p,i,p]
    return lib


class Jet:
    def __init__(self,kind,*,oversample=2,loss_scale=1.,feedback=True,length_scale=1.):
        self.kind=kind
        self.voices=geometry(kind)
        if not (oversample in (2,4) and .5<=loss_scale<=2 and .90<=length_scale<=1.10):
            raise ValueError('waveguide range')
        self.rate=int(FS*oversample)
        self.count=len(self.voices)
        self.ports=self.voices[0].ports
        self.lower=np.r_[0.,-12.,0.,np.zeros(self.ports),0.] if self.ports else np.array([0.,-12.,0.,-100.,0.])
        self.upper=np.r_[1600.,12.,2.,np.ones(self.ports),2.] if self.ports else np.array([1600.,12.,2.,100.,12.])
        self.lengths=np.zeros(self.count,dtype=np.int32)
        self.profiles=np.zeros((self.count,40,9))
        self.const=np.zeros((self.count,13))
        for i,g in enumerate(self.voices):
            p=_profile(g,length_scale)
            if kind!='piccolo':
                p[0,4]=p[0,2]*(.42 if kind=='xiao' else .18)
                p[0,5]=0.
            if kind=='panpipes':
                p=np.vstack([p[0],*([np.zeros(9)]*2),p[-1]])
                p[:,0]=np.linspace(0.,p[-1,0],len(p))
                p[:,1]=.001*g.bore[0][1]
            self.lengths[i]=len(p)
            self.profiles[i,:len(p)]=p
            self.const[i,:6]=self.rate,RHO,SOUND_SPEED,.001*g.jet_distance,float(bool(feedback)),loss_scale
            self.const[i,10:]=max(1,self.ports),CENTRES[i]*.001 if self.count>1 else 0.,p[0,1]
        self.lib=_native()
        self.mem=ct.create_string_buffer(self.lib.jet_size())
        self.reset()

    def reset(self):
        if self.lib.jet_init(self.mem,self.count,KINDS.index(self.kind),self.lengths.ctypes.data,
                             self.profiles.ctypes.data,self.const.ctypes.data):
            raise ValueError('unresolved jet geometry')

    def _run(self,knots,probe=-1):
        u=np.ascontiguousarray(knots,float)
        if (u.ndim!=2 or u.shape[1]!=len(self.lower) or not 2<=len(u)<=600001 or
            not np.isfinite(u).all() or np.any(u>self.upper) or np.any(u<self.lower)):
            raise ValueError('invalid pressure, jet or position')
        n=len(u)-1
        out=np.empty(n*20)
        r=np.zeros((n,self.count,len(TRACE)))
        keys=np.zeros((n,self.ports))
        response=np.empty(n*(self.rate//RATE)) if probe>=0 else None
        rc=self.lib.jet_run(self.mem,n,u.ctypes.data,out.ctypes.data,r.ctypes.data,
                    keys.ctypes.data,probe,None if response is None else response.ctypes.data)
        if rc or not np.isfinite(out).all() or not np.isfinite(r).all():
            self.reset()
            raise FloatingPointError('jet waveguide')
        if response is not None:return self.rate,response
        return dict(audio=out,opening=keys if self.ports else r[:,:,8],**{k:r[:,:,i] for i,k in enumerate(TRACE)})

    def advance(self,knots):return self._run(knots)


def create(kind,**opts):return Jet(kind,**opts)


def impulse(kind,index=0,seconds=.4,**opts):
    q=create(kind,**opts)
    if type(index)!=int or not 0<=index<q.count:raise ValueError('probe index')
    return q._run(np.zeros((round(seconds*RATE)+1,len(q.lower))),index)


def apply_pose(binding,r,u):
    from pxr import Gf
    if binding.kind=='panpipes':
        binding.set('Mouth','xformOp:translate',Gf.Vec3d(.001*u[-1,3],0.,0.))
    else:
        for i,val in enumerate(r['opening'][-1],1):
            if binding.kind=='piccolo':
                binding.set(f'Pivots/Axis{i:02}/Cup','xformOp:rotateX',float(-20*val))
            else:
                binding.set(f'Pivots/Axis{i:02}/Cup','xformOp:translate',Gf.Vec3d(0.,0.,.005*val))
    binding.set('Mouth/Jet','xformOp:rotateY',float(u[-1,1]))

