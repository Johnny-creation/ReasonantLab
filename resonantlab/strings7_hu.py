"""Two travelling bow contacts and three independently reduced soundboxes."""
import ctypes as ct
from dataclasses import dataclass
from functools import lru_cache
import numpy as np
from scipy.linalg import eigh
from . import erhu,strings7_probe as probe
from .strings7 import RATE,FS,HU

@dataclass(frozen=True)
class Spec:
    L:float
    rod:float
    aperture:float
    wall:float
    depth:float
    spacing:float
    bridge:float
    foot:float
    mass:float
    density:float
    membrane:float
    thickness:float
    bow:float
    facets:int
    rear_window:bool

# 'aperture' denotes the free radius or the apothem of the open octagon.
SPEC={
 'zhonghu':Spec(.47,.86,.0465,.006,.150,.0056,.011,.008,.00076,.51,3780.,.0006,.89,8,True),
 'gaohu': Spec(.35,.80,.0375,.0055,.130,.0048,.008,.0065,.00043,.355,4700.,.00043,.815,0,False),
 'banhu': Spec(.34,.72,.042,.005,.055,.005,.010,.0073,.00062,365.,0.,.00225,.835,0,False)}
STRING={
 'zhonghu':[[.001414348,.000254,48.,.000180,9800.],[.000629979,.000175,48.,.000110,9200.]],
 'gaohu': [[.000584420,.000166,44.,.000038,8400.],[.000248489,.000101,42.,.000022,6050.]],
 'banhu': [[.000536229,.000155,48.,.000042,8650.],[.000258760,.000104,52.,.000025,6600.]]}
# Radius profile of the truncated coconut chamber from front to rear outlet.
COCONUT=([0.,.08,.26,.41,.59,.73,.86,.94,1.],[1.,1.014,1.035,1.025,.961,.88,.74,.594,.43])
TIMBER=np.array([8.2e9,.72e9,.64e9,.27])

def controls(kind):
    if kind not in HU:raise ValueError(kind)
    return erhu.FIELDS.copy()

def radius(kind,angle):
    d=SPEC[kind]
    if d.facets:
        step=2.*np.pi/d.facets
        return d.aperture/np.cos(np.mod(angle,step)-step*.5)
    return np.zeros_like(angle)+d.aperture

@lru_cache(None)
def grid(kind,rings=10):
    if type(rings)!=int or not 8<=rings<=18:raise ValueError('rings')
    pts=[np.zeros((1,2))]
    for i in range(1,rings+1):
        theta=np.arange(8*i)*np.pi/(4*i)
        r=radius(kind,theta)*i/rings
        pts.append(np.column_stack([r*np.cos(theta),r*np.sin(theta)]))
    xy=np.vstack(pts)
    # A ring r has r segments per octant. Its neighbour has r-1.
    # Alternate outer and inner edges to tile the annulus exactly. In
    # particular, never form triangles along the straight octagon rim.
    def node(r,j):
        if not r:return 0
        return 1+4*r*(r-1)+j%(8*r)
    faces=[]
    for r in range(1,rings+1):
        for sector in range(8):
            for i in range(r):
                a=sector*r+i
                b=sector*(r-1)+i
                faces.append((node(r,a),node(r,a+1),node(r-1,b)))
                if i<r-1:faces.append((node(r,a+1),node(r-1,b+1),node(r-1,b)))
    tri=np.asarray(faces,dtype=np.int32)
    xy.flags.writeable=False;tri.flags.writeable=False
    return xy,tri,len(xy)-len(pts[-1])

def elements(xy,tri):
    """Positive triangle areas and linear shape gradients, in SI units."""
    v=xy[tri]
    a=v[:,1]-v[:,0];b=v[:,2]-v[:,0]
    det=a[:,0]*b[:,1]-a[:,1]*b[:,0]
    scale=(a*a+b*b).sum(axis=1)
    if not np.isfinite(det).all() or np.any(det<=1.e-8*scale):
        raise ArithmeticError('degenerate or inverted soundbox triangle')
    # Columns of the inverse edge map are the interior node gradients.
    gx=np.column_stack((a[:,1]-b[:,1],b[:,1],-a[:,1]))
    gy=np.column_stack((b[:,0]-a[:,0],-b[:,0],a[:,0]))
    return .5*det,np.stack((gx,gy),axis=1)/det[:,None,None]

@lru_cache(maxsize=15)
def modes(kind,membrane,thickness,depth,coupled,rings):
    """Ritz reduction of membrane or bending plate and a variable area duct."""
    d=SPEC[kind]
    xy,tri,n=grid(kind,rings)
    if not .7*d.depth<=depth<=1.5*d.depth:raise ValueError('depth')
    if kind=='banhu':
        if membrane or not .00135<=thickness<=.0036:raise ValueError('wood face')
        density=d.density*thickness
    else:
        if thickness!=d.thickness or not .35*d.membrane<=membrane<=2.*d.membrane:
            raise ValueError('membrane or thickness')
        density=d.density
    cells=24;size=n+2+cells
    area,grad=elements(xy,tri)
    # Lumped masses and weak derivative energy for every triangle.
    M=np.zeros(size)
    Lx=np.zeros((n,n));Ly=np.zeros_like(Lx)
    for i in range(3):
        a=tri[:,i];ok=a<n
        np.add.at(M,a[ok],area[ok]*density/3)
        for j in range(3):
            b=tri[:,j];both=ok&(b<n)
            for axis,Q in enumerate([Lx,Ly]):
                np.add.at(Q,(a[both],b[both]),(area*grad[:,axis,i]*grad[:,axis,j])[both])
    K=np.zeros((size,size))
    if kind=='banhu':
        # Orthotropic bending, simply supported boundary. Weak curvatures
        # use the consistent Laplacian operators divided by lumped area.
        Ex,Ey,G,nu=TIMBER
        B=thickness**3/(12*(1.-nu**2*Ey/Ex))
        dA=(M[:n]/density)[:,None]
        X=Lx/np.sqrt(dA);Y=Ly/np.sqrt(dA)
        K[:n,:n]=B*(Ex*(X.T@X)+Ey*(Y.T@Y)+(nu*Ey+2.*G)*(X.T@Y+Y.T@X))
    else:
        K[:n,:n]=membrane*(Lx+.87*Ly)
    head=M.copy()/density
    I=np.eye(size)
    M[n:n+2]=[d.mass,.44*d.mass]
    for sign in [-1.,1.]:
        r=xy[:n]-[sign*.54*d.foot,0.]
        w=np.exp(-np.sum(r*r,1)/(2.*(.43*d.foot)**2))
        b=I[n]+sign*.54*I[n+1]
        b[:n]-=w/w.sum()
        K+=1.7e5*np.outer(b,b)
    rho,c=1.204,343.
    profile=(np.interp(np.linspace(0.,1.,cells+1),*COCONUT) if kind=='banhu'
            else np.ones(cells+1))
    S=area.sum()*profile**2
    dx=depth/cells
    M[n+2:]=rho*S[1:]*dx
    M[-1]+=rho*S[-1]*(.6*np.sqrt(S[-1]/np.pi)-.5*dx)
    prev=head if coupled else np.zeros_like(head)
    for j in range(cells):
        q=S[j+1]*I[n+2+j]
        slope=q-prev
        gain=rho*c*c/(.5*(S[j]+S[j+1])*dx)
        if not j:pressure=gain*slope
        K+=gain*np.outer(slope,slope)
        prev=q
    vv=np.sqrt(M)
    w2,V=eigh(K/vv[:,None]/vv[None,:],subset_by_index=[0,erhu.MODES-1])
    if w2.min()<=0:raise ArithmeticError('nonpositive mode')
    V/=vv[:,None];w=np.sqrt(w2)
    # Same bandwidth in each substep study. Suppress branches above 11 kHz.
    ok=w<2.*np.pi*11000.
    damping=3.+(.011 if kind=='banhu' else .017)*w+.043*V[-1]**2+.010*V[n]**2
    coeff=np.column_stack([w,damping,V[n],V[n+1],head@V,S[-1]*V[-1],V[0],V[-1],pressure@V])
    coeff[~ok]=0.;V[:,~ok]=0.
    coeff.flags.writeable=False;V.flags.writeable=False
    return coeff,V[:n]

class Instrument(erhu.Erhu):
    def __init__(self,kind,*,membrane=None,thickness=None,depth=None,tension=None,rings=10,
                 thermal=True,coupled=True,substeps=2):
        self.kind=kind
        d=SPEC[kind]
        self.rings=rings
        if substeps not in (1,2,4):raise ValueError('substeps')
        if kind=='banhu' and membrane is not None:raise ValueError('wood face')
        if kind!='banhu' and thickness is not None:raise ValueError('tensioned membrane')
        self.strings=np.array(STRING[kind],float)
        if tension is not None:
            rel=np.asarray(tension)/self.strings[:,2]
            if not np.all((.7<=rel)&(rel<=1.3)):raise ValueError('tension')
            self.strings[:,2]=tension
        self.cfg=np.array([d.L,d.spacing,d.bridge,d.foot,substeps,thermal,coupled],float)
        self.modes,self.basis=modes(kind,d.membrane if membrane is None else float(membrane),
              d.thickness if thickness is None else float(thickness),d.depth if depth is None else float(depth),
              bool(coupled),rings)
        self._lib=erhu._library()
        self._state=ct.create_string_buffer(self._lib.erhu_bytes())
        self.reset()
    def observe(self):return probe.observe(self)

def create(kind,**kw):return Instrument(kind,**kw)

def panel(kind):
    d=SPEC[kind]
    title={'zhonghu':'八方琴筒 · 低音弦组与张膜','gaohu':'圆形琴筒 · 双弦与张膜',
           'banhu':'椰壳共鸣腔 · 桐木振板'}[kind]
    return (title,'横向施力带动弓毛越过两弦间隙，改变正负号换弦。',1.25,[
       ('弓速','m/s',-.55,.55,.01,.30 if kind=='gaohu' else .21),
       ('侧向力','N',-1.8,1.8,.01,{'zhonghu':-.29,'gaohu':-.28,'banhu':-.28}[kind]),
       ('距琴码','mm',59,135,1,59 if kind=='gaohu' else 79),
       ('按弦位置','mm',0,round(.56*d.L*1000),1,0),
       ('制音力','N',0.,4.,.1,0.)])

def motion(kind,params,duration=1.2):
    controls(kind)
    speed,bias,point,stop,mute=params
    u=np.empty((1+round(duration*RATE),7))
    u[:]=[speed,bias,.001*point,.001*stop,2.7 if stop>0 else 0.,0.,mute]
    return u

def example(kind,seconds=2.):
    u=motion(kind,[q[-1] for q in panel(kind)[3]],seconds)
    t=np.linspace(0,1,len(u))
    u[:,0]*=np.interp(t,[0,.04,.36,.42,.48,.81,.87],[0,1.02,.84,0,-1.,-1.11,0])
    u[:,1]*=np.interp(t,[0,.021,.38,.44,.80,.85],[0,1,1,-.80 if kind=='gaohu' else -.95,-.80 if kind=='gaohu' else -.95,0])
    u[:,3]=SPEC[kind].L*(.113+.003*np.sin(2*np.pi*5.1*seconds*t))
    u[:,4]=np.interp(t,[.605,.625,.86,.91],[0,2.7,2.7,0])
    return u

def apply_pose(b,r,u):
    from pxr import Gf
    core=b.inst.core;d=SPEC[b.kind]
    disp,modal=core.observe()
    for j,v in enumerate(disp):
        part='Strings/Span'+str(j)
        pts=b.initial(part).copy().reshape(65,-1,3)
        pts[:,:,0]+=v[0,:,None];pts[:,:,1]+=v[1,:,None]
        b.deform(part,pts.reshape(-1,3))
    pts=b.initial('Resonator/Face').copy().reshape(2,-1,3)
    pts[:,:len(core.basis),0]+=(core.basis@modal)[None,:]
    b.deform('Resonator/Face',pts.reshape(-1,3))
    q=r['body_m'][-1]
    b.set('Bridge','xformOp:translate',Gf.Vec3d(float(q[0]),0.,0.))
    b.set('Bridge','xformOp:rotateXYZ',Gf.Vec3f(0.,0.,float(np.degrees(-q[1]/d.foot))))
    b.set('Bow','xformOp:translate',Gf.Vec3d(float(d.bridge+probe.set_travel(b,u)),
                                        float(r['hair_m'][-1]),float(u[-1,2])))
