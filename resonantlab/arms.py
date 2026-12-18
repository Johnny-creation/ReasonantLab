"""Bimanual joint servos and the shared clock for the contact instruments.

Articulated carriage dynamics and inter-arm link collisions run in MuJoCo.
Tools are moving boundaries for the acoustic systems. Their inferred loads
are reported separately, not applied as a fictitious vertical wrench.
"""
import math
import struct
import time
import json
import numpy as np
from . import arm_drums, arm_strings, arm_keys, arm_air, library

MODULES=(arm_strings,arm_keys,arm_drums,arm_air)
ADAPTERS={k:m for m in MODULES for k in m.KINDS}
DT=1/2400
N=48
LIMITS=np.array([[-1.6,1.6],[-1.,1.],[-1.5,1.5],[-.5,2.1],[-2.83,-.25],[-2.,2.],[-2.,2.],[-1.28,1.28]])
A,B=.35,.32
DIST=.111
FINGER=.054
HOME_ANCHOR=np.array([[-.155,-.417,.165],[.155,-.417,.165]])
VMAX=np.tile([1.1,.9,3.7,4.4,5.2,6.4,6.,8.],2)
EFFORT=np.tile([190.,160.,45.,49.,37.,13.,6.,2.4],2)
OMEGA=152.

def _vec(p):return ' '.join('%.11g'%v for v in p)

def _arm(i,root):
    def axis(n,d,armature):
        return (f'<joint type="{"slide" if n<2 else "hinge"}" axis="{d}" '
                f'range="{_vec(LIMITS[n])}" armature="{armature}" limited="true"/>')
    # The rendered proximal housings are slightly larger than the link cores.
    c=f'contype="{1<<i}" conaffinity="{1<<(1-i)}"'
    return f"""
    <body pos="{_vec(root)}">
      {axis(0,"1 0 0",.36)} {axis(1,"0 1 0",.25)} {axis(2,"0 0 1",.009)}
      <geom type="cylinder" size=".045 .054" pos="0 0 -.054" mass="1.5" {c}/>
      <site name="root{i}"/>
      <body>
        {axis(3,"1 0 0",.018)}
        <geom type="capsule" fromto="0 0 0 0 {A} 0" size=".030" mass="1.14" {c}/>
        <body pos="0 {A} 0">
          {axis(4,"1 0 0",.013)}
          <site name="elbow{i}"/>
          <geom type="capsule" fromto="0 0 0 0 {B} 0" size=".022" mass=".73" {c}/>
          <body pos="0 {B} 0">
            {axis(5,"1 0 0",.003)} {axis(6,"0 0 1",.002)}
            <site name="wrist{i}"/>
            <geom type="capsule" fromto="0 0 0 0 0 -{DIST}" size=".013" mass=".21" {c}/>
            <body pos="0 0 -{DIST}">
              {axis(7,"1 0 0",.00012)}
              <site name="knuckle{i}"/>
              <geom type="capsule" fromto="0 0 0 0 0 -{FINGER}" size=".004" mass=".043" {c}/>
              <site name="tip{i}" pos="0 0 -{FINGER}"/>
            </body>
          </body>
        </body>
      </body>
    </body>"""

class Arms:
    def __init__(self,home):
        import mujoco as mj
        self.mj=mj
        self.home=np.array(home,dtype=float)
        self.base=HOME_ANCHOR.copy()
        self.base[:,:2]+=self.home[:,:2]
        xml='<mujoco><compiler angle="radian"/><option timestep="%.15f" integrator="implicitfast"/><worldbody>'%DT
        xml+=''.join(_arm(i,p) for i,p in enumerate(self.base))+'</worldbody></mujoco>'
        self.m=mj.MjModel.from_xml_string(xml)
        self.d=mj.MjData(self.m)
        self.d.qpos[:]=np.concatenate([self.ik(i,x,0) for i,x in enumerate(self.home)])
        self.goal=self.d.qpos.copy()
        self.tau=np.empty(self.m.nv)
        self.tips=np.zeros((N+1,2,3))
        self.roll=np.zeros((N+1,2))
        mj.mj_forward(self.m,self.d)
        self.sample(-1)
    def ik(self,i,p,angle):
        x,y,z=p-self.base[i]
        y-=math.sin(angle)*FINGER
        z+=DIST+FINGER*math.cos(angle)
        u,v=np.clip(x,-.28,.28),np.clip(y,.302,.49)
        r=math.hypot(u,v)
        yaw=-math.atan2(u,v)
        elbow=-math.acos(np.clip((r*r+z*z-A*A-B*B)/(2*A*B),-1.,1.))
        shoulder=math.atan2(z,r)-math.atan2(B*math.sin(elbow),A+B*math.cos(elbow))
        return [x-u,y-v,yaw,shoulder,elbow,-shoulder-elbow,-yaw,angle]
    def sample(self,j):
        self.tips[j]=self.d.site_xpos[4::5]
        # Elevation of the tool's Y tangent, including wrist flexion.
        tangent=self.d.site_xmat[4::5,7]
        self.roll[j]=np.arcsin(np.clip(tangent,-1.,1.))
    def step(self,cmd):
        if len(cmd)!=2:raise ValueError('two arms required')
        q=self.goal.reshape(2,8)
        self.limited=[]
        for i,c in enumerate(cmd):
            a=np.asarray(c['values'],dtype=float)
            if not np.isfinite(a).all():raise ValueError('invalid command')
            if c['mode']=='xyz' and a.shape==(4,):
                a=self.ik(i,a[:3],float(a[3]))
            elif c['mode']!='joint' or a.shape!=(8,):
                raise ValueError('incorrect dimensions')
            q[i]=np.clip(a,LIMITS[:,0],LIMITS[:,1])
            self.limited.append(bool(np.any(q[i]!=a)))
        m,d,mj=self.m,self.d,self.mj
        self.roll[0]=self.roll[-1]
        self.tips[0]=self.tips[-1]
        self.contacts=0
        for j in range(N):
            # Inverse dynamics torque servo; finite torque and velocity budgets.
            speed=np.clip((self.goal-d.qpos)*(OMEGA/2),-VMAX,VMAX)
            mj.mj_mulM(m,d,self.tau,(2*OMEGA)*(speed-d.qvel))
            d.qfrc_applied[:]=np.clip(self.tau+d.qfrc_bias,-EFFORT,EFFORT)
            mj.mj_step(m,d)
            self.contacts=max(self.contacts,d.ncon)
            if j:self.sample(j)
        mj.mj_forward(m,d)
        self.sample(N)
        return self.tips,self.roll
    def state(self):
        return dict(points=self.d.site_xpos.reshape(2,5,3).tolist(),q=self.d.qpos.reshape(2,8).tolist(),
                    toolRotation=self.d.site_xmat[4::5].reshape(2,3,3).tolist(),
                    roll=self.roll[-1].tolist(),blocked=getattr(self,'limited',[False,False]),
                    collision=int(getattr(self,'contacts',0)))

def _json(x):
    if isinstance(x,np.ndarray):return x.tolist()
    if isinstance(x,np.generic):return x.item()
    raise TypeError(str(type(x)))

def encode(data):
    return json.dumps(data,default=_json,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()

class Session:
    def __init__(self,kind):
        self.kind=kind
        self.adapter=ADAPTERS[kind].Adapter(kind)
        self.spec=dict(self.adapter.spec,preset=json.loads((library.ROOT/'arm_homes.json').read_text(encoding='utf-8'))[kind])
        self.rig=Arms(self.spec['home'])
        self.pedals=np.zeros(3)
        self.frame=0
    def info(self):
        return dict(spec=self.spec,pose=self.rig.state(),limits=LIMITS,frames=N*20)
    def step(self,cmd,pedals):
        t=time.perf_counter()
        p=np.array(pedals,float)
        if p.shape!=(3,) or not np.isfinite(p).all():raise ValueError('invalid pedals')
        p=np.clip(p,0,1)
        curve=np.linspace(self.pedals,p,N+1)
        tips,roll=self.rig.step(cmd)
        pcm,meta=self.adapter.advance(tips,roll,curve)
        self.pedals=p
        self.frame+=1
        out=np.asarray(pcm,dtype='<f4')
        if out.shape!=(N*20,) or not np.isfinite(out).all():raise FloatingPointError('unstable model')
        meta.update(self.rig.state())
        meta.update(seq=self.frame,ms=(time.perf_counter()-t)*1000.,peak=float(np.max(np.abs(out))))
        return meta,out
    def packet(self,params):
        if params['seq']!=self.frame:raise ValueError('missed frame')
        meta,out=self.step(params['cmd'],params['pedals'])
        header=encode(meta)
        header+=b' '*(-len(header)%4)
        return struct.pack('<I',len(header))+header+out.tobytes()

