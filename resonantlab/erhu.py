"""Two bowed strings on a shared hexagonal membrane and open air column."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import ctypes as ct
import hashlib
import platform
import subprocess
import tempfile

import numpy as np
from scipy.linalg import eigh
from scipy.spatial import Delaunay

RATE, FS = 2400, 48000
LENGTH = .400
APOTHEM = .045
DEPTH = .132
SPACING = .005
BRIDGE_HEIGHT = .009
BRIDGE_RADIUS = .007
BRIDGE_MASS = .00058
MASS_AREA = .46
PRETENSION = 4300.
MODES = 80
# kg/m, radius (m), tension (N), EI (N m²), EA (N).
STRINGS = np.array([[.000895, .000203, 49.90, 7.8e-5, 8600.],
                    [.000397, .000127, 50.24, 4.0e-5, 9350.]])
FIELDS = ["bow_speed_m_s", "bow_bias_N", "bow_bridge_m", "finger_from_nut_m",
          "finger_load_N", "pluck_N", "mute_N"]


def controls(kind):
    if kind != "erhu":
        raise ValueError("expected erhu")
    return FIELDS.copy()


def lattice(rings=11):
    """Equilateral linear membrane elements, with the perimeter fixed."""
    if not 5 <= rings <= 30:
        raise ValueError("unsupported mesh resolution")
    ids = [(i, j) for i in range(-rings, rings+1) for j in range(-rings, rings+1)
           if max(abs(i), abs(j), abs(i+j)) <= rings]
    ids.sort(key=lambda a: max(abs(a[0]), abs(a[1]), abs(sum(a))))
    xy = np.array(ids)@np.array([[1., 0.], [.5, np.sqrt(.75)]])*APOTHEM/(np.sqrt(.75)*rings)
    return xy, Delaunay(xy).simplices, len(ids)-6*rings


@lru_cache(maxsize=12)
def soundbox(tension=PRETENSION, depth=DEPTH, rings=11, coupled=True):
    """Return mass-normalized modes of the skin, rocking bridge and cavity.

    Longitudinal air displacement lives on cell faces. Cell compression
    stores rho*c² (delta-volume)²/(2*volume). Head velocity supplies the
    upstream volume rate and the downstream face sees radiation mass.
    """
    if not .25*PRETENSION <= tension <= 3*PRETENSION or not .06 <= depth <= .30:
        raise ValueError("unsupported soundbox")
    xy, tris, n = lattice(rings)
    cells = 24
    size = n+2+cells
    shape = np.eye(size)
    m = np.zeros(size)
    rows = []
    # Each local energy is 1/2 A grad(u)^T S grad(u).
    grad = np.linalg.inv(np.concatenate((np.ones((len(tris), 3, 1)), xy[tris]), 2))[:, 1:]
    h = APOTHEM/(np.sqrt(.75)*rings)
    area = np.sqrt(3.)*.25*h*h
    local = np.zeros((len(tris), 2, size))
    for j in range(3):
        active = np.where(tris[:, j] < n)[0]
        idx = tris[active, j]
        np.add.at(m, idx, MASS_AREA*area/3.)
        local[active, :, idx] = grad[active, :, j]
    rows.extend((np.sqrt(tension*area)*local*np.sqrt([1., .87])[None, :, None]).reshape(-1, size))
    head = m.copy()/MASS_AREA

    for sign in (-1, 1):
        weights = np.exp(-np.sum((xy[:n]-[sign*BRIDGE_RADIUS*.54, 0.])**2, axis=1)/(2*.0031**2))
        w = np.zeros(size)
        w[:n] = weights/weights.sum()

        rows.append(np.sqrt(1.7e5)*(shape[n]+sign*.54*shape[n+1]-w))
    # q[n] vertical crown motion. q[n+1] = bridge radius times rotation.
    m[n:n+2] = [BRIDGE_MASS, .44*BRIDGE_MASS]
    rho, c = 1.204, 343.
    section = 2*np.sqrt(3.)*APOTHEM**2
    dx = depth/cells
    m[n+2:] = rho*section*dx
    m[-1] += rho*section*(.60*APOTHEM-.5*dx)
    prev = head if coupled else 0.
    for i in range(n+2, size):
        now = section*shape[i]
        rows.append(np.sqrt(rho*c*c/(section*dx))*(now-prev))
        prev = now
    weighted = np.array(rows)/np.sqrt(m)
    eig, modes = eigh(weighted.T@weighted, subset_by_index=[0, MODES-1])
    modes /= np.sqrt(m[:, None])
    omega = np.sqrt(eig)
    # Viscous structural losses with extra opening and shoe dissipation.
    loss = 3.+.017*omega+.043*modes[-1]**2+.010*modes[n]**2
    # Sign convention: Y (normal to face) is the principal bow direction.
    spec = np.column_stack((omega, loss, modes[n], modes[n+1], head@modes,
                            section*modes[-1], modes[0], modes[-1],
                            rho*c*c/(section*dx)*((section*modes[n+2])-(head@modes if coupled else 0.))))
    spec.flags.writeable = False
    return spec


@lru_cache(maxsize=1)
def _library():
    src = Path(__file__).with_suffix(".c")
    tag = hashlib.sha256((platform.system()+platform.machine()).encode()+
                         src.read_bytes()+src.with_name("bowed.c").read_bytes())
    folder = Path.home()/".cache"/"resonantlab"/"native"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder/("erhu_"+tag.hexdigest()[:20]+".so")
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=folder) as d:
            tmp = Path(d)/"erhu.so"
            subprocess.run(["cc", "-O3", "-std=c99", "-fPIC", "-shared", str(src),
                            "-o", str(tmp), "-lm"], check=True)
            tmp.replace(target)
    lib = ct.CDLL(str(target))
    p = ct.c_void_p
    lib.erhu_bytes.restype = ct.c_size_t
    lib.erhu_init.argtypes = [p, p, p, p]
    lib.erhu_init.restype = ct.c_int
    lib.erhu_run.argtypes = [p, ct.c_int, p, p, p]
    lib.erhu_run.restype = ct.c_int
    return lib


class Erhu:
    def __init__(self, *, tension=None, membrane=PRETENSION, depth=DEPTH, coupled=True,
                 thermal=True, substeps=2, rings=11):
        self.strings = STRINGS.copy()
        if tension is not None:
            self.strings[:, 2] = tension
            if not np.all((self.strings[:, 2] >= 32.) & (self.strings[:, 2] <= 70.)):
                raise ValueError("tension outside bounds")
        if substeps not in (1, 2, 4):
            raise ValueError("invalid substeps")
        self.cfg = np.array([LENGTH, SPACING, BRIDGE_HEIGHT, BRIDGE_RADIUS, substeps,
                             thermal, coupled], dtype=float)
        self.modes = soundbox(float(membrane), float(depth), rings, bool(coupled))
        self._lib = _library()
        self._state = ct.create_string_buffer(self._lib.erhu_bytes())
        self.reset()

    def reset(self):
        if self._lib.erhu_init(self._state, self.cfg.ctypes.data, self.strings.ctypes.data,
                               self.modes.ctypes.data):
            raise ValueError("unsupported discretization")
        self.elapsed = 0

    def advance(self, ctrl):
        c = np.ascontiguousarray(ctrl, dtype=float)
        if (c.ndim != 2 or c.shape[1] != len(FIELDS) or not 2 <= len(c) <= 600001 or
                not np.isfinite(c).all() or
                np.any(c < [-1.8, -4., 0., 0., 0., -3., 0.]) or
                np.any(c > [1.8, 4., .20, .32, 8., 3., 8.])):
            raise ValueError("invalid erhu control knots")
        n = len(c)-1
        pcm = np.empty(n*20)
        z = np.zeros((n, 26))
        err = self._lib.erhu_run(self._state, n, c.ctypes.data, pcm.ctypes.data, z.ctypes.data)
        if err or not np.isfinite(pcm).all() or not np.isfinite(z).all():
            tick = self.elapsed+err
            self.reset()
            raise FloatingPointError(f"erhu outside working range at interval {tick}")
        self.elapsed += n
        return dict(audio=pcm, reaction=z[:, :2], vibration=z[:, 2:4], normal_N=z[:, 4:6],
                    tangent_N=z[:, 6:8], stick=z[:, 8:10], rise_K=z[:, 10:12],
                    bridge_N=z[:, 12:14], body_m=z[:, 14:18], pressure_Pa=z[:, 18],
                    hair_m=z[:, 19], tension_N=z[:, 20:22], energy_J=z[:, 22:25],
                    friction_loss_J=z[:, 25])


def create(kind, **options):
    controls(kind)
    return Erhu(**options)


def panel(kind):
    controls(kind)
    return ("夹弓毛 · 双弦 · 琴码 · 皮膜与琴筒", "侧向力为负时贴内弦，为正时贴外弦。过零换弦。",
            1.4, [("弓速", "m/s", -.65, .65, .01, .22),
                  ("侧向力", "N", -2., 2., .01, -.63),
                  ("距琴码", "mm", 58, 150, 1, 62), ("按弦位置", "mm", 0, 260, 1, 0),
                  ("制音力", "N", 0, 5, .1, 0)])


def motion(kind, params, duration=1.2):
    controls(kind)
    if not 1/RATE <= duration <= 250:
        raise ValueError("invalid duration")
    speed, bias, distance, stop, mute = params
    t = np.linspace(0., 1., 1+round(duration*RATE))
    a = np.zeros((len(t), len(FIELDS)))
    a[:, 0] = speed*np.interp(t, [0, .075, .60, .68], [0, 1, 1, 0])
    a[:, 1] = bias*np.interp(t, [0, .025, .58, .65], [0, 1, 1, 0])
    a[:, 2:4] = [.001*distance, .001*stop]
    a[:, 4] = (stop > 0)*np.interp(t, [0, .03, .67, .72], [0, 2.7, 2.7, 0])
    a[:, 6] = mute
    return a


def example(kind, seconds=2.):
    a = motion(kind, [v[-1] for v in panel(kind)[3]], seconds)
    t = np.linspace(0., 1., len(a))
    a[:, 0] = np.interp(t, [0, .04, .36, .42, .48, .81, .87], [0, .23, .18, 0, -.22, -.25, 0])
    a[:, 1] = np.interp(t, [0, .016, .38, .44, .80, .85], [0, -.64, -.64, .28, .28, 0])
    a[:, 3] = .046+.0012*np.sin(2*np.pi*t*seconds*5.5)
    a[:, 4] = np.interp(t, [.605, .625, .86, .91], [0, 2.7, 2.7, 0])
    return a
