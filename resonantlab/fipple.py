"""Duct flute and small Bourdon rank. No samples or pitch targets in the forward path."""
from __future__ import annotations
from functools import lru_cache
import hashlib, platform, ctypes as ct, tempfile, subprocess
from pathlib import Path
import numpy as np

RATE, FS=2400,48000
KINDS=('recorder','pipe_organ')
RHO,C=1.204,343.4
RECORDER_THROAT_MM=.60
REFERENCES={
 'recorder':'https://en.natmus.dk/fileadmin/user_upload/Editor/natmus/musikmuseet/Dokumenter/sopraninoblokfloejte.pdf',
 'pipe_organ':'https://doi.org/10.3390/s24061962'}
# A reduced axisymmetric machining profile through selected stations of
# Copenhagen 2009-3. Dimensions in mm. The window is at x=37..41.
BORE=np.array([[0,12],[37,11.87],[50,12.15],[60,12.45],[90,12.35],[120,12.15],
               [140,11.70],[160,11.55],[180,11.4],[200,11.2],[230,10.95],[250,10.65],
               [270,10.4],[280,10.5],[282,11.5]],float)
SHELL=np.array([[0,18],[9,24.7],[25,23.4],[37,22.7],[75,19.05],[100,17.35],[125,16.5],
                [150,15.6],[197,14.7],[230,15.6],[250,17.0],[265,20.6],[275,25.1],[282,31]],float)
HOLES=np.array([[117,4.6,5],[126,4.8,5.2],[143,5.1,5.4],[162,5.2,5.7],
                [181.5,5.5,5.8],[200.5,5.4,6],[218,5.6,6.3],[237,4.4,4.8]],float)
# Organ voice I based on Gdańsk Bourdon. The rest are construction estimates.
# Manual cut list, as built. Stoppers and nozzles scale more slowly.
LENGTH=np.array([710,669,630,592,558,526,495,467,440,414,390,367,346],float)
WIDTH=np.array([55,53,51,49,47,45,43,41,40,39,38,37,36],float)
DEPTH=np.array([68,66,64,62,60,58,56,54,52,50,48,46,44],float)
CUT=np.array([18,17.3,16.8,16.2,15.5,15,14.5,14,13.5,13,12.5,12,11.5],float)
SLOT=np.array([.50,.50,.50,.50,.49,.49,.48,.48,.47,.47,.46,.45,.45])
TRACE=('reaction','vibration','jet_m_s','mic_mean_sq_Pa2','branch_flow_m3_s','valve',
       'stored_J','jet_work_J','edge_loss_J','passive_loss_J','residual_J','source_Pa_s')
def controls(kind):
    if kind==KINDS[0]:return ['breath_pa','thumb_open']+[f'finger_{i}_open' for i in range(1,8)]+['lip_bias_m','leak_m2']
    if kind==KINDS[1]:return ['bellows_pa']+[f'key_{i+1:02}_m' for i in range(13)]+['regulator']
    raise ValueError(kind)
def radius(x):return .5*np.interp(x,*BORE.T)
def outer(x):return .5*np.interp(x,*SHELL.T)

def panel(kind):
    if kind==KINDS[0]:
        return ('风道 · 斜刃 · 八个指孔','保持吹气，逐渐放开尾端指孔或调高吹压。',2.,
            [('吹压','Pa',0,1300,1,260),('末端开孔','孔',0,7,.05,0),
             ('拇指孔开度','%',0,100,1,0),('刃口偏移','mm',-.4,.4,.01,0),('漏气面积','mm²',0,2,.01,0)])
    if kind==KINDS[1]:
        return ('共享风室 · 键阀 · 13 支木质闭管','持续送风，调整两个键的下沉量。关闭气阀后仍有余振。',3.,
            [('供气压力','Pa',0,1200,1,700),('第一键','',1,13,1,1),('键程','mm',0,9,.1,8),
             ('第二键','',1,13,1,6),('第二键程','mm',0,9,.1,0)])
    raise ValueError(kind)
def motion(kind,params,duration):
    p,i,v,j,w=params
    if kind=='pipe_organ' and not (1<=i<=13 and 1<=j<=13 and int(i)==i and int(j)==j):
        raise ValueError('select keys 1 through 13')
    u=np.zeros((round(duration*RATE)+1,len(controls(kind))))
    u[:,0]=p
    if kind==KINDS[0]:
        u[:,1]=v*.01;u[:,2:9]=np.clip(i-np.arange(6,-1,-1),0,1)
        u[:,9:]=[j*.001,w*1e-6]
    else:
        u[:,14]=1.;u[:,int(i)]=.001*v
        u[:,int(j)]=np.maximum(u[:,int(j)],.001*w)
    return u
def example(kind,seconds=2.):
    t=np.linspace(0,1,round(seconds*RATE)+1)
    u=motion(kind,[a[-1] for a in panel(kind)[3]],seconds)
    u[:,0]*=np.interp(t,[.02,.065,.8,.84],[0,1,1,0])
    if kind==KINDS[0]:
        u[:,8]=np.interp(t,[.25,.28,.7,.72],[0,1,1,0])
        u[:,7]=np.interp(t,[.41,.43,.53,.55,.64,.66],[0,.5,.5,1,1,0])
    else:
        u[:,1]*=np.interp(t,[.03,.06,.44,.46,.68,.70,.79,.80],[0,1,1,0,0,1,1,0])
        u[:,6]=np.interp(t,[.25,.27,.8,.82],[0,.008,.008,0])
        u[:,10]=np.interp(t,[.51,.53,.66,.68],[0,.007,.007,0])
    return u
def parameters(kind):
    meta=dict(geometry_units='mm',source=REFERENCES[kind],rho_kg_m3=RHO,c_m_s=C,
              signals=controls(kind),trace=TRACE,viscosity_Pa_s=1.81e-5,
              gain_exponent_cap=4.9,convective_fraction=.46 if kind=='recorder' else .4,
              mouth_extra_mm=RECORDER_THROAT_MM if kind=='recorder' else 5.,
              solver_hz_default=96000,edge_contraction=.6)
    if kind==KINDS[0]:
        meta.update(bore_x_d=BORE.tolist(),exterior_x_d=SHELL.tolist(),ports_x_dy_dx=HOLES.tolist(),
            flue_mm=[37.,9.,1.7],window_mm=[4.,9.],edge_offset_mm=.20,
            distal_twin='one open path and one permanently sealed alternative')
    else:
        meta.update(rank_length=LENGTH.tolist(),inner_width=WIDTH.tolist(),inner_depth=DEPTH.tolist(),
            nozzle_height=SLOT.tolist(),cutup=CUT.tolist(),wall=10,foot=80,stopper_depth=30,
            chamber_m3=.044,regulator_m3_s_Pa=.000025,valve_full_open_m2=.00015,
            key_full_travel_mm=9,valve_servo_s_inv=2*np.pi*65,
            edge_offset_mm=.14,flue_depth_mm=10,pipe_spacing_mm=86)
    return meta
def _plan(kind,idx):
    # Columns in the shared waveguide format: x, bore radius, port radius,
    # chimney length, inner correction, series path correction, copies,
    # fingering column, embouchure flag. Length columns in metres.
    organ=kind=='pipe_organ'
    if not organ:
        # The rigid block forms the upstream wall of the short window.
        x=sorted([37.,41.,60.,90.,*HOLES[:,0],250.,270.,282.])
        r=radius(x);width=9.;W=4.;h=1.7;length=37.;bias=.20
    else:
        W=CUT[idx];width=WIDTH[idx];h=SLOT[idx];length=10.;bias=.14
        x=np.r_[0.,np.linspace(.5*W,LENGTH[idx],10)]
        r=np.repeat(np.sqrt(width*DEPTH[idx]/np.pi),len(x))
    p=np.zeros((len(x),9))
    p[:,0]=.001*(np.asarray(x)-x[1]);p[:,1]=.001*r
    p[1,2]=.001*np.sqrt(W*width/np.pi);p[1,3]=.001*(5. if organ else RECORDER_THROAT_MM)
    p[1,4]=p[1,2]*.70;p[1,6]=1;p[1,8]=1
    if not organ:
        for n,(a,b,c) in enumerate(HOLES,1):
            row=p[x.index(a)]
            j=.5*np.sqrt(b*c);ratio=j/radius(a)
            chimney=outer(a)-radius(a)
            inner=j*np.polyval((.502,-1.640,2.138,-1.566,-.095,.822),ratio)
            extra=j*ratio/(8*(1+.207*ratio**3))
            series=(-.35+.06*np.tanh(2.7*chimney/j))*j*ratio**2
            row[2:8]=[j*.001,.001*(chimney+extra),.001*inner,.001*series,1,n]
    return p,W*.001,h*.001,bias*.001,12*1.81e-5*length*.001/(h*.001)**2,width*h*1.e-6

@lru_cache(None)
def _native():
    src=Path(__file__).with_suffix('.c')
    tag=hashlib.sha256(platform.platform().encode()+src.read_bytes()+src.with_name('flutes.c').read_bytes())
    cache=Path.home()/'.cache'/'resonantlab'/'native'
    cache.mkdir(exist_ok=True,parents=True)
    dest=cache/('fipple_'+tag.hexdigest()[:22]+'.so')
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=cache) as d:
            tmp=Path(d)/'build.so'
            subprocess.run(['cc','-fPIC','-shared','-O3','-std=c99',str(src),'-lm','-o',str(tmp)],check=True)
            tmp.replace(dest)
    lib=ct.CDLL(str(dest));p=ct.c_void_p;i=ct.c_int
    lib.bank_size.restype=ct.c_size_t
    lib.bank_init.argtypes=[p,i,p,p,p]
    lib.bank_run.argtypes=[p,i,p,p,p,p,i,p]
    return lib
class Pipes:
    def __init__(self,kind,*,oversample=2,loss=1.,feedback=1.,span=1.,height=1.,bias=0.,throat=1.):
        controls(kind)
        if not (oversample in (2,4) and .6<=loss<=2 and 0<=feedback<=2 and
                .9<=span<=1.1 and .6<=height<=1.5 and -.001<=bias<=.001 and .4<=throat<=4):
            raise ValueError('physical parameters outside working range')
        self.kind=kind;self.organ=kind=='pipe_organ';self.fs=int(FS*oversample)
        self.voices=13 if self.organ else 1
        self.constants=np.zeros((self.voices,17))
        self.profile=np.zeros((self.voices,40,9))
        self.count=np.zeros(self.voices,dtype=np.int32)
        for i in range(self.voices):
            p,W,h,y,R,S=_plan(kind,i)
            p[:,0]*=span;p[1,3]*=throat
            self.profile[i,:len(p)]=p;self.count[i]=len(p)
            self.constants[i]=[self.fs,RHO,C,W,feedback,loss,0,0,0,0,2.5e-5,.044/(RHO*C*C),
                               h*height,y+bias,R/(height*height),S*height,.40 if self.organ else .46]
        self._lib=_native()
        self.state=ct.create_string_buffer(self._lib.bank_size())
        self.reset()
    def reset(self):
        if self._lib.bank_init(self.state,int(self.organ),self.count.ctypes.data,self.profile.ctypes.data,
                               self.constants.ctypes.data):
            raise ValueError('pipe geometry exceeds delay-line range')
    def _advance(self,u,probe=-1):
        x=np.ascontiguousarray(u,float)
        if x.ndim!=2 or x.shape[1]!=len(controls(self.kind)) or not 2<=len(x)<=600001:
            raise ValueError('control knots')
        lo,hi=(np.zeros(15),np.r_[1800,np.full(13,.001*9),1.5]) if self.organ else (
            np.r_[np.zeros(9),-.001,0], np.r_[1800,np.ones(8),.001,3e-6])
        if not np.isfinite(x).all() or np.any(x>hi) or np.any(x<lo):raise ValueError('controls outside range')
        n=len(x)-1
        tr=np.zeros((n,self.voices,len(TRACE)))
        chest=np.zeros((n,2))
        out=np.empty(n*20)
        if not isinstance(probe,(int,np.integer)) or not -1<=probe<self.voices:raise ValueError('probe')
        obs=np.empty(n*(self.fs//RATE)) if probe!=-1 else None
        status=self._lib.bank_run(self.state,n,x.ctypes.data,out.ctypes.data,tr.ctypes.data,
            chest.ctypes.data,probe,obs.ctypes.data if obs is not None else None)
        if status or not np.isfinite(out).all() or not np.isfinite(tr).all():
            self.reset()
            raise FloatingPointError(f'pipe numeric range at {status}')
        r=dict(audio=out,chest_pa=chest[:,0],total_m3_s=chest[:,1])
        r.update({name:tr[:,:,i] for i,name in enumerate(TRACE)})
        if not self.organ:r['opening']=x[1:,1:9].copy()
        if obs is not None:r['probe']=obs
        return r
    def advance(self,u):
        return self._advance(u)
def create(kind,**opts):return Pipes(kind,**opts)
def impulse(kind,idx=0,openings=0.,seconds=.35,**cfg):
    v=Pipes(kind,**cfg)
    if not isinstance(idx,(int,np.integer)) or not 0<=idx<v.voices:raise ValueError('pipe index')
    x=np.zeros((round(seconds*RATE)+1,len(controls(kind))))
    if not v.organ:x[:,1:9]=openings
    return v.fs,v._advance(x,idx)['probe']
def port_angle(i):
    return np.pi if i==0 else 14*np.pi/48 if i==7 else 0.

def apply_pose(binding,r,u):
    from pxr import Gf
    if binding.kind=='recorder':
        for i,x in enumerate(u[-1,1:9]):
            name='Ports/Finger'+str(i)
            a=port_angle(i)
            binding.set(name,'rl:opening',float(x))
            binding.set(name,'xformOp:translate',Gf.Vec3d(0.,.006*x*np.sin(a),.006*x*np.cos(a)))
    else:
        for i,depth in enumerate(u[-1,1:14]):
            binding.set(f'Manual/Key{i+1:02}','xformOp:rotateX',float(depth*180/(np.pi*.135)))
            binding.set(f'Chest/Pallet{i+1:02}','xformOp:translate',
                Gf.Vec3d(0.,0.,-.005*float(r['valve'][-1,i])))
        binding.set('Reservoir/Top','xformOp:translate',Gf.Vec3d(0,0,1.1e-5*float(r['chest_pa'][-1])))

