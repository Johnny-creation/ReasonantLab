"""Streaming four-string bowed instruments. SI except bow angle in degrees.

One interval spans adjacent 2.4 kHz control knots and returns 20 audio samples.
The bow has no string selector. A loaded line contacts an arched string set.
See docs/bowed.zh.md for model assumptions and the measurement protocol.
"""
from __future__ import annotations

import ctypes as ct
import hashlib
import platform
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.linalg import eigh

RATE = 2400
FS = 48000
SCALE = {"violin": .328, "cello": .690}
ANGLES = {"violin": (-24., -8., 8., 24.), "cello": (-30., -10., 10., 30.)}
# Low to high. Columns in g/m, mm (radius), N, GPa. Desvages 2018, p. xxix.
STRINGS = {
    "violin": ((2.79, .425, 43.90, 4.79), (1.61, .44, 56.88, 4.56),
               (.72, .30, 57.10, 19.5), (.41, .165, 73., 62.5)),
    "cello": ((21.2, .72, 172.74, 22.4), (6.16, .605, 112.67, 8.6),
              (2.50, .44, 102.6, 25.), (1.66, .375, 153., 25.))
}
# Length, max width, rib depth, arch, bridge height, curvature radius,
# bridge to top edge, plate thicknesses, combined aperture area, neck length
# correction, cavity, bridge mass and support stiffness. SI design parameters.
BODY = {
    "violin": (.356, .207, .030, .015, .033, .042, .195, .0029, .0037,
               .00104, .020, .00205, .00195, 82000.),
    "cello": (.755, .445, .116, .027, .090, .062, .400, .0052, .0073,
              .00350, .041, .0245, .0140, 460000.)
}
# Fraction along body from upper block, half-width relative to maximum.
OUTLINE = ((0, 0), (.015, .33), (.045, .54), (.10, .716), (.185, .802),
           (.25, .786), (.31, .721), (.347, .686), (.365, .718),
           (.378, .642), (.421, .561), (.480, .537), (.530, .550),
           (.576, .625), (.599, .733), (.617, .798), (.629, .750),
           (.669, .810), (.730, .948), (.806, 1.), (.860, .971),
           (.915, .850), (.966, .617), (.986, .414), (1., 0))
# density, longitudinal, transverse and shear moduli (kg/m³ and Pa).
WOOD = ((415., 11.5e9, .84e9, .73e9), (626., 10.8e9, 1.45e9, .96e9))
MODES = 128
WIDTH = 17


def controls(kind):
    if kind not in SCALE:
        raise ValueError("expected violin or cello")
    return (["bow_speed_m_s", "bow_force_N", "bow_bridge_m", "bow_tilt_deg"] +
            [f"finger_{j}_m" for j in range(4)] +
            [f"finger_{j}_N" for j in range(4)] +
            [f"pluck_{j}_N" for j in range(4)] + ["mute_N"])


def string_data(kind, bench=False):
    """Return rows [density, radius, tension, EI, EA] in SI."""
    mu, r, tension, E = np.array(STRINGS[kind]).T
    radius = r * 1.e-3
    EA = np.pi*radius**2 * (E*1.e9)
    EI = .25*radius**2*EA
    if kind == "violin":
        tension *= (SCALE[kind]/.320)**2
    a = np.column_stack((mu*1.e-3, radius, tension, EI, EA))
    if bench:
        if kind != "cello":
            raise ValueError("only cello has a measured single-string fixture")
        # Lampis et al. 2023-10-20 pluck, average of four parameter rows.
        a[1] = [.00619739, .000575, 116.31825, .000309924, 6.3126e9*np.pi*.000575**2]
    return a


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
            width = np.interp(i/nx, *np.array(OUTLINE).T)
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
    hold = (port(.78*L, -.10*W, 1) if kind == 'violin'
            else port(.92*L, 0., 1))
    rows.append(np.sqrt(ks*support)*hold)
    weighted = np.array(rows)/np.sqrt(mass)
    eig, basis = eigh(weighted.T @ weighted, subset_by_index=[0, MODES-1])
    if eig.min() <= 0:
        raise ArithmeticError("nonpositive plate stiffness")
    basis = basis/np.sqrt(mass[:, None])
    omega = np.sqrt(eig)
    # Modal loss rate incl. support dashpot projected on each retained mode.
    loss = (.015*omega+2.5 + support*(2.8 if kind == "violin" else 12.)*(hold@basis)**2)
    # Compact-source forward observation. Back and hole have different signs
    # from the volume-compression row. Upper spectrum is only approximate.
    radiation = volume_row.copy()
    radiation[n:2*n] *= .32
    radiation[-1] *= -1
    cfg = np.column_stack((omega, loss, basis[-3], basis[-2], radiation@basis,
                           port(stop, -foot)@basis, port(*post, side=1)@basis,
                           basis[-1], hold@basis))
    cfg.flags.writeable = False
    return cfg


@lru_cache(maxsize=1)
def _library():
    src = Path(__file__).with_suffix(".c")
    tag = hashlib.sha256((platform.system()+platform.machine()).encode()+src.read_bytes())
    build = Path.home()/".cache"/"resonantlab"/"native"
    build.mkdir(parents=True, exist_ok=True)
    target = build/("bowed_"+tag.hexdigest()[:20]+".so")
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=build) as d:
            tmp = Path(d)/"lib.so"
            subprocess.run(["cc", "-O3", "-std=c99", "-fPIC", "-shared",
                            str(src), "-o", str(tmp), "-lm"], check=True)
            tmp.replace(target)
    lib = ct.CDLL(str(target))
    p = ct.c_void_p
    lib.bow_bytes.restype = ct.c_size_t
    lib.bow_init.argtypes = [p, p, p, p]
    lib.bow_init.restype = ct.c_int
    lib.bow_run.argtypes = [p, ct.c_int, p, p, p, p]
    lib.bow_run.restype = ct.c_int
    return lib


class Bowed:
    def __init__(self, kind, *, tension=None, support=1., thermal=True, bench=False,
                 substeps=1, fixed=False, conservative=False):
        controls(kind)
        if substeps not in (1, 2, 4) or not 0. <= support <= 8.:
            raise ValueError("invalid substep count or support load")
        self.kind = kind
        self.scale = .700 if bench else SCALE[kind]
        self.strings = string_data(kind, bench)
        if tension is not None:
            ratio = np.asarray(tension)/self.strings[:, 2]
            if not np.all((ratio >= .65) & (ratio <= 1.4)):
                raise ValueError("tension out of bounds")
            self.strings[:, 2] = tension
        b = BODY[kind]
        self.cfg = np.array([self.scale, ANGLES[kind][2], b[5], b[4], kind == "cello",
                             substeps, thermal, fixed or bench, conservative], dtype=float)
        self.modes = body_modes(kind, float(support))
        self._lib = _library()
        self._state = ct.create_string_buffer(self._lib.bow_bytes())
        self.reset()

    def reset(self):
        if self._lib.bow_init(self._state, self.cfg.ctypes.data, self.strings.ctypes.data,
                              self.modes.ctypes.data):
            raise ValueError("unsupported discretization")
        self.elapsed = 0

    def advance(self, ctrl):
        c = np.ascontiguousarray(ctrl, dtype=np.float64)
        if (c.ndim != 2 or c.shape[1] != WIDTH or not 2 <= len(c) <= 600001 or
                not np.isfinite(c).all()):
            raise ValueError("expected finite control knots with 17 columns")
        if (np.abs(c[:, 0]).max() > 2. or (c[:, 1:3] < 0).any() or
                c[:, 1].max() > 6. or c[:, 2].max() > self.scale*.55 or
                np.abs(c[:, 3]).max() > 70. or (c[:, 4:12] < 0).any() or
                c[:, 4:8].max() > .79*self.scale or c[:, 8:12].max() > 12. or
                np.abs(c[:, 12:16]).max() > 4. or
                (c[:, 16] < 0).any() or c[:, 16].max() > 10.):
            raise ValueError("action outside the working range")
        n = len(c)-1
        pcm = np.empty(n*20)
        bridge = np.empty(n*20)
        traces = np.zeros((n, 52))
        err = self._lib.bow_run(self._state, n, *(x.ctypes.data for x in (c, pcm, bridge, traces)))
        if err or not np.isfinite(pcm).all() or not np.isfinite(traces).all():
            tick = self.elapsed+err
            self.reset()
            raise FloatingPointError(f"unstable bowed model at control interval {tick}")
        self.elapsed += n
        return dict(audio=pcm, bridge_N=bridge, reaction=traces[:, :2],
                    vibration=traces[:, 2:6], normal_N=traces[:, 6:10],
                    friction_N=traces[:, 10:14], stick=traces[:, 14:18],
                    rise_K=traces[:, 18:22], board_N=traces[:, 22:26],
                    tension_N=traces[:, 26:30], energy_J=traces[:, 30:35],
                    body_m=traces[:, 35:41], surface_m_s=traces[:, 41:45],
                    input_J=traces[:, 45], friction_loss_J=traces[:, 46],
                    vertical_m=traces[:, 47:51], mute_reaction_N=traces[:, 51])


def create(kind, **options):
    return Bowed(kind, **options)


def example(kind, seconds=2.):
    controls(kind)
    if not 1/RATE <= seconds <= 250:
        raise ValueError("invalid duration")
    t = np.arange(1+round(seconds*RATE))/(RATE*seconds)
    a = np.zeros((len(t), WIDTH))
    a[:, 0] = np.interp(t, [0, .04, .39, .44, .50, .80, .85, 1.],
                          [0, .26, .22, 0, -.28, -.24, 0, 0])
    a[:, 1] = np.interp(t, [0, .018, .39, .44, .46, .79, .83, 1],
                          [0, 1, 1, 0, 1, 1, 0, 0])*(.43 if kind == 'violin' else 1.15)
    a[:, 2] = .105*SCALE[kind]
    a[:, 3] = np.interp(t, [.42, .46], ANGLES[kind][1:3])
    a[:, 6] = (.107 + .002*np.sin(2*np.pi*5.3*t*seconds))*SCALE[kind]
    a[:, 10] = np.interp(t, [.605, .621, .84, .88], [0, 1, 1, 0])*(2.5 if kind == 'violin' else 5.5)
    return a
