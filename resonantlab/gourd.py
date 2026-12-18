"""Melody tube, paired tuning holes and two stoppable drones on a shared lung."""
from __future__ import annotations
import ctypes as ct
from functools import lru_cache
from pathlib import Path
import hashlib, platform, tempfile, subprocess
import numpy as np
from .reeds import C, RHO, RATE, FS, _pose
from .sheng import FIELDS, DENSITY, E

KINDS=('hulusi',)
REFERENCE='https://arxiv.org/pdf/2611.07696'
TRACKS=('tongue_m','speed_m_s','bore_pa','inlet_m3_s','top_m3_s','end_open')
# All lengths in mm. The main tongue profile follows measured specimen F(i).
# Branches: length, bore radius, wall, lateral offset.
BORES=((345.,6.1,2.,0.),(208.,4.9,1.65,-18.),(156.,4.7,1.65,18.))
# Tongue length, width at root and tip, sheet thickness and permanent set.
TONGUES=((18.37,2.68,.70,.125,.49),(16.2,2.41,.65,.106,.29),(14.,2.35,.62,.11,.26))
HOLES=((190.,2.5,180.),(199.,2.6,0.),(214.,2.8,0.),(230.,2.95,0.),
       (248.,3.,0.),(265.,3.15,0.),(284.,3.25,0.),(310.,3.5,-90.),(310.,3.5,90.))
# Inner axis and radii. Chamber extends from neck to the plate holding the pipes.
GOURD=((-104.,4.),(-99.,8.),(-95.,14.),(-90.,18.),(-82.,20.),(-74.,19.),
       (-66.,14.),(-62.,11.),(-57.,10.),(-52.,12.),(-44.,21.),(-34.,30.),
       (-23.,37.),(-11.,40.),(0.,41.),(12.,40.),(24.,37.),(35.,32.),(42.,28.))
RESISTANCE=1.2e6
INERTANCE=RHO*.041/(np.pi*.0037**2)
Q=85.
LEAK=.010


def chamber_cm3():
    x,r=np.array(GOURD).T
    vol=np.pi/3*np.sum(np.diff(x)*(r[:-1]**2+r[:-1]*r[1:]+r[1:]**2))
    vol-=np.pi*(x[-1]+13.)*sum((a+b)**2 for _,a,b,_ in BORES)
    return float(vol*.001)


def controls(k):
    if k!='hulusi':raise ValueError('expected hulusi')
    return ['pressure_pa','thumb_open',*[f'open_{i}' for i in range(1,7)],
            'left_drone_open','right_drone_open','reed_leak_mm2']


def panel(k):
    controls(k)
    return ('葫芦丝 · 七指孔 · 两支副管','长按送气。逐孔放开主管，拔开两侧副管塞以加入持续声，观察共享气室压力。',
            1.4,[('口压','Pa',0,2400,5,1050),('末端开孔','孔',0,7,.02,0),
                 ('左管塞','%',0,100,1,0),('右管塞','%',0,100,1,0),('簧缝漏气','mm²',0,.2,.002,LEAK)])


def motion(k,params,duration=1.2):
    n=_pose(panel(k)[3],params,duration)
    p,count,left,right,leak=params
    u=np.empty((n,11))
    u[:,0]=p;u[:,1:8]=np.clip(count-np.arange(7)[::-1],0.,1.)
    u[:,8:]=left*.01,right*.01,leak
    return u


def example(k,seconds=2.):
    u=motion(k,[v[-1] for v in panel(k)[3]],seconds)
    t=np.linspace(0.,1.,len(u))
    u[:,0]*=np.interp(t,[.018,.042,.79,.86],[0.,1.,1.05,0.])
    u[:,7]=np.interp(t,[.25,.27,.52,.54],[0.,1.,1.,0.])
    u[:,8]=np.interp(t,[.37,.39,.73,.76],[0.,1.,1.,0.])
    u[:,9]=np.interp(t,[.56,.58,.70,.72],[0.,1.,1.,0.])
    return u


def shape(z):
    # First mode of a clamped-free uniform beam used as a Rayleigh trial
    # function integrated over the actual trapezoidal planform.
    b=1.87510407
    c=(np.cosh(b)+np.cos(b))/(np.sinh(b)+np.sin(b))
    t=b*z
    phi=.5*(np.cosh(t)-np.cos(t)-c*(np.sinh(t)-np.sin(t)))
    curve=.5*b*b*(np.cosh(t)+np.cos(t)-c*(np.sinh(t)+np.sin(t)))
    return phi,curve


def dimensions(quality=Q,reed_scale=1.,length_scale=1.,set_scale=1.):
    data=np.empty((3,10))
    z=(np.arange(4096)+.5)/4096
    phi,curvature=shape(z)
    for i,(tube,reed) in enumerate(zip(BORES,TONGUES)):
        length,r,wall,offset=.001*np.array(tube)
        L,a,b,h,y0=.001*np.array(reed)
        length*=length_scale;L*=reed_scale
        width=a*(1-z)+b*z
        mass=DENSITY*L*h*np.mean(width*phi**2)
        k=E*h**3/(12*L**3)*np.mean(width*curvature**2)
        area=L*np.mean(width*phi)
        slot=L*np.mean(width)
        # Rest set is concentrated near the free end. Match area of the
        # two side slits + tip before using the midpoint deflection.
        raised=np.maximum(0.,1.-(1.-z)/.5324)**2
        edge=b+2.*L*np.mean(phi)
        equivalent=y0*(b+2*L*np.mean(raised))/edge
        data[i]=length,r,mass,k,np.sqrt(mass*k)/quality,area,edge*.46,equivalent*set_scale,slot*.46,np.hypot(1.,length-.275)
    vents=np.array([[x*.001*length_scale,r*.001,.002,np.hypot(1.,.001*x*length_scale-.275)] for x,r,_ in HOLES])
    return data,vents


def parameters(k):
    data,_=dimensions()
    return dict(kind=k,controls=controls(k),reference=REFERENCE,
        reference_scope='F(i) measured reed length, root and tip widths, tip elevation only. '
            'Thickness, vents, branch geometries, chamber and losses are engineering estimates.',
        bores_length_radius_wall_offset_mm=BORES,reed_length_widths_thickness_set_mm=TONGUES,
        vent_position_radius_angle_mm_deg=HOLES,gourd_inner_profile_mm=GOURD,chamber_cm3=chamber_cm3(),
        reed_mass_kg=data[:,2].tolist(),stiffness_N_m=data[:,3].tolist(),reed_Q=Q,
        young_Pa=E,density_kg_m3=DENSITY,feed_resistance_Pa_s_m3=RESISTANCE,
        feed_inertance_Pa_s2_m3=INERTANCE,air_kg_m3=RHO,sound_m_s=C)


@lru_cache(None)
def _native():
    src=Path(__file__).with_suffix('.c')
    tag=hashlib.sha256(platform.platform().encode()+src.read_bytes()+src.with_name('sheng.c').read_bytes()+src.with_name('reeds.c').read_bytes())
    cache=Path.home()/'.cache'/'resonantlab'/'native'
    cache.mkdir(exist_ok=True,parents=True)
    dest=cache/('gourd_'+tag.hexdigest()[:22]+'.so')
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=cache) as d:
            tmp=Path(d)/'build.so'
            subprocess.run(['cc','-fPIC','-shared','-O3','-std=c99',str(src),'-lm','-o',str(tmp)],check=True)
            tmp.replace(dest)
    lib=ct.CDLL(str(dest));p=ct.c_void_p;i=ct.c_int
    lib.gourd_size.restype=ct.c_size_t
    lib.gourd_init.argtypes=[p,p,p,p]
    lib.gourd_run.argtypes=[p,i,p,p,p,p,p,i,p,i,p]
    return lib


class Hulusi:
    def __init__(self,k,*,feedback=True,oversample=2,quality=Q,reed_scale=1.,
                 length_scale=1.,set_scale=1.,resistance=RESISTANCE,volume_cm3=None):
        controls(k)
        if volume_cm3 is None:volume_cm3=chamber_cm3()
        if (oversample not in (2,4) or not 10<=quality<=300 or not .8<=reed_scale<=1.2
            or not .85<=length_scale<=1.15 or not 0<=set_scale<=1.25 or not 1e4<=resistance<=5e6
            or not 100<=volume_cm3<=750):raise ValueError('gourd dimensions')
        self.rate=int(oversample*FS)
        self.data,self.vents=dimensions(quality,reed_scale,length_scale,set_scale)
        self.cfg=np.array([self.rate,RHO,C,volume_cm3*1.e-6,resistance,INERTANCE,feedback],float)
        for x in (self.cfg,self.data,self.vents):x.flags.writeable=False
        self.api=_native()
        self.state=ct.create_string_buffer(self.api.gourd_size())
        self.reset()

    def reset(self):
        if self.api.gourd_init(self.state,self.cfg.ctypes.data,self.data.ctypes.data,self.vents.ctypes.data):
            raise ValueError('gourd delay line range')
        self.elapsed=0

    def advance(self,ctrl):return self._run(ctrl)

    def observe_pipe(self,ctrl,pipe=1):
        if pipe not in (1,2,3) or len(ctrl)>2*RATE+1:raise ValueError('invalid monitor')
        return self._run(ctrl,monitor=pipe)

    def impedance_impulse(self,pose,pipe=1,seconds=.5):
        if pipe not in (1,2,3) or not 1/RATE<=seconds<=2.:raise ValueError('invalid probe')
        self.reset()
        u=np.tile(np.asarray(pose,float),(round(seconds*RATE)+1,1))
        response=self._run(u,probe=pipe)
        self.reset()
        return response

    def _run(self,ctrl,probe=0,monitor=0):
        u=np.ascontiguousarray(ctrl,dtype=float)
        if (u.ndim!=2 or u.shape[1]!=11 or not 2<=len(u)<=600001 or not np.isfinite(u).all() or
            np.any(u<0) or np.any(u[:,0]>2500) or np.any(u[:,1:10]>1) or np.any(u[:,10]>.2)):
            raise ValueError('invalid pressure, fingering or plug controls')
        n=len(u)-1
        audio=np.empty(n*20)
        summary=np.empty((n,len(FIELDS)));tracks=np.empty((n,3,len(TRACKS)));openings=np.empty((n,9))
        response=np.empty(n*(self.rate//RATE)) if probe else None
        diag=np.empty((n*(self.rate//RATE),2)) if monitor else None
        err=self.api.gourd_run(self.state,n,u.ctypes.data,audio.ctypes.data,summary.ctypes.data,tracks.ctypes.data,
            openings.ctypes.data,probe,None if response is None else response.ctypes.data,monitor,
            None if diag is None else diag.ctypes.data)
        if err or not all(np.isfinite(x).all() for x in (audio,summary,tracks)):
            self.reset()
            raise FloatingPointError('unstable gourd')
        self.elapsed+=n
        if probe:return self.rate,response
        r=dict(audio=audio,opening=openings,**dict(zip(FIELDS,summary.T,strict=True)),
               **dict(zip(TRACKS,tracks.transpose(2,0,1),strict=True)))
        return (r,diag) if monitor else r


def create(kind,**options):return Hulusi(kind,**options)


def apply_pose(binding,r,u):
    from pxr import Gf
    x=r['opening'][-1]
    for i,v in enumerate(x[:7],1):
        binding.set(f'Pivots/Axis{i:02}/Cup','xformOp:translate',Gf.Vec3d(0.,0.,.006*float(v)))
    for i,v in enumerate(x[7:],1):
        binding.set(f'Plugs/Stopper{i}','xformOp:translate',Gf.Vec3d(.012*float(v),0.,0.))
    for i,d in enumerate(r['tongue_m'][-1],1):
        part=f'Pipes/Stem_{i:02}/Tongue'
        pts=binding.initial(part).copy()
        z=(pts[:,0]-pts[:,0].min())/np.ptp(pts[:,0])
        pts[:,2]-=d*shape(z)[0]
        binding.deform(part,pts)
