"""Continuous grand-piano action and acoustic ports. See docs/piano.zh.md."""
from __future__ import annotations

import ctypes as ct
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import tempfile

import numpy as np

RATE, FS, WIDTH = 2400, 48000, 91
KIND = 'grand_piano'
HERE = Path(__file__).resolve().parent
FIELDS = ('vibration', 'key_m', 'hammer_m', 'hammer_m_s', 'felt_N', 'damper_m',
          'escaped', 'checked', 'impact_m_s', 'jack_N', 'extra_tension_N', 'flight_s')


def controls(kind=KIND):
    """Prescribed tip travel (m) and three non-dimensional pedal positions."""
    if kind != KIND:
        raise ValueError(f'unknown instrument {kind!r}')
    return [f'key_{i:02d}_m' for i in range(1, 89)] + ['una_corda', 'sostenuto', 'sustain']


def example(kind=KIND, seconds=2.0):
    """A low dyad followed by a broken chord. Only key and pedal travel."""
    columns = controls(kind)
    t = np.arange(round(seconds*RATE)+1)/RATE
    if len(t) < 2:
        raise ValueError('duration shorter than one control interval')
    pad = np.zeros((len(t), len(columns)))

    def ramp(start, duration):
        return .5-.5*np.cos(np.pi*np.clip((t-start)/duration, 0., 1.))

    for k, start, attack, hold in [(27, .018, .029, .26), (34, .042, .028, .25),
                                    (39, .14, .025, .22), (43, .285, .024, .26),
                                    (46, .42, .026, .23), (50, .575, .023, .20),
                                    (55, .75, .027, .32), (43, .92, .022, .18),
                                    (46, .925, .023, .19), (51, .93, .021, .20)]:
        pad[:, k] = .010*(ramp(start, attack) - ramp(start+hold, .042))
    pad[:, 90] = ramp(.12, .08)-ramp(1.41, .21)
    return pad


@lru_cache(maxsize=2)
def _kernel(upright=False):
    src = HERE/'piano.c'
    variant=(HERE/"upright_action.h").read_bytes() if upright else b""
    # Clang's front end accepts the SIMD-only directives without linking
    # the OpenMP runtime. Keep all 224 board modes and double precision.
    flags = []
    if platform.system() == 'Darwin':
        flags = ['-Xclang', '-fopenmp-simd']
    elif platform.system() == 'Linux':
        flags = ['-fopenmp-simd']
        if platform.machine() in ('x86_64', 'AMD64'):
            flags.extend(['-march=native', '-mprefer-vector-width=512'])
    key = (platform.platform(), platform.machine(), platform.processor(), flags)
    digest = hashlib.sha256(repr(key).encode()+src.read_bytes()+variant).hexdigest()
    build = Path.home()/'.cache'/'resonantlab'/'native'
    build.mkdir(parents=True, exist_ok=True)
    path = build/f'piano_{digest[:20]}.so'
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=build) as tmp:
            lib = Path(tmp)/'piano.so'
            subprocess.run(['cc', *(['-DRL_UPRIGHT'] if upright else []), '-O3',
                            *flags, '-std=c99', '-ffp-contract=fast', '-fPIC',
                            '-shared', str(src), '-o', str(lib), '-lm'], check=True)
            lib.replace(path)
    lib = ct.CDLL(str(path))
    ptr = ct.c_void_p
    lib.piano_bytes.restype = ct.c_size_t
    lib.piano_init.argtypes = [ptr]*7+[ct.c_int]
    lib.piano_run.argtypes = [ptr, ct.c_int]+[ptr]*4
    lib.piano_observe.argtypes = [ptr, ptr, ct.c_int, ptr, ptr]
    lib.piano_observe.restype = None
    return lib


def _parameters(design, board, substeps, modes, coupling, tension_factor):
    keys = design['keys']
    port = board['port']
    if (len(keys) != 88 or port.shape != (88,) or not np.all(np.diff(port)>0)
            or port[0] != 0 or port[-1] != 87):
        raise ValueError('invalid key/bridge layout')
    scale = np.broadcast_to(np.asarray(tension_factor, float), (88,))
    if (not np.all((scale >= .75) & (scale <= 1.25)) or not 0 <= coupling <= 1
            or substeps not in (1, 2, 4) or not isinstance(modes, int) or not 2 <= modes <= 32):
        raise ValueError('invalid string tension, coupling or numerical resolution')
    config = [design['blow_m'], design['let_off_m'], design['dip_m'], substeps, modes, coupling]
    E = design['steel_Pa']
    rows = []
    for i, k in enumerate(keys):
        lo = int(np.searchsorted(port, i, side='right')-1)
        hi = min(87, lo+1)
        alpha = 0. if hi == lo else (i-port[lo])/(port[hi]-port[lo])
        d = k['core_m']
        rows.append([k['wires'], k['damper'], lo, hi, alpha, k['length_m'], k['hammer_kg'],
                     E*np.pi*d**2/4, k['kg_per_m'], E*np.pi*d**4/64,
                     k['strike_fraction'], k['felt_N_m_p'], k['felt_exponent'],
                     k['tension_N']*scale[i], 0])
    arrays = [np.ascontiguousarray(arr, dtype=np.float64)
              for arr in (config, rows, board['omega'], board['phi'], board['rayleigh'])]
    delays = np.ascontiguousarray(board['delays'], dtype=np.int32)
    shapes = [(6,), (88, 15), (224,), (88, 224), (delays.size, 224)]
    if (delays.ndim != 1 or not 1 <= delays.size <= 112
            or any(a.shape != s or not np.isfinite(a).all() for a, s in zip(arrays, shapes))):
        raise ValueError('invalid soundboard reduction')
    return [*arrays, delays]


class GrandPiano:
    """Instance-owned state. advance() consumes intervals sharing one endpoint."""
    def __init__(self, *, modes=28, substeps=1, coupling=1., tension_factor=1.):
        self._lib = _kernel()
        design = json.loads((HERE/'piano_scale.json').read_text())
        with np.load(HERE/'piano_board.npz', allow_pickle=False) as board:
            self._params = _parameters(design, board, substeps, modes, coupling, tension_factor)
        self._state = ct.create_string_buffer(self._lib.piano_bytes())
        self.reset()

    def reset(self):
        status = self._lib.piano_init(self._state, *(a.ctypes.data for a in self._params),
                                      len(self._params[-1]))
        if status:
            raise ValueError(f'invalid piano configuration ({status})')
        self.elapsed = 0

    def snapshot(self):
        """In-memory checkpoint for restore on this instance only."""
        return self._params, self.elapsed, self._state.raw

    def restore(self, checkpoint):
        params, elapsed, raw = checkpoint
        if params is not self._params or len(raw) != len(self._state):
            raise ValueError('checkpoint belongs to a different piano')
        self._state.raw = raw
        self.elapsed = elapsed

    def observe(self, count=65):
        """Return wire profiles, energy and FEM coordinates at the current tick."""
        if not isinstance(count, int) or not 2 <= count <= 4097:
            raise ValueError('profile requires 2..4097 samples')
        y = np.zeros((88, 3, count))
        modes, energy = np.zeros(224), np.zeros((88, 3))
        self._lib.piano_observe(self._state, y.ctypes.data, count, modes.ctypes.data,
                                energy.ctypes.data)
        return dict(wire_m=y, wire_J=energy, board_q=modes)

    def advance(self, ctrl):
        c = np.ascontiguousarray(ctrl, dtype=np.float64)
        if (c.ndim != 2 or c.shape[1] != WIDTH or not 2 <= len(c) <= 600001
                or not np.isfinite(c).all() or np.min(c) < 0 or np.max(c[:, :88]) > .012
                or np.max(c[:, 88:]) > 1):
            raise ValueError('expected (2..600001,91), keys 0..0.012 m, pedals 0..1')
        n = len(c)-1
        audio = np.empty(20*n)
        reactions = np.zeros((n, WIDTH))
        trace = np.zeros((n, len(FIELDS), 88))
        status = self._lib.piano_run(self._state, n, *(a.ctypes.data for a in
                                                     [c, audio, reactions, trace]))
        if status or not np.isfinite(audio).all() or not np.isfinite(trace).all():
            tick = self.elapsed+status
            self.reset()
            raise FloatingPointError(f'piano outside numerical envelope at tick {tick}')
        self.elapsed += n
        return dict(audio=audio, reaction=reactions,
                    **{name: trace[:, i] for i, name in enumerate(FIELDS)})


def create(kind=KIND, **kwargs):
    controls(kind)
    return GrandPiano(**kwargs)
