/* Coupled guitar, SI throughout. No notes, technique labels or sampled audio.
 * Staggered velocities, finite-volume transverse coordinates, and a two-mode
 * longitudinal expansion. Each fret is a grid node, NOT a boundary switch. */
#include <stddef.h>
#include <stdint.h>
#include <math.h>
#include <string.h>
#include "peg.h"
#ifdef RL_SOLID
#include "solid_body.h"
#define FRETS 22
#define BRIDGE_STEP .0105
#define TAPER .0035
#elif defined(RL_NYLON)
#include "spatial_body.h"
#define FRETS 19
#define BRIDGE_STEP .0116
#define TAPER .0032
#else
#include "spatial_body.h"
#define FRETS 20
#define BRIDGE_STEP .0108
#define TAPER .0036
#endif

#ifndef RL_STEPS
#define RL_STEPS 40
#endif
enum { NMAX=100, NT=16, RATE=2400, SUB=RL_STEPS, TRACE=20, CTRL=NT*9+6 };
static const double pi=3.141592653589793, dt=1./(SUB*RATE);
#ifdef RL_NYLON
static const double L=.64992307;
#else
static const double L=.647909716;
#endif
#include "flexible_pick.h"
typedef struct { double y,z; } Pair;
typedef struct {
    int n;
    double x[NMAX],ih[NMAX],invm[NMAX],bend[NMAX],edge1[NMAX],edge2[NMAX];
    double sin1[NMAX],sin2[NMAX],floor[NMAX];
    int fret[NMAX];
    Pair d[NMAX],v[NMAX],slope[NMAX],bendforce[NMAX];
    double ea,mu,radius,base,axmass,e1,e2,q1,q2,u1,u2,dl,stress1,stress2;
    double lateral,sticking,slipping, torsion_invm, torsion_omega, spin1,spin2,roll1,roll2, pitch,rib;
    double fy[NT],fx[NT]; /* elastic shear displacement at each contact */
    int helix;
    Peg peg;
} Wire;
#ifdef RL_SOLID
#include "pickup.h"
#endif
typedef struct {
#ifdef RL_SOLID
    Pickup coil;
    double *readout;
#endif
#ifdef RL_CAPTURE
    Body other[5];
    int diagonal, drive_only;
    float *probe;
#endif
    double *tool_contact;
    Body body; Wire w[6]; Pick pick; double filt[4],dc;
} Guitar;
#ifdef RL_CAPTURE
#include "lab_sensors.h"
#else
#define RL_PORT(g,j) (&(g)->body)
#endif
static inline double clamp(double a,double lo,double hi){return fmin(hi,fmax(lo,a));}
static inline double dot2(Pair u){return u.y*u.y+u.z*u.z;}
static void make_wire(Wire *s,const double *c){
    s->mu=c[0];s->radius=c[1]*.5;s->ea=c[3];s->base=c[4];s->axmass=.5*L*s->mu;
    peg_init(&s->peg,dt,L,c[4],s->ea,c[5]);
    /* Balance the bridge against the exact discrete preload. */
    s->base=s->peg.preload*s->peg.k;
    /* Two torsional modes, in equivalent surface travel coordinates.
     * Winding pitch estimated from the core and outside diameters. */
#ifdef RL_NYLON
    s->peg.post_per_rad=.0052/14.;
    double core=sqrt(4.*s->ea/(4.5e9*pi));
#else
    double core=sqrt(4.*s->ea/(200.e9*pi));
#endif
    double wrap=fmax(0.,s->radius-.5*core);
    s->pitch=fmax(.0001,wrap);
    s->rib=.065*wrap;
#ifdef RL_NYLON
    if(wrap<.00001)s->rib=0.;
#endif
    double polar=(s->radius*s->radius+.25*core*core)*.5;
    s->torsion_invm=s->radius*s->radius/(s->axmass*polar);
#ifdef RL_NYLON
    double GJ=1.55e9*pi*pow(core,4)/32.;
#else
    double GJ=77.e9*pi*pow(core,4)/32.;
#endif
    s->torsion_omega=pi/L*sqrt(GJ/(polar*s->mu));
    int n=0;
    /* Keep CFL headroom at the tensile limit. Include bending and the
       shortest cells adjacent to the frets in the bound. */
    double target=s->mu<.0007?.0106:s->mu<.0015?.0089:.0077;
    for(int f=FRETS;f>=0;--f){
        double end=L*pow(2.,-f/12.),start=s->x[n];
        int count=(int)floor((end-start)/target+.50);
        if(count<1)count=1;
        for(int i=1;i<=count;i++){
            ++n;s->x[n]=start+(end-start)*i/count;
            double mid=.5*(s->x[n]+s->x[n-1])*pi/L;
            s->edge1[n]=cos(mid);s->edge2[n]=cos(2*mid);
            s->sin1[n]=sin(pi*s->x[n]/L);s->sin2[n]=sin(2*pi*s->x[n]/L);
            s->ih[n]=1./(s->x[n]-s->x[n-1]);
        }
        s->fret[n]=f;
    }
    s->n=n;
    for(int i=1;i<n;i++){
        double h=.5*(s->x[i+1]-s->x[i-1]);
        s->invm[i]=1./(h*s->mu);
        s->bend[i]=c[2]/h;
        /* Positive z is into the guitar. Non-fret nodes see the wood. */
        s->floor[i]=(s->fret[i]? .0069075-(s->fret[i]<=20?c[6+s->fret[i]-1]:0.) :
                        s->x[i]>=s->x[1] && s->x[i]>=L*pow(2.,-FRETS/12.)?.00791:1.)
                       -.006*s->x[i]/L;
    }
}
size_t guitar_bytes(void){return sizeof(Guitar);}
void guitar_init(Guitar*g,const double *cfg){
    memset(g,0,sizeof(*g));
    body_init(&g->body,dt);
    for(int j=0;j<6;j++)make_wire(g->w+j,cfg+26*j);
}

/* Winding handedness. Zero preserves the historical longitudinal texture. */
void guitar_helix(Guitar *g, int direction){
    for(int j=0;j<6;j++)g->w[j].helix=direction;
}

/* Winding relief multiplier for a controlled smooth-surface comparison. */
void guitar_texture(Guitar*g, double factor){
    for(int j=0;j<6;j++)g->w[j].rib*=clamp(factor,0.,1.);
}

/* Optional tick x tool x wire peaks, consumed exactly once. */
void guitar_forces(Guitar *g,double *data){g->tool_contact=data;}

void guitar_pick(Guitar *g, const double *cfg){
    Pick *p=&g->pick;
    p->enabled=1;p->m=cfg[0];p->length=cfg[7];
    for(int i=0;i<3;i++){p->K[i]=cfg[i+1];p->C[i]=cfg[i+4];}
}

#ifdef RL_SOLID
void guitar_circuit(Guitar*g,const double *params,double *data){
    pickup_init(&g->coil,g->w,params);
    body_place(&g->body,22,1,params[0],0.);
    pole_init(&g->coil,g->w,&g->body);
    g->readout=data;
}
#endif

/* Internal forces are differences of edge tractions. The extension and
   the first two nonuniform strains are computed from the CURRENT shape.
   Axial pressure reacts on transverse motion and vice versa. */
static inline double advance_wire(Wire*s,double b,double bv,double angle){
    int n=s->n;
    const double tilt=.12; /* small lateral saddle rocking participation */
    s->d[0]=(Pair){tilt*b,b};s->v[0]=(Pair){tilt*bv,bv};
    double dl=0,r1=0,r2=0;
    for(int i=1;i<=n;i++){
        double dy=s->d[i].y-s->d[i-1].y,dz=s->d[i].z-s->d[i-1].z;
        double h=s->ih[i],a=.5*h*(dy*dy+dz*dz);
        dl+=a;r1+=a*s->edge1[i];r2+=a*s->edge2[i];
        s->slope[i]=(Pair){h*dy,h*dz};
    }
    /* The saddle break angle couples the change in axial load into
       soundboard motion about its preloaded equilibrium. */
    double tension=peg_step(&s->peg,angle,dl-.078*b,(dl-s->dl)/dt-.078*bv);
    s->dl=dl;
    if(s->peg.broken)return -.078*s->base;
    const double k=pi/L;
    s->e1=k*s->q1+2*r1/L;s->e2=2*k*s->q2+2*r2/L;
    s->stress1=s->ea*s->e1;s->stress2=s->ea*s->e2;
    double om2=s->torsion_omega*s->torsion_omega;
    s->spin1-=dt*(om2*s->roll1+74.*s->spin1);
    s->spin2-=dt*(4.*om2*s->roll2+128.*s->spin2);
    s->u1-=dt*(k*s->stress1/s->mu+95.*s->u1);
    s->u2-=dt*(2*k*s->stress2/s->mu+210.*s->u2);
    for(int i=1;i<n;i++){
        s->bendforce[i].y=s->bend[i]*(s->slope[i+1].y-s->slope[i].y);
        s->bendforce[i].z=s->bend[i]*(s->slope[i+1].z-s->slope[i].z);
    }
    Pair prev={0,0};
    double bridge=0.;
    for(int i=1;i<=n;i++){
        double t=fmax(0.,tension+s->stress1*s->edge1[i]+s->stress2*s->edge2[i]);
    #ifdef RL_NYLON
        double h=s->ih[i],eta=.0011*s->mu;
#else
        double h=s->ih[i],eta=.00039*s->mu;
#endif
        Pair P={t*s->slope[i].y+h*(s->bendforce[i-1].y-s->bendforce[i].y+eta*(s->v[i].y-s->v[i-1].y)),
                t*s->slope[i].z+h*(s->bendforce[i-1].z-s->bendforce[i].z+eta*(s->v[i].z-s->v[i-1].z))};
        if(i>1){
            double m=dt*s->invm[i-1];
            s->v[i-1].y+=m*(P.y-prev.y)-dt*1.75*s->v[i-1].y;
            s->v[i-1].z+=m*(P.z-prev.z)-dt*1.75*s->v[i-1].z;
        } else bridge=P.z+tilt*P.y;
        prev=P;
    }
    return bridge+.078*(tension-s->base);
}

/* Off-grid contact uses the same interpolation for forces and velocity.
 * A tool is a soft capsule with an arbitrary span across the strings.
 * Tangential deformation sticks until the Coulomb bound is reached.
 * The moving tool is kinematically driven, with full reaction returned. */
typedef struct {
    double x,y,z,vx,vy,vz,rad,span,mu,K,C; int id,face;
} Tip;
static inline void push(Wire *s,int i,double wy,double wz,double scale){
    double a=dt*scale*s->invm[i];
    s->v[i].y+=a*wy;s->v[i].z+=a*wz;
}
static inline double contact(Wire *s,int j,const Tip *a,double *reaction,double *bridge) {
    int m=a->id;
    double x=a->x;
    if(x<.004 || x>L-.002){s->fy[m]=s->fx[m]=0.;return 0.;}
    int i=(int)(x*s->n/L);
    while(i>0 && s->x[i]>x)--i;
    while(i<s->n-1 && s->x[i+1]<x)++i;
    double b=(x-s->x[i])*s->ih[i+1],w=1.-b;
    double yy=(2.5-j)*(BRIDGE_STEP-TAPER*x/L)+w*s->d[i].y+b*s->d[i+1].y-a->y;
    yy-=clamp(yy,-a->span,a->span);
    double zz=a->z-(.0118475-.006*x/L+s->radius)+w*s->d[i].z+b*s->d[i+1].z;
    double R=a->rad+s->radius,r2=yy*yy+zz*zz;
    if(r2>=(R+s->rib)*(R+s->rib) || r2<1e-18){s->fy[m]=s->fx[m]=0.;return 0.;}
    double r=sqrt(r2),ny=yy/r,nz=zz/r;
    /* Moving contact samples the tilted surface at the material
       coordinate. Along-string slip is relative to axial string travel,
       and rolling changes the tangential velocity at the finger. */
    double a1=w*s->sin1[i]+b*s->sin1[i+1],a2=w*s->sin2[i]+b*s->sin2[i+1];
    double sy=s->slope[i+1].y-(2.5-j)*TAPER/L;
    double sz=s->slope[i+1].z+.006/L;
    double vy=a->vy-w*s->v[i].y-b*s->v[i+1].y-sy*a->vx;
    double vz=-a->vz-w*s->v[i].z-b*s->v[i+1].z-sz*a->vx;
    double I=w*w*s->invm[i]+b*b*s->invm[i+1], A=a1*a1+a2*a2;
    double vx=a->vx-a1*s->u1-a2*s->u2;
    double spin=a1*s->spin1+a2*s->spin2;
    double ridge=0.,dr=0.,geoy=0.,geoz=0.;
    if(s->rib>1.e-9){
        /* A compliant broad pad averages more of the winding profile.
           Band-limit spatial material passing the contact at high speed. */
        double k=2*pi/s->pitch;
        double phase=k*(x-a1*s->q1-a2*s->q2)-(a1*s->roll1+a2*s->roll2)/s->radius;
        /* A lateral slide changes the azimuth of the point sampled on the
           helical wrap. Reference angle is the crown. For a capsule flank
           aligned with y the nearest point follows the string, so only
           the end caps sweep azimuth. Compute its differential separately
           from slip. Spin is surface travel, not angular velocity. */
        double dphi=0.;
        if(s->helix){
            phase=k*(x-a1*s->q1-a2*s->q2)+s->helix*(
                atan2(-ny,nz)-(a1*s->roll1+a2*s->roll2)/s->radius);
            dphi=((yy!=0. || a->span==0.)?nz*vy:0.)-ny*vz;
        }
        double crossing=s->helix?vx+s->helix*(dphi/r-spin/s->radius)/k:vx;
        double depth=s->rib*clamp(a->K/12000.,.13,1.)/
                     (1.+pow(crossing/(s->pitch*17500.),4));
        R+=depth*cos(phase);
        ridge=-depth*k*sin(phase);
        dr=-ridge/(k*s->radius);
        if(s->helix){
            dr*=s->helix;
            geoy=(yy!=0. || a->span==0.)?s->helix*ridge*nz/(k*r):0.;
            geoz=-s->helix*ridge*ny/(k*r);
        }
    }
    if(r>=R){s->fy[m]=s->fx[m]=0.;return 0.;}
    double c=a->C+dt*a->K;
    double gy=ny+geoy,gz=nz+geoz;
    double normal=gy*vy+gz*vz+ridge*vx+dr*spin;
    double nn=s->helix?gy*gy+gz*gz:1.;
    double f=fmax(0.,(a->K*(R-r)+c*normal)/(1.+dt*c*(I*nn+A*(ridge*ridge/s->axmass+dr*dr*s->torsion_invm))));
    double vt=nz*vy-ny*vz-spin;
    double kt=.69*a->K,ct=.65*a->C+dt*kt;
    double it=I+A*s->torsion_invm;
    double ft=(kt*s->fy[m]+ct*vt)/(1.+ct*dt*it);
    double fx=(kt*s->fx[m]+ct*vx)/(1.+ct*dt*(a1*a1+a2*a2)/s->axmass);
    double limit=a->mu*f*(.76+.24/(1.+(vx*vx+vt*vt)/.0025));
    if(ft*ft+fx*fx>limit*limit){
        if(f>0.)s->slipping+=dt;
        double h=limit/sqrt(ft*ft+fx*fx);
        ft*=h;fx*=h;
        s->fy[m]=ft/kt;s->fx[m]=fx/kt;
    }else{
        if(f>0.)s->sticking+=dt;
        s->fy[m]+=dt*(vt-dt*it*ft);
        s->fx[m]+=dt*(vx-dt*(a1*a1+a2*a2)*fx/s->axmass);
    }
    double roll=(ft-dr*f)*dt*s->torsion_invm;
    s->spin1+=a1*roll;s->spin2+=a2*roll;
    double fy=f*gy+ft*nz,fz=f*gz-ft*ny;
    double hx=fx+ridge*f;
    double pull=hx-sy*fy-sz*fz;
    fy+=hx*sy;fz+=hx*sz;
    if(!i)*bridge+=w*(fz+.12*fy);
    push(s,i,fy,fz,w);push(s,i+1,fy,fz,b);
    s->u1+=dt*hx*a1/s->axmass;s->u2+=dt*hx*a2/s->axmass;
    reaction[0]-=pull;reaction[1]-=fy;reaction[2]+=fz;
    return f;
}
/* Adjacent string contact. Sample the denser wire at its physical grid
   points, interpolate its neighbour, and scatter equal/opposite impulses.
   The centre lines have a permanent lateral taper and different gauges. */
static inline void neighbours(Wire *a, Wire *b,double *oa,double *ob){
    if(a->peg.broken || b->peg.broken)return;
    if(a->lateral+b->lateral<BRIDGE_STEP-TAPER-a->radius-b->radius)return;
    double diameter=a->radius+b->radius;
    int m=0;
    for(int i=1;i<a->n;i++){
        double x=a->x[i];
        while(m<b->n-1 && b->x[m+1]<x)++m;
        double u=(x-b->x[m])*b->ih[m+1],w=1.-u;
        double y=BRIDGE_STEP-TAPER*x/L+a->d[i].y-b->d[m].y*w-b->d[m+1].y*u;
        double z=b->radius-a->radius+a->d[i].z-b->d[m].z*w-b->d[m+1].z*u;
        double r2=y*y+z*z;
        if(r2>=diameter*diameter || r2<1.e-18)continue;
        double r=sqrt(r2);y/=r;z/=r;
        double vy=b->v[m].y*w+b->v[m+1].y*u-a->v[i].y;
        double vz=b->v[m].z*w+b->v[m+1].z*u-a->v[i].z;
        double im=a->invm[i]+w*w*b->invm[m]+u*u*b->invm[m+1];
        double c=1.1+dt*190000.;
        double f=fmax(0.,(190000.*(diameter-r)+c*(vy*y+vz*z))/(1.+dt*c*im));
        double d=clamp((vy*z-vz*y)/(dt*im),-.16*f,.16*f);
        double fy=f*y+d*z,fz=f*z-d*y;
        push(a,i,fy,fz,1.);push(b,m,fy,fz,-w);push(b,m+1,fy,fz,-u);
        oa[16]=fmax(oa[16],f);ob[16]=fmax(ob[16],f);
    }
}
static inline void finish_wire(Wire *s,double *o){
    int n=s->n;
    s->lateral=0.;
    s->roll1+=dt*s->spin1;s->roll2+=dt*s->spin2;
    s->q1+=dt*s->u1;s->q2+=dt*s->u2;
    for(int i=1;i<n;i++){
        double z=s->d[i].z,v=s->v[i].z;
        double pen=z+dt*v-s->floor[i];
        if(pen>0.){
            int f=s->fret[i];
            double K=f?2.7e6:150000.,C=f?.65:1.5;
            double inv=dt*s->invm[i];
            double force=fmax(0.,(K*pen+C*v)/(1.+inv*(dt*K+C)));
            s->v[i].z-=inv*force;
            /* Lateral friction on polished fret wire. */
            s->v[i].y-=clamp(.55*s->v[i].y,-.083*force*inv,.083*force*inv);
            if(f && force>.00001){
                if(f>o[2])o[2]=f;
                o[3]=fmax(force,o[3]);o[12]+=force*dt;
            }
            if(!f)o[13]=fmax(force,o[13]);
        }
        s->d[i].y+=dt*s->v[i].y;s->d[i].z+=dt*s->v[i].z;
        if(fabs(s->d[i].y)>s->lateral)s->lateral=fabs(s->d[i].y);
    }
}
static double wire_energy(Wire*s){
    if(s->peg.broken)return 0.;
    double e=0.;
    for(int i=1;i<s->n;i++)e+=dot2(s->v[i])/s->invm[i]+dot2(s->bendforce[i])/s->bend[i];
    double om=s->torsion_omega;
    e+=(s->spin1*s->spin1+s->spin2*s->spin2+om*om*(s->roll1*s->roll1+4*s->roll2*s->roll2))/s->torsion_invm;
    double ref=fmax(0.,s->peg.preload+s->peg.slip),cur=fmax(0.,s->peg.extension);
    return .5*(e+s->axmass*(s->u1*s->u1+s->u2*s->u2)
        +.5*s->ea*L*(s->e1*s->e1+s->e2*s->e2))+.5*s->peg.k*(cur*cur-ref*ref);
}
static void shape(Wire*s,float *out){
    int i=0;
    for(int k=0;k<=48;k++){
        double x=L*k/48;
        while(i<s->n-1 && s->x[i+1]<x)++i;
        double b=(x-s->x[i])*s->ih[i+1],w=1.-b;
        out[3*k]=1000*((w*s->sin1[i]+b*s->sin1[i+1])*s->q1+(w*s->sin2[i]+b*s->sin2[i+1])*s->q2);
        out[3*k+1]=1000*(w*s->d[i].y+b*s->d[i+1].y);
        out[3*k+2]=-1000*(w*s->d[i].z+b*s->d[i+1].z);
    }
}
/* Two cascaded 18 kHz lowpass sections precede decimation. */
static inline double sample(Guitar*g,double x){
    const double k=SUB==40?.6681786379192989:tan(pi*18000.*dt);
    for(int i=0;i<2;i++){
        double r=i?.7653668647301796:1.8477590650225735;
        double norm=1./(1.+k*r+k*k),a=k*k*norm;
        double *h=g->filt+2*i;
        double z=a*x+h[0];
        h[0]=2*a*x-2*(k*k-1.)*norm*z+h[1];h[1]=a*x-(1.-k*r+k*k)*norm*z;x=z;
    }
    g->dc+=.0015*(x-g->dc);
    return x-g->dc;
}
/* Ctrl samples are linear knots. Velocities at a block boundary use
 * the same two knots regardless of host buffer size. */
int guitar_run(Guitar *g,int ticks,const double *ctrl,float *audio,double *outputs,
               double *react,float *states,int stride,const double *angles,double *tool){
#ifdef RL_SOLID
    double *readout=g->readout;
    g->readout=NULL;
    if(!readout)return -1;
#endif
#ifdef RL_CAPTURE
    float *probe=g->probe;
    g->probe=NULL;
#endif
    double *detail=g->tool_contact;
    g->tool_contact=NULL;
    for(int it=0;it<ticks;it++){
        const double *a=ctrl+it*CTRL;
        double *out=outputs+it*(TRACE*6+2),*rr=react+it*NT*3;
        Tip tips[NT];int count=0;
        for(int i=0;i<NT;i++){
            const double *p=a+i*9;
            if(p[3]<=0.){
                for(int j=0;j<6;j++){g->w[j].fx[i]=0;g->w[j].fy[i]=0;}
                continue;
            }
            Tip *v=tips+count++;
            v->id=i;v->x=p[0]*.001;v->y=p[1]*.001;v->z=p[2]*.001;
            v->rad=.001*p[3];v->span=.001*p[4];v->mu=p[5];v->K=p[6];v->C=p[7];v->face=(int)p[8];
            v->vx=(p[CTRL+3]>0.)?(p[CTRL]-p[0])*2.4:0.;
            v->vy=(p[CTRL+3]>0.)?(p[CTRL+1]-p[1])*2.4:0.;
            v->vz=(p[CTRL+3]>0.)?(p[CTRL+2]-p[2])*2.4:0.;
            if(v->face)body_place(&g->body,6+i,v->face==5?1:v->face,v->x,v->y);
        }
        Pick *pick=&g->pick;
        if(pick->enabled && !pick->initialized){
            for(int d=0;d<3;d++)pick->p[d]=.001*a[d];
            pick->initialized=1;
        }
        for(int step=0;step<SUB;step++){
            if(pick->enabled){
                Tip *p=tips;
                p->x=pick->p[0];p->y=pick->p[1];p->z=pick->p[2];
                p->vx=pick->v[0];p->vy=pick->v[1];p->vz=pick->v[2];
            }
            double loads[22]={0},forces[NT*3]={0};
#ifdef RL_CAPTURE
            float *at=probe?probe+(it*SUB+step)*LAB_FIELDS:NULL;
            double old_v[3]={pick->v[0],pick->v[1],pick->v[2]};
            if(at && count && tips[0].id==0){
                at[9]=tips[0].x;at[10]=tips[0].y;at[11]=tips[0].z;
            }
#endif
            for(int j=0;j<6;j++){
                Wire*s=g->w+j;
                double angle=a[NT*9+j]+(a[CTRL+NT*9+j]-a[NT*9+j])*((step+1.)/SUB);
                if(s->peg.broken){peg_step(&s->peg,angle,0,0);loads[j]=-.078*s->base;continue;}
                loads[j]=advance_wire(s,body_pos(RL_PORT(g,j),j),body_vel(RL_PORT(g,j),j),angle);
                if(s->peg.broken)continue;
                double *o=out+j*TRACE;
                for(int m=0;m<count;m++){
                    Tip *p=tips+m;
                    if(p->face!=0 && p->face!=5)continue;
                    double f=contact(s,j,p,forces+3*p->id,loads+j);
#ifdef RL_CAPTURE
                    if(at && !p->id)at[j]=f;
#endif
                    if(detail){
                        double *v=detail+(it*NT+p->id)*6+j;
                        *v=fmax(*v,f);
                    }
                    o[11]=fmax(o[11],f);
                }
            }
            for(int j=0;j<5;j++)
                neighbours(g->w+j,g->w+j+1,out+j*TRACE,out+(j+1)*TRACE);
#ifdef RL_SOLID
            pole_contact(&g->coil,g->w,&g->body,readout+8*it);
#endif
            for(int j=0;j<6;j++)if(!g->w[j].peg.broken)
                finish_wire(g->w+j,out+j*TRACE);
            for(int m=0;m<count;m++){
                Tip *p=tips+m;int idx=p->id;
                if(p->face && p->z<p->rad+.002 && g->body.ports[6+idx].count){
                    double d=p->rad-p->z-body_pos(&g->body,6+idx);
                    if(d>0.){
                        double f=fmax(0.,p->K*d-p->C*(p->vz+body_vel(&g->body,6+idx)));
                        loads[6+idx]+=f;forces[idx*3+2]+=f;
                        out[6*TRACE+1]=fmax(out[6*TRACE+1],f);
                    }
                }
                p->x+=p->vx*dt;p->y+=p->vy*dt;p->z+=p->vz*dt;
                double *r=rr+3*idx,*u=forces+3*idx;
                for(int d=0;d<3;d++)r[d]+=u[d]/SUB;
            }
            if(pick->enabled){
#ifdef RL_CAPTURE
                const double silent[3]={0};
                const double *feedback=g->drive_only?silent:forces;
#else
                const double *feedback=forces;
#endif
                pick_step(pick,a,a+CTRL,(double)step/SUB,angles+it,feedback,tool+12*it);
                if(!isfinite(tool[12*it+10]) || tool[12*it+10]>.2)return it+1;
            }
#ifdef RL_CAPTURE
            double sig=sample(g,lab_advance(g,loads,forces,old_v,at));
#else
            body_step(&g->body,loads);
#ifdef RL_SOLID
            double sig=sample(g,pickup_advance(&g->coil,g->w,&g->body,readout+8*it));
#else
            double sig=sample(g,body_audio(&g->body));
#endif
#endif
            if((step+1)%(SUB/20)==0)*audio++=(float)sig;
        }
        for(int j=0;j<6;j++){
            Wire*s=g->w+j;
            double *o=out+j*TRACE;
            o[0]=s->peg.tension;o[1]=s->dl;o[4]=s->peg.torque;o[5]=s->peg.angle;
            o[6]=s->peg.slip;o[7]=s->peg.tail_tension;o[8]=s->peg.broken;
            o[9]=wire_energy(s);o[10]=body_pos(RL_PORT(g,j),j);
            o[14]=s->peg.fracture_energy;o[15]=s->peg.peak_load;
            o[17]=s->sticking;o[18]=s->slipping;
            o[19]=hypot(s->roll1,s->roll2)/s->radius;
            s->sticking=0.;s->slipping=0.;
            if(!isfinite(o[9]) || o[9]>8. || !isfinite(o[14]) || !isfinite(o[10]))return it+1;
            if((it+1)%stride==0 || it==ticks-1){
                if(!s->peg.broken)shape(s,states);
                states+=49*3;
            }
        }
        out[TRACE*6]=body_energy(&g->body);
#ifdef RL_CAPTURE
        if(g->diagonal)for(int j=1;j<6;j++)out[TRACE*6]+=body_energy(RL_PORT(g,j));
#endif
        if(!isfinite(out[TRACE*6]) || out[TRACE*6]>8.)return it+1;
    }
    return 0;
}
