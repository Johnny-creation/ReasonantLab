"""Instrumented actuator bench. Front end uses physical coordinates only.

Probe data are recorded at the actual internal solve rate. They are never
sent back to the driver. Tool 0 is the blade, tool 1 an optional damper.
"""
from pathlib import Path
import ctypes as ct
import hashlib, platform, tempfile, subprocess
from functools import lru_cache
import numpy as np
from . import continuum as cg, ringing, gestures as gg

DIR=Path(__file__).resolve().parent
RATE=cg.RATE
GUITAR=('blade_normal_N_6_to_1','tip_reaction_xyz_N','tip_xyz_m','clamp_reaction_xyz_N',
        'wire_y_m_s','wire_z_m_s','saddle_m_s')
BAR=('contact_N','drive_N','tip_m','tip_m_s','bar_displacement_m')
# Frozen engineering settings. Tensions from the three-step inverse calibration.
# No reference frequencies, feedback from expected sequences or score events.
T=np.array([110.62068219058412,132.94659209019997,134.19626465306933,134.3064271794913,
            104.12654656738032,104.99062174656699])
@lru_cache(None)
def native(bar,steps):
    if bar:fs=['ringing.c']
    else:fs=['continuum.c','peg.h','flexible_pick.h','spatial_body.h','lab_sensors.h']
    if steps not in (40,80,160):raise ValueError('guitar rate')
    flags=['-O3','-std=c99','-fPIC','-shared','-DRL_CAPTURE',f'-DRL_STEPS={steps}']
    if not bar:flags+=['-ffp-contract=fast']
    h=hashlib.sha256(str((platform.platform(),platform.machine(),flags)).encode())
    for name in fs:h.update((DIR/name).read_bytes())
    cache=Path.home()/'.cache'/'resonantlab'/'native'
    cache.mkdir(parents=True,exist_ok=True)
    loc=cache/('lab_'+h.hexdigest()[:24]+'.so')
    if not loc.exists():
        with tempfile.TemporaryDirectory(dir=cache) as root:
            tmp=Path(root)/'lab.so'
            subprocess.run(['cc',*flags,str(DIR/fs[0]),'-lm','-o',str(tmp)],check=True)
            tmp.replace(loc)
    api=ct.CDLL(str(loc))
    p,i=ct.c_void_p,ct.c_int
    def bind(name,types,ret=None):
        f=getattr(api,name);f.argtypes=types;f.restype=ret
    if bar:
        bind('ring_bytes',[],ct.c_size_t)
        bind('bar_probe',[p,p]);bind('ring_block',[p]+5*[i]+9*[p],i)
    else:
        bind('guitar_bytes',[],ct.c_size_t)
        bind('guitar_init',[p,p]);bind('guitar_helix',[p,i])
        bind('guitar_pick',[p,p]);bind('guitar_forces',[p,p])
        bind('guitar_run',[p,i,p,p,p,p,p,i,p,p],i)
        bind('lab_setup',[p,i,i]);bind('lab_probe',[p,p]);bind('lab_ir',[p,i,i,p])
    return api

class StringRig(cg.Guitar):
    def __init__(self,*,blade=None,steps=40,diagonal=False,drive_only=False,tension=T):
        self.steps=steps
        self.rate=steps*RATE
        self.diagonal=diagonal
        self.drive_only=drive_only
        self.cfg=cg.config(tension=tension)
        self.helix=1
        self.tool_contacts=True
        self.pick_cfg=blade.coefficients() if blade is not None else None
        self.lib=native(False,steps)
        self.mem=ct.create_string_buffer(self.lib.guitar_bytes())
        self.reset()

    def reset(self):
        super().reset()
        self.lib.lab_setup(self.mem,int(self.diagonal),int(self.drive_only))
        self.end=None

    def measure(self,u,angles=None,capture=True):
        if self.end is not None:
            if (not np.array_equal(self.end[0],u[0]) or
                self.end[1]!=(None if angles is None else angles[0])):
                raise ValueError('discontinuous holder trajectory')
        if self.diagonal and cg.pads(u)[:,:,8].any():raise ValueError('no shared taps in isolated-body arm')
        if not 2<=len(u)<=RATE*3+1:raise ValueError('submit up to 3 s per block')
        trace=np.zeros(((len(u)-1)*self.steps,33),'f') if capture else None
        self.lib.lab_probe(self.mem,None if trace is None else trace.ctypes.data)
        try:
            r=super().advance(u,stride=40,roll=angles if self.pick_cfg is not None else None)
        finally:
            self.lib.lab_probe(self.mem,None)
        self.end=u[-1].copy(),None if angles is None else angles[-1]
        return r,trace

    def impulse(self,j,seconds=.1):
        if j not in range(6) or not 0<seconds<=1.:raise ValueError('impulse')
        self.reset()
        z=np.zeros((round(seconds*self.rate),6))
        self.lib.lab_ir(self.mem,j,len(z),z.ctypes.data)
        self.reset()
        return z

class BarRig(ringing.Suspended):
    def __init__(self,**kwargs):
        super().__init__(**kwargs)
        self.lib=native(True,40);self.reset()
        self.rate=self.substeps*cg.FS

    def measure(self,u):
        if not 2<=len(u)<=3*RATE+1:raise ValueError('submit up to 3 s per block')
        z=np.empty(((len(u)-1)*self.substeps*20,5),'f')
        self.lib.bar_probe(self.state,z.ctypes.data)
        try:r=super().advance(u)
        finally:self.lib.bar_probe(self.state,None)
        return r,z

def blade(i):
    return cg.Cantilever(thickness_m=(.00062,.001)[i])

def single(spec,*,sec=.84,miss=False,friction=True):
    u=cg.empty(sec);p=cg.pads(u)
    j=spec['string'];x=cg.SCALE*spec['position']
    # Three calibrated offsets from static tangency. Slightly dither the
    # approach at the three prescribed repeat phases (no random acoustic noise).
    rep=spec['repeat']-1
    depth=(.055,.65,1.22)[spec['depth']]
    phase=(0.,.060,-.060,.030,-.030)[rep]
    t=np.arange(len(u))/RATE
    # Approach above a point offset by 4.3 mm from the wire. Sweep through
    # the intended line, then retract. Speed at closest approach 0.39 m/s.
    q=gg.ramp(t,.090,.123)
    y=gg.y0(j,x)+4.3-8.6*q
    z=gg.top(j,x)-depth+phase+9*(1-gg.ramp(t,.015,.070)+gg.ramp(t,.135,.180))
    gg.tool(p,0,x,y,z+(15. if miss else 0.),'pick')
    if not friction:p[:,0,5]=0.
    if spec.get('muted') and not miss:
        m=spec['other_string']
        # A felt pad is held at tangency. No preload impulse, and no
        # explicit velocity reset. A light incoming vibration compresses it.
        a=cg.SCALE*.381
        gg.tool(p,1,a,gg.y0(m,a),gg.top(m,a)+.003,'felt')
        p[:,1,7]=3.
    return u,np.zeros(len(u))

def sweep(spec,prior_angle):
    x=cg.SCALE*spec['position'];z0=11.8475-6*x/cg.SCALE
    direction=1 if spec['direction']=='down' else -1
    speed=(.32,.52,.82)[spec['speed']]
    depth=(0.,.82,1.20)[spec['depth']]
    t=np.arange(RATE//2+1)/RATE
    u=cg.empty(.5)
    q=np.clip((t-.25)*speed/.080+.5,0.,1.)
    def ease(x):
        return np.where(x<.12,.12*(2*(x/.12)**2-(x/.12)**3),x)
    v=np.where(q<=.5,ease(q),1-ease(1-q))
    height=z0+10.-(9.1+depth)*(gg.ramp(t,.035,.095)-gg.ramp(t,.405,.465))
    gg.tool(cg.pads(u),0,x,direction*40.*(1.-2.*v),height,'pick')
    theta=np.deg2rad(spec['angle']*18.)*direction
    angles=prior_angle+(theta-prior_angle)*gg.ramp(t,.004,.094)
    angles[-1]=theta
    return u,angles

def hit(spec,sec=.82,miss=False):
    # The straight sections of the bent rod have different lengths.
    fillet=.085
    a=.84-np.sqrt(3)*fillet;b=1.-2*np.sqrt(3)*fillet;arc=2*np.pi*fillet/3.
    start=(0.,a+arc,a+b+2*arc)[spec['side']]
    width=(a,b,a)[spec['side']]
    spot=(start+width*(.28,.72)[spec['point']])/(2*a+b+2*arc)
    t=np.arange(round(sec*RATE)+1)/RATE
    # Command travel as a function of time. The actual normal approach
    # speed is observed from the moving beater, not assigned by the user.
    duration=(.120,.090,.060)[spec['speed']]
    height=.024+.00004*(spec['repeat']-2)
    cmd=ringing.drive(sec,[(.064,spot,1.)],.27 if spec['muted'] else None,
                      yaw=.58,grip=.43)
    phase=np.clip((t-.025)/duration,0.,1.)
    cmd[:,0]=(height if not miss else .012)*np.sin(np.pi*phase)**2
    cmd[phase>=1.,0]=0.
    return cmd

