"""Fifteen mutually elastic fingertip patches. All strain variables advance
inside the string time step. Slot zero remains available to the stroking tool."""
from dataclasses import dataclass
import ctypes as ct,hashlib,platform,subprocess,tempfile
from functools import lru_cache
from pathlib import Path
import numpy as np
from . import continuum as cg, coupled
HERE=Path(__file__).parent.resolve()
@dataclass(frozen=True)
class Tissue:
    mass_kg:float=.00019
    lateral_N_m:float=565.
    normal_N_m:float=1490.
    drag_Ns_m:float=.32
    attach_N_m:float=510.
    def values(self):
        a=np.array(list(vars(self).values()),dtype=float)
        if not (np.all(a>=[.00009,100.,240.,.03,0.]) and np.all(a<=[.00045,2800.,4200.,1.,3200.])):
            raise ValueError('tissue properties outside bounds')
        return a
def build(footprint=0.):
    src=coupled.source(footprint,True)
    i=src.index('typedef struct {\n    double x,y,z,vx,vy,vz,rad')
    j=src.index('} Tip;',i)+len('} Tip;')
    tip=src[i:j]
    src=src[:i]+src[j:]
    src=src.replace('} Wire;','} Wire;\n'+tip+'\n#include "fingertip.h"\n')
    for before,after in [
        ('g->dc+=.0015*(x-g->dc);','g->dc+=(SUB==40?.0015:1.-pow(1.-.0015,40./SUB))*(x-g->dc);'),
        ('                    Tip *p=tips+m;\n                    if(p->face!=0',
         '                    Tip *p=tips+((step&1)?count-1-m:m);\n                    if(p->face!=0'),
        ('    double *tool_contact;', '    Skin skin;\n    double *tool_contact;'),
        ('    double loads[22]={0},forces[NT*3]={0};',
         '    skin_step(&g->skin,tips,count,a,step);\n            double loads[22]={0},forces[NT*3]={0};'),
        ('            if((step+1)%(SUB/20)==0)*audio++=(float)sig;',
         '            if(skin_post(&g->skin,forces,step))return it+1;\n            if((step+1)%(SUB/20)==0)*audio++=(float)sig;')]:
        if src.count(before)!=1:raise RuntimeError('unexpected contact kernel')
        src=src.replace(before,after)
    # Bound the full tip set against each tapered lane including saddle motion.
    src=src.replace('double loads[22]={0},forces[NT*3]={0};','''double low=3.,high=-3.;
            for(int m=0;m<count;m++){
                double r=tips[m].rad+tips[m].span;
                low=fmin(low,tips[m].y-r); high=fmax(high,tips[m].y+r);
            }
            double loads[22]={0},forces[NT*3]={0};''')
    src=src.replace('double *o=out+j*TRACE;\n                for(int m=0;', '''double *o=out+j*TRACE;
                double cy=(2.5-j)*(BRIDGE_STEP-.5*TAPER);
                double bound=1.25*TAPER+1.e-12+s->radius+s->rib+fmax(s->lateral,fabs(s->d[0].y));
                if(cy+bound<low || cy-bound>high){
                    memset(s->fx,0,sizeof(s->fx));
                    memset(s->fy,0,sizeof(s->fy));
                    continue;
                }
                for(int m=0;''')
    return src+'''
void tissue(Guitar*g,const double *a,double *trace,double *floor_trace){
    Skin*s=&g->skin;
    s->mass=a[0];s->kxy=a[1];s->kz=a[2];s->drag=a[3];s->link=a[4];
    s->trace=trace;s->floor_trace=floor_trace;s->floor_mu=a[5];
    for(int j=0;j<20;j++)s->fret[j]=L*pow(2.,-(j+1)/12.);
    memcpy(s->height,a+6,sizeof(s->height));
}'''
@lru_cache(None)
def native(steps,footprint=0.):
    src=build(footprint).encode()
    data=hashlib.sha256(str((steps,platform.platform(),platform.machine())).encode()+src)
    for name in ['fingertip.h','contact_return.h','footprint.h','skin_floor.h','flexible_pick.h','spatial_body.h','peg.h']:
        data.update((HERE/name).read_bytes())
    folder=Path.home()/'.cache/resonantlab/native'
    folder.mkdir(parents=True,exist_ok=True)
    out=folder/('fingertip_'+data.hexdigest()[:22]+'.so')
    if not out.exists():
        with tempfile.TemporaryDirectory(dir=folder) as wd:
            tmp=Path(wd)/'build.so'
            subprocess.run(['cc','-O3','-shared','-std=c99','-fPIC','-ffp-contract=fast',f'-DRL_STEPS={steps}',
               '-I',str(HERE),'-x','c','-','-o',str(tmp),'-lm'],check=True,input=src)
            tmp.replace(out)
    ref=cg.library()
    lib=ct.CDLL(str(out))
    for name in ['guitar_init','guitar_bytes','guitar_pick','guitar_helix','guitar_forces','guitar_run']:
        base=getattr(ref,name);target=getattr(lib,name)
        target.argtypes=base.argtypes;target.restype=base.restype
    lib.tissue.argtypes=[ct.c_void_p]*4
    lib.tissue.restype=None
    return lib
GRID=np.array([(x,y) for x in [-2.6,0,2.6] for y in [-4.8,-2.4,0.,2.4,4.8]])
def spread(ctrl,roll_deg=0.,pitch_deg=0.,yaw_deg=0.):
    """Input slot one describes the central tangent point. Angles rotate the
    footprint about that point, in degrees. No quantisation to lanes or frets."""
    if (ctrl.ndim!=2 or ctrl.shape[1]!=cg.WIDTH or len(ctrl)<2):raise ValueError('invalid control')
    u=np.array(ctrl,dtype=np.float64,order='C')
    m=cg.pads(u)
    if not np.isfinite(u).all() or np.any(m[:,2:]) or np.any(m[:,1,8]) or np.any(m[:,1,3]<0):
        raise ValueError('reserve tool 1 for the fingertip and slots 2–15 for patches')
    original=m[:,1].copy()
    center=original[:,:3].copy()
    center[:,2]-=original[:,3]
    x,y=GRID.T
    z=.5*(x*x/14.+y*y/10.)
    def angle(a,limit):
        a=np.broadcast_to(np.asarray(a,float),(len(u),))[:,None]
        if not np.all(abs(a)<=limit):raise ValueError('finger angle')
        return np.cos(np.radians(a)),np.sin(np.radians(a))
    c,s=angle(roll_deg,35)
    y,z=c*y-s*z,s*y+c*z
    c,s=angle(pitch_deg,30)
    x,z=c*x+s*z,-s*x+c*z
    c,s=angle(yaw_deg,90)
    x,y=c*x-s*y,s*x+c*y
    normals=np.stack((x,y,z),axis=-1)
    m[:,1:,:3]=center[:,None,:]+normals
    m[:,1:,2]+=2.18
    active=original[:,3]>0.
    m[:,1:,3]=2.18*active[:,None]
    m[:,1:,4]=0.
    m[:,1:,5]=original[:,None,5]
    m[:,1:,6]=original[:,None,6]*.31
    m[:,1:,7]=original[:,None,7]*.35
    return u
class Finger(cg.Guitar):
    def __init__(self,*,solver_hz=96000,helix=1,tissue=Tissue(),roll_deg=0.,pitch_deg=0.,yaw_deg=0.,
                 tool_contacts=True,footprint_m=0.,floor_mu=0.,contact_model='coupled',pick=None,**cfg):
        if solver_hz not in (96000,192000,384000,768000) or helix not in [-1,0,1] or contact_model!='coupled':
            raise ValueError('requires coupled steel string kernel')
        if not 0.<=floor_mu<=1.5:raise ValueError("surface friction")
        self.values=np.r_[tissue.values(),floor_mu]
        self.angles=roll_deg,pitch_deg,yaw_deg
        self.cfg=cg.config(**cfg);self.helix=int(helix)
        self.values=np.r_[self.values,self.cfg[:,6:].reshape(-1)]
        self.pick_cfg=None if pick is None else pick.coefficients()
        self.tool_contacts=bool(tool_contacts)
        self.rate=int(solver_hz)
        self.lib=native(self.rate//2400,footprint_m)
        self.mem=ct.create_string_buffer(self.lib.guitar_bytes())
        self.reset()
    def reset(self):
        super().reset()
        self.skin=None;self.floor_force=None;self._end_geometry=None
    def advance(self,ctrl,stride=40,*,roll=None,angles=None):
        u=spread(ctrl,*(self.angles if angles is None else angles))
        if self._end_geometry is not None and not np.array_equal(self._end_geometry,u[0]):
            raise ValueError("Discontinuous fingertip pose at block boundary")
        state=np.zeros((len(u)-1,15,6))
        self.floor_force=np.zeros((len(u)-1,15,3))
        self.lib.tissue(self.mem,self.values.ctypes.data,state.ctypes.data,self.floor_force.ctypes.data)
        response=super().advance(u,stride,roll=roll)
        self.skin=state
        self._end_geometry=u[-1].copy()
        self.source=u
        return response
