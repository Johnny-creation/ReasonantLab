"""88-key vertical action with captive butt, rail and practice strip."""
import ctypes as ct,json
from functools import lru_cache
import numpy as np
from . import piano as base
KIND='upright_piano'
@lru_cache(None)
def design():return json.loads((base.HERE/'upright_scale.json').read_text())
def controls(k=KIND):
    if k!=KIND:raise ValueError(k)
    return base.controls()[:88]+['half_blow','practice_strip','sustain']
class Vertical(base.GrandPiano):
    def __init__(self,*,modes=28,substeps=1,coupling=1.,tension_factor=1.):
        self._lib=base._kernel(upright=True)
        with np.load(base.HERE/'upright_board.npz',allow_pickle=False) as board:
            self._params=base._parameters(design(),board,substeps,modes,coupling,tension_factor)
        self._state=ct.create_string_buffer(self._lib.piano_bytes())
        self.reset()
def create(k=KIND,**kw):
    controls(k)
    return Vertical(**kw)
def panel(k):
    return ('立式击弦机 · 回位弹簧 · 交叉弦列 · 竖直音板','慢按可使琴槌未触弦。切换半击、练习或延音踏板。',.08,[
           ('键序','',1,88,1,40),('下键时间','ms',12,220,1,27),('半击','%',0,100,1,0),
           ('练习毡','%',0,100,1,0),('延音','%',0,100,1,70)])
def motion(k,p,duration=1.2):
    t=np.arange(round(duration*2400)+1)/2400
    out=np.zeros((len(t),91))
    def ramp(a,d):return .5-.5*np.cos(np.pi*np.clip((t-a)/d,0.,1.))
    out[:,int(p[0])-1]=.010*(ramp(.092,.001*p[1])-ramp(.383,.048))
    out[:,88:]=((ramp(.005,.021)-ramp(.851,.093))*.01)[:,None]*np.array(p[2:])
    return out
def example(k,seconds=2.):
    controls(k)
    t=np.arange(round(seconds*2400)+1)/2400
    u=np.zeros((len(t),91))
    ramp=lambda a,d:.5-.5*np.cos(np.pi*np.clip((t-a)/d,0.,1.))
    for j,a,d,h in [(17,.014,.027,.24),(29,.062,.022,.174),(36,.189,.032,.215),
              (41,.292,.023,.25),(45,.454,.024,.25),(48,.594,.021,.163),(48,.87,.026,.151),
              (43,1.203,.032,.262),(36,1.18,.036,.259),(29,1.155,.026,.25)]:
        u[:,j]+=.010*(ramp(a,d)-ramp(a+h,.039))
    u[:,90]=ramp(.085,.083)-ramp(.984,.103)+.72*(ramp(1.135,.076)-ramp(1.749,.104))
    return u
def apply_pose(b,r,u):
    from pxr import Gf
    if not hasattr(b,'action_indices'):
        b.action_indices=set()
        b.soft=0.
        b.practice=0.
    for x in u[:-1]:
        b.soft+=.012*(x[88]-b.soft)
        b.practice+=.021*(x[89]-b.practice)
    for i in range(3):b.set(f'Pedals/P{i}','xformOp:rotateX',float(10*u[-1,88+i]))
    b.set('Action/Soft','xformOp:translate',Gf.Vec3d(0.,.349+.0175*b.soft,.937))
    b.set('Action/Practice','xformOp:translate',Gf.Vec3d(0.,.441,.1e1+.009-.035*b.practice))
    keys=design()['keys']
    state=b.inst.core.observe(count=25)
    active=(np.max(r['key_m'],axis=0)>0)|(np.max(r['hammer_m'],axis=0)>0)
    b.action_indices.update(int(x) for x in np.flatnonzero(active))
    for i in b.action_indices:
        tag=f'K{i:02d}';key=r['key_m'][-1,i];a=f'Action/{tag}'
        b.set('Keys/'+tag,'xformOp:rotateX',float(np.degrees(np.arctan(key/.195))))
        b.set(a+'/Jack','xformOp:rotateX',float(-1.8+235.*key+9.*r['escaped'][-1,i]))
        b.set(a+'/Hammer','xformOp:rotateX',float(-np.degrees(np.arcsin(r['hammer_m'][-1,i]/.144))))
        for j in range(keys[i]['wires']):
            part=f'Scale/{tag}/S{j}'
            v=b.initial(part).copy().reshape(25,6,3)
            v[:,:,1]+=state['wire_m'][i,j,:,None]
            b.deform(part,v.reshape(-1,3))
    for i,v in enumerate(keys):
        if v['damper']:
            part=f'Action/K{i:02d}/Damper'
            x=b.initial(part,'xformOp:translate').copy()
            x[1]-=r['damper_m'][-1,i]
            b.set(part,'xformOp:translate',Gf.Vec3d(*x))
