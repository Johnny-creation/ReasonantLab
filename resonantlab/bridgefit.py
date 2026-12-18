"""Positive-coefficient identification of the existing fan-braced guitar.

The runtime uses only ten coefficients in the existing 175-DOF shell. The
frequency-domain solution and mechanical force probes are verification tools.
"""
import ctypes as ct
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import tempfile

import numpy as np

from . import fretted

REFERENCE = "https://doi.org/10.5281/zenodo.4604577"
ROOT = Path(__file__).resolve().parent
HZ = 96000
SIZE = 175
FIELDS = ("top_mass", "top_longitudinal", "top_cross", "top_transverse",
          "top_drag", "back_bending", "back_drag", "air_bulk", "plug_mass", "lining")
LOW = np.array([.65, .35, .35, .35, .35, .50, .40, .67, .67, .25])
HIGH = np.array([2.1, 3., 3., 3., 6., 1.7, 5., 1.6, 1.6, 4.])
BASE = np.ones(len(FIELDS))


def checked(coefficients):
    a = np.ascontiguousarray(coefficients, dtype=float)
    if a.shape != BASE.shape or not np.all((a>=LOW) & (a<=HIGH)):
        raise ValueError("bridge fit coefficients outside working range")
    return a


@lru_cache(maxsize=1)
def _library():
    fp = hashlib.sha256((platform.system()+platform.machine()).encode())
    for file in ("bridgefit.c", "continuum.c", "spatial_body.h", "peg.h", "flexible_pick.h"):
        fp.update((ROOT/file).read_bytes())
    cache = Path.home()/".cache"/"resonantlab"/"native"
    cache.mkdir(parents=True, exist_ok=True)
    target = cache/("bridgefit_"+fp.hexdigest()[:20]+".so")
    if not target.is_file():
        with tempfile.TemporaryDirectory(dir=cache) as d:
            path = Path(d)/"lib.so"
            subprocess.run(["cc", "-O3", "-std=c99", "-ffp-contract=fast", "-fPIC",
                            "-shared", str(ROOT/"bridgefit.c"), "-o", str(path), "-lm"], check=True)
            path.replace(target)
    lib = ct.CDLL(str(target))
    lib.guitar_bytes.restype = ct.c_size_t
    ptr = ct.c_void_p
    lib.bridgefit_terms.argtypes = [ptr, ptr]
    lib.bridgefit_terms.restype = None
    lib.bridgefit_apply.argtypes = [ptr, ptr]
    lib.bridgefit_apply.restype = None
    lib.bridgefit_probe.argtypes = [ptr, ct.c_int, ct.c_int, ptr, ptr]
    lib.bridgefit_probe.restype = None
    return lib


def parameters(profile="pooled"):
    if profile == "baseline":
        return BASE.copy()
    data = json.loads((ROOT/"bridgefit.json").read_text())
    if data["fields"] != list(FIELDS):
        raise ValueError("coefficient schema")
    return checked(data["profiles"][profile])


def apply(instance, coefficients):
    """Apply once just after initialization, before loading the strings."""
    if instance.kind != fretted.NY or instance.elapsed != 0:
        raise ValueError("only a new or reset nylon instance is compatible")
    p = checked(coefficients)
    ext = _library()
    if ext.guitar_bytes() != ct.sizeof(instance.mem):
        raise RuntimeError("native ABI mismatch")
    ext.bridgefit_apply(instance.mem, p.ctypes.data)


class MeasuredBody(fretted.Family):
    """A Family with calibrated mechanical coefficients persistent across resets."""
    def __init__(self, *, profile="pooled", coefficients=None, **opts):
        self.coefficients = (parameters(profile) if coefficients is None
                             else checked(coefficients).copy())
        super().__init__(fretted.NY, **opts)

    def reset(self):
        super().reset()
        apply(self, self.coefficients)


def create(kind=fretted.NY, **options):
    if kind != fretted.NY:
        raise ValueError("classical_guitar only")
    return MeasuredBody(**options)


def matrices(p=BASE):
    """Return M, Kdiag, C, G, L. K = diag(Kdiag) + G Gᵀ. Sites are B/C/T."""
    a = np.zeros((SIZE, 15))
    coeff = checked(p)
    _library().bridgefit_terms(coeff.ctypes.data, a.ctypes.data)
    return a[:, 0], a[:, 1], a[:, 2], a[:, 3:12], a[:, 12:15]


def force_probe(force_N, site, coefficients=BASE):
    """Return [bass velocity, treble velocity, body energy] at 96 kHz."""
    a = np.ascontiguousarray(force_N, dtype=float)
    p = checked(coefficients)
    if (a.ndim != 1 or not 1<=len(a)<=HZ*30 or not np.isfinite(a).all()
            or site not in (0, 1, 2)):
        raise ValueError("expected a 96 kHz force vector and site 0, 1, or 2")
    out = np.empty((len(a), 3))
    _library().bridgefit_probe(p.ctypes.data, site, len(a), a.ctypes.data, out.ctypes.data)
    return out


class Mobility:
    """Exact discrete-time admittance of the damped shell, in m/(N s).

    Woodbury reduction of the nine coupling springs. Device mass can be
    attached at each outer sensor for calibration only. Differentiate the
    quadratic forms analytically to avoid a finite-difference native rebuild.
    """
    def __init__(self, hz):
        f = np.asarray(hz, float)
        if f.ndim != 1 or not len(f) or not np.all((f>0) & (f<HZ/2)):
            raise ValueError("frequencies outside (0, Nyquist)")
        self.hz = f
        self.s2 = -(2*HZ*np.sin(np.pi*f/HZ))**2
        self.s = 1j*HZ*np.sin(2*np.pi*f/HZ)
        m, k, c, self.G, self.L = matrices()
        self.dm = np.zeros((SIZE, len(FIELDS)))
        self.dm[:100, 0] = m[:100]
        self.dm[174, 8] = m[174]
        self.dk = np.zeros_like(self.dm)
        a, b = np.mgrid[1:11,1:11].reshape(2,-1)
        x, y = a/.450, b/.315
        stiff = np.array([78*x**4,47*x*x*y*y,31*y**4]).T
        self.dk[:100,1:4] = k[:100,None]*stiff/stiff.sum(1)[:,None]
        self.dk[100:142,5] = k[100:142]
        self.dc = np.zeros_like(self.dm)
        self.dc[:100,4] = c[:100]
        self.dc[100:142,6] = c[100:142]
        self.offset = (m-self.dm.sum(1), k-self.dk.sum(1), c-self.dc.sum(1))
        self.loads = self.L[:,::2]

    def evaluate(self, p, *, sensor_kg=0., jac=False):
        p = checked(p)
        if not 0.<=sensor_kg<=.01:
            raise ValueError("invalid sensor mass")
        m, k, c = [offset+d@p for offset,d in zip(self.offset,(self.dm,self.dk,self.dc))]
        inv = 1./(self.s2[:,None]*m+k+self.s[:,None]*c)
        # U diag(w) U' contains common air stiffness and eight lining springs.
        U = self.G
        weight = np.repeat(p[[7,9]], [1,8])
        if sensor_kg:
            U = np.column_stack((U,self.loads))
            weight = np.column_stack((np.broadcast_to(weight,(len(inv),len(weight))),
                                      self.s2*sensor_kg,self.s2*sensor_kg))
        core = (U.T*inv[:,None,:])@U
        diag = np.arange(U.shape[1])
        core[:,diag,diag] += 1./weight
        free = inv[:,:,None]*self.L
        q = free-(inv[:,:,None]*U)@np.linalg.solve(core,U.T@free)
        value = self.s[:,None,None]*(self.loads.T@q)
        if not jac:
            return value
        # Reciprocal sensors are the two end columns of the solution.
        # No complex conjugation in the derivative of a symmetric resolvent.
        products = (q[:,:,::2,None]*q[:,:,None,:]).reshape(len(inv),SIZE,6)
        def contract(d):
            return products.transpose(0,2,1)@d
        deriv = (contract(self.dk)+self.s[:,None,None]*contract(self.dc)
                 +self.s2[:,None,None]*contract(self.dm))
        ext = self.G.T@q
        xx = ext[:,:,::2,None]*ext[:,:,None,:]
        deriv[:,:,7] += xx[:,0].reshape(-1,6)
        deriv[:,:,9] += xx[:,1:].sum(1).reshape(-1,6)
        return value, -self.s[:,None,None,None]*deriv.reshape(len(inv),2,3,len(p))
