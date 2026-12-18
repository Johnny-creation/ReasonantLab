"""Unilateral hand, stick and coupled rim contacts on thin bronze shells."""
import numpy as np
from .barsbank_native import load,Streams,ramp,params_ok,FS,RATE

KINDS=('small_gong','suspended_cymbal','clash_cymbals','hi_hat')
GAP=.040
TIP=(.008,.016,0.,.007)
PANELS={
    'small_gong':('手持铜锣 · 浅拱面 · 周缘约束','保持击点，比较轻击与重击时起音后的滑音。',.09,
        [('击点半径','%',0,69,1,9),('槌程越面','mm',-17,13,.5,5.),
         ('挥槌时间','ms',19,65,1,30),('槌头硬度','%',0,100,1,63),('手触制音','%',0,100,1,0)]),
    'suspended_cymbal':('吊镲 · 自由外缘 · 蝶形螺母','分别敲镲帽和镲边，比较镲片振动频带。',.32,
        [('击点半径','%',9,99,1,83),('槌程越面','mm',-17,13,.5,6.),
         ('挥槌时间','ms',19,65,1,28),('槌头硬度','%',0,100,1,48),('手触制音','%',0,100,1,0)]),
    'clash_cymbals':('手带 · 双片对击 · 多点反弹','减小合拢距离会挥空。两片略带角度时，外缘依次接触。',.21,
        [('合拢总程','mm',34,114,1,89),('合拢时间','ms',55,180,1,102),
         ('两片夹角','°',0,5,.1,1.4),('回撤延迟','ms',0,300,1,23),('手带阻尼','%',0,100,1,11)]),
    'hi_hat':('鼓棒 · 踏板升降 · 上下镲接触','先敲开镲，改变踏板行程和闭合时刻，比较碰撞与止音。',.22,
        [('击点半径','%',22,98,1,79),('槌程越面','mm',-17,13,.5,6.),
         ('踏板行程','mm',0,21,.2,16.),('踩下时刻','ms',140,820,1,386),
         ('闭合时间','ms',24,155,1,69)])}

def panel(kind):
    return PANELS[kind]

def controls(kind):
    panel(kind)
    return ['radial_fraction','azimuth_rad','stick_drop_m','front_grip_m','rear_grip_m',
            'front_tilt_rad','rear_tilt_rad','mute_fraction','grip_loss','head_hardness']

def data(kind):
    panel(kind)
    return load('plateset',kind)

def motion(kind,params,duration=1.2):
    params_ok(panel(kind),params)
    t=np.arange(round(duration*RATE)+1)/RATE
    u=np.zeros((len(t),10))
    a,b,d,e,f=params
    if kind=='clash_cymbals':
        release=.044+.001*(b+e)
        m=ramp(t,.044,b*.001)-ramp(t,release,.117)
        u[:,3]=.00053*a*m
        u[:,4]=.00047*a*m
        u[:,5]=np.deg2rad(d)*.64*ramp(t,0.,.071)
        u[:,6]=np.deg2rad(d)*.36*ramp(t,0.,.071)
        u[:,8]=.01*f
        return u
    hi=kind=='hi_hat'
    ms=28 if hi else d
    u[:,0]=a*.01
    u[:,1]=-.98
    u[:,2]=(GAP+.001*b)*(ramp(t,.065,.001*ms)-ramp(t,.065+.001*ms,.017))
    u[:,9]=.65 if hi else .01*e
    if hi:
        u[:,3]=.001*d*ramp(t,.001*e,f*.001)
        u[:,5]=.004*ramp(t,0.,.07)
    else:
        u[:,7]=.01*f*ramp(t,.32,.023)
    return u

def example(kind,seconds=2.):
    p=[x[-1] for x in panel(kind)[3]]
    u=motion(kind,p,seconds)
    i=round(.798*RATE)
    if i<len(u):
        q={'small_gong':[27,10.,23,71,0],'suspended_cymbal':[24,7.,23,89,0],
           'clash_cymbals':[95,72,2.4,41,12],'hi_hat':[65,9.,12.,285,51]}[kind]
        tail=motion(kind,q,seconds-i/RATE)
        if kind=='hi_hat':
            tail[:,2]*=1.27
            tail[:,3]=u[i-1,3]*(1.-ramp(np.arange(len(tail))/RATE,.324,.106))
            tail[:,5]=u[i-1,5]
        n=min(len(tail),99)
        tail[:n]=np.linspace(u[i-1],tail[n-1],n)
        u[i:]=tail
    return u

class Shells(Streams):
    def __init__(self,kind,*,substeps=2,nonlinear=1.,rim_scale=1.,hold_scale=1.):
        if (type(substeps)!=int or substeps not in (1,2,4,8) or not 0.<=nonlinear<=1.
            or not .15<=rim_scale<=3 or not .35<=hold_scale<=3):
            raise ValueError('plate parameters')
        self.kind=kind
        self.b=b=data(kind)
        k=KINDS.index(kind)
        n=self.n=len(b['mass'])
        R,hole,gap=b['params'][:3]
        dt=1./(FS*substeps)
        w=b['omega']
        rad=b['rad']
        mass=b['mass']
        grip=7200. if k==3 else 3250.
        hinge=52. if k==3 else 8.
        cfg=[k,substeps,R,hole,gap,nonlinear,GAP,mass[0],mass[-1],grip*hold_scale,
             98. if k==3 else 91.,hinge,1.34,2200.,8.,.023,[14.e6,6.e6,0.,23.e6][k],
             5.,190.,rim_scale*(190000. if k==3 else 270000.),9.5 if k==3 else 5.4]
        modes=np.stack([w,np.cos(dt*w),np.sin(dt*w)/w,np.sin(dt*w)*w,
               np.exp(-2*dt*b['decay']),rad.real,-rad.imag*w],axis=1)
        self.start('plateset',[cfg,b['mesh'],modes,b['nl']],[21,n*33*80*64,n*7*64,n*40*193],
                   n*128+11,26+n*64,
                   [0.,-10.,-.065,-.02,-.02,-.17,-.17,0.,0.,0.],
                   [1.25,10.,.07,.07,.07,.17,.17,1.,1.,1.])

    def observe(self):
        m=64*self.n
        return dict(q=self.state[:m].reshape(-1,64).copy(),v=self.state[m:2*m].reshape(-1,64).copy())

    def advance(self,u):
        y,z=self.run(u)
        return dict(audio=y,reaction=z[:,:2],stick_N=z[:,2],rim_N=z[:,3],
            stick_impulse_Ns=z[:,4],rim_impulse_Ns=z[:,5],tip_m=z[:,6],tip_m_s=z[:,7],
            contact_s=z[:,8],grip_N=z[:,9],muted_J=z[:,10],bursts=z[:,11],
            shell_J=z[:,12],clearance_m=z[:,13],drop_m=z[:,14:16],tilt_rad=z[:,16:18],
            drop_m_s=z[:,18:20],tilt_rad_s=z[:,20:22],linear_J=z[:,22:24],
            stretch_J=z[:,24:26],vibration=z[:,26:])

def create(kind,**options):
    return Shells(kind,**options)

def tool_xyz(kind,u,d):
    b=data(kind)
    R,hole,gap=b['params'][:3]
    rr=np.clip((u[0]*R-hole)/(R-hole),0.,1.)
    z=np.interp(rr,np.linspace(0,1,33),b['profile'][0])
    return np.array([R*u[0]*np.cos(u[1]),R*u[0]*np.sin(u[1]),gap*.5+z+GAP+TIP[KINDS.index(kind)]-d])

def apply_pose(binding,r,u):
    from pxr import Gf
    g=binding.inst.core
    b=g.b
    gap=b['params'][2]
    q=g.observe()['q']
    for i,coords in enumerate(q):
        key='Body/'+('Front','Back')[i]
        sign=1-2*i
        binding.set(key,'xformOp:translate',Gf.Vec3d(0.,0.,float(sign*(.5*gap-r['drop_m'][-1,i]))))
        binding.set(key,'xformOp:rotateY',float(sign*np.degrees(r['tilt_rad'][-1,i])))
        shape=key+'/Shell'
        p=binding.initial(shape).copy()
        dx=(b['mesh'][i]@coords).ravel()
        p[:,2]+=sign*np.tile(dx,2)
        binding.deform(shape,p)
    if g.kind!='clash_cymbals':
        binding.set('Body/Beater','xformOp:translate',Gf.Vec3d(*tool_xyz(g.kind,u[-1],r['tip_m'][-1])))
    if g.kind=='hi_hat':
        binding.set('Stand/Tread','xformOp:rotateX',float(11.-np.degrees(u[-1,3]/.196)))
        binding.set('Stand/Pull','xformOp:translate',Gf.Vec3d(0.,0.,float(-r['drop_m'][-1,0])))
