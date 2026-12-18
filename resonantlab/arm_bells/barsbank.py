"""Double mallets, orthotropic tuned bars, closed resonators and fan shutters."""
import numpy as np
from .barsbank_native import Streams,load,ramp,params_ok,RATE,FS

KINDS=('xylophone','glockenspiel','vibraphone')
# radius, mass, grip stiffness and damping, reference Hertz coefficient
TIPS=((.012,.023,2200.,10.4,2.0e6),(.009,.018,2200.,9.,4./3*4e9*np.sqrt(.009)/42),(.016,.027,1950.,10.7,1.e6))
DETAILS={
    'xylophone':('红木音条 · 弯扭振动 · 管腔',
        '沿木纹移动击点，切换槌头硬度或封住音管，比较起音与余振。',.1,44,6,71),
    'glockenspiel':('钢音条 · 弹性柱座 · 共鸣管',
        '相同轨迹下改变槌头软硬，听钢条高阶分音。',.18,41,8,83),
    'vibraphone':('铝音条 · 旋转叶片 · 制音毡',
        '叶片每转两次掠过管口。提高转速，再让制音毡贴紧音条。',.38,37,6,45)}

def panel(kind):
    chain,note,gain,n,key,hard=DETAILS[kind]
    knobs=[('音条序号','',1,n,1,key),('挥槌时间','ms',18,65,1,30),('槌头硬度','%',0,100,1,hard)]
    if kind=='vibraphone':
        knobs.extend([('转轴速度','rpm',0,145,1,90),('击后制音','%',0,100,1,0)])
    else:
        knobs.extend([('击点位置','%',6,94,1,49),('管口封闭','%',0,100,1,0)])
    return chain,note,gain,knobs

def controls(kind):
    if kind not in KINDS:raise ValueError(kind)
    return [f'{name}_{x}_m' for name in ('left','right') for x in ('x','y','drop')]+[
        'hardness','damper_fraction','rotor_rpm','seal_fraction']

def data(kind):
    controls(kind)
    if kind != 'glockenspiel':
        # Unchanged physical banks. This kernel also reports the bar IDs.
        from ..barsbank import data as existing
        return existing(kind)
    return load('barsbank',kind)

def rest(kind):
    b=data(kind)
    radius=TIPS[KINDS.index(kind)][0]
    return b['origin'][:,2].max()+radius+.047

def trajectory(kind,seconds,hits,hardness,rotor=0.,mute=0.,seal=0.):
    b=data(kind)
    t=np.arange(round(seconds*RATE)+1)/RATE
    u=np.zeros((len(t),10))
    for side in (0,1):
        pos=np.array([(.092 if side else -.092),-.137])
        grip=u[:,3*side:3*side+3]
        grip[:,:2]=pos
        for hand,at,index,point,ms,travel in hits:
            if hand!=side:continue
            i=int(index)-1
            target=b['origin'][i,:2]+[0.,(point*.01-.5)*b['length'][i]]
            begin=max(0.,at-.13)
            grip[:,:2]+=ramp(t,begin,at-begin-.005)[:,None]*(target-pos)
            pos=target
            depth=rest(kind)-b['origin'][i,2]-TIPS[KINDS.index(kind)][0]+.001*travel
            grip[:,2]+=depth*(ramp(t,at,ms*.001)-ramp(t,at+ms*.001-.0006,.019))
    u[:,6]=hardness*.01
    u[:,7]=mute*.01*ramp(t,.48,.026)
    u[:,8]=rotor
    u[:,9]=seal*.01
    return u

def motion(kind,params,duration=1.2):
    params_ok(panel(kind),params)
    i,time,hard,a,b=params
    if kind=='vibraphone':
        return trajectory(kind,duration,[(0,.109,i,49,time,6.)],hard,a,b)
    return trajectory(kind,duration,[(0,.109,i,a,time,6.)],hard,seal=b)

def example(kind,seconds=2.):
    k=KINDS.index(kind)
    hits=[(0,.107,6,47,30,6.),(1,.43,13,58,35,6.),(0,.76,10,38,26,6.),
          (1,1.08,16,50,31,6.),(0,1.48,6,49,28,6.),(1,1.48,18,52,27,6.)]
    return trajectory(kind,seconds,hits,DETAILS[kind][-1],92. if k==2 else 0.)

class Bars(Streams):
    def __init__(self,kind,*,substeps=4,coupling=1.,mass_scale=1.,damping_scale=1.):
        if type(substeps)!=int or substeps not in (1,2,4,8) or not 0<=coupling<=2 or not .4<=mass_scale<=3 or not .2<=damping_scale<=4:
            raise ValueError('outside bar parameters')
        b=self.b=data(kind)
        self.kind=kind
        k=KINDS.index(kind)
        radius,mass,stiff,drag,hertz=TIPS[k]
        cfg=[k,len(b['origin']),substeps,radius,mass*mass_scale,stiff,drag,rest(kind),
             hertz,np.log(42.),coupling,68.]
        omega=np.c_[b['omega'],b['air_omega']]
        self.n=n=len(omega)
        mask=omega<2*np.pi*16800.
        loss=np.c_[b['decay']*damping_scale,b['air_loss']]
        rad=np.c_[b['rad'],np.tile(b['air_rad'][:,None],(1,3))]
        m=(mask[:,:13]*b['phi'][:,24,4])
        a=mask[:,13:]*b['link']
        nm=np.linalg.norm(m,axis=1)
        na=np.linalg.norm(a,axis=1)
        port=np.c_[m/nm[:,None],a/na[:,None]]
        pad=np.c_[mask[:,:13]*b['phi'][:,18,4],np.zeros_like(a)]
        dt=1./(FS*substeps)
        modes=np.stack([-omega*rad,np.cos(omega*dt),np.sin(omega*dt),
                        np.exp(-2*dt*loss),1/omega,port,pad,mask],axis=1)
        rack=np.c_[b['origin'],b['width'],b['length'],nm*na,b['radius'],b['tube']]
        self.start('barsbank',[cfg,rack,b['phi'],modes],[12,n*8,n*49*9*13,n*8*16],33*n+8,18+n,
                   [-1.,-.7,-.15]*2+[0.,0.,0.,0.],
                   [1.,.7,.15]*2+[1.,1.,160. if k==2 else 0.,1.])

    def observe(self):
        n=self.n*16
        omega_inv=self.arr[-1][:,4,:]
        q=self.state[:n].reshape(-1,16)*omega_inv
        return dict(bars=q[:,:13],air=q[:,13:],v=self.state[n:2*n].reshape(-1,16).copy())

    def advance(self,u):
        audio,z=self.run(u)
        return dict(audio=audio,reaction=z[:,:2],impact_N=z[:,2:4],tip_m=z[:,4:6],tip_m_s=z[:,6:8],
                    solid_J=z[:,8],air_J=z[:,9],aperture=z[:,10],rotor_rad=z[:,11],rpm=z[:,12],
                    felt=z[:,13],muted_J=z[:,14],energy_J=z[:,15],vibration=z[:,16:-2],contact_index=z[:,-2:].astype(int))

def create(kind,**options):
    return Bars(kind,**options)

def apply_pose(binding,r,u):
    from pxr import Gf
    g=binding.inst.core
    b=g.b
    for side,name in enumerate(('Left','Right')):
        binding.set('Tools/'+name,'xformOp:translate',Gf.Vec3d(
                    *u[-1,3*side:3*side+2],rest(g.kind)-r['tip_m'][-1,side]))
    q=g.observe()['bars']
    for i,d in enumerate(q):
        if np.any(d):
            key=f'Bars/B{i+1:02d}'
            pts=binding.initial(key).copy()
            disp=b['phi'][i]@d
            pts[:,2]-=disp[:,[0,8,8,8,8,0,0,0]].ravel()
            binding.deform(key,pts)
    if g.kind=='vibraphone':
        for j in range(2):
            binding.set('Fans/Row'+str(j),'xformOp:rotateX',float(np.degrees(r['rotor_rad'][-1])))
            binding.set('Damper/Row'+str(j),'xformOp:translate',Gf.Vec3d(0.,0.,.005*r['felt'][-1]))
        binding.set('Pedal','xformOp:rotateX',float(14.*(1.-r['felt'][-1])))
