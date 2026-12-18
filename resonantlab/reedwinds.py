"""Single and double reeds with physical vent chimneys and bent bore axes."""
from __future__ import annotations
from dataclasses import replace,asdict
import numpy as np
from .reeds import Profile,PressurePipe,Vent,_pose,RHO,C,RATE,FS

KINDS=('saxophone','cor_anglais','bassoon','suona','guanzi')
FLETCHER='https://newt.phys.unsw.edu.au/music/people/publications/Fletcher1997.pdf'

def _vents(stations,diameters,heights,angles):
    return tuple(Vent(x,d*.5,h,a) for x,d,h,a in zip(stations,diameters,heights,angles,strict=True))

SAX=Profile('saxophone',FLETCHER,
    ((0.,6.),(157.,9.8),(355.,15.),(580.,21.),(860.,28.6),(980.,35.),
     (1010.,39.),(1033.,44.),(1051.,51.),(1062.,61.5)),
    _vents([108,209,259,280,299,320,342,363,389,414,440,471,504,536,570,608,647,688,730,814,877,938],
           [2.8,3.,7.,7.,9.,10.,2.,12.,14.,14.,15.,16.,17.,18.,20.,21.,22.,23.,25.,26.,28.,30.],
           [8,9,8,8,7,6,6,7,7,7,7,7,7,7,7,7,8,8,8,9,10,11],
           [-65,72,120,53,25,-33,95,26,-17,22,28,32,-30,14,10,12,12,-33,76,78,105,102]),
    1,.78,14.,128.,7200.,1650.,3800.,cavity_cm3=4.4)

COR=Profile('cor_anglais','https://www.vsl.co.at/academy/woodwinds/english-horn',
    ((0.,1.5),(68.,2.25),(94.,3.15),(304.,5.1),(606.,8.),
     (771.,10.3),(815.,12.),(848.,16.),(870.,17.8),(888.,16.1),(899.,13.2)),
    _vents([92,147,183,223,249,273,302,331,359,390,416,447,480,511,550,591,635,678,722,772],
           [1.9,2.,2.5,3.1,4.,4.,4.4,5.,5.3,6.,6.5,6.,6.,7.4,7.,8.3,9.,9.,10.,11.],
           [5,7,7,8,8,7,7,7,7,7,7,7,8,8,8,8,8,8,8,8],
           [77,-50,35,0,-52,55,-50,39,5,15,6,15,-15,10,-40,35,0,10,11,12]),
    2,.65,7.,21.,26000.,2100.,5700.,.68,5.1,cavity_cm3=.23)

BASSOON=Profile('bassoon','https://www.vsl.co.at/academy/woodwinds/bassoon',
    ((0.,2.),(185.,3.),(350.,4.2),(840.,7.5),(1250.,10.5),
     (1470.,12.3),(2040.,16.1),(2430.,19.),(2560.,20.)),
    _vents([155,338,383,436,493,550,618,687,742,812,886,964,1046,1114,1215,
            1430,1502,1575,1640,1726,1820,1917,2024,2145,2280,2410],
           [1.8,2.2,2.7,3.3,4.5,4.7,5.8,6.1,6.1,6.6,7.2,7.,7.5,8.2,8.2,
            9.2,10.,11.5,13.2,13.1,14.5,15.,16.,19.,19.,21.],
           [4,10,10,11,12,10,10,11,11,10,11,11,11,11,11,
            12,12,12,12,12,11,10,9,9,8,8],
           [71,84,109,158,132,142,96,142,121,148,96,117,135,156,112,
            96,132,137,109,150,155,155,165,166,100,105]),
    2,.91,15.5,38.,16000.,1120.,3000.,.68,10.,cavity_cm3=.63)

SUONA=Profile('suona','https://www.metmuseum.org/art/collection/search/505216',
    ((0.,1.05),(42.,2.25),(63.,3.2),(127.,5.),(220.,7.25),(302.,9.7),
     (319.,11.8),(340.,16.4),(357.,23.5),(371.,36.),(381.,51.),(387.,70.)),
    _vents([111,128,149,172,195,217,242,270],[5.,5.,5.4,5.8,6.5,6.6,7.,7.3],
           [4.,4.,4.,4.,4.,4.,4.,4.],[180,0,0,0,0,0,0,0]),
    2,.56,6.,16.,30000.,2650.,5400.,.65,3.7,cavity_cm3=.12)
GUAN=Profile('guanzi','https://www.metmuseum.org/art/collection/search/505407',
    ((0.,5.5),(172.,5.5)),
    _vents([30,42,56,70,84,99,116,135],[4.8,4.8,5.,5.,5.,5.2,5.3,5.4],
           [3.8]*8,[180,0,0,0,0,0,0,0]),
    2,.81,10.,25.,16500.,1970.,4600.,.45,9.,cavity_cm3=.4)

PROFILES=(SAX,COR,BASSOON,SUONA,GUAN)
LEAF_LENGTH=(35.,24.,27.,19.,19.)
# Centreline tangent angles in degrees relative to the incoming axis.
CURVES=(
    [(0,0),(48,0),(117,18),(214,-90),(673,-90),(858,77),(1062,77)],
    [(0,0),(14,0),(77,-29),(899,-29)],
    [(0,0),(54,0),(123,22),(253,-90),(1265,-90),(1375,90),(2560,90)],
    [(0,0),(387,0)],[(0,0),(172,0)])
DEFAULTS=[(3450,.13),(9000,.30),(4800,.30),(9900,.10),(8250,.20)]


def geometry(kind):return PROFILES[KINDS.index(kind)]


def path(kind):
    turn=np.array(CURVES[KINDS.index(kind)])
    n=int(turn[-1,0])
    a=np.deg2rad(np.interp(np.arange(n)+.5,*turn.T))
    return np.vstack([np.zeros(3),np.cumsum(np.c_[np.cos(a),np.zeros(n),np.sin(a)],axis=0)])


def controls(kind):
    g=geometry(kind)
    first={'saxophone':'octave_neck','cor_anglais':'octave_high',
           'bassoon':'bocal_vent','suona':'thumb','guanzi':'thumb'}[kind]
    holes=[first+'_open']+[f'open_{j:02}' for j in range(2,len(g.holes)+1)]
    if kind in KINDS[:2]:holes[6 if kind=='saxophone' else 1]='octave_body_open'
    return ['pressure_pa','lip_force_n',*holes,'leak_mm2']


def parameters(kind):
    g=geometry(kind);i=KINDS.index(kind)
    return dict(profile=asdict(g),reference=g.reference,reeds_mm=LEAF_LENGTH[i],units='mm',
                centerline_mm_deg=CURVES[i],controls=controls(kind),sound_m_s=C,air_kg_m3=RHO,
                assumptions='Station radii interpolated. Vents, lip, reed mechanics and bends are engineering estimates.')


def panel(kind):
    i=KINDS.index(kind);g=geometry(kind)
    p,f=DEFAULTS[i]
    shape=['中音萨克斯 · 单簧 · 折返锥管','英国管 · 弯接管 · 梨形口',
           '巴松管 · 弯颈 · 双程折返','唢呐 · 锥管 · 金属碗','管子 · 双簧直管'][i]
    key='八度键' if i<2 else '弯管小孔' if i==2 else '背孔'
    return (shape,'送气时改变唇力和按孔。压力过高或夹得过紧会使簧片闭合。',
            .35,[('吹压','Pa',0,int(g.static_closure_pa*1.4),10,p),
                ('唇力','N',0,1.8,.005,f),(key,'%',0,100,1,0),
                ('下游开孔','孔',0,len(g.holes)-(2 if i<2 else 1),.05,0),
                ('每孔漏气','mm²',0,1,.01,0)])


def motion(kind,params,duration=1.2):
    p,lip,register,count,leak=params
    n=_pose(panel(kind)[3],params,duration)
    u=np.zeros((n,len(controls(kind))))
    u[:,:2]=p,lip;u[:,-1]=leak
    finger=list(range(3,u.shape[1]-1))
    if kind in KINDS[:2]:
        # Simplified coupled octave selector on the panel only. All controls
        # remain independently addressable at the raw solver interface.
        split=13. if kind=='saxophone' else 10.
        top=np.clip(count-split,0.,1.)
        second=8 if kind=='saxophone' else 3
        u[:,[2,second]]=np.array([top,1.-top])*.01*register
        finger.remove(second)
    else:u[:,2]=register*.01
    u[:,finger]=np.clip(count-np.arange(len(finger))[::-1],0.,1.)
    return u


def example(kind,seconds=2.):
    u=motion(kind,[v[-1] for v in panel(kind)[3]],seconds)
    t=np.linspace(0.,1.,len(u))
    u[:,0]*=np.interp(t,[.015,.065,.76,.81,.855],[0,1,1.08,1.,0])
    u[:,-2]=np.interp(t,[.26,.28,.70,.73],[0,1,1,0])
    u[:,-3]=np.interp(t,[.44,.46,.61,.64],[0,1,1,0])
    return u


class ReedWind(PressurePipe):
    def __init__(self,kind,*,test_profile=None,**opts):
        self.kind=kind
        g=geometry(kind) if test_profile is None else test_profile
        if g.kind!=kind:raise ValueError('wrong bore')
        self.route=path(kind)
        if kind=='bassoon':opts.setdefault('cell_mm',24.)
        super().__init__(g,[45000.,1.8,*([1.]*len(g.holes)),1.],**opts)

    def reset(self):
        # The vent radiators are referenced to a microphone one metre to
        # the side of the bell. Use chord distances along the bent body,
        # not the unrolled bore distance in the acoustic propagation model.
        if not getattr(self,'_projected',False):
            vents=np.array([self.route[int(v.x)] for v in self.profile.holes])
            m=self.loads.copy()
            m[:,4]=self.tube[-1,0]-np.linalg.norm(vents-self.route[-1],axis=1)*.001
            m.flags.writeable=False
            self.loads=m
            self._projected=True
        super().reset()


def create(kind,**opts):return ReedWind(kind,**opts)


def apply_pose(binding,r,u):
    from pxr import Gf
    kind=binding.kind
    for i,q in enumerate(r['opening'][-1],1):
        name=f'Pivots/Axis{i:02}/Cup'
        if kind in ('suona','guanzi'):
            binding.set(name,'xformOp:translate',Gf.Vec3d(0.,0.,.006*float(q)))
        else:binding.set(name,'xformOp:rotateX',float(-19*q))
    for i in range(geometry(kind).blades):
        part=f'Exciter/Blade{i+1}'
        p=binding.initial(part).copy()
        distance=(p[:,0].max()-p[:,0])/np.ptp(p[:,0])
        p[:,2]-=(-1)**i*distance**2*r[f'blade{i+1}_m'][-1]
        binding.deform(part,p)

