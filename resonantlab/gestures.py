"""Optional trajectory examples. The physical solver only receives coordinates,
tool compliance, contact surfaces, and knob positions. Units here are mm and s.
"""
import numpy as np
from .continuum import SCALE as L, empty, pads, RATE, D

# radius, dry static friction coefficient, N/m, N s/m. Exploratory values.
MATERIALS={'pad':(4.1,.96,7300.,.61),'nail':(2.1,.39,18500.,.22),
           'pick':(1.2,.32,11400.,.18),'metal':(2.4,.18,28500.,.12),
           'felt':(5.1,.63,2450.,1.3)}
OPS=('pluck','fret','sweep','harmonic','tap_harmonic','hammer','pull','slide',
     'bend','vibrato','slap','mute','top','back','side','tune','reset',
     'diagonal','scrape','rake','buzz')
def y0(j,x):return (2.5-j)*(10.8-3.6*x/L)
def top(j,x):return 11.8475-6*x/L+D[j]*1000
def smooth(x):
    v=np.clip(x,0.,1.)
    return v*v*(3-2*v)
def ramp(t,a,b):return smooth((t-a)/(b-a))
def finger(f):
    x=L*2.**(-np.asarray(f)/12)
    return x+np.minimum(11.,x*.047)
def tool(a,i,x,y,height,material='pad',span=0.,face=0):
    r,mu,k,c=MATERIALS[material]
    a[:,i,:]=[0,0,0,r,0,mu,k,c,face]
    a[:,i,0]=x;a[:,i,1]=y;a[:,i,2]=height+r;a[:,i,4]=span

def stroke(a,t,j,x,at,power,material='pad',drop=0.,idx=0):
    # Normal entry, lateral stroke and free flight after release.
    u=t-at
    z=np.interp(u,[-.034,-.009,-.002,.001,.004,.018,.044],[13.,5.,.4,-1.92*power,-1.25*power,6.,12.])
    y=y0(j,x)+np.interp(u,[-.027,-.004,.001,.007,.018],[-2.5,-1.65,-.25,3.9,4.])
    tool(a,idx,x,y,top(j,x)-drop+z,material)

def gesture(op='pluck',string=2,fret=5,pos=.20,power=1.,angle=0.,travel=4.,
            material='pad',duration=1.1,dx=None,pressure=None,attack=.10):
    """An example open-loop input. Supply dx in mm and travel in mm to
    independently vary longitudinal and transverse motion during a slide."""
    if op not in OPS or material not in MATERIALS:raise ValueError('unknown input')
    if string not in range(6) or not 1<=fret<=20 or not .04<=pos<=.9 or not .1<=power<=2:
        raise ValueError('invalid gesture geometry')
    ctrl=empty(duration);a=pads(ctrl)
    t=np.arange(len(a))/RATE
    j=string;x=L*pos;f=finger(fret);at=attack
    if op in ('tune','reset'):
        if op=='tune':ctrl[:,144+j]=angle*ramp(t,0,.15)
    elif op=='pluck':
        stroke(a,t,j,x,at,power,material)
    elif op in ('sweep','rake'):
        u=ramp(t,.042,.18)
        xx=x if op=='sweep' else x+85*(u-.5)
        zz=11.8475-6*xx/L+.9-2.14*power+12*(1-ramp(t,.01,.045)+ramp(t,.18,.23))
        tool(a,0,xx,(3.7-7.4*u)*(10.8-3.6*xx/L),zz,material)
    elif op in ('top','back','side'):
        face={'top':1,'back':2,'side':3}[op]
        x=-151.+415.*pos
        base=np.interp(t-at,[-.028,-.004,0,.003,.021],[22.,3.,-1.24*power,2.,22.])
        tool(a,0,x,56 if face==3 else -87,base,material,0.,face)
    elif op in ('slap','mute'):
        if op=='mute':
            stroke(a,t,j,x,at,power,material)
            z=9.25+14*(1-ramp(t,.255,.292)+ramp(t,.68,.77))
            tool(a,1,48.,0.,z,'felt',33)
        else:
            z=np.interp(t-at,[-.032,-.009,-.002,0,.003,.022,.045],
                         [25.,17.,12.,10.-3.4*power,10.,15.,24.])
            tool(a,0,x,0,z,material,32)
    elif op in ('harmonic','tap_harmonic'):
        # A soft touch close to the midpoint damps modes that move there.
        if op=='harmonic':
            stroke(a,t,j,min(x,.4*L),at,power,material)
            z=top(j,L/2)-.16+4*(1-ramp(t,.008,.052)+ramp(t,.175,.245))**2
            tool(a,1,L/2,y0(j,L/2),z,'pad')
            a[:,1,6:8]=[1200.,1.5]
        else:
            z=top(j,L/2)+np.interp(t-at,[-.024,-.003,0,.003,.096,.145],
                                  [16,4,-.54*power,-.14,-.14,13])
            tool(a,1,L/2,y0(j,L/2),z,'pad')
            a[:,1,6:8]=[1200.,1.5]
            # A separate narrow leading edge, never an explicit harmonic filter.
            xx=L/2-14.
            tool(a,0,xx,y0(j,xx),top(j,xx)+np.interp(t-at,[-.02,-.003,0,.003,.018],
                                    [12.,3.,-2.5*power,3.,12.]),'nail')
    else:
        # One pressed pad. x, y and compression are independent controls.
        q=ramp(t,.235,.56)
        if op in ('slide','diagonal','scrape'):
            dx=(finger(min(fret+4,20))-f) if dx is None else dx
            xx=np.clip(f+q*dx,208.,641.)
        else:xx=f+0*t
        drift=0.
        if op in ('bend','diagonal'):drift=travel*q
        if op=='vibrato':drift=travel*.5*(1-np.cos(2*np.pi*5.4*(t-.18)))*ramp(t,.17,.24)
        if op=='pull':drift=(1 if j<3 else -1)*7.5*ramp(t,.304,.315)
        if op=='hammer':press=ramp(t,at-.008,at+.001)
        else:press=ramp(t,.008,.066)
        release=ramp(t,.312,.324) if op=='pull' else ramp(t,.817,.895)
        depth=1.75*power if pressure is None else pressure
        height=4.94+D[j]*1000-depth
        if op=='buzz':height=4.94+D[j]*1000-(.29,.45,.45,.46,.31,.31)[j]
        if op=='scrape':height=top(j,xx)-.7*power
        z=height+14*(1-press+release)
        tool(a,1,xx,y0(j,xx)+drift,z,material,span={'pad':3.25,'felt':3.5,'pick':.20,'nail':.55,'metal':.50}[material])
        if op not in ('hammer','scrape'):
            sx=min(x,.65*f)
            stroke(a,t,j,sx,at,power,'pad',drop=(6.9075-6*f/L)*sx/f)
    return ctrl
