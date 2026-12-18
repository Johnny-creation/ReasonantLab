"""Fan-braced nylon and solid-body single-coil guitars, dimensions in SI."""
import ctypes as ct
import numpy as np
from . import continuum as cg
from . import gestures as gg

NY='classical_guitar'
EL='electric_guitar'
def data(kind):
    if kind==NY:
        return (.64992307,11.6,3.2,19,
            [5.50377936,3.45868862,1.90449839,.81535107,.51795528,.39243497],
            [.043,.035,.029,.0403,.0322,.028],[14.2,15.9,15.6,11.9,12.,16.2],
            4.5e9,[.600,.510,.470],[135,130,115,102,97,94])
    if kind==EL:
        return (.647909716,10.5,3.5,22,
            [6.5907688,4.15857601,2.26021908,1.14441218,.66881875,.39486115],
            [.046,.036,.026,.017,.013,.010],[16.9,19,18.4,16.6,15.4,16.2],
            200e9,[.450,.400,.340],[230,210,165,155,132,108])
    raise KeyError(kind)

def controls(kind):
    from .library import controls
    return controls('steel_guitar')

def config(kind,tension=None):
    L,space,taper,n,mu,d,loads,E,core,limit=data(kind)
    D=np.array(d)*.0254
    dia=np.r_[np.array(core)*.001,D[3:]]
    EA=E*np.pi*dia**2/4
    EI=EA*dia**2/16
    t=np.array(loads)*4.44822161526 if tension is None else np.asarray(tension,float)
    if t.shape!=(6,) or not np.all((t>=0)&(t<np.array(limit))):
        raise ValueError('six initial tensions in N required, inside working range')
    c=np.zeros((6,26))
    c[:,:6]=np.column_stack((np.array(mu)*.001,D,EI,EA,t,limit))
    return c

class Family(cg.Guitar):
    def __init__(self,kind,*,helix=1,tension=None,contact_model="split",pick=None,tool_contacts=False,pickup_m=None,gap_m=.003,
                 coil_ohm=6200.,coil_H=2.45,cap_F=560.e-12,load_ohm=250000.,flux_scale=2400.):
        self.kind=kind
        self.tool_contacts=bool(tool_contacts)
        self.span=data(kind)[0]
        self.cfg=config(kind,tension)
        self.pick_cfg=pick.coefficients() if pick is not None else None
        if helix not in (-1,0,1):raise ValueError('winding handedness')
        self.helix=int(helix)
        if contact_model=="coupled":
            from .coupled import native
            self.lib=native(kind)
        elif contact_model=="split":self.lib=cg.library(kind)
        else:raise ValueError("unknown contact model")
        self.mem=ct.create_string_buffer(self.lib.guitar_bytes())
        if kind==EL:
            self.params=np.array([.046 if pickup_m is None else pickup_m,gap_m,coil_ohm,coil_H,
                                  cap_F,load_ohm,flux_scale],dtype=float)
            if not all(l<=x<=h for x,l,h in zip(self.params,
                 [.018,.0015,100,.1,50.e-12,5000.,0.],[.164,.012,20000.,12.,5.e-9,2.e6,12000.])):
                raise ValueError('pickup geometry or load')
        elif pickup_m is not None or (gap_m,coil_ohm,coil_H,cap_F,load_ohm,flux_scale)!=(
                .003,6200.,2.45,560.e-12,250000.,2400.):
            raise ValueError('magnetic pickup requires electric guitar')
        self.reset()

    def advance(self,ctrl,*,roll=None):
        n=len(ctrl)-1
        if not 1<=n<=600000:raise ValueError('block length')
        if self.kind==EL:
            probe=np.zeros((n,8))
            self.lib.guitar_circuit(self.mem,self.params.ctypes.data,probe.ctypes.data)
        r=super().advance(ctrl,stride=n,roll=roll)
        self.last_strings_mm=r.xyz[-1]
        out=dict(audio=r.audio,reaction=r.force,vibration=r['bridge'],wire=r.trace,
                 body_J=r.body,tap_N=r.tap)
        if self.kind==EL:
            for j,key in enumerate(['flux_Wbturn','emf_V','current_A','load_V','load_heat_J',
                                    'pole_peak_N','pole_compression_m','pole_impulse_Ns']):
                out[key]=probe[:,j]
        if r.tool_normal_N is not None:out["tool_normal_N"]=r.tool_normal_N
        if r.pick is not None:out['pick']=r.pick
        return out

def create(kind,**opts):
    if kind==NY and ('profile' in opts or 'coefficients' in opts):
        from . import bridgefit
        return bridgefit.create(kind,**opts)
    return Family(kind,**opts)

def panel(kind):
    return ('尼龙弦 · 扇形音梁 · 共鸣箱' if kind==NY else '镍绕弦 · 实心琴体 · 磁拾音器',
         '沿指板斜滑，正值推向低音弦。'+('' if kind==NY else '试听为拾音器输出，未接音箱。'),
         1. if kind==NY else 12.,
         [('弦号','',1,6,1,6),('沿弦滑动','mm',-166,110,1,-90),('侧向行程','mm',-8,8,.1,-4),
          ('越过品冠的压入量','mm',0,2.4,.05,1.75),('拨弦强度','×',.3,1.4,.05,1.)])

def motion(kind,params,duration=1.2):
    a,b,c,d,e=params
    j=6-int(a)
    L,space,taper,*_=data(kind)
    u=gg.gesture('diagonal',string=j,dx=b,travel=c,pressure=d,power=e,duration=duration)
    for p in cg.pads(u)[:,:2].transpose(1,0,2):
        w=p[:,0]/cg.SCALE
        p[:,1]+=(2.5-j)*(space-10.8+(3.6-taper)*w)
        p[:,0]=w*L*1000.
        p[:,2]+=(config(kind)[j,1]-cg.D[j])*1000.
    return u

def example(kind,seconds=2.):
    return motion(kind,[6,-90.,-4.,1.75,1.],seconds)

def apply_pose(binding,r,u):
    inst=binding.inst.core
    for j,name in enumerate(binding.root.GetAttribute('rl:geometryIds').Get()):
        part='Strings/'+name
        rest=binding.initial(part)
        x=inst.last_strings_mm[j]
        delta=np.stack([np.interp(rest[:,0],np.linspace(0.,inst.span,len(x)),a) for a in x.T],axis=1)
        binding.deform(part,rest+.001*delta)
        deg=float(np.degrees(r['wire'][-1,j,5]))
        binding.set('Machines/Key'+name,'xformOp:rotateY',deg)
        classical=inst.kind==NY
        binding.set('Machines/Post'+name,'xformOp:rotate'+('Y' if classical else 'Z'),deg/(14 if classical else 16))

