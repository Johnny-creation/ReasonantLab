"""Viola and upright double bass. Parameters and lineage in docs/strings7.zh.md."""
from functools import lru_cache
import ctypes as ct
import numpy as np
from scipy.linalg import eigh
from . import bowed,strings7_probe as probe
from .strings7 import ARCH,RATE,FS

SCALE=dict(viola=.370,double_bass=1.060)
ANGLE=dict(viola=8.0,double_bass=7.75)
# Width, rib depth, arch, bridge, crown, upper stop, plate gauges,
# radiating aperture, equivalent neck, cavity, bridge mass and support stiffness.
BODY={
 'viola':(.415,.247,.037,.016,.038,.045,.227,.00335,.00415,.00142,.024,.00356,.00255,1.e5),
 'double_bass':(1.105,.670,.203,.043,.146,.094,.600,.0074,.0088,.0076,.063,.083,.039,6.8e5)}
SHOULDER=((0,0),(.025,.235),(.075,.415),(.18,.677),(.265,.749),(.310,.736),(.352,.704),
          (.366,.729),(.382,.628),(.415,.558),(.46,.532),(.515,.546),(.57,.604),(.603,.697),
          (.618,.754),(.636,.732),(.682,.849),(.742,.948),(.818,1.),(.867,.968),(.930,.815),
          (.967,.58),(.985,.402),(1.,0))
OUTLINE=dict(viola=bowed.OUTLINE,double_bass=SHOULDER)
# g/m, radius mm, kgf, EI N.m2 and effective EA N. See design notes.
STRING={
 'viola':[[5.862331,.590,5.6,.000220,6200.],[2.611132,.437,5.6,.00015,5580.],
          [1.308405,.329,6.3,.000095,7300.],[.749302,.214,8.1,.000051,11300.]],
 'double_bass':[[39.340796,1.421,30.6,.011,40600.],[22.726519,1.166,31.5,.008,35800.],
                [11.782527,.843,29.1,.006,40200.],[6.612211,.672,29.1,.0035,33800.]]}
WOOD=bowed.WOOD
MODES=bowed.MODES
def controls(kind):
    if kind not in ARCH:raise ValueError(kind)
    return bowed.controls('violin')
def strings(kind):
    d=np.array(STRING[kind])
    d[:,:2]*=.001;d[:,2]*=9.80665
    return d

# Adapted from bowed.body_modes. Retain both surfaces for pose binding.
@lru_cache(maxsize=10)
def body_modes(kind, support=1., refinement=1):
    """Mass-normalized modes of two orthotropic plates, bridge and air.

    A line of beam elements adds bass-bar stiffness and inertia. The point
    connector transfers force from the treble foot to the back. Frequencies
    here are eigenvalues, independent of the excitation and the strings.
    """
    L, W, _, _, H, R, stop, ht, hb, hole, neck, volume, mbr, ks = BODY[kind]
    scale = L/.356
    nx, ny = 28*refinement, 16*refinement
    dx, dy = L/nx, W/ny
    mask = []
    for i in range(1, nx):
        for j in range(1, ny):
            width = np.interp(i/nx, *np.array(OUTLINE[kind]).T)
            if abs(2*j/ny-1) < width:
                mask.append((i, j))
    nodes = {ij: k for k, ij in enumerate(mask)}
    n = len(mask)
    # Last three DOFs are the bridge top rocking displacement, vertical
    # translation, and outward excursion of the air through the f holes.
    size = 2*n+3
    mass = np.zeros(size)
    volume_row = np.zeros(size)
    rows = []
    xy = np.array([(i*dx, j*dy-W*.5) for i, j in mask])
    I = np.eye(size)

    def port(x, y, side=0):
        """Bilinear transfer, used reciprocally for force and motion."""
        weights = np.maximum(1.-np.abs((xy-[x, y])/[dx, dy]), 0.)
        a = np.zeros(size)
        a[side*n:(side+1)*n] = weights.prod(axis=1)
        return a/a.sum()

    for side, h in enumerate([ht, hb]):
        rho, Ex, Ey, shear = WOOD[side]
        offset = side*n
        mass[offset:offset+n] = rho*h*dx*dy
        volume_row[offset:offset+n] = (1-2*side)*dx*dy
        # Weak-form bending energy. Rim displacement fixed in the rib frame.
        # Mixed derivative is integrated on grid cells.
        B = h**3*dx*dy/12
        def point(i, j):
            return I[offset+nodes[i, j]] if (i, j) in nodes else 0.
        for i, j in mask:
            center = point(i, j)
            xx = (point(i-1, j) - 2*center + point(i+1, j))/dx**2
            yy = (point(i, j-1) - 2*center + point(i, j+1))/dy**2
            twist = (point(i+1, j+1)-point(i+1, j)-point(i, j+1)+center)/(dx*dy)
            rows.extend([np.sqrt(B*Ex)*xx, np.sqrt(B*Ey)*yy, np.sqrt(4*B*shear)*twist])
            # Local foundation approximates the extra membrane stiffness
            # in an arched shell. Both constants are design estimates.
            rows.append(center*np.sqrt((4.3e6/scale**2)*mass[offset+nodes[i, j]]))
    foot = .016*scale
    width, height = .0055*scale, .010*scale
    for i in range(round(.16*nx), round(.86*nx)):
        left, center, right = [port(k*dx, -foot) for k in (i-1, i, i+1)]
        rows.append((left-2*center+right)*np.sqrt(
            WOOD[0][1]*width*height**3/(12*dx**3)))
        mass += center*WOOD[0][0]*width*height*dx
    post = (stop+.004*scale, foot)
    rows.append(np.sqrt(5.8e6*scale)*(port(*post)-port(*post, side=1)))
    # Bridge feet. A lateral force rotates the crown and loads opposite feet.
    for sign in (-1., 1.):
        d = I[-2] + sign*(foot/H)*I[-3] - port(stop, sign*foot)
        rows.append(np.sqrt(1.35e6*scale)*d)
    mass[-3:] = [.56*mbr, mbr, 1.204*hole*neck]
    volume_row[-1] = -hole
    rows.append(np.sqrt(1.204*343.**2/volume)*volume_row)
    # Different contact areas and locations for shoulder and endpin loading.
    hold = (port(.78*L, -.10*W, 1) if kind == 'viola'
            else port(.92*L, 0., 1))
    rows.append(np.sqrt(ks*support)*hold)
    weighted = np.array(rows)/np.sqrt(mass)
    eig, basis = eigh(weighted.T @ weighted, subset_by_index=[0, MODES-1])
    if eig.min() <= 0:
        raise ArithmeticError("nonpositive plate stiffness")
    basis = basis/np.sqrt(mass[:, None])
    omega = np.sqrt(eig)
    # Modal loss rate incl. support dashpot projected on each retained mode.
    loss = (.015*omega+2.5 + support*(2.8 if kind == "viola" else 12.)*(hold@basis)**2)
    # Compact-source forward observation. Back and hole have different signs
    # from the volume-compression row. Upper spectrum is only approximate.
    radiation = volume_row.copy()
    radiation[n:2*n] *= .32
    radiation[-1] *= -1
    cfg = np.column_stack((omega, loss, basis[-3], basis[-2], radiation@basis,
                           port(stop, -foot)@basis, port(*post, side=1)@basis,
                           basis[-1], hold@basis))
    cfg.flags.writeable = False
    return cfg, basis[:2*n], xy


class Instrument(bowed.Bowed):
    def __init__(self,kind,*,substeps=2,tension=None,support=1.,thermal=True,fixed=False):
        controls(kind)
        if substeps not in [1,2,4] or not 0.<=support<=8.:raise ValueError('substep or support')
        self.kind=kind;self.scale=SCALE[kind]
        self.strings=strings(kind)
        if tension is not None:
            rel=np.asarray(tension)/self.strings[:,2]
            if not np.all((.8<=rel)&(rel<=1.2)):raise ValueError('tension')
            self.strings[:,2]=tension
        d=BODY[kind]
        self.cfg=np.array([self.scale,ANGLE[kind],d[5],d[4],kind=='double_bass',
                           substeps,thermal,fixed,False],float)
        self.modes,self.basis,self.xy=body_modes(kind,float(support))
        self._lib=bowed._library()
        self._state=ct.create_string_buffer(self._lib.bow_bytes())
        self.reset()
    def observe(self):return probe.observe(self)

def create(kind,**kw):return Instrument(kind,**kw)

def panel(kind):
    controls(kind);bass=kind=='double_bass'
    return ('弓毛 · 弦列 · 琴桥与音柱 · '+('尾柱' if bass else '肩托'),
        '改变弓压、弓速或距琴桥位置。弓角决定实际触弦。',1.0,[
            ('弓速','m/s',-.55,.55,.01,.19 if bass else .23),
            ('弓力','N',0.,5. if bass else 2.5,.01,1.70 if bass else .52),
            ('弓角','°',-32.,32.,.25,-ANGLE[kind]),
            ('距琴桥','mm',16,240 if bass else 112,1,100 if bass else 38),
            ('制音力','N',0.,5.,.1,0.)])

def motion(kind,params,duration=1.2):
    controls(kind)
    speed,N,tilt,point,mute=params
    u=np.zeros((1+round(RATE*duration),17))
    u[:,:4]=[speed,N,point*.001,tilt]
    u[:,16]=mute
    return u

def example(kind,seconds=2.):
    u=motion(kind,[a[-1] for a in panel(kind)[3]],seconds)
    t=np.linspace(0,1,len(u))
    u[:,0]*=np.interp(t,[0,.038,.36,.42,.49,.79,.86],[0,1,.88,0,-1.15,-1,0])
    u[:,1]*=np.interp(t,[0,.024,.36,.409,.47,.802,.83],[0,1,1,0,1,1,0])
    u[:,3]*=np.interp(t,[.407,.46],[1.,-1.])
    u[:,6]=(.11+.0018*np.sin(5.1*t*seconds*2*np.pi))*SCALE[kind]
    u[:,10]=np.interp(t,[.615,.638,.812,.88],[0,1,1,0])*(8.2 if kind=='double_bass' else 3.2)
    return u

def apply_pose(b,r,u):
    from pxr import Gf
    from scipy.spatial import cKDTree
    core=b.inst.core
    disp,modal=core.observe()
    a=u[-1];theta=np.radians(a[3])
    h=[];p=a[2]
    for j,line in enumerate(disp):
        part='Strings/Span'+str(j)
        v=b.initial(part).copy().reshape(65,-1,3)
        v[:,:,1]+=line[0,:,None]
        v[:,:,2]-=line[1,:,None]
        b.deform(part,v.reshape(-1,3))
        c=v.mean(1)
        y,z=[np.interp(p,c[:,0],c[:,i]) for i in [1,2]]
        h.append(z+y*np.tan(theta)+core.strings[j,1]/np.cos(theta))
    y=probe.set_travel(b,u)*np.cos(theta)
    height=max(h)+.017*max(0.,1.-a[1]/.04)
    b.set('Bow','xformOp:translate',Gf.Vec3d(float(p),float(y),float(height-y*np.tan(theta))))
    b.set('Bow','xformOp:rotateXYZ',Gf.Vec3f(float(-a[3]),0.,0.))
    rocking,z=r['body_m'][-1,:2]
    # Rotate the crown about the feet. The linear model defines motion at its centre.
    A,H=BODY[b.kind][3:5];rot=-rocking/H
    b.set('Bridge','xformOp:translate',Gf.Vec3d(0.,float(rocking+(A+H)*np.sin(rot)),
                                               float(-z+(A+H)*(1.-np.cos(rot)))))
    b.set('Bridge','xformOp:rotateXYZ',Gf.Vec3f(float(np.degrees(rot)),0.,0.))
    # Interpolate true Ritz shapes with zero displacement along the rib rim.
    if not hasattr(b,'string7_grid'):
        L,W,*_=BODY[b.kind]
        stop=BODY[b.kind][6]
        grid=[]
        tree=cKDTree(core.xy)
        for part in ('Body/Top','Body/Back'):
            v=b.initial(part)
            dist,index=tree.query(np.column_stack((stop-v[:,0],v[:,1])),4)
            weights=1./(dist+.0001)**2
            weights/=weights.sum(axis=1)[:,None]
            weights*=np.clip(2.-dist[:,0]/(W/16),0.,1.)[:,None]
            grid.append((part,index,weights))
        b.string7_grid=grid
    fields=(core.basis@modal).reshape(2,-1)
    for j,(part,index,weights) in enumerate(b.string7_grid):
        v=b.initial(part).copy()
        v[:,2]-=(fields[j,index]*weights).sum(1)
        b.deform(part,v)
