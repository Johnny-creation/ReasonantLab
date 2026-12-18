"""Reciprocal bridge, steel string, equivalent orthotropic top and vented cavity.

All coordinates are SI. No pitch or stored sound is part of the synthesis API.
The bridge displacement is a coordinate of the top. Its contribution to the
string kinetic energy makes the plate and string exchange energy in both directions.
"""
from dataclasses import asdict, dataclass
from functools import lru_cache

import numpy as np
from scipy.linalg import eigh
from scipy.signal import lfilter


@dataclass(frozen=True)
class Guitar:
    scale: float = 0.648
    diameter: float = 0.000305
    density: float = 7850.
    young: float = 200e9
    tension: float = 104.
    string_modes: int = 36
    # Effective rectangular radiating patch inside the bound outline.
    top_x: float = .450
    top_y: float = .315
    top_kg_m2: float = 2.10
    top_Dx: float = 140.
    top_Dy: float = 58.
    top_Dxy: float = 45.
    cavity_m3: float = .014119062
    aperture_radius: float = .0495
    thickness: float = .0029
    bridge_width: float = .132
    saddle_x: float = .184
    saddle_y: float = -.027
    air_density: float = 1.204
    sound_speed: float = 343.
    loss_scale: float = 1.
    top_order: int = 6


@lru_cache(maxsize=8)
def system(g):
    """Pinned string in a moving-end basis plus a plate and an air plug."""
    n = g.string_modes
    if not 4 <= n <= 128 or not 1 <= g.top_order <= 12:
        raise ValueError('Invalid truncation order')
    if not all(np.isfinite(v) and v > 0 for k,v in asdict(g).items() if k != 'saddle_y'):
        raise ValueError('Expected positive physical parameters')
    k = np.arange(1,n+1) * np.pi / g.scale
    mu = g.density * np.pi * g.diameter**2 / 4
    ei = g.young * np.pi * g.diameter**4 / 64
    m, j = np.mgrid[1:g.top_order+1,1:g.top_order+1].reshape(2,-1)
    a, b = m*np.pi/g.top_x, j*np.pi/g.top_y
    # Average motion over bridge footprint; a finite contact area attenuates
    # spatial wavelengths shorter than the bridge.
    bridge = np.sin(a*g.saddle_x) * np.sin(b*(g.top_y/2+g.saddle_y))
    bridge *= np.sinc(b*g.bridge_width/(2*np.pi)) * np.sinc(a*.025/(2*np.pi))
    plate_area = g.top_x*g.top_y
    ma = g.top_kg_m2*plate_area/4
    kp = plate_area/4 * (g.top_Dx*a**4+2*g.top_Dxy*a**2*b**2+g.top_Dy*b**4)
    vent_area = np.pi*g.aperture_radius**2
    vent_mass = g.air_density * vent_area * (g.thickness+1.7*g.aperture_radius)
    size = n+len(m)+1
    coupling = np.zeros(size)
    coupling[n:-1] = bridge
    mass = np.diag(np.r_[np.full(n,mu*g.scale/2),np.full(len(m),ma),vent_mass])
    mass += mu*g.scale/3*np.outer(coupling,coupling)
    mass[:n,n:-1] += mu*np.outer(1/k,bridge)
    mass[n:-1,:n] = mass[:n,n:-1].T
    stiff = np.diag(np.r_[g.scale/2*(g.tension*k**2 + ei*k**4),kp,0.])
    stiff += g.tension/g.scale*np.outer(coupling,coupling)
    area = np.zeros(size)
    area[n:-1] = (1-(-1.)**m)*(1-(-1.)**j)/(a*b)
    area[-1] = vent_area
    stiff += g.air_density*g.sound_speed**2/g.cavity_m3*np.outer(area,area)
    w2, basis = eigh(stiff,mass)
    w = np.sqrt(w2)
    # Modal loss approximation. Decay in 1/s for the wire, structural loss
    # factors for the plate and aperture. Parameters are not fitted to recordings.
    damp = np.r_[mu*g.scale*(.72+0.012*np.arange(1,n+1)**2),
                 .038*np.sqrt(kp*ma),.13*np.sqrt(vent_mass*stiff[-1,-1])]
    gamma = .5*g.loss_scale*(damp @ (basis*basis))
    return k,mu,coupling,area,w,basis,gamma


def simulate(*, tension=104., force=0.75, position=.22, duration=2.5,
             release_s=.00022, load=None, guitar=None, sample_rate=48000, frame_rate=480):
    """Apply a half-cosine loading/release or a measured (seconds, Newtons) trace.

    Positive force points into the top. position=0 is the saddle; 1 is the nut.
    Returns pressure proxy and downsampled displacement for replay.
    """
    g = Guitar(tension=tension) if guitar is None else guitar
    if not 0 < position < 1 or not 0 < duration <= 30 or force<0 or release_s<=0:
        raise ValueError('Invalid pluck')
    if sample_rate not in (48000,96000):
        raise ValueError('Use 48000 or 96000 Hz')
    k,mu,coupling,area,w,basis,gamma = system(g)
    t = np.arange(round(duration*sample_rate))/sample_rate
    if load is None:
        rise=np.clip((t-.025)/.045,0.,1.)
        release=np.clip((t-.09)/release_s,0.,1.)
        drive=force*.25*(1-np.cos(np.pi*rise))*(1+np.cos(np.pi*release))
    else:
        tt,ff = np.asarray(load, dtype=float)
        if not (len(tt)>=2 and np.all(np.diff(tt)>0) and np.isfinite([tt,ff]).all()):
            raise ValueError('Expected finite, strictly timed force history')
        drive=np.interp(t,tt,ff,left=0.,right=0.)
    if not np.isfinite(drive).all():
        raise ValueError('Non-finite force')
    release_time=float(t[np.argmin(np.diff(drive))])
    n=g.string_modes
    shape=(1-position)*coupling
    shape[:n]=np.sin(k*position*g.scale)*np.sinc(k*.0015/(2*np.pi))
    excitation=shape@basis
    radiation=area@basis
    bridge=coupling@basis
    live=np.where(w<.90*np.pi*sample_rate)[0]
    if (gamma[live]>=w[live]).any():
        raise ValueError('Loss outside underdamped model')
    if frame_rate <= 0 or sample_rate % frame_rate:
        raise ValueError("Frame rate must divide the audio sample rate")
    stride=sample_rate//frame_rate
    motion=np.empty((len(t[::stride]),len(live)))
    volume_accel=np.zeros_like(t)
    # z' = pole*z + forcing. Exact zero-order-hold integration of each
    # underdamped coupled eigenmode. q=Im(z)/wd; v=Re(z)-gamma*q.
    for col,i in enumerate(live):
        wd=np.sqrt(w[i]**2-gamma[i]**2)
        pole=-gamma[i]+1j*wd
        z=lfilter([0.,-excitation[i]*np.expm1(pole/sample_rate)/pole],
                  [1.,-np.exp(pole/sample_rate)],drive)
        q=z.imag/wd
        motion[:,col]=q[::stride]
        volume_accel+=radiation[i]*(-excitation[i]*drive-2*gamma[i]*(z.real-gamma[i]*q)-w[i]**2*q)
    # Relative monopole proxy at 1 m; same linear scale across takes.
    audio=g.air_density/(4*np.pi)*volume_accel
    x=np.linspace(0.,g.scale,129)
    y=motion @ (basis[:n,live].T@np.sin(np.outer(k,x))+
                np.outer(bridge[live],1-x/g.scale))
    body=motion@bridge[live]
    meta=dict(parameters=asdict(g),position=position,force_peak_n=float(np.max(np.abs(drive))),
              source='sampled_force' if load is not None else 'virtual_force',
              release_time_s=release_time,linear_density_kg_m=mu,
              coupled_modes_hz=(w[live]/(2*np.pi)).tolist(),peak_wire_m=float(abs(y).max()),
              peak_bridge_m=float(abs(body).max()),frame_rate=frame_rate,
              pressure_rms_proxy=float(np.sqrt(np.mean(audio**2))))
    return dict(audio=audio, sample_rate=sample_rate, meta=meta, force=drive, x=x,
                displacements=y,bridge=body, frame_rate=frame_rate)
