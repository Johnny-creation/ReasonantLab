/* Spatial, passive acoustic guitar body. SI units. Port displacement and force
 * are positive into the cavity on EACH surface. A port's shape vector maps
 * displacement and the transpose maps load, including the six saddle patches.
 * q is at integer steps and vel at the preceding staggered half step.
 * This header needs no allocation, files, audio samples or external libraries. */
#ifndef RESONANTLAB_SPATIAL_BODY_H
#define RESONANTLAB_SPATIAL_BODY_H

#include <math.h>
#include <string.h>

enum { SB_SADDLES=6, SB_PORTS=22, SB_TOP=100, SB_BACK=42, SB_SIDE=16,
       SB_AIR=SB_TOP+SB_BACK+2*SB_SIDE, SB_N=SB_AIR+1,
       SB_JOINTS=8, SB_LEGS=15 };
#define SB_PI 3.14159265358979323846

typedef struct {
    int first, count, surface;
    double x,y, w[SB_TOP];
} SBPort;
typedef struct {
    int id[SB_LEGS];
    double projection[SB_LEGS];
} SBJoint;
typedef struct {
    double dt, bulk, microphone;
    double q[SB_N], vel[SB_N], mass[SB_N], stiff[SB_N];
    double area[SB_N], rad[SB_N], retain[SB_N], impulse[SB_N];
    SBPort ports[SB_PORTS];
    SBJoint joints[SB_JOINTS];
} Body;

/* Half-outline sampled at the control points in tools/build_guitar.py.
 * Smooth interpolation is unnecessary for point-in-shell contact tests. */
static inline double body_halfwidth(double x) {
    static const double xy[][2]={
        {-.205,0},{-.201,.057},{-.184,.116},{-.150,.164},{-.102,.192},
        {-.057,.199},{-.008,.192},{.044,.166},{.091,.137},{.118,.132},
        {.149,.141},{.188,.151},{.222,.146},{.254,.124},{.277,.086},
        {.287,.047},{.28847,0}};
    if (!(x>-.205 && x<.28847)) return 0;
    int lo=0, hi=16;
    while (lo+1<hi) {
        int k=(lo+hi)/2;
        if(x<xy[k][0]) hi=k; else lo=k;
    }
    double z=(x-xy[lo][0])/(xy[hi][0]-xy[lo][0]);
    return xy[lo][1]+z*(xy[hi][1]-xy[lo][1]);
}
static inline double body_depth(double x) {
#ifdef RL_NYLON
    return .100-.006*((x+.205)/.49347);
#else
    return .114-.018*((x+.205)/.49347);
#endif
}
static inline int body_inside(int surface,double x,double y) {
    if(!(x>-.205 && x<.28847)) return 0;
    if(surface==3 || surface==4) return y>=0. && y<=body_depth(x);
    if(surface!=1 && surface!=2) return 0;
    if(!(fabs(y)<body_halfwidth(x))) return 0;
    return surface==2 || (x-.132)*(x-.132)+y*y >= .0495*.0495;
}
static inline double sb_sinc(double a) {
    return fabs(a)<1.e-8 ? 1. : sin(a)/a;
}
static inline int sb_base(int s) {
    return s==1 ? 0 : s==2 ? SB_TOP : SB_TOP+SB_BACK+(s-3)*SB_SIDE;
}
static inline int sb_rows(int s) { return s==1 ? 10 : s==2 ? 7 : 8; }
static inline int sb_cols(int s) { return s==1 ? 10 : s==2 ? 6 : 2; }

/* surface 1 soundboard, 2 back, 3 bass rib, 4 treble rib. For either rib,
 * y denotes distance behind the soundboard. 0 detaches a contact.
 * Modal loads are averaged over a small finite footprint. */
static inline void sb_project(SBPort *p,int s,double x,double y,int saddle) {
    p->surface=s; p->x=x; p->y=y; p->count=0; p->first=0;
    if(!body_inside(s,x,y)) return;
    p->first=sb_base(s);
    double width=s<=2 ? 2*body_halfwidth(x) : body_depth(x);
    double u=(x+.205)/.49347;
    double v=s<=2 ? .5+y/width : y/width;
    double dx=saddle?.025:.009, dy=saddle?.065:.009;
    double wv[10];
    for(int j=1;j<=sb_cols(s);j++)
        wv[j-1]=sin(SB_PI*j*v)*sb_sinc(.5*SB_PI*j*dy/width);
    for(int i=1;i<=sb_rows(s);i++) {
        double wu=sin(SB_PI*i*u)*sb_sinc(.5*SB_PI*i*dx/.49347);
        for(int j=1;j<=sb_cols(s);j++) p->w[p->count++]=wu*wv[j-1];
    }
}
static inline void body_place(Body *b,int port,int surface,double x,double y) {
    if(port<SB_SADDLES || port>=SB_PORTS) return;
    SBPort *p=&b->ports[port];
    if(surface==p->surface && x==p->x && y==p->y) return;
    sb_project(p,surface,x,y,0);
}
static inline double sb_dot(const SBPort *p,const double *q) {
    double out=0;
    for(int k=0;k<p->count;k++) out+=q[p->first+k]*p->w[k];
    return out;
}
static inline double body_pos(const Body *b,int port) {
    return (unsigned)port<SB_PORTS ? sb_dot(&b->ports[port],b->q) : 0;
}
static inline double body_vel(const Body *b,int port) {
    return (unsigned)port<SB_PORTS ? sb_dot(&b->ports[port],b->vel) : 0;
}

/* Diagonal modal inertia and bending stiffness in a mapped sine basis.
 * Quadrature removes the sound hole from both modal mass and volume.
 * Radiation is a signed, band-limited acceleration pickup at a virtual mic,
 * not a calibrated SPL prediction. */
static inline void sb_oscillator(Body *b,int k,double mass,double omega2,
                                 double eta,double area,double pickup) {
    double loss=.5*b->dt*eta*sqrt(omega2);
    b->mass[k]=mass;
    b->stiff[k]=mass*omega2;
    b->area[k]=area;
    b->rad[k]=-1.204*pickup/(4*SB_PI);
    b->retain[k]=(1-loss)/(1+loss);
    b->impulse[k]=b->dt/(mass*(1+loss));
}
static inline void sb_panel(Body *b,int s) {
    int side=s>=3;
    int n=sb_base(s);
    const int nx=44, ny=36;
    double density=s==1 ? 2.10 : s==2 ? 1.91 : 1.52;
    double dl=s==1 ? 140. : s==2 ? 164. : 9.2;
    double dc=s==1 ? 90. : s==2 ? 129. : 6.3;
    double dt=s==1 ? 58. : s==2 ? 82. : 2.8;
#ifdef RL_NYLON
    /* Lighter fan-braced board and smaller bracing contribution. */
    if(s==1){density=1.56;dl=78.;dc=47.;dt=31.;}
#endif
    for(int i=1;i<=sb_rows(s);i++) for(int j=1;j<=sb_cols(s);j++,n++){
        double ax=SB_PI*i/(side?.560:.450);
        double ay=SB_PI*j/(side?.104:.315);
        double x2=ax*ax, y2=ay*ay;
        double w2=(dl*x2*x2+dc*x2*y2+dt*y2*y2)/density;
        if(side) w2+=4*SB_PI*SB_PI*410.*410.; /* rib curvature */
        double w=sqrt(w2), k=w/343.;
        double a=0, m=0, mic=0, re=0, im=0;
        for(int ii=0;ii<nx;ii++){
            double u=(ii+.5)/nx, x=.49347*u-.205;
            double half=body_halfwidth(x), depth=body_depth(x);
            double dx=.49347/nx;
            double ds=side ? hypot(dx,body_halfwidth(x+.5*dx)-body_halfwidth(x-.5*dx))
                           : dx;
            double da=ds*(side?depth:2*half)/ny;
            double hu=sin(SB_PI*i*u);
            for(int jj=0;jj<ny;jj++){
                double v=(jj+.5)/ny;
                double y=side ? (s==3?half:-half) : (2*v-1.)*half;
                if(s==1 && (x-.132)*(x-.132)+y*y < .0495*.0495) continue;
                double z=s==1 ? 0 : s==2 ? depth : v*depth;
                double r=sqrt((x-.131)*(x-.131)+(y-.079)*(y-.079)+(.38+z)*(.38+z));
                double shape=hu*sin(SB_PI*j*v);
                double daq=da*shape;
                a+=daq; m+=density*daq*shape; mic+=daq/r;
                re+=daq*cos(k*r)/r; im+=daq*sin(k*r)/r;
            }
        }
        double f=w/(2*SB_PI);
        double eta=(s==1?.023:s==2?.030:.038)+.006*(f/5000.);
        double radiate=copysign(hypot(re,im),mic)/(1.+(f/10000.)*(f/10000.));
        sb_oscillator(b,n,m,w2,eta,a,radiate);
    }
}

/* Eight lining compliance terms couple plate edges to ribs, even for modes
 * with zero net air displacement. Each is a positive rank-one spring. */
static inline void sb_joint(SBJoint *r,int panel,int rib,double x) {
    double sign=rib==3?1.:-1.;
    SBPort a, c;
    sb_project(&a,panel,x,sign*.81*body_halfwidth(x),0);
    sb_project(&c,rib,x,body_depth(x)*(panel==1?.18:.82),0);
    int n=0;
    for(int i=0;i<3;i++){
        for(int j=0;j<3;j++){
            int k=i*sb_cols(panel)+j;
            r->id[n]=a.first+k;
            r->projection[n++]=sqrt(15000.)*a.w[k];
        }
        for(int j=0;j<2;j++){
            int k=i*2+j;
            r->id[n]=c.first+k;
            r->projection[n++]=-sqrt(15000.)*.65*c.w[k];
        }
    }
}
static inline void body_init(Body *b,double dt) {
    memset(b,0,sizeof(*b));
    b->dt=dt;
#ifdef RL_NYLON
    b->bulk=1.204*343.*343./.0128;
#else
    b->bulk=1.204*343.*343./.014119062;
#endif
    for(int s=1;s<=4;s++) sb_panel(b,s);
    const double hole=SB_PI*.0495*.0495;
    double plug=1.204*hole*(.0029+1.7*.0495);
    /* Plug stiffness is entirely the common air spring. */
    sb_oscillator(b,SB_AIR,plug,b->bulk*hole*hole/plug,.13,hole,
                  hole/hypot(.38,.079));
    b->stiff[SB_AIR]=0.;
    int k=0;
    for(int face=1;face<=2;face++) for(int rib=3;rib<=4;rib++){
        sb_joint(&b->joints[k++],face,rib,-.065);
        sb_joint(&b->joints[k++],face,rib,.155);
    }
    for(int p=0;p<SB_SADDLES;p++)
#ifdef RL_NYLON
        sb_project(&b->ports[p],1,0.,.0116*(2.5-p),1);
#else
        sb_project(&b->ports[p],1,0.,.0108*(2.5-p),1);
#endif
}
static inline void body_step(Body *b,const double *force) {
    double load[SB_N]={0};
    for(int p=0;p<SB_PORTS;p++){
        if(force[p]==0.) continue;
        const SBPort *h=&b->ports[p];
        for(int k=0;k<h->count;k++) load[h->first+k]+=h->w[k]*force[p];
    }
    for(int i=0;i<SB_JOINTS;i++){
        const SBJoint *r=&b->joints[i];
        double d=0.;
        for(int j=0;j<SB_LEGS;j++) d+=r->projection[j]*b->q[r->id[j]];
        for(int j=0;j<SB_LEGS;j++) load[r->id[j]]-=r->projection[j]*d;
    }
    double compression=0.,audio=0.;
    for(int k=0;k<SB_N;k++) compression+=b->area[k]*b->q[k];
    double pressure=b->bulk*compression;
    for(int k=0;k<SB_N;k++) {
        double net=load[k]-pressure*b->area[k]-b->stiff[k]*b->q[k];
        double v=b->retain[k]*b->vel[k]+b->impulse[k]*net;
        audio+=(v-b->vel[k])*b->rad[k];
        b->vel[k]=v;
        b->q[k]+=b->dt*v;
    }
    b->microphone=audio/b->dt;
}
static inline double body_audio(const Body *b) { return b->microphone; }

/* Exact staggered energy for centered passive damping. In a free decay,
 * E(n+1/2)-E(n-1/2) = -dt sum c_i [(v+ + v-)/2]^2. */
static inline double body_energy(const Body *b) {
    double e=0.,z=0.,w=0.;
    for(int k=0;k<SB_N;k++){
        double q=b->q[k], v=b->vel[k], prev=q-b->dt*v;
        e+=b->mass[k]*v*v+b->stiff[k]*q*prev;
        z+=b->area[k]*q; w+=b->area[k]*prev;
    }
    e+=b->bulk*z*w;
    for(int i=0;i<SB_JOINTS;i++){
        const SBJoint *r=&b->joints[i];
        double x=0.,u=0.;
        for(int j=0;j<SB_LEGS;j++){
            int k=r->id[j];
            x+=r->projection[j]*b->q[k];
            u+=r->projection[j]*b->vel[k];
        }
        e+=x*(x-b->dt*u);
    }
    return .5*e;
}
#undef SB_PI
#endif
