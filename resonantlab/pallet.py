"""Pressure, moving bellows, reeds and air paths. SI except named controls."""
from functools import lru_cache
import ctypes as ct,hashlib,platform,subprocess,tempfile
from pathlib import Path
import numpy as np

RATE=2400
FS=48000
KINDS=('harmonica','accordion','melodica')
# Compact double-action diatonic instrument with seven treble and two bass buttons.
# Length from rivet to tip, unloaded free length, mm. No oscillator-frequency table.
LENGTHS={
 'harmonica':[[16.25,15.57],[14.75,13.44],[13.56,12.19],[11.81,11.12],[10.47,10.21],
              [9.74,9.21],[8.52,8.74],[7.69,8.04],[7.02,7.44],[6.11,6.54]],
 'accordion':[[26.8,25.3],[24.2,23.1],[21.95,20.6],[19.4,18.4],[17.5,16.8],[16.2,15.35],
              [14.45,14.85],[33.5,31.6],[29.9,28.4]],
 'melodica':[[x] for x in (17.7,17.19,16.72,16.23,15.78,15.31,14.88,14.46,14.03,13.64,
                            13.25,12.9,12.49,12.16,11.78,11.47,11.11,10.82,10.52,10.19,9.92,
                            9.64,9.39,9.11,8.85)]}
# Thickness mm, tongue width mm, Young modulus, density, Q, initial gap mm, side clearance mm
MATERIAL={'harmonica':(.131,2.08,106.e9,8540.,115.,.23,.023),
          'accordion':(.20,3.1,198.e9,7850.,104.,.365,.034),
          'melodica':(.151,2.55,105.e9,8440.,100.,.27,.028)}
# Chamber m³, bellows area m², source resistance & inertance, leak, duct length and bore area
MANIFOLD={'harmonica':(44.e-6,0.,3.5e5,82.,.00000012,.029,31.e-6),
          'accordion':(.00252,.020,0.,0.,.0000007,.043,66.e-6),
          'melodica':(.00017,0.,9.e5,320.,.00000022,.041,37.e-6)}
AUX=('reaction','vibration','supply_m3_s','flow_m3_s','leak_m3_s','balance_m3_s',
     'energy_j','compression_m','bellows_N','work_j','loss_j')
TONGUE=('tongue_m','speed_m_s','gap_m','jet_m3_s','valve','stored_j')
PORT=('port_m3_s','drop_pa','opening','conductance')
def controls(kind):
    head='bellows_mm_s' if kind=='accordion' else 'pressure_pa'
    return [head]+[('mouth_' if kind=='harmonica' else 'valve_')+str(i+1) for i in range(len(LENGTHS[kind]))]+['leak_mm2']

def panel(kind):
    label={'harmonica':'十孔 · 吹吸双簧 · 共用口腔','accordion':'风箱 · 风门与止回片 · 双向钢簧',
           'melodica':'吹管 · 25 个琴键与气阀 · 黄铜簧'}[kind]
    note={'harmonica':'按住送气，负压吸气。改变孔位、覆盖宽度与漏气。',
          'accordion':'正速度合拢，负速度拉开。行程到端点后请反向。8、9 为低音。',
          'melodica':'按住送气，改变键程或再开一键，观察共用风道压降。'}[kind]
    n=len(LENGTHS[kind])
    source=('风箱合拢速度','mm/s',-65,65,.5,8) if kind=='accordion' else ('口压','Pa',-2000 if kind=='harmonica' else 0,2000,5,800)
    return label,note,5.,[source,('孔位' if kind=='harmonica' else '键位','',1,n,.05 if kind=='harmonica' else 1,3),
             ('覆盖宽度','孔',.2,3.,.05,.83) if kind=='harmonica' else ('键程','%',0,100,1,96),
             ('邻孔开度' if kind=='harmonica' else '相邻键程','%',0,100,1,0),('额外漏气','mm²',0,12,.1,0)]
def motion(kind,params,duration=1.2):
    s,idx,gate,other,leak=params
    n=len(LENGTHS[kind])
    out=np.zeros((1+round(duration*RATE),n+2))
    out[:,0]=s;out[:,-1]=leak
    if kind=='harmonica':
        out[:,1:-1]=np.clip((gate+1.)/2-abs(1+np.arange(n)-idx),0,1)
    else:out[:,int(idx)]=gate/100.
    j=1+round(idx)%n
    out[:,j]=np.maximum(out[:,j],other/100.)
    return out

def example(kind,seconds=2.):
    n=len(LENGTHS[kind])
    t=np.linspace(0,1,1+round(seconds*RATE))
    u=np.zeros((len(t),n+2))
    a=9. if kind=='accordion' else 910.
    u[:,0]=a*np.interp(t,[0,.01,.048,.41,.49,.86,.94,1],[0,0,1,1,1 if kind=='melodica' else -1,
                .93 if kind=='melodica' else -1,0,0])
    for j,start,end in [(2,.012,.31),(4,.26,.71),(3,.64,.96),(8 if kind=='accordion' else 5,.70,.88)]:
        u[:,j]=np.interp(t,[start,start+.012,end-.012,end],[0,1,1,0])
    return u

def parameters(kind,*,gap_scale=1.,inertia_scale=1.,q_scale=1.,thickness_scale=1.,length_scale=1.):
    h,w,E,rho,Q,gap,clear=MATERIAL[kind]
    V,S,R,M,leak,duct,aperture=MANIFOLD[kind]
    if not(.35<=gap_scale<=2. and 0<=inertia_scale<=3. and .3<=q_scale<=1.4 and
           .8<=thickness_scale<=1.25 and .85<=length_scale<=1.25):raise ValueError('outside reed study range')
    h*=.001*thickness_scale;w*=.001
    length=np.array(LENGTHS[kind])*.001*length_scale
    m=.25*length*w*h*rho
    omega=(1.875104**2)*h/length**2*np.sqrt(E/(12*rho))
    data=np.empty((*m.shape,9))
    data[:,:,0]=m;data[:,:,1]=m*omega**2;data[:,:,2]=m*omega/(Q*q_scale)
    data[:,:,3]=.3915*w*length
    data[:,:,4]=gap*.001*gap_scale*(length/length.mean())**1.15
    data[:,:,5]=.59*(w+.783*length)*np.sqrt(2./1.204)
    data[:,:,6]=np.array([1.,-1.])[:length.shape[1]]
    data[:,:,7]=clear*.001;data[:,:,8]=length
    return data,np.array([V,S,R,M,leak,inertia_scale*1.204*duct/aperture,1.45e5])

@lru_cache(None)
def native():
    src=Path(__file__).resolve().with_suffix('.c')
    tag=hashlib.sha256(src.read_bytes()+platform.platform().encode()).hexdigest()[:20]
    dst=Path.home()/'.cache/resonantlab/native'/('pallet_'+tag+'.so')
    dst.parent.mkdir(parents=True,exist_ok=True)
    if not dst.is_file():
        with tempfile.TemporaryDirectory(dir=dst.parent) as d:
            tmp=Path(d)/'w.so'
            subprocess.run(['cc','-O3','-std=c99','-fPIC','-shared',str(src),'-o',str(tmp),'-lm'],check=True)
            tmp.replace(dst)
    api=ct.CDLL(str(dst));p,i=ct.c_void_p,ct.c_int
    api.wind_size.restype=ct.c_size_t
    api.wind_init.argtypes=[p,i,i,i,i,p,p];api.wind_init.restype=None
    api.wind_run.argtypes=[p,i,p,p,p,p,p];api.wind_run.restype=i
    return api
class Reeds:
    def __init__(self,kind,*,substeps=2,**params):
        if substeps not in (2,4,8):raise ValueError('invalid substeps')
        self.kind=kind;self.substeps=substeps
        self.data,self.par=parameters(kind,**params)
        self.n,self.nr=self.data.shape[:2]
        self.api=native();self.state=ct.create_string_buffer(self.api.wind_size())
        self.reset()
    def reset(self):
        self.api.wind_init(self.state,KINDS.index(self.kind),self.n,self.nr,self.substeps,
                           self.data.ctypes.data,self.par.ctypes.data)
    def advance(self,u):
        a=np.ascontiguousarray(u,dtype=float)
        n=len(a)-1
        if not 0<n<=60000 or a.shape!=(n+1,self.n+2) or not np.isfinite(a).all():raise ValueError('invalid control')
        if (np.max(abs(a[:,0]))>(80 if self.kind=='accordion' else 2400) or
            (self.kind=='melodica' and np.min(a[:,0])<0) or np.min(a[:,1:])<0 or
            np.max(a[:,1:-1])>1 or np.max(a[:,-1])>20):raise ValueError('invalid airflow controls')
        y=np.empty(n*20);m=np.zeros((n,len(AUX)))
        r=np.empty((n,self.n,self.nr,len(TONGUE)))
        p=np.empty((n,self.n,len(PORT)))
        if self.api.wind_run(self.state,n,*[v.ctypes.data for v in [a,y,m,r,p]]):
            self.reset()
            raise FloatingPointError('excessive reed motion or chamber pressure')
        return dict(audio=y,**dict(zip(AUX,m.T)),**dict(zip(TONGUE,np.moveaxis(r,-1,0))),**dict(zip(PORT,np.moveaxis(p,-1,0))))
def create(kind,**params):return Reeds(kind,**params)


def apply_pose(binding,r,u):
    from pxr import Gf
    k=binding.kind
    def move(part,z):binding.set(part,'xformOp:translate',Gf.Vec3d(0,0,float(z)))
    if k=='accordion':
        x=float(r['compression_m'][-1])
        for part,amount in [('Left',x),('Pleats',x*.5)]:
            binding.set(part,'xformOp:translate',Gf.Vec3d(amount,0,0))
        binding.set('Pleats','xformOp:scale',Gf.Vec3f(1.-x/.126,1.,1.))
    for j,val in enumerate(r['opening'][-1]):
        pre='Left/' if k=='accordion' and j>=7 else ''
        if k!='harmonica':
            move((pre if k=='accordion' else 'Keys/')+'Key_'+str(j),-val*(.0043 if k=='accordion' else .00185))
        for t,travel in enumerate(r['tongue_m'][-1,j]):
            part=pre+'Valve_'+str(j)+'/Leaf_'+str(t)
            pts=binding.initial(part).copy()
            length=pts[:,1].max()
            frac=pts[:,1]/length
            pts[:,2]-=travel*.5*(3-frac)*frac**2
            binding.deform(part,pts)
            if k=='accordion':
                plate=part+'_Check'
                original=binding.initial(plate,'xformOp:translate')
                diff=(1-2*t)*r['valve'][-1,j,t]*.0018
                binding.set(plate,'xformOp:translate',Gf.Vec3d(*map(float,original-[0,0,diff])))
