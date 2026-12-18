"""Pressure-driven single and double reeds, in a stepped-bore acoustic network.

Length fields in the published dimension tables are in mm, solver uses SI.
"""
from __future__ import annotations
import ctypes as ct
from dataclasses import asdict, dataclass
from functools import lru_cache
import hashlib
from pathlib import Path
import platform
import subprocess
import tempfile

import numpy as np

FS, RATE = 48000, 2400
RHO, C = 1.204, 343.4
KINDS = ("clarinet", "oboe")
FIELDS = ("reaction", "vibration", "bore_pa", "gap_m", "flow_m3_s", "jet_m3_s",
          "blade1_m", "blade2_m", "contact", "mechanical_j", "pressure_work_j",
          "dissipation_j", "contact_loss_j", "balance_error_j", "bell_m3_s")


@dataclass(frozen=True)
class Vent:
    x: float
    radius: float
    height: float
    angle: float = 0.


@dataclass(frozen=True)
class Profile:
    kind: str
    reference: str
    bore: tuple
    holes: tuple
    blades: int
    gap_mm: float
    width_mm: float
    pressure_area_mm2: float
    static_closure_pa: float
    frequency_hz: float
    damping_s: float
    recovery: float = 0.
    throat_mm2: float = 4.
    outward: bool = False
    cavity_cm3: float = 0.

    def radius(self, x):
        return np.interp(x,*np.array(self.bore).T)


# Nederveen (1964), Table II. Minimum and maximum measured diameters
# bracket the effective cylindrical area used for the 24 undercut holes.
_L = (155,169,194,204,215,231,239,243,253,272,286,289,290,308,322,348,364,369,
      388,412,443,471,503,542)
_SMALL = (3,4.5,6.2,5.3,5,4.6,7.8,5,5,5,6.4,6,6,7.1,5.1,7.8,8.7,8,7.8,9.2,10,12.4,11,12.3)
_LARGE = (3,7,8,7.5,8,7,7.8,8.5,9,7.5,12,8.5,7,11,9,10.5,11,11,11.5,11.5,12.5,14,13,14)
_H = (12.5,7,7,7,7,4,10,7,10,7,10,7,7,7,7,7,9,7,9,9,5,4,5,4)
_A = (180,65,-55,0,140,65,-80,0,90,0,0,120,-120,0,-65,0,105,0,-50,0,0,0,-35,-40)
CLARINET = Profile(
    "clarinet","https://publications.tno.nl/publication/34619870/VaSwIU/nederveen-1964-calculations.pdf",
    ((0,7.4),(471,7.4),(503,7.75),(542,8.4),(585,10.1),(612,14.5),(630,19.),
     (641,24.),(650,31.)),
    tuple(Vent(x,float(np.sqrt(a*b)/2),h,angle)
          for x,a,b,h,angle in zip(_L,_SMALL,_LARGE,_H,_A,strict=True)),
    1,.58,13.,105.,7200.,2600.,4200.)

# Plitnik & Strong (1979), Tables III–IV, Strasser. Measured stations
# below run backwards from the bell. Use cumulative distances to resolve
# the ambiguous penultimate joint label and the continuous staple variant.
_FROM_BELL = (97.2,137.2,171.1,205.7,236,275.9,292.4,304.9,320.6,340.3,
              369.7,400.4,416,433.5,444.2,462.3,474.2,484.5,514.1,570.2)
_DIAM = (11.,10.,7.,9.,7.2,6.,6.6,8.2,5.2,6.,4.5,4.2,5.,3.9,3.2,2.2,3.6,3.6,2.6,2.6)
_T = (6,6,6,6,6,8.5,6,6,6,8.5,6.5,9.5,6,9.5,6,6,6,6.5,7,7)
_O = (0.,-35.,30.,0.,-45.,0.,50.,0.,-50.,0.,48.,0.,-55.,0.,80.,-60.,0.,85.,-95.,180.)
OBOE = Profile(
    "oboe","https://physics.byu.edu/docs/publication/1526",
    ((0.,1.15),(46.8,2.35),(278.5,5.1),(516.8,7.5),(552.1,9.5),(625.3,18.2)),
    tuple(Vent(round(625.3-x,4),d/2,h,angle) for x,d,h,angle in
          reversed(list(zip(_FROM_BELL,_DIAM,_T,_O,strict=True)))),
    2,.56,6.,15.,33000.,2850.,6200.,.8,cavity_cm3=.15)


def geometry(kind):
    if kind not in KINDS:
        raise ValueError("unknown reed instrument")
    return CLARINET if kind=="clarinet" else OBOE


def controls(kind):
    g = geometry(kind)
    return ["pressure_pa", "lip_force_n", "register_open",
            *[f"open_{j}" for j in range(1,len(g.holes))], "leak_mm2"]


def panel(kind):
    g = geometry(kind)
    single = g is CLARINET
    return ("单簧片 · 圆柱管 · 音孔" if single else "双簧片 · 锥管 · 音孔",
            "长按送气。调节唇力可使簧片闭合，换音区键与指孔会改变管内反馈。",
            .55 if single else .27,
            [("口压","Pa",0,12000 if single else 36000,10,3500 if single else 8800),
             ("唇力","N",0,1,.005,.09 if single else .37),
             ("换音区键","%",0,100,1,0),
             ("下游开孔","孔",0,len(g.holes)-1,.05,0),
             ("每孔漏气","mm²",0,1,.005,0)])


def _pose(knobs, values, seconds):
    if (len(values)!=len(knobs) or not 1/RATE<=seconds<=250 or
            any(not k[2]<=u<=k[3] for k,u in zip(knobs,values))):
        raise ValueError("control limits")
    return round(seconds*RATE)+1


def motion(kind, params, duration=1.2):
    count = _pose(panel(kind)[3],params,duration)
    pressure, lip, register, opened, leak = params
    c = np.empty((count,len(controls(kind))))
    c[:,:3] = pressure,lip,.01*register
    c[:,3:-1] = np.clip(opened-np.arange(c.shape[1]-4)[::-1],0.,1.)
    c[:,-1] = leak
    return c


def example(kind, seconds=2.):
    c = motion(kind,[knob[-1] for knob in panel(kind)[3]],seconds)
    t = np.linspace(0.,1.,len(c))
    c[:,0] *= np.interp(t,[0.,.025,.063,.36,.54,.73,.81,1.],[0,0,1,1,1.15,1,0,0])
    c[:,-2] = np.interp(t,[.25,.26,.65,.66],[0,1,1,0])
    c[:,-3] = np.interp(t,[.42,.44,.52,.54],[0,1,1,0])
    return c


def parameters(kind):
    g = geometry(kind)
    return dict(profile=asdict(g), controls=controls(kind), rho_kg_m3=RHO, sound_m_s=C,
                dimensions="mm, degrees", basis="Measured stations and holes, inferred mechanics",
                materials_kg_m3=dict(grenadilla=1190,silver=10360,cane=690,cork=240))


def _grid(g, *, length_scale=1., cylinders=(), cell_mm=12.):
    """Plane positions, vent loads, then variable propagation segments.

    Closely clustered holes share pressure at a plane while retaining their
    own aperture, admittance, flow, pad motion and radiation state.
    """
    groups = []
    for i,h in enumerate(g.holes):
        if not groups or h.x-groups[-1][0][1].x >= 7:
            groups.append([])
        groups[-1].append((i,h))
    junctions = {float(np.mean([h.x for i,h in group])):group for group in groups}
    stations = {0.,g.bore[-1][0], *junctions}
    for a,b,_,_ in cylinders:
        stations.update((a,b))
    for x,_ in g.bore[1:-1]:
        if min(abs(x-y) for y in stations) >= 6.:
            stations.add(x)
    nodes = sorted(stations)
    grid = []
    paths = {(a,b):(i,extra) for a,b,i,extra in cylinders}
    for a,b in zip(nodes[:-1],nodes[1:]):
        if (a,b) in paths:
            parts = 1
        else:
            tapered = abs(g.radius(a)-g.radius(b))>.001
            parts = max(1,int(np.ceil((b-a)/(cell_mm if tapered else 82.))))
        grid.extend(np.linspace(a,b,parts+1)[:-1])
    grid.append(nodes[-1])
    loads = np.zeros((len(g.holes),6))
    tube = np.zeros((len(grid),5))
    for j,x in enumerate(grid):
        tube[j,:2] = .001*x*length_scale, .001*g.radius(x)
        if j+1<len(grid) and (x,grid[j+1]) in paths:
            k,extra = paths[x,grid[j+1]]
            tube[j,2:4] = k,.001*extra
        for i,h in junctions.get(x,()):
            a = .001*g.radius(x)
            r,t = .001*h.radius,.001*h.height
            d = r/a
            inner = r*np.polyval((.502,-1.640,2.138,-1.566,-.095,.822),d)
            volume = t*r*r/(8*a*(a+t))
            loads[i,:] = j,r,t+volume,inner,.001*h.x,.8216-.47*(r/(a+t))**.8
            tube[j,4] += (-.35+.06*np.tanh(2.7*t/r))*r*d*d
    return tube,loads


@lru_cache(maxsize=1)
def _lib():
    path = Path(__file__).resolve().with_suffix(".c")
    key = hashlib.sha256(platform.platform().encode()+path.read_bytes()).hexdigest()[:20]
    target = Path.home()/".cache"/"resonantlab"/"native"/f"reeds_{key}.so"
    target.parent.mkdir(parents=True,exist_ok=True)
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=target.parent) as d:
            tmp = Path(d)/"native.so"
            subprocess.run(["cc","-O3","-std=c99","-fPIC","-shared",str(path),
                            "-o",str(tmp),"-lm"],check=True)
            tmp.replace(target)
    lib = ct.CDLL(str(target))
    p,i = ct.c_void_p,ct.c_int
    lib.pipe_size.restype = ct.c_size_t
    lib.pipe_init.argtypes = [p,p,i,p,i,p]
    lib.pipe_init.restype = i
    lib.pipe_run.argtypes = [p,i,p,p,p,p,p]
    lib.pipe_run.restype = i
    return lib


class PressurePipe:
    """One independent tube, excitation mechanism, keys and acoustic history."""

    def __init__(self, profile, bounds, *, cylinders=(), oversample=2,
                 feedback=True, length_scale=1., loss_scale=1., cell_mm=12.):
        if (oversample not in (2,4) or not .9<=length_scale<=1.1
                or not .2<=loss_scale<=2 or not 8<=cell_mm<=24):
            raise ValueError("invalid acoustic mesh or loss setting")
        self.profile = g = profile
        self._rate = int(FS*oversample)
        self.bounds = np.array(bounds,dtype=float)
        self.tube,self.loads = _grid(g,length_scale=length_scale,cylinders=cylinders,
                                      cell_mm=cell_mm)
        self.config = np.array([self._rate,RHO,C,len(self.bounds),g.blades,.001*g.gap_mm,
                                .001*g.width_mm,1e-6*g.pressure_area_mm2,g.static_closure_pa,
                                g.frequency_hz,g.damping_s,g.recovery,g.throat_mm2*1e-6,
                                g.outward,bool(feedback),loss_scale,g.cavity_cm3*1e-6],dtype=np.float64)
        for a in (self.bounds,self.tube,self.loads,self.config):
            a.flags.writeable = False
        self._lib = _lib()
        self._state = ct.create_string_buffer(self._lib.pipe_size())
        self.reset()

    def reset(self):
        if self._lib.pipe_init(self._state,self.config.ctypes.data,len(self.tube),
                               self.tube.ctypes.data,len(self.loads),self.loads.ctypes.data):
            raise ValueError("tube length or hole layout outside acoustic limits")
        self.elapsed = 0

    def advance(self,ctrl):
        return self._run(ctrl,False)

    def _run(self,ctrl,probe):
        u = np.ascontiguousarray(ctrl,dtype=np.float64)
        if (u.ndim!=2 or u.shape[1]!=len(self.bounds) or not 2<=len(u)<=600001 or
                not np.isfinite(u).all() or np.any(u<0) or np.any(u>self.bounds)):
            raise ValueError("invalid pressure-pipe knots")
        n = len(u)-1
        trace = np.empty((n,len(FIELDS)))
        pcm = np.empty(n*20)
        positions = np.empty((n,len(self.loads) or (1 if len(self.bounds)==5 else 3)))
        response = np.empty(n*(self._rate//RATE)) if probe else None
        error = self._lib.pipe_run(self._state,n,u.ctypes.data,pcm.ctypes.data,
                                   trace.ctypes.data,positions.ctypes.data,
                                   None if response is None else response.ctypes.data)
        if error or not np.isfinite(pcm).all() or not np.isfinite(trace).all():
            step = self.elapsed+error
            self.reset()
            raise FloatingPointError(f"pressure pipe out of range at {step}")
        self.elapsed += n
        if probe:
            return self._rate,response
        return dict(audio=pcm,opening=positions,**dict(zip(FIELDS,trace.T,strict=True)))

    def impedance_impulse(self, pose, seconds=.4):
        """Bore pressure response to one internal tick of 1 cubic metre/s."""
        if not 1/RATE<=seconds<=4:
            raise ValueError("probe duration")
        self.reset()
        u = np.tile(np.asarray(pose,dtype=float),(round(seconds*RATE)+1,1))
        out = self._run(u,True)
        self.reset()
        return out


class ReedPipe(PressurePipe):
    def __init__(self,kind,**options):
        g = geometry(kind)
        super().__init__(g,[40000,1.,*([1.]*len(g.holes)),1.],**options)


def create(kind,**options):
    return ReedPipe(kind,**options)


def apply_pose(binding,r,u):
    g = geometry(binding.kind)
    for j,amount in enumerate(r["opening"][-1],1):
        binding.set(f"Keys/Cup_{j:02}","xformOp:rotateX",float(-14*amount))
    for j in range(g.blades):
        part = f"Exciter/Blade{j+1}"
        points = binding.initial(part).copy()
        along = np.clip((points[:,0].max()-points[:,0])/np.ptp(points[:,0]),0,1)
        points[:,2] -= (-1)**j*along**2*r[f"blade{j+1}_m"][-1]
        binding.deform(part,points)
