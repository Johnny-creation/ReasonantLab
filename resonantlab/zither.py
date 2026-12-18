"""Pipa and guzheng. Contact coordinates are in metres, forces in newtons.

Origin at the centre of the fixed plucking bridge. X grows toward the nut
(pipa) or across the movable bridges to the left rail (guzheng). Z points
out of the soundboard, measured from the unloaded string-centre plane.
"""
from functools import lru_cache
from pathlib import Path
import ctypes as ct
import hashlib
import platform
import subprocess
import tempfile

import numpy as np
from scipy.linalg import eigh

RATE, FS = 2400, 48000
COUNTS = {"pipa": 4, "guzheng": 21}
SPACING = {"pipa": .011, "guzheng": .015}
PLANE = {"pipa": .018, "guzheng": .050}
WIDTH, MODES, LIMIT = 9, 56, 21
PIPA_L = .734
RAIL = 1.377
# From the treble edge. SI lengths, g/m, N. Pipa measurements and initial
# tension estimates use Chin & Steele 2011, Table I (Shanghai strings).
BRIDGES = np.array([.150, .170, .200, .225, .250, .275, .300, .330, .356, .380, .405,
                    .430, .460, .490, .520, .550, .580, .620, .690, .780, .900])
G_MU = np.array([.54, .64, .73, .80, .91, 1.10, 1.22, 1.32, 1.61, 1.92, 2.30,
                 2.70, 3.12, 3.65, 4.35, 5.05, 5.95, 6.85, 7.95, 8.8, 9.6])
G_T = np.array([67.06, 72.18, 90.45, 88.71, 98.88, 114.78, 107.13, 111.32, 111.73,
                120.50, 130.14, 121.77, 127.81, 119.97, 127.80, 131.74, 122.06,
                127.44, 129.54, 145.43, 167.65])
# Six xiang and 24 pin. Positions locate physical contact surfaces only.
FRET_X = PIPA_L*2.**(-np.arange(1, 31)/12)
FRET_GAP = .00075+.0028*(1.-FRET_X/PIPA_L)
# Plate bounds and effective timber parameters.
BOX = {"pipa": (-.116, .505, .315, .074, .0038, .0053, .0058),
       "guzheng": (-.097, 1.493, .366, .083, .0084, .0055, .036)}
WOOD = ((302., 6.7e9, .61e9, .57e9), (543., 9.7e9, 1.25e9, .88e9))
PEAR = ((0., .09), (.02, .42), (.07, .71), (.13, .89), (.22, 1.), (.29, .982),
        (.38, .919), (.52, .748), (.70, .477), (.87, .278), (1., .182))


def controls(kind):
    if kind not in COUNTS:
        raise ValueError("expected pipa or guzheng")
    return ["pick_x_m", "pick_y_m", "pick_z_m", "pick_radius_m", "left_x_m",
            "left_y_m", "left_force_N", "push_N", "mute_N"]


def strings(kind):
    """Columns [length, y, kg/m, radius, tension, EI, EA] from high to low."""
    controls(kind)
    n = COUNTS[kind]
    y = (np.arange(n)-.5*(n-1))*SPACING[kind]
    if kind == "pipa":
        L = np.full(n, PIPA_L)
        mu = np.array([.42, 1.015, 1.59, 3.088])*.001
        r = np.array([.1194, .1932, .2846, .3938])*.001
        T = np.array([44.206, 60.784, 74.346, 81.256])
        core = np.array([39.8, 47.4, 50.5, 60.4])*1.e-6
        EA = 7*200.e9*np.pi*core**2
        EI = np.array([.0000627, .000121, .000347, .000815])
    else:
        L, mu, T = BRIDGES, G_MU*.001, G_T
        # Design gauges for a nylon-covered steel core, plus bass winding.
        core = .000136+.000154*np.linspace(0., 1., n)
        r = np.sqrt(mu/(3440.*np.pi))
        EA = 195.e9*np.pi*core**2
        EI = .25*EA*core**2
    return np.column_stack((L, y, mu, r, T, EI, EA))


@lru_cache(maxsize=8)
def soundbox(kind, loc):
    """Two finite-difference plates, transverse braces, bridge mass, enclosure."""
    is_g = kind == "guzheng"
    x0, x1, width, depth, top, back, volume = BOX[kind]
    nx, ny = (37, 12) if is_g else (23, 15)
    dx, dy = (x1-x0)/nx, width/ny
    keys = [(i, j) for i in range(1, nx) for j in range(1, ny)
            if is_g or abs(j/ny*2.-1.) < np.interp(i/nx, *np.array(PEAR).T)]
    index = {ij:k for k, ij in enumerate(keys)}
    coords = np.array([(x0+i*dx, dy*j-width*.5) for i, j in keys])
    n = len(keys)
    ports = len(loc)
    # Add one crown displacement DOF per saddle. Pipa saddles are tied
    # by a stiff bridge beam, guzheng posts are independent.
    dim = 2*n+ports+1
    rows = []
    mass = np.zeros(dim)
    air = np.zeros(dim)
    axes = np.eye(dim)

    def transfer(x, y):
        w = np.maximum(1.-abs(coords-[x, y])/[dx, dy], 0.).prod(axis=1)
        if w.sum() == 0.:
            raise ValueError("bridge outside top")
        out = np.zeros(dim)
        out[:n] = w/w.sum()
        return out

    for side, h in enumerate((top, back)):
        rho, E, transverse, shear = WOOD[side]
        offset = side*n
        mass[offset:offset+n] = dx*dy*rho*h
        air[offset:offset+n] = (1-2*side)*dx*dy
        B = h**3/12*dx*dy
        def node(i, j):
            return axes[offset+index[i, j]] if (i, j) in index else 0.
        for i, j in keys:
            c = node(i, j)
            rows.append(np.sqrt(E*B)/dx**2*(node(i-1, j)+node(i+1, j)-2*c))
            rows.append(np.sqrt(transverse*B)/dy**2*(node(i, j-1)+node(i, j+1)-2*c))
            rows.append(np.sqrt(4*shear*B)/(dx*dy)*
                        (node(i+1, j+1)-node(i, j+1)-node(i+1, j)+c))
    # Discrete beam energy for transverse internal bars.
    for x in ([.18, .55, .94, 1.27] if is_g else [.086, .262]):
        w, h = (.013, .024) if is_g else (.008, .015)
        for j in range(2, ny-1):
            y = j*dy-width*.5
            if not is_g and abs(y) > .061:
                continue
            a, b, c = [transfer(x, y+u) for u in (-dy, 0., dy)]
            rows.append(np.sqrt(WOOD[0][1]*w*h**3/(12*dy**3))*(a-2*b+c))
            mass += b*WOOD[0][0]*w*h*dy
    for j, (x, y) in enumerate(loc):
        k = 2*n+j
        mass[k] = .016 if is_g else .004
        for d in (-1., 1.):
            foot = transfer(x+.013*d, y) if is_g else transfer(x, y+.007*d)
            rows.append(np.sqrt(1.1e6 if is_g else 1.7e6)*(axes[k]-foot))
        if j and not is_g:
            rows.append(np.sqrt(9.e5)*(axes[k]-axes[k-1]))
    area = .008 if is_g else .00055
    mass[-1] = 1.204*area*(.064 if is_g else .026)
    air[-1] = -area
    rows.append(np.sqrt(1.204*343.**2/volume)*air)
    D = np.array(rows)/np.sqrt(mass)
    eig, modes = eigh(D.T@D)
    modes /= np.sqrt(mass[:, None])
    omega = np.sqrt(eig)
    air[-1] *= -1.
    air[n:2*n] *= .40
    # Retain the lowest modes plus high bridge-to-observer residue modes
    # across the spectrum. Dropped modes remove complete passive branches.
    score = abs(air@modes)*np.linalg.norm(modes[2*n:2*n+ports], axis=0)
    score[(omega > 2*np.pi*9500)] = -np.inf
    keep = list(range(10))
    for low, high, count in [(0, 600, 10), (600, 1300, 12), (1300, 2600, 12),
                             (2600, 9500, 12)]:
        eligible = np.where((omega>low*2*np.pi)&(omega<=high*2*np.pi))[0]
        eligible = np.setdiff1d(eligible, keep)
        keep.extend(eligible[np.argsort(-score[eligible])[:count]])
    rest = np.setdiff1d(np.arange(len(eig)), keep)
    keep.extend(rest[np.argsort(-score[rest])[:MODES-len(keep)]])
    keep = np.sort(keep)
    modes, omega = modes[:, keep], omega[keep]
    cfg = np.zeros((MODES, 3+LIMIT))
    cfg[:, 0] = omega
    cfg[:, 1] = .021*omega+2.9
    cfg[:, 2] = air@modes
    cfg[:, 3:3+ports] = modes[2*n:2*n+ports].T
    cfg.flags.writeable = False
    return cfg


@lru_cache(maxsize=1)
def _library():
    src = Path(__file__).with_suffix(".c")
    key = hashlib.sha256((platform.system()+platform.machine()).encode()+
                         src.read_bytes()+src.with_name("bowed.c").read_bytes())
    folder = Path.home()/".cache"/"resonantlab"/"native"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder/("zither_"+key.hexdigest()[:20]+".so")
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=folder) as d:
            tmp = Path(d)/"zither.so"
            subprocess.run(["cc", "-O3", "-std=c99", "-fPIC", "-shared", str(src),
                            "-o", str(tmp), "-lm"], check=True)
            tmp.replace(target)
    lib = ct.CDLL(str(target))
    p = ct.c_void_p
    lib.zither_bytes.restype = ct.c_size_t
    lib.zither_init.argtypes = [p, p, p, p, p]
    lib.zither_init.restype = ct.c_int
    lib.zither_run.argtypes = [p, ct.c_int, p, p, p, p]
    lib.zither_run.restype = ct.c_int
    lib.zither_pose.argtypes = [p, p]
    lib.zither_pose.restype = None
    return lib


class Zither:
    def __init__(self, kind, *, tension=None, bridge_offset=0., fret_raise=0.,
                 pick_stiffness=4700., slip=1., substeps=None):
        self.kind = kind
        if substeps is None:
            substeps = 2 if kind == "pipa" else 1
        self.strings = strings(kind)
        self.n = len(self.strings)
        if tension is not None:
            ratio = np.asarray(tension)/self.strings[:, 4]
            if not np.all((ratio >= .7) & (ratio <= 1.3)):
                raise ValueError("tension outside bounds")
            self.strings[:, 4] = tension
        if (substeps not in (1, 2, 4) or not 500 <= pick_stiffness <= 2.e4 or
                not 0. <= slip <= 4.):
            raise ValueError("invalid grid, pick or transfer")
        is_g = kind == "guzheng"
        if not is_g and np.any(bridge_offset):
            raise ValueError("pipa has a fixed bridge")
        if is_g and np.any(fret_raise):
            raise ValueError("guzheng has no frets")
        if not np.all(abs(np.asarray(bridge_offset)) <= .025):
            raise ValueError("bridge offset must be within ±25 mm")
        self.strings[:, 0] += bridge_offset
        self.frets = np.column_stack((FRET_X, FRET_GAP-np.asarray(fret_raise)))
        if not np.all((self.frets[:, 1] > .0001) & (self.frets[:, 1] < .009)):
            raise ValueError("unsupported fret height")
        loc = tuple((row[0] if is_g else 0., row[1]) for row in self.strings)
        self.cfg = np.array([self.n, RAIL, substeps, pick_stiffness, slip, SPACING[kind]])
        self.modes = soundbox(kind, loc)
        self._lib = _library()
        self._state = ct.create_string_buffer(self._lib.zither_bytes())
        self.reset()

    def reset(self):
        if self._lib.zither_init(self._state, *(x.ctypes.data for x in
                                 (self.cfg, self.strings, self.modes, self.frets))):
            raise ValueError("unsupported discretization")
        self.elapsed = 0

    def observe(self):
        """Return membrane-normal and lateral samples at both spans' current state."""
        a = np.zeros((self.n, 2, 33, 2))
        self._lib.zither_pose(self._state, a.ctypes.data)
        return a

    def advance(self, ctrl):
        c = np.ascontiguousarray(ctrl, dtype=float)
        if (c.ndim != 2 or c.shape[1] != WIDTH or not 2 <= len(c) <= 600001 or
                not np.isfinite(c).all() or
                np.any(c < [-.1, -.3, -.04, 0., 0., -.3, 0., -5., 0.]) or
                np.any(c > [1.5, .3, .10, .005, 1.5, .3, 18., 5., 10.])):
            raise ValueError("invalid contact knots")
        n, m = len(c)-1, self.n
        audio = np.empty(n*20)
        reaction = np.zeros((n, 4))
        z = np.zeros((n, m, 14))
        err = self._lib.zither_run(self._state, n, *(x.ctypes.data for x in
                                    (c, audio, reaction, z)))
        if err or not np.isfinite(audio).all() or not np.isfinite(z).all():
            tick = self.elapsed+err
            self.reset()
            raise FloatingPointError(f"outside working range at interval {tick}")
        self.elapsed += n
        return dict(audio=audio, reaction=reaction, vibration=z[:, :, 0], lateral_m=z[:, :, 1],
                    rear_m=z[:, :, 2], tension_N=z[:, :, 3], rear_tension_N=z[:, :, 4],
                    bridge_m=z[:, :, 5], bridge_N=z[:, :, 6], pick_N=z[:, :, 7],
                    left_N=z[:, :, 8], fret_N=z[:, :, 9], fret_index=z[:, :, 10],
                    slip_m=z[:, :, 11], travel_m=z[:, :, 12], string_J=z[:, :, 13])


def create(kind, **options):
    return Zither(kind, **options)


def panel(kind):
    controls(kind)
    if kind == "pipa":
        return ("指甲 · 四弦 · 六相二十四品 · 缚弦", "按弦后横推可升高音高。拨深为零时空挥。",
                14., [("弦序", "", 1, 4, 1, 3), ("拨点", "mm", 25, 115, 1, 76),
                     ("拨深", "mm", 0, 3.2, .05, 1.8), ("相品序", "", 0, 30, 1, 0),
                     ("横推力", "N", -2.5, 2.5, .1, 0.)])
    return ("指甲 · 双弦段 · 活动筝码 · 桐木面板", "右侧拨弦，左侧施压。轻推和按颤均会改变演奏段张力。",
            12., [("弦序", "", 1, 21, 1, 11), ("拨点", "mm", 22, 112, 1, 66),
                 ("拨深", "mm", 0, 3.2, .05, 1.8), ("码左压力", "N", 0, 13, .1, 0.),
                 ("按颤速率", "Hz", 0, 8, .1, 4.5)])


def motion(kind, params, duration=1.2):
    controls(kind)
    if not 1/RATE <= duration <= 250:
        raise ValueError("invalid duration")
    number, x, depth, fourth, fifth = params
    j = int(number)-1
    L, y = strings(kind)[j, :2]
    t = np.linspace(0., 1., round(duration*RATE)+1)
    a = np.zeros((len(t), WIDTH))
    a[:, 0] = x*.001
    a[:, 1] = y+np.interp(t, [.055, .079, .15, .21], [-.005, .005, .005, -.005])
    a[:, 2] = np.interp(t, [0, .038, .08, .104], [.014, .0034-depth*.001, .0034-depth*.001, .014])
    a[:, 3] = .002
    a[:, 5] = y
    if kind == "pipa":
        if fourth:
            f = int(fourth)-1
            a[:, 4] = FRET_X[f]+min(.006, .26*((PIPA_L if f==0 else FRET_X[f-1])-FRET_X[f]))
            # The plucking hand aims relative to the static line from
            # the bridge to the fret. Actual release uses the dynamic shape.
            a[:, 2] -= FRET_GAP[f]*x*.001/FRET_X[f]*np.interp(t, [0., .04, .08, .12], [0., 1., 1., 0.])
            a[:, 6] = np.interp(t, [0, .04, .74, .80], [0, 4., 4., 0.])
            a[:, 7] = fifth*np.interp(t, [.17, .29, .56, .68], [0., 1, 1, 0])
    else:
        a[:, 4] = L+min(.22, .48*(RAIL-L))
        a[:, 6] = fourth*np.interp(t, [.16, .28, .61, .75], [0., 1., 1., 0.])*(
            .85+.15*np.cos(2*np.pi*fifth*duration*t))
    return a


def example(kind, seconds=2.):
    a = motion(kind, [v[-1] for v in panel(kind)[3]], seconds)
    t = np.linspace(0., 1., len(a))
    if kind == "pipa":
        # Five short consecutive trajectories, no resets between releases.
        a[:, 1] = strings(kind)[1, 1]+np.interp(
            t, np.arange(6)*.054+.035, [-.005, .005]*3)
        a[:, 2] = np.interp(t, [.015, .035, .305, .335], [.014, .0008, .0008, .014])
        a[:, 4] = FRET_X[4]+.006
        a[:, 5] = strings(kind)[1, 1]
        a[:, 6] = np.interp(t, [0, .032, .68, .75], [0, 4., 4., 0.])
        a[:, 7] = np.interp(t, [.22, .37, .51, .63], [0., 1.3, 1.3, 0.])
    else:
        a[:, 6] = np.interp(t, [.12, .24, .51, .64], [0, 9., 9., 0])*(.86+.14*np.cos(t*seconds*31))
        # Second broad sweep, passing physical neighbouring strings.
        y = strings(kind)[10, 1]
        a[:, 1] = np.where(t < .55, a[:, 1], y+np.interp(t, [.55, .62, .81], [-.005, -.05, .05]))
        a[:, 2] = np.where(t < .55, a[:, 2], np.interp(t, [.60, .62, .81, .84], [.014, .00145, .00145, .014]))
    return a


def apply_pose(binding, r, u):
    """Author true-scale end-of-block deformation from the native line states."""
    from pxr import Gf
    g = binding.inst.core
    k = g.kind
    z = PLANE[k]
    is_g = k == "guzheng"
    state = g.observe()
    v = u[-1]
    # Each string has 33 cross sections, starting at its moving endpoint.
    for j, (L, y, *_) in enumerate(g.strings):
        dx = r["travel_m"][-1, j]
        for side, part in enumerate(("Front", "Rear") if is_g else ("Front",)):
            name = f"Strings/{part}{j:02d}"
            pts = binding.initial(name).copy().reshape(33, -1, 3)
            pts[:, :, 0] += dx*np.linspace(1., 0., 33)[:, None]
            pts[:, :, 1:] += state[j, side, :, None, :]
            binding.deform(name, pts.reshape(-1, 3))
        if is_g:
            binding.set(f"Bridges/Post{j:02d}", "xformOp:translate",
                        Gf.Vec3d(L+dx, y, -r["bridge_m"][-1, j]))
    if not is_g:
        binding.set("Bridges/Bar", "xformOp:translate",
                    Gf.Vec3d(0., 0., -float(np.mean(r["bridge_m"][-1]))))
    binding.set("Tools/Nail", "xformOp:translate", Gf.Vec3d(v[0], v[1], z+v[2]))
    # Plot the force-controlled fingertip against the actual string position.
    j = int(np.argmin(abs(g.strings[:, 1]-v[5])))
    L = g.strings[j, 0]
    t = (v[4]-L)/(RAIL-L) if is_g else v[4]/L
    pos = [np.interp(t, np.linspace(0., 1., 33), col)
           for col in state[j, int(is_g)].T]
    dz = z+pos[1]+.006+float(g.strings[j, 3])+.022*np.clip(1.-v[6]/.1, 0., 1.)
    binding.set("Tools/Pad", "xformOp:translate", Gf.Vec3d(v[4], v[5]+pos[0], dz))
