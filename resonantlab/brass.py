"""Outward lip valves with either selectable bypasses or a movable U slide."""
from dataclasses import asdict

import numpy as np

from .reeds import Profile, PressurePipe, _pose, C, RHO, FS, RATE


KINDS = ("trumpet","trombone")
# Width and inverse mass per area based on Velut et al. Table II.
# The mechanical eigenfrequency changes as sqrt(applied tension).
LIP_MASS_PER_AREA = 1/.11
BYPASSES = ((552.,578.,1,178.),(578.,604.,2,86.),(604.,630.,3,278.))
SLIDE = ((303.,593.,-1,0.),)


def _make(kind,reference,profile,width,rest_frequency,cup_cm3):
    omega = 2*np.pi*rest_frequency
    gap = .5
    pressure_scale = LIP_MASS_PER_AREA*omega**2*gap*.001
    return Profile(kind,reference,profile,(),2,gap,width,10.,pressure_scale,
                   rest_frequency,omega/7,outward=True,cavity_cm3=cup_cm3)


TRUMPET = _make(
    "trumpet","https://jp.yamaha.com/products/musical_instruments/winds/trumpets/bb_trumpets/ytr-2330/specs.html",
    ((0.,1.85),(9.,1.85),(54.,4.3),(175.,5.2),(320.,5.825),(945.,5.825),
     (1080.,6.9),(1180.,8.75),(1260.,11.),(1330.,15.),(1380.,21.),(1412.,30.),
     (1430.,42.),(1440.,61.5)),10.,210.,1.45)
TROMBONE = _make(
    "trombone","https://usa.yamaha.com/products/musical_instruments/winds/trombones/ysl-354/specs.html",
    ((0.,3.15),(12.,3.15),(63.,5.3),(195.,6.35),(1875.,6.35),(2090.,7.5),
     (2310.,9.05),(2480.,12.3),(2570.,15.5),(2630.,20.),(2680.,29.),
     (2706.,40.),(2724.,56.),(2734.,76.),(2740.,102.2)),12.,105.,7.1)


def geometry(kind):
    if kind not in KINDS:
        raise ValueError("unknown brass instrument")
    return TRUMPET if kind=="trumpet" else TROMBONE


def controls(kind):
    g = geometry(kind)
    return ["pressure_pa","lip_tension_ratio","rest_gap_mm",*(
        ("piston_1","piston_2","piston_3") if g is TRUMPET else
        ("slide_mm","lip_damping_ratio"))]


def parameters(kind):
    g = geometry(kind)
    return dict(profile=asdict(g),controls=controls(kind),air_kg_m3=RHO,sound_m_s=C,
                units="mm", cylinders=BYPASSES if g is TRUMPET else SLIDE,
                lip_mass_per_area_kg_m2=LIP_MASS_PER_AREA,brass_kg_m3=8490,
                reference_scope="Bore and bell diameters only. Taper, routes and player are design assumptions.")


def panel(kind):
    g = geometry(kind)
    piston = g is TRUMPET
    knobs = [("口压","Pa",0,16000,10,6700 if piston else 4400),
             ("唇张力","×",.2,9,.01,.8 if piston else .55)]
    if piston:
        knobs.extend([(f"第{i}活塞","%",0,100,1,0) for i in range(1,4)])
    else:
        knobs.extend([("唇隙","mm",0,1.5,.01,.5), ("拉管伸长","mm",0,620,1,0),
                      ("唇阻尼","×",.5,2.,.05,1.)])
    return ("双唇 · 号嘴 · "+("三组活塞支管" if piston else "双程滑管"),
            "长按送气。调节唇张力探索跳音，"+("按下活塞以接入支管。" if piston else "拖动滑管连续改变管长。"),
            .25,knobs)


def motion(kind,params,duration=1.2):
    n = _pose(panel(kind)[3],params,duration)
    c = np.empty((n,len(controls(kind))))
    if kind=="trumpet":
        pressure,tension,*valves = params
        c[:,:3] = pressure,tension,.5
        c[:,3:] = np.asarray(valves)*.01
    else:
        c[:] = params
    return c


def example(kind,seconds=2.):
    c = motion(kind,[row[-1] for row in panel(kind)[3]],seconds)
    t = np.linspace(0,1,len(c))
    c[:,0] *= np.interp(t,[0,.04,.08,.28,.62,.76,.81,1],[0,0,1,1,1.12,1,0,0])
    if kind=="trumpet":
        c[:,1] = np.interp(t,[.28,.34,.45,.6,.69],[.8,.71,.64,.64,.8])
        c[:,3] = np.interp(t,[.28,.29,.6,.61],[0,1,1,0])
        c[:,4] = np.interp(t,[.44,.45,.68,.69],[0,1,1,0])
    else:
        c[:,3] = np.interp(t,[.23,.53,.62,.76],[0,320,320,0])
    return c


class BrassPipe(PressurePipe):
    def __init__(self,kind,**options):
        g = geometry(kind)
        piston = g is TRUMPET
        limits = [18000.,9.,1.5,*([1.,1.,1.] if piston else [620.,2.])]
        super().__init__(g,limits,cylinders=BYPASSES if piston else SLIDE,**options)


def create(kind,**options):
    return BrassPipe(kind,**options)


def apply_pose(binding,r,u):
    from pxr import Gf
    if binding.kind=="trumpet":
        for i,value in enumerate(r["opening"][-1],1):
            binding.set(f"Valves/Piston_{i}","xformOp:translate",
                        Gf.Vec3d(0.,0.,-.014*value))
    else:
        binding.set("MovingSlide","xformOp:translate",
                    Gf.Vec3d(.001*r["opening"][-1,0],0.,0.))
    for i in range(2):
        path = f"Exciter/Blade{i+1}"
        points = binding.initial(path).copy()
        delta = r[f"blade{i+1}_m"][-1]+.0005*(u[-1,2]-.5)
        points[:,2] += (-1)**i*delta
        binding.deform(path,points)
