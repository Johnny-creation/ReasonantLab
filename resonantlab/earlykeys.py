"""Early keyboard actions with independent wire states and a shared plate."""
import ctypes as ct
from functools import lru_cache
import hashlib,json,platform,subprocess,tempfile
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
KINDS=('harpsichord','clavichord')
RATE,FS,N,P=2400,48000,51,30
FIELDS=('reaction','action_m','action_m_s','contact_N','impulse_Ns',
        'bridge_m','flex_m','escaped','returned','tension_N','wire_m','other_m','bypass')

@lru_cache(None)
def _lib():
    src=HERE/'earlykeys.c'
    h=hashlib.sha256((platform.platform()+platform.machine()).encode()+src.read_bytes()).hexdigest()
    base=Path.home()/'.cache'/'resonantlab'/'native'
    base.mkdir(parents=True,exist_ok=True)
    file=base/('early_'+h[:22]+'.so')
    if not file.exists():
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            dst=Path(tmp)/'native.so'
            subprocess.run(['cc','-O3','-std=c99','-fPIC','-shared',str(src),'-o',str(dst),'-lm'],check=True)
            dst.replace(file)
    lib=ct.CDLL(str(file));p,i=ct.c_void_p,ct.c_int
    for name,args,result in [('early_size',[],ct.c_size_t),('early_init',[p,i,i,p,p,p,p],None),
                             ('early_run',[p,i,p,p,p,p],i),('early_observe',[p,p],None)]:
        f=getattr(lib,name);f.argtypes=args;f.restype=result
    return lib

def controls(kind):
    if kind not in KINDS:raise ValueError(kind)
    return [f'key_{i+1:02d}_m' for i in range(N)]

def design(kind):
    controls(kind)
    return json.loads((HERE/f'earlykeys_{kind}.json').read_text())

def board(data):
    """Mapped simply-supported orthotropic plate. Acoustic radiation quadrature."""
    m=data['plate_model']
    w=np.sqrt(m['omega2'])
    return (np.ascontiguousarray(np.c_[m['omega2'],w*m['alpha'],np.ones(P),m['radiation']],float),
            np.ascontiguousarray(m['ports'],float))

class Instrument:
    def __init__(self,kind,*,tension_scale=1.,coupling=1.,substeps=2,blade_mm=None,overhang_mm=None):
        self.kind=kind
        self.data=d=design(kind)
        self.clav=kind==KINDS[1]
        self.substeps=substeps
        if type(substeps)!=int or substeps not in (2,4,8):raise ValueError('substeps')
        if self.clav and (blade_mm is not None or overhang_mm is not None):raise ValueError('no plectrum')
        a=d['action']
        if blade_mm is not None:a['blade_thickness_m']=.001*blade_mm
        if overhang_mm is not None:a['overhang_m']=.001*overhang_mm
        if not .0002<=a['blade_thickness_m']<=.00062 or not .0001<=a['overhang_m']<=.00075 or not 0<=coupling<=1:
            raise ValueError('parameters')
        ts=np.broadcast_to(np.asarray(tension_scale,dtype=float),(N,))
        if not np.all((.75<=ts)&(ts<=1.2)):raise ValueError('string tension')
        rows=[[z['ratio'],z['diameter_m'],z['kg_m'],z['axial_N'],z['EI_Nm2'],
               z['tension_N']*t,z['unison_ratio'] or 1.,z['left_m'],z['right_m']]
              for z,t in zip(d['keys'],ts)]
        settings=[a[k] for k in ('gap_m','effective_mass_kg','action_drag_Ns_m','blade_length_m',
                    'blade_E_Pa','blade_width_m','blade_thickness_m','overhang_m',
                    'tangent_contact_N_m','tangent_dashpot_Ns_m')]+[coupling]
        self.params=[np.ascontiguousarray(v,float) for v in (settings,rows,*board(d))]
        assert [p.shape for p in self.params]==[(11,),(N,9),(P,4),(N,P)]
        self.lib=_lib();self.mem=ct.create_string_buffer(self.lib.early_size())
        self.reset()
    def reset(self):
        self.lib.early_init(self.mem,self.clav,self.substeps,*[v.ctypes.data for v in self.params])
        self.elapsed=0
    def observe(self):
        a=np.empty((N,2,2,25))
        self.lib.early_observe(self.mem,a.ctypes.data)
        return a
    def advance(self,knots):
        u=np.ascontiguousarray(knots,float)
        if (u.ndim!=2 or u.shape[1]!=N or not 2<=len(u)<=600001 or
            not np.all((0.<=u)&(u<=np.nextafter(.011,np.inf)))):raise ValueError('51 finite key travels in [0,11] mm')
        n=len(u)-1
        audio=np.empty(20*n,dtype=np.float32);plate=np.empty((n,P))
        dyn=np.zeros((n,N,len(FIELDS)))
        err=self.lib.early_run(self.mem,n,*[v.ctypes.data for v in (u,audio,dyn,plate)])
        if err or not np.isfinite(dyn).all():
            loc=self.elapsed+err;self.reset()
            raise FloatingPointError(f'keyboard out of working range at {loc}')
        self.elapsed+=n
        return dict(audio=audio,vibration=plate,**{k:dyn[:,:,i] for i,k in enumerate(FIELDS)})

def create(kind,**opts):return Instrument(kind,**opts)

def panel(kind):
    controls(kind)
    clav=kind==KINDS[1]
    return ('金属触头 · 双列黄铜弦 · 云杉音板' if clav else '顶杆 · 弹性拨子 · 弦列与音板',
            '维持触弦后继续加压，比较音高。' if clav else '浅按可不脱弦，松键后回舌让过琴弦。',
            2. if clav else 1.,[
                ('琴键','',1,N,1,28),('键程','mm',1,9,.1,5.4 if clav else 8.),
                ('下键时间','ms',12,180,1,32),('保持时间','ms',40,730,5,460),
                ('再压深度','mm',0.,2.,.1,1.4) if clav else ('复奏间隔','ms',50,300,5,120)])

def _ramp(t,a,h):
    return .5-.5*np.cos(np.pi*np.clip((t-a)/h,0.,1.))

def motion(kind,params,duration=1.2):
    controls(kind)
    a,depth,speed,hold,end=params
    if (not np.isfinite(params).all() or a!=int(a) or not 1<=a<=N or
        speed<=0 or hold<=0 or depth<0 or end<0 or not 0<duration<=250):
        raise ValueError('Invalid key, duration or travel')
    t=np.arange(1+round(RATE*duration))/RATE
    u=np.zeros((len(t),N));x=u[:,int(a)-1];h=speed*.001
    release=.02+h+hold*.001
    x[:]=depth*.001*(_ramp(t,.02,h)-_ramp(t,release,.045))
    if kind==KINDS[1]:
        x+=end*.001*(_ramp(t,.02+h+hold*.00040,hold*.00025)-_ramp(t,release,.045))
    else:
        restart=release+end*.001
        x+=depth*.001*(_ramp(t,restart,h)-_ramp(t,restart+h+.10,.045))
    return u

def example(kind,seconds=2.):
    controls(kind)
    t=np.arange(1+round(seconds*RATE))/RATE
    u=np.zeros((len(t),N))
    for k,on,duration in [(12,.015,.41),(19,.042,.26),(28,.05,.42),(31,.184,.185),
                        (36,.363,.36),(35,.55,.21),(31,.738,.32),(28,.92,.36),(24,1.11,.22),
                        (21,1.26,.36),(24,1.355,.32),(28,1.42,.27),(33,1.503,.31)]:
        h=(.025 if kind==KINDS[0] else .021)
        z=_ramp(t,on,h)-_ramp(t,on+duration,.040)
        u[:,k]=z*(.008 if kind==KINDS[0] else .0058)
        if k==28 and kind==KINDS[1]:
            u[:,k]+=.001*z*np.sin(2*np.pi*4.1*(t-on))**2*_ramp(t,on+.04,.05)
    return u

def apply_pose(binding,r,u):
    """Map resolved mechanics to the metric stage at this block end."""
    from pxr import Gf
    from scipy.interpolate import CubicSpline
    g=binding.inst.core
    d=g.data;a=d['action'];Z=d['plane_m']
    shape=g.observe()
    for i,k in enumerate(d['keys']):
        tx=k['contact_x'];ty=k['contact_y']
        key=f'Keys/K{i+1:02d}';act=f'Actions/A{i+1:02d}'
        rise=r['action_m'][-1,i]
        angle=float(np.degrees(np.arcsin(rise/(ty-k['fulcrum_y']))))
        binding.set(key,'xformOp:rotateXYZ',Gf.Vec3f(angle,0.,0.))
        binding.set(act,'xformOp:translate',Gf.Vec3d(tx,ty,Z+rise))
        if not g.clav:
            part=act+'/Plectrum'
            v=binding.initial(part).copy().reshape(9,4,3)
            s=np.linspace(0,1,9)[:,None]
            flex=r['flex_m'][-1,i]
            # Cubic Euler-Bernoulli cantilever and shortening. On descent
            # the spring tongue folds back, preventing a second pluck.
            v[:,:,2]-=flex*.5*s*s*(3.-s)
            shrink=.6*flex*flex/a['blade_length_m']
            when_down=r['bypass'][-1,i] and rise<a['gap_m']+.0013 and r['action_m_s'][-1,i]<0.
            if when_down:
                shrink+=a['overhang_m']+.0007
                v[:,:,2]+=.0025*s
            v[:,:,0]-=shrink*s
            binding.deform(part,v.reshape(-1,3))
        for w in range(a['wire_rows']):
            for j in range(2):
                part=f'Wires/W{i+1:02d}_{w}_{j}'
                v=binding.initial(part).copy().reshape(25,-1,3)
                v[:,:,2]+=shape[i,w,j,:,None]
                if not g.clav:v[:,:,0]+=shape[i,1,j,:,None]
                binding.deform(part,v.reshape(-1,3))
    v=binding.initial('Case/Board').copy()
    if not hasattr(binding,'early_basis'):
        x0,y0,w,*_=d['board'];xs,ys=d['board_back']
        dx=(v[:,0]-x0)/w;dy=(v[:,1]-y0)/(CubicSpline(xs,ys,bc_type='clamped')(v[:,0])-y0)
        m,n=np.meshgrid(np.arange(1,10),np.arange(1,12))
        F=np.sin(np.pi*dx[:,None]*m.ravel())*np.sin(np.pi*dy[:,None]*n.ravel())
        binding.early_basis=F@np.array(d['plate_model']['coefficients'])
    v[:,2]+=binding.early_basis@r['vibration'][-1]
    binding.deform('Case/Board',v)

    # Each bridge foot moves relative to its local support on the board.
    foot=(np.asarray(d['plate_model']['ports'])@r['vibration'][-1])
    cap=r['bridge_m'][-1]
    v=binding.initial('Case/Bridge').copy().reshape(N+2,5,3)
    v[:,:2,2]+=np.pad(foot,1,mode='edge')[:,None]
    v[:,2:,2]+=np.pad(cap,1,mode='edge')[:,None]
    binding.deform('Case/Bridge',v.reshape(-1,3))
