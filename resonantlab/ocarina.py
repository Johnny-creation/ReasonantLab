"""A six-hole vessel flute. The drive and acoustic state carry across blocks."""
from functools import lru_cache
from pathlib import Path
import ctypes as ct
import hashlib
import platform
import subprocess
import tempfile

import numpy as np

RATE, FS = 2400, 48000
KIND = "ocarina"
# Albright, 31 Aug 1983, first 38.7 cm³ entry. Additional port dimensions
# and wall thickness are our design assumptions, explicitly listed in the card.
REFERENCE = "https://theocarinamuseum.com/articles/clayz/albright-letter-1983.html"
VOLUME = 38.7e-6
WINDOW = (10.5, 3.2)
WALL = 2.4
EXIT_HEIGHT = 1.
INLET_HEIGHT = 2.2
SPEED, RHO, NU = 343.4, 1.204, 1.51e-5
# (x, y, outward side, equivalent drilled radius), mm. Four front and two
# rear apertures sorted by designed bore area. No pitch or fingering table.
HOLES = ((26., 1., 1, 1.10), (13., 5., 1, 1.55), (-13., 5., 1, 1.95),
         (-26., 1., 1, 2.40), (14., 0., -1, 2.8), (-14., 0., -1, 3.3))
MOUTH = (0., -4.5, 1, float(np.sqrt(np.prod(WINDOW)/np.pi)))
FIELDS = ("reaction", "vibration", "jet_m_s", "cavity_pa", "stored_j",
          "jet_work_j", "linear_loss_j", "vortex_loss_j", "energy_error_j")


def _check(kind):
    if kind != KIND:
        raise ValueError(f"unknown vessel flute {kind!r}")


def controls(kind):
    _check(kind)
    return ["pressure_pa", "windway_open", *[f"open_{i+1}" for i in range(len(HOLES))],
            "leak_mm2"]


def panel(kind):
    _check(kind)
    return ("气道 · 刃口 · 压缩空气与孔颈",
            "长按送气。先逐个松开正面指孔，再试背孔、半孔和漏气。开孔较多时需增加吹压。", 4.,
            [("吹压", "Pa", 0, 1200, 1, 230),
             ("正面开孔", "孔", 0, 4, .05, 0), ("背面开孔", "孔", 0, 2, .05, 0),
             ("每孔漏气", "mm²", 0, 2, .01, 0), ("气道通畅度", "%", 0, 100, 1, 100)])


def motion(kind, params, duration=1.2):
    """Held breath. The UI ramps into this pose from its previous endpoint."""
    limits = panel(kind)[-1]
    if (len(params) != len(limits) or not 1/RATE <= duration <= 250 or
            any(not knob[2] <= x <= knob[3] for x, knob in zip(params, limits))):
        raise ValueError("invalid ocarina action")
    pressure, front, rear, leak, inlet = params
    c = np.empty((round(duration*RATE)+1, len(controls(kind))))
    c[:, :2] = pressure, inlet*.01
    c[:, 2:6] = np.clip(front-np.arange(4), 0, 1)
    c[:, 6:8] = np.clip(rear-np.arange(2), 0, 1)
    c[:, -1] = leak
    return c


def example(kind, seconds=2.):
    """One breath with finger lifts, a half-hole, finger return and air decay."""
    c = motion(kind, [230,0,0,0,100], seconds)
    t = np.linspace(0,1,len(c))
    c[:,0] = np.interp(t, [0,.04,.09,.29,.51,.60,.76,.82,1],
                       [0,0,230,238,380,380,240,0,0])
    openings = np.interp(t, [.25,.27,.35,.37,.46,.48,.6,.63,.72,.74],
                         [0,1,1,1.5,1.5,2,2,1,1,0])
    c[:,2:6] = np.clip(openings[:,None]-np.arange(4),0,1)
    return c


def parameters():
    return dict(reference=REFERENCE, volume_m3=VOLUME, window_mm=WINDOW,
                wall_mm=WALL, inlet_mm=INLET_HEIGHT, exit_mm=EXIT_HEIGHT,
                window_centre_mm=MOUTH[:2], holes_xy_side_radius_mm=HOLES,
                air_density_kg_m3=RHO, sound_speed_m_s=SPEED, viscosity_m2_s=NU,
                ceramic=dict(density_kg_m3=2280, static_friction=.48),
                basis="Published window and volume. Inferred shell, voicing, holes and losses.",
                controls=controls(KIND))


def ports(wall_mm=WALL):
    """Configuration rows are area, physical length and microphone distance."""
    values = []
    for x,y,side,r in (MOUTH, *HOLES):
        distance = np.linalg.norm([.001*x,.001*y,1.+(.014 if side < 0 else -.014)])
        values.append((np.pi*1e-6*r*r, .001*wall_mm, distance))
    return np.array(values)


def helmholtz(openings, *, volume=VOLUME, wall_mm=WALL, speed=SPEED):
    """Lossless quasistatic parallel-neck estimate, for comparisons only."""
    o = np.array([1., *openings])
    a, h, _ = ports(wall_mm).T
    if (o.shape != a.shape or not np.all((0<=o)&(o<=1))
            or not min(volume, wall_mm, speed)>0):
        raise ValueError("invalid geometry")
    effective = a*o
    lengths = h+16/(3*np.pi)*np.sqrt(effective/np.pi)
    return speed/(2*np.pi)*np.sqrt(np.sum(effective/lengths)/volume)


@lru_cache(maxsize=1)
def _library():
    src = Path(__file__).resolve().with_suffix(".c")
    tag = hashlib.sha256(platform.platform().encode()+src.read_bytes()).hexdigest()[:20]
    out = Path.home()/".cache"/"resonantlab"/"native"/f"ocarina_{tag}.so"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        with tempfile.TemporaryDirectory(dir=out.parent) as td:
            tmp = Path(td)/"build.so"
            subprocess.run(["cc","-O3","-std=c99","-fPIC","-shared",str(src),
                            "-o",str(tmp),"-lm"],check=True)
            tmp.replace(out)
    lib = ct.CDLL(str(out))
    p = ct.c_void_p
    lib.ocarina_size.restype = ct.c_size_t
    lib.ocarina_init.argtypes = [p,p,p]
    lib.ocarina_init.restype = ct.c_int
    lib.ocarina_run.argtypes = [p,ct.c_int,p,p,p,p,p]
    lib.ocarina_run.restype = ct.c_int
    return lib


class Ocarina:
    """Single connected cavity and seven physical apertures including the window."""

    def __init__(self, *, volume=VOLUME, wall_mm=WALL, feedback=True, oversample=2,
                 loss_scale=1.):
        if (not 15.e-6 <= volume <= 100.e-6 or not 1 <= wall_mm <= 5.
                or oversample not in (2,4) or not 0 <= loss_scale <= 2.):
            raise ValueError("geometry, loss or time step outside working range")
        self._rate = int(FS*oversample)
        self._config = np.array([self._rate, volume, RHO, SPEED, NU, .001*WINDOW[1],
                                 .001*EXIT_HEIGHT, bool(feedback), loss_scale])
        self._ports = ports(wall_mm)
        self._lib = _library()
        self._state = ct.create_string_buffer(self._lib.ocarina_size())
        self.reset()

    def reset(self):
        if self._lib.ocarina_init(self._state, self._config.ctypes.data,
                                  self._ports.ctypes.data):
            raise ValueError("invalid vessel configuration")
        self.elapsed = 0

    def snapshot(self):
        return self._config.tobytes(), self._ports.tobytes(), self.elapsed, self._state.raw

    def restore(self, state):
        """Restore a trusted in-memory snapshot of this build and profile."""
        if state[:2] != (self._config.tobytes(), self._ports.tobytes()) or len(state[3]) != len(self._state):
            raise ValueError("incompatible ocarina snapshot")
        self._state.raw = state[3]
        self.elapsed = state[2]

    def advance(self, ctrl):
        """N+1 knots at 2.4 kHz → 20 N pressure samples, N diagnostics."""
        return self._advance(ctrl,False)

    def _advance(self, ctrl, probe):
        u = np.ascontiguousarray(ctrl, dtype=np.float64)
        if (u.ndim != 2 or u.shape[1] != len(controls(KIND)) or not 2 <= len(u) <= 600001
                or not np.isfinite(u).all() or np.any(u < 0) or np.any(u[:,0] > 1600)
                or np.any(u[:,1:-1] > 1) or np.any(u[:,-1] > 2)):
            raise ValueError("pressure, windway, finger aperture or leak outside range")
        n = len(u)-1
        pcm = np.empty(n*20)
        trace = np.empty((n,len(FIELDS)))
        flow = np.empty((n,len(HOLES)+1))
        q = np.empty(n*(self._rate//RATE)) if probe else None
        error = self._lib.ocarina_run(self._state,n,u.ctypes.data,pcm.ctypes.data,
                                      trace.ctypes.data,flow.ctypes.data,
                                      q.ctypes.data if probe else None)
        if error or not np.isfinite(trace).all() or not np.isfinite(pcm).all():
            tick = self.elapsed+error
            self.reset()
            raise FloatingPointError(f"vessel outside numerical envelope at {tick}")
        self.elapsed += n
        if probe:
            return self._rate, q, dict(zip(FIELDS,trace.T,strict=True))
        return dict(audio=pcm, neck_m3_s=flow, **dict(zip(FIELDS,trace.T,strict=True)))


def create(kind, **options):
    _check(kind)
    return Ocarina(**options)


def impulse(openings, *, seconds=.2, diagnostics=False, **options):
    """Mouth volume flow following a single 1 Pa step of one internal sample."""
    if not 1/RATE <= seconds <= 5.:
        raise ValueError("invalid probe duration")
    u = motion(KIND,[0,0,0,0,100],seconds)
    u[:,2:8] = openings
    result = Ocarina(**options)._advance(u,True)
    return result if diagnostics else result[:2]
