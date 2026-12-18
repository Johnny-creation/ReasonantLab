"""Two-sided pressure-coupled drums, hand drum, pedal and jingle frame."""
import numpy as np
from .barsbank_native import Streams,load,ramp,params_ok,RATE,FS

KINDS=('djembe','bass_drum','tom_tom','tanggu','tambourine')
# Normal area radius, mass (pedal inertia for kick), drive stiffness and
# loss, clearance, Hertz contact and tissue drag. SI or rotational SI.
TOOL=((.026,.078,6800.,32.,.048,.48e6,10.),
      (.021,.00335,24.,.34,.205*np.sin(.38),3.7e6,7.),
      (.005,.019,2170.,8.1,.047,24.e6,4.),
      (.008,.042,2900.,13.,.047,19.e6,5.),
      (.017,.051,5200.,27.,.038,.76e6,8.))
NOTES={
 'djembe':('山羊皮 · 杯形木腔 · 指掌','保持行程，比较中心低音和近边音色。掌根可以继续压住鼓面。',.055,22,7,31),
 'tom_tom':('鼓棒 · 双层张膜 · 悬挂鼓身','切换击点，轻压背膜，比较膜间传能和衰减。',.058,42,6,29),
 'tanggu':('木槌 · 皮膜 · 鼓钉与鼓腹','分别敲击圆心与鼓边，比较前后皮膜的振动响应。',.054,31,7,33)}
def panel(kind):
    if kind=='bass_drum':
        return ('踏板 · 摆槌 · 双膜鼓腔','踏板改变摆槌角度。行程太短时槌头会落空。',.035,[
            ('踏板等效行程','mm',35,125,1,103),('踩下时间','ms',36,155,1,67),
            ('保持时间','ms',0,310,1,18),('背膜压入','mm',0,6.,.1,0),('二次间隔','ms',0,730,1,0)])
    if kind=='tambourine':
        return ('手腕 · 皮膜与木框 · 双排铃片','将鼓面拍击行程归零，单独晃动木框，再急停听铃片余响。',.24,[
            ('往返振幅','mm',0,39,1,19),('往返频率','Hz',2.,11.,.1,5.),
            ('摇动时长','ms',180,850,1,540),('收手时长','ms',5,190,1,38),
            ('鼓面拍击','mm',0,62,1,0)])
    chain,note,gain,at,drop,time=NOTES[kind]
    return chain,note,gain,[('击点半径','%',0,90,1,at),('挥击越面','mm',-20,14,.5,drop),
         ('挥击时间','ms',18,90,1,time),('掌根制音' if kind=='djembe' else '背膜压入','mm',0.,6.,.1,0),
         ('第二击间隔','ms',0,730,1,0)]

def controls(kind):
    if kind=='bass_drum':return ['beater_height_fraction','pedal_arc_m','back_press_m']
    if kind=='tambourine':return ['radius_fraction','azimuth_rad','tap_m','frame_grip_m']
    if kind not in KINDS:raise ValueError(kind)
    return [f'{side}_{name}' for side in ('left','right') for name in
            ('radial_fraction','azimuth_rad','drop_m')]+['palm_m' if kind=='djembe' else 'back_press_m']

def data(kind):
    controls(kind)
    return load('skinset',kind)

def motion(kind,params,duration=1.2):
    params_ok(panel(kind),params)
    a,b,d,e,f=params
    t=np.arange(round(duration*RATE)+1)/RATE
    u=np.zeros((len(t),len(controls(kind))))
    if kind=='tambourine':
        u[:,0]=.28
        u[:,1]=-.91
        u[:,2]=f*.001*(ramp(t,.047,.025)-ramp(t,.072,.017))
        phase=t-.097
        u[:,3]=.001*a*np.sin(2*np.pi*b*phase)*ramp(phase,0.,.041)*(1.-ramp(phase,d*.001,e*.001))
        return u
    if kind=='bass_drum':
        u[:,0]=.095
        at=.044
        last=at+(b+d)*.001
        u[:,1]=a*.001*(ramp(t,at,b*.001)-ramp(t,last,.062))
        if f>0:
            at=max(last+.062,at+.001*f)
            u[:,1]+=a*.001*(ramp(t,at,.001*b)-ramp(t,at+.001*(b+d),.062))
    else:
        u[:,0]=a*.01
        u[:,1]=-1.95
        u[:,3]=.69
        u[:,4]=-.49
        m=TOOL[KINDS.index(kind)][4]+b*.001
        for side in range(1+int(f>0)):
            at=.072+side*.001*f
            u[:,3*side+2]=m*(ramp(t,at,d*.001)-ramp(t,at+d*.001,.019))
    u[:,-1]=.001*e*ramp(t,.18,.039)
    return u

def example(kind,seconds=2.):
    p=[x[-1] for x in panel(kind)[3]]
    if kind=='tambourine':p[-1]=46
    else:p[-1]=359
    u=motion(kind,p,seconds)
    n=int(.89*RATE)
    if len(u)>n:
        q={'djembe':[71,8.,27,3.,297],'bass_drum':[108,52,24,3.5,432],
           'tom_tom':[12,8.,24,2.,314],'tanggu':[74,9.,27,1.8,266],
           'tambourine':[22,6.,585,47,0]}[kind]
        path=motion(kind,q,seconds-n/RATE)
        m=min(len(path),73)
        path[:m]=np.linspace(u[n-1],path[m-1],m)
        u[n:]=path
    return u

def canonical(kind,u):
    c=np.asarray(u,dtype=float)
    if c.ndim!=2 or c.shape[1]!=len(controls(kind)):raise ValueError('wrong number of drum controls')
    a=np.zeros((len(c),8))
    if kind=='bass_drum':
        a[:,0]=c[:,0];a[:,1]=np.pi/2;a[:,2]=c[:,1];a[:,6]=c[:,2]
    elif kind=='tambourine':
        a[:,:3]=c[:,:3];a[:,7]=c[:,3]
    else:a[:,:7]=c
    return a

class Skin(Streams):
    def __init__(self,kind,*,substeps=2,jingles=True,structure=None):
        if type(substeps)!=int or substeps not in (1,2,4,8):raise ValueError('substeps')
        if jingles is not True and kind!='tambourine':raise ValueError('jingles on tambourine only')
        b=self.b=data(kind) if structure is None else structure
        self.kind=kind
        k=KINDS.index(kind)
        w=b['omega']
        n=self.n=len(w)
        if n>128 or n<54:raise ValueError('structure')
        dt=1./(FS*substeps)
        cfg=[k,substeps,n,b['config'][0],*TOOL[k][1:],.00075,5400.,9.6,b['config'][-2],float(jingles)]
        modes=np.stack([w,np.cos(w*dt),np.sin(w*dt)/w,w*np.sin(w*dt),
                        np.exp(-2*b['loss']*dt),b['frame'],b['rad'],b['pressure']])
        grid=np.stack([b['front'],b['back']])
        discs=np.zeros((32,23))
        if k==4:
            j=b['jingles']
            om,edge,rad,loss=(j[:,p::4] for p in (2,3,4,5))
            inv=1./j[:,0]
            discs=np.c_[inv,inv+(edge*edge).sum(1),edge,np.cos(om*dt),np.sin(om*dt)/om,
                         om*np.sin(om*dt),np.exp(-2*loss*dt),-om**2*rad,om]
        self.start('skinset',[cfg,modes,grid,discs],[15,n*8,2*27*48*n,32*23],
                   2*n+4+32*8+48,2*n+24+(32 if k==4 else 0),
                   [0.,-10.,-.065]*2+[0.,-.054],[1.3,10.,.135 if k==1 else .078]*2+[.008,.054])

    def observe(self):
        return dict(q=self.state[:self.n].copy(),v=self.state[self.n:2*self.n].copy())

    def advance(self,u):
        c=canonical(self.kind,u)
        y,z=self.run(c)
        m=self.n
        q=z[:,24:24+m]
        v=z[:,24+m:24+2*m]
        b=self.b
        data=dict(audio=y,reaction=z[:,:4],impact_N=z[:,4:6],tip_m=z[:,6:8],
             tip_speed=z[:,8:10],pad_N=z[:,10],pad_dissipation_estimate_J=z[:,11],pressure_Pa=z[:,12],
             shell_drop_m=z[:,13],drum_J=z[:,14],contact_s=z[:,21],energy_J=z[:,23],
             vibration=q,modal_velocity=v)
        if self.kind=='tambourine':
            data.update(jingle_J=z[:,15],stop_hits=z[:,16],disc_hits=z[:,17],
                        stop_N=z[:,18],pair_N=z[:,19],frame_impulse_rate_N=z[:,20],
                        disc_shift_m=z[:,24+2*m:])
        if self.kind=='bass_drum':data['beater_rad']=z[:,22]
        # Compute energy of each head relative to its moving seat. Frame,
        # fluid, and cross terms are counted in drum_J once, not added here.
        for i,name in enumerate(('front_J','back_J')[:len(b['mesh'])]):
            sl=slice(i*52,(i+1)*52)
            e=np.zeros(len(q))
            for x,mat in [(q,b['K']),(v,b['M'])]:
                values=np.einsum('nj,ij->ni',x,b['modes'][sl])
                if mat is b['M']:
                    e+=np.einsum('ni,i,ni->n',values,np.diag(mat[sl,sl]),values)
                else:
                    # The matrix subblock includes air stiffness. Use the
                    # head's dry elastic coefficient from the builder.
                    e+=np.einsum('ni,i,ni->n',values,b['elastic'][i],values)
            data[name]=.5*e
        return data

def create(kind,**options):
    return Skin(kind,**options)

def stick(k,command,tip):
    R=stock_radius(k)
    r,theta=command[:2]
    return np.array([R*r*np.cos(theta),R*r*np.sin(theta),TOOL[k][0]+TOOL[k][4]-tip])

def stock_radius(k):
    return float(data(KINDS[k])['config'][0])

def apply_pose(binding,r,u):
    from pxr import Gf
    g=binding.inst.core
    b=g.b
    k=KINDS.index(g.kind)
    p=canonical(g.kind,u[-1:])[0]
    z=r['shell_drop_m'][-1]
    root='Rig/Carriage'
    binding.set(root,'xformOp:translate',Gf.Vec3d(0.,0.,float(-z)))
    q=r['vibration'][-1]
    for j,grid in enumerate(b['mesh']):
        path=root+'/'+('Head','Resonant')[j]
        v=binding.initial(path).copy()
        v[:,2]-=(1.-2*j)*np.tile(grid@q,2)
        binding.deform(path,v)
    if k!=4:
        body=root+'/Shell'
        v=binding.initial(body).copy()
        radius=np.linalg.norm(v[:,:2],axis=1)
        v[:,:2]*=(1.+float(b['shell']@q)/radius[:,None])
        binding.deform(body,v)
    if k==1:
        binding.set('Rig/Kick','xformOp:rotateX',float(np.degrees(.38-r['beater_rad'][-1])))
        binding.set('Rig/Kick','xformOp:translate',Gf.Vec3d(0.,float(b['config'][0]*p[0]-.205*np.cos(.38)),.021))
        binding.set('Tread','xformOp:rotateX',float(15.-p[2]*113.))
    else:
        for h in range(1 if k==4 else 2):
            pos=stick(k,p[3*h:],r['tip_m'][-1,h])
            binding.set('Rig/Tool'+str(h),'xformOp:translate',Gf.Vec3d(*pos))
    if k==4:
        for d,shift in enumerate(r['disc_shift_m'][-1]):
            path=root+f'/Jingles/D{d:02d}'
            xyz=binding.initial(path,'xformOp:translate').copy()
            xyz[2]-=shift
            binding.set(path,'xformOp:translate',Gf.Vec3d(*xyz))
    else:
        xyz=binding.initial('Rig/Stop','xformOp:translate').copy()
        xyz[2]+=(1 if k else -1)*p[6]
        binding.set('Rig/Stop','xformOp:translate',Gf.Vec3d(*xyz))
