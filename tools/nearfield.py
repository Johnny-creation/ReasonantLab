"""Free-space retarded surface radiation from the nylon guitar modal coordinates.

All model inputs are masses, stiffnesses, geometry, forces and accelerations.
No identification or rendering function in this module accepts recorded sound.
"""
from functools import lru_cache
import ctypes as ct
import hashlib
from pathlib import Path
import platform
import subprocess
import tempfile

import numpy as np

from resonantlab import bridgefit as b

# SI. +x toward neck, +y toward bass, +z out of top. Mores, Method Fig. 4.
MICROPHONES = ((.20,-.10,.10), (0.,-.10,.10), (0.,.10,.10))
MIC_NAMES = ("upper_east", "treble", "bass")
HIT_NAMES = ("bass", "center", "treble")
SPEED, AIR = 343., 1.204
SAMPLES = 4*44*36


@lru_cache(maxsize=1)
def _native():
    src = Path(__file__).with_suffix(".c")
    token = hashlib.sha256((platform.machine()+platform.platform()).encode()+src.read_bytes())
    for name in ("bridgefit.c","continuum.c","spatial_body.h","peg.h","flexible_pick.h"):
        token.update((b.ROOT/name).read_bytes())
    cache = Path.home()/".cache"/"resonantlab"/"native"
    cache.mkdir(parents=True,exist_ok=True)
    dst = cache/("nearfield_"+token.hexdigest()[:20]+".so")
    if not dst.exists():
        with tempfile.TemporaryDirectory(dir=cache) as folder:
            path = Path(folder)/"lib.so"
            subprocess.run(["cc","-O3","-std=c99","-fPIC","-shared",str(src),"-lm",
                            "-o",str(path)],check=True)
            path.replace(dst)
    lib = ct.CDLL(str(dst))
    ptr = ct.c_void_p
    lib.nearfield_mesh.argtypes = [ptr,ptr]
    lib.nearfield_mesh.restype = ct.c_int
    lib.nearfield_impulse.argtypes = [ptr,ct.c_int,ct.c_int,ct.c_double,ptr]
    lib.nearfield_impulse.restype = None
    return lib


@lru_cache(maxsize=1)
def surface():
    """Quadrature positions [6336,3] and signed areas per coordinate [6336,175]."""
    xyz = np.empty((SAMPLES,3))
    area = np.empty((SAMPLES,b.SIZE))
    n = _native().nearfield_mesh(xyz.ctypes.data,area.ctypes.data)
    if n!=len(xyz):
        raise ValueError("unexpected structural basis")
    xyz.flags.writeable = area.flags.writeable = False
    return xyz,area


def distances(microphones):
    mic = np.asarray(microphones,dtype=float)
    if (mic.ndim!=2 or mic.shape[1]!=3 or not 1<=len(mic)<=16 or
            not np.isfinite(mic).all() or np.any(mic[:,2]<=.005)):
        raise ValueError("expected a finite array [microphones,3] above the soundboard")
    d = np.linalg.norm(surface()[0][None,:,:]-mic[:,None,:],axis=-1)
    if d.max()>4.:
        raise ValueError("microphone too distant for this receiver")
    return d


def frequencies(hz):
    f = np.asarray(hz,dtype=float)
    if f.ndim!=1 or not len(f) or not np.all((f>0.) & (f<b.HZ*.5)):
        raise ValueError("expected frequencies in (0,48000)")
    return f


def radiation(hz, microphones=MICROPHONES):
    """Complex pressure per unit inward modal acceleration [F,mic,175].

    Each quadrature patch contributes -rho dS exp(-i omega R/c)/(4 pi R).
    The radiating area of the hole equals its exact circular area.
    """
    f = frequencies(hz)
    d = distances(microphones)
    area = surface()[1]
    out = np.empty((len(f),len(d),b.SIZE),dtype=np.complex128)
    # Exploit block-sparse surface support. The air plug lives on the top.
    planes = ((0,100),(100,142),(142,158),(158,174),(174,175))
    for left,right in planes:
        rows = np.any(area[:,left:right]!=0.,axis=1)
        phi = np.ascontiguousarray(area[rows,left:right],dtype=np.complex128)
        for j,r in enumerate(d[:,rows]):
            coeff = -AIR/(4*np.pi*r)
            for k in range(0,len(f),96):
                phase = -2j*np.pi*f[k:k+96,None]*(r/SPEED)
                out[k:k+96,j,left:right] = (np.exp(phase)*coeff)@phi
    return out


def geometry_delay_weights(microphones=MICROPHONES, rate=b.HZ):
    """Map accelerations to pressure by causal path delays [mic,delay,175].

    Each individual propagation time is distributed between the two nearest
    clock ticks. Weights depend only on geometry, c, rho and the clock rate.
    """
    if not 4000<=rate<=192000:
        raise ValueError("invalid clock rate")
    d = distances(microphones)
    area = surface()[1]
    ticks = d*rate/SPEED
    out = np.zeros((len(d),int(ticks.max())+2,b.SIZE))
    for j,t in enumerate(ticks):
        i = t.astype(int)
        fraction = t-i
        coeff = -AIR/(4*np.pi*d[j])
        for shift, weight in ((0,1.-fraction),(1,fraction)):
            np.add.at(out[j],i+shift,(coeff*weight)[:,None]*area)
    return out


class Receiver:
    """Stateful observation of simulated accelerations at arbitrary locations."""
    def __init__(self,microphones=MICROPHONES,rate=b.HZ):
        self.rate = rate
        self.paths = geometry_delay_weights(microphones,rate)
        self.first = np.flatnonzero(np.any(self.paths!=0.,axis=(0,2)))[0]
        self.proj = np.ascontiguousarray(self.paths[:,self.first:].transpose(1,0,2))
        self.reset()

    def reset(self):
        self.carry = np.zeros((self.paths.shape[1]-1,len(self.paths)))

    def advance(self, acceleration):
        """Input [time,175] m/s² in native order, return [time,mic] Pa."""
        a = np.ascontiguousarray(acceleration,dtype=float)
        if a.ndim!=2 or not len(a) or a.shape[1]!=b.SIZE or not np.isfinite(a).all():
            raise ValueError("expected nonempty finite acceleration array [N,175]")
        y = np.zeros((len(a)+len(self.carry),len(self.paths)))
        y[:len(self.carry)] = self.carry
        for start in range(0,len(a),512):
            block = a[start:start+512]
            sources = block@self.proj.reshape(-1,b.SIZE).T
            sources = sources.reshape(len(block),len(self.proj),len(self.paths))
            for k in range(len(self.proj)):
                j = start+self.first+k
                y[j:j+len(block)]+=sources[:,k]
        self.carry[:] = y[len(a):]
        return y[:len(a)]


def accelerance(hz, coefficients, sensor_kg=.001):
    """Discrete modal acceleration per newton [frequency,175,B/C/T]."""
    f = frequencies(hz)
    if not 0.<=sensor_kg<=.01:
        raise ValueError("invalid attached mass")
    m,k,c,G,L = b.matrices(coefficients)
    s2 = -(2*b.HZ*np.sin(np.pi*f/b.HZ))**2
    s = 1j*b.HZ*np.sin(2*np.pi*f/b.HZ)
    inv = 1./(s2[:,None]*m+s[:,None]*c+k)
    U = np.column_stack((G,L[:,::2])) if sensor_kg else G
    v = np.ones((len(f),U.shape[1]))
    if sensor_kg:
        v[:,-2:] = 1./(sensor_kg*s2[:,None])
    small = (U.T*inv[:,None,:])@U
    idx = np.arange(U.shape[1])
    small[:,idx,idx]+=v
    free = inv[:,:,None]*L
    q = free-(inv[:,:,None]*U)@np.linalg.solve(small,U.T@free)
    return s2[:,None,None]*q


def transfer(hz, coefficients, microphones=MICROPHONES, *, sensor_kg=.001):
    """Complex Pa/N, ordered [frequency,microphone,hammer site]."""
    return radiation(hz,microphones)@accelerance(hz,coefficients,sensor_kg)


def impulse(coefficients,site,samples,sensor_kg=.001):
    """Native shell acceleration from a single 1 N sample, sampled at 96 kHz."""
    p = b.checked(coefficients)
    if (not isinstance(site,int) or site not in (0,1,2) or not isinstance(samples,int) or
            not 1<=samples<=b.HZ or not 0.<=sensor_kg<=.01):
        raise ValueError("invalid hammer site, duration or sensor mass")
    a = np.empty((samples,b.SIZE))
    _native().nearfield_impulse(p.ctypes.data,site,samples,sensor_kg,a.ctypes.data)
    return a
