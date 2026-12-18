"""Modal wood, moving driver and air volume. No note, sample or event input."""
from pathlib import Path
from functools import lru_cache
import ctypes as ct, subprocess,hashlib,tempfile,platform
import numpy as np
KINDS=('muyu','castanets','cajon')
# moving mass, free travel, volume, area, port length, resistance, piston area,
# handle stiffness and damping, contact stiffness and damping
BOX={
 'muyu':(.019,.016,.000413,.00060,.032,35000.,0.,2080.,9.8,1.15e5,4.6),
 'castanets':(.012,.010,.000032,.000014,.011,35000.,.00113,1270.,4.4,3.9e5,2.5),
 'cajon':(.049,.016,.0351,.007854,.093,4400.,0.,2650.,14.,2.95e4,7.4)}
LINES=np.array([.155,.223,.777,.845])
ROWS=np.array([.22,.55,.84])
AUX=('reaction','vibration','travel_m','tool_speed_m_s','impulse_Ns','pressure_pa','flux_m3_s',
     'wood_j','snare_N','snare_Ns','vent_m2','handle_N')
def controls(kind):
    return ['travel_mm','along','across','hardness',dict(muyu='opening',castanets='grip',cajon='snare_gap_mm')[kind]]
def panel(kind):
    title,desc,level={
    'cajon':('桦木面板 · 响弦 · 箱内空气','移动击点、调松响弦或试试挥空。',.48),
    'muyu':('木槌 · 双唇 · 中空鱼腹','两片厚度不同的木唇共享开口。横移过缝可换边。',.9),
    'castanets':('指力 · 一对木壳 · 收窄的气隙','改变捏合行程、合拢速度和握持阻尼。',.94)}[kind]
    first=kind=='castanets'
    last={'muyu':('缝口通畅度','%',5,100,1,100),'castanets':('握持阻尼','×',.45,2.2,.05,1.),
          'cajon':('响弦间隙','mm',0,2,.01,.06)}[kind]
    return title,desc,level,[
     ('合拢行程' if first else '击打行程','mm',0,20 if first else 34,.2,16 if first else 27),
     ('到达用时','ms',10,65,1,20 if first else 23),
     ('沿边位置' if first else '纵向位置','%',6,94,1,69 if kind!='muyu' else 85),
     ('侧向位置','%',6,94,1,25 if kind!='castanets' else 45),last]
def motion(kind,params,duration=1.2):
    depth,ms,x,y,f=params
    t=np.arange(1+round(duration*2400))/2400
    u=np.empty((len(t),5))
    u[:]=[0,x/100,y/100,1.,f/(100 if kind=='muyu' else 1)]
    u[:,0]=depth*np.sin(np.pi*np.clip((t-.01)/(.002*ms),0.,1.))**2
    return u
def example(kind,seconds=2.):
    p=np.array([a[-1] for a in panel(kind)[3]],dtype=float)
    n=round(seconds*2400)
    u=np.tile(motion(kind,p,0)[0],(n+1,1))
    # Reposition only during free flight. Keep one complete gesture on
    # short clips instead of cutting a stroke and attacking a new location.
    prev=0
    for a in [0.,.235,.49,.755]:
        i=int(a*n)
        if i and (i-prev<round(.147*2400) or n-i<round(.060*2400)):continue
        if a and not i:continue
        q=p.copy()
        if a>0:
            q[:4]*=[.93 if a<.3 else 1.08,1.3 if a<.4 else .74,1,1]
            q[2:4]=[41,80] if a<.4 else [86,17] if a<.7 else [76,66]
        if kind=='cajon' and a>.7:q[4]=1.6
        nxt=motion(kind,q,(n-i)/2400)
        if i:
            begin=prev+round(.09*2400)
            blend=.5-.5*np.cos(np.linspace(0,np.pi,i-begin+1))[:,None]
            u[begin:i+1,1:]+=blend*(nxt[0,1:]-u[begin,1:])
        u[i:]=nxt
        prev=i
    return u

def shape(kind,ids,x,y):
    x=np.asarray(x).reshape(-1,1);y=np.asarray(y).reshape(-1,1)
    m,n,side=ids
    if kind=='muyu':
        # Cantilever longitudinal modes, free-edge transverse cosine basis.
        z=m*x
        f=(np.cosh(z)-np.cos(z)-(np.cosh(m)+np.cos(m))/(np.sinh(m)+np.sin(m))*(np.sinh(z)-np.sin(z)))*.5
        return f*np.cos(n*np.pi*y)*np.clip(.5+side*(.5-y)*12,0,1)
    if kind=='castanets':
        # Trigonometric approximation of both shells, driven in relative motion.
        return (np.cos(np.pi*m*(x-.5))*np.cos(np.pi*n*y)*(.6+.4*x))
    return np.sin(m*np.pi*x)*np.sin(n*np.pi*y)
def parameters(kind,thickness=1.,volume=1.,snare_tension=1.,mass=1.):
    if not all(.65<=f<=1.45 for f in [thickness,volume,snare_tension,mass]):raise ValueError('model range')
    P=np.array(BOX[kind])
    P[0]*=mass;P[2]=1.204*343.**2/(P[2]*volume)
    coeff=[];idx=[]
    if kind=='muyu':
        for side in [1,-1]:
            L=.064;W=.077;h=(.0096 if side==1 else .0103)*thickness
            for j,a in enumerate([1.875104,4.694091,7.854757]):
                for n in range(4):
                    lam=(a/L)**2+.32*(n*np.pi/W)**2
                    w=lam*h*np.sqrt(7.1e9/(12*540.))
                    if w>2*np.pi*13900:continue
                    M=.25*L*W*h*540./(1+(n!=0))
                    A=L*W*[.3915,.217,.127][j] if n==0 else 0.
                    coeff.append([M,M*w*w,M*w/113,A,A*(1 if side>0 else .62)+.00012*(-1)**n])
                    idx.append([a,n,side])
    else:
        box=kind=='cajon'
        for side in ([1] if box else [1,-1]):
            W,L,h,rho,ex,ey,nu=(.434,.274,.0032,680.,10.1e9,5.3e9,.26) if box else (
                   .061,.054,(.0043 if side==1 else .00465),1060.,12.8e9,7.3e9,.31)
            h*=thickness
            for i in range(1,14 if box else 6):
                for j in range(1,11 if box else 6):
                    a,b=i*np.pi/W,j*np.pi/L
                    w=h*np.sqrt((ex*a**4+ey*b**4+1.54*np.sqrt(ex*ey)*(a*b)**2)/(12*rho*(1-nu**2)))
                    if w>2*np.pi*14800:continue
                    M=rho*h*W*L/4
                    A=4*W*L/(i*j*np.pi**2) if i%2 and j%2 else 0.
                    # Approximate finite-aperture directional pickup, offset from centre.
                    R=(A+.10*W*L*np.sin(.38*i*np.pi)*np.sin(.64*j*np.pi)/np.sqrt(i*j))
                    if not box:R*=(-.58 if side==-1 else 1.)
                    coeff.append([M,M*w*w,M*(17+w/(93 if box else 146)),A,R])
                    idx.append([i,j,side])
    ids=np.array(idx,dtype=float).T.copy()
    matrix=shape(kind,ids,np.tile(ROWS,4),np.repeat(LINES,3))
    a=np.arange(1,9)*np.pi
    mu=.00119;M=.434*mu/2
    k=snare_tension*13.8*a*a/(2*.434)
    wire=np.array([np.full(8,M),k,np.sqrt(M*k)/52])
    taps=np.sin(ROWS[:,None]*a)
    return ids,[np.ascontiguousarray(v,dtype=float) for v in (P,np.array(coeff).T,matrix,wire,taps)]
@lru_cache(None)
def kernel():
    src=Path(__file__).with_suffix('.c')
    tag=hashlib.sha256(src.read_bytes()+platform.platform().encode()).hexdigest()[:20]
    out=Path.home()/'.cache/resonantlab/native'/('wood_'+tag+'.so')
    out.parent.mkdir(parents=True,exist_ok=True)
    if not out.exists():
        with tempfile.TemporaryDirectory(dir=out.parent) as folder:
            tmp=Path(folder)/'native.so'
            subprocess.run(['cc','-O3','-std=c99','-fPIC','-shared',str(src),'-o',str(tmp),'-lm'],check=True)
            tmp.replace(out)
    api=ct.CDLL(str(out));p,i=ct.c_void_p,ct.c_int
    api.wood_size.restype=ct.c_size_t
    api.wood_run.argtypes=[p,i,i,i,i]+[p]*11
    api.wood_run.restype=i
    return api
class Wood:
    def __init__(self,kind,*,substeps=2,**kw):
        if substeps not in [2,4,8]:raise ValueError('substeps')
        self.kind=kind;self.sub=substeps
        self.ids,self.params=parameters(kind,**kw)
        self.api=kernel();self.reset()
    def reset(self):self.state=ct.create_string_buffer(self.api.wood_size())
    def advance(self,u):
        n=len(u)-1
        u=np.ascontiguousarray(u,dtype=float)
        if (not 0<n<=60000 or u.shape!=(n+1,5) or not np.isfinite(u).all() or np.min(u)<0 or
            np.any(np.max(u,axis=0)>[38,1,1,2,3])):raise ValueError('position, hardness or opening')
        mat=np.ascontiguousarray(shape(self.kind,self.ids,u[:,1],u[:,2]))
        out=np.zeros((n,12));hist=np.empty((n,self.ids.shape[1]))
        wires=np.zeros((n,4,8)) if self.kind=='cajon' else np.zeros(1)
        y=np.empty(n*20)
        if self.api.wood_run(self.state,KINDS.index(self.kind),n,self.ids.shape[1],self.sub,
            *[v.ctypes.data for v in [*self.params,u,mat,y,out,hist,wires]]):
            self.reset()
            raise FloatingPointError('wood outside physical range')
        d=dict(audio=y,**dict(zip(AUX,out.T)),modal_m=hist)
        if self.kind=='cajon':d['wires_m']=wires
        return d
def create(kind,**kw):return Wood(kind,**kw)

def _mallet_rest(k,along,side):
    if k=='cajon':
        return np.array([(side-.5)*.274,-.032,(along-.5)*.434])
    # Centre of a 12 mm sphere touching an ellipsoid at its outward normal.
    x=(side-.5)*.091
    y=-.013-.036*along
    a,c,h=.0685,.0625,.045
    d=.012*h
    for j in range(9):
        X=x/(1.+d/a**2)
        Y=y/(1.+d/c**2)
        Z=h*np.sqrt(max(0.,1.-(X/a)**2-(Y/c)**2))
        d=.012/np.sqrt((X/a**2)**2+(Y/c**2)**2+(Z/h**2)**2)
    return np.array([x,y,Z*(1.+d/h**2)+BOX[k][1]])

def _tapa_surface(face,x,z):
    # Match the two triangles of every displayed grid cell.
    f=face.reshape(43,62,3)[:,:31,:]
    a=np.clip((x/f[0,-1,0]+1.)*15.,0.,30.)
    h=np.clip((z/f[-1,0,2]+1.)*21.,0.,42.)
    j=np.minimum(29,a.astype(int));i=np.minimum(41,h.astype(int))
    p=a-j;q=h-i
    return ((1.-np.maximum(p,q))*f[i,j,1]+np.minimum(p,q)*f[i+1,j+1,1]
            +np.maximum(0.,p-q)*f[i,j+1,1]+np.maximum(0.,q-p)*f[i+1,j,1])

def apply_pose(b,r,u):
    from pxr import Gf
    k=b.kind
    along,side=u[-1,1:3]
    travel=float(r['travel_m'][-1])
    ids=b.inst.core.ids
    modes=r['modal_m'][-1]
    if k=='castanets':
        # Stroke beyond first closure is elastic compression at the seat.
        # It cannot drive the two rims through one another.
        angle=-np.degrees(np.arcsin(np.clip((BOX[k][1]-travel)/.070,0.,.99)))
        b.set('Upper','xformOp:rotateX',float(angle))
        for j,group in enumerate(['Upper','Lower']):
            part=group+'/Shell'
            v=b.initial(part).copy()
            x=np.clip(-v[:,1]/.070,0,1)
            y=np.clip(.5+v[:,0]/.058,0,1)
            s=1-2*j
            v[:,2]-=s*shape(k,ids,x,y)@(modes*(ids[2]==s))
            v[:,2]=s*np.maximum(0.,s*v[:,2])
            b.deform(part,v)
        return
    pos=_mallet_rest(k,along,side)
    head=b.initial('Mallet/Head').copy()
    if k=='muyu':
        pos[2]-=travel
        # Render local contact compliance against the actual moving lip.
        X,Y=head[:,0]+pos[0],head[:,1]+pos[1]
        H=.045*np.sqrt(np.maximum(0.,1-(X/.0685)**2-(Y/.0625)**2))
        a=np.clip((-Y-.013)/.036,0,1);m=np.clip(.5+X/.091,0,1)
        H-=np.sum(shape(k,ids,a,m)*modes*(ids[2]*X[:,None]<0.),axis=1)
        head[:,2]=np.maximum(head[:,2],H-pos[2])
        for name,sgn in [('Lower',-1),('Upper',1)]:
            part=name+'/Body'
            v=b.initial(part).copy()
            a=np.clip((-v[:,1]-.013)/.036,0,1)
            m=np.clip(v[:,0]/.091+.5,0,1)
            sf=shape(k,ids,a,m)
            v[:,2]-=sf@(modes*(ids[2]==-sgn))
            b.deform(part,v)
    else:
        pos[1]+=travel
        v=b.initial('Face/Tapa').copy()
        if not hasattr(b,'tapa'):
            b.tapa=shape(k,ids,np.clip(.5+v[:,2]/.434,0,1),np.clip(.5+v[:,0]/.274,0,1))
        v[:,1]+=b.tapa@modes
        b.deform('Face/Tapa',v)
        gr=b.initial('Face/Grain').copy()
        gr[:,1]+=_tapa_surface(v,gr[:,0],gr[:,2])
        b.deform('Face/Grain',gr)
        # Offset the compressible felt cap, retaining the computed tool centre.
        skin=_tapa_surface(v,head[:,0]+pos[0],head[:,2]+pos[2])
        head[:,1]=np.minimum(head[:,1],skin-pos[1])
        for j,wire in enumerate(r['wires_m'][-1]):
            part='Snares/Wire_'+str(j)
            v=b.initial(part).copy()
            v[:,1]+=np.sin((.5+v[:,2:3]/.434)*np.pi*np.arange(1,9))@wire+.001*(u[-1,4]-.06)
            b.deform(part,v)
    b.deform('Mallet/Head',head)
    b.set('Mallet','xformOp:translate',Gf.Vec3d(*map(float,pos)))
    if b.last_frame==0:
        start=_mallet_rest(k,*u[0,1:3])
        b.get('Mallet','xformOp:translate').Set(Gf.Vec3d(*map(float,start)),0.)
