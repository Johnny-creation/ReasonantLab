"""Transverse flutes with a delayed jet, passive bore and shunt tone holes.

Geometry is in mm here and in the dimension tables. The native solver uses SI.
Pass a shared knot at each block boundary. No note, sample, or score input.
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


RATE, FS = 2400, 48000
RHO, SOUND_SPEED = 1.204, 343.4
KINDS = ("flute", "dizi")
TRACE = ("reaction", "vibration", "membrane_m", "membrane_m_s", "membrane_pa",
         "jet_m_s", "jet_work_j", "edge_loss_j", "film_loss_j", "stored_j",
         "tension_work_j", "passive_loss_j", "energy_error_j")


@dataclass(frozen=True)
class Hole:
    x: float
    radius: float
    height: float
    index: int = 0        # >0 is a controlled tone hole, 0 is permanently open
    copies: int = 1
    membrane: bool = False


@dataclass(frozen=True)
class Instrument:
    name: str
    reference: str
    bore: tuple[tuple[float, float], ...]   # (x, radius), x=0 at blowhole
    embouchure: tuple[float, float, float]  # semiaxes and chimney height
    wall: float
    jet_distance: float
    holes: tuple[Hole, ...]

    def radius(self, positions):
        x, r = np.transpose(self.bore)
        return np.interp(positions, x, r)

    @property
    def ports(self):
        return sum(h.index > 0 for h in self.holes)


# Rindel (BNAM 2021), table 1, Jupiter column. Interpolation of the
# headjoint, 3 mm key chimneys, lip plate and wall are engineering estimates.
FLUTE = Instrument(
    "flute",
    "https://www.norskakustiskselskap.org/wp-content/uploads/2021/10/"
    "C147-Rindel_BNAM2021_Flute_acoustics-0-52-Rindel-Jens_Holger.pdf",
    ((-17., 8.325), (0., 8.45), (202., 9.425), (638., 9.425)),
    (5.8, 5.15, 5.0), .40, 5.5,
    tuple(Hole(x, r, 3.0, i+1) for i, (x, r) in enumerate(zip(
        (202, 218, 236, 267, 286, 309, 331, 354, 378, 404, 430, 460,
         490, 524, 558, 594), [3.25]*3 + [6.5]*9 + [7.5]*4, strict=True))),
)

# Luan et al. (JASA 2025), table I. The coincident section at 334.3
# is represented by its downstream radius. The diametric vents share a node.
DIZI = Instrument(
    "dizi", "https://arxiv.org/pdf/2409.04853",
    tuple(zip((-10.6, 0, 17.4, 42.5, 57.3, 82.5, 98.2, 120.3, 163.9, 187.4,
               232.0, 257.8, 330.4, 334.3, 344.8),
              (7.2, 7.2, 7.2, 7.3, 7.3, 7.1, 7.1, 7.1, 7.0, 7.0,
               6.8, 6.6, 5.8, 5.8, 5.9), strict=True)),
    (4.7, 4.7, 4.0), 4.0, 4.2,
    (Hole(74.4, 3.9, 4, membrane=True),
     Hole(132.1, 4.4, 4, 1), Hole(150.5, 4.4, 4, 2),
     Hole(173.5, 4.4, 4, 3), Hole(200.1, 4.3, 4, 4),
     Hole(217.3, 4.5, 4, 5), Hole(242.5, 4.3, 4, 6),
     Hole(287.6, 4.4, 4, copies=2), Hole(299.0, 4.3, 4), Hole(314.9, 4.4, 4)),
)

# Linear fit in Luan et al., §III.D, followed by our assumed cubic term.
MEMBRANE = dict(mass_kg=8e-7, damping_kg_s=.0035, bare_resonance_hz=4000.,
                hardening_n_m3=1.8e11)


def geometry(kind):
    if kind not in KINDS:
        raise ValueError(f"unknown transverse flute {kind!r}")
    return FLUTE if kind == "flute" else DIZI


def parameters(kind):
    """Return a copy suitable for bundling with the visual asset."""
    g = geometry(kind)
    return dict(geometry_mm=asdict(g), air_kg_m3=RHO, speed_m_s=SOUND_SPEED,
                membrane=MEMBRANE.copy() if kind == "dizi" else None,
                jet=dict(convection_ratio=.4, growth_factor=.3, offset_mm=.1,
                         edge_contraction=.6), controls=controls(kind))


def controls(kind):
    return ["pressure_pa", "angle_deg", "slit_mm",
            *[f"open_{i+1}" for i in range(geometry(kind).ports)],
            "leak_mm2" if kind == "flute" else "tension_ratio"]


def example(kind, seconds=2.0):
    """Breath, release two distal keys/fingers, half-hole, reclose, decay."""
    count = int(round(RATE*seconds))
    if count < 1:
        raise ValueError("example must span at least one control interval")
    t = np.linspace(0, 1, count+1)
    ctrl = np.zeros((count+1, len(controls(kind))))
    ctrl[:, 0] = np.interp(t, [0, .03, .07, .32, .58, .76, .82, 1],
                           [0, 0, 1, .98, 1.14, 1., 0, 0]) * (140 if kind == "flute" else 240)
    ctrl[:, 1] = .4
    ctrl[:, 2] = 1.
    ctrl[:, -2] = np.interp(t, [.28, .29, .68, .69], [0, 1, 1, 0])
    ctrl[:, -3] = np.interp(t, [.38, .39, .46, .47, .60, .61], [0, .5, .5, 1, 1, 0])
    ctrl[:, -1] = .02 if kind == "flute" else 1.
    return ctrl


def _profile(g, length_scale):
    """One line per scattering plane, ordered from cork to foot."""
    mouth = Hole(0., np.sqrt(np.prod(g.embouchure[:2])), g.embouchure[2])
    ports = {h.x: h for h in (mouth, *g.holes)}
    x = sorted(ports.keys() | {g.bore[0][0], g.bore[-1][0]})
    # Subdivide tapered sections while preserving every junction and enough
    # length for at least one sample in each waveguide.
    for a, b in zip(x[:-1], x[1:], strict=True):
        if abs(g.radius(a)-g.radius(b)) > .025:
            x.extend(np.linspace(a, b, int(np.ceil((b-a)/22))+1)[1:-1])
    x = np.array(sorted(x))
    p = np.zeros((len(x), 9))
    p[:, 0] = x * .001 * length_scale
    p[:, 1] = g.radius(x) * .001
    for row, pos in zip(p, x):
        if pos not in ports:
            continue
        hole = ports[pos]
        a, r, h = row[1], .001*hole.radius, .001*hole.height
        d = r / a
        # Low-ka series and shunt corrections, Luan et al. (2025), App. B.
        inner = r * np.polyval((.502, -1.640, 2.138, -1.566, -.095, .822), d)
        volume = h*r*r/(8*a*(a+h)) if g is DIZI else r*d/(8*(1+.207*d**3))
        series = (-.35+.06*np.tanh(2.7*h/r))*r*d*d
        row[2:9] = (r, h+volume, inner, series*hole.copies, hole.copies,
                    -1 if hole.membrane else hole.index, pos == 0.)
    return p


@lru_cache(maxsize=1)
def _library():
    src = Path(__file__).resolve().with_suffix(".c")
    tag = hashlib.sha256(platform.platform().encode() + src.read_bytes()).hexdigest()[:20]
    target = Path.home()/".cache"/"resonantlab"/"native"/f"flutes_{tag}.so"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            out = Path(tmp)/"build.so"
            subprocess.run(["cc", "-O3", "-std=c99", "-fPIC", "-shared", str(src),
                            "-o", str(out), "-lm"], check=True)
            out.replace(target)
    lib = ct.CDLL(str(target))
    p, i = ct.c_void_p, ct.c_int
    lib.wind_size.restype = ct.c_size_t
    lib.wind_init.argtypes = [p, i, i, p, p]
    lib.wind_init.restype = i
    lib.wind_run.argtypes = [p, i, p, p, p, p, p]
    lib.wind_run.restype = i
    return lib


class Transverse:
    """Mutable voice. All delay, wave, key and membrane state belongs to it."""

    def __init__(self, kind, *, oversample=2, length_scale=1., feedback=True,
                 loss_scale=1., nonlinear_film=True):
        self.geometry = g = geometry(kind)
        if (oversample not in (2, 4) or not .85 <= length_scale <= 1.15 or
                not 0 <= loss_scale <= 2):
            raise ValueError("expected 2×/4×, length_scale .85–1.15 and loss_scale 0–2")
        self.kind = kind
        self._profile = _profile(g, length_scale)
        self._width = g.ports+4
        self._rate = int(FS*oversample)
        self._bounds = np.r_[1600., 12., 2., np.ones(g.ports), 2. if g is FLUTE else 3.]
        self._constants = np.array([self._rate, RHO, SOUND_SPEED, .001*g.jet_distance,
                                    float(bool(feedback)), loss_scale, MEMBRANE["mass_kg"],
                                    MEMBRANE["damping_kg_s"], MEMBRANE["bare_resonance_hz"],
                                    MEMBRANE["hardening_n_m3"]*bool(nonlinear_film)])
        self._lib = _library()
        self._state = ct.create_string_buffer(self._lib.wind_size())
        self.reset()

    def reset(self):
        if self._lib.wind_init(self._state, len(self._profile), self.geometry.ports,
                               self._profile.ctypes.data, self._constants.ctypes.data):
            raise ValueError("geometry outside waveguide limits")
        self.elapsed = 0

    def snapshot(self):
        return self.kind, self._constants.tobytes(), self._profile.tobytes(), self.elapsed, self._state.raw

    def restore(self, snapshot):
        """Restore a trusted, same-build in-memory checkpoint."""
        if (snapshot[:3] != (self.kind, self._constants.tobytes(), self._profile.tobytes())
                or len(snapshot[4]) != len(self._state)):
            raise ValueError("incompatible acoustic state")
        self._state.raw = snapshot[4]
        self.elapsed = snapshot[3]

    def _advance(self, ctrl, probe=None):
        c = np.ascontiguousarray(ctrl, dtype=np.float64)
        if (c.ndim != 2 or c.shape[1] != self._width or not 2 <= len(c) <= 600001
                or not np.isfinite(c).all() or np.any(np.abs(c) > self._bounds)
                or np.any(c[:, 0] < 0) or np.any(c[:, 2:] < 0)):
            raise ValueError("invalid pressure, angle, slit, aperture, leak or tension knots")
        n = len(c)-1
        if probe is not None and (probe.dtype != np.float64 or not probe.flags.c_contiguous
                                  or not probe.flags.writeable
                                  or probe.shape != (n*(self._rate//RATE),)):
            raise ValueError("expected a contiguous full-rate probe buffer")
        trace = np.empty((n, len(TRACE)))
        pcm = np.empty(n*20)
        opening = np.empty((n, self.geometry.ports))
        code = self._lib.wind_run(self._state, n, c.ctypes.data, pcm.ctypes.data,
                                  trace.ctypes.data, opening.ctypes.data,
                                  None if probe is None else probe.ctypes.data)
        if code or not np.isfinite(trace).all() or not np.isfinite(pcm).all():
            step = self.elapsed+code
            self.reset()
            raise FloatingPointError(f"transverse solver left range, tick {step}")
        self.elapsed += n
        return dict(audio=pcm, opening=opening, **dict(zip(TRACE, trace.T, strict=True)))

    def advance(self, ctrl):
        """Advance N intervals. Audio is mono Pa at 48 kHz, diagnostics at 2.4 kHz."""
        return self._advance(ctrl)


def create(kind, **options):
    return Transverse(kind, **options)


def impulse(kind, openings, *, seconds=.25, tension=0., **options):
    """Linearized mouth flow per unit pressure impulse; returns (internal Hz, q).

    Includes the port's air mass and exterior radiation. The jet and
    quadratic edge loss are disconnected only for this passive experiment.
    """
    if not 1/RATE <= seconds <= 250:
        raise ValueError("probe duration out of range")
    voice = create(kind, **options)
    c = np.zeros((1+int(round(seconds*RATE)), voice._width))
    c[:, 3:-1] = openings
    if kind == "dizi":
        c[:, -1] = tension
    q = np.empty((len(c)-1)*(voice._rate//RATE))
    voice._advance(c, q)
    return voice._rate, q


def pose(stage, result, frame, sample, *, drive_only=False):
    """Author one USD time sample from the solved motion, in the active edit layer.

    Do not feed these preview transforms back to a live rigid-body integrator.
    With drive_only=True only target positions are written for the key cups.
    """
    from pxr import Usd, UsdGeom, UsdPhysics, Vt

    prim = stage.GetDefaultPrim()
    kind = prim.GetAttribute("rl:kind").Get()
    g = geometry(kind)
    if UsdGeom.GetStageMetersPerUnit(stage) != 1.:
        raise ValueError("pose expects the unscaled metre stage")
    path = str(prim.GetPath())
    t = Usd.TimeCode(float(sample))
    if kind == "flute":
        openings = result["opening"][frame]
        if openings.shape != (g.ports,):
            raise ValueError("wrong key count")
        for i, amount in enumerate(openings, 1):
            joint = stage.GetPrimAtPath(path+f"/Mechanism/Hinge_{i:02}")
            cup = stage.GetPrimAtPath(path+f"/Mechanism/Cup_{i:02}")
            angle = float(amount)*cup.GetAttribute("resonantlab:fullyOpenDegrees").Get()
            UsdPhysics.DriveAPI(joint, "angular").GetTargetPositionAttr().Set(angle, t)
            if not drive_only:
                cup.GetAttribute("xformOp:rotateX").Set(angle, t)
    else:
        mode = stage.GetPrimAtPath(path+"/Body/Dimo")
        mesh = UsdGeom.Mesh(mode)
        pts = np.array(mesh.GetPointsAttr().Get(), dtype=np.float32)
        pts[:, 2] += np.asarray(mode.GetAttribute("resonantlab:modeZ").Get())*result["membrane_m"][frame]
        values = Vt.Vec3fArray.FromNumpy(pts)
        mesh.GetPointsAttr().Set(values, t)
        mesh.GetExtentAttr().Set(UsdGeom.PointBased.ComputeExtent(values), t)
