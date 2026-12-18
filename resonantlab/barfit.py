"""Commercial bent bars from Stanciu et al. (2022), DOI 10.3390/app12126275.

Only dimensions, mass and material constants enter here. Neither measured
peaks nor measured waveforms are inputs to this forward model.
"""
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.linalg import eigh
from scipy.signal import fftconvolve

from . import ringing, triangle


@dataclass(frozen=True)
class Specimen:
    side: float
    span: float
    diameter: float
    mass: float
    density: float
    young: float
    nu: float
    material: str

    @property
    def stock(self):
        return self.mass/(np.pi*self.diameter**2/4*self.density)

    @property
    def bend(self):
        # Two rounded 120-degree kinks shorten a virtual sharp polyline.
        return (2*self.side+self.span-self.stock)/(4*(np.sqrt(3.)-np.pi/3))

    @property
    def lengths(self):
        # At the two aluminium specimens' nominal tangential dimensions the
        # tips would overlap. Project to a 1 mm clear gap at fixed perimeter.
        d = max(0., self.diameter+.001-(self.span-self.side))
        a = self.side-d/3
        b = self.span+2*d/3
        r = self.bend
        arm = a-r*np.sqrt(3.)
        middle = b-2*r*np.sqrt(3.)
        arc = 2*np.pi*r/3
        if min(arm, middle, arc) <= 0 or r <= self.diameter/2:
            raise ValueError('impossible constant-density fillet')
        return arm, arc, middle, arc, arm

    @property
    def hook(self):
        arm, arc, *_ = self.lengths
        return 1-(arm+arc/2)/self.stock

    def strike(self, side):
        arm = self.lengths[0]/self.stock
        return {'A':1-.5*arm, 'B':.5, 'C':.5*arm}[side]

    def centerline(self, elements):
        """Material order from the free end of C to the free end of A."""
        r = self.bend
        s = np.linspace(0., self.stock, elements+1)
        a, _, b, _, _ = self.lengths
        x = np.full_like(s, b/2-a)
        z = np.zeros_like(s)
        for j, length in enumerate(self.lengths):
            angle = (j//2)*2*np.pi/3
            u = np.clip(s, 0., length)
            if j % 2:
                x += r*(np.sin(angle+u/r)-np.sin(angle))
                z += r*(np.cos(angle)-np.cos(angle+u/r))
            else:
                x += u*np.cos(angle)
                z += u*np.sin(angle)
            s -= length
        return np.column_stack([x, 0*x, z])


# Tables 1–2. Densities from tensile specimens in Table 2. SI throughout.
SPECIMENS = {
    'T1': Specimen(.149, .161, .00784, .166971, 7818., 184.479e9, .30, 'stainless'),
    'T2': Specimen(.162, .170, .0096, .088895, 2708., 68.382e9, .33, 'aluminium'),
    'T3': Specimen(.214, .2225, .0096, .118644, 2708., 68.382e9, .33, 'aluminium'),
}


@dataclass(frozen=True)
class Parameters:
    rigidity_ratio: float = 1.
    loss_factor: float = .0015
    hammer_mass: float = triangle.BEATER_MASS


@lru_cache(maxsize=12)
def free_modes(sample, elements):
    """Reuse the library's 3D frame elements. Correct torsional shear for nu."""
    nodes = sample.centerline(elements)
    n = 6*len(nodes)
    k = np.zeros((n, n))
    m = np.zeros_like(k)
    for j, vector in enumerate(np.diff(nodes, axis=0)):
        h = np.linalg.norm(vector)
        x = vector/h
        y = np.array([0., 1., 0.])
        transform = np.kron(np.eye(4), np.stack([x, y, np.cross(x, y)]))
        ke, me = triangle._element(h, sample.diameter, sample.young, sample.density)
        ke[np.ix_([3, 9], [3, 9])] *= (1+triangle.POISSON)/(1+sample.nu)
        block = slice(j*6, j*6+12)
        k[block, block] += transform.T @ ke @ transform
        m[block, block] += transform.T @ me @ transform
    # Include extra free modes before the suspension and section correction.
    vals, vec = eigh(k, m, subset_by_value=(-np.inf, (2*np.pi*22000.)**2))
    vals[:6] = 0.
    if vals[6] <= 0.:
        raise ArithmeticError('inconsistent free frame null space')
    return nodes, vals, vec.reshape(len(nodes), 6, -1)[:, :3, :]


def suspended_modes(sample, elements, params, cord):
    nodes, vals, phi = free_modes(sample, elements)
    hook = CubicSpline(np.linspace(0., 1., len(nodes)), phi)(sample.hook)
    transverse = sample.mass*9.80665/.055
    k = np.diag(vals*params.rigidity_ratio)
    k += cord*hook.T @ np.diag([transverse, transverse, 8000.]) @ hook
    k[:6, :6] += cord*9.80665/(sample.span*.63)*np.eye(6)
    eig, rotation = np.linalg.eigh(k)
    w = np.sqrt(np.maximum(eig, 0.))
    keep = w <= 2*np.pi*triangle.BANDWIDTH
    w, rotation = w[keep], rotation[:, keep]
    # Complex stiffness loss factor converted to modal amplitude decay.
    decay = .5*params.loss_factor*w + cord*.029*np.sum((hook @ rotation)**2, axis=0)
    decay[:6] += 2*cord
    return nodes, w, phi @ rotation, decay


class Bar(ringing.Suspended):
    """Real specimen geometry with the same streaming contact and radiation."""

    def __init__(self, specimen, params=Parameters(), *, elements=144, cord=1.,
                 mic=(.17, .055, .052), substeps=24):
        sample = SPECIMENS[specimen]
        if (not 48 <= elements <= 384 or not 12 <= substeps <= 64 or not 0 <= cord <= 4
                or not .7 <= params.rigidity_ratio <= 1.4
                or not 0 < params.loss_factor <= .04
                or not 1.e-5 <= params.hammer_mass <= .1):
            raise ValueError('bar parameter outside numerical domain')
        self.sample = sample
        self.nodes, self.omega, self.phi, self.decay = suspended_modes(sample, elements, params, cord)
        self.elements, self.substeps = elements, substeps
        self.diameter = sample.diameter
        u = np.linspace(0., 1., len(self.nodes))
        self.shape = CubicSpline(u, self.phi)
        self.curve = CubicSpline(u, self.nodes)
        dt = 1/(ringing.FS*substeps)
        f = self.omega
        s = dt*np.sinc(f*dt/np.pi)
        self.coef = np.ascontiguousarray([np.cos(f*dt), s, s*f*f, np.exp(-2*dt*self.decay), f*f])
        self.lo, self.hi, self.H = ringing.radiation(self.nodes, self.phi, self.diameter, np.asarray(mic))
        r = 1/(1/triangle.BEATER_RADIUS+2/self.diameter)
        e = 1/((1-sample.nu**2)/sample.young+(1-triangle.POISSON**2)/200e9)
        self.params = np.array([4*e*np.sqrt(r)/3, params.hammer_mass, 1550., 4.2, .024])
        self.lib = ringing.library()
        self.reset()

    def projection(self, side, yaw):
        u = self.sample.strike(side)
        d = self.curve(u, 1)
        d /= np.linalg.norm(d)
        v = np.array([-d[2]*np.cos(yaw), np.sin(yaw), d[0]*np.cos(yaw)])
        return v @ self.shape(u)

    def impact(self, side, speed, yaw=np.deg2rad(6.)):
        """One free hammer impact starting at first touch, at native substeps.

        Use the same Hertz coefficient and oscillator splitting as ring_block.
        Returns the first positive force pulse and its modal end state.
        """
        if not 0 < speed <= 5.:
            raise ValueError('positive incident speed required')
        p = self.projection(side, yaw)
        k, mass = self.params[:2]
        dt = 1./(ringing.FS*self.substeps)
        c, s, ws, decay = self.coef[:4]
        q, v = np.zeros_like(p), np.zeros_like(p)
        x, velocity = 0., speed
        force = []
        for step in range(round(.001/dt)):
            penetration = x - p@q
            if step > 0 and penetration <= 0.:
                return dict(q=q, v=v, dt=dt, force=np.asarray(force), velocity=velocity)
            f = k*penetration**1.5
            force.append(f)
            velocity -= dt*f/mass
            x += dt*velocity
            v += dt*p*f
            q, v = c*q+s*v, (c*v-ws*q)*decay
        raise ArithmeticError('no separation in first millisecond')

    def ringdown(self, state, seconds=.42):
        """Free motion after separation. Sample modal acceleration, then apply
        the same delayed microphone operator as the streaming path."""
        dt = 1./ringing.FS
        t = np.arange(round(seconds*ringing.FS)+1)[:, None]*dt
        q, v = state['q'], state['v']
        a = self.decay
        w = np.sqrt((self.omega**2-a**2).astype(complex))
        # Both under- and overdamped support modes use the same real solution.
        y = np.exp(-a*t)*(np.cos(w*t)*v-t*np.sinc(w*t/np.pi)*(q*self.omega**2+a*v))
        acceleration = np.diff(y.real, axis=0)/dt
        result = fftconvolve(acceleration, self.H, axes=0).sum(axis=1)
        return np.r_[np.zeros(self.lo), result][:len(t)-1]


def create(specimen='T1', params=Parameters(), **kwargs):
    return Bar(specimen, params, **kwargs)
