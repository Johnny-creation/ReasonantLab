"""A fretless qin and a full array of 34 vertical strings on a common board."""
import ctypes as ct
import hashlib,platform,subprocess,tempfile
from pathlib import Path
from functools import lru_cache
import numpy as np
from scipy.linalg import eigh
from scipy.interpolate import PchipInterpolator
from .strings7 import RATE,FS,PLUCK

NP=96
COUNTS={'guqin':7,'harp':34}
# Full active string dimensions. Regency kit table (p.18), reversed low to high.
HARP_M=.0254*np.array([5.25,5.75,6.25,6.875,7.5,8.125,8.875,9.75,10.625,11.625,
        12.75,13.875,15,16.375,17.625,19.125,20.75,22.375,24,25.75,27.5,29.375,
        31.25,33.25,35.125,37,38.875,40.625,42.5,44.25,45.875,47.5,49.25,50.75])[::-1]
HARP_D=.0254*np.repeat([.025,.032,.036,.040,.050,.060],[5,4,4,4,4,6])[::-1]
HARP_T=np.array([159.2311,168.6917,170.024,153.1722,155.2909,155.1041,155.8311,138.782,
      158.3942,179.8506,180.8981,201.3234,224.1265,171.8635,169.1393,185.121,202.7229,
      125.2462,134.0524,143.441,155.9987,119.0138,128.2993,136.4966,127.3677,105.9179,
      112.3736,117.31,110.3613,72.3129,76.5565,71.018,75.7334,79.5451])
QIN_T=np.array([83.17813,85.49301,83.85373,83.04509,86.67595,84.66659,84.38987])
QIN_WIDTH=PchipInterpolator([-.055,0,.088,.131,.165,.212,.258,.299,.385,.594,.646,.661,
          .741,.752,.797,.818,.874,1.056,1.131,1.164],
    .5*np.array([.171,.171,.167,.168,.159,.159,.188,.190,.188,.181,.18,.168,.164,
                .172,.172,.158,.155,.144,.134,.134]))
HUI=np.array([1/8,1/6,1/5,1/4,1/3,2/5,1/2,3/5,2/3,3/4,4/5,5/6,7/8])*1.131
# Unit tangent in the XZ plane of the inclined harp board and its outward normal.
STEP=np.hypot(.0155,.029)
A=.0155/STEP;B=.029/STEP
X0,Z0=.102,.153
# Axial span, x-coordinate of first point, depth, top/back, rho, Ex, Ey, G, cavity, holes, port mass length.
BOARD={
 'guqin':(1.219,-.055,.0425,.008,.0053,340.,7.8e9,.70e9,.6e9,.0056,.0089,.045),
 'harp':(33*STEP+.135,-.07,.135,.005,.0074,415.,11.2e9,.83e9,.70e9,.031,.027,.079)}
ROW=['length_m','base_m','lane0_m','lane1_m','height0_m','height1_m',
     'line_mass_kg_m','radius_m','tension_N','EI_Nm2','EA_N','wrap_pitch_m','roughness_m',
     'lateral_projection','normal_projection','axial_projection']
FIELDS=('vibration','lateral_m','tension_N','pick_N','finger_N','wood_N','axial_N','bridge_N',
        'bridge_m','friction_loss_J','line_J','axial_mode1_m','axial_bridge_N')

def controls(kind):
    if kind=='guqin':return ['pick_x_m','pick_y_m','pick_z_m','pick_radius_m','left_x_m',
              'left_y_m','press_N','side_N','mute_N']
    if kind=='harp':return ['pick_x_m','pick_y_m','pick_z_m','pick_radius_m','mute_N']
    raise ValueError(kind)

def strings(kind):
    controls(kind)
    i=np.arange(COUNTS[kind])
    if kind=='guqin':
        mu=.001*np.array([3.8,3.1,2.15,1.69,1.4,.967,.765])
        r=.0005*np.array([1.43,1.31,1.15,1.03,.94,.80,.73])
        y0=(3-i)*.019;y1=(3-i)*.012
        z0=.0075-.002*(y0/.080)**2+.0094+r
        z1=.0075-.002*(y1/.080)**2+.00165+r
        core=.0005*np.array([.47,.446,.418,.395,.372,.338,.305])
        EA=145.e9*np.pi*core**2
        EI=.25*EA*core**2
        # Steel core, continuous nylon wrap. Corrugation is spatial.
        return np.column_stack([np.full(7,1.131),0.*i,y0,y1,z0,z1,mu,r,QIN_T,EI,EA,
                   np.linspace(.00048,.00026,7),np.linspace(.000012,.000007,7),
                   0.*i+.16,0.*i+1.,0.*i+.065])
    mu=np.r_[.001*np.array([5.6,5.,4.3,3.7,3.2,2.75,2.4]),np.pi*HARP_D**2*.25*1140.]
    r=np.r_[.0005*np.array([1.84,1.71,1.6,1.48,1.26,1.16,1.03]),HARP_D*.5]
    core=np.r_[.0127*np.array([.026,.024,.024,.022,.022,.028,.022]),r[7:]]
    EA=np.where(i<7,164.e9,4.6e9)*np.pi*core**2
    EI=.25*EA*core**2
    lane=X0+.0155*i
    return np.column_stack([HARP_M,Z0+.029*i,lane,lane,0.*i,0.*i,mu,r,HARP_T,EI,EA,
                     0.*i,0.*i,0.*i-B,0.*i+.07,0.*i+A])

def width(k,x):
    if k=='guqin':return QIN_WIDTH(x)
    L,x0,*_=BOARD[k]
    return .193-.124*(x-x0)/L

def shape(k,x,y):
    L,x0,*_=BOARD[k]
    a=np.asarray(x)[:,None];b=np.asarray(y)[:,None]
    m,n=np.meshgrid(np.arange(1.,19.),np.arange(1.,6.))
    return (np.sin(np.pi*(a-x0)/L*m.ravel())*
            np.sin(np.pi*(.5+.5*b/width(k,a))*n.ravel()))

@lru_cache(maxsize=4)
def plate(k,gauge=1.):
    # Two mapped orthotropic plates. Discrete bridge eyelets, reinforcing
    # rail, cavity pressure and radiation inertance are reduced jointly.
    L,x0,D,t,b,rho,Ex,Ey,G,V,S,neck=BOARD[k]
    if not .65<=gauge<=1.4:raise ValueError('board thickness')
    d=strings(k);harp=k=='harp'
    N=len(d)
    X,Y=np.meshgrid(x0+L*(np.arange(103)+.5)/103,(np.arange(31)+.5)/31)
    x=X.ravel();y=(Y.ravel()*2.-1.)*width(k,x);area=L*width(k,x)*2./len(x)
    eps=.00011
    phi=shape(k,x,y)
    xx=(shape(k,x+eps,y)+shape(k,x-eps,y)-2.*phi)/eps**2
    yy=(shape(k,x,y+eps)+shape(k,x,y-eps)-2.*phi)/eps**2
    xy=(shape(k,x+eps,y+eps)+shape(k,x-eps,y-eps)
             -shape(k,x+eps,y-eps)-shape(k,x-eps,y+eps))/(4.*eps**2)
    if harp:
        xp=np.arange(N)*STEP;yp=np.zeros(N)
    else:
        xp=np.zeros(N);yp=d[:,2]
    bridge=shape(k,xp,yp)
    n=phi.shape[1];size=2*n+N+1
    M=np.zeros((size,size));K=M.copy()
    volume=np.zeros(size)
    def inner(A,b):return A.T@(b[:,None]*A)
    for j,(th,density) in enumerate([(t*gauge,rho),(b,527.)]):
        block=slice(j*n,(j+1)*n)
        if harp and not j:
            th=th*(1.4-.77*(x-x0)/L)
        M[block,block]=inner(phi,area*th*density)
        B3=area*th**3/12
        K[block,block]=inner(xx,B3*Ex)+inner(yy,B3*Ey)+inner(xy,4.*G*B3)
        volume[block]=(1-2*j)*(area@phi)
    # Reinforcement bar or raised qin saddle, with curvature energy and mass.
    bx=np.linspace(xp[0],xp[-1],128);by=np.linspace(yp[0],yp[-1],128)
    ds=np.hypot(bx[1]-bx[0],by[1]-by[0])
    q=shape(k,bx,by)
    M[:n,:n]+=q.T@q*ds*(.17 if harp else .124)
    curvature=np.diff(q,n=2,axis=0)/ds**2
    K[:n,:n]+=curvature.T@curvature*ds*(32. if harp else 6.)
    for j in range(N):
        M[2*n+j,2*n+j]=.0024 if harp else .0036
        a=np.zeros(size);a[2*n+j]=1.;a[:n]=-bridge[j]
        K+=(7.5e5 if harp else 1.1e6)*np.outer(a,a)
    M[-1,-1]=1.204*S*neck
    volume[-1]=-S
    K+=1.204*343.**2/V*np.outer(volume,volume)
    eigen,U=eigh(K,M,subset_by_index=[0,NP-1])
    if eigen.min()<=0:raise ArithmeticError('nonpositive soundboard mode')
    U*=np.sign(U[abs(U).argmax(0),np.arange(NP)])[None,:]
    om=np.sqrt(eigen)
    loss=3.+(.013 if harp else .018)*om+.008*U[-1]**2
    radiation=volume.copy();radiation[n:2*n]*=.43;radiation[-1]*=-1.
    coef=np.zeros((NP,37))
    coef[:,:3+N]=np.column_stack([om,loss,radiation@U,U[2*n:-1].T])
    return coef,U[:2*n]

@lru_cache(None)
def native():
    root=Path(__file__).resolve().parent
    src=root/'strings7_pluck.c'
    digest=hashlib.sha256(platform.platform().encode()+src.read_bytes()+(root/'bowed.c').read_bytes())
    cache=Path.home()/'.cache/resonantlab/native'
    cache.mkdir(parents=True,exist_ok=True)
    target=cache/('plucked_'+digest.hexdigest()[:20]+'.so')
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=cache) as td:
            tmp=Path(td)/'lib.so'
            subprocess.run(['cc','-O3','-std=c99','-fPIC','-shared',str(src),'-o',str(tmp),'-lm'],check=True)
            tmp.replace(target)
    lib=ct.CDLL(str(target))
    p=ct.c_void_p
    lib.player_size.restype=ct.c_size_t
    lib.player_init.argtypes=[p,p,p,p];lib.player_init.restype=ct.c_int
    lib.player_observe.argtypes=[p,p,p];lib.player_observe.restype=None
    lib.player_run.argtypes=[p,ct.c_int,p,p,p,p];lib.player_run.restype=ct.c_int
    return lib

class Instrument:
    def __init__(self,kind,*,substeps=2,tension=None,roughness=1.,gauge=1.,coupling=1.,
                 friction=.72,pick_stiffness=11900.):
        self.kind=kind;self.strings=strings(kind)
        self.n=len(self.strings)
        self.harp=kind=='harp'
        if (substeps not in (1,2,4) or not 0.<=coupling<=1. or not 0.<=roughness<=2.
            or not 0.<=friction<=1. or not 400.<=pick_stiffness<=24000.):
            raise ValueError('material')
        if tension is not None:
            ratio=np.asarray(tension)/self.strings[:,8]
            if not np.all((.78<=ratio)&(ratio<=1.21)):raise ValueError('tension')
            self.strings[:,8]=tension
        self.strings[:,12]*=roughness
        self.cfg=np.array([self.n,self.harp,substeps,pick_stiffness,7300.,friction],float)
        a,self.basis=plate(kind,float(gauge))
        self.modes=a.copy();self.modes[:,3:]*=coupling
        self.lib=native()
        self.mem=ct.create_string_buffer(self.lib.player_size())
        self.reset()

    def reset(self):
        if self.lib.player_init(self.mem,self.cfg.ctypes.data,self.strings.ctypes.data,self.modes.ctypes.data):
            raise ValueError('invalid mesh')
        self.tick=0

    def advance(self,ctrl):
        u=np.ascontiguousarray(ctrl,dtype=float)
        n=len(u)-1
        if (not 0<n<=60000 or u.shape!=(n+1,len(controls(self.kind))) or
                not np.isfinite(u).all() or np.max(abs(u[:,:3]))>2. or np.min(u[:,3])<0.
                or np.max(u[:,3])>.014 or np.min(u[:,-1])<0. or np.max(u[:,-1])>6.):
            raise ValueError('control out of bounds')
        if self.harp:
            a=np.zeros((n+1,9))
            a[:,:4]=u[:,[2,0,1,3]];a[:,8]=u[:,4]
            u=a
        elif (np.min(u[:,6])<0 or np.max(u[:,6])>12 or np.max(abs(u[:,7]))>9.
              or np.max(abs(u[:,4:6]))>1.4):
            raise ValueError('finger parameters')
        audio=np.empty(20*n)
        reaction=np.zeros((n,5))
        detail=np.zeros((n,self.n,len(FIELDS)))
        err=self.lib.player_run(self.mem,n,*[p.ctypes.data for p in [u,audio,reaction,detail]])
        if err or not np.isfinite(detail).all() or not np.isfinite(audio).all():
            tick=self.tick+err;self.reset()
            raise FloatingPointError(f'out of bounds at {tick}')
        self.tick+=n
        return dict(audio=audio,reaction=reaction[:,:2] if self.harp else reaction,
                    **{name:detail[:,:,i] for i,name in enumerate(FIELDS)})
    def observe(self):
        v=np.empty((self.n,65,3));q=np.empty(NP)
        self.lib.player_observe(self.mem,v.ctypes.data,q.ctypes.data)
        return v,q
def create(kind,**kw):return Instrument(kind,**kw)

def panel(kind):
    controls(kind)
    if kind=='guqin':
        return ('拨指 · 七弦 · 走手与漆面 · 岳山和槽腹',
                '左手按实后右手拨弦。改变走手方向与幅度，吟猱沿弦移动，按力为零时保留散音。',1.,[
                  ('弦序','',1,7,1,3),('按力','N',0.,8.,.1,4.3),
                  ('走手','mm',-190,160,1,-125),('吟猱幅度','mm',0,18,.2,8.),
                  ('拨入深度','mm',.3,2.4,.05,1.6)])
    return ('圆头拨指 · 34 弦 · 弦眼与渐薄音板 · 共鸣箱',
            '弦序由长至短。改变拨弦位置、深度与横穿时间，观察未被直接拨动的弦。',1.,[
                ('弦序','',1,34,1,14),('距下弦眼','%',10,77,1,32),
                ('拨入深度','mm',.3,2.4,.05,1.6),('横穿时间','ms',10,55,1,28),
                ('制音力','N',0.,6.,.1,0.)])

def ramp(x):
    a=np.clip(x,0.,1.)
    return a*a*(3.-2.*a)

def pick(line,t,fraction,depth,stroke):
    L,x0,y0,y1,z0,z1,mu,r,*_=line
    # Continuous crossing in the plane normal to the wire. Retract at both ends.
    x=x0+fraction*L
    y=y0+(y1-y0)*fraction+.011*(ramp(t/stroke)-.5)
    z=z0+(z1-z0)*fraction+.0024+r-.001*depth+.012*ramp((np.abs(t/stroke-.5)-.5)*2.)
    return np.column_stack((0.*t+x,y,z,0.*t+.0024))

def motion(kind,params,duration=1.2):
    harp=kind=='harp'
    u=np.zeros((1+round(RATE*duration),len(controls(kind))))
    a,b,c,e,f=params
    line=strings(kind)[round(a)-1]
    t=np.arange(len(u))/RATE
    if harp:
        u[:,:4]=pick(line,t-min(.07,duration*.19),b*.01,c,.001*e)[:,[1,2,0,3]]
        u[:,-1]=f
    else:
        tau=t/min(duration,1.5)
        u[:,:4]=pick(line,t-min(.112,duration*.147),.139,f,min(.022,duration*.175))
        x=.77+c*.001*ramp((tau-.34)/.23)+.001*e*np.sin(2*np.pi*5.17*t)*ramp((tau-.58)/.07)
        u[:,4]=x;u[:,5]=line[2]+(line[3]-line[2])*x/line[0]
        u[:,6]=b*ramp((tau-.009)/.072)*ramp((.954-tau)/.065)
    return u

def example(kind,seconds=2.):
    u=motion(kind,[k[-1] for k in panel(kind)[-1]],seconds)
    if kind=='guqin' or seconds<.28:return u
    # A single travelling tool. Change lanes with the tip above the strings.
    t=np.arange(len(u))/RATE
    lines=strings(kind)
    for j,at in zip([15,17,19,20,24],np.arange(1,6)*min(.252,seconds*.19)):
        if at>=seconds-.066:break
        delay=at+min(.07,seconds*.19)
        w=ramp((t-delay+.110)/.087)
        if at<.14:continue
        nxt=pick(lines[j],t-delay,.32,1.6,.028)[:,[1,2,0,3]]
        u[:,:4]=(1.-w[:,None])*u[:,:4]+w[:,None]*nxt
    return u

def deck(x,y):
    return .0075-.002*(y/.080)**2-.0008*np.sin(np.pi*x/1.131)

def apply_pose(b,r,u):
    from pxr import Gf
    core=b.inst.core;disp,modal=core.observe();a=u[-1]
    z_tip=0.;dist=np.inf
    for j,line in enumerate(disp):
        part='Strings/Span'+str(j)
        v=b.initial(part).copy().reshape(65,8,3)
        v+=(line[:,[1,2,0]] if core.harp else line)[:,None,:]
        b.deform(part,v.reshape(-1,3))
        if not core.harp:
            centers=v.mean(1)
            y0=np.interp(a[4],centers[:,0],centers[:,1])
            if abs(y0-a[5])<dist:
                z_tip=np.interp(a[4],centers[:,0],centers[:,2])+core.strings[j,7]
                dist=abs(y0-a[5])
    if not hasattr(b,'fields7'):
        b.fields7=[]
        for part in ('Body/Top','Body/Back'):
            v=b.initial(part)
            if core.harp:x=A*(v[:,0]-X0)+B*(v[:,2]-Z0)
            else:x=v[:,0]
            b.fields7.append((part,shape(core.kind,x,v[:,1])))
    fields=(core.basis@modal).reshape(2,-1)
    for j,(part,phi) in enumerate(b.fields7):
        v=b.initial(part).copy()
        if core.harp:v+=(phi@fields[j])[:,None]*np.array([-B,0.,A])
        else:v[:,2]-=phi@fields[j]
        b.deform(part,v)
    b.set('Pick','xformOp:translate',Gf.Vec3d(*a[:3]))
    b.set('Pick','xformOp:scale',Gf.Vec3f(*([float(a[3]/.0024)]*3)))
    if not core.harp:
        tip=max(z_tip,deck(*a[4:6]))+.011*max(0.,1.-a[6]/.18)
        b.set('Finger','xformOp:translate',Gf.Vec3d(*a[4:6],float(tip)))
