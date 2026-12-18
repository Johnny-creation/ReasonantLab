"""Fretted short strings, two-string courses and bass. Input geometry is SI.
No scale reader, oscillator tuning or recorded sound is used in forward time."""
from pathlib import Path
from functools import lru_cache
import hashlib,ctypes as C,subprocess,platform,tempfile
import numpy as np
HERE=Path(__file__).resolve().parent
KINDS=('ukulele','zhongruan','mandolin','electric_bass')
RATE=2400;FS=48000
# All physical drawings use x along the string bridge to nut, y treble to bass.
# length, fret count, bridge span, nut span, virtual fret plane above plate,
# saddle/nut action, outline limits, width, rib depth, skin thickness (mm).
SIZE={
 'ukulele':(345.4,17,41.68,28.,6.5,4.5,.46,-86,166,168,58,1.96),
 'zhongruan':(540.,24,45.,30.,11.,6.8,.69,-104,296,400,83,3.20),
 'mandolin':(352.425,20,41.275,23.1,14.,3.4,.37,-119,215,254,48,3.50),
 'electric_bass':(864.,20,57.,29.5,9.3,5.4,.52,-75,418,355,43,43.)}
# Entries ordered bass to treble. Linear density g/m, outside/core mm,
# tension N, low-frequency loss and viscosity. Wound core sets bending rigidity.
WIRE={
 'ukulele':[[.395,.7366,.7366,28.91,1.54,.00033],[.762,1.016,1.016,24.91,1.74,.00046],
            [.514,.838,.838,26.69,1.57,.0004],[.366,.7112,.7112,33.81,1.52,.00036]],
 'zhongruan':[[5.68,1.106,.392,63.55,1.23,.00115],[2.743,.799,.352,69.08,1.06,.00095],
              [1.459,.496,.419,65.33,.92,.00058],[.608,.314,.314,61.18,.97,.00044]],
 'mandolin':[[5.98,1.016,.447,114.05,1.21,.00117],[2.625,.660,.381,112.33,1.01,.00091],
             [1.021,.4064,.4064,98.13,.94,.00062],[.4813,.2794,.2794,103.93,.96,.00044]],
 'electric_bass':[[30.42,2.54,.786,154.35,1.06,.00351],[19.82,2.032,.712,178.37,.89,.00281],
                  [13.38,1.651,.62,215.30,.83,.00217],[6.59,1.143,.493,189.05,.79,.00164]]}
# density, longitudinal and transverse modulus, shear modulus, loss tangent
WOOD={'ukulele':(505.,9.1e9,1.29e9,.69e9,.021),'zhongruan':(295.,6.8e9,.63e9,.44e9,.027),
      'mandolin':(429.,11.3e9,.81e9,.68e9,.023),'electric_bass':(551.,10.9e9,1.01e9,.81e9,.039)}
# x and y semi-axes of the actual acoustic ports, in mm.
HOLES={'ukulele':[(83,0,24.2,24.2)],'zhongruan':[(91,y,46,12) for y in (-117,117)],
       'mandolin':[(28,y,38.,4.9) for y in (-70,70)],'electric_bass':[]}
def controls(k):
    return ['pick_x_m','pick_y_m','pick_z_m','pick_radius_m','finger_x_m','finger_y_m',
            'finger_z_m','finger_radius_m','damper_x_m','damping','neck_coil_share']
def limits(k):
    return np.array(SIZE[k],float)*np.array([.001,1]+[.001]*10)
def shape(k,x):
    _,_,_,_,_,_,_,a,b,width,_,_=limits(k)
    t=np.clip((x-a)/(b-a),0,1)
    if k=='zhongruan':return width*np.sqrt(np.maximum(0.,t*(1.-t)))
    v={'ukulele':[.0,.69,.948,1.,.93,.7,.60,.719,.771,.64,.0],
       'mandolin':[.0,.69,.935,1.,.96,.87,.762,.656,.54,.372,.0],
       'electric_bass':[.0,.752,.969,1.,.90,.745,.66,.715,.69,.46,.0]}[k]
    from scipy.interpolate import PchipInterpolator
    return .5*width*PchipInterpolator(np.linspace(0,1,len(v)),v)(t)
@lru_cache(None)
def bass_shell():
    from scipy.interpolate import CubicSpline
    outline=.001*np.array([[-75.,0],[-65,-85],[-21,-151],[46,-177],[104,-167],[167,-129],
       [210,-121],[268,-140],[309,-135],[333,-112],[325,-91],[283,-79],[256,-49],
       [269,-30],[305,-23],[305,25],[270,44],[287,85],[328,95],[387,85],[415,96],
       [407,119],[352,142],[282,135],[209,117],[152,140],[81,177],[9,164],[-55,107],[-75,0]])
    t=np.r_[0,np.cumsum(np.linalg.norm(np.diff(outline,axis=0),axis=1))]
    return CubicSpline(t,outline,bc_type='periodic')(np.linspace(0,t[-1],400,endpoint=False))
def inside_bass(x,y):
    a=np.zeros(np.broadcast_shapes(x.shape,y.shape),bool)
    ring=bass_shell()
    for (x0,y0),(x1,y1) in zip(ring,np.roll(ring,1,axis=0)):
        if y0!=y1:a^=((y>y0)!=(y>y1))&(x<x0+(x1-x0)*(y-y0)/(y1-y0))
    return a
def strings(k,tension=1.,pair_pull=1.0032,pickups=(.052,.145)):
    L,nf,span,nut,h,clear,top,*_=limits(k)
    if not .988<=pair_pull<=1.012 or len(pickups)!=2 or not np.all((np.array(pickups)>=.024)&(np.array(pickups)<=.218)):
        raise ValueError('course tension or pickup range')
    rows=[]
    double=k=='mandolin'
    for j,(mu,d,core,T,loss,visc) in enumerate(WIRE[k]):
        d*=.001;core*=.001;mu*=.001
        E=3.28e9 if k=='ukulele' else 201.e9
        A=np.pi*core**2/4
        for f in ([-1.,1.] if double else [0.]):
            y0=(1.5-j)*(span-.0031*double)/3+f*.00155
            y1=(1.5-j)*(nut-.00255*double)/3+f*.001275
            g0=clear-.00028*j;g1=top-.000033*j
            winding=(d-core)*.5
            rows.append([y0,y1,h+g0+d/2,h+g1+d/2,g0,g1,mu,d,T*(pair_pull if f>0 else 1.),
               E*A*core**2/16,E*A,.14 if k!='electric_bass' else .07,
               max(winding,.00008),.014*winding,loss,visc,*pickups])
    data=np.array(rows)
    scale=np.broadcast_to(np.asarray(tension,float),(len(rows),))
    if not np.all((scale>.76)&(scale<1.23)):raise ValueError('initial tension scale')
    data[:,8]*=scale
    return data
@lru_cache(None)
def board(k,thick=1.,air=1.,port_area=1.):
    """Ritz reduction on the outline. Quadrature for braces, arch, sound
    holes, a moving bridge and volume compression. Return normal coordinates."""
    from scipy.linalg import eigh
    if not (.70<thick<1.40 and .65<air<1.6 and .1<=port_area<=1.3):raise ValueError('body properties')
    solid=k=='electric_bass'
    L,_,span,_,_,_,_,a,b,W,H,h=limits(k)
    h*=thick
    rho,ex,ey,G,loss=WOOD[k]
    side=9;nx=63;ny=54
    x=np.linspace(a,b,nx+2)[1:-1];y=np.linspace(-W/2.,W/2.,ny+2)[1:-1]
    X,Y=np.meshgrid(x,y)
    area=(b-a)*W/(nx+1)/(ny+1)
    mask=inside_bass(X,Y) if solid else abs(Y)<shape(k,X)
    volume=mask.sum()*area*(H-2*h)*air
    A=0.
    for x0,y0,rx,ry in HOLES[k]:
        hit=(((X*1000.-x0)/rx)**2+((Y*1000.-y0)/ry)**2)<1.
        mask&=~hit;A+=np.pi*rx*ry*1.e-6*port_area
    X=X[mask];Y=Y[mask]
    ax,ay=(np.indices((side,side)).reshape(2,-1)+1)*np.pi/np.array([[b-a],[W]])
    B=lambda xx,yy:np.sin((xx[:,None]-a)*ax)*np.sin((yy[:,None]+W/2)*ay)
    P=B(X,Y);V=np.cos((X[:,None]-a)*ax)*np.cos((Y[:,None]+W/2)*ay)*(ax*ay)
    Px=P*ax**2;Py=P*ay**2
    def inner(S,w=1.):
        return S.T@(np.broadcast_to(w,X.shape)[:,None]*S)
    gauge=h
    if k=='mandolin':gauge=h*(1.+.29*np.exp(-((X/.085)**2+(Y/.065)**2)))
    rib=(np.abs(X+.032)<.004)|(abs(X-(b-a)*.517)<.004)
    D=area*gauge**3/12.
    mass=inner(P,area*rho*gauge)
    stiff=inner(Px,D*ex)+inner(Py,D*ey)+inner(V,4*D*G)
    if not solid:
        stiff+=inner(Py,D*ex*rib*12.)
        mass+=inner(P,rib*area*rho*.007)
    # Perimeter springs are integrated at the side walls rather than at
    # the bounding rectangle, including the waist of a small hollow body.
    if solid:
        contour=bass_shell()
        Q=B(*contour.T)
        ds=np.linalg.norm(contour-np.roll(contour,1,axis=0),axis=1)
        stiff+=Q.T@(Q*ds[:,None])*1.e8
    for sign in ([] if solid else [-1,1]):
        phi=B(x,sign*shape(k,x))
        stiff+=phi.T@phi*((b-a)/nx)*(1.e8 if solid else 1.45e7)
    ys=strings(k)[:,0]
    bridge=B(np.zeros(len(ys)),ys)
    weight={'ukulele':.009,'zhongruan':.017,'mandolin':.028,'electric_bass':.093}[k]
    mass+=bridge.T@bridge*(weight/len(ys))
    flow=P.sum(0)*area
    direct=P.T@(area/(1+np.hypot(X-.033,Y-.053)*1.6))
    n=P.shape[1]
    if not solid:
        hole_depth=h+1.7*np.sqrt(A/(np.pi*len(HOLES[k])))
        ma=1.204*hole_depth*A
        extra=np.zeros((n+1,n+1));extra[:n,:n]=mass;extra[-1,-1]=ma;mass=extra
        extra=np.zeros_like(mass);extra[:n,:n]=stiff;stiff=extra
        stiff+=1.204*343**2/volume*np.outer(np.r_[flow,-A],np.r_[flow,-A])
        bridge=np.column_stack([bridge,np.zeros(len(ys))])
        direct=np.r_[-direct,A]
    val,T=eigh(stiff,mass)
    modes=(val>0.)&(val<(2*np.pi*12100)**2)
    order=np.flatnonzero(modes)[:72]
    T=T[:,order];w=np.sqrt(val[order])
    table=np.zeros((len(w),12))
    table[:,0]=w*w;table[:,1]=w*loss+7
    table[:,2]=direct@T
    if not solid:table[:,3]=T[-1]
    table[:,4:4+len(ys)]=(bridge@T).T
    return table,T[:n].copy(),ax,ay
@lru_cache(None)
def native():
    src=HERE/'courses.c'
    digest=hashlib.sha256(src.read_bytes()+(HERE/'bowed.c').read_bytes()+platform.platform().encode()).hexdigest()[:24]
    out=Path.home()/'.cache/resonantlab/native'/('courses_'+digest+'.so')
    out.parent.mkdir(parents=True,exist_ok=True)
    if not out.exists():
        with tempfile.TemporaryDirectory(dir=out.parent) as d:
            tmp=Path(d)/'lib.so'
            subprocess.run(['cc','-O3','-fPIC','-std=c99','-shared',str(src),'-lm','-o',str(tmp)],check=True)
            tmp.replace(out)
    api=C.CDLL(str(out));p,i=C.c_void_p,C.c_int
    api.lute_size.restype=C.c_size_t;api.lute_setup.argtypes=[p]*5;api.lute_run.argtypes=[p,i]+[p]*6
    return api
WIRE_METRICS=['pick_peak_N','pick_impulse_Ns','finger_peak_N','finger_impulse_Ns','fret','fret_peak_N',
 'fret_impulse_Ns','adjacent_peak_N','tension_N','bridge_m','load_N','torsion_rad','axial_m','transverse_K_J']
class Lute:
    def __init__(self,k,*,tension=1.,pair_pull=1.0032,pickups=(.052,.145),substeps=2,grip=3300.,loss=1.,
                 thick=1.,air=1.,port_area=1.,coil_load=250000.,magnetic=1.):
        if not (substeps in (2,4,8) and 600<=grip<=11500 and .35<=loss<=4 and
                5000<=coil_load<=1.e6 and 0.<=magnetic<=1.5):raise ValueError('work envelope')
        self.kind=k;self.sub=substeps
        self.row=strings(k,tension,pair_pull,pickups)
        self.n=len(self.row);L,nf=limits(k)[:2]
        self.frets=L*2**(-np.arange(1,int(nf)+1)/12)
        self.plate,self.T,self.ax,self.ay=board(k,thick,air,port_area)
        self.cfg=np.array([self.n,L,nf,len(self.plate),substeps,k=='electric_bass',
                    7600.,3.95,650.e-12,coil_load,.135*magnetic,.00036,grip,.79,loss])
        self.api=native();self.reset()
    def reset(self):
        self.state=C.create_string_buffer(self.api.lute_size())
        if self.api.lute_setup(self.state,*[a.ctypes.data for a in [self.cfg,self.row,self.plate,self.frets]]):
            raise ValueError('unsupported grid or material')
    def advance(self,u):
        n=len(u)-1;u=np.ascontiguousarray(u,float)
        if not 0<n<=60000 or u.shape!=(n+1,11) or not np.isfinite(u).all() or (
            np.min(u[:,[3,7,8,9,10]])<0. or np.max(abs(u[:,:8]))>1.5 or np.max(u[:,[3,7]])>.018 or
            np.max(u[:,8])>self.cfg[1] or np.max(u[:,9:])>1.):raise ValueError('control envelope')
        pcm=np.empty(n*20);obs=np.zeros((n,19));w=np.zeros((n,self.n,14))
        geo=np.empty((n,self.n,41,2));modal=np.empty((n,len(self.plate)))
        err=self.api.lute_run(self.state,n,*[v.ctypes.data for v in [u,pcm,obs,w,geo,modal]])
        if err:self.reset();raise FloatingPointError(f'outside computed envelope, knot {err}')
        return dict(audio=pcm,reaction=obs[:,:6],vibration=obs[:,12],pick_m=obs[:,6:9],drive_N=obs[:,9:12],
                    coil_V=obs[:,13:15],coil_current_A=obs[:,15:17],emf_V=obs[:,17:19],deflection_m=geo,
                    modal=modal,**dict(zip(WIRE_METRICS,np.moveaxis(w,-1,0))))
def create(kind,**kw):
    if kind not in KINDS:raise KeyError(kind)
    return Lute(kind,**kw)
def panel(k):
    title={'mandolin':'四组复弦 · 浮桥 · 拱面与双孔','ukulele':'短弦 · 品丝 · 轻质音板',
           'zhongruan':'四弦 · 高品 · 圆形音箱','electric_bass':'长弦 · 两组磁极 · 线圈与电路'}[k]
    final={'mandolin':('回拨次数','次',1,8,1,3),'ukulele':('指腹压入','mm',0,1.7,.05,.83),
           'zhongruan':('侧推量','mm',-5,5,.1,2.5),'electric_bass':('琴颈拾音器','%',0,100,1,50)}[k]
    return title,'从低音侧往高音侧编号，品位为零时松开左手。',8. if k=='electric_bass' else .68,[
        ('弦组','',1,4,1,2),('品位','',0,SIZE[k][1],1,0 if k=='mandolin' else 3),
        ('拨弦点距琴桥','%弦长',7,28,1,16),('拨入深度','mm',0,2.8,.05,1.45),final]
def ramp(t,x,d):return .5-.5*np.cos(np.pi*np.clip((t-x)/d,0.,1.))
def motion(k,params,duration=1.2):
    j,f,pos,depth,opt=params
    times=np.arange(round(duration*RATE)+1)/RATE
    u=np.zeros((len(times),11))
    x=pos*SIZE[k][0]*1.e-5;L=SIZE[k][0]*.001
    r=strings(k);double=k=='mandolin'
    i=(int(j)-1)*(2 if double else 1)
    row=r[i:i+(2 if double else 1)].mean(0)
    base=lambda xx:row[0]+(row[1]-row[0])*xx/L
    height=lambda xx:row[2]+(row[3]-row[2])*xx/L
    radius=.00135 if k!='electric_bass' else .00195
    u[:,0]=x;u[:,3]=radius
    change=np.zeros_like(times);down=np.zeros_like(times)
    for h in range(int(opt) if double else 1):
        start=.074+h*.096
        change+=(-1)**h*ramp(times,start-.006,.012)
        down+=ramp(times,start-.018,.016)-ramp(times,start+.002,.015)
    span=.00525 if double else .0043
    u[:,1]=base(x)+span*(.5-change)*2.
    u[:,2]=height(x)+radius+row[7]*.5+.005-(.005+depth*.001-.00024)*down
    if f>0:
        crown=L*2.**(-f/12.)
        fx=crown+min(.008,crown*.033)
        u[:,4]=fx;u[:,7]=.005 if double else .0042
        u[:,5]=base(fx)
        if k=='zhongruan':u[:,5]+=opt*.001*(ramp(times,.19,.15)-ramp(times,.45,.17))
        h=SIZE[k][4]*.001+row[7]+u[:,7]-(opt*.001 if k=='ukulele' else .00125)
        u[:,6]=h+.011*(1.-ramp(times,.004,.042)+ramp(times,.853,.052))
    u[:,8]=.075*L
    u[:,10]=opt*.01 if k=='electric_bass' else .5
    return u
def example(k,seconds=2.):
    p=np.array([v[-1] for v in panel(k)[3]],float)
    u=motion(k,p,seconds)
    t=np.arange(len(u))/RATE
    p[0]=3.;p[1]=0
    if k=='electric_bass':p[-1]=92.;u[:,10]=.08
    if k=='zhongruan':p[-1]=-2.5;p[1]=6
    if k=='ukulele':p[1]=7.
    for j,start in enumerate([.56,1.14,1.53]):
        i=int(round(start*RATE))
        if i>=len(u)-2:break
        p[0]=[3.,1.,4.][j]
        if k=='mandolin':p[-1]=[4,2,3][j]
        w=motion(k,p,(len(u)-1-i)/RATE)
        alpha=ramp(t[i:],start,.028)[:,None]
        u[i:]=u[i:]*(1-alpha)+w*alpha
    u[:,9]=ramp(t,1.9,.028)
    return u
def apply_pose(b,r,u):
    from pxr import Gf
    s=b.inst.core
    for name,v,z in [('Pick',r['pick_m'][-1],u[-1,3]),('Pad',u[-1,4:7],u[-1,7])]:
        if not z:v=[s.cfg[1]*.75,0.,.036]
        b.set('Tools/'+name,'xformOp:translate',Gf.Vec3d(*v))
    for j,disp in enumerate(r['deflection_m'][-1]):
        part=f'Strings/S{j}'
        p=b.initial(part).copy().reshape(41,-1,3)
        p[:,:,1]+=disp[:,0,None];p[:,:,2]-=disp[:,1,None]
        b.deform(part,p.reshape(-1,3))
    part='Shell/Plate'
    p=b.initial(part).copy()
    if not hasattr(b,'basis'):
        a,_,w=limits(b.kind)[7:10]
        basis=np.sin((p[:,0,None]-a)*s.ax)*np.sin((p[:,1,None]+w/2)*s.ay)
        b.basis=basis@s.T
    p[:,2]-=b.basis@r['modal'][-1]
    b.deform(part,p)
