"""Free-hand control surface for a physical fingertip on any guitar.
The cursor supplies a continuous target in saddle coordinates; no fret or
pitch is passed to the solver. A second, optional probe supplies a stroke.
"""
import numpy as np
from . import continuum as cg,gestures as gg
from . import fretted

def layout(k):
    if k=='steel_guitar':
        return cg.SCALE,10.8,3.6,20
    span,step,taper,n=fretted.data(k)[:4]
    return span*1000,step,taper,n

def position(k,j,x):
    L,step,taper,_=layout(k)
    return (2.5-j)*(step-taper*x/L)

def manual(live,touch,n):
    if not isinstance(touch,list) or len(touch)!=5 or any(type(x) not in (float,int) for x in touch):
        raise ValueError('five gesture coordinates required')
    x,y,depth,fire,amount=touch
    k=live.kind
    L,step,taper,_=layout(k)
    if not (169<=x<=644 and -36<=y<=36 and 0<=depth<=2.4 and fire in (0,1) and 0<=amount<=1.4):
        raise ValueError('finger target outside control surface')
    if live.mode!='manual':
        live.touch_t=0
        live.j=int(np.clip(np.rint(2.5-y/(step-taper*x/L)),0,5))
        live.probe=bool(fire)
        live.mode='manual'
        live.finger=np.array([x,y,20.])
        live.last_action=np.array([x,y])
    t=(live.touch_t+np.arange(n+1))/cg.RATE
    u=cg.empty(n/cg.RATE)
    p=cg.pads(u)
    dia=live.inst.core.cfg[live.j,1]*1000
    if live.probe:
        px=.19*L
        gg.stroke(p,t,live.j,px,.089,amount,drop=(6.9075-6*live.last_action[0]/L)*px/live.last_action[0])
        p[:,0,1]+=position(k,live.j,px)-gg.y0(live.j,px)
        p[:,0,2]+=dia-1000*cg.D[live.j]
    # The nearest-string choice only locates the optional, independent
    # stroke. The finger height is continuous even between string lanes.
    gauge=np.interp(2.5-y/(step-taper*x/L),np.arange(6),live.inst.core.cfg[:,1])*1000.
    goal=np.array([x,y,4.94+gauge-depth])
    # Limit stage speed to 1.25 m/s axial, 0.45 lateral, 0.34 normal.
    d=goal-live.finger
    d/=max(1.,float(np.max(np.abs(d)/([37.5,13.5,10.2]))))
    xx,yy,zz=np.linspace(live.finger,live.finger+d,n+1).T
    gg.tool(p,1,xx,yy,zz,span=1.35)
    live.finger+=d
    live.touch_t+=n
    return u

def packet(live,u,r):
    """Per-block peak normal contact by wire, pose and reaction in SI or mm."""
    x=live.inst if live.kind=='steel_guitar' else live.inst.core
    a=cg.pads(u)[-1,1]
    kernel='pad_state' in r
    selector=slice(1,16) if kernel else slice(1,2)
    normal=r['tool_normal_N'][:,selector].max(axis=(0,1))
    net=r['reaction'][:,selector,:].sum(1)
    return np.r_[normal,r['wire'][-1,:,0],a[:4],
                 np.max(abs(net),axis=0),x.last_strings_mm[:,:,1].ravel(),
                 np.max(r['tool_normal_N'][:,0],axis=0)].astype('<f4').tobytes()


def material(u,name):
    """Change the sliding probe at fixed bottom path and footprint length."""
    pad=cg.pads(u)[:,1]
    mask=pad[:,3]>0.
    radius,mu,k,c=gg.MATERIALS[name]
    pad[mask,2]+=radius-pad[mask,3]
    pad[mask,3]=radius
    pad[mask,5:8]=(mu,k,c)
