"""Two flexible bamboo beaters, 134 physical strings and five bridge sections.

Each course is a bundle of strings. Both spans of every string keep their own
modal state. The only actuation is spatial motion and contact parameters.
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
# Sinin et al., BioResources 21(1), Table 1. Treble through bass.
BUNDLES = ((4, 2, 4, 4, 4, 4, 4, 4, 4, 2), (4,)*10,
           (3, 2, 3, 3, 3, 3, 3, 2, 2), (2,)*7+(1, 1), (2,)*9)
# Left vibrating lengths, millimetres. In the third row the effective
# lengths were selected using the nine peaks in the published spectrum.
LENGTHS = ((208, 185, 165, 147, 131, 117, 105, 94, 83, 74),
           (350, 312, 279, 248, 221, 197, 176, 157, 139, 124),
           (430, 390, 350, 310, 280, 248, 220, 208, 200),
           (490, 438, 410, 365, 326, 290, 258, 230, 205),
           (584, 521, 463, 436, 389, 347, 309, 275, 245))
# Course family properties [linear kg/m, T N, EI N m², EA N, radius m].
FAMILIES = np.array([[.000405, 48., .000042, 9450., .000129],
                     [.00075, 62.7, .000127, 16800., .000175],
                     [.00175, 58.25, .000191, 18100., .000287],
                     [.0036, 74.4, .00039, 23400., .000410],
                     [.0088, 115.3, .000812, 32700., .000730]])
COURSES, WIRES, MODES = 47, 134, 48
PITCH = .0100  # spatial separation in metres
PLANE = .037
WIDTH = 9
WOOD = (338., 7.4e9, .65e9, .53e9, .0064)
X_SIZE, Y_SIZE = 1.012, .520


def controls(kind):
    if kind != "yangqin":
        raise ValueError("expected yangqin")
    return [side+"_"+field for side in ("left", "right")
            for field in ("x_m", "y_m", "z_m", "hardness")]+["mute_N"]


def layout():
    """Return wire rows [course, family, bx, y, left, right, mu, T, EI, EA, r]."""
    rows = []
    course = 0
    for group, sizes in enumerate(BUNDLES):
        for i, count in enumerate(sizes):
            left = .001*LENGTHS[group][i]
            # Right and left sides of the two treble ranks use a 3:2
            # length ratio. The lower three ranks include shorter returns.
            right = left*1.5 if group<2 else .190+.011*(len(sizes)-i)
            bx = [.304, .395, .526, .618, .688][group]-.0035*i
            y = (course-23)*PITCH
            mu, T, EI, EA, r = FAMILIES[group]
            for wire in range(count):
                offset = wire-.5*(count-1)
                # Small static mismatch within each unison is a design value.
                rows.append((course, group, bx, y+.00185*offset, left, right,
                             mu, T*(1.+.0013*offset), EI, EA, r))
            course += 1
    return np.array(rows)


WIRESPEC = layout()
COURSE_SPEC = np.array([WIRESPEC[WIRESPEC[:, 0] == i].mean(axis=0) for i in range(COURSES)])
TIP_REST = .024


@lru_cache(maxsize=4)
def soundboard(stiffness=1.):
    """Orthotropic plate Ritz modes coupled to 47 crown masses and cavity."""
    rho, El, Et, G, h = WOOD
    A = X_SIZE*Y_SIZE
    mx, my = np.mgrid[1:13, 1:8].reshape(2, -1)
    kx, ky = mx*np.pi/X_SIZE, my*np.pi/Y_SIZE
    n = len(mx)
    dim = n+COURSES+1
    mass = np.full(dim, rho*h*A/4.)
    mass[n:-1] = .0068
    area = .0034
    mass[-1] = 1.204*area*.044
    K = np.zeros((dim, dim))
    D = stiffness*A*h**3/48.
    K[:n, :n] = np.diag(D*(El*kx**4+4.*G*kx**2*ky**2+Et*ky**4))
    I = np.eye(dim)
    for j, row in enumerate(COURSE_SPEC):
        _, group, bx, y = row[:4]
        shape = I[n+j].copy()
        shape[:n] -= np.sin(kx*bx)*np.sin(ky*(y+Y_SIZE*.5))
        K += 1.9e6*np.outer(shape, shape)
        if j and group == COURSE_SPEC[j-1, 1]:
            diff = I[n+j]-I[n+j-1]
            K += 5.8e5*np.outer(diff, diff)
    U = np.zeros(dim)
    U[:n] = ((1-(-1.)**mx)*(1-(-1.)**my))/(kx*ky)
    U[-1] = -area
    K += (1.204*343.**2/.030)*np.outer(U, U)
    val, phi = eigh(K/np.sqrt(mass[:, None]*mass[None, :]))
    phi /= np.sqrt(mass[:, None])
    omega = np.sqrt(val)
    U[-1] *= -1.
    residue = np.linalg.norm(phi[n:-1], axis=0)*abs(U@phi)
    residue[:14] = np.inf
    keep = np.sort(np.argsort(-residue)[:MODES])
    modes = np.column_stack((omega, 3.+.019*omega, U@phi, phi[n:-1].T))[keep]
    modes.flags.writeable = False
    return modes


@lru_cache(maxsize=1)
def _library():
    src = Path(__file__).with_suffix(".c")
    key = hashlib.sha256((platform.system()+platform.machine()).encode()+src.read_bytes())
    cache = Path.home()/".cache"/"resonantlab"/"native"
    cache.mkdir(parents=True, exist_ok=True)
    target = cache/("yangqin_"+key.hexdigest()[:20]+".so")
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=cache) as d:
            f = Path(d)/"lib.so"
            subprocess.run(["cc", "-std=c99", "-O3", "-fPIC", "-shared", str(src),
                            "-o", str(f), "-lm"], check=True)
            f.replace(target)
    lib = ct.CDLL(str(target))
    p = ct.c_void_p
    lib.yang_bytes.restype = ct.c_size_t
    lib.yang_init.argtypes = [p, p, p, p]
    lib.yang_init.restype = ct.c_int
    lib.yang_run.argtypes = [p, ct.c_int, p, p, p, p]
    lib.yang_run.restype = ct.c_int
    lib.yang_pose.argtypes = [p, p]
    lib.yang_pose.restype = None
    return lib


class Yangqin:
    def __init__(self, *, tension=None, flex=310., plate_stiffness=1., substeps=1,
                 probe_course=24):
        self.strings = WIRESPEC.copy()
        if tension is not None:
            ratio = np.asarray(tension)/self.strings[:, 7]
            if not np.all((ratio >= .7) & (ratio <= 1.3)):
                raise ValueError("tension outside design domain")
            self.strings[:, 7] = tension
        if not 60. <= flex <= 1200. or not .5 <= plate_stiffness <= 2. or substeps not in (1, 2, 4):
            raise ValueError("unsupported beam, plate or step")
        self.modes = soundboard(plate_stiffness)
        if not 1 <= probe_course <= COURSES or int(probe_course) != probe_course:
            raise ValueError("probe_course must be an integer between 1 and 47")
        self.cfg = np.array([flex, substeps, TIP_REST, probe_course-1], dtype=float)
        self._lib = _library()
        self._state = ct.create_string_buffer(self._lib.yang_bytes())
        self.reset()

    def reset(self):
        if self._lib.yang_init(self._state, self.cfg.ctypes.data, self.strings.ctypes.data,
                               self.modes.ctypes.data):
            raise ValueError("unsupported modal cutoff")
        self.elapsed = 0

    def observe(self):
        a = np.empty((WIRES, 2, 17))
        self._lib.yang_pose(self._state, a.ctypes.data)
        return a

    def advance(self, ctrl):
        a = np.ascontiguousarray(ctrl, dtype=float)
        if (a.ndim != 2 or a.shape[1] != WIDTH or not 2 <= len(a) <= 600001 or
                not np.isfinite(a).all() or
                np.any(a < [-.1, -.4, -.025, 0.]*2+[0.]) or
                np.any(a > [1.1, .4, .12, 2.]*2+[10.])):
            raise ValueError("invalid beater motion")
        n = len(a)-1
        audio = np.empty(n*20)
        t = np.zeros((n, 16))
        z = np.zeros((n, 5, COURSES))
        err = self._lib.yang_run(self._state, n, *(x.ctypes.data for x in (a, audio, t, z)))
        if err or not np.isfinite(audio).all() or not np.isfinite(z).all() or not np.isfinite(t).all():
            tick = self.elapsed+err
            self.reset()
            raise FloatingPointError(f"yangqin outside working range at interval {tick}")
        self.elapsed += n
        return dict(audio=audio, reaction=t[:, :2], tip_m=t[:, 2:4], tip_m_s=t[:, 4:6],
                    handle_N=t[:, 6:8], contact_count=t[:, 8:10], spring_J=t[:, 10:12],
                    probe_m=t[:, 12:16],
                    vibration=z[:, 0], right_m=z[:, 1], bridge_m=z[:, 2],
                    bridge_N=z[:, 3], contact_N=z[:, 4])


def create(kind, **options):
    controls(kind)
    return Yangqin(**options)


def panel(kind):
    controls(kind)
    return ("双琴竹 · 跨码复弦 · 五排琴码", "负码距敲左段，正码距敲右段。减小击程可挥空。",
            1.75, [("弦组", "", 1, 47, 1, 24), ("距码", "mm", -65, 65, 1, -47),
                 ("击程", "mm", 8, 41, .5, 31), ("竹头硬度", "×", .2, 1.8, .05, .85),
                 ("交替间隔", "ms", 65, 500, 5, 240)])


def _stroke(t, start, height):
    return height*.001*np.interp(t-start, [0, .011, .024, .032, .046],
                                   [0., .25, 1., .48, 0.])


def motion(kind, params, duration=1.2):
    controls(kind)
    if not 1/RATE <= duration <= 250:
        raise ValueError("invalid duration")
    number, distance, stroke, hardness, interval = params
    _, _, x, y = COURSE_SPEC[int(number)-1, :4]
    t = np.arange(1+round(duration*RATE))/RATE
    u = np.zeros((len(t), WIDTH))
    for side in (0, 1):
        u[:, side*4:side*4+4] = [x+.001*distance, y, TIP_REST, hardness]
        start = .025+.001*interval*side
        u[:, side*4+2] -= _stroke(t, start, stroke)
        # Keep the idle mallet clear of the playing head.
        u[:, side*4] += (2*side-1)*np.interp(t-start, [-.012, .005, .042, .061],
                                                [.022, 0., 0., .022])
    return u


def example(kind, seconds=2.):
    u = motion(kind, [24, -44, 0, .85, 180], seconds)
    if seconds < .38:
        return motion(kind, [24, -44, 31., .85, 90], seconds)
    t = np.linspace(0., 1., len(u))
    for side in (0, 1):
        ids = [22, 24, 26, 28, 24] if not side else [23, 25, 27, 28, 24]
        starts = np.arange(5)*.159+.035+side*.079
        index = side*4
        offsets = np.array([-.045, -.049, -.045, .041, -.041]) if not side else (
            np.array([.047, .041, -.046, -.045, .048]))
        for j, coord in enumerate((2, 3)):
            positions = COURSE_SPEC[np.array(ids)-1, coord]+(offsets if not j else 0.)
            u[:, index+j] = np.interp(t, np.repeat(starts, 2)+np.tile([-.005, .035], 5),
                                      np.repeat(positions, 2))
        for start in starts:
            u[:, index+2] -= _stroke(t*seconds, start*seconds, 31.)
    return u


def apply_pose(binding, r, u):
    """Write instantaneous deformed meshes at physical scale, z up."""
    from pxr import Gf
    state = binding.inst.core.observe()
    for j in range(WIRES):
        for k, part in enumerate(("Left", "Right")):
            name = f"Strings/{part}{j:03d}"
            pts = binding.initial(name).copy().reshape(17, -1, 3)
            pts[:, :, 2] += state[j, k, :, None]
            binding.deform(name, pts.reshape(-1, 3))
    for j, height in enumerate(r["bridge_m"][-1]):
        name = f"Bridges/Crown{j:02d}"
        binding.set(name, "xformOp:translate",
                    Gf.Vec3d(*COURSE_SPEC[j, 2:4], height))
    for i, side in enumerate(("Left", "Right")):
        name = "Beat_"+side
        x, y, handle, enabled = u[-1, i*4:i*4+4]
        z = r["tip_m"][-1, i]
        binding.set(name, "xformOp:translate", Gf.Vec3d(x, y, PLANE+z))
        # Cubic static cantilever shape, translated to the head frame.
        pts = binding.initial(name+"/Bamboo").copy().reshape(25, -1, 3)
        frac = np.linspace(0., 1., len(pts))[:, None]
        shape = .5*frac**2*(3.-frac)
        pts[:, :, 2] += (1.-shape)*((handle if enabled else TIP_REST)-z)
        binding.deform(name+"/Bamboo", pts.reshape(-1, 3))
